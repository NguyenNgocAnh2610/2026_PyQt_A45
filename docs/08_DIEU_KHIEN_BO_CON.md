# Điều khiển bo con theo sơ đồ mạch: CPU, RLPW, RLMatrix, RLMUX

Tài liệu tra cứu ở mức **chân giắc**: muốn đóng một đầu ra hay đọc một đầu vào trên bo nào thì phần mềm PC phải ghi gì vào
CPU, CPU chuyển gì xuống bo con, bo con đóng rơ-le nào, rơ-le nối chân giắc nào. Nội dung đối chiếu sơ đồ nguyên lý
Altium với firmware (rà soát 2026-12-11). Tài liệu chỉ nói về **mạch và firmware**, không gắn với giá thử nào, nên dùng
chung cho mọi giá thử lắp các bo này (phần cứng và firmware bo con giữ nguyên).

Phân bổ tín hiệu của từng giá thử (nguồn nào, chân khối nào, đi vào bo nào, đầu vào/ra nào) **không** ghi ở đây mà ở file
riêng của giá thử, ví dụ A45: [09 Phân bổ đấu dây A45](09_PHAN_BO_DAU_DAY_A45.md). File đó tra ngược về các bảng của tài liệu
này để ra bit/word.

- Khung byte và bản đồ hai mảng thanh ghi PC ↔ CPU: [02 Giao thức](02_GIAO_THUC_MODBUS.md) mục 2–3.
- Vòng lặp CPU, chu kỳ, chế độ HMI, `BoardErr`: [04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 2–5.
- Khai báo giá thử (`Relay`, `Matrix`, `Adc`, `Module`, `mux_layout`): [06 Cấu hình](06_CAU_HINH_PROFILE.md).
- Firmware bo con **không sửa**: chúng chỉ chấp hành lệnh CPU chuyển xuống. Người dùng tự đặt `SLAVE_ADDRESS` và nạp cho từng bo.

## Mục lục

- [1. Nguồn đối chiếu và xác nhận của người dùng](#1-nguồn-đối-chiếu-và-xác-nhận-của-người-dùng)
- [2. Chuỗi lệnh PC → CPU → bo con](#2-chuỗi-lệnh-pc--cpu--bo-con)
- [3. Giắc DIN 41612 96 chân (Jac1) trên các bo](#3-giắc-din-41612-96-chân-jac1-trên-các-bo)
- [4. Bo RLPW: 12 rơ-le nguồn](#4-bo-rlpw-12-rơ-le-nguồn)
- [5. Bo RLMatrix: ma trận 8 vào × 4 ra](#5-bo-rlmatrix-ma-trận-8-vào--4-ra)
- [6. Bo RLMUX: hai bộ chọn 32 → 1](#6-bo-rlmux-hai-bộ-chọn-32--1)
- [7. Bo CPU: vào/ra trực tiếp](#7-bo-cpu-vàora-trực-tiếp)
- [8. Quy trình khi có bảng đấu dây chính xác](#8-quy-trình-khi-có-bảng-đấu-dây-chính-xác)
- [9. Điểm lệch và lưu ý phát hiện khi đối chiếu](#9-điểm-lệch-và-lưu-ý-phát-hiện-khi-đối-chiếu)
- [10. Phụ lục: khung mẫu (CRC đã tính)](#10-phụ-lục-khung-mẫu-crc-đã-tính)

## 1. Nguồn đối chiếu và xác nhận của người dùng

| Nguồn | Đường dẫn (ngoài repo) | Dùng để |
|---|---|---|
| Sơ đồ CPU (6 trang: AD_DA, CPU_32IO, CPUmain/giắc, MCU, POWER, RS485) | `D:\01_Projects\2026_DT_Chinh\Altium\CPU_project.pdf` | ngoại vi, giắc CPU |
| Sơ đồ RLPW (1 trang) | `…\Altium\RolePower.pdf` | rơ-le nguồn |
| Sơ đồ RLMUX (trang 1 MCU, 2 cây rơ-le, 4 giắc) | `…\Altium\Relay_Mux_project.pdf` | cây MUX, giắc |
| Sơ đồ RLMatrix (trang 1 rơ-le, 2 MCU, 4 giắc) | `…\Altium\Relay_32matrix_project.pdf` | ma trận, giắc |
| Firmware CPU | `D:\01_Projects\2026_DT_Chinh\PM_STM32\CPUv1.1 For DK_QDT` | chuyển lệnh, ADC/DAC/IO |
| Firmware bo con | `…\PM_STM32\RLPWv1.0`, `RLMatrixv1.0`, `RLMUXv1.0` | bit → chân MCU → rơ-le |

Cách đọc sơ đồ: file PDF xuất từ Altium có kèm netlist dạng chữ (`PI<linh kiện><chân>`, `NL<tên net>`). Mọi đường nối
MCU → ULN2803 → rơ-le và rơ-le → giắc đã kiểm bằng netlist, rồi đọc lại trên ảnh phóng to. Các net nguồn không đặt tên
bị gộp sai trong chữ trích ra, nên phần giắc lấy theo ảnh. Riêng cây MUX đã **mô phỏng đủ 64 kênh** (mục 6.3).

Người dùng xác nhận (2026-12-11):

1. Đường RS485 (PC ↔ CPU và CPU ↔ bo con) đã thử khi cắm đủ bo con: giao tiếp bình thường. Giắc CPU và giắc bo con gán
   chân RS485 khác nhau (mục 3), nên dây nối trên giá là dây riêng theo bo, không phải bus thẳng chân.
2. Linh kiện tầng ADC hàn trên mạch thật **khác** giá trị vẽ trên sơ đồ. Hệ số đúng là hệ số trong firmware (mục 7.4).
3. DAC lấy theo firmware (mục 7.5).
4. Rơ-le RLPW: chân 4 (`OUTB`) **thường đóng** (NC), chân 5 (`OUTW`) **thường mở** (NO).
5. Người dùng tự đổi `SLAVE_ADDRESS` và nạp cho từng bo con. Mã hiện mở đang để RLMatrix `0x07`, RLMUX `0x0B`, RLPW `0x03`.

## 2. Chuỗi lệnh PC → CPU → bo con

```text
PC (Master) ──RS485 #2: USART2 PD5/PD6, hướng PD7; slave 8 + 3 = 11──► CPU: mod_buf_to_write[] (FC06/FC16)
   CPU main(): Mode = 1 → memcpy toàn bộ sang Modbus_DO, rồi MỖI VÒNG gửi lại:
   ├─ FC16 reg 0..1 (2 word) ─► RLMatrix ID 6, 7, 8, 9  ← Matrix0/1, Matrix2_0/1, Matrix3_0/1, Matrix4_0/1
   ├─ FC06 reg 0              ─► RLMUX    ID 10, 11, 12, 13 ← MUX, MUX2, MUX3, MUX4
   ├─ FC06 reg 0              ─► RLPW     ID 3              ← Power
   └─ trực tiếp trên CPU: DAC_val → PA4, DOUT → 10 chân ra, ADC/DIN/Ohm → mod_buf_to_read
CPU (Master) ──RS485 #1: USART1 PA9/PA10, hướng PA8; 115200 8N1──► bo con (FreeModbus slave)
```

| Index DO PC ghi | Tên | Bo nhận | ID | Khung CPU gửi | Thanh ghi bo con |
|---|---|---|---|---|---|
| 1, 2 | `Mode`, `Plan` | — (CPU dùng) | — | — | Phải là `Mode = 1`, `Plan = 2` |
| 7 | `DAC_val` (`int16`) | DAC trên CPU | — | — | mục 7.5 |
| 8 | `DOUT` bit 0–9 | 10 chân ra trên CPU | — | — | mục 7.2 |
| 11 / 12 / 13 / 14 | `MUX` / `MUX2` / `MUX3` / `MUX4` | RLMUX 1 / 2 / 3 / 4 | 10 / 11 / 12 / 13 | FC06 | reg 0 |
| 15 | `Power` | RLPW | 3 | FC06 | reg 0 |
| 21–22 | `Matrix0`, `Matrix1` | RLMatrix 1 | 6 | FC16, 2 word | reg 0, reg 1 |
| 23–24 | `Matrix2_0`, `Matrix2_1` | RLMatrix 2 | 7 | FC16, 2 word | reg 0, reg 1 |
| 25–26 | `Matrix3_0`, `Matrix3_1` | RLMatrix 3 | 8 | FC16, 2 word | reg 0, reg 1 |
| 27–28 | `Matrix4_0`, `Matrix4_1` | RLMatrix 4 | 9 | FC16, 2 word | reg 0, reg 1 |

Quy tắc chung (đúng cho cả ba loại bo con):

- **CPU không giải mã bit.** Mỗi word được chuyển nguyên 16 bit, không đảo, không che. Bit nào đóng rơ-le nào là do firmware
  bo con quyết định (mục 4–6).
- **Địa chỉ trên khung = chỉ số mảng** ở mọi bo: CPU ghi reg `0x0000`. FreeModbus cộng 1 thành `usAddress = 1`, rồi
  trừ `REG_HOLDING_START = 1` thành `mod_buf_to_write[0]`.
- **Thứ tự byte trong bo con:** byte thấp của word (bit 0–7) điều khiển nhóm GPIO đầu (`BYTE0`), byte cao (bit 8–15)
  điều khiển `BYTE1`. RLMatrix có thêm reg 1 cho `BYTE2`/`BYTE3`.
- **Gửi lại mỗi vòng.** Bo con khởi động lại sẽ nhận lại trạng thái sau ≤ 1 vòng lặp CPU. Lệnh mới có hiệu lực sau tối đa
  khoảng 2 vòng ([04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 2).
- **ACK không xác nhận đầu ra.** CPU chỉ so ID, FC, CRC của phản hồi bo con. Bằng chứng đóng/nhả là số đo, đồng hồ đo,
  hoặc **LED trên bo**: mỗi rơ-le của cả ba bo có một LED mắc song song cuộn dây, sáng khi rơ-le hút.
- **Một word điều khiển nhiều rơ-le.** Khi đổi một đầu ra, PC phải ghi lại cả word:
  - `Power` = OR mặt nạ của mọi nguồn đang bật;
  - hai word `Matrix…` của một bo phải ghi cùng lúc bằng FC16 dài 2;
  - word `MUX…` chứa hai bộ MUX (byte thấp, byte cao), đổi một bộ thì phải giữ nguyên byte của bộ kia.

  Bộ chạy bài của PC đã làm việc này: tính word từ khai báo và ghi phần khác biệt, ngắt trước đóng sau
  ([03 Luồng Modbus](03_LUONG_MODBUS_TRONG_CODE.md) mục 4).
- PC chỉ nói chuyện với CPU (slave 11). Không bao giờ gửi trực tiếp tới ID bo con.

## 3. Giắc DIN 41612 96 chân (Jac1) trên các bo

Ba hàng `a`, `b`, `c`, chân 1–32. Trên bo con, mỗi tín hiệu tải lớn chiếm 4–6 chân song song.

| Hàng chân | RLPW | RLMatrix | RLMUX | CPU |
|---|---|---|---|---|
| a1, b1, c1, a32, b32, c32 | GND | GND | GND | GND |
| a2, b2, c2 | không nối | không nối | không nối | `CD40109_VDD1/2/3` (mức ra của `DOUT`, mục 7.2) |
| a3, b3, c3 | +12 V (vào bo qua diode D6) | +12 V | +12 V | +12 V |
| a4, b4, c4 | RS485 A (cả ba chân) | RS485 A | RS485 A | a4 = A **bus bo con**, b4 = B **bus bo con**, c4 = A **bus PC** |
| a5, b5, c5 | RS485 B (cả ba chân) | RS485 B | RS485 B | a5 = B **bus PC**; b5…b10 RS422 (mục 7.7) |
| 6–7 | không nối | không nối | không nối | RS422 |
| 7–30 | tiếp điểm rơ-le (mục 4.3) | đầu ra 8–15, đầu vào 16–31 (mục 5.3) | IN2.x 8–18, OUT2 19, IN1.x 20–30, OUT1 31 (mục 6.4) | RS232, ADC, DAC, IN, OUT (mục 7.7) |

- Bo con có bus RS485 trên hàng 4/5 (A/B). CPU có **hai** bus trên các chân a4/b4 (tới bo con) và c4/a5 (tới PC). Vì vậy
  dây nối khung giá phải đi riêng theo bo, không cắm thẳng chân với chân (người dùng đã kiểm, mục 1).
- Cuộn rơ-le RLMatrix và RLMUX dùng +12 V từ hàng 3 (COM của ULN2803 nối +12 V). Cuộn rơ-le RLPW dùng 5 V lấy từ +12 V qua
  LM2596 trên bo. MCU ở mọi bo dùng 3,3 V.

## 4. Bo RLPW: 12 rơ-le nguồn

### 4.1. Phần cứng và firmware

- MCU STM32F100C8T6 (48 chân), RS485 MAX485 trên USART1 (PA9/PA10, hướng PA8). Giữa A và B có điện trở R3 = 150 Ω
  (đầu cuối cố định trên bo).
- 12 rơ-le SPDT, cuộn 5 V, kéo bằng 2 × ULN2803 (U1 cho RL1–RL6, U2 cho RL7–RL12). LED D20–D31 báo rơ-le hút.
- Firmware `RLPWv1.0`, `SLAVE_ADDRESS 0x03`:
  - chỉ đọc reg 0;
  - `UpdateControlGPIO()` lặp liên tục: bit `k` = 1 → GPIO lên mức cao → ULN dẫn → RL`k+1` hút;
  - bit 12–15 gán cho PD2, PD1, PD0, PC12: trên chip 48 chân PD2/PC12 không có, PD0/PD1 là chân thạch anh, nên **không
    có tác dụng**;
  - không đọc lại, không báo lỗi riêng.
- Đường đi: GPIO → ULN2803 (đối chiếu sơ đồ: M01–M12 = PA3, PA2, PA1, PA0, PC15, PC14, PC13, PB9, PB8, PB7, PB6, PB5,
  **khớp `gpio.h` firmware**) → cuộn RL1–RL12.

### 4.2. Tiếp điểm: NC/NO và an toàn

Mỗi rơ-le có ba cực đưa ra giắc: `COMn` (chân 3), `OUTBn` (chân 4, **NC**), `OUTWn` (chân 5, **NO**).

| Trạng thái | COM nối với |
|---|---|
| bit = 1 (rơ-le hút) | `OUTW` (NO) |
| bit = 0, **hoặc RLPW mất điện / MCU reset / chưa nhận lệnh** | `OUTB` (NC) |

> **Nguồn cấp cho khối phải đi qua cặp `COM`–`OUTW` (NO).** Nếu đấu một nguồn vào `OUTB`, nguồn đó **đang bật** khi phần
> mềm ở trạng thái an toàn `Power = 0`, khi giá thử mất điện bo RLPW, hoặc khi CPU reset. Chỉ dùng `OUTB` khi chủ ý cần
> “bật khi nghỉ” (ví dụ nối tắt/xả tải).

### 4.3. Bảng bit → rơ-le → chân giắc

Quy luật với rơ-le `n` (1–12): `COMn` = b/c(2n+6); `OUTBn` = a(2n+5), a(2n+6); `OUTWn` = b/c(2n+5).

| Bit `Power` | Mặt nạ | Chân MCU | ULN2803 | Rơ-le | COM (chân giắc) | NC = OUTB, chân 4 | NO = OUTW, chân 5 |
|---|---|---|---|---|---|---|---|
| 0 | `0x0001` | PA3 | U1 IN1/OUT1 | RL1 | COM1: b8, c8 | OUTB1: a7, a8 | OUTW1: b7, c7 |
| 1 | `0x0002` | PA2 | U1 IN2/OUT2 | RL2 | COM2: b10, c10 | OUTB2: a9, a10 | OUTW2: b9, c9 |
| 2 | `0x0004` | PA1 | U1 IN3/OUT3 | RL3 | COM3: b12, c12 | OUTB3: a11, a12 | OUTW3: b11, c11 |
| 3 | `0x0008` | PA0 | U1 IN4/OUT4 | RL4 | COM4: b14, c14 | OUTB4: a13, a14 | OUTW4: b13, c13 |
| 4 | `0x0010` | PC15 | U1 IN5/OUT5 | RL5 | COM5: b16, c16 | OUTB5: a15, a16 | OUTW5: b15, c15 |
| 5 | `0x0020` | PC14 | U1 IN6/OUT6 | RL6 | COM6: b18, c18 | OUTB6: a17, a18 | OUTW6: b17, c17 |
| 6 | `0x0040` | PC13 | U2 IN1/OUT1 | RL7 | COM7: b20, c20 | OUTB7: a19, a20 | OUTW7: b19, c19 |
| 7 | `0x0080` | PB9 | U2 IN2/OUT2 | RL8 | COM8: b22, c22 | OUTB8: a21, a22 | OUTW8: b21, c21 |
| 8 | `0x0100` | PB8 | U2 IN3/OUT3 | RL9 | COM9: b24, c24 | OUTB9: a23, a24 | OUTW9: b23, c23 |
| 9 | `0x0200` | PB7 | U2 IN4/OUT4 | RL10 | COM10: b26, c26 | OUTB10: a25, a26 | OUTW10: b25, c25 |
| 10 | `0x0400` | PB6 | U2 IN5/OUT5 | RL11 | COM11: b28, c28 | OUTB11: a27, a28 | OUTW11: b27, c27 |
| 11 | `0x0800` | PB5 | U2 IN6/OUT6 | RL12 | COM12: b30, c30 | OUTB12: a29, a30 | OUTW12: b29, c29 |
| 12–15 | — | (không có tác dụng) | — | — | — | — | — |

- Bit 7–9 (RL8–RL10): khi `Mode ≠ 1` hoặc sau reset, `HMI_processing()` của CPU **tự bật** ba bit này. Chú thích trong mã
  gọi chúng là `vdd1/vdd2/vdd3`: trên giá thử gốc, ba rơ-le này cấp `CD40109_VDD1..3` cho 10 đầu ra `DOUT` của CPU
  (mục 7.2). Nếu không dùng `DOUT`, giá thử nên khai `hmi_forced_bits = {'Power': (7, 8, 9)}` và không gán đầu ra nào vào
  ba bit này (HMI bật chúng khi CPU reset hoặc rời chế độ PC). Cách khác: bỏ HMI trong firmware CPU để `Mode ≠ 1` về an
  toàn, khi đó dùng được cả bit 7–9 (A45 làm vậy từ 2026-12-13, [04](04_FIRMWARE_VA_PHAN_CUNG.md) mục 9).

### 4.4. PC cần gửi gì

- Ghi `Power` (DO 15) = OR mặt nạ các rơ-le cần hút. Ví dụ hút RL4, RL5, RL6, RL7, RL11, RL12:
  `0x0038 | 0x0040 | 0x0400 | 0x0800 = 0x0C78`.
  - PC → CPU: `0B 06 00 0F 0C 78 BC 41`
  - CPU → RLPW: `03 06 00 00 0C 78 8D 0A`
- Tắt hết: `Power = 0` (`0B 06 00 0F 00 00 B9 63`). Mọi COM về NC (`OUTB`).
- Khai báo: `Relay('<id>', '<nhãn>', bits=k)` hoặc `bits=(a, b, c)` cho nhiều rơ-le đóng cùng lúc (ví dụ nguồn ba pha). `Power` là thanh ghi
  giữ qua các bài (`hold_registers`).

## 5. Bo RLMatrix: ma trận 8 vào × 4 ra

### 5.1. Phần cứng và firmware

- MCU STM32F4 LQFP100: ký hiệu vẽ là STM32F103VET6, nhưng có tụ VCAP1/VCAP2 “-F4” và firmware dùng thư viện F4. Thạch anh
  12 MHz; RS485 trên USART1 (PA9/PA10, hướng PA8).
- 32 rơ-le Omron G6S-2 (2 cực đảo, cuộn 12 V), kéo bằng 4 × ULN2803 (COM của ULN nối +12 V). LED D1–D32 báo rơ-le hút.
- **Mỗi rơ-le là một điểm giao.** Hai cực mắc song song, chỉ dùng tiếp điểm **thường mở**: chân 5 và 8 (phía đầu vào) nối
  với chân 4 và 9 (COM, phía đầu ra). Chân 3, 10 (NC) để trống.
  - Bit = 0, mất điện hoặc reset: **mọi điểm giao hở** (an toàn).
- Firmware `RLMatrixv1.0`: `NUMBER_BYTES_OUT 4`.
  - reg 0 bit 0–15 → RL1–RL16; reg 1 bit 0–15 → RL17–RL32.
  - Bảng chân `gpio.h` (RL1 = PA3 … RL32 = PD14) **khớp từng chân với sơ đồ** (ULN U8, U7, U6, U5 → RLCtr1–32).

### 5.2. Cấu trúc ma trận và giắc

- Rơ-le RL`n` nối **đầu vào (cột)** `c = (n − 1) mod 8 + 1` với **đầu ra (hàng)** `r = (n − 1) div 8 + 1`.
- Bit `k = (r − 1) × 8 + (c − 1)` → thanh ghi `reg (k div 16)`, mặt nạ `1 << (k mod 16)`.
  - Công thức này **trùng với công thức `out*8+in` phần mềm đang dùng** (`Matrix`, `src/protocol.py`). Giả định cũ đã được
    sơ đồ xác nhận.
  - "Vào/ra" ở đây là tên theo mạch (cột CL / hàng RW), không bắt buộc nguồn ở cột. Giá thử có thể đưa **nguồn vào hàng RW
    và chân khối ra cột CL** (A45, 2026-12-13): khi đó bit = (hàng nguồn − 1) × 8 + (cột chân − 1), khai
    `Matrix(…, layout='in*8+out', inputs_count=4, outputs_count=8)` với `inputs` = hàng, `outputs` = cột. Quy tắc mục 5.4
    áp dụng theo **chân khối**: mỗi chân chỉ nối một nguồn.
- Chân giắc (mỗi tín hiệu 6 chân song song):
  - đầu vào `c`: a/b/c(32 − 2c) và a/b/c(33 − 2c), tức vào 1 = 30–31 … vào 8 = 16–17;
  - đầu ra `r`: a/b/c(16 − 2r) và a/b/c(17 − 2r), tức ra 1 = 14–15 … ra 4 = 8–9.

| Đầu ra (hàng) ↓ / Đầu vào (cột) → | Vào 1 (30–31) | Vào 2 (28–29) | Vào 3 (26–27) | Vào 4 (24–25) | Vào 5 (22–23) | Vào 6 (20–21) | Vào 7 (18–19) | Vào 8 (16–17) |
|---|---|---|---|---|---|---|---|
| Ra 1 (14–15) | RL1<br>reg0 `0x0001` | RL2<br>reg0 `0x0002` | RL3<br>reg0 `0x0004` | RL4<br>reg0 `0x0008` | RL5<br>reg0 `0x0010` | RL6<br>reg0 `0x0020` | RL7<br>reg0 `0x0040` | RL8<br>reg0 `0x0080` |
| Ra 2 (12–13) | RL9<br>reg0 `0x0100` | RL10<br>reg0 `0x0200` | RL11<br>reg0 `0x0400` | RL12<br>reg0 `0x0800` | RL13<br>reg0 `0x1000` | RL14<br>reg0 `0x2000` | RL15<br>reg0 `0x4000` | RL16<br>reg0 `0x8000` |
| Ra 3 (10–11) | RL17<br>reg1 `0x0001` | RL18<br>reg1 `0x0002` | RL19<br>reg1 `0x0004` | RL20<br>reg1 `0x0008` | RL21<br>reg1 `0x0010` | RL22<br>reg1 `0x0020` | RL23<br>reg1 `0x0040` | RL24<br>reg1 `0x0080` |
| Ra 4 (8–9) | RL25<br>reg1 `0x0100` | RL26<br>reg1 `0x0200` | RL27<br>reg1 `0x0400` | RL28<br>reg1 `0x0800` | RL29<br>reg1 `0x1000` | RL30<br>reg1 `0x2000` | RL31<br>reg1 `0x4000` | RL32<br>reg1 `0x8000` |

### 5.3. Bảng đầy đủ bit → chân MCU → rơ-le → chân giắc

| Bit k | Thanh ghi bo (reg) | Mặt nạ | Chân MCU | Rơ-le | Nối đầu vào (cột) | với đầu ra (hàng) |
|---|---|---|---|---|---|---|
| 0 | reg0 | `0x0001` | PA3 | RL1 | Vào 1 (a/b/c30, a/b/c31) | Ra 1 (a/b/c14, a/b/c15) |
| 1 | reg0 | `0x0002` | PA2 | RL2 | Vào 2 (a/b/c28, a/b/c29) | Ra 1 (a/b/c14, a/b/c15) |
| 2 | reg0 | `0x0004` | PA1 | RL3 | Vào 3 (a/b/c26, a/b/c27) | Ra 1 (a/b/c14, a/b/c15) |
| 3 | reg0 | `0x0008` | PA0 | RL4 | Vào 4 (a/b/c24, a/b/c25) | Ra 1 (a/b/c14, a/b/c15) |
| 4 | reg0 | `0x0010` | PC3 | RL5 | Vào 5 (a/b/c22, a/b/c23) | Ra 1 (a/b/c14, a/b/c15) |
| 5 | reg0 | `0x0020` | PC2 | RL6 | Vào 6 (a/b/c20, a/b/c21) | Ra 1 (a/b/c14, a/b/c15) |
| 6 | reg0 | `0x0040` | PC1 | RL7 | Vào 7 (a/b/c18, a/b/c19) | Ra 1 (a/b/c14, a/b/c15) |
| 7 | reg0 | `0x0080` | PC0 | RL8 | Vào 8 (a/b/c16, a/b/c17) | Ra 1 (a/b/c14, a/b/c15) |
| 8 | reg0 | `0x0100` | PB1 | RL9 | Vào 1 (a/b/c30, a/b/c31) | Ra 2 (a/b/c12, a/b/c13) |
| 9 | reg0 | `0x0200` | PB0 | RL10 | Vào 2 (a/b/c28, a/b/c29) | Ra 2 (a/b/c12, a/b/c13) |
| 10 | reg0 | `0x0400` | PC5 | RL11 | Vào 3 (a/b/c26, a/b/c27) | Ra 2 (a/b/c12, a/b/c13) |
| 11 | reg0 | `0x0800` | PC4 | RL12 | Vào 4 (a/b/c24, a/b/c25) | Ra 2 (a/b/c12, a/b/c13) |
| 12 | reg0 | `0x1000` | PA4 | RL13 | Vào 5 (a/b/c22, a/b/c23) | Ra 2 (a/b/c12, a/b/c13) |
| 13 | reg0 | `0x2000` | PA5 | RL14 | Vào 6 (a/b/c20, a/b/c21) | Ra 2 (a/b/c12, a/b/c13) |
| 14 | reg0 | `0x4000` | PA6 | RL15 | Vào 7 (a/b/c18, a/b/c19) | Ra 2 (a/b/c12, a/b/c13) |
| 15 | reg0 | `0x8000` | PA7 | RL16 | Vào 8 (a/b/c16, a/b/c17) | Ra 2 (a/b/c12, a/b/c13) |
| 16 | reg1 | `0x0001` | PD9 | RL17 | Vào 1 (a/b/c30, a/b/c31) | Ra 3 (a/b/c10, a/b/c11) |
| 17 | reg1 | `0x0002` | PD8 | RL18 | Vào 2 (a/b/c28, a/b/c29) | Ra 3 (a/b/c10, a/b/c11) |
| 18 | reg1 | `0x0004` | PB15 | RL19 | Vào 3 (a/b/c26, a/b/c27) | Ra 3 (a/b/c10, a/b/c11) |
| 19 | reg1 | `0x0008` | PB14 | RL20 | Vào 4 (a/b/c24, a/b/c25) | Ra 3 (a/b/c10, a/b/c11) |
| 20 | reg1 | `0x0010` | PB10 | RL21 | Vào 5 (a/b/c22, a/b/c23) | Ra 3 (a/b/c10, a/b/c11) |
| 21 | reg1 | `0x0020` | PB11 | RL22 | Vào 6 (a/b/c20, a/b/c21) | Ra 3 (a/b/c10, a/b/c11) |
| 22 | reg1 | `0x0040` | PB12 | RL23 | Vào 7 (a/b/c18, a/b/c19) | Ra 3 (a/b/c10, a/b/c11) |
| 23 | reg1 | `0x0080` | PB13 | RL24 | Vào 8 (a/b/c16, a/b/c17) | Ra 3 (a/b/c10, a/b/c11) |
| 24 | reg1 | `0x0100` | PD10 | RL25 | Vào 1 (a/b/c30, a/b/c31) | Ra 4 (a/b/c8, a/b/c9) |
| 25 | reg1 | `0x0200` | PD11 | RL26 | Vào 2 (a/b/c28, a/b/c29) | Ra 4 (a/b/c8, a/b/c9) |
| 26 | reg1 | `0x0400` | PD12 | RL27 | Vào 3 (a/b/c26, a/b/c27) | Ra 4 (a/b/c8, a/b/c9) |
| 27 | reg1 | `0x0800` | PD13 | RL28 | Vào 4 (a/b/c24, a/b/c25) | Ra 4 (a/b/c8, a/b/c9) |
| 28 | reg1 | `0x1000` | PC7 | RL29 | Vào 5 (a/b/c22, a/b/c23) | Ra 4 (a/b/c8, a/b/c9) |
| 29 | reg1 | `0x2000` | PC6 | RL30 | Vào 6 (a/b/c20, a/b/c21) | Ra 4 (a/b/c8, a/b/c9) |
| 30 | reg1 | `0x4000` | PD15 | RL31 | Vào 7 (a/b/c18, a/b/c19) | Ra 4 (a/b/c8, a/b/c9) |
| 31 | reg1 | `0x8000` | PD14 | RL32 | Vào 8 (a/b/c16, a/b/c17) | Ra 4 (a/b/c8, a/b/c9) |

### 5.4. PC cần gửi gì

- Một bo = hai word liền nhau (`Matrix0/1` của ID 6 ở DO 21–22, …). Ghi **cả hai bằng một FC16 dài 2**.
- Để cấp nguồn ở đầu vào `c` ra chân nối ở đầu ra `r`: đặt bit `(r−1)×8 + (c−1)`, xóa các bit khác của **cùng hàng `r`**.
- Quy tắc điện cần giữ:
  - **Một đầu ra chỉ được đóng với một đầu vào.** Đóng hai bit cùng hàng là **chập hai nguồn** với nhau.
  - Đóng hai hàng với cùng một đầu vào là nối hai điểm trên khối với nhau qua nguồn đó. Chỉ làm khi chủ ý, ví dụ cấp chung
    một nguồn xung cho hai chân.
  - Kiểu output `pin` của phần mềm chọn **một** nguồn cho mỗi chân, nên không tự sinh lệnh đóng hai đầu vào cùng một hàng.
- Ví dụ (bo ID 6), nối đầu vào 3 với đầu ra 3 (chân 26–27 ↔ 10–11): bit 18 → `Matrix1 = 0x0004`, `Matrix0 = 0`.
  - PC → CPU: `0B 10 00 15 00 02 04 00 00 00 04 12 87`
  - CPU → ID 6: `06 10 00 00 00 02 04 00 00 00 04 E8 18`
- Nhả hết bo ID 6: CPU gửi `06 10 00 00 00 02 04 00 00 00 00 E9 DB` (khi PC ghi `Matrix0 = Matrix1 = 0`).

## 6. Bo RLMUX: hai bộ chọn 32 → 1

### 6.1. Phần cứng

- MCU, thạch anh, RS485, ULN2803, LED giống RLMatrix (mục 5.1). 32 rơ-le G6S-2 cuộn 12 V; chân MCU → RLCtr1–32 khớp
  `gpio.h` firmware từng chân (RL1 = PA3, RL2 = PB1, RL3 = PA2, … RL32 = PD9).
- Hai cây rơ-le độc lập:
  - **MUX1**: IN1.1–IN1.32 → OUT1, dùng RL1–RL16;
  - **MUX2**: IN2.1–IN2.32 → OUT2, dùng RL17–RL32.
- Mỗi cây có 5 tầng. Mỗi rơ-le G6S-2 có hai cực; COM 4/9, NO 5/8, NC 3/10.

  | Tầng | MUX1 | MUX2 | Việc |
  |---|---|---|---|
  | 1 | RL1, RL3, RL5, RL9, RL10, RL12, RL14, RL16 | RL17, RL19, RL21, RL25, RL26, RL28, RL30, RL32 | mỗi rơ-le nhận 4 đầu vào (5 = .1, 3 = .2, 8 = .3, 10 = .4 của nhóm), ra 2 |
  | 2 | RL2, RL6, RL11, RL15 | RL18, RL22, RL27, RL31 | 4 → 2 |
  | 3 | RL4, RL13 | RL20, RL29 | 4 → 2 |
  | 4 | RL7 | RL23 | 4 → 2 |
  | 5 | RL8 | RL24 | 2 → 1, **hai cực mắc song song** ra OUT |
- Mỗi cực chỉ nối COM với một tiếp điểm, nên **hai đầu vào bất kỳ không bao giờ bị nối với nhau**. Chỉ đúng một đầu vào ra
  tới OUT; các đầu vào khác chỉ treo vào nút trung gian.

### 6.2. Firmware

- `RLMUXv1.0`: `MUX1_val = reg0 & 0xFF`, `MUX2_val = reg0 >> 8`.
- Tra `Mux_Decoder[32][2]` → 16 bit rơ-le của mỗi cây:
  - MUX1 → GPIO 0–15 = RL1–RL16;
  - MUX2 → GPIO 16–31 = RL17–RL32 (cùng bảng).
- **Không kiểm `< 32`.** Giá trị 32–255 đọc ra ngoài bảng và đóng rơ-le ngẫu nhiên. Phần mềm PC chặn kênh ≥ 32
  (`MuxLayout.channels = 32`).

### 6.3. Kết quả mô phỏng: kênh v ↔ IN x.(v+1)

Đã dựng lại toàn bộ dây nối giữa các tầng từ netlist (đối chiếu ảnh phóng to ở tầng 5), rồi mô phỏng 32 giá trị
`Mux_Decoder` cho cả hai cây. Kết quả:

- **Kênh `v` (0–31) nối đúng `IN x.(v+1)` → `OUT x`**, với cả 64 trường hợp, luôn đúng một đường.
- Chỉ khớp khi tiếp điểm NO là chân 5/8, NC là 3/10. Điều này cũng xác nhận chiều tiếp điểm G6S-2 dùng cho RLMatrix.
- Mỗi kênh đóng tối đa 5 rơ-le. Đường tín hiệu luôn đi qua 5 tiếp điểm nối tiếp (một tiếp điểm mỗi tầng).

> **Kênh 31 không phải “hở hết”.** Ở kênh 31, mọi rơ-le **nhả**, đường NC qua 5 tầng nối **IN x.32 thẳng vào OUT x**.
> Trạng thái này cũng xảy ra khi bo RLMUX mất điện. Phần mềm dùng kênh 31 làm trạng thái nghỉ (`idle_channel = 31`,
> an toàn `0x1F1F`) và validator cấm đo ở kênh 31, nên điều kiện là: **không đấu tín hiệu nào vào IN1.32 (b20) và
> IN2.32 (a8)**. Để trống hai chân này thì kênh 31 tương đương hở.

Các trạng thái khác cần biết:

- **Bo vừa cấp điện, chưa nhận lệnh:** reg 0 = 0, tức kênh 0 ở cả hai cây. IN1.1 và IN2.1 được nối ra OUT, 10 rơ-le hút,
  cho tới khi CPU gửi khung đầu tiên (≤ 1 vòng).
- **CPU ở `Mode ≠ 1` (HMI, sau reset):** CPU gửi `MUX = 0x0102` (RLMUX 1: MUX1 kênh 2 = IN1.3, MUX2 kênh 1 = IN2.2) và
  `MUX2..MUX4 = 0` (kênh 0, IN x.1). Đây chỉ là đường đo, không cấp nguồn, nhưng điểm đo bị nối vào đầu vào ADC/module.

### 6.4. Bảng kênh → chân giắc → rơ-le → word

OUT1: giắc b31, c31 (netlist có cả a31). OUT2: b19, c19 (netlist có cả a19). a30, a18 không nối.

| Kênh v | Vào MUX1 (chân giắc) | Vào MUX2 (chân giắc) | Rơ-le MUX1 hút | Rơ-le MUX2 hút | Word `MUXx`: MUX1 = v, MUX2 nghỉ | Word: MUX2 = v, MUX1 nghỉ |
|---|---|---|---|---|---|---|
| 0 | IN1.1 (c28) | IN2.1 (b18) | RL1,RL2,RL4,RL7,RL8 | RL17,RL18,RL20,RL23,RL24 | `0x1F00` | `0x001F` |
| 1 | IN1.2 (a29) | IN2.2 (c18) | RL2,RL4,RL7,RL8 | RL18,RL20,RL23,RL24 | `0x1F01` | `0x011F` |
| 2 | IN1.3 (c29) | IN2.3 (b17) | RL1,RL4,RL7,RL8 | RL17,RL20,RL23,RL24 | `0x1F02` | `0x021F` |
| 3 | IN1.4 (b29) | IN2.4 (a16) | RL4,RL7,RL8 | RL20,RL23,RL24 | `0x1F03` | `0x031F` |
| 4 | IN1.5 (b30) | IN2.5 (c17) | RL2,RL3,RL7,RL8 | RL18,RL19,RL23,RL24 | `0x1F04` | `0x041F` |
| 5 | IN1.6 (c30) | IN2.6 (a17) | RL2,RL7,RL8 | RL18,RL23,RL24 | `0x1F05` | `0x051F` |
| 6 | IN1.7 (a28) | IN2.7 (a15) | RL3,RL7,RL8 | RL19,RL23,RL24 | `0x1F06` | `0x061F` |
| 7 | IN1.8 (c27) | IN2.8 (c14) | RL7,RL8 | RL23,RL24 | `0x1F07` | `0x071F` |
| 8 | IN1.9 (c26) | IN2.9 (c13) | RL4,RL5,RL6,RL8 | RL20,RL21,RL22,RL24 | `0x1F08` | `0x081F` |
| 9 | IN1.10 (b27) | IN2.10 (b14) | RL4,RL6,RL8 | RL20,RL22,RL24 | `0x1F09` | `0x091F` |
| 10 | IN1.11 (b28) | IN2.11 (c16) | RL4,RL5,RL8 | RL20,RL21,RL24 | `0x1F0A` | `0x0A1F` |
| 11 | IN1.12 (a27) | IN2.12 (b16) | RL4,RL8 | RL20,RL24 | `0x1F0B` | `0x0B1F` |
| 12 | IN1.13 (b25) | IN2.13 (b15) | RL6,RL8,RL9 | RL22,RL24,RL25 | `0x1F0C` | `0x0C1F` |
| 13 | IN1.14 (b26) | IN2.14 (c15) | RL6,RL8 | RL22,RL24 | `0x1F0D` | `0x0D1F` |
| 14 | IN1.15 (a26) | IN2.15 (b13) | RL8,RL9 | RL24,RL25 | `0x1F0E` | `0x0E1F` |
| 15 | IN1.16 (c25) | IN2.16 (c12) | RL8 | RL24 | `0x1F0F` | `0x0F1F` |
| 16 | IN1.17 (a24) | IN2.17 (c11) | RL7,RL10,RL11,RL13 | RL23,RL26,RL27,RL29 | `0x1F10` | `0x101F` |
| 17 | IN1.18 (a25) | IN2.18 (b12) | RL7,RL11,RL13 | RL23,RL27,RL29 | `0x1F11` | `0x111F` |
| 18 | IN1.19 (c24) | IN2.19 (a14) | RL7,RL10,RL13 | RL23,RL26,RL29 | `0x1F12` | `0x121F` |
| 19 | IN1.20 (b24) | IN2.20 (a13) | RL7,RL13 | RL23,RL29 | `0x1F13` | `0x131F` |
| 20 | IN1.21 (a23) | IN2.21 (a11) | RL7,RL11,RL12 | RL23,RL27,RL28 | `0x1F14` | `0x141F` |
| 21 | IN1.22 (c23) | IN2.22 (a12) | RL7,RL11 | RL23,RL27 | `0x1F15` | `0x151F` |
| 22 | IN1.23 (b23) | IN2.23 (b11) | RL7,RL12 | RL23,RL28 | `0x1F16` | `0x161F` |
| 23 | IN1.24 (c22) | IN2.24 (c10) | RL7 | RL23 | `0x1F17` | `0x171F` |
| 24 | IN1.25 (a21) | IN2.25 (c9) | RL13,RL14,RL15 | RL29,RL30,RL31 | `0x1F18` | `0x181F` |
| 25 | IN1.26 (a22) | IN2.26 (b10) | RL13,RL15 | RL29,RL31 | `0x1F19` | `0x191F` |
| 26 | IN1.27 (b22) | IN2.27 (a10) | RL13,RL14 | RL29,RL30 | `0x1F1A` | `0x1A1F` |
| 27 | IN1.28 (c21) | IN2.28 (a9) | RL13 | RL29 | `0x1F1B` | `0x1B1F` |
| 28 | IN1.29 (a20) | IN2.29 (b8) | RL15,RL16 | RL31,RL32 | `0x1F1C` | `0x1C1F` |
| 29 | IN1.30 (b21) | IN2.30 (c8) | RL15 | RL31 | `0x1F1D` | `0x1D1F` |
| 30 | IN1.31 (c20) | IN2.31 (b9) | RL16 | RL32 | `0x1F1E` | `0x1E1F` |
| 31 (nghỉ) | IN1.32 (b20) **để trống** | IN2.32 (a8) **để trống** | không | không | `0x1F1F` | `0x1F1F` |

Chân giắc IN không theo thứ tự (đi dây tối ưu mạch in). Khi đấu dây phải tra bảng này, không suy theo quy luật.

### 6.5. PC cần gửi gì

- Word `MUXx` = `kênh_MUX1 | (kênh_MUX2 << 8)`. Bộ không dùng để ở 31. Ghi FC06 vào DO 11–14.
- Đổi kênh một bộ thì giữ nguyên byte của bộ kia. Ví dụ RLMUX 1 đang đo MUX2 kênh 1 (`0x011F`); chuyển sang MUX1 kênh 3
  mà vẫn giữ MUX2 thì ghi `0x0103`. Bộ chạy bài hiện đưa bộ không đo về 31.
- Ví dụ đo điểm nối vào IN1.4 (b29) của RLMUX ID 10, với OUT1 nối tới `ADC_VOL4` của CPU (`ADC3`):
  - PC → CPU: `0B 06 00 0B 1F 03 B0 93`
  - CPU → ID 10: `0A 06 00 00 1F 03 C0 80`
  - rơ-le RL4, RL7, RL8 hút;
  - chờ `mux_settle_ms` + `di_update_ms`, rồi đọc DI 10 (`ADC3_val`).
- Khai báo: `Adc(<chân>, '<ADCk_val>', mux=<kênh>, mux_bank=<0: MUX1 | 1: MUX2>, mux_register=…)`. Kênh khai báo = số `IN` trừ 1.

## 7. Bo CPU: vào/ra trực tiếp

### 7.1. MCU và hai bus

- MCU STM32F4 LQFP100. Ký hiệu vẽ là F103VET6, nhưng có tụ VCAP C89/C90 và firmware dùng F4. Thạch anh 12 MHz.
- Nguồn: +12 V (hàng 3) qua diode, rồi LM2596 xuống 5 V, rồi LM1117 xuống 3,3 V. B1212S tạo ±12 V cách ly cho op-amp.
- Bus PC: USART2 PD5/PD6, hướng PD7 → giắc c4 (A), a5 (B). Slave = `SLAVE_ADDRESS 0x08 + Slave_ID`.
  - Mã hiện tại gán cứng `Slave_ID = 3` (lệnh `Read_board_ID()` đang bị chú thích), nên **slave luôn = 11**, không theo công
    tắc trên bo.
- Bus bo con: USART1 PA9/PA10, hướng PA8 → giắc a4 (A), b4 (B). CPU làm master.

### 7.2. `DOUT` (DO 8, bit 0–9) → 10 đầu ra mức logic

Đường đi: GPIO → CD40109 (dịch mức 3,3 V → `VDDx`, không đảo, các chân ENABLE nối 3,3 V) → `OUTn` → giắc.

| Bit `DOUT` | Chân MCU | Net | IC dịch mức | Đầu ra | Chân giắc | Nguồn mức ra |
|---|---|---|---|---|---|---|
| 0 | PE5 | MCU_CTR1 | U17 A→E | OUT1 | a31, b31 | `CD40109_VDD1` (a2) |
| 1 | PE6 | MCU_CTR2 | U17 B→F | OUT2 | c31, a30 | VDD1 |
| 2 | PC13 | MCU_CTR3 | U17 D→H | OUT3 | b30, c30 | VDD1 |
| 3 | PC14 | MCU_CTR4 | U17 C→G | OUT4 | a29, b29 | VDD1 |
| 4 | PC3 | MCU_CTR5 | U19 B→F | OUT5 | c29, a28 | `CD40109_VDD2` (b2) |
| 5 | PA0 | MCU_CTR6 | U19 A→E | OUT6 | b28, c28 | VDD2 |
| 6 | PA1 | MCU_CTR7 | U19 D→H | OUT7 | a27, b27 | VDD2 |
| 7 | PA2 | MCU_CTR8 | U19 C→G | OUT8 | c27, a26 | VDD2 |
| 8 | PA3 | MCU_CTR9 | U21 B→F | OUT9 | b26, c26 | `CD40109_VDD3` (c2) |
| 9 | PA5 | MCU_CTR10 | U21 A→E | OUT10 | a25, b25 | VDD3 |

- Bit = 1 → `OUTn` = `VDDx`; bit = 0 → 0 V. Đây là **mức logic**, dòng ra nhỏ, không kéo tải nguồn.
- **Phải có điện áp trên a2/b2/c2** thì đầu ra mới có mức. Giá thử gốc cấp các chân này qua RLPW RL8–RL10 (bit 7–9, mục 4.3).
- Firmware chiếm một số bit khi bật chức năng khác: encoder bit 5–7, SSI bit 1–3, xung bit 0
  ([04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 4).

### 7.3. `DIN` (DI 20, bit 0–9) ← 10 đầu vào qua opto

Đường đi: `INn` (giắc) → anode LED opto ACSL-6400 → cathode → 5,6 kΩ → GND (100 nF lọc). Phía ra: `V0` kéo lên 3,3 V
qua 10 kΩ → `TOMCUn` → GPIO.

| Bit `DIN` | Đầu vào | Chân giắc | Opto | Chân MCU |
|---|---|---|---|---|
| 0 | IN1 | c25, a24 | U16 kênh 1 | PE7 |
| 1 | IN2 | b24, c24 | U16 kênh 2 | PE8 |
| 2 | IN3 | a23, b23 | U16 kênh 3 | PE9 |
| 3 | IN4 | c23, a22 | U16 kênh 4 | PE10 |
| 4 | IN5 | b22, c22 | U18 kênh 1 | PE11 |
| 5 | IN6 | a21, b21 | U18 kênh 2 | PE12 |
| 6 | IN7 | c21, a20 | U18 kênh 3 | PE13 |
| 7 | IN8 | b20, c20 | U18 kênh 4 | PE14 |
| 8 | IN9 | a19, b19 | U20 kênh 1 | PE15 |
| 9 | IN10 | c19, a18 | U20 kênh 2 | PB10 |

- **Mức đảo:** có dòng vào IN (LED sáng) → `V0` kéo xuống → bit = **0**. IN hở hoặc 0 V → bit = **1**. Firmware không đảo
  lại.
- Đầu vào **chung đất với CPU** (cathode về GND qua 5,6 kΩ), không cách ly. Dòng LED ≈ (U_IN − 1,5 V) / 5,6 kΩ: khoảng
  0,6 mA ở 5 V, 4,5 mA ở 27 V. Mức kích nhỏ nhất phải thử trên mạch hoặc tra datasheet ACSL-6400 trước khi dùng cho tín
  hiệu 5 V.
- U20 kênh 3–4 (IN11/IN12) có trên sơ đồ nhưng không nối vào MCU.

### 7.4. ADC 5 kênh (DI 7–11)

Đường đi: `ADC_VOLn` (giắc) → tầng 1 (TL082, khuếch đại vi sai đối xứng, đầu − nối đất) → tầng 2 (mạch trừ với
`V_ref`, hệ số 1) → kẹp 1N4148 về 3,3 V/GND → chân ADC. Giá trị in trên sơ đồ Altium **không phải** linh kiện đã hàn
(sơ đồ vẽ 5 kênh giống hệt nhau, R50 = R56 = 5k, tầng 2 10k/100k; không khớp kênh nào của firmware).

Phương án chốt 2026-12-16 (người dùng hàn lại bo CPU; firmware giữ đơn vị 0,01 V, chỉ đổi hằng số cho khớp mạch):

```
V_ref = 3,3 V / 2              R61 = 0, R62 = R69 (VOL1); R59 = 0, R60 = R67 (VOL2)
Tầng 1 (U11A / U12A)           R52 = R54, R50 = R56  →  V1 = K × V_in,  K = R56/R54
Tầng 2 (U11B / U12B)           R58 = R64 = R66 = R70  →  V_ADC = V_ref − V1
Firmware (main.c)              V = (1,65 − N × 0,00080566) × H,  H = R54/R56;  ADCk_val = (int16)(V × 100)
PC (hardware.py)               V_in = ADCk_val × scale + offset   (danh định 0,01 / 0; hiệu chuẩn tinh chỉnh)
```

| DI | Tên | Giắc `ADC_VOLn` | Chân MCU | Linh kiện (R54 = R52 / R56 = R50) | H firmware | Dải ±1,65 × H | Bước ADC |
|---|---|---|---|---|---|---|---|
| 7 | `ADC0_val` | VOL1: b13, c13 | PB1 (ch9) | 100k / 13k | 7,692 | ±12,7 V | 6,2 mV |
| 8 | `ADC1_val` | VOL2: a14, b14 | PB0 (ch8) | 100k / 47k | 2,128 | ±3,5 V | 1,7 mV |
| 9 | `ADC2_val` | VOL3: c14, a15 | PC4 (ch14) | không đổi (≈ 6,8k) | 14,5 | ±24 V | 12 mV |
| 10 | `ADC3_val` | VOL4: b15, c15 | PC5 (ch15) | không đổi (12k) | 8,33 | ±13,7 V | 6,7 mV |
| 11 | `ADC4_val` | VOL5: a16, b16 | PA7 (ch7) | không đổi (22k) | 4,55 | ±7,5 V | 3,7 mV |

- H cũ (62,5 / 30,3 / 14,5 / 8,33 / 4,55) khớp đúng R54 = 100k với R56 = 1,6k / 3,3k / 6,8–6,9k / 12k / 22k: thiết kế cũ
  đã là tầng 1 đối xứng.
- Đơn vị gửi 0,01 V → độ phân giải 10 mV mọi kênh (đủ cho dung sai A45). int16 chứa tới ±327 V nên vẫn đo được dải
  > 100 V nếu chọn R56 nhỏ (VOL1 cũ ±103 V); đổi sang mV (×1000) thì chỉ còn ±32,7 V.
- Firmware làm tròn tới 0,01 V gần nhất (`ADC_ToCenti`, từ 2026-12-16; trước đó cắt phần lẻ về phía 0).
- Lỗi do `V_ref` lệch: offset = ΔV_ref × H; do điện trở các cặp không bằng nhau: lệch scale/offset vài %. VDDA lệch
  không gây offset (V_ref chia từ cùng 3,3 V, ADC cũng theo VDDA). Luôn hiệu chuẩn bằng trang Kiểm tra kênh.
- Tụ C19 = C23 (VOL1), C18 = C22 (VOL2) giữ bằng nhau. VOL2 47k × 100 nF ≈ 5 ms, ổn định 0,1 % ≈ 35 ms; PC hiện chờ
  `di_update_ms + mux_settle_ms` ≈ 1,5 s nên đủ.
- Quá áp khi khối hỏng: tầng 2 có thể đẩy chân ADC ra ngoài 0–3,3 V, dòng đi qua diode kẹp vào đường 3,3 V (trang
  AD_DA không có điện trở nối tiếp trước diode; nên thêm ≈ 1k). VOL2 với 47k: +27 V vào chân → chân 3 U12A ≈ 8,6 V,
  trong nguồn ±12 V.
- Đường từ OUT của RLMUX tới `ADC_VOLn` nằm trên dây khung giá. Khai `Adc(…, 'ADCk_val', …)` phải đúng với `ADC_VOLn`
  mà OUT đó được nối tới (VOL1 → `ADC0_val`, …, VOL5 → `ADC4_val`).
- PC chỉ đọc (FC03). **Lọc thông thấp bậc 1 (RC số) trong vòng lặp chính CPU** (2026-12-16, `adc.h`/`adc.c`,
  `ADC_process`; không lọc trong ngắt, theo kiểu `D:\tmp\RemoteControl`):
  - Xung nhịp: thạch anh 25 MHz (schematic ghi 12 MHz là sai so với bo đã hàn) → SYSCLK 168 MHz → PCLK2 84 MHz →
    `ADC_Prescaler_Div4` = **21 MHz** (trước Div2 = 42 MHz, vượt mức tối đa 36 MHz của F407). Lấy mẫu 480 chu kỳ mọi kênh.
    DMA vòng 6 phần tử như cũ: `ADC1ConvertedValue[6]` luôn là lần quét mới nhất.
  - Mỗi vòng lặp chính, `ADC_FilterRun()` lấy `ADC_FILTER_SAMPLES` = 10 mẫu cách nhau `ADC_SAMPLE_MS` = 2 ms (≈ 20 ms),
    cả 6 kênh: `ADC_Filter = a·mẫu + (1 − a)·ADC_Filter`; giá trị lọc **nhớ qua các vòng**.
  - `a = ADC_FILTER_ALPHA` = 0,1 khi ổn định (hằng số thời gian 10 mẫu = 1 vòng; 0,01 quá chậm khi đổi đầu vào bằng tay, sửa 2026-12-17). Sau khi khởi động lại: `a = 1/n`
    cho mẫu thứ n tới khi 1/n < α (vòng 1 = trung bình 10 mẫu, từ vòng 2 là RC), để không
    giữ mẫu đầu làm giá trị lệch.
  - Khởi động lại toàn bộ khi `Modbus_DO` (lệnh PC) khác vòng trước: các bo con đã được ghi ở đầu vòng, chờ
    `ADC_SETTLE_MS` = 20 ms rồi mới lấy mẫu, nên không lẫn giá trị kênh MUX cũ. Vòng lặp dài thêm ≈ 20 ms (+ 20 ms khi
    đầu ra đổi). PC đọc sau `di_update_ms` (≈ 2 vòng) → đã có ít nhất 10–20 mẫu sau khi đổi.
  - Kênh Ohm: dò thang từ 2,2 MΩ xuống 220 Ω bằng mẫu tức thời (`Delay(2)` sau mỗi lần đổi); thang tìm được giữ tới
    vòng sau nên `ADC_FilterRun` lọc kênh 6 trên thang đó. Cùng thang với vòng trước → tính Ohm từ giá trị lọc; khác
    thang → dùng mẫu tức thời và khởi động lại kênh 6. Logic dò thang viết lại bằng bảng `Ohm_ref`/`Ohm_unit`, cùng
    thứ tự và công thức cũ.
  - Kết quả gửi PC làm tròn tới 0,01 V gần nhất. PC không đổi. Sau khi nạp phải hiệu chuẩn lại scale/offset ADC.

### 7.5. DAC (DO 7 `DAC_val`) → `DAC_OUT`

```
V_ref = 3,3 V / 2              R43 = 0, R44 = R47
U10A                           đệm PA4
U10B                           R45 = R46 = 10k, R42 = R48 = 30k  →  DAC_OUT = G × (V_ref − V_PA4),  G = R42/R45 = 3
Firmware (main.c)              V_PA4 = 1,65 − DAC_val / 100 / 3     (mã DAC 12 bit, kẹp 0–4095)
                               →  DAC_OUT = 0,01 V × DAC_val
PC (hardware.py)               DAC_val = round((V − offset) / scale)   (danh định scale 0,01, offset 0)
```

- STM32 bật bộ đệm đầu ra DAC → PA4 chỉ ra ≈ 0,2…3,1 V → `DAC_OUT` ≈ ±1,45 × G = **±4,35 V**, `DAC_val` dùng được
  **−435…+435** (`Dac(count_min=-435, count_max=435)`; PC chặn ngoài khoảng này thay vì để firmware kẹp im lặng).
- Bước đặt 10 mV (bước DAC thật 0,8 mV × 3 ≈ 2,4 mV). Các mức bài A45 (0,02 / 0,09 / 0,14 V …) đều là bội 10 mV.
- Offset do V_ref lệch: G × ΔV_ref; VDDA lệch không gây offset. Hiệu chuẩn tab DAC trang Kiểm tra kênh (≥ 5 điểm
  −3…+3 V đo tại chân XP1) rồi chép `scale`/`offset`.
- Giữ C15 = C17 (đối xứng). TL082 nguồn ±12 V ra đủ ±4,35 V. Tụ C15 = C17 song song R42/R48: τ = 30k × 100 nF = 3 ms, ổn định ≈ 15 ms.
- Đổi G khác: sửa `3.0f` trong `main.c` (= R42/R45), `count_min/max = ±1,45 × G × 100`.
- `DAC_OUT` ra giắc **a17, b18, c18**, nối RLMUX 1 OUT1 (dây khung giá); A45 phân phối tới 7 chân XP1 (`dac_mux`).
- Ví dụ cần +0,40 V (danh định): `DAC_val = 40` → PC `0B 06 00 07 00 28 38 BF`.

### 7.6. Đo điện trở (DI 12 `Ohm_val`)

- Đường đi: `ADC_OMH` (giắc c16, c17) ↔ R cần đo ↔ GND. Điện trở chuẩn nối từ 3,3 V qua transistor PNP Q1–Q5; GPIO mức
  thấp = chọn điện trở đó.

  | GPIO | Transistor | R chuẩn (sơ đồ) | Firmware giả định |
  |---|---|---|---|
  | PE4 | Q1 | R147 = 220 Ω | 220 Ω |
  | PE3 | Q2 | R148 = 2,2 kΩ | 2,2 kΩ |
  | PE2 | Q3 | R149 = 22 kΩ | 22 kΩ |
  | PE1 | Q4 | R150 = 222 kΩ | 220 kΩ |
  | PE0 | Q5 | R151 = 2 MΩ | 2,2 MΩ |
- Firmware thử từ thang 2,2 MΩ xuống 220 Ω, mỗi bước chờ 1 ms. Công thức `R = V × R_chuẩn / (3,3 − V)`.
- Mã hóa `Ohm_val`:
  - bit 15–14 = đơn vị: 0 = Ω, 1 = kΩ, 2 = MΩ, 3 = vượt thang;
  - bit 13–0 = giá trị × 100 (tối đa 163,83).
- Lưu ý R150/R151 vẽ khác giá trị firmware giả định.

### 7.7. Bảng giắc CPU đầy đủ

| Chân | Tín hiệu | Chân | Tín hiệu |
|---|---|---|---|
| a1, b1, c1, a32, b32, c32 | GND | a2 / b2 / c2 | `CD40109_VDD1` / `VDD2` / `VDD3` |
| a3, b3, c3 | +12 V | a4 / b4 | RS485 A / B **bus bo con** (USART1) |
| c4 / a5 | RS485 A / B **bus PC** (USART2) | b5, c5, a6, b6 | RS422 #1 A, B, Y, Z |
| c6, a7, b7, c7 | RS422 #2 A, B, Y, Z | a8, b8, c8, a9 | RS422 #3 A, B, Y, Z |
| b9, c9, a10, b10 | RS422 #4 A, B, Y, Z | c10 / a11 | RS232 #1 TX / RX |
| b11 / c11 | RS232 #2 TX / RX | a12 / b12 | RS232 #3 TX / RX |
| c12 / a13 | RS232 #4 TX / RX | b13, c13 | `ADC_VOL1` (ADC0) |
| a14, b14 | `ADC_VOL2` (ADC1) | c14, a15 | `ADC_VOL3` (ADC2) |
| b15, c15 | `ADC_VOL4` (ADC3) | a16, b16 | `ADC_VOL5` (ADC4) |
| c16, c17 | `ADC_OMH` (đo điện trở) | a17, b18, c18 | `DAC_OUT` |
| b17 | nhãn lạ “PB16”, không nối MCU | a18 … c25 | IN1–IN10 (mục 7.3) |
| a25 … b31 | OUT1–OUT10 (mục 7.2) | | |

## 8. Quy trình khi có bảng đấu dây chính xác

1. **Lập bảng phân bổ** của giá thử trong file riêng (mẫu: [09 Phân bổ đấu dây A45](09_PHAN_BO_DAU_DAY_A45.md)), mỗi dòng
   một tín hiệu. Cột “chân giắc” tra ở mục 4.3, 5.3, 6.4, 7. Ví dụ dòng:

   | Tín hiệu | Loại | Bo (ID) | Đầu vào/ra trên bo | Chân giắc bo | Bit/kênh | Thanh ghi PC (DO) | Word/mặt nạ |
   |---|---|---|---|---|---|---|---|
   | Nguồn vào khối | nguồn | RLPW (3) | RL7, COM7–OUTW7 | b20/c20 – b19/c19 | bit 6 | 15 `Power` | `0x0040` |
   | Nguồn vào 3 → điểm ra 3 | cấp tín hiệu | RLMatrix (6) | vào 3 → ra 3 | 26–27 → 10–11 | bit 18 | 22 `Matrix1` | `0x0004` |
   | Điểm đo → ADC3 | đo | RLMUX (10) MUX1 | IN1.4 → OUT1 | b29 → b31/c31 | kênh 3 | 11 `MUX` | `0x1F03` |

2. **Kiểm điện** trước khi khai báo:
   - nguồn RLPW đi qua NO (`OUTW`);
   - IN1.32, IN2.32 của mọi RLMUX để trống;
   - không hàng matrix nào cần hai nguồn cùng lúc;
   - dòng/áp qua rơ-le G6S-2 (matrix, MUX) trong giới hạn;
   - mỗi OUT của RLMUX nối riêng một đầu đo, không nối chung hai OUT.
3. **Khai báo** trong `benches/<giá_thử>/hardware.py` ([06 Cấu hình](06_CAU_HINH_PROFILE.md)):
   - nguồn: `Relay(..., bits=…)`;
   - cấp tín hiệu: `Matrix(id, …, inputs={số vào: nguồn}, outputs={số ra: chân})`;
   - đo: `Adc(chân, 'ADCk_val', mux=kênh, mux_bank=…)`; mô-đun đo RS485 của PC: `Meter(...)`.

   Ánh xạ chưa đo kiểm ghi `status=ASSUMED`. Phần mềm tự tính word và an toàn.
4. **Chạy trên COM ảo**: trong **Hai mảng STM32**, xem khung RTU PC gửi có đúng word ở bảng trên không.
5. **Kiểm trên mạch thật, không tải**:
   - ghi từng word bằng hộp thoại Hai mảng STM32;
   - nhìn **LED rơ-le** trên bo con: đúng rơ-le theo bảng mục 4.3, 5.2, 6.4;
   - đo thông mạch/điện áp tại chân giắc;
   - kiểm `BoardErr = 0`, `LoopCnt` tăng.
6. Đạt thì đổi `status` thành `verified` và ghi kết quả vào `PROGRESS.md`.

## 9. Điểm lệch và lưu ý phát hiện khi đối chiếu

| # | Nội dung | Mức | Đề xuất |
|---|---|---|---|
| 1 | **Dấu DAC:** U10B trừ + firmware cho `DAC_OUT = +0,01 V × DAC_val` (phương án 2026-12-16, mục 7.5) | Hệ số **dương** | Khai `Dac(scale=0.01)`; hiệu chuẩn 5 điểm |
| 2 | **Kênh MUX 31 nối IN x.32**, không phải hở. Mất điện RLMUX cũng ở trạng thái này | Quan trọng khi đấu dây | Để trống IN1.32 (b20), IN2.32 (a8) trên mọi RLMUX; tài liệu gọi kênh 31 là “kênh nghỉ” |
| 3 | **RLPW NC đóng khi nghỉ**: `Power = 0`, mất điện bo, reset CPU → COM–OUTB | Quan trọng khi đấu dây | Nguồn cấp khối đi qua COM–OUTW (NO) |
| 4 | RLMUX vừa cấp điện ở kênh 0 (IN x.1 nối OUT) tới khi CPU gửi lệnh. CPU `Mode ≠ 1` gửi `MUX = 0x0102`, `MUX2..4 = 0` | Lưu ý | Chỉ là đường đo; không đặt nguồn vào IN x.1 qua MUX |
| 5 | Matrix: công thức bit `(ra−1)×8 + (vào−1)` **đã xác nhận** bằng sơ đồ; mọi điểm giao hở khi bit = 0 hoặc mất điện | Khớp | Bỏ chữ “giả định” trong tài liệu |
| 6 | MUX: kênh v ↔ IN x.(v+1) **khớp** với cả 64 trường hợp mô phỏng | Khớp | — |
| 7 | RLPW bit 12–15 không có tác dụng; bit 7–9 bị HMI ép (gốc là `vdd1..3` cho CD40109) | Lưu ý | Khai `hmi_forced_bits`, không gán đầu ra vào bit 7–9; hoặc bỏ HMI trong firmware CPU (A45) |
| 8 | `DOUT` cần `CD40109_VDD1..3` trên giắc a2/b2/c2; giá thử gốc cấp qua RLPW RL8–RL10 | Lưu ý nếu dùng `DOUT` | Khi cần đầu ra logic phải cấp VDD riêng |
| 9 | `DIN` mức đảo (có dòng = 0), chung đất, dòng LED nhỏ với 5 V | Lưu ý | Thử ngưỡng trước khi dùng |
| 10 | CPU: `Slave_ID = 3` gán cứng (không đọc công tắc), slave luôn 11 | Khớp với PC | [04](04_FIRMWARE_VA_PHAN_CUNG.md) mục 6 đã sửa theo |
| 11 | Tầng ADC/DAC: giá trị vẽ khác linh kiện hàn (người dùng xác nhận); bộ chia `V_ref` vẽ cho ≈ 1,96–2,2 V dù nhãn 1,65 V | Đã có quyết định | Theo firmware; hiệu chuẩn offset bằng đo |
| 12 | Ohm: R150 vẽ 222 kΩ, R151 vẽ 2 MΩ; firmware dùng 220 kΩ, 2,2 MΩ | Nhỏ | Kiểm khi cần đo điện trở |
| 13 | RLPW có điện trở 150 Ω cố định giữa A–B trên bo | Lưu ý | Bus đã chạy tốt (mục 1); chú ý khi thêm bo có đầu cuối |
| 14 | Firmware RLMUX không chặn kênh ≥ 32 | Đã chặn ở PC | Giữ `MuxLayout.channels = 32` |
| 15 | Ký hiệu MCU của CPU/RLMatrix/RLMUX vẽ là F103VET6, thực tế là F4 (VCAP, thư viện F4) | Chỉ là tài liệu | — |

## 10. Phụ lục: khung mẫu (CRC đã tính)

PC → CPU dùng slave 11 (`0x0B`). CPU → bo con là khung CPU tự gửi lại mỗi vòng sau khi chép lệnh.

| Việc | PC → CPU | CPU → bo con |
|---|---|---|
| Vào chế độ máy tính: `Mode = 1`, `Plan = 2` | `0B 10 00 01 00 02 04 00 01 00 02 C3 BA` | — |
| Hút RL7 (`Power = 0x0040`) | `0B 06 00 0F 00 40 B8 93` | `03 06 00 00 00 40 89 D8` |
| Hút RL4–RL7, RL11, RL12 (`0x0C78`) | `0B 06 00 0F 0C 78 BC 41` | `03 06 00 00 0C 78 8D 0A` |
| Nhả hết RLPW (`Power = 0`) | `0B 06 00 0F 00 00 B9 63` | `03 06 00 00 00 00 88 28` |
| Bo 6: vào 3 → ra 3 (`Matrix1 = 0x0004`) | `0B 10 00 15 00 02 04 00 00 00 04 12 87` | `06 10 00 00 00 02 04 00 00 00 04 E8 18` |
| Bo 6: vào 4 → ra 4 (`Matrix1 = 0x0800`) | `0B 10 00 15 00 02 04 00 00 08 00 14 84` | `06 10 00 00 00 02 04 00 00 08 00 EE 1B` |
| Bo 8: vào 1 → ra 1 (`Matrix3_0 = 0x0001`) | `0B 10 00 19 00 02 04 00 01 00 00 42 D1` | `08 10 00 00 00 02 04 00 01 00 00 8C F3` |
| `DAC_val = 258` (≈ +0,40 V, offset 0, mục 7.5) | `0B 06 00 07 01 02 B8 F0` | — |
| RLMUX 1: MUX1 kênh 3 (IN1.4 → OUT1) | `0B 06 00 0B 1F 03 B0 93` | `0A 06 00 00 1F 03 C0 80` |
| RLMUX 1: MUX2 kênh 1 (IN2.2 → OUT2) | `0B 06 00 0B 01 1F B8 FA` | `0A 06 00 00 01 1F C8 E9` |
| RLMUX 2: MUX1 kênh 1 (IN1.2 → OUT1) | `0B 06 00 0C 1F 01 80 93` | `0B 06 00 00 1F 01 40 90` |
| RLMUX 1/2/3/4 về nghỉ `0x1F1F` | (ghi DO 11–14) | `0A 06 00 00 1F 1F C1 49`, `0B 06 00 00 1F 1F C0 98`, `0C 06 00 00 1F 1F C1 2F`, `0D 06 00 00 1F 1F C0 FE` |
| `DOUT` bit 0 (OUT1) | `0B 06 00 08 00 01 C9 62` | — |
| Đọc toàn bộ DI 1–53 | `0B 03 00 01 00 35 D4 B7` | — |
| Đọc ADC0–4 và Ohm (DI 7–12) | `0B 03 00 07 00 06 74 A3` | — |

Lưu ý: CPU gửi khung tới bo con ở bus USART1, nên ID `0x0B` của RLMUX 2 trùng số với slave CPU trên bus PC mà không
xung đột (hai bus khác nhau).
