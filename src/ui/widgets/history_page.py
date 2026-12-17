"""Trang "Lịch sử": các lượt kiểm tra người dùng đã bấm "Lưu lại kết quả" (`storage.is_saved`), lọc theo
ngày/serial/kết quả/chế độ, xem chi tiết từng bài và số đo, xuất biên bản Excel/PDF, xóa từng lượt hoặc toàn bộ
(kèm file Excel/PDF của lượt đó). Ghi lại phiên chỉ khi lưu thông tin biên bản (`Backend.store_report_info`)."""
from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDateEdit, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from src.common.models import limit_text
from src.common.testing import Mode
from src.report import RESULT_TEXT, can_report, file_stem, local_time
from src.storage import delete_session_file, is_saved, list_sessions
from src.ui.widgets.report_dialog import delete_report_files, export_session, open_folder, report_paths

VERDICTS = ('PASS', 'FAIL', 'ERROR', 'ABORTED', 'Chưa đầy đủ')
COLUMNS = ('Bắt đầu', 'Kết thúc', 'Số serial', 'Chế độ', 'Nguồn', 'Kết quả', 'Số bài', 'Người kiểm')


def _panel(title):
    box = QFrame()
    box.setProperty('panel', True)
    layout = QVBoxLayout(box)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(8)
    label = QLabel(title)
    label.setProperty('panelTitle', True)
    layout.addWidget(label)
    return box, layout


def _when(text, fmt='%d/%m/%Y %H:%M:%S'):
    moment = local_time(text)
    return moment.strftime(fmt) if moment else ''


class HistoryPage(QWidget):
    pdf_ready = Signal(str)  # Bấm "Xem / In biên bản": trang In / Xuất file mở file PDF này.
    releasing = Signal(list)  # Ngay trước khi xóa các file này (trang In đóng file đang xem).

    def __init__(self, backend, settings, parent=None):
        super().__init__(parent)
        self.setObjectName('historyPage')
        self.backend, self.settings = backend, settings
        self._cache = {}
        self.sessions, self.shown = [], []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        filters = QHBoxLayout()
        today = QDate.currentDate()
        self.date_from, self.date_to = QDateEdit(today.addDays(-30)), QDateEdit(today)
        for edit in (self.date_from, self.date_to):
            edit.setCalendarPopup(True)
            edit.setDisplayFormat('dd/MM/yyyy')
            edit.dateChanged.connect(self.apply_filter)
        self.serial = QLineEdit()
        self.serial.setPlaceholderText('Số serial')
        self.serial.setClearButtonEnabled(True)
        self.serial.setMinimumWidth(160)
        self.serial.textChanged.connect(self.apply_filter)
        self.verdict = QComboBox()
        self.verdict.addItem('Mọi kết quả', None)
        for verdict in VERDICTS:
            self.verdict.addItem(verdict, verdict)
        self.mode = QComboBox()
        self.mode.addItem('Mọi chế độ', None)
        for mode in Mode:
            self.mode.addItem(mode.value, mode.value)
        self.source = QComboBox()
        for text, value in (('Mạch thật và mô phỏng', None), ('Mạch thật', False), ('Mô phỏng', True)):
            self.source.addItem(text, value)
        for combo in (self.verdict, self.mode, self.source):
            combo.currentIndexChanged.connect(self.apply_filter)
        refresh = QPushButton('Làm mới')
        refresh.clicked.connect(self.reload)
        self.delete_button = QPushButton('Xóa lượt đã chọn')
        self.delete_button.setObjectName('historyDelete')
        self.delete_button.setToolTip('Xóa lượt kiểm tra đang chọn khỏi lịch sử, kèm file Excel/PDF biên bản của lượt.')
        self.delete_button.clicked.connect(self.delete_selected)
        self.delete_all_button = QPushButton('Xóa toàn bộ lịch sử')
        self.delete_all_button.setObjectName('historyDeleteAll')
        self.delete_all_button.setToolTip('Xóa mọi lượt kiểm tra và file Excel/PDF biên bản của chúng.')
        self.delete_all_button.clicked.connect(self.delete_all)
        for text, widget in (('Từ', self.date_from), ('đến', self.date_to)):
            filters.addWidget(QLabel(text))
            filters.addWidget(widget)
        for widget in (self.serial, self.verdict, self.mode, self.source):
            filters.addWidget(widget)
        filters.addStretch()
        filters.addWidget(refresh)
        layout.addLayout(filters)

        split = QSplitter(Qt.Vertical)
        list_box, list_layout = _panel('Các lượt kiểm tra')
        self.count = QLabel()
        self.count.setProperty('role', 'muted')
        list_layout.addWidget(self.count)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setObjectName('historyTable')
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemSelectionChanged.connect(self._show_detail)
        list_layout.addWidget(self.table, 1)
        split.addWidget(list_box)
        detail_box, detail_layout = _panel('Chi tiết lượt kiểm tra')
        self.summary = QLabel('Chọn một lượt kiểm tra.')
        self.summary.setWordWrap(True)
        self.summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        detail_layout.addWidget(self.summary)
        self.tree = QTreeWidget()
        self.tree.setObjectName('historyDetail')
        self.tree.setHeaderLabels(['Bài / Bước / Tín hiệu', 'Giá trị', 'Giới hạn', 'Kết quả', 'Ghi chú'])
        self.tree.setAlternatingRowColors(True)
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tree.header().setStretchLastSection(True)
        detail_layout.addWidget(self.tree, 1)
        actions = QHBoxLayout()
        self.export_button = QPushButton('▤  Xuất biên bản (Excel + PDF)')
        self.export_button.setObjectName('historyExport')
        self.export_button.clicked.connect(self.export_selected)
        self.view_button = QPushButton('Xem / In biên bản')
        self.view_button.clicked.connect(self._view_pdf)
        folder = QPushButton('Mở thư mục biên bản')
        folder.clicked.connect(lambda: open_folder(self.settings.output_dir))
        self.note = QLabel()
        self.note.setProperty('role', 'muted')
        self.note.setWordWrap(True)
        for widget in (self.export_button, self.view_button, folder):
            actions.addWidget(widget)
        actions.addWidget(self.note, 1)
        actions.addWidget(self.delete_button)
        actions.addWidget(self.delete_all_button)
        detail_layout.addLayout(actions)
        split.addWidget(detail_box)
        split.setSizes([360, 420])
        layout.addWidget(split, 1)
        self._update_actions()

    # Dữ liệu
    def showEvent(self, event):
        super().showEvent(event)
        self.reload()

    def reload(self):
        selected = self.selected_session()
        sessions = list_sessions(self.backend.store.folder, self._cache)
        live = self.backend.session  # Lượt đang mở: trạng thái thật thay cho bản đọc từ file.
        if live is not None:
            sessions = [s for s in sessions if s.get('id') != live.get('id')]
            if is_saved(live):
                sessions.insert(0, deepcopy(live))
        self.sessions = [s for s in sessions if is_saved(s)]
        if self.sessions:  # Mở rộng ngày bắt đầu nếu mọi lượt cũ hơn khoảng đang lọc.
            newest = local_time(self.sessions[0].get('started_at'))
            if newest and QDate(newest.year, newest.month, newest.day) < self.date_from.date():
                self.date_from.setDate(QDate(newest.year, newest.month, newest.day))
        self.apply_filter(keep=selected.get('id') if selected else None)

    def _match(self, session):
        start = local_time(session.get('started_at'))
        if start is None:
            return False
        day = QDate(start.year, start.month, start.day)
        if not self.date_from.date() <= day <= self.date_to.date():
            return False
        text = self.serial.text().strip().lower()
        if text and text not in str(session.get('serial') or '').lower():
            return False
        for combo, value in ((self.verdict, session.get('verdict')), (self.mode, session.get('mode')),
                             (self.source, bool(session.get('simulation', True)))):
            if combo.currentData() is not None and combo.currentData() != value:
                return False
        return True

    def apply_filter(self, *_args, keep=None):
        self.shown = [s for s in self.sessions if self._match(s)]
        self.table.setRowCount(len(self.shown))
        for row, session in enumerate(self.shown):
            attempts = [a for a in session.get('attempts', []) if a.get('status') != 'PAUSED']
            cells = (_when(session.get('started_at')), _when(session.get('ended_at'), '%H:%M:%S'),
                     str(session.get('serial') or '—'), session.get('mode', ''),
                     'Mô phỏng' if session.get('simulation', True) else 'Mạch thật', session.get('verdict', ''),
                     str(len({a['test_id'] for a in attempts})), session.get('operator', ''))
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if column == 5:
                    item.setForeground(Qt.green if text == 'PASS' else Qt.yellow if text == 'Chưa đầy đủ'
                                       else Qt.red if text in ('FAIL', 'ERROR') else Qt.gray)
                self.table.setItem(row, column, item)
        self.count.setText(f'{len(self.shown)} / {len(self.sessions)} lượt')
        index = next((i for i, s in enumerate(self.shown) if s.get('id') == keep), 0 if self.shown else -1)
        if index >= 0:
            self.table.blockSignals(True)
            self.table.selectRow(index)
            self.table.blockSignals(False)
        self._show_detail()

    def selected_session(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        return self.shown[rows[0].row()] if rows and rows[0].row() < len(self.shown) else None

    def _pdf_path(self, session):
        return Path(self.settings.output_dir) / f'{file_stem(session)}.pdf'

    def _show_detail(self):
        session = self.selected_session()
        self.tree.clear()
        if session is None:
            self.summary.setText('Chọn một lượt kiểm tra.')
            self._update_actions()
            return
        report = session.get('report') or {}
        end = _when(session.get('ended_at'), '%H:%M:%S')
        lines = [f"Lượt {_when(session.get('started_at'))}{' – ' + end if end else ''} · "
                 f"{session.get('mode', '')} · {'Mô phỏng' if session.get('simulation', True) else 'Mạch thật'} · "
                 f"kết quả {session.get('verdict', '')}",
                 f"Số serial {session.get('serial') or '—'} · người kiểm {session.get('operator', '')} · "
                 f"mã phiên {session.get('id', '')[:8]}"]
        if report.get('so_bien_ban'):
            lines.append(f"Biên bản số {report['so_bien_ban']}")
        if session.get('recovery_note'):
            lines.append(session['recovery_note'])
        self.summary.setText('\n'.join(lines))
        signals = {s['id']: s for s in ((session.get('profile') or {}).get('system') or {}).get('signals', [])}
        for attempt in session.get('attempts', []):
            if attempt.get('status') == 'PAUSED':
                continue
            status = attempt.get('status', '')
            top = QTreeWidgetItem([f"{attempt['test_id']} · {attempt.get('name', '')}", '', '',
                                   RESULT_TEXT.get(status, status), attempt.get('reason', '')])
            for m in attempt.get('measurements', []):
                signal = signals.get(m['signal'], {})
                unit = m.get('unit') or signal.get('unit', '')
                value = '—' if m.get('value') is None else f"{m['value']:g} {unit}".strip()
                QTreeWidgetItem(top, [f"{m.get('step_id', '')} · {signal.get('label', m['signal'])}", value,
                                      limit_text(m.get('nominal'), m.get('tolerance'), unit),
                                      RESULT_TEXT.get(m.get('status'), m.get('status', '')), ''])
            self.tree.addTopLevelItem(top)
        self.tree.expandAll()
        self._update_actions()

    def _update_actions(self):
        session = self.selected_session()
        ok, reason = can_report(session) if session else (False, '')
        self.export_button.setEnabled(ok)
        self.view_button.setEnabled(bool(session) and self._pdf_path(session).exists())
        self.delete_button.setEnabled(session is not None)
        self.delete_all_button.setEnabled(bool(self.sessions))
        self.note.setText('' if ok or not session else reason)

    # Thao tác
    def export_selected(self):
        session = self.selected_session()
        if session is None:
            return
        paths, error = export_session(self, self.backend, session, self.settings)
        if error:
            QMessageBox.warning(self, 'Biên bản', error)
        if paths:
            self.reload()
            self.note.setText('Đã lưu: ' + ', '.join(Path(p).name for p in paths))

    def _confirm(self, text):
        answer = QMessageBox.question(self, 'Xóa lịch sử', text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return answer == QMessageBox.Yes

    def _delete(self, session):
        """Xóa một lượt và file biên bản của nó. Trả về (đã xóa lượt?, số file đã xóa, [lỗi])."""
        files = report_paths(session, self.settings)
        self.releasing.emit([str(p) for p in files])
        error = self.backend.delete_session(session)
        if error:
            return False, 0, [error]
        removed, errors = delete_report_files(session, self.settings)
        return True, len(removed), errors

    def _finish_delete(self, sessions, files, errors):
        self.reload()
        text = f'Đã xóa {sessions} lượt, {files} file biên bản.'
        self.note.setText(text if not errors else text + ' Lỗi: ' + '; '.join(errors))
        if errors:
            QMessageBox.warning(self, 'Xóa lịch sử', '\n'.join(errors))

    def delete_selected(self):
        session = self.selected_session()
        if session is None:
            return
        files = report_paths(session, self.settings)
        if not self._confirm(f"Xóa lượt kiểm tra {_when(session.get('started_at'))} · số serial "
                             f"{session.get('serial') or '—'} khỏi lịch sử"
                             + (f" và {len(files)} file biên bản ({', '.join(p.name for p in files)})" if files else '')
                             + '?\nKhông khôi phục được.'):
            return
        deleted, count, errors = self._delete(session)
        self._finish_delete(int(deleted), count, errors)

    def delete_all(self):
        if not self.sessions:
            return
        files = sum(len(report_paths(s, self.settings)) for s in self.sessions)
        if not self._confirm(f'Xóa toàn bộ {len(self.sessions)} lượt kiểm tra trong lịch sử và {files} file biên bản '
                             f'(Excel/PDF)?\nKhông khôi phục được.'):
            return
        deleted, removed, errors = 0, 0, []
        for session in list(self.sessions):
            done, count, problems = self._delete(session)
            deleted, removed, errors = deleted + done, removed + count, errors + problems
        # Dọn cả checkpoint tự động của các lượt chưa bấm lưu (không hiện ở đâu), trừ lượt đang mở.
        live = self.backend.session.get('id') if self.backend.session else None
        for session in list_sessions(self.backend.store.folder, {}):
            if session.get('id') != live and not is_saved(session):
                try:
                    delete_session_file(self.backend.store.folder, session['id'])
                except (OSError, ValueError, KeyError):
                    pass
        self._finish_delete(deleted, removed, errors)

    def _view_pdf(self):
        session = self.selected_session()
        if session is not None and self._pdf_path(session).exists():
            self.pdf_ready.emit(str(self._pdf_path(session)))
