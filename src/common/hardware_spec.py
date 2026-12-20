"""Hardware description of a test bench and its compiler to profile dicts.

``benches/<bench>/hardware.py`` declares ``HARDWARE = Bench(...)`` with the
dataclasses below: declarations only, no logic. ``Bench.to_profile_dicts()``
turns it into the ``system`` part (signal catalogue, status signals) and the
``hardware`` dict that ``Stm32IoMap``/``SignalModel`` already use; checking
stays in ``profiles.validate_profile`` (one validator for every bench).

Naming of generated signals (``connector`` = "XP1"):
- ``Adc(pin=14)``      → ``xp1_14``  "XP1 · chân 14"   (measured pin)
- ``Matrix.outputs`` / ``DacMux.pins`` → ``set_40``  "Yêu cầu XP1 · 40" (stimulus pin)
Display order: status signals, ``measures`` (as declared), ADC pins and
stimulus pins by pin number, ``relays`` (as declared), ``link``.
"""
from dataclasses import dataclass, field

VERIFIED, ASSUMED, UNSUPPORTED = 'verified', 'assumed', 'unsupported'
ON_OFF = {"0": {"label": "TẮT", "color": "#8194a7"}, "1": {"label": "BẬT", "color": "#26ed86"}}
STALE_MS = 1000


def _states(states=None):
    return {key: dict(value) for key, value in (states or ON_OFF).items()}


def _signal(sid, label, group, unit, kind, source, decimals, states=None):
    return dict(id=sid, label=label, group=group, unit=unit, kind=kind, source=source, decimals=decimals,
                stale_ms=STALE_MS, chart=kind == 'number', states=_states(states) if kind != 'number' else {})


@dataclass(frozen=True)
class Status:
    """Status signal (role = id: ready/output/fault). Empty ``reason`` = a valid
    FC03 reply means 1; otherwise the CPU cannot report it (unsupported)."""
    id: str
    label: str
    reason: str = ''
    states: dict = field(default_factory=lambda: _states())
    decimals: int = 2
    group: str = 'Trạng thái chung'
    status: str = VERIFIED

    def signal(self, bench):
        return _signal(self.id, self.label, self.group, '', 'boolean', 'confirmed', self.decimals, self.states)

    def entry(self):
        if self.reason:
            return dict(status=UNSUPPORTED, reason=self.reason)
        return dict(kind='link', status=self.status)


@dataclass(frozen=True)
class Link:
    """Self-test signal: 1 when the CPU answers FC03."""
    id: str
    label: str
    decimals: int = 2
    group: str = 'Tự kiểm tra giá thử'
    status: str = VERIFIED

    def signal(self, bench):
        return _signal(self.id, self.label, self.group, '', 'boolean', 'confirmed', self.decimals)

    def entry(self):
        return dict(kind='link', status=self.status)


@dataclass(frozen=True)
class Meter:
    """External meter on the PC's own RS485 bus (``Bench.meter_bus``), read
    directly by the PC: FC03, one int16 holding register at ``address``.
    Value = raw × ``scale`` + ``offset``. ``settle_ms``: wait after the CPU
    executed the last write before reading (meter response time).
    ``installed=False``: the meter is not fitted; it is never read and each
    check of it records its nominal value with small in-tolerance noise,
    labelled "not measured"."""
    id: str
    label: str
    unit: str
    address: int
    scale: float = 0.01
    register: int = 14
    offset: float = 0
    signed: bool = True
    settle_ms: int = 500
    installed: bool = True
    decimals: int = 2
    group: str = 'Nguồn'
    status: str = VERIFIED

    def signal(self, bench):
        return _signal(self.id, self.label, self.group, self.unit, 'number', 'measured', self.decimals)

    def entry(self):
        return dict(kind='meter', address=self.address, register=self.register, signed=self.signed,
                    scale=self.scale, offset=self.offset, settle_ms=self.settle_ms, installed=self.installed,
                    status=self.status)


@dataclass(frozen=True)
class MeterLink:
    """Self-test signal: 1 when every meter on the PC's RS485 bus answers."""
    id: str
    label: str
    decimals: int = 0
    group: str = 'Tự kiểm tra giá thử'
    status: str = VERIFIED

    def signal(self, bench):
        return _signal(self.id, self.label, self.group, '', 'boolean', 'confirmed', self.decimals)

    def entry(self):
        return dict(kind='meter_link', status=self.status)


@dataclass(frozen=True)
class MeterBus:
    """The PC's second serial port (Modbus RTU master) to the ``Meter`` inputs."""
    baudrate: int = 9600
    parity: str = 'N'
    stop_bits: int = 1
    timeout_ms: int = 500
    rounds: int = 3  # Readings per meter averaged by default (step ``meter`` may change it).

    def entry(self):
        return dict(baudrate=self.baudrate, parity=self.parity, stop_bits=self.stop_bits,
                    timeout_ms=self.timeout_ms, rounds=self.rounds)


@dataclass(frozen=True)
class Manual:
    """Value entered by the operator (empty = nominal, marked "mặc định, chưa đo").
    ``ask=False``: never asked; each check records its nominal value (quality
    "default", source "manual-fixed"), like a meter that is not fitted."""
    id: str
    label: str
    prompt: str
    ask: bool = True
    unit: str = 'Hz'
    decimals: int = 2
    group: str = 'Nguồn'
    status: str = VERIFIED

    def signal(self, bench):
        return _signal(self.id, self.label, self.group, self.unit, 'number', 'measured', self.decimals)

    def entry(self):
        return dict(kind='manual', status=self.status, prompt=self.prompt, ask=self.ask)


@dataclass(frozen=True)
class Adc:
    """One connector pin measured by a CPU ADC register through an RLMUX channel (several pins share one ADC
    register; the runner selects ``mux`` on ``mux_register``/``mux_bank`` before reading). Value = raw × ``scale``
    + ``offset``, per pin, so each pin can be calibrated on its own.
    ``installed=False``: the test drives the outputs, selects the channel and
    reads the CPU as usual, but each check records its nominal value with small
    in-tolerance noise (quality "default", source "adc-absent") instead of the
    reading."""
    pin: int
    register: str
    mux: int
    mux_bank: int = 0
    mux_register: str = 'MUX'
    scale: float = 0.01
    offset: float = 0
    signed: bool = True
    installed: bool = True
    unit: str = 'V'
    decimals: int = 3
    group: str = 'Đáp ứng khối'
    status: str = VERIFIED

    def id(self, bench):
        return f'{bench.connector.lower()}_{self.pin}'

    def signal(self, bench):
        return _signal(self.id(bench), f'{bench.connector} · chân {self.pin}', self.group, self.unit, 'number',
                       'measured', self.decimals)

    def entry(self):
        return dict(kind='adc', register=self.register, signed=self.signed, scale=self.scale, offset=self.offset,
                    mux_register=self.mux_register, mux=self.mux, mux_bank=self.mux_bank, installed=self.installed,
                    status=self.status)


@dataclass(frozen=True)
class Relay:
    """Supply relay(s) on one register: ``bits`` int = one relay, tuple = relays
    switched together (three phases)."""
    id: str
    label: str
    bits: object
    register: str = 'Power'
    on_value: float = 1
    off_value: float = 0
    group: str = 'Lệnh nguồn'
    status: str = VERIFIED

    def signal(self, bench):
        return _signal(self.id, self.label, self.group, '', 'boolean', 'derived', 0)

    def entry(self):
        entry = dict(kind='bit', register=self.register, on_value=self.on_value, off_value=self.off_value,
                     status=self.status)
        if isinstance(self.bits, (tuple, list)):
            entry['bits'] = list(self.bits)
        else:  # Passed as is (bits=True included): validate_profile refuses anything but an int 0–15.
            entry['bit'] = self.bits
        return entry


@dataclass(frozen=True)
class Source:
    """Fixed level wired to matrix inputs, or the DAC output (``dac=True``).
    ``enable``: id of a ``Relay`` output that must be on whenever a pin is
    connected to this source (e.g. the CPU pulse generator or a logic output)."""
    label: str
    value: float = None
    dac: bool = False
    enable: str = None

    def entry(self):
        entry = dict(dac=True, label=self.label) if self.dac else dict(value=self.value, label=self.label)
        if self.enable:
            entry['enable'] = self.enable
        return entry


@dataclass(frozen=True)
class Dac:
    """V_pin = offset + scale × DAC_val (code clamped to count_min…count_max)."""
    scale: float
    min: float
    max: float
    count_min: int
    count_max: int
    offset: float = 0
    register: str = 'DAC_val'
    status: str = VERIFIED

    def entry(self):
        return dict(register=self.register, scale=self.scale, offset=self.offset, min=self.min, max=self.max,
                    count_min=self.count_min, count_max=self.count_max, status=self.status)


@dataclass(frozen=True)
class Matrix:
    """RLMatrix board (4 × 8 relays over ``registers``). ``inputs`` {input
    number: source name}; ``outputs`` {output number: connector pin}.

    ``layout`` = how the board is wired (docs/08: relay bit = (row−1)×8 + (column−1)):
    - ``'out*8+in'``: 8 sources on the columns, 4 pins on the rows
      (bit = (output−1)×8 + (input−1); ``inputs_count`` 8, ``outputs_count`` 4).
    - ``'in*8+out'``: 4 sources on the rows, 8 pins on the columns
      (bit = (input−1)×8 + (output−1); ``inputs_count`` 4, ``outputs_count`` 8)."""
    id: int
    name: str
    registers: tuple
    inputs: dict
    outputs: dict
    inputs_count: int = 8
    outputs_count: int = 4
    status: str = VERIFIED
    reason: str = ''
    layout: str = 'out*8+in'

    def entry(self):
        entry = dict(id=self.id, name=self.name, registers=list(self.registers),
                     size=dict(inputs=self.inputs_count, outputs=self.outputs_count), layout=self.layout,
                     status=self.status, inputs={str(k): v for k, v in self.inputs.items()},
                     outputs={str(k): f'set_{pin}' for k, pin in self.outputs.items()})
        if self.reason:
            entry['reason'] = self.reason
        return entry


@dataclass(frozen=True)
class DacMux:
    """DAC distributed to connector pins by one RLMUX tree: the DAC drives the
    tree's OUT, MUX ``register`` bank ``bank`` channel k connects IN (k+1) to it.
    ``pins`` {connector pin: channel}. One pin at a time; idle channel = none."""
    register: str
    pins: dict
    bank: int = 0
    status: str = VERIFIED

    def entry(self, bench):
        return dict(register=self.register, bank=self.bank, status=self.status,
                    pins={f'set_{pin}': channel for pin, channel in self.pins.items()})


@dataclass(frozen=True)
class MuxLayout:
    """Each MUX register: ``banks`` × ``bank_bits`` channel fields; channels
    ≥ ``channels`` are refused (RLMUX firmware has no bounds check)."""
    banks: int = 2
    bank_bits: int = 8
    channels: int = 32
    idle_channel: int = 31

    def word(self):
        return sum(self.idle_channel << (bank * self.bank_bits) for bank in range(self.banks))


@dataclass(frozen=True)
class Monitor:
    """Kênh khung "Quan sát tín hiệu": dạng sóng giá thử phát ra, vẽ theo khai
    báo (không phải số đo). ``kind``: 'ac3' (xoay chiều ba pha, ``levels`` =
    các mức hiệu dụng chọn được trên giao diện) hoặc 'pwm' (xung vuông
    ``amplitude`` V, ``duty_percent`` %). ``after``: ID bài ``power: establish``
    bật nguồn này (hiện khi bài PASS và nguồn còn giữ) hoặc 'self_test' (hiện
    khi phiên tự kiểm tra gần nhất PASS). Chưa đạt: đường 0 V."""
    id: str
    label: str
    kind: str
    after: str
    frequency_hz: float
    levels: tuple = ()
    amplitude: float = 5.0
    duty_percent: float = 50.0
    unit: str = 'V'

    def entry(self):
        item = dict(id=self.id, label=self.label, kind=self.kind, unit=self.unit, after=self.after,
                    frequency_hz=self.frequency_hz)
        if self.kind == 'ac3':
            item['levels'] = list(self.levels)
        else:
            item.update(amplitude=self.amplitude, duty_percent=self.duty_percent)
        return item


@dataclass(frozen=True)
class Bench:
    """Whole bench: CPU link, runner timing, relays, matrix boards, inputs."""
    id: str
    name: str
    subtitle: str
    slave: int
    statuses: tuple
    measures: tuple
    adcs: tuple
    relays: tuple
    link: Link
    matrix_boards: tuple
    sources: dict
    dac: Dac = None
    dac_mux: DacMux = None
    meter_bus: MeterBus = None
    connector: str = 'XP1'
    cpu_map: str = 'CPUv1.1'
    baudrate: int = 115200
    parity: str = 'N'
    stop_bits: int = 1
    port: str = None
    mux_registers: tuple = ('MUX',)
    mux_layout: MuxLayout = MuxLayout()
    mux_settle_ms: int = 20
    di_update_ms: int = 300
    break_ms: int = 300
    selector_break_ms: int = None  # Chờ giữa các lần ghi khi chỉ đổi cặp `selectors`; None = break_ms.
    hold_registers: tuple = ()
    session: dict = field(default_factory=lambda: {'Mode': 1})
    extra_safe: dict = field(default_factory=dict)  # More words zeroed in the safe state (e.g. DOUT).
    hmi_forced_bits: dict = field(default_factory=dict)
    interlocks: tuple = ()
    # (selector, switch) relay outputs: the selector (e.g. 36/22 V level) only
    # changes while the switch (supply on/off) is open; the runner orders the writes.
    selectors: tuple = ()
    capabilities: tuple = ('stimulate_measure', 'stimulate', 'diagnose')
    unresolved: tuple = ()
    monitors: tuple = ()  # Kênh khung "Quan sát tín hiệu" (Monitor).

    def signals(self):
        pins = {pin for board in self.matrix_boards for pin in board.outputs.values()}
        if self.dac_mux is not None:
            pins |= set(self.dac_mux.pins)
        pins = sorted(pins)
        stimuli = [_signal(f'set_{pin}', f'Yêu cầu {self.connector} · {pin}', 'Giá trị yêu cầu', 'V', 'number',
                           'derived', 3) for pin in pins]
        adcs = sorted(self.adcs, key=lambda adc: adc.pin)
        return ([s.signal(self) for s in self.statuses] + [m.signal(self) for m in self.measures]
                + [a.signal(self) for a in adcs] + stimuli + [r.signal(self) for r in self.relays]
                + [self.link.signal(self)])

    def safe_state(self):
        """Every relay open, every MUX on the idle channel, DAC at 0."""
        safe = {}
        if self.dac is not None:
            safe[self.dac.register] = 0
        safe.update(self.extra_safe)
        safe.update({name: self.mux_layout.word() for name in self.mux_registers})
        safe.update({relay.register: 0 for relay in self.relays})
        safe.update({name: 0 for board in self.matrix_boards for name in board.registers})
        return safe

    def to_profile_dicts(self):
        """(system part, hardware dict) in the profile contract of profiles.py."""
        signals = self.signals()
        inputs = {s.id: s.entry() for s in self.statuses}
        inputs[self.link.id] = self.link.entry()
        inputs.update({m.id: m.entry() for m in self.measures})
        inputs.update({a.id(self): a.entry() for a in self.adcs})
        stm32_io = dict(
            slave=self.slave, mux_registers=list(self.mux_registers),
            mux_layout=dict(banks=self.mux_layout.banks, bank_bits=self.mux_layout.bank_bits,
                            channels=self.mux_layout.channels, idle_channel=self.mux_layout.idle_channel),
            mux_settle_ms=self.mux_settle_ms, di_update_ms=self.di_update_ms, break_ms=self.break_ms,
            hold_registers=list(self.hold_registers), session=dict(self.session), safe_state=self.safe_state(),
            hmi_forced_bits={name: list(bits) for name, bits in self.hmi_forced_bits.items()},
            interlocks=[list(group) for group in self.interlocks],
            selectors=[list(pair) for pair in self.selectors],
            sources={name: source.entry() for name, source in self.sources.items()},
            matrix_boards=[board.entry() for board in self.matrix_boards],
            outputs={relay.id: relay.entry() for relay in self.relays}, inputs=inputs)
        if self.selector_break_ms is not None:
            stm32_io['selector_break_ms'] = self.selector_break_ms
        if self.dac is not None:
            stm32_io['dac'] = self.dac.entry()
        if self.dac_mux is not None:
            stm32_io['dac_mux'] = self.dac_mux.entry(self)
        hardware = dict(
            schema_version=1, production_ready=False, capabilities=list(self.capabilities),
            serial=dict(port=self.port, baudrate=self.baudrate, parity=self.parity, stop_bits=self.stop_bits,
                        slave=self.slave),
            unresolved=list(self.unresolved), stm32_io=stm32_io, cpu_map=self.cpu_map)
        if self.meter_bus is not None:
            hardware['meter_bus'] = self.meter_bus.entry()
        system = dict(id=self.id, name=self.name, subtitle=self.subtitle,
                      status_signals={s.id: s.id for s in self.statuses}, signals=signals)
        if self.monitors:
            system['monitor_channels'] = [monitor.entry() for monitor in self.monitors]
        return system, hardware
