"""Step mode (Chạy từng bước): the runner holds after every judged step with
the outputs still applied; next / measure again / stop / pause.
Virtual COM port only."""
import unittest

from src.common.testing import Mode
from tests.test_stm32_bench import ON, POWER, RunnerBase


class StepModeTests(RunnerBase):
    def holding(self, b, step_id, timeout=15000):
        self.wait(lambda: b.step_holding and b.test['steps'][b.step_index]['id'] == step_id, timeout)

    def test_holds_each_step_with_outputs_applied_then_finishes_normally(self):
        b = self.backend(test='P01')
        self.assertTrue(b.set_step_mode(True))
        self.assertTrue(b.start())
        self.assertFalse(b.set_step_mode(False))  # Not while a run is busy.
        self.holding(b, 'S01')
        self.assertEqual(b.device.bench_image[POWER] & ON, ON)  # AC switched on and kept.
        writes = len(self.writes)
        snap = b.step_snapshot()
        self.assertEqual((snap['index'], snap['total'], snap['holding']), (1, 4, True))
        self.assertEqual({r['signal'] for r in snap['readings']}, {'ac_i_a', 'ac_i_b', 'ac_i_c'})
        self.assertTrue(all(isinstance(r['raw'], list) and r['raw'] for r in snap['readings']))
        self.assertIn('Đang giữ bước', b.message)
        # Holding sends nothing and never times out.
        from PySide6.QtTest import QTest
        QTest.qWait(3000)
        self.assertTrue(b.step_holding)
        self.assertEqual(len(self.writes), writes)
        # Measure again: same outputs, old readings superseded (kept, not judged).
        self.assertTrue(b.step_remeasure())
        self.holding(b, 'S01')
        self.assertEqual(len(self.writes), writes)
        self.assertEqual(len(b.attempt['superseded']), 3)
        self.assertEqual(len([m for m in b.attempt['measurements'] if m['step_id'] == 'S01']), 3)
        self.assertTrue(b.step_next())
        self.holding(b, 'S02')
        self.assertTrue(b.step_next())
        # S03: its settling wait (110 s, /60 here) runs in full before the hold.
        self.wait(lambda: b.phase == 'settling' and b.test['steps'][b.step_index]['id'] == 'S03')
        self.assertFalse(hasattr(b, 'skip_wait'))
        self.holding(b, 'S03')
        self.assertTrue(b.step_next())
        self.holding(b, 'S04')
        self.assertTrue(b.step_next())
        self.wait(lambda: not b.busy, 15000)
        self.assertEqual(b.attempt['status'], 'PASS')
        self.assertEqual(b.attempt['measurements'][0]['step_id'], 'S01')
        self.assertTrue(b.session['events'][0]['step_mode'])
        self.assertEqual(b.power_established, {'P01'})  # Manual P01 PASS keeps the supplies.

    def test_step_controls_only_in_step_mode(self):
        b = self.backend(test='P01')
        self.assertTrue(b.start())
        self.wait(lambda: b.phase == 'settling' and b.test['steps'][b.step_index]['id'] == 'S03', 15000)
        self.assertFalse(b.step_next())
        self.assertFalse(b.step_remeasure())
        b.stop()
        self.wait(lambda: not b.busy)

    def test_automatic_and_self_test_runs_never_hold(self):
        # User 2026-12-14: the option applies to manual runs only.
        b = self.backend(test='P01', mode=Mode.AUTO)
        self.assertTrue(b.set_step_mode(True))
        self.assertFalse(b.step_allowed)
        self.assertTrue(b.start())
        self.assertFalse(b.step_run)
        self.assertFalse(b.session['events'][0]['step_mode'])
        self.wait(lambda: b.attempt is not None and b.attempt['test_id'] == 'P02', 30000)
        self.assertFalse(b.step_holding)
        b.stop()
        self.wait(lambda: not b.busy)

    def test_stop_while_holding_writes_full_safe_state(self):
        b = self.backend(test='P01')
        b.set_step_mode(True)
        self.assertTrue(b.start())
        self.holding(b, 'S01')
        b.stop()
        self.assertFalse(b.step_next())
        self.wait(lambda: not b.busy)
        self.assertEqual(b.attempt['status'], 'ABORTED')
        self.assertEqual(self.word_writes(POWER)[-1], 0)
        self.assertEqual(b.power_established, set())

    def test_pause_while_holding_reruns_the_test_from_its_start(self):
        b = self.backend(test='P01')
        b.set_step_mode(True)
        self.assertTrue(b.start())
        self.holding(b, 'S01')
        self.assertTrue(b.pause())
        self.wait(lambda: b.paused)
        self.assertEqual(b.session['attempts'][-1]['status'], 'PAUSED')
        self.assertTrue(b.resume())
        self.holding(b, 'S01')
        b.stop()
        self.wait(lambda: not b.busy)

    def test_step_bar_in_the_workspace_drives_the_run(self):
        from src.ui.main_window import MainWindow
        b = self.backend(test='P02')
        w = MainWindow('test', backend=b)
        w.show()
        self.addCleanup(w.deleteLater)
        b.configure(mode=Mode.AUTO)
        self.assertFalse(w.step_check.isEnabled())  # Automatic mode: never holds.
        b.configure(mode=Mode.MANUAL)
        self.assertTrue(w.step_check.isEnabled())
        w.step_check.setChecked(True)
        self.assertTrue(b.step_mode)
        self.assertTrue(b.start())
        self.holding(b, 'S01', 30000)
        self.wait(lambda: w.next_button.isEnabled())
        self.assertTrue(w.step_bar.isVisible())
        self.assertFalse(w.step_check.isEnabled())
        self.assertIn('ĐANG GIỮ BƯỚC', w.step_label.text())
        self.assertEqual(w.step_bar.property('state'), 'paused')
        self.assertTrue(w.remeasure_button.isEnabled())
        self.assertFalse(hasattr(w, 'skip_button'))
        self.assertGreaterEqual(w.next_button.height(), w.start_button.height() - 4)  # As large as Start.
        w.next_button.click()
        self.wait(lambda: not b.busy, 15000)
        self.assertFalse(w.next_button.isEnabled())
        w.step_check.setChecked(False)
        self.wait(lambda: not w.step_bar.isVisible())
        self.assertEqual(b.attempt['status'], 'PASS')
        w.close()
        self.wait(lambda: b.closed)


if __name__ == '__main__':
    unittest.main()
