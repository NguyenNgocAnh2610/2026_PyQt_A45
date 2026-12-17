"""Biên bản PDF (QPdfWriter + QPainter, không cần Excel) và in một file PDF ra máy in (QPdfDocument).

Bố cục giống mẫu Excel (`src/report_xlsx.py`): A4 đứng, Times New Roman 14 pt (bảng 13 pt), lề trái 30 / phải 15 /
trên 20 / dưới 20 mm. Phần đầu và khối kết luận/chữ ký dựng bằng QTextDocument; bảng kết quả tự vẽ để kiểm soát
ngắt trang: không chia một dòng qua hai trang, lặp dòng tiêu đề bảng mỗi trang, kết luận + chữ ký luôn chung một
trang. Số trang ở đầu trang, căn giữa, trang 1 không đánh số (Nghị định 30/2020); không có chân trang.
"""
from html import escape
from pathlib import Path

from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QAbstractTextDocumentLayout, QColor, QFont, QFontMetricsF, QPageLayout, QPageSize, QPainter, QPalette, QPdfWriter,
    QPen, QTextDocument,
)

from src.common.config import APP_NAME, APP_VERSION
from src.report import COLUMNS

FONT = 'Times New Roman'
BODY_PT, TABLE_PT, PAGE_NUMBER_PT = 14, 13, 13
MARGINS_MM = QMarginsF(30, 10, 15, 20)  # Trên 10 mm + 10 mm dải số trang = lề trên 20 mm.
HEADER_MM = 10                          # Dải đầu trang chứa số trang (trang 1 để trống).
PAD_MM = 1.0       # Đệm trong ô bảng.
INDENT_MM = 4.0    # Thụt dòng số đo của bài nhiều số đo.
GAP_MM = 3.0       # Khoảng cách bảng ↔ kết luận.
PARAGRAPH = 'margin-top:3px; margin-bottom:3px; line-height:115%;'


def _e(text):
    return escape(str(text or ''))


def header_html(report):
    """Phần đầu biên bản đến "3. Kiểm tra đo lường:"."""
    f = {k: _e(v) for k, v in report['fields'].items()}
    p = PARAGRAPH
    mark = (f"<p align='center' style='{p} color:#C00000;'><b>{f['mo_phong']}</b></p>" if report.get('simulation')
            else '')
    return f"""
<html><body style="font-family:'{FONT}'; font-size:{BODY_PT}pt;">
<table width='100%' cellspacing='0' cellpadding='0'>
<tr><td width='38%' align='center'>{f['don_vi_cap_tren']}<br><b>{f['don_vi']}</b></td>
<td width='62%' align='center' style='font-size:13pt;'><b>CỘNG HOÀ XÃ HỘI CHỦ NGHĨA VIỆT NAM</b><br>
<span style='font-size:{BODY_PT}pt;'><b>Độc lập - Tự do - Hạnh phúc</b></span></td></tr>
<tr><td></td><td align='center' style='padding-top:10px;'><i>{f['ngay_thang']}</i></td></tr>
</table>
<p align='center' style='margin-top:14px; margin-bottom:2px; font-size:15pt;'><b>BIÊN BẢN KIỂM TRA KỸ THUẬT ĐO LƯỜNG</b></p>
<p align='center' style='{p}'>Số: {f['so_bien_ban']}</p>
{mark}
<p style='{p} margin-top:8px;'>Tên trang bị ĐL-TN: {f['ten_trang_bi']}</p>
<table width='100%' cellspacing='0' cellpadding='0'>
<tr><td width='48%'>Ký hiệu: {f['ky_hieu']}</td><td>Số hiệu: {f['so_hieu']}</td></tr>
<tr><td>Nước (hãng) sản xuất: {f['nuoc_san_xuat']}</td><td>Năm sản xuất: {f['nam_san_xuat']}</td></tr>
</table>
<p style='{p}'>Đơn vị sử dụng: {f['don_vi_su_dung']}</p>
<p style='{p}'>Phương pháp thực hiện: {f['phuong_phap']}</p>
<p style='{p}'>Điều kiện môi trường: &nbsp; + Nhiệt độ: {f['nhiet_do']} &nbsp;&nbsp;&nbsp; + Độ ẩm: {f['do_am']}</p>
<p style='{p}'>Thời gian kiểm tra: {f['thoi_gian']}</p>
<p align='center' style='margin-top:8px; margin-bottom:2px;'><b>KẾT QUẢ KIỂM TRA</b></p>
<p style='{p}'>1. Kiểm tra bên ngoài: {f['ben_ngoai']}</p>
<p style='{p}'>2. Kiểm tra khả năng làm việc: {f['kha_nang']}</p>
<p style='{p}'>3. Kiểm tra đo lường:</p>
</body></html>"""


def closing_html(report):
    """Kết luận và khối chữ ký."""
    f = {k: _e(v) for k, v in report['fields'].items()}
    return f"""
<html><body style="font-family:'{FONT}'; font-size:{BODY_PT}pt;">
<p style='{PARAGRAPH}'><b>Kết luận: {f['ket_luan']}</b></p>
<table width='100%' cellspacing='0' cellpadding='0' style='margin-top:6px;'>
<tr><td width='34%' align='center'><b>TRƯỞNG PHÒNG KCS</b><br><br><br><br><br><b>{f['truong_phong']}</b></td>
<td width='32%' align='center'><b>NGƯỜI KIỂM TRA</b><br><br><br><br><br><b>{f['nguoi_kiem_tra']}</b></td>
<td width='34%' align='center'><b>KT. GIÁM ĐỐC</b><br><b>PHÓ GIÁM ĐỐC</b><br><br><br><br><b>{f['giam_doc']}</b></td></tr>
</table>
</body></html>"""


def _document(html, device, width):
    doc = QTextDocument()
    doc.documentLayout().setPaintDevice(device)
    doc.setDefaultFont(QFont(FONT, BODY_PT))
    doc.setDocumentMargin(0)
    doc.setHtml(html)
    doc.setTextWidth(width)
    return doc


def _draw_document(painter, doc, y):
    painter.save()
    painter.translate(0, y)
    context = QAbstractTextDocumentLayout.PaintContext()
    context.palette.setColor(QPalette.Text, QColor('#000000'))  # Không theo bảng màu tối của ứng dụng.
    doc.documentLayout().draw(painter, context)
    painter.restore()


class _Table:
    """Đo và vẽ bảng kết quả theo cột ``COLUMNS`` (mm, tỉ lệ theo bề rộng vùng in)."""

    WRAP = Qt.TextWordWrap

    def __init__(self, device, width, mm):
        total = sum(c for _, c in COLUMNS)
        self.x = [0.0]
        for _, c in COLUMNS:
            self.x.append(self.x[-1] + width * c / total)
        self.pad, self.indent = PAD_MM * mm, INDENT_MM * mm
        self.font = QFont(FONT)
        self.font.setPointSizeF(TABLE_PT)
        self.bold = QFont(self.font)
        self.bold.setBold(True)
        self.metrics = {False: QFontMetricsF(self.font, device), True: QFontMetricsF(self.bold, device)}

    def cells(self, item):
        """[(cột đầu, cột cuối, chữ, đậm, căn, thụt)]."""
        if item['kind'] == 'header':
            return [(i, i, title, True, Qt.AlignCenter, 0) for i, (title, _) in enumerate(COLUMNS)]
        if item['kind'] == 'group':
            return [(0, 0, item['stt'], True, Qt.AlignCenter, 0),
                    (1, 6, item['name'], True, Qt.AlignLeft | Qt.AlignVCenter, 0)]
        indent = self.indent if item['kind'] == 'item' else 0
        values = [item.get(k, '') for k in ('nominal', 'min', 'max', 'value', 'result')]
        return ([(0, 0, item['stt'], False, Qt.AlignCenter, 0),
                 (1, 1, item['name'], False, Qt.AlignLeft | Qt.AlignVCenter, indent)]
                + [(i, i, v, False, Qt.AlignCenter, 0) for i, v in enumerate(values, 2)])

    def _box(self, first, last, indent):
        return self.x[first] + self.pad + indent, self.x[last + 1] - self.x[first] - 2 * self.pad - indent

    def height(self, item):
        best = 0.0
        for first, last, text, bold, _align, indent in self.cells(item):
            _, width = self._box(first, last, indent)
            rect = self.metrics[bold].boundingRect(QRectF(0, 0, width, 1e7), self.WRAP | Qt.AlignLeft, str(text))
            best = max(best, rect.height())
        return best + 2 * self.pad

    def draw(self, painter, item, y, height):
        for first, last, text, bold, align, indent in self.cells(item):
            painter.drawRect(QRectF(self.x[first], y, self.x[last + 1] - self.x[first], height))
            left, width = self._box(first, last, indent)
            painter.setFont(self.bold if bold else self.font)
            painter.drawText(QRectF(left, y + self.pad, width, height - 2 * self.pad), self.WRAP | align, str(text))


def _layout(report, device, width, body, mm):
    """Chia trang: [[(loại, y, chiều cao, dữ liệu)], …]."""
    header = _document(header_html(report), device, width)
    closing = _document(closing_html(report), device, width)
    table = _Table(device, width, mm)
    head = {'kind': 'header'}
    head_h = table.height(head)
    pages = [[('doc', 0.0, header.size().height(), header)]]
    y = header.size().height()

    def new_page():
        nonlocal y
        pages.append([])
        y = 0.0

    rows = report['rows']
    for index, item in enumerate(rows):
        h = table.height(item)
        # Dòng nhóm không đứng một mình cuối trang: cần chỗ cho cả dòng kế tiếp.
        need = h + (table.height(rows[index + 1]) if item['kind'] == 'group' and index + 1 < len(rows) else 0)
        if y + (0 if pages[-1] and pages[-1][-1][0] == 'row' else head_h) + need > body:
            new_page()
        if not pages[-1] or pages[-1][-1][0] != 'row':
            pages[-1].append(('row', y, head_h, head))
            y += head_h
        pages[-1].append(('row', y, h, item))
        y += h
    gap = GAP_MM * mm
    if y + gap + closing.size().height() > body:
        new_page()
        gap = 0.0
    pages[-1].append(('doc', y + gap, closing.size().height(), closing))
    return pages, table


def write_pdf(report, path):
    """Ghi biên bản ``report`` (``build_report``) ra ``path``; trả về số trang."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = QPdfWriter(str(path))
    writer.setResolution(300)
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, MARGINS_MM,
                                     QPageLayout.Millimeter))
    writer.setTitle(report.get('title', 'Biên bản kiểm tra'))
    writer.setCreator(f'{APP_NAME} {APP_VERSION}')
    if hasattr(writer, 'setAuthor'):
        writer.setAuthor(report['fields'].get('nguoi_kiem_tra', ''))
    mm = writer.resolution() / 25.4
    width = writer.width()
    top = HEADER_MM * mm
    body = writer.height() - top
    pages, table = _layout(report, writer, width, body, mm)
    painter = QPainter(writer)
    number_font = QFont(FONT)
    number_font.setPointSizeF(PAGE_NUMBER_PT)
    pen = QPen(QColor('#000000'))
    pen.setWidthF(0.25 * mm)
    try:
        for number, page in enumerate(pages, 1):
            if number > 1:
                writer.newPage()
            if number > 1:
                painter.setFont(number_font)
                painter.setPen(QColor('#000000'))
                painter.drawText(QRectF(0, 0, width, top * 0.7), Qt.AlignHCenter | Qt.AlignVCenter, str(number))
            for kind, y, height, data in page:
                if kind == 'doc':
                    _draw_document(painter, data, top + y)
                else:
                    painter.setPen(pen)
                    table.draw(painter, data, top + y, height)
    finally:
        painter.end()
    return len(pages)


def print_pdf(path, printer, first=1, last=None, dpi=300):
    """In các trang ``first..last`` (đánh số từ 1) của file PDF ra ``printer`` (QPrinter đã chọn).

    Mỗi trang PDF (đã gồm lề) phủ toàn bộ tờ giấy; ảnh dựng ở ``dpi`` (tối đa độ phân giải máy in). Trả về số trang
    đã gửi; lỗi đọc file → ValueError.
    """
    from PySide6.QtPdf import QPdfDocument
    document = QPdfDocument()
    document.load(str(path))
    if document.status() != QPdfDocument.Status.Ready or document.pageCount() == 0:
        raise ValueError(f'Không đọc được file PDF: {path}')
    count = document.pageCount()
    first = max(1, first or 1)
    last = min(count, last or count)
    printer.setFullPage(True)
    painter = QPainter()
    if not painter.begin(printer):
        raise ValueError('Không mở được máy in.')
    sent = 0
    try:
        for index in range(first - 1, last):
            if sent:
                printer.newPage()
            paper = printer.paperRect(printer.Unit.DevicePixel)
            points = document.pagePointSize(index)
            scale = min(dpi, printer.resolution()) / 72
            image = document.render(index, QSize(int(points.width() * scale), int(points.height() * scale)))
            target = QRectF(0, 0, paper.width(), paper.height())
            # Giữ tỉ lệ trang, căn giữa nếu khổ giấy khác khổ trang.
            ratio = min(target.width() / image.width(), target.height() / image.height())
            w, h = image.width() * ratio, image.height() * ratio
            painter.drawImage(QRectF((target.width() - w) / 2, (target.height() - h) / 2, w, h), image)
            sent += 1
    finally:
        painter.end()
        document.close()
    return sent
