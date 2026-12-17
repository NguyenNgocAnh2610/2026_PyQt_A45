# Kiến trúc phần mềm và luồng code tổng

> **Cập nhật 2026-11-25 / 2026-12-06:** đã gỡ trang Test Modbus (`modbus_test.py`, `Backend.tool_*`), chế độ UART của thanh kết nối, tự kiểm tra D02/D03 (`loop_probe`), bản đồ CPUv1.0 và `extra_write_registers` (chỉ còn CPUv1.1 gom nhóm). Thêm nguồn giữ qua các bài (`hold_registers`, bài `power`, phase `shutdown`, `Backend.power_off`/`request_disconnect`), input `module`, nhiều thanh ghi MUX, kiểm `BootId`/`ModeEcho` (không xét `BoardErr` từ 2026-12-06) trong `Device._check_status`. Số dòng mã bên dưới là của bản cũ; tìm theo tên hàm.

Tài liệu cho người muốn đọc, sửa và tùy biến phần mềm: thư mục, các tầng, đối tượng nào được tạo khi khởi động, máy trạng thái chạy bài, giao diện cập nhật thế nào và muốn sửa gì thì vào file nào. Chuỗi hàm truyền/nhận Modbus chi tiết ở [03 Luồng Modbus](03_LUONG_MODBUS_TRONG_CODE.md).

Số dòng trong tài liệu (ví dụ `backend.py:1156`) đúng tại ngày viết (2026-11-19); khi mã thay đổi, hãy tìm theo tên hàm.

## Mục lục

- [1. Bản đồ thư mục](#1-bản-đồ-thư-mục)
- [2. Nguyên tắc phân tầng](#2-nguyên-tắc-phân-tầng)
- [3. Khởi động: từ `main.py` tới khi màn hình hiện ra](#3-khởi-động-từ-mainpy-tới-khi-màn-hình-hiện-ra)
  - [Ai sở hữu ai](#ai-sở-hữu-ai)
- [4. Cấu hình giá thử quyết định hành vi](#4-cấu-hình-giá-thử-quyết-định-hành-vi)
- [5. Kết nối: hai đường](#5-kết-nối-hai-đường)
- [6. Máy trạng thái chạy bài (`Backend._tick`)](#6-máy-trạng-thái-chạy-bài-backend_tick)
- [7. Giao diện cập nhật thế nào](#7-giao-diện-cập-nhật-thế-nào)
- [8. Nơi lưu dữ liệu truyền/nhận trong code](#8-nơi-lưu-dữ-liệu-truyềnnhận-trong-code)
- [9. Muốn sửa X thì vào đâu](#9-muốn-sửa-x-thì-vào-đâu)

## 1. Bản đồ thư mục

```
main.py                     Điểm vào: nạp profile → Login → MainWindow
benches/a45/                Cấu hình giá thử A45: hardware.py, tests.yaml, mock.yaml
src/
  backend.py                Backend: trạng thái trung tâm + máy trạng thái chạy bài
  device.py                 Device: thao tác nghiệp vụ, bộ tuần tự giao dịch STM32
  communication.py          SerialConnection: sở hữu cổng COM, gửi/nhận Modbus RTU
  protocol.py               Codec thuần (không I/O): Stm32IoMap, CRC, PDU, giải mã
  virtual_port.py           COM ảo: VirtualRtuClient thay QModbusRtuSerialClient
  simulator.py              STM32 giả lập: Stm32Simulator, Stm32RtuSlave; bus mô-đun đo giả lập: MeterRtuBus
  storage.py                Lưu phiên JSON (checkpoint) trong luồng phụ; list_sessions/write_session cho Lịch sử
  report.py                 Nội dung biên bản từ một phiên (hàm thuần), ReportSettings (QSettings)
  report_xlsx.py            Mẫu biên bản Excel A4 + điền số liệu (openpyxl)
  report_pdf.py             Biên bản PDF (QPdfWriter, tự chia trang bảng) + in file PDF (QPdfDocument → QPrinter)
  common/
    profiles.py             Nạp thư mục giá thử (hardware.py + YAML) + kiểm tra profile
    hardware_spec.py        Dataclass mô tả phần cứng giá thử (Bench, Relay, Matrix, Adc…) → dict profile
    stm32.py                Bản đồ thanh ghi CPUv1.1 gom nhóm (CpuMap, CPU_V11), Stm32RegisterBanks
    testing.py              Hằng số chung: timeout, Sample, Profile, kịch bản
    serial.py               SerialSettings (cổng, baud, parity, timeout)
    models.py               SignalModel cho QML
    calibration.py          fit_scale: gợi ý scale/offset từ điểm hiệu chuẩn (trang Kiểm tra kênh)
    styles.py, config.py, monitor.py
  ui/
    main_window.py          Cửa sổ chính, trang "Kiểm tra", điều hướng
    qml/SignalDashboard.qml Bảng tín hiệu
    widgets/
      connection_bar.py     Thanh kết nối (chọn mô phỏng / COM, mở / ngắt)
      stm32_registers.py    Hộp thoại Hai mảng STM32 (DO/DI theo bản đồ, khung RTU gần nhất)
      manual_input.py       Hộp thoại nhập tay (ví dụ tần số đo bằng oxilo)
      channel_check.py      Trang "Kiểm tra kênh": đặt đầu ra theo tên, đọc từng kênh, hiệu chuẩn
      overview_page.py      Trang "Tổng quan"
      history_page.py       Trang "Lịch sử": lọc, chi tiết lượt, xuất biên bản
      print_page.py         Trang "In / Xuất file": danh sách PDF, xem trước, in
      report_dialog.py      Hộp Thông tin biên bản, export_session/write_report, khung Cài đặt biên bản
      login_page.py, navigation_stack.py, signal_monitor.py
tests/                      unittest + preview_*.py (xem giao diện không cần phần cứng)
```

## 2. Nguyên tắc phân tầng

```mermaid
flowchart TD
    UI["UI (src/ui/*)<br/>chỉ đọc thuộc tính và gọi hàm của Backend"]
    BE["Backend (src/backend.py)<br/>nguồn trạng thái duy nhất, máy trạng thái, phán quyết PASS/FAIL"]
    DEV["Device (src/device.py)<br/>bộ tuần tự giao dịch; nhãn chủ 'diag' / 'bench'"]
    MAP["Stm32IoMap (src/protocol.py)<br/>tín hiệu logic ↔ word thanh ghi, không I/O"]
    SC1["SerialConnection #1<br/>QModbusRtuSerialClient → COM thật"]
    SC2["SerialConnection #2<br/>VirtualRtuClient → COM ảo"]
    SIM["Stm32RtuSlave + Stm32Simulator<br/>(src/simulator.py)"]
    UI -->|"gọi hàm"| BE
    BE -->|"Signal changed / stm32_changed"| UI
    BE --> DEV
    DEV --> MAP
    DEV --> SC1
    DEV --> SC2
    SC2 --> SIM
```

Ba quy tắc cần giữ khi sửa:

- **UI không bao giờ chạm I/O.** Widget chỉ gọi `Backend.*` và vẽ lại khi nhận signal `changed`. Muốn thêm nút mới: thêm hàm vào `Backend`, widget gọi hàm đó.
- **Mô phỏng và COM thật đi chung một đường code.** Khác nhau duy nhất ở đối tượng client bên trong `SerialConnection` (Qt thật hoặc `VirtualRtuClient`). Đừng thêm nhánh `if simulation:` đi tắt trong `Device`.
- **Không rẽ nhánh theo tên giá thử / mã bài.** Mọi khác biệt giữa giá thử nằm trong `benches/<giá_thử>/` (`hardware.py`, `tests.yaml`, `mock.yaml`).

## 3. Khởi động: từ `main.py` tới khi màn hình hiện ra

```mermaid
sequenceDiagram
    participant M as main.py
    participant P as profiles.load_profile
    participant L as LoginPage
    participant W as MainWindow
    participant B as Backend
    participant D as Device
    M->>P: load_profile(--profile, mặc định benches/a45)
    P-->>M: Profile(system, target, hardware, fixtures)  (đã validate)
    M->>L: LoginPage(authenticate=demo_authenticate).show()
    L-->>M: login_success(username)
    M->>W: ApplicationFlow.open_workspace → MainWindow(username, profile)
    W->>B: Backend(profile, username)
    B->>D: Device(profile)
    D->>D: tạo SerialConnection (COM thật), VirtualLine + SerialConnection (COM ảo),<br/>Stm32IoMap từ hardware.py → stm32_io, Stm32Simulator
    B->>B: nối signal của Device/SerialConnection; khởi động timer _tick 50 ms
    W->>W: _build_ui: ConnectionBar, trang Kiểm tra, dashboard QML…
```

Các mốc cần biết:

| Bước | Hàm | Ghi chú |
|---|---|---|
| Nạp profile | `load_profile()` `src/common/profiles.py` | Chạy `hardware.py` (`HARDWARE.to_profile_dicts()`: tín hiệu + `stm32_io`), đọc `tests.yaml` (điền mặc định, đơn vị, số bước) và `mock.yaml` (nếu có) bằng `yaml` an toàn. |
| Kiểm tra profile | `_validate_profile()`, `_validate_stm32_io()` trong `profiles.py` | Lỗi → hộp thoại "Cấu hình không hợp lệ", chương trình thoát mã 2. Validator chạy thử mọi chuỗi thao tác của mọi bài. |
| Chọn bản đồ firmware | `cpu_map_for()` `src/common/stm32.py:189` | Theo `cpu_map` trong `hardware.py` (A45 = `CPUv1.1`). |
| Tạo `Device` | `Device.__init__` `src/device.py:25` | Sở hữu hai `SerialConnection`, bộ giả lập và `io_map`. |
| Tạo `Backend` | `Backend.__init__` `src/backend.py:59` | Nối mọi signal; timer `_tick` 50 ms (máy trạng thái). |

### Ai sở hữu ai

```
MainWindow
 └─ backend: Backend
     ├─ device: Device
     │   ├─ serial_connection: SerialConnection   (COM thật, QModbusRtuSerialClient)
     │   ├─ virtual_connection: SerialConnection  (COM ảo, VirtualRtuClient)
     │   ├─ virtual_line: VirtualLine → Stm32RtuSlave → stm32_simulator: Stm32Simulator
     │   ├─ meter_connection: SerialConnection          (COM mô-đun đo RS485 thật, nếu giá thử có meter_bus)
     │   ├─ meter_virtual_connection: SerialConnection  (COM ảo mô-đun đo)
     │   ├─ meter_line: VirtualLine → MeterRtuBus        (16 mô-đun giả lập, số đo lấy từ stm32_simulator)
     │   ├─ io_map: Stm32IoMap            (từ hardware.py → stm32_io)
     │   ├─ cpu_map: CpuMap               (CPUv1.1 với A45)
     │   └─ bench_image: {địa chỉ DO: word}  ảnh DO mà CPU đã ACK cho bộ chạy bài
     ├─ stm32: Stm32RegisterBanks  (hai mảng hiển thị trên bảng thanh ghi)
     ├─ samples: {tín hiệu: Sample} (số đo mới nhất, dùng để đánh giá)
     ├─ session: dict              (phiên đang chạy, được lưu bởi store)
     └─ store: SessionStore        (ghi JSON trong luồng phụ)
```

## 4. Cấu hình giá thử quyết định hành vi

| File | Đọc ở đâu trong code | Điều khiển |
|---|---|---|
| `hardware.py` | `Profile.system` (`signals`, `status_signals` tự sinh), `Profile.hardware` → `Stm32IoMap` | CPU (`cpu_map`, slave), rơ-le (kể cả `selectors` chọn + đóng/cắt), bo matrix, nguồn có `enable`, kênh đo ADC/module/nhập tay, DAC (qua matrix hoặc `dac_mux`), mô-đun đo RS485 (`meter_bus`, `Meter`), `break_ms`, `di_update_ms`, liên động; an toàn (`safe_state`) tự sinh. |
| `tests.yaml` | `Profile.target`, `Profile.tests`, `Profile.diagnostics` | Bài tự kiểm tra (A45: D01 CPU, D02 mô-đun đo), 24 bài: các bước (`set`, `wait_ms`, `meter`, `check` với danh định/dung sai), `sequences` chuẩn bị/kết thúc, `stop_on_fail`, `power`. |
| `mock.yaml` | `Profile.fixtures` → `Stm32Simulator` | Số đo giả lập theo kích thích (`stm32_cases`), chu kỳ vòng lặp CPU giả lập (`stm32_timing.loop_ms`). |

`load_profile()` dịch ba file về bốn dict của `Profile` (giống hệt dạng các dict trước đây đọc từ JSON), nên Backend, Device, UI không phụ thuộc định dạng file. Đổi giá trị, chạy lại chương trình là có hiệu lực. Chi tiết từng trường: [06 Cấu hình](06_CAU_HINH_PROFILE.md).

## 5. Kết nối: hai đường

**Mô phỏng** (thanh kết nối chọn "Mô phỏng", bấm Kết nối):

```
ConnectionBar._toggle → Backend.connect_device()            backend.py:306
  → Device.bench_connect(token, simulation=True)             device.py:182
      → chuỗi 1 thao tác [('read', [])] → FC03 qua COM ảo
  ← Device.bench_completed('connect', token, result, '')
  → Backend._bench_completed → connection = "Sẵn sàng · MÔ PHỎNG"   backend.py:1065
```

**COM thật** (chọn cổng, Modbus RTU, bấm Kết nối):

```
ConnectionBar._toggle → Backend.connect_serial(SerialSettings)     backend.py:326
  → Device.open_serial → SerialConnection.open(settings)            communication.py:57
      tạo QModbusRtuSerialClient, đặt tham số, setNumberOfRetries(0), connectDevice()
  ← SerialConnection.status_changed('open')
  → Backend._serial_status('open')                                  backend.py:339
      → Device.bench_connect(token, simulation=False)   (chỉ FC03, không ghi gì)
  ← Backend._bench_completed('connect') → connection = "Sẵn sàng · COM THẬT"
```

Ngắt: `Backend.disconnect_device()` `backend.py:785`. Hàm này hủy chuỗi đang chạy, đóng cả hai cổng và xóa dữ liệu đọc. Nó không ghi trạng thái an toàn xuống CPU.

## 6. Máy trạng thái chạy bài (`Backend._tick`)

Bộ chạy bài **không dùng vòng lặp chặn**. `_tick()` (`backend.py:1156`) được gọi 50 ms một lần. Hàm xem `self.phase` hiện tại và quyết định bước tiếp theo. Mọi giao dịch Modbus đều bất đồng bộ: hàm gửi trả về ngay, kết quả về sau qua signal.

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> next: start()
    next --> prepare_ack: _next_test() → _issue('prepare')
    next --> idle: hết bài → _finish_session()
    prepare_ack --> prepare_confirm: bench_completed('prepare')
    prepare_confirm --> apply_ack: _tick → _issue('apply')
    apply_ack --> apply_confirm: bench_completed('apply')
    apply_confirm --> settling: _tick, chờ wait_ms / time_scale
    settling --> sampling: _tick hết giờ → _measure_stm32()
    sampling --> awaiting_input: có check nhập tay → _request_manual()
    awaiting_input --> sampling: submit_manual()
    sampling --> apply_ack: _evaluate_step(), còn bước → _issue('apply')
    sampling --> finish_ack: bước cuối → _issue('finish')
    sampling --> step_hold: _evaluate_step(), step_run (Dừng ở mỗi bước)
    step_hold --> apply_ack: step_next() → _advance_step(), còn bước
    step_hold --> finish_ack: step_next(), bước cuối
    step_hold --> sampling: step_remeasure()
    finish_ack --> finish_confirm: bench_completed('finish')
    finish_confirm --> next: ghi trạng thái bài, _next_test()
    finish_confirm --> paused: pause_requested
    paused --> next: resume()
```

| Phase | Ai đặt | Ai chuyển tiếp |
|---|---|---|
| `next` | `start()`, `_skip()`, `resume()` | `_tick`: hết `wait_until` → `_next_test()` `backend.py:899` (kiểm phụ thuộc, BLOCKED, rồi `_issue('prepare')`) |
| `prepare_ack` / `apply_ack` / `finish_ack` | `_issue()` `backend.py:999` → `_issue_stm32()` `backend.py:1024` | `_bench_completed()` đặt `phase = op + '_confirm'` khi Device báo xong |
| `*_confirm` | `_bench_completed()` | `_tick` (xem bảng dưới) |
| `settling` | `_tick` sau `apply_confirm` | `_tick` hết `wait_ms` → `sampling` + `_measure_stm32()` `backend.py:1050` |
| `sampling` | `_tick` | Mọi `samples[...]` có timestamp ≥ `capture_after` → `_evaluate_step()` `backend.py:1258` |
| `awaiting_input` | `_request_manual()` | `submit_manual()` từ hộp thoại |
| `step_hold` | `_evaluate_step()` khi `step_run` (đầu ra giữ nguyên, không thời hạn) | `step_next()` → `_advance_step()`; `step_remeasure()` → `sampling`; `stop()`/`pause()` → `finish` |
| `paused` | `_enter_pause()` | `resume()` |
| `idle` | `_finish_session()`, `_fatal()` | `start()` |

Cơ chế an toàn trong máy trạng thái:

- **Token:** mỗi lần `_issue()` tạo `self.token` mới, `self.bench_token` mới. Kết quả về mang token cũ thì bị bỏ (`_bench_completed`: `token != self.bench_token → return`).
- **Hạn chót:** `self.deadline` = 2,5 s + thời gian dự kiến của chuỗi (`Device._plan_seconds`: 0,5 s mỗi giao dịch + mọi lần chờ đã lên kế hoạch: `di_update_ms` + `mux_settle_ms`, `break_ms` giữa hai pha ngắt/đóng, `settle_ms` + 3 s của module). Ở phase `*_ack`/`*_confirm` quá hạn thì `_fatal()`.
- **`_fatal()`** `backend.py:1353`: hủy chuỗi, ghi ERROR, phiên chuyển `interrupted`. Hàm **không tự ghi an toàn** (vì không biết đường truyền còn tốt không).

**Trang Kiểm tra kênh** (`Backend.check_*`) không dùng `phase`: khi `phase == 'idle'` nó gọi thẳng `Device.bench_prepare/apply/measure/finish` với `operation` `check_start`/`check_set`/`check_read`/`check_safe`/`check_end`; `_bench_completed` chuyển các kết quả `check_*` sang `_check_completed`, hạn chót và đọc liên tục (~1 s, `CHECK_POLL_S`) do `_check_tick` (gọi từ `_tick`) xử lý. `check_active` chặn `can_start` và lệnh ghi chẩn đoán (`request_stm32`); `request_disconnect`/`shutdown`/rời trang gọi `check_end` (ghi an toàn toàn bộ) trước.

Đánh giá: `evaluate(check, sample, now, stale_ms)` `backend.py:26` là hàm thuần. Nó nhận một check và một mẫu đo, trả `(status, reason)`. Muốn đổi cách tính PASS/FAIL thì sửa ở đây (có unit test bao quanh).

Lưu phiên: mỗi mốc gọi `_checkpoint()` → `SessionStore.save()` ghi JSON nguyên tử trong luồng phụ, vào thư mục `AppLocalDataLocation/sessions/simulation`. Trong mỗi attempt, `transactions` ghi lại các word đã ghi xuống CPU.

## 7. Giao diện cập nhật thế nào

- `Backend.changed` phát khi có bất cứ thay đổi gì. `MainWindow.refresh()` `main_window.py:517` đọc lại thuộc tính của backend và vẽ lại.
- `Backend.stm32_changed` → bảng thanh ghi. `Backend.manual_input_changed` → mở/đóng hộp thoại nhập tay.
- Widget chỉ gọi `setText`/`setEnabled` khi giá trị thực sự đổi. Làm vậy để giao diện không nháy khi tự đọc 500 ms.

Muốn thêm một ô hiển thị: đọc thuộc tính backend trong `refresh()` của widget. Đừng tự giữ bản sao trạng thái trong widget.

## 8. Nơi lưu dữ liệu truyền/nhận trong code

Sơ đồ tầng ở mục 2. Bảng dưới cho biết mỗi loại dữ liệu Modbus nằm ở đâu:

| Thành phần trong code | Vị trí lưu trữ / Lớp phụ trách | Vai trò cụ thể |
|---|---|---|
| **Trạng thái 2 mảng trên UI** | `backend.stm32` (`Stm32RegisterBanks` tại `src/common/stm32.py`, khởi tạo ở `src/backend.py`) | - `mod_buf_to_write` (list `write_count` `uint16`; CPUv1.1: 40): lưu **bản nháp** các ô chuẩn bị ghi.<br>- `staged` (`set`): ghi nhận những địa chỉ người dùng đã sửa trên bản nháp.<br>- `mod_buf_to_read` (list `read_count` `uint16`; CPUv1.1: 54): lưu kết quả lần đọc `FC03` hợp lệ gần nhất.<br>- `read_valid`, `received_at`, `last_ack`: quản lý tính hợp lệ, thời điểm nhận và biên nhận ACK. |
| **Ảnh thanh ghi DO của bộ chạy bài** | `device.bench_image` (`dict {address: uint16}` tại `src/device.py`) | Lưu các thanh ghi DO mà MCU đã ACK trong bài đo đang chạy. Bước kế tiếp chỉ gửi những thanh ghi có giá trị thay đổi so với `bench_image` (`Stm32IoMap.writes()`). Nếu ghi lỗi/hủy, địa chỉ đó bị xóa khỏi `bench_image` (`_forget_write()`). |
| **Ánh xạ Tín hiệu ↔ Thanh ghi** | `device.io_map` (`Stm32IoMap` tại `src/protocol.py`, dựng từ `stm32_io` mà `benches/a45/hardware.py` sinh ra) | Dịch các lệnh nghiệp vụ (`dc_27v`, `set_40`...) thành bật/tắt bit (output `bit`), chọn một đầu vào bo matrix cho mỗi chân (output `pin`) hoặc tính mã `DAC_val`; dịch số đo từ thanh ghi `ADC` + kênh `MUX` sang đơn vị vật lý (`V`, `A`...). |
| **Cổng Serial & Khung RTU** | `device.serial_connection` (COM thật) và `device.virtual_connection` (COM ảo), cùng lớp `SerialConnection` tại `src/communication.py` | Thực thi `read_registers()` (`FC03`) và `write_registers()` (`FC06`/`FC16`), quản lý timer `deadline`, đóng cổng khi lỗi/timeout, phát `frame_logged` (khung TX/RX dựng lại từ PDU). |

## 9. Muốn sửa X thì vào đâu

| Muốn | Sửa ở |
|---|---|
| Thêm / đổi bài kiểm tra, dung sai, thời gian chờ | `benches/a45/tests.yaml` |
| Đổi bit rơ-le, kênh MUX, hệ số ADC, slave ID, thời gian chờ phần cứng | `benches/a45/hardware.py` |
| Đổi số đo giả lập | `benches/a45/mock.yaml` |
| Thêm loại bo con / kiểu khai báo phần cứng mới | `src/common/hardware_spec.py` (+ validator `profiles.py`, `Stm32IoMap`) |
| Thêm thanh ghi firmware mới | `CpuMap` trong `src/common/stm32.py` cùng lúc với firmware CPU ([04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 7) |
| Đổi cách tính PASS/FAIL | `evaluate()` trong `src/backend.py` |
| Đổi thứ tự các pha của một bài | `Backend._tick()`, `_issue_stm32()` |
| Đổi cách một bước được ghi xuống (ngắt trước đóng sau, thứ tự) | `Device.bench_*`, `Device._bench_step()`, `Stm32IoMap.phases/writes` |
| Đổi cách giải mã số đo | `Stm32IoMap.decode()`; mô-đun đo: `Stm32IoMap.meter_value()` |
| Đổi cách đọc mô-đun đo RS485 (thứ tự, số lần, cửa sổ thời gian, lỗi) | `Device._meter_next()`, `_meter_received()`, `bench_measure()`; khung giả lập `MeterRtuBus` (`src/simulator.py`); cổng: `Backend.connect_serial(meter_port=…)`, hàng **MÔ-ĐUN ĐO** (ô COM đo, thông số bus, trạng thái cổng) trong `connection_bar.py` |
| Đổi thứ tự ghi rơ-le chọn / DAC MUX / nguồn có `enable` | `Stm32IoMap.phases()`, `apply()` |
| Đổi timeout, baud mặc định | `src/common/testing.py`, `baudrate`/`slave` trong `hardware.py`, hộp Chi tiết kết nối |
| Ô ID CPU ở thanh kết nối (chọn slave khi chưa kết nối) | `ConnectionBar._slave_changed`/`refresh` → `Backend.set_cpu_slave` |
| Nội dung biên bản (dòng bảng, số lẻ, ngày giờ, nhóm) | `src/report.py` (`report_rows`, `build_report`, `COLUMNS`) |
| Bố cục Excel / PDF của biên bản, in | `src/report_xlsx.py` (`build_template`, `write_xlsx`), `src/report_pdf.py` (`header_html`, `closing_html`, `_Table`, `print_pdf`) |
| Nút Lưu lại kết quả, trang Lịch sử / In / Tổng quan | `MainWindow._save_results`; `src/ui/widgets/history_page.py`, `print_page.py`, `overview_page.py`, `report_dialog.py` |
| Đổi hộp thoại Hai mảng STM32 (đọc/ghi thô, tự đọc) | `src/ui/widgets/stm32_registers.py` (gọi `Backend.stage_stm32` / `request_stm32`) |
| Trang Kiểm tra kênh (đầu ra theo tên, đọc kênh, hiệu chuẩn) | Giao diện `src/ui/widgets/channel_check.py`; logic `Backend.check_*` (`check_start/set/read/safe/end`, `_check_completed`, `_check_tick`); hệ số gợi ý `src/common/calibration.py` `fit_scale` |
| Chạy từng bước (giữ bước, đo lại; chỉ chế độ Bằng tay) | `Backend.step_allowed`, `set_step_mode`, `step_next`, `step_remeasure`, `step_snapshot`, nhánh `step_run` cuối `_evaluate_step`; thanh từng bước `MainWindow._update_step_bar` (`step_bar` trong `_workspace`) |
| Đèn Sẵn sàng sau tự kiểm tra PASS | `Backend._set_self_test` (gọi ở `_finish_session`, `disconnect_device`), `SignalModel.overrides` |
| Khung Quan sát tín hiệu (dạng sóng AC ba pha / xung) | Khai báo `Monitor` (`hardware_spec.py`, validator `profiles.py`); điều kiện hiện `Backend.monitor_active`; dạng sóng `src/common/monitor.py`; giao diện `src/ui/widgets/signal_monitor.py` |
| Giao diện, màu, font | `assets/styles/*.qss` |
