# Giao thức Modbus RTU giữa PC và STM32

Hợp đồng truyền thông giữa phần mềm PC và bo CPU **STM32F407VETx**: đường truyền, mã hàm, cấu trúc khung, bản đồ hai mảng thanh ghi, cách mã hóa dữ liệu và quy tắc giao dịch. Firmware duy nhất được hỗ trợ: **`CPUv1.1 For DK_QDT`, bản đồ thanh ghi gom nhóm 2026-11-25** (slave 11 trên giá thử A45, DO 40 word, DI 54 word, mảng 64 word). Bản đồ `CPUv1.0` của giá thử cũ đã bỏ khỏi phần mềm ngày 2026-12-06.

- Code thực hiện giao thức (hàm gửi/nhận, bộ chạy bài, COM ảo, log, debug): [03 Luồng Modbus](03_LUONG_MODBUS_TRONG_CODE.md).
- Firmware CPU và bo con, chu kỳ vòng lặp, bảng đi dây A45, đề xuất sửa firmware: [04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md).
- Bản đồ thanh ghi trong code: `CPU_V11` trong `src/common/stm32.py` (`hardware.cpu_map = "CPUv1.1"`, mặc định). Ánh xạ tín hiệu ↔ thanh ghi: `configs/a45/hardware.json` → `stm32_io` ([06 Cấu hình](06_CAU_HINH_PROFILE.md#stm32_io)).
- Căn cứ chọn bản đồ (quyết định người dùng, lý do gom nhóm, yêu cầu firmware): `Yeu cau gia thu.md` mục 11. Mã nguồn firmware (ngoài repo): `D:\01_Projects\2026_DT_Chinh\PM_STM32\CPUv1.1 For DK_QDT` (`Inc/System_Register.h`, `Inc/main.h`, `Src/main.c`).
- Tham khảo lịch sử: bản phân tích firmware CPUv1.0 cũ [nguon/PHAN_TICH_GIAO_THUC_VA_LUONG_CODE.md](nguon/PHAN_TICH_GIAO_THUC_VA_LUONG_CODE.md) (giữ nguyên; bản đồ và ví dụ CRC trong đó không còn đúng).
- Hiện trạng và điểm phải kiểm khi lên mạch: `PROGRESS.md`.

## Mục lục

- [1. Đường truyền và cấu hình serial](#1-đường-truyền-và-cấu-hình-serial)
  - [1.1. Mô hình kết nối vật lý và vai trò Master – Slave](#11-mô-hình-kết-nối-vật-lý-và-vai-trò-master--slave)
- [2. Mã hàm và địa chỉ](#2-mã-hàm-và-địa-chỉ)
  - [2.1. Bảng mã hàm (Function Codes) và quy tắc địa chỉ](#21-bảng-mã-hàm-function-codes-và-quy-tắc-địa-chỉ)
  - [2.2. Cấu trúc chi tiết từng khung truyền (Frame Format)](#22-cấu-trúc-chi-tiết-từng-khung-truyền-frame-format)
- [3. Hai mảng độc lập](#3-hai-mảng-độc-lập)
  - [3.1. Mảng ghi DO (`mod_buf_to_write`)](#31-mảng-ghi-do-mod_buf_to_write)
  - [3.2. Mảng đọc DI (`mod_buf_to_read`)](#32-mảng-đọc-di-mod_buf_to_read)
- [4. Biểu diễn và giải mã (`src/protocol.py`)](#4-biểu-diễn-và-giải-mã-srcprotocolpy)
- [5. Quy tắc an toàn giao dịch](#5-quy-tắc-an-toàn-giao-dịch)
- [6. Ví dụ khung](#6-ví-dụ-khung)
- [Phụ lục A. Giao thức A45 v1 cũ (không dùng cho MCU)](#phụ-lục-a-giao-thức-a45-v1-cũ-không-dùng-cho-mcu)

## 1. Đường truyền và cấu hình serial

### 1.1. Mô hình kết nối vật lý và vai trò Master – Slave

Hệ thống giao tiếp theo chuẩn **Modbus RTU** trên đường truyền vật lý **RS485 hai dây (A/B)**:

```mermaid
flowchart LR
    PC["Máy tính (PC)<br/>Modbus RTU Master"] <==>|"RS485 (USART2)<br/>115200 8-N-1<br/>Slave ID = 8 + công tắc (A45: 11)"| STM32["Bo trung tâm STM32 CPUv1.1<br/>Modbus RTU Slave (USART2)<br/>Modbus RTU Master (USART1)"]
    STM32 ==>|"Matrix0…Matrix4_1, FC16"| MTX["4 × RLMatrix 8×4<br/>(ID 6, 7, 8, 9)"]
    STM32 ==>|"MUX, MUX2 (MUX3/4 theo cờ), FC06"| MUX["RLMUX 2×32<br/>(ID 10, 11; dự phòng 12, 13)"]
    STM32 ==>|"Power, FC06"| PWR["RLPW 12 rơ-le<br/>(ID 3)"]
    STM32 <-.->|"đọc số đo (chưa làm, FW-13)"| MOD["3 module đo<br/>dòng AC, dòng DC, áp AC<br/>(ID đề xuất 5, 14, 15)"]
    STM32 <-.->|"chỉ khi Mode≠1: đọc nút"| HMI["Bo HMI ID=4"]
```

| Mục | Giá trị |
|---|---|
| Vai trò | PC = Modbus RTU **Master**; **một** bo CPU STM32 = Slave (`USART2`). CPU tự điều phối các bo con (RLMatrix, RLMUX, RLPW, module đo) qua bus riêng `USART1`; PC không giao tiếp trực tiếp với bo con (phần mềm chặn bằng `Backend.check_cpu_slave()`) |
| Vật lý | RS485 hai dây (`PD5` TX, `PD6` RX, `PD7` điều khiển hướng thu/phát tự động). Cần bộ chuyển USB–RS485; không nối USB–UART TTL trực tiếp vào A/B |
| Mặc định | Slave ID theo profile (`hardware.json` → `stm32_io.slave`; firmware dùng `8 + Read_board_ID()`, mạch A45 trả lời ở **11**), **115200** baud, **8N1**, không flow control |
| Timeout | 1000 ms mặc định (chỉnh 100–10000 ms trong Chi tiết); `setNumberOfRetries(0)` (không tự gửi lại) |
| Khung/CRC | Qt `QModbusRtuSerialClient` đóng khung RTU, tính CRC16 Modbus và canh khoảng lặng frame (`T3.5`) |

Một đối tượng `SerialConnection` (`src/communication.py`) duy nhất sở hữu cổng COM; vòng đời trạng thái:
`disconnected → connecting → open`, lỗi mở cổng hoặc rút cáp USB → `error`.
**Mở COM thành công chỉ xác nhận cổng serial trên PC đã mở**; chỉ khi nhận phản hồi `FC03` hợp lệ mới xác nhận Slave STM32 đang trả lời.

## 2. Mã hàm và địa chỉ

### 2.1. Bảng mã hàm (Function Codes) và quy tắc địa chỉ

| Thao tác | FC | Địa chỉ | Số word | Vùng MCU |
|---|---|---|---|---|
| Đọc toàn bộ dữ liệu | `03` (`0x03`) | `1` | `53` | `mod_buf_to_read[1..53]` |
| Ghi một ô | `06` (`0x06`) | `1…39` | `1` | `mod_buf_to_write[addr]` |
| Ghi một vùng liên tục | `16` (`0x10`) | như trên | không vượt index 39 | `mod_buf_to_write[addr..addr+N-1]` |

- **Địa chỉ zero-based = chỉ số mảng trực tiếp**: Khi nhận khung Modbus, hàm `mbfuncholding.c` trong firmware cộng `+1` vào địa chỉ bắt đầu, sau đó hàm callback `eMBRegHoldingCB` (`port.c`) lại trừ đi `usRegHoldingStart` (`= 1`). Hai phép tính `+1` và `-1` triệt tiêu nhau, nên **địa chỉ gửi trên khung truyền chính là chỉ số phần tử mảng `0, 1, 2...`** (không cộng 1, không dùng kiểu `40001`).
- **Index `0` là `Null`**: thanh ghi đệm không sử dụng. Firmware vẫn cho ghi, nhưng PC không bao giờ ghi vào địa chỉ `0`.
- **Giới hạn mảng**: mảng firmware có 64 word và `DREG_HOLDING_NREGS = 64`, nên firmware trả exception `02` khi vượt index 63 (không đè RAM). Index 40–63 của DO và 54–63 của DI là dự phòng: firmware nhận nhưng không dùng. PC tự giới hạn theo bản đồ: ghi 1–39, đọc 1–53 (`stm32_write_words`, `make_read_unit`).
- **Thứ tự byte (Endianness)**:
  - Mọi trường 16-bit (Địa chỉ, Số lượng word, Giá trị thanh ghi) truyền theo chuẩn **Big-Endian** (Byte cao `Hi` trước, Byte thấp `Lo` sau).
  - Riêng 2 byte **CRC16-Modbus** ở cuối khung truyền theo chuẩn **Little-Endian** (Byte thấp `CRC_Lo` trước, Byte cao `CRC_Hi` sau; đa thức `0xA001`, khởi tạo `0xFFFF`).
- Firmware có `FC17` nhưng PC chưa dùng. `FC04` của firmware chỉ trả hằng `0x0304`, không có dữ liệu. Ô "Đọc thử" (`FC03`/`FC04`, địa chỉ tùy ý) trong Chi tiết kết nối chỉ phục vụ chẩn đoán thô.

### 2.2. Cấu trúc chi tiết từng khung truyền (Frame Format)

Ví dụ theo giá thử A45 (slave `0x0B` = 11). Mọi khung dưới đây đã tính lại CRC; các khung ở mục 6 được kiểm tự động trong `tests/test_virtual_port.py`.

#### A. Đọc toàn bộ trạng thái từ STM32 — `FC03` (Read Holding Registers)
PC luôn đọc một lượt cả mảng DI từ địa chỉ `1`, **53 thanh ghi** `mod_buf_to_read[1..53]`:

- **Khung PC gửi đi (Request — 8 bytes):**
  | Byte 0 | Byte 1 | Byte 2 | Byte 3 | Byte 4 | Byte 5 | Byte 6 | Byte 7 |
  | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
  | **Slave ID** | **FC** | **Start Addr Hi** | **Start Addr Lo** | **Quantity Hi** | **Quantity Lo** | **CRC16 Lo** | **CRC16 Hi** |
  | `0x0B` | `0x03` | `0x00` | `0x01` | `0x00` | `0x35` (53) | `0xD4` | `0xB7` |

- **Khung STM32 phản hồi (Response — `5 + 2×53 = 111` bytes):**
  | Byte 0 | Byte 1 | Byte 2 | Byte 3..4 | ... | Byte 107..108 | Byte 109 | Byte 110 |
  | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
  | **Slave ID** | **FC** | **Byte Count** | **Reg[1] Hi, Lo** | ... | **Reg[53] Hi, Lo** | **CRC16 Lo** | **CRC16 Hi** |
  | `0x0B` | `0x03` | `0x6A` (106 bytes) | `mod_buf_to_read[1]` | ... | `mod_buf_to_read[53]` | `CRC_L` | `CRC_H` |

#### B. Ghi 1 thanh ghi đơn lẻ — `FC06` (Write Single Register)
Dùng khi PC chỉ thay đổi 1 thanh ghi trong vùng `1…39` (ví dụ ghi `Mode = 1` vào địa chỉ `1`):

- **Khung PC gửi đi (Request — 8 bytes):**
  | Byte 0 | Byte 1 | Byte 2 | Byte 3 | Byte 4 | Byte 5 | Byte 6 | Byte 7 |
  | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
  | **Slave ID** | **FC** | **Reg Addr Hi** | **Reg Addr Lo** | **Value Hi** | **Value Lo** | **CRC16 Lo** | **CRC16 Hi** |
  | `0x0B` | `0x06` | `0x00` | `0x01` | `0x00` | `0x01` | `0x19` | `0x60` |

- **Khung STM32 phản hồi (Response ACK — 8 bytes):**
  STM32 echo lại đúng 8 byte vừa nhận (`0B 06 00 01 00 01 19 60`) làm biên nhận ACK.

#### C. Ghi nhiều thanh ghi liên tiếp — `FC16` / `0x10` (Write Multiple Registers)
Dùng khi PC ghi một dải `N` thanh ghi liên tiếp bắt đầu từ `Start Addr` (ví dụ hai word của một bo RLMatrix):

- **Khung PC gửi đi (Request — `9 + 2×N` bytes):**
  | Byte 0 | Byte 1 | Byte 2..3 | Byte 4..5 | Byte 6 | Byte 7..8 | ... | Byte `7+2N..8+2N` |
  | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
  | **Slave ID** | **FC** | **Start Addr Hi, Lo** | **Quantity (`N`) Hi, Lo** | **Byte Count (`2N`)** | **Val[1] Hi, Lo** | ... | **CRC16 Lo, Hi** |
  | `0x0B` | `0x10` | `Addr Hi, Lo` | `N Hi, Lo` | `2 * N` | `Word 1` | ... | `CRC_L, CRC_H` |

- **Khung STM32 phản hồi (Response ACK — 8 bytes):**
  | Byte 0 | Byte 1 | Byte 2 | Byte 3 | Byte 4 | Byte 5 | Byte 6 | Byte 7 |
  | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
  | **Slave ID** | **FC** | **Start Addr Hi** | **Start Addr Lo** | **Quantity Hi** | **Quantity Lo** | **CRC16 Lo** | **CRC16 Hi** |
  | `0x0B` | `0x10` | `Addr Hi` | `Addr Lo` | `N Hi` | `N Lo` | `CRC_L` | `CRC_H` |

## 3. Hai mảng độc lập

Khi PC **ghi**, dữ liệu vào mảng `mod_buf_to_write` (`Modbus_DO`); khi PC **đọc**, dữ liệu lấy từ mảng `mod_buf_to_read` (`Modbus_DI`). **Cùng địa chỉ không phải cùng dữ liệu**: ghi địa chỉ `7` là đặt giá trị đầu ra `DAC_val`, đọc địa chỉ `7` lại nhận về điện áp đo `ADC0_val`.

Thứ tự khai báo trong struct `DataOutTypeDef` / `DataINTypeDef` (`Inc/System_Register.h`) chính là index Modbus, vì `main.c` chép nguyên mảng bằng `memcpy`. Firmware không viết cứng index nào (dùng macro `DO_IDX(tên)`). Trong code PC, tra index theo tên bằng `cpu_map.write_index()` / `read_index()`, không viết số cứng.

**Điều kiện bắt buộc (`Mode = 1`)**: Trong vòng lặp `while(1)` của STM32, phải **ghi `Mode = 1`** vào địa chỉ `1` thì MCU mới chép mảng `mod_buf_to_write` vào cấu trúc `Modbus_DO` để thực thi xuống phần cứng.
- Nếu `Mode ≠ 1`, MCU chạy theo nút bấm mặt máy (HMI) và tự bật một số nguồn (`Power` bit 7–9, khai báo `hmi_forced_bits` trong profile).
- Sau khi MCU khởi động lại, `Mode` trở về 0. PC thấy điều này qua `ModeEcho` và `BootId` (mục 3.2).

Xem [04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 5.

### 3.1. Mảng ghi DO (`mod_buf_to_write`)

Cột "Bộ chạy bài" cho biết thanh ghi có thuộc `bench_writable` của bản đồ hay không (bộ chạy bài chỉ được ghi các thanh ghi này).

| Index | Tên | Ý nghĩa / bo nhận | Bộ chạy bài |
|---|---|---|---|
| 0 | `Null` | không dùng | không |
| 1 | **`Mode`** | `1` (`AutoComputer`) = chạy theo lệnh PC; `≠ 1` = chạy theo HMI | có |
| 2 | `Plan` | `0` SelfTest, `1` Test_EncoderPulse, `2` Test | có |
| 3–5 | `Block`, `Cabinet`, `Status` | định danh khối, tủ, trạng thái hiển thị | có (không dùng) |
| 6 | `DisplayOut` | LED mặt máy | có (không dùng) |
| 7 | **`DAC_val`** (`int16`) | DAC1 `PA4` → mạch đệm/khuếch đại → đầu vào RLMatrix (mục 4) | có |
| 8 | `DOUT` (bit 0–9) | 10 chân Digital Output của CPU | có |
| 9–10 | `SW01`, `SW02` | bo switch ID 1 (không lắp; firmware không gửi) | có (không dùng) |
| **11** | **`MUX`** | **RLMUX 1 (ID 10)**: byte thấp = kênh MUX1, byte cao = kênh MUX2 (kênh 0–31) | có |
| **12** | **`MUX2`** | **RLMUX 2 (ID 11)**, cùng mã hóa | có |
| **13** | **`MUX3`** | **RLMUX 3 (ID 12)**, dự phòng (cờ `USE_MUX3`) | có |
| **14** | **`MUX4`** | **RLMUX 4 (ID 13)**, dự phòng (cờ `USE_MUX4`) | có |
| **15** | **`Power`** | **RLPW (ID 3)**: 16 bit chuyển **nguyên vẹn** tới bo, bit 0–11 → RL1–RL12. Ánh xạ A45: `Yeu cau gia thu.md` mục 9.3 | có |
| 16 | `DataO1` | lệnh encoder: bit 15 En, bit 14 Dir, bit 0–13 chu kỳ ms (**tự xóa**) | không |
| 17 | `DataO2` | số xung encoder (**tự xóa**) | không |
| 18 | `DataO3` | bit 15 SSI Enable, bit 0–7 byte dữ liệu (SSI chiếm chân UART) | không |
| 19–20 | `DataO4`, `DataO5` | phát xung (`Pulse_out`: `DataO4` bit 15 En, bit 0–14 tần số; `DataO5` góc) | có (không dùng) |
| **21–22** | **`Matrix0`, `Matrix1`** | **RLMatrix 1 (ID 6)**, 32 bit → RL1–RL32, FC16 | có |
| **23–24** | **`Matrix2_0`, `Matrix2_1`** | **RLMatrix 2 (ID 7)** | có |
| **25–26** | **`Matrix3_0`, `Matrix3_1`** | **RLMatrix 3 (ID 8)** | có |
| **27–28** | **`Matrix4_0`, `Matrix4_1`** | **RLMatrix 4 (ID 9)** | có |
| 29 | `CDT` | cấu hình phát UART ngoài (cổng, độ dài, `bit9` đổi baud) | không |
| 30–39 | `DataT0…DataT9` | chuỗi phát UART ngoài (20 byte) | không |
| 40–63 | — | dự phòng (firmware nhận, không dùng; PC không ghi) | không |

Bo nào không lắp thì tắt cờ `USE_*` trong `System_Register.h` rồi build lại: CPU không gửi tới bo đó, vòng lặp không mất `t_timeout` = 100 ms mỗi khung.

### 3.2. Mảng đọc DI (`mod_buf_to_read`)

| Index | Tên | Nội dung | Mã hóa |
|---|---|---|---|
| 0 | `Null` | | |
| 1 | `Mode` | firmware luôn trả `0`; Mode đang áp dụng xem `ModeEcho` | |
| 2–6 | `Plan`, `Block`, `Cabinet`, `Status`, `DisplayIN` | | |
| 7 | `ADC0_val` | thang ±100 V | `int16` × 0,01 V |
| 8 | `ADC1_val` | thang ±50 V | `int16` × 0,01 V |
| 9 | `ADC2_val` | thang ±24 V | `int16` × 0,01 V |
| 10 | `ADC3_val` | thang ±12 V (A45: RLMUX 1 / MUX1) | `int16` × 0,01 V |
| 11 | `ADC4_val` | thang ±7,5 V (A45: RLMUX 1 / MUX2) | `int16` × 0,01 V |
| 12 | `Ohm_val` | điện trở | 2 bit đơn vị + 14 bit giá trị (mục 4) |
| **13** | **`I_AC`** | dòng AC 1 pha, từ module đo | `int16`, mA |
| **14** | **`I_DC`** | dòng DC nguồn +27 V, từ module đo | `int16`, mA |
| **15** | **`U_AC`** | áp AC của pha đang chọn trên RLMUX 2, từ module đo | `int16`, 0,01 V |
| **16** | **`MeasValid`** | bit 0 `I_AC`, bit 1 `I_DC`, bit 2 `U_AC` hợp lệ (lần đọc module gần nhất thành công) | bit |
| **17–19** | **`Cnt_I_AC`, `Cnt_I_DC`, `Cnt_U_AC`** | tăng 1 mỗi lần đọc module tương ứng thành công | `uint16`, quay vòng |
| 20 | `DIN` | 10 chân Digital Input, mức raw | bit 0–9 |
| 21 | `DataI1` | `encoder_count` có xét chiều | `int16` |
| 22–23 | `DataI2`, `DataI3` | `ENCA_cnt`, `ENCB_cnt` | `uint16` |
| 24 | `DataI4` | `encoder_num_pulse` (chốt theo xung Z) | `int16` |
| 25 | `DataI5` | `SSI Ident` | `uint16` |
| 26 | `CDN` | dự phòng (không mang độ dài RX) | |
| 27–49 | `DataR1_0…4`, `DataR2_0…4`, `DataR3_0…7`, `DataR4_0…4` | chuỗi nhận của 4 cổng RS422 (UART4/5/6, USART3), tự xóa sau 3 s không nhận | byte thấp trước |
| **50** | **`BoardErr`** | 1 = thiết bị không trả lời ở vòng gần nhất (chỉ bo đang gửi theo cờ `USE_*`): bit 0 RLPW; 1–4 RLMatrix 1–4; 5–8 RLMUX 1–4; 9–11 module `I_AC`/`I_DC`/`U_AC` | bit |
| **51** | **`LoopCnt`** | đếm vòng lặp chính (đo chu kỳ vòng lặp) | `uint16`, quay vòng |
| **52** | **`ModeEcho`** | `Modbus_DO.Mode` CPU đang áp dụng; sau reset = 0 | |
| **53** | **`BootId`** | số ngẫu nhiên khác 0 lấy từ RNG phần cứng mỗi lần CPU khởi động | `uint16` |
| 54–63 | — | dự phòng | |

**Hiện trạng module đo:** firmware có `MODULE_PLACEHOLDER = 1`: `I_AC`, `I_DC`, `U_AC` là **giá trị chuẩn gán theo rơ-le nguồn đang đóng**, không phải số đo; `MeasValid` bật và bộ đếm tăng mỗi vòng ([04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 9).

PC dùng các thanh ghi này để: chỉ nhận số đo module khi bộ đếm đã tăng ≥ 2 sau lệnh chọn pha và bit hợp lệ bật; phát hiện CPU reset (`BootId` đổi hoặc `ModeEcho ≠ 1`) → bài ERROR, đầu ra "chưa biết", không tự ghi lại (`Device._check_status`). `BoardErr` chỉ để người xem: PC không xét `BoardErr` (bo con do CPU quản lý, quyết định người dùng 2026-12-06).

## 4. Biểu diễn và giải mã (`src/protocol.py`)

`decode_stm32(words, cpu_map)` giải mã cả mảng DI **theo tên thanh ghi**, kèm khối `status` (`BoardErr`, `LoopCnt`, `ModeEcho`, `BootId`).

- **Raw word `0…65535` (`uint16`)**: `encode_int16(value)` / `decode_int16(word)` đổi số nguyên có dấu bù hai (`-32768…32767`). Ví dụ: đọc `ADC` raw `64969` (`0xFDD7`) → `decode_int16` ra `-567` → chia `100` được **`−5,67 V`**.
- **`DAC_val` (DO 7)**: `V_DAC(PA4) = 1,62 − DAC_val/1000 × 1,55` (`DAC_Out(...)` trong `main.c`).
  - Firmware kẹp im lặng trong `0–3,3 V`, tương đương mã `−1083…+1045`.
  - `DAC_val = 0` cho **1,62 V tại PA4**.
  - Hệ số tầng khuếch đại ra tới chân `XP1` (A45: −1,55 mV/mã) cần đo hiệu chuẩn (`stm32_io.dac`).
- **`Ohm_val` (DI 12)**:
  - 2 bit cao (`metric = word >> 14`) chọn đơn vị: `0` = $\Omega$ ($\times 1$), `1` = $\text{k}\Omega$ ($\times 1\,000$), `2` = $\text{M}\Omega$ ($\times 1\,000\,000$), `3` = quá thang đo (`overrange`).
  - 14 bit thấp (`amount = (word & 0x3FFF) / 100.0`) là giá trị số.
  - `decode_stm32()` trả về giá trị quy đổi ra $\Omega$; nếu `metric == 3` thì trả về `None` kèm `resistance_quality = 'overrange'` (không trả `0` để tránh nhầm với ngắn mạch $0\,\Omega$).
- **`DIN` (DI 20)**: giữ nguyên mức logic raw từng bit (`(word >> bit) & 1` cho `bit 0..9`, mạch đầu vào pull-up, kích mức thấp), không tự đảo trong tầng giao thức.
- **Số đo module (`I_AC`, `I_DC`, `U_AC`)**: input `module` của `stm32_io` ([06 Cấu hình](06_CAU_HINH_PROFILE.md#stm32_io)) đọc `register` với `scale` (mA → A: 0,001; 0,01 V: 0,01), kiểm `valid_bit` trong `MeasValid` và bộ đếm `counter`.
- **Chuỗi UART (`DataT0..9` phát 20 byte; `DataR1…DataR4` nhận 10/10/16/10 byte)**: **byte thấp đứng trước bên trong mỗi word 16-bit** (khác với thứ tự Big-Endian của khung Modbus trên dây). Ví dụ chuỗi 4 byte `11 22 00 44` được đóng gói thành 2 word `[0x2211, 0x4400]`. Dùng `pack_data_t()` / `unpack_data_r()`. Vì `CDN` không báo độ dài nhận thực tế, `received_length = None`.
- **Encoder (`DataO1`, `DataO2`)**: hàm `encode_encoder(period_ms, pulses, forward=True)` kiểm tra chu kỳ phải là bội số của `4 ms` trong dải `4…16380 ms` ($\le 250\text{ Hz}$) và trả về 2 word `[0x8000 | (0x4000 nếu forward) | period_ms, pulses]`.

## 5. Quy tắc an toàn giao dịch

- **Một giao dịch tại một thời điểm**, I/O hoàn toàn bất đồng bộ theo event loop Qt (`QModbusRtuSerialClient` / `QTimer`), không chặn luồng giao diện (GUI thread).
- **Không retry** đối với cả lệnh ghi lẫn lệnh đọc (`setNumberOfRetries(0)`). Khi xảy ra Timeout hoặc phản hồi sai định dạng (`InvalidResponseError`) → **đóng cổng COM ngay lập tức**, người dùng phải kết nối lại (vì Modbus RTU không có Transaction ID; nếu giữ cổng mở và gửi tiếp, phản hồi trễ của giao dịch cũ có thể bị nhận nhầm cho giao dịch mới). Mã lỗi Modbus exception (`ProtocolError`) được báo riêng.
- **Xác minh lệnh Ghi**: `FC06` kiểm tra echo đúng địa chỉ + giá trị, `FC16` kiểm tra đúng địa chỉ + số lượng thanh ghi thông qua `reply.rawResult()` (với hàm `validate_write_ack()` trong `src/protocol.py`, vì [Qt `result()` không hợp lệ đối với request ghi](https://doc.qt.io/qt-6/qmodbusreply.html#result)). **ACK chỉ là biên nhận MCU đã nhận khung**, không xác nhận đầu ra vật lý đã đóng/cắt; nếu mất ACK thì trạng thái được coi là **chưa biết**, không tự gửi lại.
- **Xác minh lệnh Đọc**: chỉ cập nhật mảng đọc sau khi nhận phản hồi `FC03` hợp lệ (khớp Slave ID, địa chỉ bắt đầu `1`, đủ 53 word). Dữ liệu đọc mất hiệu lực khi gặp lỗi, ngắt kết nối, đổi nguồn/Slave ID hoặc quá hạn `READ_STALE_MS = 2000 ms` (chính sách hạn hiển thị phía PC; MCU không có timestamp mẫu nên không chứng minh được tuổi mẫu ADC hay tính nguyên tử giữa các kênh; `LoopCnt` chỉ cho biết vòng lặp đã chạy tiếp).
- **Không tự phát lệnh**: không tự động ghi khi mở COM, đổi nguồn giả lập/thật, kết nối lại hay khởi động lại ứng dụng; không tự ghi cả mảng zero; không gửi lại lệnh phát xung encoder.
- **Tự đọc định kỳ** (ô "Tự đọc mỗi" của hộp thoại Hai mảng STM32) chỉ dùng `FC03` dạng đọc nền (`request_stm32(background=True)`, [05 Vận hành](05_VAN_HANH_GIAO_DIEN.md) mục 2), bỏ lượt khi đang có giao dịch khác, dừng khi ẩn/ngắt; tuyệt đối không poll bằng cách ghi mảng DO. Chuỗi hàm truyền/nhận trong code: [03 Luồng Modbus](03_LUONG_MODBUS_TRONG_CODE.md).
- Chẩn đoán và bộ chạy bài dùng chung một kênh trong `Device`: mỗi request mang nhãn sở hữu `owner = 'diag'` hoặc `'bench'`; khi bộ chạy bài đang hoạt động, mọi thao tác đọc/ghi từ màn hình chẩn đoán bị từ chối.
- Nút **Dừng** qua phần mềm/Modbus **không thay thế** nút dừng khẩn cấp và mạch bảo vệ phần cứng.

## 6. Ví dụ khung

CRC16/Modbus (`init = 0xFFFF`, `poly = 0xA001`, byte thấp truyền trước). Khung PC ↔ CPU của giá thử A45 (slave 11):

```text
FC03 đọc DI 1–53            : 0B 03 00 01 00 35 D4 B7          → phản hồi 0B 03 6A … (111 byte)
FC06 ghi Mode=1             : 0B 06 00 01 00 01 19 60          → ACK echo 8 byte
FC16 ghi Mode=1, Plan=2     : 0B 10 00 01 00 02 04 00 01 00 02 C3 BA   → ACK 0B 10 00 01 00 02 10 A2
FC06 ghi Power=0x0004       : 0B 06 00 0F 00 04 B8 A0          (index 15; bit 2 = AC 36 V pha C trên A45)
FC06 ghi MUX=0x1F03         : 0B 06 00 0B 1F 03 B0 93          (RLMUX 1: MUX1 kênh 3, MUX2 kênh 31 nghỉ)
FC16 ghi Matrix0..1         : 0B 10 00 15 00 02 04 00 01 00 00 42 84   (RLMatrix 1, RL1)
Exception ghi ngoài mảng    : 0B 86 02 E3 A3                   (FC06 tới index ≥ 64)
```

Khung `FC03` và `FC06 Power` được kiểm tự động trong `tests/test_virtual_port.py`. Khung trên bus nội bộ USART1 tới bo con: [04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 3.

Phần mềm PC luôn để thư viện Qt tự tính và kiểm tra CRC; không dùng các chuỗi byte hard-code để giao tiếp. COM ảo tính CRC bằng `protocol.crc16_modbus`, đã kiểm với vector chuẩn `01 03 00 00 00 01 84 0A`. Ba ví dụ CRC trong bản phân tích CPUv1.0 cũ (`docs/nguon/`) bị sai; không dùng.

## Phụ lục A. Giao thức A45 v1 cũ (không dùng cho MCU)

Đề xuất của dự án trước khi có tài liệu firmware STM32. **Không yêu cầu firmware hiện tại thực hiện**, không bọc vào giao dịch STM32. Hiện còn tồn tại trong mã nguồn vì:
- phục vụ adapter `mock` của bộ chạy bài (cấu hình thứ hai `alternative_profile` trong `tests/test_bench.py`);
- validator vẫn bắt buộc `hardware.wire_signals` liệt kê mọi tín hiệu (1–80 kênh, ID duy nhất);
- hàm `SerialConnection.exchange_frame()` và công cụ `tests.preview_protocol`.

Tóm tắt (chi tiết nằm trong mã: `src/common/wire.py`, `WireCodec` trong `src/protocol.py`, `SimulatedController` trong `src/simulator.py`, test `tests/test_wire_protocol.py`):
- Khung truyền: `A5 5A | version 01 | node | opcode | flags | session u32 | sequence u32 | length u16 | payload | CRC-16/CCITT-FALSE`, big-endian, tối đa 1042 byte.
- Lệnh: `HELLO 0x01`, `SNAPSHOT 0x02`, `PREPARE 0x10`, `APPLY 0x11`, `FINISH 0x12`; báo lỗi bằng `flags = 03` + mã lỗi `u16`.
- Khi bọc qua Modbus: thanh ghi `COMMIT 0x0FFF`, `request mailbox 0x1000`, `response mailbox 0x2000` (522 thanh ghi mỗi vùng).

Bản đầy đủ cũ (`COMMUNICATION_PROTOCOL.md`, `MODBUS_CONTRACT.md`) đã gộp vào tài liệu này ngày 2026-11-18; bản gốc còn lưu trong `.backup/GUI_2026-11-18_00-15-14_UTC+07_before-docs-consolidation.zip`. Chỉ loại bỏ hẳn phần A45 v1 khi đã thay thế adapter `mock` và các bài test liên quan.
