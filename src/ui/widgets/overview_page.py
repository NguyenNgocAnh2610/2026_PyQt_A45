"""Trang "Tổng quan": giá thử và khối đang dùng, kết nối, nguồn giữ, tự kiểm tra, lượt gần nhất, thống kê hôm nay,
lối tắt tới các trang. Chỉ đọc trạng thái Backend và thư mục phiên/biên bản; không gửi lệnh nào."""
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from src.common.styles import set_state
from src.common.testing import Mode, READY_REAL
from src.report import local_time
from src.storage import is_saved, list_sessions


class _Card(QFrame):
    def __init__(self, title):
        super().__init__()
        self.setProperty('panel', True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        label = QLabel(title)
        label.setProperty('panelTitle', True)
        layout.addWidget(label)
        self.value = QLabel('—')
        self.value.setObjectName('overviewValue')
        self.value.setWordWrap(True)
        layout.addWidget(self.value)
        self.detail = QLabel('')
        self.detail.setProperty('role', 'muted')
        self.detail.setWordWrap(True)
        layout.addWidget(self.detail)
        layout.addStretch()

    def set_value(self, value, detail='', state=None):
        if (value, detail, state) == getattr(self, '_last', None):
            return
        self._last = (value, detail, state)
        self.value.setText(value)
        self.detail.setText(detail)
        set_state(self.value, state or 'neutral')


class OverviewPage(QWidget):
    navigate = Signal(int)

    def __init__(self, backend, settings, pages, parent=None):
        """``pages``: [(nhãn nút, chỉ số trang)] cho lối tắt."""
        super().__init__(parent)
        self.setObjectName('overviewPage')
        self.backend, self.settings = backend, settings
        self._cache = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)
        grid = QGridLayout()
        grid.setSpacing(14)
        self.cards = {key: _Card(title) for key, title in (
            ('bench', 'Giá thử'), ('connection', 'Kết nối'), ('power', 'Nguồn giữ'), ('self_test', 'Tự kiểm tra'),
            ('last', 'Lượt kiểm tra gần nhất'), ('today', 'Hôm nay'))}
        for index, card in enumerate(self.cards.values()):
            grid.addWidget(card, index // 3, index % 3)
        layout.addLayout(grid)
        shortcuts = QHBoxLayout()
        for text, page in pages:
            button = QPushButton(text)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _=False, p=page: self.navigate.emit(p))
            shortcuts.addWidget(button)
        shortcuts.addStretch()
        layout.addLayout(shortcuts)
        layout.addStretch()
        backend.changed.connect(self.refresh_state)
        self.refresh_state(force=True)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_history()
        self.refresh_state(force=True)

    def refresh_state(self, force=False):
        if not force and not self.isVisible():  # Backend.changed rất thường xuyên khi đang chạy bài.
            return
        b = self.backend
        profile = b.profile
        self.cards['bench'].set_value(profile.system.get('name', ''),
                                 f"{profile.target.get('name', '')} · {len(profile.tests)} bài · bản đồ "
                                 f"{b.cpu_map.name} · CPU slave {b.cpu_slave}")
        real = b.connection == READY_REAL
        connected = b.connection != 'Chưa kết nối'
        self.cards['connection'].set_value(b.connection, 'Mạch thật (COM)' if real else
                                      'Mô phỏng (COM ảo)' if connected else 'Chọn cổng ở thanh kết nối phía trên.',
                                      'success' if connected else 'warning')
        tests = ', '.join(b.power_tests)
        self.cards['power'].set_value('Đang giữ nguồn' if b.power_ready else 'Chưa bật / đã ngắt',
                                 f'Bật bởi {tests}' if tests else '', 'success' if b.power_ready else 'neutral')
        self.cards['self_test'].set_value('Đạt' if b.self_test_passed else 'Chưa đạt',
                                     'Từ lần kết nối này' if b.self_test_passed else
                                     'Chạy chế độ "Tự kiểm tra giá thử" sau khi kết nối.',
                                     'success' if b.self_test_passed else 'warning')

    def refresh_history(self):
        sessions = [s for s in list_sessions(self.backend.store.folder, self._cache, limit=300) if is_saved(s)]
        last = next((s for s in sessions if s.get('mode') != Mode.SELF.value), None)
        if last:
            start = local_time(last.get('started_at'))
            verdict = last.get('verdict', '')
            self.cards['last'].set_value(verdict, f"{start:%d/%m/%Y %H:%M} · số serial {last.get('serial') or '—'} · "
                                    f"{last.get('mode', '')} · {'mô phỏng' if last.get('simulation', True) else 'mạch thật'}"
                                    if start else '', 'success' if verdict == 'PASS' else 'error'
                                    if verdict in ('FAIL', 'ERROR') else 'warning')
        else:
            self.cards['last'].set_value('Chưa có', 'Bấm "Lưu lại kết quả" ở trang Kiểm tra để lưu lượt.')
        today = datetime.now().date()
        runs = [s for s in sessions if s.get('mode') != Mode.SELF.value
                and (local_time(s.get('started_at')) or datetime.min).date() == today]
        passed = sum(s.get('verdict') == 'PASS' for s in runs)
        failed = sum(s.get('verdict') in ('FAIL', 'ERROR') for s in runs)
        try:
            reports = sum(datetime.fromtimestamp(p.stat().st_mtime).date() == today
                          for p in Path(self.settings.output_dir).glob('*.pdf'))
        except OSError:
            reports = 0
        self.cards['today'].set_value(f'{len(runs)} lượt', f'Đạt {passed} · không đạt/lỗi {failed} · '
                                 f'{reports} biên bản PDF')
