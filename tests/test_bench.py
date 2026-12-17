"""Behavior tests: reusable profiles, execution, failures and persistence."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from PySide6.QtQuickWidgets import QQuickWidget

from src.backend import Backend, evaluate
from src.common.profiles import load_profile, validate_profile, ProfileError, specification_issues
from src.common.testing import Mode, Sample
from src.storage import read_session
from src.ui.main_window import MainWindow


# Second bench in the bench-folder format: no A45/1101K IDs, another
# connector, slave, units and test dependencies. Every runner test that does
# not need the A45 bench runs on it (``alternative_profile``).
SECOND_HARDWARE = '''
from src.common.hardware_spec import ASSUMED, Adc, Bench, Link, Matrix, Relay, Source, Status

HARDWARE = Bench(
    id='thermal', name='TRẠM NHIỆT DEMO', subtitle='DEMO', connector='J1', slave=5,
    di_update_ms=50, break_ms=50,
    statuses=(Status('ready', 'Sẵn sàng'),),
    measures=(),
    adcs=(Adc(3, 'ADC3_val', mux=0, unit='°C', group='Cảm biến', status=ASSUMED),
          Adc(4, 'ADC3_val', mux=1, unit='°C', group='Cảm biến', status=ASSUMED)),
    relays=(Relay('heater', 'Bật sưởi', bits=0, status=ASSUMED),
            Relay('cooler', 'Bật làm mát', bits=1, status=ASSUMED)),
    link=Link('link', 'Truyền thông'),
    matrix_boards=(Matrix(6, 'Bo đặt mức', ('Matrix0', 'Matrix1'), inputs={1: 'P5V', 2: 'GND'}, outputs={1: 7},
                          status=ASSUMED),),
    sources={'P5V': Source('+5 V', 5), 'GND': Source('Đất', 0)},
)
'''
SECOND_TESTS = '''
schema_version: 1
target: {id: sensor, name: Cảm biến nhiệt}
defaults:
  test: {preparation: none, cleanup: safe_state, independence: mock_only}
  step: {capability: stimulate_measure, wait_ms: 0}
sequences:
  none: {basis: Không thao tác.}
  safe_state: {basis: Trạng thái an toàn.}
diagnostics:
  - id: health
    name: Truyền thông
    group: Tự kiểm tra
    source: Demo
    preparation: none
    cleanup: safe_state
    independence: mock_only
    steps:
      - title: Đọc FC03
        capability: diagnose
        check: [[link, 1, 0]]
tests:
  - id: T1
    name: Sưởi
    group: Nhiệt
    source: Demo
    steps:
      - title: Bật sưởi
        set: {heater: 1}
        check: [[j1_3, 20, 0.5]]
  - id: T2
    name: Sưởi và mức 5 V
    group: Nhiệt
    source: Demo
    dependencies: [T1]
    steps:
      - title: Bật sưởi, 5 V vào chân 7
        set: {heater: 1, set_7: 5}
        check: [[j1_3, 30, 0.5]]
  - id: T3
    name: Làm mát
    group: Nhiệt
    source: Demo
    steps:
      - title: Bật làm mát
        set: {cooler: 1}
        check: [[j1_4, -5, 0.5]]
'''
SECOND_MOCK = '''
schema_version: 1
stm32_timing: {loop_ms: 0}
stm32_cases:
  - {when: {heater: 1}, measure: {j1_3: 20.25}}
  - {when: {heater: 1, set_7: 5}, measure: {j1_3: 29.75}}
  - {when: {cooler: 1}, measure: {j1_4: -5.25}}
'''


def write_bench(folder, hardware=SECOND_HARDWARE, tests=SECOND_TESTS, mock=SECOND_MOCK):
    """Bench folder in ``folder``; ``None`` leaves a file out."""
    for name, content in (('hardware.py', hardware), ('tests.yaml', tests), ('mock.yaml', mock)):
        if content is not None:
            Path(folder, name).write_text(content, encoding='utf-8')
    return Path(folder)


def alternative_profile():
    """Second system (bench folder above), loaded from a temporary folder."""
    with tempfile.TemporaryDirectory() as folder:
        return load_profile(write_bench(folder))


class ProfileTests(unittest.TestCase):
    def test_source_has_24_parameters_five_groups_and_known_issues(self):
        p = load_profile()
        self.assertEqual([t['id'] for t in p.tests], [f"P{i:02}" for i in range(1, 25)])
        self.assertEqual(len({t['group'] for t in p.tests}), 5)
        # Open points from the 2026-11-18 questionnaire were settled by the user
        # (temporary values are marked in each check's "basis").
        self.assertEqual({t['id'] for t in p.tests if specification_issues(t)}, set())
        self.assertEqual(p.tests[0]['steps'][2]['wait_ms'], 110000)  # 36 V held ≈ 2 minutes in all.
        self.assertEqual(p.tests[15]['steps'][0]['checks'][0]['signal'], 'xp1_26')
        self.assertEqual([t['number'] for t in p.tests], list(range(1, 25)))
        self.assertTrue(p.target['source_file'])
        # Units, step IDs and defaults are filled in by the loader.
        self.assertEqual(p.tests[0]['steps'][3]['checks'][0]['unit'], 'V')
        self.assertEqual(p.tests[0]['steps'][0]['checks'][0]['unit'], 'A')
        self.assertEqual([s['id'] for s in p.tests[0]['steps']], ['S01', 'S02', 'S03', 'S04'])
        self.assertEqual((p.tests[3]['cleanup'], p.tests[3]['steps'][0]['wait_ms']), ('safe_state', 250))

    def test_invalid_reference_duplicate_cycle_unit_and_hardware_are_rejected(self):
        mutations = [
            lambda p: p.system['signals'].append(deepcopy(p.signals[0])),
            lambda p: p.tests[0]['steps'][0]['checks'][0].update(signal='missing'),
            lambda p: p.tests[0]['steps'][0]['checks'][0].update(unit='V'),
            lambda p: p.tests[0]['steps'][0].update(wait_ms=-1),
            lambda p: p.tests[0]['steps'][0]['checks'][0].update(tolerance=-1),
            lambda p: p.tests[0]['steps'][0].update(capability='missing'),
            lambda p: p.tests[0].update(dependencies=['T2']),
            lambda p: p.hardware.update(production_ready=True),
            lambda p: p.hardware['stm32_io'].update(slave=0),
            lambda p: p.tests[2]['steps'][0]['checks'][0].update(signal='heater'),  # Output, not an input.
        ]
        for mutation in mutations:
            p = alternative_profile()
            mutation(p)
            with self.subTest(mutation=mutation), self.assertRaises(ProfileError):
                validate_profile(p)

    def test_second_bench_folder_loads_without_code_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            loaded = load_profile(write_bench(folder))
            self.assertEqual(loaded.system['id'], 'thermal')
            self.assertEqual([s['id'] for s in loaded.signals],
                             ['ready', 'j1_3', 'j1_4', 'set_7', 'heater', 'cooler', 'link'])
            self.assertEqual(loaded.tests[0]['steps'][0]['checks'][0]['unit'], '°C')
            self.assertEqual(loaded.hardware['stm32_io']['slave'], 5)
            self.assertEqual(loaded.path, Path(folder).resolve())
            self.assertEqual(load_profile(Path(folder, 'tests.yaml')).system['id'], 'thermal')  # File → its folder.

    def test_bench_folder_errors_are_reported_not_guessed(self):
        cases = [
            ({'tests.yaml': SECOND_TESTS.replace('    name: Sưởi', '   name: Sưởi')}, 'line'),     # Indentation.
            ({'tests.yaml': SECOND_TESTS.replace('{heater: 1, set_7: 5}', '{heater: 1, heater: 0}')}, 'lặp'),
            ({'tests.yaml': SECOND_TESTS.replace('wait_ms: 0}', 'wait_sm: 0}')}, 'wait_sm'),          # Typo.
            ({'tests.yaml': SECOND_TESTS.replace('[[j1_3, 20, 0.5]]', '[[j1_3, 20]]')}, 'danh sách'),
            ({'tests.yaml': SECOND_TESTS.replace('[[j1_3, 20, 0.5]]', '[[j1_9, 20, 0.5]]')}, 'j1_9'),
            ({'tests.yaml': SECOND_TESTS.replace('schema_version: 1', 'schema_version: 2')}, 'schema_version'),
            ({'hardware.py': SECOND_HARDWARE.replace("slave=5", "slave=5, nope=1")}, 'nope'),
            ({'hardware.py': 'HARDWARE = None\n'}, 'HARDWARE'),
            ({'hardware.py': None}, 'hardware.py'),
            ({'tests.yaml': None}, 'tests.yaml'),
        ]
        for files, text in cases:
            with self.subTest(text=text), tempfile.TemporaryDirectory() as folder:
                path = write_bench(folder, **{name.split('.')[0]: content for name, content in files.items()})
                with self.assertRaises(ProfileError) as raised:
                    load_profile(path)
                self.assertIn(text, str(raised.exception))

    def test_boundaries_negative_values_and_missing_criteria(self):
        check = {'nominal': -9, 'tolerance': .2}
        for value, expected in [(-9.2, 'PASS'), (-8.8, 'PASS'), (-9.201, 'FAIL')]:
            self.assertEqual(evaluate(check, Sample(value, 10, 'valid'), 10.1, 1000)[0], expected)
        self.assertEqual(evaluate(check, Sample(-9, 1, 'valid'), 10, 1000)[0], 'ERROR')
        self.assertEqual(evaluate({'nominal': 9, 'tolerance': None}, Sample(9, 10, 'valid'), 10, 1000)[0], 'Chưa đánh giá')
        self.assertEqual(evaluate(check, None, 10, 1000)[0], 'ERROR')


class BenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.backends = []
        self.windows = []

    def wait(self, predicate, timeout=6000):
        start = time.monotonic()
        while not predicate() and (time.monotonic() - start) * 1000 < timeout:
            QTest.qWait(20)
        self.assertTrue(predicate(), "Timed out waiting for asynchronous state")

    def backend(self, profile=None):
        backend = Backend(profile or alternative_profile(), storage_dir=self.temp.name)
        self.backends.append(backend)
        backend.configure(serial_number='SAMPLE-001', time_scale=60.0)
        backend.connect_device()
        self.wait(lambda: backend.connection == 'Sẵn sàng · MÔ PHỎNG')
        return backend

    def test_second_bench_folder_runs_self_test_and_auto_in_simulation(self):
        folder = Path(self.temp.name, 'thermal')
        folder.mkdir()
        profile = load_profile(write_bench(folder))
        for mode, expected in ((Mode.SELF, {'health': 'PASS'}), (Mode.AUTO, {'T1': 'PASS', 'T2': 'PASS', 'T3': 'PASS'})):
            b = Backend(profile, storage_dir=self.temp.name)
            self.backends.append(b)
            b.configure(serial_number='SAMPLE-002', time_scale=60.0, mode=mode)
            b.connect_device()
            self.wait(lambda: b.connection == 'Sẵn sàng · MÔ PHỎNG')
            self.assertTrue(b.start())
            self.wait(lambda: not b.busy and not b.store.busy, 20000)
            self.assertEqual({a['test_id']: a['status'] for a in b.session['attempts']}, expected)
        measured = b.session['attempts'][0]['measurements'][0]
        self.assertEqual((measured['signal'], measured['value'], measured['unit']), ('j1_3', 20.25, '°C'))

    def tearDown(self):
        for b in self.backends:
            if not b.closed:
                b.shutdown()
        for b in self.backends:
            self.wait(lambda: b.closed and not b.store.busy)
        for w in self.windows:
            w.close()
            w.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.temp.cleanup()

    def run_done(self, b):
        self.assertTrue(b.start())
        self.wait(lambda: not b.busy, 10000)
        self.wait(lambda: not b.store.busy)

    def test_manual_prepares_confirms_measures_and_preserves_reruns(self):
        b = self.backend()
        b.configure(mode=Mode.MANUAL)
        self.run_done(b)
        self.assertEqual(b.session['verdict'], 'PASS')
        self.assertTrue(b.attempt['cleanup_confirmed'])
        self.assertEqual(b.attempt['measurements'][0]['value'], 20.25)
        old_id = b.attempt['id']
        self.run_done(b)
        self.assertEqual(len(b.session['attempts']), 2)
        self.assertNotEqual(old_id, b.attempt['id'])
        saved = read_session(Path(self.temp.name, b.session['id'] + '.json'))
        self.assertEqual(len(saved['attempts']), 2)
        self.assertTrue(saved['simulation'])

    def test_auto_fail_skips_dependents_but_runs_independent_test(self):
        b = self.backend()
        b.configure(scenario='fail')
        self.run_done(b)
        self.assertEqual([a['status'] for a in b.session['attempts']], ['FAIL', 'SKIPPED', 'PASS'])
        self.assertEqual(b.session['verdict'], 'FAIL')
        self.assertEqual(b.progress, 100)

    def test_all_pass_auto_and_selftest_without_serial(self):
        b = self.backend()
        self.run_done(b)
        self.assertEqual(b.session['verdict'], 'PASS')
        self.assertTrue(b.new_session())
        b.configure(mode=Mode.SELF, serial_number='')
        self.run_done(b)
        self.assertEqual(b.session['verdict'], 'PASS')
        self.assertIsNone(b.session['serial'])
        self.assertEqual(b.attempt['test_id'], 'health')

    def test_missing_spec_never_passes_or_sends_apply(self):
        profile = deepcopy(load_profile())
        profile.tests[11]['steps'][1]['issues'] = ['Thiếu dung sai (ví dụ).']
        profile.tests[11]['steps'][1]['checks'][0]['tolerance'] = None
        b = self.backend(profile)
        b.configure(mode=Mode.MANUAL)
        b.select_test('P12')
        self.run_done(b)
        self.assertEqual(b.attempt['status'], 'BLOCKED')
        self.assertEqual(b.session['verdict'], 'Chưa đầy đủ')
        # A BLOCKED test writes nothing to the banks.
        written = b.device.stm32_simulator.mod_buf_to_write
        self.assertEqual(written, [0] * len(written))

    def test_busy_guards_and_view_selection_do_not_change_running_test(self):
        b = self.backend()
        b.configure(mode=Mode.MANUAL)
        self.assertTrue(b.start())
        self.assertFalse(b.start())
        self.assertFalse(b.configure(mode=Mode.SELF))
        b.select_test('T3')
        self.assertEqual(b.test['id'], 'T1')
        self.wait(lambda: not b.busy)

    def test_pause_and_resume_rerun_the_test(self):
        profile = alternative_profile()
        profile.tests[0]['steps'][0]['wait_ms'] = 600000
        b = self.backend(profile)
        b.configure(mode=Mode.MANUAL)
        b.start()
        self.wait(lambda: b.phase == 'settling')
        self.assertTrue(b.pause())
        self.wait(lambda: b.paused)
        self.assertTrue(b.attempt['cleanup_confirmed'])
        b.test['steps'][0]['wait_ms'] = 0
        self.assertTrue(b.resume())
        self.wait(lambda: not b.busy)
        self.assertEqual([a['status'] for a in b.session['attempts']], ['PAUSED', 'PASS'])
        self.assertEqual(b.session['verdict'], 'PASS')

    def test_ack_does_not_mean_output_confirmed_and_stop_waits_for_cleanup(self):
        profile = alternative_profile()
        profile.tests[0]['steps'][0]['wait_ms'] = 600000
        b = self.backend(profile)
        b.configure(mode=Mode.MANUAL)
        b.start()
        self.wait(lambda: b.phase == 'settling')
        self.assertIn('chưa xác nhận đầu ra', b.attempt['transactions'][-1]['note'])
        b.stop()
        self.assertTrue(b.busy)
        self.assertEqual(b.session['state'], 'stopping')
        self.wait(lambda: not b.busy)
        self.assertEqual(b.session['verdict'], 'ABORTED')
        self.assertTrue(b.attempt['cleanup_confirmed'])

    def test_timeout_does_not_retry_write_or_resume_on_reconnect(self):
        b = self.backend()
        b.configure(mode=Mode.MANUAL, scenario='timeout')
        with patch.object(b.device, 'bench_apply', wraps=b.device.bench_apply) as apply:
            self.run_done(b)
            self.assertEqual(apply.call_count, 1)
        self.assertEqual(b.session['verdict'], 'ERROR')
        self.assertEqual(b.session['processed'], 1)
        b.configure(scenario='normal')
        b.connect_device()
        self.wait(lambda: b.connection == 'Sẵn sàng · MÔ PHỎNG')
        self.assertFalse(b.busy)
        self.assertEqual(b.session['verdict'], 'ERROR')

    def test_disconnect_stops_without_false_pass(self):
        b = self.backend()
        b.configure(mode=Mode.MANUAL, scenario='disconnect')
        self.run_done(b)
        self.assertEqual(b.session['verdict'], 'ERROR')
        self.assertFalse(b.attempt['cleanup_confirmed'])
        self.assertTrue(all(s.quality != 'valid' for s in b.samples.values()))

    def test_stop_timeout_and_shutdown_are_bounded(self):
        profile = alternative_profile()
        profile.tests[0]['steps'][0]['wait_ms'] = 600000
        b = self.backend(profile)
        b.configure(mode=Mode.MANUAL, scenario='stop_timeout')
        b.start()
        self.wait(lambda: b.phase == 'settling')
        b.shutdown()
        self.wait(lambda: b.closed, 10000)
        self.assertEqual(b.session['verdict'], 'ERROR')
        self.assertFalse(b._tick_timer.isActive())

    def test_serial_required_and_incomplete_checkpoint_recovered_without_execution(self):
        b = self.backend()
        b.configure(serial_number='')
        self.assertFalse(b.start())
        path = Path(self.temp.name, 'interrupted.json')
        path.write_text(json.dumps({'id': 'old', 'state': 'running', 'verdict': 'Đang chạy'}), encoding='utf-8')
        self.assertEqual(read_session(path)['verdict'], 'ERROR')
        second = self.backend()
        self.wait(lambda: 'old' in second.recovered)
        self.assertIsNone(second.session)

    def test_storage_failure_retains_session_and_retry_succeeds(self):
        b = self.backend()
        b.configure(mode=Mode.MANUAL)
        bad = Path(self.temp.name, 'not-a-directory')
        bad.write_text('file', encoding='utf-8')
        b.store.folder = bad
        self.run_done(b)
        self.assertTrue(b.store.status.startswith('Lỗi lưu'))
        self.assertFalse(b.new_session())
        self.assertEqual(b.session['verdict'], 'PASS')
        b.shutdown()
        self.assertFalse(b.closed)
        self.assertIn('chưa lưu', b.message)
        b.store.folder = Path(self.temp.name)
        b.save_again()
        self.wait(lambda: not b.store.busy)
        self.assertEqual(b.store.status, 'Đã lưu')
        self.assertTrue(b.new_session())

    def test_standard_wait_is_scaled_only_in_mock_and_gui_remains_responsive(self):
        profile = alternative_profile()
        profile.tests[0]['steps'][0]['wait_ms'] = 120000
        b = self.backend(profile)
        b.configure(mode=Mode.MANUAL)
        b.start()
        self.wait(lambda: b.phase == 'settling')
        QTest.qWait(100)
        self.assertEqual(b.phase, 'settling')
        self.assertFalse(b.attempt['measurements'])
        b.select_test('T3')
        self.assertEqual(b.test['id'], 'T1')
        self.wait(lambda: not b.busy)
        self.assertEqual(b.session['verdict'], 'PASS')
        self.assertEqual(b.session['time_scale'], 60)

    def test_second_system_renders_qml_and_filters_without_altering_data(self):
        b = self.backend()
        w = MainWindow('test', backend=b)
        self.windows.append(w)
        w.show()
        self.wait(lambda: w.qml.status() == QQuickWidget.Ready)
        self.assertEqual(b.signal_model.rowCount(), 7)
        self.assertEqual(len(w.tree_items), 3)
        w.group_combo.setCurrentText('Cảm biến')
        before = deepcopy(b.samples)
        w.related_combo.setCurrentIndex(2)
        self.assertEqual(b.samples, before)
        w.resize(1280, 720)
        QTest.qWait(50)
        self.assertLessEqual(w.start_button.mapTo(w, w.start_button.rect().bottomRight()).x(), w.width())
        b.configure(mode=Mode.MANUAL)
        b.start()
        w.close()
        self.wait(lambda: b.closed)


if __name__ == '__main__':
    unittest.main()
