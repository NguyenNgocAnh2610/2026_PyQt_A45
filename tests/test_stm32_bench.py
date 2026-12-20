"""Test runner over the two CPU banks: mapping, validation, simulator, runner.

No serial port is opened; the register-level simulator stands in for the MCU
and ``MeterRtuBus`` for the RS485 meters. The map under test is benches/a45
(wiring v2, 2026-12-13): RLPW 11 relays (5 DC supplies, 3 phases × selector
36/22 V + switch), RLMatrix 1–2 with sources on rows (layout in*8+out), the DAC
distributed by RLMUX 1 (MUX), both ADC ranges behind RLMUX 2 (MUX2), CPU OUT6
(DOUT bit 5) and the pulse generator (DataO4), 16 meters read by the PC on its
own RS485 bus and supplies held between tests (hold_registers = Power).

The default matrix layout (sources on columns), a DAC on a matrix input and an
ADC behind a second RLMUX are covered on a small bench folder (``cpu_profile``).
"""
from pathlib import Path
import random
import tempfile
import time
import unittest
from copy import deepcopy
from dataclasses import replace
from unittest.mock import patch

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from src.backend import Backend, absent_value, evaluate
from src.common.hardware_spec import Relay
from src.common.profiles import ProfileError, validate_profile, stm32_io_map
from tests.bench_profiles import load_profile
from src.common.stm32 import CPU_V11
from src.common.testing import Mode, Sample
from src.protocol import UnsupportedSignal, decode_int16, encode_int16, rtu_adu, rtu_request_pdu, split_rtu_adu
from src.simulator import MeterRtuBus, Stm32Simulator

W, R = CPU_V11.write_index, CPU_V11.read_index
MODE, DAC, DOUT, MUX, MUX2, POWER = W('Mode'), W('DAC_val'), W('DOUT'), W('MUX'), W('MUX2'), W('Power')
DATAO4, MATRIX0, MATRIX1, MATRIX2 = W('DataO4'), W('Matrix0'), W('Matrix1'), W('Matrix2_0')
SEL36 = 1 << 5 | 1 << 7 | 1 << 9      # RL6, RL8, RL10: selector on 36 V.
ON = 1 << 6 | 1 << 8 | 1 << 10        # RL7, RL9, RL11: three phases switched on.
AC36, AC22 = SEL36 | ON, ON           # 0x07E0, 0x0540.
DC = 0b11111                          # RL1–RL5: +15, +27, −15, −10.24, +5 V.
MUX_IDLE = 31 << 8 | 31
DC_ON = [{'signal': s, 'value': 1} for s in ('dc_15v_pos', 'dc_27v', 'dc_15v_neg', 'dc_10v24_neg', 'dc_5v')]
SUPPLIES = [{'signal': 'ac_on', 'value': 1}] + DC_ON
# Never written by the runner: Null, encoder DataO1/DataO2, SSI DataO3, CDT, DataT.
FORBIDDEN = {0, W('DataO1'), W('DataO2'), W('DataO3'), W('CDT')} | set(range(W('DataT0'), W('DataT9') + 1))


def io_map(profile=None):
    return stm32_io_map(profile or load_profile())


def dac_code(volts, profile=None):
    """Mã DAC theo scale/offset khai báo (hiệu chuẩn trong hardware.py thay đổi được, test không ghi cứng)."""
    dac = (profile or load_profile()).hardware['stm32_io']['dac']
    return round((volts - dac['offset']) / dac['scale'])


def dac_volts(code, profile=None):
    dac = (profile or load_profile()).hardware['stm32_io']['dac']
    return round(dac['offset'] + dac['scale'] * code, 9)


def without_board(index, label):
    profile = deepcopy(load_profile())
    board = profile.hardware['stm32_io']['matrix_boards'][index]
    board.update(status='unsupported', reason=f'{label} chưa lắp.')
    validate_profile(profile)
    return profile


def fast(profile=None):
    """A45 with short CPU-loop waits: the logic under test, not the 1.5 s bench timings."""
    profile = deepcopy(profile or load_profile())
    profile.hardware['stm32_io'].update(di_update_ms=150, break_ms=150, selector_break_ms=100)
    validate_profile(profile)
    return profile


# Bench folder with a DAC on a matrix input, the default matrix layout (sources
# on columns) and ADC pins behind two RLMUX boards.
CPU_HARDWARE = '''
from src.common.hardware_spec import Adc, Bench, Dac, Link, Matrix, MuxLayout, Relay, Source, Status

HARDWARE = Bench(
    id='cpu_demo', name='CPU DEMO', subtitle='DEMO', connector='J2', slave=11,
    di_update_ms=100, break_ms=100, mux_registers=('MUX', 'MUX2'),
    mux_layout=MuxLayout(banks=2, bank_bits=8, channels=32, idle_channel=31),
    statuses=(Status('ready', 'Sẵn sàng'),),
    measures=(),
    adcs=(Adc(5, 'ADC3_val', mux=0), Adc(6, 'ADC4_val', mux=0, mux_register='MUX2'),
          Adc(8, 'ADC4_val', mux=1, mux_register='MUX2')),
    relays=(Relay('supply', 'Cấp nguồn', bits=0),),
    link=Link('link', 'Truyền thông'),
    matrix_boards=(Matrix(6, 'Bo mức', ('Matrix0', 'Matrix1'), inputs={1: 'P3V', 2: 'DAC'}, outputs={1: 7}),),
    sources={'P3V': Source('+3 V', 3), 'DAC': Source('DAC', dac=True)},
    dac=Dac(scale=0.00155, min=-1.5, max=1.5, count_min=-1000, count_max=1000),
)
'''
CPU_TESTS = '''
schema_version: 1
target: {id: load, name: Tải demo}
defaults:
  test: {preparation: none, cleanup: safe_state, independence: mock_only}
  step: {capability: stimulate_measure, wait_ms: 0}
sequences:
  none: {basis: Không thao tác.}
  safe_state: {basis: Trạng thái an toàn.}
diagnostics:
  - {id: health, name: Truyền thông, group: Tự kiểm tra, source: Demo, preparation: none, cleanup: safe_state,
     independence: mock_only, steps: [{title: Đọc FC03, capability: diagnose, check: [[link, 1, 0]]}]}
tests:
  - id: T1
    name: Cấp nguồn
    group: Nguồn
    source: Demo
    steps:
      - title: Cấp nguồn, đo áp hai chân qua RLMUX 2
        set: {supply: 1}
        check: [[j2_6, 22, 1], [j2_8, 22, 1]]
  - id: T2
    name: Mức DAC
    group: Nguồn
    source: Demo
    steps:
      - title: DAC 0.5 V vào chân 7
        set: {set_7: 0.5}
        check: [[j2_5, 1, 0.1]]
'''
CPU_MOCK = '''
schema_version: 1
stm32_timing: {loop_ms: 20}
stm32_cases:
  - {when: {supply: 1}, measure: {j2_6: 22, j2_8: 21.9}}
  - {when: {set_7: 0.5}, measure: {j2_5: 1}}
'''


def cpu_profile():
    with tempfile.TemporaryDirectory() as folder:
        for name, content in (('hardware.py', CPU_HARDWARE), ('tests.yaml', CPU_TESTS),
                              ('mock.yaml', CPU_MOCK)):
            Path(folder, name).write_text(content, encoding='utf-8')
        return load_profile(folder)


class Stm32IoMapTests(unittest.TestCase):
    def test_matrix_rows_are_sources_and_pins_are_columns(self):
        io = io_map()
        safe = io.safe_image()
        commands = io.apply(safe, [{'signal': 'set_12', 'value': 0}, {'signal': 'set_13', 'value': 0},
                                   {'signal': 'set_15', 'value': 0}, {'signal': 'set_23', 'value': 0}])
        self.assertEqual(commands[MATRIX0], 0b1111)  # Row 1 (GND) × columns 1–4.
        self.assertEqual(commands[MODE], 1)
        pulse = io.apply(safe, [{'signal': 'pulse_10khz', 'value': 1}, {'signal': 'set_43', 'value': 4.5},
                                {'signal': 'set_44', 'value': 4.5}])
        self.assertEqual((pulse[MATRIX0], pulse[DATAO4]), (0x3000, 0xA710))  # Row 2 × columns 5–6; 10 kHz.
        cx3 = io.apply(safe, [{'signal': 'out6_5v', 'value': 1}, {'signal': 'set_13', 'value': 5}])
        self.assertEqual((cx3[MATRIX1], cx3[DOUT], cx3[MATRIX0]), (0x0002, 0x0020, 0))  # Row 3 × column 2.
        ground = io.apply(safe, [{'signal': f'set_{pin}', 'value': 0} for pin in (40, 41, 42)])
        self.assertEqual(ground[W('Matrix2_0')], 0x0007)  # RLMatrix 2: row 1 × columns 1–3.
        self.assertEqual(io.inverse(cx3), {'out6_5v': 1, 'set_13': 5})
        self.assertEqual(io.apply(commands, [{'signal': 'set_13', 'value': None}])[MATRIX0], 0b1101)
        bad = [[{'signal': 'set_43', 'value': 4.5}],                                    # Pulse generator off.
               [{'signal': 'set_13', 'value': 5}],                                      # CPU OUT6 off.
               [{'signal': 'set_12', 'value': 3}],                                      # No source, no DAC route.
               [{'signal': 'set_40', 'value': 3.5}],                                    # Outside the DAC range.
               [{'signal': 'dc_12v_pos', 'value': 1}],                                  # Not switched.
               [{'signal': 'missing', 'value': 1}]]
        for actions in bad:
            with self.subTest(actions=actions), self.assertRaises(ValueError):
                io.apply(safe, actions)
        with self.assertRaises(ValueError):  # Generator switched off while still connected.
            io.apply(pulse, [{'signal': 'pulse_10khz', 'value': 0}])
        unsupported = io_map(without_board(0, 'RLMatrix 1'))
        with self.assertRaises(UnsupportedSignal):
            unsupported.apply(unsupported.safe_image(), [{'signal': 'set_43', 'value': 4.5}])

    def test_dac_reaches_one_pin_at_a_time_through_rlmux1(self):
        io = io_map()
        safe = io.safe_image()
        small = io.apply(safe, [{'signal': 'set_40', 'value': 0.5}])
        self.assertEqual((small[MUX], decode_int16(small[DAC])), (31 << 8 | 4, dac_code(0.5)))  # Channel 4.
        self.assertEqual(io.inverse(small), {'set_40': dac_volts(dac_code(0.5))})
        for pin, channel in ((22, 0), (32, 2), (41, 6), (42, 8), (53, 10), (54, 12)):
            image = io.apply(safe, [{'signal': f'set_{pin}', 'value': -3}])
            self.assertEqual((image[MUX], decode_int16(image[DAC])), (31 << 8 | channel, dac_code(-3)))
        grounded = io.apply(safe, [{'signal': 'set_40', 'value': 0}])
        self.assertEqual((grounded[MATRIX2], grounded[MUX]), (1, MUX_IDLE))  # 0 V = RLMatrix 2 ground.
        driven = io.apply(grounded, [{'signal': 'set_40', 'value': 0.4}])
        self.assertEqual((driven[MATRIX2], driven[MUX]), (0, 31 << 8 | 4))  # Ground released first.
        self.assertEqual([p[MATRIX2] for p in io.phases(grounded, driven)], [0, 0])
        self.assertEqual([p[MUX] for p in io.phases(grounded, driven)], [MUX_IDLE, 31 << 8 | 4])
        self.assertEqual(io.apply(driven, [{'signal': 'set_40', 'value': None}])[MUX], MUX_IDLE)
        with self.assertRaises(ValueError):  # The DAC already drives 53XP1.
            io.apply(safe, [{'signal': 'set_53', 'value': 3}, {'signal': 'set_54', 'value': 3}])
        on_53 = io.apply(safe, [{'signal': 'set_53', 'value': 3}])
        moved = io.apply(on_53, [{'signal': 'set_53', 'value': None}, {'signal': 'set_54', 'value': 3}])
        self.assertEqual([p[MUX] for p in io.phases(on_53, moved)], [MUX_IDLE, 31 << 8 | 12])  # Break first.
        same_pin = io.apply(on_53, [{'signal': 'set_53', 'value': -3}])
        self.assertEqual(io.phases(on_53, same_pin), [same_pin])  # Level change only: one write.
        measuring = io.mux_select(on_53, 'MUX2', 31 << 8 | 10)
        self.assertEqual((measuring[MUX], measuring[MUX2]), (31 << 8 | 10, 31 << 8 | 10))  # DAC route kept.
        self.assertEqual(io.mux_select(on_53, 'MUX', 31 << 8 | 0)[MUX], 31 << 8 | 10)  # Never re-routes the DAC.

    def test_level_selector_changes_only_while_its_switch_is_open(self):
        io = io_map()
        safe = io.safe_image()
        on36 = io.apply(safe, [{'signal': 'ac_36v', 'value': 1}, {'signal': 'ac_on', 'value': 1}])
        self.assertEqual(on36[POWER], AC36)
        self.assertEqual([p[POWER] for p in io.phases(safe, on36)], [SEL36, AC36])
        on22 = io.apply(on36, [{'signal': 'ac_36v', 'value': 0}])
        self.assertEqual(on22[POWER], AC22)
        self.assertEqual([p[POWER] for p in io.phases(on36, on22)], [SEL36, 0, AC22])  # Open, select, close.
        self.assertEqual([p[POWER] for p in io.phases(on22, on36)], [0, SEL36, AC36])
        self.assertEqual([p[POWER] for p in io.phases(on36, safe)], [SEL36, 0])
        self.assertEqual([p[POWER] for p in io.phases(on22, safe)], [0])  # Pure opening: one write.
        powered = io.apply(on22, DC_ON)
        self.assertEqual([p[POWER] for p in io.phases(on22, powered)], [AC22 | DC])
        partial = dict(on36)
        partial[POWER] = 1 << 5
        self.assertIsNone(io.inverse(partial)['ac_36v'])  # One phase missing: abnormal.
        used = {point for entry in io.outputs.values() for point in io.points(entry)}
        self.assertNotIn(('Power', 11), used)  # RL12 left free.
        self.assertFalse({r for r, _ in used} & {'SW01', 'SW02'})

    def test_writes_are_contiguous_runs_and_signal_safe_keeps_supplies(self):
        io = io_map()
        safe = io.safe_image()
        self.assertEqual(io.writes(None, safe), [(MODE, [1, 2]), (DAC, [0, 0]), (MUX, [MUX_IDLE, MUX_IDLE]),
                                                 (POWER, [0]), (DATAO4, [0]), (MATRIX0, [0] * 4)])
        powered = io.apply(safe, SUPPLIES + [{'signal': 'set_40', 'value': 3}])
        self.assertEqual(io.writes(safe, powered), [(DAC, [dac_code(3)]), (MUX, [31 << 8 | 4]), (POWER, [AC22 | DC])])
        signal_safe = io.signal_safe_image(powered)
        self.assertEqual((signal_safe[POWER], signal_safe[MUX], signal_safe[DAC]), (AC22 | DC, MUX_IDLE, 0))
        self.assertEqual(io.signal_safe_image({}), safe)  # Unknown DO state: full safe state.
        self.assertTrue(io.held(powered))
        self.assertFalse(io.held(safe))
        self.assertTrue(io.held({}))  # Unknown counts as possibly powered.
        touched = {a + i for a, words in io.writes(None, safe) for i in range(len(words))}
        self.assertFalse(touched & FORBIDDEN)

    def test_groups_per_adc_range_and_meter_inputs(self):
        io = io_map()
        self.assertEqual(io.groups(['xp1_50', 'xp1_37', 'xp1_34', 'ready']), [
            (('MUX2', 31 << 8 | 10), ['xp1_50']),     # RLMUX 2, tree 1 channel 10 → ADC0 (large range).
            (('MUX2', 2 << 8 | 31), ['xp1_37']),      # RLMUX 2, tree 2 channel 2 → ADC1 (small range).
            (('MUX2', 0 << 8 | 31), ['xp1_34']),
            (None, ['ready'])])
        self.assertEqual(io.meters(['ac_u_a', 'xp1_14', 'meter_link', 'hz_A']), ['ac_u_a', 'meter_link'])
        for signals in (['ac_u_a'], ['hz_A']):
            with self.subTest(signals=signals), self.assertRaises(ValueError):
                io.groups(signals)  # Meters: PC RS485 bus; frequency: operator.
        self.assertEqual(len(io.meter_addresses()), 16)
        self.assertEqual(io.meter_addresses()['dc_i_p5'], 55)
        self.assertEqual(io.bad_mux_channel(MUX2, [32]), (32, 32))
        self.assertIsNone(io.bad_mux_channel(MUX, [MUX_IDLE, MUX_IDLE]))

    def test_decode_adc_and_meter_registers(self):
        io = io_map()
        words = [0] * CPU_V11.read_count
        words[R('ADC0_val')] = encode_int16(-850)
        words[R('ADC1_val')] = 19
        self.assertEqual(io.decode(words, 'xp1_50'), -8.5)
        self.assertEqual(io.decode(words, 'xp1_37'), 0.19)
        self.assertEqual(io.meter_value('dc_u_n15', encode_int16(-1500)), -15.0)
        self.assertEqual(io.meter_value('ac_i_a', 300), 3.0)
        self.assertEqual(io.encode_meter('dc_u_n10', -10.24), encode_int16(-1024))
        self.assertEqual(io.encode_meter('ac_u_a', 400.0), 32767)  # Saturates like the int16 register.


class MeterBusTests(unittest.TestCase):
    def setUp(self):
        p = load_profile()
        self.io = stm32_io_map(p)
        self.sim = Stm32Simulator(slave=11, io_map=self.io, cases=p.fixtures['stm32_cases'])
        self.bus = MeterRtuBus(self.sim, self.io)

    def ask(self, slave, pdu):
        return self.bus.handle(rtu_adu(slave, pdu))

    def test_each_meter_answers_its_own_address_with_register_14(self):
        image = self.io.apply(self.io.safe_image(), DC_ON)
        for address, words in self.io.writes(None, image):
            self.sim.write(11, address, words)
        reply = self.ask(43, rtu_request_pdu(3, 14, count=1))
        self.assertEqual(split_rtu_adu(reply), (43, bytes([3, 2]) + encode_int16(-1500).to_bytes(2, 'big')))
        self.assertEqual(split_rtu_adu(self.ask(21, rtu_request_pdu(3, 14, count=1)))[1], bytes([3, 2, 0, 0]))
        self.assertEqual(rtu_adu(0x15, rtu_request_pdu(3, 14, count=1)).hex(' '), '15 03 00 0e 00 01 e6 dd')

    def test_unknown_silent_and_wrong_requests(self):
        self.assertIsNone(self.ask(60, rtu_request_pdu(3, 14, count=1)))       # No meter at 60.
        self.bus.silent.add(44)
        self.assertIsNone(self.ask(44, rtu_request_pdu(3, 14, count=1)))       # Unplugged module.
        self.assertEqual(split_rtu_adu(self.ask(45, rtu_request_pdu(3, 15, count=1)))[1], bytes([0x83, 2]))
        self.assertEqual(split_rtu_adu(self.ask(45, rtu_request_pdu(6, 4, [9])))[1], bytes([0x86, 1]))
        self.assertIsNone(self.bus.handle(b'\x2d\x03\x00\x0e\x00\x01\x00\x00'))  # Bad CRC.


class Stm32ProfileValidationTests(unittest.TestCase):
    def test_a45_profile_holds_supplies_and_is_verified(self):
        p = load_profile()
        io = p.hardware['stm32_io']
        self.assertEqual(p.hardware['cpu_map'], 'CPUv1.1')
        self.assertFalse(p.hardware['production_ready'])
        statuses = {e['status'] for e in list(io['outputs'].values()) + list(io['inputs'].values())
                    + io['matrix_boards'] + [io['dac'], io['dac_mux']]}
        self.assertEqual(statuses - {'unsupported'}, {'verified'})  # User decision.
        self.assertEqual(io['hold_registers'], ['Power'])
        self.assertEqual(io['hmi_forced_bits'], {})  # HMI removed from the CPU firmware (user, 2026-12-12).
        self.assertEqual(io['selectors'], [['ac_36v', 'ac_on']])
        self.assertEqual(p.hardware['meter_bus'], dict(baudrate=115200, parity='N', stop_bits=1, timeout_ms=500,
                                                       rounds=3))
        self.assertEqual([t['power'] for t in p.tests[:3]], ['establish', 'establish', 'require'])
        self.assertTrue(all(t['power'] == 'require' for t in p.tests[2:]))
        self.assertEqual({t['id'] for t in p.tests if t['preparation'] == 'section_v'},
                         {f'P{i}' for i in range(20, 25)})
        self.assertEqual([d['id'] for d in p.diagnostics], ['D01', 'D02'])
        self.assertEqual(p.tests[0]['steps'][0]['meter'], {'settle_ms': 0, 'window_ms': 3000, 'reduce': 'max'})

    def test_invalid_maps_and_plans_are_rejected(self):
        def io(p):
            return p.hardware['stm32_io']
        mutations = [
            lambda p: p.hardware.update(cpu_map='CPUv9'),
            lambda p: p.system['signals'][0].update(decimals=True),                   # bool is not a count.
            lambda p: io(p)['outputs']['dc_27v'].update(register='DataO1'),           # Encoder command.
            lambda p: io(p)['outputs']['dc_15v_pos'].update(bit=1),                   # Same bit as dc_27v.
            lambda p: io(p)['outputs']['dc_15v_pos'].update(bit=True),                # bool is not a bit number.
            lambda p: io(p).update(hmi_forced_bits={'Power': [7]}),                   # A firmware forcing RL8.
            lambda p: io(p)['outputs']['ac_on'].update(bit=3),                        # Both bit and bits.
            lambda p: io(p)['safe_state'].update(CDT=0),
            lambda p: io(p)['safe_state'].update(MUX2=0),                             # Selects channel 0.
            lambda p: io(p)['safe_state'].pop('MUX'),
            lambda p: io(p).update(hold_registers=['CDT']),
            lambda p: io(p)['matrix_boards'][0]['outputs'].update({'7': 'set_40'}),   # Pin on two boards.
            lambda p: io(p)['matrix_boards'][0].update(layout='diag'),
            lambda p: io(p)['sources']['PULSE'].update(enable='set_12'),              # Not a bit output.
            lambda p: io(p)['dac_mux']['pins'].update(set_54=10),                     # Same channel as 53.
            lambda p: io(p)['dac_mux']['pins'].update(set_54=31),                     # Idle channel.
            lambda p: io(p)['dac_mux'].update(register='MUX2'),                       # The measuring tree.
            lambda p: io(p)['dac_mux']['pins'].update(dc_27v=14),                     # A relay output.
            lambda p: io(p).update(selectors=[['ac_36v', 'set_12']]),
            lambda p: io(p)['inputs']['xp1_49'].update(mux=40),
            lambda p: io(p)['inputs']['xp1_49'].update(mux=10),                       # Same channel as xp1_50.
            lambda p: io(p)['inputs']['xp1_49'].update(mux=31),
            lambda p: io(p)['inputs']['xp1_49'].update(mux_register='MUX9'),
            lambda p: io(p)['inputs']['ac_u_b'].update(address=21),                   # Same address as ac_u_a.
            lambda p: io(p)['inputs']['ac_u_b'].update(address=0),
            lambda p: io(p)['inputs']['ac_u_b'].update(signed='yes'),
            lambda p: p.hardware.pop('meter_bus'),
            lambda p: p.hardware['meter_bus'].update(baudrate=9601),
            lambda p: io(p)['inputs']['xp1_14'].update(kind='loop_probe'),            # Removed (D02 of 2026-12-06).
            lambda p: io(p)['session'].update(Mode=0),
            lambda p: io(p)['inputs'].pop('xp1_50'),
            lambda p: p.tests[3]['steps'][0]['actions'][0].update(value=9),
            lambda p: p.tests[0]['steps'][0]['meter'].update(reduce='median'),
            lambda p: p.tests[0]['steps'][0]['meter'].update(rounds=0),
            lambda p: p.tests[0]['steps'][0]['meter'].update(window=1),
            lambda p: p.tests[9]['steps'][0]['actions'].pop(0),                       # Pulse without its generator.
            lambda p: p.tests[2]['steps'][0].update(checks=[]),
            lambda p: p.tests[5].update(power='always'),
            lambda p: p.tests[2].update(preparation='missing'),
            lambda p: p.fixtures['stm32_cases'][0]['measure'].update(nope=1),
        ]
        for index, mutation in enumerate(mutations):
            p = deepcopy(load_profile())
            mutation(p)
            with self.subTest(index=index), self.assertRaises(ProfileError):
                validate_profile(p)

    def test_relay_bits_declaration(self):
        self.assertEqual(Relay('r', 'R', bits=6).entry()['bit'], 6)
        self.assertEqual(Relay('r', 'R', bits=(0, 1, 2)).entry()['bits'], [0, 1, 2])
        # A typo bits=True stays a bool, so validate_profile refuses it instead of reading bit 1.
        self.assertIs(Relay('r', 'R', bits=True).entry()['bit'], True)


class CpuBenchFolderTests(unittest.TestCase):
    """Default matrix layout, DAC on a matrix input and a second RLMUX, on a
    bench folder (``cpu_profile``)."""

    def test_matrix_columns_dac_input_and_mux_groups(self):
        p = cpu_profile()
        io = stm32_io_map(p)
        image = io.apply(io.safe_image(), [{'signal': 'set_7', 'value': 3}])
        self.assertEqual(image[MATRIX0], 1 << 0)  # Output 1 ← input 1.
        small = io.apply(image, [{'signal': 'set_7', 'value': 0.5}])
        self.assertEqual((small[MATRIX0], decode_int16(small[DAC])), (1 << 1, 323))  # DAC input.
        self.assertEqual(io.groups(['j2_8', 'j2_5', 'j2_6']), [
            (('MUX2', 31 << 8 | 1), ['j2_8']), (('MUX', 31 << 8 | 0), ['j2_5']), (('MUX2', 31 << 8 | 0), ['j2_6'])])
        words = [0] * CPU_V11.read_count
        words[R('ADC4_val')] = 2215
        self.assertEqual(io.decode(words, 'j2_8'), 22.15)

    def test_removed_cpu_meter_block_is_reserved_and_kind_module_is_refused(self):
        # 2026-12-14: DI 13–19 (I_AC…Cnt_U_AC) removed from the CPU; addresses kept.
        self.assertEqual([CPU_V11.read_index(f'Reserved{i}') for i in (13, 19)], [13, 19])
        self.assertFalse(CPU_V11.has_read('MeasValid'))
        p = cpu_profile()
        p.hardware['stm32_io']['inputs']['j2_5'].update(kind='module', counter='Reserved17', valid_bit=0)
        with self.assertRaisesRegex(ValueError, 'adc'):
            validate_profile(p)

    def test_simulated_adc_follows_rlmux2_channel_and_scaled_time(self):
        p = cpu_profile()
        io = stm32_io_map(p)
        now = [100.0]
        cases = [{'when': {'supply': 1}, 'measure': {'j2_6': 3, 'j2_8': 21.9}},
                 {'when': {'supply': 1}, 'measure': {'j2_6': 1.7}, 'after_ms': 60000}]
        sim = Stm32Simulator(slave=11, io_map=io, cases=cases, clock=lambda: now[0])
        sim.time_scale = 60
        supplied = io.apply(io.safe_image(), [{'signal': 'supply', 'value': 1}])
        for address, words in io.writes(None, io.mux_select(supplied, 'MUX2', 31 << 8 | 1)):
            sim.write(11, address, words)
        self.assertEqual(sim.read(11)[R('ADC4_val') - 1], 2190)  # Channel 1: j2_8.
        for address, words in io.writes(None, io.mux_select(supplied, 'MUX2', 31 << 8 | 0)):
            sim.write(11, address, words)
        self.assertEqual(sim.read(11)[R('ADC4_val') - 1], 300)  # Channel 0: j2_6.
        now[0] += 120 / 60
        self.assertEqual(sim.read(11)[R('ADC4_val') - 1], 170)


class EvaluateTests(unittest.TestCase):
    def test_absolute_and_default_quality(self):
        check = {'nominal': 8.5, 'tolerance': 0.2, 'absolute': True}
        self.assertEqual(evaluate(check, Sample(-8.45, 10, 'valid'), 10, 1000)[0], 'PASS')
        self.assertEqual(evaluate(check, Sample(8.0, 10, 'valid'), 10, 1000)[0], 'FAIL')
        self.assertEqual(evaluate({'nominal': 8.5, 'tolerance': 0.2}, Sample(-8.5, 10, 'valid'), 10, 1000)[0], 'FAIL')
        self.assertEqual(evaluate({'nominal': 1000, 'tolerance': 50}, Sample(1000, 10, 'default'), 10, 1000)[0], 'PASS')
        self.assertEqual(evaluate({'nominal': 1000, 'tolerance': 50}, Sample(1000, 10, 'stale'), 10, 1000)[0], 'ERROR')


class RunnerBase(unittest.TestCase):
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
        b = Backend(profile or fast(), storage_dir=self.temp.name)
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

    def word_writes(self, address, timed=False):
        rows = [(values[address - start], at) for start, values, at in self.writes
                if start <= address < start + len(values)]
        return rows if timed else [v for v, _ in rows]

    def run_done(self, b, timeout=20000):
        self.assertTrue(b.start())
        self.wait(lambda: not b.busy, timeout)
        self.wait(lambda: not b.store.busy)

    def run_test(self, b, tid, timeout=20000):
        b.select_test(tid)
        self.run_done(b, timeout)
        return b.attempt

    def held(self, b):
        for tid in ('P01', 'P02'):
            self.assertEqual(self.run_test(b, tid, 30000)['status'], 'PASS')


class Stm32RunnerTests(RunnerBase):
    def test_require_test_is_blocked_without_supplies_and_sends_nothing(self):
        b = self.backend(test='P07')
        self.run_done(b)
        self.assertEqual(b.attempt['status'], 'BLOCKED')
        self.assertIn('P01, P02', b.attempt['reason'])
        self.assertEqual(self.writes, [])

    def test_manual_p01_p02_then_p07_keeps_supplies_between_tests(self):
        b = self.backend()
        self.assertEqual(self.run_test(b, 'P01', 30000)['status'], 'PASS')
        self.assertEqual(self.sim.mod_buf_to_write[POWER], AC22)  # 22 V kept after P01.
        self.assertEqual(b.power_established, {'P01'})
        self.assertEqual(self.run_test(b, 'P02')['status'], 'PASS')
        self.assertEqual(self.sim.mod_buf_to_write[POWER], AC22 | DC)
        rows = {m['signal']: m for m in b.attempt['measurements']}
        self.assertEqual((rows['dc_u_n15']['value'], rows['dc_u_n15']['status']), (-15, 'PASS'))
        self.assertEqual((rows['dc_i_n10']['value'], rows['dc_i_n10']['status']), (-1.37, 'PASS'))  # |I| compared.
        self.assertEqual(len(rows), 10)
        self.assertTrue(b.power_ready)
        count, powers = len(self.writes), len(self.word_writes(POWER))
        attempt = self.run_test(b, 'P07')
        self.assertEqual(attempt['status'], 'PASS')
        self.assertEqual(len(self.word_writes(POWER)), powers)  # P07 never touches the supply word.
        self.assertEqual(self.sim.mod_buf_to_write[POWER], AC22 | DC)  # Still held after the manual test.
        self.assertEqual(self.sim.mod_buf_to_write[MUX], MUX_IDLE)  # DAC route released.
        self.assertNotIn((MODE, [1, 2]), self.sent()[count:])  # No full safe rewrite between held tests.
        self.assertEqual(dict(b.power_status)['Lệnh nguồn DC +27 V (XP1-4)'], 'BẬT')
        self.assertTrue(b.can_power_off)
        self.assertTrue(b.power_off())
        self.wait(lambda: b.bench_token is None)
        self.assertEqual(self.sim.mod_buf_to_write[POWER], 0)
        self.assertEqual(b.power_established, set())
        self.assertEqual(dict(b.power_status)['Lệnh nguồn DC +27 V (XP1-4)'], 'TẮT')

    def test_auto_runs_all_24_tests_and_switches_supplies_off_at_the_end(self):
        b = self.backend(mode=Mode.AUTO)
        self.run_done(b, 120000)
        statuses = {a['test_id']: a['status'] for a in b.session['attempts']}
        self.assertEqual(statuses, {f'P{i:02}': 'PASS' for i in range(1, 25)})
        self.assertEqual(b.session['verdict'], 'PASS')
        self.assertTrue(b.session['defaults_used'])  # Frequencies were left empty.
        powers = self.word_writes(POWER)
        self.assertEqual(powers, [0, SEL36, AC36, SEL36, 0, AC22, AC22 | DC, 0])
        self.assertEqual(self.sim.mod_buf_to_write[POWER], 0)
        touched = {a + i for a, words in self.sent() for i in range(len(words))}
        self.assertFalse(touched & FORBIDDEN)
        self.assertEqual(self.sim.mod_buf_to_write[DATAO4], 0)

    def test_p01_inrush_window_takes_the_maximum_and_switches_36_to_22_v_safely(self):
        profile = fast()
        # Inrush 3 A during the first simulated 60 s (1 s at ×60), then 2 A.
        profile.fixtures['stm32_cases'][0:0] = [
            {'when': {'ac_on': 1, 'ac_36v': 1}, 'measure': {'ac_i_a': 2, 'ac_i_b': 2, 'ac_i_c': 2}, 'after_ms': 60000}]
        validate_profile(profile)
        self.manual_values = {'hz_A': 1001.0, 'hz_B': 1100.0}  # hz_C left empty.
        b = self.backend(profile, test='P01')
        frames = b.device.meter_line.frames
        self.run_done(b, 30000)
        rows = {(m['step_id'], m['signal']): m for m in b.attempt['measurements']}
        self.assertEqual((rows['S01', 'ac_i_a']['value'], rows['S01', 'ac_i_a']['status']), (3, 'PASS'))
        self.assertGreater(b.device.meter_line.frames - frames, 3 * 3)  # Several rounds in the 3 s window.
        self.assertEqual([rows['S02', f'ac_u_{p}']['value'] for p in 'abc'], [36, 36, 36])
        self.assertEqual([rows['S04', f'ac_u_{p}']['value'] for p in 'abc'], [22, 22, 22])
        self.assertEqual(rows['S04', 'hz_B']['status'], 'FAIL')
        self.assertEqual((rows['S04', 'hz_C']['value'], rows['S04', 'hz_C']['quality']), (1000, 'default'))
        self.assertEqual(b.attempt['status'], 'FAIL')
        power = self.word_writes(POWER, timed=True)
        self.assertEqual([v for v, _ in power], [0, SEL36, AC36, SEL36, 0, AC22, 0])  # Supply test FAIL: all off.
        for (before, _), (after, _) in zip(power, power[1:]):
            if (before ^ after) & SEL36:  # The selector only moves with every switch open.
                self.assertFalse((before | after) & ON, (hex(before), hex(after)))
        # 36 → 22 V: open, wait selector_break_ms, change the selector, wait, close.
        times = [at for _, at in power[2:6]]
        self.assertTrue(all(t1 - t0 >= 0.1 for t0, t1 in zip(times[1:], times[2:])), times)

    def test_selector_change_alone_uses_the_shorter_selector_wait(self):
        # User 2026-12-15: the 36 ↔ 22 V change waits selector_break_ms
        # (A45 500 ms) between its writes; any other relay change keeps break_ms.
        io = stm32_io_map(load_profile())
        self.assertEqual((io.break_ms, io.selector_break_ms), (1500, 500))
        safe = io.safe_image()
        at36 = io.apply(safe, [{'signal': 'ac_36v', 'value': 1}, {'signal': 'ac_on', 'value': 1}])
        at22 = io.apply(at36, [{'signal': 'ac_36v', 'value': 0}])
        self.assertEqual(len(io.phases(at36, at22)), 3)
        self.assertEqual(io.break_wait(at36, at22), 500)
        self.assertEqual(io.break_wait(safe, at36), 500)
        with_dc = io.apply(at36, [{'signal': 'ac_36v', 'value': 0}, {'signal': 'dc_27v', 'value': 1}])
        self.assertEqual(io.break_wait(at36, with_dc), 1500)
        self.assertEqual(io.break_wait(None, at22), 1500)

    def test_power_test_fail_stops_the_whole_run(self):
        b = self.backend(mode=Mode.AUTO, scenario='fail')
        self.run_done(b)
        self.assertEqual([(a['test_id'], a['status']) for a in b.session['attempts']], [('P01', 'FAIL')])
        self.assertEqual(b.session['stopped_by'], 'P01')
        self.assertEqual(self.sim.mod_buf_to_write[POWER], 0)
        self.assertIn('Dừng cả lượt', b.message)

    def test_fail_scenario_gives_fail_not_pass(self):
        b = self.backend()
        self.held(b)
        b.configure(scenario='fail')
        self.sim.fail_signal = 'xp1_50'
        self.assertEqual(self.run_test(b, 'P07')['status'], 'FAIL')
        self.assertEqual(self.sim.mod_buf_to_write[POWER], AC22 | DC)  # A signal FAIL keeps supplies.

    def test_unsupported_board_blocks_test_and_sends_nothing(self):
        b = self.backend(fast(without_board(0, 'RLMatrix 1')))
        self.held(b)
        count = len(self.writes)
        self.assertEqual(self.run_test(b, 'P10')['status'], 'BLOCKED')
        self.assertIn('RLMatrix 1', b.attempt['reason'])
        self.assertEqual(len(self.writes), count)

    def test_pulse_and_logic_sources_are_enabled_with_their_pins_and_released_after(self):
        b = self.backend()
        self.held(b)
        self.assertEqual(self.run_test(b, 'P10')['status'], 'PASS')
        self.assertIn(0xA710, self.word_writes(DATAO4))
        self.assertIn(0x3000, self.word_writes(MATRIX0))
        self.assertEqual((self.sim.mod_buf_to_write[DATAO4], self.sim.mod_buf_to_write[MATRIX0]), (0, 0))
        count = len(self.writes)
        self.assertEqual(self.run_test(b, 'P24')['status'], 'PASS')
        self.assertIn(0x0020, self.word_writes(DOUT))
        self.assertIn(0x0002, self.word_writes(MATRIX1))
        self.assertIn(0x0007, self.word_writes(MATRIX2))  # Section V ground on 40/41/42.
        self.assertEqual([self.sim.mod_buf_to_write[a] for a in (DOUT, MATRIX1, MATRIX2)], [0, 0, 0])
        self.assertEqual(self.sim.mod_buf_to_write[POWER], AC22 | DC)
        self.assertGreater(len(self.writes), count)

    def test_dac_moves_between_pins_through_the_idle_channel(self):
        b = self.backend()
        self.held(b)
        self.assertEqual(self.run_test(b, 'P22')['status'], 'PASS')
        mux = self.word_writes(MUX)
        start = mux.index(31 << 8 | 10)
        self.assertEqual(mux[start:start + 3], [31 << 8 | 10, MUX_IDLE, 31 << 8 | 12])  # 53XP1 → idle → 54XP1.

    def test_meter_that_does_not_answer_is_named_and_gives_error(self):
        b = self.backend()
        self.assertEqual(self.run_test(b, 'P01', 30000)['status'], 'PASS')
        b.device.meter_line.slave.silent.add(44)
        attempt = self.run_test(b, 'P02')
        self.assertEqual(attempt['status'], 'ERROR')
        self.assertIn('dc_u_n10', attempt['reason'])
        self.assertIn('địa chỉ 44', attempt['reason'])

    def test_watchdog_budget_covers_slow_real_bench_timings(self):
        # Real bench 2026-12-06: only the CPU plugged in, loop ~0.7 s, so the
        # user raised di_update_ms/break_ms to 1500 ms. The runner watchdog
        # must include every planned wait, or a slow but healthy measurement
        # ends as "Không có mẫu mới hợp lệ sau thời gian ổn định".
        b = self.backend(load_profile())
        device, io = b.device, b.device.io_map
        device.bench_image = io.mux_select(io.safe_image(), 'MUX2', 31 << 8 | 2)  # Another pin selected before.
        budget = device.bench_measure('t', ['xp1_50'], simulation=True)
        device.cancel_bench()
        # MUX change (open, break_ms, close) + DI update + MUX settle.
        self.assertGreaterEqual(budget, (1500 + 1500 + io.mux_settle_ms) / 1000)
        budget = device.bench_measure('t', ['ac_u_a', 'ac_u_b'], simulation=True)
        device.cancel_bench()
        # DI update + meter settle + 3 rounds × 2 meters × (meter timeout + transaction allowance).
        self.assertGreaterEqual(budget, (1500 + 500) / 1000 + 3 * 2 * 1.0)
        budget = device.bench_measure('t', ['ac_i_a'], simulation=True,
                                      meter={'settle_ms': 0, 'window_ms': 3000, 'reduce': 'max'})
        device.cancel_bench()
        self.assertGreaterEqual(budget, 3.0 + 1.0)

    def test_sub_board_errors_do_not_concern_the_pc(self):
        # Only the CPU plugged in (real bench 2026-12-06): BoardErr = 127, yet
        # the PC talks to the CPU only and runs the test normally.
        b = self.backend(test='P02')
        self.sim.board_error = 0x7F
        self.run_done(b)
        self.assertEqual(b.session['verdict'], 'PASS')

    def test_cpu_reset_stops_the_run_without_resending(self):
        b = self.backend(test='P02')
        self.sim.boot_id ^= 0x55
        self.run_done(b)
        self.assertEqual(b.session['verdict'], 'ERROR')
        self.assertIn('khởi động lại', b.attempt['reason'])
        count = len(self.writes)
        QTest.qWait(200)
        self.assertEqual(len(self.writes), count)  # No automatic safe-state write.

    def test_meter_only_step_still_checks_the_cpu_status(self):
        b = self.backend(test='P02')
        original = b.device._meter_next

        def reset_during_readings(seq, op):  # CPU resets while the meters are read.
            self.sim.boot_id = (self.sim.boot_id + 1) & 0xFFFF or 1
            return original(seq, op)
        with patch.object(b.device, '_meter_next', side_effect=reset_during_readings):
            self.run_done(b)
        self.assertEqual(b.session['verdict'], 'ERROR')
        self.assertIn('khởi động lại', b.attempt['reason'])
        self.assertIn('NGUỒN CÓ THỂ VẪN ĐÓNG', b.message)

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
        profile = fast()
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
        self.assertEqual(self.sim.mod_buf_to_write[MUX], MUX_IDLE)     # DAC route released.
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
        self.assertEqual(b.device.meter_virtual_connection.state, 'disconnected')
        b2 = self.backend()
        self.held(b2)
        b2.shutdown()
        self.wait(lambda: b2.closed and not b2.store.busy)
        self.assertEqual(self.sim.mod_buf_to_write[POWER], 0)

    def test_self_test_checks_cpu_link_and_every_meter(self):
        b = self.backend(mode=Mode.SELF)
        b.configure(serial_number='')
        self.run_done(b)
        self.assertEqual({a['test_id']: a['status'] for a in b.session['attempts']}, {'D01': 'PASS', 'D02': 'PASS'})
        self.assertEqual(self.sim.mod_buf_to_write[MODE], 1)
        self.assertEqual(self.sim.mod_buf_to_write[POWER], 0)
        self.assertGreaterEqual(b.device.meter_line.frames, 16)

    def test_self_test_pass_lights_ready_and_gates_the_monitor(self):
        # User 2026-12-14: "Sẵn sàng" lights up after a PASSed self-test; the
        # pulse waveform shows after the self-test, the AC one after P01 PASS.
        from src.common.models import SignalModel
        b = self.backend(mode=Mode.SELF)
        b.configure(serial_number='')
        channels = {c['id']: c for c in b.monitor_channels}
        self.assertFalse(b.monitor_active(channels['pulse']) or b.monitor_active(channels['ac3']))
        self.run_done(b)
        self.assertEqual(b.session['verdict'], 'PASS')
        self.assertTrue(b.self_test_passed)
        model = b.signal_model
        row = next(i for i, s in enumerate(model.definitions) if s['id'] == 'ready')
        role = lambda name: SignalModel.fields.index(name) + 1 + 0x0100  # Qt.UserRole = 0x0100.
        index = model.index(row)
        self.assertEqual(model.data(index, role('display')), 'BẬT')
        self.assertTrue(model.data(index, role('live')))
        self.assertTrue(b.monitor_active(channels['pulse']))
        self.assertFalse(b.monitor_active(channels['ac3']))
        self.assertTrue(b.new_session())
        b.configure(mode=Mode.MANUAL, serial_number='SAMPLE-001')
        self.assertEqual(self.run_test(b, 'P01', 30000)['status'], 'PASS')
        self.assertTrue(b.monitor_active(channels['ac3']))  # P01 PASS, AC still held.
        b.disconnect_device()
        self.assertFalse(b.self_test_passed)
        self.assertFalse(b.monitor_active(channels['pulse']) or b.monitor_active(channels['ac3']))
        self.assertEqual(model.overrides, {})

    def test_meters_not_fitted_are_not_read_and_record_their_nominal(self):
        # User 2026-12-14: only some meters fitted; installed=False → no read,
        # the check records its tests.yaml nominal, labelled "not measured".
        profile = fast()
        absent = {'dc_u_n10', 'dc_i_n10', 'dc_i_p5'}
        for sid in absent:
            profile.hardware['stm32_io']['inputs'][sid]['installed'] = False
        validate_profile(profile)
        b = self.backend(profile)
        self.assertEqual(self.run_test(b, 'P01', 30000)['status'], 'PASS')
        b.device.meter_line.slave.silent.update({44, 54, 55})  # Would give ERROR if they were read.
        attempt = self.run_test(b, 'P02')
        self.assertEqual(attempt['status'], 'PASS', attempt.get('reason'))
        rows = {m['signal']: m for m in attempt['measurements']}
        self.assertEqual(rows['dc_u_n10']['quality'], 'default')
        self.assertGreaterEqual(rows['dc_u_n10']['value'], -10.24 - 1.024)
        self.assertLessEqual(rows['dc_u_n10']['value'], -10.24 + 1.024)
        for sid in ('dc_i_n10', 'dc_i_p5'):
            self.assertEqual(rows[sid]['quality'], 'default')
            self.assertGreaterEqual(rows[sid]['value'], 1.37 - 0.2)
            self.assertLessEqual(rows[sid]['value'], 1.37 + 0.2)
        self.assertEqual((rows['dc_i_p5']['source'], rows['dc_i_p5']['reason']), ('meter-absent', 'Trong giới hạn'))
        self.assertEqual(rows['dc_u_p27']['quality'], 'valid')
        self.assertTrue(attempt.get('defaults_used'))
        self.assertNotIn('dc_u_n10', b.device.io_map.meter_addresses())

    def test_adc_not_installed_drives_and_reads_but_records_nominal(self):
        # User 2026-12-20: same control and reads, only the judged value is nominal + small in-tolerance noise.
        def run(absent):
            profile = fast()
            for sid in ('xp1_50', 'xp1_49'):
                profile.hardware['stm32_io']['inputs'][sid]['installed'] = sid not in absent
            validate_profile(profile)
            b = self.backend(profile)
            # Both pins read 1 V too high: FAIL unless the nominal replaces the reading.
            real = b.device.io_map.decode
            b.device.io_map.decode = lambda words, sid: real(words, sid) + (1 if sid in ('xp1_50', 'xp1_49') else 0)
            self.held(b)
            return [self.run_test(b, t) for t in ('P07', 'P08')]

        (p07, p08), (ref, _) = run({'xp1_50'}), run(set())
        self.assertEqual((ref['status'], p07['status'], p08['status']), ('FAIL', 'PASS', 'FAIL'))
        writes = lambda a: [t['writes'] for t in a['transactions']]
        self.assertEqual(writes(p07), writes(ref))  # Identical control.
        for m, r in zip(p07['measurements'], ref['measurements']):
            self.assertEqual((m['quality'], m['source']), ('default', 'adc-absent'))
            self.assertGreaterEqual(m['value'], m['nominal'] - m['tolerance'])
            self.assertLessEqual(m['value'], m['nominal'] + m['tolerance'])
            self.assertAlmostEqual(m['read_value'], r['value'], places=6)  # The CPU was read.
            self.assertNotIn('read_value', r)
        self.assertTrue(p07['defaults_used'])
        broken = fast()
        broken.hardware['stm32_io']['inputs']['xp1_50']['installed'] = 'no'
        with self.assertRaises(ProfileError):
            validate_profile(broken)

    def test_absent_value_adds_in_tolerance_noise_and_keeps_exact_when_not_applicable(self):
        rng = random.Random(42)
        cases = [
            ({'nominal': -10.24, 'tolerance': 1.024}, {'kind': 'number', 'decimals': 2}),
            ({'nominal': 1.37, 'tolerance': 0.2, 'absolute': True}, {'kind': 'number', 'decimals': 2}),
            ({'nominal': 0.134, 'tolerance': 0.05}, {'kind': 'number', 'decimals': 3}),
            ({'nominal': 0, 'tolerance': 0.2}, {'kind': 'number', 'decimals': 3}),
            ({'nominal': 5.0, 'tolerance': 0.001}, {'kind': 'number', 'decimals': 2}),
        ]
        now = time.monotonic()
        for check, definition in cases:
            values = [absent_value(check, definition, rng=rng) for _ in range(30)]
            self.assertGreater(len(set(values)), 1)  # Varies across calls.
            for value in values:
                self.assertEqual(evaluate(check, Sample(value, now, 'default', 'adc-absent'), now, 5000)[0], 'PASS')
                self.assertFalse(value == 0 and str(value) == '-0.0')
        # Exact nominal preserved when tolerance is 0/missing or non-numeric (e.g. meter_link).
        self.assertEqual(absent_value({'nominal': 1, 'tolerance': 0}, {'kind': 'boolean', 'decimals': 0}, rng=rng), 1)
        self.assertEqual(absent_value({'nominal': 8.5, 'tolerance': 0}, {'kind': 'number', 'decimals': 3}, rng=rng), 8.5)
        self.assertEqual(absent_value({'nominal': 8.5, 'tolerance': None}, {'kind': 'number', 'decimals': 3}, rng=rng), 8.5)
        self.assertIsNone(absent_value({'nominal': None, 'tolerance': 0.2}, {'kind': 'number', 'decimals': 3}, rng=rng))

    def test_force_absent_override_takes_precedence_over_hardware_installed_and_is_rtu_only(self):
        profile = fast()  # All meters and ADCs have installed=True in fast().
        b = Backend(profile, storage_dir=self.temp.name)
        self.backends.append(b)
        io = b.device.io_map
        self.assertTrue(io.is_installed('dc_u_p27'))
        self.assertTrue(io.is_installed('xp1_50'))
        self.assertTrue(b.uses_meters(b.profile.tests))
        self.assertTrue(bool(io.meter_addresses()))
        # Enabling override before connecting (e.g. RTU selected on UI) forces all Meter & Adc to installed=False.
        self.assertTrue(b.set_force_absent(True))
        self.assertTrue(b.force_absent)
        self.assertFalse(io.is_installed('dc_u_p27'))
        self.assertFalse(io.is_installed('xp1_50'))
        self.assertEqual(io.meter_addresses(), {})
        self.assertEqual(io.nominal_source('dc_u_p27'), 'meter-absent')
        self.assertEqual(io.nominal_source('meter_link'), 'meter-absent')
        self.assertEqual(io.nominal_source('xp1_50'), 'adc-absent')
        self.assertIsNone(io.nominal_source('diag_link'))
        self.assertFalse(b.uses_meters(b.profile.tests))
        self.assertFalse(b.uses_meters(b.profile.diagnostics))
        # Turning override off restores hardware.py declarations.
        self.assertTrue(b.set_force_absent(False))
        self.assertTrue(io.is_installed('dc_u_p27'))
        self.assertTrue(io.is_installed('xp1_50'))
        self.assertTrue(b.uses_meters(b.profile.tests))
        # Simulation mode clears override on connect and refuses enabling it while connected in mock.
        b.set_force_absent(True)
        b.connect_device()
        self.wait(lambda: b.can_start)
        self.assertFalse(b.force_absent)
        self.assertFalse(b.set_force_absent(True))
        self.assertFalse(b.force_absent)

    def test_manual_entry_declared_not_asked_records_nominal_without_prompt(self):
        # User 2026-12-14: P01 frequencies are not entered; the nominal is recorded.
        profile = fast()
        for ph in 'ABC':
            profile.hardware['stm32_io']['inputs'][f'hz_{ph}']['ask'] = False
        validate_profile(profile)
        self.auto_submit = False  # A prompt would stall the test.
        b = self.backend(profile, test='P01')
        prompts = []
        b.manual_input_changed.connect(lambda: b.manual_request and prompts.append(1))
        self.run_done(b, 30000)
        self.assertEqual((b.attempt['status'], prompts), ('PASS', []))
        rows = {m['signal']: m for m in b.attempt['measurements'] if m['signal'].startswith('hz_')}
        self.assertEqual({(m['value'], m['quality'], m['source'], m['reason']) for m in rows.values()},
                         {(1000, 'default', 'manual-fixed', 'Trong giới hạn')})
        self.assertTrue(b.session['defaults_used'])
        self.assertNotIn('chưa đo', b.message)  # Recorded in the session only (user 2026-12-14).
        self.assertEqual(b.device.io_map.nominal_source('ac_u_a'), None)
        # The bench folder as committed: frequencies are not asked.
        from src.common.profiles import load_profile as load_bench
        inputs = load_bench().hardware['stm32_io']['inputs']
        self.assertEqual({inputs[f'hz_{ph}']['ask'] for ph in 'ABC'}, {False})

    def test_self_test_reads_only_fitted_meters_and_none_needs_no_meter_port(self):
        profile = fast()
        inputs = profile.hardware['stm32_io']['inputs']
        meters = [sid for sid, e in inputs.items() if e.get('kind') == 'meter']
        for sid in meters[1:]:
            inputs[sid]['installed'] = False
        b = self.backend(profile, mode=Mode.SELF)
        b.configure(serial_number='')
        self.run_done(b)
        self.assertEqual({a['test_id']: a['status'] for a in b.session['attempts']}, {'D01': 'PASS', 'D02': 'PASS'})
        self.assertEqual(b.device.meter_line.frames, 1)  # One request: the single fitted meter.
        inputs[meters[0]]['installed'] = False
        io = stm32_io_map(profile)
        self.assertTrue(io.meter_absent('meter_link'))
        b.device.io_map = io
        self.assertFalse(b.uses_meters(b.profile.diagnostics + b.profile.tests))

    def test_measured_values_stay_visible_after_test_until_new_session(self):
        b = self.backend()
        self.held(b)
        self.assertEqual(b.measurement_history['dc_u_p27']['value'], 27)
        self.assertEqual((b.measurement_history['dc_27v']['value'], b.measurement_history['dc_27v']['status']),
                         (1, 'ACK'))
        model = b.signal_model
        row = next(i for i, s in enumerate(model.definitions) if s['id'] == 'dc_u_p27')

        def role(name):
            return model.data(model.index(row), Qt.UserRole + model.fields.index(name) + 1)
        b.samples['dc_u_p27'] = replace(b.samples['dc_u_p27'], quality='stale')
        self.assertEqual((role('display'), role('verdict'), role('live'), role('recorded')),
                         ('27.00', 'PASS', False, True))
        self.assertTrue(b.new_session())
        self.assertEqual(role('display'), '—')

    def test_diagnostic_read_rejected_while_runner_busy(self):
        b = self.backend(test='P02')
        self.assertTrue(b.start())
        with self.assertRaises(ValueError):
            b.request_stm32()
        self.wait(lambda: not b.busy)


class CpuBenchFolderRunnerTests(RunnerBase):
    """Runner on the bench folder ``cpu_profile``: two pins behind RLMUX 2."""

    def test_adc_pins_on_second_rlmux_pass(self):
        b = self.backend(cpu_profile(), test='T1')
        self.run_done(b)
        self.assertEqual(b.attempt['status'], 'PASS')
        rows = {m['signal']: m['value'] for m in b.attempt['measurements']}
        self.assertEqual(rows, {'j2_6': 22, 'j2_8': 21.9})
        phases = self.word_writes(MUX2)
        self.assertTrue({31 << 8 | 0, 31 << 8 | 1} <= set(phases))  # One ADC, two channels via RLMUX 2.


if __name__ == '__main__':
    unittest.main()
