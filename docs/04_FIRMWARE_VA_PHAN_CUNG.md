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
     ├─ MUX, MUX2 (11–12; MUX3/4 13–14 theo cờ) ──FC06──► RLMUX ID 10–11 (12–13), reg 0 ─► chọn điểm đo về ADC
     ├─ Power (15) ──FC06──► RLPW ID 3, reg 0 ─► rơ-le nguồn
     ├─ DAC_val (7) ─► DAC1 chân PA4 trên CPU (mức analog DUY NHẤT PC tạo ra)
     ├─ DOUT    (8) ─► 10 chân GPIO trên CPU
     └─ DataO1/2 (encoder), DataO3 (SSI), DataO4/5 (xung), CDT + DataT (UART) ─► ngoại vi trên CPU
ADC 5 kênh + điện trở + DIN + encoder
     + BoardErr/LoopCnt/ModeEcho ─► Modbus_DI ─memcpy cuối vòng─► mod_buf_to_read ─FC03─► PC
```

Hiểu đúng ba loại tín hiệu PC ghi xuống:
- **Cấp nguồn / cấp tín hiệu dạng bit** (`Power`, `Matrix…`, `MUX…`): CPU **không giải mã từng bit**. Nó chuyển **nguyên 16 bit** sang bo con ở **mọi vòng lặp**. Bit nào đóng rơ-le nào là do firmware và mạch của bo con.
- **Tín hiệu analog** (`DAC_val`): chỉ có **một** DAC trên chân `PA4` của CPU. Giá thử A45 đưa DAC vào một đầu vào của bo matrix rơ-le, rồi đóng điểm giao tới chân `XP1` cần (kiểu `pin` trong `stm32_io`). Các mức cố định (±3 V, 27 V, 5 V, đất, xung) lấy từ nguồn ngoài có sẵn qua rơ-le, không dùng DAC.
- **ADC là đầu vào đo, không phải đầu ra.** `ADC0…ADC4_val` là 5 kênh đo điện áp **của CPU**, mỗi kênh có dải cố định. Điểm nào trên khối được đưa vào ADC thì do giá trị `MUX` gửi xuống RLMUX quyết định. Dòng/áp nguồn đo bằng mô-đun RS485 do **PC** đọc trên bus riêng (CPU không đọc mô-đun; khối DI 13–19 đã bỏ 2026-12-14).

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
| 9 | `DAC_Out(1.65 − DAC_val/100/3)` (DAC_val = 0,01 V tại DAC_OUT, 2026-12-16) | | |
| 10 | Đọc 10 DIN, xuất 10 DOUT (trừ chân đang dùng cho encoder/SSI/xung) | `GPIO_Read_Channel`, `GPIO_Write_Channel` | |
| 11 | `BoardErr` từ `Error_M[ID]` của các bo vừa gửi; `LoopCnt++`; `ModeEcho = Modbus_DO.Mode` | | |
| 12 | Chép `Modbus_DI` → `mod_buf_to_read` (đây là lúc PC thấy số đo mới) | `memcpy` | |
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
| `DAC_val` | DAC1 `PA4`: `V = 1,65 − DAC_val/100/3`, cập nhật mỗi vòng; tầng U10B (G = 3) cho `DAC_OUT = 0,01 V × DAC_val`. Firmware **tự kẹp** mã DAC trong `0–4095` (`adc.c`); bộ đệm DAC chỉ ra 0,2…3,1 V nên dùng được `−435…+435` (±4,35 V). Chi tiết, hiệu chuẩn: [08](08_DIEU_KHIEN_BO_CON.md) mục 7.5 |
| ADC 5 kênh | ADC1 + DMA quét liên tục (`adc.c`). `ADC0` ch9 `PB1` ×7,692 (±12,7 V); `ADC1` ch8 `PB0` ×2,128 (±3,5 V) (H = R54/R56 theo linh kiện hàn lại 2026-12-16); `ADC2` ch14 `PC4` ×14,5 (±24 V); `ADC3` ch15 `PC5` ×8,33 (±13,7 V); `ADC4` ch7 `PA7` ×4,55 (±7,5 V). `V = (1,65 − raw × 0,00080566) × H`, gửi `int16 = V × 100`. Chi tiết: [08](08_DIEU_KHIEN_BO_CON.md) mục 7.4. ADCCLK 21 MHz, lấy mẫu 480 chu kỳ; **lọc thông thấp bậc 1** trong vòng lặp chính (10 mẫu/vòng, `ADC_FILTER_ALPHA` = 0,1, nhớ qua vòng, khởi động lại khi lệnh PC đổi; 2026-12-16), làm tròn 0,01 V |
| Điện trở | ch6 `PA6`, chuyển thang bằng `PE0–PE4`, mỗi bước `Delay(1)` |

## 5. `Mode ≠ 1` (mặt máy HMI) và khi MCU khởi động lại: lưu ý an toàn

- Khi khởi động, các mảng toàn cục bằng 0, tức `Mode = 0`. Lúc đó **`HMI_processing()` điều khiển** và vẫn gửi xuống bo con ở mọi vòng (chỉ `memcpy` khi `Mode = 1`, nên các word không bị HMI sửa giữ giá trị `Modbus_DO` cũ: sau reset là 0, nếu PC tự ghi `Mode = 0` thì là giá trị lần chép cuối):
  - `Power` bit 7–9 **luôn bật**; bit 1/2/4/6 theo nút mặt máy (24/12/5/3,3 V trên giá thử cũ). **Trên A45 (đấu dây 2026-12-13) bit 7–9 là RL8 chọn 36 V pha C, RL9 đóng/cắt pha C, RL10 chọn 36 V pha A**: RL8 + RL9 đưa 36 V vào XP1-21. Vì vậy người dùng **bỏ phần HMI** trong firmware CPU trước khi đấu nguồn AC (mục 9);
  - `MUX` bit 1 và bit 8 bật (RLMUX 1: MUX1 kênh 2, MUX2 kênh 1 nếu các bit khác bằng 0);
  - `SW01`/`SW02`, `DOUT` bit 5–7, `CDT`, encoder theo nút; bo switch không lắp nên `SW01`/`SW02` không có tác dụng.
  - Không có bo HMI: mỗi vòng mất thêm thời gian chờ `t_timeout` cho các khung tới ID 4.
- Do đó **`safe_state` của PC chỉ giữ được khi `Mode = 1`**. Nếu PC ghi `Mode = 0`, hoặc MCU bị reset (sụt nguồn, nạp lại), giá thử chuyển sang trạng thái mặc định của HMI, **không phải tắt hết**. Giá thử còn HMI thì khai báo `hmi_forced_bits` để không output nào dùng các bit bị ép; A45 không dùng HMI nên không khai báo (firmware phải về an toàn khi `Mode ≠ 1`, mục 9).
- **PC phát hiện được MCU reset**: `BootId` (DI 53) đổi hoặc `ModeEcho` (DI 52) ≠ 1 → bài ERROR, đầu ra "chưa biết", không tự ghi lại. Người vận hành bấm **Ngắt nguồn** hoặc kết nối lại.

## 6. Stack Modbus slave (`MIddleware/Modbus_slave`)

- Khởi tạo `eMBInit(MB_RTU, SLAVE_ADDRESS + Slave_ID, …, 115200, MB_PAR_NONE)` với `SLAVE_ADDRESS = 0x08` (`main.h`) và `Slave_ID` gán cứng bằng 3 (dòng `Read_board_ID()` đọc công tắc đang bị chú thích) → slave luôn 11; `USART2`, chân hướng `PD7`. T3.5 cố định 1,75 ms vì baud > 19200.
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
8. **Bo matrix**: mỗi đầu vào (hàng) mang một nguồn, mỗi đầu ra (cột) là một chân. Khai báo bo trong `matrix_boards` thay vì từng bit; bố cục bit chọn bằng `layout` (`out*8+in` hoặc `in*8+out`, [06](06_CAU_HINH_PROFILE.md)). Nguồn cần bật trước (xung, 5 V logic) khai `Source(enable=…)`.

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
| FW-13 module đo | **Đã bỏ 2026-12-14**: xóa `Module_update()`, `MODULE_PLACEHOLDER`, `MOD_*_add`, `Meas_*`, bit `BERR_I_AC/I_DC/U_AC` (9–11); DI 13–19 thành `Reserved13…19` (luôn 0, giữ địa chỉ). Mô-đun đo do PC đọc trên bus RS485 riêng | Bỏ (cần nạp lại CPU) |
| Bỏ HMI (A45) | Khi `Mode ≠ 1` không gọi `HMI_processing()`; đề xuất về an toàn: `Power = 0`, `DOUT = 0`, `DataO4 = 0`, `DAC_val = 0`, `MUX…MUX4 = 0x1F1F`, `Matrix* = 0` (vẫn gửi xuống bo con). Bắt buộc trước khi đấu AC | Người dùng làm |
| `USE_*` (A45) | Tắt RLMatrix 3, 4 (ID 8, 9) và RLMUX 3, 4 (ID 12, 13) vì không lắp (bớt thời gian chờ mỗi vòng) | Người dùng làm |
| DAC/ADC (A45) | Phương án 2026-12-16: hàn lại bo CPU (V_ref = 3,3/2; DAC G = 3 → ±4,35 V; VOL1 100k/13k, VOL2 100k/47k), firmware đổi hằng số `1.65`, `/100.0f/3.0f`, H = 7.692 / 2.128, giữ đơn vị 0,01 V ([08](08_DIEU_KHIEN_BO_CON.md) mục 7.4–7.5) | Firmware đã sửa (chưa nạp); người dùng hàn linh kiện |
| Xung OUT1 | `DataO4` bit 15 = bật, bit 0–14 = tần số; ngắt timer phát xung trên OUT1, vòng ghi `DOUT` bỏ qua bit 0 khi đang phát → không xung đột với `DOUT` bit 5. Rà lại 2026-12-15: TIM2 ngắt 20 kHz (84 MHz / 42 / 100), `Pulse_genneration` đảo chân mỗi `10000/Fre` ngắt → `0xA710` (Fre 10000) cho 10 kHz, 50 %; chỉ ra được 10000/n Hz; cần `DataO5 = 0` (PC không ghi). OUT6 = `DOUT` bit 5 (PA0), ghi mỗi vòng lặp khi encoder tắt (PC không ghi `DataO1/2`). Cả hai cần `Mode = 1` và mức `CD40109_VDD1/VDD2` trên giắc a2/b2 | Firmware đáp ứng; cần cấp VDD (phần cứng) |
| FW-15 | Watchdog: mất lệnh PC quá N giây → về an toàn; khởi động không tự bật rơ-le | Chưa làm |
| FW-16 | ADC3, ADC4 gửi mV thay cho 0,01 V | Chưa làm (chờ quyết định) |
| RLMUX | Bo RLMUX không kiểm `MUX1_val < 32`, `MUX2_val < 32` trước khi tra `Mux_Decoder` (phần mềm PC đã chặn kênh ≥ 32) | Nên sửa ở firmware bo con |
| Khác | Version/map ID, timestamp mẫu, độ dài chuỗi UART nhận; dọn `DOsize`/`DIsize` cũ | Đề xuất |

Sao lưu firmware: `.backup/PM_STM32_CPUv1.1_*.zip` (mới nhất: `…2026-12-14_10-26-46…before-remove-module-regs.zip`, trước khi bỏ khối module DI 13–19). Thư mục `PM_STM32` chưa có quản lý phiên bản.

## 10. Phân bổ tín hiệu giá thử A45 (tóm tắt)

Nguồn chính: `benches/a45/hardware.py` (máy đọc) và [09 Phân bổ đấu dây A45](09_PHAN_BO_DAU_DAY_A45.md) cùng file Excel
`09_DAU_DAY_A45_v2.xlsx` (chốt 2026-12-13, tới chân giắc). Toàn bộ ánh xạ đánh `verified` theo quyết định người dùng. Tóm tắt:

- **RLPW** (ID 3, `Power`, bit `k` → RL`k+1`): bit 0–4 nguồn DC +15, +27, −15, −10,24, +5 V; AC mỗi pha một rơ-le chọn
  (bit 5, 7, 9: 1 = 36 V, 0 = 22 V) và một rơ-le đóng/cắt (bit 6, 8, 10 → XP1-20, 21, 33); bit 11 trống. `Power` giữ qua
  các bài (`hold_registers`); 22 V + 5 nguồn DC = `0x055F`.
- **RLMatrix 1** (ID 6): hàng = nguồn (đất, xung 10 kHz từ OUT1, 5 V từ OUT6), cột = chân XP1 12, 13, 15, 23, 43, 44
  (`layout='in*8+out'`). **RLMatrix 2** (ID 7): đất cho XP1-40/41/42 ở phần V.
- **RLMUX 1** (ID 10): phân phối DAC tới 7 chân (`dac_mux`). **RLMUX 2** (ID 11): MUX1 → `ADC0_val` (dải lớn, 10 điểm),
  MUX2 → `ADC1_val` (dải nhỏ, 3 điểm). Kênh 31 = kênh nghỉ (`0x1F1F`); IN x.32 để trống ([08](08_DIEU_KHIEN_BO_CON.md)
  mục 6.3); kênh ≥ 32 bị phần mềm chặn.
- **Đo áp/dòng nguồn**: 16 mô-đun RS485 do PC đọc trên cổng COM thứ hai, không qua CPU. Tần số 3 pha nhập tay.
- **DAC**: `scale = 0,01`, `offset = 0` danh định (0,01 V/đơn vị), dải ±3 V, `count_min/max = ±435`; hiệu chuẩn sau khi hàn lại bo CPU (mục 9).
- Không lắp: RLMatrix 3, 4; RLMUX 3, 4 (tắt `USE_*`).

## 11. Firmware bo con

| Bo | Thư mục (`PM_STM32\`) | `SLAVE_ADDRESS` trong mã hiện tại | Cần đặt cho A45 | Nhận | Hành vi |
|---|---|---|---|---|---|
| RLMatrix v1.0 | `RLMatrixv1.0/User` (`Include/main.h`) | `0x07` | **6, 7** (A45 chỉ lắp 2 bo; bản đồ hỗ trợ 6–9) | `mod_buf_to_write[0..1]` (FC06/FC16 reg 0–1) | Mỗi 1 ms tách 32 bit → 32 chân GPIO RL1–RL32 (`gpio.h`: RL1 = PA3 …); không đọc lại, không báo lỗi |
| RLMUX v1.0 | `RLMUXv1.0/User` (`Include/main.h`) | `0x0B` | **10, 11** (A45 chỉ lắp 2 bo; bản đồ hỗ trợ 10–13) | reg 0 | `MUX1_val = reg0 & 0xFF`, `MUX2_val = reg0 >> 8`, tra `Mux_Decoder[32][2]` → 16 rơ-le mỗi kênh; **không kiểm < 32**. Lúc cấp điện reg 0 = 0 → **kênh 0 đóng** cho tới khi CPU gửi (vì vậy CPU phải gửi mọi RLMUX đang lắp về kênh nghỉ 31) |
| RLPW v1.0 | `RLPWv1.0/USER` (`Include/main.h`) | `0x03` | 3 (giữ nguyên) | reg 0 | Bit 0–11 → RL1–RL12 (`gpio.h`); bit 12–15 nối chân khác (không dùng) |

Bo con không đọc công tắc ID: người dùng tự đặt `SLAVE_ADDRESS` và nạp cho từng bo (firmware bo con không sửa gì khác); mỗi bo phải build một bản với `SLAVE_ADDRESS` riêng (cùng ID thì nhiều bo cùng trả lời một khung → xung đột bus). Cả ba dùng FreeModbus slave 115200 8N1, `REG_HOLDING_NREGS = 128`, không có watchdog hay trạng thái an toàn riêng: rơ-le giữ giá trị ghi cuối cùng (CPU gửi lại mỗi vòng). Chúng không đo gì nên PC chỉ kiểm được đầu ra bằng đo ngược (MUX/ADC, module hoặc đồng hồ) hoặc LED rơ-le trên bo. Bảng bit → rơ-le → chân giắc từng bo: [08 Điều khiển bo con](08_DIEU_KHIEN_BO_CON.md).
