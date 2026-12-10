"""Giá thử A45: CPU STM32 "CPUv1.1 For DK_QDT" (bản đồ gom nhóm 2026-11-25) + bo con.

Chỉ khai báo, không có logic; kiểm tra tập trung ở src/common/profiles.py.
Bảng phân bổ đi dây: `Yeu cau gia thu.md` mục 9; bản đồ thanh ghi: mục 11.
Mọi ánh xạ `verified` theo quyết định người dùng (2026-11-25): người dùng tự đo kiểm
khi gắn CPU và bo con. Với giá thử khác, ghi status=ASSUMED cho ánh xạ chưa kiểm.
"""
from src.common.hardware_spec import (ASSUMED, Adc, Bench, Dac, Link, Manual, Matrix, Module, MuxLayout, Relay,  # noqa: F401
                                      Source, Status)

FAULT_STATES = {"0": {"label": "BÌNH THƯỜNG", "color": "#26ed86"}, "1": {"label": "LỖI", "color": "#ff6579"}}

HARDWARE = Bench(
    id='a45',
    name='GIÁ THỬ A45',
    subtitle='TESTBENCH AUTOMATION',
    connector='XP1',
    # Slave = 8 + công tắc ID = 11. Bo con trên bus USART1 của CPU: RLPW 3,
    # RLMatrix 6–9, RLMUX 10–13, module đo (chung bus). PC chỉ nói chuyện với CPU.
    cpu_map='CPUv1.1',
    slave=11,
    baudrate=115200,
    # Mỗi RLMUX: byte thấp = kênh MUX1, byte cao = MUX2; kênh 31 hở hết (an toàn = 0x1F1F).
    # Firmware RLMUX không kiểm giới hạn → phần mềm chặn kênh ≥ 32 ở mọi thanh ghi MUX.
    # RLMUX 1: MUX1 → ADC3, MUX2 → ADC4. RLMUX 2: MUX1 chọn pha cho module áp AC. RLMUX 3–4 dự phòng.
    mux_registers=('MUX', 'MUX2', 'MUX3', 'MUX4'),
    mux_layout=MuxLayout(banks=2, bank_bits=8, channels=32, idle_channel=31),
    mux_settle_ms=20,
    # Chờ từ ACK ghi cuối tới khi DI phản ánh lệnh (≥ 2 vòng lặp CPU). 1500 ms do chỉ cắm CPU
    # (vòng lặp ~0,7 s vì bo con vắng); chỉnh theo LoopCnt đo được khi cắm đủ bo.
    di_update_ms=1500,
    # Ngắt trước đóng sau: lớn hơn một vòng lặp CPU + thời gian nhả rơ-le.
    break_ms=1500,
    # Nguồn (RLPW) giữ giữa các bài; chỉ ngắt khi hết lượt tự động, Dừng, bài nguồn FAIL,
    # Ngắt nguồn, ngắt kết nối hoặc đóng ứng dụng.
    hold_registers=('Power',),
    session={'Mode': 1, 'Plan': 2},
    # An toàn: mọi rơ-le mở, mọi MUX kênh 31, DAC_val = 0, nguồn tắt (tự sinh) và thêm DOUT = 0.
    extra_safe={'DOUT': 0},
    # Khi Mode ≠ 1 hoặc sau reset, HMI của CPU tự bật Power bit 7–9 → không dùng.
    hmi_forced_bits={'Power': (7, 8, 9)},
    interlocks=(('ac_36v', 'ac_22v'),),
    unresolved=(
        'Bản đồ CPUv1.1 gom nhóm 2026-11-25 (firmware PM_STM32 đã sửa): PC chỉ dùng được với firmware CPU bản mới.',
        'Mọi ánh xạ stm32_io đánh dấu verified theo yêu cầu người dùng (2026-11-25) để chạy mạch thật; '
        'bảng phân bổ đi dây ở Yeu cau gia thu.md mục 9.',
        'Module đo dòng AC/DC và áp AC: firmware CPU chưa đọc module thật; MODULE_PLACEHOLDER 1 gán giá trị chuẩn '
        'theo bit Power (không phải số đo).',
        'PC chỉ làm việc với CPU: không xét BoardErr (bo con do CPU quản lý), bài chạy được khi chưa cắm bo con.',
        'di_update_ms/break_ms = 1500 ms vì mới chỉ cắm CPU (vòng lặp ~0,7 s do bo con vắng, +100 ms mỗi bo bật '
        'cờ USE_* mà không trả lời). Chỉnh theo chu kỳ đo được (DI LoopCnt) khi cắm đủ bo.',
    ),

    statuses=(
        Status('ready', 'Sẵn sàng'),  # Chỉ là FC03 hợp lệ; MCU không có cờ sẵn sàng riêng.
        Status('output', 'Đầu ra xác nhận', reason='CPU không báo trạng thái đầu ra đã thực thi.'),
        Status('fault', 'Bảo vệ', reason='CPU không có tín hiệu bảo vệ/fault cho PC.', states=FAULT_STATES),
    ),

    # Hiển thị theo thứ tự khai báo. Module đo trên bus USART1 của CPU: hợp lệ = MeasValid bit,
    # mới = bộ đếm Cnt_* tăng ≥ 2. settle_ms theo module (cần chỉnh khi có module thật).
    # Tần số (NG-04): người vận hành nhập; bỏ trống = giá trị danh định, ghi "mặc định, chưa đo".
    measures=(
        Module('ac_current', 'Dòng AC', 'A', 'I_AC', scale=0.001, valid_bit=0, counter='Cnt_I_AC', settle_ms=300),
        Module('dc_current', 'Dòng DC (nguồn +27 V)', 'A', 'I_DC', scale=0.001, valid_bit=1, counter='Cnt_I_DC',
               settle_ms=300),
        # Một module áp AC cho 3 pha: RLMUX 2 (ID 11) MUX1 kênh 0/1/2 đưa pha A/B/C vào → DI U_AC (0,01 V).
        Module('ac_A', 'Điện áp pha A', 'V', 'U_AC', scale=0.01, valid_bit=2, counter='Cnt_U_AC', settle_ms=500,
               mux_register='MUX2', mux=0, decimals=3),
        Manual('hz_A', 'Tần số pha A', 'Tần số pha A đo trên oxilo'),
        Module('ac_B', 'Điện áp pha B', 'V', 'U_AC', scale=0.01, valid_bit=2, counter='Cnt_U_AC', settle_ms=500,
               mux_register='MUX2', mux=1, decimals=3),
        Manual('hz_B', 'Tần số pha B', 'Tần số pha B đo trên oxilo'),
        Module('ac_C', 'Điện áp pha C', 'V', 'U_AC', scale=0.01, valid_bit=2, counter='Cnt_U_AC', settle_ms=500,
               mux_register='MUX2', mux=2, decimals=3),
        Manual('hz_C', 'Tần số pha C', 'Tần số pha C đo trên oxilo'),
    ),

    # Chân XP1 đo qua RLMUX 1 (ID 10), raw/100 V: MUX1 (bank 0) → ADC3 ±12 V; MUX2 (bank 1) → ADC4 ±7,5 V (mức nhỏ).
    adcs=(
        Adc(14, 'ADC3_val', mux=0), Adc(26, 'ADC3_val', mux=1), Adc(29, 'ADC3_val', mux=2),
        Adc(49, 'ADC3_val', mux=3), Adc(50, 'ADC3_val', mux=4), Adc(51, 'ADC3_val', mux=5),
        Adc(52, 'ADC3_val', mux=6), Adc(56, 'ADC3_val', mux=7), Adc(63, 'ADC3_val', mux=8),
        Adc(25, 'ADC4_val', mux=0, mux_bank=1), Adc(34, 'ADC4_val', mux=1, mux_bank=1),
        Adc(37, 'ADC4_val', mux=2, mux_bank=1), Adc(48, 'ADC4_val', mux=3, mux_bank=1),
    ),

    # RLPW (ID 3): RL(k+1) = bit k của Power. Bit 7–9 trống (HMI ép).
    relays=(
        Relay('ac_36v', 'Lệnh nguồn AC 3 pha ~36 V / 1000 Hz (3 rơ-le)', bits=(0, 1, 2)),  # RL1–RL3, pha A/B/C.
        Relay('ac_22v', 'Lệnh nguồn AC 3 pha ~22 V / 1000 Hz (3 rơ-le)', bits=(3, 4, 5)),  # RL4–RL6.
        Relay('dc_27v', 'Lệnh nguồn DC +27 V', bits=6),                                   # RL7.
        Relay('dc_15v_pos', 'Lệnh nguồn DC +15 V', bits=10),                              # RL11.
        Relay('dc_15v_neg', 'Lệnh nguồn DC −15 V', bits=11),                              # RL12.
    ),

    link=Link('diag_link', 'Truyền thông CPU'),  # FC03 tới STM32 hợp lệ.

    # Nguồn nối vào đầu vào các bo RLMatrix.
    sources={
        'P3V': Source('+3 V từ nguồn ngoài có sẵn', 3),
        'N3V': Source('−3 V từ nguồn ngoài có sẵn', -3),
        'GND': Source('Đất chung giá thử (mức 0)', 0),
        'DAC': Source('DAC PA4 qua tầng khuếch đại (mức nhỏ |U| ≤ 1,5 V)', dac=True),
        'PULSE': Source('Xung vuông 10 kHz 4,5 Vpp từ bo tạo xung có sẵn', 4.5),
        'V27': Source('27 V (lệnh 27V-KOM) từ nguồn ngoài có sẵn', 27),
        'V5': Source('5 V (lệnh CX3) từ nguồn ngoài có sẵn', 5),
    },
    # KT-01: tầng khuếch đại hệ số 1, có trừ 1,62 V: V_XP1 = −DAC_val × 1,55 mV (dải ±1,55 V, bước 1,55 mV).
    # Firmware: V(PA4) = 1,62 − DAC_val/1000 × 1,55, tự kẹp 0–3,3 V. Cần đo bảng 5 điểm để hiệu chuẩn.
    dac=Dac(scale=-0.00155, min=-1.5, max=1.5, count_min=-1000, count_max=1000),

    # RLMatrix ID 6–9 (CPU gửi mỗi vòng). Rơ-le RL(k+1) = bit k = (đầu ra−1)×8 + (đầu vào−1).
    # inputs {đầu vào: nguồn}, outputs {đầu ra: chân XP1}.
    matrix_boards=(
        Matrix(6, 'Matrix tín hiệu 1', ('Matrix0', 'Matrix1'),
               inputs={1: 'P3V', 2: 'N3V', 3: 'DAC', 4: 'GND'}, outputs={1: 40, 2: 41, 3: 42, 4: 22}),
        Matrix(7, 'Matrix tín hiệu 2', ('Matrix2_0', 'Matrix2_1'),
               inputs={1: 'P3V', 2: 'N3V', 3: 'GND', 4: 'PULSE'}, outputs={1: 32, 2: 54, 3: 43, 4: 44}),
        Matrix(8, 'Matrix tín hiệu 3', ('Matrix3_0', 'Matrix3_1'),
               inputs={1: 'V27', 2: 'GND', 3: 'V5'}, outputs={1: 4, 2: 12, 3: 13, 4: 15}),
        Matrix(9, 'Matrix tín hiệu 4', ('Matrix4_0', 'Matrix4_1'),
               inputs={1: 'GND'}, outputs={1: 23}),
    ),
)
