"""Biên bản (nội dung, Excel, PDF, in), trang Lịch sử / In / Tổng quan và nút Lưu lại kết quả. Không mở COM thật,
không gửi tới máy in thật (QPrinter ghi ra file PDF)."""
from copy import deepcopy
from pathlib import Path
import tempfile
import time
import unittest

from openpyxl import load_workbook
from PySide6.QtCore import QCoreApplication, QEvent, QSettings
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from src.backend import Backend
from src.common.testing import Mode
from src.report import (
    SIMULATION_MARK, ReportSettings, build_report, can_report, default_info, file_stem, report_rows,
)
from src.report_pdf import print_pdf, write_pdf
from src.report_xlsx import build_template, write_xlsx
from src.storage import list_sessions, read_session
from tests.bench_profiles import load_profile
from tests.test_bench import alternative_profile


def session_for(profile, attempts, **extra):
    """Phiên đã kết thúc, cùng dạng Backend lưu (bản sao cấu hình + các lần chạy)."""
    session = {
        'schema_version': 1, 'id': '0f1e2d3c-4b5a-4968-8776-655443322110',
        'started_at': '2026-12-15T02:00:15+00:00', 'ended_at': '2026-12-15T02:04:45+00:00',
        'operator': 'admin', 'serial': 'SN 01/A', 'mode': Mode.AUTO.value, 'simulation': True,
        'profile': deepcopy({'system': profile.system, 'target': profile.target, 'hardware': profile.hardware,
                             'mock': profile.fixtures}),
        'attempts': attempts, 'events': [], 'planned': [a['test_id'] for a in attempts], 'state': 'finished',
        'verdict': 'FAIL',
    }
    session.update(extra)
    return session


def measurement(signal, nominal, tolerance, value, status, step='S01', **extra):
    return dict(signal=signal, nominal=nominal, tolerance=tolerance, unit=extra.pop('unit', 'V'), step_id=step,
                step_title='', value=value, quality='valid', status=status, reason='', **extra)


def attempt(test_id, name, status, measurements):
    return dict(id=test_id, test_id=test_id, name=name, status=status, reason='', measurements=measurements)


FIXED = dict(don_vi_cap_tren='', don_vi='', dia_danh='', truong_phong='', giam_doc='', ten_trang_bi='Khối thử',
             ky_hieu='K-1', nuoc_san_xuat='', nam_san_xuat='', don_vi_su_dung='', phuong_phap='')
INFO = dict(so_bien_ban='07/BB', nhiet_do='25', do_am='70 %', ben_ngoai='Đạt', kha_nang='Đạt',
            nguoi_kiem_tra='Người kiểm', ket_luan='Không đạt yêu cầu kỹ thuật.')


class Helpers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        cls.profile = load_profile()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.backends, self.windows = [], []
        self.settings = ReportSettings(QSettings(str(self.folder / 'report.ini'), QSettings.IniFormat))
        self.settings.set_paths(str(self.folder / 'BienBan'), str(self.folder / 'mau.xlsx'))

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

    def wait(self, predicate, timeout=6000):
        start = time.monotonic()
        while not predicate() and (time.monotonic() - start) * 1000 < timeout:
            QTest.qWait(20)
        self.assertTrue(predicate(), 'Timed out waiting for asynchronous state')

    def a45_session(self, **extra):
        p01 = attempt('P01', 'Nguồn AC ba pha', 'PASS', [
            measurement('ac_u_a', 22, 2.2, 22.04, 'PASS', 'S01'),
            measurement('ac_u_a', 36, 3.6, 35.9, 'PASS', 'S02'),
        ])
        paused = attempt('P03', 'Bỏ', 'PAUSED', [])
        p03 = attempt('P03', 'Điện áp quy không', 'FAIL', [measurement('dc_i_n15', 1.37, 0.2, -1.05, 'FAIL',
                                                                        absolute=True, unit='A')])
        return session_for(self.profile, [p01, paused, p03], **extra)


class ReportContentTests(Helpers):
    def test_rows_group_tests_and_measurements_from_the_stored_profile(self):
        rows = report_rows(self.a45_session())
        self.assertEqual([(r['kind'], r['stt']) for r in rows],
                         [('group', 'I'), ('test', '1'), ('item', '1.1'), ('item', '1.2'), ('test', '2')])
        self.assertEqual(rows[0]['name'], 'NGUỒN VÀ TRUYỀN CẢM QUÁ TẢI')
        self.assertEqual(rows[1]['result'], 'Đạt')
        item = rows[2]
        self.assertNotIn('(', item['name'])  # Chỉ tên tín hiệu: không chân giắc, không "(bước N)".
        self.assertEqual((item['nominal'], item['min'], item['max']), ('22.0 V', '19.8', '24.2'))
        self.assertTrue(item['value'].endswith(' V') and item['value'].startswith('22.04'))
        single = rows[4]  # One measurement: merged on the test row; PAUSED attempt ignored.
        self.assertTrue(single['name'].startswith('Điện áp quy không: '))
        self.assertIn('−1.05', single['value'])
        self.assertNotIn('(', single['name'])
        self.assertEqual(single['result'], 'Không đạt')

    def test_default_values_print_like_measurements_and_simulation_is_marked(self):
        session = self.a45_session()
        session['attempts'][0]['measurements'][0]['quality'] = 'default'  # Ô nhập bỏ trống / mô-đun chưa gắn.
        session['defaults_used'] = True
        report = build_report(session, FIXED, INFO)
        text = repr(report)
        for word in ('chưa đo', 'mặc định', 'Chưa đo'):
            self.assertNotIn(word, text)
        self.assertTrue(report['simulation'])
        self.assertEqual(report['fields']['mo_phong'], SIMULATION_MARK)
        real = build_report(self.a45_session(simulation=False), FIXED, INFO)
        self.assertEqual(real['fields']['mo_phong'], '')
        self.assertFalse(real['simulation'])

    def test_adc_readings_replaced_by_the_nominal_are_reported_as_not_measured(self):
        absent = dict(source='adc-absent', read_value=1.82)
        session = session_for(self.profile, [
            attempt('P07', 'Động cơ M1/M2', 'PASS', [measurement('xp1_50', 8.5, 0.2, 8.5, 'PASS', **absent),
                                                     measurement('xp1_50', -8.5, 0.2, -8.5, 'PASS', 'S02')]),
            attempt('P08', 'Động cơ M3/M4', 'FAIL', [measurement('xp1_49', 8.5, 0.2, 8.5, 'PASS', **absent),
                                                     measurement('xp1_49', -8.5, 0.2, 1, 'FAIL', 'S02')]),
            attempt('P13', 'Quy không', 'PASS', [measurement('xp1_26', 0, 0.2, 0, 'PASS', **absent)]),
        ], verdict='PASS')
        rows = [r for r in report_rows(session) if r['kind'] != 'group']
        self.assertEqual([r['result'] for r in rows], ['Không đo', 'Không đo', 'Đạt', 'Không đạt', 'Không đo',
                                                       'Không đạt', 'Không đo'])
        self.assertEqual([rows[1]['value'], rows[4]['value'], rows[6]['value']], ['—'] * 3)
        self.assertEqual(rows[1]['nominal'], '8.5 V')
        self.assertEqual(default_info(session, self.settings)['ket_luan'],
                         'Chưa đủ căn cứ kết luận (3 điểm không đo).')

    def test_fields_dates_and_units(self):
        report = build_report(self.a45_session(), FIXED, INFO)
        f = report['fields']
        start = report['start']
        self.assertEqual(f['ngay_thang'], f'Ngày {start:%d} tháng {start:%m} năm {start:%Y}')
        self.assertEqual(build_report(self.a45_session(), dict(FIXED, dia_danh='Hà Nội'), INFO)['fields']['ngay_thang'],
                         f'Hà Nội, ngày {start:%d} tháng {start:%m} năm {start:%Y}')
        self.assertEqual(f['thoi_gian'], f"{start:%H:%M} - {report['end']:%H:%M %d/%m/%Y}")  # Cùng ngày.
        self.assertNotIn('ma_phien', f)
        self.assertEqual((f['nhiet_do'], f['do_am']), ('25 °C', '70 %'))
        self.assertEqual(f['so_hieu'], 'SN 01/A')
        self.assertIn('Kiểm tra tự động', f['phuong_phap'])
        self.assertEqual(file_stem(self.a45_session()), f'BB_SN-01-A_{start:%Y%m%d-%H%M%S}')

    def test_only_finished_test_runs_get_a_report(self):
        self.assertTrue(can_report(self.a45_session())[0])
        self.assertFalse(can_report(self.a45_session(mode=Mode.SELF.value))[0])
        self.assertIn('tự kiểm tra', can_report(self.a45_session(mode=Mode.SELF.value))[1])
        self.assertFalse(can_report(self.a45_session(state='running'))[0])
        self.assertFalse(can_report(None)[0])

    def test_default_info_reuses_saved_fields_and_suggests_conclusion(self):
        info = default_info(self.a45_session(verdict='PASS'), self.settings, 'admin')
        self.assertEqual((info['ket_luan'], info['nguoi_kiem_tra']), ('Đạt yêu cầu kỹ thuật.', 'admin'))
        self.settings.remember_operator('admin', 'Nguyễn Văn C')
        info = default_info(self.a45_session(report={'so_bien_ban': '9'}), self.settings, 'admin')
        self.assertEqual((info['so_bien_ban'], info['nguoi_kiem_tra']), ('9', 'Nguyễn Văn C'))

    def test_settings_keep_org_fields_shared_and_equipment_per_bench(self):
        values = self.settings.fields('a45', 'Khối 1101K-10')
        self.assertEqual(values['ten_trang_bi'], 'Khối 1101K-10')
        self.assertEqual(values['don_vi'], '')  # Người dùng tự nhập (2026-12-15).
        self.settings.save_fields('a45', dict(values, don_vi='Nhà máy X', ky_hieu='K10'))
        self.assertEqual(self.settings.fields('thermal', 'Cảm biến')['don_vi'], 'Nhà máy X')
        self.assertEqual(self.settings.fields('thermal', 'Cảm biến')['ky_hieu'], '')
        self.assertEqual(self.settings.fields('a45', '')['ky_hieu'], 'K10')

    def test_second_bench_rows_without_roman_group_prefix(self):
        profile = alternative_profile()
        session = session_for(profile, [attempt('T1', 'Sưởi', 'PASS',
                                                [measurement('j1_3', 20, 1, 20.25, 'PASS', unit='°C')])])
        rows = report_rows(session)
        self.assertEqual((rows[0]['stt'], rows[0]['name']), ('I', 'NHIỆT'))
        self.assertEqual(rows[1]['value'][-2:], '°C')


class ReportFileTests(Helpers):
    def test_excel_template_is_a4_times_new_roman_and_filled(self):
        template = build_template(self.folder / 'mau.xlsx')
        sheet = load_workbook(template).active
        self.assertEqual(str(sheet.page_setup.paperSize), str(sheet.PAPERSIZE_A4))
        self.assertEqual(sheet.page_setup.orientation, 'portrait')
        self.assertAlmostEqual(sheet.page_margins.left, 30 / 25.4, places=2)
        fonts = {c.font.name for row in sheet.iter_rows() for c in row if c.value}
        self.assertEqual(fonts, {'Times New Roman'})
        self.assertEqual(sheet['A9'].font.sz, 14)
        report = build_report(self.a45_session(), FIXED, INFO)
        path = write_xlsx(report, template, self.folder / 'out' / 'bb.xlsx')
        sheet = load_workbook(path).active
        values = [str(c.value) for row in sheet.iter_rows() for c in row if c.value is not None]
        self.assertFalse([v for v in values if '{' in v])
        self.assertIn('Số: 07/BB', values)
        self.assertIn(SIMULATION_MARK, values)
        self.assertIn('Kết luận: Không đạt yêu cầu kỹ thuật.', values)
        self.assertEqual(sheet.print_title_rows, '$20:$20')
        stt = [sheet.cell(r, 1).value for r in range(21, 21 + len(report['rows']))]
        self.assertEqual(stt, ['I', '1', '1.1', '1.2', '2'])
        self.assertEqual(sheet.cell(21 + len(report['rows']) + 3, 1).value, 'TRƯỞNG PHÒNG KCS')
        self.assertIn('B21:G21', {str(m) for m in sheet.merged_cells.ranges})
        self.assertIn(SIMULATION_MARK, values)
        # Số trang: đầu trang, căn giữa, trang 1 không đánh số; không chân trang.
        self.assertTrue(sheet.HeaderFooter.differentFirst)
        self.assertEqual(sheet.oddHeader.center.text, '&P')
        self.assertIsNone(sheet.firstHeader.center.text)
        self.assertIsNone(sheet.oddFooter.center.text)
        self.assertIsNone(sheet.oddFooter.right.text)
        self.assertEqual(sheet.cell(22, 2).font.sz, 13)

    def test_pdf_is_a4_with_date_time_and_simulation_mark_and_prints(self):
        report = build_report(self.a45_session(), FIXED, INFO)
        path = self.folder / 'bb.pdf'
        self.assertEqual(write_pdf(report, path), 1)
        doc = QPdfDocument()
        doc.load(str(path))
        self.assertEqual(doc.status(), QPdfDocument.Status.Ready)
        size = doc.pagePointSize(0)
        self.assertAlmostEqual(size.width(), 595, delta=2)
        self.assertAlmostEqual(size.height(), 842, delta=2)
        text = ' '.join(doc.getAllText(0).text().split())
        for expected in ('BIÊN BẢN KIỂM TRA KỸ THUẬT ĐO LƯỜNG', SIMULATION_MARK, report['fields']['thoi_gian'],
                         '07/BB', 'NGƯỜI KIỂM TRA'):
            self.assertIn(expected, text)
        for unwanted in ('Trang', 'Mã phiên', 'XP1-'):
            self.assertNotIn(unwanted, text)
        self.assertEqual(doc.metaData(QPdfDocument.MetaDataField.Title), report['title'])
        doc.close()
        # In: QPrinter ghi ra file PDF thay cho máy in thật.
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(self.folder / 'printed.pdf'))
        self.assertEqual(print_pdf(path, printer), 1)
        self.assertGreater((self.folder / 'printed.pdf').stat().st_size, 10000)
        with self.assertRaises(ValueError):
            print_pdf(self.folder / 'missing.pdf', printer)

    def test_long_report_repeats_header_and_keeps_signatures_together(self):
        session = self.a45_session()
        many = [measurement('ac_u_a', 22, 2.2, 20 + i / 100, 'PASS', f'S{i:02}') for i in range(1, 60)]
        session['attempts'][0]['measurements'] = many
        report = build_report(session, FIXED, INFO)
        path = self.folder / 'long.pdf'
        pages = write_pdf(report, path)
        self.assertGreaterEqual(pages, 2)
        doc = QPdfDocument()
        doc.load(str(path))
        texts = [' '.join(doc.getAllText(i).text().split()) for i in range(doc.pageCount())]
        self.assertTrue(all('GIÁ TRỊ ĐO' in t for t in texts if 'Kết luận' not in t))  # Header on every table page.
        for number in range(1, 60):  # No row split over two pages: each value on exactly one page.
            self.assertEqual(sum(f'{20 + number / 100:.2f} V' in t for t in texts), 1)
        self.assertFalse(texts[0].startswith('1 '))  # Trang 1 không đánh số; trang sau bắt đầu bằng số trang.
        self.assertTrue(all(t.startswith(f'{i} ') for i, t in enumerate(texts[1:], 2)))
        last = next(t for t in texts if 'Kết luận' in t)
        self.assertIn('TRƯỞNG PHÒNG KCS', last)
        doc.close()


class ReportFlowTests(Helpers):
    def backend(self, profile=None):
        b = Backend(profile or alternative_profile(), username='admin', storage_dir=str(self.folder / 'sessions'))
        self.backends.append(b)
        b.configure(serial_number='SAMPLE-001', time_scale=60.0, mode=Mode.AUTO)
        b.connect_device()
        self.wait(lambda: b.connection == 'Sẵn sàng · MÔ PHỎNG')
        return b

    def finished(self, b):
        self.assertTrue(b.start())
        self.wait(lambda: not b.busy and not b.store.busy, 20000)

    def test_save_button_writes_excel_and_pdf_and_history_lists_the_run(self):
        from src.ui.main_window import MainWindow
        from src.ui.widgets import report_dialog
        b = self.backend()
        window = MainWindow('admin', backend=b, report_settings=self.settings)
        self.windows.append(window)
        self.finished(b)
        calls = []

        def fake_export(parent, backend, session, settings, pdf=True):
            calls.append(session['id'])
            return report_dialog.write_report(backend, session, settings, dict(INFO, so_bien_ban='15'))

        original = report_dialog.export_session
        import src.ui.main_window as main_window
        main_window.export_session = fake_export
        try:
            window.save_button.click()
        finally:
            main_window.export_session = original
        self.wait(lambda: not b.store.busy)
        out = Path(self.settings.output_dir)
        stem = file_stem(b.session)
        self.assertTrue((out / f'{stem}.xlsx').exists())
        self.assertTrue((out / f'{stem}.pdf').exists())
        self.assertIn('Biên bản:', window.save_label.text())
        stored = read_session(Path(b.store.folder) / f"{b.session['id']}.json")
        self.assertEqual(stored['report']['so_bien_ban'], '15')
        # Lịch sử: liệt kê lượt, xem chi tiết; nút Xem / In mở trang In với đúng file.
        window._navigate(3)
        window.history.reload()
        self.assertEqual(window.history.table.rowCount(), 1)
        self.assertTrue(window.history.export_button.isEnabled())
        self.assertTrue(window.history.view_button.isEnabled())
        self.assertGreater(window.history.tree.topLevelItemCount(), 0)
        window.history.view_button.click()
        self.assertEqual(window.pages.currentIndex(), 4)
        self.assertEqual(Path(window.print_page.current), out / f'{stem}.pdf')
        self.assertTrue(window.print_page.print_button.isEnabled())
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(self.folder / 'printed.pdf'))
        self.assertEqual(window.print_page.send(printer), 1)
        window.print_page.refresh_files()
        self.assertEqual(window.print_page.list.count(), 1)
        window._navigate(2)
        window.overview.refresh_history()
        self.assertEqual(window.overview.cards['last'].value.text(), b.session['verdict'])
        self.assertEqual(window.overview.cards['today'].value.text(), '1 lượt')

    def test_history_lists_only_saved_runs_and_deletes_them_with_their_files(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QMessageBox
        from src.ui.main_window import MainWindow
        import src.ui.main_window as main_window
        from src.ui.widgets import report_dialog
        b = self.backend()
        window = MainWindow('admin', backend=b, report_settings=self.settings)
        self.windows.append(window)
        folder, out = Path(b.store.folder), Path(self.settings.output_dir)
        history = window.history

        def run(export):
            self.assertTrue(b.new_session())
            self.finished(b)
            with patch.object(main_window, 'export_session', export):
                window.save_button.click()
            self.wait(lambda: not b.store.busy)
            return deepcopy(b.session)

        self.assertTrue(b.new_session())
        self.finished(b)  # A: chạy xong nhưng không bấm Lưu lại kết quả.
        unsaved = deepcopy(b.session)
        history.reload()
        self.assertEqual(history.table.rowCount(), 0)
        self.assertFalse(history.delete_all_button.isEnabled())
        window.overview.refresh_history()
        self.assertEqual(window.overview.cards['last'].value.text(), 'Chưa có')
        with_files = run(lambda parent, backend, session, settings, pdf=True: report_dialog.write_report(
            backend, session, settings, dict(INFO)))  # B: lưu kèm biên bản Excel + PDF.
        stem = file_stem(with_files)
        files = [out / f'{stem}.xlsx', out / f'{stem}.pdf']
        self.assertTrue(all(p.exists() for p in files))
        self.assertEqual(sorted(read_session(folder / f"{with_files['id']}.json")['report_files']),
                         sorted(str(p) for p in files))
        plain = run(lambda *args, **kwargs: (None, ''))  # C: lưu, hủy hộp biên bản.
        self.assertTrue(plain.get('saved_at'))
        history.reload()
        self.assertEqual(history.table.rowCount(), 2)
        self.assertNotIn(unsaved['id'], [s['id'] for s in history.sessions])
        # Xóa lượt B (đang xem PDF ở trang In): file phiên + Excel + PDF đều mất.
        window.print_page.open_file(files[1])
        history.table.selectRow(next(i for i, s in enumerate(history.shown) if s['id'] == with_files['id']))
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.No):
            history.delete_button.click()
        self.assertEqual(history.table.rowCount(), 2)  # Không đồng ý: không xóa gì.
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes):
            history.delete_button.click()
        self.assertEqual(history.table.rowCount(), 1)
        self.assertFalse(any(p.exists() for p in files))
        self.assertFalse((folder / f"{with_files['id']}.json").exists())
        self.assertIsNone(window.print_page.current)
        self.assertIn('Đã xóa 1 lượt, 2 file', history.note.text())
        # Xóa toàn bộ: cả lượt đang mở (đã kết thúc) và checkpoint của lượt chưa lưu.
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes):
            history.delete_all_button.click()
        self.assertEqual(history.table.rowCount(), 0)
        self.assertEqual(list(folder.glob('*.json')), [])
        self.assertNotIn('saved_at', b.session)

    def test_running_session_cannot_be_deleted(self):
        b = self.backend()
        self.assertTrue(b.start())
        b.save_again()
        self.assertIn('đang chạy', b.delete_session(deepcopy(b.session)))
        self.wait(lambda: not b.busy and not b.store.busy, 20000)

    def test_self_test_saves_the_session_without_a_report(self):
        from src.ui.main_window import MainWindow
        b = self.backend()
        b.configure(mode=Mode.SELF, serial_number='')
        window = MainWindow('admin', backend=b, report_settings=self.settings)
        self.windows.append(window)
        self.finished(b)
        window.save_button.click()
        self.assertIn('tự kiểm tra', window.save_label.text())
        self.assertFalse(Path(self.settings.output_dir).exists())

    def test_history_report_info_rewrites_an_earlier_session_in_place(self):
        b = self.backend()
        self.finished(b)
        first = deepcopy(b.session)
        b.new_session()
        updated = b.store_report_info(first, dict(INFO))
        self.assertEqual(updated['report']['so_bien_ban'], '07/BB')
        stored = read_session(Path(b.store.folder) / f"{first['id']}.json")
        self.assertEqual(stored['report']['so_bien_ban'], '07/BB')
        self.assertEqual(stored['attempts'], first['attempts'])
        self.assertEqual(len(list_sessions(b.store.folder)), 1)

    def test_settings_panel_saves_fixed_fields(self):
        from src.ui.widgets.report_dialog import ReportSettingsPanel
        panel = ReportSettingsPanel(self.settings, 'thermal', 'Cảm biến nhiệt')
        self.windows.append(panel)
        self.assertEqual(panel.edits['ten_trang_bi'].text(), 'Cảm biến nhiệt')
        panel.edits['don_vi'].setText('Nhà máy X')
        panel.output.setText(str(self.folder / 'khac'))
        panel.save_button.click()
        self.assertEqual(self.settings.fields('thermal', '')['don_vi'], 'Nhà máy X')
        self.assertEqual(self.settings.output_dir, str(self.folder / 'khac'))


if __name__ == '__main__':
    unittest.main()
