"""Connection controls; discovery/connection requests go through the backend."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QComboBox, QPushButton, QListView, QSizePolicy,
    QDialog, QVBoxLayout, QFormLayout, QSpinBox, QLineEdit, QPlainTextEdit, QGroupBox,
    QScrollArea, QWidget, QGridLayout,
)

from src.common.config import ASSETS_DIR, SERIAL_BAUDRATES
from src.common.serial import SerialSettings, SERIAL_PARITY



def _cpu_io(backend):
    """The CPU io map (slave ID) of the profile, or None (test doubles)."""
    return getattr(getattr(backend, 'device', None), 'io_map', None)

class ConnectionDetails(QDialog):
    """Serial framing and explicit read-only diagnostics; no guessed registers."""

    def __init__(self, bar):
        super().__init__(bar)
        self.bar = bar
        self.backend = bar.backend
        self.setObjectName('connectionDetails')
        self.setWindowTitle('Thông số serial và đọc thử Modbus')
        self.resize(620, 680)
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        content.setObjectName('connectionDetailsContent')
        layout = QVBoxLayout(content)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        hint = QLabel('Mở COM xác nhận máy tính đã mở cổng. Chỉ một phản hồi giao thức hợp lệ '
                      'mới xác nhận giao dịch với slave. Đọc thử (chỉ đọc) dùng địa chỉ do bạn cung cấp, để tìm ID '
                      'của bo CPU khi không có phản hồi. Trên RS485 của PC chỉ có bo CPU; bo con nằm sau CPU nên đọc '
                      'ID bo con sẽ không có phản hồi.')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.framing_group = QGroupBox('Thông số đường truyền — chỉnh trước khi kết nối')
        form = QFormLayout(self.framing_group)
        self.bits = QComboBox()
        self.bits.addItem('8', 8)  # Modbus RTU: always 8 data bits.
        self.bits.setEnabled(False)
        self.parity = QComboBox()
        for label, value in SERIAL_PARITY:
            self.parity.addItem(label, value)
        self.stops = QComboBox()
        for value in (1, 2):
            self.stops.addItem(str(value), value)
        self.timeout = QSpinBox()
        self.timeout.setRange(100, 10000)
        self.timeout.setSuffix(' ms')
        serial = self.backend.profile.hardware.get('serial', {})
        for combo, key, default in ((self.parity, 'parity', 'N'), (self.stops, 'stop_bits', 1)):
            index = combo.findData(serial.get(key) or default)
            combo.setCurrentIndex(max(0, index))
        self.timeout.setValue(serial.get('timeout_ms') or 1000)
        form.addRow('Data bits (RTU: 8)', self.bits)
        form.addRow('Parity', self.parity)
        form.addRow('Stop bits', self.stops)
        form.addRow('Timeout đọc', self.timeout)
        layout.addWidget(self.framing_group)
        self.read_group = QGroupBox('Đọc thử Modbus RTU — không ghi thanh ghi')
        read_form = QFormLayout(self.read_group)
        self.slave = QSpinBox()
        self.slave.setRange(0, 247)
        self.slave.setSpecialValueText('Chọn ID')
        self.slave.valueChanged.connect(
            lambda value: bar.slave.setCurrentIndex(bar.slave.findData(value or None)))
        self.function = QComboBox()
        self.function.addItem('03 — Holding registers', 3)
        self.function.addItem('04 — Input registers', 4)
        self.address = QLineEdit()
        self.address.setPlaceholderText('Địa chỉ zero-based, 0–65535 (thập phân)')
        self.count = QSpinBox()
        self.count.setRange(1, 125)
        self.read_button = QPushButton('Đọc một lần')
        self.read_button.clicked.connect(self._read)
        controller_group = QGroupBox('STM32 USART2 — Modbus RTU Slave')
        controller_form = QFormLayout(controller_group)
        controller_form.addRow('ID trung tâm / Slave ID', self.slave)
        self.registers_button = QPushButton('Hai mảng STM32 · Giả lập / COM thật')
        self.registers_button.clicked.connect(self._show_stm32)
        self.registers_dialog = None
        controller_form.addRow(self.registers_button)
        layout.addWidget(controller_group)
        read_form.addRow('Function code', self.function)
        read_form.addRow('Địa chỉ bắt đầu', self.address)
        read_form.addRow('Số thanh ghi', self.count)
        read_form.addRow(self.read_button)
        layout.addWidget(self.read_group)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.status)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText('Kết quả đọc một lần; không phải dữ liệu đang được cập nhật liên tục.')
        self.output.setMinimumHeight(120)
        layout.addWidget(self.output)
        close = QPushButton('Đóng')
        close.clicked.connect(self.accept)
        outer.addWidget(close)
        self._shown_result = None
        self.backend.changed.connect(self.refresh)

    def options(self):
        return dict(data_bits=self.bits.currentData(), parity=self.parity.currentData(),
                    stop_bits=self.stops.currentData(), timeout_ms=self.timeout.value())

    def _read(self):
        try:
            address = int(self.address.text().strip(), 10)
        except ValueError:
            self.status.setText('Hãy nhập địa chỉ thanh ghi thập phân (zero-based).')
            return
        try:
            self.backend.read_serial_registers(self.slave.value(), self.function.currentData(),
                                               address, self.count.value())
        except ValueError as error:
            self.status.setText(str(error))

    def _show_stm32(self):
        from src.ui.widgets.stm32_registers import Stm32RegistersDialog
        from src.common.stm32 import DEFAULT_SLAVE
        if self.registers_dialog is None:
            self.registers_dialog = Stm32RegistersDialog(self.backend, self,
                                                        slave=self.slave.value() or DEFAULT_SLAVE)
        self.registers_dialog.refresh()
        self.registers_dialog.show()

    def refresh(self):
        backend = self.backend
        active = backend.serial_state in ('connecting', 'open')
        self.framing_group.setEnabled(not active and not backend.busy and not backend.closed)
        rtu = self.bar.adapter.currentData() == 'rtu'
        self.read_group.setEnabled(rtu and backend.serial_state == 'open'
                                   and not backend.serial_read_pending and not backend.closed)
        self.registers_button.setEnabled(not backend.serial_read_pending and not backend.busy and not backend.closed)
        self.slave.setEnabled(not backend.serial_read_pending)
        self.status.setText(backend.serial_detail or backend.connection)
        result = backend.serial_result
        if result is not self._shown_result:
            self._shown_result = result
            self.output.clear()
            if result:
                from datetime import datetime
                lines = [f"Phản hồi lúc {datetime.now():%H:%M:%S} · Slave {result['slave']} · FC{result['function']:02}",
                         'Ảnh chụp một lần; không xác nhận trạng thái hiện thời sau lần đọc này.']
                lines.extend(f"{result['address'] + index}: {value} (0x{value:04X})"
                             for index, value in enumerate(result['values']))
                self.output.setPlainText('\n'.join(lines))
        if result is None:
            self.output.clear()


class ConnectionBar(QFrame):
    mode_changed = Signal()
    notice = Signal(str, str)

    def __init__(self, backend, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.setObjectName('connectionBar')
        # Grid: the meter row's COM/Baud/framing sit under the CPU row's COM/Baud/ID.
        grid = QGridLayout(self)
        grid.setContentsMargins(18, 9, 18, 9)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        title = QLabel('KẾT NỐI')
        title.setObjectName('connectionTitle')
        grid.addWidget(title, 0, 0)
        self.adapter = QComboBox()
        self.adapter.addItem('Mô phỏng', 'mock')
        self.adapter.addItem('Modbus RTU', 'rtu')
        self.adapter.setAccessibleName('Loại kết nối')
        grid.addWidget(self.adapter, 0, 1)
        grid.addWidget(QLabel('COM'), 0, 2)
        self.port = QComboBox()
        self.port.setMinimumWidth(140)
        self.port.setAccessibleName('Cổng COM')
        grid.addWidget(self.port, 0, 3)
        self.rescan = QPushButton()
        self.rescan.setIcon(QIcon(str(ASSETS_DIR / 'images' / 'icons' / 'refresh.svg')))
        self.rescan.setFixedWidth(34)
        self.rescan.setAccessibleName('Làm mới cổng COM')
        self.rescan.setToolTip('Làm mới danh sách cổng COM')
        self.rescan.clicked.connect(self.refresh_ports)
        grid.addWidget(self.rescan, 0, 4)
        grid.addWidget(QLabel('Baud'), 0, 5)
        self.baud = QComboBox()
        self.baud.setMinimumWidth(140)
        self.baud.addItem('Chọn baud', None)
        for value in SERIAL_BAUDRATES:
            self.baud.addItem(str(value), value)
        self.baud.setAccessibleName('Baudrate')
        grid.addWidget(self.baud, 0, 6)
        self.slave_label = QLabel('ID CPU' if _cpu_io(backend) is not None else 'ID')
        grid.addWidget(self.slave_label, 0, 7)
        self.slave = QComboBox()
        self.slave.addItem('—', None)
        for value in range(1, 248):
            self.slave.addItem(str(value), value)
        self.slave.setAccessibleName('Địa chỉ thiết bị Modbus')
        grid.addWidget(self.slave, 0, 8)
        self.details = ConnectionDetails(self)
        self.details_button = QPushButton()
        self.details_button.setToolTip('Data bits, parity, stop bits, timeout và đọc thử thanh ghi')
        self.details_button.clicked.connect(self._show_details)
        for combo in (self.details.bits, self.details.parity, self.details.stops):
            combo.currentIndexChanged.connect(self._framing_changed)
        grid.addWidget(self.details_button, 0, 9)
        self.toggle = QPushButton('Kết nối')
        self.toggle.setObjectName('connectDevice')
        self.toggle.clicked.connect(self._toggle)
        grid.addWidget(self.toggle, 0, 10)
        grid.setColumnStretch(11, 1)
        self.status = QLabel()
        self.status.setMinimumWidth(110)
        self.status.setMaximumWidth(150)
        self.status.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.status.setObjectName('connectionStatus')
        grid.addWidget(self.status, 0, 12)
        # Second row: the PC's own RS485 meter bus (hardware.meter_bus) behind one
        # USB-RS485 converter, opened together with the CPU port by "Kết nối".
        # COM and baud are chosen here; the framing (8N1) comes from hardware.py.
        bus = backend.profile.hardware.get('meter_bus') or {}
        meter_title = QLabel('MÔ-ĐUN ĐO')
        meter_title.setObjectName('connectionTitle')
        self.meter_label = QLabel('COM')
        self.meter_port = QComboBox()
        self.meter_port.setAccessibleName('Cổng COM mô-đun đo')
        self.meter_port.setToolTip('Cổng của bộ chuyển đổi USB–RS485 nối chung các mô-đun đo; phải khác COM của CPU. '
                                   'Mở cùng lúc khi bấm Kết nối.')
        self.meter_baud_label = QLabel('Baud')
        self.meter_baud = QComboBox()
        for value in SERIAL_BAUDRATES:
            self.meter_baud.addItem(str(value), value)
        self.meter_baud.setAccessibleName('Baudrate mô-đun đo')
        self.meter_baud.setToolTip('Tốc độ của các mô-đun đo (mặc định theo hardware.py → meter_bus).')
        self.meter_baud.setCurrentIndex(max(0, self.meter_baud.findData(bus.get('baudrate', 9600))))
        self.meter_framing = QLabel(f"8{bus.get('parity', 'N')}{bus.get('stop_bits', 1)}")
        self.meter_framing.setToolTip('Data bits, parity, stop bits của bus mô-đun đo (hardware.py → meter_bus).')
        self.meter_status = QLabel()
        self.meter_status.setObjectName('connectionStatus')
        for widget, column in ((meter_title, 0), (self.meter_label, 2), (self.meter_port, 3),
                               (self.meter_baud_label, 5), (self.meter_baud, 6), (self.meter_framing, 7)):
            grid.addWidget(widget, 1, column)
        grid.addWidget(self.meter_status, 1, 12)
        self.meter_widgets = (meter_title, self.meter_label, self.meter_port, self.meter_baud_label,
                              self.meter_baud, self.meter_framing, self.meter_status)
        for combo in (self.adapter, self.port, self.baud, self.slave, self.meter_port, self.meter_baud):
            combo.setView(QListView())
            combo.setMaxVisibleItems(8)
            combo.view().setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(4)
        self.slave.setMinimumContentsLength(2)
        self.meter_port.setMinimumContentsLength(9)
        self.meter_baud.view().setMinimumHeight(8 * 36 + 8)
        # Include row padding in popup height so the final choice is not clipped.
        self.adapter.view().setMinimumHeight(2 * 36 + 8)
        self.baud.view().setMinimumHeight(8 * 36 + 8)
        self.slave.view().setMinimumHeight(6 * 36 + 8)
        self.adapter.setMinimumWidth(150)
        serial = backend.profile.hardware.get('serial', {})
        self.refresh_ports()
        for combo, key in ((self.baud, 'baudrate'), (self.slave, 'slave')):
            index = combo.findData(serial.get(key))
            combo.setCurrentIndex(max(0, index))
        self.adapter.currentIndexChanged.connect(self._change_mode)
        self.slave.currentIndexChanged.connect(self._slave_changed)
        self.meter_port.currentIndexChanged.connect(lambda _: self.refresh())
        backend.changed.connect(self.refresh)
        self.refresh()

    @property
    def _meter_bus(self):
        return bool(self.backend.profile.hardware.get('meter_bus'))

    @property
    def simulation_selected(self):
        return self.adapter.currentData() == 'mock'

    def refresh_ports(self):
        previous = self.port.currentData() or self.backend.profile.hardware.get('serial', {}).get('port')
        self.port.clear()
        try:
            ports = self.backend.available_serial_ports()
        except Exception as error:
            self.port.addItem('Lỗi tìm cổng', None)
            self.port.setToolTip(str(error))
            self.notice.emit('Không đọc được danh sách COM', str(error))
            return
        self.port.setToolTip('Chỉ liệt kê cổng; không tự mở hoặc gửi dữ liệu.')
        self.port.addItem('Chọn COM' if ports else 'Không có', None)
        if not ports:
            self.port.setToolTip('Không tìm thấy cổng COM. Kết nối thiết bị rồi làm mới danh sách.')
        for name, description in ports:
            self.port.addItem(name, name)
            self.port.setItemData(self.port.count() - 1, description, Qt.ToolTipRole)
        self.port.view().setMinimumHeight(min(self.port.count(), 6) * 36 + 8)
        self.port.setCurrentIndex(max(0, self.port.findData(previous)))
        meter_previous = self.meter_port.currentData()
        self.meter_port.clear()
        self.meter_port.addItem('Không dùng', None)
        for name, description in ports:
            self.meter_port.addItem(name, name)
            self.meter_port.setItemData(self.meter_port.count() - 1, description, Qt.ToolTipRole)
        self.meter_port.view().setMinimumHeight(min(self.meter_port.count(), 6) * 36 + 8)
        self.meter_port.setCurrentIndex(max(0, self.meter_port.findData(meter_previous)))

    def _disconnect(self):
        """Disconnect; the backend switches held supplies off first when it can."""
        request = getattr(self.backend, 'request_disconnect', None)
        (request or self.backend.disconnect_device)()

    def _change_mode(self):
        # Never label a live mock connection as an RTU connection.
        if self.backend.connection != 'Chưa kết nối':
            self._disconnect()
        self.refresh()
        self.mode_changed.emit()

    def _framing_changed(self):
        options = self.details.options()
        self.details_button.setText(f"{options['data_bits']}{options['parity']}{options['stop_bits']} · Chi tiết")

    def _show_details(self):
        self.details.slave.setValue(self.slave.currentData() or 0)
        self.details.refresh()
        self.details.open()

    def _toggle(self):
        if self.backend.busy or self.backend.closed:
            return
        if self.backend.serial_state in ('connecting', 'open'):
            self._disconnect()
            return
        if not self.simulation_selected:
            if self.port.currentData() is None or self.baud.currentData() is None:
                self.notice.emit('Thiếu thông số kết nối', 'Hãy chọn cổng COM và baudrate trước khi kết nối.')
            else:
                try:
                    settings = SerialSettings(self.adapter.currentData(), self.port.currentData(),
                                              self.baud.currentData(), **self.details.options())
                    meter = self.meter_port.currentData() if self._meter_bus else None
                    if meter is not None:
                        self.backend.connect_serial(settings, meter_port=meter,
                                                    meter_baudrate=self.meter_baud.currentData())
                    else:
                        self.backend.connect_serial(settings)
                except ValueError as error:
                    self.notice.emit('Thông số kết nối không hợp lệ', str(error))
            return
        if self.backend.connection == 'Chưa kết nối':
            self.backend.connect_device()
        else:
            self._disconnect()

    def _slave_changed(self, _index):
        value = self.slave.currentData()
        setter = getattr(self.backend, 'set_cpu_slave', None)
        if _cpu_io(self.backend) is not None and value is not None and setter is not None:
            setter(value)
        self.refresh()

    def refresh(self):
        idle = not self.backend.busy and not self.backend.closed
        mock = self.simulation_selected
        active = self.backend.serial_state in ('connecting', 'open')
        self.adapter.setEnabled(idle)
        for widget in (self.port, self.baud, self.rescan):
            widget.setEnabled(idle and not active)
        rtu = self.adapter.currentData() == 'rtu'
        self.slave.setVisible(rtu)
        self.slave_label.setVisible(rtu)
        # Meter row: shown whenever the bench has a meter bus; in simulation the
        # meters are virtual (no COM to choose).
        for widget in self.meter_widgets:
            widget.setVisible(self._meter_bus)
        for widget in (self.meter_port, self.meter_baud):
            widget.setEnabled(rtu and idle and not active)
        meter_state = getattr(self.backend, 'meter_state', 'disconnected')
        if not rtu:
            meter_text = 'Mô phỏng: mô-đun ảo'
        elif meter_state == 'open':
            meter_text = f"Đã mở {getattr(self.backend, 'meter_port', '') or ''}".strip()
            baud = getattr(self.backend, 'meter_baudrate', None)
            if baud:
                meter_text += f' · {baud}'
        elif meter_state == 'connecting':
            meter_text = 'Đang mở…'
        elif meter_state == 'error':
            meter_text = 'Lỗi COM đo'
        elif self.meter_port.currentData() is None:
            meter_text = 'Chưa chọn COM đo'
        else:
            meter_text = 'Chưa mở (mở khi Kết nối)'
        self.meter_status.setText(meter_text)
        self.meter_status.setToolTip(getattr(self.backend, 'meter_detail', '') or meter_text)
        # stm32 profiles: the CPU slave ID defaults to hardware.py (A45 11) and
        # can be changed while no link is open (Backend.set_cpu_slave).
        cpu = _cpu_io(self.backend)
        self.slave.setEnabled(idle and rtu and not active)
        if cpu is not None and self.slave.currentData() != cpu.slave:
            self.slave.blockSignals(True)
            self.slave.setCurrentIndex(self.slave.findData(cpu.slave))
            self.slave.blockSignals(False)
        self.toggle.setEnabled(idle)
        self.toggle.setText('Ngắt' if active or (mock and self.backend.connection != 'Chưa kết nối') else 'Kết nối')
        status = {'Sẵn sàng · MÔ PHỎNG': 'Đã nối · Mô phỏng',
                  'Đang xác minh mô phỏng': 'Đang kết nối…'}.get(self.backend.connection, self.backend.connection)
        if self.backend.connection.startswith('Lỗi'):
            status = 'Lỗi kết nối'
        self.status.setText(status)
        reason = '' if mock else self.backend.serial_detail or 'Mở COM trước; đọc thử trong Chi tiết để xác minh slave.'
        self.toggle.setToolTip(reason)
        self.status.setToolTip(self.backend.connection if mock else reason)
        self.details_button.setEnabled(idle)
        self.details.refresh()
        self._framing_changed()
