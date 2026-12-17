"""Công cụ cấu hình mô-đun đo dòng/áp RS485 (JXK-21 và loại tương tự), độc lập với phần mềm giá thử.

Chạy:  conda run -n qt_env python tools/meter_config.py

Chức năng
- Mở cổng COM của bộ chuyển đổi USB–RS485 (baud, parity, stop bits, timeout).
- Đọc giá trị đo: chọn loại mô-đun (dòng/áp, xoay chiều/một chiều), số kênh, dải đo danh định ghi trên nhãn → hệ số
  tự chọn theo tài liệu; hiện giá trị thực (chữ lớn), số thô, byte gửi/nhận; đọc một lần hoặc liên tục. Đọc mã toàn
  thang (thanh ghi 23–24…) để đối chiếu dải đo.
- Theo dõi nhiều mô-đun trên bus cùng lúc (danh sách địa chỉ, lưu lại cho lần sau).
- Đọc/ghi cấu hình: địa chỉ (thanh ghi 4), baud (thanh ghi 5), parity (thanh ghi 22), dải đo và hiệu chuẩn (số thực
  32 bit, thanh ghi 23–48), thanh ghi bất kỳ (FC03/FC06).
- Quét địa chỉ (và tùy chọn quét mọi baud) để tìm mô-đun chưa rõ địa chỉ.

Căn cứ: module/"485 protocol for current and voltage temperature.pdf" (bản A) và
module/"电流 电压 隔离器485通讯协议最终版.pdf" (bản B). Hai bản ghi mã baud khác nhau:
  bản A: mã = baud / 100 (9600 → 0x60);  bản B: mã 0–7 (9600 → 3).
Công cụ tự nhận dạng khi đọc; khi ghi, chọn kiểu mã (mặc định: theo lần đọc gần nhất).
Đổi địa chỉ/baud: tài liệu yêu cầu tắt-bật nguồn mô-đun để có hiệu lực (bản B: địa chỉ có hiệu lực ngay).

Quy đổi giá trị (bản A mục 2.1.1, bản B chú thích sau mục 2.3): thanh ghi 14 + k = kênh k + 1, int16 có dấu.
Dải đo danh định ≤ 300 → giữ 2 số lẻ (giá trị = số thô × 0.01); > 300 → 1 số lẻ (× 0.1). Không phụ thuộc loại mô-đun:
mô-đun xoay chiều trả giá trị hiệu dụng (không âm), một chiều trả số có dấu. Thanh ghi 23–24 (kênh 1; 27–28, 31–32)
là số thực 32 bit, word thấp trước = mã toàn thang ("dải × 100 hoặc × 10"). Đo thực tế 2026-12-15 (mô-đun 1 kênh):
ID 21 (áp AC) 20000, ID 31 (dòng AC) 1000; thanh ghi 15–16 của mô-đun 1 kênh chứa số nội bộ, không phải số đo.
Không import gì từ phần mềm giá thử; chỉ cần PySide6.
"""
import struct
import sys
import time
from collections import deque

from PySide6.QtCore import QLocale, QObject, QSettings, QTimer, Qt, Signal
from PySide6.QtGui import QFont, QTextCursor
from PySide6.QtSerialPort import QSerialPort, QSerialPortInfo
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

def apply_number_format():
    """Dấu chấm thập phân cho ô nhập số, không theo vùng ngôn ngữ Windows (như src/common/styles.py)."""
    locale = QLocale(QLocale.English, QLocale.UnitedStates)
    locale.setNumberOptions(QLocale.OmitGroupSeparator | QLocale.RejectGroupSeparator)
    QLocale.setDefault(locale)


BAUDRATES = (1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200)
BAUD_CODE_INDEX = {code: baud for code, baud in enumerate(BAUDRATES)}  # Bản B: 0–7.
BAUD_CODE_DIV100 = {baud // 100: baud for baud in BAUDRATES}           # Bản A: baud/100 (0x0C … 0x480).
CODE_STYLES = (('auto', 'Theo lần đọc gần nhất'), ('index', 'Mã 0–7 (tài liệu bản B)'),
               ('div100', 'Mã = baud/100 (tài liệu bản A)'))
PARITIES = (('N', 'Không (N)', 0), ('O', 'Lẻ (O)', 1), ('E', 'Chẵn (E)', 2))  # Thanh ghi 22, bản B.
REG_VALUE, REG_ADDRESS, REG_BAUD, REG_PARITY = 14, 4, 5, 22
REG_RANGE = (23, 27, 31)  # Giới hạn trên dải đo kênh 1–3 (số thực, 2 thanh ghi, word thấp trước).
# (khóa, tên, đơn vị, có dấu): xoay chiều trả giá trị hiệu dụng, một chiều có thể âm.
MODULE_KINDS = (('ac_i', 'Dòng xoay chiều', 'A', False), ('dc_i', 'Dòng một chiều', 'A', True),
                ('ac_u', 'Áp xoay chiều', 'V', False), ('dc_u', 'Áp một chiều', 'V', True))
KIND = {key: (name, unit, signed) for key, name, unit, signed in MODULE_KINDS}
FLOAT_PARAMS = (  # (nhãn, thanh ghi đầu; 2 thanh ghi, số thực 32 bit) — bản B mục 7.
    ('Kênh 1 · giới hạn trên dải đo', 23), ('Kênh 1 · giới hạn dưới dải đo', 25),
    ('Kênh 2 · giới hạn trên dải đo', 27), ('Kênh 2 · giới hạn dưới dải đo', 29),
    ('Kênh 3 · giới hạn trên dải đo', 31), ('Kênh 3 · giới hạn dưới dải đo', 33),
    ('Kênh 1 · hiệu chuẩn điểm 0', 37), ('Kênh 1 · hiệu chuẩn toàn thang', 39),
    ('Kênh 2 · hiệu chuẩn điểm 0', 41), ('Kênh 2 · hiệu chuẩn toàn thang', 43),
    ('Kênh 3 · hiệu chuẩn điểm 0', 45), ('Kênh 3 · hiệu chuẩn toàn thang', 47),
)
EXCEPTIONS = {1: 'mã lệnh không hỗ trợ', 2: 'địa chỉ thanh ghi không hợp lệ', 3: 'giá trị không hợp lệ',
              4: 'lỗi thiết bị'}


# ---------------------------------------------------------------- Modbus RTU (thuần, không I/O)

def crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def adu(slave, pdu):
    """Khung RTU = địa chỉ + PDU + CRC (byte thấp trước)."""
    body = bytes([slave]) + pdu
    return body + struct.pack('<H', crc16(body))


def pdu_read(register, count, function=3):
    return struct.pack('>BHH', function, register, count)


def pdu_write_one(register, value):
    return struct.pack('>BHH', 6, register, value & 0xFFFF)


def pdu_write_many(register, values):
    return struct.pack('>BHHB', 16, register, len(values), 2 * len(values)) + b''.join(
        struct.pack('>H', v & 0xFFFF) for v in values)


def hexs(data):
    return ' '.join(f'{b:02X}' for b in data)


def frame_length(buffer):
    """Độ dài khung phản hồi đầy đủ, hoặc None nếu chưa đủ byte để biết."""
    if len(buffer) < 2:
        return None
    function = buffer[1]
    if function & 0x80:
        return 5
    if function in (3, 4):
        return 5 + buffer[2] if len(buffer) >= 3 else None
    return 8  # FC06/FC16: phản hồi 8 byte.


def parse_reply(request, raw):
    """Kiểm tra khung phản hồi cho ``request`` (khung đã gửi). Trả (kết quả, lỗi)."""
    if len(raw) < 5 or crc16(raw[:-2]) != struct.unpack('<H', raw[-2:])[0]:
        return None, 'Sai CRC hoặc khung quá ngắn'
    if raw[0] != request[0]:
        return None, f'Phản hồi từ địa chỉ {raw[0]}, không phải {request[0]}'
    function = request[1]
    if raw[1] == function | 0x80:
        code = raw[2]
        return None, f'Mô-đun báo lỗi Modbus {code:02X}h: {EXCEPTIONS.get(code, "không rõ")}'
    if raw[1] != function:
        return None, f'Mã lệnh phản hồi {raw[1]:02X}h khác yêu cầu {function:02X}h'
    if function in (3, 4):
        count = struct.unpack('>H', request[4:6])[0]
        if raw[2] != 2 * count:
            return None, f'Số byte dữ liệu {raw[2]} khác yêu cầu {2 * count}'
        return {'values': list(struct.unpack(f'>{count}H', raw[3:3 + 2 * count]))}, ''
    if function == 6 and raw != request:
        return None, 'Phản hồi ghi không giống lệnh đã gửi (mô-đun chưa nhận đúng)'
    if function == 16 and raw[:6] != request[:6]:
        return None, 'Phản hồi FC16 không khớp địa chỉ/số thanh ghi'
    return {'values': []}, ''


def int16(word):
    return word - 0x10000 if word & 0x8000 else word


def doc_scale(rated_range):
    """Hệ số theo tài liệu: dải danh định ≤ 300 → 0.01 (2 số lẻ); > 300 → 0.1 (1 số lẻ)."""
    return 0.01 if rated_range <= 300 else 0.1


def range_check(full_count, rated_range):
    """So mã toàn thang (thanh ghi 23–24) với dải trên nhãn: (khớp?, dải suy ra theo hệ số tài liệu)."""
    implied = full_count * doc_scale(rated_range)
    return abs(implied - rated_range) <= max(1e-6, 0.01 * rated_range), implied


def format_value(value, unit, scale):
    """Số lẻ theo hệ số (× 0.01 → 2 số lẻ, × 0.1 → 1), dấu chấm thập phân."""
    decimals = 4
    for places in range(0, 5):
        if abs(abs(scale) - 10 ** -places) < 1e-12:
            decimals = places
            break
    return f'{value:.{decimals}f} {unit}'


def baud_from_code(code):
    """(baud, kiểu mã) từ giá trị thanh ghi 5; (None, None) nếu không nhận ra."""
    if code in BAUD_CODE_INDEX:
        return BAUD_CODE_INDEX[code], 'index'
    if code in BAUD_CODE_DIV100:
        return BAUD_CODE_DIV100[code], 'div100'
    return None, None


def baud_code(baud, style):
    return BAUDRATES.index(baud) if style == 'index' else baud // 100


def float_to_words(value, low_first=True):
    high, low = struct.unpack('>HH', struct.pack('>f', value))
    return [low, high] if low_first else [high, low]


def words_to_float(words, low_first=True):
    low, high = (words[0], words[1]) if low_first else (words[1], words[0])
    return struct.unpack('>f', struct.pack('>HH', high, low))[0]


# ---------------------------------------------------------------- Cổng RTU bất đồng bộ

class RtuMaster(QObject):
    """Một giao dịch tại một thời điểm, không gửi lại; không chặn giao diện."""
    sent = Signal(bytes)
    received = Signal(bytes)
    state_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.port = QSerialPort(self)
        self.port.readyRead.connect(self._read)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._timeout)
        self.queue = deque()
        self.current = None
        self.buffer = bytearray()
        self.timeout_ms = 500

    @property
    def is_open(self):
        return self.port.isOpen()

    def open(self, name, baud, parity='N', stop_bits=1, timeout_ms=500):
        self.close()
        self.port.setPortName(name)
        self.port.setBaudRate(baud)
        self.port.setDataBits(QSerialPort.Data8)
        self.port.setParity({'N': QSerialPort.NoParity, 'E': QSerialPort.EvenParity,
                             'O': QSerialPort.OddParity}[parity])
        self.port.setStopBits(QSerialPort.TwoStop if stop_bits == 2 else QSerialPort.OneStop)
        self.port.setFlowControl(QSerialPort.NoFlowControl)
        self.timeout_ms = timeout_ms
        if not self.port.open(QSerialPort.ReadWrite):
            error = self.port.errorString()
            self.state_changed.emit(f'Lỗi mở {name}: {error}')
            return False
        self.state_changed.emit(f'Đã mở {name} · {baud} 8{parity}{stop_bits}')
        return True

    def close(self):
        self.timer.stop()
        pending = ([self.current] if self.current else []) + list(self.queue)
        self.current, self.queue = None, deque()
        if self.port.isOpen():
            self.port.close()
            self.state_changed.emit('Đã đóng cổng')
        for request in pending:
            request['callback'](None, 'Cổng đã đóng; lệnh không gửi')

    def request(self, slave, pdu, callback, timeout_ms=None):
        if not self.port.isOpen():
            callback(None, 'Chưa mở cổng COM')
            return
        self.queue.append(dict(frame=adu(slave, pdu), callback=callback, timeout=timeout_ms or self.timeout_ms))
        self._next()

    @property
    def busy(self):
        return self.current is not None or bool(self.queue)

    def _next(self):
        if self.current is not None or not self.queue or not self.port.isOpen():
            return
        self.current = self.queue.popleft()
        self.buffer = bytearray()
        self.port.clear()
        self.port.write(self.current['frame'])
        self.sent.emit(self.current['frame'])
        self.timer.start(self.current['timeout'])

    def feed(self, data):
        """Byte nhận được (tách riêng để kiểm thử không cần cổng thật)."""
        if self.current is None:
            return  # Byte lạ ngoài giao dịch: bỏ.
        self.buffer += data
        need = frame_length(self.buffer)
        if need is not None and len(self.buffer) >= need:
            self._finish(bytes(self.buffer[:need]))

    def _read(self):
        self.feed(bytes(self.port.readAll().data()))

    def _finish(self, raw):
        self.timer.stop()
        request, self.current = self.current, None
        self.received.emit(raw)
        result, error = parse_reply(request['frame'], raw)
        request['callback'](result, error)
        QTimer.singleShot(10, self._next)  # Khoảng nghỉ giữa hai khung.

    def _timeout(self):
        request, self.current = self.current, None
        if request is None:
            return
        got = f' (nhận {len(self.buffer)} byte: {hexs(self.buffer)})' if self.buffer else ''
        if self.buffer:
            self.received.emit(bytes(self.buffer))
        request['callback'](None, f'Hết thời gian chờ {request["timeout"]} ms, không có phản hồi đầy đủ{got}')
        QTimer.singleShot(10, self._next)


# ---------------------------------------------------------------- Giao diện

def spin(low, high, value, width=90):
    box = QSpinBox()
    box.setRange(low, high)
    box.setValue(value)
    box.setMinimumWidth(width)
    return box


class MeterConfigWindow(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        # Danh sách theo dõi lưu lại cho lần sau (test truyền QSettings tạm).
        self.settings = settings if settings is not None else QSettings('PM_GUI', 'meter_config')
        self.setWindowTitle('Cấu hình mô-đun đo RS485')
        self.resize(1180, 860)
        self._last_rx = b''
        self.rtu = RtuMaster(self)
        self.rtu.sent.connect(lambda raw: self.log(f'TX  {hexs(raw)}', '#7fd1ff'))
        self.rtu.received.connect(lambda raw: self.log(f'RX  {hexs(raw)}', '#9be89b'))
        self.rtu.state_changed.connect(self._port_state)
        self.last_code_style = None
        self.scan = None
        self.poll = QTimer(self)
        self.poll.timeout.connect(self._poll_tick)

        central = QWidget()
        root = QVBoxLayout(central)
        root.addWidget(self._port_box())
        tabs = QTabWidget()
        tabs.addTab(self._read_tab(), 'Đọc giá trị')
        tabs.addTab(self._watch_tab(), 'Theo dõi nhiều mô-đun')
        tabs.addTab(self._config_tab(), 'Cấu hình mô-đun')
        tabs.addTab(self._scan_tab(), 'Quét địa chỉ')
        tabs.addTab(self._raw_tab(), 'Thanh ghi bất kỳ')
        root.addWidget(tabs, 3)
        log_box = QGroupBox('Nhật ký truyền nhận (TX = PC gửi, RX = mô-đun trả lời)')
        log_layout = QVBoxLayout(log_box)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(QFont('Consolas', 10))
        self.log_view.setMaximumBlockCount(3000)
        log_layout.addWidget(self.log_view)
        clear = QPushButton('Xóa nhật ký')
        clear.clicked.connect(self.log_view.clear)
        log_layout.addWidget(clear, 0, Qt.AlignRight)
        root.addWidget(log_box, 2)
        self.setCentralWidget(central)
        self.refresh_ports()
        self._update_enabled()

    # ---- Khối cổng
    def _port_box(self):
        box = QGroupBox('Cổng RS485 và mô-đun')
        grid = QGridLayout(box)
        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(220)
        refresh = QPushButton('Làm mới')
        refresh.clicked.connect(self.refresh_ports)
        self.baud_combo = QComboBox()
        for baud in BAUDRATES:
            self.baud_combo.addItem(str(baud), baud)
        self.baud_combo.setCurrentIndex(BAUDRATES.index(9600))
        self.parity_combo = QComboBox()
        for key, label, _ in PARITIES:
            self.parity_combo.addItem(label, key)
        self.stop_combo = QComboBox()
        self.stop_combo.addItem('1', 1)
        self.stop_combo.addItem('2', 2)
        self.timeout_spin = spin(50, 5000, 500)
        self.timeout_spin.setSuffix(' ms')
        self.open_button = QPushButton('Mở cổng')
        self.open_button.clicked.connect(self._toggle_port)
        self.port_state = QLabel('Chưa mở cổng')
        self.address_spin = spin(1, 247, 1)
        self.address_spin.setToolTip('Địa chỉ Modbus của mô-đun đang làm việc (mặc định xuất xưởng 1).')
        row = [(QLabel('COM'), self.port_combo), (refresh, None), (QLabel('Baud'), self.baud_combo),
               (QLabel('Parity'), self.parity_combo), (QLabel('Stop'), self.stop_combo),
               (QLabel('Timeout'), self.timeout_spin), (self.open_button, None)]
        column = 0
        for label, widget in row:
            grid.addWidget(label, 0, column)
            column += 1
            if widget is not None:
                grid.addWidget(widget, 0, column)
                column += 1
        grid.addWidget(QLabel('Địa chỉ mô-đun'), 1, 0)
        grid.addWidget(self.address_spin, 1, 1)
        grid.addWidget(QLabel('8 data bit (cố định)'), 1, 4, 1, 2)
        grid.addWidget(self.port_state, 1, 6, 1, 7)
        grid.setColumnStretch(13, 1)
        return box

    def refresh_ports(self):
        current = self.port_combo.currentData()
        self.port_combo.clear()
        for info in QSerialPortInfo.availablePorts():
            self.port_combo.addItem(f'{info.portName()} · {info.description()}', info.portName())
        if self.port_combo.count() == 0:
            self.port_combo.addItem('Không có cổng COM', None)
        index = self.port_combo.findData(current)
        self.port_combo.setCurrentIndex(max(0, index))

    def _toggle_port(self):
        if self.rtu.is_open:
            self._stop_poll()
            self._stop_scan()
            self.watch_poll.setChecked(False)
            self.rtu.close()
        else:
            name = self.port_combo.currentData()
            if not name:
                QMessageBox.warning(self, 'Chưa chọn cổng', 'Hãy chọn cổng COM của bộ chuyển đổi USB–RS485.')
                return
            self.rtu.open(name, self.baud_combo.currentData(), self.parity_combo.currentData(),
                          self.stop_combo.currentData(), self.timeout_spin.value())
        self._update_enabled()

    def _port_state(self, text):
        self.port_state.setText(text)
        self.log(text, '#e0c070')

    def _update_enabled(self):
        is_open = self.rtu.is_open
        self.open_button.setText('Đóng cổng' if is_open else 'Mở cổng')
        for widget in (self.port_combo, self.baud_combo, self.parity_combo, self.stop_combo, self.timeout_spin):
            widget.setEnabled(not is_open)
        for widget in self.port_actions:
            widget.setEnabled(is_open)

    # ---- Tab đọc giá trị
    def _read_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        module = QGroupBox('Mô-đun (theo nhãn trên vỏ)')
        grid = QGridLayout(module)
        self.kind_combo = QComboBox()
        for key, name, unit, _ in MODULE_KINDS:
            self.kind_combo.addItem(f'{name} ({unit})', key)
        self.value_count = spin(1, 3, 1, 60)
        self.value_count.setToolTip('Số kênh của mô-đun: kênh k đọc ở thanh ghi 14 + k − 1 (1 kênh: chỉ thanh ghi 14).')
        self.range_spin = QDoubleSpinBox()
        self.range_spin.setDecimals(2)
        self.range_spin.setRange(0.01, 100000)
        self.range_spin.setValue(10)
        self.range_spin.setToolTip('Dải đo danh định ghi trên nhãn mô-đun, ví dụ 0–10 A → 10; 0–50 V → 50.')
        self.scale_label = QLabel()
        grid.addWidget(QLabel('Loại'), 0, 0)
        grid.addWidget(self.kind_combo, 0, 1)
        grid.addWidget(QLabel('Số kênh'), 0, 2)
        grid.addWidget(self.value_count, 0, 3)
        grid.addWidget(QLabel('Dải đo danh định'), 0, 4)
        grid.addWidget(self.range_spin, 0, 5)
        grid.addWidget(self.scale_label, 0, 6)
        self.manual_scale = QCheckBox('Tự nhập hệ số / bù')
        self.value_scale = QDoubleSpinBox()
        self.value_scale.setDecimals(5)
        self.value_scale.setRange(-1000, 1000)
        self.value_scale.setValue(0.01)
        self.value_offset = QDoubleSpinBox()
        self.value_offset.setDecimals(4)
        self.value_offset.setRange(-100000, 100000)
        self.value_signed = QCheckBox('Số có dấu (int16)')
        self.value_signed.setChecked(True)
        self.value_register = spin(0, 65535, REG_VALUE, 70)
        self.value_register.setToolTip('Thanh ghi kênh 1 (tài liệu: 14 = 0x000E). Chỉ đổi khi mô-đun khác tài liệu.')
        grid.addWidget(self.manual_scale, 1, 0, 1, 2)
        for column, (label, widget) in enumerate((('Hệ số', self.value_scale), ('Bù', self.value_offset),
                                                  ('Thanh ghi kênh 1', self.value_register))):
            grid.addWidget(QLabel(label), 1, 2 + 2 * column)
            grid.addWidget(widget, 1, 3 + 2 * column)
        grid.addWidget(self.value_signed, 1, 8)
        self.read_range_button = QPushButton('Đọc dải từ mô-đun')
        self.read_range_button.setToolTip('FC03 thanh ghi 23–24 (kênh 1…): mã toàn thang lưu trong mô-đun, để đối chiếu '
                                          'dải đo trên nhãn.')
        self.read_range_button.clicked.connect(self.read_range)
        self.range_result = QLabel('—')
        self.range_result.setWordWrap(True)
        grid.addWidget(self.read_range_button, 2, 0, 1, 2)
        grid.addWidget(self.range_result, 2, 2, 1, 7)
        grid.setColumnStretch(9, 1)
        layout.addWidget(module)
        for widget in (self.kind_combo, self.range_spin, self.manual_scale, self.value_count):
            signal = getattr(widget, 'currentIndexChanged', None) or getattr(widget, 'toggled', None) \
                or widget.valueChanged
            signal.connect(self._update_scale)

        buttons = QHBoxLayout()
        self.read_button = QPushButton('Đọc một lần')
        self.read_button.clicked.connect(self.read_value)
        self.poll_check = QCheckBox('Đọc liên tục mỗi')
        self.poll_check.toggled.connect(self._toggle_poll)
        self.poll_interval = spin(100, 10000, 500)
        self.poll_interval.setSuffix(' ms')
        buttons.addWidget(self.read_button)
        buttons.addWidget(self.poll_check)
        buttons.addWidget(self.poll_interval)
        buttons.addStretch()
        layout.addLayout(buttons)
        big = QHBoxLayout()
        self.big_values = []
        for channel in range(3):
            box = QGroupBox(f'Kênh {channel + 1}')
            inner = QVBoxLayout(box)
            value = QLabel('—')
            value.setAlignment(Qt.AlignCenter)
            value.setStyleSheet('font-size: 34px; font-weight: 700; color: #1b6fa8;')
            raw = QLabel('')
            raw.setAlignment(Qt.AlignCenter)
            raw.setStyleSheet('color: #666;')
            inner.addWidget(value)
            inner.addWidget(raw)
            big.addWidget(box)
            self.big_values.append((box, value, raw))
        layout.addLayout(big)
        frames = QFormLayout()
        self.value_tx = QLineEdit()
        self.value_rx = QLineEdit()
        for edit in (self.value_tx, self.value_rx):
            edit.setReadOnly(True)
            edit.setFont(QFont('Consolas', 11))
        frames.addRow('Byte gửi (TX)', self.value_tx)
        frames.addRow('Byte nhận (RX)', self.value_rx)
        layout.addLayout(frames)
        self.value_table = QTableWidget(0, 5)
        self.value_table.setHorizontalHeaderLabels(['Kênh / thanh ghi', 'Word (hex)', 'Số thô', 'Giá trị thực',
                                                    'Thời điểm'])
        self.value_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.value_table.verticalHeader().setVisible(False)
        self.value_table.setMaximumHeight(130)
        layout.addWidget(self.value_table)
        self.value_formula = QLabel()
        self.value_formula.setWordWrap(True)
        layout.addWidget(self.value_formula)
        self.port_actions = [self.read_button, self.poll_check, self.read_range_button]
        self._update_scale()
        return page

    def _module(self):
        """(tên loại, đơn vị, hệ số, bù, có dấu) đang chọn."""
        name, unit, signed = KIND[self.kind_combo.currentData()]
        if self.manual_scale.isChecked():
            return name, unit, self.value_scale.value(), self.value_offset.value(), self.value_signed.isChecked()
        return name, unit, doc_scale(self.range_spin.value()), 0.0, True

    def _update_scale(self, *args):
        manual = self.manual_scale.isChecked()
        for widget in (self.value_scale, self.value_offset, self.value_signed):
            widget.setEnabled(manual)
        name, unit, scale, offset, signed = self._module()
        self.range_spin.setSuffix(f' {unit}')
        if not manual:
            self.value_scale.setValue(scale)
            self.value_offset.setValue(0)
            self.value_signed.setChecked(True)
        rated = self.range_spin.value()
        self.scale_label.setText(f'→ hệ số × {scale:g}' + ('' if manual else
                                 f' (dải {"≤" if rated <= 300 else ">"} 300, theo tài liệu)'))
        count = self.value_count.value()
        for channel, (box, value, raw) in enumerate(self.big_values):
            box.setVisible(channel < count)
        kind_note = ('xoay chiều: giá trị hiệu dụng, không âm' if not KIND[self.kind_combo.currentData()][2]
                     else 'một chiều: có thể âm (int16 có dấu)')
        self.value_formula.setText(
            f'Giá trị thực = số thô (int16) × {scale:g} + {offset:g} {unit} · {name.lower()}, {kind_note}. '
            f'Kênh k ở thanh ghi {self.value_register.value()} + k − 1; mô-đun 1 kênh chỉ đọc thanh ghi '
            f'{self.value_register.value()} (thanh ghi kế tiếp chứa số nội bộ, không phải số đo).')

    def read_value(self):
        slave, register, count = self.address_spin.value(), self.value_register.value(), self.value_count.value()
        frame = adu(slave, pdu_read(register, count))
        self.value_tx.setText(hexs(frame))
        self.value_rx.clear()
        name, unit, scale, offset, signed = self._module()

        def done(result, error):
            self.value_rx.setText(hexs(self._last_rx) if self._last_rx else '')
            if error:
                self.log(f'Đọc giá trị địa chỉ {slave}: {error}', '#ff8080')
                for _, value, raw in self.big_values:
                    value.setText('Lỗi')
                    raw.setText(error[:60])
                return
            self.value_table.setRowCount(len(result['values']))
            stamp = time.strftime('%H:%M:%S')
            texts = []
            for row, word in enumerate(result['values']):
                number = int16(word) if signed else word
                value = number * scale + offset
                shown = format_value(value, unit, scale)
                cells = [f'Kênh {row + 1} · thanh ghi {register + row}', f'0x{word:04X}', str(number),
                         f'{value:.4f}', stamp]
                for column, text in enumerate(cells):
                    self.value_table.setItem(row, column, QTableWidgetItem(text))
                _, big, raw = self.big_values[row]
                big.setText(shown)
                raw.setText(f'số thô {number} (0x{word:04X}) · {stamp}')
                texts.append(f'{number} → {shown}')
            self.log(f'Địa chỉ {slave}, thanh ghi {register}: ' + '; '.join(texts))
        self._last_rx = b''
        self.rtu.request(slave, pdu_read(register, count), done)

    def read_range(self):
        slave, count = self.address_spin.value(), self.value_count.value()
        rated = self.range_spin.value()
        unit = KIND[self.kind_combo.currentData()][1]
        found = []

        def ask(channel):
            if channel >= count:
                self.range_result.setText(' · '.join(found))
                return

            def done(result, error):
                if error:
                    found.append(f'Kênh {channel + 1}: lỗi ({error})')
                else:
                    full = words_to_float(result['values'], True)
                    ok, implied = range_check(full, rated)
                    verdict = ('khớp dải trên nhãn' if ok else
                               f'KHÔNG khớp dải {rated:g} {unit}: kiểm lại nhãn hoặc dùng "Tự nhập hệ số"')
                    found.append(f'Kênh {channel + 1}: mã toàn thang {full:g} → dải {implied:g} {unit} '
                                 f'(× {doc_scale(rated):g}), {verdict}')
                    self.log(f'Mô-đun {slave} kênh {channel + 1}: mã toàn thang {full:g}')
                ask(channel + 1)
            self.rtu.request(slave, pdu_read(REG_RANGE[channel], 2), done)
        ask(0)

    def _toggle_poll(self, on):
        if on:
            self.poll.start(self.poll_interval.value())
        else:
            self.poll.stop()

    def _poll_tick(self):
        if not self.rtu.is_open:
            self._stop_poll()
        elif not self.rtu.busy:
            self.read_value()

    def _stop_poll(self):
        self.poll.stop()
        self.poll_check.setChecked(False)

    # ---- Tab theo dõi nhiều mô-đun
    def _watch_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        note = QLabel('Danh sách mô-đun trên bus (cùng baud). Thêm mô-đun đang chọn ở tab "Đọc giá trị" (địa chỉ, loại, '
                      'số kênh, dải đo), rồi đọc lần lượt từng địa chỉ. Danh sách được lưu cho lần mở sau.')
        note.setWordWrap(True)
        layout.addWidget(note)
        row = QHBoxLayout()
        self.watch_add = QPushButton('Thêm mô-đun đang chọn')
        self.watch_add.clicked.connect(self.watch_add_current)
        self.watch_remove = QPushButton('Xóa dòng chọn')
        self.watch_remove.clicked.connect(self.watch_remove_selected)
        self.watch_read = QPushButton('Đọc một lượt')
        self.watch_read.clicked.connect(self.watch_round)
        self.watch_poll = QCheckBox('Đọc liên tục')
        self.watch_poll.toggled.connect(self._toggle_watch)
        for widget in (self.watch_add, self.watch_remove, self.watch_read, self.watch_poll):
            row.addWidget(widget)
        row.addStretch()
        layout.addLayout(row)
        self.watch_table = QTableWidget(0, 7)
        self.watch_table.setHorizontalHeaderLabels(['Địa chỉ', 'Loại', 'Kênh', 'Dải đo', 'Giá trị thực', 'Số thô',
                                                    'Trạng thái'])
        self.watch_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.watch_table.verticalHeader().setVisible(False)
        self.watch_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.watch_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.watch_table.setStyleSheet('QTableWidget { font-size: 15px; }')
        layout.addWidget(self.watch_table)
        self.watch_timer = QTimer(self)
        self.watch_timer.setInterval(300)
        self.watch_timer.timeout.connect(self._watch_tick)
        self.watch_rows = []
        for item in self._load_watch():
            self._watch_insert(item)
        self.watch_actions = [self.watch_read, self.watch_poll]
        return page

    def _load_watch(self):
        rows = []
        stored = self.settings.value('watch', []) or []
        if isinstance(stored, str):  # QSettings INI trả chuỗi khi danh sách chỉ có một phần tử.
            stored = [stored]
        for text in stored:
            try:
                address, kind, count, rated = text.split(',')
                if kind in KIND:
                    rows.append(dict(address=int(address), kind=kind, count=int(count), rated=float(rated)))
            except ValueError:
                continue
        return rows

    def _save_watch(self):
        self.settings.setValue('watch', [f"{r['address']},{r['kind']},{r['count']},{r['rated']:g}"
                                         for r in self.watch_rows])

    def _watch_insert(self, item):
        self.watch_rows = [r for r in self.watch_rows if r['address'] != item['address']] + [item]
        self.watch_rows.sort(key=lambda r: r['address'])
        self.watch_table.setRowCount(len(self.watch_rows))
        for index, r in enumerate(self.watch_rows):
            name, unit, _ = KIND[r['kind']]
            for column, text in enumerate((str(r['address']), name, str(r['count']), f"{r['rated']:g} {unit}")):
                self.watch_table.setItem(index, column, QTableWidgetItem(text))
            for column in (4, 5, 6):
                if self.watch_table.item(index, column) is None:
                    self.watch_table.setItem(index, column, QTableWidgetItem(''))

    def watch_add_current(self):
        self._watch_insert(dict(address=self.address_spin.value(), kind=self.kind_combo.currentData(),
                                count=self.value_count.value(), rated=self.range_spin.value()))
        self._save_watch()

    def watch_remove_selected(self):
        rows = sorted({index.row() for index in self.watch_table.selectedIndexes()}, reverse=True)
        for row in rows:
            del self.watch_rows[row]
            self.watch_table.removeRow(row)
        self._save_watch()

    def watch_round(self):
        if self.rtu.busy or not self.watch_rows:
            return
        for index, r in enumerate(list(self.watch_rows)):
            self._watch_read(index, r)

    def _watch_read(self, index, r):
        name, unit, signed = KIND[r['kind']]
        scale = doc_scale(r['rated'])

        def done(result, error):
            if index >= len(self.watch_rows) or self.watch_rows[index] is not r:
                return
            if error:
                cells = ('—', '', error)
            else:
                numbers = [int16(word) for word in result['values']]
                cells = (' · '.join(format_value(n * scale, unit, scale) for n in numbers),
                         ', '.join(str(n) for n in numbers), time.strftime('Đọc lúc %H:%M:%S'))
            for column, text in zip((4, 5, 6), cells):
                self.watch_table.item(index, column).setText(text)
        self.rtu.request(r['address'], pdu_read(REG_VALUE, r['count']), done)

    def _toggle_watch(self, on):
        if on:
            self._stop_poll()
            self.watch_timer.start()
        else:
            self.watch_timer.stop()

    def _watch_tick(self):
        if not self.rtu.is_open:
            self.watch_poll.setChecked(False)
        elif not self.rtu.busy:
            self.watch_round()

    # ---- Tab cấu hình
    def _config_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        note = QLabel('Ghi vào mô-đun có địa chỉ ở ô "Địa chỉ mô-đun" phía trên. Nên chỉ nối MỘT mô-đun trên bus '
                      'khi đổi địa chỉ/baud. Theo tài liệu, đổi địa chỉ/baud cần tắt-bật nguồn mô-đun để có hiệu lực.')
        note.setWordWrap(True)
        layout.addWidget(note)

        current = QGroupBox('Cấu hình hiện tại (FC03 thanh ghi 4–5)')
        current_layout = QHBoxLayout(current)
        self.read_config_button = QPushButton('Đọc cấu hình')
        self.read_config_button.clicked.connect(self.read_config)
        self.config_label = QLabel('—')
        self.config_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        current_layout.addWidget(self.read_config_button)
        current_layout.addWidget(self.config_label, 1)
        layout.addWidget(current)

        writes = QGroupBox('Ghi cấu hình (FC06)')
        grid = QGridLayout(writes)
        self.new_address = spin(1, 247, 2)
        self.write_address_button = QPushButton('Cấu hình địa chỉ')
        self.write_address_button.clicked.connect(self.write_address)
        grid.addWidget(QLabel('Địa chỉ mới (1–247)'), 0, 0)
        grid.addWidget(self.new_address, 0, 1)
        grid.addWidget(self.write_address_button, 0, 3)
        self.new_baud = QComboBox()
        for baud in BAUDRATES:
            self.new_baud.addItem(str(baud), baud)
        self.new_baud.setCurrentIndex(BAUDRATES.index(9600))
        self.code_style = QComboBox()
        for key, label in CODE_STYLES:
            self.code_style.addItem(label, key)
        self.write_baud_button = QPushButton('Cấu hình baud')
        self.write_baud_button.clicked.connect(self.write_baud)
        grid.addWidget(QLabel('Baud mới'), 1, 0)
        grid.addWidget(self.new_baud, 1, 1)
        grid.addWidget(self.code_style, 1, 2)
        grid.addWidget(self.write_baud_button, 1, 3)
        self.new_parity = QComboBox()
        for _, label, code in PARITIES:
            self.new_parity.addItem(label, code)
        self.read_parity_button = QPushButton('Đọc parity')
        self.read_parity_button.clicked.connect(self.read_parity)
        self.write_parity_button = QPushButton('Cấu hình parity')
        self.write_parity_button.clicked.connect(self.write_parity)
        grid.addWidget(QLabel('Parity (thanh ghi 22, bản B)'), 2, 0)
        grid.addWidget(self.new_parity, 2, 1)
        grid.addWidget(self.read_parity_button, 2, 2)
        grid.addWidget(self.write_parity_button, 2, 3)
        grid.setColumnStretch(4, 1)
        layout.addWidget(writes)

        floats = QGroupBox('Dải đo và hiệu chuẩn (số thực 32 bit, 2 thanh ghi, FC03/FC16, tài liệu bản B)')
        fgrid = QGridLayout(floats)
        self.float_param = QComboBox()
        for label, register in FLOAT_PARAMS:
            self.float_param.addItem(f'{label} (thanh ghi {register}–{register + 1})', register)
        self.float_order = QComboBox()
        self.float_order.addItem('Word thấp trước (theo tài liệu)', True)
        self.float_order.addItem('Word cao trước', False)
        self.float_value = QDoubleSpinBox()
        self.float_value.setDecimals(4)
        self.float_value.setRange(-1e6, 1e6)
        self.read_float_button = QPushButton('Đọc')
        self.read_float_button.clicked.connect(self.read_float)
        self.write_float_button = QPushButton('Cấu hình')
        self.write_float_button.clicked.connect(self.write_float)
        self.float_label = QLabel('—')
        fgrid.addWidget(self.float_param, 0, 0, 1, 2)
        fgrid.addWidget(self.float_order, 0, 2)
        fgrid.addWidget(QLabel('Giá trị'), 1, 0)
        fgrid.addWidget(self.float_value, 1, 1)
        fgrid.addWidget(self.read_float_button, 1, 2)
        fgrid.addWidget(self.write_float_button, 1, 3)
        fgrid.addWidget(self.float_label, 2, 0, 1, 4)
        fgrid.setColumnStretch(4, 1)
        layout.addWidget(floats)
        layout.addStretch()
        self.config_actions = [self.read_config_button, self.write_address_button, self.write_baud_button,
                               self.read_parity_button, self.write_parity_button, self.read_float_button,
                               self.write_float_button]
        return page

    @property
    def port_actions(self):
        return (self._port_actions + getattr(self, 'config_actions', []) + getattr(self, 'other_actions', [])
                + getattr(self, 'watch_actions', []))

    @port_actions.setter
    def port_actions(self, widgets):
        self._port_actions = widgets

    def read_config(self):
        slave = self.address_spin.value()

        def done(result, error):
            if error:
                self.config_label.setText(f'Lỗi: {error}')
                self.log(f'Đọc cấu hình địa chỉ {slave}: {error}', '#ff8080')
                return
            address, code = result['values']
            baud, style = baud_from_code(code)
            if style:
                self.last_code_style = style
            style_text = {'index': 'mã 0–7, bản B', 'div100': 'mã baud/100, bản A'}.get(style, 'không nhận ra')
            text = (f'Địa chỉ = {address} · thanh ghi baud = {code} (0x{code:02X}) → '
                    f'{baud if baud else "?"} bps ({style_text})')
            self.config_label.setText(text)
            self.log(f'Cấu hình mô-đun {slave}: {text}')
        self.rtu.request(slave, pdu_read(REG_ADDRESS, 2), done)

    def _confirm(self, title, text):
        return QMessageBox.question(self, title, text) == QMessageBox.Yes

    def write_address(self):
        slave, new = self.address_spin.value(), self.new_address.value()
        if new == slave:
            return
        if not self._confirm('Đổi địa chỉ', f'Ghi địa chỉ mô-đun {slave} → {new}?\n\nSau khi ghi, tắt-bật nguồn mô-đun '
                             'nếu mô-đun không trả lời ở địa chỉ mới.'):
            return

        def done(result, error):
            if error:
                self.log(f'Đổi địa chỉ {slave} → {new}: {error}', '#ff8080')
                QMessageBox.warning(self, 'Không đổi được địa chỉ', error)
                return
            self.log(f'Mô-đun {slave} đã nhận lệnh đổi địa chỉ thành {new}.', '#9be89b')
            self.address_spin.setValue(new)
            QMessageBox.information(self, 'Đã ghi địa chỉ', f'Mô-đun đã nhận địa chỉ {new}. Ô "Địa chỉ mô-đun" đã '
                                    f'chuyển sang {new}. Nếu đọc không được, tắt-bật nguồn mô-đun rồi đọc lại.')
        self.rtu.request(slave, pdu_write_one(REG_ADDRESS, new), done)

    def write_baud(self):
        slave, baud = self.address_spin.value(), self.new_baud.currentData()
        style = self.code_style.currentData()
        if style == 'auto':
            style = self.last_code_style
            if style is None:
                QMessageBox.warning(self, 'Chưa biết kiểu mã baud',
                                    'Hãy bấm "Đọc cấu hình" trước (công cụ nhận kiểu mã từ mô-đun), hoặc chọn kiểu mã.')
                return
        code = baud_code(baud, style)
        if not self._confirm('Đổi baud', f'Ghi baud mô-đun {slave} = {baud} bps (giá trị thanh ghi 5 = {code}, '
                             f'0x{code:02X})?\n\nSau khi ghi: tắt-bật nguồn mô-đun, rồi đổi Baud của cổng sang {baud}.'):
            return

        def done(result, error):
            if error:
                self.log(f'Đổi baud mô-đun {slave}: {error}', '#ff8080')
                QMessageBox.warning(self, 'Không đổi được baud', error)
                return
            self.log(f'Mô-đun {slave} đã nhận baud {baud} (mã {code}).', '#9be89b')
            QMessageBox.information(self, 'Đã ghi baud', f'Tắt-bật nguồn mô-đun, đóng cổng, chọn Baud = {baud} rồi '
                                    'mở lại cổng để làm việc tiếp.')
        self.rtu.request(slave, pdu_write_one(REG_BAUD, code), done)

    def read_parity(self):
        slave = self.address_spin.value()

        def done(result, error):
            if error:
                self.log(f'Đọc parity mô-đun {slave}: {error} (mô-đun bản A có thể không có thanh ghi 22)', '#ff8080')
                return
            code = result['values'][0]
            label = next((label for _, label, c in PARITIES if c == code), f'? ({code})')
            self.log(f'Parity mô-đun {slave}: {label}')
            index = self.new_parity.findData(code)
            if index >= 0:
                self.new_parity.setCurrentIndex(index)
        self.rtu.request(slave, pdu_read(REG_PARITY, 1), done)

    def write_parity(self):
        slave, code = self.address_spin.value(), self.new_parity.currentData()
        if not self._confirm('Đổi parity', f'Ghi parity mô-đun {slave} = {self.new_parity.currentText()}?\n\n'
                             'Sau khi ghi: tắt-bật nguồn mô-đun và đổi Parity của cổng cho khớp.'):
            return
        self.rtu.request(slave, pdu_write_one(REG_PARITY, code), lambda result, error: self.log(
            f'Đổi parity mô-đun {slave}: {error}' if error else f'Mô-đun {slave} đã nhận parity mã {code}.',
            '#ff8080' if error else '#9be89b'))

    def read_float(self):
        slave, register = self.address_spin.value(), self.float_param.currentData()
        low_first = self.float_order.currentData()

        def done(result, error):
            if error:
                self.float_label.setText(f'Lỗi: {error}')
                self.log(f'Đọc thanh ghi {register}–{register + 1}: {error}', '#ff8080')
                return
            words = result['values']
            value = words_to_float(words, low_first)
            self.float_value.setValue(value)
            text = f'Thanh ghi {register} = 0x{words[0]:04X}, {register + 1} = 0x{words[1]:04X} → {value:g}'
            self.float_label.setText(text)
            self.log(f'Mô-đun {slave}: {text}')
        self.rtu.request(slave, pdu_read(register, 2), done)

    def write_float(self):
        slave, register = self.address_spin.value(), self.float_param.currentData()
        value, low_first = self.float_value.value(), self.float_order.currentData()
        words = float_to_words(value, low_first)
        if not self._confirm('Ghi tham số', f'Ghi {self.float_param.currentText()} = {value:g} vào mô-đun {slave}?\n'
                             f'(thanh ghi {register} = 0x{words[0]:04X}, {register + 1} = 0x{words[1]:04X}, FC16)'):
            return
        self.rtu.request(slave, pdu_write_many(register, words), lambda result, error: self.log(
            f'Ghi thanh ghi {register}: {error}' if error else f'Mô-đun {slave} đã nhận {value:g} ở thanh ghi {register}.',
            '#ff8080' if error else '#9be89b'))

    # ---- Tab quét
    def _scan_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        self.scan_from = spin(1, 247, 1, 70)
        self.scan_to = spin(1, 247, 247, 70)
        self.scan_timeout = spin(50, 2000, 150, 80)
        self.scan_timeout.setSuffix(' ms')
        self.scan_all_bauds = QCheckBox('Quét mọi baud (lâu)')
        self.scan_button = QPushButton('Bắt đầu quét')
        self.scan_button.clicked.connect(self._toggle_scan)
        for label, widget in (('Từ địa chỉ', self.scan_from), ('đến', self.scan_to),
                              ('Chờ mỗi địa chỉ', self.scan_timeout)):
            row.addWidget(QLabel(label))
            row.addWidget(widget)
        row.addWidget(self.scan_all_bauds)
        row.addWidget(self.scan_button)
        row.addStretch()
        layout.addLayout(row)
        self.scan_progress = QLabel('Đọc thanh ghi 4–5 (địa chỉ, baud) ở từng địa chỉ; mô-đun nào trả lời sẽ hiện ở đây.')
        layout.addWidget(self.scan_progress)
        self.scan_table = QTableWidget(0, 4)
        self.scan_table.setHorizontalHeaderLabels(['Địa chỉ trả lời', 'Baud cổng', 'Thanh ghi 4–5', 'Baud mô-đun'])
        self.scan_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.scan_table.verticalHeader().setVisible(False)
        self.scan_table.cellDoubleClicked.connect(
            lambda r, c: self.address_spin.setValue(int(self.scan_table.item(r, 0).text())))
        layout.addWidget(self.scan_table)
        layout.addWidget(QLabel('Nháy đúp một dòng để chọn địa chỉ đó làm "Địa chỉ mô-đun".'))
        self.other_actions = [self.scan_button]
        return page

    def _toggle_scan(self):
        if self.scan is not None:
            self._stop_scan()
            return
        if self.rtu.busy:
            return
        self._stop_poll()
        bauds = list(BAUDRATES) if self.scan_all_bauds.isChecked() else [self.baud_combo.currentData()]
        self.scan = dict(bauds=bauds, baud_index=0, address=self.scan_from.value(), found=0)
        self.scan_table.setRowCount(0)
        self.scan_button.setText('Dừng quét')
        self._scan_open_baud()

    def _scan_open_baud(self):
        scan = self.scan
        baud = scan['bauds'][scan['baud_index']]
        if baud != self.rtu.port.baudRate():
            self.rtu.port.setBaudRate(baud)
            self.log(f'Quét ở baud {baud}', '#e0c070')
        scan['address'] = self.scan_from.value()
        self._scan_next()

    def _scan_next(self):
        scan = self.scan
        if scan is None:
            return
        if scan['address'] > self.scan_to.value():
            scan['baud_index'] += 1
            if scan['baud_index'] < len(scan['bauds']):
                self._scan_open_baud()
            else:
                self._stop_scan(f'Quét xong: {scan["found"]} mô-đun trả lời.')
            return
        address, baud = scan['address'], scan['bauds'][scan['baud_index']]
        self.scan_progress.setText(f'Đang thử địa chỉ {address} ở {baud} bps…')

        def done(result, error):
            if self.scan is not scan:
                return
            if not error:
                scan['found'] += 1
                reg_address, code = result['values']
                module_baud, _ = baud_from_code(code)
                row = self.scan_table.rowCount()
                self.scan_table.insertRow(row)
                for column, text in enumerate((str(address), str(baud), f'{reg_address}, {code} (0x{code:02X})',
                                               str(module_baud or '?'))):
                    self.scan_table.setItem(row, column, QTableWidgetItem(text))
                self.log(f'Tìm thấy mô-đun địa chỉ {address} ở {baud} bps', '#9be89b')
            scan['address'] += 1
            self._scan_next()
        self.rtu.request(address, pdu_read(REG_ADDRESS, 2), done, timeout_ms=self.scan_timeout.value())

    def _stop_scan(self, text='Đã dừng quét.'):
        if self.scan is None:
            return
        self.scan = None
        self.scan_button.setText('Bắt đầu quét')
        self.scan_progress.setText(text)
        if self.rtu.is_open and self.rtu.port.baudRate() != self.baud_combo.currentData():
            self.rtu.port.setBaudRate(self.baud_combo.currentData())  # Về baud đã chọn ở khối cổng.

    # ---- Tab thanh ghi bất kỳ
    def _raw_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        read_box = QGroupBox('Đọc (FC03)')
        read_row = QHBoxLayout(read_box)
        self.raw_read_register = spin(0, 65535, 0)
        self.raw_read_count = spin(1, 60, 16, 60)
        self.raw_read_button = QPushButton('Đọc')
        self.raw_read_button.clicked.connect(self.raw_read)
        for label, widget in (('Thanh ghi đầu', self.raw_read_register), ('Số thanh ghi', self.raw_read_count)):
            read_row.addWidget(QLabel(label))
            read_row.addWidget(widget)
        read_row.addWidget(self.raw_read_button)
        read_row.addStretch()
        layout.addWidget(read_box)
        self.raw_table = QTableWidget(0, 4)
        self.raw_table.setHorizontalHeaderLabels(['Thanh ghi', 'Hex', 'Không dấu', 'Có dấu'])
        self.raw_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.raw_table.verticalHeader().setVisible(False)
        layout.addWidget(self.raw_table)
        write_box = QGroupBox('Ghi một thanh ghi (FC06)')
        write_row = QHBoxLayout(write_box)
        self.raw_write_register = spin(0, 65535, 0)
        self.raw_write_value = QLineEdit('0')
        self.raw_write_value.setToolTip('Thập phân (ví dụ 21, -5) hoặc hex (ví dụ 0x60)')
        self.raw_write_button = QPushButton('Ghi')
        self.raw_write_button.clicked.connect(self.raw_write)
        for label, widget in (('Thanh ghi', self.raw_write_register), ('Giá trị', self.raw_write_value)):
            write_row.addWidget(QLabel(label))
            write_row.addWidget(widget)
        write_row.addWidget(self.raw_write_button)
        write_row.addStretch()
        layout.addWidget(write_box)
        self.other_actions += [self.raw_read_button, self.raw_write_button]
        return page

    def raw_read(self):
        slave, register, count = self.address_spin.value(), self.raw_read_register.value(), self.raw_read_count.value()

        def done(result, error):
            if error:
                self.log(f'Đọc {count} thanh ghi từ {register}: {error}', '#ff8080')
                return
            self.raw_table.setRowCount(len(result['values']))
            for row, word in enumerate(result['values']):
                for column, text in enumerate((str(register + row), f'0x{word:04X}', str(word), str(int16(word)))):
                    self.raw_table.setItem(row, column, QTableWidgetItem(text))
        self.rtu.request(slave, pdu_read(register, count), done)

    def raw_write(self):
        slave, register = self.address_spin.value(), self.raw_write_register.value()
        try:
            value = int(self.raw_write_value.text().strip(), 0)
            if not -32768 <= value <= 0xFFFF:
                raise ValueError
        except ValueError:
            QMessageBox.warning(self, 'Giá trị không hợp lệ', 'Nhập số -32768…65535 (thập phân hoặc 0x…).')
            return
        if not self._confirm('Ghi thanh ghi', f'Ghi thanh ghi {register} = {value} (0x{value & 0xFFFF:04X}) vào mô-đun '
                             f'{slave}?'):
            return
        self.rtu.request(slave, pdu_write_one(register, value), lambda result, error: self.log(
            f'Ghi thanh ghi {register}: {error}' if error else f'Mô-đun {slave} đã nhận thanh ghi {register} = {value}.',
            '#ff8080' if error else '#9be89b'))

    # ---- Nhật ký
    def log(self, text, color=None):
        if text.startswith('RX'):
            self._last_rx = bytes.fromhex(text[4:].replace(' ', ''))
        stamp = time.strftime('%H:%M:%S') + f'.{int(time.time() * 1000) % 1000:03d}'
        line = f'{stamp}  {text}'
        if color:
            self.log_view.appendHtml(f'<span style="color:{color}">{line.replace("<", "&lt;")}</span>')
        else:
            self.log_view.appendPlainText(line)
        self.log_view.moveCursor(QTextCursor.End)

    def closeEvent(self, event):
        self._stop_poll()
        self.watch_timer.stop()
        self._stop_scan()
        self.rtu.close()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    apply_number_format()
    app.setStyle('Fusion')
    window = MeterConfigWindow()
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
