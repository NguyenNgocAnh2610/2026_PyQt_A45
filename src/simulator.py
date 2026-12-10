"""Device double without Qt: the STM32 CPU slave, register level and RTU bytes."""
import math
import secrets
import struct
import time

from src.protocol import encode_int16, pack_data_t, register_words, rtu_adu, split_rtu_adu
from src.common.stm32 import DEFAULT_SLAVE, DEFAULT_CPU_MAP


class Stm32Simulator:
    """STM32 CPU register-level double, not an electrical simulator.

    Without a bench model, read values are fixed and independent of outputs.
    With ``io_map``/``cases`` (fixtures ``stm32_cases``), the ADC selected by
    the written MUX code returns the unit's demo response to the stimuli
    decoded back from the written DO words, so a wrong bit/route/Mode gives a
    wrong reading. Responses are demo data, never derived from test limits.
    No fabricated command-completion flag or valid UART receive length.

    ``loop_ms`` models the CPU main loop (ASSUMED period, fixtures
    ``stm32_timing``): a Modbus write only lands in ``mod_buf_to_write``; the
    loop copies it to ``Modbus_DO`` at its next start, drives Matrix/MUX/Power over
    USART1, samples the ADC and copies ``Modbus_DI`` to ``mod_buf_to_read`` at
    its end. A DI read therefore reflects the outputs in effect at the start of
    the last *completed* loop: up to two loops after the write ACK.
    ``loop_ms=0`` applies writes instantly (pure codec tests).
    """
    def __init__(self, slave=DEFAULT_SLAVE, io_map=None, cases=(), clock=time.monotonic, loop_ms=0, cpu_map=None):
        self.slave = slave
        self.cpu_map = io_map.cpu_map if io_map is not None else (cpu_map or DEFAULT_CPU_MAP)
        self.write_count = self.cpu_map.write_count
        self.read_count = self.cpu_map.read_count
        self.mod_buf_to_write = [0] * self.write_count
        self.mod_buf_to_read = [0] * self.read_count
        cm = self.cpu_map
        for i, value in enumerate([1234, encode_int16(-567), 2400, 1200, 330]):
            self.mod_buf_to_read[cm.read_index(f'ADC{i}_val')] = value
        self.mod_buf_to_read[cm.read_index('Ohm_val')] = 0x4000 | 470  # 4.70 kOhm
        self.mod_buf_to_read[cm.read_index('DIN')] = 0x03FF
        self.mod_buf_to_read[cm.read_index('DataI1')] = encode_int16(-123)
        _, first, count = cm.uart_buffers[0]
        self.mod_buf_to_read[first:first + count] = pack_data_t(b'STM32 SIM')[:count]
        # Status block (BootId changes at every "boot").
        self.boot_id = secrets.randbits(16) or 1
        self.board_error = 0  # BoardErr word to report (tests set bits to fake an absent board).
        self.module_valid = 0xFFFF  # MeasValid bits to report.
        self.module_stalled = False  # True: meters stop updating (counters frozen).
        self._reads = 0
        if cm.has_read('BootId'):
            self.mod_buf_to_read[cm.read_index('BootId')] = self.boot_id
        self._encoder = (cm.write_index('DataO1'), cm.write_index('DataO2'))
        self.encoder_triggers = 0
        self.io_map = io_map
        self.cases = list(cases)
        self.clock = clock
        self.loop_ms = loop_ms
        self.time_scale = 1.0  # Simulated unit time runs with the runner's ×N.
        self.scenario = 'normal'
        self.fail_signal = None
        self._t0 = clock()
        self._image = tuple(self.mod_buf_to_write)  # Modbus_DO the loop executes.
        self._pending = []  # (effective_at, mod_buf_to_write copy) not yet taken by the loop.
        self._active = {}  # stimulus -> (value, effective_at)

    def _check_slave(self, slave):
        if slave != self.slave:
            raise ValueError('Giả lập: không có phản hồi từ Slave ID này.')

    def read(self, slave):
        """mod_buf_to_read[1..N-1], as FC03 address 1 returns the whole DI bank."""
        self._check_slave(slave)
        return self.read_holding(1, self.read_count - 1)

    def read_holding(self, address, count):
        self._measure_selected()
        return self.mod_buf_to_read[address:address + count]

    def write(self, slave, address, values):
        """FC06/FC16 into mod_buf_to_write, as the firmware callback."""
        self._check_slave(slave)
        words = register_words(values)
        if type(address) is not int or address < 0 or not words or address + len(words) > self.write_count:
            raise ValueError(f'Vùng ghi ngoài mod_buf_to_write[0..{self.write_count - 1}].')
        self.mod_buf_to_write[address:address + len(words)] = words
        # Only the documented auto-clear behavior.
        o1, o2 = self._encoder
        if self.mod_buf_to_write[1] == 1 and self.mod_buf_to_write[o1] & 0x8000 and self.mod_buf_to_write[o2]:
            self.encoder_triggers += 1
            self.mod_buf_to_write[o1] = self.mod_buf_to_write[o2] = 0
        self._pending.append((self._effective_at(self.clock()), tuple(self.mod_buf_to_write)))
        self._sync()

    def _effective_at(self, t):
        """Start of the first loop that copies a write made at ``t``."""
        if not self.loop_ms:
            return t
        loop = self.loop_ms / 1000
        return self._t0 + (math.floor((t - self._t0) / loop) + 1) * loop

    def _sample_at(self, now):
        """Start of the last completed loop, whose DI copy a read returns."""
        if not self.loop_ms:
            return now
        loop = self.loop_ms / 1000
        return self._t0 + (math.floor((now - self._t0) / loop) - 1) * loop

    def _sync(self):
        sample = self._sample_at(self.clock())
        while self._pending and self._pending[0][0] <= sample:
            at, image = self._pending.pop(0)
            previous = self._active
            self._active = {sid: previous[sid] if sid in previous and previous[sid][0] == value else (value, at)
                            for sid, value in self._stimuli(image).items()}
            self._image = image
        return sample

    def _stimuli(self, image):
        if self.io_map is None or image[1] != 1:  # Mode = DO index 1 in every map.
            return {}
        return self.io_map.inverse({a: image[a] for a in range(1, len(image))})

    def stimuli(self):
        """Stimuli the MCU applies now: only in Mode=1 (AutoComputer)."""
        self._sync()
        return self._stimuli(self._image)

    def _measure_selected(self):
        sample = self._sync()
        cm = self.cpu_map
        self._reads += 1
        # Completed main loops (or reads, without a loop model).
        loops = round((sample - self._t0) / (self.loop_ms / 1000)) if self.loop_ms else self._reads
        if cm.has_read('LoopCnt'):
            self.mod_buf_to_read[cm.read_index('LoopCnt')] = loops & 0xFFFF
            self.mod_buf_to_read[cm.read_index('ModeEcho')] = self._image[1]
            self.mod_buf_to_read[cm.read_index('BoardErr')] = self.board_error
            self.mod_buf_to_read[cm.read_index('BootId')] = self.boot_id
        if self.io_map is None:
            return
        counters = set()
        for sid, entry in self.io_map.inputs.items():
            if entry['status'] == 'unsupported' or entry.get('kind') not in ('adc', 'module'):
                continue
            if entry['kind'] == 'module':
                counters.add(entry['counter'])
            if entry.get('mux') is not None:
                selected = self._image[self.io_map.mux_addresses[self.io_map.mux_register_of(entry)]]
                if selected != self.io_map.mux_word(entry):
                    continue
            if self._image[1] != 1:
                continue  # MCU follows the HMI, not the PC: no PC stimulus.
            self.mod_buf_to_read[cm.read_index(entry['register'])] = self.io_map.encode_input(
                sid, self.response(sid, sample))
        if counters and cm.has_read('MeasValid'):
            # Meters on the CPU's USART1 bus: one complete reading per loop.
            self.mod_buf_to_read[cm.read_index('MeasValid')] = self.module_valid
            if not self.module_stalled:
                for name in counters:
                    self.mod_buf_to_read[cm.read_index(name)] = loops & 0xFFFF

    def response(self, sid, now=None):
        """Most specific fixture case matching the active stimuli (0 if none).

        A DAC level matches its case within half a DAC step (quantization);
        a shorted pin (two sources, value ``None``) matches nothing.
        """
        now = self.clock() if now is None else now
        dac = self.io_map.dac if self.io_map is not None else None
        tolerance = abs(dac['scale']) / 2 + 1e-9 if dac else 1e-6
        best = None
        for case in self.cases:
            when = case['when']
            if sid not in case['measure'] or not all(
                    k in self._active and self._active[k][0] is not None
                    and math.isclose(self._active[k][0], v, abs_tol=tolerance) for k, v in when.items()):
                continue
            since = max((self._active[k][1] for k in when), default=now)
            if (now - since) * 1000 * self.time_scale < case.get('after_ms', 0):
                continue
            rank = (len(when), case.get('after_ms', 0))
            if best is None or rank > best[0]:
                best = (rank, case['measure'][sid])
        value = 0.0 if best is None else best[1]
        if self.scenario == 'fail':
            self.fail_signal = self.fail_signal or sid
            if sid == self.fail_signal:
                value += 1.0  # Demo deviation, far outside every ±0.2 limit.
        return value


class Stm32RtuSlave:
    """STM32 CPU Modbus RTU slave (FreeModbus) seen from the wire: RTU bytes in,
    RTU bytes out, or ``None`` for silence.

    - Wrong CRC, another slave ID or a broadcast: frame dropped, no reply.
    - FC03 reads ``mod_buf_to_read``; FC06/FC16 write ``mod_buf_to_write``;
      address = array index (the FreeModbus +1/-1 cancel out).
    - Exception 03 for a bad quantity/length, 02 outside the register map
      (54 DI / 40 DO; the firmware arrays hold 64 words but nothing is
      mapped past the map), 01 for any other function code. The
      firmware also accepts FC17; the PC never sends it, so it is not simulated.
    """
    def __init__(self, simulator):
        self.simulator = simulator

    def handle(self, raw):
        try:
            slave, pdu = split_rtu_adu(raw)
        except ValueError:
            return None
        sim = self.simulator
        if slave != sim.slave or not pdu:
            return None
        function = pdu[0]

        def exception(code):
            return rtu_adu(slave, bytes([function | 0x80, code]))

        if function == 3:
            if len(pdu) != 5:
                return exception(3)
            address, count = struct.unpack('>HH', pdu[1:])
            if not 1 <= count <= 125:
                return exception(3)
            if address + count > sim.read_count:
                return exception(2)
            words = sim.read_holding(address, count)
            return rtu_adu(slave, struct.pack('>BB', 3, 2 * count) + struct.pack(f'>{count}H', *words))
        if function == 6:
            if len(pdu) != 5:
                return exception(3)
            address, value = struct.unpack('>HH', pdu[1:])
            if address >= sim.write_count:
                return exception(2)
            sim.write(slave, address, [value])
            return rtu_adu(slave, pdu)  # FC06 echoes the request.
        if function == 16:
            if len(pdu) < 6:
                return exception(3)
            address, count, size = struct.unpack('>HHB', pdu[1:6])
            if not 1 <= count <= 120 or size != 2 * count or len(pdu) != 6 + size:
                return exception(3)
            if address + count > sim.write_count:
                return exception(2)
            sim.write(slave, address, list(struct.unpack(f'>{count}H', pdu[6:])))
            return rtu_adu(slave, struct.pack('>BHH', 16, address, count))
        return exception(1)

