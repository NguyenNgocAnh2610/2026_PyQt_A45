# Phân bổ đấu dây giá thử A45 (khối 1101K-10) → bo con → chân giắc

> **Trạng thái: đã chốt và đã cài vào phần mềm (2026-12-13).** Bản gốc chi tiết (mỗi dòng một dây, chân giắc từng bo,
> địa chỉ mô-đun, lệnh PC từng bước của 24 bài, vấn đề và trả lời) là
> **[09_DAU_DAY_A45_v2.xlsx](09_DAU_DAY_A45_v2.xlsx)**: trang `Dau_day`, `Mo_dun`, `Bai_do`, `Van_de` (25 vấn đề đều
> đã chốt). File này chỉ tóm tắt ở mức thanh ghi và cách phần mềm cài đặt; khi hai nơi khác nhau, sửa Excel trước rồi sửa
> `benches/a45/hardware.py`, `tests.yaml` và mục tương ứng ở đây.

Căn cứ: bài đo chuẩn `CÁC TS KHỐI 1101K (tiêu chuẩn ).docx`, sơ đồ đấu dây dự kiến `so do dau day.docx` (ưu tiên sơ đồ,
chỉ sửa chỗ trùng/thiếu), sơ đồ mạch Altium và firmware. Cách một bit/word điều khiển rơ-le và chân giắc là chung cho mọi
giá thử: [08 Điều khiển bo con](08_DIEU_KHIEN_BO_CON.md) (RLPW mục 4, RLMatrix mục 5, RLMUX mục 6, ngoại vi CPU mục 7).

## Mục lục

- [1. Điều kiện trước khi đấu dây](#1-điều-kiện-trước-khi-đấu-dây)
- [2. Thiết bị và địa chỉ](#2-thiết-bị-và-địa-chỉ)
- [3. RLPW (ID 3): nguồn DC và AC](#3-rlpw-id-3-nguồn-dc-và-ac)
- [4. RLMatrix 1, 2 (ID 6, 7): lệnh mức, xung, mức 0](#4-rlmatrix-1-2-id-6-7-lệnh-mức-xung-mức-0)
- [5. RLMUX 1 (ID 10): phân phối DAC](#5-rlmux-1-id-10-phân-phối-dac)
- [6. RLMUX 2 (ID 11): chọn điểm đo](#6-rlmux-2-id-11-chọn-điểm-đo)
- [7. Ngoại vi CPU](#7-ngoại-vi-cpu)
- [8. Mô-đun đo RS485 (bus riêng của PC)](#8-mô-đun-đo-rs485-bus-riêng-của-pc)
- [9. Bài đo và quy tắc phần mềm](#9-bài-đo-và-quy-tắc-phần-mềm)
- [10. Kiểm tra khi đấu dây thật](#10-kiểm-tra-khi-đấu-dây-thật)
- [11. Nhật ký thay đổi phân bổ](#11-nhật-ký-thay-đổi-phân-bổ)

## 1. Điều kiện trước khi đấu dây

- Firmware CPU **bỏ phần HMI** (người dùng làm, Van_de #1): khi `Mode ≠ 1` không được tự bật `Power`/`DOUT`/`MUX`.
  Đề xuất: `Power = 0`, `DOUT = 0`, `DataO4 = 0`, `DAC_val = 0`, `MUX…MUX4 = 0x1F1F`, `Matrix* = 0`. Nạp trước khi đấu AC.
- Tắt `USE_*` của bo không lắp (Van_de #21): RLMatrix 3, 4 (ID 8, 9), RLMUX 3, 4 (ID 12, 13).
- Đặt `SLAVE_ADDRESS` từng bo con (chỉ sửa dòng này, [04](04_FIRMWARE_VA_PHAN_CUNG.md) mục 11) và địa chỉ 16 mô-đun đo
  (trang `Mo_dun`, mục "Cách đặt địa chỉ").

## 2. Thiết bị và địa chỉ

| Thiết bị | Địa chỉ | Thanh ghi PC | Dùng cho |
|---|---|---|---|
| CPU (CPUv1.1 For DK_QDT) | slave 11, COM CPU 115200 8N1 | DO/DI theo bản đồ gom nhóm | mọi lệnh |
| RLPW | ID 3 | DO 15 `Power` | 5 nguồn DC, AC 3 pha 36/22 V |
| RLMatrix 1 | ID 6 | DO 21–22 `Matrix0/1` | lệnh mức 0/5 V, xung 10 kHz |
| RLMatrix 2 | ID 7 | DO 23 `Matrix2_0` | mức 0 cho XP1-40/41/42 (phần V) |
| RLMUX 1 | ID 10 | DO 11 `MUX` | DAC → 7 chân XP1 |
| RLMUX 2 | ID 11 | DO 12 `MUX2` | 13 điểm đo → ADC dải lớn/nhỏ |
| 16 mô-đun đo JXK-21 / JXK-D21 | 21–23, 31–33, 41–45, 51–55 | COM thứ hai của PC, 115200 8N1, FC03 thanh ghi 14 | áp/dòng AC và DC |
| Không dùng | RLMatrix 3, 4; RLMUX 3, 4 | — | tắt `USE_*` |

## 3. RLPW (ID 3): nguồn DC và AC

`Power` bit `k` → RL`k+1`. Nguồn DC: nguồn ngoài vào NO (W), COM ra XP1. AC mỗi pha hai rơ-le: **rơ-le chọn** (36 V ở
W/NO, 22 V ở B/NC; COM → W của rơ-le đóng/cắt) và **rơ-le đóng/cắt** (COM → XP1). RL12 (bit 11) để trống.

| Bit | Rơ-le | Chức năng | Chân XP1 | Tín hiệu (`Relay`) |
|---|---|---|---|---|
| 0 | RL1 | +15 V | 1 | `dc_15v_pos` |
| 1 | RL2 | +27 V | 4 | `dc_27v` |
| 2 | RL3 | −15 V | 9 | `dc_15v_neg` |
| 3 | RL4 | −10,24 V (chuẩn) | 31 | `dc_10v24_neg` |
| 4 | RL5 | +5 V | 45 | `dc_5v` |
| 5, 7, 9 | RL6, RL8, RL10 | chọn mức pha B, C, A (1 = 36 V, 0 = 22 V) | — | `ac_36v` (`bits=(5, 7, 9)`) |
| 6, 8, 10 | RL7, RL9, RL11 | đóng/cắt pha B, C, A | 20, 21, 33 | `ac_on` (`bits=(6, 8, 10)`) |
| 11 | RL12 | để trống | — | — |

Word mẫu: 36 V 3 pha `0x07E0`; 22 V 3 pha `0x0540`; 22 V + 5 nguồn DC (giữ từ P02) `0x055F`.
Khai báo `selectors=(('ac_36v', 'ac_on'),)`: rơ-le chọn chỉ đổi khi rơ-le đóng/cắt đang cắt (mục 9).

## 4. RLMatrix 1, 2 (ID 6, 7): lệnh mức, xung, mức 0

Theo sơ đồ: **hàng (RW) = nguồn, cột (CL) = chân XP1**; bit = (hàng − 1) × 8 + (cột − 1) trong 32 bit `reg0|reg1<<16`
(`layout='in*8+out'`, `inputs_count=4`, `outputs_count=8`). Mỗi cột chỉ đóng một hàng.

| Bo | Hàng (nguồn) | Cột → chân XP1 | Word mẫu |
|---|---|---|---|
| RLMatrix 1 (6) | 1 `GND`, 2 `PULSE` (CPU OUT1), 3 `V5` (CPU OUT6) | 1 → 12 (Cx4), 2 → 13 (Cx3), 3 → 15 (OTKL ΩI), 4 → 23 (OTKL ΩII), 5 → 43 (1F10), 6 → 44 (2F10) | đất 12/13/15/23: `Matrix0` = `0x0001/0x0002/0x0004/0x0008`; xung 43+44: `Matrix0 = 0x3000`; 5 V vào 13: `Matrix1 = 0x0002` |
| RLMatrix 2 (7) | 1 `GND` | 1 → 40, 2 → 41, 3 → 42 | phần V: `Matrix2_0 = 0x0007` |

Nguồn có `enable`: `PULSE` cần `pulse_10khz` (DataO4 = `0xA710`), `V5` cần `out6_5v` (DOUT bit 5) đang bật trước khi
nối vào chân; phần mềm báo lỗi cấu hình nếu thiếu.

## 5. RLMUX 1 (ID 10): phân phối DAC

CPU `DAC_OUT` → RLMUX 1 OUT1; cây MUX1 (bank 0) chọn chân: kênh `k` nối IN1.(k+1). Khai báo `DacMux('MUX', bank=0, …)`.
`MUX = 0x1F00 + kênh`, nghỉ `0x1F1F`. IN1.32, cây MUX2 và OUT2 để trống.

| Chân XP1 | 22 | 32 | 40 | 41 | 42 | 53 | 54 |
|---|---|---|---|---|---|---|---|
| Kênh | 0 | 2 | 4 | 6 | 8 | 10 | 12 |

DAC chỉ nối một chân tại một thời điểm. XP1-40/41/42 dùng chung với đất của RLMatrix 2: phần mềm không cho đóng đất khi DAC
đang chọn chân đó và ngược lại (lệnh `set_<chân>: null` để nhả).

## 6. RLMUX 2 (ID 11): chọn điểm đo

`MUX2 = kênh MUX1 | kênh MUX2 << 8`, cây không đo để 31; nghỉ `0x1F1F`. IN1.32/IN2.32 để trống.

| Cây → ADC | Chân XP1 → kênh |
|---|---|
| MUX1 → OUT1 → `ADC_VOL1` (b13/c13) → DI 7 `ADC0_val`, H 7,692, ±12,7 V | 14 → 0, 25 → 2, 26 → 4, 29 → 6, 49 → 8, 50 → 10, 51 → 12, 52 → 14, 56 → 16, 63 → 18 |
| MUX2 → OUT2 → `ADC_VOL2` (a14/b14) → DI 8 `ADC1_val`, H 2,128, ±3,5 V | 34 → 0, 37 → 2, 48 → 4 |

ADC1 dải lớn / ADC2 dải nhỏ đã kiểm firmware, không ngược (Van_de #9). Bước ADC dải nhỏ ≈ 24 mV: nếu đo 0–0,5 V không
ổn định có thể chuyển OUT2 sang `ADC_VOL5` (DI 11) và sửa `Adc(…, 'ADC4_val', …)`.

## 7. Ngoại vi CPU

| Ngoại vi | Chân giắc CPU | Nối tới | Khai báo |
|---|---|---|---|
| `DAC_OUT` | a17, b18, c18 | RLMUX 1 OUT1 | `Dac(scale=0.01, min=-3, max=3)`, chờ hiệu chuẩn |
| OUT1 (xung) | a31, b31 | RLMatrix 1 hàng 2 | `Relay('pulse_10khz', register='DataO4', bits=(4, 8, 9, 10, 13, 15))` → `0xA710` |
| OUT6 (5 V logic) | b28, c28 | RLMatrix 1 hàng 3 | `Relay('out6_5v', register='DOUT', bits=5)` |
| `ADC_VOL1`, `ADC_VOL2` | b13/c13, a14/b14 | RLMUX 2 OUT1, OUT2 | `Adc(…, 'ADC0_val' / 'ADC1_val', mux_register='MUX2')` |
| GND | a/b/c1, a/b/c32 | XP1-17, XP1-64, hàng 1 RLMatrix 1, 2 | — |

Bộ tạo xung chạy trong ngắt timer; khi bật, vòng ghi `DOUT` bỏ qua bit 0 nên ghi `DOUT = 0x0020` không làm hỏng xung.

## 8. Mô-đun đo RS485 (bus riêng của PC)

16 mô-đun trên một bus RS485 nối bộ chuyển USB-RS485 (cổng COM khác cổng CPU, chọn ở ô **COM đo**). 115200 8N1 (người
dùng đặt 2026-12-15), FC03 thanh ghi 14, một word int16 có dấu × 0,01: đúng cho mô-đun dải danh định ≤ 300 (dải > 300 →
`scale=0.1`), không phụ thuộc loại AC/DC (docs/05 mục 4; Van_de #23: đối chiếu nhãn từng mô-đun).

| Địa chỉ | Đại lượng | Tín hiệu |
|---|---|---|
| 21, 22, 23 | áp AC pha A (XP1-33), B (20), C (21) | `ac_u_a/b/c` |
| 31, 32, 33 | dòng AC pha A, B, C | `ac_i_a/b/c` |
| 41–45 | áp DC +15, +27, −15, −10,24, +5 V | `dc_u_p15/p27/n15/n10/p5` |
| 51–55 | dòng DC cùng thứ tự | `dc_i_p15/p27/n15/n10/p5` |

Chữ số cuối của 41–45, 51–55 = số rơ-le RLPW của nguồn. Nguồn âm tạm đọc giá trị âm. Tần số 3 pha (`hz_A/B/C`): `Manual(..., ask=False)`, không hỏi, lấy danh định 1000 Hz (người dùng 2026-12-14).
Mô-đun chưa gắn: đặt `installed=False` ở dòng `Meter` tương ứng trong `benches/a45/hardware.py` (lấy giá trị danh định,
file phiên đánh dấu `default`). Đặt địa chỉ/baud và đọc thử từng mô-đun: `tools/meter_config.py` ([05](05_VAN_HANH_GIAO_DIEN.md) mục 4).
Giao thức và cách phần mềm đọc: [02](02_GIAO_THUC_MODBUS.md) mục 7, [06](06_CAU_HINH_PROFILE.md) mục "Mô-đun đo RS485".

## 9. Bài đo và quy tắc phần mềm

Lệnh PC từng bước của 24 bài: trang `Bai_do` (đã đối chiếu: mọi word DO mô phỏng sinh ra khớp cột "Lệnh PC").
`tests.yaml`: P01–P24 = TS1–TS24; tự kiểm tra D01 (CPU), D02 (16 mô-đun).

- **P01** (TS1): nguồn tắt → chọn 36 V rồi đóng 3 pha (`0x02A0` → `0x07E0`), đọc dòng liên tục 3 s lấy lớn nhất mỗi pha
  (3 ± 0,2 A); đo áp 36 ± 3,6 V; chờ 110 s; cắt → chờ `break_ms` → chọn 22 V → đóng (`0x02A0` → `0` → `0x0540`), đo áp
  22 ± 2,2 V, tần số 1000 ± 50 Hz (lấy danh định), dòng 1,7 ± 0,2 A.
- **P02** (TS2): bật thêm 5 nguồn DC (`Power = 0x055F`, giữ tới hết lượt); áp ±10 %, dòng mỗi nguồn 1,37 ± 0,2 A
  (nguồn âm so |I|; tạm, Van_de #13).
- **P03–P19**: theo `Bai_do`; P10–P12 bật xung (DataO4 `0xA710`, `Matrix0 = 0x3000`). Giữ đúng tài liệu: TS16 đo XP1-26,
  TS18 bước 2 −0,3 V, TS9/TS12 cùng 42 → 14 (Van_de #16).
- **P20–P24** (phần V): chuẩn bị `section_v` đóng đất 40/41/42 (`Matrix2_0 = 0x0007`); bước 1 chỉ đặt lệnh của bài
  (P20 15 → 0 V; P21 23; P22 12; P23 13; P24 13 = 5 V qua OUT6); cuối bài nhả lệnh. Giữa hai bài phần V, an toàn tín hiệu
  nhả đất 40/41/42 trong chốc lát rồi bài sau đóng lại.
- Quy tắc ghi: ngắt trước đóng sau (`break_ms` = 1500); đổi rơ-le chọn 36/22 V theo ba giai đoạn (cắt đóng/cắt → đổi chọn
  → đóng); DAC MUX về nghỉ trước khi đổi kênh; `null` để nhả nguồn khỏi chân.

## 10. Kiểm tra khi đấu dây thật

- [ ] Firmware CPU đã bỏ HMI, tắt `USE_*` bo không lắp; `Mode = 0` sau reset không bật rơ-le nào.
- [ ] Ba pha AC đấu giống nhau (36 V ở W, 22 V ở B của rơ-le chọn).
- [ ] IN1.32 (b20), IN2.32 (a8) của RLMUX 1, 2 để trống.
- [ ] Mô-đun đo đặt đúng địa chỉ, D02 PASS; kiểm thang đo/hệ số × 0,01 và dấu nguồn âm bằng đồng hồ.
- [ ] DAC/ADC: hàn lại bo CPU theo [08](08_DIEU_KHIEN_BO_CON.md) mục 7.4–7.5, nạp firmware đã sửa, rồi hiệu chuẩn (trang Kiểm tra kênh, ≥ 5 điểm) và sửa `scale`/`offset` trong `hardware.py`.
- [ ] Đo `LoopCnt` khi cắm đủ bo, chỉnh `di_update_ms`/`break_ms`; `selector_break_ms` (500 ms, đổi 36 ↔ 22 V) phải lớn hơn một vòng lặp CPU.
- [ ] Cấp mức cho tầng ra `DOUT` của CPU: OUT1 (xung) lấy mức từ `CD40109_VDD1` (giắc CPU a2), OUT6 (5 V) từ `CD40109_VDD2` (b2). A45 dùng RLPW bit 5–10 cho AC nên không còn cấp VDD qua RLPW như giá thử gốc: nối a2, b2 vào +5 V cố định ([08](08_DIEU_KHIEN_BO_CON.md) mục 7.2). Thiếu nguồn này thì firmware vẫn phát nhưng chân ra 0 V.
- [ ] Thử từng bước trên mạch không tải theo [08](08_DIEU_KHIEN_BO_CON.md) mục 8 và hộp thoại **Hai mảng STM32**.

## 11. Nhật ký thay đổi phân bổ

| Ngày | Thay đổi | Nguồn |
|---|---|---|
| 2026-12-11 | Tạo khung theo `hardware.py` cũ (tạm). DAC đổi dấu `scale = +0,00155` | [08](08_DIEU_KHIEN_BO_CON.md) mục 7.5 |
| 2026-12-12 | Lập `09_DAU_DAY_A45_v2.xlsx` từ bài đo chuẩn + sơ đồ đấu dây dự kiến | người dùng, sơ đồ Altium, firmware |
| 2026-12-13 | Chốt toàn bộ Van_de (#13 TS2 1,37 A cho 5 nguồn, #16 giữ tài liệu, #23 × 0,01, #25 dòng khởi động lớn nhất 3 s); cài vào `hardware.py`, `tests.yaml`, `mock.yaml` và phần mềm (bus mô-đun đo, `selectors`, `dac_mux`, `enable`, bố cục `in*8+out`) | người dùng 2026-12-13 |
