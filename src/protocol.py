"""STM32 CPU register codec (two banks, test-runner map) and Modbus RTU framing helpers."""
import math
import struct

from PySide6.QtSerialBus import QModbusDataUnit

from src.common.stm32 import DEFAULT_CPU_MAP


def register_words(values):
    words = list(values)
    if any(type(v) is not int or not 0 <= v <= 0xFFFF for v in words):
        raise ValueError('Thanh ghi raw phải là số nguyên 0–65535.')
    return words


def encode_int16(value):
    if type(value) is not int or not -32768 <= value <= 32767:
        raise ValueError('Giá trị int16 phải từ -32768 đến 32767.')
    return value & 0xFFFF


def decode_int16(word):
    register_words([word])
    return word - 65536 if word & 0x8000 else word


def pack_data_t(data):
    """20 peripheral bytes, low byte first INSIDE each big-endian Modbus word."""
    data = bytes(data)
    if len(data) > 20:
        raise ValueError('DataT tối đa 20 byte.')
    return list(struct.unpack('<10H', data.ljust(20, b'\0')))


def unpack_data_r(words):
    words = register_words(words)
    if len(words) != 10:
        raise ValueError('DataR cần đúng 10 thanh ghi.')
    return struct.pack('<10H', *words)  # CDN does not define valid receive length.


def encode_encoder(period_ms, pulses, forward=True):
    if type(period_ms) is not int or not 4 <= period_ms <= 0x3FFF or period_ms % 4:
        raise ValueError('Chu kỳ encoder phải là bội số 4 ms, từ 4 đến 16380.')
    if type(pulses) is not int or not 1 <= pulses <= 65535:
        raise ValueError('Số xung encoder phải từ 1 đến 65535.')
    return [0x8000 | (0x4000 if forward else 0) | period_ms, pulses]


def stm32_write_words(address, values, limit=DEFAULT_CPU_MAP.write_count):
    """Validate a DO write: index 0 is reserved, the run must fit ``limit`` words."""
    words = register_words(values)
    if not isinstance(address, int) or isinstance(address, bool) or address < 1 or not words or address + len(words) > limit:
        raise ValueError(f'Vùng ghi STM32 chỉ có địa chỉ 1–{limit - 1}; địa chỉ 0 dành riêng.')
    return words


STATUS_REGISTERS = ('BoardErr', 'LoopCnt', 'ModeEcho', 'BootId')


def decode_stm32(words, cpu_map=DEFAULT_CPU_MAP):
    """Decode a full DI bank (index 0 = Null) by register NAME of ``cpu_map``
    (positions differ between firmware maps)."""
    words = register_words(words)
    if len(words) != cpu_map.read_count:
        raise ValueError(f'Mảng đọc {cpu_map.name} cần {cpu_map.read_count} phần tử, gồm Null tại 0.')

    def word(name):
        return words[cpu_map.read_index(name)]
    resistance = word('Ohm_val')
    metric = resistance >> 14
    amount = (resistance & 0x3FFF) / 100.0
    decoded = {
        'adc_volts': [decode_int16(word(f'ADC{i}_val')) / 100.0 for i in range(5)],
        'resistance_ohms': None if metric == 3 else amount * (1, 1000, 1000000)[metric],
        'resistance_quality': 'overrange' if metric == 3 else 'valid',
        'din_levels': [(word('DIN') >> bit) & 1 for bit in range(10)],
        'encoder_count': decode_int16(word('DataI1')),
        'encoder_a': word('DataI2'), 'encoder_b': word('DataI3'),
        'encoder_num_pulse': decode_int16(word('DataI4')),
        'ssi_ident': word('DataI5'),
        # Low byte first inside each word; the valid length is unknown (CDN).
        'received': {name: struct.pack(f'<{count}H', *words[first:first + count])
                     for name, first, count in cpu_map.uart_buffers},
        'received_length': None,
    }
    if all(cpu_map.has_read(name) for name in STATUS_REGISTERS):
        decoded['status'] = {name: word(name) for name in STATUS_REGISTERS}
    return decoded


class UnsupportedSignal(ValueError):
    """The configured hardware cannot drive or measure this signal."""


class Stm32IoMap:
    """Logical bench signals <-> CPU DO/DI words. Pure mapping, no I/O.

    An *image* is ``{DO address: uint16}`` for the registers the runner owns.
    Register names resolve through the firmware map (``hardware.cpu_map``);
    entries stay ``assumed`` until verified on the bench; this class never
    decides that an output is safe.

    Output kinds:
    - ``bit``: relay/DOUT bit(s) that switch a fixed source (``on_value``);
      ``bits`` (list) switches several relays together (e.g. three phases);
      ``off_value`` (optional) or ``None`` opens it.
    - ``pin``: one bench pin wired to a signal-relay matrix board. Each matrix
      input carries a ready-made source (fixed level, ground, DAC, pulse). The
      pin is connected to at most one input at a time; ``None`` leaves it open.

    Input kinds read over FC03: ``adc`` (CPU ADC behind a MUX channel),
    ``module`` (reading an external meter sends to the CPU, with a validity
    bit and an update counter; optionally behind a MUX channel), ``link``.
    ``manual`` inputs are entered by the operator.

    Several MUX registers (one per RLMUX board) may exist: an input names its
    board with ``mux_register`` (default: the first). Measuring selects that
    register's channel and leaves every other MUX register idle.

    ``hold_registers`` (e.g. Power) keep their value between tests: the
    *signal* safe image releases matrix/MUX/DAC but keeps those words.
    """

    def __init__(self, io, cpu_map=DEFAULT_CPU_MAP):
        self.cpu_map = cpu_map
        self.slave = io['slave']
        self.write_count = cpu_map.write_count
        self.mux_registers = list(io.get('mux_registers') or [io['mux_register']])
        self.mux_addresses = {name: self.address(name) for name in self.mux_registers}
        self.mux = self.mux_addresses[self.mux_registers[0]]
        layout = io.get('mux_layout', {})
        self.mux_banks = layout.get('banks', 1)
        self.mux_bank_bits = layout.get('bank_bits', 16)
        self.mux_idle = layout.get('idle_channel', 0)
        # Valid channels per bank (RLMUX: 32; its firmware does not bound-check).
        self.mux_channel_count = layout.get('channels', 1 << self.mux_bank_bits)
        self.mux_settle_ms = io['mux_settle_ms']
        self.di_update_ms = io.get('di_update_ms', 0)
        # Break-before-make: opened relays must be executed by the MCU loop
        # before new ones close (never two sources on one pin / AC 36+22 V).
        self.break_ms = io.get('break_ms', self.di_update_ms)
        self.dac = io.get('dac')
        self.interlocks = [list(group) for group in io.get('interlocks', [])]
        self.inputs = io['inputs']
        self.outputs = dict(io.get('outputs', {}))
        self.outputs.update(self._matrix_pins(io))
        self._boards = {board['id']: board for board in io.get('matrix_boards', [])}
        base = {**io['safe_state'], **io['session']}
        self._base = {self.address(name): value for name, value in base.items()}
        self.relay_registers = {self.address(register) for entry in self.outputs.values()
                                for register, _ in self.points(entry)}
        self.hold_addresses = [self.address(name) for name in io.get('hold_registers', [])]

    def address(self, name):
        """DO index of a CPU register (KeyError if the firmware map lacks it)."""
        return self.cpu_map.write_index(name)

    @staticmethod
    def _matrix_pins(io):
        sources = io.get('sources', {})
        pins = {}
        for board in io.get('matrix_boards', []):
            inputs = board['size']['inputs']
            for output, sid in board['outputs'].items():
                entry = dict(kind='pin', levels=[], dac=None, status=board['status'],
                             board=board['id'], output=int(output))
                if board['status'] == 'unsupported':
                    entry['reason'] = board['reason']
                for number, name in board['inputs'].items():
                    index = (int(output) - 1) * inputs + int(number) - 1  # layout "out*N+in"
                    point = dict(register=board['registers'][index // 16], bit=index % 16, source=name,
                                 input=int(number))
                    if sources[name].get('dac'):
                        entry['dac'] = point
                    else:
                        entry['levels'].append(dict(point, value=sources[name]['value']))
                pins[sid] = entry
        return pins

    @staticmethod
    def bits(entry):
        """Bits of a ``bit`` output (``bits`` list or a single ``bit``)."""
        return list(entry['bits']) if 'bits' in entry else [entry['bit']]

    @classmethod
    def points(cls, entry):
        """(register, bit) contacts an output owns; none when unsupported."""
        if entry.get('status') == 'unsupported':
            return []
        if entry.get('kind') == 'bit':
            return [(entry['register'], bit) for bit in cls.bits(entry)]
        if entry.get('kind') == 'pin':
            return [(p['register'], p['bit']) for p in entry['levels'] + ([entry['dac']] if entry['dac'] else [])]
        return []

    def safe_image(self):
        """Session registers (Mode=1 …) plus every owned output switched off."""
        return dict(self._base)

    def image_known(self, image):
        return set(self._base) <= set(image or {})

    def signal_safe_image(self, current):
        """Safe image that keeps the ``hold_registers`` words of ``current``
        (supplies stay on between tests); full safe image if ``current`` is unknown."""
        safe = self.safe_image()
        if self.image_known(current):
            for address in self.hold_addresses:
                safe[address] = current[address]
        return safe

    def held(self, image):
        """True when a hold register (supply relays) is non-zero in ``image``,
        or unknown (missing)."""
        return any(image.get(address, 1) != 0 for address in self.hold_addresses) if self.hold_addresses else False

    def _output(self, sid):
        entry = self.outputs.get(sid)
        if entry is None:
            raise ValueError(f'Chưa ánh xạ tín hiệu yêu cầu {sid} vào thanh ghi STM32.')
        if entry['status'] == 'unsupported':
            raise UnsupportedSignal(f"{sid}: {entry['reason']}")
        return entry

    def _input(self, sid):
        entry = self.inputs.get(sid)
        if entry is None:
            raise ValueError(f'Chưa ánh xạ tín hiệu đo {sid} vào thanh ghi STM32.')
        if entry['status'] == 'unsupported':
            raise UnsupportedSignal(f"{sid}: {entry['reason']}")
        return entry

    def input_kind(self, sid):
        return self._input(sid).get('kind')

    def _is_set(self, image, point):
        return image.get(self.address(point['register']), 0) >> point['bit'] & 1

    def _set(self, image, register, bit, on):
        address = self.address(register)
        word = image.get(address, 0)
        image[address] = word | 1 << bit if on else word & ~(1 << bit) & 0xFFFF

    def _dac_count(self, sid, value):
        dac = self.dac
        if not dac['min'] - 1e-9 <= value <= dac['max'] + 1e-9:
            raise ValueError(f"{sid}: {value:g} V không có nguồn sẵn và ngoài dải DAC {dac['min']:g}…{dac['max']:g} V.")
        count = round((value - dac['offset']) / dac['scale'])
        if not dac['count_min'] <= count <= dac['count_max']:
            raise ValueError(f'{sid}: mã DAC {count} ngoài giới hạn phần cứng.')
        return count

    def apply(self, image, actions):
        """New image with actions added; raises instead of clamping/guessing."""
        image = dict(image)
        for action in actions:
            sid, value = action['signal'], action['value']
            entry = self._output(sid)
            if entry['kind'] == 'bit':
                if value is None or ('off_value' in entry and math.isclose(value, entry['off_value'], abs_tol=1e-9)):
                    for bit in self.bits(entry):
                        self._set(image, entry['register'], bit, False)
                elif math.isclose(value, entry['on_value'], abs_tol=1e-9):
                    for bit in self.bits(entry):
                        self._set(image, entry['register'], bit, True)
                else:
                    raise ValueError(f"{sid}: tiếp điểm chỉ cấp {entry['on_value']:g}, không đặt được {value:g}.")
                continue
            for register, bit in self.points(entry):  # One source per pin: release all first.
                self._set(image, register, bit, False)
            if value is None:
                continue  # Open circuit.
            level = next((p for p in entry['levels'] if math.isclose(p['value'], value, abs_tol=1e-9)), None)
            if level is not None:
                self._set(image, level['register'], level['bit'], True)
                continue
            if entry['dac'] is None or self.dac is None:
                raise ValueError(f'{sid}: không có nguồn {value:g} V nối tới chân này.')
            word = encode_int16(self._dac_count(sid, value))
            dac = self.address(self.dac['register'])
            for other_sid, other in self.outputs.items():
                if (other_sid != sid and other.get('kind') == 'pin' and other.get('dac')
                        and other['status'] != 'unsupported' and self._is_set(image, other['dac'])
                        and image.get(dac, 0) != word):
                    raise ValueError(f'{sid} và {other_sid} cần hai mức khác nhau trên cùng một DAC.')
            self._set(image, entry['dac']['register'], entry['dac']['bit'], True)
            image[dac] = word
        for group in self.interlocks:
            active = [sid for sid in group if sid in self.outputs
                      and any(self._is_set(image, dict(register=r, bit=b)) for r, b in self.points(self.outputs[sid]))]
            if len(active) > 1:
                raise ValueError('Liên động: không được bật đồng thời ' + ' và '.join(active) + '.')
        return image

    def writes(self, old, new):
        """Changed words of ``new`` as contiguous (address, words) runs.

        ``old=None`` means the MCU state is unknown: write every owned register.
        """
        runs = []
        for address in sorted(new):
            if old is not None and old.get(address) == new[address]:
                continue
            if runs and runs[-1][0] + len(runs[-1][1]) == address:
                runs[-1][1].append(new[address])
            else:
                runs.append((address, [new[address]]))
        return [(address, stm32_write_words(address, words, self.write_count)) for address, words in runs]

    def phases(self, old, new):
        """Break-before-make: ``[opened, new]`` when relays both open and close.

        The runner waits ``break_ms`` after the opening write before closing,
        so the MCU never drives an old and a new source together.
        """
        if old is None:
            return [new]
        opened = dict(old)
        for address in self.relay_registers & set(new):
            opened[address] = old.get(address, 0) & new[address]
        closes = any(new[a] & ~opened.get(a, 0) for a in self.relay_registers & set(new))
        if opened == old or not closes:
            return [new]
        return [opened, new]

    def unsupported(self, actions=(), signals=()):
        reasons = []
        for sid, table in [(a['signal'], self.outputs) for a in actions] + [(s, self.inputs) for s in signals]:
            entry = table.get(sid)
            if entry is not None and entry['status'] == 'unsupported':
                reason = f"{sid}: {entry['reason']}"
                if reason not in reasons:
                    reasons.append(reason)
        return reasons

    def verification(self, actions=(), signals=()):
        """Mapping entries a run relies on that are not yet 'verified'.

        Used to gate runs on real hardware (AGENTS.md: only mappings checked
        on the bench). Returns human-readable reasons; empty = all verified."""
        pending = []

        def note(label, status):
            if status != 'verified' and label not in pending:
                pending.append(label)
        for sid in dict.fromkeys(a['signal'] for a in actions):
            entry = self.outputs.get(sid)
            if entry is None:
                continue
            note(f'{sid} ({entry["status"]})', entry['status'])
            if entry.get('kind') == 'pin':
                board = self._boards.get(entry['board'], {})
                note(f'bo matrix {entry["board"]} ({board.get("status")})', board.get('status'))
                if entry.get('dac') is not None and self.dac is not None:
                    note(f'DAC ({self.dac.get("status")})', self.dac.get('status'))
        for sid in dict.fromkeys(signals):
            entry = self.inputs.get(sid)
            if entry is not None and entry.get('kind') != 'manual':
                note(f'{sid} ({entry["status"]})', entry['status'])
        return pending

    def mux_word(self, entry=None):
        """MUX word selecting ``entry``'s channel; other banks stay idle."""
        word = 0
        for bank in range(self.mux_banks):
            channel = (entry['mux'] if entry is not None and entry.get('mux') is not None
                       and entry.get('mux_bank', 0) == bank else self.mux_idle)
            word |= channel << (bank * self.mux_bank_bits)
        return word

    def mux_register_of(self, entry):
        return entry.get('mux_register', self.mux_registers[0])

    def mux_channels(self, word):
        """Channel per bank encoded in a MUX word."""
        mask = (1 << self.mux_bank_bits) - 1
        return [(word >> (bank * self.mux_bank_bits)) & mask for bank in range(self.mux_banks)]

    def bad_mux_channel(self, address, values):
        """(word, channel) of the first MUX word in a write that selects a
        channel the RLMUX firmware would index out of range; None if safe."""
        for mux in self.mux_addresses.values():
            if address <= mux < address + len(values):
                word = values[mux - address]
                bad = [c for c in self.mux_channels(word) if c >= self.mux_channel_count]
                if bad:
                    return word, bad[0]
        return None

    def mux_select(self, image, register, word):
        """Image with ``register`` = ``word`` and every other MUX register idle."""
        target = dict(image)
        idle = self.mux_word()
        for name, address in self.mux_addresses.items():
            target[address] = word if name == register else idle
        return target

    def groups(self, signals):
        """[((MUX register, word) | None, [signals])]; one FC03 per group."""
        groups = {}
        for sid in signals:
            entry = self._input(sid)
            if entry['kind'] not in ('adc', 'link', 'module'):
                raise ValueError(f'{sid}: kiểu đo {entry["kind"]} không đọc qua FC03 thường.')
            key = None
            if entry['kind'] in ('adc', 'module') and entry.get('mux') is not None:
                key = (self.mux_register_of(entry), self.mux_word(entry))
            groups.setdefault(key, []).append(sid)
        return list(groups.items())

    def modules(self, signals):
        """Inputs among ``signals`` read from an external meter (``module``)."""
        return [sid for sid in signals if self._input(sid).get('kind') == 'module']

    def module_ready(self, words, base, sid):
        """(fresh, valid) of a module input: its update counter advanced by at
        least two since ``base`` (a full meter reading after the selection)
        and its validity bit is set."""
        entry = self._input(sid)
        counter = words[self.cpu_map.read_index(entry['counter'])]
        valid = words[self.cpu_map.read_index(entry.get('valid_register', 'MeasValid'))] >> entry['valid_bit'] & 1
        return ((counter - base.get(sid, counter)) & 0xFFFF) >= 2, bool(valid)

    def module_counter(self, words, sid):
        return words[self.cpu_map.read_index(self._input(sid)['counter'])]

    def decode(self, words, sid):
        """Physical value from a DI snapshot (index 0 = Null)."""
        entry = self._input(sid)
        if entry['kind'] == 'link':
            return 1  # Only the fact that a valid FC03 reply arrived.
        raw = words[self.cpu_map.read_index(entry['register'])]
        value = decode_int16(raw) if entry['signed'] else raw
        return round(value * entry['scale'] + entry.get('offset', 0), 9)

    def encode_input(self, sid, value):
        """Inverse of decode, saturating like an ADC. Simulator use only."""
        entry = self._input(sid)
        count = round((value - entry.get('offset', 0)) / entry['scale'])
        if entry['signed']:
            return encode_int16(max(-32768, min(32767, count)))
        return max(0, min(0xFFFF, count))

    def inverse(self, image):
        """Requested stimuli visible in a DO image. Simulator use only.

        A pin with two closed inputs (a short between sources) maps to ``None``.
        """
        active = {}
        for sid, entry in self.outputs.items():
            if entry['status'] == 'unsupported':
                continue
            if entry['kind'] == 'bit':
                states = [self._is_set(image, dict(register=entry['register'], bit=b)) for b in self.bits(entry)]
                if all(states):
                    active[sid] = entry['on_value']
                elif any(states):
                    active[sid] = None  # Only some phases closed: abnormal, matches nothing.
                continue
            closed = [p for p in entry['levels'] if self._is_set(image, p)]
            dac_on = entry['dac'] is not None and self._is_set(image, entry['dac'])
            if len(closed) + dac_on > 1:
                active[sid] = None
            elif closed:
                active[sid] = closed[0]['value']
            elif dac_on:
                count = decode_int16(image.get(self.address(self.dac['register']), 0))
                active[sid] = round(self.dac['offset'] + self.dac['scale'] * count, 9)
        return active


def validate_write_ack(response, address, values):
    """Qt result() is invalid for writes: validate the raw FC06/FC16 echo."""
    function = 6 if len(values) == 1 else 16
    tail = values[0] if function == 6 else len(values)
    return (response.isValid() and response.functionCode().value == function
            and bytes(response.data()) == struct.pack('>HH', address, tail))


def make_read_unit(slave, function, address, count):
    """Read-only diagnostics. Addresses are PDU offsets (zero-based)."""
    for value, lower, upper, label in (
        (slave, 1, 247, 'Slave ID'),
        (address, 0, 65535, 'Địa chỉ zero-based'),
        (count, 1, 125, 'Số thanh ghi'),
    ):
        if type(value) is not int or not lower <= value <= upper:
            raise ValueError(f'{label} phải từ {lower} đến {upper}.')
    if type(function) is not int or function not in (3, 4):
        raise ValueError('Chỉ hỗ trợ đọc FC03/FC04.')
    if address + count > 65536:
        raise ValueError('Vùng đọc vượt quá địa chỉ 65535.')
    kind = QModbusDataUnit.HoldingRegisters if function == 3 else QModbusDataUnit.InputRegisters
    return QModbusDataUnit(kind, address, count)


def crc16_modbus(data):
    """Modbus RTU CRC16 (poly 0xA001, init 0xFFFF); sent low byte first."""
    crc = 0xFFFF
    for byte in bytes(data):
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def rtu_adu(slave, pdu):
    """Slave ID + PDU (function code + data, big-endian words) + CRC16 (Lo, Hi)."""
    body = bytes([slave]) + bytes(pdu)
    return body + struct.pack('<H', crc16_modbus(body))


def split_rtu_adu(raw):
    """(slave, pdu) of a complete RTU frame; ValueError on short frame or bad CRC."""
    raw = bytes(raw)
    if len(raw) < 4:
        raise ValueError('Khung RTU quá ngắn.')
    if struct.unpack('<H', raw[-2:])[0] != crc16_modbus(raw[:-2]):
        raise ValueError('Sai CRC16.')
    return raw[0], raw[1:-2]


def rtu_request_pdu(function, address, values=None, count=None):
    """PDU a Modbus master sends: FC03/FC04 read, FC06 single write, FC16 multiple write."""
    if function in (3, 4):
        return struct.pack('>BHH', function, address, count)
    if function == 6:
        return struct.pack('>BHH', 6, address, values[0])
    return struct.pack('>BHHB', 16, address, len(values), 2 * len(values)) + struct.pack(f'>{len(values)}H', *values)

