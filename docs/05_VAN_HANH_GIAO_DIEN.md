# Vận hành trên giao diện

Cách dùng các màn hình chẩn đoán (thanh kết nối, hai mảng thanh ghi), nguồn giữ qua các bài và điều kiện để chạy bài trên mạch thật. Quy trình ghép mạch cho giá thử mới: [07 Chuyển giá thử](07_CHUYEN_GIA_THU_MOI.md) mục 5.

## Mục lục

- [1. Kết nối và bảng hai mảng thanh ghi](#1-kết-nối-và-bảng-hai-mảng-thanh-ghi)
- [2. Nguồn giữ qua các bài và nút Ngắt nguồn](#2-nguồn-giữ-qua-các-bài-và-nút-ngắt-nguồn)
- [3. Điều kiện chạy trên mạch thật (đã có trong phần mềm)](#3-điều-kiện-chạy-trên-mạch-thật-đã-có-trong-phần-mềm)

## 1. Kết nối và bảng hai mảng thanh ghi

1. Thanh Kết nối: chọn **Mô phỏng** hoặc **Modbus RTU** (không còn UART), COM, baudrate → **Kết nối**. Thao tác quét danh sách COM (`available_serial_ports()`) không mở hay thăm dò cổng. Với profile adapter `stm32`, mở cổng Modbus RTU xong phần mềm **tự đọc một FC03** tới slave của profile (không ghi gì): trả lời hợp lệ → **"Sẵn sàng · COM THẬT"**; không trả lời → "Không có phản hồi STM32 (slave N)" kèm gợi ý kiểm tra công tắc ID, dây A/B, baud; cổng đóng sau timeout như mọi giao dịch lỗi.
2. **8N1 · Chi tiết**: chỉnh data bits/parity/stop bits/timeout trước khi nối; **Đọc một lần** `FC03`/`FC04` theo Slave ID, địa chỉ zero-based thập phân, số thanh ghi.
3. **Hai mảng STM32 · Giả lập / COM thật** (`src/ui/widgets/stm32_registers.py`):
   - Bảng tên thanh ghi theo bản đồ của profile (`hardware.cpu_map`; A45 = CPUv1.1 gom nhóm, DI đọc 1–53; cột Giải mã hiện số đo module, ModeEcho, BoardErr). Rê chuột lên tên thanh ghi để xem lưu ý (Matrix, CDT, encoder…). Có **Tự đọc mỗi … ms** (chỉ đọc FC03, tự dừng khi ẩn).
   - Mặc định **GIẢ LẬP** qua COM ảo ([03 Luồng Modbus](03_LUONG_MODBUS_TRONG_CODE.md) mục 7), không cần COM thật. Để nối mạch thật: mở COM ở chế độ Modbus RTU, bỏ chọn giả lập (ô "CPU slave" cố định theo `stm32_io.slave`, không sửa được), bấm **đọc FC03 trước**.
   - Ghi `MUX`…`MUX4` có kênh ≥ 32 bị **từ chối** trước khi gửi (firmware RLMUX không kiểm giới hạn).
   - Sửa ô trên bảng ghi chỉ sửa **bản nháp** (`backend.stm32.mod_buf_to_write`); những ô chưa nhập không bao giờ được gửi. Chọn vùng địa chỉ rồi bấm gửi (`FC06`/`FC16`); giá trị được chụp tại thời điểm gửi.
   - Đổi nguồn giả lập/thật **không tự gửi** bản nháp. Khi bộ chạy bài đang chạy, bảng DI hiển thị lần đọc mới nhất của bộ chạy bài (chỉ xem).
   - Dòng **Khung RTU gần nhất** hiện TX/RX dạng hex của nguồn đang chọn. Khung được dựng lại từ PDU và CRC tính lại (Qt không cho lấy byte thô); dùng để đối chiếu với máy dò Modbus.
4. **Ngắt** luôn hủy giao dịch đang chờ và giải phóng cổng serial.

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

- P01 đóng 3 rơ-le AC 36 V, sau 2 phút chuyển sang 3 rơ-le AC 22 V (ngắt trước đóng sau) và **giữ** 22 V; P02 đóng +27 V,
  +15 V, −15 V và **giữ**. ±12 V, ±5 V luôn cấp cho CPU/bo con, không qua rơ-le.
- P03–P24 (`power: require`) chỉ chạy khi nguồn đang giữ (P01, P02 đã PASS và chưa bị ngắt). Chạy riêng một bài khi chưa có
  nguồn → BLOCKED "Chưa cấp nguồn cho khối: chạy P01, P02 trước"; phần mềm không tự chạy P01, P02.
- Giữa các bài chỉ trả **tín hiệu** về an toàn (bo matrix nhả, mọi MUX về kênh 31, DAC = 0); thanh ghi `Power` giữ nguyên.
- **Ngắt nguồn** (ghi trạng thái an toàn toàn bộ, `Power = 0`) khi: hết lượt tự động, bấm Dừng, P01/P02 FAIL, bấm
  **⏻ Ngắt nguồn**, ngắt kết nối, đóng ứng dụng. Tạm dừng và chạy bằng tay vẫn giữ nguồn.
- Dòng "Nguồn · lệnh CPU đã nhận" trên màn hình chính: trạng thái từng nguồn theo ACK (BẬT / TẮT / Chưa biết), không phải
  số đo.
- Lỗi truyền thông giữa chừng: không tự ghi lại; thông báo ghi "ĐẦU RA/NGUỒN CÓ THỂ VẪN ĐÓNG". Bấm **Ngắt nguồn** (kết nối
  lại trước nếu COM đã đóng) hoặc ngắt nguồn bằng tay.

## 3. Điều kiện chạy trên mạch thật (đã có trong phần mềm)

Phần mềm cho phép chạy trên COM thật khi đã xác minh CPU (FC03 lúc mở cổng). Điều kiện được **kiểm trong code**:

1. **Firmware CPU phải là bản đồ thanh ghi gom nhóm 2026-11-25** (`Yeu cau gia thu.md` mục 11). Firmware cũ sẽ nhận lệnh
   vào sai thanh ghi.
2. **Tự kiểm tra** chỉ còn **D01 – Truyền thông**: chạy được ngay sau khi xác nhận; chỉ ghi trạng thái an toàn.
3. **Bài đo**: mọi ánh xạ bài dùng là `verified` trong `hardware.json` (A45: đánh dấu hết theo quyết định người dùng) và
   người vận hành xác nhận hộp thoại "Chạy trên MẠCH THẬT" trước mỗi lượt. Không còn điều kiện D02.
4. Mỗi lần đọc số đo, phần mềm kiểm khối trạng thái CPU (DI 50–53): `BootId` khác lúc kết nối (CPU reset), `ModeEcho` ≠ 1
   → ERROR, dừng lượt. `BoardErr` chỉ hiển thị trong Hai mảng STM32, không chặn bài (chạy được khi chưa cắm bo con). Số đo module (dòng AC/DC, áp AC) chỉ nhận khi bộ đếm cập nhật
   đã tăng và bit `MeasValid` bật.
5. Trên mạch thật: thời gian chờ **không** chia hệ số mô phỏng; phiên ghi `simulation: false`, `cpu_map`, sự kiện xác nhận.
6. `production_ready` vẫn `false`.
