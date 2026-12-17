"""Real-hardware path, without a real COM port.

The application's *physical* SerialConnections are built on virtual RTU lines:
the CPU port to a CPUv1.1 register simulator (slave 11, 50 ms main loop,
grouped map), the meter port to the RS485 meters (MeterRtuBus), so everything
the real connections do (verify on open, confirmation, self-test, runner, held
supplies, power-off) runs through the same code as on the bench.
"""
import tempfile
import time
import unittest
from copy import deepcopy
from unittest.mock import patch

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from src.backend import Backend
from src.common.profiles import stm32_io_map, stm32_unverified
from tests.bench_profiles import load_profile
from src.common.serial import SerialSettings
from src.common.stm32 import CPU_V11
from src.common.testing import Mode, READY_REAL
from src.simulator import MeterRtuBus, Stm32Simulator, Stm32RtuSlave
from src.virtual_port import VirtualLine, create_virtual_connection

W = CPU_V11.write_index
DC = 0b11111  # RL1–RL5: the five DC supplies.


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
        io = stm32_io_map(profile)
        self.meters = MeterRtuBus(self.bench, io)
        # Device builds the CPU port first, then the meter port.
        lines = iter([VirtualLine(Stm32RtuSlave(self.bench)), VirtualLine(self.meters)])
        with patch('src.device.SerialConnection', side_effect=lambda parent: create_virtual_connection(parent, next(lines))):
            b = Backend(profile, storage_dir=self.temp.name)
        self.backends.append(b)
        b.configure(serial_number='SAMPLE-001')
        return b

    def connect_real(self, b, meter_port='COM_METER'):
        b.connect_serial(SerialSettings('rtu', 'COM_BENCH', 115200), meter_port=meter_port)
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

    def test_self_test_runs_on_real_hardware_after_confirmation(self):
        b = self.backend()
        self.connect_real(b)
        b.configure(mode=Mode.SELF, serial_number='', time_scale=60.0)
        self.assertFalse(b.start())  # Real run needs the operator's confirmation.
        self.assertIn('xác nhận', b.message)
        self.assertTrue(b.start(confirm_real=True))
        self.wait(lambda: not b.busy, 15000)
        self.assertEqual({a['test_id']: a['status'] for a in b.session['attempts']}, {'D01': 'PASS', 'D02': 'PASS'})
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
        profile.hardware['stm32_io']['inputs']['dc_u_p27']['status'] = 'assumed'
        self.assertEqual(stm32_unverified(profile, profile.tests[1]), ['dc_u_p27 (assumed)'])

    def test_meter_port_is_required_for_tests_reading_meters(self):
        b = self.backend()
        self.connect_real(b, meter_port=None)
        self.assertEqual(b.connection, READY_REAL)
        self.assertEqual(b.meter_state, 'disconnected')
        b.configure(mode=Mode.MANUAL)
        b.select_test('P02')
        self.assertIn('COM mô-đun đo', ' '.join(b.real_run_blockers()))
        self.assertFalse(b.start(confirm_real=True))
        self.assertEqual(self.bench.mod_buf_to_write, [0] * len(self.bench.mod_buf_to_write))  # Nothing sent.
        b.select_test('P07')  # CPU ADC only: no meter port needed (still blocked by supplies later).
        self.assertEqual(b.real_run_blockers(), [])
        with self.assertRaises(ValueError):
            b.connect_serial(SerialSettings('rtu', 'COM_BENCH', 115200), meter_port='COM_BENCH')
        with self.assertRaises(ValueError):
            b.connect_serial(SerialSettings('rtu', 'COM_BENCH', 115200), meter_port='COM_METER', meter_baudrate=1234)

    def test_meter_baudrate_chosen_by_operator_framing_from_profile(self):
        b = self.backend()
        bus = b.profile.hardware['meter_bus']
        self.connect_real(b)  # No baud chosen: the profile's.
        self.assertEqual(b.meter_baudrate, bus['baudrate'])
        self.assertEqual(b.device.meter_connection.settings.baudrate, bus['baudrate'])
        b.disconnect_device()
        b.connect_serial(SerialSettings('rtu', 'COM_BENCH', 115200), meter_port='COM_METER', meter_baudrate=19200)
        self.wait(lambda: b.meter_state == 'open')
        settings = b.device.meter_connection.settings
        self.assertEqual((settings.port, settings.baudrate), ('COM_METER', 19200))
        self.assertEqual((settings.parity, settings.stop_bits), (bus['parity'], bus['stop_bits']))
        self.assertEqual(b.meter_baudrate, 19200)

    def test_supplies_held_on_real_hardware_then_switched_off(self):
        b = self.backend()
        self.connect_real(b)
        b.configure(time_scale=60.0)
        started = time.monotonic()
        self.assertEqual(b.meter_state, 'open')
        self.assertEqual(self.run_real(b, Mode.MANUAL, 'P02')['status'], 'PASS')
        self.assertGreaterEqual(time.monotonic() - started, 0.25)  # 250 ms wait, not ÷60.
        self.assertEqual(b.samples['dc_u_p27'].source, 'stm32')  # Real source label.
        self.assertEqual(b.samples['dc_u_p27'].value, 27)
        self.assertEqual(self.bench.mod_buf_to_write[W('Power')], DC)  # DC held.
        self.assertEqual(b.meter_frames['TX'][:2], bytes([55, 3]))  # Last meter read: +5 V current, FC03.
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
