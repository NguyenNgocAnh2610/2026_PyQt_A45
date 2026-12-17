"""Biên bản Excel: mẫu A4 (Times New Roman) và điền số liệu từ ``build_report``.

Mẫu là file .xlsx sửa được bằng Excel (mặc định ``Saves/Blt_inf_A4.xlsx``, dựng lại từ bản gốc ``Saves/Blt_inf.xls``
mã TCVN3 sang Unicode). Quy ước trong mẫu:
- ``{khóa}`` trong ô bất kỳ được thay bằng thông tin biên bản (``report['fields']``; khóa lạ → rỗng).
- Ba dòng mẫu của bảng, nhận ra theo ô cột A: ``{nhom_stt}`` (dòng nhóm I, II…), ``{stt}`` (dòng bài),
  ``{stt_muc}`` (dòng số đo của bài nhiều số đo). Các ô khác của dòng mẫu dùng ``{nhom}``, ``{ten}``,
  ``{danh_dinh}``, ``{min}``, ``{max}``, ``{do}``, ``{ket_qua}``. Mọi dòng sau dòng mẫu cuối (kết luận, chữ ký) được
  giữ nguyên định dạng và dời xuống dưới bảng.
Số trang luôn đặt lại khi xuất: đầu trang, căn giữa, chỉ số, trang 1 không đánh số; không có chân trang.
"""
from copy import copy
import math
from pathlib import Path
import re

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

from src.report import COLUMNS

FONT = 'Times New Roman'
BODY_PT, TABLE_PT = 14, 13
# Khổ A4 đứng, lề theo Nghị định 30/2020 (trái 30, phải 15, trên/dưới 20 mm); vùng in rộng 165 mm.
MARGIN_MM = dict(left=30, right=15, top=20, bottom=20)
COLUMN_MM = tuple(mm for _, mm in COLUMNS)
ROW_MARKERS = {'{nhom_stt}': 'group', '{stt}': 'test', '{stt_muc}': 'item'}
ROW_KEYS = {'nhom_stt': 'stt', 'nhom': 'name', 'stt': 'stt', 'stt_muc': 'stt', 'ten': 'name', 'danh_dinh': 'nominal',
            'min': 'min', 'max': 'max', 'do': 'value', 'ket_qua': 'result'}
_KEY = re.compile(r'\{([a-z_]+)\}')


def _chars(mm):
    """Độ rộng cột Excel (đơn vị = chữ số của phông Calibri 11 mặc định: 7 px, cộng 5 px lề) cho ``mm``."""
    return round((mm / 25.4 * 96 - 5) / 7, 2)


def _fill(text, values):
    return _KEY.sub(lambda m: str(values.get(m.group(1), '')), text)


def build_template(path):
    """Ghi mẫu biên bản A4 mặc định tại ``path`` (ghi đè)."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Biên bản'
    for index, mm in enumerate(COLUMN_MM, 1):
        ws.column_dimensions[get_column_letter(index)].width = _chars(mm)
    thin = Side(style='thin', color='000000')
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    body = Font(name=FONT, size=BODY_PT)
    bold = Font(name=FONT, size=BODY_PT, bold=True)
    left = Alignment(horizontal='left', vertical='center', wrap_text=True)
    center = Alignment(horizontal='center', vertical='center', wrap_text=True)
    row_pt = 21

    def put(row, first, last, text, font=body, align=left, height=row_pt):
        ws.cell(row, first, text).font = font
        ws.cell(row, first).alignment = align
        if last > first:
            ws.merge_cells(start_row=row, start_column=first, end_row=row, end_column=last)
        ws.row_dimensions[row].height = height

    put(1, 1, 2, '{don_vi_cap_tren}', body, center)
    put(1, 3, 7, 'CỘNG HOÀ XÃ HỘI CHỦ NGHĨA VIỆT NAM', Font(name=FONT, size=13, bold=True), center)
    put(2, 1, 2, '{don_vi}', bold, center)
    put(2, 3, 7, 'Độc lập - Tự do - Hạnh phúc', bold, center)
    put(3, 1, 7, '', height=10)
    put(4, 3, 7, '{ngay_thang}', Font(name=FONT, size=BODY_PT, italic=True), center)
    put(5, 1, 7, '', height=10)
    put(6, 1, 7, 'BIÊN BẢN KIỂM TRA KỸ THUẬT ĐO LƯỜNG', Font(name=FONT, size=15, bold=True), center, 24)
    put(7, 1, 7, 'Số: {so_bien_ban}', body, center)
    put(8, 1, 7, '{mo_phong}', Font(name=FONT, size=BODY_PT, bold=True, color='C00000'), center)
    put(9, 1, 7, 'Tên trang bị ĐL-TN: {ten_trang_bi}')
    put(10, 1, 3, 'Ký hiệu: {ky_hieu}')
    put(10, 4, 7, 'Số hiệu: {so_hieu}')
    put(11, 1, 3, 'Nước (hãng) sản xuất: {nuoc_san_xuat}')
    put(11, 4, 7, 'Năm sản xuất: {nam_san_xuat}')
    put(12, 1, 7, 'Đơn vị sử dụng: {don_vi_su_dung}')
    put(13, 1, 7, 'Phương pháp thực hiện: {phuong_phap}')
    put(14, 1, 7, 'Điều kiện môi trường:   + Nhiệt độ: {nhiet_do}      + Độ ẩm: {do_am}')
    put(15, 1, 7, 'Thời gian kiểm tra: {thoi_gian}')
    put(16, 1, 7, 'KẾT QUẢ KIỂM TRA', bold, center, 24)
    put(17, 1, 7, '1. Kiểm tra bên ngoài: {ben_ngoai}')
    put(18, 1, 7, '2. Kiểm tra khả năng làm việc: {kha_nang}')
    put(19, 1, 7, '3. Kiểm tra đo lường:')
    header = tuple(title for title, _ in COLUMNS)
    table_bold = Font(name=FONT, size=TABLE_PT, bold=True)
    table = Font(name=FONT, size=TABLE_PT)
    for col, text in enumerate(header, 1):
        cell = ws.cell(20, col, text)
        cell.font, cell.alignment, cell.border = table_bold, center, box
    ws.row_dimensions[20].height = 36
    samples = {
        21: ('{nhom_stt}', '{nhom}', None, None, None, None, None),
        22: ('{stt}', '{ten}', '{danh_dinh}', '{min}', '{max}', '{do}', '{ket_qua}'),
        23: ('{stt_muc}', '{ten}', '{danh_dinh}', '{min}', '{max}', '{do}', '{ket_qua}'),
    }
    for row, texts in samples.items():
        for col, text in enumerate(texts, 1):
            cell = ws.cell(row, col, text)
            cell.border = box
            cell.font = table_bold if row == 21 else table
            cell.alignment = center if col != 2 else Alignment(horizontal='left', vertical='center', wrap_text=True,
                                                                indent=2 if row == 23 else 0)
        ws.row_dimensions[row].height = 20
    ws.merge_cells('B21:G21')
    put(24, 1, 7, '', height=10)
    put(25, 1, 7, 'Kết luận: {ket_luan}', bold)
    put(26, 1, 7, '', height=10)
    put(27, 1, 2, 'TRƯỞNG PHÒNG KCS', bold, center)
    put(27, 3, 5, 'NGƯỜI KIỂM TRA', bold, center)
    put(27, 6, 7, 'KT. GIÁM ĐỐC', bold, center)
    put(28, 6, 7, 'PHÓ GIÁM ĐỐC', bold, center)
    for row in (29, 30, 31):
        ws.row_dimensions[row].height = 24
    put(32, 1, 2, '{truong_phong}', bold, center)
    put(32, 3, 5, '{nguoi_kiem_tra}', bold, center)
    put(32, 6, 7, '{giam_doc}', bold, center)

    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = 'portrait'
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    for side, mm in MARGIN_MM.items():
        setattr(ws.page_margins, side, round(mm / 25.4, 3))
    ws.page_margins.header = ws.page_margins.footer = 0.3
    ws.print_options.horizontalCentered = True
    ws.print_title_rows = '20:20'
    _page_numbers(ws)
    ws.sheet_view.showGridLines = False
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return Path(path)


def _page_numbers(ws):
    """Số trang ở đầu trang, căn giữa, trang 1 không đánh số (Nghị định 30/2020); bỏ chân trang."""
    ws.HeaderFooter.differentFirst = True
    for part in (ws.firstHeader, ws.firstFooter, ws.oddFooter, ws.evenHeader, ws.evenFooter):
        for side in (part.left, part.center, part.right):
            side.text = None
    ws.oddHeader.left.text = ws.oddHeader.right.text = None
    ws.oddHeader.center.text = '&P'
    ws.oddHeader.center.font = FONT
    ws.oddHeader.center.size = TABLE_PT
    ws.page_margins.header = 0.4


def ensure_template(path):
    path = Path(path)
    if not path.exists():
        build_template(path)
    return path


def _width_mm(ws, first, last):
    total = 0.0
    for col in range(first, last + 1):
        width = ws.column_dimensions[get_column_letter(col)].width or 8.43
        total += (width * 7 + 5) / 96 * 25.4
    return total


def _em(char):
    """Bề rộng gần đúng một ký tự Times New Roman, tính theo em."""
    if char == ' ':
        return 0.25
    if char in 'iljtf.,:;·|!\'()[]':
        return 0.3
    if char.isupper() or char in 'mwMW%':
        return 0.72
    return 0.5


def _lines(text, width_mm, size_pt, bold=False):
    """Ước lượng số dòng khi xuống dòng theo từ (Excel không tự giãn dòng có ô gộp/ghi từ openpyxl)."""
    if not text:
        return 1
    usable = (width_mm - 2.5) / (size_pt * 0.352778 * (1.07 if bold else 1.0))  # em có được trên một dòng
    lines = 0
    for part in str(text).split('\n'):
        count, used = 1, 0.0
        for word in part.split(' '):
            width = sum(_em(c) for c in word)
            if used and used + 0.25 + width > usable:
                count, used = count + 1, width
            else:
                used += (0.25 if used else 0) + width
        lines += count
    return lines


def _fit_height(ws, row, merges):
    best = ws.row_dimensions[row].height or 15
    for cell in ws[row]:
        if not isinstance(cell.value, str) or not cell.value or not (cell.alignment and cell.alignment.wrap_text):
            continue
        last = merges.get((row, cell.column), cell.column)
        size = (cell.font.sz or 11) if cell.font else 11
        lines = _lines(cell.value, _width_mm(ws, cell.column, last), size, bool(cell.font and cell.font.b))
        if lines > 1:
            best = max(best, lines * size * 1.2 + 6)
    ws.row_dimensions[row].height = best


def write_xlsx(report, template, path):
    """Điền ``report`` vào bản sao của mẫu, ghi ``path``."""
    wb = load_workbook(ensure_template(template))
    ws = wb.worksheets[0]
    fields = report['fields']
    sample_rows = {}
    for row in range(1, ws.max_row + 1):
        kind = ROW_MARKERS.get(str(ws.cell(row, 1).value or '').strip())
        if kind:
            sample_rows[kind] = row
    if not sample_rows:
        raise ValueError('Mẫu biên bản thiếu dòng mẫu {nhom_stt}/{stt}/{stt_muc} ở cột A.')
    first, last = min(sample_rows.values()), max(sample_rows.values())
    max_col = ws.max_column

    def snapshot(row):
        return dict(cells=[(c.value, copy(c._style)) for c in ws[row][:max_col]],
                    height=ws.row_dimensions[row].height)

    templates = {kind: snapshot(row) for kind, row in sample_rows.items()}
    template_merges = {kind: [(m.min_col, m.max_col) for m in ws.merged_cells.ranges if m.min_row == m.max_row == row]
                       for kind, row in sample_rows.items()}
    footer_rows = list(range(last + 1, ws.max_row + 1))
    footer = [snapshot(row) for row in footer_rows]
    footer_merges = [(m.min_row - last - 1, m.min_col, m.max_col) for m in ws.merged_cells.ranges if m.min_row > last]
    for merged in [m for m in ws.merged_cells.ranges if m.max_row >= first]:
        ws.unmerge_cells(str(merged))
    ws.delete_rows(first, ws.max_row - first + 1)

    for row in range(1, first):  # Phần đầu: thay {khóa}.
        for cell in ws[row]:
            if isinstance(cell.value, str) and '{' in cell.value:
                cell.value = _fill(cell.value, fields)

    def emit(row, snap, values):
        for col, (value, style) in enumerate(snap['cells'], 1):
            cell = ws.cell(row, col)
            cell._style = copy(style)
            cell.value = _fill(value, values) if isinstance(value, str) else value
        ws.row_dimensions[row].height = snap['height']

    row = first
    merges = {}
    for item in report['rows']:
        kind = item['kind'] if item['kind'] in templates else 'test'
        values = {key: item.get(name, '') for key, name in ROW_KEYS.items()}
        emit(row, templates[kind], values)
        for min_col, max_col in template_merges.get(kind, []):
            ws.merge_cells(start_row=row, start_column=min_col, end_row=row, end_column=max_col)
            merges[(row, min_col)] = max_col
        row += 1
    table_end = row
    for offset, snap in enumerate(footer):
        emit(table_end + offset, snap, fields)
    for offset, min_col, max_col in footer_merges:
        r = table_end + offset
        if max_col > min_col:
            ws.merge_cells(start_row=r, start_column=min_col, end_row=r, end_column=max_col)
            merges[(r, min_col)] = max_col
    for merged in ws.merged_cells.ranges:
        if merged.min_row < first:
            merges[(merged.min_row, merged.min_col)] = merged.max_col
    for r in range(1, ws.max_row + 1):
        _fit_height(ws, r, merges)
    _page_numbers(ws)
    wb.properties.title = report.get('title', '')
    wb.properties.creator = fields.get('nguoi_kiem_tra', '')
    if report.get('start'):
        wb.properties.created = report['start'].replace(tzinfo=None)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return Path(path)
