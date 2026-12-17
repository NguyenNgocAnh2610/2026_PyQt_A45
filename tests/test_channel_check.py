"""Channel check page (Kiểm tra kênh): outputs by name and single-channel reads
through the runner's Device sequences, on the virtual COM port (no real port)."""
import unittest

from src.common.calibration import fit_scale
from src.common.testing import Mode
from src.protocol import decode_int16
from tests.test_stm32_bench import (AC36, DATAO4, DC, DOUT, MATRIX0, MODE, MUX, MUX2, MUX_IDLE, ON, POWER, DAC,
                                    RunnerBase, dac_code, dac_volts, fast)


class FitScaleTests(unittest.TestCase):
    def test_one_point_goes_through_zero(self):
        fit = fit_scale([(1000, 10.0)])
        self.assertAlmostEqual(fit['scale'], 0.01)
        self.assertEqual((fit['offset'], fit['points']), (0.0, 1))

    def test_two_or_more_points_least_squares(self):
        fit = fit_scale([(100, 1.5), (300, 3.5), (500, 5.5)])
        self.assertAlmostEqual(fit['scale'], 0.01)
        self.assertAlmostEqual(fit['offset'], 0.5)
        self.assertAlmostEqual(fit['max_error'], 0.0)

    def test_undefined_lines_are_refused(self):
        for points in ([], [(0, 1.0)], [(5, 1.0), (5, 2.0)], [(float('nan'), 1)]):
            with self.assertRaises(ValueError):
                fit_scale(points)


class ChannelCheckTests(RunnerBase):
    def started(self, b):
        self.assertTrue(b.can_check_start)
        self.assertTrue(b.check_start())
        self.wait(lambda: b.check_op is None)
        self.assertTrue(b.check_active)
        return b

    def done(self, b):
        self.wait(lambda: b.check_op is None)

    def test_start_writes_full_safe_state_and_blocks_runner_and_raw_writes(self):
        b = self.backend()
        b.power_established.add('P01')
        self.started(b)
        self.assertEqual((self.sent()[0][0], self.sent()[0][1][0]), (MODE, 1))  # Mode=1 first.
        self.assertEqual(self.word_writes(POWER)[-1], 0)
        self.assertEqual(b.power_established, set())
        self.assertFalse(b.can_start)
        self.assertFalse(b.start())
        self.assertFalse(b.can_check_start)
        b.stage_stm32(MUX, [5])
        with self.assertRaises(ValueError):
            b.request_stm32(address=MUX, count=1)
        self.assertEqual(b.check_state(), {})
        words = {name: word for name, _, word in b.check_words()}
        self.assertEqual((words['Mode'], words['Power'], words['MUX2']), (1, 0, MUX_IDLE))

    def test_relay_and_pin_levels_hold_until_changed(self):
        b = self.started(self.backend())
        self.assertTrue(b.check_set('dc_27v', 1))
        self.done(b)
        self.assertEqual(b.device.bench_image[POWER], 1 << 1)
        # A level whose source needs an enable output switches it on first.
        self.assertTrue(b.check_set('set_12', 5))
        self.done(b)
        self.assertEqual(b.check_state(), {'dc_27v': 1, 'out6_5v': 1, 'set_12': 5})
        self.assertTrue(b.device.bench_image[DOUT] >> 5 & 1)
        self.assertNotEqual(b.device.bench_image[MATRIX0] + b.device.bench_image.get(MATRIX0 + 1, 0), 0)
        self.assertIn('ACK', b.check_message)
        # Pulse level: the generator is switched on with it.
        self.assertTrue(b.check_set('set_13', 4.5))
        self.done(b)
        self.assertEqual(b.device.bench_image[DATAO4] != 0, True)
        # Switching the enable off while a pin still uses it is refused, nothing sent.
        count = len(self.writes)
        self.assertFalse(b.check_set('out6_5v', None))
        self.assertIn('cần bật out6_5v', b.check_message)
        self.assertEqual(len(self.writes), count)
        # Open the pin: the enable stays as the operator left it.
        self.assertTrue(b.check_set('set_12', None))
        self.done(b)
        self.assertNotIn('set_12', b.check_state())
        self.assertEqual(b.check_state()['out6_5v'], 1)

    def test_dac_range_refused_and_dac_pin_level_written(self):
        b = self.started(self.backend())
        count = len(self.writes)
        self.assertFalse(b.check_set('set_22', 5))
        self.assertIn('ngoài dải DAC', b.check_message)
        self.assertEqual(len(self.writes), count)
        self.assertTrue(b.check_set('set_22', 1.55))
        self.done(b)
        self.assertEqual(decode_int16(b.device.bench_image[DAC]), dac_code(1.55))
        self.assertAlmostEqual(b.check_state()['set_22'], dac_volts(dac_code(1.55)))
        # Second DAC pin while the first is connected: refused (one pin at a time).
        self.assertFalse(b.check_set('set_32', 1.0))
        self.assertIn('nhả set_22', b.check_message)

    def test_selector_changes_only_with_the_ac_switch_open(self):
        b = self.started(self.backend())
        self.assertTrue(b.check_set('ac_on', 1))
        self.done(b)
        self.assertTrue(b.check_set('ac_36v', 1))
        self.done(b)
        power = self.word_writes(POWER)
        # Switch closed alone, then: open switch, change selector, close again.
        self.assertEqual(power[-4:], [ON, 0, AC36 & ~ON, AC36])
        self.assertEqual(b.device.bench_image[POWER], AC36)

    def test_adc_read_selects_its_mux_channel_and_keeps_raw_word(self):
        b = self.started(self.backend())
        self.assertTrue(b.check_read('xp1_25'))
        self.done(b)
        reading = b.check_reading
        self.assertEqual(reading['sid'], 'xp1_25')
        self.assertEqual(b.device.bench_image[MUX2] & 0xFF, 2)
        entry = b.device.io_map.inputs['xp1_25']
        self.assertAlmostEqual(reading['value'], decode_int16(reading['raw']) * entry['scale'], places=6)
        self.assertEqual(b.device.bench_image[MUX], MUX_IDLE)

    def test_meter_not_fitted_can_still_be_read_by_name(self):
        profile = fast()
        profile.hardware['stm32_io']['inputs']['dc_u_p27']['installed'] = False
        b = self.started(self.backend(profile))
        self.assertTrue(b.check_set('dc_27v', 1))
        self.done(b)
        self.assertFalse(b.device.io_map.inputs['dc_u_p27'].get('installed', True))
        self.assertTrue(b.check_read('dc_u_p27'))
        self.done(b)
        self.assertEqual(b.check_reading['sid'], 'dc_u_p27')
        self.assertEqual(len(b.check_reading['raw']), 1)
        self.assertAlmostEqual(b.check_reading['value'], 27, places=1)

    def test_meter_without_answer_is_an_error_and_stops_polling(self):
        b = self.started(self.backend())
        b.device.meter_line.slave.silent.add(b.device.io_map.inputs['dc_u_p27']['address'])
        b.check_set_poll('dc_u_p27')
        self.wait(lambda: 'Lỗi' in b.check_message, 10000)
        self.assertIsNone(b.check_poll)
        self.assertTrue(b.check_active)
        self.assertIn('không trả lời', b.check_message)

    def test_poll_reads_repeatedly_until_stopped(self):
        b = self.started(self.backend())
        b.check_set_poll('xp1_14')
        self.wait(lambda: b.check_reading is not None)
        first = b.device.virtual_line.frames
        self.wait(lambda: b.device.virtual_line.frames >= first + 1, 4000)
        b.check_set_poll(None)
        self.done(b)
        self.assertIsNone(b.check_poll)

    def test_safe_end_and_disconnect_write_the_full_safe_state(self):
        b = self.started(self.backend())
        self.assertTrue(b.check_set('dc_15v_pos', 1))
        self.done(b)
        self.assertTrue(b.check_safe())
        self.done(b)
        self.assertEqual(b.device.bench_image[POWER], 0)
        self.assertTrue(b.check_set('dc_5v', 1))
        self.done(b)
        self.assertTrue(b.check_end())
        self.wait(lambda: not b.check_active)
        self.assertEqual(self.word_writes(POWER)[-1], 0)
        self.assertTrue(b.can_start)
        # Disconnect while checking: safe state first, then the link closes.
        self.started(b)
        self.assertTrue(b.check_set('dc_5v', 1))
        self.done(b)
        b.request_disconnect()
        self.wait(lambda: b.connection == 'Chưa kết nối')
        self.assertEqual(self.word_writes(POWER)[-1], 0)
        self.assertFalse(b.check_active)

    def test_close_while_checking_writes_safe_state_first(self):
        b = self.started(self.backend())
        self.assertTrue(b.check_set('dc_5v', 1))
        self.done(b)
        b.shutdown()
        self.wait(lambda: b.closed)
        self.assertEqual(self.word_writes(POWER)[-1], 0)

    def test_check_start_refused_while_a_run_is_busy(self):
        b = self.backend(test='P02')
        self.assertTrue(b.start())
        self.assertFalse(b.can_check_start)
        self.assertFalse(b.check_start())
        self.wait(lambda: not b.busy, 30000)

    def test_real_hardware_needs_confirmation(self):
        b = self.backend()
        from src.common.testing import READY_REAL
        b.connection = READY_REAL
        self.assertFalse(b.check_start())
        self.assertIn('xác nhận', b.check_message)
        self.assertFalse(b.check_active)


class ChannelCheckPageTests(RunnerBase):
    def window(self, b):
        from src.ui.main_window import MainWindow
        w = MainWindow('test', backend=b)
        w.show()
        self.addCleanup(w.deleteLater)
        return w

    def test_page_buttons_drive_the_backend_and_leaving_the_page_ends_safely(self):
        b = self.backend()
        w = self.window(b)
        page = w.channel_check
        w._navigate(w.check_page_index)
        self.assertTrue(page.start_button.isEnabled())
        page.start_button.click()
        self.wait(lambda: b.check_active and b.check_op is None)
        row = page.output_rows['dc_5v']
        row['buttons'][0].click()  # Bật.
        self.wait(lambda: b.check_op is None and (b.check_state() or {}).get('dc_5v') == 1)
        self.assertEqual(row['state'].text(), 'BẬT')
        self.assertEqual((row['on'].property('lamp'), row['off'].property('lamp')), ('on', ''))
        off = page.output_rows['dc_27v']
        self.assertEqual((off['on'].property('lamp'), off['off'].property('lamp')), ('', 'off'))
        pin = page.output_rows['set_22']
        pin['combo'].setCurrentIndex(pin['combo'].findData('dac'))
        pin['buttons'][0].click()  # Ghi (DAC 0 V by default).
        self.wait(lambda: b.check_op is None and 'set_22' in (b.check_state() or {}))
        self.assertTrue(pin['state'].text().startswith('DAC'))
        page.input_combo.setCurrentIndex(page.input_combo.findData('xp1_26'))
        page.read_button.click()
        self.wait(lambda: b.check_reading is not None and b.check_op is None)
        self.assertIn('Mã thô', page.raw_label.text())
        page.adc_actual.setValue(1.0)
        page.adc_add.click()
        self.assertEqual(len(page.adc_points['xp1_26']), 1)
        self.assertEqual(page.adc_table.rowCount(), 1)  # Simulated raw 0: no fit from one zero point.
        self.assertIn('mã thô 0', page.adc_result.text())
        # DAC calibration tab: output a level, add the measured value.
        page.dac_pin.setCurrentIndex(page.dac_pin.findData('set_32'))
        page.dac_level.setValue(1.0)
        self.assertTrue(page.dac_out.isEnabled())
        page.dac_out.click()
        self.assertIn('nhả set_22', b.check_message)  # set_22 still holds the DAC: refused, nothing sent.
        pin['combo'].setCurrentIndex(0)
        pin['buttons'][0].click()  # set_22 open.
        self.wait(lambda: b.check_op is None and 'set_22' not in (b.check_state() or {}))
        page.dac_out.click()
        self.wait(lambda: b.check_op is None and 'set_32' in (b.check_state() or {}))
        self.assertIn(f'mã DAC {dac_code(1.0)}', page.dac_info.text())
        page.dac_actual.setValue(0.98)
        page.dac_add.click()
        self.assertEqual([(round(v, 3), c, a) for v, c, a in page.dac_points], [(round(dac_volts(dac_code(1.0)), 3), dac_code(1.0), 0.98)])
        self.assertIn('Đề xuất: scale', page.dac_result.text())
        page.dac_release.click()
        self.wait(lambda: b.check_op is None and 'set_32' not in (b.check_state() or {}))
        # Meters: no calibration tab.
        page.input_combo.setCurrentIndex(page.input_combo.findData('dc_u_p27'))
        self.assertFalse(page.tabs.isTabEnabled(0))
        # Leaving the page: full safe state, check mode over.
        w._navigate(0)
        self.wait(lambda: not b.check_active)
        self.assertEqual(self.word_writes(POWER)[-1], 0)
        w.close()
        self.wait(lambda: b.closed)

    def test_second_bench_builds_the_page_and_reads_its_adc(self):
        from tests.test_bench import alternative_profile
        b = self.backend(alternative_profile())
        w = self.window(b)
        page = w.channel_check
        self.assertEqual(set(page.inputs), {sid for sid, e in b.device.io_map.inputs.items() if e.get('kind') == 'adc'})
        self.assertTrue(b.check_start())
        self.wait(lambda: b.check_op is None)
        relay = next(s for s in page.output_rows if page.output_rows[s]['spec']['kind'] == 'bit')
        self.assertTrue(b.check_set(relay, 1))
        self.wait(lambda: b.check_op is None)
        self.assertTrue(b.check_read(next(iter(page.inputs))))
        self.wait(lambda: b.check_op is None and b.check_reading is not None)
        self.assertTrue(b.check_end())
        self.wait(lambda: not b.check_active)
        w.close()
        self.wait(lambda: b.closed)


if __name__ == '__main__':
    unittest.main()
