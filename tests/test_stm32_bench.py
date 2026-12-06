"""Test runner over the two CPU banks: mapping, validation, simulator, runner.

No serial port is opened; the register-level simulator stands in for the MCU.
The map under test is configs/a45 for the grouped CPUv1.1 map (2026-11-25):
RLPW 9 relays (AC 36/22 V three-phase, +27/+15/−15 V), four RLMatrix boards
(DO 21–28), RLMUX 1 (DO 11: MUX1 → ADC3, MUX2 → ADC4), RLMUX 2 (DO 12: phase
selection for the AC voltage meter), meters read by the CPU (DI 13–19) and
supplies held between tests (hold_registers = Power).
"""
import tempfile
import time
import unittest
from copy import deepcopy
from dataclasses import replace
from unittest.mock import patch

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from src.backend import Backend, evaluate
from src.common.profiles import ProfileError, load_profile, validate_profile, stm32_io_map
from src.common.stm32 import CPU_V11
from src.common.testing import Mode, Sample
from src.protocol import UnsupportedSignal, decode_int16, encode_int16
from src.simulator import Stm32Simulator

W, R = CPU_V11.write_index, CPU_V11.read_index
MODE, DAC, DOUT, MUX, MUX2, POWER = W('Mode'), W('DAC_val'), W('DOUT'), W('MUX'), W('MUX2'), W('Power')
MATRIX0, MATRIX2, MATRIX3 = W('Matrix0'), W('Matrix2_0'), W('Matrix3_0')
AC36, AC22 = 0b111, 0b111 << 3
DC = 1 << 6 | 1 << 10 | 1 << 11
MUX_IDLE = 31 << 8 | 31
DC_ON = [{'signal': s, 'value': 1} for s in ('dc_27v', 'dc_15v_pos', 'dc_15v_neg')]
SUPPLIES = [{'signal': 'ac_22v', 'value': 1}] + DC_ON
# Never written by the runner: Null, encoder DataO1/DataO2, SSI DataO3, CDT, DataT.
FORBIDDEN = {0, W('DataO1'), W('DataO2'), W('DataO3'), W('CDT')} | set(range(W('DataT0'), W('DataT9') + 1))


def io_map(profile=None):
    return stm32_io_map(profile or load_profile())


def without_board_2():
    profile = deepcopy(load_profile())
    board = profile.hardware['stm32_io']['matrix_boards'][1]
    board.update(status='unsupported', reason='Bo matrix 2 chưa lắp.')
    validate_profile(profile)
    return profile


class Stm32IoMapTests(unittest.TestCase):
    def test_matrix_pin_selects_one_source_and_never_clamps(self):
        io = io_map()
        safe = io.safe_image()
        image = io.apply(safe, [{'signal': 'dc_27v', 'value': 1}, {'signal': 'set_40', 'value': 3}])
        self.assertEqual(image[MODE], 1)
        self.assertEqual(image[POWER], 1 << 6)
        self.assertEqual(image[MATRIX0], 1 << 0)  # Matrix 1: output 1 (40XP1) ← input 1 (+3 V) = RL1.
        self.assertEqual(io.inverse(image), {'dc_27v': 1, 'set_40': 3})
        self.assertEqual(io.apply(image, [{'signal': 'set_40', 'value': -3}])[MATRIX0], 1 << 1)
        self.assertEqual(io.apply(image, [{'signal': 'set_40', 'value': None}])[MATRIX0], 0)
        small = io.apply(safe, [{'signal': 'set_40', 'value': 0.5}])
        self.assertEqual(small[MATRIX0], 1 << 2)  # DAC input.
        self.assertEqual(decode_int16(small[DAC]), -323)  # −1.55 mV per code.
        board_2 = io.apply(safe, [{'signal': 'set_43', 'value': 4.5}, {'signal': 'set_44', 'value': 4.5}])
        self.assertEqual(board_2[MATRIX2 + 1], 1 << 3 | 1 << 11)  # One pulse source on outputs 3 and 4.
        logic = io.apply(safe, [{'signal': 'set_4', 'value': 27}, {'signal': 'set_13', 'value': 5}])
        self.assertEqual((logic[MATRIX3], logic[MATRIX3 + 1]), (1 << 0, 1 << 2))
        self.assertEqual(logic[DOUT], 0)
        bad = [[{'signal': 'set_4', 'value': 12}],
               [{'signal': 'set_40', 'value': 5}],
               [{'signal': 'set_32', 'value': 0.5}],
               [{'signal': 'set_40', 'value': 0.5}, {'signal': 'set_41', 'value': -0.6}],
               [{'signal': 'ac_36v', 'value': 1}, {'signal': 'ac_22v', 'value': 1}],
               [{'signal': 'dc_12v_pos', 'value': 1}],                              # No longer switched.
               [{'signal': 'missing', 'value': 1}]]
        for actions in bad:
            with self.subTest(actions=actions), self.assertRaises(ValueError):
                io.apply(safe, actions)
        unsupported = io_map(without_board_2())
        with self.assertRaises(UnsupportedSignal):
            unsupported.apply(unsupported.safe_image(), [{'signal': 'set_43', 'value': 4.5}])

    def test_three_phase_relays_switch_together_and_interlock(self):
        io = io_map()
        ac = io.apply(io.safe_image(), [{'signal': 'ac_36v', 'value': 1}])
        self.assertEqual(ac[POWER], AC36)
        switched = io.apply(ac, [{'signal': 'ac_36v', 'value': 0}, {'signal': 'ac_22v', 'value': 1}])
        self.assertEqual(switched[POWER], AC22)
        self.assertEqual([p[POWER] for p in io.phases(ac, switched)], [0, AC22])  # Break before make.
        partial = dict(ac)
        partial[POWER] = 0b011
        self.assertIsNone(io.inverse(partial)['ac_36v'])  # One phase missing: abnormal.
        used = {point for entry in io.outputs.values() for point in io.points(entry)}
        self.assertFalse(used & {('Power', b) for b in (7, 8, 9)})
        self.assertFalse({r for r, _ in used} & {'SW01', 'SW02', 'DOUT'})

    def test_writes_are_contiguous_runs_and_signal_safe_keeps_supplies(self):
        io = io_map()
        safe = io.safe_image()
        self.assertEqual(io.writes(None, safe), [(MODE, [1, 2]), (DAC, [0, 0]), (MUX, [MUX_IDLE] * 4 + [0]),
                                                 (MATRIX0, [0] * 8)])
        powered = io.apply(safe, SUPPLIES + [{'signal': 'set_40', 'value': 3}])
        self.assertEqual(io.writes(safe, powered), [(POWER, [AC22 | DC]), (MATRIX0, [1])])
        signal_safe = io.signal_safe_image(powered)
        self.assertEqual((signal_safe[POWER], signal_safe[MATRIX0]), (AC22 | DC, 0))
        self.assertEqual(io.signal_safe_image({}), safe)  # Unknown DO state: full safe state.
        self.assertTrue(io.held(powered))
        self.assertFalse(io.held(safe))
        self.assertTrue(io.held({}))  # Unknown counts as possibly powered.
        touched = {a + i for a, words in io.writes(None, safe) for i in range(len(words))}
        self.assertFalse(touched & FORBIDDEN)

    def test_groups_per_mux_register_and_module_inputs(self):
        io = io_map()
        self.assertEqual(io.groups(['xp1_50', 'xp1_37', 'ac_B', 'ac_current', 'dc_current', 'ready']), [
            (('MUX', 31 << 8 | 4), ['xp1_50']),        # RLMUX 1, MUX1 channel 4 → ADC3.
            (('MUX', 2 << 8 | 31), ['xp1_37']),        # RLMUX 1, MUX2 channel 2 → ADC4.
            (('MUX2', 31 << 8 | 1), ['ac_B']),         # RLMUX 2, MUX1 channel 1 → AC voltage meter.
            (None, ['ac_current', 'dc_current', 'ready'])])
        self.assertEqual(io.modules(['ac_A', 'xp1_14', 'dc_current']), ['ac_A', 'dc_current'])
        selected = io.mux_select(io.safe_image(), 'MUX2', 31 << 8 | 2)
        self.assertEqual((selected[MUX], selected[MUX2]), (MUX_IDLE, 31 << 8 | 2))
        with self.assertRaises(ValueError):
            io.groups(['hz_A'])  # Entered by the operator.
        self.assertEqual(io.bad_mux_channel(MUX2, [32]), (32, 32))
        self.assertIsNone(io.bad_mux_channel(MUX, [MUX_IDLE, MUX_IDLE]))

    def test_decode_adc_and_module_registers(self):
        io = io_map()
        words = [0] * CPU_V11.read_count
        words[R('ADC3_val')] = encode_int16(-850)
        words[R('ADC4_val')] = 19
        words[R('U_AC')] = 2215
        words[R('I_AC')] = 1700
        self.assertEqual(io.decode(words, 'xp1_50'), -8.5)
        self.assertEqual(io.decode(words, 'xp1_37'), 0.19)
        self.assertEqual(io.decode(words, 'ac_C'), 22.15)
        self.assertEqual(io.decode(words, 'ac_current'), 1.7)
        words[R('Cnt_I_AC')], words[R('MeasValid')] = 7, 0b001
        self.assertEqual(io.module_ready(words, {'ac_current': 5}, 'ac_current'), (True, True))
        self.assertEqual(io.module_ready(words, {'ac_current': 6}, 'ac_current'), (False, True))
        self.assertEqual(io.module_ready(words, {'dc_current': 0}, 'dc_current')[1], False)  # bit 1 clear.


class Stm32ProfileValidationTests(unittest.TestCase):
    def test_a45_profile_holds_supplies_and_is_verified(self):
        p = load_profile()
        io = p.hardware['stm32_io']
        self.assertEqual(p.hardware['cpu_map'], 'CPUv1.1')
        self.assertFalse(p.hardware['production_ready'])
        statuses = {e['status'] for e in list(io['outputs'].values()) + list(io['inputs'].values())
                    + io['matrix_boards'] + [io['dac']]}
        self.assertEqual(statuses - {'unsupported'}, {'verified'})  # User decision 2026-11-25.
        self.assertEqual(io['hold_registers'], ['Power'])
        self.assertEqual([t['power'] for t in p.tests[:3]], ['establish', 'establish', 'require'])
        self.assertTrue(all(t['power'] == 'require' for t in p.tests[2:]))
        self.assertEqual(p.tests[19]['preparation'], 'section_v')
        self.assertEqual([d['id'] for d in p.diagnostics], ['D01'])
        self.assertNotIn('dc_12v_pos', {s['id'] for s in p.signals})

    def test_invalid_maps_and_plans_are_rejected(self):
        def io(p):
            return p.hardware['stm32_io']
        mutations = [
            lambda p: p.hardware.update(cpu_map='CPUv9'),
            lambda p: p.hardware.update(cpu_map='CPUv1.0'),                           # Firmware retired 2026-12-06.
            lambda p: io(p).update(extra_write_registers={'SW03': 45}),               # Removed with CPUv1.0.
            lambda p: io(p)['outputs']['dc_27v'].update(register='DataO1'),           # Encoder command.
            lambda p: io(p)['outputs']['dc_15v_pos'].update(bit=6),                   # Same bit as dc_27v.
            lambda p: io(p)['outputs']['ac_36v'].update(bits=[0, 1, 7]),              # Forced on by the HMI code.
            lambda p: io(p)['outputs']['ac_22v'].update(bit=3),                       # Both bit and bits.
            lambda p: io(p)['safe_state'].update(CDT=0),
            lambda p: io(p)['safe_state'].update(MUX2=0),                             # Selects channel 0.
            lambda p: io(p)['safe_state'].pop('MUX3'),
            lambda p: io(p).update(hold_registers=['CDT']),
            lambda p: io(p)['matrix_boards'][0]['outputs'].update({'2': 'set_40'}),
            lambda p: io(p)['inputs']['xp1_49'].update(mux=40),
            lambda p: io(p)['inputs']['xp1_49'].update(mux=4),                        # Same channel as xp1_50.
            lambda p: io(p)['inputs']['xp1_49'].update(mux=31),
            lambda p: io(p)['inputs']['ac_B'].update(mux_register='MUX9'),
            lambda p: io(p)['inputs']['ac_B'].update(mux=0),                          # Same as ac_A on MUX2.
            lambda p: io(p)['inputs']['ac_current'].pop('counter'),
            lambda p: io(p)['inputs']['ac_current'].update(valid_bit=16),
            lambda p: io(p)['inputs']['xp1_14'].update(kind='loop_probe'),            # Removed (D02).
            lambda p: io(p)['session'].update(Mode=0),
            lambda p: io(p)['inputs'].pop('xp1_50'),
            lambda p: p.tests[3]['steps'][0]['actions'][0].update(value=9),
            lambda p: p.tests[0]['steps'][2]['actions'].append({'signal': 'ac_36v', 'value': 1}),
            lambda p: p.tests[2]['steps'][0].update(checks=[]),
            lambda p: p.tests[5].update(power='always'),
            lambda p: p.tests[2].update(preparation='missing'),
            lambda p: p.fixtures['stm32_cases'][0]['measure'].update(nope=1),
        ]
        for mutation in mutations:
            p = deepcopy(load_profile())
            mutation(p)
            with self.subTest(mutation=mutation), self.assertRaises(ProfileError):
                validate_profile(p)


class Stm32SimulatorTests(unittest.TestCase):
    def simulator(self, clock=time.monotonic, cases=None):
        p = load_profile()
        io = io_map(p)
        return io, Stm32Simulator(slave=11, io_map=io, cases=p.fixtures['stm32_cases'] if cases is None else cases,
                                  clock=clock)

    def write_image(self, io, sim, image):
        for address, words in io.writes(None, image):
            sim.write(11, address, words)

    def test_reading_follows_written_stimulus_mux_board_and_mode(self):
        io, sim = self.simulator()
        image = io.apply(io.safe_image(), SUPPLIES + [{'signal': 'set_40', 'value': 3}])
        self.write_image(io, sim, io.mux_select(image, 'MUX', io.mux_word(io.inputs['xp1_50'])))
        self.assertEqual(decode_int16(sim.read(11)[R('ADC3_val') - 1]), 850)
        shorted = dict(image)
        shorted[MATRIX0] = 1 << 0 | 1 << 1  # +3 V and −3 V on one pin.
        self.write_image(io, sim, io.mux_select(shorted, 'MUX', io.mux_word(io.inputs['xp1_50'])))
        self.assertIsNone(sim.stimuli()['set_40'])
        self.assertEqual(decode_int16(sim.read(11)[R('ADC3_val') - 1]), 0)
        small = io.apply(io.safe_image(), SUPPLIES + [{'signal': 'set_40', 'value': 0.02}])
        self.write_image(io, sim, io.mux_select(small, 'MUX', io.mux_word(io.inputs['xp1_37'])))
        self.assertEqual(sim.read(11)[R('ADC4_val') - 1], 19)  # Small pins on MUX2 → ADC4.
        no_mode = dict(image)
        no_mode[MODE] = 0
        self.write_image(io, sim, no_mode)
        self.assertEqual(sim.stimuli(), {})
        self.assertEqual(sim.read(11)[R('ModeEcho') - 1], 0)

    def test_ac_voltage_meter_follows_rlmux2_phase_and_counters_advance(self):
        io, sim = self.simulator()
        image = io.apply(io.safe_image(), [{'signal': 'ac_22v', 'value': 1}])
        self.write_image(io, sim, io.mux_select(image, 'MUX2', io.mux_word(io.inputs['ac_B'])))
        first = sim.read(11)
        second = sim.read(11)
        self.assertEqual(second[R('U_AC') - 1], 2200)
        self.assertEqual(second[R('I_AC') - 1], 1700)
        self.assertEqual(second[R('MeasValid') - 1] & 0b111, 0b111)
        self.assertEqual(second[R('Cnt_U_AC') - 1] - first[R('Cnt_U_AC') - 1], 1)
        self.assertEqual(second[R('ModeEcho') - 1], 1)
        self.assertEqual(second[R('BootId') - 1], sim.boot_id)

    def test_after_ms_uses_scaled_simulated_time(self):
        now = [100.0]
        cases = [{'when': {'ac_36v': 1}, 'measure': {'ac_current': 3}},
                 {'when': {'ac_36v': 1}, 'measure': {'ac_current': 1.7}, 'after_ms': 60000}]
        io, sim = self.simulator(clock=lambda: now[0], cases=cases)
        sim.time_scale = 60
        self.write_image(io, sim, io.apply(io.safe_image(), [{'signal': 'ac_36v', 'value': 1}]))
        self.assertEqual(sim.read(11)[R('I_AC') - 1], 3000)
        now[0] += 120 / 60
        self.assertEqual(sim.read(11)[R('I_AC') - 1], 1700)

    def test_default_simulator_uses_the_cpu_map(self):
        sim = Stm32Simulator()
        self.assertEqual(len(sim.read(11)), 53)
        with self.assertRaises(ValueError):
            sim.write(11, 40, [1])


class EvaluateTests(unittest.TestCase):
    def test_absolute_and_default_quality(self):
        check = {'nominal': 8.5, 'tolerance': 0.2, 'absolute': True}
        self.assertEqual(evaluate(check, Sample(-8.45, 10, 'valid'), 10, 1000)[0], 'PASS')
        self.assertEqual(evaluate(check, Sample(8.0, 10, 'valid'), 10, 1000)[0], 'FAIL')
        self.assertEqual(evaluate({'nominal': 8.5, 'tolerance': 0.2}, Sample(-8.5, 10, 'valid'), 10, 1000)[0], 'FAIL')
        self.assertEqual(evaluate({'nominal': 1000, 'tolerance': 50}, Sample(1000, 10, 'default'), 10, 1000)[0], 'PASS')
        self.assertEqual(evaluate({'nominal': 1000, 'tolerance': 50}, Sample(1000, 10, 'stale'), 10, 1000)[0], 'ERROR')


class Stm32RunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.backends = []
        self.manual_values = {}
        self.auto_submit = True
        self.submit_delay_ms = 0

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

    def backend(self, profile=None, mode=Mode.MANUAL, test=None, scenario='normal'):
        b = Backend(profile or load_profile(), storage_dir=self.temp.name)
        self.backends.append(b)
        b.configure(serial_number='SAMPLE-001', time_scale=60.0, mode=mode, scenario=scenario)
        if test:
            b.select_test(test)
        self.writes = []
        self.sim = b.device.stm32_simulator
        original = self.sim.write

        def record(slave, address, values):
            self.writes.append((address, list(values), time.monotonic()))
            return original(slave, address, values)
        patcher = patch.object(self.sim, 'write', side_effect=record)
        patcher.start()
        self.addCleanup(patcher.stop)

        def operator():  # Stands in for the dialog; deferred like a real click.
            if b.manual_request is not None and self.auto_submit:
                QTimer.singleShot(self.submit_delay_ms, lambda: b.submit_manual(self.manual_values))
        b.manual_input_changed.connect(operator)
        b.connect_device()
        self.wait(lambda: b.connection == 'Sẵn sàng · MÔ PHỎNG')
        self.assertEqual(self.writes, [])  # Connecting only reads (FC03).
        return b

    def sent(self):
        return [(address, values) for address, values, _ in self.writes]

    def power_writes(self):
        return [values[POWER - address] for address, values, _ in self.writes
                if address <= POWER < address + len(values)]

    def run_done(self, b, timeout=20000):
        self.assertTrue(b.start())
        self.wait(lambda: not b.busy, timeout)
        self.wait(lambda: not b.store.busy)

    def run_test(self, b, tid, timeout=20000):
        b.select_test(tid)
        self.run_done(b, timeout)
        return b.attempt

    def test_require_test_is_blocked_without_supplies_and_sends_nothing(self):
        b = self.backend(test='P07')
        self.run_done(b)
        self.assertEqual(b.attempt['status'], 'BLOCKED')
        self.assertIn('P01, P02', b.attempt['reason'])
        self.assertEqual(self.writes, [])

    def test_manual_p01_p02_then_p07_keeps_supplies_between_tests(self):
        b = self.backend()
        self.assertEqual(self.run_test(b, 'P01')['status'], 'PASS')
        self.assertEqual(self.sim.mod_buf_to_write[POWER], AC22)  # 22 V kept after P01.
        self.assertEqual(b.power_established, {'P01'})
        self.assertEqual(self.run_test(b, 'P02')['status'], 'PASS')
        self.assertEqual(self.sim.mod_buf_to_write[POWER], AC22 | DC)
        m = b.attempt['measurements'][0]
        self.assertEqual((m['signal'], m['value'], m['status']), ('dc_current', 1.37, 'PASS'))
        self.assertTrue(b.power_ready)
        count, powers = len(self.writes), len(self.power_writes())
        attempt = self.run_test(b, 'P07')
        self.assertEqual(attempt['status'], 'PASS')
        self.assertEqual(len(self.power_writes()), powers)  # P07 never touches the supply word.
        self.assertEqual(self.sim.mod_buf_to_write[POWER], AC22 | DC)  # Still held after the manual test.
        self.assertNotIn((MODE, [1, 2]), self.sent()[count:])  # No full safe rewrite between held tests.
        self.assertEqual(dict(b.power_status)['Lệnh nguồn DC +27 V'], 'BẬT')
        self.assertTrue(b.can_power_off)
        self.assertTrue(b.power_off())
        self.wait(lambda: b.bench_token is None)
        self.assertEqual(self.sim.mod_buf_to_write[POWER], 0)
        self.assertEqual(b.power_established, set())
        self.assertEqual(dict(b.power_status)['Lệnh nguồn DC +27 V'], 'TẮT')

    def test_auto_runs_all_24_tests_and_switches_supplies_off_at_the_end(self):
        b = self.backend(mode=Mode.AUTO)
        self.run_done(b, 60000)
        statuses = {a['test_id']: a['status'] for a in b.session['attempts']}
        self.assertEqual(statuses, {f'P{i:02}': 'PASS' for i in range(1, 25)})
        self.assertEqual(b.session['verdict'], 'PASS')
        self.assertTrue(b.session['defaults_used'])  # Frequencies were left empty.
        powers = self.power_writes()
        self.assertEqual(powers[-1], 0)
        self.assertEqual(powers.count(0), 3)  # P01 start, P01 36→22 V break, end of run only.
        self.assertIn(AC22 | DC, powers)
        self.assertEqual(self.sim.mod_buf_to_write[POWER], 0)
        touched = {a + i for a, words in self.sent() for i in range(len(words))}
        self.assertFalse(touched & FORBIDDEN)

    def test_p01_switches_36_to_22_v_break_before_make_with_manual_frequency(self):
        self.manual_values = {'hz_A': 1001.0, 'hz_B': 1100.0}  # hz_C left empty.
        b = self.backend(test='P01')
        self.run_done(b)
        rows = {(m['step_id'], m['signal']): m for m in b.attempt['measurements']}
        self.assertEqual((rows['S01', 'ac_current']['value'], rows['S01', 'ac_current']['status']), (3, 'PASS'))
        self.assertEqual([rows['S03', f'ac_{p}']['value'] for p in 'ABC'], [22, 22, 22])
        self.assertEqual(rows['S03', 'hz_B']['status'], 'FAIL')
        self.assertEqual((rows['S03', 'hz_C']['value'], rows['S03', 'hz_C']['quality']), (1000, 'default'))
        self.assertEqual(b.attempt['status'], 'FAIL')
        power = [(values[POWER - address], at) for address, values, at in self.writes
                 if address <= POWER < address + len(values)]
        self.assertEqual([v for v, _ in power], [0, AC36, 0, AC22, 0])  # Supply test FAIL: all off.
        self.assertGreaterEqual(power[3][1] - power[2][1], 0.3)  # break_ms after opening 36 V.
        self.assertFalse(any(v & AC36 and v & AC22 for v, _ in power))
        phases = [values[MUX2 - address] for address, values, _ in self.writes if address <= MUX2 < address + len(values)]
        self.assertTrue({31 << 8 | 0, 31 << 8 | 1, 31 << 8 | 2} <= set(phases))  # One meter, three phases.

    def test_power_test_fail_stops_the_whole_run(self):
        b = self.backend(mode=Mode.AUTO, scenario='fail')
        self.run_done(b)
        self.assertEqual([(a['test_id'], a['status']) for a in b.session['attempts']], [('P01', 'FAIL')])
        self.assertEqual(b.session['stopped_by'], 'P01')
        self.assertEqual(self.sim.mod_buf_to_write[POWER], 0)
        self.assertIn('Dừng cả lượt', b.message)

    def held(self, b):
        for tid in ('P01', 'P02'):
            self.assertEqual(self.run_test(b, tid)['status'], 'PASS')

    def test_fail_scenario_gives_fail_not_pass(self):
        b = self.backend()
        self.held(b)
        b.configure(scenario='fail')
        self.sim.fail_signal = 'xp1_50'
        self.assertEqual(self.run_test(b, 'P07')['status'], 'FAIL')
        self.assertEqual(self.sim.mod_buf_to_write[POWER], AC22 | DC)  # A signal FAIL keeps supplies.

    def test_unsupported_board_blocks_test_and_sends_nothing(self):
        b = self.backend(without_board_2())
        self.held(b)
        count = len(self.writes)
        self.assertEqual(self.run_test(b, 'P10')['status'], 'BLOCKED')
        self.assertIn('Bo matrix 2', b.attempt['reason'])
        self.assertEqual(len(self.writes), count)

    def test_watchdog_budget_covers_slow_real_bench_timings(self):
        # Real bench 2026-12-06: only the CPU plugged in, loop ~0.7 s, so the
        # user raised di_update_ms/break_ms to 1500 ms. The runner watchdog
        # must include every planned wait, or a slow but healthy measurement
        # ends as "Không có mẫu mới hợp lệ sau thời gian ổn định".
        profile = deepcopy(load_profile())
        profile.hardware['stm32_io'].update(di_update_ms=1500, break_ms=1500)
        validate_profile(profile)
        b = self.backend(profile)
        device, io = b.device, b.device.io_map
        device.bench_image = io.mux_select(io.safe_image(), 'MUX2', 1)  # Another phase selected before.
        budget = device.bench_measure('t', ['ac_A'], simulation=True)
        device.cancel_bench()
        settle = io.inputs['ac_A']['settle_ms']
        # MUX change (open, break_ms, close) + DI update + module settle and timeout.
        self.assertGreaterEqual(budget, (1500 + 1500 + io.mux_settle_ms + settle) / 1000 + 3.0)

    def test_sub_board_errors_do_not_concern_the_pc(self):
        # Only the CPU plugged in (real bench 2026-12-06): BoardErr = 127, yet
        # the PC talks to the CPU only and runs the test normally.
        b = self.backend(test='P02')
        self.sim.board_error = 0x7F
        self.run_done(b)
        self.assertEqual(b.session['verdict'], 'PASS')
        b.shutdown()
        self.wait(lambda: b.closed and not b.store.busy)

    def test_status_block_errors_stop_the_run_without_resending(self):
        for setup, text in ((lambda sim: setattr(sim, 'boot_id', sim.boot_id ^ 0x55), 'khởi động lại'),
                            (lambda sim: setattr(sim, 'module_stalled', True), 'không cập nhật'),
                            (lambda sim: setattr(sim, 'module_valid', 0), 'không hợp lệ')):
            with self.subTest(text=text):
                b = self.backend(test='P02')
                setup(self.sim)
                self.run_done(b)
                self.assertEqual(b.session['verdict'], 'ERROR')
                self.assertIn(text, b.attempt['reason'])
                if self.writes:  # Outputs were written before the error: warn about supplies.
                    self.assertIn('NGUỒN CÓ THỂ VẪN ĐÓNG', b.message)
                count = len(self.writes)
                QTest.qWait(200)
                self.assertEqual(len(self.writes), count)  # No automatic safe-state write.
                b.shutdown()
                self.wait(lambda: b.closed and not b.store.busy)

    def test_timeout_in_apply_is_error_without_retry_or_more_writes(self):
        b = self.backend(test='P01', scenario='timeout')
        with patch.object(b.device, '_request_stm32', wraps=b.device._request_stm32) as sent:
            self.run_done(b)
            self.assertEqual(b.session['verdict'], 'ERROR')
            self.assertFalse(b.attempt['cleanup_confirmed'])
            self.assertEqual(b.device.bench_image, {})  # Output state is now unknown.
            count = sent.call_count
            QTest.qWait(300)
            self.assertEqual(sent.call_count, count)

    def test_disconnect_while_measuring_invalidates_samples(self):
        b = self.backend(test='P02', scenario='disconnect')
        self.run_done(b)
        self.assertEqual(b.session['verdict'], 'ERROR')
        self.assertTrue(all(s.quality != 'valid' for s in b.samples.values()))
        self.assertFalse(b.can_start)

    def long_profile(self, tid='P07'):
        profile = deepcopy(load_profile())
        next(t for t in profile.tests if t['id'] == tid)['steps'][0]['wait_ms'] = 600000
        return profile

    def test_stop_while_settling_switches_supplies_off(self):
        b = self.backend(self.long_profile())
        self.held(b)
        b.select_test('P07')
        self.assertTrue(b.start())
        self.wait(lambda: b.phase == 'settling')
        b.stop()
        self.wait(lambda: not b.busy)
        self.assertEqual(b.session['verdict'], 'ABORTED')
        self.assertTrue(b.attempt['cleanup_confirmed'])
        self.assertEqual(self.sim.mod_buf_to_write[POWER], 0)
        self.assertEqual(b.power_established, set())

    def test_pause_keeps_supplies_and_resume_reruns_test(self):
        b = self.backend(self.long_profile())
        self.held(b)
        b.select_test('P07')
        self.assertTrue(b.start())
        self.wait(lambda: b.phase == 'settling')
        self.assertTrue(b.pause())
        self.wait(lambda: b.paused)
        self.assertEqual(b.session['attempts'][-1]['status'], 'PAUSED')
        self.assertEqual(self.sim.mod_buf_to_write[POWER], AC22 | DC)  # CB-17: supplies kept.
        self.assertEqual(self.sim.mod_buf_to_write[MATRIX0], 0)        # Signals released.
        self.assertIn('nguồn vẫn giữ', b.message)
        count = len(self.writes)
        QTest.qWait(300)
        self.assertEqual(len(self.writes), count)
        b.test['steps'][0]['wait_ms'] = 250
        self.assertTrue(b.resume())
        self.wait(lambda: not b.busy, 10000)
        self.assertEqual([a['status'] for a in b.session['attempts'] if a['test_id'] == 'P07'], ['PAUSED', 'PASS'])

    def test_stop_or_disconnect_while_paused_switches_supplies_off(self):
        for action in ('stop', 'disconnect'):
            with self.subTest(action=action):
                b = self.backend(self.long_profile())
                self.held(b)
                b.select_test('P07')
                b.start()
                self.wait(lambda: b.phase == 'settling')
                b.pause()
                self.wait(lambda: b.paused)
                b.stop() if action == 'stop' else b.request_disconnect()
                self.wait(lambda: not b.busy)
                self.assertEqual(b.session['verdict'], 'ABORTED')
                self.assertEqual(self.sim.mod_buf_to_write[POWER], 0)
                if action == 'disconnect':
                    self.wait(lambda: b.connection == 'Chưa kết nối')
                b.shutdown()
                self.wait(lambda: b.closed and not b.store.busy)

    def test_disconnect_and_close_switch_held_supplies_off_first(self):
        b = self.backend()
        self.held(b)
        b.request_disconnect()
        self.wait(lambda: b.connection == 'Chưa kết nối')
        self.assertEqual(self.sim.mod_buf_to_write[POWER], 0)
        b2 = self.backend()
        self.held(b2)
        b2.shutdown()
        self.wait(lambda: b2.closed and not b2.store.busy)
        self.assertEqual(self.sim.mod_buf_to_write[POWER], 0)

    def test_self_test_is_link_only(self):
        b = self.backend(mode=Mode.SELF)
        b.configure(serial_number='')
        self.run_done(b)
        self.assertEqual({a['test_id']: a['status'] for a in b.session['attempts']}, {'D01': 'PASS'})
        self.assertEqual(self.sim.mod_buf_to_write[MODE], 1)
        self.assertEqual(self.sim.mod_buf_to_write[POWER], 0)

    def test_measured_values_stay_visible_after_test_until_new_session(self):
        b = self.backend()
        self.held(b)
        self.assertEqual(b.measurement_history['dc_current']['value'], 1.37)
        self.assertEqual((b.measurement_history['dc_27v']['value'], b.measurement_history['dc_27v']['status']),
                         (1, 'ACK'))
        model = b.signal_model
        row = next(i for i, s in enumerate(model.definitions) if s['id'] == 'dc_current')

        def role(name):
            return model.data(model.index(row), Qt.UserRole + model.fields.index(name) + 1)
        b.samples['dc_current'] = replace(b.samples['dc_current'], quality='stale')
        self.assertEqual((role('display'), role('verdict'), role('live'), role('recorded')),
                         ('1.37', 'PASS', False, True))
        self.assertTrue(b.new_session())
        self.assertEqual(role('display'), '—')

    def test_diagnostic_read_rejected_while_runner_busy(self):
        b = self.backend(test='P02')
        self.assertTrue(b.start())
        with self.assertRaises(ValueError):
            b.request_stm32()
        self.wait(lambda: not b.busy)


if __name__ == '__main__':
    unittest.main()
