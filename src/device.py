"""Semantic bench operations; no UI state or verdicts."""
from collections import deque
import math
import time
from PySide6.QtCore import QObject, Signal, QTimer

from src.communication import SerialConnection
from src.protocol import stm32_write_words, make_read_unit, register_words, Stm32IoMap
from src.common.serial import SerialSettings
from src.common.stm32 import DEFAULT_SLAVE, cpu_map_for
from src.common.testing import TRANSACTION_TIMEOUT_MS

TRANSACTION_BUDGET_S = .5  # Watchdog allowance per planned Modbus transaction.
METER_ROUNDS = 3  # Readings per meter averaged when the step does not say otherwise.
from src.simulator import Stm32Simulator, Stm32RtuSlave, MeterRtuBus
from src.virtual_port import VirtualLine, VIRTUAL_PORT, create_virtual_connection


class Device(QObject):
    stm32_completed = Signal(str, object, str)
    # Test-runner sequences over the two STM32 banks: operation, token, result, error.
    bench_completed = Signal(str, str, object, str)
    stm32_snapshot = Signal(object)

    def __init__(self, profile, parent=None):
        super().__init__(parent)
        self.profile = profile
        self.serial_connection = SerialConnection(self)
        hardware = profile.hardware
        self.cpu_map = cpu_map_for(hardware)
        self.io_map = Stm32IoMap(hardware['stm32_io'], self.cpu_map)
        # Simulation fault scenario (testing.SCENARIOS), injected on the virtual line.
        self.scenario = 'normal'
        self.write_limit = self.cpu_map.write_count  # Highest DO index + 1 a diagnostic write may use.
        timing = profile.fixtures.get('stm32_timing', {})
        # The virtual CPU answers at the profile's slave ID, like the real one.
        self.stm32_simulator = Stm32Simulator(slave=self.io_map.slave, io_map=self.io_map,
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
        # Meters on the PC's own RS485 bus (second COM port), read directly by
        # the PC; simulated by MeterRtuBus behind a second virtual COM port.
        self.meter_bus = hardware.get('meter_bus')
        self.meter_connection = SerialConnection(self)
        self.meter_line = VirtualLine(MeterRtuBus(self.stm32_simulator, self.io_map))
        self.meter_virtual_connection = create_virtual_connection(self, self.meter_line)
        self._meter_request = None
        for link, simulation in ((self.meter_connection, False), (self.meter_virtual_connection, True)):
            link.read_finished.connect(
                lambda result, error, sim=simulation: self._meter_received(result, error, sim))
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
        self.serial_connection.status_changed.connect(self._serial_link_changed)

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

    def meter_settings(self, port, simulation=False, baudrate=None):
        """SerialSettings of the meter bus (profile ``meter_bus`` framing);
        ``baudrate`` (operator choice) overrides the profile's."""
        bus = self.meter_bus or {}
        return SerialSettings('rtu', VIRTUAL_PORT if simulation else port, baudrate or bus.get('baudrate', 9600),
                              parity=bus.get('parity', 'N'), stop_bits=bus.get('stop_bits', 1),
                              timeout_ms=bus.get('timeout_ms', 500))

    def open_meter(self, port, baudrate=None):
        """Open the real meter COM port (asynchronous status on meter_connection)."""
        self.meter_connection.open(self.meter_settings(port, baudrate=baudrate))

    def close_meter(self):
        if self._meter_request is not None and not self._meter_request['simulation']:
            self._meter_request = None
            if self._bench is not None:
                self._bench_fail('Đã đóng COM mô-đun đo; số đo đang chờ bị hủy.')
        self.meter_connection.close()

    def _meter_link(self, simulation):
        if not simulation:
            return self.meter_connection
        if self.meter_virtual_connection.state != 'open':
            self.meter_virtual_connection.open(self.meter_settings(None, simulation=True))
        return self.meter_virtual_connection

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
            self.virtual_line.scenario = self.scenario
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

    # ---- Test-runner sequences ------------------------------------------------
    # Each sequence runs its transactions strictly one at a time, never
    # retries, and stops at the first error. Completion means the MCU ACKed the
    # writes / answered the reads; it does NOT confirm the physical outputs.

    def set_simulation_time_scale(self, scale):
        self.stm32_simulator.time_scale = scale

    def bench_connect(self, token, simulation=True):
        """FC03 only: proves the slave answers; writes nothing. Remembers the
        CPU's BootId (grouped map) to detect a reset later."""
        self.boot_id = None
        return self._bench_begin('connect', token, [('read', [])], simulation)

    def bench_prepare(self, token, actions, simulation=True, keep_hold=False, operation='prepare'):
        """Safe state, then the preparation actions.

        ``keep_hold``: start from the *signal* safe state (supplies in
        ``hold_registers`` stay as the MCU ACKed them). Otherwise, or when the
        DO state is unknown, everything is rewritten from the full safe state
        (Mode=1 written first)."""
        io = self.io_map
        known = io.image_known(self.bench_image)
        if keep_hold and known:
            base = io.signal_safe_image(self.bench_image)
            target = io.apply(base, actions)  # Validate before anything is sent.
            return self._bench_begin(operation, token, [('read', []), ('image', base, False),
                                                        ('image', target, False)], simulation)
        safe = io.safe_image()
        target = io.apply(safe, actions)
        return self._bench_begin(operation, token, [('read', []), ('image', safe, True),
                                                    ('image', target, False)], simulation)

    def bench_apply(self, token, actions, simulation=True, operation='apply'):
        io = self.io_map
        if not set(io.safe_image()) <= set(self.bench_image):
            raise ValueError('Trạng thái DO trên STM32 chưa xác định; cần chuẩn bị lại.')
        target = io.apply(self.bench_image, actions)
        return self._bench_begin(operation, token, [('image', target, False)], simulation)

    def bench_measure(self, token, signals, simulation=True, meter=None, operation='measure'):
        """FC03 per MUX group. ``meter`` inputs are read by the PC on
        its own RS485 bus after ``settle_ms`` from the last write ACK: ``rounds``
        readings averaged, or (``window_ms``) every reading for that long,
        reduced by ``reduce`` (mean/max/min). ``manual`` inputs are entered by
        the operator, never read here. The result also carries ``raw``: the DI
        word of each ``adc`` input and the meter register words read."""
        io = self.io_map
        ops = []
        readable = [s for s in signals if io.input_kind(s) != 'manual']
        meters = io.meters(readable)
        readable = [s for s in readable if s not in meters]
        for mux, group in io.groups(readable):
            if mux is not None:
                ops.append(('mux', mux[0], mux[1]))
            # DI shows new outputs only after the MCU loop ran them (di_update_ms)
            # plus the analog settle, counted from the last write ACK.
            ops.append(('after_ack', io.di_update_ms + io.mux_settle_ms))
            ops.append(('read', group))
        if meters:
            options = dict(meter or {})
            values = [io.inputs[s] for s in meters if io.inputs[s]['kind'] == 'meter']
            settle = options.get('settle_ms', io.di_update_ms + max((e.get('settle_ms', 0) for e in values), default=0))
            ops.append(('after_ack', settle))
            ops.append(('meter', meters, dict(
                rounds=options.get('rounds', (self.meter_bus or {}).get('rounds', METER_ROUNDS)),
                window_ms=options.get('window_ms', 0), reduce=options.get('reduce', 'mean'))))
            if not readable:
                # Meters only: one CPU FC03 still checks BootId/ModeEcho (KN-10),
                # so a CPU reset during the readings is not missed.
                ops.append(('read', []))
        return self._bench_begin(operation, token, ops, simulation)

    def bench_finish(self, token, actions, simulation=True, full=True, operation='finish'):
        """Cleanup actions, then the safe state. ``full=False`` keeps the
        supplies in ``hold_registers`` (signal safe state). Replaces an
        unfinished sequence (operator stop); a transaction already on the wire
        completes first."""
        io = self.io_map
        base = io.safe_image() if full else io.signal_safe_image(self.bench_image)
        ops = [('image', io.apply(base, actions), False)] if actions else []
        ops.append(('image', base, False))
        return self._bench_begin(operation, token, ops, simulation, replace=True)

    def cancel_bench(self):
        """Abandon the runner sequence silently; DO state becomes unknown."""
        self._bench = None
        self._bench_timer.stop()
        self.bench_image = {}
        self._meter_request = None  # A late meter reply is ignored.
        if self._stm32_request is not None and self._stm32_request['owner'] == 'bench':
            self._stm32_request = None  # A late reply is ignored.

    def _bench_begin(self, operation, token, ops, simulation, replace=False):
        if self._bench is not None and not replace:
            raise ValueError('Đang chờ chuỗi giao dịch STM32 trước.')
        if self._stm32_request is not None and self._stm32_request['owner'] != 'bench':
            raise ValueError('Đang chờ giao dịch STM32 chẩn đoán.')
        self._bench_timer.stop()
        self._bench = dict(operation=operation, token=token, ops=deque(ops), simulation=simulation,
                           values={}, raw={}, writes=[], reads=0, timestamp=None)
        self.stm32_simulator.scenario = self.scenario
        if self._stm32_request is None:
            self._bench_timer.start(0)  # Never complete inside the caller.
        return self._plan_seconds(ops)

    def _plan_seconds(self, ops):
        """Longest time the planned sequence may take: TRANSACTION_BUDGET_S per
        transaction plus every planned wait (after_ack, break_ms between
        phases, meter readings). The caller's watchdog uses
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
            elif kind == 'meter':
                per_read = (self.meter_bus or {}).get('timeout_ms', 500) / 1000 + TRANSACTION_BUDGET_S
                addresses = len(self._meter_targets(op[1]))
                total += op[2]['window_ms'] / 1000 + addresses * per_read * (1 if op[2]['window_ms'] else op[2]['rounds'])
            elif kind in ('mux', 'image'):
                target = io.mux_select(image, op[1], op[2]) if kind == 'mux' else op[1]
                previous = None if kind == 'image' and op[2] else image
                wait = io.break_wait(previous, target)
                for index, phase in enumerate(io.phases(previous, target)):
                    if index:
                        total += wait / 1000
                    total += TRANSACTION_BUDGET_S * len(io.writes(previous, phase))
                    previous = phase
                image = dict(target)
        return total

    def _meter_targets(self, signals):
        """[(meter input, address)] a meter op reads: its ``meter`` inputs, or
        every fitted meter of the bus for a ``meter_link`` self-test. A meter
        declared ``installed=False`` is read only when asked by name (channel
        check page); the runner never asks for one."""
        io = self.io_map
        if any(io.inputs[s]['kind'] == 'meter_link' for s in signals):
            return list(io.meter_addresses().items())
        return [(s, io.inputs[s]['address']) for s in signals]

    def _meter_next(self, seq, op):
        """Next meter read of a ``meter`` op, or finish it. True = a read was sent."""
        _, signals, options = op
        state = seq.get('meter')
        if state is None:
            state = seq['meter'] = dict(samples={}, raw={}, queue=deque(), rounds=0, start=time.monotonic())
        if not state['queue']:
            window = options['window_ms']
            more = (time.monotonic() - state['start']) * 1000 < window if window else state['rounds'] < options['rounds']
            if state['rounds'] == 0 or more:
                state['queue'].extend(self._meter_targets(signals))
                state['rounds'] += 1
        if state['queue']:
            sid, address = state['queue'].popleft()
            entry = self.io_map.inputs[sid]
            link = self._meter_link(seq['simulation'])
            if link.state != 'open':
                raise ValueError('COM mô-đun đo chưa mở (chọn "COM đo" khi kết nối Modbus RTU).')
            self._meter_request = dict(sid=sid, address=address, seq=seq, simulation=seq['simulation'])
            try:
                link.read_registers(address, 3, entry['register'], 1)
            except ValueError as error:
                self._meter_request = None
                raise ValueError(f'Mô-đun đo {sid} (địa chỉ {address}): {error}') from error
            return True
        reduce = {'mean': lambda v: sum(v) / len(v), 'max': max, 'min': min}[options['reduce']]
        for sid in signals:
            if self.io_map.inputs[sid]['kind'] == 'meter_link':
                seq['values'][sid] = 1  # Every meter of the bus answered.
            else:
                seq['values'][sid] = round(reduce(state['samples'][sid]), 9)
                seq['raw'][sid] = list(state['raw'][sid])
        seq['timestamp'] = time.monotonic()
        seq.pop('meter', None)
        return False

    def _meter_received(self, result, error, simulation):
        pending, self._meter_request = self._meter_request, None
        if pending is None or pending['simulation'] != simulation:
            return
        seq = self._bench
        if seq is not pending['seq']:
            self._bench_step()  # Replaced (operator stop): continue the new sequence.
            return
        sid, address = pending['sid'], pending['address']
        if error or not result or len(result.get('values', ())) != 1:
            self._bench_fail(f'Mô-đun đo {sid} (địa chỉ {address}) không trả lời đúng: '
                             f'{error or "phản hồi sai"}. Kiểm tra địa chỉ, nguồn và dây RS485 của mô-đun.')
            return
        seq['reads'] += 1
        word = result['values'][0]
        seq['meter']['samples'].setdefault(sid, []).append(self.io_map.meter_value(sid, word))
        seq['meter']['raw'].setdefault(sid, []).append(word & 0xFFFF)
        self._bench_step()

    def _bench_step(self):
        seq = self._bench
        if seq is None or self._stm32_request is not None or self._meter_request is not None:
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
            if op[0] == 'meter':
                try:
                    if self._meter_next(seq, op):
                        seq['ops'].appendleft(op)  # Stays queued until every reading is in.
                        return
                except (ValueError, KeyError) as error:
                    self._bench_fail(str(error))
                    return
                continue
            if op[0] == 'mux':
                op = ('image', io.mux_select(self.bench_image, op[1], op[2]), False)
            if op[0] == 'image':
                # Break-before-make: open relays, wait until the MCU loop has
                # executed that write, then close the new ones.
                previous = None if op[2] else self.bench_image
                expanded = []
                wait = io.break_wait(previous, op[1])
                for index, image in enumerate(io.phases(previous, op[1])):
                    if index:
                        expanded.append(('after_ack', wait))
                    expanded += [('write', address, words) for address, words in io.writes(previous, image)]
                    previous = image
                seq['ops'].extendleft(reversed(expanded))
                continue
            if op[0] == 'read':
                seq['pending_read'] = op[1]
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
            values=seq['values'], raw=seq['raw'], timestamp=seq['timestamp'], writes=seq['writes'],
            reads=seq['reads'], simulation=seq['simulation']), '')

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
        if operation not in ('measure', 'check_read'):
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
                    for sid in seq.pop('pending_read', []):
                        seq['values'][sid] = self.io_map.decode(words, sid)
                        entry = self.io_map.inputs[sid]
                        if entry.get('kind') == 'adc':
                            seq['raw'][sid] = words[self.cpu_map.read_index(entry['register'])]
                    seq['timestamp'] = result['timestamp']
            except (ValueError, KeyError, TypeError) as exc:
                self._bench_fail(str(exc))
                return
        self._bench_step()

    def _serial_link_changed(self, state, detail):
        if state != 'open' and self._stm32_request is not None and not self._stm32_request['simulation']:
            self.cancel_stm32(detail or 'Mất kết nối COM; kết quả lệnh đang chờ chưa biết, không tự gửi lại.')
