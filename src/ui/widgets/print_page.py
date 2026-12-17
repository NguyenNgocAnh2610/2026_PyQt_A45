"""Trang "In / Xuất file": danh sách biên bản PDF trong thư mục biên bản (hoặc chọn một file PDF bất kỳ), xem trước
và in ra máy in đã cài trên Windows (`src/report_pdf.print_pdf`). Biên bản được tạo ở trang Kiểm tra (nút Lưu lại kết
quả) hoặc trang Lịch sử."""
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPageSize
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrinterInfo
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QSplitter, QVBoxLayout, QWidget,
)

from src.report_pdf import print_pdf
from src.ui.widgets.report_dialog import open_folder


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


class PrintPage(QWidget):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setObjectName('printPage')
        self.settings = settings
        self.current = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        split = QSplitter(Qt.Horizontal)
        files_box, files = _panel('Biên bản PDF')
        self.folder = QLabel()
        self.folder.setProperty('role', 'muted')
        self.folder.setWordWrap(True)
        files.addWidget(self.folder)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText('Lọc theo tên file / số serial / ngày (yyyymmdd)')
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self.refresh_files)
        files.addWidget(self.filter)
        self.list = QListWidget()
        self.list.setObjectName('pdfList')
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.currentItemChanged.connect(self._selected)
        files.addWidget(self.list, 1)
        row = QHBoxLayout()
        for text, slot in (('Làm mới', self.refresh_files), ('Chọn file PDF…', self.choose_file),
                           ('Mở thư mục', lambda: open_folder(self.settings.output_dir))):
            button = QPushButton(text)
            button.clicked.connect(slot)
            row.addWidget(button)
        files.addLayout(row)
        split.addWidget(files_box)

        view_box, view = _panel('Xem trước')
        self.title = QLabel('Chưa chọn file.')
        self.title.setWordWrap(True)
        self.title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        view.addWidget(self.title)
        self.document = QPdfDocument(self)
        self.view = QPdfView()
        self.view.setObjectName('pdfView')
        self.view.setDocument(self.document)
        self.view.setPageMode(QPdfView.PageMode.MultiPage)
        self.view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        view.addWidget(self.view, 1)
        actions = QHBoxLayout()
        self.print_button = QPushButton('⎙  In…')
        self.print_button.setObjectName('printButton')
        self.print_button.clicked.connect(self.print_current)
        self.open_button = QPushButton('Mở bằng ứng dụng khác')
        self.open_button.clicked.connect(self._open_external)
        self.status = QLabel()
        self.status.setProperty('role', 'muted')
        self.status.setWordWrap(True)
        actions.addWidget(self.print_button)
        actions.addWidget(self.open_button)
        actions.addWidget(self.status, 1)
        view.addLayout(actions)
        split.addWidget(view_box)
        split.setSizes([360, 900])
        layout.addWidget(split)
        self._update_actions()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_files()

    def refresh_files(self):
        folder = Path(self.settings.output_dir)
        self.folder.setText(f'Thư mục: {folder}')
        text = self.filter.text().strip().lower()
        try:
            files = sorted(folder.glob('*.pdf'), key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            files = []
        keep = self.current
        self.list.blockSignals(True)
        self.list.clear()
        for path in files:
            if text and text not in path.name.lower():
                continue
            stamp = datetime.fromtimestamp(path.stat().st_mtime)
            item = QListWidgetItem(f'{path.name}\n{stamp:%d/%m/%Y %H:%M}')
            item.setData(Qt.UserRole, str(path))
            self.list.addItem(item)
            if keep and Path(keep) == path:
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)

    def _selected(self, item, _previous=None):
        if item is not None:
            self.open_file(item.data(Qt.UserRole))

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Chọn file PDF', self.settings.output_dir, 'PDF (*.pdf)')
        if path:
            self.open_file(path)

    def open_file(self, path):
        """Xem trước ``path`` (gọi từ trang Lịch sử hoặc danh sách)."""
        self.document.close()
        self.current = None
        if not path or not Path(path).exists():
            self.title.setText('Không tìm thấy file.')
            self._update_actions()
            return False
        # Nạp vào bộ nhớ: không giữ file mở, trang Lịch sử xóa được biên bản đang xem (Windows khóa file đang mở).
        try:
            data = Path(path).read_bytes()
        except OSError as error:
            self.title.setText(f'Không đọc được file PDF: {error}')
            self._update_actions()
            return False
        if getattr(self, '_buffer', None) is not None:
            self._buffer.deleteLater()
        self._buffer = QBuffer(self)
        self._buffer.setData(QByteArray(data))
        self._buffer.open(QIODevice.ReadOnly)
        self.document.load(self._buffer)
        if self.document.status() != QPdfDocument.Status.Ready:
            self.title.setText(f'Không đọc được file PDF: {path}')
            self._update_actions()
            return False
        self.current = str(path)
        self.title.setText(f'{Path(path).name} · {self.document.pageCount()} trang\n{path}')
        self.status.setText('')
        for index in range(self.list.count()):
            if Path(self.list.item(index).data(Qt.UserRole)) == Path(path):
                self.list.blockSignals(True)
                self.list.setCurrentRow(index)
                self.list.blockSignals(False)
        self._update_actions()
        return True

    def release(self, paths):
        """Đóng file đang xem nếu sắp bị xóa (trang Lịch sử), để Windows cho xóa."""
        if self.current and any(Path(p) == Path(self.current) for p in paths):
            self.document.close()
            self.current = None
            self.title.setText('Chưa chọn file.')
            self._update_actions()

    def _update_actions(self):
        ready = self.current is not None
        self.print_button.setEnabled(ready)
        self.open_button.setEnabled(ready)

    def _open_external(self):
        if self.current:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.current))

    def make_printer(self):
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPageSize(QPageSize(QPageSize.A4))
        printer.setDocName(Path(self.current).stem if self.current else 'Biên bản')
        return printer

    def print_current(self):
        if not self.current:
            return
        if not QPrinterInfo.availablePrinters():
            QMessageBox.warning(self, 'In', 'Windows chưa có máy in nào. Cài máy in (Cài đặt → Máy in & máy quét) '
                                            'rồi thử lại; vẫn có thể mở file bằng ứng dụng khác để in.')
            return
        printer = self.make_printer()
        dialog = QPrintDialog(printer, self)
        dialog.setWindowTitle('In biên bản')
        dialog.setMinMax(1, max(1, self.document.pageCount()))
        dialog.setOption(QPrintDialog.PrintDialogOption.PrintPageRange, True)
        if dialog.exec() != QPrintDialog.Accepted:
            return
        self.send(printer)

    def send(self, printer):
        """In file đang xem với khoảng trang đã chọn trong ``printer`` (0 = tất cả)."""
        first, last = printer.fromPage(), printer.toPage()
        try:
            pages = print_pdf(self.current, printer, first or 1, last or None)
        except ValueError as error:
            QMessageBox.warning(self, 'In', str(error))
            return 0
        self.status.setText(f'Đã gửi {pages} trang tới {printer.printerName() or "máy in"} lúc '
                            f'{datetime.now():%H:%M:%S}.')
        return pages
