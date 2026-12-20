"""Vẽ hình cho văn bản: sinh file .drawio (mở, sửa được ở app.diagrams.net) và xuất .png bằng trình xem draw.io.

Tỉ lệ 1:1 với trang giấy: 605 px = 16 cm, chữ 16 px = 12 pt. Chèn vào văn bản đúng `rong_cm` trả về thì mọi hình cùng cỡ chữ.
Mũi tên nối tâm cạnh, hoặc nối tại tọa độ tuyệt đối (`tai`), nên luôn ngang/dọc, không lệch.

    h = Hinh('cau_truc', 604, 300)
    h.o('pc', 100, 10, 200, 50, '<b>Máy tính</b><br>Phần mềm'); h.o('cpu', 100, 120, 200, 50, 'Bo CPU')
    h.noi('pc', 'd', 'cpu', 't', hai_dau=True)
    xuat([h], 'Hinh_bao_cao')        # -> Hinh_bao_cao/cau_truc.drawio, .png; trả về {tên: rộng cm}
Xuất ảnh cần Edge hoặc Chrome và mạng (tải trình xem draw.io); nội dung hình chỉ xử lý trên máy.
"""
import html
import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

FONT = 'Times New Roman'
CO = 16
NEN = {'trang': '#FFFFFF', 'lam': '#DAE8FC', 'luc': '#D5E8D4', 'cam': '#FFE6CC', 'hong': '#F8CECC', 'xam': '#F2F2F2',
       'khong': 'none'}
VIEWER = 'https://viewer.diagrams.net/js/viewer-static.min.js'
TRINH_DUYET = (r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
               r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
               r'C:\Program Files\Google\Chrome\Application\chrome.exe')


class Hinh:
    def __init__(self, ten, rong, cao):
        self.ten, self.rong, self.cao = ten, rong, cao
        self.vung, self.cells, self._n = {}, [], 0

    def _id(self):
        self._n += 1
        return f'_{self._n}'

    def o(self, ma, x, y, w, h, chu='', nen='trang', kieu='', co=CO, vien=True):
        """Ô chữ nhật. chu là HTML đơn giản (<b>, <br>, <i>). kieu: thêm thuộc tính style của draw.io."""
        ma = ma or self._id()
        self.vung[ma] = (x, y, w, h)
        style = (f'rounded=0;whiteSpace=wrap;html=1;fontFamily={FONT};fontSize={co};fontColor=#000000;spacing=3;'
                 f'fillColor={NEN.get(nen, nen)};strokeColor={"#333333" if vien else "none"};strokeWidth=1.25;{kieu}')
        self.cells.append(f'<mxCell id="{ma}" value="{html.escape(chu)}" style="{style}" vertex="1" parent="1">'
                          f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
        return ma

    def thoi(self, ma, x, y, w, h, chu, nen='cam'):
        return self.o(ma, x, y, w, h, chu, nen, 'shape=rhombus;perimeter=rhombusPerimeter;')

    def vung_net_dut(self, ma, x, y, w, h):
        return self.o(ma, x, y, w, h, '', 'khong', 'dashed=1;strokeColor=#7F7F7F;')

    def dai(self, ma, x, y, w, h, chu, nen='xam'):
        """Dải tên tầng, chữ xoay dọc."""
        return self.o(ma, x, y, w, h, f'<b>{chu}</b>', nen, 'horizontal=0;')

    def chu(self, x, y, w, h, chu, canh='left', co=CO, nen='khong'):
        return self.o(None, x, y, w, h, chu, nen, f'align={canh};verticalAlign=middle;spacing=0;', co, vien=False)

    def _canh(self, ma, canh, tai):
        x, y, w, h = self.vung[ma]
        if canh in 'td':
            px = x + w / 2 if tai is None else tai
            return (px - x) / w, 0 if canh == 't' else 1, (px, y if canh == 't' else y + h)
        py = y + h / 2 if tai is None else tai
        return 0 if canh == 'l' else 1, (py - y) / h, (x if canh == 'l' else x + w, py)

    def noi(self, a, canh_a, b, canh_b, tai=None, tai_a=None, tai_b=None, qua=(), hai_dau=False, dau=True, mau='#000000',
            day=1.5, dut=False):
        """Nối cạnh a -> cạnh b ('t','d','l','r'). tai: tọa độ chung; qua: các điểm gãy [(x, y)]."""
        ax, ay, pa = self._canh(a, canh_a, tai if tai_a is None else tai_a)
        bx, by, pb = self._canh(b, canh_b, tai if tai_b is None else tai_b)
        duong = [pa, *qua, pb]
        for p, q in zip(duong, duong[1:]):
            if abs(p[0] - q[0]) > .01 and abs(p[1] - q[1]) > .01:
                raise ValueError(f'{self.ten}: đường {a}->{b} bị chéo giữa {p} và {q}.')
        diem = ''.join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in qua)
        self._canh_noi(f'exitX={ax:.5f};exitY={ay:.5f};exitDx=0;exitDy=0;entryX={bx:.5f};entryY={by:.5f};entryDx=0;entryDy=0;',
                       f'source="{a}" target="{b}"', f'<Array as="points">{diem}</Array>' if diem else '', hai_dau, dau, mau, day, dut)

    def duong(self, *diem, dau=False, mau='#000000', day=1.5, dut=False):
        """Đường tự do theo tọa độ (vẽ mạch điện)."""
        (x1, y1), *giua, (x2, y2) = diem
        arr = ''.join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in giua)
        self._canh_noi('', '', f'<mxPoint x="{x1}" y="{y1}" as="sourcePoint"/><mxPoint x="{x2}" y="{y2}" as="targetPoint"/>'
                       + (f'<Array as="points">{arr}</Array>' if arr else ''), False, dau, mau, day, dut, 'none')

    def _canh_noi(self, neo, dau_noi, hinh, hai_dau, dau, mau, day, dut, kieu='orthogonalEdgeStyle'):
        mui = 'block;endFill=1;endSize=5' if dau else 'none'
        mui2 = 'block;startFill=1;startSize=5' if hai_dau else 'none'
        style = (f'edgeStyle={kieu};rounded=0;html=1;strokeColor={mau};strokeWidth={day};endArrow={mui};startArrow={mui2};'
                 f'{"dashed=1;" if dut else ""}{neo}')
        self.cells.append(f'<mxCell id="{self._id()}" style="{style}" edge="1" parent="1" {dau_noi}>'
                          f'<mxGeometry relative="1" as="geometry">{hinh}</mxGeometry></mxCell>')

    def cham(self, x, y, r=4, dac=True):
        self.o(None, x - r, y - r, 2 * r, 2 * r, '', '#000000' if dac else 'trang', 'ellipse;perimeter=ellipsePerimeter;')

    def model(self):
        return (f'<mxGraphModel dx="800" dy="800" grid="1" gridSize="10" guides="1" connect="1" arrows="1" page="1" '
                f'pageWidth="{self.rong}" pageHeight="{self.cao}" math="0" shadow="0"><root><mxCell id="0"/>'
                f'<mxCell id="1" parent="0"/>{"".join(self.cells)}</root></mxGraphModel>')


def xuat(cac_hinh, thu_muc, ti_le=4):
    """Ghi .drawio + .png; trả về {tên: bề rộng cm ở tỉ lệ 1:1}."""
    thu_muc = Path(thu_muc)
    thu_muc.mkdir(parents=True, exist_ok=True)
    exe = next((p for p in TRINH_DUYET if Path(p).exists()), None)
    if exe is None:
        raise RuntimeError('Không thấy Edge hoặc Chrome để xuất ảnh.')
    rong = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tam:
        for h in cac_hinh:
            xml = f'<mxfile host="app.diagrams.net"><diagram id="{h.ten}" name="{h.ten}">{h.model()}</diagram></mxfile>'
            (thu_muc / f'{h.ten}.drawio').write_text(xml, encoding='utf-8')
            cau_hinh = html.escape(json.dumps({'xml': xml, 'nav': False, 'toolbar': None, 'resize': False, 'border': 10,
                                               'lightbox': False, 'auto-fit': False}))
            trang = Path(tam) / f'{h.ten}.html'
            trang.write_text('<!doctype html><meta charset="utf-8"><style>body{margin:0;background:#fff}</style>'
                             f'<div class="mxgraph" data-mxgraph="{cau_hinh}"></div><script src="{VIEWER}"></script>',
                             encoding='utf-8')
            png = Path(tam) / f'{h.ten}.png'
            subprocess.run([exe, '--headless=new', '--disable-gpu', '--hide-scrollbars', f'--user-data-dir={tam}/hs',
                            f'--force-device-scale-factor={ti_le}', f'--window-size={h.rong + 60},{h.cao + 60}',
                            '--virtual-time-budget=15000', f'--screenshot={png}', trang.as_uri()],
                           check=True, capture_output=True, timeout=120)
            img = Image.open(png).convert('RGB')
            khung = ImageChops.difference(img, Image.new('RGB', img.size, 'white')).getbbox()
            if khung is None:
                raise RuntimeError(f'{h.ten}: ảnh trắng (không tải được trình xem draw.io?).')
            le = 2 * ti_le
            img = img.crop((max(0, khung[0] - le), max(0, khung[1] - le), min(img.width, khung[2] + le), min(img.height, khung[3] + le)))
            img.save(thu_muc / f'{h.ten}.png', dpi=(96 * ti_le, 96 * ti_le))
            rong[h.ten] = img.width / ti_le / 96 * 2.54
    return rong
