"""Trang "Kiểm tra kênh": đặt đầu ra theo tên tín hiệu, đọc từng kênh đo,
gợi ý hệ số hiệu chuẩn kênh ADC và DAC. Mọi thao tác đi qua Backend.check_*
(cùng đường Device của bộ chạy bài); trang không chạm I/O và không tự sửa
hardware.py."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QPushButton, QScrollArea, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout,
    QWidget,
)

from src.common.calibration import fit_scale
from src.common.styles import set_state
from src.common.testing import READY_REAL
from src.protocol import decode_int16

DAC_CHOICE = 'dac'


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


def _muted(text=''):
    label = QLabel(text)
    label.setProperty('role', 'muted')
    label.setWordWrap(True)
    return label


def _number(value, decimals=3):
    if value is None:
        return '—'
    return f'{value:.{decimals}f}'.rstrip('0').rstrip('.')


def _button(text, slot=None):
    """Buttons never take keyboard focus: disabling a focused button during a
    transaction would move the focus and scroll the page."""
    button = QPushButton(text)
    button.setFocusPolicy(Qt.NoFocus)
    button.setCursor(Qt.PointingHandCursor)
    if slot is not None:
        button.clicked.connect(slot)
    return button


def _spin(low, high, decimals, suffix=' V'):
    spin = QDoubleSpinBox()
    spin.setRange(low, high)
    spin.setDecimals(decimals)
    spin.setSingleStep(0.1)
    spin.setSuffix(suffix)
    spin.setKeyboardTracking(False)
    return spin


def _table(headers):
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionMode(QAbstractItemView.NoSelection)
    table.setFocusPolicy(Qt.NoFocus)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    return table


def _fill(table, rows):
    if table.rowCount() != len(rows):
        table.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            item = table.item(r, c)
            if item is None:
                table.setItem(r, c, QTableWidgetItem(text))
            elif item.text() != text:
                item.setText(text)


def _set_prop(widget, name, value):
    if widget.property(name) != value:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class ChannelCheckPage(QWidget):
    def __init__(self, backend, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.setObjectName('channelCheck')
        self.io = backend.device.io_map
        self.cpu_map = backend.cpu_map
        self.hardware_file = f'{backend.profile.path}/hardware.py' if getattr(backend.profile, 'path', None) else 'hardware.py'
        self.outputs = backend.check_outputs()
        # CPU ADC channels first, then the RS485 meters.
        self.inputs = {row['id']: row for row in sorted(backend.check_inputs(), key=lambda r: r['kind'] != 'adc')}
        self.dac_pins = [spec for spec in self.outputs if spec['kind'] == 'pin' and spec.get('dac')
                         and spec['status'] != 'unsupported']
        self.output_rows = {}
        self.adc_points = {}  # {input: [(raw, software value, actual)]}
        self.dac_points = []  # [(set V, DAC count, measured V)]
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(12)
        outer.addWidget(self._header())
        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(self._outputs_panel())
        split.addWidget(self._inputs_panel())
        split.setSizes([760, 640])
        outer.addWidget(split, 1)
        backend.changed.connect(self.refresh)
        self.refresh()

    # ---- Layout ---------------------------------------------------------------

    def _header(self):
        box, layout = _panel('⚡  Kiểm tra kênh trước khi lắp khối')
        layout.addWidget(_muted(
            'Đặt từng đầu ra và giữ nguyên để đo tại giắc; cấp tín hiệu biết trước vào chân đo để kiểm hệ số. '
            'Bắt đầu, kết thúc hoặc rời trang đều đưa giá thử về trạng thái an toàn (mọi rơ-le nhả, nguồn ngắt).'))
        row = QHBoxLayout()
        self.start_button = _button('▶  Bắt đầu kiểm tra kênh', self._toggle)
        self.start_button.setProperty('variant', 'primary')
        self.safe_button = _button('⟲  Về an toàn', self.backend.check_safe)
        self.safe_button.setProperty('variant', 'danger')
        self.safe_button.setToolTip('Nhả mọi rơ-le, DAC về 0, MUX về kênh nghỉ, ngắt nguồn.')
        row.addWidget(self.start_button)
        row.addWidget(self.safe_button)
        self.status = QLabel()
        self.status.setObjectName('checkStatus')
        self.status.setWordWrap(True)
        self.status.setFixedHeight(44)  # Fixed: a longer message never pushes the page down.
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row.addWidget(self.status, 1)
        layout.addLayout(row)
        return box

    def _outputs_panel(self):
        box, layout = _panel('Đầu ra — xuất tín hiệu (giữ nguyên tới khi đổi)')
        scroll = QScrollArea()
        scroll.setObjectName('checkOutputs')
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        content = QWidget()
        content.setObjectName('checkOutputsContent')
        grid = QGridLayout(content)
        grid.setContentsMargins(0, 0, 6, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        row = 0
        group = None
        for spec in self.outputs:
            if spec['group'] != group:
                group = spec['group']
                title = QLabel(group or 'Khác')
                title.setProperty('panelTitle', True)
                grid.addWidget(title, row, 0, 1, 3)
                row += 1
            name = QLabel(spec['label'])
            name.setToolTip(spec['id'])
            name.setWordWrap(True)
            grid.addWidget(name, row, 0)
            state = QLabel('—')
            state.setObjectName('checkState')
            state.setMinimumWidth(110)
            grid.addWidget(state, row, 1)
            controls = QHBoxLayout()
            controls.setContentsMargins(0, 0, 0, 0)
            entry = dict(spec=spec, state=state, buttons=[])
            if spec['kind'] == 'bit':
                entry['on'] = _button('Bật', lambda _=False, s=spec['id'], v=spec['on']: self.backend.check_set(s, v))
                entry['off'] = _button('Tắt', lambda _=False, s=spec['id']: self.backend.check_set(s, None))
                for button in (entry['on'], entry['off']):
                    button.setObjectName('lampButton')
                    controls.addWidget(button)
                    entry['buttons'].append(button)
            elif spec['kind'] == 'pin':
                combo = QComboBox()
                combo.setFocusPolicy(Qt.NoFocus)
                combo.addItem('Hở (không nối)', None)
                for level in spec['levels']:
                    combo.addItem(f'{level["source"]} · {_number(level["value"])} V', level['value'])
                spin = None
                if spec['dac']:
                    combo.addItem(f'DAC ({_number(spec["dac"][0])} … {_number(spec["dac"][1])} V)', DAC_CHOICE)
                    spin = _spin(*spec['dac'], 3)
                    spin.setEnabled(False)
                    combo.currentIndexChanged.connect(
                        lambda _=0, c=combo, s=spin: s.setEnabled(c.currentData() == DAC_CHOICE))
                write = _button('Ghi', lambda _=False, s=spec['id'], c=combo, p=spin: self._set_pin(s, c, p))
                controls.addWidget(combo, 1)
                if spin is not None:
                    controls.addWidget(spin)
                controls.addWidget(write)
                entry['buttons'].append(write)
                entry['combo'] = combo
            if spec['status'] == 'unsupported':
                state.setText('Không hỗ trợ')
                state.setToolTip(spec['reason'])
                for button in entry['buttons']:
                    button.setEnabled(False)
                entry['buttons'] = []
            holder = QWidget()
            holder.setLayout(controls)
            grid.addWidget(holder, row, 2)
            self.output_rows[spec['id']] = entry
            row += 1
        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(2, 3)
        grid.setRowStretch(row, 1)
        scroll.setWidget(content)
        layout.addWidget(scroll, 3)
        layout.addWidget(_muted('Thanh ghi DO CPU đã nhận lệnh'))
        self.words = _table(['Thanh ghi', 'Chỉ số DO', 'Hex', 'Nhị phân'])
        self.words.setMinimumHeight(140)
        layout.addWidget(self.words, 1)
        return box

    def _inputs_panel(self):
        box, layout = _panel('Kênh đo — đọc về')
        self.input_combo = QComboBox()
        self.input_combo.setFocusPolicy(Qt.NoFocus)
        for sid, spec in self.inputs.items():
            where = 'ADC' if spec['kind'] == 'adc' else f'mô-đun {spec["address"]}'
            self.input_combo.addItem(f'{spec["label"]}  ({where})', sid)
        self.input_combo.currentIndexChanged.connect(self._input_changed)
        layout.addWidget(self.input_combo)
        self.input_info = _muted()
        self.input_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.input_info)
        row = QHBoxLayout()
        self.read_button = _button('Đọc 1 lần', lambda: self.backend.check_read(self.input_combo.currentData()))
        self.poll_button = _button('Đọc liên tục (~1 s)')
        self.poll_button.setCheckable(True)
        self.poll_button.setObjectName('lampButton')
        self.poll_button.clicked.connect(self._poll_clicked)
        row.addWidget(self.read_button)
        row.addWidget(self.poll_button)
        row.addStretch()
        layout.addLayout(row)
        self.value_label = QLabel('—')
        self.value_label.setObjectName('checkValue')
        layout.addWidget(self.value_label)
        self.raw_label = _muted('')
        self.raw_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.raw_label)
        self.tabs = QTabWidget()
        self.tabs.setObjectName('checkCalibration')
        self.tabs.addTab(self._adc_tab(), 'Hiệu chuẩn kênh ADC')
        if self.io.dac and self.dac_pins:
            self.tabs.addTab(self._dac_tab(), 'Hiệu chuẩn DAC')
        layout.addWidget(self.tabs, 1)
        self._input_changed()
        return box

    def _adc_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        self.adc_guide = _muted(
            '1. Cấp một điện áp vào chân đang chọn, đo bằng đồng hồ chuẩn.  2. Bấm "Đọc 1 lần".  '
            '3. Nhập số đồng hồ chỉ, bấm "Thêm điểm".  Lặp lại với 2–5 mức khác nhau (gần 0 và gần đầy thang, '
            'cả âm nếu kênh đo âm).')
        layout.addWidget(self.adc_guide)
        row = QHBoxLayout()
        row.addWidget(QLabel('Đồng hồ chỉ'))
        self.adc_actual = _spin(-100000, 100000, 4)
        row.addWidget(self.adc_actual, 1)
        self.adc_add = _button('Thêm điểm', self._add_adc_point)
        row.addWidget(self.adc_add)
        row.addWidget(_button('Xóa điểm cuối', lambda: self._drop_adc(last=True)))
        row.addWidget(_button('Xóa hết', lambda: self._drop_adc(last=False)))
        layout.addLayout(row)
        self.adc_table = _table(['Mã thô', 'Phần mềm đọc', 'Đồng hồ chỉ', 'Lệch'])
        layout.addWidget(self.adc_table, 1)
        self.adc_result = _muted()
        self.adc_result.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.adc_result)
        return page

    def _dac_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(_muted(
            '1. Chọn chân, nhập mức đặt, bấm "Xuất DAC".  2. Đo điện áp tại chân bằng đồng hồ, nhập vào '
            '"Đồng hồ chỉ", bấm "Thêm điểm".  3. Lặp lại vài mức trong dải (ví dụ −1.5; −0.5; 0.5; 1.5 V).  '
            '4. Xong bấm "Nhả DAC".'))
        row = QHBoxLayout()
        self.dac_pin = QComboBox()
        self.dac_pin.setFocusPolicy(Qt.NoFocus)
        for spec in self.dac_pins:
            self.dac_pin.addItem(spec['label'], spec['id'])
        row.addWidget(self.dac_pin, 1)
        dac = self.io.dac
        self.dac_level = _spin(dac['min'], dac['max'], 3)
        row.addWidget(self.dac_level)
        self.dac_out = _button('Xuất DAC', self._dac_output)
        self.dac_release = _button('Nhả DAC', self._dac_off)
        row.addWidget(self.dac_out)
        row.addWidget(self.dac_release)
        layout.addLayout(row)
        self.dac_info = QLabel()
        self.dac_info.setObjectName('checkState')
        layout.addWidget(self.dac_info)
        row = QHBoxLayout()
        row.addWidget(QLabel('Đồng hồ chỉ'))
        self.dac_actual = _spin(-100000, 100000, 4)
        row.addWidget(self.dac_actual, 1)
        self.dac_add = _button('Thêm điểm', self._add_dac_point)
        row.addWidget(self.dac_add)
        row.addWidget(_button('Xóa điểm cuối', lambda: self._drop_dac(last=True)))
        row.addWidget(_button('Xóa hết', lambda: self._drop_dac(last=False)))
        layout.addLayout(row)
        self.dac_table = _table(['Mức đặt', 'Mã DAC', 'Đồng hồ chỉ', 'Lệch'])
        layout.addWidget(self.dac_table, 1)
        self.dac_result = _muted()
        self.dac_result.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.dac_result)
        self._show_dac_points()
        return page

    # ---- Actions --------------------------------------------------------------

    def _toggle(self):
        b = self.backend
        if b.check_active:
            b.check_end()
            return
        confirmed = False
        if b.connection == READY_REAL:
            answer = QMessageBox.warning(
                self, 'Kiểm tra kênh trên MẠCH THẬT',
                f'Ghi Mode=1 và trạng thái an toàn toàn bộ xuống CPU slave {self.io.slave} (nguồn đang giữ sẽ bị '
                'ngắt), sau đó đầu ra đổi theo từng nút bấm và GIỮ NGUYÊN cho tới khi đổi/về an toàn.\n\n'
                '• Khối cần kiểm CHƯA lắp vào giá thử?\n• Dừng khẩn / atomat trong tầm tay?\n'
                '• Lỗi giữa chừng: phần mềm không tự ghi lại; bấm "Về an toàn" hoặc ngắt tay.\n\nBắt đầu?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
            confirmed = True
        b.check_start(confirm_real=confirmed)

    def _set_pin(self, sid, combo, spin):
        value = combo.currentData()
        if value == DAC_CHOICE:
            value = round(spin.value(), 6)
        self.backend.check_set(sid, value)

    def _poll_clicked(self, checked):
        self.backend.check_set_poll(self.input_combo.currentData() if checked else None)

    def _input_changed(self, *_):
        spec = self.inputs.get(self.input_combo.currentData())
        if spec is None:
            self.input_info.setText('Giá thử không có kênh ADC/mô-đun đo.')
            self.tabs.setTabEnabled(0, False)
            return
        if self.backend.check_poll and self.backend.check_poll != spec['id']:
            self.backend.check_set_poll(spec['id'])
        scale = f'hệ số {spec["scale"]:g}, offset {spec["offset"]:g}'
        if spec['kind'] == 'adc':
            mux = (f' · {spec["mux_register"]} kênh {spec["mux"]}' + (f' (bank {spec["mux_bank"]})'
                                                                       if spec['mux_bank'] else '')
                   if spec['mux_register'] else '')
            text = f'{spec["id"]} · {spec["register"]} (DI {self.cpu_map.read_index(spec["register"])}){mux} · {scale}'
        else:
            text = f'{spec["id"]} · mô-đun RS485 địa chỉ {spec["address"]}, thanh ghi {spec["register"]} · {scale}'
        self.input_info.setText(text)
        adc = spec['kind'] == 'adc'
        self.tabs.setTabEnabled(0, adc)
        if not adc and self.tabs.currentIndex() == 0 and self.tabs.count() > 1:
            self.tabs.setCurrentIndex(1)
        self._show_adc_points()
        self.refresh()

    # ADC calibration: points of the selected input, (raw, software value, actual).

    def _add_adc_point(self):
        sid = self.input_combo.currentData()
        reading = self.backend.check_reading
        if not reading or reading['sid'] != sid or reading['raw'] is None:
            self.adc_result.setText('Bấm "Đọc 1 lần" trước khi thêm điểm.')
            return
        spec = self.inputs[sid]
        raw = decode_int16(reading['raw']) if spec['signed'] else reading['raw']
        self.adc_points.setdefault(sid, []).append((raw, reading['value'], self.adc_actual.value()))
        self._show_adc_points()

    def _drop_adc(self, last):
        points = self.adc_points.get(self.input_combo.currentData(), [])
        if last and points:
            points.pop()
        elif not last:
            points.clear()
        self._show_adc_points()

    def _show_adc_points(self):
        sid = self.input_combo.currentData()
        spec = self.inputs.get(sid)
        if spec is None or spec['kind'] != 'adc':
            _fill(self.adc_table, [])
            self.adc_result.setText('')
            return
        unit = spec['unit']
        points = self.adc_points.get(sid, [])
        _fill(self.adc_table, [(str(raw), f'{_number(value, 4)} {unit}', f'{_number(actual, 4)} {unit}',
                                f'{_number(value - actual, 4)} {unit}') for raw, value, actual in points])
        current = f'Đang dùng: scale {spec["scale"]:g}, offset {spec["offset"]:g}.'
        self.adc_result.setText(current + ' ' + self._suggest([(raw, actual) for raw, _, actual in points], unit,
                                                               f'Adc của {sid} (scale=…, offset=…)'))

    # DAC calibration: (set V, DAC count, measured V).

    def _dac_output(self):
        self.backend.check_set(self.dac_pin.currentData(), round(self.dac_level.value(), 6))

    def _dac_off(self):
        pin = self._dac_connected()
        if pin:
            self.backend.check_set(pin[0], None)

    def _dac_connected(self):
        """(pin, set V, DAC count) while the DAC drives a pin, else None."""
        state = self.backend.check_state() if self.backend.check_active else None
        if not state:
            return None
        for spec in self.dac_pins:
            value = state.get(spec['id'])
            if value is not None and not any(abs(level['value'] - value) < 1e-9 for level in spec['levels']):
                word = self.backend.device.bench_image.get(self.io.address(self.io.dac['register']), 0)
                return spec['id'], value, decode_int16(word)
        return None

    def _add_dac_point(self):
        connected = self._dac_connected()
        if connected is None:
            self.dac_result.setText('Bấm "Xuất DAC" trước khi thêm điểm.')
            return
        _, value, count = connected
        self.dac_points.append((value, count, self.dac_actual.value()))
        self._show_dac_points()

    def _drop_dac(self, last):
        if last and self.dac_points:
            self.dac_points.pop()
        elif not last:
            self.dac_points.clear()
        self._show_dac_points()

    def _show_dac_points(self):
        _fill(self.dac_table, [(f'{_number(value)} V', str(count), f'{_number(actual, 4)} V',
                                f'{_number(actual - value, 4)} V') for value, count, actual in self.dac_points])
        dac = self.io.dac
        current = f'Đang dùng: scale {dac["scale"]:g}, offset {dac["offset"]:g}.'
        self.dac_result.setText(current + ' ' + self._suggest(
            [(count, actual) for _, count, actual in self.dac_points], 'V',
            'Dac(scale=…, offset=…); count_min/count_max = (min/max − offset) / scale'))

    def _suggest(self, points, unit, where):
        if not points:
            return 'Một điểm: hệ số qua 0; từ hai điểm: đường thẳng khớp nhất.'
        try:
            fit = fit_scale(points)
        except ValueError as error:
            return str(error)
        return (f'Đề xuất: scale = {fit["scale"]:.6g}, offset = {fit["offset"]:.6g} ({fit["points"]} điểm, lệch '
                f'lớn nhất sau hiệu chuẩn {fit["max_error"]:.3g} {unit}). Sửa {where} trong {self.hardware_file}.')

    # ---- Refresh --------------------------------------------------------------

    def refresh(self):
        b = self.backend
        active = b.check_active
        ready = b.check_ready
        self.start_button.setText('■  Kết thúc kiểm tra kênh' if active else '▶  Bắt đầu kiểm tra kênh')
        self.start_button.setEnabled(active or b.can_check_start)
        self.safe_button.setEnabled(active and not b.closed)
        if b.check_message:
            text = b.check_message
        elif b.can_check_start:
            text = 'Sẵn sàng. Bấm "Bắt đầu kiểm tra kênh".'
        else:
            text = 'Cần kết nối "Sẵn sàng" và không có lượt kiểm tra đang chạy/tạm dừng.'
        if self.status.text() != text:
            self.status.setText(text)
            self.status.setToolTip(text)
        state = ('error' if text.startswith(('Lỗi', 'Không gửi', 'Kết thúc kiểm tra kênh mà',
                                              'Kết thúc kiểm tra kênh nhưng'))
                 else 'warning' if active and b.check_op else 'success' if active else '')
        if self.status.property('state') != state:
            set_state(self.status, state)
        values = b.check_state() if active else None
        for sid, row in self.output_rows.items():
            for button in row['buttons']:
                button.setEnabled(ready)
            if row['spec']['status'] == 'unsupported':
                continue
            lit = False
            if not active:
                text = '—'
            elif values is None:
                text = 'Không xác định'
            elif row['spec']['kind'] == 'bit':
                on = sid in values
                text = 'BẬT' if on and values[sid] is not None else 'BẤT THƯỜNG' if on else 'TẮT'
                lit = text == 'BẬT'
            elif sid not in values:
                text = 'Hở'
            elif values[sid] is None:
                text = 'BẤT THƯỜNG'
            else:
                level = next((l for l in row['spec']['levels'] if abs(l['value'] - values[sid]) < 1e-9), None)
                text = f'{level["source"]} · {_number(values[sid])} V' if level else f'DAC {_number(values[sid])} V'
                lit = True
            if row['state'].text() != text:
                row['state'].setText(text)
            _set_prop(row['state'], 'lamp', 'on' if lit else '')
            if row['spec']['kind'] == 'bit':
                _set_prop(row['on'], 'lamp', 'on' if active and text == 'BẬT' else '')
                _set_prop(row['off'], 'lamp', 'off' if active and text == 'TẮT' else '')
        words = b.check_words() if active else []
        _fill(self.words, [(name, str(address), '—' if word is None else f'0x{word:04X}',
                            '—' if word is None else f'{word:016b}') for name, address, word in words])
        self.read_button.setEnabled(ready and self.input_combo.count() > 0)
        self.poll_button.setEnabled(active)
        if self.poll_button.isChecked() != bool(b.check_poll):
            self.poll_button.setChecked(bool(b.check_poll))
        _set_prop(self.poll_button, 'lamp', 'on' if b.check_poll else '')
        self.adc_add.setEnabled(active)
        sid = self.input_combo.currentData()
        reading = b.check_reading
        if reading and reading['sid'] == sid:
            spec = self.inputs[sid]
            self.value_label.setText(f'{_number(reading["value"], 4)} {spec["unit"]}')
            raws = reading['raw'] if isinstance(reading['raw'], list) else [reading['raw']]
            shown = ', '.join(f'0x{r:04X} = {decode_int16(r) if spec["signed"] else r}' for r in raws if r is not None)
            self.raw_label.setText(f'Mã thô {shown} · giá trị = mã × {spec["scale"]:g} + {spec["offset"]:g} · '
                                   f'đọc lúc {reading["clock"]}')
        else:
            self.value_label.setText('—')
            self.raw_label.setText('')
        if hasattr(self, 'dac_info'):
            connected = self._dac_connected()
            label = {spec['id']: spec['label'] for spec in self.dac_pins}
            info = ('DAC không nối chân nào.' if connected is None else
                    f'Đang xuất: {label[connected[0]]} = {_number(connected[1])} V · mã DAC {connected[2]} '
                    f'(0x{connected[2] & 0xFFFF:04X})')
            if self.dac_info.text() != info:
                self.dac_info.setText(info)
            _set_prop(self.dac_info, 'lamp', 'on' if connected else '')
            self.dac_out.setEnabled(ready)
            self.dac_release.setEnabled(ready and connected is not None)
            self.dac_add.setEnabled(active and connected is not None)
