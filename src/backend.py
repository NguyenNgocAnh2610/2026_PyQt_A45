"""Single source of truth and asynchronous, profile-driven test runner."""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
import time
import uuid
import math
import random

from PySide6.QtCore import QObject, QTimer, Signal, QStandardPaths, QCoreApplication
from pathlib import Path

from src.common.models import SignalModel
from src.common.profiles import (load_profile, specification_issues, stm32_unsupported, stm32_unverified,
                                 validate_profile)
from src.common.testing import (Mode, Sample, OPERATION_TIMEOUT_MS, SCENARIOS,
                                READY_SIMULATION, READY_REAL, READY_STATES)
from src.common.config import SERIAL_BAUDRATES
from src.common.serial import SerialSettings
from src.common.stm32 import Stm32RegisterBanks
from src.protocol import stm32_write_words, decode_stm32, register_words
from src.device import Device
from src.storage import SessionStore, delete_session_file, write_session


ABSENT_NOISE_RATIO = 0.25  # Small jitter (≤ 25% of tolerance) for installed=False channels.


def absent_value(check, definition=None, rng=None):
    """Nominal value with small random jitter strictly inside ``[nominal - tolerance, nominal + tolerance]``.

    Used when a ``Meter`` or ``Adc`` is declared ``installed=False`` so repeated
    measurements vary across tests while remaining inside the allowed band.
    Non-numeric checks, zero/missing tolerances, and missing nominals stay exact.
    """
    nominal, tolerance = check.get("nominal"), check.get("tolerance")
    if (nominal is None or tolerance is None
            or isinstance(nominal, bool) or isinstance(tolerance, bool)
            or not (math.isfinite(nominal) and math.isfinite(tolerance))
            or tolerance <= 0
            or (definition or {}).get("kind", "number") != "number"):
        return nominal
    span = tolerance * ABSENT_NOISE_RATIO
    decimals = max(0, int((definition or {}).get("decimals", 2)))
    while decimals < 6 and 0.5 * (10 ** -decimals) >= span:
        decimals += 1
    gen = rng if rng is not None else random
    value = round(nominal + gen.uniform(-span, span), decimals)
    if value == 0:
        value = 0.0  # Avoid -0.0 in logs/reports.
    checked = abs(value) if check.get("absolute") else value
    lower, upper = nominal - tolerance, nominal + tolerance
    if not (lower <= checked <= upper or math.isclose(checked, lower, rel_tol=0, abs_tol=1e-10)
            or math.isclose(checked, upper, rel_tol=0, abs_tol=1e-10)):
        return nominal
    return value


def evaluate(check, sample, now, stale_ms):
    """Pure verdict calculation, independent of protocol and Widgets.

    ``quality == "default"``: the nominal value was recorded instead of a
    measurement (manual entry left empty or never asked, meter not fitted); it
    is judged like a value, the caller marks the session "chưa đo".
    ``absolute`` compares |value|.
    """
    if sample is None or sample.quality not in ("valid", "default") or (now - sample.timestamp) * 1000 > stale_ms:
        return "ERROR", "Mẫu thiếu, lỗi hoặc hết hạn"
    nominal, tolerance = check.get("nominal"), check.get("tolerance")
    if nominal is None or tolerance is None:
        return "Chưa đánh giá", "Tiêu chuẩn chưa đủ giá trị/dung sai"
    value = abs(sample.value) if check.get("absolute") else sample.value
    lower, upper = nominal - tolerance, nominal + tolerance
    inside = lower <= value <= upper or math.isclose(value, lower, rel_tol=0, abs_tol=1e-10) or math.isclose(value, upper, rel_tol=0, abs_tol=1e-10)
    return ("PASS", "Trong giới hạn") if inside else ("FAIL", "Ngoài giới hạn")


CHECK_POLL_S = 1.0  # Channel check page: period of the continuous read.


def utc_now():
    return datetime.now(timezone.utc).isoformat()


class Backend(QObject):
    changed = Signal()
    samples_changed = Signal()
    monitor_changed = Signal()
    shutdown_ready = Signal()
    stm32_changed = Signal()
    # Emitted when manual_request appears or disappears (operator entry).
    manual_input_changed = Signal()

    def __init__(self, profile=None, username="demo", storage_dir=None, parent=None):
        super().__init__(parent)
        self.profile = profile or load_profile()
        validate_profile(self.profile)
        self.username = username
        self.device = Device(self.profile, self)
        folder = storage_dir or Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)) / "sessions" / "simulation"
        # Store outlives a gallery widget until pending checkpoints finish.
        self.store = SessionStore(folder, QCoreApplication.instance())
        self.store.changed.connect(self._save_changed)
        self.store.idle.connect(self._store_idle)
        self.store.recovered.connect(self._recovery_finished)
        # Signals the hardware cannot provide (status 'unsupported') get no card.
        io = self.device.io_map
        unsupported = {sid for table in (io.inputs, io.outputs) for sid, entry in table.items()
                       if entry.get('status') == 'unsupported'}
        pinned = [sid for sid in self.profile.system.get('status_signals', {}).values() if sid not in unsupported]
        self.signal_model = SignalModel(self.profile.signals, self, pinned)
        self.signal_model.hidden = unsupported
        self.definitions = {s["id"]: s for s in self.profile.signals}
        self.samples = {}
        # Last evaluated value per measured signal, kept for display after the
        # test ends (any mode). Cleared only by a new measurement of
        # that signal or a new session; never used for verdicts.
        self.measurement_history = {}
        self.signal_model.history = self.measurement_history
        self.pause_requested = False
        self.connection = "Chưa kết nối"
        # Link of the runner: 'mock' = virtual COM port (simulation), 'rtu' = real COM port.
        self.connection_adapter = 'mock'
        self.serial_state = 'disconnected'
        self.serial_settings = None
        self.serial_result = None
        self.serial_read_pending = False
        self.cpu_map = self.device.cpu_map
        self.stm32 = Stm32RegisterBanks(self.cpu_map)
        self.cpu_slave = self.device.io_map.slave
        self.stm32_pending = False
        # A periodic read issued by an auto-read box: the UI keeps its controls
        # enabled.
        self.stm32_background = False
        self.device.stm32_completed.connect(self._stm32_completed)
        self.bench_token = None
        # Supplies held between tests: IDs of 'establish' tests (P01, P02…)
        # whose PASS left their supplies on; cleared when everything is
        # switched off or the output state becomes unknown.
        self.power_established = set()
        self._finish_full = True  # The pending finish writes the FULL safe state.
        self._after_poweroff = None  # Callback once a stand-alone power-off completes.
        # Pending operator entry (e.g. frequency read on an oscilloscope).
        self.manual_request = None
        self._manual_frozen = (0.0, {})  # (capture time, bench samples) of the waiting step.
        # Channel check page (check_*): outputs set by name, one input read at a time.
        self.check_active = False
        self.check_op = None  # Action in flight: check_start/check_set/check_read/check_safe/check_end.
        self.check_poll = None  # Input read about every CHECK_POLL_S.
        self._check_next = 0.0
        self.check_deadline = 0.0
        self.check_reading = None  # Last read: {sid, value, raw, simulation, clock}.
        self.check_writes = []  # DO writes of the last completed action.
        self.check_message = ''
        self._check_read_sid = None
        self._check_then = None
        # Step mode: hold after every judged step (operator option; step_run =
        # the option of the current run).
        self.step_mode = False
        self.step_run = False
        self._step_skipped = {}
        self.last_measure_raw = {}  # Raw words of the last runner measurement.
        self.device.bench_completed.connect(self._bench_completed)
        self.device.stm32_snapshot.connect(self._stm32_snapshot)
        self.serial_detail = ''
        self.device.serial_connection.status_changed.connect(self._serial_status)
        self.device.serial_connection.read_finished.connect(self._serial_read_finished)
        self.device.virtual_connection.status_changed.connect(self._virtual_status)
        for link, simulation in ((self.device.serial_connection, False), (self.device.virtual_connection, True)):
            link.frame_logged.connect(lambda direction, raw, sim=simulation: self._frame_logged(sim, direction, raw))
        # PC's own RS485 meter bus (hardware.meter_bus): second COM port.
        self.meter_port = None
        self.meter_baudrate = None  # Baud actually used to open the meter COM port.
        self.meter_state = 'disconnected'
        self.meter_detail = ''
        self.meter_frames = {}  # Last TX/RX on the meter bus (real or virtual).
        self.device.meter_connection.status_changed.connect(self._meter_status)
        for link in (self.device.meter_connection, self.device.meter_virtual_connection):
            link.frame_logged.connect(self._meter_frame_logged)
        self.mode = Mode.AUTO
        self.selected_id = self.profile.tests[0]["id"]
        self.serial_number = ""
        self.time_scale = 1.0
        self.epoch = 0
        self.session = None
        self.queue = []
        self.attempt = None
        self.test = None
        self.step_index = 0
        self.phase = "idle"
        self.token = None
        self.confirmed = None
        self.deadline = 0.0
        self.wait_until = 0.0
        self.capture_after = 0.0
        self.message = "Chưa kết nối giá thử"
        self.stopping = False
        self.shutdown_requested = False
        self.closed = False
        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(50)
        self._tick_timer.timeout.connect(self._tick)
        self._tick_timer.start()
        self.recovered = []
        self.store.scan()
        # "Quan sát tín hiệu": waveforms the bench drives (hardware.py monitors),
        # drawn from their declaration once the test that switches them on
        # PASSed (``after``); never a measurement.
        self.monitor_channels = deepcopy(self.profile.system.get('monitor_channels', []))
        # Last self-test session (Mode SELF) PASSed on this connection: the
        # "ready" status card lights up and 'self_test' monitors are shown.
        self.self_test_passed = False

    def monitor_active(self, channel):
        """True when the waveform of ``channel`` is present on the bench: its
        ``after`` test PASSed and still holds its supplies, or 'self_test' and
        the last self-test PASSed (cleared on disconnect)."""
        after = channel.get('after')
        if after == 'self_test':
            return self.self_test_passed and self.link_open
        return after in self.power_established

    def _set_self_test(self, passed):
        self.self_test_passed = passed
        ready = self.profile.system.get('status_signals', {}).get('ready')
        overrides = {ready: 1} if passed and ready and ready not in self.signal_model.hidden else {}
        if overrides != self.signal_model.overrides:
            self.signal_model.overrides = overrides
            self.signal_model.refresh(self.samples)
        self.monitor_changed.emit()

    def _recovery_finished(self, ids):
        self.recovered = ids
        self.changed.emit()

    @property
    def busy(self):
        return self.phase != "idle"

    @property
    def tests(self):
        return self.profile.diagnostics if self.mode == Mode.SELF else self.profile.tests

    @property
    def paused(self):
        return self.phase == "paused"

    @property
    def can_pause(self):
        return (self.busy and not self.paused and not self.stopping and not self.pause_requested
                and not self.closed and not self.shutdown_requested)

    @property
    def scenarios(self):
        return SCENARIOS

    @property
    def real_hardware(self):
        """The runner talks to the real CPU (verified real COM connection)."""
        return self.connection == READY_REAL or (self.session is not None and not self.session.get("simulation", True)
                                                 and self.busy)

    @property
    def run_simulation(self):
        return self.connection_adapter == 'mock'

    @property
    def effective_time_scale(self):
        # Waits are never shortened on real hardware (AGENTS.md).
        return self.time_scale if self.run_simulation else 1.0

    def real_run_blockers(self, tests=None):
        """Why the selected tests may not run on the real bench (empty = allowed).

        Self-tests only write the safe state and are always allowed. Other
        tests need every mapping they use 'verified' in hardware.py.
        """
        tests = tests if tests is not None else self._selected_tests()
        blockers = []
        if self.uses_meters(tests) and self.meter_state != 'open':
            blockers.append('Chưa mở COM mô-đun đo RS485 (bài có số đo từ mô-đun)')
        if self.mode == Mode.SELF:
            return blockers
        for test in tests:
            pending = stm32_unverified(self.profile, test)
            if pending:
                blockers.append(f"{test['id']}: ánh xạ chưa đo kiểm ({', '.join(pending[:6])}"
                                + (f" … +{len(pending) - 6}" if len(pending) > 6 else "") + ")")
        return blockers

    @property
    def has_meter_bus(self):
        return bool(self.profile.hardware.get('meter_bus'))

    @property
    def force_absent(self):
        """RTU-only override: treat every Meter and Adc as ``installed=False``."""
        return bool(self.device.io_map.force_absent)

    def set_force_absent(self, enabled):
        """Toggle the RTU-only ``installed=False`` override for all Meter/Adc inputs.

        Never applies in simulation mode; when enabled, takes precedence over
        ``installed`` declared in ``hardware.py``.
        """
        enabled = bool(enabled)
        if enabled and self.connection_adapter == 'mock' and self.link_open:
            return False
        if self.device.io_map.force_absent == enabled:
            return True
        self.device.io_map.force_absent = enabled
        self.changed.emit()
        return True

    def uses_meters(self, tests):
        """True when a test reads a fitted meter of the PC's RS485 bus
        (meters declared ``installed=False`` are never read)."""
        io = self.device.io_map
        return any(io.inputs.get(c['signal'], {}).get('kind') in ('meter', 'meter_link')
                   and not io.meter_absent(c['signal'])
                   for test in tests for step in test['steps'] for c in step['checks'])

    def _meter_status(self, state, detail):
        self.meter_state = state
        port = self.meter_port or ''
        self.meter_detail = {'open': f'COM mô-đun đo {port} đã mở', 'connecting': f'Đang mở {port}…',
                             'error': f'COM mô-đun đo lỗi: {detail}'}.get(state, 'COM mô-đun đo chưa mở')
        self.changed.emit()

    def _meter_frame_logged(self, direction, raw):
        if direction == 'TX':
            self.meter_frames['pending'] = bytes(raw)
        else:
            self.meter_frames.update(TX=self.meter_frames.pop('pending', b''), RX=bytes(raw))

    def _selected_tests(self):
        return [t for t in self.tests if self.mode != Mode.MANUAL or t["id"] == self.selected_id]

    # ---- Supplies held between tests (hardware.stm32_io.hold_registers) ------

    @property
    def power_tests(self):
        """Tests that switch the held supplies on (``power: establish``)."""
        return [t['id'] for t in self.profile.tests if t.get('power') == 'establish']

    @property
    def power_ready(self):
        """Every 'establish' test PASSed and its supplies are still held."""
        tests = self.power_tests
        return bool(tests) and set(tests) <= self.power_established

    def outputs_may_be_powered(self):
        """The runner wrote outputs and a held supply is on or unknown."""
        io = self.device.io_map
        return (self.device.bench_written
                and (bool(self.power_established) or io.held(self.device.bench_image)))

    @property
    def power_status(self):
        """[(label, state)] of the held supply outputs: BẬT / TẮT / Chưa biết
        (state = last words the CPU ACKed; never a measured confirmation)."""
        io = self.device.io_map
        if not io.hold_addresses:
            return []
        image = self.device.bench_image
        rows = []
        for sid, entry in io.outputs.items():
            if entry.get('kind') != 'bit' or io.address(entry['register']) not in io.hold_addresses:
                continue
            address = io.address(entry['register'])
            if address not in image:
                state = 'Chưa biết'
            else:
                state = 'BẬT' if all(image[address] >> b & 1 for b in io.bits(entry)) else 'TẮT'
            rows.append((self.definitions[sid]['label'], state))
        return rows

    @property
    def link_open(self):
        if self.connection_adapter == 'mock':
            return self.device.virtual_connection.state == 'open'
        return self.serial_state == 'open' and self.connection_adapter == 'rtu'

    @property
    def can_power_off(self):
        return (not self.busy and not self.closed and self.bench_token is None
                and not self.stm32_pending and self.link_open)

    def power_off(self, then=None):
        """Write the FULL safe state (supplies off) outside a run. ``then`` is
        called when it completed (ok or not), e.g. disconnect / close."""
        if not self.can_power_off:
            self.message = 'Chưa ngắt nguồn được: cần kết nối đang mở và không có giao dịch đang chạy.'
            self.changed.emit()
            return False
        self._after_poweroff = then
        self.bench_token = str(uuid.uuid4())
        try:
            self.device.bench_finish(self.bench_token, [], self.run_simulation, full=True, operation='poweroff')
        except ValueError as error:
            self.bench_token = None
            self._after_poweroff = None
            self.message = f'Không ngắt nguồn được: {error}'
            self.changed.emit()
            return False
        self.message = 'Đang ngắt nguồn: ghi trạng thái an toàn toàn bộ (mọi rơ-le nhả)…'
        self.changed.emit()
        return True

    # ---- Channel check page (Kiểm tra kênh) -----------------------------------
    # The operator sets outputs by signal name and reads one input at a time,
    # through the runner's own Device sequences (bench_prepare / bench_apply /
    # bench_measure / bench_finish): same break-before-make phases, selectors,
    # DAC MUX idle, interlocks, MUX range and BootId/ModeEcho checks. It starts
    # from the full safe state (Mode=1, supplies off) and ends with it again
    # (button, leaving the page, disconnect, closing the app). Outputs stay as
    # set until changed: nothing is switched back automatically between actions.

    @property
    def can_check_start(self):
        return (not self.busy and not self.closed and not self.shutdown_requested and not self.check_active
                and self.connection in READY_STATES and self.bench_token is None and not self.stm32_pending)

    @property
    def check_ready(self):
        """An output change or a read may be sent now."""
        return (self.check_active and self.check_op is None and self.bench_token is None
                and not self.closed and not self.stm32_pending)

    def check_outputs(self):
        """Output descriptors for the page: bit outputs (on/off) and pins
        (open / each ready-made level / DAC range). Unsupported ones carry
        ``reason`` and cannot be set."""
        io = self.device.io_map
        rows = []
        for sid, entry in io.outputs.items():
            definition = self.definitions.get(sid, {})
            row = dict(id=sid, label=definition.get('label', sid), group=definition.get('group', ''),
                       unit=definition.get('unit', ''), kind=entry.get('kind'), status=entry.get('status'),
                       reason=entry.get('reason', ''))
            if entry.get('kind') == 'bit':
                row.update(on=entry['on_value'], register=entry['register'], bits=io.bits(entry))
            elif entry.get('kind') == 'pin':
                row['levels'] = [dict(value=level['value'], source=level['source'],
                                      label=io.sources.get(level['source'], {}).get('label', level['source']),
                                      enable=level.get('enable'))
                                 for level in entry['levels']]
                row['dac'] = ((io.dac['min'], io.dac['max']) if entry.get('dac') is not None and io.dac else None)
            rows.append(row)
        return rows

    def check_inputs(self):
        """Readable input descriptors: CPU ADC channels and RS485 meters."""
        io = self.device.io_map
        rows = []
        for sid, entry in io.inputs.items():
            if entry.get('kind') not in ('adc', 'meter') or entry.get('status') == 'unsupported':
                continue
            definition = self.definitions.get(sid, {})
            row = dict(id=sid, label=definition.get('label', sid), group=definition.get('group', ''),
                       unit=definition.get('unit', ''), kind=entry['kind'], status=entry['status'],
                       scale=entry['scale'], offset=entry.get('offset', 0), signed=entry.get('signed', True))
            if entry['kind'] == 'adc':
                register = io.mux_register_of(entry) if entry.get('mux') is not None else None
                row.update(register=entry['register'], mux_register=register, mux=entry.get('mux'),
                           mux_bank=entry.get('mux_bank', 0),
                           mux_word=io.mux_word(entry) if register else None)
            else:
                row.update(address=entry['address'], register=entry['register'],
                           installed=io.is_installed(sid))
            rows.append(row)
        return rows

    def check_state(self):
        """{output: value} the CPU ACKed (open pins/outputs off are absent),
        or None when the DO state is unknown."""
        io = self.device.io_map
        image = self.device.bench_image
        if not io.image_known(image):
            return None
        return io.inverse(image)

    def check_words(self):
        """[(register, address, word | None)] of the DO words the page drives."""
        io = self.device.io_map
        names = {'Mode', *io.mux_registers}
        if io.dac:
            names.add(io.dac['register'])
        for entry in io.outputs.values():
            names.update(register for register, _ in io.points(entry))
        rows = [(name, io.address(name)) for name in names if name in self.cpu_map.write_names]
        image = self.device.bench_image
        return [(name, address, image.get(address)) for name, address in sorted(rows, key=lambda r: r[1])]

    def check_start(self, confirm_real=False):
        """Enter the check mode: FC03 then the FULL safe state (Mode=1 first,
        every relay open; held supplies are switched off)."""
        if not self.can_check_start:
            self.check_message = ('Chưa vào được Kiểm tra kênh: cần kết nối "Sẵn sàng", không có lượt kiểm tra '
                                  'đang chạy/tạm dừng và không có giao dịch STM32 đang chờ.')
            self.changed.emit()
            return False
        if self.connection == READY_REAL and not confirm_real:
            self.check_message = 'Cần người vận hành xác nhận trước khi điều khiển đầu ra trên mạch thật.'
            self.changed.emit()
            return False
        self.check_active = True
        self.check_poll = None
        self.check_reading = None
        self.check_writes = []
        self.power_established.clear()  # The safe state below switches every supply off.
        ok = self._check_issue('check_start', lambda token: self.device.bench_prepare(
            token, [], self.run_simulation, keep_hold=False, operation='check_start'),
            'Đang đọc CPU và ghi trạng thái an toàn toàn bộ (Mode=1, mọi rơ-le nhả)…')
        if not ok:
            self.check_active = False
        else:
            self.message = 'KIỂM TRA KÊNH · ' + ('COM THẬT' if not self.run_simulation else 'MÔ PHỎNG')
        self.changed.emit()
        return ok

    def check_set(self, sid, value):
        """Set one output; ``None`` opens it (pin open / relay off). A level
        whose source needs an ``enable`` output switches that output on first
        (same write). Interlocks, DAC range and selectors are enforced by
        ``Stm32IoMap.apply``/``phases``: a refused change sends nothing."""
        io = self.device.io_map
        if not self.check_ready:
            self.check_message = 'Chờ thao tác trước xong (hoặc vào chế độ kiểm tra kênh trước).'
            self.changed.emit()
            return False
        entry = io.outputs.get(sid)
        if entry is None or entry.get('status') == 'unsupported':
            self.check_message = f'{sid}: ' + (entry or {}).get('reason', 'không có ánh xạ đầu ra.')
            self.changed.emit()
            return False
        actions = []
        if value is not None and entry['kind'] == 'pin':
            level = next((p for p in entry['levels'] if math.isclose(p['value'], value, abs_tol=1e-9)), None)
            need = level.get('enable') if level else None
            if need and not io.output_on(self.device.bench_image, need):
                actions.append({'signal': need, 'value': io.outputs[need]['on_value']})
        actions.append({'signal': sid, 'value': value})
        if self.connection == READY_REAL:
            pending = io.verification(actions=actions)
            if pending:
                self.check_message = ('Trên mạch thật chỉ điều khiển ánh xạ đã "verified": '
                                      + ', '.join(pending) + '.')
                self.changed.emit()
                return False
        label = self.definitions.get(sid, {}).get('label', sid)
        shown = 'Hở / TẮT' if value is None else f'{value:g}'
        extra = f' (bật {actions[0]["signal"]} trước)' if len(actions) > 1 else ''
        return self._check_issue('check_set', lambda token: self.device.bench_apply(
            token, actions, self.run_simulation, operation='check_set'), f'Đang ghi {label} = {shown}{extra}…')

    def check_read(self, sid):
        """Read one input once: an ADC channel (its MUX selected, the others
        idle, then FC03) or one RS485 meter (also when declared
        ``installed=False``). The result keeps the raw word."""
        io = self.device.io_map
        if not self.check_ready:
            self.check_message = 'Chờ thao tác trước xong (hoặc vào chế độ kiểm tra kênh trước).'
            self.changed.emit()
            return False
        entry = io.inputs.get(sid) or {}
        kind = entry.get('kind')
        reason = None
        if kind not in ('adc', 'meter') or entry.get('status') == 'unsupported':
            reason = f'{sid}: không phải kênh ADC/mô-đun đo đọc được.'
        elif kind == 'adc' and not io.image_known(self.device.bench_image):
            reason = 'Trạng thái DO chưa xác định: bấm "Về an toàn" trước khi đọc kênh ADC.'
        elif kind == 'meter' and not self.run_simulation and self.meter_state != 'open':
            reason = 'Chưa mở COM mô-đun đo RS485 (chọn "COM đo" trên thanh kết nối).'
        elif self.connection == READY_REAL and io.verification(signals=[sid]):
            reason = 'Trên mạch thật chỉ đọc kênh đã "verified": ' + ', '.join(io.verification(signals=[sid])) + '.'
        if reason:
            self.check_message = reason
            self.changed.emit()
            return False
        self._check_read_sid = sid
        label = self.definitions.get(sid, {}).get('label', sid)
        return self._check_issue('check_read', lambda token: self.device.bench_measure(
            token, [sid], self.run_simulation, {'rounds': 1}, operation='check_read'), f'Đang đọc {label}…')

    def check_set_poll(self, sid):
        """Read ``sid`` about every CHECK_POLL_S seconds (None = stop)."""
        self.check_poll = sid if self.check_active else None
        self._check_next = 0.0
        self.changed.emit()

    def check_safe(self):
        """FULL safe state now (every relay open, DAC 0, MUX idle, supplies
        off). Allowed while another action is in flight: it replaces it (a
        transaction already on the wire completes first)."""
        if not self.check_active or self.closed:
            return False
        self.check_poll = None
        return self._check_issue('check_safe', lambda token: self.device.bench_finish(
            token, [], self.run_simulation, full=True, operation='check_safe'),
            'Đang ghi trạng thái an toàn toàn bộ…')

    def check_end(self, then=None):
        """Leave the check mode with the FULL safe state written (when the
        link is open); ``then`` runs afterwards (ok or not)."""
        if not self.check_active:
            if then is not None:
                then()
            return True
        self.check_poll = None
        self._check_then = then
        if self.link_open and not self.closed and self._check_issue(
                'check_end', lambda token: self.device.bench_finish(
                    token, [], self.run_simulation, full=True, operation='check_end'),
                'Kết thúc kiểm tra kênh: ghi trạng thái an toàn toàn bộ…'):
            return True
        self.device.cancel_bench()
        self.bench_token = None
        self.check_op = None
        if self.device.bench_written:
            self.check_message = ('Kết thúc kiểm tra kênh mà không ghi được trạng thái an toàn: trạng thái đầu ra '
                                  'chưa biết; ngắt nguồn bằng tay nếu cần.')
        self._check_finished()
        return True

    def _check_issue(self, operation, call, text):
        token = str(uuid.uuid4())
        self.bench_token = token
        try:
            budget = call(token)
        except ValueError as error:
            self.bench_token = None
            self.check_message = f'Không gửi: {error}'
            self.changed.emit()
            return False
        self.check_op = operation
        self.check_deadline = time.monotonic() + OPERATION_TIMEOUT_MS / 1000 + budget
        self.check_message = text
        self.changed.emit()
        return True

    def _check_completed(self, operation, result, error):
        self.check_op = None
        if operation == 'check_end':
            self.power_established.clear()
            self.check_message = (f'Kết thúc kiểm tra kênh nhưng không ghi được trạng thái an toàn: {error} · '
                                  'Trạng thái đầu ra chưa biết; ngắt nguồn bằng tay nếu cần.' if error else
                                  'Đã kết thúc kiểm tra kênh: CPU đã nhận trạng thái an toàn toàn bộ (ACK).')
            self._check_finished()
            return
        if error:
            self.check_poll = None
            self.power_established.clear()
            self.check_message = (f'Lỗi: {error} · Không tự gửi lại. Trạng thái đầu ra có thể chưa biết: bấm '
                                  '"Về an toàn" (hoặc ngắt nguồn bằng tay).')
            self.changed.emit()
            return
        self.check_writes = list(result['writes'])
        clock = datetime.now().strftime('%H:%M:%S')
        if operation == 'check_read':
            sid = self._check_read_sid
            raw = result['raw'].get(sid)
            self.check_reading = dict(sid=sid, value=result['values'].get(sid), raw=raw,
                                      simulation=result['simulation'], clock=clock)
            self.check_message = f'Đã đọc lúc {clock}.'
            if self.check_poll == sid:
                self._check_next = time.monotonic() + CHECK_POLL_S
        elif operation == 'check_start':
            self.check_message = ('Đã vào chế độ kiểm tra kênh: CPU đã nhận trạng thái an toàn toàn bộ (ACK). '
                                  'Đầu ra giữ nguyên như đặt cho tới khi đổi, "Về an toàn" hoặc kết thúc.')
        elif operation == 'check_safe':
            self.check_message = f'Đã về trạng thái an toàn toàn bộ lúc {clock} (ACK).'
        else:
            words = ', '.join(f'[{w["address"]}]=' + ' '.join(f'0x{v:04X}' for v in w['values'])
                              for w in result['writes'])
            self.check_message = (f'CPU đã nhận lệnh lúc {clock} (ACK; đầu ra kiểm bằng đo)'
                                  + (f' · ghi {words}' if words else ' · không cần ghi gì (đã đúng trạng thái)'))
        self.changed.emit()

    def _check_finished(self):
        self.check_active = False
        self.check_poll = None
        self.check_op = None
        self.message = 'Đã kết thúc kiểm tra kênh.'
        callback, self._check_then = self._check_then, None
        self.changed.emit()
        if callback is not None:
            callback()

    def _check_tick(self, now):
        if self.check_op is not None and now > self.check_deadline:
            operation = self.check_op
            self.device.cancel_bench()
            self.bench_token = None
            self._check_completed(operation, None, 'Hết thời hạn chờ CPU/mô-đun trả lời')
            return
        if self.check_poll and self.check_ready and now >= self._check_next:
            if not self.check_read(self.check_poll):
                self.check_poll = None
                self.changed.emit()

    def request_disconnect(self):
        """Disconnect; outputs that may be powered are switched off first (CB-16)."""
        if self.check_active:
            self.check_end(then=self.disconnect_device)  # Full safe state, then disconnect.
        elif self.paused and self.outputs_may_be_powered() and self.link_open:
            self.stop(then=self.disconnect_device)  # Supplies off, then the session ends.
        elif not self.busy and self.outputs_may_be_powered() and self.can_power_off:
            self.power_off(then=self.disconnect_device)
        else:
            self.disconnect_device()

    @property
    def can_start(self):
        if (self.busy or self.closed or self.shutdown_requested or self.check_active
                or self.connection not in READY_STATES):
            return False
        # Readiness = the CPU answered FC03 on connect; each test starts with a
        # fresh FC03 and every read checks BootId/ModeEcho.
        return self.bench_token is None

    @property
    def progress(self):
        if not self.session or not self.session["planned"]:
            return 0
        return round(100 * self.session["processed"] / len(self.session["planned"]))

    def _save_changed(self, _):
        self.changed.emit()

    def _store_idle(self):
        if self.shutdown_requested and not self.busy:
            self._close()

    def configure(self, mode=None, serial_number=None, time_scale=None, scenario=None):
        if self.busy:
            return False
        if mode is not None:
            mode = Mode(mode)
            if mode != self.mode and self.session:
                self.message = "Tạo phiên mới trước khi đổi chế độ."
                self.changed.emit()
                return False
            self.mode = mode
        if serial_number is not None:
            if self.session and serial_number != self.serial_number:
                return False
            self.serial_number = serial_number.strip()
        if time_scale is not None:
            if time_scale not in (1.0, 10.0, 60.0):
                raise ValueError("Hệ số thời gian mô phỏng không hợp lệ")
            if self.session and time_scale != self.time_scale:
                return False
            self.time_scale = time_scale
        if scenario is not None:
            if scenario not in self.scenarios:
                raise ValueError("Kịch bản không hỗ trợ")
            self.device.scenario = scenario
        self.changed.emit()
        return True

    def connect_device(self):
        if self.busy or self.closed or self.shutdown_requested:
            return
        if self.check_active:
            self.message = 'Kết thúc kiểm tra kênh (hoặc Ngắt kết nối) trước khi kết nối lại.'
            self.changed.emit()
            return
        self.disconnect_device()
        self.connection_adapter = 'mock'
        self.device.io_map.force_absent = False
        self.epoch += 1
        self.connection = "Đang xác minh mô phỏng"
        if self.stm32_pending:
            self.connection = "Chưa kết nối"
            self.message = "Chờ giao dịch STM32 chẩn đoán kết thúc rồi kết nối lại."
        else:
            # Same Modbus RTU path as a real COM port, on the virtual port.
            self.bench_token = str(uuid.uuid4())
            self.message = "Mở COM ảo, gửi FC03 tới STM32 giả lập…"
            self.device.bench_connect(self.bench_token)
        self.changed.emit()

    def connect_serial(self, settings, meter_port=None, meter_baudrate=None):
        """Open the CPU COM port; ``meter_port`` also opens the PC's RS485
        meter bus when the bench has one. ``meter_baudrate`` (operator choice)
        overrides ``hardware.meter_bus.baudrate``; parity/stop bits/timeout
        always come from ``hardware.meter_bus``."""
        if self.busy or self.closed or self.shutdown_requested:
            return False
        if self.check_active:
            raise ValueError('Kết thúc kiểm tra kênh (hoặc Ngắt kết nối) trước khi kết nối lại.')
        if not isinstance(settings, SerialSettings):
            raise ValueError('Cấu hình serial không hợp lệ.')
        if meter_port and meter_port == settings.port:
            raise ValueError('COM mô-đun đo phải khác COM của CPU.')
        if meter_baudrate is not None and meter_baudrate not in SERIAL_BAUDRATES:
            raise ValueError(f'Baud mô-đun đo {meter_baudrate} không hợp lệ.')
        self.disconnect_device()
        self.connection_adapter = settings.adapter
        self.serial_settings = settings
        self.device.open_serial(settings)
        if meter_port and self.has_meter_bus:
            self.meter_port = meter_port
            self.meter_baudrate = self.device.meter_settings(meter_port, baudrate=meter_baudrate).baudrate
            self.device.open_meter(meter_port, meter_baudrate)
        return True

    def _serial_status(self, state, detail):
        self.serial_state = state
        self.serial_detail = detail
        self.serial_result = None
        self.serial_read_pending = False
        self.stm32_background = False
        if state != 'open':
            if self.stm32.source and not self.stm32.source[0]:
                self.stm32.invalidate()
                self.stm32.message = detail or 'COM đã đóng; dữ liệu STM32 không còn hiệu lực.'
                self.stm32_changed.emit()
        if self.connection_adapter == 'mock':
            return
        if state == 'open':
            self.connection = f'Đã mở {self.serial_settings.port}'
            self.serial_detail = (f'{self.serial_settings.baudrate} baud · {self.serial_settings.framing}. '
                                  'Cổng đã mở; chưa xác minh phản hồi thiết bị.')
            if not self.stm32_pending and self.bench_token is None and not self.busy:
                # FC03 only (writes nothing): proves the CPU slave answers.
                self.connection = "Đang xác minh STM32 thật"
                self.serial_detail += f" Đang đọc FC03 tới slave {self.device.io_map.slave}…"
                self.bench_token = str(uuid.uuid4())
                try:
                    self.device.bench_connect(self.bench_token, simulation=False)
                except ValueError as error:
                    self.bench_token = None
                    self.connection = f'Đã mở {self.serial_settings.port}'
                    self.serial_detail = str(error)
        elif state == 'connecting':
            self.connection = 'Đang mở COM…'
        elif state == 'error':
            if not self.connection.startswith('Không có phản hồi STM32'):
                self.connection = 'Lỗi kết nối COM'  # Keep the more specific verify failure.
            self._invalidate()
        else:
            self.connection = 'Chưa kết nối'
            self._invalidate()
        self.message = self.serial_detail or self.connection
        self.changed.emit()

    def _virtual_status(self, state, detail):
        """The virtual COM port closed by itself (timeout / unplug), like a real port."""
        if state not in ('error', 'disconnected'):
            return
        if self.stm32.source and self.stm32.source[0]:
            self.stm32.invalidate()
            self.stm32.message = detail or 'COM ảo đã đóng; dữ liệu STM32 không còn hiệu lực.'
            self.stm32_changed.emit()
        if (state == 'error' and self.connection_adapter == 'mock'
                and self.connection in ("Sẵn sàng · MÔ PHỎNG", "Đang xác minh mô phỏng")):
            self.connection = "Mất kết nối COM ảo · cần kết nối lại"
            self.message = detail
            self._invalidate()
            self.changed.emit()

    def _frame_logged(self, simulation, direction, raw):
        """Keep the last complete TX/RX pair; a new request waits in 'pending'
        until its reply, so the dialog never flashes a TX-only line."""
        frames = self.stm32.frames.setdefault(simulation, {})
        if direction == 'TX':
            frames['pending'] = bytes(raw)
        else:
            frames.update(TX=frames.pop('pending', b''), RX=bytes(raw))

    def stage_stm32(self, address, values):
        words = stm32_write_words(address, values, self.cpu_map.write_count)
        self.stm32.mod_buf_to_write[address:address + len(words)] = words
        self.stm32.staged.update(range(address, address + len(words)))
        self.stm32_changed.emit()

    def unstage_stm32(self, address):
        self.stm32.staged.discard(address)
        self.stm32_changed.emit()

    def set_cpu_slave(self, slave):
        """Operator choice of the CPU slave ID (default ``hardware.py`` → slave,
        A45 11), e.g. when the board ID switch differs. Only while no link is
        open and nothing runs; the simulator answers at the same ID."""
        if (self.busy or self.closed or self.check_active or self.bench_token is not None
                or self.serial_state in ('connecting', 'open') or self.link_open):
            return False
        if not isinstance(slave, int) or isinstance(slave, bool) or not 1 <= slave <= 247:
            return False
        if slave != self.device.io_map.slave:
            self.device.io_map.slave = slave
            self.device.stm32_simulator.slave = slave
            self.cpu_slave = slave
            self.stm32.invalidate()
            self.stm32_changed.emit()
            self.changed.emit()
        return True

    def check_cpu_slave(self, slave):
        """Only the CPU is on the PC's bus: every stm32 request goes to its slave ID.

        Sub-boards (RLPW, RLMatrix, RLMUX…) sit on the CPU's own USART1 bus and
        are driven by writing the CPU's registers; the PC never addresses them.
        """
        io = self.device.io_map
        if slave != io.slave:
            boards = ', '.join(f'{board} ID {sid}' for _, board, sid, _ in self.cpu_map.forwards)
            raise ValueError(f'PC chỉ giao tiếp với CPU slave {io.slave} (ô ID CPU, mặc định hardware.py → slave); không gửi tới '
                             f'slave {slave}. Bo con ({boards}) nằm trên bus riêng của CPU: điều khiển bằng thanh ghi '
                             f'của CPU.')

    @property
    def stm32_foreground_busy(self):
        """Busy for operator actions; a background auto-read does not count."""
        return (self.busy or self.closed or self.bench_token is not None
                or (self.serial_read_pending and not self.stm32_background))

    def select_stm32_source(self, simulation, slave):
        source = (bool(simulation), slave)
        if self.stm32_pending and source != self.stm32.source:
            raise ValueError('Chờ giao dịch STM32 kết thúc trước khi đổi nguồn.')
        if source != self.stm32.source:
            self.stm32.source = source
            self.stm32.invalidate()
            self.stm32.message = 'Đã đổi nguồn/Slave ID; cần đọc lại.'
            self.stm32_changed.emit()

    def request_stm32(self, *, simulation=True, slave=None, address=None, count=1, background=False):
        """``slave`` defaults to the profile's CPU slave ID.

        ``background`` marks a periodic auto-read: it leaves the status text
        alone (no "waiting" flicker).
        """
        slave = self.cpu_slave if slave is None else slave
        self.check_cpu_slave(slave)
        if self.busy or self.closed or self.shutdown_requested or self.serial_read_pending:
            raise ValueError('Ứng dụng đang bận hoặc đóng.')
        if self.bench_token is not None:
            raise ValueError('Bộ chạy bài đang dùng STM32 (đang xác minh kết nối).')
        if address is not None and self.check_active:
            raise ValueError('Đang ở chế độ Kiểm tra kênh: đổi đầu ra trên trang đó (hoặc kết thúc kiểm tra kênh '
                             'trước khi ghi thanh ghi trực tiếp).')
        if not simulation and (self.serial_state != 'open' or self.connection_adapter != 'rtu'):
            raise ValueError('Mở COM ở chế độ Modbus RTU trước khi giao tiếp STM32 thật.')
        values = None
        if address is not None:
            if type(count) is not int or count < 1:
                raise ValueError('Số thanh ghi ghi phải lớn hơn 0.')
            limit = self.cpu_map.write_count
            stm32_write_words(address, [0], limit)  # Validate address before slicing.
            values = stm32_write_words(address, self.stm32.mod_buf_to_write[address:address + count], limit)
            if len(values) != count or not set(range(address, address + count)) <= self.stm32.staged:
                raise ValueError('Nhập rõ giá trị cho từng thanh ghi trong vùng gửi; không tự gửi các số 0 mặc định.')
            self.check_safe_write(address, values)
        self.select_stm32_source(simulation, slave)
        self.stm32_pending = self.serial_read_pending = True
        self.stm32_background = bool(background) and values is None
        self.stm32.last_ack = None if values is not None else self.stm32.last_ack
        if not self.stm32_background:
            self.stm32.message = 'Đang chờ phản hồi STM32…'
        try:
            if values is None:
                self.device.read_stm32(slave, simulation)
            else:
                self.device.write_stm32(address, values, slave, simulation)
        except ValueError as error:
            self._stm32_completed('read' if values is None else 'write', None, str(error))
            raise
        self.stm32_changed.emit()
        self.changed.emit()

    def check_safe_write(self, address, values):
        """Refuse writes that the firmware would execute dangerously.

        The RLMUX board indexes Mux_Decoder[32] without a bounds check, so a
        MUX channel outside the configured range would close random relays.
        """
        io = self.device.io_map
        bad = io.bad_mux_channel(address, values)
        if bad:
            word, channel = bad
            raise ValueError(f'MUX = {word} (0x{word:04X}) chọn kênh {channel} ≥ {io.mux_channel_count}: firmware bo MUX '
                             'không kiểm giới hạn và sẽ đóng rơ-le ngẫu nhiên. Không gửi.')

    def _stm32_completed(self, operation, result, error):
        self.stm32_pending = self.serial_read_pending = False
        self.stm32_background = False
        if not error and operation == 'read':
            try:
                words = register_words(result['values'])
                last = self.cpu_map.read_count - 1
                if result['address'] != 1 or len(words) != last:
                    raise ValueError(f'Phản hồi không đủ mảng Modbus_DI 1–{last}.')
                decode_stm32([0] + words, self.cpu_map)
                self.stm32.mod_buf_to_read[:] = [0] + words
                self.stm32.received_at = result['timestamp']
                self.stm32.received_clock = datetime.now().strftime('%H:%M:%S')
                self.stm32.read_valid = True
                self.stm32.message = f'Đã đọc DI 1–{last}; thời điểm lấy mẫu trong MCU chưa xác định.'
            except (ValueError, KeyError, TypeError) as exc:
                error = str(exc)
        elif not error:
            self.stm32.last_ack = deepcopy(result)
            self.stm32.message = 'STM32 đã nhận lệnh ghi (ACK); chưa xác nhận phần cứng thực thi.'
        if error:
            self.stm32.invalidate()
            self.stm32.message = error
        elif operation == 'write':
            # A raw register write changes words the runner believed it knew.
            self.device.bench_image = {}
            self.device.bench_written = True
        self.stm32_changed.emit()
        self.changed.emit()

    def read_serial_registers(self, slave, function, address, count):
        if self.busy or self.closed or self.shutdown_requested:
            raise ValueError('Ứng dụng đang bận hoặc đóng.')
        if self.serial_read_pending:
            raise ValueError('Đang chờ phản hồi giao dịch trước.')
        self.serial_result = None
        self.serial_read_pending = True
        self.serial_detail = 'Đang chờ phản hồi Modbus…'
        try:
            self.device.read_registers(slave, function, address, count)
        except ValueError as error:
            self.serial_read_pending = False
            self.serial_detail = str(error)
            self.changed.emit()
            raise
        self.changed.emit()

    def _serial_read_finished(self, result, error):
        if self.closed or self.connection_adapter != 'rtu':
            return
        self.serial_read_pending = False
        self.serial_result = result if not error else None
        self.serial_detail = error or f"Đã nhận {len(result['values'])} thanh ghi từ slave {result['slave']}."
        self.message = self.serial_detail
        self.changed.emit()

    def available_serial_ports(self):
        from src.communication import available_serial_ports
        return available_serial_ports()

    def disconnect_device(self):
        self._after_poweroff = None
        if self.check_active:
            self.check_active = False  # Link gone: the check mode ends, output state unknown.
            self.check_poll = None
            self.check_op = None
            self._check_then = None
        self.power_established.clear()  # Output state unknown once the link is gone.
        self._set_self_test(False)
        if self.paused:
            # Outputs were already returned to the safe state when pausing.
            self.session["events"].append({"at": utc_now(), "event": "disconnect_while_paused"})
            self._finish_session(aborted=True)
        elif self.busy:
            self._fatal("Ngắt kết nối khi đang chạy")
        self.epoch += 1
        self.device.cancel_bench()
        self.bench_token = None
        self.device.close_serial()
        self.device.close_virtual()
        self.device.close_meter()
        self.device.meter_virtual_connection.close(notify=False)
        self.stm32.invalidate()
        self.stm32.message = 'Đã ngắt; cần đọc lại STM32.'
        self.stm32_changed.emit()
        self.serial_result = None
        self.serial_read_pending = False
        self.stm32_background = False
        self.connection = "Chưa kết nối"
        self._invalidate()
        self.changed.emit()

    def _invalidate(self):
        self._step_skipped = {}
        self.samples = {sid: replace(sample, quality="stale") for sid, sample in self.samples.items()}
        self.signal_model.refresh(self.samples)
        self.samples_changed.emit()

    def select_test(self, tid):
        self.selected_id = tid
        self.changed.emit()

    def new_session(self):
        if self.busy or self.store.busy or self.store.status.startswith("Lỗi lưu"):
            self.message = "Cần kết thúc và lưu phiên hiện tại trước."
            self.changed.emit()
            return False
        self.session = None
        self.attempt = None
        self.test = None
        self.measurement_history.clear()
        self.signal_model.refresh(self.samples)
        self.message = "Sẵn sàng tạo phiên mới · MÔ PHỎNG"
        self.changed.emit()
        return True

    def start(self, confirm_real=False):
        """``confirm_real``: the operator confirmed the real-hardware run."""
        if not self.can_start:
            return False
        if self.connection == READY_REAL:
            blockers = self.real_run_blockers()
            if blockers:
                self.message = "Chưa được chạy trên mạch thật: " + " · ".join(blockers)
                self.changed.emit()
                return False
            if not confirm_real:
                self.message = "Cần người vận hành xác nhận trước khi chạy trên mạch thật."
                self.changed.emit()
                return False
        if self.mode != Mode.SELF and not self.serial_number:
            self.message = "Nhập số serial của khối cần kiểm tra."
            self.changed.emit()
            return False
        if self.store.status.startswith("Lỗi lưu"):
            self.message = "Lưu lại phiên trước khi tiếp tục."
            self.changed.emit()
            return False
        if self.session and self.mode != Mode.MANUAL:
            self.message = "Tạo phiên mới để chạy lại quy trình."
            self.changed.emit()
            return False
        selected = [t for t in self.tests if self.mode != Mode.MANUAL or t["id"] == self.selected_id]
        if not selected:
            return False
        self.epoch += 1
        self.stopping = False
        self.session = self.session or {
            "schema_version": 1, "id": str(uuid.uuid4()), "started_at": utc_now(),
            "operator": self.username, "serial": self.serial_number if self.mode != Mode.SELF else None,
            "mode": self.mode.value, "simulation": self.run_simulation, "time_scale": self.effective_time_scale,
            "cpu_map": self.cpu_map.name,
            "connection": self.connection,
            "profile": deepcopy({"system": self.profile.system, "target": self.profile.target, "hardware": self.profile.hardware, "mock": self.profile.fixtures}),
            "attempts": [], "events": [], "planned": [], "processed": 0,
        }
        self.session.update(state="running", verdict="Đang chạy", ended_at=None)
        self.session["planned"].extend(t["id"] for t in selected)
        self.step_run = self.step_mode and self.step_allowed
        self.session["events"].append({"at": utc_now(), "event": "start", "real_hardware": not self.run_simulation,
                                       "step_mode": self.step_run,
                                       "operator_confirmed": bool(confirm_real) if not self.run_simulation else None,
                                       "scenario": self.device.scenario if self.run_simulation else None})
        self.device.set_simulation_time_scale(self.time_scale)
        self.queue = list(selected)
        self.phase = "next"
        self._checkpoint()
        self._next_test()
        return True

    def _next_test(self):
        if not self.queue:
            if self.mode == Mode.AUTO and self.outputs_may_be_powered():
                # End of the run (last test skipped/blocked): supplies off first.
                self._issue("shutdown")
                return
            self._finish_session()
            return
        self.test = self.queue.pop(0)
        self.step_index = 0
        self.attempt = {"id": str(uuid.uuid4()), "test_id": self.test["id"], "name": self.test["name"],
                        "started_at": utc_now(), "status": "Đang chạy", "reason": "", "measurements": [], "cleanup_confirmed": False}
        self.session["attempts"].append(self.attempt)
        latest = {a["test_id"]: a["status"] for a in self.session["attempts"][:-1]}
        dependencies = self.test["dependencies"]
        if any(latest.get(dep) != "PASS" for dep in dependencies):
            self._skip("SKIPPED", "Bài phụ thuộc chưa PASS: " + ", ".join(dependencies))
            return
        issues = specification_issues(self.test)
        if issues:
            self._skip("BLOCKED", "; ".join(issues))
            return
        unsupported = stm32_unsupported(self.profile, self.test)
        if unsupported:
            # Never send part of a stimulus the hardware map cannot complete.
            self._skip("BLOCKED", "Phần cứng chưa đáp ứng: " + "; ".join(unsupported))
            return
        if self.test.get("power") == "require" and not self.power_ready:
            missing = [t for t in self.power_tests if t not in self.power_established]
            self._skip("BLOCKED", "Chưa cấp nguồn cho khối: chạy " + ", ".join(missing)
                       + " trước (nguồn được giữ sau khi các bài này PASS).")
            return
        if self.test["independence"] == "unknown" and any(a["status"] == "FAIL" for a in self.session["attempts"][:-1]):
            self._skip("BLOCKED", "Chưa xác minh tính độc lập sau bài FAIL")
            return
        self._issue("prepare")

    def _skip(self, status, reason):
        self.attempt.update(status=status, reason=reason, ended_at=utc_now())
        self._count_attempt()
        self.message = f"{self.test['id']} · {reason}"
        self._checkpoint()
        self.phase = "next"
        self.wait_until = time.monotonic() + .08
        self.changed.emit()

    def _count_attempt(self):
        if self.attempt and not self.attempt.get("completed", False):
            self.attempt["completed"] = True
            self.session["processed"] += 1

    def _clear_manual_request(self):
        if self.manual_request is not None:
            self.manual_request = None
            self.manual_input_changed.emit()

    def _manual_checks(self, step):
        """Checks the operator enters by hand (``manual`` inputs; not those
        declared ``ask=False``, which record their nominal value)."""
        inputs = self.profile.hardware["stm32_io"]["inputs"]
        return [c for c in step["checks"] if inputs.get(c["signal"], {}).get("kind") == "manual"
                and inputs[c["signal"]].get("ask", True)]

    def _request_manual(self, step, checks):
        inputs = self.profile.hardware["stm32_io"]["inputs"]
        self.phase = "awaiting_input"
        # The bench readings of this step were taken now. Freeze them: the
        # operator may take minutes, after which they would count as stale.
        # They are judged at their own capture time, never re-read or reused.
        self._manual_frozen = (time.monotonic(), {c["signal"]: self.samples.get(c["signal"])
                                                  for c in step["checks"] if c not in checks})
        self.manual_request = {
            "token": self.token, "test_id": self.test["id"], "step_id": step["id"], "title": step["title"],
            "fields": [{"signal": c["signal"], "label": self.definitions[c["signal"]]["label"], "unit": c["unit"],
                        "nominal": c["nominal"], "tolerance": c["tolerance"],
                        "prompt": inputs[c["signal"]].get("prompt", "")} for c in checks]}
        self.message = (f"{self.test['id']} / {step['id']} · Chờ người vận hành nhập "
                        + ", ".join(f["label"] for f in self.manual_request["fields"]))
        self.manual_input_changed.emit()

    def submit_manual(self, values):
        """Operator entry for the pending request: ``{signal: number | None}``.

        Empty (None/missing) records the nominal value with quality "default"
        so the report says it was not measured.
        """
        request = self.manual_request
        if self.phase != "awaiting_input" or request is None or request["token"] != self.token:
            return False
        now = time.monotonic()
        samples = {}
        for field in request["fields"]:
            value = values.get(field["signal"])
            if value is None:
                samples[field["signal"]] = Sample(field["nominal"], now, "default", "manual-default")
            elif isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                samples[field["signal"]] = Sample(float(value), now, "valid", "manual")
            else:
                raise ValueError(f"Giá trị nhập cho {field['label']} không hợp lệ.")
        self.samples.update(samples)
        self.signal_model.refresh(self.samples)
        self.samples_changed.emit()
        self._clear_manual_request()
        self.phase = "sampling"
        measured_at, frozen = self._manual_frozen
        self._evaluate_step(now, judged={sid: (sample, measured_at) for sid, sample in frozen.items()})
        self.changed.emit()
        return True

    def _issue(self, operation):
        self._clear_manual_request()
        self.token = str(uuid.uuid4())
        self.confirmed = None
        self.phase = operation + "_ack"
        self.deadline = time.monotonic() + OPERATION_TIMEOUT_MS / 1000
        self._issue_stm32(operation)

    def _sequence(self, name):
        return self.profile.target["sequences"][name]["actions"]

    def _issue_stm32(self, operation):
        """Runner phases carried by the two STM32 banks."""
        self.bench_token = self.token
        try:
            if operation == "prepare":
                where = "MÔ PHỎNG" if self.run_simulation else "COM THẬT"
                power = self.test.get("power")
                keep = power in ("establish", "require")
                if power == "establish":
                    # Its preparation may switch supplies off: this test and
                    # every later 'establish' test must PASS again.
                    tests = self.power_tests
                    for tid in tests[tests.index(self.test["id"]):]:
                        self.power_established.discard(tid)
                elif not keep:
                    self.power_established.clear()  # Full safe state: supplies off.
                self.message = (f"{self.test['id']} · Đọc STM32, ghi trạng thái an toàn"
                                f"{' (giữ nguồn)' if keep else ''} và chuẩn bị · {where}")
                budget = self.device.bench_prepare(self.token, self._sequence(self.test["preparation"]),
                                                  self.run_simulation, keep_hold=keep)
            elif operation == "apply":
                step = self.test["steps"][self.step_index]
                self.message = f"{self.test['id']} / {step['id']} · {step['title']}"
                self._invalidate()
                budget = self.device.bench_apply(self.token, step["actions"], self.run_simulation)
            elif operation == "shutdown":
                self.message = "Kết thúc lượt: ngắt nguồn, ghi trạng thái an toàn toàn bộ"
                budget = self.device.bench_finish(self.token, [], self.run_simulation, full=True,
                                                 operation="shutdown")
            else:
                self._finish_full = self._finish_is_full()
                self.message = ("Đang ghi trạng thái an toàn toàn bộ (ngắt nguồn)" if self._finish_full
                                else "Đang trả tín hiệu về an toàn (giữ nguồn)")
                budget = self.device.bench_finish(self.token, self._sequence(self.test["cleanup"]),
                                                 self.run_simulation, full=self._finish_full)
        except ValueError as error:
            self.bench_token = None
            self._fatal(str(error))
            return
        # Watchdog = fixed margin + the planned waits and transactions (Device._plan_seconds); nothing is retried.
        self.deadline = time.monotonic() + OPERATION_TIMEOUT_MS / 1000 + budget
        self.changed.emit()

    def _finish_is_full(self):
        """Whether the current test ends with supplies OFF (full safe state).

        Off: operator stop, a failed 'stop_on_fail' (supply) test, the last
        test of an automatic run, or a test that does not use held supplies.
        Kept: pause (CB-17), and between tests / after a manual test (CB-15).
        """
        if self.stopping:
            return True
        if self.attempt.get("paused"):
            return False
        if self.test.get("stop_on_fail") and self.attempt.get("provisional_status", "PASS") != "PASS":
            return True
        if self.test.get("power") not in ("establish", "require"):
            return True
        return self.mode == Mode.AUTO and not self.queue

    def _measure_stm32(self, now):
        step = self.test["steps"][self.step_index]
        manual = self._manual_checks(step)
        # Meters not fitted (installed=False) and manual entries never asked
        # (ask=False) are not read; their checks get the nominal value in
        # _evaluate_step. ADC pins declared installed=False are still read.
        self._step_skipped = {
            c["signal"]: self.device.io_map.nominal_source(c["signal"])
            for c in step["checks"]
            if c not in manual and self.device.io_map.skips_reading(c["signal"])
        }
        signals = [c["signal"] for c in step["checks"]
                   if c not in manual and c["signal"] not in self._step_skipped]
        if not signals:
            return  # Hold step or operator entry only: nothing to read.
        self.bench_token = str(uuid.uuid4())
        try:
            budget = self.device.bench_measure(self.bench_token, signals, self.run_simulation, step.get("meter"))
        except ValueError as error:
            self.bench_token = None
            self._fatal(str(error))
            return
        self.deadline = now + OPERATION_TIMEOUT_MS / 1000 + budget

    def _bench_completed(self, operation, token, result, error):
        if self.closed or token != self.bench_token:
            return
        self.bench_token = None
        if operation.startswith("check_"):
            self._check_completed(operation, result, error)
            return
        if operation == "connect":
            simulated = result["simulation"] if result else self.run_simulation
            slave = self.device.io_map.slave
            if error:
                self.connection = ("Lỗi kết nối mô phỏng STM32" if simulated
                                   else f"Không có phản hồi STM32 (slave {slave})")
                self.message = error if simulated else (
                    f"{error} · Kiểm tra: CPU đã cấp nguồn; slave ID = 8 + công tắc ID trên bo CPU "
                    f"(profile đang dùng {slave}, hardware.py → slave); dây RS485 A/B; baud 115200 8N1.")
            elif simulated:
                self.connection = READY_SIMULATION
                self._store_bench_samples(result)
                self.message = f"Mô phỏng sẵn sàng · CPU slave {slave} · bản đồ {self.cpu_map.name}"
            else:
                self.connection = READY_REAL
                self._store_bench_samples(result)
                self.message = (f"COM THẬT · CPU slave {slave} đã trả lời FC03 ({self.cpu_map.name}). "
                                "Có thể chạy tự kiểm tra và bài đo (cần xác nhận trước mỗi lượt).")
            self.changed.emit()
            return
        if operation == "poweroff":
            callback, self._after_poweroff = self._after_poweroff, None
            self.power_established.clear()
            self.message = (f"Không ngắt được nguồn: {error} · Trạng thái đầu ra chưa biết; ngắt nguồn bằng tay "
                            "(atomat / dừng khẩn) nếu cần." if error else
                            "Đã ngắt nguồn: CPU đã nhận trạng thái an toàn toàn bộ (ACK; đầu ra kiểm bằng đo).")
            self.changed.emit()
            if callback is not None:
                callback()
            return
        if error:
            self._fatal(error)
            return
        if operation == "measure":
            self.last_measure_raw = dict(result.get("raw", {}))
            self._store_bench_samples(result)
        else:
            if self.attempt is not None:
                step = self.test["steps"][self.step_index]["id"] if operation == "apply" else operation
                self.attempt.setdefault("transactions", []).append({
                    "at": utc_now(), "operation": operation, "step_id": step, "writes": result["writes"],
                    "note": "ACK: STM32 đã nhận lệnh ghi; chưa xác nhận đầu ra vật lý."})
            self.phase = operation + "_confirm"
            self.confirmed = token  # Receipt only; outputs are judged by measurements.
        self.changed.emit()

    def _store_bench_samples(self, result):
        source = "stm32-sim" if result["simulation"] else "stm32"
        for sid, value in result["values"].items():
            self.samples[sid] = Sample(value, result["timestamp"], "valid", source)
        self.signal_model.refresh(self.samples)
        self.samples_changed.emit()

    def _stm32_snapshot(self, result):
        """Show the runner's latest DI read in the two-bank dialog (view only)."""
        try:
            words = register_words(result["values"])
        except (ValueError, KeyError):
            return
        self.stm32.source = (bool(result["simulation"]), result["slave"])
        self.stm32.mod_buf_to_read[:] = [0] + words
        self.stm32.received_at = result["timestamp"]
        self.stm32.received_clock = datetime.now().strftime("%H:%M:%S")
        self.stm32.read_valid = True
        self.stm32.message = "DI do bộ chạy bài đọc (FC03); thời điểm lấy mẫu trong MCU chưa xác định."
        self.stm32_changed.emit()

    def _tick(self):
        if self.closed:
            return
        now = time.monotonic()
        # The two-bank DI view keeps its last read until the next read, an
        # error, a source change or a disconnect (no display timeout).
        expired = False
        for sid, sample in list(self.samples.items()):
            if sample.quality == "valid" and (now - sample.timestamp) * 1000 > self.definitions[sid]["stale_ms"]:
                self.samples[sid] = replace(sample, quality="stale")
                expired = True
        if expired:
            self.samples_changed.emit()
            self.changed.emit()
        self.signal_model.refresh(self.samples)
        if self.check_active or self.check_op is not None:
            self._check_tick(now)
        if not self.busy:
            return
        if self.phase.endswith(("_ack", "_confirm")) and now > self.deadline:
            self._fatal("Hết thời hạn xác nhận thao tác; trạng thái đầu ra chưa xác định")
            return
        if self.phase == "next" and now >= self.wait_until:
            self._next_test()
        elif self.phase.endswith("_confirm") and self.confirmed == self.token:
            if self.phase == "prepare_confirm":
                self._remember_requests(self._sequence(self.test["preparation"]), "chuẩn bị")
                self._issue("apply")
            elif self.phase == "apply_confirm":
                step = self.test["steps"][self.step_index]
                self._remember_requests(step["actions"], step["id"])
                self.phase = "settling"
                self.wait_until = now + self.test["steps"][self.step_index]["wait_ms"] / 1000 / self.effective_time_scale
            elif self.phase == "shutdown_confirm":
                self.power_established.clear()
                self.session["events"].append({"at": utc_now(), "event": "supplies_off"})
                callback, self._after_poweroff = self._after_poweroff, None
                self._finish_session(aborted=self.stopping)
                if callback is not None:
                    callback()
                return
            else:
                self.attempt["cleanup_confirmed"] = True
                self.attempt["ended_at"] = utc_now()
                if self.stopping:
                    self.attempt["status"] = "ABORTED"
                    self._count_attempt()
                elif self.attempt.get("paused"):
                    # Interrupted attempt is kept for traceability but not
                    # counted; the test reruns from its start on resume.
                    self.attempt["status"] = "PAUSED"
                    self.attempt.pop("provisional_status", None)
                    self.queue.insert(0, self.test)
                else:
                    self.attempt["status"] = self.attempt.pop("provisional_status", "PASS")
                    self._count_attempt()
                    if self.attempt["status"] == "FAIL" and self.test.get("stop_on_fail"):
                        # e.g. wrong supply current: likely a short; do not
                        # stimulate the unit further. Outputs are already safe.
                        self.queue.clear()
                        self.session["stopped_by"] = self.test["id"]
                        self.session["events"].append({"at": utc_now(), "event": "stop_on_fail",
                                                       "test_id": self.test["id"]})
                        self.attempt["reason"] = "FAIL ở bài nguồn: dừng cả lượt, đầu ra đã về an toàn"
                if self._finish_full:
                    self.power_established.clear()  # Every supply relay was opened.
                elif self.test.get("power") == "establish" and self.attempt["status"] == "PASS":
                    self.power_established.add(self.test["id"])  # Its supplies stay on for the next tests.
                self._checkpoint()
                if self.stopping:
                    self._finish_session(aborted=True)
                elif self.pause_requested:
                    self._enter_pause()
                    return
                else:
                    self._next_test()
        elif self.phase == "settling":
            scale = self.effective_time_scale
            remaining = max(0, (self.wait_until - now) * scale)
            self.message = f"{self.test['id']} / {self.test['steps'][self.step_index]['id']} · Chờ ổn định {remaining:.1f} s tiêu chuẩn (×{scale:g})"
            if now >= self.wait_until:
                self.phase = "sampling"
                self.capture_after = now
                self.deadline = now + OPERATION_TIMEOUT_MS / 1000
                self._measure_stm32(now)
        elif self.phase == "sampling":
            step = self.test["steps"][self.step_index]
            manual = self._manual_checks(step)
            if all(self.samples.get(c["signal"], Sample()).timestamp >= self.capture_after
                   for c in step["checks"]
                   if c not in manual and c["signal"] not in self._step_skipped
                   and not self.device.io_map.skips_reading(c["signal"])):
                if manual:
                    self._request_manual(step, manual)  # Outputs stay applied while the operator measures.
                else:
                    self._evaluate_step(now)
            elif now >= self.deadline:
                self._fatal("Không có mẫu mới hợp lệ sau thời gian ổn định")
        self.changed.emit()

    # ---- Step mode (Chạy từng bước) ------------------------------------------
    # Same runner, same Device sequences: after a step is measured and judged
    # the run holds in phase 'step_hold' with the step's outputs still applied
    # (as for an operator entry), so the operator can check them with a meter
    # or oscilloscope. Next step / measure again / stop are explicit actions.

    @property
    def step_allowed(self):
        """Step mode applies only to manual runs: automatic runs and the
        self-test always run a whole pass without holding (user 2026-12-14)."""
        return self.mode == Mode.MANUAL

    def set_step_mode(self, enabled):
        """Hold after every step of the next runs (changed only between runs)."""
        if self.busy:
            return False
        self.step_mode = bool(enabled)
        self.changed.emit()
        return True

    @property
    def step_holding(self):
        return self.phase == "step_hold"

    def step_next(self):
        """Leave the held step: next step, or the test's cleanup after the last one."""
        if not self.step_holding or self.stopping or self.pause_requested:
            return False
        self.attempt.setdefault("step_events", []).append(
            {"at": utc_now(), "event": "next", "step_id": self.test["steps"][self.step_index]["id"]})
        self._advance_step()
        self.changed.emit()
        return True

    def step_remeasure(self):
        """Measure the held step again without touching the outputs. Its
        earlier readings move to ``superseded`` (kept, not judged)."""
        if not self.step_holding or self.stopping or self.pause_requested:
            return False
        step = self.test["steps"][self.step_index]
        kept = [m for m in self.attempt["measurements"] if m["step_id"] != step["id"]]
        self.attempt.setdefault("superseded", []).extend(
            m for m in self.attempt["measurements"] if m["step_id"] == step["id"])
        self.attempt["measurements"] = kept
        self.attempt.setdefault("step_events", []).append(
            {"at": utc_now(), "event": "remeasure", "step_id": step["id"]})
        now = time.monotonic()
        self.phase = "sampling"
        self.capture_after = now
        self.deadline = now + OPERATION_TIMEOUT_MS / 1000
        self.message = f"{self.test['id']} / {step['id']} · Đo lại (đầu ra giữ nguyên)"
        self._measure_stm32(now)
        self.changed.emit()
        return True

    def step_snapshot(self):
        """What the step-mode bar shows: the test/step, its phase and this
        step's judged readings (with raw words)."""
        if not self.busy or self.test is None or self.step_index >= len(self.test["steps"]):
            return None
        step = self.test["steps"][self.step_index]
        readings = []
        for m in self.attempt["measurements"] if self.attempt else []:
            if m["step_id"] != step["id"]:
                continue
            definition = self.definitions.get(m["signal"], {})
            readings.append(dict(signal=m["signal"], label=definition.get("label", m["signal"]),
                                 unit=definition.get("unit", ""), value=m["value"], nominal=m.get("nominal"),
                                 tolerance=m.get("tolerance"), status=m["status"], source=m.get("source", ""),
                                 raw=self.last_measure_raw.get(m["signal"])))
        remaining = (max(0.0, (self.wait_until - time.monotonic()) * self.effective_time_scale)
                     if self.phase == "settling" else None)
        return dict(test_id=self.test["id"], test_name=self.test["name"], step_id=step["id"],
                    title=step["title"], index=self.step_index + 1, total=len(self.test["steps"]),
                    phase=self.phase, holding=self.step_holding, remaining=remaining, readings=readings)

    def _remember_requests(self, actions, step_id):
        """Keep the last requested value per command signal for display only.

        Status 'ACK' = the device acknowledged receipt; it does not confirm the
        physical output (outputs are judged only by measurements).
        """
        at = datetime.now().strftime("%H:%M:%S")
        for action in actions:
            if action["value"] is None:
                self.measurement_history.pop(action["signal"], None)  # Contact opened.
                continue
            self.measurement_history[action["signal"]] = {
                "value": action["value"], "status": "ACK", "test_id": self.test["id"], "step_id": step_id,
                "at": at, "source": "request"}

    def _evaluate_step(self, now, judged=None):
        """``judged``: {signal: (sample, time)} for readings frozen before an
        operator entry; each is judged at its own capture time."""
        step = self.test["steps"][self.step_index]
        judged = judged or {}
        skipped = self._step_skipped
        self._step_skipped = {}
        for check in step["checks"]:
            source = self.device.io_map.nominal_source(check["signal"]) or skipped.get(check["signal"])
            extra = {}
            if source:
                # Meter/ADC declared installed=False: nominal + small in-tolerance
                # noise; manual entry never asked (ask=False): exact nominal.
                # Quality stays "default" (not measured).
                if source == "adc-absent":
                    # Read normally but not judged: keep what the CPU returned.
                    read = judged.get(check["signal"], (self.samples.get(check["signal"]), now))[0]
                    extra["read_value"] = read.value if read else None
                value = (absent_value(check, self.definitions.get(check["signal"]))
                         if source in ("meter-absent", "adc-absent") else check["nominal"])
                sample = Sample(value, now, "default", source)
                self.samples[check["signal"]] = sample
                judged = {**judged, check["signal"]: (sample, now)}
            sample, at = judged.get(check["signal"], (self.samples.get(check["signal"]), now))
            status, reason = evaluate(check, sample, at, self.definitions[check["signal"]]["stale_ms"])
            if sample is not None and sample.quality == "default" and status != "ERROR":
                # "Chi tiết" stays "Trong/Ngoài giới hạn" (user 2026-12-14); the
                # record keeps quality "default" + source, the session ends with
                # "Có giá trị mặc định chưa đo".
                self.attempt["defaults_used"] = True
            self.attempt["measurements"].append({**check, "step_id": step["id"], "step_title": step["title"],
                "value": sample.value if sample else None, "quality": sample.quality if sample else "unknown",
                "source": sample.source if sample else "", "timestamp": utc_now(), "status": status,
                "reason": reason, **extra})
            if status != "ERROR":
                self.measurement_history[check["signal"]] = {
                    "value": sample.value, "status": status, "test_id": self.test["id"], "step_id": step["id"],
                    "at": datetime.now().strftime("%H:%M:%S"), "source": sample.source,
                    "nominal": check.get("nominal"), "tolerance": check.get("tolerance")}
            if status == "ERROR":
                self._fatal(reason)
                return
        if self.step_run:
            # Step mode: keep the outputs applied until the operator moves on.
            self.phase = "step_hold"
            statuses = [m["status"] for m in self.attempt["measurements"] if m["step_id"] == step["id"]]
            verdict = (" · FAIL" if "FAIL" in statuses else " · PASS" if statuses and set(statuses) == {"PASS"}
                       else "")
            self.message = (f"{self.test['id']} / {step['id']} · Đang giữ bước{verdict}: đầu ra giữ nguyên · "
                            "Bước tiếp / Đo lại / Dừng")
            self.changed.emit()
            return
        self._advance_step()

    def _advance_step(self):
        self.step_index += 1
        if self.step_index < len(self.test["steps"]):
            self._issue("apply")
        else:
            statuses = [m["status"] for m in self.attempt["measurements"]]
            self.attempt["provisional_status"] = "FAIL" if "FAIL" in statuses else "BLOCKED" if "Chưa đánh giá" in statuses else "PASS"
            self._issue("finish")

    def pause(self):
        """Pause safely, not just visually.

        Between tests the pause is immediate (outputs are already in the
        cleanup/safe state). During a test the in-flight transaction finishes,
        then the cleanup/safe-state sequence runs; the attempt is kept as
        PAUSED and the same test reruns from its start on resume. A test that
        is already finishing completes normally before pausing.
        """
        if not self.can_pause:
            return False
        self.pause_requested = True
        self.session["events"].append({"at": utc_now(), "event": "pause_requested"})
        if self.phase == "next":
            self._enter_pause()
        elif not self.phase.startswith("finish"):
            self.attempt.update(paused=True, reason="Tạm dừng; bài sẽ chạy lại từ đầu khi tiếp tục")
            self._issue("finish")
            self.message = f"{self.test['id']} · Đang tạm dừng: đưa đầu ra về trạng thái an toàn…"
        self.changed.emit()
        return True

    def _enter_pause(self):
        self.phase = "paused"
        self.pause_requested = False
        self.session["state"] = "paused"
        self.session["events"].append({"at": utc_now(), "event": "paused"})
        rerun = f" · {self.queue[0]['id']} sẽ chạy lại từ đầu" if self.queue else ""
        held = " (nguồn vẫn giữ)" if self.power_established else ""
        self.message = "Đã tạm dừng · tín hiệu đã về trạng thái an toàn" + held + rerun
        self._checkpoint()
        self.changed.emit()

    def resume(self):
        if not self.paused or self.closed or self.shutdown_requested:
            return False
        if self.connection not in READY_STATES:
            self.message = "Chưa thể tiếp tục: giá thử chưa sẵn sàng."
            self.changed.emit()
            return False
        self.session["state"] = "running"
        self.session["events"].append({"at": utc_now(), "event": "resumed"})
        self.phase = "next"
        self.wait_until = time.monotonic()
        self.message = "Tiếp tục kiểm tra"
        self._checkpoint()
        self.changed.emit()
        return True

    def stop(self, then=None):
        """End the run; supplies are switched off (full safe state).
        ``then`` runs once the session has ended (e.g. disconnect)."""
        if not self.busy or self.stopping:
            return
        self.stopping = True
        self.queue.clear()
        self.session["state"] = "stopping"
        self.session["events"].append({"at": utc_now(), "event": "stop_requested"})
        if self.phase in ("next", "paused"):
            if self.outputs_may_be_powered() and self.link_open:
                self._after_poweroff = then
                self._issue("shutdown")  # Between tests the supplies may still be held.
                return
            self._finish_session(aborted=True)
            if then is not None:
                then()
            return
        self.attempt.update(status="ABORTED", reason="Người vận hành yêu cầu dừng")
        self._issue("finish")

    def _fatal(self, reason):
        powered = self.outputs_may_be_powered()
        self.message = reason + " · Không tự khôi phục phiên"
        if powered:
            self.message += (" · ĐẦU RA/NGUỒN CÓ THỂ VẪN ĐÓNG: bấm Ngắt nguồn (kết nối lại nếu COM đã đóng) "
                             "hoặc ngắt nguồn bằng tay")
        self.connection = "Lỗi / chưa xác nhận trạng thái"
        # No automatic safe-state write after an error: the link state is
        # unknown and hardware commands are never resent automatically.
        self.device.cancel_bench()
        self.bench_token = None
        self.power_established.clear()  # Output state unknown.
        self._after_poweroff = None
        self._clear_manual_request()
        self.pause_requested = False
        self._invalidate()
        if self.busy and self.session:
            if self.attempt:
                self.attempt.update(status="ERROR", reason=reason, ended_at=utc_now(), cleanup_confirmed=False)
                self._count_attempt()
            self.session["events"].append({"at": utc_now(), "event": "error", "detail": reason})
            self.session.update(state="interrupted", verdict="ERROR", ended_at=utc_now())
            self.queue.clear()
            self.phase = "idle"
            self._checkpoint()
        if self.shutdown_requested:
            self._close()
        self.changed.emit()

    def _finish_session(self, aborted=False):
        self.pause_requested = False
        statuses = [a["status"] for a in self.session["attempts"] if a["status"] != "PAUSED"]
        verdict = "ABORTED" if aborted else "ERROR" if "ERROR" in statuses else "FAIL" if "FAIL" in statuses else "Chưa đầy đủ" if any(s != "PASS" for s in statuses) else "PASS"
        defaults = any(a.get("defaults_used") for a in self.session["attempts"])
        self.session.update(state="finished", verdict=verdict, ended_at=utc_now(), defaults_used=defaults)
        if self.mode == Mode.SELF:
            self._set_self_test(verdict == "PASS")
        self.phase = "idle"
        notes = ""
        if self.session.get("stopped_by"):
            notes += f" · Dừng cả lượt vì {self.session['stopped_by']} FAIL"
        where = "MÔ PHỎNG" if self.session.get("simulation", True) else "COM THẬT"
        self.message = f"Kết thúc · {verdict}{notes} · Kết quả {where}"
        self._checkpoint()
        if self.shutdown_requested:
            self._close()
        self.changed.emit()

    def _checkpoint(self):
        if self.session:
            self.store.save(deepcopy(self.session))

    def save_again(self):
        """Nút "Lưu lại kết quả": đánh dấu phiên đã lưu (``saved_at``, hiện trong Lịch sử) rồi ghi."""
        if self.session is not None and not self.session.get("saved_at"):
            self.session["saved_at"] = utc_now()
        self._checkpoint()

    def _update_stored(self, session, **fields):
        """Set ``fields`` on a stored session and return the updated copy. The current session goes through
        the normal checkpoint; an earlier one (Lịch sử) is rewritten atomically in place, never through the
        coalescing checkpoint queue of the running session."""
        if self.session is not None and session.get("id") == self.session.get("id"):
            self.session.update(deepcopy(fields))
            self._checkpoint()
            return deepcopy(self.session)
        updated = deepcopy(session)
        updated.update(deepcopy(fields))
        write_session(self.store.folder, updated)
        return updated

    def store_report_info(self, session, info):
        """Keep the biên bản fields (``report``) with a stored session; the session counts as saved."""
        return self._update_stored(session, report=info, saved_at=session.get("saved_at") or utc_now())

    def store_report_files(self, session, paths):
        """Remember the Excel/PDF files written for a session (deleted with it from Lịch sử)."""
        files = list(dict.fromkeys(list(session.get("report_files") or []) + [str(p) for p in paths]))
        return self._update_stored(session, report_files=files)

    def delete_session(self, session):
        """Remove a session from Lịch sử: its file is deleted. Returns '' or the reason it was refused.

        The current session cannot be deleted while it runs or while a checkpoint is being written (the
        write would bring the file back); once finished it is forgotten here too (no later checkpoint
        rewrites it as saved)."""
        sid = session.get("id")
        if not sid:
            return "Phiên không có mã."
        if self.session is not None and sid == self.session.get("id"):
            if self.busy or self.session.get("state") != "finished":
                return "Lượt đang chạy: dừng hoặc chờ kết thúc rồi mới xóa."
            if self.store.busy:
                return "Đang ghi phiên, thử lại sau giây lát."
            for key in ("saved_at", "report", "report_files"):
                self.session.pop(key, None)
        try:
            delete_session_file(self.store.folder, sid)
        except (OSError, ValueError) as error:
            return f"Không xóa được file phiên: {error}"
        return ""

    def shutdown(self):
        self.shutdown_requested = True
        if self.busy:
            self.stop()  # Ends with the full safe state (supplies off).
        elif self.check_active:
            self.check_end(then=self._close)  # Full safe state, then close.
        elif self.outputs_may_be_powered() and self.can_power_off:
            self.power_off(then=self._close)  # CB-16: supplies off before closing.
        else:
            self._close()

    def _close(self):
        if self.closed:
            return
        self.device.cancel_bench()
        self.bench_token = None
        self.device.close_serial()
        self.device.close_virtual()
        self.device.close_meter()
        self.device.meter_virtual_connection.close(notify=False)
        self.stm32.invalidate()
        self.stm32_changed.emit()
        if self.store.busy:
            self.connection = "Đang lưu trước khi đóng"
            self.changed.emit()
            return
        if self.store.status.startswith("Lỗi lưu"):
            self.shutdown_requested = False
            self.connection = "Chưa kết nối"
            self.message = "Chưa đóng vì kết quả chưa lưu được. Dùng Lưu lại kết quả rồi đóng lại."
            self.changed.emit()
            return
        self.closed = True
        self._tick_timer.stop()
        # All queued checkpoints have finished before allowing the window to close.
        self.store.changed.disconnect(self._save_changed)
        self.store.close()
        self.store.deleteLater()
        self.shutdown_ready.emit()
