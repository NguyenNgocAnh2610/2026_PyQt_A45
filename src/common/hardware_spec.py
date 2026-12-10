"""Hardware description of a test bench and its compiler to profile dicts.

``benches/<bench>/hardware.py`` declares ``HARDWARE = Bench(...)`` with the
dataclasses below: declarations only, no logic. ``Bench.to_profile_dicts()``
turns it into the ``system`` part (signal catalogue, status signals) and the
``hardware`` dict that ``Stm32IoMap``/``SignalModel`` already use; checking
stays in ``profiles.validate_profile`` (one validator for every bench).

Naming of generated signals (``connector`` = "XP1"):
- ``Adc(pin=14)``      → ``xp1_14``  "XP1 · chân 14"   (measured pin)
- ``Matrix.outputs``   → ``set_40``  "Yêu cầu XP1 · 40" (stimulus pin)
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
class Module:
    """External meter read by the CPU: DI value + validity bit + update counter,
    optionally behind a MUX channel (e.g. phase selection)."""
    id: str
    label: str
    unit: str
    register: str
    scale: float
    valid_bit: int
    counter: str
    settle_ms: int
    mux_register: str = None
    mux: int = None
    mux_bank: int = 0
    offset: float = 0
    signed: bool = True
    decimals: int = 2
    group: str = 'Nguồn'
    status: str = VERIFIED

    def signal(self, bench):
        return _signal(self.id, self.label, self.group, self.unit, 'number', 'measured', self.decimals)

    def entry(self):
        entry = dict(kind='module', register=self.register, signed=self.signed, scale=self.scale,
                     offset=self.offset, valid_bit=self.valid_bit, counter=self.counter,
                     settle_ms=self.settle_ms, status=self.status)
        if self.mux is not None:
            entry.update(mux_register=self.mux_register, mux=self.mux, mux_bank=self.mux_bank)
        return entry


@dataclass(frozen=True)
class Manual:
    """Value entered by the operator (empty = nominal, marked "mặc định, chưa đo")."""
    id: str
    label: str
    prompt: str
    unit: str = 'Hz'
    decimals: int = 2
    group: str = 'Nguồn'
    status: str = VERIFIED

    def signal(self, bench):
        return _signal(self.id, self.label, self.group, self.unit, 'number', 'measured', self.decimals)

    def entry(self):
        return dict(kind='manual', status=self.status, prompt=self.prompt)


@dataclass(frozen=True)
class Adc:
    """Connector pin measured by a CPU ADC through an RLMUX channel."""
    pin: int
    register: str
    mux: int
    mux_bank: int = 0
    mux_register: str = 'MUX'
    scale: float = 0.01
    offset: float = 0
    signed: bool = True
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
                    mux_register=self.mux_register, mux=self.mux, mux_bank=self.mux_bank, status=self.status)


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
        if isinstance(self.bits, int):
            entry['bit'] = self.bits
        else:
            entry['bits'] = list(self.bits)
        return entry


@dataclass(frozen=True)
class Source:
    """Fixed level wired to matrix inputs, or the DAC output (``dac=True``)."""
    label: str
    value: float = None
    dac: bool = False

    def entry(self):
        return dict(dac=True, label=self.label) if self.dac else dict(value=self.value, label=self.label)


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
    """RLMatrix board: relay bit = (output−1)×8 + (input−1) over ``registers``.
    ``inputs`` {input number: source name}; ``outputs`` {output number: connector pin}."""
    id: int
    name: str
    registers: tuple
    inputs: dict
    outputs: dict
    inputs_count: int = 8
    outputs_count: int = 4
    status: str = VERIFIED
    reason: str = ''

    def entry(self):
        entry = dict(id=self.id, name=self.name, registers=list(self.registers),
                     size=dict(inputs=self.inputs_count, outputs=self.outputs_count), layout='out*8+in',
                     status=self.status, inputs={str(k): v for k, v in self.inputs.items()},
                     outputs={str(k): f'set_{pin}' for k, pin in self.outputs.items()})
        if self.reason:
            entry['reason'] = self.reason
        return entry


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
    hold_registers: tuple = ()
    session: dict = field(default_factory=lambda: {'Mode': 1})
    extra_safe: dict = field(default_factory=dict)  # More words zeroed in the safe state (e.g. DOUT).
    hmi_forced_bits: dict = field(default_factory=dict)
    interlocks: tuple = ()
    capabilities: tuple = ('stimulate_measure', 'stimulate', 'diagnose')
    unresolved: tuple = ()

    def signals(self):
        pins = sorted(pin for board in self.matrix_boards for pin in board.outputs.values())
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
            sources={name: source.entry() for name, source in self.sources.items()},
            matrix_boards=[board.entry() for board in self.matrix_boards],
            outputs={relay.id: relay.entry() for relay in self.relays}, inputs=inputs)
        if self.dac is not None:
            stm32_io['dac'] = self.dac.entry()
        hardware = dict(
            schema_version=1, production_ready=False, capabilities=list(self.capabilities),
            serial=dict(port=self.port, baudrate=self.baudrate, parity=self.parity, stop_bits=self.stop_bits,
                        slave=self.slave),
            unresolved=list(self.unresolved), stm32_io=stm32_io, cpu_map=self.cpu_map)
        system = dict(id=self.id, name=self.name, subtitle=self.subtitle,
                      status_signals={s.id: s.id for s in self.statuses}, signals=signals)
        return system, hardware
