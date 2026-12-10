# Firmware CPU, bo con và phần cứng giá thử

Từ lệnh PC ghi vào thanh ghi CPU tới rơ-le, MUX, DAC, ADC: vòng lặp chính của CPU, bus nội bộ tới bo con và module đo, ngoại vi trên bo CPU, chế độ HMI, stack Modbus slave, cách điều khiển một đầu ra, hiện trạng/đề xuất sửa firmware, tóm tắt phân bổ A45 và firmware các bo con.

- Khung truyền và bản đồ thanh ghi PC ↔ CPU: [02 Giao thức](02_GIAO_THUC_MODBUS.md).
- Mã nguồn firmware (ngoài repo): `D:\01_Projects\2026_DT_Chinh\PM_STM32\` → **`CPUv1.1 For DK_QDT`** (CPU, bản đồ gom nhóm 2026-11-25, duy nhất được hỗ trợ), `RLMatrixv1.0`, `RLMUXv1.0`, `RLPWv1.0`. Firmware CPUv1.0 đã bỏ (2026-12-06). Bản cũ tham khảo: `D:\project\2026_DT_Chinh\ref\ref_AHung\A34_Phao37\Program\`.
- Tài liệu này dẫn chiếu theo **tên hàm/biến**, không theo số dòng (mã còn sửa). Chặng cuối "rơ-le nào nối tới chân giắc nào" nằm trên sơ đồ mạch, không suy ra được từ mã.
- Yêu cầu firmware và phân bổ tín hiệu A45 (quyết định người dùng): `Yeu cau gia thu.md` mục 9, 11.

## Mục lục

- [1. Bức tranh tổng thể](#1-bức-tranh-tổng-thể)
- [2. Vòng lặp chính và thời gian](#2-vòng-lặp-chính-và-thời-gian)
- [3. Bus nội bộ USART1: CPU làm Master tới các bo con](#3-bus-nội-bộ-usart1-cpu-làm-master-tới-các-bo-con)
- [4. Ngoại vi trực tiếp trên bo CPU](#4-ngoại-vi-trực-tiếp-trên-bo-cpu)
- [5. `Mode ≠ 1` (mặt máy HMI) và khi MCU khởi động lại: lưu ý an toàn](#5-mode--1-mặt-máy-hmi-và-khi-mcu-khởi-động-lại-lưu-ý-an-toàn)
- [6. Stack Modbus slave (`MIddleware/Modbus_slave`)](#6-stack-modbus-slave-middlewaremodbus_slave)
- [7. Hướng dẫn: điều khiển một đầu ra rơ-le (ví dụ một nguồn cấp)](#7-hướng-dẫn-điều-khiển-một-đầu-ra-rơ-le-ví-dụ-một-nguồn-cấp)
- [8. Hành vi khác cần lưu ý](#8-hành-vi-khác-cần-lưu-ý)
- [9. Hiện trạng firmware CPU và việc còn lại](#9-hiện-trạng-firmware-cpu-và-việc-còn-lại)
- [10. Phân bổ tín hiệu giá thử A45 (tóm tắt)](#10-phân-bổ-tín-hiệu-giá-thử-a45-tóm-tắt)
- [11. Firmware bo con](#11-firmware-bo-con)

## 1. Bức tranh tổng thể

```text
PC ──FC06/FC16 (USART2, slave 8 + công tắc; A45: 11)──► mod_buf_to_write[]  (eMBPoll trong SysTick 1 ms: ghi mảng, ACK ngay)
                                       │
                vòng lặp main(): nếu mod_buf_to_write[1] (Mode) == 1 → memcpy 40 word → Modbus_DO
                                       │
     ┌─ Matrix0…Matrix4_1 (21–28) ──FC16──► RLMatrix 1–4  ID 6–9,  reg 0–1 ─► 4 × 32 rơ-le tín hiệu (8 vào × 4 ra)
     ├─ MUX, MUX2 (11–12; MUX3/4 13–14 theo cờ) ──FC06──► RLMUX ID 10–11 (12–13), reg 0 ─► chọn điểm đo về ADC/module
     ├─ Power (15) ──FC06──► RLPW ID 3, reg 0 ─► rơ-le nguồn
     ├─ DAC_val (7) ─► DAC1 chân PA4 trên CPU (mức analog DUY NHẤT PC tạo ra)
     ├─ DOUT    (8) ─► 10 chân GPIO trên CPU
     └─ DataO1/2 (encoder), DataO3 (SSI), DataO4/5 (xung), CDT + DataT (UART) ─► ngoại vi trên CPU
Module_update() (3 module đo, hiện là giá trị gán sẵn) + ADC 5 kênh + điện trở + DIN + encoder
     + BoardErr/LoopCnt/ModeEcho ─► Modbus_DI ─memcpy cuối vòng─► mod_buf_to_read ─FC03─► PC
```

Hiểu đúng ba loại tín hiệu PC ghi xuống:
- **Cấp nguồn / cấp tín hiệu dạng bit** (`Power`, `Matrix…`, `MUX…`): CPU **không giải mã từng bit**. Nó chuyển **nguyên 16 bit** sang bo con ở **mọi vòng lặp**. Bit nào đóng rơ-le nào là do firmware và mạch của bo con.
- **Tín hiệu analog** (`DAC_val`): chỉ có **một** DAC trên chân `PA4` của CPU. Giá thử A45 đưa DAC vào một đầu vào của bo matrix rơ-le, rồi đóng điểm giao tới chân `XP1` cần (kiểu `pin` trong `stm32_io`). Các mức cố định (±3 V, 27 V, 5 V, đất, xung) lấy từ nguồn ngoài có sẵn qua rơ-le, không dùng DAC.
- **ADC là đầu vào đo, không phải đầu ra.** `ADC0…ADC4_val` là 5 kênh đo điện áp **của CPU**, mỗi kênh có dải cố định. Điểm nào trên khối được đưa vào ADC thì do giá trị `MUX` gửi xuống RLMUX quyết định. Dòng AC/DC và áp AC đo bằng **module ngoài** trên bus USART1, CPU đọc rồi đặt vào DI `I_AC`/`I_DC`/`U_AC`.

## 2. Vòng lặp chính và thời gian

`main()` → `while (1)`, `Mode = 1`:

| # | Việc | Hàm / biến | Thời gian (ước tính) |
|---|---|---|---|
| 1 | Đọc `Mode = mod_buf_to_write[1]`. Nếu `= 1`: `memcpy` **toàn bộ** struct 40 word sang `Modbus_DO`. Nếu `≠ 1`: `HMI_processing()` (mục 5) | | |
| 2 | FC16 → RLMatrix 1 (ID 6); với mỗi bo bật cờ `USE_MATRIX2..4`: `Delay(2)` rồi FC16 → ID 7, 8, 9; `Delay(10)` | `MBMasterWriteMultiRegister` | ~2,5 ms/bo + 2 ms/bo + 10 ms |
| 3 | FC06 → RLMUX 1 (ID 10) = `MUX`; theo cờ `USE_MUX2..4`: `Delay(2)` rồi FC06 → ID 11, 12, 13; `Delay(10)` | `MBMasterWriteRegister` | ~1,5 ms/bo + 2 ms/bo + 10 ms |
| 4 | FC06 → RLPW (ID 3) = `Power`; `Delay(10)` | | ~1,5 ms + 10 ms |
| 5 | `Plan == 0` → `GPIO_Configuration()` **mỗi vòng**; `Plan == 1` → `Encoder_GPIO_Config()` mỗi vòng | | |
| 6 | Xung `Pulse_out` từ `DataO4/5`; nạp encoder từ `DataO1/DataO2`, tự xóa hai ô này trong `mod_buf_to_write` | `DO_IDX(DataO1)` | |
| 7 | SSI: `En = DataO3 bit15`, byte = `bit0–7` | `SSI_Output` | |
| 8 | Quy đổi 5 kênh áp, đo điện trở tự chuyển thang | `ADC_process()` | 1–5 ms |
| 9 | `DAC_Out(1.62 − DAC_val/1000 × 1.55)` | | |
| 10 | Đọc 10 DIN, xuất 10 DOUT (trừ chân đang dùng cho encoder/SSI/xung) | `GPIO_Read_Channel`, `GPIO_Write_Channel` | |
| 11 | Số đo module → `I_AC`, `I_DC`, `U_AC`, `MeasValid`, `Cnt_*` | `Module_update()` (mục 9) | 0 (placeholder) |
| 12 | `BoardErr` từ `Error_M[ID]` của các bo vừa gửi + bit module; `LoopCnt++`; `ModeEcho = Modbus_DO.Mode` | | |
| 13 | Chép `Modbus_DI` → `mod_buf_to_read` (đây là lúc PC thấy số đo mới) | `memcpy` | |
| 14 | Nhận/phát UART ngoại vi | `rev_data_from_usart`, `send_data_to_usart` | |

- **Chu kỳ ước tính ≈ 60–70 ms** với 4 RLMatrix + 2 RLMUX + RLPW đều trả lời (3 × `Delay(10)` + 5 × `Delay(2)` + 7 giao dịch + ADC). **Chưa đo trên mạch**: đọc `LoopCnt` hai lần cách nhau vài giây trong hộp thoại Hai mảng STM32.
  - **Mỗi bo bật cờ `USE_*` mà không trả lời** (chưa lắp, sai ID, đứt dây A-B) làm vòng lặp dài thêm **100 ms** (`t_timeout`) và bật bit tương ứng của `BoardErr`. Không có retry.
  - Bo không lắp: tắt cờ `USE_*` trong `System_Register.h` rồi build lại (RLMatrix 1, RLMUX 1 và RLPW luôn gửi).
- **Yêu cầu từ PC được phục vụ trong ngắt**, độc lập với vòng lặp: `eMBPoll()` chạy trong `SysTick_Handler` mỗi 1 ms (`stm32f4xx_it.c`). ACK về gần như ngay, kể cả khi vòng lặp đang chờ bo con.
- **Hệ quả cho PC**:
  - Lệnh ghi được ACK có thể chờ tới gần một vòng lặp mới được chép; sau đó bo con mới nhận.
  - ADC đọc ở bước 8 và DI chép ở bước 13 của vòng lặp đó. Vì vậy số đo phản ánh lệnh mới sau **tối đa ~2 vòng**.
  - Bộ chạy bài chờ `di_update_ms + mux_settle_ms` (A45 hiện 1500 + 20 ms, đặt lớn vì mới chỉ cắm CPU, vòng lặp ~0,7 s) kể từ ACK ghi cuối, và `break_ms` (1500 ms) giữa phần nhả và phần đóng rơ-le ([03 Luồng Modbus](03_LUONG_MODBUS_TRONG_CODE.md) mục 4). Hai giá trị này đặt tay trong `benches/a45/hardware.py`: `di_update_ms` ≥ 2 chu kỳ, `break_ms` > 1 chu kỳ + thời gian nhả rơ-le. COM ảo giả định chu kỳ `mock.yaml` → `stm32_timing.loop_ms` = 50 ms.
- Rơ-le đóng ở bước 2–4, ADC đọc ở bước 8, cách khoảng 10–40 ms trong cùng vòng. Thời gian ổn định của khối sau khi cấp nguồn vẫn do `wait_ms` của từng bước bài đo; module đo có `settle_ms` riêng.

## 3. Bus nội bộ USART1: CPU làm Master tới các bo con

| Thiết bị | ID | Khung CPU gửi **mỗi vòng** | Lấy từ | Ví dụ (CRC đúng) |
|---|---|---|---|---|
| RLMatrix 1–4 | `0x06`–`0x09` | FC16 reg `0x0000`, 2 word | `Matrix0/1`, `Matrix2_0/1`… | RLMatrix 1, RL1: `06 10 00 00 00 02 04 00 01 00 00 B8 1B` |
| RLMUX 1–4 | `0x0A`–`0x0D` | FC06 reg `0x0000` | `MUX`, `MUX2`… | `MUX = 0x1F03` → `0A 06 00 00 1F 03 C0 80` |
| RLPW | `0x03` | FC06 reg `0x0000` | `Power` | `Power = 0x0002` → `03 06 00 00 00 02 09 E9` |
| Module đo dòng AC / dòng DC / áp AC | đề xuất `0x05`, `0x0E`, `0x0F` | chưa gửi (`MODULE_PLACEHOLDER = 1`) | → DI 13–19 | — |
| HMI | `0x04` | chỉ khi `Mode ≠ 1`: FC03 đọc 5 thanh ghi, rồi ghi LED | — | `04 03 00 00 00 05 85 9C` |
| Bo switch | `0x01` | **không gửi** (`SW01`/`SW02` để dạng chú thích) | — | — |

- Phần cứng: `USART1` `PA9` TX / `PA10` RX, chân hướng RS485 `PA8`, 115200 8N1. Hàm tự viết `MBMasterWriteRegister` / `…MultiRegister` / `…ReadHoldingRegister` (`main.c`) chạy kiểu **chặn**: gửi khung rồi chờ đủ 8 byte hoặc hết `t_timeout` = 100 ms.
- **Slave ID trên USART1 phải < 16** (`MB_MASTER_TOTAL_SLAVE_NUM`): `Error_M`, `ReceivedFrame`, `ReceivedData` đánh chỉ số theo ID.
- **Giá trị 16 bit được chuyển nguyên vẹn**, không đảo, không che bit. Khung được **gửi lại ở mọi vòng** dù giá trị không đổi, nên bo con khởi động lại cũng nhận lại trạng thái sau ≤ 1 vòng.
- `Delay(2)` trước mỗi khung tới RLMatrix 2–4 và RLMUX 2–4 tạo khoảng lặng RTU giữa các khung liên tiếp, tránh bo khác ghép nhầm khung.
- Kiểm tra phản hồi: chỉ so ID, FC và CRC; **không so địa chỉ/giá trị echo**. Bo con trả exception (5 byte) thì CPU chờ tới hết 100 ms.
- **Lỗi bo con báo lên PC qua `BoardErr`** (DI 50): `Error_M[ID] ≠ MB_ENOERR` của vòng gần nhất. Bit chỉ nói bo không trả lời; ACK của CPU và `BoardErr = 0` **vẫn không chứng minh rơ-le đã đóng**, PASS/FAIL phải dựa vào số đo. PC không xét `BoardErr` (bo con do CPU quản lý, quyết định người dùng 2026-12-06): bài vẫn chạy khi chưa cắm bo con; xem `BoardErr` trong hộp thoại Hai mảng STM32 khi kiểm bo con.

## 4. Ngoại vi trực tiếp trên bo CPU

| Nhóm | Chi tiết (mã nguồn) |
|---|---|
| `DOUT` bit 0–9 | `PE5, PE6, PC13, PC14, PC3, PA0, PA1, PA2, PA3, PA5` (`gpio_all.h`). Bit 5–7 bị encoder chiếm khi đang phát xung; bit 1–3 bị SSI chiếm khi `SSI.En = 1`; bit 0 bị `Pulse_out` chiếm khi bật |
| `DIN` bit 0–9 | `PE7, PE8, PE9, PE10, PE11, PE12, PE13, PE14, PE15, PB10` (`gpio_all.h`), pull-up, kích mức thấp |
| `DAC_val` | DAC1 `PA4`: `V = 1,62 − DAC_val/1000 × 1,55`, cập nhật mỗi vòng. Firmware **tự kẹp** mã DAC trong `0–4095` (`adc.c`), nên mã ngoài khoảng ≈ `−1083…+1045` bị bão hòa mà không báo lỗi. **`DAC_val = 0` cho 1,62 V tại PA4, không phải 0 V**; điện áp thật tại `XP1` phụ thuộc tầng khuếch đại sau PA4 (cần đo hiệu chuẩn) |
| ADC 5 kênh | ADC1 + DMA quét liên tục (`adc.c`). `ADC0` ch9 `PB1` ×62,5 (±100 V); `ADC1` ch8 `PB0` ×30,3 (±50 V); `ADC2` ch14 `PC4` ×14,5 (±24 V); `ADC3` ch15 `PC5` ×8,33 (±12 V); `ADC4` ch7 `PA7` ×4,55 (±7,5 V). `V = (offset − raw × gain) × hệ số`, gửi `int16 = V × 100`. Offset hiệu chỉnh cứng trong `ADC_process()`. Mỗi vòng lấy 1 giá trị DMA mới nhất, **không lấy trung bình** |
| Điện trở | ch6 `PA6`, chuyển thang bằng `PE0–PE4`, mỗi bước `Delay(1)` |

## 5. `Mode ≠ 1` (mặt máy HMI) và khi MCU khởi động lại: lưu ý an toàn

- Khi khởi động, các mảng toàn cục bằng 0, tức `Mode = 0`. Lúc đó **`HMI_processing()` điều khiển** và vẫn gửi xuống bo con ở mọi vòng (chỉ `memcpy` khi `Mode = 1`, nên các word không bị HMI sửa giữ giá trị `Modbus_DO` cũ: sau reset là 0, nếu PC tự ghi `Mode = 0` thì là giá trị lần chép cuối):
  - `Power` bit 7–9 **luôn bật**; bit 1/2/4/6 theo nút mặt máy (24/12/5/3,3 V trên giá thử cũ). **Trên A45 các bit này là rơ-le AC 36 V pha B/C, AC 22 V pha B và +27 V** (`Yeu cau gia thu.md` mục 9.3): chỉ an toàn khi không có bo HMI hoặc không ai bấm nút;
  - `MUX` bit 1 và bit 8 bật (RLMUX 1: MUX1 kênh 2, MUX2 kênh 1 nếu các bit khác bằng 0);
  - `SW01`/`SW02`, `DOUT` bit 5–7, `CDT`, encoder theo nút; bo switch không lắp nên `SW01`/`SW02` không có tác dụng.
  - Không có bo HMI: mỗi vòng mất thêm thời gian chờ `t_timeout` cho các khung tới ID 4.
- Do đó **`safe_state` của PC chỉ giữ được khi `Mode = 1`**. Nếu PC ghi `Mode = 0`, hoặc MCU bị reset (sụt nguồn, nạp lại), giá thử chuyển sang trạng thái mặc định của HMI, **không phải tắt hết**. Profile khai báo `hmi_forced_bits` (A45: `Power` bit 7–9) để không output nào dùng các bit này.
- **PC phát hiện được MCU reset**: `BootId` (DI 53) đổi hoặc `ModeEcho` (DI 52) ≠ 1 → bài ERROR, đầu ra "chưa biết", không tự ghi lại. Người vận hành bấm **Ngắt nguồn** hoặc kết nối lại.

## 6. Stack Modbus slave (`MIddleware/Modbus_slave`)

- Khởi tạo `eMBInit(MB_RTU, SLAVE_ADDRESS + Slave_ID, …, 115200, MB_PAR_NONE)` với `SLAVE_ADDRESS = 0x08` (`main.h`) và `Slave_ID = Read_board_ID()` (công tắc trên bo); `USART2`, chân hướng `PD7`. T3.5 cố định 1,75 ms vì baud > 19200.
- Địa chỉ trên khung = chỉ số mảng: `usRegAddress++` (`mbfuncholding.c`) rồi trừ `usRegHoldingStart = 1` (`port.c`).
- FC03 đọc `mod_buf_to_read`, FC06/FC16 ghi `mod_buf_to_write`. Firmware cũng bật FC17 (đọc DI + ghi DO trong một lần), FC01/05/15 (coil) và FC04. FC04 chỉ trả hằng `0x0304`, không có dữ liệu.
- **Giới hạn địa chỉ**: `DREG_HOLDING_NREGS = 64` = kích thước mảng (`NUM_HAFTWORD_TO_WRITE/READ = 64`, `main.h`). Vượt index 63 → exception 02, không đè RAM. Exception 03 khi số lượng ngoài `1–125` (FC03) hoặc `1–120` (FC16). Index 40–63 (DO) và 54–63 (DI) nhận được nhưng không dùng; index 0 ghi được ở mức firmware.
- **Phần mềm PC tự chặn** chặt hơn: chỉ ghi 1–39, đọc 1–53 (`stm32_write_words`, `make_read_unit`); bộ chạy bài chỉ ghi `bench_writable`. Slave trong COM ảo ([03 Luồng Modbus](03_LUONG_MODBUS_TRONG_CODE.md) mục 7) trả exception 02 ngoài bản đồ để bắt lỗi phía PC.
- ACK được tạo ngay trong ngắt, nghĩa là mảng đã được ghi. Lệnh chỉ được thực thi ở vòng lặp kế tiếp (mục 2).

## 7. Hướng dẫn: điều khiển một đầu ra rơ-le (ví dụ một nguồn cấp)

1. **Xác định phần cứng** (không có trong mã CPU). Lập bảng: đầu ra nằm trên bo nào (RLPW / RLMatrix / chân `DOUT` của CPU), **bit nào** của thanh ghi bo đó, mức `1` là đóng hay nhả, và tiếp điểm nối tới **chân giắc nào** (`XP1-…`). Nguồn: sơ đồ nguyên lý và firmware bo con.
2. **Tra chặng CPU** (cố định trong firmware, [02 Giao thức](02_GIAO_THUC_MODBUS.md) mục 3.1):

   | Bo | Thanh ghi bo con | Index DO PC ghi | Tên |
   |---|---|---|---|
   | RLPW (ID 3) | reg 0 | 15 | `Power` |
   | RLMatrix 1–4 (ID 6–9) | reg 0 / reg 1 | 21–22, 23–24, 25–26, 27–28 | `Matrix0/1`, `Matrix2_0/1`, `Matrix3_0/1`, `Matrix4_0/1` |
   | RLMUX 1–4 (ID 10–13) | reg 0 | 11, 12, 13, 14 | `MUX`, `MUX2`, `MUX3`, `MUX4` |
   | Chân CPU | — | 8 | `DOUT` bit 0–9 |

3. **Khai báo phía PC** (không sửa code):
   - `hardware.py` → `relays`: `Relay('<id>', '<nhãn>', bits=n, status=ASSUMED)` (comment ghi rơ-le K?, chân XP?; `bits=(a, b, c)` cho nhiều rơ-le cùng lúc; chân qua bo matrix khai báo trong `matrix_boards`). Tín hiệu lệnh và `safe_state` (`Power = 0`) tự sinh. Validator chặn bit trùng, bit trong `hmi_forced_bits` và thanh ghi bị cấm.
   - Bài đo dùng `set: {<id>: 1}` trong `tests.yaml`, hoặc trong `sequences` nếu là nguồn chung.
4. **Thử trên COM ảo**: chạy bài; trong **Hai mảng STM32**, dòng "Khung RTU gần nhất" phải thấy, ví dụ bật `Power` bit 1: `0B 06 00 0F 00 02 38 A2` (slave 11). Khi đó CPU thật sẽ gửi tiếp `03 06 00 00 00 02 09 E9` tới RLPW.
5. **Thử trên mạch thật** bằng hộp thoại **Hai mảng STM32** (Chi tiết kết nối, [05 Vận hành](05_VAN_HANH_GIAO_DIEN.md) mục 2), không tải, từng bước:
   - mở COM, đọc FC03, kiểm `BoardErr = 0` (bằng mắt, phần mềm không xét), `LoopCnt` tăng;
   - ghi `Mode = 1, Plan = 2` (FC16: `0B 10 00 01 00 02 04 00 01 00 02 C3 BA`), đọc lại thấy `ModeEcho = 1`;
   - ghi `Power = 1 << n`, đo bằng đồng hồ tại tiếp điểm hoặc chân giắc;
   - có thể gắn máy dò Modbus vào bus USART1 để thấy khung `03 06 00 00 …` lặp lại mỗi vòng;
   - ghi `Power = 0` để kiểm tra rơ-le nhả.

   ACK và `BoardErr = 0` không đủ làm bằng chứng đầu ra đã đổi (mục 3).
6. Đạt thì đổi `status` thành `"verified"` và ghi kết quả đo vào `note`/PROGRESS.
7. **Khi cần đầu ra/thiết bị mới ngoài bản đồ** (bo thứ năm, module mới): **phải sửa firmware CPU và bản đồ PC cùng lúc**.
   - Firmware: thêm trường vào **cuối** `DataOutTypeDef` (index 40 trở đi, còn chỗ tới 63; không chèn giữa để khỏi dời index), gửi nó trong vòng lặp bằng `MBMasterWriteRegister(<ID < 16>, <reg>, Modbus_DO.<word>, t_timeout)` (bọc cờ `USE_*` nếu có thể vắng), thêm bit `BERR_*` nếu cần.
   - PC: thêm tên vào `CpuMap` (`src/common/stm32.py`: `write_names`, `bench_writable`, `forwards`) kèm test bản đồ (`tests/test_stm32_modbus.py`), cập nhật [02 Giao thức](02_GIAO_THUC_MODBUS.md) mục 3. Đổi bố cục không tương thích thì thêm bản đồ mới vào `CPU_MAPS` với tên mới.
   - Mỗi khung thêm khoảng 2 ms (cộng `Delay` nếu có) vào chu kỳ; đo lại bằng `LoopCnt` và chỉnh `di_update_ms`/`break_ms`.
8. **Bo matrix 8×4**: mỗi đầu vào mang một nguồn, mỗi đầu ra là một chân. Khai báo bo trong `matrix_boards` thay vì từng bit; khi biết bảng bit thật của bo, chỉ cần sửa `registers`/`layout` hoặc số đầu vào/ra trong JSON.

## 8. Hành vi khác cần lưu ý

- `Plan = 0` **không gọi hàm SelfTest** nào: nó gọi `GPIO_Configuration()` ở **mọi vòng** (cấu hình lại GPIO liên tục). `Plan = 1` gọi `Encoder_GPIO_Config()` mỗi vòng. Bộ chạy bài dùng `Plan = 2`.
- `CDT` `bit8 = 1` làm MCU phát chuỗi RS232/RS422 **lặp lại ở mỗi vòng**; phải xóa `bit8` về 0 để dừng. Payload tối đa 20 byte. `bit9` đổi baud 4 cổng UART ngoài (`bit3–7` chọn 9600…115200). SSI/encoder/xung và DOUT/UART dùng chung một số chân.
- `DataO1`/`DataO2` (encoder) là lệnh tự xóa: không gửi lặp định kỳ, không retry. Chu kỳ tối thiểu 4 ms (≤ 250 Hz).
- `memcpy` ở đầu vòng lặp có thể chạy xen với một lệnh FC16 đang được ghi trong ngắt. Khi đó một lệnh ghi nhiều thanh ghi có thể có hiệu lực chia ra hai vòng (hiếm, vòng sau sẽ đúng).
- `DOsize`/`DIsize` trong `System_Register.h` vẫn là 29/30 của bản đồ cũ; chỉ dùng cho vòng xóa `mod_buf_to_write` lúc khởi động (mảng toàn cục vốn đã bằng 0) và mảng HMI, không ảnh hưởng giao tiếp với PC.

## 9. Hiện trạng firmware CPU và việc còn lại

Đã sửa trong `CPUv1.1 For DK_QDT` (2026-11-25, khôi phục từ sao lưu và làm lại phần module ngày 2026-12-06; người dùng đã nạp thử và giao tiếp được):

| Mã (`Yeu cau gia thu.md` 11.4) | Nội dung | Trạng thái |
|---|---|---|
| Bản đồ gom nhóm | struct DO 40 / DI 54 word, mảng 64, `DO_IDX(tên)` thay index viết cứng, `DREG_HOLDING_NREGS = 64` | Xong |
| Bo con | gửi RLMatrix 1–4 (ID 6–9), RLMUX 1–4 (ID 10–13; `USE_MUX3/4 = 1` từ 2026-12-08), bỏ gửi bo switch và lệnh LED HMI khi `Mode = 1`; cờ `USE_*`; `Delay(2)` giữa các khung liên tiếp | Xong |
| Trạng thái | `BoardErr`, `LoopCnt`, `ModeEcho`, `BootId` (RNG phần cứng) | Xong |
| FW-13 module đo | `Module_update()` cập nhật `I_AC`/`I_DC`/`U_AC`, `MeasValid`, `Cnt_*`, `BoardErr` bit 9–11. **`MODULE_PLACEHOLDER = 1`: giá trị chuẩn theo `Power`** (bit 0–2 AC 36 V → 3000 mA, U_AC 36,00 V; bit 3–5 AC 22 V → 1700 mA, 22,00 V; bit 6 +27 V → I_DC 1370 mA), **không phải số đo**: P01/P02 PASS trên mạch thật chưa có ý nghĩa. Việc còn lại: viết đọc module trong nhánh `#else` (đã có gợi ý), đặt `MODULE_PLACEHOLDER 0`, chỉnh `settle_ms` của input `module` | **Chờ giao thức module** |
| FW-15 | Watchdog: mất lệnh PC quá N giây → về an toàn; khởi động không tự bật `Power` bit 7–9 | Chưa làm |
| FW-16 | ADC3, ADC4 gửi mV thay cho 0,01 V | Chưa làm (chờ quyết định) |
| RLMUX | Bo RLMUX không kiểm `MUX1_val < 32`, `MUX2_val < 32` trước khi tra `Mux_Decoder` (phần mềm PC đã chặn kênh ≥ 32) | Nên sửa ở firmware bo con |
| Khác | Version/map ID, timestamp mẫu, độ dài chuỗi UART nhận; dọn `DOsize`/`DIsize` cũ | Đề xuất |

Sao lưu firmware: `.backup/PM_STM32_CPUv1.1_*.zip` (mới nhất: `…2026-12-06_08-55-20…restored-module-placeholder.zip`). Thư mục `PM_STM32` chưa có quản lý phiên bản.

## 10. Phân bổ tín hiệu giá thử A45 (tóm tắt)

Nguồn chính: `benches/a45/hardware.py` (máy đọc) và `Yeu cau gia thu.md` mục 9 (quyết định, bảng đi dây). Toàn bộ ánh xạ đánh `verified` theo quyết định người dùng 2026-11-25. Tóm tắt:

- **RLPW** (ID 3, `Power`, bit `k` → RL`k+1`): bit 0–2 AC 36 V pha A/B/C, bit 3–5 AC 22 V pha A/B/C (output `bits`, liên động 36 V ↔ 22 V, ngắt trước đóng sau), bit 6 +27 V, bit 10 +15 V, bit 11 −15 V; bit 7–9 để trống (HMI tự bật). ±12 V, ±5 V luôn cấp, không qua phần mềm. `Power` là thanh ghi giữ qua các bài (`hold_registers`).
- **RLMatrix 1–4** (ID 6–9): 13 chân XP1, mỗi chân nối tối đa một nguồn (±3 V, DAC, đất, xung 10 kHz, 27 V, 5 V). Phần mềm **giả định** bit `k = (đầu ra − 1) × 8 + (đầu vào − 1)` (`matrix_boards`); firmware RLMatrix: bit `k` của 32 bit (`reg0` bit 0–15, `reg1` bit 0–15) → RL`k+1`.
- **RLMUX 1** (ID 10): MUX1 → `ADC3` (9 chân ±9 V), MUX2 → `ADC4` (4 chân mức nhỏ). **RLMUX 2** (ID 11): chọn pha A/B/C đưa vào module đo áp AC. Kênh 31 = hở hết (`safe_state` = `0x1F1F`); kênh ≥ 32 bị phần mềm chặn.
- **Module đo**: dòng AC, dòng DC (+27 V), áp AC là input `module` (chờ bộ đếm tăng ≥ 2, kiểm bit `MeasValid`). Tần số 3 pha nhập tay.
- **DAC**: `V_XP1 = −DAC_val × 1,55 mV` (giả định, dải phần mềm ±1,5 V); phải đo hiệu chuẩn rồi sửa `stm32_io.dac.scale/offset`.

## 11. Firmware bo con

| Bo | Thư mục (`PM_STM32\`) | `SLAVE_ADDRESS` trong mã hiện tại | Cần đặt cho A45 | Nhận | Hành vi |
|---|---|---|---|---|---|
| RLMatrix v1.0 | `RLMatrixv1.0/User` (`Include/main.h`) | `0x06` | **6, 7, 8, 9** (build 4 bản) | `mod_buf_to_write[0..1]` (FC06/FC16 reg 0–1) | Mỗi 1 ms tách 32 bit → 32 chân GPIO RL1–RL32 (`gpio.h`: RL1 = PA3 …); không đọc lại, không báo lỗi |
| RLMUX v1.0 | `RLMUXv1.0/User` (`Include/main.h`) | `0x02` | **10, 11, 12, 13** (build 4 bản) | reg 0 | `MUX1_val = reg0 & 0xFF`, `MUX2_val = reg0 >> 8`, tra `Mux_Decoder[32][2]` → 16 rơ-le mỗi kênh; **không kiểm < 32**. Lúc cấp điện reg 0 = 0 → **kênh 0 đóng** cho tới khi CPU gửi (vì vậy CPU phải gửi cả RLMUX 3–4: kênh 31 = hở hết) |
| RLPW v1.0 | `RLPWv1.0/USER` (`Include/main.h`) | `0x03` | 3 (giữ nguyên) | reg 0 | Bit 0–11 → RL1–RL12 (`gpio.h`); bit 12–15 nối chân khác (không dùng) |

Bo con không đọc công tắc ID: mỗi bo phải build một bản với `SLAVE_ADDRESS` riêng (cùng ID thì nhiều bo cùng trả lời một khung → xung đột bus). Cả ba dùng FreeModbus slave 115200 8N1, `REG_HOLDING_NREGS = 128`, không có watchdog hay trạng thái an toàn riêng: rơ-le giữ giá trị ghi cuối cùng (CPU gửi lại mỗi vòng). Chúng không đo gì nên PC chỉ kiểm được đầu ra bằng đo ngược (MUX/ADC, module hoặc đồng hồ).
