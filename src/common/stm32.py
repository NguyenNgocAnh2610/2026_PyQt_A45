"""STM32 CPU USART2 contract. Indices are zero-based Modbus PDU addresses.

Keep the two banks independent, just like Modbus_DO and Modbus_DI in C.
Changing one bank must never shift or alias the other bank.

Register map of firmware "CPUv1.1 For DK_QDT", grouped map of 2026-11-25
(PM_STM32, Inc/System_Register.h): DO 40 words (MUX…MUX4 11–14, Power 15,
Matrix of four RLMatrix boards 21–28, CDT 29), DI 54 words (13–19 reserved,
always 0, ex CPU-read meter block removed 2026-12-14; DIN 20, UART buffers
27–49, status BoardErr/LoopCnt/ModeEcho/BootId 50–53), arrays of 64 words. Slave ID = 8 + board ID switch.
``hardware.cpu_map`` names the map (only "CPUv1.1"; the CPUv1.0 firmware was
retired 2026-12-06). Code resolves registers by name (``CpuMap.write_index``).
"""
from dataclasses import dataclass, field


DEFAULT_SLAVE = 11  # A45 CPU board: 8 + ID switch 3. Profiles set their own (stm32_io.slave).

# Test-runner I/O map (hardware.stm32_io). A mapping is 'assumed' until checked
# on the real bench; 'unsupported' means the hardware cannot drive/measure it.
IO_STATUSES = ('verified', 'assumed', 'unsupported')


@dataclass(frozen=True)
class CpuMap:
    """One firmware's register layout. ``write_names[i]`` names DO index i.

    ``array_words``: size of mod_buf_to_write/mod_buf_to_read in the firmware
    (room for registers a profile proposes as a firmware extension).
    ``uart_buffers``: DI receive buffers {name: (first index, words)}.
    ``forwards``: what the CPU main loop sends to its own sub-boards every
    pass, in order: ((CPU registers), board, sub-board slave ID, frames).
    The PC never talks to these boards; an absent one costs one master
    timeout (``t_timeout`` = 100 ms) per frame per loop.
    """
    name: str
    write_names: tuple
    read_names: tuple
    bench_writable: frozenset
    array_words: int
    uart_buffers: tuple  # ((name, first, words), ...)
    notes: str = ''
    forwards: tuple = ()
    _write_index: dict = field(default=None, compare=False, repr=False)
    _read_index: dict = field(default=None, compare=False, repr=False)

    def __post_init__(self):
        object.__setattr__(self, '_write_index', {n: i for i, n in enumerate(self.write_names)})
        object.__setattr__(self, '_read_index', {n: i for i, n in enumerate(self.read_names)})

    @property
    def write_count(self):
        return len(self.write_names)

    @property
    def read_count(self):
        return len(self.read_names)

    def write_index(self, name):
        """DO index of a register name; KeyError if this firmware lacks it."""
        return self._write_index[name]

    def read_index(self, name):
        return self._read_index[name]

    def has_read(self, name):
        return name in self._read_index


MATRIX_REGISTERS = ('Matrix0', 'Matrix1', 'Matrix2_0', 'Matrix2_1', 'Matrix3_0', 'Matrix3_1', 'Matrix4_0', 'Matrix4_1')
MUX_REGISTERS = ('MUX', 'MUX2', 'MUX3', 'MUX4')
# Order = firmware struct order = Modbus index (main.c memcpy's the whole array).
_V11_DO = (('Null', 'Mode', 'Plan', 'Block', 'Cabinet', 'Status', 'DisplayOut', 'DAC_val', 'DOUT', 'SW01', 'SW02')
           + MUX_REGISTERS + ('Power', 'DataO1', 'DataO2', 'DataO3', 'DataO4', 'DataO5')
           + MATRIX_REGISTERS + ('CDT',) + tuple(f'DataT{i}' for i in range(10)))
_V11_DI = (('Null', 'Mode', 'Plan', 'Block', 'Cabinet', 'Status', 'DisplayIN',
            'ADC0_val', 'ADC1_val', 'ADC2_val', 'ADC3_val', 'ADC4_val', 'Ohm_val',
            # 13–19: reserved, always 0. Was the meter block read by the CPU (I_AC/I_DC/U_AC/MeasValid/Cnt_*),
            # removed 2026-12-14 (meters are read by the PC on its own RS485 bus); kept so DIN/DataR/status
            # addresses do not move.
            'Reserved13', 'Reserved14', 'Reserved15', 'Reserved16', 'Reserved17', 'Reserved18', 'Reserved19',
            'DIN', 'DataI1', 'DataI2', 'DataI3', 'DataI4', 'DataI5', 'CDN')
           + tuple(f'DataR1_{i}' for i in range(5)) + tuple(f'DataR2_{i}' for i in range(5))
           + tuple(f'DataR3_{i}' for i in range(8)) + tuple(f'DataR4_{i}' for i in range(5))
           + ('BoardErr', 'LoopCnt', 'ModeEcho', 'BootId'))
# BoardErr (firmware BERR_*: sub-boards that did not answer the CPU)
# is shown raw only; the PC does not judge it (sub-boards are the CPU's business).

CPU_V11 = CpuMap(
    name='CPUv1.1',
    write_names=_V11_DO,
    read_names=_V11_DI,
    # Registers the test runner may own. DataO1/DataO2 (self-clearing encoder
    # command), DataO3 (SSI re-muxes UART pins), CDT/DataT (repeating UART send)
    # and Null are never written by the runner.
    bench_writable=frozenset(('Mode', 'Plan', 'Block', 'Cabinet', 'Status', 'DisplayOut', 'DAC_val', 'DOUT',
                              'SW01', 'SW02', 'Power', 'DataO4', 'DataO5') + MUX_REGISTERS + MATRIX_REGISTERS),
    array_words=64,
    uart_buffers=(('DataR1', 27, 5), ('DataR2', 32, 5), ('DataR3', 37, 8), ('DataR4', 45, 5)),
    notes=('CPUv1.1 For DK_QDT, bản đồ gom nhóm 2026-11-25: MUX…MUX4 11–14, Power 15, Matrix 4 bo 21–28, CDT 29; '
           'DI: 13–19 dự phòng (luôn 0), trạng thái 50–53; slave = 8 + công tắc ID trên bo.'),
    # main.c vòng while(1): Matrix 1–4 → MUX 1–4 → Power; HMI/bo switch không gửi.
    forwards=((('Matrix0', 'Matrix1'), 'RLMatrix 1', 6, 1), (('Matrix2_0', 'Matrix2_1'), 'RLMatrix 2', 7, 1),
              (('Matrix3_0', 'Matrix3_1'), 'RLMatrix 3', 8, 1), (('Matrix4_0', 'Matrix4_1'), 'RLMatrix 4', 9, 1),
              (('MUX',), 'RLMUX 1', 10, 1), (('MUX2',), 'RLMUX 2', 11, 1),
              (('MUX3',), 'RLMUX 3 (dự phòng)', 12, 1), (('MUX4',), 'RLMUX 4 (dự phòng)', 13, 1),
              (('Power',), 'RLPW', 3, 1)),
)

CPU_MAPS = {m.name: m for m in (CPU_V11,)}
DEFAULT_CPU_MAP = CPU_V11


def cpu_map_for(hardware):
    """Register map a profile's hardware.json selects (default CPUv1.1)."""
    name = (hardware or {}).get('cpu_map', DEFAULT_CPU_MAP.name)
    if name not in CPU_MAPS:
        raise ValueError(f'cpu_map không hỗ trợ: {name} (có: {", ".join(CPU_MAPS)})')
    return CPU_MAPS[name]


@dataclass
class Stm32RegisterBanks:
    # Raw uint16 storage: signed conversion belongs to protocol.py.
    cpu_map: CpuMap = DEFAULT_CPU_MAP
    mod_buf_to_write: list = None
    mod_buf_to_read: list = None
    staged: set = field(default_factory=set)
    source: object = None  # (simulation, slave); never mix two devices' data.
    read_valid: bool = False
    received_at: float = 0.0
    received_clock: str = ''  # Wall-clock time of the last read, shown in the dialog.
    last_ack: object = None  # Receipt of captured request, not output state.
    # Last RTU frames per source {simulation: {'TX': bytes, 'RX': bytes}},
    # rebuilt from the PDU with a recomputed CRC (Qt hides raw bytes).
    frames: dict = field(default_factory=dict)
    message: str = 'Chưa đọc STM32; mảng ghi chỉ là bản nháp.'

    def __post_init__(self):
        if self.mod_buf_to_write is None:
            self.mod_buf_to_write = [0] * self.cpu_map.write_count
        if self.mod_buf_to_read is None:
            self.mod_buf_to_read = [0] * self.cpu_map.read_count

    def invalidate(self):
        self.read_valid = False
        self.received_at = 0.0
        self.received_clock = ''
        self.last_ack = None
