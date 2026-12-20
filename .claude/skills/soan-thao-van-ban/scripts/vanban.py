"""Thư viện dựng văn bản .docx theo Nghị định 30/2020/NĐ-CP và quy ước riêng của người dùng.

Dùng:  from vanban import VanBan
       vb = VanBan(); vb.chuong('TỔNG QUAN'); vb.doan('...'); vb.luu('ket_qua.docx')
Cần python-docx và Pillow. Mục lục, số hình/bảng là trường của Word: sau khi lưu phải chạy cap_nhat.py.
"""
import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH as AL, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image, ImageFont

FONT = 'Times New Roman'
CO_CHU = 14
LE = {'trai': 3.5, 'phai': 1.5, 'tren': 2.5, 'duoi': 2.0}  # cm
RONG = 21.0 - LE['trai'] - LE['phai']                      # 16 cm vùng chữ
CAO = 29.7 - LE['tren'] - LE['duoi']
THUT = 1.27
DEN = RGBColor(0, 0, 0)
CHU_DIEM = 'a b c d đ e g h i k l m n o p q r s t u v x y'.split()  # thứ tự điểm theo bảng chữ cái tiếng Việt
LA_MA = ('', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII', 'XIII', 'XIV', 'XV')
GACH_DAI = re.compile('[\u2010-\u2015\u2212]')
DON_VI = re.compile(r'(\d) (?=(?:[kmM]?(?:V|A|W|Hz|Ω)|[mµ]?s|[cmk]?m|bit/s|°C|%)(?![\w]))')


def chuan(text):
    """Đổi mọi loại gạch dài/gạch Unicode thành dấu gạch ngắn '-'; giữ số và đơn vị trên cùng một dòng."""
    return DON_VI.sub('\\1\u00a0', GACH_DAI.sub('-', str(text)))


def _el(tag, **attrs):
    e = OxmlElement(tag)
    for key, value in attrs.items():
        e.set(qn('w:' + key), str(value))
    return e


def _rong_chu(text, size, bold=False):
    """Độ rộng dòng chữ (cm) để kẻ đường dưới tiêu ngữ, tên cơ quan."""
    for name in (('timesbd.ttf' if bold else 'times.ttf'), 'Times New Roman.ttf', 'LiberationSerif-Regular.ttf'):
        try:
            return ImageFont.truetype(name, 200).getlength(text) / 200 * size * 2.54 / 72
        except OSError:
            continue
    return len(text) * size * 0.5 * 2.54 / 72


class VanBan:
    def __init__(self, danh_so_chuong=True, nhan_chuong='CHƯƠNG'):
        """danh_so_chuong=False: văn bản ngắn không chia chương; hình/bảng đánh số 1, 2, 3.
        nhan_chuong='': đề mục lớn là '1. TÊN' (phần của một báo cáo lớn hơn), hình/bảng vẫn là 1.1."""
        self.doc = Document()
        self.co_chuong, self.nhan_chuong = danh_so_chuong, nhan_chuong
        self.so_chuong = 0          # chương hiện tại; 0 = chưa vào chương
        self.ngoai_chuong = True    # đang ở phần không đánh số (Mở đầu, Kết luận)
        self.phu_luc_hien_tai = ''
        self._so_phu_luc = 0
        self._dem_phu_luc = {}
        self._cap = 0
        self._khoan = 0
        self._dieu = 0
        body = self.doc.element.body
        for p in list(body.findall(qn('w:p'))):
            body.remove(p)
        self._trang(self.doc.sections[0])
        self._kieu_chu()
        self._danh_so()
        self._so_trang(self.doc.sections[0])
        # Chế độ Word 2013+ (không 'Compatibility Mode'): bảng 100 % nằm đúng trong lề.
        compat = self.doc.settings.element.find(qn('w:compat'))
        if compat is None:
            compat = OxmlElement('w:compat')
            moc = next((e for e in self.doc.settings.element if e.tag in
                        (qn('w:rsids'), qn('m:mathPr'), qn('w:themeFontLang'), qn('w:clrSchemeMapping'))), None)
            moc.addprevious(compat) if moc is not None else self.doc.settings.element.append(compat)
        for old in compat.findall(qn('w:compatSetting')):
            if old.get(qn('w:name')) == 'compatibilityMode':
                compat.remove(old)
        compat.append(_el('w:compatSetting', name='compatibilityMode', uri='http://schemas.microsoft.com/office/word', val=15))
        props = self.doc.core_properties
        props.author, props.comments, props.title = '', '', ''

    # ---------------------------------------------------------------- thiết lập
    @staticmethod
    def _trang(sec):
        sec.page_width, sec.page_height = Cm(21), Cm(29.7)
        sec.left_margin, sec.right_margin = Cm(LE['trai']), Cm(LE['phai'])
        sec.top_margin, sec.bottom_margin = Cm(LE['tren']), Cm(LE['duoi'])
        sec.header_distance, sec.footer_distance = Cm(1.25), Cm(1.0)

    @staticmethod
    def _chu(style, size=CO_CHU, dam=False, nghieng=False):
        style.font.name, style.font.size = FONT, Pt(size)
        style.font.bold, style.font.italic = dam, nghieng
        style.font.color.rgb = DEN
        fonts = style.element.get_or_add_rPr().find(qn('w:rFonts'))
        for key in [k for k in fonts.attrib if 'heme' in k]:
            del fonts.attrib[key]
        for key in ('ascii', 'hAnsi', 'eastAsia', 'cs'):
            fonts.set(qn('w:' + key), FONT)

    @staticmethod
    def _doan(style, canh=AL.JUSTIFY, thut=THUT, truoc=0, sau=6, dong=1.2, giu=False, trai=0):
        f = style.paragraph_format
        f.alignment, f.first_line_indent, f.left_indent = canh, Cm(thut), Cm(trai)
        f.space_before, f.space_after, f.line_spacing = Pt(truoc), Pt(sau), dong
        f.keep_with_next, f.widow_control = giu, True

    def _them_kieu(self, name, base='Normal'):
        style = self.doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        style.base_style = self.doc.styles[base]
        style.quick_style = True
        return style

    def _kieu_chu(self):
        ss = self.doc.styles
        self._chu(ss['Normal'])
        self._doan(ss['Normal'])
        ss['Normal'].element.get_or_add_rPr().append(_el('w:lang', val='vi-VN'))
        for cap in (1, 2, 3):
            style = ss[f'Heading {cap}']
            self._chu(style, dam=True)
            self._doan(style, AL.CENTER if cap == 1 else AL.JUSTIFY, 0, giu=True)
        ss['Heading 1'].paragraph_format.page_break_before = self.co_chuong
        # Mục lục: dòng có dấu chấm dẫn tới số trang.
        for cap in (1, 2, 3):
            style = self._them_kieu(f'TOC {cap}')
            style.element.find(qn('w:name')).set(qn('w:val'), f'toc {cap}')
            style.element.attrib.pop(qn('w:customStyle'), None)
            self._chu(style)
            self._doan(style, AL.LEFT, 0, trai=0.5 * (cap - 1), sau=2, dong=1.1)
            style.paragraph_format.right_indent = Cm(1)
            style.paragraph_format.tab_stops.add_tab_stop(Cm(RONG), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        style = self._them_kieu('Danh muc hinh bang')
        style.element.find(qn('w:name')).set(qn('w:val'), 'table of figures')
        style.element.attrib.pop(qn('w:customStyle'), None)
        self._chu(style)
        self._doan(style, AL.LEFT, 0, sau=2, dong=1.1)
        style.paragraph_format.right_indent = Cm(1)
        style.paragraph_format.tab_stops.add_tab_stop(Cm(RONG), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        for name, giu in (('Tên bảng', True), ('Tên hình', False)):
            style = self._them_kieu(name, 'Caption')
            self._chu(style, nghieng=True)
            self._doan(style, AL.CENTER, 0, giu=giu)
        style = self._them_kieu('Hình')
        self._doan(style, AL.CENTER, 0, dong=1.0, giu=True)
        style = self._them_kieu('Công thức')
        self._doan(style, AL.LEFT, 0)
        style.paragraph_format.tab_stops.add_tab_stop(Cm(RONG / 2), WD_TAB_ALIGNMENT.CENTER)
        style.paragraph_format.tab_stops.add_tab_stop(Cm(RONG), WD_TAB_ALIGNMENT.RIGHT)
        style = self._them_kieu('Chữ trong bảng')
        self._doan(style, AL.LEFT, 0, 2, 2, 1.0)
        style = self._them_kieu('Tiêu đề giữa')  # MỤC LỤC, Phụ lục, tên loại: đậm, giữa, không vào mục lục
        self._chu(style, dam=True)
        self._doan(style, AL.CENTER, 0, giu=True)
        self._them_kieu('Kính gửi')
        self._them_kieu('Ý gạch')
        self._them_kieu('Ý cộng')
        style = self._them_kieu('Thể thức')     # chữ trong khối quốc hiệu, nơi nhận, chữ ký
        self._doan(style, AL.CENTER, 0, 0, 0, 1.0)

    def _danh_so(self):
        """Đánh số tự động: Heading 1-3 (Chương 1 / 1.1 / 1.1.1) và gạch đầu dòng '-', '+'."""
        numbering = self.doc.part.numbering_part.element
        for child in list(numbering):
            numbering.remove(child)
        mau = (f'{self.nhan_chuong} %1.'.strip(), '%1.%2.', '%1.%2.%3.') if self.co_chuong else ('%1.', '%1.%2.', '%1.%2.%3.')
        levels = ''.join(
            f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:pStyle w:val="Heading{i + 1}"/>'
            f'<w:suff w:val="space"/><w:lvlText w:val="{t}"/><w:lvlJc w:val="left"/>'
            '<w:pPr><w:ind w:left="0" w:firstLine="0"/></w:pPr></w:lvl>' for i, t in enumerate(mau))
        numbering.append(parse_xml(f'<w:abstractNum {nsdecls("w")} w:abstractNumId="1">'
                                   f'<w:multiLevelType w:val="multilevel"/>{levels}</w:abstractNum>'))
        for aid, dau, sid in ((2, '-', 'Ý gạch'), (3, '+', 'Ý cộng')):
            numbering.append(parse_xml(
                f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{aid}"><w:multiLevelType w:val="singleLevel"/>'
                f'<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:pStyle w:val="{self.doc.styles[sid].style_id}"/><w:suff w:val="space"/>'
                f'<w:lvlText w:val="{dau}"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="0" w:firstLine="720"/></w:pPr>'
                f'<w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/></w:rPr></w:lvl></w:abstractNum>'))
        for nid in (1, 2, 3):
            numbering.append(parse_xml(f'<w:num {nsdecls("w")} w:numId="{nid}"><w:abstractNumId w:val="{nid}"/></w:num>'))
        ss = self.doc.styles
        for name, nid, cap in (('Heading 1', 1, 0), ('Heading 2', 1, 1), ('Heading 3', 1, 2),
                               ('Ý gạch', 2, 0), ('Ý cộng', 3, 0)):
            ppr = ss[name].element.get_or_add_pPr()
            num = ppr.get_or_add_numPr()
            num.get_or_add_ilvl().val, num.get_or_add_numId().val = cap, nid

    def _so_trang(self, sec, bat_dau=None):
        """Số trang giữa lề trên, không hiện ở trang đầu (Phụ lục I, Phần I, Mục I.7)."""
        sec.different_first_page_header_footer = True
        sec.header.is_linked_to_previous = False
        sec.first_page_header.is_linked_to_previous = False
        p = sec.header.paragraphs[0]
        p.style = self.doc.styles['Thể thức']
        self._truong(p, 'PAGE', '2')
        sec.first_page_header.paragraphs[0].style = self.doc.styles['Thể thức']
        if bat_dau is not None:
            for old in sec._sectPr.findall(qn('w:pgNumType')):
                sec._sectPr.remove(old)
            moi = _el('w:pgNumType', start=bat_dau)
            moc = sec._sectPr.find(qn('w:cols'))
            if moc is not None:
                moc.addprevious(moi)
            else:
                sec._sectPr.append(moi)

    # ---------------------------------------------------------------- tiện ích
    @staticmethod
    def _truong(p, code, tam=''):
        for kind in ('begin', None, 'separate', 'text', 'end'):
            run = p.add_run(tam if kind == 'text' else None)
            if kind is None:
                instr = OxmlElement('w:instrText')
                instr.set(qn('xml:space'), 'preserve')
                instr.text = f' {code} '
                run._r.append(instr)
            elif kind != 'text':
                run._r.append(_el('w:fldChar', fldCharType=kind))

    def _p(self, text='', style='Normal', noi=None):
        p = (noi or self.doc).add_paragraph(style=self.doc.styles[style])
        if text:
            p.add_run(chuan(text))
        return p

    def _o(self, cell, text, size, dam=False, nghieng=False, canh=AL.CENTER, truoc=0):
        """Thêm một dòng thể thức vào ô (dùng lại đoạn rỗng đầu tiên của ô)."""
        first = cell.paragraphs[0]
        p = first if not first.runs and len(cell.paragraphs) == 1 and not first._p.findall(qn('w:pPr')) else cell.add_paragraph()
        p.style = self.doc.styles['Thể thức']
        p.alignment = canh
        p.paragraph_format.space_before = Pt(truoc)
        run = p.add_run(chuan(text))
        run.font.size, run.bold, run.italic = Pt(size), dam or None, nghieng or None
        return p

    def _ke(self, noi, dai, rong):
        """Đường kẻ ngang nét liền, canh giữa, dài `dai` cm trong vùng rộng `rong` cm."""
        p = noi.add_paragraph(style=self.doc.styles['Thể thức'])
        f = p.paragraph_format
        le = max(0, (rong - dai) / 2)
        f.left_indent, f.right_indent, f.line_spacing = Cm(le), Cm(le), Pt(3)
        f.space_before = Pt(2)
        border = OxmlElement('w:pBdr')
        border.append(_el('w:top', val='single', sz=6, space=0, color='000000'))
        ppr = p._p.get_or_add_pPr()
        ppr.insert_element_before(border, 'w:shd', 'w:tabs', 'w:suppressAutoHyphens', 'w:spacing', 'w:ind', 'w:jc')
        return p

    def _khung(self, *rong):
        """Bảng không viền để bố trí quốc hiệu, chữ ký, nơi nhận."""
        t = self.doc.add_table(rows=1, cols=len(rong))
        t.autofit = False
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        pr = t._tbl.tblPr
        pr.append(parse_xml(f'<w:tblCellMar {nsdecls("w")}><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/></w:tblCellMar>'))
        pr.append(_el('w:tblCaption', val='khung-the-thuc'))
        for col, cell, r in zip(t._tbl.tblGrid.findall(qn('w:gridCol')), t.rows[0].cells, rong):
            col.set(qn('w:w'), str(round(r * 567)))
            cell.width = Cm(r)
        t.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
        return t.rows[0].cells

    def _tc(self, p, text):
        """Trường TC: đưa tiêu đề hai dòng (Phần/Chương La Mã, Phụ lục) vào mục lục thành một dòng."""
        sach = chuan(text).replace('"', "'")
        self._truong(p, f'TC "{sach}" \\f C \\l 1')

    # ---------------------------------------------------------------- thể thức NĐ 30
    def quoc_hieu(self, co_quan, chu_quan='', so='', ky_hieu='', dia_danh='', ngay=None, trich_yeu_cong_van='', so_co=True):
        """Ô 1-4 và 5b. ngay = (ngày, tháng, năm), phần tử None để trống chờ điền. so='' để văn thư cấp số."""
        trai_rong, phai_rong = 6.0, 10.0
        trai, phai = self._khung(trai_rong, phai_rong)
        if chu_quan:
            self._o(trai, chu_quan.upper(), 13)
        self._o(trai, co_quan.upper(), 13, dam=True)
        dai = min(_rong_chu(co_quan.upper(), 13, True), trai_rong)
        self._ke(trai, dai * 0.42, trai_rong)
        if so_co:
            so = f'{int(so):02d}' if str(so).isdigit() else (so or '      ')
            self._o(trai, f'Số: {so}/{ky_hieu}', 13, truoc=4)
        if trich_yeu_cong_van:
            self._o(trai, f'V/v {trich_yeu_cong_van}', 13, truoc=6)
        self._o(phai, 'CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', 13, dam=True)
        self._o(phai, 'Độc lập - Tự do - Hạnh phúc', 14, dam=True)
        self._ke(phai, _rong_chu('Độc lập - Tự do - Hạnh phúc', 14, True), phai_rong)
        if dia_danh:
            n, t, y = ngay or (None, None, None)
            ngay_s = f'{n:02d}' if n else '    '
            thang_s = ('%02d' % t if t < 3 else str(t)) if t else '    '
            self._o(phai, f'{dia_danh}, ngày {ngay_s} tháng {thang_s} năm {y or "      "}', 14, nghieng=True, truoc=4)
        self._cach(6)

    def _cach(self, pt):
        p = self._p(style='Thể thức')
        p.paragraph_format.line_spacing = Pt(pt)
        return p

    def ten_loai(self, ten, trich_yeu=''):
        """Ô 5a: tên loại in hoa, trích yếu chữ thường, đều đậm và canh giữa."""
        p = self._p(ten.upper(), 'Tiêu đề giữa')
        p.paragraph_format.space_before = Pt(6)
        if trich_yeu:
            p.paragraph_format.space_after = Pt(0)
            p = self._p(trich_yeu, 'Tiêu đề giữa')
            p.paragraph_format.space_after = Pt(2)
            self._ke(self.doc, min(_rong_chu(trich_yeu, 14, True), RONG) * 0.4, RONG)
        self._cach(6)

    def kem_theo(self, text):
        """Dòng '(Kèm theo Quyết định số ... )' dưới tên văn bản hoặc phụ lục."""
        p = self._p(text, 'Tiêu đề giữa')
        p.runs[0].bold, p.runs[0].italic = False, True

    def kinh_gui(self, *noi):
        """Ô 9a. Một nơi: cùng dòng. Nhiều nơi: mỗi nơi một dòng, gạch đầu dòng thẳng dưới dấu hai chấm."""
        self._cach(6)
        if len(noi) == 1:
            p = self._p(f'Kính gửi: {noi[0].rstrip(".;")}.', 'Kính gửi')
            p.alignment, p.paragraph_format.first_line_indent = AL.CENTER, Cm(0)
            return
        p = self._p('Kính gửi:', 'Kính gửi')
        p.paragraph_format.first_line_indent = Cm(3)
        p.paragraph_format.space_after = Pt(0)
        le = 3 + _rong_chu('Kính gửi', 14)
        for i, ten in enumerate(noi):
            p = self._p(f'- {ten.rstrip(".;")}{"." if i == len(noi) - 1 else ";"}', 'Kính gửi')
            p.alignment = AL.LEFT
            p.paragraph_format.left_indent, p.paragraph_format.first_line_indent = Cm(le + .3), Cm(-.3)
            p.paragraph_format.space_after = Pt(6 if i == len(noi) - 1 else 0)

    def can_cu(self, *cac):
        """Căn cứ ban hành: nghiêng, mỗi căn cứ một dòng, cuối dòng ';', dòng cuối '.'."""
        for i, text in enumerate(cac):
            p = self._p(text.rstrip('.;') + ('.' if i == len(cac) - 1 else ';'))
            p.runs[0].italic = True

    def quyet_dinh(self, tham_quyen=None, tu='QUYẾT ĐỊNH:'):
        """Dòng thẩm quyền ban hành (trước căn cứ) hoặc dòng 'QUYẾT ĐỊNH:' (sau căn cứ)."""
        self._p(tham_quyen.upper() if tham_quyen else tu, 'Tiêu đề giữa')

    def chu_ky(self, chuc_vu, ho_ten, quyen_han='', noi_nhan=(), chuc_vu_khac='', khoang_ky=4):
        """Ô 7a-7c, 8, 9b. quyen_han: 'TM. ...', 'KT. GIÁM ĐỐC', 'TL. ...', 'TUQ. ...', 'Q. ...'."""
        self._cach(6)
        trai, phai = self._khung(7.5, 8.5)
        if noi_nhan:
            self._o(trai, 'Nơi nhận:', 12, dam=True, nghieng=True, canh=AL.LEFT)
            for i, ten in enumerate(noi_nhan):
                self._o(trai, f'- {ten.rstrip(".;")}{"." if i == len(noi_nhan) - 1 else ";"}', 11, canh=AL.LEFT)
        self._khoi_ky(phai, chuc_vu, ho_ten, quyen_han, chuc_vu_khac, khoang_ky)

    def _khoi_ky(self, cell, chuc_vu, ho_ten, quyen_han='', chuc_vu_khac='', khoang_ky=4):
        for dong in (quyen_han, chuc_vu):
            if dong:
                self._o(cell, dong.upper(), 14, dam=True)
        for _ in range(khoang_ky):
            self._o(cell, '', 14)
        if chuc_vu_khac:
            self._o(cell, chuc_vu_khac.upper(), 14, dam=True)
        self._o(cell, ho_ten or '', 14, dam=True)

    def hai_chu_ky(self, trai, phai, noi_nhan=()):
        """Biên bản, hợp đồng: trai/phai = (chức danh, họ tên)."""
        self._cach(6)
        for cell, (chuc, ten) in zip(self._khung(8, 8), (trai, phai)):
            self._khoi_ky(cell, chuc, ten)
        if noi_nhan:
            self._cach(10)
            cell, _ = self._khung(8, 8)
            self._o(cell, 'Nơi nhận:', 12, dam=True, nghieng=True, canh=AL.LEFT)
            for i, ten in enumerate(noi_nhan):
                self._o(cell, f'- {ten.rstrip(".;")}{"." if i == len(noi_nhan) - 1 else ";"}', 11, canh=AL.LEFT)

    def bia(self, ten, phu_de='', co_quan='', chu_quan='', thong_tin=(), noi_thoi_gian=''):
        """Trang bìa tài liệu dài (NĐ 30 không quy định bìa). thong_tin: [(nhãn, giá trị)], giá trị rỗng = dòng chấm."""
        for text, dam in ((chu_quan, False), (co_quan, True)):
            if text:
                p = self._p(text.upper(), 'Thể thức')
                p.runs[0].bold = dam
        p = self._p(ten.upper(), 'Tiêu đề giữa')
        p.paragraph_format.space_before, p.runs[0].font.size = Pt(190), Pt(20)
        if phu_de:
            self._p(phu_de, 'Tiêu đề giữa').runs[0].font.size = Pt(16)
        for i, (nhan, gia_tri) in enumerate(thong_tin):
            p = self._p(f'{nhan}:\t{chuan(gia_tri)}', 'Thể thức')
            p.alignment = AL.LEFT
            f = p.paragraph_format
            f.left_indent, f.space_after = Cm(2.5), Pt(8)
            f.space_before = Pt(110 if i == 0 else 0)
            f.tab_stops.add_tab_stop(Cm(6.5))
            if not gia_tri:
                f.tab_stops.add_tab_stop(Cm(14), WD_TAB_ALIGNMENT.LEFT, WD_TAB_LEADER.DOTS)
                p.add_run('\t')
        if noi_thoi_gian:
            p = self._p(noi_thoi_gian, 'Thể thức')
            p.paragraph_format.space_before = Pt(110)

    # ---------------------------------------------------------------- mục lục, danh mục
    def _danh_muc(self, tieu_de, code, sang_trang=True):
        p = self._p(tieu_de, 'Tiêu đề giữa')
        p.paragraph_format.page_break_before = sang_trang
        p = self._p(style='table of figures')
        self._truong(p, code, 'Chạy cap_nhat.py hoặc nhấn F9 để cập nhật.')

    def muc_luc(self, sang_trang=True):
        self._danh_muc('MỤC LỤC', r'TOC \o "1-3" \f C \h \z', sang_trang)

    def danh_muc_hinh(self, sang_trang=True):
        self._danh_muc('DANH MỤC HÌNH ẢNH', r'TOC \h \z \c "Hình"', sang_trang)

    def danh_muc_bang(self, sang_trang=True):
        self._danh_muc('DANH MỤC BẢNG', r'TOC \h \z \c "Bảng"', sang_trang)

    # ---------------------------------------------------------------- đề mục
    def chuong(self, ten, danh_so=True):
        """Heading 1. danh_so=False cho MỞ ĐẦU, KẾT LUẬN, TÀI LIỆU THAM KHẢO."""
        p = self._p(ten.upper() if self.co_chuong else ten, 'Heading 1')
        if not (self.co_chuong and self.nhan_chuong):
            p.alignment = AL.JUSTIFY
        self.ngoai_chuong = not danh_so
        if danh_so:
            self.so_chuong += 1
        else:
            num = p._p.get_or_add_pPr().get_or_add_numPr()
            num.get_or_add_ilvl().val, num.get_or_add_numId().val = 0, 0
        self._cap, self._khoan = 1, 0

    def muc(self, ten):
        """Heading 2: 1.1."""
        self._can_chuong('mục 1.1')
        self._p(ten, 'Heading 2')
        self._cap, self._khoan = 2, 0

    def tieu_muc(self, ten):
        """Heading 3: 1.1.1 - cấp số sâu nhất; nhỏ hơn dùng diem()."""
        if self._cap < 2:
            raise ValueError(f'Tiểu mục "{ten}" phải nằm trong một mục 1.1.')
        self._p(ten, 'Heading 3')
        self._cap, self._khoan = 3, 0

    def _can_chuong(self, viec):
        if self.ngoai_chuong or not self.so_chuong:
            raise ValueError(f'{viec} phải nằm trong một chương có đánh số (gọi chuong() trước).')

    def diem(self, *cac):
        """Các ý a), b), c), d), đ)... theo bảng chữ cái tiếng Việt; gọi tiếp để đánh số tiếp trong cùng mục."""
        for text in cac:
            if self._khoan >= len(CHU_DIEM):
                raise ValueError('Quá nhiều điểm trong một mục, hãy chia mục nhỏ hơn.')
            self._p(f'{CHU_DIEM[self._khoan]}) {text}')
            self._khoan += 1

    def dat_lai_diem(self):
        self._khoan = 0

    # Văn bản bố cục theo phần, chương, mục, điều (quy chế, quy định, nghị quyết, quyết định)
    def de_muc_nd30(self, tu, so, ten):
        """tu = 'Phần' | 'Chương' (số La Mã) | 'Mục' | 'Tiểu mục' (số Ả Rập); tiêu đề ở dòng dưới, in hoa, giữa."""
        so_s = LA_MA[so] if tu in ('Phần', 'Chương') else str(so)
        p = self._p(f'{tu} {so_s}', 'Tiêu đề giữa')
        p.paragraph_format.space_after = Pt(0)
        if tu in ('Phần', 'Chương'):
            self._tc(p, f'{tu} {so_s}. {ten.upper()}')
        self._p(ten.upper(), 'Tiêu đề giữa')

    def dieu(self, ten='', noi_dung=''):
        """Điều đánh số liên tục. Có tiêu đề: cả dòng đậm. Không tiêu đề: chỉ 'Điều n.' đậm rồi tới nội dung."""
        self._dieu += 1
        self._khoan = 0
        p = self._p()
        p.add_run(f'Điều {self._dieu}. {chuan(ten)}'.rstrip() + ('' if ten else ' ')).bold = True
        if ten:
            p.paragraph_format.keep_with_next = True
            if noi_dung:
                self._p(noi_dung)
        elif noi_dung:
            p.add_run(chuan(noi_dung))

    def khoan(self, *cac):
        """Khoản 1., 2., 3. trong điều."""
        for i, text in enumerate(cac, 1):
            self._p(f'{i}. {text}')
        self._khoan = 0

    # ---------------------------------------------------------------- nội dung
    def doan(self, *cac):
        for text in cac:
            self._p(text)

    def gach(self, *cac):
        """Ý dấu '-'. Phần tử dạng (ý, [ý con, ...]) sinh ý con dấu '+'."""
        for y in cac:
            text, con = (y, ()) if isinstance(y, str) else y
            self._p(text, 'Ý gạch')
            for t in con:
                self._p(t, 'Ý cộng')

    def ket(self, text):
        """Đoạn cuối của văn bản hành chính, kết thúc bằng './.' theo mẫu Phụ lục III."""
        self._p(text.rstrip('./ ') + './.')

    def _nhan(self, p, nhan):
        if self.phu_luc_hien_tai:
            dau = self._dem_phu_luc.get(nhan, 0) == 0
            self._dem_phu_luc[nhan] = self._dem_phu_luc.get(nhan, 0) + 1
            p.add_run(f'{self.phu_luc_hien_tai}.')
            self._truong(p, f'SEQ {nhan} \\* ARABIC' + (' \\r 1' if dau else ''), '1')
        elif self.co_chuong:
            self._can_chuong(f'{nhan} đánh số theo chương')
            self._truong(p, r'STYLEREF 1 \s', str(self.so_chuong))
            p.add_run('.')
            self._truong(p, f'SEQ {nhan} \\* ARABIC \\s 1', '1')
        else:
            self._truong(p, f'SEQ {nhan} \\* ARABIC', '1')

    def _ten(self, nhan, ten, style):
        p = self._p(style=style)
        p.add_run(f'{nhan} ')
        self._nhan(p, nhan)
        p.add_run(f'. {chuan(ten).rstrip(".")}')
        self._danh_dau(p, nhan)
        return p

    def _danh_dau(self, p, nhan):
        """Đánh dấu 'Hình 1.1' để tham chiếu chéo bằng tham_chieu()."""
        if not getattr(self, '_ma', None):
            return
        self._bm = getattr(self, '_bm', 100) + 1
        runs = p.runs
        cuoi = max(i for i, r in enumerate(runs) if r._r.find(qn('w:fldChar')) is not None)
        runs[0]._r.addprevious(_el('w:bookmarkStart', id=self._bm, name=self._ma))
        runs[cuoi]._r.addnext(_el('w:bookmarkEnd', id=self._bm))
        self._ma = None

    def ma(self, ten):
        """Đặt mã cho hình/bảng ngay sau nó: vb.ma('h_tongthe').hinh(...)."""
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,38}', ten):
            raise ValueError('Mã chỉ gồm chữ không dấu, số, gạch dưới.')
        self._ma = ten
        return self

    def doan_tham_chieu(self, text):
        """Đoạn có tham chiếu động: 'Cấu trúc thể hiện ở {h_tongthe}.' -> trường REF 'Hình 1.1'."""
        p = self._p()
        for i, phan in enumerate(re.split(r'\{([A-Za-z]\w*)\}', text)):
            if i % 2:
                self._truong(p, f'REF {phan} \\h', '?')
            elif phan:
                p.add_run(chuan(phan))

    def hinh(self, duong_dan, ten, rong=None, nguon=''):
        """Hình canh giữa, tên hình ở DƯỚI, in nghiêng. rong tính bằng cm, mặc định vừa vùng chữ."""
        with Image.open(duong_dan) as img:
            w, h = img.size
        rong = min(rong or RONG, RONG)
        if rong * h / w > CAO - 5:
            rong = (CAO - 5) * w / h
        p = self._p(style='Hình')
        hinh = p.add_run().add_picture(str(duong_dan), width=Cm(rong))
        hinh._inline.docPr.set('descr', chuan(ten))
        cap = self._ten('Hình', ten, 'Tên hình')
        if nguon:
            cap.paragraph_format.space_after = Pt(0)
            self._p(f'(Nguồn: {nguon})', 'Tên hình')

    def bang(self, ten, dau, dong, rong=None, canh_giua=(), canh_phai=(), co_chu=CO_CHU, nguon=''):
        """Bảng: tên ở TRÊN, in nghiêng; tự giãn theo cửa sổ (100 % bề rộng); dòng đầu không tô nền, lặp lại qua trang.

        rong: tỉ lệ các cột. canh_giua/canh_phai: chỉ số cột. Dòng chỉ có một phần tử = dòng nhóm, gộp ô.
        co_chu: 14 (mặc định); chỉ hạ 13 khi bảng nhiều cột.
        """
        self._ten('Bảng', ten, 'Tên bảng')
        n = len(dau)
        rong = rong or [1] * n
        if len(rong) != n or any(len(r) not in (1, n) for r in dong):
            raise ValueError(f'Bảng "{ten}": số cột không khớp.')
        t = self.doc.add_table(rows=0, cols=n)
        t.style = 'Table Grid'
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        pr = t._tbl.tblPr
        tblw = pr.find(qn('w:tblW'))
        tblw.set(qn('w:type'), 'pct')       # AutoFit Window = 100 %
        tblw.set(qn('w:w'), '5000')
        t.autofit = True
        tong = sum(rong)
        for col, r in zip(t._tbl.tblGrid.findall(qn('w:gridCol')), rong):
            col.set(qn('w:w'), str(round(r / tong * RONG * 567)))
        for i, gia_tri in enumerate([dau, *dong]):
            row = t.add_row()
            trpr = row._tr.get_or_add_trPr()
            trpr.append(OxmlElement('w:cantSplit'))
            if i == 0:
                trpr.append(OxmlElement('w:tblHeader'))
            nhom = i > 0 and len(gia_tri) == 1 and n > 1
            cells = row.cells
            for cell, r in zip(cells, rong):
                tcw = cell._tc.get_or_add_tcPr().get_or_add_tcW()
                tcw.set(qn('w:type'), 'pct')
                tcw.set(qn('w:w'), str(round(r / tong * 5000)))
            if nhom:
                cells = [cells[0].merge(cells[-1])]
            for j, (cell, text) in enumerate(zip(cells, gia_tri)):
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                p = cell.paragraphs[0]
                p.style = self.doc.styles['Chữ trong bảng']
                run = p.add_run(chuan(text))
                run.font.size = Pt(co_chu) if co_chu != CO_CHU else None
                if i == 0:
                    run.bold, p.alignment = True, AL.CENTER
                elif nhom:
                    run.italic = True
                elif j in canh_giua:
                    p.alignment = AL.CENTER
                elif j in canh_phai:
                    p.alignment = AL.RIGHT
                if i == 0 or nhom or (len(dong) <= 6 and i < len(dong)):
                    p.paragraph_format.keep_with_next = True
        if nguon:
            p = self._p(f'(Nguồn: {nguon})', 'Tên hình')
            p.paragraph_format.space_before = Pt(3)
        else:
            self._cach(8)

    def cong_thuc(self, bieu_thuc, giai_thich=None):
        """Công thức giữa dòng, số (chương.thứ tự) sát lề phải. Viết dạng tuyến tính của Word: 'U=I×R', 'y=(a+b)/c',
        'x_1^2', '√(a+b)'. cap_nhat.py đổi sang dạng trình bày chuyên nghiệp. giai_thich: [(ký hiệu, ý nghĩa)]."""
        p = self._p(style='Công thức')
        p.add_run('\t')
        sach = chuan(bieu_thuc).replace('&', '&amp;').replace('<', '&lt;')
        p._p.append(parse_xml(
            f'<m:oMath {nsdecls("m", "w")}><m:r><w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr>'
            f'<m:t xml:space="preserve">{sach}</m:t></m:r></m:oMath>'))
        p.add_run('\t(')
        self._nhan(p, 'Công_thức')
        p.add_run(')')
        if giai_thich:
            self._p('Trong đó:').paragraph_format.keep_with_next = True
            for i, (k, v) in enumerate(giai_thich):
                p = self._p(style='Ý gạch')
                for j, phan in enumerate(re.split(r'_(\w+)', chuan(k))):  # U_1 -> U với chỉ số dưới 1
                    if phan:
                        p.add_run(phan).font.subscript = True if j % 2 else None
                p.add_run(f': {chuan(v)}{"." if i == len(giai_thich) - 1 else ";"}')

    def phu_luc(self, ten, kem_theo=''):
        """Phụ lục: trang mới, đánh số trang riêng, số La Mã (một phụ lục duy nhất vẫn ghi 'Phụ lục I')."""
        sec = self.doc.add_section(WD_SECTION.NEW_PAGE)
        self._trang(sec)
        self._so_trang(sec, bat_dau=1)
        self._so_phu_luc += 1
        self.phu_luc_hien_tai = LA_MA[self._so_phu_luc]
        self._dem_phu_luc = {}
        p = self._p(f'Phụ lục {self.phu_luc_hien_tai}', 'Tiêu đề giữa')
        p.paragraph_format.space_after = Pt(0)
        self._tc(p, f'Phụ lục {self.phu_luc_hien_tai}. {ten.upper()}')
        self._p(ten.upper(), 'Tiêu đề giữa')
        if kem_theo:
            self.kem_theo(kem_theo)
        self._khoan = 0

    def luu(self, duong_dan, ghi_de=False):
        duong_dan = Path(duong_dan)
        if duong_dan.exists() and not ghi_de:
            raise FileExistsError(f'{duong_dan} đã có; đổi tên hoặc truyền ghi_de=True khi người dùng đồng ý.')
        self.doc.save(str(duong_dan))
        return duong_dan
