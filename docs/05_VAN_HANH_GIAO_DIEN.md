# Vận hành trên giao diện

Cách dùng các màn hình chẩn đoán (thanh kết nối, hai mảng thanh ghi), nguồn giữ qua các bài, điều kiện để chạy bài trên mạch thật, trang Kiểm tra kênh, chế độ chạy từng bước, đèn Sẵn sàng và khung Quan sát tín hiệu. Quy trình ghép mạch cho giá thử mới: [07 Chuyển giá thử](07_CHUYEN_GIA_THU_MOI.md) mục 5.

## Mục lục

- [1. Kết nối và bảng hai mảng thanh ghi](#1-kết-nối-và-bảng-hai-mảng-thanh-ghi)
- [2. Nguồn giữ qua các bài và nút Ngắt nguồn](#2-nguồn-giữ-qua-các-bài-và-nút-ngắt-nguồn)
- [3. Điều kiện chạy trên mạch thật (đã có trong phần mềm)](#3-điều-kiện-chạy-trên-mạch-thật-đã-có-trong-phần-mềm)
- [4. Công cụ cấu hình mô-đun đo (chạy riêng)](#4-công-cụ-cấu-hình-mô-đun-đo-chạy-riêng)
- [5. Trang Kiểm tra kênh (trước khi lắp khối)](#5-trang-kiểm-tra-kênh-trước-khi-lắp-khối)
- [6. Chạy từng bước](#6-chạy-từng-bước)
- [7. Nội dung không hiển thị trên màn hình (bàn giao)](#7-nội-dung-không-hiển-thị-trên-màn-hình-bàn-giao)
- [8. Đèn Sẵn sàng và khung Quan sát tín hiệu](#8-đèn-sẵn-sàng-và-khung-quan-sát-tín-hiệu)
- [9. Tổng quan, Lịch sử, biên bản và in](#9-tổng-quan-lịch-sử-biên-bản-và-in)

## 1. Kết nối và bảng hai mảng thanh ghi

1. Thanh Kết nối: chọn **Mô phỏng** hoặc **Modbus RTU** (không còn UART), COM, baudrate → **Kết nối**. Thao tác quét danh sách COM (`available_serial_ports()`) không mở hay thăm dò cổng. Mở cổng Modbus RTU xong phần mềm **tự đọc một FC03** tới slave ở ô **ID** (CPU; mặc định `hardware.py` → `slave`, A45 11; chọn được khi chưa kết nối, khóa khi cổng đang mở — `Backend.set_cpu_slave`, mô phỏng trả lời ở cùng ID) (không ghi gì): trả lời hợp lệ → **"Sẵn sàng · COM THẬT"**; không trả lời → "Không có phản hồi STM32 (slave N)" kèm gợi ý kiểm tra công tắc ID, dây A/B, baud; cổng đóng sau timeout như mọi giao dịch lỗi.
2. Hàng **MÔ-ĐUN ĐO** (hàng thứ hai của thanh kết nối, hiện khi giá thử có `meter_bus`, A45 có; các ô thẳng cột với
   hàng KẾT NỐI): **COM** = cổng của bộ chuyển đổi USB–RS485 nối chung các mô-đun đo áp/dòng, phải khác COM của CPU;
   **Baud** = tốc độ các mô-đun (mặc định theo `meter_bus.baudrate`, A45 115200; chọn được khi chưa kết nối); bên cạnh hiện khung **8N1** (parity/stop
   bits và timeout lấy từ `meter_bus` trong `hardware.py`, không chỉnh ở giao diện). Cổng mở cùng lúc khi bấm
   **Kết nối** ở hàng trên; **Ngắt** đóng cả hai cổng. Bên phải là trạng thái cổng: "Chưa chọn COM đo", "Chưa mở (mở khi
   Kết nối)", "Đang mở…", "Đã mở COMx · baud", "Lỗi COM đo" (rê chuột xem chi tiết).
   Để "Không dùng" thì vẫn chạy được tự kiểm tra D01 và các bài chỉ đo bằng ADC CPU; bài có số đo mô-đun bị chặn
   (mục 3). Ở **Mô phỏng**, ô COM và Baud của hàng này khóa và trạng thái là "Mô phỏng: mô-đun ảo" (COM ảo thứ hai tự mở).
3. **8N1 · Chi tiết**: chỉnh data bits/parity/stop bits/timeout của COM CPU trước khi nối; **Đọc một lần** `FC03`/`FC04` theo Slave ID, địa chỉ zero-based thập phân, số thanh ghi.
4. **Hai mảng STM32 · Giả lập / COM thật** (`src/ui/widgets/stm32_registers.py`):
   - Bảng tên thanh ghi theo bản đồ của profile (`hardware.cpu_map`; A45 = CPUv1.1 gom nhóm, DI đọc 1–53; cột Giải mã hiện số đo module, ModeEcho, BoardErr). Rê chuột lên tên thanh ghi để xem lưu ý (Matrix, CDT, encoder…). Có **Tự đọc mỗi … ms** (chỉ đọc FC03, tự dừng khi ẩn).
   - Mặc định **GIẢ LẬP** qua COM ảo ([03 Luồng Modbus](03_LUONG_MODBUS_TRONG_CODE.md) mục 7), không cần COM thật. Để nối mạch thật: mở COM ở chế độ Modbus RTU, bỏ chọn giả lập (ô "CPU slave" chỉ hiển thị, theo ô ID ở thanh kết nối), bấm **đọc FC03 trước**.
   - Ghi `MUX`…`MUX4` có kênh ≥ 32 bị **từ chối** trước khi gửi (firmware RLMUX không kiểm giới hạn).
   - Sửa ô trên bảng ghi chỉ sửa **bản nháp** (`backend.stm32.mod_buf_to_write`); những ô chưa nhập không bao giờ được gửi. Chọn vùng địa chỉ rồi bấm gửi (`FC06`/`FC16`); giá trị được chụp tại thời điểm gửi.
   - Đổi nguồn giả lập/thật **không tự gửi** bản nháp. Khi bộ chạy bài đang chạy, bảng DI hiển thị lần đọc mới nhất của bộ chạy bài (chỉ xem).
   - Bảng DI giữ lần đọc cuối (dòng trạng thái ghi "đọc lúc HH:MM:SS") cho tới lần đọc sau; chỉ xóa khi đọc lỗi, đổi nguồn hoặc ngắt kết nối. Chỉ ô nào đổi giá trị mới được vẽ lại, nên tự đọc không làm nháy.
   - Dòng **Khung RTU gần nhất** hiện cặp TX/RX hoàn chỉnh gần nhất của nguồn đang chọn (yêu cầu đang chờ không xóa cặp cũ; nếu yêu cầu cuối không có phản hồi thì thêm dòng "TX chưa có phản hồi"). Khung được dựng lại từ PDU và CRC tính lại (Qt không cho lấy byte thô); dùng để đối chiếu với máy dò Modbus.
5. **Ngắt** luôn hủy giao dịch đang chờ và giải phóng cổng serial (cả COM đo).

Ví dụ gọi API trong mã (chạy theo event loop Qt, chỉ gọi giao dịch kế tiếp sau khi giao dịch trước đã hoàn tất):

```python
mode = backend.cpu_map.write_index("Mode")              # = 1
backend.stage_stm32(mode, [1, 2])                         # chỉ sửa bản nháp (Mode=1, Plan=2)
backend.request_stm32(simulation=True)                    # đọc FC03 (slave theo profile, DI 1..N)
backend.request_stm32(simulation=True, address=1, count=2)  # ghi FC16 Mode+Plan
```

## 2. Nguồn giữ qua các bài và nút Ngắt nguồn

Trang "Test Modbus" đã gỡ theo yêu cầu người dùng (2026-11-25). Kiểm đường truyền bằng "Đọc thử" và hộp thoại "Hai
mảng STM32" ở mục 1.

- P01 chọn 36 V và đóng 3 pha, sau ≈ 2 phút chuyển sang 22 V (cắt 3 pha → đổi rơ-le chọn → đóng lại, mỗi lần cách
  `selector_break_ms`, A45 500 ms) và **giữ** 22 V; P02 đóng +15, +27, −15, −10,24, +5 V và **giữ**. Nguồn nuôi CPU/bo con không qua rơ-le.
- P03–P24 (`power: require`) chỉ chạy khi nguồn đang giữ (P01, P02 đã PASS và chưa bị ngắt). Chạy riêng một bài khi chưa có
  nguồn → BLOCKED "Chưa cấp nguồn cho khối: chạy P01, P02 trước"; phần mềm không tự chạy P01, P02.
- Giữa các bài chỉ trả **tín hiệu** về an toàn (bo matrix nhả, mọi MUX về kênh 31, DAC = 0); thanh ghi `Power` giữ nguyên.
- **Ngắt nguồn** (ghi trạng thái an toàn toàn bộ, `Power = 0`) khi: hết lượt tự động, bấm Dừng, P01/P02 FAIL, bấm
  **⏻ Ngắt nguồn**, ngắt kết nối, đóng ứng dụng. Tạm dừng và chạy bằng tay vẫn giữ nguồn.
- Màn hình chính không còn dòng trạng thái từng rơ-le nguồn (bỏ 2026-12-14); nút **⏻ Ngắt nguồn** nằm cùng hàng nút
  Bắt đầu/Tạm dừng/Phiên mới. Phiên gián đoạn được phát hiện vẫn không tự tiếp tục, nhưng không hiện thông báo.
- **Ô "Trạng thái & giá trị đo"** chỉ hiện thông tin cơ bản: chưa đo → tên tín hiệu và "Chuẩn X ± Y" (theo bài đang chạy,
  nếu không chạy thì bài đang chọn; tín hiệu có nhiều mức trong bài ghi "36 ± 3.6 V / 22 ± 2.2 V"); đo xong → giá trị đo,
  chip PASS/FAIL và chuẩn đã dùng để so. Không hiện "Hiện thời/Hết hạn/Chưa biết", bài/bước, giờ, ACK.
- Lỗi truyền thông giữa chừng: không tự ghi lại; thông báo ghi "ĐẦU RA/NGUỒN CÓ THỂ VẪN ĐÓNG". Bấm **Ngắt nguồn** (kết nối
  lại trước nếu COM đã đóng) hoặc ngắt nguồn bằng tay.

## 3. Điều kiện chạy trên mạch thật (đã có trong phần mềm)

Phần mềm cho phép chạy trên COM thật khi đã xác minh CPU (FC03 lúc mở cổng). Điều kiện được **kiểm trong code**:

1. **Firmware CPU phải là bản đồ thanh ghi gom nhóm 2026-11-25** (`Yeu cau gia thu.md` mục 11). Firmware cũ sẽ nhận lệnh
   vào sai thanh ghi.
2. **Tự kiểm tra**: **D01 – Truyền thông CPU** và **D02 – Mô-đun đo RS485 trả lời** (đọc một lần mọi mô-đun **có gắn**;
   mô-đun đầu tiên không trả lời → ERROR nêu địa chỉ, COM đo đóng). Chạy được ngay sau khi xác nhận; chỉ ghi trạng thái an toàn.
3. **Bài đo**: mọi ánh xạ bài dùng là `verified` trong `hardware.py` (A45: đánh dấu hết theo quyết định người dùng),
   **COM đo đã mở** nếu bài có số đo từ mô-đun **có gắn** (P01, P02), và người vận hành xác nhận hộp thoại "Chạy trên MẠCH THẬT" trước
   mỗi lượt.
4. Mỗi lần đọc số đo, phần mềm kiểm khối trạng thái CPU (DI 50–53): `BootId` khác lúc kết nối (CPU reset), `ModeEcho` ≠ 1
   → ERROR, dừng lượt. Bước chỉ đọc mô-đun cũng đọc FC03 CPU một lần cho việc này. `BoardErr` chỉ hiển thị trong Hai mảng
   STM32, không chặn bài (chạy được khi chưa cắm bo con). Mô-đun đo không trả lời → ERROR nêu tín hiệu và địa chỉ.
5. Trên mạch thật: thời gian chờ **không** chia hệ số mô phỏng; phiên ghi `simulation: false`, `cpu_map`, sự kiện xác nhận.
6. `production_ready` vẫn `false`.
7. **Mô-đun đo không gắn** (`installed=False` trong `hardware.py`): phần mềm không đọc mô-đun đó; mỗi check của tín hiệu
   lấy **giá trị danh định** trong `tests.yaml`, chất lượng `default` (nguồn `meter-absent`) và phiên đánh dấu
   `defaults_used` (như ô nhập tay bỏ trống). Không gắn mô-đun nào thì không cần COM đo. Tương tự, `Manual(..., ask=False)`
   (A45: tần số `hz_A/B/C`) không hỏi người vận hành, lấy danh định (nguồn `manual-fixed`).
   **Kênh ADC** (`Adc(..., installed=False)`, đặt riêng từng chân): khác mô-đun, bài vẫn ghi lệnh, chọn kênh RLMUX và đọc CPU
   như thường (vẫn kiểm `BootId`/`ModeEcho`); chỉ giá trị đánh giá lấy theo danh định (nguồn `adc-absent`), số đọc thật lưu ở
   `read_value` trong file phiên. Trang Kiểm tra kênh luôn đọc số thật.
8. **Bảng kết quả kiểm tra, cột Chi tiết**: PASS ghi "Trong giới hạn", FAIL ghi "Ngoài giới hạn" (cả dòng bài và dòng
   tín hiệu); ERROR/BLOCKED/dừng giữ lý do. Giá trị danh định không đo không ghi thêm ở cột này: phiên lưu `quality`,
   `source` từng số đo và `defaults_used` của phiên (không hiện trên màn hình, mục 7).

## 4. Công cụ cấu hình mô-đun đo (chạy riêng)

`tools/meter_config.py` là chương trình riêng (không dùng mã của phần mềm giá thử, chỉ cần PySide6), dùng khi đặt địa chỉ
/baud và đọc thử mô-đun đo dòng/áp RS485 (JXK-21 và loại cùng giao thức, tài liệu trong `module/`):

```powershell
conda run -n qt_env python tools/meter_config.py
```

Không mở cùng lúc với phần mềm giá thử trên cùng một cổng COM.

- **Cổng RS485 và mô-đun**: COM của bộ chuyển đổi USB–RS485, Baud, Parity, Stop, Timeout → **Mở cổng**. Ô **Địa chỉ
  mô-đun** là mô-đun đang làm việc ở mọi tab (xuất xưởng: 1, 9600 8N1).
- **Đọc giá trị** (tab đầu): chọn **Loại mô-đun** (dòng/áp, xoay chiều/một chiều), **Số kênh** (1–3) và **Dải đo danh
  định** ghi trên nhãn (A hoặc V) → hệ số tự chọn theo quy tắc dưới; giá trị thực hiện **chữ lớn** từng kênh kèm số thô,
  bảng chi tiết, byte gửi/nhận. Đọc một lần hoặc liên tục. **Tự nhập hệ số** (hệ số, bù, có dấu, thanh ghi đầu) khi cần.
  **Đọc dải đo từ mô-đun**: đọc mã toàn thang (số thực, thanh ghi 23–24 / 27–28 / 31–32) và báo khớp/không khớp với dải
  đã nhập.
- **Quy đổi số thô → giá trị** (tài liệu bản A mục 2.1.1, bản B chú thích sau mục 2.3): thanh ghi 14 + k = kênh k + 1,
  int16 có dấu. Dải danh định **≤ 300 → × 0,01**, **> 300 → × 0,1**. **Không phụ thuộc loại mô-đun**: xoay chiều trả giá
  trị hiệu dụng (không âm), một chiều có dấu. Mô-đun **1 kênh chỉ dùng thanh ghi 14**; thanh ghi 15–16 của chúng chứa số
  nội bộ, không phải số đo. Mã toàn thang = dải × 100 (dải ≤ 300) hoặc × 10, nên chỉ mã toàn thang thì chưa phân biệt
  được hai trường hợp → luôn đối chiếu nhãn.
- **Theo dõi nhiều mô-đun**: danh sách địa chỉ + loại + số kênh + dải (thêm mô-đun đang chọn, xóa dòng), đọc một vòng
  hoặc liên tục; danh sách lưu lại cho lần mở sau.
- Đo thực tế 2026-12-15 (chỉ đọc FC03, đầu vào hở): bus 115200 bps, ID 21 (áp AC) và ID 31 (dòng AC) trả lời; thanh ghi
  14: ID 21 ≈ 9–14 (nhiễu ≈ 0,1 V), ID 31 = 0; mã toàn thang ID 21 = 20000, ID 31 = 1000 (nếu dải ≤ 300: 200 V và 10 A —
  đối chiếu nhãn).
- **Cấu hình mô-đun**: **Đọc cấu hình** (thanh ghi 4 = địa chỉ, 5 = mã baud) rồi nhập giá trị mới và bấm **Cấu hình
  địa chỉ** / **Cấu hình baud** / **Cấu hình parity** (thanh ghi 22); dải đo và hiệu chuẩn (số thực 32 bit, thanh ghi
  23–48, chọn thứ tự word). Mỗi lệnh ghi hỏi xác nhận; sau khi đổi địa chỉ, ô Địa chỉ mô-đun tự chuyển sang địa chỉ mới.
  Theo tài liệu, đổi địa chỉ/baud cần **tắt-bật nguồn mô-đun**; nên chỉ nối **một** mô-đun trên bus khi đổi địa chỉ.
- **Mã baud**: hai bản tài liệu ghi khác nhau (bản A: mã = baud/100, 9600 → 0x60; bản B: mã 0–7, 9600 → 3). Công cụ tự
  nhận kiểu mã khi **Đọc cấu hình**; khi ghi dùng kiểu mã đó (hoặc chọn tay).
- **Quét địa chỉ**: thử đọc thanh ghi 4–5 ở từng địa chỉ trong khoảng (tùy chọn quét mọi baud) để tìm mô-đun chưa rõ
  địa chỉ; nháy đúp dòng kết quả để chọn.
- **Thanh ghi bất kỳ**: đọc FC03 nhiều thanh ghi (hex, không dấu, có dấu) và ghi FC06 một thanh ghi.
- **Nhật ký**: mọi khung TX/RX kèm thời điểm, lỗi CRC/timeout/exception của mô-đun.

## 5. Trang Kiểm tra kênh (trước khi lắp khối)

Mục đích: kiểm **đầu ra đúng giá trị và đúng vị trí** (đo bằng đồng hồ/oxilo tại giắc) và **kênh đo đọc đúng hệ số**
(cấp tín hiệu biết trước vào chân), không phải tự tính word thanh ghi như ở Hai mảng STM32. Thanh bên: **⚡ Kiểm tra
kênh**. Mã: `src/ui/widgets/channel_check.py` (giao diện), `Backend.check_*` (`src/backend.py`), hiệu chuẩn
`src/common/calibration.py`.

1. Kết nối (Mô phỏng hoặc Modbus RTU) tới "Sẵn sàng", không có lượt kiểm tra đang chạy/tạm dừng.
2. **Bắt đầu kiểm tra kênh**: đọc FC03 rồi ghi **trạng thái an toàn toàn bộ** (Mode=1 trước, mọi rơ-le nhả, DAC 0, MUX
   nghỉ; nguồn đang giữ từ P01/P02 cũng bị ngắt). Mạch thật: hộp xác nhận (khối chưa lắp, dừng khẩn trong tầm tay).
   Trong lúc này nút Bắt đầu kiểm tra bị chặn và hộp Hai mảng STM32 không được ghi (vẫn đọc được).
3. **Đầu ra** (theo nhóm tín hiệu của `hardware.py`):
   - Rơ-le/bit (nguồn DC, AC chọn 36/22 V, AC đóng/cắt, OUT6 5 V, xung OUT1…): **Bật** / **Tắt**. Nút ứng với trạng thái
     CPU đã nhận **sáng lên** (Bật: xanh lá; Tắt: xám sáng); cột trạng thái ghi BẬT (xanh) / TẮT.
   - Chân bo matrix: **Hở** / từng mức có sẵn (GND 0 V, xung 4,5 V, 5 V…) / **DAC** (nhập V trong dải `Dac(min, max)`),
     rồi **Ghi**. Mức có nguồn cần `enable` (xung, 5 V) tự bật nguồn đó trong cùng lần ghi; tắt nguồn đó khi chân còn nối
     bị từ chối. Chân đang nối hiện mức (xanh).
   - Ghi đi qua **đúng đường của bộ chạy bài** (`Device.bench_apply`, cùng `Stm32IoMap.apply/phases` và cùng khai báo
     `hardware.py`): bật `dc_27v` ở đây ghi đúng bit `Power` mà P02 ghi, nên đóng đúng rơ-le RLPW đó; các tín hiệu khác
     tương tự. Khác bài kiểm tra ở chỗ mỗi lần chỉ ghi một tín hiệu và không chạy chuỗi chuẩn bị/kết thúc của bài.
     Ngắt trước đóng sau (chờ `break_ms`/`selector_break_ms`), rơ-le chọn AC
     chỉ đổi khi rơ-le đóng/cắt đang cắt, DAC qua RLMUX về kênh nghỉ trước khi đổi chân, một chân DAC mỗi lúc, liên động,
     giới hạn kênh MUX. Lệnh bị từ chối thì **không gửi gì**.
   - **Đầu ra giữ nguyên** tới khi đổi, bấm **Về an toàn**, kết thúc, rời trang, ngắt kết nối hoặc đóng ứng dụng (bốn
     trường hợp sau đều tự ghi trạng thái an toàn toàn bộ trước).
   - Cột trạng thái và bảng **Thanh ghi DO** là word CPU đã nhận lệnh (ACK), không phải xác nhận đầu ra vật lý: đo tại giắc.
   - Nút không nhận tiêu điểm bàn phím và dòng thông báo có chiều cao cố định, nên trang không bị cuộn/nhảy khi bấm.
4. **Kênh đo**: chọn kênh ADC (CPU, qua RLMUX) hoặc mô-đun RS485 (cả mô-đun khai báo `installed=False`; bộ chạy bài vẫn
   không đọc chúng). **Đọc 1 lần** hoặc **Đọc liên tục (~1 s)**. Hiện giá trị, **mã thô** (hex và số có dấu) và công thức
   `giá trị = mã × scale + offset`. Đọc ADC: chọn kênh MUX của chân (MUX khác về kênh nghỉ), chờ `di_update_ms +
   mux_settle_ms` từ lần ghi cuối, FC03; kiểm `BootId`/`ModeEcho` như khi đo. Mô-đun cần mở COM đo (mạch thật).
5. **Hiệu chuẩn** (hai thẻ; chỉ gợi ý, phần mềm **không tự sửa** `hardware.py`). Mô-đun đo RS485 không hiệu chuẩn ở đây
   (thẻ kênh ADC tắt khi chọn mô-đun).
   - **Hiệu chuẩn kênh ADC** (kênh đang chọn): cấp một điện áp vào chân, đo bằng đồng hồ chuẩn → **Đọc 1 lần** → nhập số
     đồng hồ chỉ → **Thêm điểm**; lặp lại 2–5 mức (gần 0, gần đầy thang, cả âm nếu có). Bảng: mã thô, phần mềm đọc (hệ số
     hiện tại), đồng hồ chỉ, lệch. Điểm giữ riêng cho từng kênh. Kết quả: "Đề xuất: scale = …, offset = …" → sửa
     `Adc(..., scale=…, offset=…)` của chân đó.
   - **Hiệu chuẩn DAC**: chọn chân có DAC, nhập mức đặt → **Xuất DAC** (chân nối DAC, giữ nguyên; dòng xanh hiện chân, mức
     thực tế theo mã và mã `DAC_val`) → đo tại chân, nhập vào "Đồng hồ chỉ" → **Thêm điểm**; lặp vài mức (ví dụ −1,5;
     −0,5; 0,5; 1,5 V) → **Nhả DAC**. Bảng: mức đặt, mã DAC, đồng hồ chỉ, lệch. Kết quả: `Dac(scale=…, offset=…)`; đổi
     `count_min/count_max = (min/max − offset) / scale` theo hệ số mới.
   - Một điểm: hệ số qua 0 (offset 0); từ hai điểm: đường thẳng khớp nhất (`fit_scale`, kèm lệch lớn nhất sau hiệu chuẩn).
     **Xóa điểm cuối** / **Xóa hết** để làm lại.
6. Lỗi (không trả lời, CPU khởi động lại, ModeEcho ≠ 1…): dừng đọc liên tục, không tự gửi lại; trạng thái đầu ra có thể
   không xác định → **Về an toàn** (hoặc ngắt tay). Mạch thật chỉ điều khiển/đọc ánh xạ `verified` (A45: toàn bộ).

## 6. Chạy từng bước

Ô **Dừng ở mỗi bước** (hàng nút của trang Kiểm tra; chỉ đổi khi không chạy) áp dụng cho lượt bắt đầu sau đó, **chỉ ở chế
độ Kiểm tra bằng tay** (`Backend.step_allowed`). Chế độ Tự động và Tự kiểm tra luôn chạy hết lượt không dừng: ô bị mờ, bỏ
tích, thanh từng bước ẩn (người dùng 2026-12-14).
Bật ô là hiện **thanh từng bước** ngay dưới hàng nút (không mở cửa sổ riêng). Bộ chạy bài giữ nguyên trình tự (chuẩn bị →
ghi bước → chờ → đo → đánh giá); sau khi **đánh giá xong mỗi bước** nó dừng ở phase `step_hold` với đầu ra của bước **vẫn
đóng** (MUX đang chọn kênh đo cuối), không có thời hạn. Thanh hiện "P01 · bước 1/4 · tên bước — ĐANG GIỮ BƯỚC · PASS"
(nền vàng), hoặc "chờ ổn định … s" / "đang chạy". Thời gian chờ ổn định (`wait_ms`, ví dụ 110 s ở P01) luôn chạy đủ.
Số đo của bước xem ở bảng **Kết quả kiểm tra** và các ô tín hiệu như bình thường. Hai nút **Đo lại** / **Bước tiếp** cùng
cỡ với nút Bắt đầu/Tạm dừng; chỉ bấm được khi đang giữ bước.

- **Bước tiếp**: chạy bước sau; bước cuối thì vào trả về an toàn/kết thúc bài như thường.
- **Đo lại**: đầu ra giữ nguyên, không ghi gì xuống CPU; phần mềm đọc lại các kênh của bước (FC03 CPU, mô-đun RS485 nếu
  bước có) rồi đánh giá lại. Bảng Kết quả kiểm tra, các ô tín hiệu và thanh từng bước **cập nhật giá trị mới** (PASS/FAIL
  theo số đo mới). Số đo cũ của bước chuyển sang `superseded` của lần chạy (lưu trong file phiên, không tính kết quả);
  mỗi lần đo lại ghi một dòng `remeasure` trong `step_events`. Kênh không đo thật (mô-đun `installed=False`,
  `Manual(ask=False)`) vẫn lấy danh định. Trong mô phỏng số đo không đổi vì bộ giả lập trả giá trị cố định theo đầu ra.
- **Dừng kiểm tra**: về an toàn toàn bộ như thường; **Tạm dừng** cũng dùng được (bài chạy lại từ đầu).

Phiên ghi `step_mode` ở sự kiện `start`. Ghép với chế độ Bằng tay để soát từng bài một trước khi chạy tự động.

## 7. Nội dung không hiển thị trên màn hình (bàn giao)

Từ 2026-12-14 (yêu cầu người dùng), giao diện không hiện các chữ kiểu giữ chỗ/chưa hoàn thiện: không có "mặc định, chưa
đo", "chưa gắn/chưa lắp", "demo", "chưa chốt", "sẽ được bổ sung". Cụ thể:

- Số đo thay bằng danh định (mô-đun hoặc `Adc` `installed=False`, `Manual(ask=False)`, ô nhập tay bỏ trống) hiện như số đo thường;
  dấu vết vẫn lưu trong file phiên (`quality: default`, `source`, `defaults_used`).
- Khung "Quan sát tín hiệu" không còn dữ liệu giả ngẫu nhiên: chỉ vẽ dạng sóng khai báo của giá thử (mục 8).
- Tín hiệu phần cứng không cung cấp (`status=unsupported`, A45: "Đầu ra xác nhận", "Bảo vệ") không có ô.
- Trang Cài đặt chỉ liệt kê bài thiếu đặc tả khi thực sự có. Thanh kết nối mô phỏng ghi "Đã nối · Mô phỏng".
- Biên bản (Excel/PDF) cũng không ghi chú giá trị lấy theo danh định (mục 9), **trừ kênh ADC `installed=False`**: cột giá
  trị đo để "—", kết quả "Không đo"; bài đạt mà còn điểm như vậy cũng ghi "Không đo", kết luận gợi ý "Chưa đủ căn cứ kết luận".
- Số thập phân dùng **dấu chấm** ở mọi nơi hiển thị và nhập (màn hình, ô nhập tay, ô số, công cụ mô-đun đo, biên bản;
  người dùng 2026-12-15). `apply_theme` đặt vùng số của Qt là dấu chấm, không phân cách hàng nghìn, không theo cài đặt
  vùng của Windows; ô nhập tay từ chối "1,5".

## 8. Đèn Sẵn sàng và khung Quan sát tín hiệu

**Đèn Sẵn sàng** (ô trạng thái ghim đầu khung Trạng thái & giá trị đo): sáng xanh, ghi BẬT khi phiên **Tự kiểm tra**
gần nhất trên kết nối hiện tại có kết quả PASS (`Backend.self_test_passed`, `SignalModel.overrides`). Tự kiểm tra sau đó
không PASS, ngắt kết nối hoặc đóng ứng dụng → tắt. Trong lúc có mẫu FC03 mới (đang chạy bài) ô hiện theo mẫu đó.

**Quan sát tín hiệu** (khung dưới bên trái trang Kiểm tra, cạnh Kết quả kiểm tra): vẽ dạng sóng giá thử phát ra theo khai
báo `Monitor` trong `hardware.py` ([06](06_CAU_HINH_PROFILE.md)), không phải số đo và không dùng để đánh giá.

- **Analog** = nguồn xoay chiều ba pha: ba đường pha A (vàng), B (xanh), C (đỏ) lệch 120°, biên độ đỉnh = hiệu dụng × √2,
  trục thời gian 2 chu kỳ (A45: 1 kHz → 2 ms). Ô chọn mức **36 V / 22 V** (hiệu dụng). Chỉ hiện khi bài bật nguồn đó
  (`after`, A45 = P01) PASS và nguồn còn giữ (`power_established`); chưa đạt hoặc nguồn đã ngắt (hết lượt tự động, Dừng,
  Ngắt nguồn…) → ba đường 0 V liên tục, cùng thang đo.
- **PWM** = xung vuông (A45: 10 kHz, 50 %, 4,5 V, 4 chu kỳ = 0,4 ms): hiện khi tự kiểm tra gần nhất PASS (`after:
  self_test`), ngược lại đường 0 V.
- Khi có tín hiệu, dạng sóng **trôi theo thời gian** như máy hiện sóng chạy tự do (vẽ lại mỗi 50 ms, trôi 0,5 chu kỳ/s;
  tốc độ trôi chỉ để quan sát, không phải tần số thật). Đường 0 V đứng yên.
- Dòng trạng thái: "● CÓ TÍN HIỆU" (xanh) hoặc "○ 0 V", kèm điều kiện để hiện ("Hiện dạng sóng khi bài P01 đạt…").

## 9. Tổng quan, Lịch sử, biên bản và in

Mã: `src/report.py` (nội dung biên bản, hàm thuần), `src/report_xlsx.py` (mẫu + điền Excel), `src/report_pdf.py` (PDF
và in), giao diện `src/ui/widgets/overview_page.py`, `history_page.py`, `print_page.py`, `report_dialog.py`.

**Thanh tiêu đề** cửa sổ làm việc chỉ có một dòng chữ, hằng `APP_TITLE` trong `src/common/config.py` (hiện "PHẦN MỀM
GIÁ THỬ KIỂM TRA NHÀ MÁY A45"); không đổi theo trang (trang đang mở xem ở thanh bên).

**Tổng quan**: giá thử và khối, kết nối, nguồn giữ, tự kiểm tra, lượt gần nhất **đã lưu**, số lượt đã lưu hôm nay (đạt / không đạt, số biên
bản PDF), lối tắt tới các trang. Chỉ đọc trạng thái, không gửi lệnh.

**Lưu lại kết quả** (trang Kiểm tra): đánh dấu lượt đã lưu (`saved_at`) — chỉ lượt đã bấm nút này mới vào Lịch sử
(file phiên vẫn được ghi tự động trong lúc chạy để không mất dữ liệu khi sự cố, nhưng không hiện); nếu lượt đã kết thúc và không phải **Tự kiểm tra giá thử** thì mở
hộp **Thông tin biên bản** (số biên bản, nhiệt độ, độ ẩm, kiểm tra bên ngoài, khả năng làm việc, người kiểm tra, kết
luận — gợi ý "Đạt/Không đạt yêu cầu kỹ thuật." theo kết quả) rồi tạo **Excel** (và **PDF**, tích sẵn) trong thư mục
biên bản. Thông tin này lưu cùng phiên (khóa `report`), lần xuất sau điền lại. Lượt tự kiểm tra (D01/D02) không có biên
bản; lượt chưa kết thúc chỉ lưu phiên.

**Lịch sử**: các lượt **đã bấm Lưu lại kết quả** trong thư mục phiên (Cài đặt → Thư mục lưu phiên; lượt cũ đã có biên
bản cũng tính), mới nhất trước; lọc theo khoảng ngày, số
serial, kết quả, chế độ, mạch thật/mô phỏng. Chọn một lượt → tóm tắt và cây bài → bước → số đo. **Xuất biên bản (Excel +
PDF)** cho lượt cũ (ghi lại thông tin biên bản vào đúng file phiên đó); **Xem / In biên bản** mở trang In với file PDF
của lượt. **Xóa lượt đã chọn** / **Xóa toàn bộ lịch sử** (hỏi xác nhận, không khôi phục được): xóa file phiên và file
Excel/PDF biên bản của lượt (danh sách `report_files` ghi khi xuất, và file cùng tên trong thư mục biên bản). Xóa toàn
bộ dọn cả file phiên tự động của các lượt chưa lưu. Lượt đang chạy không xóa được; lượt đang mở đã kết thúc thì xóa
được (bỏ dấu đã lưu). Trang In nạp PDF vào bộ nhớ nên file đang xem vẫn xóa được.

**In / Xuất file**: danh sách PDF trong thư mục biên bản (lọc theo tên, số serial, ngày `yyyymmdd`) hoặc **Chọn file
PDF…** bất kỳ; xem trước; **In…** mở hộp in của Windows (chọn máy in, số bản, khoảng trang); **Mở bằng ứng dụng khác**.
In được ra mọi máy in đã cài trên Windows (kể cả "Microsoft Print to PDF"); chưa cài máy in → thông báo. Mỗi trang PDF
phủ cả tờ A4 (PDF đã có lề), ảnh dựng ở 300 dpi.

**Nội dung biên bản** (theo mẫu `Saves/Blt_inf.xls` Sheet1, chuyển Unicode):
- A4 đứng, Times New Roman 14 pt (bảng 13 pt), lề trái 30 / phải 15 / trên 20 / dưới 20 mm (Nghị định 30/2020).
- Phần đầu: đơn vị cấp trên, đơn vị, quốc hiệu, địa danh + ngày kiểm tra; số biên bản; **KẾT QUẢ MÔ PHỎNG** (đỏ, dưới
  số biên bản) nếu lượt chạy mô phỏng; tên trang bị, ký hiệu, số hiệu (= số serial), nước/năm sản xuất, đơn vị sử
  dụng, phương pháp (bỏ trống → "<chế độ> trên giá thử <tên>"), điều kiện môi trường, **thời gian kiểm tra** dạng ngắn
  `08:30 - 09:12 15/12/2026` (giờ bắt đầu – kết thúc, ngày/tháng/năm).
- Bảng: STT · Bài kiểm tra · Danh định · Giới hạn min · Giới hạn max · Giá trị đo · Kết quả. Nhóm I, II… theo `group`
  của bài; mỗi bài một dòng (kết quả bài), bài nhiều số đo có dòng con 1.1, 1.2…; bài một số đo gộp một dòng. Tên số đo chỉ là tên tín
  hiệu, bỏ phần ngoặc giải thích (chân giắc…), không thêm "(bước N)"/"(trị tuyệt đối)". Lần chạy
  cuối của mỗi bài (bỏ lần tạm dừng). Danh định/giới hạn theo số lẻ của tiêu chuẩn, giá trị đo theo `decimals` của tín
  hiệu, dấu chấm thập phân. Số đo lấy theo danh định (ô nhập bỏ trống, mô-đun chưa gắn) in như số đo, **không ghi chú**
  (quyết định người dùng 2026-12-15, sản phẩm bàn giao).
- Kết luận, khối chữ ký Trưởng phòng KCS / Người kiểm tra / KT. Giám đốc – Phó giám đốc kèm họ tên.
- PDF: không chia một dòng bảng qua hai trang, dòng tiêu đề bảng lặp lại mỗi trang, kết luận + chữ ký luôn chung một
  trang. Excel: dòng tiêu đề bảng lặp khi in.
- Chỉ in thông tin cần thiết (người dùng 2026-12-15): không có chân trang, không mã phiên/giờ xuất. Số trang ở đầu
  trang, căn giữa, chỉ ghi số, trang 1 không đánh số (cả PDF và Excel; Excel đặt lại khi xuất dù mẫu ghi gì).
- File: `BB_<số serial>_<yyyymmdd-hhmmss bắt đầu>.xlsx/.pdf`, mặc định `Saves/BienBan/`.

**Cài đặt → Biên bản kiểm tra**: đơn vị cấp trên, đơn vị (nhà máy), địa danh, Trưởng phòng KCS, Phó giám đốc (dùng chung
mọi giá thử); tên trang bị (mặc định tên khối), ký hiệu, nước/năm sản xuất, đơn vị sử dụng, phương pháp (theo từng giá
thử); thư mục lưu biên bản; mẫu Excel. Lưu bằng QSettings trên máy. Đơn vị/nhà máy để trống cho người dùng tự nhập.

**Mẫu Excel** `Saves/Blt_inf_A4.xlsx` (tự tạo lại nếu thiếu): sửa được bằng Excel. `{khóa}` trong ô được thay khi xuất
(`{don_vi}`, `{so_bien_ban}`, `{thoi_gian}`, `{ket_luan}`… — danh sách trong `src/report_xlsx.py`); ba dòng mẫu của bảng
nhận theo cột A `{nhom_stt}` / `{stt}` / `{stt_muc}`, mọi dòng sau đó (kết luận, chữ ký) được dời xuống dưới bảng. Bố cục
PDF cố định trong mã, cùng chữ và cùng tỉ lệ cột với mẫu (`COLUMNS` trong `src/report.py`). Bản gốc `Blt_inf.xls` giữ
nguyên.
