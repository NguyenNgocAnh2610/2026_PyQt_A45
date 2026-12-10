# Yêu cầu phần mềm giá thử — A45 / khối 1101K-10

> **Bản nháp**, cập nhật 2026-11-25. Phần mềm PC đã sửa theo bản này ngày 2026-11-25 (mục 14: việc 1–8 đã làm; trạng thái từng mục ghi trong cột Trạng thái). Sau khi người dùng hoàn thiện, file này là **căn cứ để sửa phần mềm** cho thống
> nhất.
> Cột **Trạng thái**:
> - **Đã có**: phần mềm hiện tại đã đáp ứng, không cần sửa.
> - **Cần sửa**: phần mềm hiện tại làm khác, phải sửa theo yêu cầu này.
> - **Bỏ**: phần mềm hiện tại có, phải gỡ bỏ.
> - **Chưa có**: chưa triển khai, là yêu cầu/định hướng.
>
> Chỗ đánh dấu ❓ là điểm còn chờ người dùng quyết định. Tổng hợp các việc sửa phần mềm ở [mục 14](#14-danh-sách-thay-đổi-phần-mềm-cần-làm).

## Mục lục

- [1. Mục đích và phạm vi](#1-mục-đích-và-phạm-vi)
- [2. Thuật ngữ](#2-thuật-ngữ)
- [3. Tổng quan hệ thống](#3-tổng-quan-hệ-thống)
- [4. Người dùng và quy trình sử dụng](#4-người-dùng-và-quy-trình-sử-dụng)
- [5. Yêu cầu chức năng](#5-yêu-cầu-chức-năng)
  - [5.1. Đăng nhập và cửa sổ chính](#51-đăng-nhập-và-cửa-sổ-chính)
  - [5.2. Profile cấu hình giá thử](#52-profile-cấu-hình-giá-thử)
  - [5.3. Kết nối](#53-kết-nối)
  - [5.4. Chạy bài kiểm tra](#54-chạy-bài-kiểm-tra)
  - [5.5. Đánh giá kết quả](#55-đánh-giá-kết-quả)
  - [5.6. Tự kiểm tra giá thử](#56-tự-kiểm-tra-giá-thử)
  - [5.7. Chạy trên mạch thật](#57-chạy-trên-mạch-thật)
  - [5.8. Trang Test Modbus (bỏ)](#58-trang-test-modbus-bỏ)
  - [5.9. Hiển thị tín hiệu và màn hình](#59-hiển-thị-tín-hiệu-và-màn-hình)
  - [5.10. Lưu phiên và truy vết](#510-lưu-phiên-và-truy-vết)
  - [5.11. Mô phỏng](#511-mô-phỏng)
  - [5.12. Báo cáo, lịch sử, xuất file](#512-báo-cáo-lịch-sử-xuất-file)
- [6. Yêu cầu an toàn](#6-yêu-cầu-an-toàn)
- [7. Yêu cầu giao tiếp Modbus](#7-yêu-cầu-giao-tiếp-modbus)
- [8. Yêu cầu phi chức năng](#8-yêu-cầu-phi-chức-năng)
- [9. Phần cứng và phân bổ tín hiệu giá thử A45](#9-phần-cứng-và-phân-bổ-tín-hiệu-giá-thử-a45)
  - [9.1. Thiết bị](#91-thiết-bị)
  - [9.2. Tổng hợp tín hiệu](#92-tổng-hợp-tín-hiệu)
  - [9.3. Rơ-le nguồn RLPW](#93-rơ-le-nguồn-rlpw-id-3-thanh-ghi-power)
  - [9.4. Cấp tín hiệu vào XP1 (4 RLMatrix)](#94-cấp-tín-hiệu-vào-xp1-4-rlmatrix)
  - [9.5. Đo lường: RLMUX → ADC và module ngoài](#95-đo-lường-rlmux--adc-và-module-ngoài)
  - [9.6. Nguồn giữ suốt lượt kiểm tra](#96-nguồn-giữ-suốt-lượt-kiểm-tra)
- [10. Danh mục bài kiểm tra khối 1101K-10](#10-danh-mục-bài-kiểm-tra-khối-1101k-10)
- [11. Yêu cầu đối với firmware](#11-yêu-cầu-đối-với-firmware)
  - [11.1. Địa chỉ trên bus nội bộ USART1](#111-địa-chỉ-trên-bus-nội-bộ-usart1-cpu-làm-master)
  - [11.2. Bản đồ mảng ghi DO](#112-bản-đồ-mảng-ghi-do-mod_buf_to_write-pc-ghi-fc06fc16)
  - [11.3. Bản đồ mảng đọc DI](#113-bản-đồ-mảng-đọc-di-mod_buf_to_read-pc-đọc-fc03-từ-index-1)
  - [11.4. Yêu cầu](#114-yêu-cầu)
- [12. Tiêu chí nghiệm thu](#12-tiêu-chí-nghiệm-thu)
- [13. Hiện trạng, giới hạn và việc còn mở](#13-hiện-trạng-giới-hạn-và-việc-còn-mở)
- [14. Danh sách thay đổi phần mềm cần làm](#14-danh-sách-thay-đổi-phần-mềm-cần-làm)

---

## 1. Mục đích và phạm vi

**Mục đích.** Phần mềm trên PC dùng để điều hành giá thử tự động: cấp nguồn và tín hiệu kích thích cho khối cần kiểm
tra, đo đáp ứng, so với dải cho phép, kết luận đạt/không đạt và lưu kết quả có truy vết.

**Đối tượng đầu tiên.** Giá thử **A45**, kiểm tra **khối 1101K-10** với **24 tham số** (P01–P24) theo tài liệu gốc
`docs/nguon/BAI_KIEM_TRA_1101K.md`.

**Tái sử dụng.** Phần mềm phải dùng được cho giá thử và khối khác **bằng cách thay bộ cấu hình JSON** (profile), không
sao chép hay sửa giao diện, bộ chạy bài theo tên giá thử. Khi phần cứng hoặc giao thức mới chưa được hỗ trợ thì phải bổ
sung bộ xử lý tương ứng; không cam kết mọi phần cứng chỉ cần thay JSON.

**Ngoài phạm vi (hiện tại).**
- Thay thế nút dừng khẩn cấp hay mạch bảo vệ phần cứng.
- Quản lý nhiều giá thử vật lý cùng lúc; đổi profile khi đang chạy.
- Giao tiếp UART thuần (chỉ dùng Modbus RTU và mô phỏng).
- Camera, quản lý người dùng thật (đăng nhập hiện là demo).

## 2. Thuật ngữ

| Thuật ngữ | Nghĩa |
|---|---|
| Giá thử | Thiết bị kiểm tra gồm PC, bo CPU STM32, các bo rơ-le/MUX, nguồn, giắc nối khối |
| Khối / đối tượng | Thiết bị được kiểm tra (A45: khối 1101K-10) |
| Profile | Thư mục giá thử `benches/<gia_thu>/`: `hardware.py` (phần cứng, ánh xạ, tín hiệu), `tests.yaml` (bài, bước, trình tự), `mock.yaml` (dữ liệu mô phỏng); trước 2026-12-10 là 4 file JSON trong `configs/` |
| Bài / bước | Một tham số kiểm tra (P01…) gồm một hoặc nhiều bước kích thích → đo |
| Tự kiểm tra | Bài kiểm tra chính giá thử, tách khỏi kiểm tra khối. Chỉ còn **D01 – Truyền thông** |
| CPU | Bo STM32 CPUv1.1, Modbus RTU slave của PC; master điều phối các bo con |
| Bo con | 1 RLPW (rơ-le nguồn), 4 RLMatrix (ma trận rơ-le 8×4), 4 RLMUX (đa hợp đo 2×32) |
| DO / DI | Mảng thanh ghi PC ghi (`mod_buf_to_write`) / PC đọc (`mod_buf_to_read`), độc lập nhau |
| ACK | Biên nhận Modbus: CPU đã nhận lệnh. **Không** xác nhận đầu ra đã đổi |
| `status` ánh xạ | `verified` / `assumed` / `unsupported` trong `hardware.py` (mặc định `verified`). A45: **toàn bộ `verified`** theo quyết định người dùng; chỉ sửa trong `hardware.py`, không có trên giao diện |
| COM ảo | Cổng giả lập nối tới CPU mô phỏng, dùng chung đường code với COM thật |

## 3. Tổng quan hệ thống

```text
PC (phần mềm này, Modbus RTU Master)
  │ RS485, 115200 8N1, slave 11
  ▼
CPU STM32 CPUv1.1 (firmware SẼ SỬA) ── ADC, DAC 1 kênh (→ mạch đệm/khuếch đại), DIN/DOUT 10 bit
  │                                  ◄── module đo dòng AC, dòng DC, áp AC (CPU đẩy số đo lên Modbus)
  │ bus nội bộ: CPU làm master, gửi lệnh xuống các bo con mỗi vòng lặp
  ├─► 1 × RLPW         9/12 rơ-le nguồn: AC 36 V × 3 pha, AC 22 V × 3 pha, +27, +15, −15 V
  ├─► 4 × RLMatrix     8 vào × 4 ra: nối ±3 V, DAC, đất, xung, 27 V, 5 V vào 13 chân XP1
  └─► 4 × RLMUX        2 kênh × (32 vào → 1 ra): chọn chân XP1 đo → ADC; chọn pha cho module đo áp AC
                                   │
                              Khối 1101K-10 (giắc XP1)
Nguồn ±12 V, ±5 V: luôn cấp cho CPU và bo con, không qua rơ-le, không cấp vào XP1.
```

- **PC chỉ giao tiếp với bo CPU.** CPU điều phối toàn bộ bo con; PC không gửi lệnh trực tiếp tới bo con.
- **Firmware bo con không đổi logic**, chỉ sửa slave ID cho đúng (mỗi bo một ID). Bo con chỉ nhận lệnh từ CPU và thực
  thi.
- **Firmware CPU sẽ được sửa** để điều phối đủ 4 RLMatrix và 4 RLMUX (mục 11).
- Mã nguồn firmware (chỉ đọc đối với phần mềm PC): `D:\01_Projects\2026_DT_Chinh\PM_STM32\` →
  `CPUv1.1 For DK_QDT`, `RLPWv1.0`, `RLMatrixv1.0`, `RLMUXv1.0`.

Phần mềm chia tầng; giao diện không bao giờ trực tiếp đọc/ghi cổng:

| Tầng | File | Vai trò |
|---|---|---|
| Giao diện | `src/ui/` (Widgets + QML) | Hiển thị, nhận thao tác, chỉ gọi Backend |
| Backend | `src/backend.py` | Nguồn trạng thái duy nhất, máy trạng thái chạy bài, đánh giá PASS/FAIL |
| Nghiệp vụ | `src/device.py` | Tuần tự giao dịch, mỗi lúc một giao dịch |
| Giao thức | `src/protocol.py`, `src/common/stm32.py` | Mã hóa/giải mã, bản đồ thanh ghi, ánh xạ tín hiệu ↔ thanh ghi |
| I/O | `src/communication.py`, `src/virtual_port.py` | Cổng COM thật / COM ảo, timeout |
| Mô phỏng | `src/simulator.py` | CPU STM32 giả lập mức thanh ghi |
| Lưu trữ | `src/storage.py` | Lưu phiên JSON nguyên tử trong luồng phụ |

## 4. Người dùng và quy trình sử dụng

| Vai trò | Việc chính |
|---|---|
| Người vận hành | Đăng nhập, kết nối, nhập serial khối, chạy bài, nhập tay số đo ngoài, xem kết quả |
| Kỹ thuật viên giá thử | Đi dây, kiểm phần cứng bằng thiết bị đo ngoài, kiểm đường truyền ở phần kết nối Modbus, chạy tự kiểm tra |
| Người cấu hình / phát triển | Soạn profile cho giá thử mới, sửa mã, kiểm thử |

**Quy trình vận hành điển hình**
1. Đăng nhập → cửa sổ chính.
2. Kết nối: **Mô phỏng** (COM ảo) hoặc **Modbus RTU** (COM thật) → chờ trạng thái "Sẵn sàng".
3. Chạy **Tự kiểm tra giá thử** (D01 – Truyền thông).
4. Nhập serial khối, chọn chế độ **bằng tay** (một bài) hoặc **tự động** (toàn bộ bài) → **Bắt đầu**.
5. Theo dõi tiến trình; nhập tay khi phần mềm hỏi (ví dụ tần số đo bằng oxilo).
6. Xem kết quả; phiên tự lưu. **Phiên mới** để kiểm khối kế tiếp.

## 5. Yêu cầu chức năng

### 5.1. Đăng nhập và cửa sổ chính

| Mã | Yêu cầu | Trạng thái |
|---|---|---|
| CN-01 | Màn hình đăng nhập: tên, mật khẩu, hiện/ẩn mật khẩu, ghi nhớ **tên** đăng nhập (QSettings) | Đã có (xác thực demo `admin/123456`) |
| CN-02 | Xác thực người dùng thật, phân quyền vận hành / kỹ thuật / quản trị | Chưa có ❓ |
| CN-03 | Cửa sổ chính có thanh bên điều hướng: Tổng quan, Kiểm tra, Lịch sử, In/Xuất file, Cài đặt. **Không có mục Test Modbus** | Đã làm 2026-11-25 (gỡ Test Modbus) |
| CN-04 | Tên giá thử, tên khối lấy từ profile, không viết cứng trong giao diện | Đã có |
| CN-05 | Đóng ứng dụng có kiểm soát: dừng timer, kết thúc worker, đóng cổng, không treo giao diện | Đã có |

### 5.2. Profile cấu hình giá thử

| Mã | Yêu cầu | Trạng thái |
|---|---|---|
| CF-01 | Chọn profile khi khởi động: `main.py --profile benches/<gia_thu>`; mặc định A45 | Đã có |
| CF-02 | Profile gồm `hardware.py` (CPU, bản đồ thanh ghi, ánh xạ, danh mục tín hiệu), `tests.yaml` (tự kiểm tra, bài/bước/trình tự), `mock.yaml` (dữ liệu mô phỏng) — đổi từ 4 file JSON ngày 2026-12-10 | Đã có |
| CF-03 | Kiểm tra toàn bộ profile khi nạp: ID duy nhất, tham chiếu, đơn vị, phụ thuộc không vòng, giới hạn số; **chạy thử mọi chuỗi thao tác** của mọi bài (bit trùng, liên động, DAC, nguồn matrix). Lỗi → báo vị trí, ứng dụng không mở | Đã có |
| CF-04 | JSON không chứa mã thực thi | Đã có |
| CF-05 | Bản đồ thanh ghi theo firmware CPU **đã sửa** (gom nhóm, thêm RLMatrix 2–4, RLMUX 2–4, số đo module, khối trạng thái — mục 11). Phía PC **sửa thẳng** bản đồ CPUv1.1 trong `CPU_MAPS` thành bản mới (không giữ song song bản cũ) | Đã làm 2026-11-25 |
| CF-06 | Mỗi ánh xạ phần cứng có `status` (`verified` / `assumed` / `unsupported`). Profile A45: **đổi toàn bộ thành `verified`** (output, input, bo matrix, DAC) để chạy trên phần cứng thật. Trạng thái chỉ sửa trong `hardware.py`, giao diện không hiển thị hay thay đổi | Đã làm 2026-11-25 |
| CF-07 | Chỗ tài liệu thiếu/mâu thuẫn ghi `issues` → bài BLOCKED; giá trị tạm phải có `basis` (ai chỉ định, ngày) | Đã có |
| CF-08 | Đổi profile khi đang chạy; nhiều giá thử đồng thời | Chưa có (ngoài phạm vi hiện tại) |

### 5.3. Kết nối

| Mã | Yêu cầu | Trạng thái |
|---|---|---|
| KN-01 | Thanh kết nối chỉ có hai chế độ: **Mô phỏng** và **Modbus RTU**. Chọn cổng COM, baudrate; Chi tiết: data bits, parity, stop bits, timeout (100–10000 ms) | Đã làm 2026-11-25 (UART gỡ hẳn 2026-12-10) |
| KN-02 | Quét danh sách COM không mở hay thăm dò cổng | Đã có |
| KN-03 | Mở Modbus RTU → tự đọc **một FC03** tới CPU, **không ghi gì**. Trả lời hợp lệ → "Sẵn sàng · COM THẬT"; không trả lời → "Không có phản hồi STM32 (slave N)" kèm gợi ý (công tắc ID, dây A/B, baud) | Đã có |
| KN-04 | Phân biệt rõ: đã mở cổng / slave trả lời / dữ liệu hợp lệ / sẵn sàng chạy bài | Đã có |
| KN-05 | Timeout hoặc phản hồi sai → đóng cổng, người dùng phải kết nối lại; không tự chuyển sang mô phỏng | Đã có |
| KN-06 | Ngắt kết nối: hủy giao dịch đang chờ, đóng cổng, xóa dữ liệu đọc | Đã có |
| KN-07 | **Test đường truyền** trong phần kết nối Modbus (Chi tiết): "Đọc thử" FC03/FC04 với slave ID tùy ý (chỉ đọc) để kiểm đường truyền và dò ID bo CPU | Đã có |
| KN-08 | Hộp thoại "Hai mảng STM32" trong Chi tiết kết nối: xem DO/DI theo bản đồ, khung RTU TX/RX gần nhất, tự đọc FC03 | Đã có ❓ (giữ cả chức năng sửa/gửi thanh ghi thô hay chỉ để xem?) |
| KN-10 | Trong lúc chạy: `BootId` đổi hoặc `ModeEcho` ≠ 1 → CPU đã reset/rời chế độ PC: dừng lượt (ERROR), đầu ra "chưa biết", không tự ghi lại | Đã làm 2026-11-25. 2026-12-06: bỏ kiểm `BoardErr` trên PC (PC chỉ làm việc với CPU; bo con do CPU quản lý) |

### 5.4. Chạy bài kiểm tra

| Mã | Yêu cầu | Trạng thái |
|---|---|---|
| CB-01 | Ba chế độ: **Tự kiểm tra giá thử**, **Kiểm tra bằng tay** (bài đang chọn), **Kiểm tra tự động** (toàn bộ bài theo thứ tự) | Đã có |
| CB-02 | Nhập serial khối trước khi chạy bài khối (không cần với tự kiểm tra) | Đã có |
| CB-03 | Mỗi bài: đọc FC03 → ghi trạng thái an toàn (Mode=1 trước) → trình tự chuẩn bị → từng bước: ghi phần DO thay đổi → chờ ổn định → chọn kênh MUX → đọc → giải mã → so dung sai → trình tự kết thúc → về an toàn | Đã có |
| CB-04 | Bộ chạy bài không dùng vòng lặp chặn; máy trạng thái theo nhịp 50 ms; mọi giao dịch bất đồng bộ; bỏ phản hồi trễ bằng token | Đã có |
| CB-05 | Hạn chót mỗi giai đoạn (2,5 s + 0,5 s × số giao dịch); quá hạn → ERROR, phiên gián đoạn | Đã có |
| CB-06 | **Dừng**: kết thúc lượt, đưa về an toàn | Đã có |
| CB-07 | **Tạm dừng**: hoàn tất giao dịch đang dở, về an toàn, lần chạy ghi PAUSED (không tính kết quả). **Tiếp tục**: chạy lại bài đó từ đầu rồi chạy tiếp | Đã có |
| CB-08 | Phụ thuộc giữa bài: bài phụ thuộc chưa PASS → SKIPPED | Đã có |
| CB-09 | `stop_on_fail`: bài nguồn (P01, P02) FAIL → về an toàn và dừng cả lượt | Đã có |
| CB-10 | Nhập tay: số đo bằng thiết bị ngoài (tần số 3 pha ở P01) hiện hộp thoại, đầu ra giữ nguyên. Bỏ trống/Bỏ qua → ghi giá trị chuẩn, nhãn "mặc định, chưa đo" | Đã có |
| CB-11 | Lọc/chọn bài để xem không làm đổi bài đang chạy, không phát lệnh phần cứng; nút "Theo dõi bài chạy" | Đã có |
| CB-12 | Chỉ đọc số đo khi đã qua `di_update_ms + mux_settle_ms` kể từ ACK ghi cuối | Đã có |
| CB-13 | Sau lỗi truyền thông giữa bài: cảnh báo nổi bật "đầu ra có thể vẫn đóng" và nút **Về an toàn** ngay trên màn hình chính (thay cho nút ở trang Test Modbus đã bỏ) | Đã làm một phần 2026-11-25: thông báo lỗi ghi "nguồn có thể vẫn đóng", nút Ngắt nguồn trên màn hình chính |
| CB-14 | **Giữ nguồn qua các bài**: P01 kết thúc giữ AC 22 V 3 pha; P02 kết thúc giữ +27, +15, −15 V. Giữa các bài P03–P24 chỉ trả tín hiệu về an toàn (matrix nhả, MUX kênh hở, DAC = 0), **không ngắt `Power`** | Đã làm 2026-11-25 |
| CB-15 | P03–P24 chỉ chạy khi nguồn đang được giữ (P01 và P02 đã PASS, nguồn chưa bị ngắt). Ở chế độ bằng tay, chạy riêng một bài P03–P24 khi chưa có nguồn → bài BLOCKED, lý do "chưa cấp nguồn, chạy P01, P02 trước"; người vận hành **phải tự chạy P01, P02 trước**, phần mềm không tự chạy thay | Đã làm 2026-11-25 |
| CB-16 | Ngắt toàn bộ nguồn (an toàn toàn bộ, kể cả `Power`) khi: **hết lượt**, bấm Dừng, P01/P02 FAIL, ngắt kết nối có kiểm soát, đóng ứng dụng. Ở chế độ bằng tay, sau mỗi bài P03–P24 vẫn giữ nguồn để chạy bài kế tiếp ❓ (hay ngắt sau mỗi lần chạy bằng tay?) | Đã làm 2026-11-25 (bằng tay: giữ nguồn sau mỗi bài) |
| CB-17 | Tạm dừng: nhả tín hiệu, **giữ nguồn**. Tiếp tục: chạy lại bài đang dở từ đầu với nguồn đang giữ | Đã làm 2026-11-25 |
| CB-18 | Lỗi truyền thông khi đang giữ nguồn: không tự ghi lại (AT-02); trạng thái nguồn thành "chưa biết", các bài sau BLOCKED cho tới khi người vận hành bấm **Về an toàn** hoặc chạy lại P01, P02 | Đã làm 2026-11-25 |

### 5.5. Đánh giá kết quả

| Mã | Yêu cầu | Trạng thái |
|---|---|---|
| DG-01 | Đạt khi số đo nằm trong `[nominal − tolerance, nominal + tolerance]` (khoảng đóng) | Đã có |
| DG-02 | Tùy chọn `absolute`: so trị tuyệt đối (chấp nhận cả hai dấu) | Đã có |
| DG-03 | `nominal`/`tolerance` thiếu → "Chưa đánh giá", không bao giờ PASS | Đã có |
| DG-04 | Mẫu thiếu, lỗi, hết hạn (`stale_ms`) hoặc đọc trước thời điểm ổn định → ERROR. ACK hay giá trị yêu cầu không được thay cho số đo | Đã có |
| DG-05 | Không làm tròn để đổi kết luận; làm tròn chỉ để hiển thị | Đã có |
| DG-06 | Trạng thái phân biệt: **PASS, FAIL, ERROR, BLOCKED, SKIPPED, ABORTED, PAUSED** | Đã có |
| DG-07 | Tiêu chí khác: dải lệch (min/max), "< X", so sánh hai tín hiệu, đo tần số tự động | Chưa có ❓ |

### 5.6. Tự kiểm tra giá thử

Tự kiểm tra **chỉ gồm D01**.

| Mã | Yêu cầu | Trạng thái |
|---|---|---|
| TK-01 | **D01 – Truyền thông**: ghi có ACK + đọc FC03 hợp lệ tới CPU | Đã có |
| TK-02 | Tự kiểm tra chỉ ghi trạng thái an toàn (mọi rơ-le nhả) | Đã có |
| TK-03 | **Bỏ D02 – Chu kỳ vòng lặp CPU** (lý do: khi chưa gắn đủ bo con, CPU chờ timeout từng bo vắng nên D02 luôn FAIL và chặn mọi bài đo) | Đã bỏ 2026-11-25 |
| TK-04 | **Bỏ D03 – Kiểm ADC** (chưa định nghĩa) | Đã bỏ 2026-11-25 |

### 5.7. Chạy trên mạch thật

| Mã | Yêu cầu | Trạng thái |
|---|---|---|
| MT-01 | Tự kiểm tra (D01) chạy được ngay khi "Sẵn sàng · COM THẬT", sau hộp thoại xác nhận | Đã có (chưa chạy trên mạch) |
| MT-02 | Bài đo trên COM thật chạy khi: kết nối "Sẵn sàng · COM THẬT" + người vận hành xác nhận hộp thoại "Chạy trên MẠCH THẬT". **Không còn điều kiện D02**. Ánh xạ A45 đã `verified` hết nên không còn chặn bài; tín hiệu/bo `unsupported` vẫn làm bài BLOCKED | Đã làm 2026-11-25 (không bắt buộc D01 trước) |
| MT-03 | Thời gian chờ trên mạch thật không chia hệ số tốc độ mô phỏng | Đã có |
| MT-04 | Phiên ghi `simulation: false`, `cpu_map`, sự kiện xác nhận | Đã có |
| MT-05 | Lỗi giữa chừng → ERROR, ảnh DO thành "chưa biết", **không tự ghi lại** | Đã có |
| MT-06 | `production_ready = false` cho tới khi profile được phê duyệt toàn bộ | Đã có ❓ (giữ hay đổi?) |

### 5.8. Trang Test Modbus (bỏ)

| Mã | Yêu cầu | Trạng thái |
|---|---|---|
| TM-01 | **Gỡ toàn bộ trang Test Modbus** khỏi giao diện (mục thanh bên, widget `src/ui/widgets/modbus_test.py`, các hàm `Backend.tool_*` chỉ phục vụ trang này, test và preview tương ứng). Kiểm tra đường truyền dùng phần kết nối Modbus (KN-07, KN-08) | Đã bỏ 2026-11-25 |
| TM-02 | Các chức năng mất theo trang: lấy quyền điều khiển, rơ-le nguồn, lưới matrix, MUX, DAC/DOUT, đọc ADC, nhật ký khung xuất file, nút Về an toàn, Trả về HMI | Đã bỏ 2026-11-25 (Về an toàn → nút Ngắt nguồn; nhật ký khung: dòng "Khung RTU gần nhất" trong Hai mảng STM32) |

### 5.9. Hiển thị tín hiệu và màn hình

| Mã | Yêu cầu | Trạng thái |
|---|---|---|
| HT-01 | Bảng tín hiệu (QML) dựng từ danh mục tín hiệu của profile; lọc theo nhóm, theo bài đang chạy/đang xem | Đã có |
| HT-02 | Mỗi ô giữ giá trị gần nhất sau khi bài xong, kèm chip kết quả và "bài/bước · giờ". Số đo: PASS/FAIL/Chưa đánh giá; giá trị yêu cầu: chip ACK | Đã có |
| HT-03 | Giá trị trực tiếp có nhãn "Hiện thời"; giá trị đã lưu không bao giờ hiển thị như hiện thời; mất kết nối không hiện dữ liệu cũ như hiện tại | Đã có |
| HT-04 | Tiến trình lượt chạy, danh sách bài với trạng thái từng bài | Đã có |
| HT-05 | Đồ thị "Quan sát tín hiệu" (Analog/PWM) | Một phần (dữ liệu **demo**, luôn ghi MÔ PHỎNG, không dùng để đánh giá) ❓ (giữ hay bỏ?) |
| HT-06 | Thông báo lỗi bằng hộp thoại không chặn, không lặp theo chu kỳ đọc | Đã có |
| HT-07 | Cài đặt: kịch bản lỗi mô phỏng, tốc độ ×1/×10/×60 (chỉ mô phỏng), thư mục lưu phiên | Đã có |
| HT-08 | Trang Tổng quan (tóm tắt giá thử, kết nối, phiên gần nhất) | Chưa có ❓ |
| HT-09 | Đổi tên nút "Tạm dừng" của đồ thị demo để không trùng nút Tạm dừng quy trình | Chưa có |
| HT-10 | Hiển thị **trạng thái nguồn đang giữ** trên màn hình chính (AC 22 V, +27, +15, −15 V: đóng / nhả / chưa biết) và nút **Ngắt nguồn** (ghi `safe_state` đủ, có xác nhận) | Đã làm 2026-11-25 |

### 5.10. Lưu phiên và truy vết

| Mã | Yêu cầu | Trạng thái |
|---|---|---|
| LP-01 | Phiên tự lưu JSON, ghi nguyên tử trong luồng phụ, tại thư mục dữ liệu người dùng | Đã có |
| LP-02 | Phiên chứa: snapshot profile/phiên bản, serial khối, người vận hành, nguồn mô phỏng/thật, từng lần thử, số đo, giới hạn, lệnh đã ACK, trạng thái kết thúc, cờ dùng giá trị mặc định | Đã có |
| LP-03 | Lỗi lưu: giữ dữ liệu trong bộ nhớ, báo lỗi, nút **Lưu lại kết quả** | Đã có |
| LP-04 | Phiên dở khi tắt máy → đánh dấu gián đoạn, không tự chạy tiếp hay phát lại lệnh | Đã có |
| LP-05 | **Phiên mới** không reset phần cứng; đổi cấu hình không sửa ngược kết quả cũ | Đã có |

### 5.11. Mô phỏng

| Mã | Yêu cầu | Trạng thái |
|---|---|---|
| MP-01 | Mô phỏng = **cổng COM ảo** nối tới CPU giả lập; đi chung đường code với COM thật (khung RTU, CRC, timeout) | Đã có |
| MP-02 | CPU giả lập mô phỏng vòng lặp chính (`loop_ms`), hai mảng độc lập, exception Modbus, im lặng khi sai CRC/slave | Đã có |
| MP-03 | CPU giả lập theo bản đồ thanh ghi của firmware CPU **đã sửa** (thêm thanh ghi RLMatrix 2–4, RLMUX 2–4) | Đã làm 2026-11-25 |
| MP-04 | Số đo giả lập theo kích thích đọc ngược từ DO đã ghi (`stm32_cases`), không theo mã bài, không lấy từ dải tiêu chuẩn | Đã có |
| MP-05 | Kịch bản lỗi trên đường truyền: timeout, mất cáp, phản hồi sai | Đã có |

### 5.12. Báo cáo, lịch sử, xuất file

| Mã | Yêu cầu | Trạng thái |
|---|---|---|
| BC-01 | Trang Lịch sử: danh sách phiên, lọc theo ngày/serial/kết quả, xem chi tiết | Chưa có ❓ |
| BC-02 | Xuất biên bản kiểm tra (PDF / Excel / in) theo mẫu ❓ | Chưa có ❓ |
| BC-03 | Nội dung biên bản: thông tin khối, người kiểm, giá thử, từng tham số (yêu cầu, đo được, kết luận), ghi chú giá trị mặc định/chưa đo | Chưa có ❓ |

## 6. Yêu cầu an toàn

| Mã | Yêu cầu | Trạng thái |
|---|---|---|
| AT-01 | Không tự động ghi khi mở cổng, kết nối lại, đổi nguồn, khởi động lại; không tự ghi cả mảng zero | Đã có |
| AT-02 | Không retry lệnh (`retries = 0`); lỗi → trạng thái đầu ra "chưa biết", người vận hành tự quyết | Đã có |
| AT-03 | Tách hai mức an toàn: **an toàn tín hiệu** (matrix nhả, mọi MUX kênh hở, DAC 0; dùng giữa các bài) và **an toàn toàn bộ** (thêm `Power = 0`; dùng khi kết thúc/dừng/lỗi nguồn, CB-16) | Đã làm 2026-11-25 |
| AT-04 | **Ngắt trước đóng sau**: bước vừa nhả vừa đóng rơ-le → ghi phần nhả, chờ `break_ms`, rồi đóng. Vì đã bỏ D02, `break_ms` và `di_update_ms` phải được **đặt tay trong `hardware.py`** lớn hơn chu kỳ vòng lặp CPU (sau khi sửa firmware) cộng thời gian nhả rơ-le | Đã có cơ chế ❗ giá trị hiện tại `break_ms` = `di_update_ms` = 1500 ms, cần chỉnh theo chu kỳ CPU thật ❓ |
| AT-05 | Liên động: không rơ-le AC 36 V nào (3 pha) được đóng cùng lúc với rơ-le AC 22 V nào (3 pha) | Đã làm 2026-11-25 |
| AT-06 | Cấm dùng các bit firmware tự bật khi `Mode ≠ 1`/reset (`Power` bit 7–9) | Đã có |
| AT-07 | Chặn kênh MUX ≥ 32 ở mọi đường ghi, cho cả 4 RLMUX (firmware bo MUX không kiểm và sẽ không sửa) | Đã làm 2026-11-25 |
| AT-08 | Chỉ ghi các thanh ghi cho phép; không ghi DataO1/O2 (encoder), DataO3, CDT/DataT, index 0; không ghi ngoài bản đồ | Đã có |
| AT-09 | PC chỉ gửi request tới slave của CPU; mọi request tới ID bo con bị từ chối (trừ "Đọc thử" chỉ đọc) | Đã có |
| AT-10 | Tín hiệu/bo `unsupported` → bài BLOCKED trước khi gửi bất kỳ lệnh nào | Đã có |
| AT-11 | Giá thử phải có **nút dừng khẩn cấp / ngắt nguồn tay**, atomat tổng, cầu chì từng nguồn (phần mềm không thay thế) | Yêu cầu phần cứng ❓ |
| AT-12 | CPU reset giữa lượt hoặc PC mất kết nối: hiện PC không phát hiện được và rơ-le giữ nguyên trạng thái → xử lý trong firmware CPU (mục 11) | Chưa có |

## 7. Yêu cầu giao tiếp Modbus

| Mã | Yêu cầu |
|---|---|
| GT-01 | Modbus RTU qua RS485 hai dây (bộ chuyển USB–RS485), **115200 8N1**, không flow control; PC là master duy nhất của CPU |
| GT-02 | CPU slave = 8 + công tắc ID (A45: **11**); cấu hình trong `hardware.py` (`slave=`), không sửa trên giao diện |
| GT-03 | Mã hàm: **FC03** đọc toàn bộ DI từ địa chỉ 1 (CPUv1.1: 42 word); **FC06** ghi 1 word; **FC16** ghi vùng liên tục |
| GT-04 | Địa chỉ zero-based = chỉ số mảng; byte order big-endian; CRC16 Modbus do Qt tính |
| GT-05 | Một giao dịch tại một thời điểm; timeout mặc định 1000 ms; timeout/phản hồi sai → đóng cổng |
| GT-06 | Xác minh ACK ghi: FC06 so địa chỉ + giá trị echo; FC16 so địa chỉ + số lượng |
| GT-07 | Dữ liệu đọc hợp lệ khi đúng slave, địa chỉ bắt đầu, đủ số word; hết hạn sau 2000 ms hoặc khi lỗi/ngắt |
| GT-08 | Tự đọc định kỳ chỉ dùng FC03 dạng đọc nền; không bao giờ poll bằng cách ghi |
| GT-09 | Mã hóa: ADC `int16 / 100` V; DAC `V_PA4 = 1,62 − DAC_val/1000 × 1,55`; điện trở 2 bit đơn vị + 14 bit giá trị; mỗi word MUX: byte thấp = kênh MUX1, byte cao = kênh MUX2 của bo đó |
| GT-10 | Bản đồ thanh ghi CPU bản sửa: thêm word cho RLMatrix 2–4 và RLMUX 2–4 (đề xuất ở mục 11). PC chỉ được ghi trong bản đồ đã khai báo. **Cần sửa** sau khi chốt firmware |

Chi tiết khung byte và bản đồ thanh ghi hiện tại: `docs/02_GIAO_THUC_MODBUS.md`.

## 8. Yêu cầu phi chức năng

| Mã | Yêu cầu |
|---|---|
| PN-01 | Python + PySide6 (Qt Widgets + QML), chạy trên Windows; môi trường Conda `qt_env` |
| PN-02 | Giao diện tiếng Việt; không chặn GUI thread (I/O bất đồng bộ, lưu file trong worker) |
| PN-03 | Hỗ trợ bàn phím, đổi kích thước cửa sổ, DPI; trạng thái bận/lỗi/mất kết nối rõ ràng |
| PN-04 | Không phân nhánh theo tên giá thử/mã bài trong giao diện và bộ chạy bài; ID ổn định làm khóa, tên tiếng Việt chỉ để hiển thị |
| PN-05 | Kiểm thử tự động bằng `unittest` không cần phần cứng, không mở COM thật; có cấu hình thứ hai để kiểm hồi quy. Khi bỏ tính năng, gỡ test tương ứng và giữ toàn bộ test còn lại đạt |
| PN-06 | Preview từng màn hình với dữ liệu giả (`tests/preview_*.py`) |
| PN-07 | Style thống nhất: `common.qss` toàn ứng dụng, QSS trang chỉ ghi đè phần riêng |
| PN-08 | Không lưu mật khẩu thật trong mã/log; giữ ổn định namespace QSettings và định danh lưu phiên |
| PN-09 | Backup ZIP toàn project trước thay đổi lớn; `PROGRESS.md` là nhật ký duy nhất |
| PN-10 | Thời gian một lượt 24 bài: ❓ (phụ thuộc chu kỳ vòng lặp CPU sau khi sửa firmware; riêng P01 giữ 2 phút) |

## 9. Phần cứng và phân bổ tín hiệu giá thử A45

### 9.1. Thiết bị

| Thiết bị | Số lượng | Slave ID (bus nội bộ CPU) | Firmware |
|---|---|---|---|
| CPU STM32F407 `CPUv1.1 For DK_QDT` | 1 | 11 trên bus PC (8 + công tắc ID) | **Sửa** (mục 11) |
| RLPW 12 rơ-le nguồn | 1 | 3 | Giữ nguyên |
| RLMatrix 8 vào × 4 ra | 4 | 6, 7, 8, 9 ❓ | Chỉ sửa ID |
| RLMUX 2 kênh × (32 vào → 1 ra) | 4 | 10, 11, 12, 13 | Chỉ sửa ID |
| Module đo dòng AC (đo 1 pha) | 1 | 5 ❓ (phải < 16) | trên bus USART1; CPU đọc, đẩy lên DI `I_AC` |
| Module đo dòng DC (nguồn +27 V) | 1 | 14 ❓ | như trên → DI `I_DC` |
| Module đo áp AC (1 module cho 3 pha, đo áp pha) | 1 | 15 ❓ | như trên → DI `U_AC`; chọn pha bằng RLMUX 2 (mục 9.5) |
| Mạch đệm + khuếch đại DAC (có tầng trừ, ra được mức âm) | 1 | — | từ chân PA4 của CPU, đưa vào bo matrix |
| Bộ tạo xung 10 kHz 4,5 Vpp | 1 | — | có sẵn, chỉ đóng/nhả qua bo matrix |
| Nguồn ±12 V, ±5 V | | — | **luôn cấp** cho CPU và các bo con; không qua rơ-le, không cấp vào XP1 |
| Bo switch, bo HMI | 0 | (1, 4) | không lắp; firmware CPU sửa để không gửi tới |

### 9.2. Tổng hợp tín hiệu

| Hạng mục | Số lượng | Chi tiết |
|---|---|---|
| Rơ-le nguồn (RLPW) | **9 / 12** | AC 36 V × 3 pha, AC 22 V × 3 pha, +27 V, +15 V, −15 V |
| Chân XP1 cấp tín hiệu (qua RLMatrix) | **13 / 16** | 4, 12, 13, 15, 22, 23, 32, 40, 41, 42, 43, 44, 54 |
| Nguồn tín hiệu đưa vào matrix | 7 | +3 V, −3 V, đất, DAC, xung 10 kHz, 27 V, 5 V |
| Chân XP1 đo qua RLMUX → ADC | **13** | 14, 25, 26, 29, 34, 37, 48, 49, 50, 51, 52, 56, 63 |
| Số đo từ module ngoài qua CPU | 3 loại | dòng AC, dòng DC (+27 V), áp AC pha A/B/C (một module, chọn pha) |
| Số đo nhập tay | 3 | tần số pha A/B/C (oxilo) |
| Bài / bước / phép kiểm | 24 / 42 / 50 | |

### 9.3. Rơ-le nguồn RLPW (ID 3, thanh ghi `Power`)

Bit 7–9 bị firmware CPU tự bật khi `Mode ≠ 1`/reset nên **để trống**; còn đúng 9 bit dùng được = 9 rơ-le cần dùng
(không còn dự phòng). Đề xuất:

| Bit | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7–9 | 10 | 11 |
|---|---|---|---|---|---|---|---|---|---|---|
| Nguồn | AC 36 V A | AC 36 V B | AC 36 V C | AC 22 V A | AC 22 V B | AC 22 V C | +27 V | **để trống** | +15 V | −15 V |

- Liên động: không rơ-le AC 36 V nào được đóng cùng lúc với rơ-le AC 22 V nào (nhóm 3 pha × 3 pha).
- P01 chuyển 36 V → 22 V: nhả cả 3 pha 36 V, chờ `break_ms`, rồi đóng cả 3 pha 22 V.
- ❓ Ba pha của một nguồn có cần đóng đồng thời tuyệt đối không? Ba bit cùng một word nên CPU gửi trong một khung, bo
  RLPW đặt GPIO gần như cùng lúc.

### 9.4. Cấp tín hiệu vào XP1 (4 RLMatrix)

Mỗi bo chỉ có 4 đầu ra mà cần 13 chân, nên **cần đủ 4 bo**. Phân bổ (giữ như hiện tại):

| Bo | Đầu vào (nguồn) | Đầu ra (chân XP1) |
|---|---|---|
| ID 6 | 1 = +3 V, 2 = −3 V, 3 = DAC, 4 = đất | 1 = 40, 2 = 41, 3 = 42, 4 = 22 |
| ID 7 | 1 = +3 V, 2 = −3 V, 3 = đất, 4 = xung 10 kHz | 1 = 32, 2 = 54, 3 = 43, 4 = 44 |
| ID 8 | 1 = 27 V, 2 = đất, 3 = 5 V | 1 = 4, 2 = 12, 3 = 13, 4 = 15 |
| ID 9 | 1 = đất | 1 = 23; 2–4 dư |

| Chân | Mức cần | Bài |
|---|---|---|
| 40 | DAC 0,02 / 0,5 / ±0,4 V; ±3 V; đất | P04, P07, P17, mục V |
| 41 | DAC ±0,6 / 0,4 / −0,3 V; ±3 V; đất | P05, P08, P18, mục V |
| 42 | DAC 0,09 / 0,14 / 0,16 / 0,25 / 0,4 V; ±3 V; đất | P06, P09, P12, P19, mục V |
| 22 | ±3 V, 0 | P10, P13, P15 |
| 32 | ±3 V, 0 | P11, P14, P16 |
| 54 | ±3 V | P21 |
| 43, 44 | xung 10 kHz (**một nguồn chung**, cùng đầu vào 4 của bo 7) | P10–P12 |
| 4 | 27 V (27V-KOM) | P20–P24 (mục V) |
| 12, 15 | đất (lệnh mức 0) | P22, P20 |
| 13 | 5 V | P23, P24 |
| 23 | đất | P21 |

- **DAC**: một kênh (PA4 → mạch đệm + khuếch đại có tầng trừ → đầu vào 3 bo 6), dải cần −0,6…+0,6 V, 11 mức khác
  nhau, nhỏ nhất 0,02 V. Không bước nào cần hai chân có mức DAC khác nhau cùng lúc. Cần đo hiệu chuẩn hệ số/offset ❓.
- Đi dây nguồn chung: +3 V, −3 V vào bo 6 và 7; đất vào cả 4 bo.
- Nhiều chân cấp cùng lúc nhất: P21 có 6 chân (4, 40, 41, 42, 23, 54).
- ❓ Rơ-le bo matrix có chịu được dòng của lệnh 27 V / 5 V không.

### 9.5. Đo lường: RLMUX → ADC và module ngoài

**Dải ADC của CPU** (theo firmware; firmware hiện gửi `V × 100`, bước 0,01 V cho mọi kênh):

Bo CPU dùng được đủ 5 kênh **ADC0–ADC4** (người dùng xác nhận 2026-11-25). 1101K chỉ cần hai kênh:

| ADC | Chân | Dải | Dùng cho 1101K |
|---|---|---|---|
| ADC0 | PB1 | ±100 V | dự phòng |
| ADC1 | PB0 | ±50 V | dự phòng |
| ADC2 | PC4 | ±24 V | dự phòng |
| ADC3 | PC5 | ±12 V | **chân ra lớn** (đến ±9 V), qua RLMUX 1 / MUX1 |
| ADC4 | PA7 | ±7,5 V | **chân ra nhỏ** (0–0,45 V, dung sai ±0,05 V), qua RLMUX 1 / MUX2 |

**Phân bổ RLMUX** (mỗi RLMUX có MUX1, MUX2; mỗi MUX 32 vào → 1 ra; kênh 31 = hở hết; mỗi đầu ra MUX nối riêng vào
một đầu vào đo, không nối chung hai đầu ra MUX):

| RLMUX | Kênh MUX | Đầu ra nối tới | Kênh vào |
|---|---|---|---|
| RLMUX 1 (ID 10, DO `MUX`) | MUX1 | ADC3 (±12 V) | 0 = 14XP1, 1 = 26, 2 = 29, 3 = 49, 4 = 50, 5 = 51, 6 = 52, 7 = 56, 8 = 63; 9–30 dư |
| RLMUX 1 (ID 10, DO `MUX`) | MUX2 | ADC4 (±7,5 V) | 0 = 25XP1, 1 = 34, 2 = 37, 3 = 48; 4–30 dư |
| RLMUX 2 (ID 11, DO `MUX2`) | MUX1 | đầu vào module đo áp AC | 0 = pha A, 1 = pha B, 2 = pha C (áp pha); 3–30 dư |
| RLMUX 2 (ID 11, DO `MUX2`) | MUX2 | không dùng (đo áp pha, không cần dây thứ hai) | luôn ở kênh hở 31 |
| RLMUX 3, 4 (ID 12, 13; DO `MUX3`, `MUX4`) | — | dự phòng, có trong bản đồ; CPU không gửi khi chưa dùng | |

Lý do chia: 9 chân có đáp ứng tới ±9 V cần ADC ±12 V; 4 chân chỉ có mức nhỏ (25XP1 = 0 ± 0,2 V; 34, 37, 48 từ 0,115
đến 0,45 V) dùng ADC có dải hẹp nhất. 26XP1 có cả mức 0 V và ±4,5 V nên để ở ADC3. Nếu tín hiệu nhỏ bị lỗi và vượt
±7,5 V thì ADC4 bão hòa, kết quả vẫn FAIL đúng.

**Độ phân giải**: với `V × 100`, chân nhỏ (±0,05 V) chỉ còn 5 bước dung sai. Vì firmware CPU sẽ sửa, đề xuất
**ADC3 và ADC4 gửi `V × 1000` (mV)**: ±12 000 và ±7 500 vẫn vừa `int16`. Phần mềm chỉ đổi hệ số `scale` trong JSON ❓.

**Số đo từ module ngoài** (dòng AC 1 pha, dòng DC nguồn +27 V, áp AC): module gửi về CPU **qua RS485**, CPU đọc, giải
mã và đặt vào **thanh ghi DI riêng** `I_AC`, `I_DC`, `U_AC` kèm bit hợp lệ và bộ đếm cập nhật (bản đồ ở mục 11.3);
PC chỉ đọc bằng FC03 như các số đo khác. Module nằm **chung bus USART1** với các bo con (mục 11.1): mỗi module thêm
thời gian vào vòng lặp CPU, module không trả lời làm vòng lặp chậm thêm `t_timeout`. Bộ đếm cập nhật giúp PC biết số đo
là mới, không phải giá trị cũ còn sót.

**Đo áp AC 3 pha bằng một module — đã chọn phương án A** (người dùng 2026-11-25; rơ-le RLMUX chịu được 22 V AC; đo
**áp pha**):
- Pha A/B/C nối vào kênh 0/1/2 của MUX1 trên **RLMUX 2** (bo dành riêng cho AC, tách khỏi bo đo tín hiệu nhỏ); đầu ra
  MUX1 vào module đo áp.
- Phần mềm đọc từng pha: chọn kênh → chờ `mux_settle_ms` + thời gian cập nhật module + `di_update_ms` → đọc `U_AC` (kiểm
  bộ đếm cập nhật đã tăng) → kênh kế tiếp → cuối cùng trả MUX1 về kênh hở 31.
- Cần thêm tham số **thời gian ổn định riêng cho từng số đo** (ví dụ `settle_ms` của `U_AC`) ❓ giá trị theo module.
- Phương án đã loại: B (đầu vào dư của bo matrix ID 9), C (ba module đo áp).

### 9.6. Nguồn giữ suốt lượt kiểm tra

- Sau P01 (AC 22 V 3 pha) và P02 (+27, +15, −15 V), **nguồn được giữ nguyên** qua P03–P24 để khối có nguồn làm việc.
- Giữa các bài P03–P24 chỉ nhả tín hiệu (matrix, MUX về kênh hở, DAC = 0); **không ngắt nguồn**.
- Yêu cầu phần mềm tương ứng: mục 5.4 (CB-14 đến CB-18).

## 10. Danh mục bài kiểm tra khối 1101K-10

Nguồn: `docs/nguon/BAI_KIEM_TRA_1101K.md`. Dung sai/dấu đánh dấu **(tạm)** do người dùng chỉ định ngày 2026-11-18.
Cột "Bo matrix" là các bo bài cần dùng.

| Bài | Nội dung | Kích thích | Đo / yêu cầu | Bo matrix |
|---|---|---|---|---|
| P01 | Nguồn AC 3 pha | đóng 3 rơ-le ~36 V 1000 Hz; sau 2 phút nhả 3 rơ-le 36 V, đóng 3 rơ-le ~22 V. **Giữ 22 V** sau bài | I khởi động 3 ± 0,2 A (module dòng AC, đo tại 1 s, tạm); U pha A/B/C 22 ± 2 V (tạm; một module đo áp, chọn lần lượt từng pha); tần số 1000 ± 50 Hz (nhập tay); I tiêu thụ 1,7 ± 0,2 A. Dừng lượt nếu FAIL | — |
| P02 | Nguồn DC | đóng +27, +15, −15 V. **Giữ** sau bài. (±12, ±5 V luôn cấp, không qua rơ-le) | I 1,37 ± 0,2 A (module dòng DC trên nguồn +27 V, tạm). Dừng lượt nếu FAIL | — |
| P03 | Quy không truyền cảm quá tải | — | 48XP1 0,134; 34XP1 0,255; 37XP1 0,115 (± 0,05 V) | — |
| P04 | Quá tải kênh I | 40XP1 = 0,02 / 0,5 V | 37XP1 = 0,19 / 0,35 ± 0,05 V | 6 |
| P05 | Quá tải kênh II | 41XP1 = −0,6 / 0,6 V | 34XP1 = 0,37 / 0,17 ± 0,05 V | 6 |
| P06 | Quá tải kênh III | 42XP1 = 0,16 / 0,4 V | 48XP1 = 0,25 / 0,45 ± 0,05 V | 6 |
| P07 | Động cơ M1, M2 | 40XP1 = ±3 V | 50XP1 = ±8,5 ± 0,2 V | 6 |
| P08 | Động cơ M3, M4 | 41XP1 = ±3 V | 49XP1 = ±8,5 ± 0,2 V | 6 |
| P09 | Động cơ M5, M6 | 42XP1 = ±3 V | 14XP1 = ∓9 ± 0,2 V | 6 |
| P10 | Điều khiển kênh I | xung 10 kHz vào 43, 44XP1; 22XP1 = ±3 V | 63XP1 = ∓6,5 ± 0,2 V | 6, 7 |
| P11 | Điều khiển kênh II | xung vào 43, 44XP1; 32XP1 = ±3 V | 56XP1 = ∓6,5 ± 0,2 V | 7 |
| P12 | Điều khiển kênh III | xung vào 43, 44XP1; 42XP1 = ±3 V | 14XP1 = ∓8,5 ± 0,2 V (tạm cho nhánh thiếu dung sai) | 6, 7 |
| P13 | Quy không kênh I | 22XP1 = 0 V | 26XP1 = 0 ± 0,2 V | 6 |
| P14 | Quy không kênh II | 32XP1 = 0 V | 25XP1 = 0 ± 0,2 V | 7 |
| P15 | Quá tải kênh I (Δn-I) | 22XP1 = ±3 V | 26XP1 = ±4,5 ± 0,2 V | 6 |
| P16 | Quá tải kênh II (Δn-II) | 32XP1 = ±3 V | 26XP1 = ±4,5 ± 0,2 V (nghi vấn: có thể là 25XP1) | 7 |
| P17 | KĐ góc φ-1Г | 40XP1 = ±0,4 V | 51XP1 = ∓9 ± 0,2 V (tạm) | 6 |
| P18 | KĐ góc φ-2Г | 41XP1 = 0,4 / −0,3 V | 52XP1 = ∓9 ± 0,2 V (nghi vấn −0,3 V) | 6 |
| P19 | KĐ góc γ-Г | 42XP1 = 0,14 / 0,09 / 0,25 V | 29XP1 = 0 / −8,5 / 8,5 ± 0,2 V | 6 |
| P20 | Ngắt K1 khi có lệnh ОТКЛ ΩI | điều kiện chung mục V (4XP1 = 27 V; 40, 41, 42XP1 = 0); 15XP1 = 0 | \|50XP1\| = 8,5 ± 0,2 V | 6, 8 |
| P21 | Ngắt K3 khi có lệnh ОТКЛ ΩII | mục V; 23XP1 = 0; 54XP1 = ±3 V | 49XP1 = ±8,5 ± 0,2 V | 6, 7, 8, 9 |
| P22 | Đóng K1, K3 khi có lệnh CX4 | mục V; 12XP1 = 0 | 50XP1 = +8,5; 49XP1 = −8,5 ± 0,2 V (dấu tạm) | 6, 8 |
| P23 | Ngắt K2 khi không có CX3 | mục V; 13XP1 = 5 V | 50XP1 = +8 ± 0,2 V (dấu tạm; nghi vấn "không có CX3" nhưng vẫn cấp 5 V) | 6, 8 |
| P24 | Đóng K2 khi có CX3 | mục V; 13XP1 = 5 V | 49XP1 = −8 ± 0,2 V (dấu tạm) | 6, 8 |

Mỗi bước chờ ổn định 250 ms (tạm). Bài chi tiết (bước, `wait_ms`, `basis`): `benches/a45/tests.yaml`. Các bài dùng bo
matrix 7–9 chỉ chạy được trên mạch thật sau khi firmware CPU đã sửa (mục 11).

## 11. Yêu cầu đối với firmware

Mã nguồn: `D:\01_Projects\2026_DT_Chinh\PM_STM32\`. **Chỉ firmware CPU được sửa logic** (người dùng tự sửa theo bản đồ
dưới đây); firmware bo con chỉ đổi slave ID. Bản đồ để **đầy đủ mọi bo**, kể cả bo chưa dùng (dự phòng); bo không dùng
thì CPU không gửi Modbus tới để không tốn thời gian vòng lặp.

### 11.1. Địa chỉ trên bus nội bộ USART1 (CPU làm master)

| Slave ID | Thiết bị | Thanh ghi CPU nguồn (DO, mục 11.2) | Khung CPU gửi | Dùng cho 1101K |
|---|---|---|---|---|
| 1 | bo switch | `SW01`, `SW02` (9–10) | — | không lắp, **không gửi** |
| 3 | RLPW | `Power` (15) | FC06 reg 0 | có |
| 4 | bo HMI | — | — | không lắp, **không gửi** |
| 6 | RLMatrix 1 | `Matrix[2]` (21–22) | FC16 reg 0–1 | có |
| 7 | RLMatrix 2 | `Matrix2[2]` (23–24) | FC16 reg 0–1 | có |
| 8 | RLMatrix 3 | `Matrix3[2]` (25–26) | FC16 reg 0–1 | có |
| 9 | RLMatrix 4 | `Matrix4[2]` (27–28) | FC16 reg 0–1 | có |
| 10 | RLMUX 1 | `MUX` (11) | FC06 reg 0 | có (đo XP1 → ADC3/ADC4) |
| 11 | RLMUX 2 | `MUX2` (12) | FC06 reg 0 | có (chọn pha cho module đo áp AC) |
| 12 | RLMUX 3 | `MUX3` (13) | FC06 reg 0 | dự phòng |
| 13 | RLMUX 4 | `MUX4` (14) | FC06 reg 0 | dự phòng |
| 5 ❓ | Module đo dòng AC | — | CPU đọc (FC03/04 ❓) | có → DI `I_AC` |
| 14 ❓ | Module đo dòng DC (+27 V) | — | CPU đọc | có → DI `I_DC` |
| 15 ❓ | Module đo áp AC | — | CPU đọc | có → DI `U_AC` |

- Module đo dùng **chung bus USART1** với các bo con (người dùng chốt 2026-11-25). ❓ Slave ID 5, 14, 15 là đề xuất;
  giao thức, thanh ghi và mã hóa số đo của từng module lấy theo tài liệu module.
- **Ràng buộc firmware:** mọi slave ID trên USART1 phải **< 16**. Firmware CPU dùng ID làm chỉ số các mảng
  `Error_M`, `ReceivedFrame`, `ReceivedData` có kích thước `MB_MASTER_TOTAL_SLAVE_NUM = 16` (`mbconfig.h`); ID ≥ 16 ghi
  tràn RAM. ID còn trống: 2, 5, 14, 15.
- Bus USART1 tách khỏi bus PC (USART2), nên RLMUX 2 có ID 11 trùng số với slave CPU trên bus PC cũng không xung đột.
- Mỗi khung trên USART1 tốn vài ms + `Delay`; thiết bị có trong danh sách gửi mà không trả lời làm vòng lặp chậm thêm
  `t_timeout` (100 ms). Chu kỳ vòng lặp sau khi sửa: ❓ (đo thực tế, dùng `LoopCnt`).

### 11.2. Bản đồ mảng ghi DO (`mod_buf_to_write`, PC ghi FC06/FC16)

Người dùng chọn (2026-11-25) **gom các thanh ghi cùng loại cạnh nhau** thay vì thêm ở cuối. Đây là **bản đồ mới, không
tương thích CPUv1.1** (từ index 12 trở đi đã dời chỗ). Phía PC **sửa thẳng bản đồ** theo bản này (CF-05); phần mềm PC
và firmware CPU phải cùng phiên bản.

**Đã sửa trong firmware** `D:\01_Projects\2026_DT_Chinh\PM_STM32\CPUv1.1 For DK_QDT` (2026-11-25; sao lưu trước khi sửa:
`.backup/PM_STM32_CPUv1.1_2026-11-25_10-21-27_UTC+07_before-register-map-v2.zip`; đã biên dịch thử bằng ARMCC: 0 lỗi;
kiểm index từng trường lúc biên dịch: đạt). Chỉ 4 file:
- `Inc/System_Register.h`: struct DO/DI theo bảng 11.2, 11.3 (thứ tự khai báo = index Modbus vì `main.c` chép nguyên
  mảng bằng `memcpy`); `Null`/`Mode`/`Plan` giữ ở 0–2; macro `DO_IDX(tên)`; địa chỉ bo con (`MUX_board_add` 0x02 → 0x0A,
  thêm RLMatrix 2–4 = 0x07–0x09, RLMUX 2–4 = 0x0B–0x0D); cờ build `USE_MATRIX2..4`, `USE_MUX2..4` (hiện RLMatrix 2–4 và
  RLMUX 2 = 1, RLMUX 3–4 = 0); bit `BERR_*` của `BoardErr`.
- `Inc/main.h`: `NUM_HAFTWORD_TO_WRITE` / `NUM_HAFTWORD_TO_READ` 50 → **64** (struct DI mới 54 word).
- `Src/main.c`: `DREG_HOLDING_NREGS` 128 → 64 (ghi ngoài mảng → exception 02, không đè RAM); bỏ gửi lệnh tắt LED tới HMI
  và `SW01`/`SW02` tới bo switch (để lại dạng chú thích); gửi `Matrix2..4`, `MUX2..4` theo cờ `USE_*`; cập nhật
  `BoardErr`, `LoopCnt`, `ModeEcho` mỗi vòng; `BootId` lấy từ bộ RNG phần cứng khi khởi động (`Read_boot_id`); 3 index
  viết cứng (DataO1, DataO2, CDT) đổi sang `DO_IDX`.
- `Src/stm32f4xx_it.c`: 2 index viết cứng (DataO4, DataO5) đổi sang `DO_IDX`.

**Chưa làm trong firmware:** đọc 3 module đo thật (FW-13: chưa có giao thức module; tạm `MODULE_PLACEHOLDER 1` gán
`I_AC`, `I_DC`, `U_AC` = giá trị chuẩn theo bit `Power`, `MeasValid` = 7, bộ đếm tăng mỗi vòng — **không phải số đo**); watchdog (FW-15); ADC theo mV (FW-16). Đường HMI khi `Mode ≠ 1` (`HMI_processing`) giữ nguyên.

| Index | Tên | Ý nghĩa / bo nhận | PC ghi? |
|---|---|---|---|
| 0 | `Null` | không dùng | không |
| 1 | `Mode` | `1` = chạy theo PC | có |
| 2 | `Plan` | `2` = Test | có |
| 3–5 | `Block`, `Cabinet`, `Status` | định danh/hiển thị | không |
| 6 | `DisplayOut` | LED mặt máy | không |
| 7 | `DAC_val` | DAC PA4 (`int16`) → mạch đệm/khuếch đại → RLMatrix 1 đầu vào 3 | có |
| 8 | `DOUT` | 10 chân DOUT của CPU | có (1101K không dùng) |
| 9–10 | `SW01`, `SW02` | bo switch ID 1 (không lắp) | không |
| **11** | **`MUX`** | **RLMUX 1 (ID 10)**: byte thấp = kênh MUX1, byte cao = kênh MUX2 | có |
| **12** | **`MUX2`** | **RLMUX 2 (ID 11)**, cùng mã hóa | có |
| **13** | **`MUX3`** | **RLMUX 3 (ID 12)**, dự phòng | có |
| **14** | **`MUX4`** | **RLMUX 4 (ID 13)**, dự phòng | có |
| **15** | **`Power`** | **RLPW (ID 3)**, bit 0–11 → RL1–RL12 | có |
| 16–17 | `DataO1`, `DataO2` | encoder (tự xóa) | không |
| 18 | `DataO3` | SSI | không |
| 19–20 | `DataO4`, `DataO5` | dự phòng / `Pulse_out` | không |
| **21–22** | **`Matrix[2]`** | **RLMatrix 1 (ID 6)**, 32 bit → RL1–RL32 | có |
| **23–24** | **`Matrix2[2]`** | **RLMatrix 2 (ID 7)** | có |
| **25–26** | **`Matrix3[2]`** | **RLMatrix 3 (ID 8)** | có |
| **27–28** | **`Matrix4[2]`** | **RLMatrix 4 (ID 9)** | có |
| 29 | `CDT` | cấu hình UART ngoài | không |
| 30–39 | `DataT[10]` | chuỗi phát UART ngoài | không |
| 40–63 | — | dự phòng (ghi được nhưng firmware không dùng) | không |

Bo nào không dùng thì tắt cờ `USE_*` tương ứng trong `System_Register.h` rồi build lại: CPU không gửi tới bo đó, vòng
lặp không mất `t_timeout`.

### 11.3. Bản đồ mảng đọc DI (`mod_buf_to_read`, PC đọc FC03 từ index 1)

Gom số đo về một khối: ADC, điện trở, rồi số đo module ngay sau; khối trạng thái ở cuối. Firmware không có index DI
viết cứng nên chỉ cần đổi struct. PC đọc một lượt index 1–53.

| Index | Tên | Nội dung | Mã hóa |
|---|---|---|---|
| 0 | `Null` | | |
| 1–6 | `Mode`, `Plan`, `Block`, `Cabinet`, `Status`, `DisplayIN` | như CPUv1.1 (`Mode` luôn 0, xem `ModeEcho`) | |
| 7 | `ADC0_val` | ±100 V | `int16` × 0,01 V |
| 8 | `ADC1_val` | ±50 V | `int16` × 0,01 V |
| 9 | `ADC2_val` | ±24 V | `int16` × 0,01 V |
| 10 | `ADC3_val` | ±12 V (RLMUX 1 / MUX1) | `int16` × 0,001 V nếu làm FW-16, nếu không × 0,01 V |
| 11 | `ADC4_val` | ±7,5 V (RLMUX 1 / MUX2) | như trên |
| 12 | `Ohm_val` | điện trở | 2 bit đơn vị + 14 bit giá trị |
| **13** | **`I_AC`** | dòng AC 1 pha (module ID 5 ❓, `MOD_I_AC_add`) | `int16`, mA |
| **14** | **`I_DC`** | dòng DC nguồn +27 V (module ID 14 ❓, `MOD_I_DC_add`) | `int16`, mA |
| **15** | **`U_AC`** | áp AC pha đang chọn trên RLMUX 2 (module ID 15 ❓, `MOD_U_AC_add`) | `int16`, 0,01 V |
| **16** | **`MeasValid`** | bit 0 = `I_AC`, bit 1 = `I_DC`, bit 2 = `U_AC` hợp lệ (lần đọc module gần nhất thành công) | bit |
| **17** | **`Cnt_I_AC`** | tăng 1 mỗi lần đọc module dòng AC thành công | `uint16`, quay vòng |
| **18** | **`Cnt_I_DC`** | như trên, module dòng DC | `uint16` |
| **19** | **`Cnt_U_AC`** | như trên, module áp AC | `uint16` |
| 20 | `DIN` | 10 chân DIN | bit |
| 21–25 | `DataI1…DataI5` | encoder, SSI | |
| 26 | `CDN` | dự phòng | |
| 27–49 | `DataR1[5]`, `DataR2[5]`, `DataR3[8]`, `DataR4[5]` | chuỗi nhận 4 cổng RS422 | |
| **50** | **`BoardErr`** | 1 = thiết bị không trả lời ở vòng gần nhất (chỉ xét bo đang gửi theo cờ `USE_*`). bit 0 RLPW; 1–4 RLMatrix 1–4; 5–8 RLMUX 1–4; 9 module I_AC; 10 module I_DC; 11 module U_AC (9–11 đặt khi `Meas_ok` thiếu bit tương ứng; với `MODULE_PLACEHOLDER 1` luôn 0) | bit |
| **51** | **`LoopCnt`** | đếm vòng lặp chính (PC tính chu kỳ vòng lặp, biết số đo đã mới hơn lệnh) | `uint16`, quay vòng |
| **52** | **`ModeEcho`** | `Mode` CPU đang áp dụng thật (`Modbus_DO.Mode`); sau khi CPU reset = 0 | |
| **53** | **`BootId`** | số ngẫu nhiên (RNG phần cứng) lấy mỗi lần CPU khởi động, khác 0: PC phát hiện CPU reset giữa lượt | `uint16` |
| 54–63 | — | dự phòng | |

Phía PC dùng các thanh ghi mới để: chỉ nhận số đo module khi bộ đếm tương ứng đã tăng sau lệnh chọn pha; phát hiện CPU reset (`BootId` đổi hoặc `ModeEcho` ≠ 1) → dừng
lượt, trạng thái đầu ra "chưa biết" (KN-10). `BoardErr` PC không xét (2026-12-06), chỉ hiển thị.

### 11.4. Yêu cầu

**Bo con (RLPW, RLMatrix, RLMUX)**

| Mã | Yêu cầu | Mức |
|---|---|---|
| FW-01 | Mỗi bo một slave ID riêng: RLPW 3; RLMatrix 6/7/8/9; **RLMUX 10/11/12/13** (người dùng chốt 2026-11-25). Chỉ đổi hằng `SLAVE_ADDRESS`, không đổi logic | Bắt buộc |
| FW-02 | Bo con không thay đổi gì khác: chỉ nhận lệnh từ CPU và thực thi. Các hạn chế giữ nguyên (RLMUX không kiểm kênh < 32 → PC tự chặn; không báo lỗi, không watchdog) | Ràng buộc |

**CPU (`CPUv1.1 For DK_QDT`, bản sửa)**

| Mã | Yêu cầu | Trạng thái |
|---|---|---|
| FW-10 | Mảng DO/DI 64 word theo bản đồ 11.2, 11.3; `REG_HOLDING_NREGS` = kích thước mảng (không ghi đè RAM) | **Đã sửa** |
| FW-11 | Mỗi vòng gửi `Matrix2..4` tới ID 7, 8, 9 (FC16) và `MUX` tới ID 10, `MUX2..4` tới ID 11, 12, 13 (FC06); chỉ gửi tới bo đang dùng (cờ build `USE_*`) | **Đã sửa** |
| FW-12 | Không gửi tới bo switch (ID 1) và HMI (ID 4) khi `Mode = 1` | **Đã sửa** |
| FW-13 | Đọc 3 module đo trên USART1 mỗi vòng (hoặc mỗi N vòng ❓), giải mã vào `I_AC`, `I_DC`, `U_AC`, cập nhật `MeasValid`, bộ đếm và bit 9–11 của `BoardErr` | Khung đã có 2026-11-25: `Module_update()`, biến `Meas_*`; tạm `MODULE_PLACEHOLDER = 1` (giá trị chuẩn, KHÔNG phải số đo); chờ giao thức module |
| FW-14 | Cập nhật `BoardErr` (bo con) từ `Error_M`, `LoopCnt`, `ModeEcho`, `BootId` | **Đã sửa** |
| FW-15 | Watchdog: mất lệnh PC quá N giây ❓ → về an toàn (mọi rơ-le nhả); khởi động không tự bật VDD1–3 (`Power` bit 7–9) | Chưa làm (Nên) |
| FW-16 | ADC3, ADC4 gửi `V × 1000` (mV) thay cho `V × 100` để đủ độ phân giải cho chân nhỏ (dung sai ±0,05 V) | Chưa làm ❓ |
| FW-18 | Bản đồ gom nhóm (mục 11.2): giữ `Null`/`Mode`/`Plan` ở 0–2; 5 index viết cứng đổi sang `DO_IDX(tên)` | **Đã sửa** |

## 12. Tiêu chí nghiệm thu

| Mã | Tiêu chí | Trạng thái |
|---|---|---|
| NT-01 | Toàn bộ test tự động đạt sau khi gỡ Test Modbus, UART, D02, D03; profile A45 và cấu hình thứ hai không lỗi | Chưa (sau khi sửa) |
| NT-02 | Mô phỏng tự động 24/24 PASS với bản đồ CPU mới; kịch bản lỗi cho ERROR/BLOCKED đúng | Chưa (sau khi sửa) |
| NT-03 | Trên mạch thật: D01 PASS | Chưa |
| NT-04 | Rơ-le RLPW, điểm giao 4 RLMatrix, kênh RLMUX, DAC, ADC đã kiểm bằng thiết bị đo ngoài (người dùng tự kiểm, ngoài phần mềm) | Chưa |
| NT-05 | Chạy P01–P24 trên khối thật, so với kết quả đo tay | Chưa |
| NT-06 | Thử rút cáp, timeout, mất nguồn CPU giữa lượt: phần mềm báo đúng, không tự gửi lại | Chưa |
| NT-07 | Biên bản kiểm tra xuất đúng mẫu ❓ | Chưa |

## 13. Hiện trạng, giới hạn và việc còn mở

**Đã có:** toàn bộ luồng chạy bài trên COM ảo; COM thật có cổng chặn; lưu phiên; validator profile; test tự động.

**Chưa có / giới hạn:**
- Chưa chạy bài đo nào trên mạch thật; phần cứng chưa đi dây; firmware CPU và ID bo con chưa sửa.
- Chỉ một mức DAC tại một thời điểm; tiêu chí chỉ có `nominal ± tolerance` (và trị tuyệt đối); bo matrix chỉ bố cục
  `out*8+in`.
- Lịch sử, xuất biên bản, Tổng quan, đăng nhập thật chưa có.
- Giao thức A45 v1 cũ (adapter `mock`, UART) đã gỡ khỏi phần mềm ngày 2026-12-10.

**Câu hỏi chờ người dùng quyết định** ❓
- Module đo (chung USART1): slave ID (đề xuất 5, 14, 15; bắt buộc < 16), giao thức/thanh ghi của module, thời gian cập nhật của module đo
  áp (để đặt `settle_ms`).
- ADC gửi mV (FW-16) hay giữ 0,01 V.
- Chế độ bằng tay: sau mỗi bài P03–P24 giữ nguồn hay ngắt (CB-16).
- Hệ số hiệu chuẩn DAC; rơ-le matrix chịu dòng lệnh 27 V / 5 V; 4XP1 cấp khi nào.
- Bài đo trên mạch thật có bắt buộc D01 PASS trước không (MT-02).
- Sau khi bỏ Test Modbus, có giữ nút **Về an toàn** ở màn hình chính (CB-13) và chức năng ghi thanh ghi thô ở hộp thoại
  "Hai mảng STM32" (KN-08) không.
- Giá trị `break_ms`, `di_update_ms` cho mạch thật (AT-04).

## 14. Danh sách thay đổi phần mềm cần làm

Tổng hợp các mục **Cần sửa / Bỏ** ở trên, theo thứ tự đề xuất:

| # | Thay đổi | Mã liên quan | Phạm vi chính |
|---|---|---|---|
| 1 | Đổi toàn bộ `status` trong `configs/a45/hardware.json` thành `verified` | CF-06 | `hardware.json` |
| 2 | Bỏ D02 và D03 khỏi tự kiểm tra; bỏ điều kiện D02 trong cổng chặn chạy thật | TK-03, TK-04, MT-02 | `system.json` (`diagnostics`), `backend.py` (`real_run_blockers`), input `loop_probe`, test |
| 3 | Bỏ chế độ UART trên thanh kết nối | KN-01 | `connection_bar.py`, `backend.py`, `communication.py`, test |
| 4 | Gỡ trang Test Modbus | CN-03, TM-01, TM-02 | `main_window.py`, `modbus_test.py`, `Backend.tool_*`, `tests/test_real_bench.py`, `preview_main --state modbus` |
| 5 | **Làm trước khi chạy phần mềm PC với firmware mới.** Sửa thẳng bản đồ CPU trong `CPU_MAPS` theo mục 11 (DO 0–39, DI 0–53, đọc FC03 1–53); theo dõi `BootId`/`ModeEcho`/`BoardErr`; `safe_state`, chặn MUX ≥ 32 cho cả 4 bo; simulator theo bản đồ mới | CF-05, KN-10, MP-03, AT-03, AT-07, GT-10 | `src/common/stm32.py`, `hardware.json`, `protocol.py`, `simulator.py`, test |
| 6 | Phân bổ lại RLPW: AC 36 V × 3, AC 22 V × 3, +27, +15, −15 V; bỏ ±12, ±5 V khỏi profile; liên động nhóm 3 pha | AT-05, mục 9.3, P01, P02 | `hardware.json`, `system.json` (tín hiệu), `1101k.json`, `mock.json` |
| 7 | Giữ nguồn qua các bài: tách an toàn tín hiệu / an toàn toàn bộ, điều kiện nguồn cho P03–P24, hiển thị trạng thái nguồn, nút Ngắt nguồn | CB-14 đến CB-18, AT-03, HT-10 | `backend.py`, `device.py`, `profiles.py` (schema), `1101k.json` (`sequences`), giao diện, test |
| 8 | Số đo từ module ngoài (`I_AC`, `I_DC`, `U_AC`) đọc qua DI; đo áp 3 pha bằng chọn kênh RLMUX 2 + thời gian ổn định riêng từng số đo; phân bổ MUX1 → ADC3, MUX2 → ADC4 | mục 9.5, 11.3, FW-13, FW-14, FW-16 | `hardware.json` (`inputs`), `protocol.py`, `profiles.py`, `simulator.py` — **sau khi chốt firmware CPU** |
| 9 | Cập nhật tài liệu `docs/`, `README.md`, `AGENTS.md`, `CLAUDE.md`, `PROGRESS.md` cho khớp | — | tài liệu |
