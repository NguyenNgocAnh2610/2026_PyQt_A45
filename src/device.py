"""Semantic bench operations; no UI state or verdicts."""
from collections import deque
import math
import secrets
import time
from PySide6.QtCore import QObject, Signal, QTimer

from src.communication import Communication, SerialConnection
from src.protocol import decode_snapshot, WireCodec, encode_frame
from src.protocol import stm32_write_words, make_read_unit, register_words, Stm32IoMap
from src.common.serial import SerialSettings
from src.common.stm32 import DEFAULT_SLAVE, cpu_map_for
from src.common.testing import TRANSACTION_TIMEOUT_MS

# External meters (module inputs): poll period and the wait beyond settle_ms
# for a reading taken after the MUX selection.
MODULE_POLL_MS = 100
MODULE_TIMEOUT_MS = 3000
TRANSACTION_BUDGET_S = .5  # Watchdog allowance per planned Modbus transaction.
from src.simulator import Stm32Simulator, Stm32RtuSlave
from src.virtual_port import VirtualLine, VIRTUAL_PORT, create_virtual_connection


class Device(QObject):
    controller_completed = Signal(str, object, str)
    stm32_completed = Signal(str, object, str)
    # Test-runner sequences over the two STM32 banks: operation, token, result, error.
    bench_completed = Signal(str, str, object, str)
    stm32_snapshot = Signal(object)

    def __init__(self, profile, parent=None):
        super().__init__(parent)
        self.profile = profile
        self.communication = Communication(profile, self)
        self.serial_connection = SerialConnection(self)
        hardware = profile.hardware
        self.cpu_map = cpu_map_for(hardware)
        self.io_map = (Stm32IoMap(hardware['stm32_io'], self.cpu_map)
                       if hardware.get('adapter') == 'stm32' else None)
        self.write_limit = self.cpu_map.write_count  # Highest DO index + 1 a diagnostic write may use.
        timing = profile.fixtures.get('stm32_timing', {})
        # The virtual CPU answers at the profile's slave ID, like the real one.
        sim_slave = self.io_map.slave if self.io_map else (hardware.get('serial', {}).get('slave') or DEFAULT_SLAVE)
        self.stm32_simulator = Stm32Simulator(slave=sim_slave, io_map=self.io_map,
                                              cases=profile.fixtures.get('stm32_cases', ()),
                                              loop_ms=timing.get('loop_ms', 0), cpu_map=self.cpu_map)
        # Simulation = a virtual COM port: real RTU frames to the simulated
        # slave through the same SerialConnection as the physical port.
        self.virtual_line = VirtualLine(Stm32RtuSlave(self.stm32_simulator))
        self.virtual_connection = create_virtual_connection(self, self.virtual_line)
        serial = hardware.get('serial', {})
        self.virtual_settings = SerialSettings(
            'rtu', VIRTUAL_PORT, serial.get('baudrate') or 115200, parity=serial.get('parity') or 'N',
            stop_bits=serial.get('stop_bits') or 1, timeout_ms=TRANSACTION_TIMEOUT_MS)
        self._last_write_ack = None
        self.boot_id = None  # CPU BootId seen at connect (grouped CPUv1.1 map).
        # DO words the MCU has ACKed for the runner. A missing address means
        # unknown (never written, or a write failed/was cancelled).
        self.bench_image = {}
        # Any runner write since the last connect: outputs may differ from the
        # CPU's power-on state (used before disconnect/close).
        self.bench_written = False
        self._bench = None
        self._bench_timer = QTimer(self)
        self._bench_timer.setSingleShot(True)
        self._bench_timer.timeout.connect(self._bench_step)
        self._stm32_request = None
        for link, simulation in ((self.serial_connection, False), (self.virtual_connection, True)):
            link.read_finished.connect(
                lambda result, error, sim=simulation: self._stm32_received('read', result, error, sim))
            link.write_finished.connect(
                lambda result, error, sim=simulation: self._stm32_received('write', result, error, sim))
        self.virtual_connection.status_changed.connect(self._virtual_link_changed)
        self.physical_codec = WireCodec(profile)
        self._controller_request = None
        self._controller_sequence = 0
        self._controller_session = 0
        self._controller_node = None
        self.serial_connection.wire_finished.connect(self._controller_received)
        self.serial_connection.status_changed.connect(self._controller_link_changed)
        self.signals = {s["id"] for s in profile.signals}

    def connect_device(self, epoch):
        self.communication.use_simulation()
        return self.communication.submit("connect", epoch=epoch)

    def connect_controller(self, node, epoch):
        """Firmware integration hook; same prepare/apply/poll/finish API afterwards.

        The UI recipe runner remains simulation-only until electrical operation
        and safety interlocks have been verified on the actual bench.
        """
        self.communication.use_serial(self.serial_connection, node)
        return self.communication.submit('connect', epoch=epoch)

    def open_serial(self, settings):
        self.serial_connection.open(settings)

    def read_registers(self, slave, function, address, count):
        self.serial_connection.read_registers(slave, function, address, count)

    def close_serial(self):
        if self._stm32_request is not None and not self._stm32_request['simulation']:
            self.cancel_stm32()
        self.serial_connection.close()

    def open_virtual(self):
        """Open the virtual COM port (synchronous); no frame is sent."""
        if self.virtual_connection.state != 'open':
            self.virtual_connection.open(self.virtual_settings)
        if self.virtual_connection.state != 'open':
            raise ValueError('Không mở được cổng COM ảo.')

    def close_virtual(self):
        if self._stm32_request is not None and self._stm32_request['simulation']:
            self.cancel_stm32()
        self.virtual_connection.close()

    def _virtual_link_changed(self, state, detail):
        if state != 'open' and self._stm32_request is not None and self._stm32_request['simulation']:
            self.cancel_stm32(detail or 'COM ảo đã đóng; kết quả lệnh đang chờ chưa biết, không tự gửi lại.')

    def cancel_stm32(self, reason='Giao dịch đã hủy; kết quả lệnh đang chờ chưa biết, không tự gửi lại.'):
        pending, self._stm32_request = self._stm32_request, None
        if pending is None:
            return
        if pending['owner'] == 'bench':
            self._forget_write(pending)
            self._bench_fail(reason)
        else:
            self.stm32_completed.emit(pending['operation'], None, reason)

    def read_stm32(self, slave=DEFAULT_SLAVE, simulation=True):
        if self._bench is not None:
            raise ValueError('Bộ chạy bài đang dùng STM32.')
        self._request_stm32('read', slave, simulation)

    def write_stm32(self, address, values, slave=DEFAULT_SLAVE, simulation=True):
        if self._bench is not None:
            raise ValueError('Bộ chạy bài đang dùng STM32.')
        words = stm32_write_words(address, values, self.write_limit)
        self._request_stm32('write', slave, simulation, int(address), words)

    def _request_stm32(self, operation, slave, simulation, address=1, values=None, owner='diag'):
        """One Modbus transaction on the real or the virtual COM port; the
        code path after this point is identical for both."""
        count = self.cpu_map.read_count - 1
        make_read_unit(slave, 3, 1, count)
        if self._stm32_request is not None:
            raise ValueError('Đang chờ giao dịch STM32.')
        link = self.virtual_connection if simulation else self.serial_connection
        if simulation:
            self.open_virtual()
            self.virtual_line.scenario = self.communication.transport.scenario
            self.virtual_line.stage = self._bench['operation'] if owner == 'bench' and self._bench else None
        self._stm32_request = dict(operation=operation, slave=slave, simulation=simulation,
                                   address=address, values=values, owner=owner)
        try:
            if operation == 'read':
                link.read_registers(slave, 3, 1, count)
            else:
                link.write_registers(slave, address, values)
        except ValueError:
            self._stm32_request = None
            raise

    def _stm32_received(self, operation, result, error, simulation=False):
        pending = self._stm32_request
        if pending is None or pending['operation'] != operation or pending['simulation'] != simulation:
            return
        self._stm32_request = None
        if pending['owner'] == 'bench':
            self._bench_result(pending, result, error)
        else:
            self.stm32_completed.emit(operation, result, error)

    # ---- Test-runner sequences (hardware.adapter == 'stm32') ----------------
    # Each sequence runs its transactions strictly one at a time, never
    # retries, and stops at the first error. Completion means the MCU ACKed the
    # writes / answered the reads; it does NOT confirm the physical outputs.

    def set_simulation_time_scale(self, scale):
        self.stm32_simulator.time_scale = scale

    def _require_io(self):
        if self.io_map is None:
            raise ValueError('Cấu hình phần cứng không dùng adapter stm32.')
        return self.io_map

    def bench_connect(self, token, simulation=True):
        """FC03 only: proves the slave answers; writes nothing. Remembers the
        CPU's BootId (grouped map) to detect a reset later."""
        self._require_io()
        self.boot_id = None
        return self._bench_begin('connect', token, [('read', [])], simulation)

    def bench_prepare(self, token, actions, simulation=True, keep_hold=False):
        """Safe state, then the preparation actions.

        ``keep_hold``: start from the *signal* safe state (supplies in
        ``hold_registers`` stay as the MCU ACKed them). Otherwise, or when the
        DO state is unknown, everything is rewritten from the full safe state
        (Mode=1 written first)."""
        io = self._require_io()
        known = io.image_known(self.bench_image)
        if keep_hold and known:
            base = io.signal_safe_image(self.bench_image)
            target = io.apply(base, actions)  # Validate before anything is sent.
            return self._bench_begin('prepare', token, [('read', []), ('image', base, False),
                                                        ('image', target, False)], simulation)
        safe = io.safe_image()
        target = io.apply(safe, actions)
        return self._bench_begin('prepare', token, [('read', []), ('image', safe, True),
                                                    ('image', target, False)], simulation)

    def bench_apply(self, token, actions, simulation=True):
        io = self._require_io()
        if not set(io.safe_image()) <= set(self.bench_image):
            raise ValueError('Trạng thái DO trên STM32 chưa xác định; cần chuẩn bị lại.')
        target = io.apply(self.bench_image, actions)
        return self._bench_begin('apply', token, [('image', target, False)], simulation)

    def bench_measure(self, token, signals, simulation=True):
        """FC03 per MUX group. ``module`` inputs (external meters read by the
        CPU) are polled until their update counter shows a reading taken after
        the selection and ``settle_ms``. ``manual`` inputs are entered by the
        operator, never read here."""
        io = self._require_io()
        ops = []
        readable = [s for s in signals if io.input_kind(s) != 'manual']
        for mux, group in io.groups(readable):
            if mux is not None:
                ops.append(('mux', mux[0], mux[1]))
            # DI shows new outputs only after the MCU loop ran them (di_update_ms)
            # plus the analog settle, counted from the last write ACK.
            ops.append(('after_ack', io.di_update_ms + io.mux_settle_ms))
            modules = io.modules(group)
            if modules:
                settle = max(io.inputs[s].get('settle_ms', 0) for s in modules)
                ops += [('read', group, 'base'), ('module', group, settle)]
            else:
                ops.append(('read', group))
        return self._bench_begin('measure', token, ops, simulation)

    def bench_finish(self, token, actions, simulation=True, full=True, operation='finish'):
        """Cleanup actions, then the safe state. ``full=False`` keeps the
        supplies in ``hold_registers`` (signal safe state). Replaces an
        unfinished sequence (operator stop); a transaction already on the wire
        completes first."""
        io = self._require_io()
        base = io.safe_image() if full else io.signal_safe_image(self.bench_image)
        ops = [('image', io.apply(base, actions), False)] if actions else []
        ops.append(('image', base, False))
        return self._bench_begin(operation, token, ops, simulation, replace=True)

    def cancel_bench(self):
        """Abandon the runner sequence silently; DO state becomes unknown."""
        self._bench = None
        self._bench_timer.stop()
        self.bench_image = {}
        if self._stm32_request is not None and self._stm32_request['owner'] == 'bench':
            self._stm32_request = None  # A late reply is ignored.

    def _bench_begin(self, operation, token, ops, simulation, replace=False):
        if self._bench is not None and not replace:
            raise ValueError('Đang chờ chuỗi giao dịch STM32 trước.')
        if self._stm32_request is not None and self._stm32_request['owner'] != 'bench':
            raise ValueError('Đang chờ giao dịch STM32 chẩn đoán.')
        self._bench_timer.stop()
        self._bench = dict(operation=operation, token=token, ops=deque(ops), simulation=simulation,
                           values={}, writes=[], reads=0, timestamp=None)
        self.stm32_simulator.scenario = self.communication.transport.scenario
        if self._stm32_request is None:
            self._bench_timer.start(0)  # Never complete inside the caller.
        return self._plan_seconds(ops)

    def _plan_seconds(self, ops):
        """Longest time the planned sequence may take: TRANSACTION_BUDGET_S per
        transaction plus every planned wait (after_ack, break_ms between
        phases, module settle + MODULE_TIMEOUT_MS). The caller's watchdog uses
        it, so slow real-bench timings (di_update_ms, a slow CPU loop) never
        trip the watchdog while the sequence is still progressing."""
        io = self.io_map
        image = dict(self.bench_image)
        total = TRANSACTION_BUDGET_S  # A transaction still on the wire (replace=True).
        for op in ops:
            kind = op[0]
            if kind in ('read', 'write'):
                total += TRANSACTION_BUDGET_S
            elif kind in ('wait', 'after_ack'):
                total += op[1] / 1000
            elif kind == 'module':
                total += (op[2] + MODULE_TIMEOUT_MS) / 1000 + TRANSACTION_BUDGET_S
            elif kind in ('mux', 'image'):
                target = io.mux_select(image, op[1], op[2]) if kind == 'mux' else op[1]
                previous = None if kind == 'image' and op[2] else image
                for index, phase in enumerate(io.phases(previous, target)):
                    if index:
                        total += io.break_ms / 1000
                    total += TRANSACTION_BUDGET_S * len(io.writes(previous, phase))
                    previous = phase
                image = dict(target)
        return total

    def _bench_step(self):
        seq = self._bench
        if seq is None or self._stm32_request is not None:
            return
        io = self.io_map
        while seq['ops']:
            op = seq['ops'].popleft()
            if op[0] == 'wait':
                self._bench_timer.start(int(op[1]))
                return
            if op[0] == 'after_ack':
                # Wait until op[1] ms have passed since the last write ACK.
                due = (self._last_write_ack or 0) + op[1] / 1000
                remaining = due - time.monotonic()
                if remaining > 0:
                    self._bench_timer.start(math.ceil(remaining * 1000))
                    return
                continue
            if op[0] == 'mux':
                op = ('image', io.mux_select(self.bench_image, op[1], op[2]), False)
            if op[0] == 'image':
                # Break-before-make: open relays, wait until the MCU loop has
                # executed that write, then close the new ones.
                previous = None if op[2] else self.bench_image
                expanded = []
                for index, image in enumerate(io.phases(previous, op[1])):
                    if index:
                        expanded.append(('after_ack', io.break_ms))
                    expanded += [('write', address, words) for address, words in io.writes(previous, image)]
                    previous = image
                seq['ops'].extendleft(reversed(expanded))
                continue
            if op[0] == 'module':
                # Poll until the meters delivered a reading taken after the
                # selection (counter +2) and settle_ms passed; the op stays
                # queued until then.
                state = seq.setdefault('module', dict(deadline=time.monotonic() + (op[2] + MODULE_TIMEOUT_MS) / 1000))
                seq['ops'].appendleft(op)
                seq['pending_read'] = ('module', op[1], op[2])
            elif op[0] == 'read':
                seq['pending_read'] = ('base' if len(op) > 2 else 'values', op[1])
            try:
                if op[0] == 'write':
                    self._request_stm32('write', io.slave, seq['simulation'], op[1], op[2], owner='bench')
                else:
                    self._request_stm32('read', io.slave, seq['simulation'], owner='bench')
            except ValueError as error:
                self._bench_fail(str(error))
            return
        self._bench = None
        self.bench_completed.emit(seq['operation'], seq['token'], dict(
            values=seq['values'], timestamp=seq['timestamp'], writes=seq['writes'], reads=seq['reads'],
            simulation=seq['simulation']), '')

    def _check_status(self, words, operation):
        """Grouped CPUv1.1 status block (KN-10): CPU reset (BootId changed),
        CPU not in PC mode while measuring (ModeEcho). Raises ValueError;
        nothing is resent. BoardErr is deliberately not judged: the PC only
        deals with the CPU; sub-boards are the CPU's business (user decision
        2026-12-06), so a bench works with no sub-board plugged in."""
        cm = self.cpu_map
        if not cm.has_read('BootId'):
            return
        boot = words[cm.read_index('BootId')]
        if operation == 'connect' or self.boot_id is None:
            self.boot_id = boot
        elif boot != self.boot_id:
            raise ValueError(f'CPU đã khởi động lại (BootId {self.boot_id} → {boot}): CPU về chế độ HMI, trạng thái đầu '
                             'ra chưa biết. Kết nối lại và kiểm tra nguồn trước khi chạy tiếp.')
        if operation != 'measure':
            return
        if words[cm.read_index('ModeEcho')] != 1:
            raise ValueError('CPU không ở chế độ điều khiển từ PC (ModeEcho ≠ 1); đầu ra không theo lệnh của PC.')

    def _forget_write(self, pending):
        if pending['operation'] == 'write':
            for offset in range(len(pending['values'])):
                self.bench_image.pop(pending['address'] + offset, None)

    def _bench_fail(self, error):
        seq, self._bench = self._bench, None
        self._bench_timer.stop()
        if seq is not None:
            self.bench_completed.emit(seq['operation'], seq['token'], None, error)

    def _bench_result(self, pending, result, error):
        seq = self._bench
        if error:
            self._forget_write(pending)  # Executed or not is unknown.
            self._bench_fail(error)
            return
        if pending['operation'] == 'write':
            self._last_write_ack = time.monotonic()
            self.bench_written = True
            for offset, word in enumerate(pending['values']):
                self.bench_image[pending['address'] + offset] = word
            if seq is not None:
                seq['writes'].append(dict(address=pending['address'], values=list(pending['values'])))
        else:
            try:
                words = [0] + register_words(result['values'])
                if result['address'] != 1 or len(words) != self.cpu_map.read_count:
                    raise ValueError(f'Phản hồi không đủ mảng Modbus_DI 1–{self.cpu_map.read_count - 1}.')
                self.stm32_snapshot.emit(dict(result, simulation=pending['simulation']))
                if seq is not None:
                    self._check_status(words, seq['operation'])
                    seq['reads'] += 1
                    kind, *rest = seq.pop('pending_read', ('values', []))
                    if kind == 'base':
                        seq['base'] = {sid: self.io_map.module_counter(words, sid)
                                       for sid in self.io_map.modules(rest[0])}
                        seq['base_at'] = time.monotonic()
                    elif kind == 'module':
                        if not self._module_done(seq, words, rest[0], rest[1]):
                            return  # Poll timer started (or sequence failed).
                    else:
                        for sid in rest[0]:
                            seq['values'][sid] = self.io_map.decode(words, sid)
                        seq['timestamp'] = result['timestamp']
                    if kind == 'module':
                        seq['timestamp'] = result['timestamp']
            except (ValueError, KeyError, TypeError) as exc:
                self._bench_fail(str(exc))
                return
        self._bench_step()

    def _module_done(self, seq, words, group, settle_ms):
        """One poll of a ``module`` group. True: values stored, op removed."""
        io = self.io_map
        modules = io.modules(group)
        states = {sid: io.module_ready(words, seq.get('base', {}), sid) for sid in modules}
        settled = time.monotonic() - seq.get('base_at', 0) >= settle_ms / 1000
        if not (settled and all(fresh for fresh, _ in states.values())):
            if time.monotonic() > seq['module']['deadline']:
                stale = ', '.join(f"{sid} ({io.inputs[sid]['counter']})" for sid, (fresh, _) in states.items()
                                  if not fresh)
                raise ValueError(f'Module đo không cập nhật số đo trong thời gian chờ: {stale}. Kiểm tra module '
                                 'trên bus USART1 của CPU và phần đọc module trong firmware.')
            self._bench_timer.start(MODULE_POLL_MS)
            return False
        invalid = [sid for sid, (_, valid) in states.items() if not valid]
        if invalid:
            raise ValueError('Module đo báo số đo không hợp lệ (MeasValid): ' + ', '.join(invalid))
        seq['ops'].popleft()  # The 'module' op re-queued for polling.
        seq.pop('module', None)
        for sid in group:
            seq['values'][sid] = io.decode(words, sid)
        return True

    def _controller_link_changed(self, state, detail):
        if state != 'open':
            if self._stm32_request is not None and not self._stm32_request['simulation']:
                self.cancel_stm32(detail or 'Mất kết nối COM; kết quả lệnh đang chờ chưa biết, không tự gửi lại.')
            self._controller_request = None
            self.physical_codec.boot_id = None

    def identify_controller(self, node):
        if type(node) is not int or not 1 <= node <= 247:
            raise ValueError('Chọn ID trung tâm 1–247 trong Chi tiết.')
        if self._controller_request is not None:
            raise ValueError('Đang chờ phản hồi trung tâm.')
        self._controller_session = secrets.randbits(32) or 1
        self._controller_sequence = 0
        self._controller_node = node
        self.physical_codec.boot_id = None
        self._send_controller('connect')

    def snapshot_controller(self):
        if self.physical_codec.boot_id is None:
            raise ValueError('Hãy xác minh A45 trước khi đọc trạng thái.')
        self._send_controller('snapshot')

    def _send_controller(self, operation):
        if self._controller_request is not None:
            raise ValueError('Đang chờ phản hồi trung tâm.')
        self._controller_sequence += 1
        frame = self.physical_codec.request(operation, {}, self._controller_session,
                                            self._controller_sequence, self._controller_node)
        self._controller_request = (operation, frame)
        self._controller_sent_at = time.monotonic()
        try:
            self.serial_connection.exchange_frame(encode_frame(frame))
        except ValueError:
            self._controller_request = None
            raise

    def _controller_received(self, raw, error):
        pending, self._controller_request = self._controller_request, None
        if pending is None:
            return
        operation, frame = pending
        result = None
        if not error:
            try:
                result = self.physical_codec.decode_response(raw, frame, sent_at=self._controller_sent_at)
            except ValueError as exc:
                error = str(exc)
                self.close_serial()
        self.controller_completed.emit(operation, result, error)

    def prepare(self, token, epoch):
        return self.communication.submit("prepare", {"token": token}, epoch=epoch)

    def apply(self, test, step, token, epoch):
        if step["capability"] not in self.profile.hardware["capabilities"]:
            raise ValueError("Thiết bị không hỗ trợ thao tác")
        return self.communication.submit("apply", {
            "token": token, "case": f"{test['id']}/{step['id']}", "actions": step["actions"],
        }, epoch=epoch)

    def poll(self, epoch):
        return self.communication.submit("snapshot", priority=2, epoch=epoch)

    def finish(self, token, epoch):
        self.communication.discard_pending()
        return self.communication.submit("finish", {"token": token}, priority=0, epoch=epoch)

    def decode(self, payload):
        return decode_snapshot(payload, self.signals)
