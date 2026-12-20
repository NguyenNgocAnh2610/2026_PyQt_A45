"""Kiểm tra thể thức một file .docx (chỉ đọc). Dùng được cho cả file không do vanban.py tạo.

Chạy: python kiem_tra.py van_ban.docx [--ngan]     (--ngan: văn bản ngắn, không đòi mục lục)
Mã thoát 1 nếu có LỖI. LƯU Ý là điểm cần người soạn xem lại.
"""
import argparse
import re
import sys

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH as AL
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

LE = {'left_margin': 3.5, 'right_margin': 1.5, 'top_margin': 2.5, 'bottom_margin': 2.0}
KHUNG = 'khung-the-thuc'
TIEU_DE = ('Tiêu đề giữa', 'Thể thức', 'Kính gửi', 'Title', 'Subtitle')


def theo_kieu(p, lay):
    """Giá trị hiệu lực của đoạn: định dạng trực tiếp, rồi lần theo chuỗi kiểu chữ."""
    v = lay(p)
    style = p.style
    while v is None and style is not None:
        v = lay(style)
        style = style.base_style
    return v


def cua_run(run, p, ten):
    v = getattr(run.font, ten)
    return v if v is not None else theo_kieu(p, lambda x: getattr(x.font, ten) if hasattr(x, 'font') else None)


def kiem_tra(path, ngan=False):
    doc, loi, luu_y = Document(path), [], []
    xml = doc.element.body.xml
    dinh = doc.styles['Normal']
    for i, s in enumerate(doc.sections, 1):
        ngang = s.page_width > s.page_height
        a, b = sorted((s.page_width.cm, s.page_height.cm))
        if abs(a - 21) > .06 or abs(b - 29.7) > .06:
            loi.append(f'Phần {i}: khổ giấy {a:.1f} x {b:.1f} cm, phải là A4.')
        if ngang:
            luu_y.append(f'Phần {i}: trang nằm ngang (chỉ dùng cho bảng rộng).')
            continue
        for k, cm in LE.items():
            if abs(getattr(s, k).cm - cm) > .06:
                loi.append(f'Phần {i}: {k} = {getattr(s, k).cm:.2f} cm, phải là {cm} cm.')
        if 'PAGE' not in s.header._element.xml:
            loi.append(f'Phần {i}: thiếu số trang ở giữa lề trên.')
        if not s.different_first_page_header_footer:
            loi.append(f'Phần {i}: số trang còn hiện ở trang thứ nhất.')
    if dinh.font.name != 'Times New Roman' or not dinh.font.size or dinh.font.size.pt != 14:
        loi.append('Kiểu Normal phải là Times New Roman cỡ 14.')

    ten_hinh = ten_bang = so_hinh = 0
    truoc, cap_truoc = None, 0
    for el in doc.element.body:
        if el.tag == qn('w:tbl'):
            t = Table(el, doc)
            cap = el.tblPr.find(qn('w:tblCaption'))
            if cap is None or cap.get(qn('w:val')) != KHUNG:
                noi = f'Bảng "{t.cell(0, 0).text[:25]}"'
                if not (isinstance(truoc, Paragraph) and truoc.text.strip().startswith('Bảng')):
                    loi.append(f'{noi}: không có tên bảng ngay phía trên.')
                w = el.tblPr.find(qn('w:tblW'))
                if w is None or w.get(qn('w:type')) != 'pct':
                    loi.append(f'{noi}: chưa AutoFit Window (bề rộng 100 %).')
                for shd in el.tr_lst[0].iter(qn('w:shd')):
                    if shd.get(qn('w:fill'), 'auto').lower() not in ('auto', 'ffffff'):
                        loi.append(f'{noi}: dòng đầu bị tô nền.')
                        break
                for row in t.rows[1:]:
                    for c in row.cells:
                        if any(cua_run(r, p, 'bold') for p in c.paragraphs for r in p.runs if r.text.strip()):
                            luu_y.append(f'{noi}: có chữ đậm ngoài dòng đầu: "{c.text[:30]}".')
                            break
            truoc = t
            continue
        if el.tag != qn('w:p'):
            continue
        p = Paragraph(el, doc)
        text, style = p.text.strip(), p.style.name
        if el.findall('.//' + qn('w:drawing')):
            so_hinh += 1
        la_muc = re.fullmatch(r'Heading (\d)', style)
        if la_muc:
            cap = int(la_muc[1])
            if cap > 3:
                loi.append(f'Đề mục quá sâu (chỉ tới 1.1.1): "{text[:50]}".')
            if cap > cap_truoc + 1:
                loi.append(f'Nhảy cấp đề mục: "{text[:50]}".')
            if re.match(r'(\d+(\.\d+)*\.?|CHƯƠNG \d+)\s', text):
                loi.append(f'Đề mục gõ số bằng tay: "{text[:50]}".')
            if not text:
                loi.append('Có đề mục rỗng.')
            cap_truoc = cap
        elif text and not style.lower().startswith(('toc', 'table of')):
            nhan = re.match(r'(Hình|Bảng)\s+[\dIVX.]+\s*[.:]', text)
            la_ten = nhan and 'SEQ' in el.xml
            if nhan and not la_ten and len(text) < 120:
                loi.append(f'Tên hình/bảng gõ tay, không có trường SEQ: "{text[:50]}".')
            if la_ten:
                ten_hinh += nhan[1] == 'Hình'
                ten_bang += nhan[1] == 'Bảng'
                if not all(cua_run(r, p, 'italic') for r in p.runs if r.text.strip()):
                    loi.append(f'Tên hình/bảng chưa in nghiêng: "{text[:50]}".')
                if nhan[1] == 'Hình' and not (isinstance(truoc, Paragraph) and truoc._p.findall('.//' + qn('w:drawing'))):
                    loi.append(f'Tên hình không nằm ngay dưới hình: "{text[:50]}".')
            elif style not in TIEU_DE and not style.lower().startswith(('toc', 'table of', 'công thức', 'tên')):
                dam = [r.text.strip() for r in p.runs if r.text.strip() and cua_run(r, p, 'bold')]
                if dam and not dam[0].startswith('Điều '):
                    loi.append(f'Bôi đậm trong lời văn: "{dam[0][:50]}".')
                if re.match(r'[•●▪◦*]\s', text):
                    loi.append(f'Dấu đầu dòng phải là "-" hoặc "+": "{text[:40]}".')
                canh = theo_kieu(p, lambda x: x.paragraph_format.alignment)
                if len(text) > 100 and canh != AL.JUSTIFY:
                    loi.append(f'Chưa căn đều hai bên: "{text[:50]}".')
                if canh == AL.JUSTIFY:
                    thut = theo_kieu(p, lambda x: x.paragraph_format.first_line_indent)
                    if (p._p.pPr is None or p._p.pPr.numPr is None) and (thut is None or abs(thut.cm - 1.27) > .03) \
                            and style == 'Normal':
                        loi.append(f'Chưa thụt đầu dòng 1.27 cm: "{text[:50]}".')
                    dong = theo_kieu(p, lambda x: x.paragraph_format.line_spacing)
                    tr = theo_kieu(p, lambda x: x.paragraph_format.space_before)
                    sa = theo_kieu(p, lambda x: x.paragraph_format.space_after)
                    if dong != 1.2 or (tr and tr.pt) or sa is None or sa.pt != 6:
                        loi.append(f'Giãn dòng/đoạn khác 1.2, 0 pt, 6 pt: "{text[:50]}".')
        truoc = p if text or el.findall('.//' + qn('w:drawing')) else truoc

    if so_hinh > ten_hinh:
        loi.append(f'{so_hinh} hình nhưng chỉ có {ten_hinh} tên hình.')
    gach = re.findall('[\u2010-\u2015\u2212]', ''.join(t.text or '' for t in doc.element.body.iter(qn('w:t'))))
    if gach:
        loi.append(f'Còn {len(gach)} dấu gạch dài; chỉ dùng dấu "-".')
    for mau in set(re.findall(r'<w:color w:val="([0-9A-Fa-f]{6})"', xml)):
        if mau != '000000':
            loi.append(f'Có chữ màu {mau}; chữ phải màu đen.')
    for f in set(re.findall(r'w:ascii="([^"]+)"', xml)) - {'Times New Roman', 'Cambria Math'}:
        loi.append(f'Có phông chữ {f}.')
    if not ngan:
        for ten, mau, can in (('mục lục', r'TOC \\o', True), ('danh mục hình ảnh', r'TOC [^<]*\\c &?"?(&quot;)?Hình', ten_hinh),
                              ('danh mục bảng', r'TOC [^<]*\\c &?"?(&quot;)?Bảng', ten_bang)):
            if can and not re.search(mau, xml):
                loi.append(f'Thiếu {ten} động.')
    if 'Chạy cap_nhat.py' in xml:
        loi.append('Mục lục/danh mục chưa được cập nhật (chạy cap_nhat.py).')
    if re.search(r'\[(cần|điền)[^\]]*\]', xml, re.I):
        luu_y.append('Còn chỗ [cần bổ sung ...] chưa điền.')
    return loi, luu_y


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    ap.add_argument('docx')
    ap.add_argument('--ngan', action='store_true')
    a = ap.parse_args()
    loi, luu_y = kiem_tra(a.docx, a.ngan)
    for x in loi:
        print('LỖI:', x)
    for x in luu_y:
        print('LƯU Ý:', x)
    print('ĐẠT' if not loi else f'CHƯA ĐẠT: {len(loi)} lỗi')
    return 1 if loi else 0


if __name__ == '__main__':
    sys.exit(main())
