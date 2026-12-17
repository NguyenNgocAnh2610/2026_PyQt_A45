"""Standalone main window preview: python -m tests.preview_main."""
import sys
import argparse
import tempfile
from pathlib import Path

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer

from src.common.config import ASSETS_DIR
from src.common.styles import apply_theme
from src.ui.main_window import MainWindow
from src.common.profiles import load_profile
from src.common.testing import Mode, SCENARIOS


def create_preview(assets_dir: Path = ASSETS_DIR, profile=None) -> MainWindow:
    """Match the gallery factory signature; use demo data only."""
    temporary = tempfile.TemporaryDirectory(prefix="a45_preview_")
    window = MainWindow("admin (demo)", profile=profile, storage_dir=temporary.name, assets_dir=assets_dir)
    window._preview_temporary = temporary

    def cleanup():
        if window.backend.closed and not window.backend.store.busy:
            temporary.cleanup()

    window.closed.connect(cleanup)
    window.backend.store.idle.connect(cleanup)
    return window


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--width", type=int, default=1560)
    parser.add_argument("--height", type=int, default=940)
    parser.add_argument("--state", choices=("idle", "running", "paused", "finished", "stale", "manual", "channel", "step",
                                            "monitor"),
                        default="idle",
                        help="manual = P01 tới hộp thoại nhập tần số; channel = trang Kiểm tra kênh (đặt vài đầu ra, "
                             "đọc một kênh ADC); step = chạy từng bước, chụp cửa sổ bước đang giữ; các trạng thái khác tự bỏ qua nhập tay")
    parser.add_argument("--scenario", choices=SCENARIOS, default="normal")
    parser.add_argument("--page", choices=("overview", "history", "print", "settings"),
                        help="Chụp trang khác sau khi đạt trạng thái (print: mở biên bản PDF mới nhất)")
    parser.add_argument("--connection", choices=('mock', 'rtu'), default='mock',
                        help='Preview lựa chọn kết nối; không tự mở COM')
    parser.add_argument("--connection-details", action='store_true', help='Preview/chụp hộp thoại serial')
    args = parser.parse_args()
    if args.connection != 'mock' and args.state != 'idle':
        parser.error('Preview kết nối thật chỉ dùng --state idle; không tự chạy phần cứng.')
    app = QApplication(sys.argv)
    apply_theme(app)
    window = create_preview(profile=load_profile(args.profile) if args.profile else None)
    window.resize(args.width, args.height)
    window.show()
    window.connection_bar.adapter.setCurrentIndex(window.connection_bar.adapter.findData(args.connection))
    if args.connection_details:
        window.connection_bar._show_details()
    backend = window.backend
    backend.configure(scenario=args.scenario)
    timer = QTimer(window)
    elapsed = 0
    started = False

    if args.state != "manual":
        # Demo operator: leave manual entries empty (nominal value recorded).
        backend.manual_input_changed.connect(
            lambda: backend.manual_request and QTimer.singleShot(300, lambda: backend.submit_manual({})))

    def capture():
        nonlocal elapsed, started
        elapsed += 100
        ready = False
        if args.state == "channel" and backend.connection == "Sẵn sàng · MÔ PHỎNG":
            # Channel check page: safe state, a supply, a pin level, a DAC pin, one ADC read.
            if not started:
                window._navigate(window.check_page_index)
                started = backend.check_start()
            elif backend.check_ready:
                plan = [('dc_27v', 1), ('set_12', 5), ('set_22', 1.5)]
                done = backend.check_state() or {}
                todo = [(s, v) for s, v in plan if s not in done]
                if todo:
                    backend.check_set(*todo[0])
                elif backend.check_reading is None:
                    backend.check_read(window.channel_check.input_combo.currentData())
            ready = backend.check_reading is not None and backend.check_ready
        elif args.state == "monitor" and backend.connection == "Sẵn sàng · MÔ PHỎNG":
            # Self-test PASS (Sẵn sàng lit, pulse shown), then manual P01 PASS (AC held and shown).
            if not started:
                backend.configure(mode=Mode.SELF, serial_number="", time_scale=60.0)
                started = backend.start()
            elif not backend.busy and backend.mode == Mode.SELF and backend.self_test_passed:
                backend.new_session()
                backend.configure(mode=Mode.MANUAL, serial_number="DEMO-1101K-001", time_scale=60.0)
                window.serial_edit.setText(backend.serial_number)
                backend.select_test(backend.tests[0]['id'])
                window._follow()
                backend.start()
            ready = not backend.busy and bool(backend.power_established)
        elif args.state != "idle" and not started and backend.connection == "Sẵn sàng · MÔ PHỎNG":
            # P03–P24 need the supplies of P01/P02: previews run from P01.
            backend.set_step_mode(args.state == "step")
            backend.configure(mode=Mode.MANUAL if args.state in ("manual", "step") else Mode.AUTO,
                              serial_number="DEMO-1101K-001",
                              time_scale=60.0 if args.state in ("manual", "paused") else 10.0)
            window.serial_edit.setText(backend.serial_number)
            backend.select_test(backend.tests[0]['id'])
            window._follow()
            backend.start()
            started = True
        ready = (ready if args.state in ("channel", "monitor") else False) or (args.state == "idle" and elapsed >= 500)
        ready |= args.state == "manual" and window._manual_dialog is not None and window._manual_dialog.isVisible()
        ready |= args.state == "running" and started and backend.busy and bool(backend.samples)
        ready |= args.state == "finished" and started and not backend.busy
        ready |= args.state == "step" and backend.step_holding
        if args.state == "paused" and started and backend.phase == "settling" and len(backend.session["attempts"]) >= 5:
            backend.pause()
        ready |= args.state == "paused" and backend.paused
        if args.state == "stale" and started and elapsed >= 1300:
            backend.disconnect_device()
            ready = True
        if args.capture and (ready or elapsed > 60000):
            timer.stop()
            args.capture.parent.mkdir(parents=True, exist_ok=True)
            app.processEvents()
            if args.page:
                window._navigate({'overview': 2, 'history': 3, 'print': 4, 'settings': 1}[args.page])
                if args.page == 'print' and window.print_page.list.count():
                    window.print_page.list.setCurrentRow(0)
                window.pages.finish_transition()
                for _ in range(5):
                    app.processEvents()
            target = window.connection_bar.details if args.connection_details else window
            if args.state == "manual" and window._manual_dialog is not None:
                target = window._manual_dialog
            if not target.grab().save(str(args.capture)):
                raise RuntimeError("Không lưu được ảnh preview")
            print(f"Captured {args.capture}; state={backend.phase}".encode('ascii', 'backslashreplace').decode('ascii'))
            window.close()

    if args.state != "idle":
        backend.connect_device()
    if args.capture or args.state != "idle":
        timer.timeout.connect(capture)
        timer.start(100)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
