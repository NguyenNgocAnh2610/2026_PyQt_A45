"""Biên bản: hộp nhập thông tin riêng từng biên bản, hàm xuất Excel/PDF dùng chung (trang Kiểm tra, Lịch sử) và
khung thông tin cố định ở trang Cài đặt. Nội dung biên bản dựng ở `src/report.py`."""
from pathlib import Path
import zipfile

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from src.report import (
    EQUIP_FIELDS, ORG_FIELDS, SESSION_FIELDS, build_report, can_report, default_info, file_stem,
)


def session_bench(session):
    """(mã giá thử, tên khối) từ bản sao cấu hình trong phiên."""
    profile = session.get('profile') or {}
    return (profile.get('system') or {}).get('id', ''), (profile.get('target') or {}).get('name', '')


class ReportInfoDialog(QDialog):
    """Số biên bản, môi trường, kiểm tra bên ngoài/khả năng làm việc, người kiểm tra, kết luận."""

    def __init__(self, info, session, parent=None, *, pdf=True):
        super().__init__(parent)
        self.setObjectName('reportInfoDialog')
        self.setWindowTitle('Thông tin biên bản')
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)
        serial = session.get('serial') or '—'
        title = QLabel(f"{session_bench(session)[1]} · số hiệu {serial} · {session.get('mode', '')} · "
                       f"{'Mô phỏng' if session.get('simulation', True) else 'Mạch thật'} · kết quả "
                       f"{session.get('verdict', '')}")
        title.setWordWrap(True)
        title.setProperty('role', 'muted')
        layout.addWidget(title)
        form = QFormLayout()
        self.edits = {}
        for key, label in SESSION_FIELDS:
            edit = QLineEdit(info.get(key, ''))
            edit.setObjectName(f'report_{key}')
            if key in ('nhiet_do', 'do_am'):
                edit.setMaximumWidth(120)
            self.edits[key] = edit
            form.addRow(label, edit)
        layout.addLayout(form)
        self.xlsx = QCheckBox('Tạo file Excel')
        self.xlsx.setChecked(True)
        self.pdf = QCheckBox('Tạo file PDF (để in)')
        self.pdf.setChecked(pdf)
        row = QHBoxLayout()
        row.addWidget(self.xlsx)
        row.addWidget(self.pdf)
        row.addStretch()
        layout.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText('Lưu biên bản')
        buttons.button(QDialogButtonBox.Cancel).setText('Hủy')
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self):
        return {key: edit.text().strip() for key, edit in self.edits.items()}


def write_report(backend, session, settings, info, *, xlsx=True, pdf=True):
    """Lưu ``info`` vào phiên rồi ghi Excel/PDF vào thư mục biên bản. Trả về (danh sách file, lỗi)."""
    from src.report_pdf import write_pdf
    from src.report_xlsx import write_xlsx
    ok, reason = can_report(session)
    if not ok:
        return [], reason
    try:
        session = backend.store_report_info(session, info)
    except OSError as error:
        return [], f'Không lưu được thông tin biên bản vào phiên: {error}'
    settings.remember_operator(backend.username, info.get('nguoi_kiem_tra', ''))
    bench_id, target = session_bench(session)
    report = build_report(session, settings.fields(bench_id, target), info)
    folder = Path(settings.output_dir)
    paths = []
    try:
        if xlsx:
            paths.append(write_xlsx(report, settings.template, folder / f"{report['stem']}.xlsx"))
        if pdf:
            path = folder / f"{report['stem']}.pdf"
            write_pdf(report, path)
            paths.append(path)
    except PermissionError as error:
        return _remember(backend, session, paths), f'Không ghi được biên bản (file đang mở ở chương trình khác?): {error}'
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        return _remember(backend, session, paths), f'Không ghi được biên bản: {error}'
    return _remember(backend, session, paths), ''


def _remember(backend, session, paths):
    if paths:
        try:
            backend.store_report_files(session, paths)
        except OSError:
            pass  # Files are still found by name (report_paths) when the session is deleted.
    return paths


def report_paths(session, settings):
    """Các file biên bản đang có của một phiên: file đã ghi nhận trong phiên và file cùng tên ở thư mục biên bản."""
    candidates = [Path(p) for p in session.get('report_files') or []]
    folder = Path(settings.output_dir)
    candidates += [folder / f'{file_stem(session)}{suffix}' for suffix in ('.xlsx', '.pdf')]
    return [p for p in dict.fromkeys(candidates) if p.is_file()]


def delete_report_files(session, settings):
    """Xóa file biên bản của phiên. Trả về (đã xóa, [lỗi])."""
    removed, errors = [], []
    for path in report_paths(session, settings):
        try:
            path.unlink()
            removed.append(path)
        except OSError as error:
            errors.append(f'{path.name}: {error}')
    return removed, errors


def export_session(parent, backend, session, settings, *, pdf=True):
    """Hỏi thông tin biên bản rồi ghi file. (None, '') khi người dùng hủy."""
    ok, reason = can_report(session)
    if not ok:
        return None, reason
    dialog = ReportInfoDialog(default_info(session, settings, backend.username), session, parent, pdf=pdf)
    if dialog.exec() != QDialog.Accepted:
        return None, ''
    if not dialog.xlsx.isChecked() and not dialog.pdf.isChecked():
        return None, 'Chưa chọn loại file biên bản.'
    return write_report(backend, session, settings, dialog.values(),
                        xlsx=dialog.xlsx.isChecked(), pdf=dialog.pdf.isChecked())


def open_folder(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


class ReportSettingsPanel(QWidget):
    """Thông tin cố định của biên bản (trang Cài đặt). Đơn vị/người ký dùng chung; thông tin trang bị theo giá thử."""

    def __init__(self, settings, bench_id, target_name, parent=None):
        super().__init__(parent)
        self.settings, self.bench_id, self.target_name = settings, bench_id, target_name
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        self.edits = {}
        values = settings.fields(bench_id, target_name)
        for column, fields in enumerate((ORG_FIELDS, EQUIP_FIELDS)):
            for row, (key, label) in enumerate(fields):
                edit = QLineEdit(values.get(key, ''))
                edit.setObjectName(f'reportSetting_{key}')
                self.edits[key] = edit
                grid.addWidget(QLabel(label), row, column * 2)
                grid.addWidget(edit, row, column * 2 + 1)
        layout.addLayout(grid)
        self.output = QLineEdit(settings.output_dir)
        self.template = QLineEdit(settings.template)
        for row, (label, edit, pick) in enumerate((('Thư mục lưu biên bản', self.output, self._pick_folder),
                                                     ('Mẫu Excel', self.template, self._pick_template))):
            line = QHBoxLayout()
            line.addWidget(QLabel(label))
            line.addWidget(edit, 1)
            button = QPushButton('Chọn…')
            button.clicked.connect(pick)
            line.addWidget(button)
            layout.addLayout(line)
        actions = QHBoxLayout()
        self.save_button = QPushButton('Lưu thông tin biên bản')
        self.save_button.setObjectName('saveReportSettings')
        self.save_button.clicked.connect(self.save)
        self.status = QLabel()
        self.status.setProperty('role', 'muted')
        actions.addWidget(self.save_button)
        actions.addWidget(self.status, 1)
        layout.addLayout(actions)

    def _pick_folder(self):
        folder = QFileDialog.getExistingDirectory(self, 'Thư mục lưu biên bản', self.output.text())
        if folder:
            self.output.setText(folder)

    def _pick_template(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Mẫu biên bản Excel', self.template.text(), 'Excel (*.xlsx)')
        if path:
            self.template.setText(path)

    def save(self):
        self.settings.save_fields(self.bench_id, {k: e.text().strip() for k, e in self.edits.items()})
        self.settings.set_paths(self.output.text().strip(), self.template.text().strip())
        self.status.setText('Đã lưu. Áp dụng cho biên bản xuất từ bây giờ.')
