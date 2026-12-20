# Bàn giao dự án giá thử A45 / khối 1101K-10

Ngày chốt: 2026-12-20, theo commit `a04b275` (nhánh `main`). Người đọc: người tiếp nhận dự án, chưa biết gì về project.

Tài liệu này cho biết dự án đang ở đâu, cái gì chưa tin được và phải làm gì tiếp. Chi tiết kỹ thuật nằm ở `docs/01`–`09`, ở đây
chỉ tóm tắt và dẫn liên kết. Đây là ảnh chụp tại ngày viết; hiện trạng về sau xem [PROGRESS.md](../../PROGRESS.md).

## Mục lục

- [1. Tóm tắt trong một trang](#1-tóm-tắt-trong-một-trang)
- [2. Dự án làm gì](#2-dự-án-làm-gì)
- [3. Những thứ phải nhận bàn giao](#3-những-thứ-phải-nhận-bàn-giao)
- [4. Cài đặt và chạy lần đầu](#4-cài-đặt-và-chạy-lần-đầu)
- [5. Phần cứng](#5-phần-cứng)
- [6. Phần mềm trên máy tính](#6-phần-mềm-trên-máy-tính)
- [7. Firmware](#7-firmware)
- [8. Tiến trình đã qua](#8-tiến-trình-đã-qua)
- [9. Hiện trạng từng phần](#9-hiện-trạng-từng-phần)
- [10. Kết quả chạy trên mạch thật](#10-kết-quả-chạy-trên-mạch-thật)
- [11. Cảnh báo và giá trị tạm](#11-cảnh-báo-và-giá-trị-tạm)
- [12. Công việc tiếp theo](#12-công-việc-tiếp-theo)
- [13. Quyết định còn chờ](#13-quyết-định-còn-chờ)
- [14. Khi gặp lỗi](#14-khi-gặp-lỗi)
- [15. Quy tắc làm việc](#15-quy-tắc-làm-việc)
- [16. Lộ trình đọc cho người mới](#16-lộ-trình-đọc-cho-người-mới)
- [17. Thông tin người bàn giao cần điền](#17-thông-tin-người-bàn-giao-cần-điền)

## 1. Tóm tắt trong một trang

**Đã có:** phần mềm PC đủ chức năng (đăng nhập, kết nối, tự kiểm tra, 24 bài đo, kiểm tra từng kênh, chạy từng bước, lịch sử,
biên bản Excel/PDF, in). Trên mô phỏng, 24/24 bài đạt. PC đã nói chuyện được với bo CPU thật và đã chạy hết 24 bài trên COM
thật.

**Chưa đạt:** trên mạch thật **chưa có bài đo nào được xác nhận đúng**. Cả ba lượt chạy đủ 24 bài (hai lượt 18/12, một lượt 20/12)
đều kết luận Không đạt. Ở lượt mới nhất 22/24 bài không đạt, và số đo không thay đổi theo tín hiệu cấp vào.

**Bốn điều phải biết trước khi động vào thiết bị:**

1. **P01, P02 báo "Đạt" nhưng không hề đo.** Cả 16 mô-đun đo đang khai `installed=False`, nên phần mềm lấy giá trị danh định làm kết
   quả và in vào biên bản như số đo. Không dùng các biên bản này để nghiệm thu ([mục 11](#11-cảnh-báo-và-giá-trị-tạm)).
2. **Bo CPU giữ lệnh cuối khi mất liên lạc.** Nếu PC treo hoặc đứt cáp lúc nguồn đang đóng, rơ-le nguồn vẫn đóng. Firmware chưa có
   watchdog. Luôn phải có nút ngắt nguồn bằng tay.
3. **Thời gian chờ khi đổi 36 V ↔ 22 V có thể không đủ.** Firmware vẫn gửi lệnh cho 4 bo không lắp, làm vòng lặp dài ra. Phải đo lại
   trước khi đóng điện AC ([việc 2 và 3, mục 12](#12-công-việc-tiếp-theo)).
4. **Mã firmware, sơ đồ mạch và các bản sao lưu không nằm trong Git.** Clone repo là chưa đủ ([mục 3](#3-những-thứ-phải-nhận-bàn-giao)).

**Việc đầu tiên nên làm:** hỏi người bàn giao tình trạng lắp ráp lúc chạy ngày 18–20/12, sửa firmware CPU (việc 2), rồi kiểm từng
kênh khi **không gắn khối** (việc 4). Đừng chạy lại 24 bài khi từng kênh chưa đúng.

## 2. Dự án làm gì

Giá thử kiểm tra khối điện tử **1101K-10** theo 24 tham số (TS1–TS24, trong phần mềm là P01–P24). Giá thử cấp nguồn và tín hiệu vào
giắc **XP1** của khối, đo đáp ứng, so với dung sai rồi lập biên bản.

```
 PC (phần mềm PySide6)
  │
  ├─ COM 1 · Modbus RTU 115200 8N1 ─► Bo CPU STM32F407 (slave 11)
  │                                     │  ADC, DAC, xung 10 kHz, 5 V logic
  │                                     └─ bus RS485 nội bộ
  │                                          ├─ RLPW       ID 3    rơ-le nguồn
  │                                          ├─ RLMatrix 1 ID 6    mức 0, 5 V, xung → chân XP1
  │                                          ├─ RLMatrix 2 ID 7    mức 0 cho chân 40/41/42
  │                                          ├─ RLMUX 1    ID 10   đưa DAC tới 1 trong 7 chân
  │                                          └─ RLMUX 2    ID 11   chọn 1 trong 13 điểm đo → ADC
  │
  └─ COM 2 · Modbus RTU 115200 8N1 ─► 16 mô-đun đo áp/dòng nguồn (địa chỉ 21…55)
```

PC chỉ ra lệnh cho bo CPU; bo CPU điều khiển các bo rơ-le. Mô-đun đo do PC đọc trực tiếp, không qua CPU.

| Nhóm bài | Nội dung | Cần gì để đo |
|---|---|---|
| P01 | Nguồn AC ba pha: đóng 36 V, giữ khoảng 2 phút, chuyển 22 V; đo áp, dòng, tần số | Mô-đun đo (tần số chưa có thiết bị đo) |
| P02 | 5 nguồn DC +15, +27, −15, −10.24, +5 V; đo áp, dòng | Mô-đun đo |
| P03–P06 | Truyền cảm quá tải | DAC + ADC dải nhỏ |
| P07–P12 | Động cơ và điều khiển (Panel 1101K.11) | DAC ±3 V + ADC dải lớn; P10–P12 thêm xung 10 kHz |
| P13–P16 | Biến đổi tín hiệu (Panel 1101K.19-1) | DAC + ADC dải lớn |
| P17–P19 | Khuếch đại theo góc (Panel 1101K.19-3) | DAC + ADC dải lớn |
| P20–P24 | Chuyển mạch ngắt tín hiệu con quay (Panel 1101K.19-4) | Mức 0 hoặc 5 V + DAC + ADC |

P01 và P02 bật nguồn rồi **giữ** cho P03–P24. Chạy riêng một bài từ P03 khi chưa có nguồn sẽ bị BLOCKED.

## 3. Những thứ phải nhận bàn giao

| Nội dung | Vị trí trên máy hiện tại | Có trong Git? |
|---|---|---|
| Phần mềm PC, cấu hình, test, tài liệu | `D:\01_Projects\2026_DT_Chinh\PM_GUI`; remote `github.com/NguyenNgocAnh2610/2026_PyQt_A45` | Có |
| **Mã firmware CPU và 3 loại bo con** (227 MB) | `D:\01_Projects\2026_DT_Chinh\PM_STM32` | **Không** |
| **Sơ đồ mạch Altium** (4 file PDF) | `D:\01_Projects\2026_DT_Chinh\Altium` | **Không** |
| **Sao lưu phần mềm và firmware** (2.2 GB) | `PM_GUI\.backup\` | **Không** |
| **File phiên đo gốc** (JSON) | `%LOCALAPPDATA%\GIÁ THỬ\sessions\simulation\` | **Không** |
| Công cụ cấu hình mô-đun đo, bản chạy độc lập | `PM_GUI\dist\CauHinhMoDunDo.exe` | **Không** (dựng lại được, mục 4) |
| Chương trình tham khảo của giá thử cũ | `D:\01_Projects\2026_DT_Chinh\ref` | **Không** |
| Thuyết minh phần cứng và phần mềm (Word) | `Thuyết minh phần cứng -phần mềm.docx`; hình ở `Hinh_bao_cao_A45/` | Có |
| Bài đo gốc | `CÁC TS KHỐI 1101K (tiêu chuẩn ).docx` | Có |
| Bảng đấu dây | [09_DAU_DAY_A45_v2.xlsx](../09_DAU_DAY_A45_v2.xlsx) | Có |
| Tài liệu mô-đun đo của hãng | `module/` | Có |
| Biên bản đã xuất và mẫu biên bản | `Saves/BienBan/`, `Saves/Blt_inf_A4.xlsx` | Có |

Thư mục phiên tên là `simulation` nhưng chứa **cả phiên chạy thật**; phân biệt bằng trường `"simulation": false` trong file. Trong
phần mềm, trang Lịch sử chỉ hiện lượt đã bấm Lưu lại kết quả, và nút "Xóa toàn bộ lịch sử" xóa luôn các file này. Hãy chép thư mục ra
nơi khác trước.

## 4. Cài đặt và chạy lần đầu

Máy hiện tại: Windows 11, Conda env `qt_env`, Python 3.14.10, PySide6 6.12.0, PyYAML 6.0.4, openpyxl 3.1.5. File `cmd` ở gốc
repo ghi Python 3.10 là ghi chú cũ.

Trên máy đã có `qt_env`, chạy từ thư mục gốc repo:

```powershell
conda activate qt_env
python main.py
```

Trên máy mới (chưa thử dựng lại từ đầu trên máy khác):

```powershell
git clone https://github.com/NguyenNgocAnh2610/2026_PyQt_A45.git
cd 2026_PyQt_A45
conda create -n qt_env python=3.14
conda activate qt_env
python -m pip install -r requirements.txt
python main.py
```

Đăng nhập: `admin` / `123456`. Đây là tài khoản demo viết sẵn trong `main.py`.

**Bài tập 15 phút đầu (không cần phần cứng):**

1. Chọn chế độ **Mô phỏng** → Kết nối.
2. Chạy **Tự kiểm tra giá thử** → D01, D02 đạt.
3. Vào Cài đặt, chọn tốc độ ×60, nhập một số hiệu khối, chạy **Kiểm tra tự động** → 24/24 đạt.
4. Bấm **Lưu lại kết quả** → xem biên bản ở trang In / Xuất file. Biên bản mô phỏng có dòng "KẾT QUẢ MÔ PHỎNG".
5. Mở `benches/a45/tests.yaml`, tìm bài P07 và đối chiếu với bài P07 trên màn hình.

**Lệnh hay dùng:**

```powershell
python -B -m unittest discover -s tests          # toàn bộ test, 7 phút trở lên, không mở COM thật
python -B -m unittest tests.test_stm32_bench -v  # một module
python -B -m tests.trace_bench_plan P01 P07      # in các thanh ghi một bài sẽ ghi, không gửi gì
python tools/meter_config.py                     # công cụ đọc/cấu hình mô-đun đo
```

Dựng lại `CauHinhMoDunDo.exe`: `python -m PyInstaller --onefile --windowed --name CauHinhMoDunDo tools/meter_config.py`.
PyInstaller không nằm trong `requirements.txt` (bản hiện tại được dựng bằng PyInstaller cài ở thư mục tạm). Phần mềm chính chưa
đóng gói thành exe, chỉ chạy từ mã nguồn.

Firmware: Keil MDK 5.31, trình biên dịch ARMCC 5.06; project CPU là `PM_STM32\CPUv1.1 For DK_QDT\MDK-ARM\freemodbus_master.uvprojx`.

## 5. Phần cứng

| Thiết bị | Địa chỉ | Việc trong A45 |
|---|---|---|
| Bo CPU STM32F407 | Slave 11 | Nhận lệnh PC, đo ADC, xuất DAC, phát xung, điều khiển bo con |
| RLPW | ID 3 | Bit 0–4: 5 nguồn DC. Bit 5/7/9: chọn 36 hoặc 22 V từng pha. Bit 6/8/10: đóng/cắt từng pha |
| RLMatrix 1 | ID 6 | Nối mức 0, xung 10 kHz hoặc 5 V vào XP1-12, 13, 15, 23, 43, 44 |
| RLMatrix 2 | ID 7 | Nối mức 0 vào XP1-40, 41, 42 (P20–P24) |
| RLMUX 1 | ID 10 | Đưa DAC tới XP1-22, 32, 40, 41, 42, 53 hoặc 54 |
| RLMUX 2 | ID 11 | 10 chân → `ADC0_val` (±12.7 V); 3 chân 34, 37, 48 → `ADC1_val` (±3.5 V) |
| Mô-đun áp AC | 21, 22, 23 | Pha A, B, C |
| Mô-đun dòng AC | 31, 32, 33 | Pha A, B, C |
| Mô-đun áp DC | 41–45 | +15, +27, −15, −10.24, +5 V |
| Mô-đun dòng DC | 51–55 | Cùng thứ tự trên |

- Dây nào vào chân nào: [09_DAU_DAY_A45_v2.xlsx](../09_DAU_DAY_A45_v2.xlsx), trang `Dau_day`. Tóm tắt ở
  [09 Phân bổ đấu dây](../09_PHAN_BO_DAU_DAY_A45.md). Khi đổi dây, sửa Excel trước rồi mới sửa `hardware.py`.
- Bit nào điều khiển rơ-le nào, chân giắc của từng bo: [08 Điều khiển bo con](../08_DIEU_KHIEN_BO_CON.md).
- Địa chỉ bo con nằm **trong firmware từng bo**, không có công tắc chọn. Hai bo cùng loại phải nạp hai bản khác `SLAVE_ADDRESS`.
- Ngõ ra xung và 5 V của bo CPU cần cấp +5 V vào chân giắc **a2, b2**. Thiếu nguồn này thì lệnh vẫn được nhận nhưng chân ra 0 V,
  P10–P12 và P24 sẽ sai.
- Bo CPU cần linh kiện ADC/DAC đúng phương án 16/12: R42 = R48 = 30k (DAC); kênh VOL1 100k/13k; VOL2 100k/47k
  ([08](../08_DIEU_KHIEN_BO_CON.md) mục 7.4–7.5).

## 6. Phần mềm trên máy tính

### Nguyên tắc thiết kế

Phần mềm dùng chung cho nhiều giá thử. Mọi thứ riêng của A45 nằm trong `benches/a45/`:

| File | Chứa gì |
|---|---|
| `hardware.py` | Địa chỉ, rơ-le, kênh ADC, hệ số, mô-đun đo, thời gian chờ |
| `tests.yaml` | 24 bài: tín hiệu cấp, giá trị danh định, dung sai |
| `mock.yaml` | Số đo giả lập cho chế độ mô phỏng |

Phần lớn việc chỉnh khi đưa lên mạch thật chỉ cần sửa hai file đầu, không đụng `src/`.

### Các tầng mã

```
src/ui/            giao diện, chỉ gọi Backend
src/backend.py     trạng thái trung tâm + máy trạng thái chạy bài
src/device.py      thao tác nghiệp vụ, xếp hàng từng giao dịch
src/protocol.py    đổi tín hiệu ↔ thanh ghi, CRC (không I/O)
src/communication.py   sở hữu cổng COM
src/virtual_port.py, simulator.py   cổng COM ảo và STM32 giả lập
src/storage.py, report*.py          lưu phiên, biên bản Excel/PDF
```

Mô phỏng và chạy thật đi cùng một đường mã, chỉ khác cổng COM ảo hay thật.

### Một bài chạy thế nào

Đọc trạng thái CPU → ghi trạng thái an toàn → ghi lệnh của bước (ngắt trước, đóng sau) → chờ ổn định → chọn kênh đo → đọc →
so dung sai → về an toàn. Lỗi giao tiếp cho kết quả ERROR và dừng lượt; phần mềm không tự gửi lại lệnh.

| Kết quả | Nghĩa |
|---|---|
| PASS / FAIL | Trong / ngoài dung sai |
| ERROR | Lỗi giao tiếp hoặc CPU khởi động lại; không có kết luận về khối |
| BLOCKED | Chưa đủ điều kiện chạy (ví dụ chưa có nguồn) |
| SKIPPED / ABORTED | Bài phụ thuộc chưa đạt / người vận hành dừng |

### Hay sửa ở đâu

| Muốn đổi | Vào |
|---|---|
| Dung sai, giá trị danh định, thời gian chờ của bước | `benches/a45/tests.yaml` |
| Hệ số ADC, DAC, mô-đun đo; địa chỉ; bật/tắt mô-đun | `benches/a45/hardware.py` |
| Cách tính đạt/không đạt | `evaluate()` trong `src/backend.py` |
| Nội dung biên bản | `src/report.py`; bố cục: `report_xlsx.py`, `report_pdf.py` |
| Đăng nhập | `demo_authenticate` trong `main.py` |
| Bản đồ thanh ghi | `src/common/stm32.py`, phải sửa cùng lúc với firmware |

Bảng đầy đủ: [01 Kiến trúc](../01_KIEN_TRUC_PHAN_MEM.md) mục 9. Cách dùng từng trang giao diện:
[05 Vận hành](../05_VAN_HANH_GIAO_DIEN.md).

## 7. Firmware

Trạng thái đọc trực tiếp từ mã nguồn ngày 2026-12-20:

| Bo | Thư mục trong `PM_STM32\` | Trạng thái |
|---|---|---|
| CPU | `CPUv1.1 For DK_QDT` | File `.hex` dựng 17/12 10:30, sau lần sửa mã cuối (17/12 10:10). **Chưa có ghi chép** bản này đã nạp vào bo hay chưa |
| RLMatrix | `RLMatrixv1.0` | Mã đang để ID 7, `.hex` ngày 08/12. Bo thứ nhất cần bản ID 6 |
| RLMUX | `RLMUXv1.0` | Mã đang để ID 11, `.hex` ngày 08/12. Bo thứ nhất cần bản ID 10 |
| RLPW | `RLPWv1.0` | ID 3, `.hex` ngày 09/12 |

Các điểm của firmware CPU phải xử lý:

1. **Bốn bo không lắp vẫn đang bật.** `Inc/System_Register.h` để cả `USE_MATRIX2/3/4` và `USE_MUX2/3/4` bằng 1. A45 chỉ dùng `MATRIX2` và
   `MUX2`. Mỗi bo vắng làm vòng lặp dài thêm 100 ms.
2. **Chưa có nhánh về an toàn.** Trong `Src/main.c`, lời gọi `HMI_processing()` đã được bỏ, nhưng khi `Mode ≠ 1` không có lệnh nào đưa đầu
   ra về 0, nên bo giữ lệnh cuối. Tài liệu có đề xuất đưa về an toàn; mã chưa làm.
3. **Không có watchdog.** Mất liên lạc với PC thì đầu ra giữ nguyên.
4. Slave ID viết cứng (`Slave_ID = 3`, cộng 8 thành 11), không đọc công tắc trên bo.

Bo con cũng không có watchdog và giữ giá trị nhận cuối cùng. Chi tiết: [04 Firmware](../04_FIRMWARE_VA_PHAN_CUNG.md) mục 2, 5, 9, 11.

## 8. Tiến trình đã qua

| Thời gian | Mốc |
|---|---|
| 11/2026, giữa tháng | Dựng bộ chạy bài STM32, cổng COM ảo, tài liệu kỹ thuật |
| 25/11 | Thống nhất bản đồ thanh ghi mới giữa PC và firmware CPU |
| 06/12 | PC giao tiếp được với bo CPU thật (chỉ cắm CPU) |
| 10/12 | Đổi cấu hình từ JSON sang `benches/a45/`, bỏ mã giao thức cũ |
| 13/12 | Chốt bảng đấu dây; chuyển đo áp/dòng nguồn sang 16 mô-đun RS485 nối thẳng PC |
| 14/12 | Thêm trang Kiểm tra kênh, chạy từng bước, quan sát tín hiệu |
| 15/12 | Thêm biên bản Excel/PDF, Lịch sử, In, Tổng quan; công cụ cấu hình mô-đun; đọc thật mô-đun 21 và 31 |
| 16–17/12 | Đổi phương án mạch ADC/DAC, thêm lọc ADC trong firmware; có hệ số hiệu chuẩn ADC/DAC mới |
| 17/12 | Chạy P01 lần đầu trên COM thật |
| 18/12 | Hai lượt đủ 24 bài trên COM thật |
| 19–20/12 | Hoàn thành thuyết minh; thêm một lượt 24 bài; lập bàn giao này |

Lịch sử chi tiết từng ngày: [PROGRESS.md](../../PROGRESS.md), phần "Lịch sử ngắn".

## 9. Hiện trạng từng phần

"Đã kiểm thật" nghĩa là có bằng chứng trên thiết bị, không phải trên mô phỏng.

| Phần | Hiện trạng | Đã kiểm thật? |
|---|---|---|
| Giao diện, chạy bài, lưu phiên | Xong | Có, chạy hết lượt trên COM thật |
| Giao tiếp PC ↔ CPU | Xong | Có. Có một lần timeout ngày 18/12, chưa rõ nguyên nhân |
| Biên bản Excel/PDF | Xong | Có xuất file; chưa in ra máy in thật |
| Đọc mô-đun đo | Xong phần mềm | Mới đọc được mô-đun 21 và 31; 14 mô-đun còn lại chưa có ghi chép |
| Đấu dây theo bảng 13/12 | Chưa có ghi chép xác nhận | Chưa |
| Rơ-le nguồn, matrix, MUX đúng chân | Chưa có ghi chép xác nhận | Chưa |
| Hệ số ADC/DAC | `hardware.py` có hệ số khác danh định, có trước lượt chạy 17/12 | Không có bảng điểm đo kèm theo, nên kiểm lại |
| P01, P02 | Chạy được, kết quả là giá trị danh định | **Không** |
| P03–P24 | Chạy được, kết quả không đạt | Có đo, chưa đúng |
| Tần số ba pha | Chưa có cách đo, luôn ghi 1000 Hz | **Không** |
| Đăng nhập, phân quyền | Chỉ là demo | Không áp dụng |

**Test tự động ngày 2026-12-20:** 206 test, 201 đạt, 4 FAIL, 1 ERROR (417 giây). Bốn FAIL do test giả định hệ số ADC danh định trong khi
`hardware.py` đã có hệ số hiệu chuẩn. ERROR là test phụ thuộc thời gian, chạy riêng thì đạt. Xem việc 8.

## 10. Kết quả chạy trên mạch thật

Nguồn: 13 file phiên có `"simulation": false` trên máy hiện tại. `PROGRESS.md` trước ngày 20/12 ghi "chưa chạy bài trên mạch thật" là
chưa cập nhật. Giờ dưới đây là giờ Việt Nam.

| Thời điểm | Lượt | Kết quả |
|---|---|---|
| 17/12 10:37 | Tự kiểm tra | Đạt, nhưng D02 không đọc mô-đun nào (tất cả `installed=False`) |
| 17/12 10:37–14:05 | P01, 5 lượt | 3 lượt dừng tay; 1 lượt ERROR do mô-đun 21 không trả lời; 1 lượt Không đạt |
| 18/12 16:45 | Tự động | ERROR ở P01: CPU không trả lời (timeout) |
| 18/12 16:48 | Đủ 24 bài | 4 đạt, 20 không đạt |
| 18/12 17:01 | P01 | Dừng tay |
| 18/12 17:02 | Đủ 24 bài | 2 đạt (P01, P02), 22 không đạt |
| 20/12 08:41 | Đủ 24 bài | 2 đạt (P01, P02), 22 không đạt |
| 20/12 08:48 | Tự kiểm tra | Đạt (D02 vẫn không đọc mô-đun nào) |
| 20/12 08:49 | P01–P03 bằng tay | P03 không đạt |

### Số đo tiêu biểu

| Bài, điểm đo | Cấp vào | Cần đạt | 18/12 16:48 | 18/12 17:02 | 20/12 08:41 |
|---|---|---|---|---|---|
| P03, chân 48 | không | 0.134 V | −0.007 | 1.814 | 1.824 |
| P07, chân 50 | DAC +3 V | +8.5 V | −0.064 | 7.520 | 7.530 |
| P07, chân 50 | DAC −3 V | −8.5 V | −0.054 | 12.403 | 10.408 |
| P10, chân 63 | DAC −3 V | +6.5 V | −0.054 | 6.725 | 12.403 |
| P13, chân 26 | DAC 0 V | 0 V | −0.074 | 6.716 | 7.132 |
| P18, chân 52 | DAC +0.4 V | −9 V | −0.064 | 6.646 | 6.596 |

### Nhận xét

- **Lượt 18/12 16:48:** mọi kênh xấp xỉ 0 V. P13 và P14 "đạt" chỉ vì giá trị cần đạt đúng bằng 0 V, không chứng minh khối hoạt động.
- **Hai lượt sau:** mọi số đo đều dương, kể cả khi cần giá trị âm. Nhiều điểm trên dải lớn nằm quanh 6.6–6.7 V hoặc sát trần thang đo
  (12.4 V). Cùng một bước, hai lượt có thể lệch nhau hơn 5 V.
- Số đo không theo tín hiệu cấp vào, nên đây là dấu hiệu của **đường cấp hoặc đường đo**, chưa thể kết luận khối hỏng.
- **Mô-đun 21** ngày 17/12 đọc 0.08 V khi cần 36 V và 0.10 V khi cần 22 V: mô-đun trả lời nhưng không thấy điện áp pha A. Cần kiểm nguồn
  36/22 V, rơ-le RL10, RL11 và dây vào mô-đun.

Khả năng cần loại trừ (chưa kiểm khả năng nào): khối chưa gắn hoặc đầu đo hở; khối chưa có nguồn DC; DAC không tới chân; sai kênh hoặc
địa chỉ RLMUX; thiếu nối đất chung; linh kiện ADC/DAC chưa khớp firmware. File phiên không ghi lúc đó lắp những gì, phải hỏi người bàn giao.

## 11. Cảnh báo và giá trị tạm

### Số liệu không phải số đo nhưng hiện như số đo

| Đại lượng | Khai báo hiện tại | Hậu quả |
|---|---|---|
| Áp, dòng AC và DC (P01, P02) | 16 mô-đun `installed=False` | Luôn bằng danh định, luôn đạt |
| Tần số ba pha (P01) | `Manual(..., ask=False)` | Luôn 1000 Hz, luôn đạt |
| D02 | Chỉ đọc mô-đun có gắn | Không gắn mô-đun nào vẫn đạt |

Màn hình và biên bản không ghi chú điều này (quyết định ngày 14–15/12). Chỉ file phiên JSON phân biệt được: `source` là `meter-absent` hoặc
`manual-fixed`, `quality` là `default`. **Khi chưa gắn mô-đun, không ký hoặc giao biên bản có P01, P02.** Hai biên bản thật đang có trong
`Saves/BienBan/` (17/12 và 20/12) đều thuộc loại này.

### An toàn

- Mất liên lạc hoặc tắt PC đột ngột: nguồn **không tự ngắt**. Cần nút ngắt nguồn tay, áptômát và cầu chì từng nguồn; hồ sơ chưa xác nhận
  phần này đã lắp.
- Phần mềm báo "đã nhận lệnh" chỉ là CPU đã nhận, không chứng minh rơ-le đã đóng. Luôn đo bằng đồng hồ.
- Phần mềm không cảnh báo khi bo con mất liên lạc (theo quyết định chỉ làm việc với CPU). Xem `BoardErr` trong Chi tiết kết nối → Hai
  mảng STM32.
- RLMUX khi vừa cấp điện đóng kênh 0 cho tới khi CPU gửi lệnh đầu tiên.

### Giá trị tạm cần chốt

| Giá trị | Đang dùng | Cần làm |
|---|---|---|
| Dòng 5 nguồn DC (P02) | 1.37 ± 0.2 A cho cả năm | Xác định tiêu chí từng nguồn |
| Dung sai áp nguồn P01, P02; P12 bước 2; P17 bước 2 | ±10 % vì tài liệu gốc không ghi | Người phụ trách kỹ thuật xác nhận |
| Hệ số mô-đun đo | ×0.01 cho tất cả | Đối chiếu nhãn: dải > 300 thì dùng 0.1 |
| Dấu nguồn âm | Giả định mô-đun trả số âm | Kiểm bằng đồng hồ |
| Dòng khởi động P01 | Lớn nhất trong 3 giây | Mô-đun đáp ứng chậm, không bắt được đỉnh thật |
| `di_update_ms`, `break_ms` | 1500 ms | Chỉnh theo vòng lặp CPU đo được |
| `selector_break_ms` | 500 ms | **Phải lớn hơn một vòng lặp CPU** (việc 3) |
| Trạng thái `verified` của mọi ánh xạ | Đánh dấu theo quyết định, không theo đo kiểm | Coi như chưa kiểm cho tới khi xong việc 4 |

### Chỗ tài liệu đang lệch thực tế

| Nơi | Ghi | Thực tế |
|---|---|---|
| `PROGRESS.md` (các mục trước 20/12), `CLAUDE.md`, [06](../06_CAU_HINH_PROFILE.md) | Chưa chạy bài trên mạch thật | Đã chạy từ 17/12, chưa đạt |
| `PROGRESS.md` mục 17/12, [04](../04_FIRMWARE_VA_PHAN_CUNG.md) mục 9 | Firmware mới chưa build/nạp | Đã build 17/12; nạp hay chưa thì chưa rõ |
| [04](../04_FIRMWARE_VA_PHAN_CUNG.md) mục 10, 06, 09, chú thích trong `hardware.py` | Hệ số ADC/DAC là 0.01 / 0 | Đã có hệ số khác danh định |
| `Yeu cau gia thu.md` mục 14 | Đường dẫn `configs/*.json` | Đã thay bằng `benches/a45/` |

## 12. Công việc tiếp theo

Làm theo thứ tự. Mỗi việc chỉ chuyển tiếp khi đạt cột "Xong khi".

| # | Việc | Xong khi | Cần phần cứng |
|---|---|---|---|
| 1 | Thu thập hiện trạng lắp ráp | Trả lời đủ bảng ở mục 17 | Quan sát |
| 2 | Sửa, nạp firmware CPU | Reset CPU không rơ-le nào đóng; `BoardErr` = 0 | Có |
| 3 | Đo vòng lặp, chỉnh thời gian chờ | Thời gian chờ lớn hơn giá trị đo, có ghi số | Có |
| 4 | Kiểm từng kênh, không gắn khối | Mọi dòng trong phiếu kiểm khớp đồng hồ | Có |
| 5 | Gắn và kiểm 16 mô-đun đo | D02 đạt với cả 16 mô-đun `installed=True` | Có |
| 6 | Chạy P01, P02 bằng số đo thật | Số đo khớp đồng hồ ngoài | Có, điện AC |
| 7 | Chạy P03–P24 với khối chuẩn | Lặp 3 lượt, kết quả ổn định | Có, có khối |
| 8 | Sửa test đang lỗi | Toàn bộ test đạt | Không |
| 9 | Xử lý giá trị chưa đo trong biên bản | Biên bản phân biệt được số đo và giá trị không đo | Không |
| 10 | Đăng nhập thật, phân quyền | Không còn mật khẩu trong mã | Không |
| 11 | Dọn tài liệu, đưa firmware vào Git | Hết các dòng lệch ở mục 11 | Không |

Việc 8–11 làm song song được trong lúc chờ phần cứng.

### Việc 1. Thu thập hiện trạng lắp ráp

Điền bảng ở [mục 17](#17-thông-tin-người-bàn-giao-cần-điền). Quan trọng nhất: lúc chạy 18–20/12 có gắn khối 1101K không, bo nào đã cắm,
firmware nào đã nạp. Câu trả lời quyết định cách hiểu số liệu ở mục 10.

### Việc 2. Sửa và nạp firmware CPU

1. Sao lưu `CPUv1.1 For DK_QDT` thành ZIP.
2. Trong `Inc/System_Register.h`: đặt `USE_MATRIX3`, `USE_MATRIX4`, `USE_MUX3`, `USE_MUX4` về 0. Giữ `USE_MATRIX2`, `USE_MUX2` bằng 1.
3. Trong `Src/main.c`, nhánh `Mode ≠ 1`: đặt `Power`, `DOUT`, `DataO4`, `DAC_val` và mọi `Matrix` về 0, mọi `MUX` về `0x1F1F`.
4. Nên làm thêm: watchdog, mất lệnh từ PC quá một khoảng thời gian thì về trạng thái ở bước 3. Phần mềm PC hiện không gửi nhịp đều khi
   chờ lâu (P01 giữ 110 giây), nên phải thiết kế hai phía cùng lúc rồi mới bật.
5. Build, nạp khi **chưa cấp nguồn AC/DC cho giá**.
6. Kiểm: reset CPU, không rơ-le nào đóng. Kết nối PC, mở Chi tiết → Hai mảng STM32: `ModeEcho` = 1 sau khi chạy D01, `BoardErr` = 0 khi
   đủ 5 bo.

### Việc 3. Đo vòng lặp và chỉnh thời gian chờ

1. Trong Hai mảng STM32, đọc `LoopCnt` hai lần cách nhau 10 giây. Chu kỳ = 10 giây / số tăng thêm.
2. Trong `benches/a45/hardware.py`: `di_update_ms` ≥ 2 chu kỳ; `break_ms` và `selector_break_ms` > 1 chu kỳ cộng thời gian nhả rơ-le.

Lý do phải làm trước khi đóng điện AC: ngày 06/12, 7 bo vắng cho vòng lặp khoảng 0.7 giây. Với 4 bo không lắp vẫn bật, ước tính vòng lặp
khoảng 0.5 giây, ngang với `selector_break_ms` = 500 ms. Khi đó CPU có thể bỏ qua trạng thái "cắt", khiến rơ-le chọn 36/22 V đổi lúc đang có
tải. Đây là ước tính, chưa đo.

### Việc 4. Kiểm từng kênh khi không gắn khối

**Rút khối 1101K ra.** Dùng trang **⚡ Kiểm tra kênh** ([05](../05_VAN_HANH_GIAO_DIEN.md) mục 5), làm lần lượt:

1. **Nguồn DC:** bật từng nguồn, đo tại XP1-1, 4, 9, 31, 45.
2. **DAC:** chọn từng chân 22, 32, 40, 41, 42, 53, 54; đặt −3, −1, 0, +1, +3 V và đo bằng đồng hồ. Sai lệch theo quy luật thì chỉnh hệ số,
   không có điện áp thì tìm lỗi dây hoặc RLMUX 1.
3. **ADC dải lớn:** cấp điện áp biết trước (ví dụ −9, 0, +9 V từ nguồn ngoài) vào từng chân 14, 25, 26, 29, 49, 50, 51, 52, 56, 63.
4. **ADC dải nhỏ:** cấp −3, 0, +3 V vào chân 34, 37, 48.
5. **Mức 0, 5 V, xung:** đo tại chân 12, 13, 15, 23, 43, 44 và 40, 41, 42; xung 10 kHz xem bằng oxilo.
6. Nếu cần, chép `scale`, `offset` phần mềm gợi ý vào `hardware.py`.

Bước 3 và 4 trả lời thẳng câu hỏi của mục 10. Nếu cấp 0 V mà vẫn đọc khoảng 6.7 V thì lỗi nằm ở đường đo, không phải ở khối.
Lập bảng ghi: chân, giá trị cấp, giá trị phần mềm đọc, giá trị đồng hồ, ngày, người đo.

### Việc 5. Gắn mô-đun đo

1. Cắm **từng mô-đun một** lên bus, dùng `tools/meter_config.py` đặt địa chỉ theo mục 5 và tốc độ 115200, dán nhãn địa chỉ. Hướng dẫn:
   [05](../05_VAN_HANH_GIAO_DIEN.md) mục 4.
2. Đọc dải đo trên nhãn. Dải ≤ 300 dùng `scale=0.01`, dải > 300 dùng `0.1`.
3. Gắn xong mô-đun nào thì sửa dòng `Meter` của nó thành `installed=True` trong `hardware.py`.
4. Kết nối lại, chọn **COM đo**, chạy D02.
5. So số đọc với đồng hồ, đặc biệt dấu của −15 V và −10.24 V.

Nếu chỉ mới gắn một phần, những mô-đun còn lại vẫn cho kết quả danh định.

### Việc 6. Chạy P01 và P02

Chạy không gắn khối trước để kiểm áp; dòng sẽ không đạt vì chưa có tải. Sau đó gắn khối. Dùng chế độ **Kiểm tra bằng tay** và **Dừng ở
mỗi bước**, có người đứng cạnh nút ngắt nguồn. Tần số: đo bằng oxilo và đổi `ask=True` cho `hz_A`, `hz_B`, `hz_C` để nhập số đo.

### Việc 7. Chạy P03–P24

Dùng khối đã biết là tốt. Chạy bằng tay từng bài, đo song song bằng đồng hồ, rồi mới chạy tự động. Bài không đạt thì so số đo của phần
mềm với đồng hồ trước; chỉ khi hai số khớp nhau mới xét đến khối. **Không nới dung sai để có kết quả đạt.**

### Việc 8. Sửa test đang lỗi

Bốn test sau lỗi ổn định vì ghi cứng `scale = 0.01`, `offset = 0`, trong khi `hardware.py` đã có hệ số khác:

- `test_channel_check`: `test_page_buttons_drive_the_backend_and_leaving_the_page_ends_safely`
- `test_channel_check`: `test_adc_read_selects_its_mux_channel_and_keeps_raw_word`
- `test_stm32_bench`: `test_decode_adc_and_meter_registers`
- `test_virtual_port`: `test_di_shows_a_new_mux_channel_only_after_the_main_loop_ran_it`

Cách sửa: tính giá trị kỳ vọng từ hệ số khai báo, như `dac_code`/`dac_volts` trong `tests/test_stm32_bench.py` đã làm cho DAC. Không đổi hệ
số trong `hardware.py` để test đạt.

Ngoài ra vài test phụ thuộc thời gian có thể lỗi khi máy bận (lần này là
`test_dialog_draft_edit_read_and_invalid_edit_cannot_send_previous` trong `test_stm32_modbus`). Gặp thì chạy riêng module để phân biệt.

### Việc 9. Xử lý giá trị chưa đo trong biên bản

Cần quyết định cách xử lý khi mô-đun không gắn. Phương án đề xuất: thêm tùy chọn cho từng `Meter` trong `hardware.py`, chọn một trong ba:
nhập tay số đo từ đồng hồ, bỏ qua và ghi "không đo", hoặc lấy danh định nhưng ghi rõ trên biên bản. Phương án chưa được duyệt, chưa có mã.

### Việc 10. Đăng nhập thật

Cần chốt: ai tạo tài khoản, có mấy quyền, lưu ở đâu, quên mật khẩu thì làm gì. Hiện tên đăng nhập có được ghi vào phiên nhưng không có giá
trị xác thực người kiểm tra.

### Việc 11. Dọn tài liệu và đưa firmware vào Git

Sửa các dòng ở bảng "Chỗ tài liệu đang lệch thực tế" và đưa `PM_STM32` vào một repo riêng. Các file ở gốc repo đang chờ quyết định giữ hay
xóa: `cmd`, `git_daily.ps1`, `git_daily.sh`, `Giao diện kiểm tra tự động neon xanh.png`.

## 13. Quyết định còn chờ

| Câu hỏi | Ai quyết định |
|---|---|
| Tiêu chí dòng cho từng nguồn DC ở P02; các dung sai tạm ±10 % | Phụ trách kỹ thuật khối 1101K |
| Mô-đun không gắn thì biên bản ghi thế nào (việc 9) | Chủ dự án, KCS |
| Đo tần số ba pha bằng gì | Chủ dự án |
| Có bắt buộc tự kiểm tra đạt mới cho chạy bài không | Chủ dự án |
| Có giữ chức năng ghi thanh ghi thô cho người vận hành không | Chủ dự án |
| Chế độ bằng tay: sau mỗi bài P03–P24 giữ nguồn hay ngắt (hiện đang giữ) | Chủ dự án |
| Thời gian watchdog khi mất liên lạc | Người làm firmware |
| Ai có quyền gì khi đăng nhập | Chủ dự án |

Các mục đánh dấu ❓ trong [Yeu cau gia thu.md](../../Yeu%20cau%20gia%20thu.md) là danh sách gốc.

## 14. Khi gặp lỗi

| Hiện tượng | Kiểm tra |
|---|---|
| "Không có phản hồi STM32 (slave 11)" | Nguồn bo CPU, dây A/B, đúng cổng COM, 115200, không phần mềm khác giữ COM |
| Kết nối được nhưng mọi lệnh sai | Firmware CPU không cùng bản đồ thanh ghi với phần mềm |
| P03–P24 báo BLOCKED | Chưa chạy P01, P02 hoặc nguồn đã bị ngắt |
| "Mô-đun đo … không trả lời đúng" | Địa chỉ, nguồn 24 V, dây RS485 của mô-đun được nêu tên; sau lỗi phải kết nối lại COM đo |
| ERROR do CPU khởi động lại | Sụt nguồn bo CPU khi đóng rơ-le |
| Timeout giữa lượt | Coi trạng thái đầu ra là **chưa biết**: ngắt nguồn tay rồi mới kết nối lại |
| Bật nguồn nhưng không có điện ra | `BoardErr`, ID bo RLPW, đèn rơ-le trên bo |
| Không có xung hoặc 5 V | Nguồn +5 V tại a2, b2 của giắc CPU |
| Sửa `hardware.py` xong phần mềm không mở | Đọc thông báo lỗi nạp cấu hình; chạy `python -B -m tests.trace_bench_plan P01` để xem lỗi |
| Tự kiểm tra chặn cả D01 | Có mô-đun `installed=True` nhưng chưa chọn COM đo |

Xem khung truyền gần nhất: Chi tiết kết nối → Hai mảng STM32. Gỡ lỗi sâu hơn: [03](../03_LUONG_MODBUS_TRONG_CODE.md) mục 10–13.

## 15. Quy tắc làm việc

Quy tắc bắt buộc nằm ở [AGENTS.md](../../AGENTS.md). Những điều dễ vi phạm nhất:

- Giao diện không chạm vào COM; mọi lệnh đi qua `Backend`.
- Không viết mã rẽ nhánh theo tên A45 hay mã bài. Khác biệt giữa các giá thử khai báo trong `benches/`.
- Không đổi địa chỉ, tốc độ hay bản đồ thanh ghi ở một phía. PC và firmware phải đổi cùng lúc.
- Không tự gửi lại lệnh sau lỗi.
- Trước thay đổi lớn: nén toàn bộ project vào `.backup/` và kiểm file ZIP.
- Sau mỗi đợt sửa: chạy test, cập nhật `PROGRESS.md`. Test không được mở COM thật.
- Mỗi nội dung chỉ ghi ở một tài liệu; nơi khác dẫn liên kết.
- Giao diện và tài liệu viết tiếng Việt; số thập phân trên giao diện dùng dấu chấm.
- Nếu dùng Claude Code: `CLAUDE.md` và `.claude/skills/` đã cấu hình sẵn cho project.

## 16. Lộ trình đọc cho người mới

| Khi nào | Đọc | Để làm gì |
|---|---|---|
| Ngày 1 | Tài liệu này; [README](../../README.md); làm bài tập ở mục 4 | Chạy được mô phỏng |
| Ngày 1–2 | `Thuyết minh phần cứng -phần mềm.docx` | Hiểu toàn hệ thống |
| Ngày 2 | [05 Vận hành](../05_VAN_HANH_GIAO_DIEN.md); `benches/a45/tests.yaml` và `hardware.py` | Biết thao tác và biết bài đo khai báo ra sao |
| Trước khi chạm phần cứng | [09](../09_PHAN_BO_DAU_DAY_A45.md), Excel đấu dây, [04](../04_FIRMWARE_VA_PHAN_CUNG.md), [08](../08_DIEU_KHIEN_BO_CON.md) | Làm việc 1–7 |
| Trước khi sửa mã PC | [AGENTS](../../AGENTS.md), [01](../01_KIEN_TRUC_PHAN_MEM.md), [03](../03_LUONG_MODBUS_TRONG_CODE.md), [06](../06_CAU_HINH_PROFILE.md) | Làm việc 8–11 |
| Khi làm giá thử khác | [07 Chuyển giá thử mới](../07_CHUYEN_GIA_THU_MOI.md) | Tái sử dụng phần mềm |

## 17. Thông tin người bàn giao cần điền

Những nội dung dưới đây không tìm thấy trong hồ sơ.

**Hiện trạng phần cứng**

| Câu hỏi | Trả lời |
|---|---|
| Lượt chạy 18/12 và 20/12 có gắn khối 1101K không? Khối tốt hay chưa rõ? | [cần bổ sung] |
| Giữa lượt 16:48 và 17:02 ngày 18/12 đã thay đổi gì? (số đo từ khoảng 0 V chuyển thành 1.8–12.4 V) | [cần bổ sung] |
| Bo nào đã lắp, đã nạp ID đúng? (RLPW 3, RLMatrix 6 và 7, RLMUX 10 và 11) | [cần bổ sung] |
| Bo CPU đang chạy firmware ngày nào? | [cần bổ sung] |
| Bo CPU đã hàn lại ADC/DAC theo phương án 16/12 chưa? Bảng điểm hiệu chuẩn ở đâu? | [cần bổ sung] |
| Đã đấu dây theo Excel tới đâu? Có chỗ nào khác Excel? | [cần bổ sung] |
| +5 V đã cấp vào a2, b2 của giắc CPU chưa? | [cần bổ sung] |
| Có bao nhiêu mô-đun đo, đã đặt địa chỉ những mô-đun nào, vì sao đang để `installed=False`? | [cần bổ sung] |
| Có nút dừng khẩn cấp, áptômát, cầu chì chưa? | [cần bổ sung] |

**Con người và quyền truy cập**

| Nội dung | Trả lời |
|---|---|
| Người bàn giao, người nhận, ngày ký | [cần bổ sung] |
| Người phụ trách phần cứng, firmware, kỹ thuật khối 1101K | [cần bổ sung] |
| Quyền truy cập repo GitHub cho người nhận | [cần bổ sung] |
| Bản quyền Keil MDK và mạch nạp | [cần bổ sung] |
| Hạn hoàn thành, yêu cầu nghiệm thu | [cần bổ sung] |
| Nơi để thiết bị, đồng hồ, oxilo, khối mẫu | [cần bổ sung] |
