"""Biên bản kiểm tra: nội dung dựng từ một phiên đã lưu (hàm thuần, không I/O, không Widgets).

Excel (`src/report_xlsx.py`) và PDF (`src/report_pdf.py`) dùng chung kết quả ``build_report``. Không rẽ nhánh theo
giá thử hay mã bài: tên khối, nhóm, nhãn, đơn vị, số lẻ lấy từ bản sao cấu hình lưu trong phiên.

Quyết định người dùng 2026-12-15: giá trị danh định thay cho số đo (bỏ trống ô nhập, mô-đun chưa gắn) in như số đo,
không ghi chú; lượt mô phỏng có dòng "KẾT QUẢ MÔ PHỎNG"; lượt tự kiểm tra giá thử không xuất biên bản.
Bổ sung 2026-12-15: chỉ in thông tin cần thiết — tên tín hiệu bỏ phần ngoặc giải thích (chân giắc, ghi chú), không
thêm "(bước N)"/"(trị tuyệt đối)", thời gian kiểm tra dạng ngắn "giờ ngày/tháng/năm", không in mã phiên/giờ xuất.
Kênh ADC khai báo ``installed=False`` (2026-12-20): số CPU đọc được không dùng để đánh giá nên biên bản ghi "Không đo",
không in giá trị danh định như số đo.
"""
from datetime import datetime
import re

from PySide6.QtCore import QSettings

from src.common.config import REPORT_DIR, REPORT_TEMPLATE, SETTINGS_ORGANIZATION
from src.common.testing import Mode

SIMULATION_MARK = 'KẾT QUẢ MÔ PHỎNG'
NOT_MEASURED = 'Không đo'
# Cột bảng kết quả (tiêu đề, mm): dùng chung cho Excel và PDF; tổng = vùng in A4 trừ lề trái 30, phải 15 mm.
COLUMNS = (('STT', 11), ('BÀI KIỂM TRA', 52), ('DANH ĐỊNH', 21), ('GIỚI HẠN MIN', 16), ('GIỚI HẠN MAX', 16),
           ('GIÁ TRỊ ĐO', 26), ('KẾT QUẢ', 23))

# Thông tin cố định, nhập ở trang Cài đặt. Đơn vị/người ký dùng chung; thông tin trang bị theo từng giá thử.
ORG_FIELDS = (
    ('don_vi_cap_tren', 'Đơn vị cấp trên'),
    ('don_vi', 'Đơn vị (nhà máy)'),
    ('dia_danh', 'Địa danh (ghi trước ngày tháng)'),
    ('truong_phong', 'Trưởng phòng KCS'),
    ('giam_doc', 'Phó giám đốc (ký thay giám đốc)'),
)
EQUIP_FIELDS = (
    ('ten_trang_bi', 'Tên trang bị ĐL-TN'),
    ('ky_hieu', 'Ký hiệu'),
    ('nuoc_san_xuat', 'Nước (hãng) sản xuất'),
    ('nam_san_xuat', 'Năm sản xuất'),
    ('don_vi_su_dung', 'Đơn vị sử dụng'),
    ('phuong_phap', 'Phương pháp thực hiện'),
)
# Thông tin riêng từng biên bản, nhập khi lưu/xuất; lưu cùng phiên (khóa ``report``).
SESSION_FIELDS = (
    ('so_bien_ban', 'Số biên bản'),
    ('nhiet_do', 'Nhiệt độ (°C)'),
    ('do_am', 'Độ ẩm (%)'),
    ('ben_ngoai', '1. Kiểm tra bên ngoài'),
    ('kha_nang', '2. Kiểm tra khả năng làm việc'),
    ('nguoi_kiem_tra', 'Người kiểm tra'),
    ('ket_luan', 'Kết luận'),
)

RESULT_TEXT = {'PASS': 'Đạt', 'FAIL': 'Không đạt', 'ERROR': 'Lỗi', 'SKIPPED': 'Không thực hiện',
               'BLOCKED': 'Không thực hiện', 'ABORTED': 'Dừng', 'Chưa đánh giá': '—'}
ROMAN = ('I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII')
_ROMAN_PREFIX = re.compile(r'^\s*([IVXLC]+)\s*[·.\-:]\s*(.+)$')
_EXPLANATION = re.compile(r'\s*\([^()]*\)')


class ReportSettings:
    """Thông tin cố định của biên bản, thư mục lưu và mẫu Excel (QSettings)."""

    def __init__(self, settings=None):
        self.settings = settings or QSettings(SETTINGS_ORGANIZATION, 'report')

    def _get(self, key, default=''):
        value = self.settings.value(key, default)
        return '' if value is None else str(value)

    def fields(self, bench_id, target_name=''):
        values = {key: self._get(f'org/{key}') for key, _ in ORG_FIELDS}
        values.update({key: self._get(f'bench/{bench_id}/{key}') for key, _ in EQUIP_FIELDS})
        if not values['ten_trang_bi']:
            values['ten_trang_bi'] = target_name
        return values

    def save_fields(self, bench_id, values):
        for key, _ in ORG_FIELDS:
            self.settings.setValue(f'org/{key}', values.get(key, ''))
        for key, _ in EQUIP_FIELDS:
            self.settings.setValue(f'bench/{bench_id}/{key}', values.get(key, ''))
        self.settings.sync()

    @property
    def output_dir(self):
        return self._get('output_dir') or str(REPORT_DIR)

    @property
    def template(self):
        return self._get('template') or str(REPORT_TEMPLATE)

    def set_paths(self, output_dir, template):
        self.settings.setValue('output_dir', output_dir)
        self.settings.setValue('template', template)
        self.settings.sync()

    def last_operator(self, username):
        return self._get(f'operator/{username}') or username

    def remember_operator(self, username, name):
        self.settings.setValue(f'operator/{username}', name)


def can_report(session):
    """``(True, '')`` hoặc ``(False, lý do)``."""
    if not session:
        return False, 'Chưa có phiên kiểm tra.'
    if session.get('mode') == Mode.SELF.value:
        return False, 'Lượt tự kiểm tra giá thử không xuất biên bản.'
    if session.get('state') != 'finished':
        return False, 'Lượt kiểm tra chưa kết thúc.'
    if not any(a.get('status') != 'PAUSED' for a in session.get('attempts', [])):
        return False, 'Phiên chưa có bài nào.'
    return True, ''


def local_time(text):
    """ISO UTC trong phiên → giờ máy."""
    try:
        return datetime.fromisoformat(text).astimezone()
    except (TypeError, ValueError):
        return None


def _places(value):
    text = f'{abs(value):.4f}'.rstrip('0')
    return len(text.split('.')[1]) if '.' in text else 0


def number(value, decimals):
    """Dấu chấm thập phân, dấu trừ thật."""
    text = f'{value:.{decimals}f}'
    return text.replace('-', '−') if value < 0 else text


def _with_unit(text, unit):
    return f'{text} {unit}' if text and unit else text


def _not_measured(m):
    return m.get('source') == 'adc-absent'


def _latest_attempts(session):
    """Lần chạy cuối của mỗi bài (bỏ PAUSED), theo thứ tự chạy lần đầu."""
    latest = {}
    for attempt in session.get('attempts', []):
        if attempt.get('status') != 'PAUSED':
            latest[attempt['test_id']] = attempt
    return latest


def default_conclusion(verdict, unmeasured=0):
    if verdict == 'PASS' and unmeasured:
        return f'Chưa đủ căn cứ kết luận ({unmeasured} điểm không đo).'
    return 'Đạt yêu cầu kỹ thuật.' if verdict == 'PASS' else 'Không đạt yêu cầu kỹ thuật.'


def default_info(session, settings, username=None):
    """Thông tin riêng của biên bản: lần trước đã lưu trong phiên, nếu chưa có thì gợi ý."""
    saved = dict(session.get('report') or {})
    info = {key: '' for key, _ in SESSION_FIELDS}
    info['nguoi_kiem_tra'] = settings.last_operator(username or session.get('operator') or '')
    info['ket_luan'] = default_conclusion(
        session.get('verdict'),
        sum(_not_measured(m) for a in _latest_attempts(session).values() for m in a.get('measurements', [])))
    info.update({k: v for k, v in saved.items() if k in info})
    return info


def file_stem(session):
    start = local_time(session.get('started_at')) or datetime.now()
    serial = re.sub(r'[^0-9A-Za-z_-]+', '-', str(session.get('serial') or 'khong-so')).strip('-') or 'khong-so'
    return f'BB_{serial}_{start:%Y%m%d-%H%M%S}'


def signal_name(label):
    """Tên tín hiệu cho biên bản: bỏ phần ngoặc giải thích, ví dụ "Điện áp pha A (XP1-33)" → "Điện áp pha A"."""
    return _EXPLANATION.sub('', label or '').strip() or (label or '')


def _time_span(start, end):
    """Ngắn gọn: "08:30 15/12/2026"; có giờ kết thúc: "08:30 - 09:12 15/12/2026"."""
    if start is None:
        return ''
    if end is None:
        return f'{start:%H:%M %d/%m/%Y}'
    if start.date() == end.date():
        return f'{start:%H:%M} - {end:%H:%M %d/%m/%Y}'
    return f'{start:%H:%M %d/%m/%Y} - {end:%H:%M %d/%m/%Y}'


def _group_title(group, index):
    match = _ROMAN_PREFIX.match(group or '')
    if match:
        return match.group(1), match.group(2).strip()
    return ROMAN[index] if index < len(ROMAN) else str(index + 1), (group or 'Bài kiểm tra')


def _measurement_cells(m, signal):
    unit = m.get('unit') or signal.get('unit', '')
    nominal, tolerance, value = m.get('nominal'), m.get('tolerance'), m.get('value')
    states = signal.get('states') if signal.get('kind') == 'boolean' else None
    if states:
        label = lambda v: '' if v is None else states.get(str(int(v)), {}).get('label', str(v))
        return label(nominal), '', '', label(value)
    # Danh định/giới hạn theo số lẻ của tiêu chuẩn; giá trị đo theo số lẻ khai báo của tín hiệu.
    limit_places = min(4, max([_places(x) for x in (nominal, tolerance) if isinstance(x, (int, float))] or [0]))
    value_places = min(4, int(signal.get('decimals', 2)))
    lower = upper = ''
    if isinstance(nominal, (int, float)) and isinstance(tolerance, (int, float)):
        lower, upper = number(nominal - tolerance, limit_places), number(nominal + tolerance, limit_places)
    nominal_text = _with_unit(number(nominal, limit_places), unit) if isinstance(nominal, (int, float)) else ''
    value_text = _with_unit(number(value, value_places), unit) if isinstance(value, (int, float)) else '—'
    if _not_measured(m):
        value_text = '—'
    return nominal_text, lower, upper, value_text


def report_rows(session):
    """Nhóm → bài → số đo (bài một số đo gộp một dòng). Lần chạy cuối của mỗi bài (bỏ PAUSED)."""
    profile = session.get('profile') or {}
    signals = {s['id']: s for s in (profile.get('system') or {}).get('signals', [])}
    tests = {t['id']: t for t in (profile.get('target') or {}).get('tests', [])}
    rows, groups, number_in_group = [], [], 0
    for test_id, attempt in _latest_attempts(session).items():
        test = tests.get(test_id, {})
        group = test.get('group', '')
        if group not in groups:
            groups.append(group)
            stt, title = _group_title(group, len(groups) - 1)
            rows.append(dict(kind='group', stt=stt, name=title.upper()))
            number_in_group = 0
        number_in_group += 1
        name = attempt.get('name') or test.get('name', test_id)
        result = RESULT_TEXT.get(attempt.get('status'), attempt.get('status', ''))
        measurements = attempt.get('measurements', [])
        if attempt.get('status') == 'PASS' and any(_not_measured(m) for m in measurements):
            result = NOT_MEASURED  # Bài còn điểm không đo thì không ghi "Đạt".
        labels = [signal_name(signals.get(m['signal'], {}).get('label', m['signal'])) for m in measurements]
        if len(measurements) == 1:
            m = measurements[0]
            cells = _measurement_cells(m, signals.get(m['signal'], {}))
            rows.append(dict(kind='test', stt=str(number_in_group), name=f'{name}: {labels[0]}',
                             nominal=cells[0], min=cells[1], max=cells[2], value=cells[3], result=result))
            continue
        rows.append(dict(kind='test', stt=str(number_in_group), name=name, nominal='', min='', max='', value='',
                         result=result))
        for index, (m, label) in enumerate(zip(measurements, labels), 1):
            cells = _measurement_cells(m, signals.get(m['signal'], {}))
            rows.append(dict(kind='item', stt=f'{number_in_group}.{index}', name=label, nominal=cells[0],
                             min=cells[1], max=cells[2], value=cells[3],
                             result=NOT_MEASURED if _not_measured(m)
                             else RESULT_TEXT.get(m.get('status'), m.get('status', ''))))
    return rows


def build_report(session, fixed, info):
    """``fixed``: ReportSettings.fields(); ``info``: thông tin riêng biên bản (SESSION_FIELDS)."""
    profile = session.get('profile') or {}
    system = profile.get('system') or {}
    start, end = local_time(session.get('started_at')), local_time(session.get('ended_at'))
    day = start or datetime.now()
    place = (fixed.get('dia_danh') or '').strip()
    date_text = f'ngày {day:%d} tháng {day:%m} năm {day:%Y}'
    fields = {key: (fixed.get(key) or '').strip() for key, _ in ORG_FIELDS + EQUIP_FIELDS}
    fields.update({key: (info.get(key) or '').strip() for key, _ in SESSION_FIELDS})
    if not fields['phuong_phap']:
        fields['phuong_phap'] = f"{session.get('mode', '')} trên giá thử {system.get('name', '')}".strip()
    for key, unit in (('nhiet_do', '°C'), ('do_am', '%')):
        if fields[key] and not fields[key].endswith(unit):
            fields[key] = f'{fields[key]} {unit}'
    fields.update(
        ngay_thang=f'{place}, {date_text}' if place else date_text[0].upper() + date_text[1:],
        so_hieu=str(session.get('serial') or ''),
        mo_phong=SIMULATION_MARK if session.get('simulation', True) else '',
        thoi_gian=_time_span(start, end),
        gia_thu=system.get('name', ''),
        che_do=session.get('mode', ''),
    )
    return dict(fields=fields, rows=report_rows(session), simulation=bool(fields['mo_phong']),
                verdict=session.get('verdict', ''), start=start, end=end, stem=file_stem(session),
                title=f"Biên bản kiểm tra {fields['ten_trang_bi']} số hiệu {fields['so_hieu']}".strip())
