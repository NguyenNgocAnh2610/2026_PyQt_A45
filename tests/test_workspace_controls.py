"""Generic UI tests. No serial port is opened or test recipe executed."""
from types import SimpleNamespace
import tempfile
import time
import unittest

from PySide6.QtCore import QObject, Signal
from PySide6.QtTest import QTest, QSignalSpy
from PySide6.QtWidgets import QApplication

from src.ui.widgets.connection_bar import ConnectionBar
from src.ui.widgets.signal_monitor import SignalMonitor


class FakeConnectionBackend(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.profile = SimpleNamespace(hardware={'serial': {}})
        self.connection = 'Chưa kết nối'
        self.busy = False
        self.closed = False
        self.calls = []
        self.ports = [('COM7', 'USB demo'), ('COM9', 'USB demo 2')]
        self.serial_state = 'disconnected'
        self.serial_detail = ''
        self.serial_result = None
        self.serial_read_pending = False

    def available_serial_ports(self):
        return self.ports

    def connect_device(self):
        self.calls.append('connect_mock')
        self.connection = 'Sẵn sàng · MÔ PHỎNG'
        self.changed.emit()

    def disconnect_device(self):
        self.calls.append('disconnect_mock')
        self.serial_state = 'disconnected'
        self.connection = 'Chưa kết nối'
        self.changed.emit()

    def connect_serial(self, settings):
        self.calls.append(settings)
        self.serial_state = 'open'
        self.connection = f'Đã mở {settings.port}'
        self.changed.emit()

    def read_serial_registers(self, slave, function, address, count):
        self.calls.append((slave, function, address, count))
        self.serial_read_pending = True
        self.serial_detail = 'Đang chờ phản hồi Modbus…'
        self.changed.emit()


class WorkspaceControlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.backend = FakeConnectionBackend()
        self.bar = ConnectionBar(self.backend)

    def tearDown(self):
        self.bar.close()
        self.bar.deleteLater()
        QTest.qWait(1)

    def test_discovery_does_not_select_baud_slave_or_open_port(self):
        self.assertIsNone(self.bar.port.currentData())
        self.assertIsNone(self.bar.baud.currentData())
        self.assertIsNone(self.bar.slave.currentData())
        self.assertEqual(self.bar.port.count(), 3)
        self.assertEqual(self.backend.calls, [])

    def test_mock_toggle_connects_and_disconnects(self):
        self.bar.toggle.click()
        self.assertEqual(self.bar.toggle.text(), 'Ngắt')
        self.bar.toggle.click()
        self.assertEqual(self.bar.toggle.text(), 'Kết nối')
        self.assertEqual(self.backend.calls, ['connect_mock', 'disconnect_mock'])

    def test_rtu_never_opens_mock_and_does_not_claim_connection(self):
        self.bar.toggle.click()
        self.bar.adapter.setCurrentIndex(1)
        self.assertEqual(self.backend.calls, ['connect_mock', 'disconnect_mock'])
        self.assertTrue(self.bar.port.isEnabled())
        self.assertTrue(self.bar.toggle.isEnabled())
        self.assertEqual('Chưa kết nối', self.bar.status.text())
        self.bar.toggle.click()
        self.assertEqual(len(self.backend.calls), 2)

    def test_rtu_port_opens_selected_port_and_locks_settings_until_disconnect(self):
        self.assertEqual([self.bar.adapter.itemData(i) for i in range(self.bar.adapter.count())], ['mock', 'rtu'])
        self.bar.adapter.setCurrentIndex(self.bar.adapter.findData('rtu'))
        self.assertEqual(self.bar.adapter.maxVisibleItems(), 8)
        self.assertEqual(self.bar.port.maxVisibleItems(), 8)
        notices = QSignalSpy(self.bar.notice)
        self.bar.toggle.click()
        self.assertIn('Thiếu thông số', notices.at(0)[0])
        self.bar.port.setCurrentIndex(1)
        self.bar.baud.setCurrentIndex(1)
        self.bar.toggle.click()
        self.assertEqual(notices.count(), 1)
        self.assertEqual(self.backend.calls[0].adapter, 'rtu')
        self.assertEqual(self.backend.calls[0].port, 'COM7')
        self.assertEqual(self.backend.calls[0].framing, '8N1')
        self.assertEqual(self.bar.status.text(), 'Đã mở COM7')
        self.assertFalse(self.bar.baud.isEnabled())
        self.assertFalse(self.bar.details.framing_group.isEnabled())
        self.bar.toggle.click()
        self.assertTrue(self.bar.baud.isEnabled())

    def test_rtu_opens_without_slave_and_passes_explicit_framing(self):
        self.bar.adapter.setCurrentIndex(1)
        self.bar.port.setCurrentIndex(1)
        self.bar.baud.setCurrentIndex(self.bar.baud.findData(9600))
        self.bar.details.parity.setCurrentIndex(self.bar.details.parity.findData('E'))
        self.bar.details.stops.setCurrentIndex(self.bar.details.stops.findData(2))
        self.assertIsNone(self.bar.slave.currentData())
        self.bar.toggle.click()
        settings = self.backend.calls[0]
        self.assertEqual((settings.adapter, settings.baudrate, settings.framing), ('rtu', 9600, '8E2'))
        self.assertEqual(self.bar.toggle.text(), 'Ngắt')
        self.bar.adapter.setCurrentIndex(0)
        self.assertEqual(self.backend.serial_state, 'disconnected')

    def test_read_dialog_requires_address_and_forwards_explicit_request(self):
        self.bar.adapter.setCurrentIndex(1)
        self.bar.port.setCurrentIndex(1)
        self.bar.baud.setCurrentIndex(1)
        self.bar.toggle.click()
        dialog = self.bar.details
        dialog.slave.setValue(17)
        dialog.function.setCurrentIndex(dialog.function.findData(4))
        dialog.read_button.click()
        self.assertIn('Hãy nhập', dialog.status.text())
        self.assertEqual(len(self.backend.calls), 1)
        dialog.address.setText('123')
        dialog.count.setValue(2)
        dialog.read_button.click()
        self.assertEqual(self.backend.calls[-1], (17, 4, 123, 2))
        self.assertEqual(self.bar.slave.currentData(), 17)
        self.assertFalse(dialog.read_button.isEnabled())
        self.assertTrue(self.bar.toggle.isEnabled())

    def test_connection_dropdown_shows_rtu_without_clipping(self):
        self.bar.show()
        self.bar.adapter.showPopup()
        QTest.qWait(50)
        view = self.bar.adapter.view()
        rect = view.visualRect(view.model().index(1, 0))
        self.assertTrue(view.viewport().rect().contains(rect))
        self.bar.adapter.hidePopup()

    def test_waveforms_are_drawn_from_the_declaration(self):
        import math
        from src.common.monitor import ac3_frame, pwm_frame, monitor_frame
        frame = pwm_frame(10000, 50, 4.5)
        self.assertAlmostEqual(frame.window_ms, .4)
        points = frame.traces[0][1]
        self.assertEqual(points[:5], ((0, 4.5), (.05, 4.5), (.05, 0), (.1, 0), (.1, 4.5)))
        self.assertEqual(points[-1], (.4, 0))
        # Scrolling a quarter period moves the first falling edge 25 µs earlier.
        moved = pwm_frame(10000, 50, 4.5, phase=.25).traces[0][1]
        self.assertAlmostEqual(moved[1][0], .025)
        self.assertEqual((moved[1][1], moved[2][1]), (4.5, 0))
        self.assertNotEqual(ac3_frame(36, 1000, phase=.1).traces[0][1][0][1], 0)
        self.assertTrue(all(a[0] <= b[0] for a, b in zip(points, points[1:])))
        with self.assertRaises(ValueError):
            pwm_frame(0, 50, 5)
        ac = ac3_frame(36, 1000)
        self.assertEqual([name for name, _ in ac.traces], ['A', 'B', 'C'])
        self.assertAlmostEqual(ac.window_ms, 2)
        peak = max(v for _, v in ac.traces[0][1])
        self.assertAlmostEqual(peak, 36 * math.sqrt(2), delta=.1)
        # 120° apart: at t = 0 phase A is 0, B and C are -/+ peak·sin 120°.
        self.assertAlmostEqual(ac.traces[1][1][0][1], -peak * math.sin(2 * math.pi / 3), delta=.1)
        self.assertAlmostEqual(ac.traces[2][1][0][1], peak * math.sin(2 * math.pi / 3), delta=.1)
        channel = {'kind': 'ac3', 'frequency_hz': 1000, 'levels': [36, 22]}
        idle = monitor_frame(channel, False, 22)
        self.assertEqual(len(idle.traces), 3)
        self.assertTrue(all(v == 0 for _, points in idle.traces for _, v in points))
        self.assertEqual((idle.low, idle.high), (monitor_frame(channel, True, 22).low, monitor_frame(channel, True, 22).high))

    def test_rescan_retains_selection_and_clears_removed_port(self):
        self.bar.port.setCurrentIndex(self.bar.port.findData('COM9'))
        self.bar.refresh_ports()
        self.assertEqual(self.bar.port.currentData(), 'COM9')
        self.backend.ports = [('COM7', 'Other')]
        self.bar.refresh_ports()
        self.assertIsNone(self.bar.port.currentData())

    def test_discovery_failure_stays_disconnected(self):
        def fail():
            raise OSError('Unavailable')
        self.backend.available_serial_ports = fail
        self.bar.refresh_ports()
        self.assertIsNone(self.bar.port.currentData())
        self.assertEqual(self.bar.port.currentText(), 'Lỗi tìm cổng')
        self.assertEqual(self.backend.calls, [])

    def test_controls_lock_while_busy(self):
        self.backend.busy = True
        self.backend.changed.emit()
        self.assertFalse(self.bar.adapter.isEnabled())
        self.assertFalse(self.bar.toggle.isEnabled())

    def test_monitor_is_independent_and_does_not_invent_channels(self):
        monitor = SignalMonitor()
        self.assertEqual([monitor.kind_combo.itemText(i) for i in range(2)], ['Analog', 'PWM'])
        self.assertEqual(monitor.channel_combo.count(), 1)
        self.assertIsNone(monitor.channel_combo.currentData())
        self.assertFalse(monitor.channel_combo.isEnabled())
        monitor.kind_combo.setCurrentText('PWM')
        self.assertIn('PWM', monitor.hint.text())
        monitor.deleteLater()

    def test_monitor_only_lists_curated_external_channels(self):
        monitor = SignalMonitor(channels=[
            {'id': 'external_a', 'label': 'Analog A', 'unit': 'V', 'kind': 'ac3', 'after': 'self_test',
             'frequency_hz': 50, 'levels': [220]},
            {'id': 'external_pwm', 'label': 'PWM A', 'unit': 'V', 'kind': 'pwm', 'after': 'self_test',
             'frequency_hz': 1000, 'amplitude': 5, 'duty_percent': 25},
        ])
        self.assertEqual(monitor.channel_combo.count(), 1)
        self.assertEqual(monitor.channel_combo.currentData(), 'external_a')
        monitor.kind_combo.setCurrentText('PWM')
        self.assertEqual(monitor.channel_combo.count(), 1)
        self.assertEqual(monitor.channel_combo.currentData(), 'external_pwm')
        monitor.deleteLater()

    def test_monitor_metadata_validation_uses_no_bench_signal_references(self):
        from copy import deepcopy
        from tests.test_bench import alternative_profile
        from src.common.profiles import validate_profile, ProfileError
        profile = alternative_profile()
        channel = {'id': 'external', 'label': 'Analog A', 'unit': 'V', 'kind': 'ac3', 'after': 'self_test',
                   'frequency_hz': 50, 'levels': [36, 22]}
        pulse = {'id': 'pulse', 'label': 'PWM', 'unit': 'V', 'kind': 'pwm', 'after': 'self_test',
                 'frequency_hz': 10000, 'amplitude': 5, 'duty_percent': 50}
        profile.system['monitor_channels'] = [channel, pulse]
        validate_profile(profile)
        for channels in ([channel, channel], [dict(channel, kind='digital')], [dict(channel, kind='analog')],
                         [dict(channel, id=str(i)) for i in range(7)], [None], [dict(channel, after='T1')],
                         [dict(channel, after='NOPE')], [dict(channel, levels=[])], [dict(channel, frequency_hz=0)],
                         [dict(pulse, duty_percent=100)], [dict(pulse, amplitude=0)]):
            invalid = deepcopy(profile)
            invalid.system['monitor_channels'] = channels
            with self.assertRaises(ProfileError):
                validate_profile(invalid)

    def test_cpu_slave_defaults_to_hardware_and_is_selectable_while_closed(self):
        from src.backend import Backend
        from src.common.profiles import load_profile
        with tempfile.TemporaryDirectory() as folder:
            backend = Backend(load_profile(), storage_dir=folder)
            bar = ConnectionBar(backend)
            try:
                bar.adapter.setCurrentIndex(bar.adapter.findData('rtu'))
                bar.refresh()
                self.assertEqual(bar.slave.currentData(), 11)
                self.assertTrue(bar.slave.isEnabled())
                self.assertEqual(bar.meter_baud.currentData(), 115200)
                self.assertTrue(bar.meter_baud.isEnabled())
                bar.slave.setCurrentIndex(bar.slave.findData(12))
                self.assertEqual(backend.cpu_slave, 12)
                self.assertEqual(backend.device.io_map.slave, 12)
                self.assertEqual(backend.device.stm32_simulator.slave, 12)
                from src.ui.widgets.stm32_registers import Stm32RegistersPanel
                panel = Stm32RegistersPanel(backend)
                self.assertEqual(panel.slave.value(), 12)
                backend.set_cpu_slave(11)
                self.assertEqual(panel.slave.value(), 11)  # Follows a later change too.
                backend.set_cpu_slave(12)
                panel.deleteLater()
                self.assertFalse(backend.set_cpu_slave(0))
                self.assertFalse(backend.set_cpu_slave(248))
                backend.serial_state = 'open'  # A link is open: the ID is locked.
                self.assertFalse(backend.set_cpu_slave(13))
                bar.refresh()
                self.assertFalse(bar.slave.isEnabled())
                self.assertEqual(backend.cpu_slave, 12)
                backend.serial_state = 'disconnected'
            finally:
                bar.close()
                bar.deleteLater()
                backend.shutdown()

    def test_monitor_shows_zero_volts_until_its_test_passes(self):
        import math
        from src.backend import Backend
        from src.common.profiles import load_profile
        with tempfile.TemporaryDirectory() as folder:
            backend = Backend(load_profile(), storage_dir=folder)
            monitor = SignalMonitor(backend=backend, channels=backend.monitor_channels)
            try:
                self.assertEqual(backend.connection, 'Chưa kết nối')
                self.assertEqual(backend.samples, {})
                self.assertIsNone(backend.session)
                self.assertEqual(monitor.channel_combo.currentData(), 'ac3')
                self.assertEqual([monitor.level_combo.itemText(i) for i in range(2)], ['36 V', '22 V'])
                self.assertTrue(all(series.count() > 1 for series in monitor.traces))
                self.assertTrue(all(p.y() == 0 for series in monitor.traces for p in series.points()))
                self.assertEqual(monitor.value_label.text(), '0 V · ba pha')
                self.assertIn('P01', monitor.note.text())
                backend.power_established.add('P01')  # P01 PASSed and holds the AC supply.
                backend.changed.emit()
                peak = max(p.y() for p in monitor.traces[0].points())
                self.assertAlmostEqual(peak, 36 * math.sqrt(2), delta=.1)
                self.assertEqual(monitor.value_label.text(), '36 V hiệu dụng · 1 kHz')
                monitor.level_combo.setCurrentIndex(1)
                self.assertAlmostEqual(max(p.y() for p in monitor.traces[0].points()), 22 * math.sqrt(2), delta=.1)
                backend.power_established.clear()  # Supplies cut: back to 0 V.
                backend.changed.emit()
                self.assertTrue(all(p.y() == 0 for series in monitor.traces for p in series.points()))
                monitor.kind_combo.setCurrentText('PWM')
                self.assertEqual(monitor.channel_combo.currentData(), 'pulse')
                self.assertTrue(monitor.level_combo.isHidden())
                self.assertEqual(monitor.value_label.text(), '0 V')
                self.assertIn('tự kiểm tra', monitor.note.text())
                self.assertEqual(monitor.traces[1].count(), 0)
                backend.monitor_active = lambda channel: True  # Self-test PASSed (gate: test_stm32_bench).
                backend.monitor_changed.emit()
                self.assertEqual(monitor.value_label.text(), '10 kHz · 50 % · 4.5 V')
                self.assertEqual(max(p.y() for p in monitor.traces[0].points()), 4.5)
                self.assertEqual(monitor.x_axis.labelFormat(), '%.2f ms')
                # Waveform runs over time while shown.
                monitor.show()
                first = [p.y() for p in monitor.traces[0].points()]
                self.assertTrue(monitor._timer.isActive())
                QTest.qWait(300)
                self.assertNotEqual([p.y() for p in monitor.traces[0].points()], first)
                backend.monitor_active = lambda channel: False
                backend.monitor_changed.emit()
                self.assertFalse(monitor._timer.isActive())
                monitor.hide()
            finally:
                backend.shutdown()
                deadline = time.monotonic() + 3
                while not backend.closed and time.monotonic() < deadline:
                    QTest.qWait(20)
                self.assertTrue(backend.closed)
                monitor.deleteLater()
                backend.deleteLater()
                QTest.qWait(1)

    def test_main_serial_message_shared_run_button_and_mode_badge(self):
        from src.backend import Backend
        from src.common.testing import Mode
        from src.common.styles import apply_theme
        from src.ui.main_window import MainWindow
        from tests.test_bench import alternative_profile
        profile = alternative_profile()
        profile.tests[0]['steps'][0]['wait_ms'] = 5000
        with tempfile.TemporaryDirectory() as folder:
            backend = Backend(profile, storage_dir=folder)
            window = MainWindow('demo', backend=backend)
            apply_theme(self.app)
            try:
                backend.configure(mode=Mode.MANUAL)
                window.start_button.click()
                self.assertEqual(len(window._messages), 1)
                self.assertIn('serial', next(iter(window._messages.values())).text())
                self.assertIsNone(backend.session)
                QTest.qWait(150)
                window._start()
                self.assertEqual(len(window._messages), 1)
                for box in list(window._messages.values()):
                    box.accept()
                window.serial_edit.setText('DEMO-001')
                backend.connect_device()
                deadline = time.monotonic() + 2
                while not backend.can_start and time.monotonic() < deadline:
                    QTest.qWait(20)
                window.start_button.click()
                self.assertTrue(backend.busy)
                self.assertEqual(window.start_button.property('state'), 'running')
                self.assertIn('Dừng', window.start_button.text())
                self.assertFalse(hasattr(window, 'stop_button'))
                window.start_button.click()
                deadline = time.monotonic() + 3
                while backend.busy and time.monotonic() < deadline:
                    QTest.qWait(20)
                self.assertFalse(backend.busy)
                self.assertEqual(window.start_button.property('state'), 'idle')
                window.connection_bar.adapter.setCurrentIndex(1)
                self.assertEqual(window.mode_badge.text(), 'MODBUS RTU')
                self.assertIn('MODBUS RTU', window.windowTitle())
                self.assertEqual(window.mode_badge.property('state'), 'off')
                self.assertFalse(backend.force_absent)
                # Hidden button on MODBUS RTU toggles green/yellow and force_absent in RTU mode only.
                window.mode_badge.click()
                self.assertTrue(backend.force_absent)
                self.assertEqual(window.mode_badge.property('state'), 'on')
                window.mode_badge.click()
                self.assertFalse(backend.force_absent)
                self.assertEqual(window.mode_badge.property('state'), 'off')
                # Switching back to simulation clears override and ignores clicks on the badge.
                window.mode_badge.click()
                self.assertTrue(backend.force_absent)
                window.connection_bar.adapter.setCurrentIndex(0)
                self.assertEqual(window.mode_badge.text(), 'MÔ PHỎNG')
                self.assertFalse(backend.force_absent)
                self.assertEqual(window.mode_badge.property('state'), 'off')
                window.mode_badge.click()
                self.assertFalse(backend.force_absent)
                self.assertEqual(window.mode_badge.property('state'), 'off')
                self.assertEqual(window.monitor.channels, tuple(backend.monitor_channels))
            finally:
                for box in list(window._messages.values()):
                    box.accept()
                window.close()
                deadline = time.monotonic() + 3
                while not backend.closed and time.monotonic() < deadline:
                    QTest.qWait(20)
                self.assertTrue(backend.closed)
                window.deleteLater()
                backend.deleteLater()
                QTest.qWait(1)
