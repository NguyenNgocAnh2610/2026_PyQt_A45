"""Real-hardware path, without a real COM port.

The application's *physical* SerialConnection is built on a virtual RTU line
to a CPUv1.1 register simulator (slave 11, 50 ms main loop, grouped map), so
everything the real connection does (verify on open, confirmation, self-test,
runner, held supplies, power-off) runs through the same code as on the bench.
"""
import tempfile
import time
import unittest
from copy import deepcopy
from unittest.mock import patch

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from src.backend import Backend
from src.common.profiles import load_profile, stm32_io_map, stm32_unverified
from src.common.serial import SerialSettings
from src.common.stm32 import CPU_V11
from src.common.testing import Mode, READY_REAL
from src.simulator import Stm32Simulator, Stm32RtuSlave
from src.virtual_port import VirtualLine, create_virtual_connection

W = CPU_V11.write_index
AC22_DC = 0b111 << 3 | 1 << 6 | 1 << 10 | 1 << 11


class RealBenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.backends = []

    def tearDown(self):
        for b in self.backends:
            if not b.closed:
                b.shutdown()
        for b in self.backends:
            self.wait(lambda: b.closed and not b.store.busy)
            b.deleteLater()
        QTest.qWait(1)
        self.temp.cleanup()

    def wait(self, predicate, timeout=8000):
        start = time.monotonic()
        while not predicate() and (time.monotonic() - start) * 1000 < timeout:
            QTest.qWait(10)
        self.assertTrue(predicate(), 'Timed out waiting for asynchronous state')

    def backend(self, profile=None, slave=11):
        profile = profile or load_profile()
        self.bench = Stm32Simulator(slave=slave, io_map=stm32_io_map(profile),
                                    cases=profile.fixtures['stm32_cases'], loop_ms=50)
        line = VirtualLine(Stm32RtuSlave(self.bench))
        with patch('src.device.SerialConnection', side_effect=lambda parent: create_virtual_connection(parent, line)):
            b = Backend(profile, storage_dir=self.temp.name)
        self.backends.append(b)
        b.configure(serial_number='SAMPLE-001')
        return b

    def connect_real(self, b):
        b.connect_serial(SerialSettings('rtu', 'COM_BENCH', 115200))
        self.wait(lambda: b.connection not in ('Đang mở COM…', 'Đang xác minh STM32 thật')
                  and not b.connection.startswith('Đã mở'))

    def run_real(self, b, mode, test=None, timeout=20000):
        b.configure(mode=mode, serial_number='' if mode == Mode.SELF else 'SAMPLE-001')
        if test:
            b.select_test(test)
        self.assertTrue(b.start(confirm_real=True))
        self.wait(lambda: not b.busy and not b.store.busy, timeout)
        return b.attempt

    def test_opening_the_port_verifies_the_cpu_without_writing(self):
        b = self.backend()
        self.connect_real(b)
        self.assertEqual(b.connection, READY_REAL)
        self.assertTrue(b.can_start)
        self.assertEqual(self.bench.mod_buf_to_write, [0] * len(self.bench.mod_buf_to_write))  # FC03 only.
        self.assertIn('slave 11', b.message)
        self.assertEqual(b.device.boot_id, self.bench.boot_id)

    def test_wrong_slave_is_reported_not_ready(self):
        b = self.backend(slave=12)  # CPU board ID switch differs from the profile.
        self.connect_real(b)
        self.assertEqual(b.connection, 'Không có phản hồi STM32 (slave 11)')
        self.assertFalse(b.can_start)

    def test_uart_is_not_offered(self):
        b = self.backend()
        with self.assertRaises(ValueError):
            b.connect_serial(SerialSettings('uart', 'COM_BENCH', 115200))

    def test_self_test_runs_on_real_hardware_after_confirmation(self):
        b = self.backend()
        self.connect_real(b)
        b.configure(mode=Mode.SELF, serial_number='', time_scale=60.0)
        self.assertFalse(b.start())  # Real run needs the operator's confirmation.
        self.assertIn('xác nhận', b.message)
        self.assertTrue(b.start(confirm_real=True))
        self.wait(lambda: not b.busy, 15000)
        self.assertEqual({a['test_id']: a['status'] for a in b.session['attempts']}, {'D01': 'PASS'})
        self.assertFalse(b.session['simulation'])
        self.assertEqual(b.session['time_scale'], 1.0)  # Never shortened on real hardware.
        self.assertEqual(self.bench.mod_buf_to_write[W('Mode')], 1)
        self.assertEqual(self.bench.mod_buf_to_write[W('MUX2')], 31 << 8 | 31)  # Safe state written.

    def test_verified_mapping_runs_without_d02_gate(self):
        b = self.backend()
        self.connect_real(b)
        b.configure(mode=Mode.AUTO)
        self.assertEqual(b.real_run_blockers(), [])  # All verified; no CPU-loop self-test needed.
        profile = deepcopy(load_profile())
        profile.hardware['stm32_io']['inputs']['dc_current']['status'] = 'assumed'
        self.assertEqual(stm32_unverified(profile, profile.tests[1]), ['dc_current (assumed)'])

    def test_supplies_held_on_real_hardware_then_switched_off(self):
        b = self.backend()
        self.connect_real(b)
        b.configure(time_scale=60.0)
        started = time.monotonic()
        self.assertEqual(self.run_real(b, Mode.MANUAL, 'P02')['status'], 'PASS')
        self.assertGreaterEqual(time.monotonic() - started, 0.25)  # 250 ms wait, not ÷60.
        self.assertEqual(b.samples['dc_current'].source, 'stm32')  # Real source label.
        self.assertEqual(self.bench.mod_buf_to_write[W('Power')], AC22_DC & ~(0b111 << 3))  # DC held.
        writes = list(self.bench.mod_buf_to_write)
        self.assertEqual(self.run_real(b, Mode.MANUAL, 'P07')['status'], 'BLOCKED')  # P01 (2 min real) not run.
        self.assertEqual(self.bench.mod_buf_to_write, writes)  # Blocked: nothing sent.
        self.assertTrue(b.power_off())
        self.wait(lambda: b.bench_token is None)
        self.assertEqual(self.bench.mod_buf_to_write[W('Power')], 0)

    def test_raw_mux_write_out_of_range_is_refused(self):
        b = self.backend()
        self.connect_real(b)
        for name in ('MUX', 'MUX2', 'MUX4'):
            b.stage_stm32(W(name), [32])
            with self.subTest(name=name), self.assertRaises(ValueError):
                b.request_stm32(simulation=False, address=W(name))
        self.assertEqual(self.bench.mod_buf_to_write[W('MUX2')], 0)
        with self.assertRaises(ValueError):
            b.request_stm32(simulation=False, slave=6)  # Sub-boards sit behind the CPU.


if __name__ == '__main__':
    unittest.main()
