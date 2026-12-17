"""Công cụ cấu hình mô-đun đo (tools/meter_config.py): khung Modbus theo đúng ví dụ trong tài liệu mô-đun
(module/*.pdf), nhận dạng mã baud hai bản tài liệu, nhận khung chia nhiều đoạn, cửa sổ dựng được. Không mở COM."""
import importlib.util
import unittest
from pathlib import Path

from PySide6.QtWidgets import QApplication

_spec = importlib.util.spec_from_file_location(
    'meter_config', Path(__file__).resolve().parents[1] / 'tools' / 'meter_config.py')
mc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mc)


class FrameTests(unittest.TestCase):
    def test_frames_match_the_module_documentation(self):
        self.assertEqual(mc.adu(1, mc.pdu_read(14, 1)).hex().upper(), '0103000E0001E5C9')
        self.assertEqual(mc.adu(1, mc.pdu_read(4, 2)).hex().upper(), '01030004000285CA')
        self.assertEqual(mc.adu(1, mc.pdu_write_one(4, 2)).hex().upper(), '01060004000249CA')
        self.assertEqual(mc.adu(1, mc.pdu_write_one(5, 0x30)).hex().upper(), '01060005003099DF')

    def test_reply_parsing(self):
        request = bytes.fromhex('0103000E0001E5C9')
        result, error = mc.parse_reply(request, bytes.fromhex('01030205DCBA8D'))
        self.assertEqual((result, error), ({'values': [1500]}, ''))  # Tài liệu: 1500 → 15.00 A.
        self.assertIn('CRC', mc.parse_reply(request, bytes.fromhex('01030205DCBA8E'))[1])
        exception = mc.adu(1, bytes([0x83, 0x02]))
        self.assertIn('02h', mc.parse_reply(request, exception)[1])
        self.assertIn('địa chỉ 2', mc.parse_reply(request, mc.adu(2, bytes([3, 2, 5, 0xDC])))[1])
        write = bytes.fromhex('01060004000249CA')
        self.assertEqual(mc.parse_reply(write, write), ({'values': []}, ''))
        many = mc.adu(1, mc.pdu_write_many(23, [1, 2]))
        self.assertEqual(mc.parse_reply(many, mc.adu(1, many[1:6]))[1], '')

    def test_baud_codes_of_both_documents(self):
        self.assertEqual(mc.baud_from_code(0x60), (9600, 'div100'))   # Bản A: 01030400010060… → 9600.
        self.assertEqual(mc.baud_from_code(3), (9600, 'index'))       # Bản B: 01030400010003… → 9600.
        self.assertEqual(mc.baud_from_code(0x480), (115200, 'div100'))
        self.assertEqual(mc.baud_from_code(99), (None, None))
        self.assertEqual((mc.baud_code(4800, 'div100'), mc.baud_code(4800, 'index')), (0x30, 2))

    def test_values_and_floats(self):
        self.assertEqual(mc.int16(0xFE13), -493)  # Ví dụ phản hồi FE13 trong tài liệu: số âm.
        for low_first in (True, False):
            words = mc.float_to_words(20.5, low_first)
            self.assertEqual(mc.words_to_float(words, low_first), 20.5)
        self.assertEqual(mc.float_to_words(1.0), [0x0000, 0x3F80])  # Word thấp trước.


class ConversionTests(unittest.TestCase):
    def test_scale_follows_the_rated_range_not_the_module_kind(self):
        # Tài liệu bản A mục 2.1.1: dải ≤ 300 → 2 số lẻ (× 0.01); > 300 → 1 số lẻ (× 0.1).
        self.assertEqual((mc.doc_scale(10), mc.doc_scale(300), mc.doc_scale(500)), (0.01, 0.01, 0.1))
        self.assertEqual(mc.format_value(1500 * 0.01, 'A', 0.01), '15.00 A')
        self.assertEqual(mc.format_value(-493 * 0.1, 'V', 0.1), '-49.3 V')

    def test_full_scale_count_checks_the_label(self):
        # Đo thực tế 2026-12-15: ID 31 (dòng AC) mã toàn thang 1000, ID 21 (áp AC) 20000.
        self.assertEqual(mc.range_check(1000, 10), (True, 10.0))
        self.assertEqual(mc.range_check(20000, 200), (True, 200.0))
        self.assertFalse(mc.range_check(1000, 20)[0])
        self.assertEqual(mc.words_to_float([16384, 18076]), 20000.0)
        self.assertEqual(mc.words_to_float([0, 17530]), 1000.0)


class MasterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_reply_split_in_chunks_completes_once(self):
        rtu = mc.RtuMaster()
        replies = []
        rtu.current = dict(frame=bytes.fromhex('0103000E0001E5C9'), timeout=500,
                           callback=lambda result, error: replies.append((result, error)))
        rtu.feed(bytes.fromhex('0103'))
        rtu.feed(bytes.fromhex('0205'))
        self.assertEqual(replies, [])
        rtu.feed(bytes.fromhex('DCBA8D'))
        self.assertEqual(replies, [({'values': [1500]}, '')])
        self.assertIsNone(rtu.current)
        rtu.feed(bytes.fromhex('FF'))  # Byte lạ ngoài giao dịch: bỏ qua.
        self.assertEqual(len(replies), 1)

    def test_request_without_open_port_reports_error(self):
        rtu = mc.RtuMaster()
        errors = []
        rtu.request(1, mc.pdu_read(14, 1), lambda result, error: errors.append(error))
        self.assertEqual(errors, ['Chưa mở cổng COM'])

    def test_read_value_shows_raw_bytes_and_computed_value(self):
        window = mc.MeterConfigWindow()
        sent = []

        class FakePort:  # Cổng đã mở; ghi lại khung gửi.
            def isOpen(self):
                return True

            def clear(self):
                pass

            def write(self, data):
                sent.append(bytes(data))

        window.rtu.port = FakePort()
        window.address_spin.setValue(1)
        window.read_value()
        self.assertEqual(sent, [bytes.fromhex('0103000E0001E5C9')])
        self.assertEqual(window.value_tx.text(), '01 03 00 0E 00 01 E5 C9')
        window.rtu.feed(bytes.fromhex('01030205DCBA8D'))
        self.assertEqual(window.value_rx.text(), '01 03 02 05 DC BA 8D')
        self.assertEqual([window.value_table.item(0, c).text() for c in (1, 2, 3)], ['0x05DC', '1500', '15.0000'])
        window.rtu.timer.stop()
        window.rtu.port = mc.QSerialPort()
        window.close()
        window.deleteLater()

    def test_module_kind_range_and_channels_drive_the_reading(self):
        from PySide6.QtCore import QSettings
        import tempfile, os
        folder = tempfile.mkdtemp()
        settings = QSettings(os.path.join(folder, 'm.ini'), QSettings.IniFormat)
        window = mc.MeterConfigWindow(settings)
        sent = []

        class FakePort:
            def isOpen(self):
                return True

            def clear(self):
                pass

            def write(self, data):
                sent.append(bytes(data))

        window.rtu.port = FakePort()
        window.address_spin.setValue(21)
        window.kind_combo.setCurrentIndex(window.kind_combo.findData('ac_u'))
        window.range_spin.setValue(500)  # > 300 → × 0.1.
        self.assertIn('0.1', window.scale_label.text())
        window.value_count.setValue(1)
        window.read_value()
        self.assertEqual(sent[-1], mc.adu(21, mc.pdu_read(14, 1)))
        window.rtu.feed(mc.adu(21, bytes([3, 2, 0x01, 0x68])))  # 360 → 36.0 V.
        self.assertEqual(window.big_values[0][1].text(), '36.0 V')
        window.range_spin.setValue(200)  # Đọc dải: mã 20000 khớp 200 V.
        window.read_range()
        self.assertEqual(sent[-1], mc.adu(21, mc.pdu_read(23, 2)))
        window.rtu.feed(mc.adu(21, bytes([3, 4, 0x40, 0x00, 0x46, 0x9C])))
        self.assertIn('khớp dải', window.range_result.text())
        window.watch_add_current()
        self.assertEqual(window.watch_table.rowCount(), 1)
        settings.sync()
        again = mc.MeterConfigWindow(QSettings(os.path.join(folder, 'm.ini'), QSettings.IniFormat))
        self.assertEqual(again.watch_rows, [dict(address=21, kind='ac_u', count=1, rated=200.0)])
        again.close()
        again.deleteLater()
        window.rtu.timer.stop()
        window.rtu.port = mc.QSerialPort()
        window.close()
        window.deleteLater()

    def test_window_builds_with_actions_disabled_until_port_opens(self):
        window = mc.MeterConfigWindow()
        self.assertFalse(window.read_button.isEnabled())
        self.assertFalse(window.write_address_button.isEnabled())
        self.assertEqual(window.value_register.value(), 14)
        self.assertEqual(window.baud_combo.currentData(), 9600)
        window.close()
        window.deleteLater()


if __name__ == '__main__':
    unittest.main()
