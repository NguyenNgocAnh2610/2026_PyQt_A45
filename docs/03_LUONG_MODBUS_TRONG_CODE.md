# Luồng truyền nhận Modbus trong code

Một lệnh Modbus tới STM32 được gửi bởi hàm nào, phản hồi được nhận và xử lý ở đâu; bộ chạy bài ghép các giao dịch thành một bài đo thế nào; COM ảo hoạt động ra sao; cách đặt log, debug và tự thêm khung truyền nhận.

- Cấu trúc byte của khung, bản đồ thanh ghi, quy tắc giao dịch: [02 Giao thức](02_GIAO_THUC_MODBUS.md).
- Tổng quan các tầng, máy trạng thái chạy bài: [01 Kiến trúc](01_KIEN_TRUC_PHAN_MEM.md).

Số dòng ở mục 2–6 (ví dụ `device.py:136`) đúng tại 2026-11-19 và đã lệch sau các đợt sửa; tìm theo tên hàm. Số dòng ở mục 17 đúng tại 2026-12-13. Ví dụ khung và kết quả in ra là của profile A45 (CPUv1.1, slave 11, đọc 53 word), cập nhật 2026-12-06.

## Mục lục

- [1. Các lớp tham gia và vai trò](#1-các-lớp-tham-gia-và-vai-trò)
- [2. Đường truyền (TX): từ nút bấm tới dây RS485](#2-đường-truyền-tx-từ-nút-bấm-tới-dây-rs485)
  - [`Device._request_stm32()` (`device.py:136`): điểm hội tụ](#device_request_stm32-devicepy136-điểm-hội-tụ)
  - [`SerialConnection.read_registers()` (`communication.py:258`)](#serialconnectionread_registers-communicationpy258)
  - [`SerialConnection.write_registers()` (`communication.py:321`)](#serialconnectionwrite_registers-communicationpy321)
- [3. Đường nhận (RX): từ byte về tới kết quả hiển thị](#3-đường-nhận-rx-từ-byte-về-tới-kết-quả-hiển-thị)
  - [`SerialConnection._read_done()` (`communication.py:283`)](#serialconnection_read_done-communicationpy283)
  - [`SerialConnection._write_done()` (`communication.py:350`)](#serialconnection_write_done-communicationpy350)
  - [`Device._stm32_received()` (`device.py:159`)](#device_stm32_received-devicepy159)
  - [`Device._bench_result()` (`device.py:336`): nhận trong bộ chạy bài](#device_bench_result-devicepy336-nhận-trong-bộ-chạy-bài)
  - [`Backend._stm32_completed()` (`backend.py:667`): nhận ở đường chẩn đoán / công cụ](#backend_stm32_completed-backendpy667-nhận-ở-đường-chẩn-đoán--công-cụ)
- [4. Bộ chạy bài: trình tự giao dịch và quy tắc](#4-bộ-chạy-bài-trình-tự-giao-dịch-và-quy-tắc)
- [5. Bộ tuần tự của bộ chạy bài: các loại thao tác](#5-bộ-tuần-tự-của-bộ-chạy-bài-các-loại-thao-tác)
- [6. Ví dụ trọn vẹn: một bước đo](#6-ví-dụ-trọn-vẹn-một-bước-đo)
- [7. COM ảo: phía "bên kia dây"](#7-com-ảo-phía-bên-kia-dây)
  - [Hành vi của CPU giả lập](#hành-vi-của-cpu-giả-lập)
- [8. Mã hóa / giải mã: các hàm thuần trong `protocol.py`](#8-mã-hóa--giải-mã-các-hàm-thuần-trong-protocolpy)
- [9. Hằng số thời gian liên quan](#9-hằng-số-thời-gian-liên-quan)
- [10. Log có sẵn](#10-log-có-sẵn)
- [11. Xem byte thô thật trên COM (Qt logging)](#11-xem-byte-thô-thật-trên-com-qt-logging)
- [12. Thêm log bằng Python `logging` (đề xuất, chưa có trong mã)](#12-thêm-log-bằng-python-logging-đề-xuất-chưa-có-trong-mã)
- [13. Debug không cần giao diện: script nhỏ](#13-debug-không-cần-giao-diện-script-nhỏ)
- [14. Tùy biến khung truyền nhận](#14-tùy-biến-khung-truyền-nhận)
  - [14.1. Đổi vùng đọc (địa chỉ / số lượng / FC04)](#141-đổi-vùng-đọc-địa-chỉ--số-lượng--fc04)
  - [14.2. Đổi cách ghi (luôn FC16, gom nhiều thanh ghi…)](#142-đổi-cách-ghi-luôn-fc16-gom-nhiều-thanh-ghi)
  - [14.3. Thêm mã hàm mới (FC17, FC23, khung tự định nghĩa)](#143-thêm-mã-hàm-mới-fc17-fc23-khung-tự-định-nghĩa)
  - [14.4. Tự kiểm soát từng byte (bỏ Qt Modbus)](#144-tự-kiểm-soát-từng-byte-bỏ-qt-modbus)
- [15. Checklist khi sửa phần truyền nhận](#15-checklist-khi-sửa-phần-truyền-nhận)
- [16. Kiểm thử](#16-kiểm-thử)
- [17. Từ một bài trong tests.yaml tới PASS/FAIL: bản đồ hàm và 4 bài ví dụ](#17-từ-một-bài-trong-testsyaml-tới-passfail-bản-đồ-hàm-và-4-bài-ví-dụ)
  - [17.1. Nạp cấu hình](#171-nạp-cấu-hình)
  - [17.2. Sáu giai đoạn của một bài](#172-sáu-giai-đoạn-của-một-bài)
  - [17.3. Bốn bài ví dụ](#173-bốn-bài-ví-dụ)
  - [17.4. Tự in kế hoạch thanh ghi](#174-tự-in-kế-hoạch-thanh-ghi)

## 1. Các lớp tham gia và vai trò

| Lớp (file) | Vai trò trong một giao dịch |
|---|---|
| `Backend` (`backend.py`) | Người khởi tạo yêu cầu: đọc/ghi chẩn đoán (hộp thoại Hai mảng STM32), bộ chạy bài. Kiểm quyền (`check_cpu_slave`, bận/rảnh). Nhận kết quả cuối, cập nhật trạng thái hiển thị. |
| `Device` (`device.py`) | Bộ tuần tự: **một giao dịch tại một thời điểm**. Gắn nhãn chủ `owner='diag'` hoặc `'bench'` cho mỗi giao dịch. Chạy chuỗi thao tác của bộ chạy bài (`_bench_step`). |
| `Stm32IoMap` (`protocol.py`) | Dịch "đặt tín hiệu X = giá trị" thành word thanh ghi, tách thành các lệnh ghi liên tiếp, giải mã word đọc được thành giá trị vật lý. Không I/O. |
| `SerialConnection` (`communication.py`) | Sở hữu cổng: gửi FC03/06/16 qua client Qt, kiểm tra phản hồi, timeout, đóng cổng khi lỗi mơ hồ. Phát `frame_logged`. |
| `QModbusRtuSerialClient` (Qt) | Đóng khung RTU (slave + PDU + CRC), ghi byte ra `QSerialPort`, ghép byte nhận, kiểm CRC, báo `reply.finished`. |
| `VirtualRtuClient` (`virtual_port.py`) | Thay Qt client khi mô phỏng: tự tạo byte RTU, giả thời gian truyền theo baud, đưa cho `Stm32RtuSlave` (CPU) hoặc `MeterRtuBus` (mô-đun đo). |
| `Device.meter_connection` / `meter_virtual_connection` | `SerialConnection` thứ hai (COM đo thật / COM ảo) tới các mô-đun đo RS485 PC đọc trực tiếp ([02](02_GIAO_THUC_MODBUS.md) mục 7). Cùng lớp, cùng quy tắc (không retry, timeout đóng cổng); chỉ dùng trong thao tác `meter` của bộ chạy bài. |

## 2. Đường truyền (TX): từ nút bấm tới dây RS485

Có hai nơi khởi tạo giao dịch. Cả hai đều hội tụ ở **`Device._request_stm32()`**:

```mermaid
flowchart TD
    A1["Bảng thanh ghi / tự đọc<br/>Backend.request_stm32()"] --> D1["Device.read_stm32() / write_stm32()"]
    A3["Bộ chạy bài<br/>Backend._issue_stm32() / _measure_stm32()<br/>→ Device.bench_prepare/apply/measure/finish<br/>→ _bench_begin() → _bench_step()"] --> R
    D1 --> R["Device._request_stm32(operation, slave, simulation, address, values, owner)<br/>device.py:136"]
    R -->|"simulation=False"| S1["serial_connection.read_registers() / write_registers()"]
    R -->|"simulation=True"| S2["virtual_connection.read_registers() / write_registers()"]
    S1 --> Q1["QModbusRtuSerialClient.sendReadRequest / sendWriteRequest<br/>→ byte ra COM"]
    S2 --> Q2["VirtualRtuClient._send<br/>→ Stm32RtuSlave.handle(bytes)"]
```

### `Device._request_stm32()` (`device.py:136`): điểm hội tụ

```python
def _request_stm32(self, operation, slave, simulation, address=1, values=None, owner='diag'):
    count = self.cpu_map.read_count - 1          # CPUv1.1: 53 word (DI 1–53)
    if self._stm32_request is not None:
        raise ValueError('Đang chờ giao dịch STM32.')   # chỉ 1 giao dịch đang bay
    link = self.virtual_connection if simulation else self.serial_connection
    ...
    self._stm32_request = dict(operation=..., slave=..., simulation=..., address=..., values=..., owner=owner)
    if operation == 'read':
        link.read_registers(slave, 3, 1, count)  # luôn đọc cả mảng DI từ địa chỉ 1
    else:
        link.write_registers(slave, address, values)
```

- `self._stm32_request` là "giao dịch đang bay". Nó dùng để biết phản hồi về thuộc ai (`owner`).
- **Đọc luôn là FC03, địa chỉ 1, số lượng = `read_count - 1`.** Muốn đọc vùng khác thì sửa ở đây (xem mục 14.1).

### `SerialConnection.read_registers()` (`communication.py:258`)

1. `make_read_unit()` kiểm slave 1–247, địa chỉ, số lượng 1–125, FC 3/4. Kết quả là `QModbusDataUnit`.
2. Từ chối nếu cổng chưa mở hoặc còn giao dịch (`self.reply is not None`).
3. Lưu `self._request = {slave, function, address, count}` để đối chiếu khi phản hồi về.
4. `reply = client.sendReadRequest(unit, slave)`. Qt tự đóng khung và CRC, rồi ghi ra cổng.
5. Phát `frame_logged('TX', rtu_adu(...))`. Khung này **được dựng lại** từ PDU + CRC tính lại; Qt không cho lấy byte thô.
6. `reply.finished.connect(lambda: self._read_done(client, reply))`.
7. Bật `self.deadline` = `timeout_ms + 1000`. Đây là chốt chặn phòng khi Qt không bao giờ báo xong.

### `SerialConnection.write_registers()` (`communication.py:321`)

Giống đọc, khác ở chỗ:

- 1 word → **FC06**; nhiều word → **FC16**. Qt tự chọn; code ghi lại `function` để kiểm ACK.
- Tối đa 123 thanh ghi mỗi khung.
- Gọi `client.sendWriteRequest(QModbusDataUnit(HoldingRegisters, address, values), slave)`.

## 3. Đường nhận (RX): từ byte về tới kết quả hiển thị

```mermaid
sequenceDiagram
    participant Q as Qt client / VirtualRtuClient
    participant SC as SerialConnection
    participant D as Device
    participant B as Backend
    Q-->>SC: reply.finished
    SC->>SC: _read_done() / _write_done(): kiểm lỗi, slave, địa chỉ, số lượng / ACK
    SC-->>D: read_finished(result, error) / write_finished(result, error)
    D->>D: _stm32_received(op, result, error, simulation)<br/>so với _stm32_request, xóa nó
    alt owner == 'bench'
        D->>D: _bench_result(): cập nhật bench_image / giải mã số đo
        D->>D: _bench_step(): gửi thao tác tiếp theo trong chuỗi
        D-->>B: bench_completed(op, token, result, error) khi hết chuỗi hoặc lỗi
        B->>B: _bench_completed(): phase → *_confirm hoặc lưu samples
    else owner == 'diag'
        D-->>B: stm32_completed(op, result, error)
        B->>B: _stm32_completed(): cập nhật backend.stm32
    end
```

### `SerialConnection._read_done()` (`communication.py:283`)

Mỗi nhánh dẫn tới một kết quả:

| Trường hợp | Kết quả |
|---|---|
| `reply.error() == NoError`, slave/loại/địa chỉ/số lượng khớp `self._request` | `result = {slave, function, address, count, values: [uint16…], timestamp}`; phát `frame_logged('RX', …)`; `read_finished(result, '')` |
| Khớp sai (Qt trả về vùng khác) | `read_finished(None, 'Phản hồi không khớp…')` |
| `ProtocolError` (CPU trả exception, ví dụ 02 = địa chỉ ngoài mảng) | Log khung exception `slave, FC|0x80, code`; `read_finished(None, 'Lỗi Modbus exception N…')`, cổng **vẫn mở** |
| `TimeoutError` hoặc `InvalidResponseError` | `_fail()`: **đóng COM**, `status_changed('error')`, `read_finished(None, …)`. Lý do: RTU không có mã giao dịch, phản hồi trễ có thể bị nhận nhầm cho lệnh sau. |

### `SerialConnection._write_done()` (`communication.py:350`)

- ACK hợp lệ phải qua `validate_write_ack(reply.rawResult(), address, values)` `protocol.py:393`. FC06 so echo địa chỉ + giá trị; FC16 so địa chỉ + số lượng. Phải dùng `rawResult()` vì `reply.result()` của Qt không hợp lệ với lệnh ghi.
- Exception Modbus → `write_finished(None, 'Modbus exception N…')`, cổng vẫn mở.
- Lỗi khác (timeout, ACK sai) → `_fail()` đóng cổng: "chưa biết lệnh đã thực thi hay chưa; không tự gửi lại".
- Thành công → `write_finished({slave, function, address, values, timestamp}, '')`.

### `Device._stm32_received()` (`device.py:159`)

```python
pending = self._stm32_request
if pending is None or pending['operation'] != operation or pending['simulation'] != simulation:
    return                      # phản hồi không thuộc giao dịch đang chờ: bỏ
self._stm32_request = None
if pending['owner'] == 'bench':
    self._bench_result(pending, result, error)
else:
    self.stm32_completed.emit(operation, result, error)
```

Hàm được nối vào **cả hai cổng** trong `Device.__init__`, với tham số `sim` cố định cho từng cổng. Nhờ vậy phản hồi từ COM ảo không bị nhầm với COM thật.

### `Device._bench_result()` (`device.py:336`): nhận trong bộ chạy bài

- **Lỗi** → `_forget_write()` xóa các địa chỉ vừa ghi khỏi `bench_image` (không biết CPU đã nhận chưa), rồi `_bench_fail()` → `bench_completed(op, token, None, error)`.
- **Ghi OK** → `_last_write_ack = time.monotonic()` (mốc cho thời gian chờ `after_ack`), cập nhật `bench_image`, lưu vào `seq['writes']`.
- **Đọc OK** → `words = [0] + values` (chèn index 0 cho khớp chỉ số mảng firmware), rồi:
  - Mọi lần đọc: `_check_status()` kiểm `BootId` không đổi, `ModeEcho = 1` (sai → ERROR). Không xét `BoardErr`: PC chỉ làm việc với CPU, bo con do CPU quản lý (2026-12-06).
  - Đọc đo: `seq['values'][sid] = io_map.decode(words, sid)` cho từng tín hiệu trong nhóm MUX.
- Số đo mô-đun RS485 về qua `Device._meter_received()` (nối với `read_finished` của hai kết nối mô-đun): lỗi → `_bench_fail` nêu tín hiệu + địa chỉ; OK → `io_map.meter_value()` lưu vào mẫu của thao tác `meter`, rồi `_bench_step()`.
  - Phát `stm32_snapshot` để bảng thanh ghi hiển thị mảng DI vừa đọc.
- Cuối cùng gọi `_bench_step()` để chạy thao tác tiếp theo.

### `Backend._stm32_completed()` (`backend.py:667`): nhận ở đường chẩn đoán

- Đọc OK → kiểm đủ `read_count - 1` word, `decode_stm32()`, ghi vào `backend.stm32.mod_buf_to_read`, `read_valid = True`.
- Ghi OK → `backend.stm32.last_ack = result`.
- Lỗi → `backend.stm32.invalidate()`.

## 4. Bộ chạy bài: trình tự giao dịch và quy tắc

Bộ tuần tự `Device.bench_*` (`src/device.py`) thực thi từng giao dịch một, không bao giờ retry:

```mermaid
sequenceDiagram
    participant Runner as Backend / Device (PC)
    participant STM32 as STM32 (hoặc Stm32Simulator)

    Note over Runner,STM32: 1. Kết nối mô phỏng: mở COM ảo (bench_connect)
    Runner->>STM32: FC03 (đọc DI 1..53; không ghi gì)
    STM32-->>Runner: N word hợp lệ -> Xác nhận "Sẵn sàng"

    Note over Runner,STM32: 2. Chuẩn bị bài đo (bench_prepare)
    Runner->>STM32: FC03 (Kiểm tra liên lạc đầu bài)
    STM32-->>Runner: N word
    Runner->>STM32: FC06/FC16: Ghi safe_state (Mode=1, Plan=2 trước; matrix/MUX/DAC về an toàn; Power giữ nguyên nếu giữ nguồn)
    STM32-->>Runner: ACK
    Runner->>STM32: FC06/FC16: Ghi trình tự chuẩn bị (prepare actions)
    STM32-->>Runner: ACK

    Note over Runner,STM32: 3. Từng bước kích thích & đo (apply -> wait -> measure)
    Runner->>STM32: FC06/FC16: Mở các rơ-le phải nhả (nếu bước vừa nhả vừa đóng)
    STM32-->>Runner: ACK
    Note right of Runner: Chờ break_ms kể từ ACK (ngắt trước đóng sau)
    Runner->>STM32: FC06/FC16: Ghi phần còn lại khác ảnh DO đã ACK (bench_apply)
    STM32-->>Runner: ACK
    Note right of Runner: Chờ ổn định tín hiệu (wait_ms; ×N chỉ trong mô phỏng)
    loop Cho mỗi nhóm kênh MUX cần đo (bench_measure)
        Runner->>STM32: FC06: Ghi MUX của bo cần đo (MUX…MUX4, DO 11–14) = số kênh (byte thấp MUX1, byte cao MUX2); MUX khác về kênh 31
        STM32-->>Runner: ACK
        Note right of Runner: Chờ đủ di_update_ms + mux_settle_ms kể từ ACK ghi cuối
        Runner->>STM32: FC03: Đọc DI 1..N
        STM32-->>Runner: N word -> word × scale + offset -> so nominal ± tolerance
    end

    Note over Runner,STM32: 4. Kết thúc / Dừng bài (bench_finish)
    Runner->>STM32: FC06/FC16: Ghi cleanup -> safe_state (ngắt nguồn/rơ-le an toàn)
    STM32-->>Runner: ACK
```

Tóm tắt trình tự:
```text
Kết nối mô phỏng → mở COM ảo → FC03 (không ghi gì)
prepare          → FC03 → ghi safe_state đầy đủ (Mode=1, Plan=2 trước; mọi
                   nguồn/định tuyến/MUX/DAC tắt) → ghi trình tự chuẩn bị
apply (mỗi bước) → chỉ ghi các word khác ảnh DO đã ACK (cộng dồn trong bài);
                   nếu vừa nhả vừa đóng rơ-le: ghi nhả → chờ break_ms → ghi đóng
chờ ổn định      → wait_ms (×N chỉ trong mô phỏng)
measure          → mỗi nhóm tín hiệu đo: ghi MUX = số kênh → chờ tới khi đủ
                   di_update_ms + mux_settle_ms kể từ ACK ghi cuối
                   → FC03 → word × scale → so nominal ± tolerance
                   tín hiệu "manual": hỏi người vận hành (đầu ra vẫn giữ nguyên);
                   manual ask=False / mô-đun không gắn: không đọc, lấy danh định
finish           → cleanup → safe_state (dừng tay cũng đi qua bước này)
```

- **Ánh xạ `Stm32IoMap`** dựng từ `hardware.stm32_io` mà `hardware.py` của giá thử sinh ra. Ý nghĩa các kiểu output (rơ-le `bit`, chân matrix `pin`) và input (`adc`, `meter`, `meter_link`, `link`, `manual`): [06 Cấu hình](06_CAU_HINH_PROFILE.md#hardwarepy); phân bổ A45: [09 Phân bổ A45](09_PHAN_BO_DAU_DAY_A45.md); thao tác trong code: mục 5.
- **Ngắt trước đóng sau** (`break_ms`): khi một bước vừa nhả vừa đóng rơ-le (đổi nguồn trên một chân, đất → DAC), bộ chạy bài ghi phần nhả trước, chờ `break_ms` kể từ ACK để vòng lặp CPU đã thực thi, rồi mới ghi phần đóng. DAC chuyển sang chân khác (`dac_mux`): về kênh nghỉ trước, chờ, rồi chọn kênh mới. **Liên động** `interlocks` bị từ chối ngay khi tính ảnh DO.
- **Rơ-le chọn** (`selectors`, A45 `('ac_36v', 'ac_on')`): rơ-le chọn mức chỉ đổi khi rơ-le đóng cắt đang hở. Ví dụ 36 V → 22 V (`Power` 0x07E0 → 0x0540): ghi 0x02A0 (cắt 3 pha, giữ chọn) → chờ `selector_break_ms` (A45 500 ms; lần chuyển có thêm rơ-le khác: `break_ms`, `Stm32IoMap.break_wait`) → 0x0000 (đổi chọn) → chờ → 0x0540 (đóng lại). Bật từ tắt: 0x02A0 → chờ → 0x07E0.
- **Nguồn cần bật kèm** (`Source.enable`): chân nối nguồn xung/5 V logic khi bộ tạo xung (`DataO4`) hoặc `DOUT` bit 5 chưa bật → lỗi khi tính ảnh DO, không gửi gì.
- **Giới hạn vùng ghi**: Bộ chạy bài chỉ được phép ghi các thanh ghi `bench_writable` của bản đồ CPU (`Mode`, `Plan`, `Block`, `Cabinet`, `Status`, `DisplayOut`, `DAC_val`, `DOUT`, `SW01`, `SW02`, `MUX`…`MUX4`, `Power`, `DataO4`, `DataO5`, `Matrix0`…`Matrix4_1`; [02 Giao thức](02_GIAO_THUC_MODBUS.md) mục 3.1). **Không bao giờ** tự ghi `DataO1`/`DataO2` (encoder tự xóa), `DataO3` (SSI), `CDT`, `DataT…` hoặc index `0`. Bit mà firmware tự bật ở chế độ HMI (`hmi_forced_bits`) không được gán cho output nào.
- **Lưu vết và đánh giá**: Biên nhận ACK được lưu vào `attempt.transactions` với ghi chú *"chưa xác nhận đầu ra vật lý"*. Kết luận `PASS`/`FAIL` chỉ đến từ số đo `FC03` hợp lệ sau thời gian chờ ổn định, hoặc số người vận hành nhập. Check có `absolute: true` so `|giá trị|` với `nominal ± tolerance`.
- **Xử lý lỗi giữa chừng**: Lỗi hoặc timeout ở bất kỳ bước nào → bài đo nhận trạng thái `ERROR`; các thanh ghi đang ghi trong `bench_image` coi là **chưa biết**; không tự gửi lại, không tự ghi `safe_state` đè lên sau khi kênh truyền đã lỗi.
- **Bài nguồn hỏng thì dừng lượt** (`stop_on_fail` ở P01/P02): bài FAIL → cleanup về `safe_state` như thường, rồi bỏ các bài còn lại (dòng sai thường là chập/hỏng).
- **Ràng buộc 1 kênh DAC**: hai chân cần hai mức khác nhau trên cùng `DAC_val` bị từ chối ngay; với `dac_mux`, DAC chỉ nối một chân tại một thời điểm.
- **Mục `unsupported`** (một bo matrix, một input…) → bài kiểm tra chuyển sang `BLOCKED` trước khi gửi bất kỳ lệnh nào xuống STM32.
- **Tạm dừng (`Pause`)**: Chuỗi giao dịch đang chạy được thay bằng `finish` (giao dịch đang ở trên đường dây vẫn hoàn tất trước) → đưa đầu ra về `safe_state`; lần thử hiện tại ghi nhận `PAUSED`; khi bấm **Tiếp tục**, bài đó chạy lại từ bước `prepare`. Trong lúc đang tạm dừng không gửi gì xuống MCU. Tạm dừng/dừng khi đang chờ nhập tay thì hộp thoại đóng, câu trả lời muộn bị bỏ qua.
- CPU không có cờ sẵn sàng/bảo vệ của khối: trên giao diện, `"Sẵn sàng"` = phản hồi `FC03` hợp lệ; `"Bảo vệ"` hiển thị `"Chưa biết"`. Khối trạng thái `BoardErr`/`ModeEcho`/`BootId` được kiểm ở mỗi lần đọc của bộ chạy bài.
- **Thời gian chờ DI** (`stm32_io.di_update_ms`, A45: 1500 ms khi mới cắm CPU): ACK chỉ cho biết MCU đã chép lệnh vào mảng. Số đo chỉ phản ánh lệnh mới sau tối đa ~2 vòng lặp CPU ([04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 2). Đo chu kỳ vòng lặp trên mạch thật bằng `LoopCnt` rồi chỉnh.
- **Chạy trên mạch thật**: cùng đường code (`Device` → `SerialConnection`), chỉ khác client Modbus. Điều kiện mở (tự kiểm tra ngay; bài đo cần `verified` + xác nhận; bài có mô-đun đo cần COM đo đã mở): [05 Vận hành](05_VAN_HANH_GIAO_DIEN.md) mục 3.
- **Mô-đun đo RS485** (input `meter`): sau các nhóm MUX, `bench_measure` thêm `('after_ack', di_update_ms + settle_ms)` rồi thao tác `meter`: đọc lần lượt từng địa chỉ (FC03, 1 thanh ghi) trên COM đo, `rounds` vòng lấy trung bình, hoặc lặp trong `window_ms` rồi lấy `max`/`min`/`mean`. Bước chỉ có mô-đun thêm một FC03 CPU ở cuối để kiểm `BootId`/`ModeEcho`.

## 5. Bộ tuần tự của bộ chạy bài: các loại thao tác

`Device.bench_*` không gửi ngay. Chúng dựng một **danh sách thao tác** (`deque`), rồi `_bench_step()` `device.py:247` lấy từng thao tác ra chạy:

| Thao tác | Ý nghĩa | Ai tạo |
|---|---|---|
| `('read', [sid…])` | FC03 cả mảng DI, rồi giải mã các tín hiệu trong danh sách | `bench_connect`, `bench_prepare`, `bench_measure` |
| `('image', ảnh_đích, full)` | Đưa DO tới `ảnh_đích`. Khi chạy, nó **nở ra** thành các `write` (và `after_ack` nếu phải ngắt trước rồi mới đóng). `full=True`: không biết trạng thái cũ, ghi lại mọi thanh ghi. | `bench_prepare`, `bench_apply`, `bench_finish` |
| `('mux', thanh_ghi, word)` | Chọn kênh trên một RLMUX, các MUX khác về kênh nghỉ (`Stm32IoMap.mux_select`, nở thành `image`) | `bench_measure` |
| `('write', address, words)` | Một giao dịch FC06/FC16 | sinh ra từ `image` |
| `('after_ack', ms)` | Chờ tới khi đã qua `ms` kể từ ACK ghi cuối | `image` (giữa hai pha), `bench_measure` (`di_update_ms + mux_settle_ms`) |
| `('wait', ms)` | Chờ cố định | dự phòng |
| `('meter', [sid…], {rounds, window_ms, reduce})` | Đọc mô-đun RS485 trên COM đo (`_meter_next`): mỗi lần một địa chỉ, giữ thao tác trong hàng đợi tới khi đủ `rounds` vòng (hoặc hết `window_ms`), rồi gộp mẫu. Có `meter_link`: đọc mọi địa chỉ một lần, = 1 khi tất cả trả lời | `bench_measure` |

Cách một `image` nở ra (trong `_bench_step`):

```python
previous = None if full else self.bench_image
for index, image in enumerate(io.phases(previous, target)):   # [ảnh_nhả, ảnh_đích] hoặc [ảnh_đích]
    if index:
        expanded.append(('after_ack', wait))                  # wait = io.break_wait(cũ, mới): ngắt trước, chờ CPU chạy xong, rồi đóng
    expanded += [('write', addr, words) for addr, words in io.writes(previous, image)]
    previous = image
```

- `Stm32IoMap.writes(old, new)` `protocol.py:261`: chỉ lấy các word **khác** `old` và gộp các địa chỉ liền nhau thành một khung FC16.
- `Stm32IoMap.phases(old, new)`: nếu bước này vừa nhả vừa đóng rơ-le (hoặc chuyển DAC sang chân khác) thì tách thành hai pha `[ảnh_nhả, ảnh_đích]`; nếu rơ-le chọn (`selectors`) đổi thì ba pha `[cắt, đổi chọn, đích]`.

Kết quả `bench_completed` của mọi chuỗi: `{values, raw, timestamp, writes, reads, simulation}`. `raw` (thêm 2026-12-14) là mã thô: word DI của mỗi tín hiệu `adc` (trước khi nhân `scale`), danh sách word đọc được của mỗi mô-đun đo; dùng để hiển thị ở trang Kiểm tra kênh và cửa sổ Chạy từng bước, không dùng đánh giá.

**Cùng bộ tuần tự, tên thao tác khác** (tham số `operation` của `bench_prepare/apply/measure`, có sẵn ở `bench_finish`): trang Kiểm tra kênh gọi `check_start` (= `bench_prepare([], keep_hold=False)`: FC03, an toàn toàn bộ, Mode=1 trước), `check_set` (= `bench_apply`), `check_read` (= `bench_measure([sid], meter={'rounds': 1})`), `check_safe`/`check_end` (= `bench_finish(full=True)`). `_check_status` kiểm `ModeEcho` cho cả `measure` và `check_read`. `_meter_targets` lấy địa chỉ từ `inputs[sid]['address']`, nên đọc theo tên được cả mô-đun `installed=False` (bộ chạy bài không bao giờ đưa chúng vào; `meter_link` vẫn chỉ đọc mô-đun đã lắp). Giả lập `MeterRtuBus` trả lời mọi mô-đun đã khai báo. Chạy từng bước không thêm thao tác mới: `step_hold` chỉ là phase chờ trong `Backend`, "Đo lại" gọi lại `_measure_stm32`.

## 6. Ví dụ trọn vẹn: một bước đo

Ví dụ dùng đúng profile A45 hiện tại: một bước có action `{"signal": "dc_27v", "value": 1}` (rơ-le +27 V = `Power` bit 1 = RL2, DO index 15), rồi đo `xp1_50` (RLMUX 2, cây MUX1 kênh 10 → `ADC0_val`, hệ số 0,01).

```
Backend._issue('apply') → _issue_stm32('apply'):
  Device.bench_apply(token, actions)                         device.py:195
    io.apply(bench_image, actions)  → ảnh đích: {…, 15: 0x0002, …}
    deque = [('image', đích, False)]
  _bench_step → nở: [('write', 15, [2])]  (io.writes chỉ lấy word đổi; 1 word → FC06; 1 pha vì chỉ đóng)
    _request_stm32('write', 11, sim, 15, [2], owner='bench')
      SerialConnection.write_registers → TX 0B 06 00 0F 00 02 CRC
      … RX 0B 06 00 0F 00 02 CRC (echo) → _write_done → write_finished
    _stm32_received → _bench_result: bench_image[15] = 2, _last_write_ack = now → _bench_step
  hết thao tác → bench_completed('apply', token, {...}, '')
Backend._bench_completed → phase 'apply_confirm', confirmed = token
_tick → settling (chờ wait_ms của bước) → sampling → _measure_stm32()
  Device.bench_measure(token2, ['xp1_50'])                   device.py:202
    io.groups → [(('MUX2', 0x1F0A), ['xp1_50'])]  (byte thấp = kênh 10 của cây MUX1, byte cao = 31 = cây MUX2 nghỉ)
    deque = [('mux', 'MUX2', 0x1F0A), ('after_ack', di_update_ms + mux_settle_ms), ('read', ['xp1_50'])]
  _bench_step: mux → image (MUX của DAC giữ nguyên) → write DO 12 = 0x1F0A (FC06) → ACK
               after_ack → QTimer chờ → read → FC03 53 word → _check_status
  _bench_result: words = [0] + values
                 values['xp1_50'] = io.decode(words, 'xp1_50') = int16(words[ADC0_val]) × 0.01
  bench_completed('measure') → Backend._store_bench_samples → samples['xp1_50'] = Sample(…)
_tick (sampling): mọi mẫu đã mới → _evaluate_step → evaluate() → PASS/FAIL
```

## 7. COM ảo: phía "bên kia dây"

```
SerialConnection.read_registers/write_registers
  → VirtualRtuClient.sendReadRequest / sendWriteRequest      virtual_port.py:144
      → _send(): request = rtu_adu(slave, pdu)  (byte RTU thật, có CRC)
         QTimer: thời gian truyền = số byte × 10/115200 s + 1,75 ms
  → _arrive(): VirtualLine.fault() (timeout / rút cáp theo kịch bản)
      → Stm32RtuSlave.handle(request_bytes)                 simulator.py:186
          split_rtu_adu (kiểm CRC) → FC03: Stm32Simulator.read_holding
                                   → FC06/16: Stm32Simulator.write (vào mod_buf_to_write)
          → byte phản hồi (hoặc None = im lặng)
  → _deliver(): parse byte như Qt (CRC, slave, FC, exception) → reply._finish → reply.finished
```

`Stm32Simulator` mô phỏng vòng lặp CPU (`loop_ms`): lệnh ghi chỉ có hiệu lực ở đầu vòng sau, DI phản ánh vòng đã chạy xong. Số đo lấy theo kích thích đọc ngược từ DO (`io_map.inverse`) và bảng `mock.yaml → stm32_cases`.

### Hành vi của CPU giả lập

- **Cùng một đường code**: chế độ mô phỏng dùng một `SerialConnection` thứ hai, giống hệt của COM thật, chỉ thay client Qt bằng `VirtualRtuClient`. Mọi kiểm tra phía PC (slave/địa chỉ/số lượng, ACK FC06/FC16 qua `rawResult()`, exception, timeout → đóng COM) đều chạy như khi nối mạch.
- **Khung byte thật**: ADU `slave + PDU + CRC16`, tính theo thời gian truyền 115200 baud (10 bit/ký tự, T3.5, 1 ms `eMBPoll`). Phản hồi được tách lại như client Qt: sai CRC/slave/FC thì bỏ, chờ timeout.
- **`Stm32RtuSlave`** xử lý khung như FreeModbus của CPU:
  - sai CRC, khác slave ID hoặc broadcast: im lặng;
  - FC03 đọc `mod_buf_to_read`; FC06/FC16 ghi `mod_buf_to_write` (ghi được cả index 0);
  - exception 03 khi sai số lượng/độ dài; 01 với FC khác.
  - **Khác firmware có chủ đích**: COM ảo trả exception 02 khi vượt bản đồ (54 DI / 40 DO), còn firmware thật nhận tới index 63 (mảng 64 word, phần dư không dùng; [04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 6). Mục đích là bắt lỗi phía PC.
  - FC17 không mô phỏng vì PC không dùng.
- **Vòng lặp chính CPU** (`mock.yaml` → `stm32_timing.loop_ms`, đang giả định 50 ms; mạch A45 ước tính ≈ 60–70 ms, [04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 2):
  - lệnh ghi được ACK ngay, nhưng chỉ có hiệu lực ở đầu vòng lặp kế tiếp;
  - FC03 trả bản DI chép ở vòng lặp đã chạy xong gần nhất;
  - đọc quá sớm sau khi đổi MUX hoặc kích thích sẽ nhận kênh cũ và bài FAIL, giống mạch thật.
- Hai vùng nhớ độc lập; `Mode` ở DI luôn 0; `DataO1`/`DataO2` tự xóa khi `Mode = 1` (như firmware).
- Khối trạng thái: `LoopCnt` tăng theo vòng lặp (hoặc theo lần đọc khi `loop_ms = 0`), `ModeEcho` = `Mode` đang thực thi, `BootId` ngẫu nhiên mỗi lần tạo simulator; test đặt `board_error` để giả lập bo vắng. DI 13–19 dự phòng, luôn 0.
- Mô-đun đo RS485 (COM ảo thứ hai, `MeterRtuBus`): mỗi địa chỉ `Meter` trả lời FC03 đúng thanh ghi bằng giá trị
  `stm32_cases` theo kích thích CPU giả lập đang thực thi; thanh ghi khác → exception 02, FC khác → 01, địa chỉ lạ
  hoặc trong `silent` → im lặng (timeout).
- `MUX` không chọn kênh đo nào (ví dụ kênh an toàn 31): các thanh ghi đo trả giá trị cố định (phục vụ màn hình chẩn đoán).
- Khi bộ chạy bài chọn kênh `MUX`:
  - ADC trả phản hồi demo từ `mock.yaml` → `stm32_cases`, dựa trên **kích thích đọc ngược từ ảnh DO đang thực thi** (`Stm32IoMap.inverse()`);
  - `Mode ≠ 1` thì coi như không có kích thích;
  - sai bit hoặc sai đầu vào matrix → ADC trả 0 → FAIL; một chân bị đóng hai nguồn cùng lúc (chập) cũng không khớp case nào;
  - mức DAC khớp case trong phạm vi nửa bước DAC (lượng tử);
  - `after_ms` mô phỏng đáp ứng theo thời gian.
- **Kịch bản lỗi** được tạo **trên đường truyền** (`VirtualLine`), nên ứng dụng thấy chúng như với COM thật:
  - `slow`: trả lời trễ thêm 320 ms;
  - `timeout` (khi apply) và `stop_timeout` (khi finish): slave im lặng → timeout → đóng COM ảo, phải kết nối lại;
  - `disconnect` (khi đo): mất cổng, như rút cáp;
  - `fail`: lệch một số đo.

  `stale`/`protection` không áp dụng.
- **Không mô phỏng**: tín hiệu điện, các khung trên USART1 tới bo con (lỗi bo con chỉ giả lập qua `BoardErr`), HMI mode, jitter vòng lặp, dạng sóng encoder, race xóa `RevData`.

## 8. Mã hóa / giải mã: các hàm thuần trong `protocol.py`

| Hàm | Làm gì |
|---|---|
| `register_words(values)` | Kiểm mỗi giá trị là int 0–65535 |
| `encode_int16` / `decode_int16` | Số có dấu ↔ word (ADC, DAC_val) |
| `stm32_write_words(address, values, limit)` | Kiểm vùng ghi 1…limit−1 (index 0 dành riêng) |
| `make_read_unit(slave, fc, address, count)` | Tạo `QModbusDataUnit` có kiểm giới hạn |
| `rtu_request_pdu(fc, address, values, count)` | Dựng PDU FC03/04/06/16 |
| `rtu_adu(slave, pdu)` / `split_rtu_adu(raw)` | Thêm / tách slave + CRC16 |
| `crc16_modbus(data)` | CRC Modbus (đa thức 0xA001, khởi tạo 0xFFFF) |
| `validate_write_ack(response, address, values)` | Kiểm echo của FC06/FC16 |
| `decode_stm32(words, cpu_map)` | Giải mã cả mảng DI để hiển thị |
| `Stm32IoMap.apply / writes / phases` | Tín hiệu → ảnh DO → danh sách lệnh ghi |
| `Stm32IoMap.groups / mux_word / decode` | Tín hiệu đo → nhóm theo kênh MUX → giá trị vật lý |
| `Stm32IoMap.meters / meter_addresses / meter_value` | Tín hiệu đo từ mô-đun RS485 → địa chỉ → giá trị vật lý |

Các hàm này không có I/O nên test được độc lập. Muốn hiểu một ánh xạ, gọi thử chúng trong Python với profile thật (xem mục 13).

## 9. Hằng số thời gian liên quan

| Hằng số | Ở đâu | Ý nghĩa |
|---|---|---|
| `TRANSACTION_TIMEOUT_MS = 1000` | `common/testing.py` | Timeout Qt cho COM ảo; COM thật lấy `timeout_ms` trong Chi tiết kết nối |
| `timeout_ms + 1000` | `SerialConnection.deadline` | Chốt chặn nếu Qt không báo xong |
| `OPERATION_TIMEOUT_MS = 2500` + `Device._plan_seconds()` | `Backend.deadline` | Hạn của mỗi chuỗi trong máy trạng thái: 0,5 s/giao dịch (`TRANSACTION_BUDGET_S`) + các lần chờ đã lên kế hoạch (`di_update_ms`, `mux_settle_ms`, `break_ms`, `window_ms` + số lần đọc × (`meter_bus.timeout_ms` + 0,5 s) của mô-đun RS485), nên tăng thời gian chờ trong `hardware.py` không làm quá hạn |
| `break_ms` | `hardware.py` | Chờ giữa pha nhả và pha đóng rơ-le |
| `di_update_ms + mux_settle_ms` | `hardware.py` | Chờ từ ACK ghi cuối tới khi đọc DI |

## 10. Log có sẵn

1. **Khung RTU gần nhất trên giao diện:** hộp thoại Hai mảng STM32 (Chi tiết kết nối), dòng "Khung RTU gần nhất".
   - Chỉ giữ cặp TX/RX **cuối cùng** của mỗi nguồn (COM thật, COM ảo), gồm cả khung của bộ chạy bài; không có nhật ký nhiều dòng (trang Test Modbus có nhật ký đã gỡ 2026-11-25).
   - Nguồn dữ liệu: `SerialConnection.frame_logged` → `Backend._frame_logged()` → `backend.stm32.frames[simulation]` (`TX`/`RX` = cặp hoàn chỉnh gần nhất; khung TX đang chờ nằm ở `pending` tới khi có RX).
   - **Lưu ý:** khung được **dựng lại** từ PDU và CRC tính lại, không phải byte thô trên dây. Timeout không có dòng RX. Khung có CRC sai bị Qt bỏ nên không hiện. Muốn nhật ký đầy đủ: mục 11, 12.
2. **Phiên JSON:** mỗi attempt có `transactions` (word đã ghi, thời điểm) và `measurements` (giá trị, chất lượng, lý do).

## 11. Xem byte thô thật trên COM (Qt logging)

`QModbusRtuSerialClient` có log nội bộ theo category `qt.modbus` và `qt.modbus.lowlevel`. Bật trước khi chạy:

```powershell
$env:QT_LOGGING_RULES = "qt.modbus*=true"
conda run -n qt_env python main.py
```

Log Qt in ra stderr của console. Nó chỉ có với **COM thật**, vì COM ảo không dùng client của Qt. Tên và định dạng dòng log tùy bản Qt; mục này chưa được kiểm trên mạch thật. Muốn gom log Qt vào cùng file với log Python, dùng `qInstallMessageHandler` (xem mục 12).

Với nhiễu, sai baud hay sai dây, cách chắc chắn nhất vẫn là một bộ chuyển USB-RS485 thứ hai cắm song song, chỉ nghe, mở bằng phần mềm terminal.

## 12. Thêm log bằng Python `logging` (đề xuất, chưa có trong mã)

Project hiện chưa dùng `logging`. Cách thêm ít xâm lấn nhất:

**Bước 1: cấu hình một lần trong `main.py`**, trước `QApplication`:

```python
import logging
from pathlib import Path
from PySide6.QtCore import qInstallMessageHandler

Path('logs').mkdir(exist_ok=True)
logging.basicConfig(
    filename='logs/modbus.log', level=logging.DEBUG, encoding='utf-8',
    format='%(asctime)s.%(msecs)03d %(name)-12s %(message)s', datefmt='%H:%M:%S')

def _qt_to_logging(mode, context, message):          # gom log Qt (mục 11) vào cùng file
    logging.getLogger(f'qt.{context.category}').debug(message)
qInstallMessageHandler(_qt_to_logging)
```

Thêm `logs/` vào `.gitignore` và dọn file log theo quy tắc trong AGENTS.md.

**Bước 2: đặt log ở các điểm then chốt.** Mỗi điểm một dòng `log.debug(...)`, với `log = logging.getLogger('modbus.xxx')` ở đầu file:

| Muốn thấy | Đặt log ở | Nội dung nên ghi |
|---|---|---|
| Mọi khung TX/RX (một chỗ cho cả hai cổng) | `Backend._frame_logged()` `backend.py:434` | `'SIM' if simulation else 'REAL'`, `direction`, `raw.hex(' ')` |
| Ai gửi, vì sao | `Device._request_stm32()` `device.py:136` | `owner`, `operation`, `slave`, `address`, `values`, `self._bench['operation']` nếu có |
| Kết quả từng giao dịch, kể cả lỗi | `Device._stm32_received()` `device.py:159` | `operation`, `error`, độ dài `result['values']` |
| Chuỗi thao tác bộ chạy bài | `Device._bench_step()` `device.py:247`, ngay sau `op = seq['ops'].popleft()` | `seq['operation']`, `op`. Thấy rõ `after_ack`, `image` nở ra thế nào |
| Ảnh DO sau mỗi ACK | `Device._bench_result()` nhánh ghi | `{hex(k): hex(v) for k, v in self.bench_image.items()}` |
| Giá trị giải mã | `Device._bench_result()` nhánh đọc, sau `io_map.decode` | `sid`, word thô, giá trị vật lý |
| Lỗi đóng cổng | `SerialConnection._fail()` `communication.py:385` | `detail`, `self._request` |
| Chuyển phase | `Backend._tick()` hoặc mỗi chỗ gán `self.phase` | phase cũ → mới, `test['id']`, `step_index` |
| Phía CPU giả lập nhận gì | `Stm32RtuSlave.handle()` `simulator.py:186` | `raw.hex(' ')` vào, byte trả ra |

Ví dụ một điểm log:

```python
# src/device.py
import logging
log = logging.getLogger('modbus.device')
...
def _request_stm32(self, operation, slave, simulation, address=1, values=None, owner='diag'):
    ...
    log.debug('%s %s %s slave=%d addr=%s values=%s stage=%s', 'SIM' if simulation else 'REAL',
              owner, operation, slave, address, values, self._bench and self._bench['operation'])
```

Ghi log dùng `%s` lazy như trên để không tốn chi phí khi tắt mức DEBUG. Không log trong vòng lặp `_tick` 50 ms trừ khi phase đổi, nếu không file log sẽ phình rất nhanh.

## 13. Debug không cần giao diện: script nhỏ

Script dưới đây đã được chạy thử trên COM ảo (2026-12-06). Nó ghi Mode=1 rồi đọc mảng DI và in khung TX/RX:

```python
"""Ghi Mode=1 rồi đọc DI của CPU giả lập qua COM ảo, in khung TX/RX."""
import sys
from PySide6.QtCore import QCoreApplication
from src.common.profiles import load_profile
from src.device import Device

app = QCoreApplication(sys.argv)
dev = Device(load_profile())
cpu = dev.io_map.slave                       # 11 với profile A45
link = dev.virtual_connection                # đổi thành dev.serial_connection cho COM thật
link.frame_logged.connect(lambda d, raw: print(d, bytes(raw).hex(' ').upper()))

def completed(operation, result, error):
    if error:
        print(operation, 'LỖI:', error)
        app.quit()
    elif operation == 'write':
        print('ACK ghi', result['address'], result['values'])
        dev.read_stm32(cpu, simulation=True)        # bước 2: FC03
    else:
        print('DI[1..12] =', result['values'][:12])
        app.quit()

dev.stm32_completed.connect(completed)
dev.write_stm32(dev.cpu_map.write_index('Mode'), [1], cpu, simulation=True)   # bước 1: FC06
app.exec()
```

Chạy (lưu script ngoài project, ví dụ `D:\tmp\probe.py`):

```powershell
$env:PYTHONPATH = "."; $env:PYTHONIOENCODING = "utf-8"
conda run -n qt_env python -B D:\tmp\probe.py
```

Kết quả thực tế:

```
TX 0B 06 00 01 00 01 19 60          ← slave 11, FC06, địa chỉ 1 (Mode), giá trị 1, CRC
RX 0B 06 00 01 00 01 19 60          ← ACK = echo
ACK ghi 1 [1]
TX 0B 03 00 01 00 35 D4 B7          ← FC03, từ địa chỉ 1, 0x35 = 53 word
RX 0B 03 6A 00 00 …                 ← 0x6A = 106 byte dữ liệu (cả khung 111 byte)
DI[1..12] = [0, 0, 0, 0, 0, 0, 1234, 64969, 2400, 1200, 330, 16854]
```

Để dùng script với COM thật:

1. Gọi `dev.open_serial(SerialSettings('rtu', 'COM5', 115200))`.
2. Chờ `dev.serial_connection.status_changed` báo `'open'`, rồi mới gửi.
3. Đổi `simulation=False`.

Hỏi trước khi chạy với mạch thật: lệnh ghi sẽ thực sự đóng/ngắt rơ-le.

Thử nhanh ánh xạ, không I/O:

```python
from src.common.profiles import load_profile
from src.device import Device          # hoặc dựng Stm32IoMap trực tiếp
io = Device(load_profile()).io_map
img = io.apply(io.safe_image(), [{'signal': 'dc_27v', 'value': 1}])
print(io.writes(io.safe_image(), img))       # [(15, [2])]: ghi Power (DO 15) = bit 1 (RL2)
print(len(io.phases(io.safe_image(), img)))  # 1 pha (chỉ đóng, không cần ngắt trước)
print(io.groups(['xp1_50']))                 # [(('MUX2', 7946), ['xp1_50'])]: MUX2 = 0x1F0A
```

Kết quả trên là output thật với profile A45 (chạy lại 2026-12-13). In cả kế hoạch thanh ghi của một bài: `python -m tests.trace_bench_plan P04` (mục 17). Tên tín hiệu là danh mục `Profile.signals` (tự sinh từ `hardware.py`). Giá trị action phải khớp `on_value` của rơ-le / mức nguồn của bo matrix; giá trị khác bị `apply()` từ chối.

Ngoài ra, chọn kịch bản lỗi (timeout, disconnect, slow…) ở trang Kiểm tra để xem phần mềm phản ứng với lỗi đường truyền trên COM ảo. Mỗi file trong `tests/` cũng là ví dụ gọi trực tiếp các hàm trên.

## 14. Tùy biến khung truyền nhận

### 14.1. Đổi vùng đọc (địa chỉ / số lượng / FC04)

Hiện mọi lần đọc là FC03, từ địa chỉ 1, số lượng `read_count - 1`. Giá trị này cố định trong `Device._request_stm32()` (`link.read_registers(slave, 3, 1, count)`). Muốn đọc vùng khác:

1. Thêm tham số `function`, `address`, `count` vào `_request_stm32`, `read_stm32`, và lưu chúng trong `self._stm32_request`.
2. Sửa các nơi kiểm "đủ mảng DI", vì chúng đang ép `address == 1` và đủ độ dài:
   - `Device._bench_result()`;
   - `Backend._stm32_completed()`.
3. `SerialConnection.read_registers()` đã hỗ trợ sẵn FC03/FC04, địa chỉ và số lượng tùy ý.
4. Phía giả lập: `Stm32RtuSlave.handle()` chỉ trả FC03 (các FC khác trả exception 01). Thêm nhánh `function == 4` nếu dùng FC04.

### 14.2. Đổi cách ghi (luôn FC16, gom nhiều thanh ghi…)

- Qt tự chọn FC06 cho 1 word, FC16 cho nhiều word. Muốn **luôn FC16** cho cả 1 word thì dùng request thô (mục 14.3) với FC 0x10.
- Muốn gom hay tách khung: sửa `Stm32IoMap.writes()`. Hàm này quyết định các địa chỉ liền nhau được gộp thành một khung. Nhớ giữ giới hạn 123 word mỗi khung của chuẩn Modbus, đồng thời không vượt kích thước mảng DO của firmware (xem [02 Giao thức](02_GIAO_THUC_MODBUS.md) mục 3.1, [04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 6).

### 14.3. Thêm mã hàm mới (FC17, FC23, khung tự định nghĩa)

`QModbusClient` có `sendRawRequest(QModbusRequest, server)` để gửi PDU tùy ý. Khung sườn gợi ý:

```python
# src/communication.py — trong SerialConnection
from PySide6.QtSerialBus import QModbusRequest, QModbusPdu
from PySide6.QtCore import QByteArray

raw_finished = Signal(object, str)        # (dict | None, lỗi)

def raw_request(self, slave, function, data: bytes):
    if self.state != 'open' or not self.client:
        raise ValueError('Hãy mở kết nối Modbus RTU trước.')
    if self.reply is not None:
        raise ValueError('Đang chờ phản hồi giao dịch trước.')
    client = self.client
    self._request = dict(slave=slave, function=function, data=data)
    request = QModbusRequest(QModbusPdu.FunctionCode(function), QByteArray(data))
    reply = client.sendRawRequest(request, slave)
    if reply is None:
        self._request = None
        self.raw_finished.emit(None, client.errorString())
        return
    self.reply = reply
    self.frame_logged.emit('TX', rtu_adu(slave, bytes([function]) + data))
    reply.finished.connect(lambda: self._raw_done(client, reply))
    self.deadline.start(self.settings.timeout_ms + 1000)

def _raw_done(self, client, reply):
    if self.client is not client or self.reply is not reply:
        return
    self.deadline.stop()
    request, self._request, self.reply = self._request, None, None
    error = reply.error()
    raw = reply.rawResult()
    if error == QModbusDevice.NoError:
        pdu = bytes([raw.functionCode().value]) + bytes(raw.data())
        self.frame_logged.emit('RX', rtu_adu(request['slave'], pdu))
        result, message = dict(request, response=pdu, timestamp=time.monotonic()), ''
    else:
        result, message = None, reply.errorString()
    reply.deleteLater()
    if error in (QModbusDevice.TimeoutError, QModbusDevice.InvalidResponseError):
        self._fail(message + ' Đã đóng COM.')     # giữ quy tắc: phản hồi mơ hồ → đóng cổng
    self.raw_finished.emit(result, message)
```

Đây là khung sườn chưa chạy thử. Khi dùng phải làm thêm bốn việc:

1. **Qt phải biết độ dài phản hồi** của mã hàm lạ, nếu không nó sẽ không biết khi nào khung kết thúc. Với FC chuẩn (17, 23…) Qt đã biết. Với FC tự định nghĩa, xem `QModbusResponse.registerDataSizeCalculator` trong tài liệu Qt.
2. **COM ảo:** thêm `sendRawRequest` vào `VirtualRtuClient` (dựng `rtu_adu(server, bytes([fc]) + data)` rồi đi qua `_send`). Thêm nhánh mã hàm đó vào `Stm32RtuSlave.handle()`. Nếu không, mô phỏng và COM thật sẽ khác đường code.
3. **Device:** thêm `operation='raw'` trong `_request_stm32`, nối `raw_finished` của cả hai cổng vào `_stm32_received` như `read_finished`/`write_finished`.
4. **Firmware CPU** phải hỗ trợ mã hàm đó. Các mã CPU đang nhận được phân tích ở [04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 6; mã không hỗ trợ sẽ nhận exception 01.

### 14.4. Tự kiểm soát từng byte (bỏ Qt Modbus)

`SerialConnection` chỉ còn client Qt Modbus RTU (đường UART/khung A45 v1 cũ đã gỡ 2026-12-10). Có thể dựng một client RTU riêng trên `QSerialPort` thô, truyền vào `SerialConnection(rtu_factory=...)` như `VirtualRtuClient`:

- gửi `rtu_adu(slave, pdu)`;
- gom byte nhận, nhận diện hết khung bằng khoảng lặng T3.5 (khoảng 1,75 ms ở 115200 baud) hoặc bằng độ dài dự kiến theo mã hàm;
- kiểm bằng `split_rtu_adu()`.

Cách này cho log byte thô thật, kể cả khung CRC sai, nhưng phải tự xử lý timeout và khoảng lặng. Chỉ nên làm khi thực sự cần, vì client Qt đã được kiểm chứng.

## 15. Checklist khi sửa phần truyền nhận

- [ ] Vẫn **một giao dịch tại một thời điểm** (`Device._stm32_request`, `SerialConnection.reply`).
- [ ] Không retry; timeout hoặc phản hồi sai thì đóng COM; lệnh ghi lỗi → trạng thái DO "chưa biết", không tự gửi lại.
- [ ] Mọi yêu cầu stm32 đi qua `Backend.check_cpu_slave()`: PC chỉ nói chuyện với CPU slave.
- [ ] ACK chỉ là biên nhận, không phải xác nhận đầu ra.
- [ ] COM ảo và COM thật vẫn đi chung `SerialConnection` / `Device`; nếu thêm tính năng client thì thêm cả vào `VirtualRtuClient` và `Stm32RtuSlave`.
- [ ] Chạy test: `conda run -n qt_env python -B -m unittest discover -s tests`. Các file liên quan nhất:
  - `test_serial_connection.py`
  - `test_virtual_port.py`
  - `test_stm32_modbus.py`
  - `test_stm32_bench.py`
  - `test_real_bench.py`
- [ ] Cập nhật `PROGRESS.md`. Nếu đổi giao thức, cập nhật [02 Giao thức](02_GIAO_THUC_MODBUS.md).

## 16. Kiểm thử

Chạy trong môi trường Conda `qt_env`:

```powershell
conda run -n qt_env python -m tests.preview_stm32                    # giao diện hai mảng, giả lập
conda run -n qt_env python -B -m unittest tests.test_stm32_modbus -v  # chẩn đoán, ACK, timeout
conda run -n qt_env python -B -m unittest tests.test_stm32_bench -v   # ánh xạ, simulator, bộ chạy bài
conda run -n qt_env python -B -m unittest tests.test_virtual_port -v   # COM ảo: CRC, slave FreeModbus, vòng lặp CPU
conda run -n qt_env python -B -m unittest tests.test_real_bench -v    # đường COM thật (qua COM ảo): xác minh, D01, nguồn giữ
conda run -n qt_env python -B -m unittest tests.test_channel_check -v  # trang Kiểm tra kênh, fit_scale
conda run -n qt_env python -B -m unittest tests.test_step_mode -v      # chạy từng bước
conda run -n qt_env python -m tests.preview_main --state channel     # xem trang Kiểm tra kênh (mô phỏng); --state step: cửa sổ từng bước
conda run -n qt_env python -B -m unittest tests.test_serial_connection -v
conda run -n qt_env python -B -m tests.trace_bench_plan P04             # in kế hoạch thanh ghi của bài (mục 17), không I/O
```

Bộ test tự động mặc định không mở cổng COM thật.

## 17. Từ một bài trong tests.yaml tới PASS/FAIL: bản đồ hàm và 4 bài ví dụ

Mục này đi theo đúng một bài: dòng YAML → word thanh ghi ghi xuống CPU → đọc lại từ CPU và mô-đun đo → so với dải chuẩn. Số dòng đúng tại 2026-12-13. Mọi giá trị thanh ghi trong 17.3 do chính phần mềm tính (`tests/trace_bench_plan.py`, mục 17.4), không tính tay.

Bốn file làm bốn việc khác nhau:

| File | Vai trò | Có I/O không |
|---|---|---|
| `src/common/profiles.py` | Đọc `tests.yaml` và `hardware.py`, chuyển thành dữ liệu | Không |
| `src/backend.py` | Điều phối: bài nào, bước nào, chờ bao lâu, PASS/FAIL | Không |
| `src/protocol.py` (`Stm32IoMap`) | Đổi tín hiệu logic sang word thanh ghi và ngược lại | Không |
| `src/device.py` + `src/communication.py` | Gửi/nhận Modbus thật (CPU và mô-đun đo) | Có |

Có hai "đồng hồ" chạy song song:
- `Backend._tick` chạy mỗi 50 ms (`backend.py:138-140`). Nó quyết định bài đang ở giai đoạn nào.
- `Device._bench_step` (`device.py:394`) thực hiện từng giao dịch Modbus, lần lượt từng cái một. Nó được gọi lại khi có ACK/phản hồi hoặc khi hết giờ chờ (`_bench_timer`, `device.py:71-73`).

### 17.1. Nạp cấu hình

Chạy một lần khi mở phần mềm:

| Việc | Hàm |
|---|---|
| Chạy `hardware.py`, lấy `HARDWARE = Bench(...)` | `_read_hardware` `profiles.py:64` |
| Đổi khai báo thành bảng `stm32_io` (outputs, inputs, safe_state…) | `Bench.to_profile_dicts` `hardware_spec.py:385` |
| Đọc `tests.yaml`, ghép `defaults` vào từng bài/bước | `_compile_tests` `profiles.py:144` |
| Đánh số bước S01… | `_step` `profiles.py:113` |
| Đổi `set: {ac_36v: 1}` thành `[{signal: ac_36v, value: 1}]` | `_actions` `profiles.py:94` |
| Đổi `check: [xp1_37, 0.19, 0.05]` thành `{signal, nominal, tolerance, unit}` | `_check` `profiles.py:100` |
| Chạy thử cả các bài trên giấy để bắt lỗi trước khi chạy thật | `_validate_stm32_plan` `profiles.py:514` |
| Dựng ánh xạ tín hiệu ↔ thanh ghi | `Stm32IoMap.__init__` `protocol.py:133` (chân matrix: `_matrix_pins` `protocol.py:180`) |

`hardware.py` quyết định tín hiệu nào đi vào thanh ghi nào:
- `Relay('ac_36v', bits=(5,7,9))` → `ac_36v` là bit 5, 7, 9 của `Power`.
- `Adc(37, 'ADC1_val', mux=2, mux_bank=1, mux_register='MUX2')` → tín hiệu `xp1_37` đọc từ DI `ADC1_val` sau khi chọn kênh 2 ở byte cao của `MUX2`, hệ số ×0,01.
- `DacMux(register='MUX', pins={40: 4, …})` → `set_40` = DAC qua kênh 4 của byte thấp `MUX`.
- `Matrix(6, …, inputs={1: 'GND', 2: 'PULSE', 3: 'V5'}, outputs={1: 12, …})` → `set_12: 0` = đóng tiếp điểm hàng GND, cột 12XP1.
- `Meter('ac_i_a', …, 31)` → `ac_i_a` đọc FC03 thanh ghi 14 của mô-đun địa chỉ 31 trên COM đo.

### 17.2. Sáu giai đoạn của một bài

```
start() → _next_test() → prepare → [apply → settling → sampling → evaluate] × số bước → finish → bài sau
```

**1. Chọn bài và kiểm điều kiện**
- `Backend.start` `backend.py:685`: kiểm điều kiện chạy mạch thật (`real_run_blockers`), số serial, rồi lập hàng đợi bài.
- `Backend._next_test` `backend.py:737` lấy bài đầu hàng đợi. Bài bị BLOCKED trước khi gửi bất cứ gì nếu:
  - có tín hiệu `unsupported`;
  - bài là `power: require` mà chưa có nguồn (P01/P02 chưa PASS).

**2. Chuẩn bị (`prepare`)**
- `Backend._issue("prepare")` `backend.py:844` → `_issue_stm32` `backend.py:855` → `Device.bench_prepare` `device.py:203`.
- Thứ tự thao tác:
  1. Đọc FC03 một lần để nhớ `BootId`.
  2. Ghi trạng thái an toàn. Nếu bài dùng nguồn giữ thì giữ nguyên `Power` (`signal_safe_image` `protocol.py:234`).
  3. Ghi chuỗi `preparation` của bài (ví dụ `section_v`).
- ACK xong: `_tick` ở phase `prepare_confirm` (`backend.py:1024`) chuyển sang `apply` của bước đầu.

**3. Ghi lệnh của bước (`apply`): từ `set:` ra thanh ghi**
- `Backend._issue("apply")` → `Device.bench_apply` `device.py:222`.
- **`Stm32IoMap.apply` `protocol.py:306`** đổi `set:` thành word. Nó lấy ảnh DO hiện tại (`bench_image`) và chỉ sửa các tín hiệu được nêu, vì vậy các bước trong một bài **cộng dồn**:
  - Rơ-le (`kind bit`): bật hoặc tắt các bit.
  - Chân matrix: nhả mọi nguồn đang nối vào chân đó, rồi đóng đúng hàng nguồn.
  - DAC: `_dac_count` `protocol.py:297` tính `round((V − offset) / scale)` (A45 danh định: `V / 0,01`), ghi vào `DAC_val` (int16 bù 2) và chọn kênh `MUX` tới đúng chân.
  - Kiểm an toàn: hai chân cùng dùng DAC, PULSE nối vào chân khi xung chưa bật, liên động… đều báo lỗi, không ghi gì.
- `Device._bench_step` `device.py:423-433` chia ảnh mới thành các lần ghi:
  - `phases` `protocol.py:389`: ngắt trước, đóng sau; với rơ-le chọn (`selectors`) thì cắt → đổi chọn → đóng lại; chờ `break_ms` kể từ ACK giữa các pha.
  - `writes` `protocol.py:374`: chỉ ghi word thay đổi, theo thứ tự địa chỉ tăng dần; các word liền nhau gộp thành một lệnh FC16.
- Mỗi lần ghi đi qua `_request_stm32` `device.py:156` → `SerialConnection.write_registers` `communication.py:145` (FC06 nếu 1 word, FC16 nếu nhiều word; COM ảo: `VirtualRtuClient` thay client Qt).
  - ACK được kiểm ở `_write_done` `communication.py:174`.
  - `_bench_result` `device.py:488` cập nhật `bench_image` và ghi thời điểm ACK cuối (`_last_write_ack`).
- Hết các lần ghi: `bench_completed` → `Backend._bench_completed` `backend.py:930`. Các lần ghi được lưu vào phiên, mục `attempt.transactions` (`backend.py:973`). Phase chuyển sang `apply_confirm`.

**4. Chờ ổn định (`settling`)**
- `backend.py:1027-1031` đặt hạn, `backend.py:1075-1083` chờ `wait_ms` của bước (mặc định 250 ms; chỉ mô phỏng mới chia `time_scale`).

**5. Đọc giá trị (`sampling`)**
- `Backend._measure_stm32` `backend.py:915` tách các `check` thành:
  - tín hiệu nhập tay (`manual` có `ask=True`); `manual` có `ask=False` (A45 `hz_A/B/C` từ 2026-12-14) và mô-đun
    `installed=False` không đọc, không hỏi (riêng `Adc` `installed=False` vẫn đọc, `Stm32IoMap.skips_reading`): `Stm32IoMap.nominal_source` trả nguồn, `_evaluate_step` ghi giá trị danh định;
  - tín hiệu đọc tự động.
- Tín hiệu đọc tự động đi vào `Device.bench_measure` `device.py:229`, chia hai nhánh.
- Bước không có `check` (ví dụ bước `capability: stimulate`) không đọc gì; sang bước sau ngay.

*Nhánh CPU (ADC):*
1. `groups` `protocol.py:526` gom tín hiệu theo kênh MUX.
2. Với mỗi nhóm:
   - Ghi thanh ghi MUX đo để chọn kênh (`mux_select` `protocol.py:515`). Các thanh ghi MUX đo khác về kênh nghỉ 31; MUX của DAC giữ nguyên.
   - Chờ `di_update_ms + mux_settle_ms` (A45: 1500 + 20 ms) kể từ ACK ghi cuối (`device.py:247`).
   - Đọc FC03 toàn mảng DI (`read_registers` `communication.py:82`).
3. `_bench_result` `device.py:488` xử lý kết quả:
   - `_check_status` `device.py:457` (gọi ở `device.py:508`) kiểm `BootId` không đổi (CPU không reset) và `ModeEcho = 1`.
   - `Stm32IoMap.decode` `protocol.py:578` (gọi ở `device.py:520`) đổi word thành giá trị: `int16(ADCx_val) × scale + offset`.

*Nhánh mô-đun đo RS485:*
1. Chờ `settle_ms` của bước; mặc định `di_update_ms + settle_ms` lớn nhất của các mô-đun (A45: 1500 + 500 ms) kể từ ACK (`device.py:257`).
2. `_meter_next` `device.py:342` đọc FC03 thanh ghi 14 của từng địa chỉ, lần lượt từng mô-đun:
   - đọc `rounds` vòng (mặc định 3), hoặc đọc liên tục trong `window_ms`;
   - mỗi phản hồi về `_meter_received` `device.py:377`, đổi bằng `meter_value` `protocol.py:548`: `int16 × 0,01`.
3. Gộp các lần đọc bằng `reduce` (`mean`, `max` hoặc `min`) (`device.py:367`).
4. Nếu bước chỉ có mô-đun, đọc FC03 CPU thêm một lần để kiểm `BootId`/`ModeEcho`.

*Sau khi đọc xong:*
- Kết quả vào `Backend._store_bench_samples` `backend.py:980` thành các `Sample(value, timestamp)`.
- `_tick` ở phase `sampling` (`backend.py:1084-1094`) chờ tới khi mọi tín hiệu có mẫu mới hơn lúc bắt đầu đo.
- Tín hiệu nhập tay: `_request_manual` `backend.py:798` mở hộp thoại → người vận hành nhập → `submit_manual` `backend.py:815`. Đầu ra vẫn giữ nguyên trong lúc chờ nhập.

**6. So sánh (`evaluate`) và kết thúc**
- `Backend._evaluate_step` `backend.py:1112` gọi **`evaluate`** `backend.py:25` cho từng `check`:
  - Thiếu mẫu, mẫu lỗi hoặc mẫu quá cũ (`stale_ms`) → **ERROR**. Bài dừng, đầu ra về an toàn.
  - Thiếu danh định hoặc dung sai → "Chưa đánh giá".
  - Nếu `absolute: true` thì so trị tuyệt đối |giá trị|.
  - `danh định − dung sai ≤ giá trị ≤ danh định + dung sai` → **PASS**, ngược lại **FAIL**.
- Một bước FAIL **không dừng bài**: các bước sau vẫn chạy. Khi hết bước, bài là FAIL nếu có bất kỳ FAIL nào (`backend.py:1138`).
- `_issue("finish")` → `Device.bench_finish` `device.py:268` trả tín hiệu về an toàn (`_finish_is_full` `backend.py:898`):
  - Bài thường: giữ nguồn (`Power`).
  - Bài nguồn FAIL (`stop_on_fail`), hết lượt tự động, hoặc bấm Dừng: ngắt toàn bộ.

### 17.3. Bốn bài ví dụ

Trạng thái an toàn toàn bộ của A45: `Mode=1, Plan=2, DAC_val=0, DOUT=0, MUX=0x1F1F, MUX2=0x1F1F, Power=0, DataO4=0, Matrix0/1=0, Matrix2_0/1=0`. Sau P01 và P02 PASS, nguồn đang giữ là `Power=0x055F` (22 V 3 pha + 5 nguồn DC).

**Ví dụ 1. P01: rơ-le nguồn và mô-đun đo**

| Bước | YAML | Ghi xuống CPU | Đọc | So |
|---|---|---|---|---|
| Chuẩn bị | `power_off` | `Power=0` (bỏ qua nếu đã là 0) | — | — |
| S01 | `{ac_36v: 1, ac_on: 1}` | `Power=0x02A0` → chờ 1500 ms → `Power=0x07E0` | Mô-đun 31/32/33 đọc liên tục 3 s, lấy `max` | 3 ± 0,2 A |
| S02 | (không `set`) | — | Mô-đun 21/22/23, trung bình 3 vòng | 36 ± 3,6 V |
| S03 | `wait_ms: 110000` | — | — | — |
| S04 | `{ac_36v: 0}` | `0x02A0` → 1500 ms → `0x0000` → 1500 ms → `0x0540` | 21–23 và 31–33; `hz_A/B/C` lấy danh định (`ask=False`) | 22 ± 2,2 V; 1000 ± 50 Hz; 1,7 ± 0,2 A |
| Kết thúc | — | Giữ `Power=0x0540` | — | — |

Ở S04, `set` chỉ ghi `ac_36v: 0`. Vì các bước cộng dồn, `ac_on` vẫn là 1 từ S01. Cặp `selectors` khiến `phases` tự xếp thứ tự cắt → đổi chọn → đóng lại.

**Ví dụ 2. P04: DAC qua RLMUX 1, đọc ADC1 qua RLMUX 2**

| Bước | YAML | Ghi xuống CPU | Đọc | So |
|---|---|---|---|---|
| S01 | `{set_40: 0.02}` | `DAC_val=0x0002` (0,02 / 0,01 = 2) rồi `MUX=0x1F04` (byte thấp: kênh 4 → 40XP1) | Ghi `MUX2=0x021F` (byte cao: kênh 2 → 37XP1 vào ADC_VOL2) → chờ 1520 ms → FC03 → `ADC1_val` (DI 8) × 0,01 | `xp1_37` 0,19 ± 0,05 V |
| S02 | `{set_40: 0.5}` | `DAC_val=0x0143` (323); `MUX` không đổi nên không ghi lại | Như S01 (`MUX2` đã chọn sẵn, không ghi lại) | 0,35 ± 0,05 V |
| Kết thúc | — | `DAC_val=0`, rồi `MUX, MUX2 = 0x1F1F, 0x1F1F` (gộp FC16) | — | — |

`DAC_val` được ghi **trước** `MUX` (địa chỉ 7 trước 11). Nhờ vậy điện áp DAC đã đúng giá trị trước khi nối vào chân.

**Ví dụ 3. P10: xung, matrix và DAC cùng một bước**

`set: {pulse_10khz: 1, set_43: 4.5, set_44: 4.5, set_22: 3}` tạo ra các lần ghi theo thứ tự địa chỉ:
1. `DAC_val=0x078F` (+3 V = 1935)
2. `MUX=0x1F00` (kênh 0 → 22XP1)
3. `DataO4=0xA710` (bật xung 10 kHz)
4. `Matrix0=0x3000`: hàng 2 (PULSE), cột 5 và 6 (43, 44XP1) → bit (2−1)×8+(5−1) = 12 và 13

Các bước còn lại:
- Đo: `MUX2=0x1F12` (byte thấp: kênh 18 → 63XP1 vào ADC_VOL1) → `ADC0_val` (DI 7) × 0,01. So −6,5 ± 0,2 V.
- S02 `{set_22: -3}`: chỉ ghi `DAC_val=0xF871` (−1935, dạng bù 2); xung và matrix giữ nguyên. So +6,5 ± 0,2 V.
- Kết thúc: `DAC_val=0`, `MUX/MUX2=0x1F1F`, `DataO4=0`, `Matrix0=0`.
- `apply` kiểm rằng nguồn PULSE cần `pulse_10khz` bật trong cùng ảnh. Nếu YAML quên bật xung, bài báo lỗi và không ghi gì.

**Ví dụ 4. P22: chuẩn bị phần V, đổi chân DAC giữa chừng**

| Bước | YAML | Ghi xuống CPU | Đo / So |
|---|---|---|---|
| Chuẩn bị | `section_v` = `{set_40: 0, set_41: 0, set_42: 0}` | `Matrix2_0=0x0007` (RLMatrix 2: GND vào 40/41/42) | — |
| S01 | `{set_12: 0}` (Cx4) | `Matrix0=0x0001` (hàng GND, cột 12XP1) | Không có `check` nên không đọc |
| S02 | `{set_53: 3}` | `DAC_val=0x078F`, `MUX=0x1F0A` (kênh 10 → 53XP1) | `MUX2=0x1F0A` → `xp1_50` −8,5 ± 0,2 |
| S03 | `{set_53: -3}` | `DAC_val=0xF871` | `xp1_50` +8,5 ± 0,2 |
| S04 | `{set_53: null, set_54: 3}` | `MUX=0x1F1F` (DAC nghỉ) → chờ 1500 ms → `DAC_val=0x078F` → `MUX=0x1F0C` (kênh 12 → 54XP1) | `MUX2=0x1F08` → `xp1_49` −8,5 ± 0,2 |
| S05 | `{set_54: -3}` | `DAC_val=0xF871` | `xp1_49` +8,5 ± 0,2 |
| Kết thúc | — | `DAC_val=0`, `MUX/MUX2=0x1F1F`, `Matrix0=0`, `Matrix2_0=0`; `Power` giữ nguyên | — |

Ở S04, `phases` tự đưa DAC về kênh nghỉ, chờ `break_ms`, rồi mới đặt mức mới và nối sang 54. Như vậy 53XP1 không bao giờ nhận mức của 54XP1.

### 17.4. Tự in kế hoạch thanh ghi

`tests/trace_bench_plan.py` dùng chính các hàm thuần ở trên (`apply`, `phases`, `writes`, `groups`, `mux_select`) để in, cho từng bài: lệnh ghi theo thứ tự, thời gian chờ, thanh ghi/mô-đun được đọc, công thức đổi đơn vị và dải so sánh. Script chỉ tính, không mở COM, không gửi gì.

```powershell
$env:PYTHONIOENCODING = "utf-8"
conda run -n qt_env python -B -m tests.trace_bench_plan P01 P04 P10 P22   # các bài chọn
conda run -n qt_env python -B -m tests.trace_bench_plan                   # mọi bài
conda run -n qt_env python -B -m tests.trace_bench_plan --profile benches/<gia_thu> P01
```

- Bài `power: require` được tính từ ảnh DO sau khi mọi bài `power: establish` đã chạy (nguồn đang giữ). Bài `establish` được tính từ trạng thái an toàn toàn bộ.
- Kết thúc in theo trường hợp bài PASS và chưa phải bài cuối (giữ nguồn).
- Script không in khung byte, thời gian thật hay giá trị đo. Muốn xem những thứ đó, chạy bài (mô phỏng hoặc mạch thật) rồi xem log khung TX/RX (mục 10).
