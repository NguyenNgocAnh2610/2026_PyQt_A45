# Quy trình chuyển phần mềm sang giá thử mới

Hướng dẫn từng bước khi dùng lại phần mềm cho một giá thử hoặc khối kiểm tra khác
(bo con, đi dây, bài, tín hiệu, dải cho phép thay đổi). Tài liệu này chỉ nêu
**quy trình**. Ý nghĩa từng trường xem [06 Cấu hình](06_CAU_HINH_PROFILE.md);
thanh ghi STM32 xem [02 Giao thức](02_GIAO_THUC_MODBUS.md). Bổ sung dần khi
phần mềm hoàn thiện (mục 9).

## Mục lục

- [1. Xác định mức độ thay đổi](#1-xác-định-mức-độ-thay-đổi)
- [2. Tạo thư mục giá thử](#2-tạo-thư-mục-giá-thử)
- [3. Điền cấu hình (theo thứ tự)](#3-điền-cấu-hình-theo-thứ-tự)
  - [3a. Phân bổ bit khi phần cứng chưa đi dây](#3a-phân-bổ-bit-khi-phần-cứng-chưa-đi-dây)
- [4. Nạp, chạy mô phỏng và kiểm tra](#4-nạp-chạy-mô-phỏng-và-kiểm-tra)
- [5. Ghép mạch thật](#5-ghép-mạch-thật)
- [6. Nhãn cố định trong mã](#6-nhãn-cố-định-trong-mã)
- [7. Khi khai báo không đủ — phải sửa mã](#7-khi-khai-báo-không-đủ--phải-sửa-mã)
- [8. Danh sách kiểm tra nhanh](#8-danh-sách-kiểm-tra-nhanh)
- [9. Giới hạn hiện tại và lịch sử tài liệu](#9-giới-hạn-hiện-tại-và-lịch-sử-tài-liệu)

## 1. Xác định mức độ thay đổi

| Tình huống | Cần làm |
|---|---|
| Cùng giá thử, chỉ thêm/bớt bài, đổi dung sai, thời gian chờ | Chỉ sửa `tests.yaml` (mục 3.2) |
| Vẫn dùng CPU STM32 firmware CPUv1.1 gom nhóm; khác bo con, đi dây, khối, tín hiệu | Thư mục giá thử mới: `hardware.py` + `tests.yaml` + `mock.yaml` (mục 2–4), sửa vài nhãn Login (mục 6) |
| Loại bo/thao tác chưa có (xung, đo tần số, UART/SSI…), tiêu chí khác `nominal ± tolerance` | Khai báo + sửa mã (mục 7) |
| MCU hoặc bản đồ thanh ghi chưa có trong `CPU_MAPS` | Khai báo + thêm bản đồ/sửa mã tầng giao thức (mục 7) |

Gom đủ tài liệu trước khi làm: danh sách bài đo, sơ đồ chân, bản đồ thanh ghi, hệ số đo/DAC, trình tự cấp/ngắt
nguồn. Thông số chưa biết thì ghi lại; **không lấy thông số của giá thử cũ áp sang**. Cách đã dùng cho A45: lập một
phiếu hỏi tạm trong `docs/` (mỗi mục có phương án gợi ý), người phụ trách phần cứng điền, rồi chuyển kết quả vào cấu
hình và xóa phiếu.

## 2. Tạo thư mục giá thử

1. Sao chép `benches/a45/` thành `benches/<gia_thu_moi>/`. **Không sửa `benches/a45/`** cho giá thử khác: test hồi
   quy dựa vào nó.
2. Đưa tài liệu bài đo gốc vào `docs/nguon/` (ví dụ `docs/nguon/BAI_KIEM_TRA_<KHOI>.md`, giữ nguyên nội dung) để
   truy vết; ghi tên vào `target.source_file` và thêm vào `docs/README.md`.

## 3. Điền cấu hình (theo thứ tự)

| Bước | File | Việc cần làm |
|---|---|---|
| 3.1a | `hardware.py` | **Đọc firmware CPU**: so struct DO/DI trong `System_Register.h` với `CPU_V11` (thứ tự trường = index, kích thước mảng, bo nào được gửi); khớp thì giữ `cpu_map='CPUv1.1'`, khác thì thêm bản đồ mới (mục 7). Slave = 8 + công tắc ID. Đọc firmware bo con: slave ID, mỗi thanh ghi điều khiển gì, có kiểm giới hạn không (RLMUX không kiểm kênh < 32 → `MuxLayout(channels=32)`) |
| 3.1 | `hardware.py` | `id`, `name`, `subtitle`, `connector`, `slave`, thời gian chờ; khai báo rơ-le (`Relay`), bo matrix (`Matrix` + `sources`, `dac`), kênh đo (`Adc`, `Module`, `Meter`, `Manual`), trạng thái (`Status`, `Link`, `MeterLink`). Khi cần: `selectors` (rơ-le chọn mức chỉ đổi khi rơ-le đóng/cắt đang cắt), `DacMux` (DAC phân phối qua một cây RLMUX thay vì bo matrix), `Source(enable=…)` (nguồn phải bật trước khi nối, ví dụ xung CPU), `MeterBus` (mô-đun đo RS485 trên cổng COM riêng của PC). Tín hiệu hiển thị tự sinh từ đây. **Mục chưa đo kiểm ghi `status=ASSUMED`**; phần cứng không làm được ghi `status=UNSUPPORTED, reason=…` |
| 3.2 | `tests.yaml` | `target` (khối, `source_file`, `limitations`); `defaults`; `sequences` (chuẩn bị/kết thúc, ghi `basis`); `diagnostics` (tự kiểm tra) và `tests`: từng bước với `set`, `check`, `wait_ms` |
| 3.3 | `mock.yaml` | `stm32_cases`: "khi các lệnh X đang bật thì khối trả Y" (dữ liệu demo, độc lập với dải tiêu chuẩn). `stm32_timing.loop_ms` = chu kỳ vòng lặp MCU; `di_update_ms` ≥ 2 × giá trị này |

### 3a. Phân bổ bit khi phần cứng chưa đi dây

1. Liệt kê mọi nguồn/tín hiệu cần đưa vào khối và mọi mức mỗi chân cần nhận (tra `set` của mọi bài).
2. Mức cố định (nguồn, ±3 V, 27 V, đất, xung…) lấy từ nguồn ngoài qua rơ-le; DAC chỉ cho mức nhỏ thay đổi theo bài.
3. **Tránh các bit firmware tự bật khi `Mode ≠ 1`/reset** (`hmi_forced_bits`, xem [04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 5). Với bo matrix, quy đổi các bit đó ra (đầu vào, đầu ra) và để trống đầu vào tương ứng. Cách tốt hơn khi giá thử không có HMI: bỏ HMI trong firmware CPU để `Mode ≠ 1` về an toàn (A45 làm vậy, không khai `hmi_forced_bits`).
   - **Bo matrix theo sơ đồ**: xác định hàng/cột nào là nguồn, nào là chân rồi chọn `layout` (`out*8+in`: 8 đầu vào; `in*8+out`: hàng = nguồn, 8 cột = chân, như A45). Mỗi chân chỉ nối một nguồn tại một thời điểm.
   - **Rơ-le hai tầng** (chọn mức + đóng/cắt, như AC 36/22 V của A45): khai hai `Relay` và `selectors=(('chọn', 'đóng_cắt'),)`; bộ chạy bài tự cắt → đổi chọn → đóng.
   - **Số đo nguồn bằng mô-đun RS485 ngoài**: khai `MeterBus` và mỗi mô-đun một `Meter(id, nhãn, đơn vị, địa chỉ)`; thêm bài tự kiểm tra với `MeterLink` (như D02 của A45). Bước đọc trong `tests.yaml` dùng `meter: {settle_ms, window_ms, reduce, rounds}` (ví dụ dòng khởi động: `window_ms: 3000, reduce: max`).
4. Đặt `interlocks` cho các nguồn không được bật cùng lúc; bước đổi nguồn sẽ được ngắt trước đóng sau (`break_ms`).
5. Bo/thanh ghi mà firmware CPU chưa chuyển tiếp: sửa firmware CPU và thêm thanh ghi vào `CpuMap` cùng lúc ([04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 7); trong lúc chờ, đặt bo đó `unsupported` (bài dùng nó BLOCKED).
6. Ghi bảng phân bổ vào [04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 10 (hoặc mục tương ứng của giá thử mới) để người đi dây làm theo, và ghi các điểm cần kiểm vào PROGRESS.

Nguyên tắc khi điền:
- **Dải cho phép = `nominal ± tolerance`.** Tài liệu thiếu hoặc mâu thuẫn → dùng dạng đầy đủ với `tolerance: null`
  và ghi vào `issues`. Bài sẽ BLOCKED; không tự điền số để bài chạy được. Giá trị do người có thẩm quyền chỉ định tạm
  thì ghi căn cứ (phần tử thứ tư của `check` hoặc `basis`): "tạm, ai chỉ định, ngày".
- Số đo bằng thiết bị ngoài (oxilo…) dùng `Manual`; bỏ trống thì ghi giá trị danh định (file phiên đánh dấu `default`).
- Giữ `id` tín hiệu/bài ổn định; đổi tên hiển thị thì sửa `label`/`name`.
- Chỉ đổi `status` thành `verified` sau khi đã đo kiểm trên mạch thật (A45: toàn bộ `verified` theo quyết định người dùng).

## 4. Nạp, chạy mô phỏng và kiểm tra

```powershell
conda run -n qt_env python main.py --profile benches/<gia_thu_moi>
conda run -n qt_env python -m tests.preview_main --profile benches/<gia_thu_moi>
conda run -n qt_env python -B -m unittest discover -s tests
```

1. **Nạp**: cấu hình sai thì ứng dụng báo lỗi kèm vị trí và không mở. Lỗi thường gặp:

| Thông báo | Nguyên nhân |
|---|---|
| `tests.yaml: … line N, column M` | Sai cú pháp YAML (thụt lề, thiếu ngoặc kép quanh chuỗi có `: `) |
| `khóa bị lặp: set_40` | Một khóa viết hai lần trong cùng `{…}` |
| `Khóa không hỗ trợ: wait_sm` | Gõ nhầm tên khóa |
| `hardware.py: TypeError: … unexpected keyword argument` | Sai tên trường dataclass |
| `check dạng danh sách phải là …` | `check` thiếu danh định hoặc dung sai |
| `P07/S01: Chưa ánh xạ tín hiệu yêu cầu set_41` | Chân chưa nối ở đầu ra bo matrix nào |
| `Tín hiệu đo không tồn tại: …` | Sai ID tín hiệu, hoặc chưa khai báo `Adc`/`Module`/`Manual` |
| `set_12: Trùng Matrix0.bit0 với set_40` | Hai lệnh dùng chung một bit |
| `… cần hai mức khác nhau trên cùng một DAC` | Hai kích thích analog khác mức cùng lúc |
| `… ngoài dải …` / `mã DAC … ngoài giới hạn` | Giá trị vượt `min/max` hoặc giới hạn DAC |
| `… không có nguồn … nối tới chân này` | Mức yêu cầu không có đầu vào matrix tương ứng và chân không có DAC |
| `… bị HMI CPU tự bật, không được dùng` | Rơ-le dùng bit trong `hmi_forced_bits` |
| `Liên động: không được bật đồng thời …` | Vi phạm `interlocks` |
| `set_40: DAC đang nối set_53; nhả set_53 (null) trước` | DAC qua MUX chỉ nối một chân; bước trước chưa nhả chân cũ |
| `set_43: nguồn PULSE cần bật pulse_10khz trước khi nối vào chân` | Nối nguồn có `enable` mà chưa bật lệnh đó trong cùng bước/trình tự |
| `Có input meter nhưng thiếu meter_bus` / `address phải 1–247, không trùng` | Khai `Meter` thiếu `MeterBus` hoặc trùng địa chỉ |
| `Kênh đo trùng cây MUX của DAC` | `Adc` dùng cùng thanh ghi/bank với `DacMux` |
| `preparation/cleanup phải là ID trong target.sequences` | Sai tên trình tự |

2. **Chạy mô phỏng**: Kết nối (Mô phỏng) → "Kiểm tra tự động" → Bắt đầu. Xem bài nào PASS hoặc BLOCKED và lý do.
   Chi tiết → Hai mảng STM32 cho xem các word đã ghi/đọc.
3. **Hồi quy**: toàn bộ test phải đạt (giá thử A45 và cấu hình thứ hai không bị ảnh hưởng).
4. Ghi các điểm chưa chốt và kết quả vào `PROGRESS.md`.

## 5. Ghép mạch thật

1. Mở COM ở chế độ Modbus RTU: phần mềm tự đọc FC03; phải thấy "Sẵn sàng · COM THẬT". Sai slave → kiểm công tắc ID
   và `slave` trong `hardware.py`.
2. Chạy **Tự kiểm tra** (D01; nếu có mô-đun đo thì chọn **COM đo** và chạy cả bài đọc mô-đun, như D02 của A45). Đo chu kỳ vòng lặp CPU bằng `LoopCnt` (DI 51) trong hộp thoại Hai mảng STM32: đọc hai
   lần cách nhau vài giây. Chỉnh `di_update_ms` (≥ 2 chu kỳ), `break_ms` và `stm32_timing.loop_ms` theo số đo. Chu kỳ
   lớn bất thường thường do bo bật cờ `USE_*` mà không trả lời (+100 ms mỗi khung; xem bit `BoardErr`,
   [04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 2).
3. Chưa lắp khối, kiểm từng rơ-le nguồn, từng điểm giao matrix, từng kênh MUX bằng đồng hồ; đo bảng DAC
   ([04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 7). Mục đã `verified`: dùng trang **Kiểm tra kênh** (đặt đầu ra theo
   tên, đọc kênh, gợi ý `scale`/`offset`; [05 Vận hành](05_VAN_HANH_GIAO_DIEN.md) mục 5). Mục còn `ASSUMED`: trang đó từ
   chối trên mạch thật, kiểm bằng hộp thoại **Hai mảng STM32** (ghi thô từng thanh ghi). Mục nào đúng thì đổi `status`
   thành `VERIFIED` (bo matrix, DAC, rơ-le, kênh đo). Sau đó có thể soát từng bài bằng **Dừng ở mỗi bước** (mục 6 của 05).
4. Bài đo chạy trên mạch thật khi mọi mục nó dùng đã `verified`; có hộp thoại xác nhận trước mỗi lượt.
   Chi tiết: [05 Vận hành mục 3](05_VAN_HANH_GIAO_DIEN.md).

## 6. Nhãn cố định trong mã

| Vị trí | Nội dung |
|---|---|
| `src/common/config.py` → `TESTBENCH_MODEL` | Mã giá thử ở chân trang hộp thoại Login |
| `src/ui/widgets/login_page.py` → `LoginBrandText` | Tiêu đề/mô tả trang Login |
| `assets/images/login.png` | Ảnh nền Login (nếu có chữ riêng của giá thử cũ) |
| `src/common/testing.py` → `DEFAULT_PROFILE` | Giá thử mở khi không truyền `--profile` |

**Không đổi** `SETTINGS_ORGANIZATION`: đổi sẽ làm mất cài đặt đã lưu. Tên giá thử và tên khối trên màn hình chính
lấy từ `hardware.py` (`name`) và `tests.yaml` (`target.name`).

## 7. Khi khai báo không đủ — phải sửa mã

| Nhu cầu | Nơi sửa |
|---|---|
| Firmware CPU có bản đồ thanh ghi mới | Thêm một `CpuMap` vào `CPU_MAPS` (`src/common/stm32.py`: tên thanh ghi DO/DI, `bench_writable`, kích thước mảng, `forwards`) kèm test; `hardware.py` chọn bằng `cpu_map` |
| Loại bo con mới (khác RLPW/RLMatrix/RLMUX) | Dataclass mới trong `src/common/hardware_spec.py` sinh đúng dict `stm32_io`; nếu cần thao tác mới: `Stm32IoMap` (`protocol.py`), `device.py`, validator `profiles.py`, simulator, test |
| MCU/giao thức khác hẳn (không phải hai mảng Modbus) | Thêm adapter (`protocol.py`, `device.py`, `profiles.py`), xem [03 Luồng Modbus](03_LUONG_MODBUS_TRONG_CODE.md) mục 14 |
| Tiêu chí dải lệch (min/max), "< X", so sánh hai tín hiệu | `evaluate()` trong `src/backend.py` + validator `profiles.py` + test |
| Thao tác mới (phát xung, đo tần số, UART/SSI…) | Hợp đồng → `protocol.py`/`device.py`/`communication.py` → simulator → test → backend |
| Chạy bài trên mạch thật | Xem mục 5 và quy tắc trong `AGENTS.md` |

Khi sửa mã: backup ZIP toàn project vào `.backup/` (theo AGENTS.md) → sửa → test → cập nhật tài liệu liên quan và
`PROGRESS.md`.

## 8. Danh sách kiểm tra nhanh

- [ ] Có tài liệu bài đo, sơ đồ chân, bản đồ thanh ghi; đã liệt kê thông số chưa biết.
- [ ] Tạo `benches/<gia_thu_moi>/`, không sửa `benches/a45/`; tài liệu gốc đưa vào `docs/nguon/`.
- [ ] `hardware.py`: `id`/`name`, slave, rơ-le, bo matrix, kênh đo; mục chưa kiểm là `ASSUMED`/`UNSUPPORTED`.
- [ ] `tests.yaml`: đủ bài/bước; chỗ thiếu ghi `issues`; giá trị tạm có căn cứ; `sequences` có `basis`.
- [ ] `mock.yaml`: `stm32_cases` độc lập với dải tiêu chuẩn; `loop_ms` khớp chu kỳ vòng lặp MCU (khi đã đo được).
- [ ] Ứng dụng mở được với `--profile`; chạy mô phỏng tự động; đã xem lý do BLOCKED.
- [ ] Cài đặt → Biên bản kiểm tra: tên trang bị, ký hiệu, phương pháp của giá thử mới (lưu riêng theo `id` giá thử);
      `group` dạng `I · Tên nhóm` giữ đúng số La Mã trên biên bản, không có thì tự đánh I, II… (docs/05 mục 9).
- [ ] Toàn bộ test đạt.
- [ ] Sửa nhãn Login nếu cần; cập nhật `PROGRESS.md`.

## 9. Giới hạn hiện tại và lịch sử tài liệu

Giới hạn:
- Chạy trên mạch thật mở theo từng bài (`verified`); chưa có bài đo nào được kiểm trên mạch.
- Một giá thử mỗi lần khởi động; chưa đổi giá thử khi đang chạy.
- Tiêu chí chỉ có dạng `nominal ± tolerance` (có thể so trị tuyệt đối).
- Thao tác: bật/tắt bit, rơ-le chọn + đóng/cắt, chọn nguồn qua bo matrix, một mức DAC tại một thời điểm (qua matrix hoặc qua RLMUX), đo ADC qua MUX, đọc mô-đun RS485 trên cổng COM riêng (một thanh ghi int16 mỗi mô-đun), nhập tay.
- Bo matrix: bố cục `out*8+in` (8 đầu vào) hoặc `in*8+out` (8 đầu ra).
- Bản đồ thanh ghi: chỉ CPUv1.1 gom nhóm trong `CPU_MAPS`.

Lịch sử:
- 2026-11-18: bản đầu tiên; chuẩn hóa (schema chuyển về 06); thêm mục 3a, nhập tay, giá trị tạm có `basis`.
- 2026-11-19: thêm bước đọc firmware chọn `cpu_map`, slave, giới hạn bo con; quy trình ghép mạch thật.
- 2026-11-21: đổi tên thành `07_CHUYEN_GIA_THU_MOI.md`, thêm mục lục.
- 2026-12-06: bỏ bản đồ CPUv1.0; mục 1, 3a, 5 theo CPUv1.1 gom nhóm (D01, `LoopCnt`, hộp thoại Hai mảng STM32).
- 2026-12-10: cấu hình chuyển từ 4 file JSON (`configs/<gia_thu>/`) sang thư mục `benches/<gia_thu>/` gồm
  `hardware.py` + `tests.yaml` + `mock.yaml`; tín hiệu tự sinh từ phần cứng, bỏ `wire_signals` khai báo tay.
- 2026-12-14: mục 5 bước 3 dùng trang Kiểm tra kênh (mục đã `verified`) và chạy từng bước; bỏ "đo module qua CPU".
- 2026-12-13: thêm `selectors`, `DacMux`, `Source(enable)`, bố cục matrix `in*8+out`, mô-đun đo RS485 (`MeterBus`,
  `Meter`, `MeterLink`, bước `meter`) theo đấu dây A45 mới; mục 3a bước 3 và các lỗi nạp tương ứng.
- 2026-12-15: biên bản Excel/PDF dùng `group`, nhãn, đơn vị, `decimals` của giá thử; thông tin trang bị theo `id` giá thử.
