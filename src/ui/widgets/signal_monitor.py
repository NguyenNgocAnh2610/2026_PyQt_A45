"""Khung "Quan sát tín hiệu": dạng sóng giá thử phát ra (hardware.py Monitor),
vẽ theo khai báo khi bài bật nguồn đó đạt; chưa đạt thì đường 0 V."""
from PySide6.QtCore import Qt, QPointF, QMargins, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QFont
from PySide6.QtCharts import QChart, QChartView, QLineSeries, QValueAxis
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QFrame, QStackedWidget

from src.common.monitor import monitor_frame

KINDS = (('Analog', 'ac3'), ('PWM', 'pwm'))
TRACE_COLORS = ('#f2c26b', '#3ee6a0', '#ff6b81')  # Pha A vàng, B xanh, C đỏ.
FRAME_MS = 50  # Nhịp vẽ lại khi có tín hiệu.
SCROLL_PERIODS = 0.025  # Dạng sóng trôi 0.025 chu kỳ mỗi nhịp (0.5 chu kỳ/s), như máy hiện sóng chạy tự do.
PWM_COLOR = '#58d8e9'


def _hz(value):
    return f'{value / 1000:g} kHz' if value >= 1000 else f'{value:g} Hz'


def _volt(value):
    return f'{value:g} V'


class SignalMonitor(QWidget):
    def __init__(self, parent=None, *, channels=(), backend=None):
        super().__init__(parent)
        self.backend = backend
        self.channels = tuple(dict(channel) for channel in channels)
        self._shown = None  # (channel id, active, level) last drawn.
        self._phase = 0.0  # Vị trí cửa sổ thời gian (chu kỳ); tăng theo nhịp khi có tín hiệu.
        self._timer = QTimer(self)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self._animate)
        self.setObjectName('signalMonitor')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        controls = QHBoxLayout()
        self.kind_combo = QComboBox()
        for text, kind in KINDS:
            self.kind_combo.addItem(text, kind)
        self.kind_combo.setAccessibleName('Loại tín hiệu quan sát')
        self.kind_combo.setFixedWidth(112)
        controls.addWidget(self.kind_combo)
        self.channel_combo = QComboBox()
        self.channel_combo.setAccessibleName('Kênh quan sát')
        self.channel_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.channel_combo.setMinimumContentsLength(6)
        self.channel_combo.setMinimumWidth(130)
        controls.addWidget(self.channel_combo, 1)
        self.level_combo = QComboBox()
        self.level_combo.setAccessibleName('Mức điện áp hiển thị')
        self.level_combo.setFixedWidth(96)
        controls.addWidget(self.level_combo)
        layout.addLayout(controls)
        summary = QHBoxLayout()
        self.source_label = QLabel()
        self.source_label.setObjectName('monitorSource')
        summary.addWidget(self.source_label)
        self.value_label = QLabel('—')
        self.value_label.setObjectName('monitorValue')
        self.value_label.setAlignment(Qt.AlignRight)
        self.value_label.setWordWrap(True)
        summary.addWidget(self.value_label, 1)
        layout.addLayout(summary)
        self.pages = QStackedWidget()
        canvas = QFrame()
        canvas.setObjectName('monitorEmpty')
        content = QVBoxLayout(canvas)
        content.setAlignment(Qt.AlignCenter)
        caption = QLabel('Giá thử không khai báo kênh quan sát')
        caption.setObjectName('monitorCaption')
        caption.setAlignment(Qt.AlignCenter)
        content.addWidget(caption)
        self.hint = QLabel()
        self.hint.setObjectName('monitorHint')
        self.hint.setWordWrap(True)
        self.hint.setAlignment(Qt.AlignCenter)
        content.addWidget(self.hint)
        self.pages.addWidget(canvas)
        self.chart = QChart()
        self.chart.setBackgroundBrush(QColor('#111f31'))
        self.chart.setBackgroundRoundness(0)
        self.chart.setPlotAreaBackgroundBrush(QColor('#0b1b2b'))
        self.chart.setPlotAreaBackgroundVisible(True)
        self.chart.setMargins(QMargins(0, 0, 0, 0))
        legend = self.chart.legend()
        legend.setAlignment(Qt.AlignTop)
        legend.setLabelColor(QColor('#a9bccd'))
        legend_font = QFont('Segoe UI')
        legend_font.setPixelSize(13)
        legend.setFont(legend_font)
        self.x_axis = QValueAxis()
        self.y_axis = QValueAxis()
        self.x_axis.setTickCount(5)
        self.y_axis.setTickCount(5)
        for axis in (self.x_axis, self.y_axis):
            font = QFont('Segoe UI')
            font.setPixelSize(13)
            axis.setLabelsFont(font)
            axis.setLabelsColor(QColor('#8da9bf'))
            axis.setGridLineColor(QColor('#263e52'))
            axis.setLinePenColor(QColor('#36566f'))
        self.chart.addAxis(self.x_axis, Qt.AlignBottom)
        self.chart.addAxis(self.y_axis, Qt.AlignLeft)
        self.traces = []
        for color in TRACE_COLORS:
            series = QLineSeries()
            series.setPen(QPen(QColor(color), 2))
            self.chart.addSeries(series)
            series.attachAxis(self.x_axis)
            series.attachAxis(self.y_axis)
            self.traces.append(series)
        self.series = self.traces[0]
        self.view = QChartView(self.chart)
        self.view.setObjectName('trendView')
        self.view.setBackgroundBrush(QColor('#111f31'))
        self.view.setRenderHint(QPainter.Antialiasing)
        self.view.setMinimumHeight(150)
        self.pages.addWidget(self.view)
        layout.addWidget(self.pages, 1)
        self.note = QLabel()
        self.note.setObjectName('monitorSource')
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.kind_combo.currentIndexChanged.connect(self._describe)
        self.channel_combo.currentIndexChanged.connect(self._levels)
        self.level_combo.currentIndexChanged.connect(self.refresh)
        if backend is not None:
            backend.changed.connect(self.refresh)
            backend.monitor_changed.connect(self.refresh)
        self._describe()

    def channel(self):
        return next((c for c in self.channels if c['id'] == self.channel_combo.currentData()), None)

    def _describe(self):
        previous = self.channel_combo.currentData()
        self.channel_combo.blockSignals(True)
        self.channel_combo.clear()
        channels = [c for c in self.channels if c['kind'] == self.kind_combo.currentData()]
        for channel in channels:
            self.channel_combo.addItem(channel['label'], channel['id'])
        if not channels:
            self.channel_combo.addItem('Không có kênh', None)
        self.channel_combo.setEnabled(len(channels) > 1)
        self.channel_combo.setCurrentIndex(max(0, self.channel_combo.findData(previous)))
        self.channel_combo.blockSignals(False)
        self.hint.setText(f'Khai báo Monitor trong hardware.py để xem tín hiệu {self.kind_combo.currentText()}.')
        self._levels()

    def _levels(self):
        channel = self.channel()
        previous = self.level_combo.currentData()
        self.level_combo.blockSignals(True)
        self.level_combo.clear()
        for level in (channel or {}).get('levels', []) if channel and channel['kind'] == 'ac3' else []:
            self.level_combo.addItem(_volt(level), level)
        self.level_combo.setCurrentIndex(max(0, self.level_combo.findData(previous)))
        self.level_combo.blockSignals(False)
        self.level_combo.setVisible(self.level_combo.count() > 0)
        self.level_combo.setEnabled(self.level_combo.count() > 1)
        self._shown = None
        self.refresh()

    def _gate_text(self, channel):
        after = channel['after']
        return 'tự kiểm tra đạt' if after == 'self_test' else f'bài {after} đạt'

    def _draw(self, channel, active, level):
        frame = monitor_frame(channel, active, level, self._phase)
        for series, (_, points) in zip(self.traces, frame.traces):
            series.replace([QPointF(x, y) for x, y in points])
        for series in self.traces[len(frame.traces):]:
            series.clear()
        return frame

    def _animate(self):
        """Trôi dạng sóng theo thời gian (chỉ khi có tín hiệu và khung đang hiện)."""
        channel = self.channel()
        if channel is None or self._shown is None or not self._shown[1]:
            self._timer.stop()
            return
        self._phase = (self._phase + SCROLL_PERIODS) % 1.0
        if self.isVisible():
            self._draw(channel, True, self._shown[2])

    def refresh(self):
        channel = self.channel()
        self.pages.setCurrentIndex(1 if channel else 0)
        if channel is None:
            self.source_label.setText('')
            self.value_label.setText('—')
            self.note.setText('')
            self._shown = None
            self._timer.stop()
            return
        active = bool(self.backend is not None and not self.backend.closed and self.backend.monitor_active(channel))
        level = self.level_combo.currentData()
        key = (channel['id'], active, level)
        if key == self._shown:
            return
        self._shown = key
        if active:
            self._timer.start()
        else:
            self._timer.stop()
        frame = self._draw(channel, active, level)
        ac3 = channel['kind'] == 'ac3'
        for index, series in enumerate(self.traces):
            series.setName(f'Pha {"ABC"[index]}' if ac3 else 'Xung')
            series.setPen(QPen(QColor(TRACE_COLORS[index] if ac3 else PWM_COLOR), 2))
        for marker, series in zip(self.chart.legend().markers(), self.chart.series()):
            marker.setVisible(ac3 and series in self.traces[:len(frame.traces)])
        self.chart.legend().setVisible(ac3)
        self.x_axis.setLabelFormat('%.2f ms' if frame.window_ms < 1 else '%.1f ms')
        self.x_axis.setRange(0, frame.window_ms)
        self.y_axis.setLabelFormat('%.0f V' if ac3 else '%.1f V')
        self.y_axis.setRange(frame.low, frame.high)
        frequency = _hz(channel['frequency_hz'])
        self.source_label.setText('● CÓ TÍN HIỆU' if active else '○ 0 V')
        self.source_label.setProperty('active', active)
        self.source_label.style().unpolish(self.source_label)
        self.source_label.style().polish(self.source_label)
        if ac3:
            self.value_label.setText(f'{_volt(level)} hiệu dụng · {frequency}' if active else '0 V · ba pha')
            self.note.setText('Ba pha A, B, C lệch 120°.' if active
                              else f'Hiện dạng sóng khi {self._gate_text(channel)} và nguồn còn giữ.')
        else:
            self.value_label.setText(f"{frequency} · {channel['duty_percent']:g} % · {_volt(channel['amplitude'])}"
                                     if active else '0 V')
            self.note.setText('Xung vuông, 4 chu kỳ.' if active else f'Hiện xung khi {self._gate_text(channel)}.')
