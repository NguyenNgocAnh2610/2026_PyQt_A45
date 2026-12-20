"""Giá thử A45: CPU STM32 "CPUv1.1 For DK_QDT" (bản đồ gom nhóm 2026-11-25) + bo con + mô-đun đo RS485.

Chỉ khai báo, không có logic; kiểm tra tập trung ở src/common/profiles.py.
Phân bổ đấu dây (bản chốt 2026-12-13): docs/09_DAU_DAY_A45_v2.xlsx (trang Dau_day, Mo_dun, Bai_do, Van_de)
và docs/09_PHAN_BO_DAU_DAY_A45.md; bản đồ thanh ghi CPU: `Yeu cau gia thu.md` mục 11.
Mọi ánh xạ `verified` theo quyết định người dùng: người dùng tự đo kiểm khi gắn CPU, bo con và mô-đun.
Với giá thử khác, ghi status=ASSUMED cho ánh xạ chưa kiểm.
"""
from src.common.hardware_spec import (ASSUMED, Adc, Bench, Dac, DacMux, Link, Manual, Matrix, Meter,  # noqa: F401
                                      MeterBus, MeterLink, Monitor, MuxLayout, Relay, Source, Status)

FAULT_STATES = {"0": {"label": "BÌNH THƯỜNG", "color": "#26ed86"}, "1": {"label": "LỖI", "color": "#ff6579"}}

HARDWARE = Bench(
    id='a45',
    name='GIÁ THỬ A45',
    subtitle='TESTBENCH AUTOMATION',
    connector='XP1',
    # Slave = 8 + công tắc ID = 11. Bo con trên bus USART1 của CPU: RLPW 3, RLMatrix 1–2 (ID 6, 7),
    # RLMUX 1–2 (ID 10, 11). RLMatrix 3–4, RLMUX 3–4 không dùng (người dùng tắt USE_* trong CPU).
    cpu_map='CPUv1.1',
    slave=11,
    baudrate=115200,
    # Mỗi RLMUX: byte thấp = cây MUX1 (bank 0), byte cao = cây MUX2 (bank 1); kênh nghỉ 31 (an toàn 0x1F1F).
    # Firmware RLMUX không kiểm giới hạn → phần mềm chặn kênh ≥ 32.
    # MUX (DO 11) → RLMUX 1: cây MUX1 phân phối DAC tới chân XP1 (dac_mux bên dưới).
    # MUX2 (DO 12) → RLMUX 2: cây MUX1 → ADC_VOL1 (dải lớn, ADC0_val); cây MUX2 → ADC_VOL2 (dải nhỏ, ADC1_val).
    mux_registers=('MUX', 'MUX2'),
    mux_layout=MuxLayout(banks=2, bank_bits=8, channels=32, idle_channel=31),
    mux_settle_ms=20,
    # Chờ từ ACK ghi cuối tới khi DI phản ánh lệnh (≥ 2 vòng lặp CPU). 1500 ms khi mới chỉ cắm CPU
    # (vòng lặp ~0.7 s vì bo con vắng); chỉnh theo LoopCnt đo được khi cắm đủ bo.
    di_update_ms=1500,
    # Ngắt trước đóng sau (và đổi rơ-le chọn 36/22 V khi rơ-le đóng/cắt đã cắt): > một vòng lặp CPU + nhả rơ-le.
    break_ms=1500,
    # Riêng trình tự đổi mức AC 36 ↔ 22 V (cắt → đổi rơ-le chọn → đóng; người dùng 2026-12-15 muốn ngắn hơn):
    # vẫn phải > một vòng lặp CPU để RLPW nhận từng trạng thái — đúng khi đã tắt USE_* của bo không dùng (xem LoopCnt).
    selector_break_ms=500,
    # Nguồn (RLPW) giữ giữa các bài; chỉ ngắt khi hết lượt tự động, Dừng, bài nguồn FAIL,
    # Ngắt nguồn, ngắt kết nối hoặc đóng ứng dụng.
    hold_registers=('Power',),
    session={'Mode': 1, 'Plan': 2},
    # Giá thử không dùng HMI: người dùng bỏ phần HMI trong firmware CPU (Van_de #1) → không còn bit bị ép.
    # Rơ-le chọn 36/22 V chỉ đổi khi rơ-le đóng/cắt của pha đang cắt (bộ chạy bài tự xếp thứ tự ghi).
    selectors=(('ac_36v', 'ac_on'),),
    unresolved=(
        'Bản đồ CPUv1.1 gom nhóm 2026-11-25: PC chỉ dùng được với firmware CPU bản mới; cần bỏ HMI trong firmware '
        '(Mode ≠ 1 không được tự bật Power/DOUT/MUX) trước khi đấu nguồn AC.',
        'Mọi ánh xạ đánh dấu verified theo quyết định người dùng; bảng đấu dây docs/09_DAU_DAY_A45_v2.xlsx (2026-12-13).',
        'ADC/DAC theo phương án 2026-12-16 (firmware giữ đơn vị 0.01 V, H khớp mạch; người dùng hàn lại bo CPU): '
        'scale 0.01 / offset 0 là danh định, phải hiệu chuẩn bằng trang Kiểm tra kênh sau khi hàn và nạp firmware.',
        '16 mô-đun đo RS485 đọc trực tiếp từ PC (cổng COM thứ hai, 115200 8N1, FC03 thanh ghi 14, ×0.01 cho dải ≤ 300): thang đo, '
        'dấu của nguồn âm và tiêu chí dòng TS2 (1.37 A cho cả 5 nguồn) là tạm, người dùng kiểm lại.',
        'Dòng khởi động TS1: đọc liên tục 3 s đầu, lấy lớn nhất mỗi pha; mô-đun đáp ứng < 200 ms, không bắt được đỉnh thật.',
        'PC chỉ làm việc với CPU: không xét BoardErr (bo con do CPU quản lý), bài chạy được khi chưa cắm bo con.',
        'di_update_ms/break_ms = 1500 ms vì mới chỉ cắm CPU; chỉnh theo chu kỳ đo được (DI LoopCnt) khi cắm đủ bo.',
    ),

    statuses=(
        Status('ready', 'Sẵn sàng'),  # Chỉ là FC03 hợp lệ; MCU không có cờ sẵn sàng riêng.
        Status('output', 'Đầu ra xác nhận', reason='CPU không báo trạng thái đầu ra đã thực thi.'),
        Status('fault', 'Bảo vệ', reason='CPU không có tín hiệu bảo vệ/fault cho PC.', states=FAULT_STATES),
    ),

    # Mô-đun đo trên bus RS485 riêng của PC (meter_bus): các mô-đun nối chung qua một bộ chuyển đổi USB–RS485,
    # chọn cổng ở hàng "MÔ-ĐUN ĐO" của thanh kết nối. Mỗi mô-đun một địa chỉ (người dùng đặt theo bảng Mo_dun).
    # Mỗi Meter ghi đủ thông số để chỉnh riêng từng mô-đun khi cấu hình lại:
    #   address   địa chỉ Modbus của mô-đun (1–247, không trùng nhau)
    #   register  thanh ghi đọc bằng FC03 (14 = 0x000E, giá trị đo theo tài liệu mô-đun)
    #   scale     hệ số: giá trị = số đọc × scale + offset. Theo tài liệu mô-đun (module/485 protocol…pdf mục 2.1.1):
#             dải đo danh định (nhãn mô-đun) ≤ 300 → 2 số lẻ → 0.01; > 300 → 1 số lẻ → 0.1. Không phụ thuộc loại
#             (dòng/áp, AC/DC). Kiểm bằng tools/meter_config.py (đọc mã toàn thang, thanh ghi 23–24, 2026-12-15:
#             ID 21 = 20000 → suy ra dải 200 V, ID 31 = 1000 → dải 10 A, cả hai ×0.01; đối chiếu nhãn)
    #   offset    bù cộng thêm sau khi nhân scale (hiệu chuẩn)
    #   signed    True = số đọc là int16 có dấu (FE13 → âm); False = uint16
    #   settle_ms chờ sau ACK ghi cuối của CPU trước khi đọc (cộng thêm di_update_ms) khi bước không ghi meter.settle_ms
    #   installed True = mô-đun có gắn, đọc số đo thực tế; False = chưa gắn: không đọc, mỗi check của tín hiệu này lấy
    #             giá trị danh định trong tests.yaml, kết quả ghi rõ "mô-đun đo không gắn: lấy giá trị danh định, chưa đo"
    #             (D02 chỉ đọc các mô-đun có gắn; không gắn mô-đun nào thì không cần mở COM đo)
    # Nguồn âm: tạm đọc giá trị âm (người dùng kiểm lại).
    # Tần số 3 pha: ask=False = không hỏi người vận hành, lấy luôn giá trị danh định trong tests.yaml (người dùng
    #   2026-12-14), ghi chất lượng "mặc định, chưa đo" trong phiên; đổi ask=True để nhập số đo trên oxilo.
    # Baud: người dùng đặt mọi mô-đun 115200 bps (2026-12-15); vẫn chọn được ở hàng MÔ-ĐUN ĐO.
    meter_bus=MeterBus(baudrate=115200, parity='N', stop_bits=1, timeout_ms=500, rounds=3),
    measures=(
        Meter('ac_u_a', 'Điện áp pha A (XP1-33)', 'V', address=21, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        Meter('ac_u_b', 'Điện áp pha B (XP1-20)', 'V', address=22, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        Meter('ac_u_c', 'Điện áp pha C (XP1-21)', 'V', address=23, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        Meter('ac_i_a', 'Dòng pha A', 'A', address=31, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        Meter('ac_i_b', 'Dòng pha B', 'A', address=32, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        Meter('ac_i_c', 'Dòng pha C', 'A', address=33, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        Manual('hz_A', 'Tần số pha A', 'Tần số pha A đo trên oxilo', ask=False),
        Manual('hz_B', 'Tần số pha B', 'Tần số pha B đo trên oxilo', ask=False),
        Manual('hz_C', 'Tần số pha C', 'Tần số pha C đo trên oxilo', ask=False),
        Meter('dc_u_p15', 'Điện áp nguồn +15 V (XP1-1)', 'V', address=41, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        Meter('dc_u_p27', 'Điện áp nguồn +27 V (XP1-4)', 'V', address=42, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        Meter('dc_u_n15', 'Điện áp nguồn −15 V (XP1-9)', 'V', address=43, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        Meter('dc_u_n10', 'Điện áp nguồn −10.24 V (XP1-31)', 'V', address=44, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        Meter('dc_u_p5', 'Điện áp nguồn +5 V (XP1-45)', 'V', address=45, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        Meter('dc_i_p15', 'Dòng nguồn +15 V', 'A', address=51, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        Meter('dc_i_p27', 'Dòng nguồn +27 V', 'A', address=52, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        Meter('dc_i_n15', 'Dòng nguồn −15 V', 'A', address=53, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        Meter('dc_i_n10', 'Dòng nguồn −10.24 V', 'A', address=54, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        Meter('dc_i_p5', 'Dòng nguồn +5 V', 'A', address=55, register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=False),
        MeterLink('meter_link', 'Mô-đun đo RS485 trả lời'),
    ),

    # ── Đo điện áp chân XP1 bằng ADC của CPU ──────────────────────────────────────────────────────────────────
    # Mỗi dòng Adc(...) là MỘT CHÂN GIẮC cần đo, không phải một bộ ADC. CPU chỉ dùng 2 kênh ADC:
    #   ADC0_val (DI 7, đầu vào ADC_VOL1 b13/c13, H = 100k/13k = 7.692, dải ±12.7 V) ← cây MUX1 của RLMUX 2 (bank 0)
    #   ADC1_val (DI 8, đầu vào ADC_VOL2 a14/b14, H = 100k/47k = 2.128, dải ±3.5 V)  ← cây MUX2 của RLMUX 2 (bank 1)
    # 13 chân dùng chung 2 kênh đó qua bo RLMUX 2 (ID 11, thanh ghi MUX2): trước khi đọc, PC ghi số kênh `mux` để
    # rơ-le nối đúng chân vào ADC, các chân khác hở. Vì vậy mỗi chân cần khai báo riêng: chân nào, đọc thanh ghi
    # ADC nào, chọn kênh MUX nào. Một lần đọc chỉ đo được một chân trên mỗi cây MUX.
    #
    # Quy đổi:  giá trị (V) = mã thô × scale + offset
    #   Mã thô = số nguyên có dấu CPU gửi: firmware tính V = (1.65 − V_ADC) × H rồi gửi V × 100 (đơn vị 0.01 V)
    #   → danh định scale 0.01, offset 0. Hiệu chuẩn: trang "Kiểm tra kênh" đo vài mức bằng đồng hồ chuẩn, gợi ý
    #   scale/offset; chép cho cả nhóm cùng thanh ghi (cùng một mạch). decimals = số chữ số lẻ khi hiển thị/in.
    #
    #   installed True = đánh giá bằng số đo ADC đọc từ CPU; False = bài vẫn điều khiển, chọn kênh và đọc CPU như thường
    #             nhưng lấy giá trị danh định trong tests.yaml thay số đọc (file phiên giữ số đọc thật ở `read_value`,
    #             nguồn `adc-absent`; biên bản ghi "Không đo"). Đặt riêng từng chân.
    #
    #   chân XP1  thanh ghi    kênh MUX  cây MUX       scale  offset (V)
    adcs=(
        Adc(14, 'ADC0_val', mux=0,  mux_bank=0, mux_register='MUX2', scale=0.00992649, offset=-0.133732, installed=False),
        Adc(25, 'ADC0_val', mux=2,  mux_bank=0, mux_register='MUX2', scale=0.00992649, offset=-0.133732, installed=False),
        Adc(26, 'ADC0_val', mux=4,  mux_bank=0, mux_register='MUX2', scale=0.00992649, offset=-0.133732, installed=False),
        Adc(29, 'ADC0_val', mux=6,  mux_bank=0, mux_register='MUX2', scale=0.00992649, offset=-0.133732, installed=False),
        Adc(49, 'ADC0_val', mux=8,  mux_bank=0, mux_register='MUX2', scale=0.00992649, offset=-0.133732, installed=False),
        Adc(50, 'ADC0_val', mux=10, mux_bank=0, mux_register='MUX2', scale=0.00992649, offset=-0.133732, installed=False),
        Adc(51, 'ADC0_val', mux=12, mux_bank=0, mux_register='MUX2', scale=0.00992649, offset=-0.133732, installed=False),
        Adc(52, 'ADC0_val', mux=14, mux_bank=0, mux_register='MUX2', scale=0.00992649, offset=-0.133732, installed=False),
        Adc(56, 'ADC0_val', mux=16, mux_bank=0, mux_register='MUX2', scale=0.00992649, offset=-0.133732, installed=False),
        Adc(63, 'ADC0_val', mux=18, mux_bank=0, mux_register='MUX2', scale=0.00992649, offset=-0.133732, installed=False),
        Adc(34, 'ADC1_val', mux=0,  mux_bank=1, mux_register='MUX2', scale=0.00990166, offset=-0.0173685, installed=False),
        Adc(37, 'ADC1_val', mux=2,  mux_bank=1, mux_register='MUX2', scale=0.00990166, offset=-0.0173685, installed=False),
        Adc(48, 'ADC1_val', mux=4,  mux_bank=1, mux_register='MUX2', scale=0.00990166, offset=-0.0173685, installed=False),
    ),

    # RLPW (ID 3): RL(k+1) = bit k của Power. RL12 (bit 11) để trống.
    # AC mỗi pha 2 rơ-le: rơ-le chọn (36 V ở W/NO, 22 V ở B/NC; COM → W rơ-le đóng/cắt) và rơ-le đóng/cắt (COM → XP1).
    # Pha B: RL6/RL7 → XP1-20; pha C: RL8/RL9 → XP1-21; pha A: RL10/RL11 → XP1-33.
    # 36 V 3 pha = Power 0x07E0; 22 V 3 pha = 0x0540; 22 V + 5 nguồn DC = 0x055F.
    relays=(
        Relay('dc_15v_pos', 'Lệnh nguồn DC +15 V (XP1-1)', bits=0),        # RL1.
        Relay('dc_27v', 'Lệnh nguồn DC +27 V (XP1-4)', bits=1),            # RL2.
        Relay('dc_15v_neg', 'Lệnh nguồn DC −15 V (XP1-9)', bits=2),        # RL3.
        Relay('dc_10v24_neg', 'Lệnh nguồn DC −10.24 V (XP1-31)', bits=3),  # RL4.
        Relay('dc_5v', 'Lệnh nguồn DC +5 V (XP1-45)', bits=4),             # RL5.
        Relay('ac_36v', 'Chọn mức AC 36 V (1) / 22 V (0) — 3 rơ-le chọn', bits=(5, 7, 9)),  # RL6, RL8, RL10.
        Relay('ac_on', 'Đóng nguồn AC 3 pha — 3 rơ-le đóng/cắt', bits=(6, 8, 10)),          # RL7, RL9, RL11.
        # CPU OUT6 (DOUT bit 5) = 5 V logic vào RLMatrix 1 hàng 3 (lệnh Cx3).
        Relay('out6_5v', 'Bật 5 V từ CPU OUT6 (DOUT bit 5)', bits=5, register='DOUT', group='Lệnh tín hiệu'),
        # Bộ tạo xung CPU (OUT1, a31/b31): DataO4 bit 15 = bật, bit 0–14 = tần số → 0xA710 = 10 kHz.
        Relay('pulse_10khz', 'Bật xung 10 kHz từ CPU OUT1 (DataO4 = 0xA710)', bits=(4, 8, 9, 10, 13, 15),
              register='DataO4', group='Lệnh tín hiệu'),
    ),

    link=Link('diag_link', 'Truyền thông CPU'),  # FC03 tới STM32 hợp lệ.

    # Nguồn nối vào hàng các bo RLMatrix.
    sources={
        'GND': Source('Đất chung giá thử (mức 0)', 0),
        'PULSE': Source('Xung 10 kHz 4.5 Vpp từ CPU OUT1', 4.5, enable='pulse_10khz'),
        'V5': Source('5 V logic từ CPU OUT6', 5, enable='out6_5v'),
    },
    # Firmware: V(PA4) = 1.65 − DAC_val/100/3; mạch U10B: DAC_OUT = G × (1.65 − V(PA4)), G = R42/R45 = 30k/10k = 3
    # → DAC_OUT = 0.01 V × DAC_val (docs/08 mục 7.5).
    # PC đổi điện áp bài yêu cầu V → mã gửi xuống: DAC_val = round((V − offset) / scale), kiểm hai lớp:
    #   min / max             : dải ĐIỆN ÁP (V) bài được phép đặt; giá trị ngoài dải → báo lỗi khi nạp giá thử.
    #                           ±3 = đúng nhu cầu bài A45 (DAC cao nhất ±3 V); muốn dùng dải rộng hơn thì nới, tối đa ±4.35.
    #   count_min / count_max : giới hạn MÃ DAC_val phần cứng ra được; mã ngoài khoảng → báo lỗi, không gửi.
    #                           PA4 chỉ ra 0.2…3.1 V (bộ đệm DAC) → DAC_OUT = 3 × (1.65 − V_PA4) ≈ ±4.35 V → ±435.
    #                           Chặn ở PC vì firmware kẹp mã 0–4095 im lặng (ra sai mà không báo).
    # scale/offset danh định; hiệu chuẩn bằng trang Kiểm tra kênh sau khi hàn và nạp firmware.
    dac=Dac(scale=0.0100066, offset=-0.169083, min=-3, max=3, count_min=-435, count_max=435),
    # DAC → RLMUX 1 OUT1, cây MUX1 (bank 0) chọn chân: kênh k nối IN1.(k+1).
    dac_mux=DacMux(register='MUX', bank=0, pins={22: 0, 32: 2, 40: 4, 41: 6, 42: 8, 53: 10, 54: 12}),

    # RLMatrix: hàng (RW) = nguồn, cột (CL) = chân XP1; bit = (hàng−1)×8 + (cột−1) (layout in*8+out).
    matrix_boards=(
        Matrix(6, 'RLMatrix 1 · lệnh và xung', ('Matrix0', 'Matrix1'),
               inputs={1: 'GND', 2: 'PULSE', 3: 'V5'}, outputs={1: 12, 2: 13, 3: 15, 4: 23, 5: 43, 6: 44},
               inputs_count=4, outputs_count=8, layout='in*8+out'),
        Matrix(7, 'RLMatrix 2 · mức 0 phần V', ('Matrix2_0', 'Matrix2_1'),
               inputs={1: 'GND'}, outputs={1: 40, 2: 41, 3: 42},
               inputs_count=4, outputs_count=8, layout='in*8+out'),
    ),
    # Khung "Quan sát tín hiệu" (người dùng 2026-12-14): vẽ theo khai báo, không phải số đo.
    # AC ba pha hiện khi P01 PASS và nguồn còn giữ (chọn 36/22 V trên giao diện); xung 10 kHz
    # (nguồn PULSE 4.5 V) hiện khi phiên tự kiểm tra gần nhất PASS. Chưa đạt: đường 0 V.
    monitors=(
        Monitor('ac3', 'Nguồn AC ba pha (XP1-33/20/21)', 'ac3', after='P01', frequency_hz=1000, levels=(36, 22)),
        Monitor('pulse', 'Xung 10 kHz (CPU OUT1)', 'pwm', after='self_test', frequency_hz=10000,
                amplitude=4.5, duty_percent=50),
    ),
)
