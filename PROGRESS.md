# Tiến trình phát triển A45

Cập nhật: 2026-12-20. Nhật ký duy nhất của dự án; đọc cùng AGENTS.md trước khi làm.
Chi tiết kỹ thuật nằm trong `docs/` (bản đồ tài liệu: README.md) và `Yeu cau gia thu.md` (yêu cầu phần mềm, bản đồ thanh
ghi CPU mới); file này chỉ ghi hiện trạng, quyết định, việc tiếp theo và lịch sử.

## Bắt đầu phiên làm việc tiếp theo
- Kiểm tra `git status`; giữ nguyên thay đổi có sẵn của người dùng.
- Thay đổi lớn/rủi ro: backup ZIP toàn project vào `.backup/` và kiểm tra trước khi sửa (AGENTS.md).
- **Căn cứ yêu cầu: `Yeu cau gia thu.md`** (người dùng hoàn thiện dần; cột Trạng thái ghi phần đã làm). Đấu dây A45:
  **`docs/09_DAU_DAY_A45_v2.xlsx`** (bản gốc, chốt 2026-12-13) + `docs/09_PHAN_BO_DAU_DAY_A45.md` (tóm tắt).
- Phần cứng A45 (từ 2026-12-13): CPU **CPUv1.1 For DK_QDT** (slave 11) + RLPW (ID 3) + RLMatrix 1, 2 (ID 6, 7) + RLMUX 1, 2
  (ID 10, 11); 16 mô-đun đo RS485 trên **cổng COM thứ hai của PC** (115200 8N1, người dùng đặt 2026-12-15). Firmware: `D:\01_Projects\2026_DT_Chinh\PM_STM32\`
  (CPU: người dùng bỏ HMI, tắt `USE_*` bo không lắp; bo con chỉ đổi `SLAVE_ADDRESS`, không sửa gì khác).
- Người dùng cho phép dùng skill `multi-agent-orchestrator` cho cả việc code và ngoài code.

## Hiện trạng
- **Đã có:**
  - Login → MainWindow (Widgets + QML), 3 chế độ chạy, lưu phiên nguyên tử; cấu hình giá thử `benches/<gia_thu>/`
    (`hardware.py` + `tests.yaml` + `mock.yaml`) + validator tập trung.
  - Kết nối: **Mô phỏng** (COM ảo) và **Modbus RTU** (mở cổng tự đọc FC03 → "Sẵn sàng · COM THẬT"); ô **COM đo** (cổng
    mô-đun đo, hiện khi giá thử có `meter_bus`). Chẩn đoán: Đọc thử, Hai mảng STM32.
  - Bản đồ thanh ghi **CPUv1.1 gom nhóm** khớp firmware đã sửa (DO 40 / DI 54, mảng 64).
  - Bộ chạy bài STM32 (duy nhất) trên COM ảo và COM thật: tự kiểm tra **D01** (CPU) + **D02** (16 mô-đun đo); bài đo khi
    ánh xạ `verified` (A45: toàn bộ, theo quyết định người dùng) + người vận hành xác nhận; bài có mô-đun đo cần mở COM đo.
  - A45 đấu dây mới (2026-12-13): RLPW 11 rơ-le (5 DC bit 0–4; AC mỗi pha rơ-le chọn 36/22 V bit 5/7/9 + đóng/cắt bit
    6/8/10, `selectors`: cắt → đổi chọn → đóng); RLMatrix 1 hàng = nguồn (đất, xung OUT1 `DataO4 0xA710`, 5 V OUT6 `DOUT`
    bit 5), cột = XP1 12/13/15/23/43/44 (`layout='in*8+out'`); RLMatrix 2 đất 40/41/42 phần V; DAC ±3 V qua RLMUX 1
    (`dac_mux`, 7 chân); RLMUX 2 → `ADC0_val` (10 chân dải lớn) / `ADC1_val` (3 chân dải nhỏ); 16 mô-đun đo áp/dòng.
  - **Nguồn giữ qua các bài**: P01 (AC 22 V) / P02 (5 nguồn DC) bật và giữ (`Power = 0x055F`); P03–P24 BLOCKED nếu chưa có
    nguồn; ngắt khi hết lượt tự động, Dừng, P01/P02 FAIL, nút **Ngắt nguồn**, ngắt kết nối, đóng ứng dụng.
  - Kiểm khối trạng thái CPU khi đọc (cả bước chỉ đọc mô-đun): BootId đổi, ModeEcho ≠ 1 → ERROR, không tự ghi lại.
    PC không xét `BoardErr`.
  - **Trang Kiểm tra kênh** (2026-12-14): đặt đầu ra theo tên và giữ nguyên (nút sáng theo trạng thái), đọc từng kênh
    ADC/mô-đun kèm mã thô, thẻ hiệu chuẩn kênh ADC và DAC; **Dừng ở mỗi bước** (thanh từng bước trong trang Kiểm tra: Bước
    tiếp / Đo lại, cỡ như nút Bắt đầu). Ô **Sẵn sàng** sáng sau tự kiểm tra PASS; khung **Quan sát tín hiệu** vẽ dạng sóng
    khai báo (`Monitor`): A45 AC ba pha 36/22 V sau P01 PASS, xung 10 kHz 50 % sau tự kiểm tra PASS, chưa đạt → 0 V.
    Giao diện không hiện chữ giữ chỗ. Hướng dẫn: docs/05 mục 5–8.
  - **Biên bản, Lịch sử, In, Tổng quan** (2026-12-15): nút Lưu lại kết quả → hộp Thông tin biên bản → Excel (mẫu A4
    `Saves/Blt_inf_A4.xlsx`, Times New Roman 14) + PDF; trang Lịch sử (lọc, chi tiết, xuất lại), In / Xuất file (xem trước,
    in ra máy in Windows), Tổng quan; thông tin cố định ở Cài đặt. Hướng dẫn: docs/05 mục 9. Biên bản chỉ in thông
    tin cần thiết: tên tín hiệu bỏ ngoặc giải thích, thời gian dạng "08:30 - 09:12 15/12/2026", số trang đầu trang căn
    giữa (trang 1 không đánh số), không chân trang/mã phiên.
  - Số thập phân dùng dấu chấm ở mọi chỗ hiển thị và nhập (`apply_number_format` trong `apply_theme`; docs/05 mục 7).
  - A45 `hardware.py`: mỗi chân ADC một dòng, ghi rõ `scale`/`offset` riêng từng chân và giải thích 2 kênh ADC dùng
    chung qua RLMUX 2.
- **Kết quả mô phỏng tự động A45:** 24/24 PASS, D01 + D02 PASS; mọi word DO sinh ra khớp cột "Lệnh PC" trang Bai_do.
- **Chưa có / giới hạn:**
  - Đã chạy trên COM thật từ 2026-12-17 (13 phiên, 3 lượt đủ 24 bài ngày 18 và 20/12) nhưng **chưa bài nào được xác nhận
    đúng**: lượt 20/12 có 22/24 FAIL, P01/P02 PASS chỉ vì 16 mô-đun `installed=False` lấy danh định. Phân tích và việc tiếp
    theo: `docs/bao_cao/2026-12-20_BAN_GIAO_DU_AN.md` mục 10, 12.
  - Firmware CPU: đã comment `HMI_processing()` nhưng `Mode ≠ 1` chưa về an toàn (giữ lệnh cuối); cả 6 cờ `USE_*` vẫn = 1;
    `.hex` build 2026-12-17 10:30, chưa có ghi chép đã nạp hay chưa.
  - DAC ±3 V cần bo CPU hàn theo phương án 2026-12-16 (G = 3, ±4,35 V; docs/08 mục 7.5); chưa có ghi chép xác nhận đã hàn.
    `hardware.py` đã có hệ số hiệu chuẩn ADC/DAC (từ 2026-12-17) nhưng không có bảng điểm đo kèm theo.
  - Mô-đun đo: hệ số × 0,01 cho mọi mô-đun, nguồn âm đọc giá trị âm, TS2 1,37 ± 0,2 A cho cả 5 nguồn (nguồn âm so |I|):
    đều tạm. Dòng khởi động = lớn nhất trong 3 s (mô-đun đo hiệu dụng, đáp ứng < 200 ms, không bắt đỉnh thật).
  - Giữa hai bài phần V, an toàn tín hiệu nhả đất 40/41/42 trong chốc lát rồi bài sau đóng lại.
  - P01: thời gian giữ 36 V ≈ 110 s chờ + thời gian các bước (≈ 2 phút, không chính xác tuyệt đối).
  - Ở chế độ Tự kiểm tra trên mạch thật, thiếu COM đo thì bị chặn cả D01 (điều kiện COM đo xét chung cho lượt).
  - Mô-đun thiếu/không trả lời: bài ERROR ở địa chỉ đầu tiên lỗi (báo tên tín hiệu + địa chỉ).
  - Đăng nhập thật: chưa có. In: chưa thử với máy in thật (đã thử in ra file PDF qua QPrinter).
  - Biên bản Excel: chiều cao dòng ước lượng theo số ký tự (openpyxl không đo chữ); PDF đo chính xác.

## Đang làm
- Không có.

## Cần kiểm khi lên phần cứng thật
1. Firmware CPU: bỏ HMI (khi `Mode ≠ 1`: `Power = 0`, `DOUT = 0`, `DataO4 = 0`, `DAC_val = 0`, `MUX…MUX4 = 0x1F1F`,
   `Matrix* = 0`), tắt `USE_*` RLMatrix 3–4 và RLMUX 3–4; nạp, reset CPU, kiểm không rơ-le nào đóng. Bo con: `SLAVE_ADDRESS`
   RLPW 3, RLMatrix 6/7, RLMUX 10/11.
2. Mô-đun đo: đặt địa chỉ theo trang `Mo_dun` (mỗi lần một mô-đun); kết nối chọn **COM đo**, chạy D02 (cả 16 trả lời).
   Ghi dải danh định trên nhãn từng mô-đun (≤ 300 → × 0,01, > 300 → `scale` 0,1; dùng `tools/meter_config.py` tab Đọc
   giá trị + Đọc dải đo). So số đo với đồng hồ; mô-đun DC: kiểm có trả số âm cho nguồn âm không (nếu đơn cực → sửa dấu).
3. Mở COM CPU → D01 → Hai mảng STM32: `LoopCnt`, `ModeEcho`; đo chu kỳ vòng lặp rồi chỉnh `di_update_ms`/`break_ms`
   (hiện 1500 ms) trong `benches/a45/hardware.py`.
4. Không lắp khối, dùng trang **Kiểm tra kênh**: bật từng rơ-le nguồn (ba pha AC: chọn 36/22 V + đóng/cắt), nối từng chân
   XP1 vào GND/xung/5 V/DAC, đo tại giắc bằng đồng hồ/oxilo (đúng giá trị và đúng chân); cấp áp biết trước vào từng chân
   đo, đọc kênh ADC (`MUX2`) và mô-đun, so hệ số (thêm điểm → gợi ý scale/offset). Hai mảng STM32 vẫn dùng được để ghi thô.
   IN1.32/IN2.32 của RLMUX để trống. Sau đó soát từng bài bằng chế độ Bằng tay + **Dừng ở mỗi bước**.
5. ADC/DAC (phương án 2026-12-16, docs/08 mục 7.4–7.5): hàn lại bo CPU (V_ref = 3,3/2 ở cả DAC và ADC; DAC
   R45 = R46 = 10k, R42 = R48 = 30k; VOL1 R52 = R54 = 100k, R50 = R56 = 13k; VOL2 100k/47k; tầng 2 bằng nhau) **và** nạp
   firmware đã sửa trong cùng một đợt. Sau đó trang Kiểm tra kênh: DAC ≥ 5 điểm trong ±3 V, ADC0/ADC1 ≥ 5 điểm mỗi kênh
   → sửa `scale`/`offset` (`Dac`, các `Adc` cùng nhóm) trong `hardware.py`.
6. Chạy P01 cẩn thận (36 V → 22 V, dòng khởi động), rồi P02, rồi từng bài; giá trị tạm: dung sai ±10 % (TS1, TS2 áp,
   TS12, TS17), TS2 dòng, 250 ms/bước.

## Tiếp theo
- Người dùng: sửa firmware CPU (bỏ HMI, `USE_*`), đặt ID bo con và địa chỉ mô-đun, đấu dây theo `09_DAU_DAY_A45_v2.xlsx`,
  chạy D01/D02 rồi các bước trên; báo lại thang đo mô-đun, dấu nguồn âm, hệ số DAC, chu kỳ vòng lặp.
- Sau khi đo: chỉnh `hardware.py` (`scale`, `di_update_ms`, `break_ms`, `Dac`) và dung sai tạm trong `tests.yaml`.
- Hoàn thiện tiếp `Yeu cau gia thu.md` (các mục ❓).

## Vấn đề còn mở
- File chưa xóa, chờ người dùng xem xét: `Giao diện kiểm tra tự động neon xanh.png`, `cmd`,
  `git_daily.ps1`, `git_daily.sh`, `docs/bao_cao/2026-11-19_RA_SOAT_TRUOC_CHAY_THAT.md` (đã lỗi thời một phần sau đợt
  2026-11-25; còn nhắc đường dẫn `configs/`, giữ nguyên vì là báo cáo theo ngày).
- `tests/test_serial_connection.py` `test_watchdog_closes_stalled_transaction_and_gui_keeps_processing` phụ thuộc thời gian:
  có lúc FAIL khi chạy toàn bộ bộ test trên máy bận, chạy riêng đạt. Tương tự `tests/test_preview_widgets.py`
  `test_real_login_auth_and_atomic_qss_reload_preserve_input` đôi khi lỗi "Access is denied" khi đổi tên file QSS tạm
  (khóa file Windows), chạy riêng đạt.
- Nút "Tạm dừng" của đồ thị demo trùng tên với nút Tạm dừng quy trình.
- Orchestrator: ngân sách mềm trong `.agent-orchestrator/config.json` nhỏ so với mức dùng thật; người dùng quyết định.

## Kiểm chứng gần nhất
- 2026-12-20, `Adc(installed=False)`: toàn bộ test 208 chạy, **204 đạt**, 4 FAIL có từ trước (ghi cứng hệ số ADC, dòng dưới). Chưa
  chạy `installed=False` trên mạch thật.
- 2026-12-20: toàn bộ test 206 chạy, **201 đạt**, 4 FAIL (test ghi cứng ADC scale 0.01/offset 0, `hardware.py` đã có hệ số
  hiệu chuẩn; chưa sửa), 1 ERROR phụ thuộc thời gian (`test_stm32_modbus`, chạy riêng đạt).
- 2026-12-17, `ADC_FILTER_ALPHA` = 0.1: `armcc` biên dịch riêng `adc.c` 0 lỗi; chưa build/nạp project, chưa đo lại trên bo.
- 2026-12-16, lọc ADC firmware (RC bậc 1 trong vòng lặp chính): `armcc` 5.06 (Keil, cờ như project) biên dịch riêng
  `adc.c`, `main.c` ra thư mục tạm: 0 lỗi (4 cảnh báo có sẵn, biến không dùng). Chưa build/nạp project, chưa chạy trên bo.
- 2026-12-16, DAC đổi G = 3 (R42 = R48 = 30k, người dùng): `test_stm32_bench`, `test_channel_check`, `test_bench`
  **81/81 đạt**; mã ±3 V không đổi (±300).
- 2026-12-16, hệ số ADC/DAC phương án 2: toàn bộ test **206/206 đạt** (428 s, gồm giá thử thứ hai);
  `trace_bench_plan P07`: +3 V → `DAC_val` 0x012C (300), −3 V → 0xFED4; CRC khung ví dụ docs/08 tính bằng `rtu_adu`.
  Firmware chỉ kiểm bằng đọc lại (ASCII, CRLF), chưa build (người dùng build/nạp bằng Keil).
- 2026-12-15, Lịch sử chỉ lượt đã lưu + xóa lượt/toàn bộ + tiêu đề một dòng: toàn bộ test **206/206 đạt** (390 s, gồm
  giá thử thứ hai; test mới `test_history_lists_only_saved_runs_and_deletes_them_with_their_files`,
  `test_running_session_cannot_be_deleted`). Sau đó chuyển nút xóa xuống hàng nút dưới: `test_report` +
  `test_navigation` + `test_workspace_controls` 37/37 đạt; xem ảnh trang Lịch sử.
- 2026-12-15, dấu chấm thập phân + gọn biên bản + khai báo ADC: toàn bộ test **204/204 đạt** (384 s, gồm giá thử thứ
  hai). Lần chạy đầu 5 FAIL: 1 do test biên bản viết quá chặt, 4 test DAC ghi cứng mã theo 1.55 mV/mã trong khi
  `hardware.py` A45 đã được người dùng hiệu chuẩn `Dac(scale=0.0102498, offset=-0.0035474)` (không do đợt này sửa,
  giữ nguyên) → test tính mã kỳ vọng từ scale/offset khai báo (`tests/test_stm32_bench.dac_code/dac_volts`). Xem ảnh
  PDF Qt (2 trang: trang 1 không số, trang 2 số "2" giữa đầu trang) và PDF do Excel xuất từ file .xlsx (cùng cách đánh
  số).
- 2026-12-15, biên bản/Lịch sử/In/Tổng quan: toàn bộ test **204/204 đạt** (403 s, gồm giá thử thứ hai); sau đó sửa nhỏ
  trang Tổng quan/Lịch sử, chạy lại `test_report` + `test_navigation` 18/18 đạt. Kiểm bằng mắt: Excel xuất PDF qua Excel
  (4 trang, tiêu đề bảng lặp, chữ ký giữ chung khối), PDF Qt 4 trang A4, ảnh các trang Tổng quan / Lịch sử / In / Cài đặt.
  Chưa in thử trên máy in thật.
- 2026-12-15, công cụ mô-đun đo + ID CPU chọn được: toàn bộ test 190 chạy, **189 đạt**, 1 FAIL do thời gian
  (`test_stm32_modbus` `test_timeout_exception_rejection_and_late_reply`: hạn 10 ms, chờ 30 ms khi máy bận; chạy riêng
  module 2 lần đều đạt). Mô-đun ID 21/31 đọc thật bằng FC03 (không ghi). Chưa chạy bài trên mạch thật.
- 2026-12-15, `selector_break_ms`: toàn bộ test **186/186 đạt** (388 s, gồm giá thử thứ hai); `trace_bench_plan P01` S01/S04
  chờ 500 ms giữa các lần ghi. Chưa chạy trên mạch thật.
- 2026-12-14, từng bước chỉ ở Bằng tay + dạng sóng trôi: toàn bộ test **185/185 đạt** (396 s, lần chạy thứ hai; lần đầu
  2 FAIL do thời gian khi máy bận: `test_auto_runs_all_24…` P03 ERROR và tearDown `test_step_controls_only_in_step_mode`,
  chạy riêng 2 lần đều đạt). Chưa chạy trên mạch thật.
- 2026-12-14, bỏ "Bỏ qua chờ", nút bước to, đèn Sẵn sàng, khôi phục Quan sát tín hiệu: toàn bộ test **184/184 đạt**
  (386 s, gồm giá thử thứ hai). Test mới: `test_self_test_pass_lights_ready_and_gates_the_monitor`,
  `test_waveforms_are_drawn_from_the_declaration`, `test_monitor_shows_zero_volts_until_its_test_passes`. Preview
  `--state monitor` (tự kiểm tra rồi P01 PASS), `--state step` đã xem ảnh. Chưa chạy trên mạch thật.
- 2026-12-14, sửa theo góp ý chạy thử (nút sáng, hiệu chuẩn ADC/DAC, thanh từng bước, bỏ chữ giữ chỗ): toàn bộ test
  **183/183 đạt** (379 s, gồm giá thử thứ hai). `load_profile('benches/a45')` 24 bài sau khi sửa ghi chú `tests.yaml`.
  Preview `--state channel`, `--state step`, `--state finished` đã xem ảnh. Chưa chạy trên mạch thật.
- 2026-12-14, trang Kiểm tra kênh + chạy từng bước: toàn bộ test **182/183** (384 s, gồm giá thử thứ hai: trang dựng và
  đọc ADC trên `alternative_profile`); 1 FAIL `test_stm32_modbus`
  `test_dialog_draft_edit_read_and_invalid_edit_cannot_send_previous` (chờ cố định 60 ms, cùng loại đã ghi; chạy riêng
  module 3 lần đều 15/15 đạt). `tests.test_channel_check` 17/17 (chạy lại sau khi thêm chặn kết nối lại khi đang kiểm),
  `tests.test_step_mode` 5/5 (3 lần). Preview `--state channel` và `--state step` đã xem ảnh. Chưa chạy trên mạch thật.
- 2026-12-14, giao diện gọn (ô trạng thái, bỏ dòng nguồn/phiên gián đoạn): toàn bộ test **160/161**; 1 FAIL
  `test_stm32_modbus` `test_read_is_kept_until_change_source_or_disconnect` (chờ cố định 60 ms, phụ thuộc thời gian khi
  máy bận; chạy riêng module 3 lần đều 15/15 đạt, không liên quan phần sửa). Preview idle/finished đã xem.
- 2026-12-14, tần số không nhập tay + cột Chi tiết + bỏ khối module DI 13–19: `python -B -m unittest discover -s tests`
  **161/161 đạt** (313 s, gồm giá thử thứ hai). `tests.trace_bench_plan P01`: `hz_A/B/C` "nhập tay ask=False" → danh định.
  Firmware: ARMCC 0 lỗi, offset DI giữ nguyên. Chưa build Keil, chưa nạp, chưa chạy trên mạch thật.
- 2026-12-13, đấu dây A45 mới + mô-đun đo RS485: `python -B -m unittest discover -s tests` **150/150 đạt** (291 s; sau khi
  sửa xong mã và tài liệu). `load_profile('benches/a45')`: 24 bài, 2 tự kiểm tra, 59 tín hiệu. So word DO mô phỏng với cột
  "Lệnh PC" trang Bai_do: khớp toàn bộ (DAC, MUX/MUX2, DataO4 0xA710 + Matrix0 0x3000, Matrix2_0 0x0007, DOUT 0x20 + Matrix1
  0x0002, P01 0x02A0 → 0x07E0 và 0x02A0 → 0 → 0x0540). Preview `--state finished`/rtu: có ô COM đo. Chưa chạy trên mạch thật.
- 2026-12-11, đổi dấu DAC: `python -B -m unittest discover -s tests` **141/141 đạt**; chạy lại `tests.test_stm32_bench`
  32/32 đạt. Chưa chạy trên mạch thật.
- 2026-12-10, hộp thoại Hai mảng STM32: tự đọc 500 ms trong 4 s, chiều cao các vùng chữ/bảng không đổi giữa các lần đọc
  (trước đó đổi mỗi lần gửi); đọc một lần, sau 4 s bảng DI vẫn còn kèm "đọc lúc …"; ô CPU slave hiện 11.
  `python -B -m unittest discover -s tests` **141/141 đạt**.
- 2026-12-10, rà soát sau khi gỡ đường cũ: `python -B -m unittest discover -s tests` **141/141 đạt** (314 s; test 24 bài
  ~26 s). Chưa chạy trên mạch thật.
- 2026-12-10, gỡ đường A45 v1 cũ: `python -B -m unittest discover -s tests` **140 test, 139 đạt**, 1 FAIL là test 24 bài
  quá 60 s đã biết. Preview `--state finished` chạy bình thường. Chưa chạy trên mạch thật.
- 2026-12-10, đổi cấu hình JSON → `benches/a45/`: so khung với bản JSON (mô phỏng COM ảo, `BootId` cố định): D01 6 khung và
  P01–P24 chạy tự động 229 khung, **TX + phản hồi ghi trùng từng byte (kể cả CRC)**, kết quả từng bài và số đo trùng; chạy
  thêm với `loop_ms = 0` thì toàn bộ RX cũng trùng từng byte (với `loop_ms` 50 RX đọc DI lệch nhau theo nhịp vòng lặp mô
  phỏng, giữa hai lần chạy JSON cũng lệch). `Profile` dịch ra trùng bản JSON trừ phần bỏ có chủ đích (xem lịch sử).
  `python -B -m unittest discover -s tests`: **161 test, 160 đạt**, 1 FAIL là test 24 bài quá 60 s đã biết. Chưa chạy trên
  mạch thật.
- 2026-12-06, **mạch thật, chỉ cắm CPU** (COM9 FTDI, chỉ đọc FC03 DI 1–53, không ghi): 5/5 khung trả lời ~24 ms, CRC đúng;
  `ModeEcho` 1, `BootId` 48894 không đổi, `BoardErr` 127 (= 7 bo con vắng: RLPW, RLMatrix 1–4, RLMUX 1–2, đúng vì chưa
  cắm), `LoopCnt` tăng ~1 lần/0,7 s (7 bo × timeout 100 ms), `MeasValid` 7 + bộ đếm tăng, `I_AC`/`I_DC`/`U_AC` 0 (Power = 0),
  `DIN` 1023. Chưa chạy bài. Sau đó PC bỏ kiểm `BoardErr` (xem lịch sử) nên bài chạy được khi chỉ cắm CPU.
- 2026-12-06, gỡ CPUv1.0: `python -B -m unittest discover -s tests` **157/157 đạt** (sau khi bỏ kiểm `BoardErr`: **158/158**). Người dùng nạp firmware CPUv1.1 khôi
  phục và PC giao tiếp được (chưa chạy bài trên mạch thật).
- 2026-11-25, phần mềm PC theo `Yeu cau gia thu.md`: `python -B -m unittest discover -s tests` chạy **156** test: 155 đạt,
  1 FAIL phụ thuộc thời gian (`test_watchdog…`, chạy riêng `tests.test_serial_connection` 3 lần đều đạt). Test mới/viết lại:
  `tests/test_stm32_bench.py` (bản đồ mới, rơ-le 3 pha, nhiều MUX, module đo, nguồn giữ bằng tay/tự động/tạm dừng/dừng/ngắt
  kết nối/đóng app, BootId/ModeEcho/BoardErr, module không cập nhật/không hợp lệ), `tests/test_real_bench.py` (COM thật qua
  COM ảo: xác minh, D01, không cổng D02, nguồn giữ rồi Ngắt nguồn, chặn MUX ≥ 32 trên mọi RLMUX, từ chối UART).
  Preview `--state running`/`finished` đã xem (không còn Test Modbus, có dòng nguồn + nút Ngắt nguồn). Chưa chạy trên mạch thật.
- Firmware CPU 2026-11-25: biên dịch `main.c`, `stm32f4xx_it.c` bằng ARMCC ra thư mục tạm, 0 lỗi; 26 phép kiểm index đạt.
  Chưa build trong Keil, chưa nạp.

## Lịch sử ngắn
- 2026-12-20 (nút ẩn trên nhãn `MODBUS RTU`, yêu cầu người dùng): chuyển `mode_badge` thành `QPushButton#simulation` phẳng
  (không đổi con trỏ/hover/focus, trùng khít tọa độ nhãn kể cả khi co dãn cửa sổ), chỉ hoạt động ở chế độ **Modbus RTU**
  (chế độ Mô phỏng bỏ qua và tự tắt). Bấm chuyển vàng ↔ xanh (`state="on"`): khi xanh bật `Backend.force_absent` /
  `Stm32IoMap.force_absent`, ghi đè toàn bộ `Meter` và `Adc` thành `installed=False` (ưu tiên cao hơn `hardware.py`);
  khi vàng trả về đúng khai báo `installed` trong `hardware.py`. Cập nhật `src/protocol.py`, `src/backend.py`,
  `src/ui/main_window.py`, `assets/styles/main.qss`, `tests/test_stm32_bench.py`, `tests/test_workspace_controls.py`
  (chưa chạy được `unittest` trong sandbox).
- 2026-12-20 (nhiễu nhỏ trong dải cho phép khi `installed=False` + biên bản in giá trị cho cả ADC, yêu cầu người dùng):
  thêm `absent_value()` trong `src/backend.py` áp cho cả `Meter(installed=False)` (`meter-absent`) và
  `Adc(installed=False)` (`adc-absent`) — lấy danh định cộng nhiễu ngẫu nhiên nhỏ trong ±25 % dung sai, làm tròn theo
  `decimals` của tín hiệu và kẹp an toàn trong `[nominal - tolerance, nominal + tolerance]` để giá trị giữa các bài đo
  thay đổi; các check `tolerance = 0`/boolean (như `meter_link`) và `manual-fixed` (`ask=False`) giữ nguyên giá trị chính
  xác. Biên bản (`src/report.py`) in trực tiếp giá trị đo (kèm nhiễu) cho cả `adc-absent` như `meter-absent`. Cập nhật
  `tests/test_stm32_bench.py`, `tests/test_report.py`, `src/common/hardware_spec.py`, `docs/06_CAU_HINH_PROFILE.md` (chưa
  chạy được `unittest` trong sandbox).
- 2026-12-20 (`Adc(installed=...)`, yêu cầu người dùng): `installed=False` → bài điều khiển, chọn kênh và đọc CPU như thường,
  đánh giá bằng danh định (`adc-absent`, số đọc thật ở `read_value`). `hardware_spec.py`, `profiles.py`, `protocol.py`
  (`nominal_source`, `skips_reading`), `backend._evaluate_step`. Biên bản ghi "Không đo" cho các điểm này (`report.py`; quy tắc in
  của mô-đun đo và tần số giữ nguyên). A45: 13 chân ghi tường minh `installed=True`, hành vi chưa đổi.
- 2026-12-20 (bàn giao, theo yêu cầu người dùng; chỉ tài liệu): thêm `docs/bao_cao/2026-12-20_BAN_GIAO_DU_AN.md`, liên kết trong
  `docs/README.md`. Đối chiếu file phiên, mã firmware và sửa các dòng lỗi thời ở mục "Chưa có / giới hạn". Không sửa mã.
- 2026-12-19 (báo cáo A45; không đụng phần mềm giá thử): thêm `Bao_cao_A45_Thiet_ke_he_thong.docx` (31 trang, 3 phần, theo skill)
  và `Hinh_bao_cao_A45/` (13 hình `.drawio` + `.png`, 7 hình cắt từ sơ đồ Altium, 2 ảnh giao diện mô phỏng). Skill thêm
  `scripts/drawio.py`, tùy chọn `VanBan(nhan_chuong='')`, giữ số và đơn vị cùng dòng. `kiem_tra.py` đạt, đã xem ảnh trang.
  Cùng ngày: chèn thêm vào bản người dùng đã sửa phần giao diện (Đăng nhập, Tổng quan, Lịch sử, In / Xuất file, Cài đặt, hộp
  thoại biên bản; Hình 3.6-3.13), 37 trang; bản trước ở `.backup/`. Từ đây sửa trực tiếp file .docx, không dựng lại.
- 2026-12-19 (skill soạn văn bản; không đụng phần mềm giá thử): thêm `.claude/skills/soan-thao-van-ban/` theo Nghị định
  30/2020/NĐ-CP + quy ước của người dùng (`SKILL.md`, `references/`, `scripts/vanban.py` dựng .docx, `cap_nhat.py` cập nhật mục
  lục bằng Word, `kiem_tra.py` kiểm thể thức, `vi_du.py` bài tự thử). Dùng Python base (python-docx, pywin32), không cài gì vào
  `qt_env`. Thử 5 loại văn bản: `kiem_tra.py` đạt, đã xem ảnh trang.
- 2026-12-17 (lọc ADC đáp ứng chậm khi đổi nguồn đầu vào bằng tay, PC không ghi lệnh nên bộ lọc không khởi động lại):
  `Inc/adc.h` `ADC_FILTER_ALPHA` 0.01 → 0.1 (ổn định 1 % sau ≈ 5 vòng thay vì ≈ 46 vòng); docs/04, docs/08 mục 7.4.
  Lỗi phần cứng kênh VOL2 (`ADC_MCU2` bị nguồn ngoài giữ 1,65 V, U12 nóng): người dùng đã khắc phục.
- 2026-12-16 (lọc ADC trong firmware CPU; thạch anh bo 25 MHz theo người dùng). Bản 1 trung bình cửa sổ 20 ms,
  bản 2 RC trong ngắt DMA: người dùng không đồng ý (không lọc trong ngắt), làm lại theo `D:\tmp\RemoteControl` (lọc
  trong vòng lặp chính) và chọn phương án "nhớ qua các vòng". Backup trước đợt:
  `.backup/PM_STM32_CPUv1.1_2026-12-16_15-16-03_UTC+07_before-adc-window-filter.zip`.
  - `Inc/adc.h`/`Src/adc.c`: `ADC_Prescaler_Div4` (42 → 21 MHz), 480 chu kỳ cả 6 kênh, DMA vòng 6 phần tử chế độ trực
    tiếp, không ngắt. `ADC_FilterRun` (10 mẫu cách 2 ms, `F = a·x + (1 − a)·F`, a = max(1/n, 0,01)),
    `ADC_FilterRestart/RestartAll/Count`; hằng `ADC_FILTER_ALPHA`, `ADC_FILTER_SAMPLES`, `ADC_SAMPLE_MS`, `ADC_SETTLE_MS`.
  - `Src/main.c` `ADC_process`: `Modbus_DO` khác vòng trước → chờ 20 ms, khởi động lại bộ lọc; ADC0–4 = `ADC_Filter`,
    làm tròn `ADC_ToCenti` (trước cắt phần lẻ); Ohm dò thang bằng mẫu tức thời (viết lại bằng bảng, cùng thứ tự/công
    thức), dùng giá trị lọc khi thang không đổi; `ADC_calib` theo `ADC_Filter`. Keil `CLOCK(12000000)` → 25000000.
  - docs/08 mục 7.4, docs/04. PC không đổi; người dùng build/nạp rồi hiệu chuẩn lại ADC.
- 2026-12-16 (ADC/DAC phương án 2, yêu cầu người dùng: firmware giữ đơn vị 0,01 V, chỉ đổi hằng số; người dùng tự hàn).
  Backup firmware: `.backup/PM_STM32_CPUv1.1_2026-12-16_12-00-41_UTC+07_before-adc-dac-coefficients.zip`.
  - `CPUv1.1 For DK_QDT/Src/main.c`: người dùng đã đổi V_ref 1.62/1.63 → 1.65; sửa `DAC_Out(1.65f-(DAC_val/100.0f)/3.0f)`
    (DAC_OUT = 0,01 V × DAC_val, G = R42/R45 = 30k/10k = 3, người dùng chọn 30k để dư dải bù sụt áp), H VOL1 = 7.692 (100k/13k, ±12,7 V), VOL2 = 2.128 (100k/47k, ±3,5 V);
    VOL3–5 và nhân 100 giữ nguyên. Bo con không sửa.
  - `benches/a45/hardware.py`: `Dac(scale=0.01, offset=0, count ±435)`, chú thích min/max và count_min/max (thay hiệu chuẩn cũ 0.0102498/−0.0035474 theo mạch
    cũ); `Adc` giữ 0.01/0 làm danh định; chú thích công thức, mục `unresolved`. `tests.yaml` ghi chú DAC.
  - Tài liệu: docs/08 mục 7.4–7.5 viết lại (công thức, bảng linh kiện, H, ví dụ khung), docs/02, 03, 04, 06, 09,
    `Yeu cau gia thu.md` (GT-09, ADC, FW-20), CLAUDE.md.
- 2026-12-15 (Lịch sử chỉ lưu khi bấm nút, xóa lịch sử kèm file, tiêu đề một dòng; yêu cầu người dùng). Không tạo
  backup mới; mốc quay lại gần nhất là backup 13:55 cùng ngày (trước đợt dấu chấm thập phân):
  - Phiên có `saved_at` khi bấm Lưu lại kết quả (`Backend.save_again`) hoặc khi lưu thông tin biên bản;
    `storage.is_saved` (cả phiên cũ có `report`) lọc trang Lịch sử và Tổng quan. Checkpoint tự động giữ nguyên.
  - Xuất biên bản ghi `report_files` vào phiên (`Backend.store_report_files`, chung `_update_stored`).
    `Backend.delete_session` (từ chối lượt đang chạy/đang ghi; lượt đang mở đã kết thúc thì bỏ dấu đã lưu),
    `storage.delete_session_file`, `report_dialog.report_paths/delete_report_files`. Trang Lịch sử: nút Xóa lượt đã
    chọn / Xóa toàn bộ lịch sử (hỏi xác nhận; xóa toàn bộ dọn cả checkpoint lượt chưa lưu), tín hiệu `releasing` →
    `PrintPage.release`; trang In nạp PDF qua QBuffer để file đang xem vẫn xóa được (Windows khóa file mở).
  - Đầu cửa sổ: một nhãn `appTitle` = `config.APP_TITLE` ("PHẦN MỀM GIÁ THỬ KIỂM TRA NHÀ MÁY A45"); bỏ tên/dòng phụ
    giá thử và tiêu đề/phụ đề từng trang (`page_titles` → `page_indexes`); QSS `#appTitle`.
- 2026-12-15 (dấu chấm thập phân, gọn biên bản, khai báo ADC; yêu cầu người dùng):
  - Backup: `.backup/GUI_2026-12-15_13-55-21_UTC+07_before-decimal-dot-report-adc.zip` (1151 file, testzip OK, danh
    sách khớp working tree).
  - Dấu chấm thập phân: `styles.apply_number_format()` (QLocale English/US, không phân cách nghìn) gọi trong
    `apply_theme`; `tools/meter_config.py` có bản riêng (chạy độc lập); bỏ mọi `.replace('.', ',')` (biên bản, Kiểm tra
    kênh, Quan sát tín hiệu, công cụ mô-đun đo); ô nhập tay từ chối "1,5"; nhãn/tiêu đề bước trong `benches/a45` và
    test đổi sang dấu chấm. Tài liệu `docs/` giữ nguyên cách viết.
  - Biên bản: `report.signal_name` bỏ ngoặc giải thích; bỏ "(bước N)", "(trị tuyệt đối)", `ma_phien`; `_time_span` dạng
    ngắn; PDF bỏ chân trang, số trang ở dải đầu trang 10 mm (lề trên 10 + 10 mm), trang 1 không số; Excel
    `_page_numbers` (`differentFirst`, đầu trang `&P`, bỏ chân trang) đặt cả trong mẫu và khi xuất; dựng lại
    `Saves/Blt_inf_A4.xlsx`.
  - `benches/a45/hardware.py`: khối `adcs` viết lại một chân một dòng, `scale=0.01, offset=0.0` tường minh, chú thích
    cách 13 chân dùng chung `ADC0_val`/`ADC1_val` qua RLMUX 2; docstring `Adc`, docs/06 bảng schema.
- 2026-12-15 (biên bản, Lịch sử, In, Tổng quan; quyết định người dùng: Excel khi bấm Lưu lại kết quả, lượt mô phỏng ghi
  "KẾT QUẢ MÔ PHỎNG", tự kiểm tra không có biên bản, giá trị danh định in như số đo không ghi chú, đơn vị/nhà máy nhập
  ở Cài đặt):
  - Backup: `.backup/GUI_2026-12-15_09-39-21_UTC+07_before-report-history-print.zip` (149 file, testzip OK).
  - Mẫu mới `Saves/Blt_inf_A4.xlsx` dựng từ Sheet1 của `Saves/Blt_inf.xls` (TCVN3 → Unicode; bản gốc giữ nguyên): A4
    đứng, lề 30/15/20/20 mm, Times New Roman 14 (bảng 13), tiêu đề bảng lặp khi in, chân trang số trang; `{khóa}` và ba
    dòng mẫu bảng để sửa mẫu bằng Excel.
  - `src/report.py` (nội dung thuần), `report_xlsx.py` (openpyxl, cài vào `qt_env`, thêm `requirements.txt`),
    `report_pdf.py` (QPdfWriter; bảng tự vẽ: không chia dòng qua hai trang, lặp tiêu đề, kết luận + chữ ký chung trang;
    `print_pdf` qua QPdfDocument → QPrinter).
  - Giao diện: `overview_page.py`, `history_page.py`, `print_page.py`, `report_dialog.py` thay ba trang trống;
    `Backend.store_report_info` (phiên đang mở qua checkpoint, phiên cũ ghi lại nguyên tử `storage.write_session`);
    `storage.list_sessions` (bộ đệm theo mtime); Cài đặt cuộn được, thêm khung Biên bản kiểm tra; `preview_main --page`.
  - Test mới `tests/test_report.py` (14): nội dung, Excel, PDF, in ra file, luồng nút Lưu → Lịch sử → In, tự kiểm tra
    không biên bản, giá thử thứ hai.
- 2026-12-15 (công cụ mô-đun đo, ID CPU):
  - Quy đổi mô-đun đo: căn cứ tài liệu bản A mục 2.1.1 / bản B: dải danh định ≤ 300 → × 0,01, > 300 → × 0,1; không phụ
    thuộc loại (AC hiệu dụng không âm, DC có dấu); mô-đun 1 kênh chỉ thanh ghi 14 (15–16 là số nội bộ). Đo thực tế
    (chỉ FC03, COM13, 115200): ID 21 áp AC mã toàn thang 20000, ID 31 dòng AC 1000; đầu vào hở ≈ 0.
  - `tools/meter_config.py`: tab **Đọc giá trị** chọn loại mô-đun / số kênh / dải nhãn → hệ số tự động, giá trị thực chữ
    lớn, đọc dải đo từ mô-đun để đối chiếu, tự nhập hệ số; tab mới **Theo dõi nhiều mô-đun** (lưu danh sách, QSettings).
  - A45 `meter_bus` baud 115200 (người dùng đặt cho mọi mô-đun); ô Baud mô-đun đo vẫn chọn được.
  - Ô **ID CPU** ở thanh kết nối chọn được khi chưa kết nối (`Backend.set_cpu_slave`, mặc định `hardware.py` 11, mô phỏng
    theo cùng ID, hộp Hai mảng STM32 theo ID mới); khóa khi cổng mở.
- 2026-12-15 (góp ý chạy thử lần 4):
  - Trang Kiểm tra kênh: xác nhận ghi đi qua cùng `Device.bench_apply` + `Stm32IoMap.apply/phases` như bài (bật
    `dc_27v` = cùng bit `Power`/rơ-le RLPW như P02); ghi rõ trong docs/05 mục 5.
  - Đổi 36 ↔ 22 V nhanh hơn: khai báo mới `Bench.selector_break_ms` (A45 500 ms, thay 1500 ms cho riêng lần chuyển chỉ
    đổi cặp `selectors`; `Stm32IoMap.break_wait`, dùng trong `Device` khi ghi nhiều giai đoạn và ước lượng thời gian,
    `trace_bench_plan`). P01 S04: 2 × 1,5 s → 2 × 0,5 s. Điều kiện: > một vòng lặp CPU (đo `LoopCnt`).
  - Rà firmware CPU cho xung OUT1 (`DataO4 0xA710`) và 5 V OUT6 (`DOUT` bit 5): firmware tạo được (TIM2 20 kHz → 10 kHz
    50 %); cần cấp `CD40109_VDD1/VDD2` (giắc CPU a2/b2) vì A45 không cấp qua RLPW nữa (docs/04, docs/09 mục 10).
- 2026-12-14 (góp ý chạy thử lần 3): **Dừng ở mỗi bước** chỉ áp dụng chế độ Kiểm tra bằng tay (`Backend.step_allowed`;
  trước đó chế độ Tự động cũng dừng — sai); ở Tự động/Tự kiểm tra ô mờ, bỏ tích, thanh ẩn. Khung Quan sát tín hiệu:
  dạng sóng trôi theo thời gian (`phase` trong `src/common/monitor.py`, `SignalMonitor._animate` 50 ms, 0,5 chu kỳ/s).
- 2026-12-14 (góp ý chạy thử lần 2):
  - Backup: `.backup/GUI_2026-12-14_16-02-13_UTC+07_before-monitor-ready-stepbuttons.zip` (148 file cây làm việc,
    không gồm `.git`; testzip OK).
  - Chạy từng bước: bỏ nút và hàm `skip_wait` (thời gian chờ ổn định luôn chạy đủ); **Đo lại** (`remeasureButton`) /
    **Bước tiếp** (`nextStepButton`) cỡ như nút Bắt đầu/Tạm dừng (QSS `main.qss`).
  - Đèn Sẵn sàng: `Backend.self_test_passed` (phiên SELF PASS; tắt khi tự kiểm tra sau không PASS/ngắt kết nối) →
    `SignalModel.overrides` (ô `ready` hiện BẬT, đèn xanh).
  - Quan sát tín hiệu khôi phục, bỏ dữ liệu giả cũ (`demo_monitor_samples`, timer 100 ms, nút Mô phỏng/Tạm dừng):
    khai báo `Monitor` mới (`hardware_spec.py`, `Bench.monitors`, validator `profiles.py`: `kind ac3|pwm`, `after` = bài
    `power: establish` hoặc `self_test`); `Backend.monitor_active`; dạng sóng `src/common/monitor.py`; widget
    `signal_monitor.py` viết lại (ô chọn 36/22 V). A45: `ac3` sau P01, `pulse` sau tự kiểm tra.
  - Tài liệu: docs/05 mục 6–8, docs/06 (`monitors`), docs/01, README, CLAUDE.md; preview thêm `--state monitor`.
- 2026-12-14 (người dùng chạy thử, góp ý):
  - Backup trước khi sửa: `.backup/GUI_2026-12-14_15-11-53_UTC+07_before-check-ui-step-bar-wording.zip` (1104 file,
    testzip OK).
  - Kiểm tra kênh (`src/ui/widgets/channel_check.py`, viết lại): nút Bật/Tắt sáng theo trạng thái CPU đã nhận (property
    `lamp`, QSS trong `main.qss`), chân đang nối hiện xanh; nút/combobox không nhận tiêu điểm và dòng thông báo cao cố định
    (hết nhảy/cuộn trang khi bấm). Hiệu chuẩn thành hai thẻ có hướng dẫn từng bước: **kênh ADC** (điểm giữ theo từng kênh;
    bảng mã thô/phần mềm đọc/đồng hồ/lệch) và **DAC** (chọn chân, Xuất DAC, Nhả DAC, bảng mức đặt/mã/đồng hồ/lệch); bỏ
    hiệu chuẩn mô-đun RS485.
  - Chạy từng bước: bỏ cửa sổ riêng (`step_panel.py` đã xóa); thanh `step_bar` ngay dưới hàng nút trang Kiểm tra
    (`MainWindow._update_step_bar`), nền vàng khi đang giữ bước. `step_snapshot` bỏ `outputs`/`words`.
  - Bỏ chữ giữ chỗ trên màn hình: thông báo kết thúc không còn "Có giá trị mặc định chưa đo"; hộp nhập tay; "Đã nối ·
    Demo" → "Đã nối · Mô phỏng"; "Chưa chốt"/"chưa chốt" → "—"/chỉ danh định; dòng notice đầu trang; đoạn "demo" trang Cài
    đặt; "sẽ được bổ sung" ở trang chưa làm; "chưa lắp" trang Kiểm tra kênh; "Chưa xác nhận kết thúc" khi bài đang chạy.
    Bỏ khung **Quan sát tín hiệu** (đồ thị giả) khỏi trang Kiểm tra; backend không tự sinh dữ liệu giả (chỉ khi dựng
    `SignalMonitor`). Ô tín hiệu `unsupported` (A45: Đầu ra xác nhận, Bảo vệ) ẩn (`SignalModel.hidden`). File phiên giữ
    nguyên dấu vết (`quality`, `source`, `defaults_used`).
- 2026-12-14 (yêu cầu người dùng: kiểm đầu ra/kênh đo trước khi lắp khối):
  - Backup trước khi sửa: `.backup/GUI_2026-12-14_13-59-11_UTC+07_before-channel-check-step-mode.zip` (1127 file, testzip
    OK; bỏ qua file khóa Office `~$*`).
  - **Trang Kiểm tra kênh** (thanh bên "⚡ Kiểm tra kênh", trang index 5): `src/ui/widgets/channel_check.py`; backend
    `Backend.check_start/check_set/check_read/check_set_poll/check_safe/check_end`, `_check_completed`, `_check_tick`
    (hạn chót + đọc liên tục `CHECK_POLL_S` 1 s), `check_outputs/check_inputs/check_state/check_words`. Dùng chính
    `Device.bench_prepare/apply/measure/finish` (thêm tham số `operation`, tên `check_*`), nên giữ nguyên ngắt trước đóng
    sau, rơ-le chọn AC, DAC MUX, nguồn `enable` (tự bật trước khi nối mức), liên động, giới hạn MUX, BootId; ModeEcho kiểm
    cho `check_read`. Vào chế độ: an toàn toàn bộ (Mode=1, nguồn giữ bị ngắt); rời trang / Kết thúc / ngắt kết nối / đóng
    app: an toàn toàn bộ trước. Khi đang kiểm: chặn Bắt đầu kiểm tra và ghi thô Hai mảng STM32. Mạch thật: xác nhận +
    chỉ ánh xạ `verified`. Lỗi: không tự gửi lại, báo bấm Về an toàn.
  - Kết quả chuỗi `bench_completed` thêm `raw` (word DI của ADC, word mô-đun). `_meter_targets` lấy địa chỉ theo tên (đọc
    được mô-đun `installed=False` ở trang kiểm, bộ chạy bài vẫn không đọc); `MeterRtuBus` trả lời mọi mô-đun khai báo.
    `Stm32IoMap.output_on` (public). Hiệu chuẩn `src/common/calibration.py` `fit_scale` (1 điểm qua gốc, ≥ 2 điểm bình
    phương tối thiểu), chỉ gợi ý.
  - **Chạy từng bước**: ô "Dừng ở mỗi bước" (`Backend.set_step_mode`, `step_run` của lượt); sau `_evaluate_step` vào phase
    `step_hold` (đầu ra giữ, không thời hạn); `step_next` (→ `_advance_step`), `step_remeasure` (số đo cũ → `superseded`),
    `skip_wait` (chỉ khi settling, ghi `step_events`), `step_snapshot`. Cửa sổ không chặn `src/ui/widgets/step_panel.py`
    (`MainWindow._update_step_panel`). Phiên ghi `step_mode` ở sự kiện start.
  - Test mới: `tests/test_channel_check.py` (17), `tests/test_step_mode.py` (5); preview `--state channel` / `--state step`.
  - Tài liệu: docs/05 mục 5–6, docs/01 (bản đồ thư mục, máy trạng thái, muốn sửa X), docs/03 mục 5 + 16 (bỏ nhắc
    `MODULE_TIMEOUT_MS` cũ), docs/07 mục 5 + 9, docs/README, README, CLAUDE.md.
- 2026-12-14 (yêu cầu người dùng, giao diện gọn):
  - Bỏ dòng "Nguồn · lệnh CPU đã nhận: …" và thông báo "Phát hiện N phiên gián đoạn…" (`src/ui/main_window.py`); nút
    **Ngắt nguồn** chuyển lên hàng nút Bắt đầu/Tạm dừng/Phiên mới.
  - Ô "Trạng thái & giá trị đo" (`src/common/models.py` `SignalModel`, `qml/SignalDashboard.qml`): chưa đo → tên +
    "Chuẩn X ± Y" (bài đang chạy, không chạy thì bài đang chọn; `model.nominals` do `MainWindow._filter_signals` tính);
    đo xong → giá trị + chip PASS/FAIL + chuẩn đã dùng (`measurement_history` lưu thêm `nominal`/`tolerance`). Bỏ
    "Hiện thời/Hết hạn/Chưa biết", bài/bước · giờ, chip ACK, tooltip dài. Đã xem preview idle/finished 1560 px.
- 2026-12-14 (yêu cầu người dùng, sau chạy thử):
  - **Tần số P01 không nhập tay**: `Manual(..., ask=False)` (`src/common/hardware_spec.py`, validator `profiles.py`);
    A45 `hz_A/B/C` `ask=False`. Không hỏi, mỗi check lấy danh định (chất lượng `default`, `source` `manual-fixed`).
    Chung một đường với mô-đun không gắn: `Stm32IoMap.nominal_source(sid)` (`meter-absent`/`manual-fixed`/None);
    `Backend._manual_checks` bỏ ô `ask=False`; `_measure_stm32`, phase `sampling`, `_evaluate_step` dùng `nominal_source`.
  - **Cột Chi tiết bảng kết quả**: PASS "Trong giới hạn", FAIL "Ngoài giới hạn" (dòng bài: `LIMIT_TEXT` trong
    `src/ui/main_window.py`; dòng tín hiệu: `reason` của `evaluate`). Bỏ phần đuôi "· mặc định, chưa đo"/"· mô-đun đo không
    gắn…" khỏi `reason`; số đo lưu thêm `source`; phiên vẫn `defaults_used` và thông báo "Có giá trị mặc định chưa đo".
  - **Bỏ khối module đo qua CPU** (phương án cũ): backup trước khi sửa `.backup/GUI_2026-12-14_10-26-46_UTC+07_before-remove-cpu-module-regs.zip`
    (1126 file, testzip OK; bỏ qua duy nhất file khóa Excel `docs/~$09_DAU_DAY_A45_v2.xlsx` không đọc được vì Excel đang mở)
    và `.backup/PM_STM32_CPUv1.1_2026-12-14_10-26-46_UTC+07_before-remove-module-regs.zip` (1474 file, OK).
    - Firmware `CPUv1.1 For DK_QDT`: `System_Register.h` bỏ `MOD_*_add`, `MODULE_PLACEHOLDER`, `BERR_I_AC/I_DC/U_AC`; DI
      13–19 thành `Reserved13…19` (luôn 0, **giữ địa chỉ** DIN 20, DataR 27, BoardErr 50, BootId 53); `main.c` bỏ biến
      `Meas_*`, `Module_update()` và lời gọi, bit 9–11 `BoardErr`. ARMCC 5.06 `main.c`/`stm32f4xx_it.c` ra thư mục tạm: 0 lỗi;
      kiểm tĩnh offset struct DI (13, 19, 20, 27, 50, 53, 54 word) đạt. Chưa build Keil, chưa nạp.
    - PC: `CpuMap` DI 13–19 → `Reserved13…19`; gỡ kiểu input `module` (`Module` dataclass, validator, `Stm32IoMap.modules/
      module_ready/module_counter`, thao tác `('read', …, 'base')`/`('module', …)` và `_module_done` trong `Device`, bộ đếm
      `MeasValid`/`Cnt_*` trong simulator, hiển thị `I_AC`/`U_AC`/`MeasValid` ở bảng DI). Profile còn `kind: module` bị từ chối.
    - Test: thư mục giá thử test `module_profile` → `cpu_profile` (ADC qua RLMUX 2, giữ phần kiểm matrix cột/DAC vào matrix);
      test mới cho `ask=False`, DI dự phòng; `tests/bench_profiles.py` bật lại `ask=True` cho test nhập tay.
    - Tài liệu: `Yeu cau gia thu.md` mục 11 (bảng DI, `BoardErr`, FW-13), docs/02, 03, 04, 05 (mục 3.7–3.8), 06, 08, 09, CLAUDE.md.
- 2026-12-14 (chạy thử phần cứng): `benches/a45/hardware.py` cả 16 `Meter` `installed=False` (chưa gắn mô-đun đo; người
  dùng). Test không phụ thuộc cờ này nữa: `tests/bench_profiles.py` `load_profile()` bật lại mọi mô-đun cho test logic đọc
  mô-đun (`test_stm32_bench`, `test_real_bench`, `test_virtual_port`). Toàn bộ 161/161 đạt. **Khi gắn mô-đun nào, đổi lại
  `installed=True` cho dòng đó.**
- 2026-12-14 (người dùng chạy thử CPU + bo con thật, chưa gắn mô-đun đo):
  - `Meter(installed=...)` (mặc định True; A45 ghi rõ `installed=True` từng dòng): `False` = không đọc mô-đun, mỗi check
    lấy giá trị danh định trong `tests.yaml`, chất lượng `default`, lý do "mô-đun đo không gắn: lấy giá trị danh định,
    chưa đo", phiên `defaults_used` (quyết định người dùng). `Stm32IoMap.meter_absent`, `meter_addresses` chỉ mô-đun có
    gắn (D02 chỉ đọc chúng; không gắn mô-đun nào → D02 lấy danh định, `uses_meters` sai → không cần COM đo). Mẫu danh
    định tạo trong `_evaluate_step` (tạo lúc bắt đầu đo thì hết hạn sau khi đọc các mô-đun khác). Test mới:
    `test_meters_not_fitted_are_not_read_and_record_their_nominal`, `test_self_test_reads_only_fitted_meters_...`.
  - `tools/meter_config.py`: công cụ riêng (PySide6 + QtSerialPort, khung RTU tự làm, không import `src`) đọc giá trị
    (byte thô + giá trị tính), đọc/ghi địa chỉ (thanh ghi 4), baud (5, tự nhận mã baud/100 hoặc 0–7 của hai bản tài
    liệu), parity (22), số thực dải đo/hiệu chuẩn (23–48), quét địa chỉ/baud, thanh ghi bất kỳ, nhật ký TX/RX.
    `tests/test_meter_config.py` (khung đúng ví dụ tài liệu mô-đun, cổng giả). Tài liệu 05 (mục 4 mới), 06, 09, CLAUDE.md.
- 2026-12-14 (yêu cầu người dùng, tiếp): hàng **MÔ-ĐUN ĐO** có ô **COM** và **Baud** (mặc định `meter_bus.baudrate`) và nhãn
  khung **8N1**, thẳng cột với hàng KẾT NỐI (thanh kết nối đổi sang `QGridLayout`); bỏ dòng "timeout · số mô-đun".
  `Backend.connect_serial(..., meter_baudrate=)` (kiểm trong `SERIAL_BAUDRATES`, lưu `Backend.meter_baudrate`),
  `Device.meter_settings/open_meter(baudrate=)`; parity/stop bits/timeout vẫn theo `hardware.py`. Test mới
  `test_meter_baudrate_chosen_by_operator_framing_from_profile`. Tài liệu 05, 06.
- 2026-12-14 (yêu cầu người dùng): `benches/a45/hardware.py` ghi đủ `address, register, scale, offset, signed, settle_ms`
  trên từng `Meter` (giá trị như mặc định cũ, không đổi hành vi) để chỉnh riêng từng mô-đun. Thanh kết nối
  (`connection_bar.py`): ô COM đo trước chỉ hiện ở Modbus RTU, bị cắt chữ và đè ô khác ở màn 1280 px → tách thành hàng
  thứ hai **MÔ-ĐUN ĐO** (COM đo, thông số bus + số mô-đun từ `hardware.py`, trạng thái cổng), hiện ở cả Mô phỏng (khóa,
  "mô-đun ảo"). Cổng vẫn mở cùng nút Kết nối. Tài liệu 01, 05, 06. Toàn bộ test 150/150 đạt; preview rtu/mock 1280 và
  1560 px đã xem.
- 2026-12-13 (tài liệu luồng một bài đo, theo yêu cầu người dùng): thêm `docs/03_LUONG_MODBUS_TRONG_CODE.md` mục 17 (từ một
  bài trong `tests.yaml` tới PASS/FAIL: hàm, file, số dòng từng giai đoạn; 4 bài ví dụ P01, P04, P10, P22 với giá trị thanh
  ghi do phần mềm tính). Thêm `tests/trace_bench_plan.py` (`python -m tests.trace_bench_plan [ID…]`): in kế hoạch thanh ghi
  của bài bằng chính `Stm32IoMap.apply/phases/writes/groups`, không I/O; chạy được cho cả 24 bài. Sửa ví dụ cũ ở mục 13
  (`dc_27v` = `Power` bit 1 → `[(15, [2])]`, `xp1_50` → `MUX2` 0x1F0A). Không đổi mã nguồn `src/`.
- 2026-12-13 (rà soát trước khi chạy thử phần cứng, chưa nối khối): đối chiếu bài đo gốc ↔ `tests.yaml`, firmware CPU/bo con,
  sơ đồ (docs/08) ↔ Excel đấu dây ↔ `hardware.py`.
  - Khớp: mọi giá trị/chân 24 bài; chân giắc RLPW, RLMatrix (hàng/cột), RLMUX (kênh ↔ IN), CPU (DAC, ADC_VOL1/2, OUT1, OUT6,
    VDD); địa chỉ/mã lệnh mô-đun đo (FC03 0x000E, int16 có dấu); xung OUT1: TIM2 20 kHz → `Fre = 10000` cho 10 kHz, vòng DOUT
    bỏ bit 0 khi phát; `safe_state` đủ mọi thanh ghi dùng.
  - Sửa: tên P20/P21 đảo K1/K3 (tài liệu: TS20 ngắt K3, TS21 ngắt K1); diễn đạt DAC thành giới hạn phần cứng.
  - Phát hiện, chờ người dùng: firmware CPU **vẫn còn HMI** (reset → RL8+RL9 đưa 36 V vào XP1-21) và `USE_*` vẫn bật cả 4+4 bo;
    RLMatrix/RLMUX còn `SLAVE_ADDRESS` 0x07/0x0B; **DAC chỉ ±1,65 V** (13 bài ±3 V cần tầng khuếch đại); ADC dải lớn/nhỏ đang
    dùng VOL1 (×62,5) / VOL2 (×30,3) với offset 1,63 V cố định → sai số offset bị nhân lớn, đề xuất VOL4/VOL5; chạy thử không
    khối thì P01/P02 FAIL (dòng ≈ 0) → ngắt nguồn, P03–P24 BLOCKED.
  - `tests.test_stm32_bench`, `test_bench`, `test_real_bench`: 67/67 đạt.
- 2026-12-13: **phần mềm PC theo đấu dây A45 mới + mô-đun đo RS485 do PC đọc** (yêu cầu người dùng: tổng hợp, hoàn thiện,
  viết phần mềm, test mô phỏng, cập nhật tài liệu).
  - Backup trước khi sửa: `.backup/GUI_2026-12-13_09-26-10_UTC+07_before-a45-wiring-v2-modules.zip` (1095 file, kể cả
    `.git`; `testzip` không lỗi, danh sách khớp). Lý do: sửa lõi bộ chạy bài, cấu hình A45 và test.
  - Quyết định người dùng 2026-12-13: TS2 1,37 ± 0,2 A cho cả 5 nguồn (tạm); hệ số mọi mô-đun × 0,01 (tạm); dòng khởi
    động = đọc liên tục 3 s lấy lớn nhất mỗi pha; giữ đúng tài liệu TS16 (đo 26), TS18 (−0,3 V), TS9/TS12. Van_de 25/25 đã chốt.
  - Mã: `hardware_spec.py` (`Meter`, `MeterLink`, `MeterBus`, `DacMux`, `Source.enable`, `Matrix.layout`, `Bench.selectors`);
    `protocol.py` `Stm32IoMap` (bố cục `in*8+out`, `dac_mux`, `selectors`/`phases` 3 giai đoạn, kiểm nguồn `enable`, mã hóa/giải
    mã mô-đun, chặn MUX ≥ 32 trên mọi MUX của CPU); `profiles.py` (bước `meter`, `meter_bus`, kiểm `selectors`/`dac_mux`/
    `enable`/layout/địa chỉ mô-đun); `simulator.py` `MeterRtuBus`; `device.py` (cổng mô-đun thật/ảo, op `meter`: tuần tự từng
    địa chỉ, `rounds`/`window_ms`/`reduce`, lỗi → ERROR); `backend.py` (`meter_port`, chặn chạy thật khi thiếu COM đo,
    `connect_serial(meter_port)`); `connection_bar.py` ô **COM đo**.
  - `benches/a45/`: `hardware.py` viết lại theo Excel; `tests.yaml` draft-2 (D01, D02, P01–P24 theo Bai_do); `mock.yaml` sinh lại.
  - Test: viết lại `tests/test_stm32_bench.py` (thêm bus mô-đun, ~40 biến thể cấu hình sai, giá thử module-qua-CPU để giữ
    hồi quy đường cũ); cập nhật `test_virtual_port.py`, `test_real_bench.py` (COM đo, D02), `test_bench.py`.
  - Tài liệu: 01, 02 (mục 7 bus mô-đun), 03, 04 (mục 5, 9, 10, 11), 05 (COM đo), 06 (schema mới), 07 (bước 3a, lỗi nạp),
    08 (bố cục hàng = nguồn, bỏ HMI), 09 (viết lại, đã cài), `Yeu cau gia thu.md` (mục 2, 3, 9, 10, 11, 13, 14), README,
    CLAUDE.md; Excel Van_de đóng #13, #16, #23–#25, Bai_do TS2, Mo_dun quy đổi.
- 2026-12-13: **hoàn thiện `docs/09_DAU_DAY_A45_v2.xlsx` theo trả lời người dùng** (chỉ tài liệu, không đổi mã).
  - Bản người dùng điền được lưu tạm ở scratchpad trước khi ghi đè; cột "Trả lời" giữ nguyên, thêm "Kết luận", "Trạng thái".
  - Chốt: RL12 trống; ba pha giống nhau (36 V ở W/NO, 22 V ở B/NC); đất giữ 40/41/42 ở **RLMatrix 2 (ID 7)** DO 23
    = 0x0007 từ đầu phần V đến hết TS24; Cx3 vẫn CL2, nguồn 5 V (OUT6) vào hàng 3; DAC mã = U/0,00155, dải ±3 V
    (người dùng hiệu chuẩn sau); không đo tần số/biên độ xung; dung sai thiếu tạm ±10 %; TS3 XP1-34 = 0,255.
  - Đã kiểm firmware: ADC_VOL1 (b13/c13) = kênh 9 → `ADC0_val` ×62,5 (dải lớn), ADC_VOL2 (a14/b14) = kênh 8 →
    `ADC1_val` ×30,3 (dải nhỏ) → sơ đồ không ngược, giữ nguyên.
  - Trang mới `Mo_dun`: 16 mô-đun (5 áp DC + 5 dòng DC theo trả lời), địa chỉ 21–23/31–33/41–45/51–55, khung đọc có
    CRC, quy trình đặt địa chỉ. Còn mở: TS2 1,37 A của nguồn nào; thang đo thật của mô-đun; TS16/TS18/TS9–12.
- 2026-12-12: **phân bổ đấu dây A45 mới `docs/09_DAU_DAY_A45_v2.xlsx`** (yêu cầu người dùng; chỉ tài liệu, không đổi mã).
  - Nguồn: bài đo chuẩn mới `CÁC TS KHỐI 1101K (tiêu chuẩn ).docx` (24 tham số), sơ đồ dự kiến `so do dau day.docx`,
    quyết định người dùng: không HMI, RLPW dùng 11 rơ-le (AC mỗi pha 1 rơ-le chọn 36/22 V + 1 rơ-le đóng/cắt; 5 nguồn DC),
    COM → thiết bị, NO ← nguồn; DAC ±3 V qua RLMUX 1 OUT1 tới các IN lẻ; RLMUX 2 đo (OUT1 ±10 V, OUT2 0–0,5 V).
  - Bản gọn 3 trang (Dau_day, Bai_do, Van_de) thay khung 8 trang (`09_PHAN_BO_DAU_DAY_A45.xlsx`, lỗi thời, đã xóa
    2026-12-12). 22 vấn đề chờ trả lời, quan trọng nhất: CPU tự bật Power bit 7–9 khi Mode ≠ 1 (sơ đồ dự kiến đặt
    pha C ở RL8/RL9 → tự cấp 36 V); RL4 và RL8/RL9 bị dùng trùng; XP1-42 trùng chân MUX với XP1-32; XP1-63 thiếu đường đo;
    chân 5 V matrix sai hàng; cần đất giữ cho 40/41/42 (RLMatrix 2); kênh ADC trong sơ đồ là hai kênh thô nhất.
  - Rà soát lại theo yêu cầu người dùng: **ưu tiên sơ đồ dự kiến**; người dùng sẽ bỏ phần HMI trong firmware CPU (điều
    kiện #1, phải nạp trước khi đấu AC). Theo sơ đồ: AC pha B RL6/RL7, pha C RL8/RL9; ADC ±10 V ở ADC_VOL1 (b13/c13),
    0–0,5 V ở ADC_VOL2 (a14/b14) (để vàng, #9); +5 V lệnh Cx3 từ CPU OUT6 (DOUT bit 5). Chỉ sửa chỗ trùng/thiếu: pha A
    RL10/RL11, +5 V DC RL5, XP1-42 IN1.9 c26, XP1-63 IN1.19 c24, +5 V vào matrix hàng 3; đất giữ phần V không thêm bo
    (XP1-40/41 RLMatrix 1 cột 7/8, XP1-42 RLPW RL12). Word: 36 V 3 pha 0x07E0, 22 V 0x0540, 22 V + DC 0x055F.
- 2026-12-12: **khung Excel đấu dây `docs/09_PHAN_BO_DAU_DAY_A45.xlsx`** (đã thay bằng v2 và xóa; yêu cầu người dùng; chỉ tài liệu, không đổi mã).
  - 8 trang: Huong_dan, Thiet_bi, Nguon, XP1, Dau_day, Bai_do, Danh_muc (414 điểm nối: CPU, RLPW COM/NO/NC, RLMatrix vào/ra,
    RLMUX IN1.1–IN2.32/OUT, 18 mô-đun đo), Kiem_tra. Dau_day chọn điểm từ danh sách, công thức tự hiện chân giắc, thanh
    ghi, bit/kênh, word, cảnh báo (NC, bit HMI, IN x.32, điểm dùng nhiều dây).
  - Kiểm bằng Excel trên máy: tính lại toàn bộ, 0 ô lỗi; thử 4 dây mẫu ra đúng giá trị.
  - Đọc tài liệu mô-đun JXK-21 (thư mục `module/`): Modbus RTU 9600 8N1, địa chỉ 01, FC03 reg 14 int16 (thang ≤ 300 →
    ×0,01). Người dùng chọn đọc 18 mô-đun bằng PC qua bus RS485 riêng (3 áp AC 1 pha, 3 dòng AC nối tiếp đầu tải,
    6 áp DC + 6 dòng DC, mỗi cặp một nguồn); chưa sửa mã. Cần thử RMS ở 1000 Hz, chốt thang, mã baud thanh ghi 5.
- 2026-12-11: **rà soát sơ đồ Altium ↔ firmware bo con, viết `docs/08_DIEU_KHIEN_BO_CON.md`** (yêu cầu người dùng; chỉ
  tài liệu, không đổi mã).
  - Đọc sơ đồ CPU, RLPW, RLMUX, RLMatrix (`D:\01_Projects\2026_DT_Chinh\Altium`) bằng netlist + ảnh phóng to; đối chiếu
    firmware `CPUv1.1 For DK_QDT`, `RLPWv1.0`, `RLMatrixv1.0`, `RLMUXv1.0`. Chân MCU → rơ-le khớp firmware ở cả ba bo.
  - Matrix: công thức bit `(ra−1)×8 + (vào−1)` của phần mềm khớp sơ đồ. MUX: mô phỏng 64 kênh, kênh v ↔ IN x.(v+1); kênh
    31 không hở mà nối IN x.32 ra OUT.
  - Người dùng xác nhận: RS485 đã chạy khi cắm bo con (dây riêng); hệ số ADC và DAC theo firmware; RLPW chân 4 NC, chân 5
    NO; người dùng tự đặt `SLAVE_ADDRESS` bo con, firmware bo con không sửa.
  - Theo ý người dùng: 08 chỉ nói mạch/firmware (bỏ phân bổ A45, dùng chung mọi giá thử); phân bổ A45 tách sang khung
    `docs/09_PHAN_BO_DAU_DAY_A45.md` (điền theo `hardware.py` hiện tại, trạng thái `tạm`), chờ người dùng gửi sơ đồ đấu dây
    chuẩn + bài kiểm tra để phân bổ lại.
  - **DAC đổi dấu** (người dùng đồng ý): `benches/a45/hardware.py` `Dac(scale=0.00155)` (trước −0,00155), offset 0 theo ý đồ
    firmware; test `test_stm32_bench` 0,5 V → mã +323. Sửa theo `docs/02`, `04`, `06`.
  - Sửa `docs/04` (Slave_ID gán cứng 3, `SLAVE_ADDRESS` hiện 0x07/0x0B, matrix đã xác nhận, kênh 31, dấu DAC); thêm 08 vào
    `docs/README.md`, `AGENTS.md`, `CLAUDE.md`. Còn mở: hiệu chuẩn DAC 5 điểm trên mạch thật.
- 2026-12-10: **hộp thoại Hai mảng STM32 hết nháy, giữ dữ liệu đọc** (yêu cầu người dùng).
  - Nháy khi tự đọc: mỗi lần gửi, `_frame_logged` xóa khung cũ nên dòng "Khung RTU gần nhất" chỉ còn TX (1 dòng) rồi mới
    có RX (4–5 dòng), cả cửa sổ co giãn. Nay giữ cặp TX/RX hoàn chỉnh, TX đang chờ để ở `frames['pending']`; thêm dòng
    "TX chưa có phản hồi" khi yêu cầu cuối không có RX. `refresh()` chỉ ghi lại ô/nhãn có chữ thay đổi.
  - Dữ liệu bị xóa sau một lúc: bỏ hạn hiển thị `READ_STALE_MS` (2000 ms) của bảng DI; giữ tới lần đọc sau, hiện
    "đọc lúc HH:MM:SS" (`Stm32RegisterBanks.received_clock`). Vẫn xóa khi đọc lỗi, đổi nguồn, ngắt kết nối. Bảng này
    chỉ để xem; đánh giá bài dùng mẫu riêng của bộ chạy bài (`stale_ms` không đổi).
  - Ô "CPU slave" trống: `QSpinBox.NoButtons` + QSS làm ô nhập trong rộng 1 px; bỏ `NoButtons` (vẫn chỉ đọc).
  - Tài liệu: `docs/02` (xác minh lệnh Đọc), `03`, `05`, `Yeu cau gia thu.md` GT-07.
- 2026-12-10: **rà soát sau khi gỡ đường cũ** (người dùng báo 2 vấn đề).
  - `Relay.entry()` (`hardware_spec.py`): `bits` là tuple/list → `bits`, còn lại chuyển nguyên vào `bit`, nên gõ nhầm
    `bits=True` bị validator từ chối ("bit phải từ 0 đến 15") thay vì hiểu thành bit 1 (`bool` là lớp con của `int`). Cùng
    lỗi ở `profiles.py` kiểm `decimals` → đổi sang `_int(…, 0, 6)`. Thêm test cho cả hai.
  - Test 24 bài tự động dùng bản sao profile `di_update_ms`/`break_ms` = 150 ms (COM ảo không chia `time_scale` các thời
    gian chờ này); thời gian chờ chậm 1500 ms của A45 vẫn do `test_watchdog_budget_covers_slow_real_bench_timings` kiểm.
  - Dọn mã thừa: import `deque` (backend), `Qt` (test_bench), `Stm32IoMap` (test_virtual_port); `DEFAULT_BAUDRATE`,
    `CpuMap.has_write` (stm32.py), enum `Result` (testing.py) không còn ai dùng. Sửa tài liệu lỗi thời: `docs/05` (còn
    nhắc "adapter `stm32`"), `docs/01` (sơ đồ thư mục), mục "Vấn đề còn mở" (bỏ dòng đã xong).
- 2026-12-10: **gỡ đường A45 v1 cũ** (yêu cầu người dùng). Backup trước khi sửa:
  `.backup/PM_GUI_2026-12-10_08-37-19_UTC+07_before-remove-a45v1-legacy.zip` (1041 file, CRC OK).
  - Mã bỏ: `src/common/wire.py`; trong `protocol.py` khung/`FrameStream`/mailbox/`WireCodec`/`decode_snapshot`; trong
    `simulator.py` `SimulatedController`; trong `communication.py` hàng đợi `Communication`, UART (`QSerialPort` thô,
    `exchange_frame`, `received`, `wire_finished`); trong `device.py` `connect_device`/`connect_controller`/
    `identify_controller`/`prepare`/`apply`/`poll`/`finish`/`decode`; trong `backend.py` `_received`, timer `_poll`,
    `request_controller`, nhánh `adapter == "mock"`, kiểm sẵn sàng theo `status_signals`. Khoảng 1.050 dòng mã nguồn.
  - Cấu hình: bỏ khóa `hardware.adapter`, `registers`, `wire_signals` (hardware_spec, validator); phiên lưu không còn
    trường `adapter`. `SerialSettings` chỉ nhận `rtu`; ô Data bits cố định 8. Kịch bản mô phỏng bỏ `stale`, `protection`
    (đường STM32 không biểu diễn được); kịch bản lưu ở `Device.scenario`. `Sample.source` mặc định rỗng.
  - Test: xóa `tests/test_wire_protocol.py`, `tests/preview_protocol.py`. `alternative_profile()` nay nạp giá thử nhiệt
    (`SECOND_*`, 3 bài có phụ thuộc + tự kiểm tra `health`, 2 kênh ADC) qua bộ chạy bài STM32: các test hồi quy
    (phụ thuộc/SKIPPED, tạm dừng, dừng, timeout, mất kết nối, lưu phiên, QML) chạy cùng đường với A45. Bỏ các test chỉ
    của đường cũ (hàng đợi `Communication`, epoch `_received`, sẵn sàng theo `status_signals`, UART, `decode_snapshot`).
  - Tài liệu: bỏ phụ lục A của `docs/02`; cập nhật `docs/01`, `03`, `06`, README mục lục, AGENTS, CLAUDE,
    `Yeu cau gia thu.md` (KN-01, mục 13).
- 2026-12-10: **đổi cấu hình giá thử từ 4 file JSON sang thư mục `benches/<gia_thu>/`** theo kế hoạch
  `docs/bao_cao/2026-12-09_KE_HOACH_CHUYEN_DOI_CAU_HINH_C1.md`. Backup trước khi sửa:
  `.backup/PM_GUI_2026-12-10_07-04-26_UTC+07_before-replace-json-config.zip` (1071 file, CRC OK). Cài `pyyaml 6.0.4` vào `qt_env`.
  - Mới: `src/common/hardware_spec.py` (dataclass `Bench`, `Relay`, `Matrix`, `Source`, `Dac`, `Adc`, `Module`, `Manual`,
    `Status`, `Link`, `MuxLayout`; tự sinh danh mục tín hiệu, `safe_state`, `wire_signals`; mặc định `status = verified`
    theo quyết định người dùng, giá thử mới chưa kiểm ghi `ASSUMED`). `benches/a45/hardware.py`, `tests.yaml`,
    `mock.yaml` (chuyển máy từ JSON rồi rà tay; ghi chú `note` cũ thành chú thích).
  - `src/common/profiles.py`: `load_profile(thư mục)` (nhận thư mục hoặc một file trong đó), nạp `hardware.py` bằng
    importlib, YAML bằng SafeLoader từ chối khóa lặp, khóa lạ bị từ chối; dịch về `Profile` bốn dict như dạng JSON cũ nên
    Backend/Device/Protocol/Communication/Storage/UI **không đổi**. `validate_profile` giữ nguyên (bỏ kiểm
    `extra_write_registers` của CPUv1.0). `testing.py`: `DEFAULT_PROFILE = benches/a45`. `main.py --profile benches/<gia_thu>`.
    `requirements.txt` thêm `PyYAML>=6.0`.
  - Khác kế hoạch / bỏ có chủ đích: không còn `target_file`/`hardware_file`/`fixtures_file`, `source_paragraphs`, các khóa
    `note`, khung `cases` A45 v1 trong mock A45; `wire_signals` đánh số lại 1..N theo thứ tự tín hiệu (chỉ dùng cho adapter
    `mock`). Sửa chữ: dòng `unresolved` về thời gian ghi 1500 ms, `basis` của `safe_state` trỏ `hardware.py`.
  - Test: `tests/test_bench.py` viết lại cấu hình thứ hai (giá thử nhiệt, ghi ra thư mục tạm) + test nạp/báo lỗi thư mục
    giá thử + chạy tự kiểm tra và tự động giá thử thứ hai; bỏ phần CPUv1.0 còn sót trong `test_stm32_bench.py`,
    `test_stm32_modbus.py`, `test_virtual_port.py`.
  - Tài liệu: viết lại `docs/06`, `docs/07`; cập nhật `docs/01–05`, `docs/README.md`, README, AGENTS, CLAUDE,
    `Yeu cau gia thu.md` (CF-01, CF-02, CF-06, AT-04 giá trị 1500 ms, GT-02, mục 10; giữ nguyên bảng lịch sử mục 14).
  - Xóa: `configs/` (còn trong git và backup), `captures/*.png` (ảnh preview sinh lại được), `docs/nguon/
    PHAN_TICH_GIAO_THUC_VA_LUONG_CODE.md` (phân tích CPUv1.0, người dùng chỉ dùng CPUv1.1). Chuyển kế hoạch từ gốc repo vào
    `docs/bao_cao/`.
- 2026-12-08: chuẩn bị cắm đủ bo con (1 RLPW, 4 RLMatrix, 4 RLMUX). Rà firmware CPU và bo con: ID CPU gửi tới khớp
  profile PC (RLPW 3, RLMatrix 6–9, RLMUX 10–13); cả ba bo con 115200 8N1, chỉ cần đổi `SLAVE_ADDRESS` (mã hiện tại RLMUX
  0x02, RLMatrix 0x06, RLPW 0x03). Firmware CPU: bật `USE_MUX3`, `USE_MUX4` = 1 (RLMUX lúc cấp điện đứng ở kênh 0, nếu CPU
  không gửi thì RLMUX 3–4 giữ kênh 0 đóng mãi). Backup `.backup/System_Register.h_2026-12-08_09-03-17_UTC+07_before-use-mux34`.
  ARMCC `main.c`, `stm32f4xx_it.c`: 0 lỗi. Người dùng tự build Keil và nạp.
- 2026-12-06: **sửa lỗi quá hạn khi tăng thời gian chờ** (người dùng đặt `di_update_ms`/`break_ms` = 1500 ms vì chỉ cắm CPU,
  vòng lặp ~0,7 s; lượt thứ hai báo "Không có mẫu mới hợp lệ sau thời gian ổn định"). Nguyên nhân: hạn chờ của máy trạng
  thái cố định 2,5 s + 0,5 s/thao tác, không tính `di_update_ms`, `break_ms`, `settle_ms`, thời gian chờ module. Sửa:
  `Device._plan_seconds()` tính thời gian dự kiến của chuỗi (mô phỏng trước các pha ngắt/đóng theo ảnh DO hiện tại),
  `bench_*` trả về số giây này, `Backend` đặt hạn = 2,5 s + số đó. Test mới `test_watchdog_budget_covers_slow_real_bench_timings`.
  Kiểm: 159 test, 158 đạt; 1 test chạy 24 bài quá giới hạn 60 s của test vì `hardware.json` hiện 1500 ms (chạy
  `tests.test_stm32_bench` với 300 ms: 31/31 đạt). Chưa chạy lại trên CPU thật.
- 2026-12-06: **PC chỉ làm việc với CPU** (quyết định người dùng): bỏ kiểm `BoardErr` trong `Device._check_status`
  (trước đây bo con vắng → ERROR), bỏ `BOARD_ERROR_BITS`; `BoardErr` chỉ hiển thị ở Hai mảng STM32. Vẫn kiểm `BootId`,
  `ModeEcho`, `MeasValid`/bộ đếm module (dữ liệu của CPU). Test mới `test_sub_board_errors_do_not_concern_the_pc`
  (`BoardErr` = 127 → P02 vẫn PASS). Firmware không đổi. Tài liệu: README, CLAUDE, docs/01–05, `Yeu cau gia thu.md` KN-10
  và mục 11.3, ghi chú `hardware.json`.
- 2026-12-06: **gỡ bản đồ CPUv1.0** khỏi phần mềm PC (người dùng đã nạp CPUv1.1 và bỏ firmware CPUv1.0). Backup trước khi
  sửa: `.backup/GUI_2026-12-06_09-13-38_UTC+07_before-remove-cpuv10.zip` (1027 file, CRC OK).
  - Mã: `src/common/stm32.py` chỉ còn `CPU_V11` (bỏ `CPU_V10`, enum `WriteRegister`/`ReadRegister`, `WRITE_COUNT`/
    `READ_COUNT`/`BENCH_WRITABLE`; `DEFAULT_SLAVE` = 11); `protocol.py`, `device.py`, `simulator.py` lấy kích thước từ
    bản đồ; `profiles.py` báo lỗi khi profile ghi `cpu_map: CPUv1.0` hoặc `extra_write_registers`.
  - Test: `test_stm32_modbus`, `test_virtual_port`, `test_stm32_bench` theo slave 11, DO 40 / DI 54; thêm test chỉ hỗ trợ
    CPUv1.1 và hai đột biến profile bị từ chối.
  - `Yeu cau gia thu.md` (theo yêu cầu người dùng): mục 11.3 ID module 20/21/22 → 5/14/15 ❓ (khớp mục 9 và `MOD_*_add`
    trong firmware), ghi chú `BoardErr` bit 9–11 và dòng "Chưa làm trong firmware" theo placeholder hiện có.
  - Tài liệu: viết lại `docs/02` (bảng DO/DI đầy đủ, khung mẫu CRC slave 11), `docs/04` (firmware CPUv1.1, vòng lặp,
    HMI ép bit Power 7–9/MUX khi Mode ≠ 1, trạng thái firmware, ID bo con cần đặt); sửa `docs/01`, `03`, `06`, `07`,
    `docs/README.md`, AGENTS, CLAUDE. Không xóa thư mục `PM_STM32\CPUv1.0` (người dùng tự xóa).
- 2026-12-06: **khôi phục firmware CPU** `PM_STM32\CPUv1.1 For DK_QDT`. Thư mục này bị mất (ngày 2026-12-01 `PM_STM32` chỉ còn
  `CPUv1.0` gốc 2023 + 3 bo con), không tìm thấy bản nào khác trên máy. Giải nén
  `.backup/PM_STM32_CPUv1.1_2026-11-25_12-19-17_UTC+07_before-module-placeholder.zip` (bản đồ gom nhóm đã có), rồi **làm lại
  phần sửa chiều 2026-11-25 theo nhật ký** (mã gốc của phần này không còn, đây là bản viết lại, có thể khác chi tiết):
  `System_Register.h` thêm `MOD_I_AC_add` 5 / `MOD_I_DC_add` 14 / `MOD_U_AC_add` 15 (đề xuất) và `MODULE_PLACEHOLDER 1`;
  `main.c` thêm `Meas_I_AC`/`Meas_I_DC`/`Meas_U_AC`/`Meas_ok`, `Module_update()` (placeholder: bit `Power` 0–2 → 3000 mA,
  U_AC 36,00 V; 3–5 → 1700 mA, 22,00 V; 6 → I_DC 1370 mA; nhánh `#else` có gợi ý đọc module), cập nhật `MeasValid`/`Cnt_*`,
  `BoardErr` bit 9–11 khi module không đọc được, `Delay(2)` trước mỗi khung tới RLMatrix 2–4 và RLMUX 2–4. `CPUv1.0` không
  đụng tới. Kiểm: ARMCC 5.06 (`--c99`, như cấu hình Keil) biên dịch `main.c`, `stm32f4xx_it.c` ra thư mục tạm: 0 lỗi (4
  cảnh báo cũ). Chưa build trong Keil, chưa nạp. Sao lưu bản đã khôi phục:
  `.backup/PM_STM32_CPUv1.1_2026-12-06_08-55-20_UTC+07_restored-module-placeholder.zip` (1474 file, CRC OK). Phần mềm PC không đổi
  (156/156 test đạt).
- 2026-11-25 (chiều): firmware CPU thêm `Module_update()` + biến `Meas_I_AC`, `Meas_I_DC`, `Meas_U_AC`, `Meas_ok`; cờ
  `MODULE_PLACEHOLDER` (=1: giá trị chuẩn theo bit `Power` 0–2 / 3–5 / 6, chỉ để chạy qua P01, P02). Thêm `Delay(2)` giữa
  các khung liên tiếp tới RLMatrix 2–4, RLMUX 2–4 (khoảng lặng RTU, tránh bo khác ghép nhầm khung). Backup trước khi
  sửa: `.backup/PM_STM32_CPUv1.1_2026-11-25_12-19-17_UTC+07_before-module-placeholder.zip`. Kiểm: ARMCC 0 lỗi; index
  đạt; chạy bộ chạy bài tự động với số đo module tính bằng bản chép công thức firmware, vòng lặp CPU 70 ms: 24/24 PASS,
  nguồn về 0 cuối lượt. Phần mềm PC không đổi.
- 2026-11-25: **hoàn thiện phần mềm PC theo `Yeu cau gia thu.md`** (backup `.backup/GUI_2026-11-25_10-31-51_UTC+07_before-pc-software-v2.zip`, 985 file, CRC OK).
  - Mã: `src/common/stm32.py` (CPU_V11 gom nhóm), `src/protocol.py` (decode theo tên, `mux_registers`, `bits`, input `module`, `hold_registers`, `signal_safe_image`), `src/common/profiles.py` (validator khóa mới, `power` của bài, bỏ `loop_probe`), `src/simulator.py` (theo tên, module/bộ đếm/khối trạng thái), `src/device.py` (keep_hold/full, đo module, `_check_status`), `src/backend.py` (gỡ Test Modbus/UART/D02, nguồn giữ, `power_off`, `request_disconnect`, shutdown có ngắt nguồn), UI (`main_window.py`: gỡ Test Modbus, dòng nguồn + nút Ngắt nguồn; `connection_bar.py`: bỏ UART; `stm32_registers.py`: giải mã theo tên); xóa `src/ui/widgets/modbus_test.py`.
  - Cấu hình A45: RLPW 9 rơ-le, bỏ ±12/±5 V, chỉ D01, MUX1→ADC3/MUX2→ADC4, RLMUX 2 chọn pha, input `module`, mọi ánh xạ `verified`, `di_update_ms`/`break_ms` 300 ms.
  - Tài liệu: README, AGENTS, CLAUDE, docs/05, 06; ghi chú cập nhật đầu docs/01–04; trạng thái trong `Yeu cau gia thu.md`.
- 2026-11-25: soạn `Yeu cau gia thu.md` (bản yêu cầu để sửa phần mềm cho thống nhất, người dùng đang hoàn thiện) và
  **sửa firmware CPU** `D:\01_Projects\2026_DT_Chinh\PM_STM32\CPUv1.1 For DK_QDT` theo bản đồ thanh ghi gom nhóm (mục 11 của
  file yêu cầu). Phần mềm PC **chưa sửa** → bản đồ `CPU_MAPS` hiện tại (CPUv1.1 cũ) **không khớp** firmware mới, không chạy
  phần mềm PC trên mạch thật với firmware mới cho tới khi sửa bản đồ (mục 14 việc 5).
  - Backup trước khi sửa: `.backup/PM_STM32_CPUv1.1_2026-11-25_10-21-27_UTC+07_before-register-map-v2.zip` (1474 file, CRC OK).
  - Sửa 4 file: `Inc/System_Register.h` (struct DO 40 word / DI 54 word, `DO_IDX`, địa chỉ RLMUX 10–13, RLMatrix 7–9, cờ
    `USE_*`, bit `BoardErr`), `Inc/main.h` (mảng 64), `Src/main.c` (`DREG_HOLDING_NREGS` 64, bỏ gửi HMI/bo switch, gửi
    Matrix2–4/MUX2–4, `BoardErr`/`LoopCnt`/`ModeEcho`/`BootId` RNG, index cứng → `DO_IDX`), `Src/stm32f4xx_it.c` (index cứng →
    `DO_IDX`). Chưa đọc module đo (chưa có giao thức), chưa watchdog, ADC vẫn ×100.
  - Kiểm: biên dịch `main.c`, `stm32f4xx_it.c` bằng ARMCC ra thư mục tạm: 0 lỗi (4 cảnh báo cũ); 26 phép kiểm index lúc biên
    dịch đạt. Chưa build bằng Keil trong project, chưa nạp, chưa chạy trên mạch. Firmware bo con chưa đổi ID.
  - Ràng buộc phát hiện: slave ID trên USART1 phải < 16 (`MB_MASTER_TOTAL_SLAVE_NUM`).
- 2026-11-21: tổ chức lại `docs/` (chỉ tài liệu; backup `.backup/GUI_2026-11-21_09-00-34_UTC+07_before-docs-reorg.zip`,
  958 file, kiểm tra OK).
  - Mục lục chung `docs/README.md` (danh sách, thứ tự đọc theo vai trò, quy ước tên/tham chiếu/mục lục). Mỗi file có
    `## Mục lục`.
  - `STM32_MODBUS_PC.md` + `LUONG_CODE_VA_MODBUS.md` tách/gom thành `01_KIEN_TRUC_PHAN_MEM`, `02_GIAO_THUC_MODBUS`,
    `03_LUONG_MODBUS_TRONG_CODE`, `04_FIRMWARE_VA_PHAN_CUNG`, `05_VAN_HANH_GIAO_DIEN`; bỏ phần trùng (sơ đồ tầng, mô tả kiểu
    output/input đã có ở schema, mô tả COM ảo hai nơi). `CONFIGURATION.md` → `06_CAU_HINH_PROFILE.md`,
    `CHUYEN_GIA_THU_MOI.md` → `07_CHUYEN_GIA_THU_MOI.md`; tài liệu nguồn → `docs/nguon/` (nội dung giữ nguyên); báo cáo rà
    soát → `docs/bao_cao/2026-11-19_RA_SOAT_TRUOC_CHAY_THAT.md`.
  - Bảng đổi số mục cũ `STM32_MODBUS_PC` → mới: 1–4 → 02 (giữ số), 5.1 → 02 mục 5, 11 → 02 mục 6, 5.2 → 01 mục 8,
    6/6.1/10 → 05 mục 1/2/3, 7 → 03 mục 4, 8 → 03 mục 7, 12 → 03 mục 16, 9.N → 04 mục N. Các mục lịch sử bên dưới vẫn ghi
    tên/số mục cũ.
  - Sửa chỗ lỗi thời: ví dụ khung A45 (slave 11, CRC tính lại), kích thước mảng CPUv1.1, ô CPU slave cố định, hàng "bản đồ
    thanh ghi khác" trong 07. Cập nhật tham chiếu ở AGENTS, CLAUDE, README, `hardware.json` (ghi chú), một comment test.
  - Kiểm: script kiểm liên kết/anchor 0 lỗi; `unittest discover` **163/163**.
- 2026-11-19 khuya: thêm tài liệu `docs/LUONG_CODE_VA_MODBUS.md` (chỉ tài liệu, không sửa mã).
  - Nội dung: luồng code tổng; chuỗi hàm truyền/nhận Modbus (`Device._request_stm32` → `SerialConnection` →
    `_read_done`/`_write_done` → `Device._stm32_received` → `_bench_result` / `Backend._stm32_completed`); cách đặt log
    (Python `logging`, `QT_LOGGING_RULES`); khung sườn `sendRawRequest` để tùy biến khung.
  - Script ví dụ (FC06 Mode=1 rồi FC03) và ví dụ ánh xạ (`dc_27v` → `[(12, [4])]`, `xp1_50` → MUX 0x1F08) đã chạy thử
    trên COM ảo. Khung sườn `raw_request` và log Qt `qt.modbus*` chưa chạy thử.
  - Sửa dòng lỗi thời "không có polling tự động" ở `STM32_MODBUS_PC.md` mục 5.1; thêm liên kết ở README, CLAUDE.md.
- 2026-11-19 tối: rà luồng PC → CPU → bo con.
  - Đúng sẵn: bộ chạy bài và xác minh khi mở cổng chỉ dùng `stm32_io.slave`; chỉ ghi thanh ghi CPU (`bench_writable` +
    thanh ghi mở rộng); bo con do CPU gửi tiếp.
  - Lỗ hổng đã bịt: trang Test Modbus, bảng thanh ghi và ô ID trên thanh kết nối cho nhập slave tùy ý (có thể gửi thẳng
    tới ID bo con). Nay `Backend.check_cpu_slave()` chặn ở backend; các ô ID chỉ hiển thị CPU slave. "Đọc thử" (chỉ đọc)
    vẫn cho ID tùy ý để dò ID bo CPU.
- 2026-11-19 tối: trang Test Modbus hết nháy khi tự đọc.
  - Nguyên nhân: mỗi lượt đọc 500 ms khóa rồi mở lại mọi nút (`serial_read_pending`), dòng trạng thái đổi "Đang chờ…" ↔
    "Đã đọc…", nhãn số đọc nhiều dòng đổi độ cao.
  - Sửa: đọc nền `request_stm32(background=True)` + `Backend.stm32_foreground_busy`; lệnh công cụ xếp hàng sau lượt đọc
    nền; ô số đọc cố định font đơn cách, chỉ vẽ lại khi đổi; chọn chu kỳ tự đọc.
  - Nhãn: tab "Điều khiển qua CPU", dòng "Đường đi lệnh" và tiêu đề nhóm ghi thanh ghi CPU → bo con (`CpuMap.forwards`).
  - Sửa ước tính chu kỳ D02 từ firmware: ≈ 360–380 ms (STM32_MODBUS_PC mục 9.2).
  - Backup: `.backup/GUI_2026-11-19_18-53-02_UTC+07_before-modbus-ui-flicker.zip` (96 file, CRC OK). 161/161 test.
- 2026-11-19: chuyển sang phần cứng thật theo firmware người dùng cung cấp (`ref_AHung\A34_Phao37\Program`).
  - Lỗi người dùng gặp ("kiểm tra kết nối" khi chạy tự kiểm tra/tự động trên COM thật): do khóa chỉ-mô-phỏng có chủ đích,
    cộng sai slave (9 thay vì 11) và sai bản đồ (CPUv1.0: index 18 là CDT; CPUv1.1: index 18 là Matrix[0]).
  - Bản đồ thanh ghi theo profile (`CpuMap`, `CPU_MAPS`, `hardware.cpu_map`); A45 = CPUv1.1, slave 11.
  - Ánh xạ: 4 bo RLMatrix (ID 6 qua Matrix0/1; ID 7–9 qua đề xuất FW index 31–36), lệnh mức chuyển từ DOUT sang matrix,
    RLMUX `channels: 32` (chặn ghi kênh ≥ 32 ở mọi đường), bỏ bo switch khỏi safe_state.
  - Chạy thật có cổng chặn (xác minh FC03 khi mở cổng, `real_run_blockers`, `stm32_unverified`, `confirm_real`, chờ không
    chia hệ số), trang Test Modbus (`Backend.tool_*`, `src/ui/widgets/modbus_test.py`), bảng thanh ghi theo bản đồ có tự đọc.
  - Tài liệu: STM32_MODBUS_PC mục 1, 2.1, 3.1 (mới), 6, 6.1 (mới), 7, 9.9, 9.10, 9.11 (mới), 10; CONFIGURATION; README;
    CHUYEN_GIA_THU_MOI (3.3a, mục 5); AGENTS (hiện trạng chạy thật); CLAUDE.
  - Backup: `.backup/GUI_2026-11-19_17-41-21_UTC+07_before-cpuv11-real-bench-modbus-tool.zip`. 159/159 test.
- 2026-11-19: sửa skill `multi-agent-orchestrator` (trước đây chưa giao việc được lần nào). Đã thử thật Antigravity (`agy` 1.5.11)
  và Codex (`codex-cli` 0.169.0): đọc repo, chạy `tests.test_virtual_port` (15 OK), đọc thư mục ngoài repo, ghi file.
  - Lỗi gốc: `agy -p --mode accept-edits` chỉ duyệt sửa file, mọi lệnh shell bị từ chối âm thầm; tài khoản không có
    `--mode auto`. Sửa: `--sandbox` + file `--settings` riêng mỗi lần chạy với quy tắc `command(<lệnh đúng nguyên văn>)`
    (Windows bắt khớp chính xác) và `read_file(<thư mục>)`; không dùng `--add-dir` (đổi thư mục làm việc → test chạy sai chỗ).
  - Script trước coi `status: SUCCESS` là đạt dù có `denied_actions` và câu trả lời rỗng; nay kiểm cả hai, đọc lỗi/tin nhắn
    cuối của Codex, ghi `problems`/`response` vào report.
  - Codex: đóng stdin (tránh treo); `--read-only` (không cần worktree sạch, so `git status` sau khi chạy);
    `--allow-command`, `--read-dir`; sổ token đặt lại mỗi ngày; model `strong` của Antigravity đổi thành `gemini-4-argon-high`
    (`gemini-3.1-pro-high` không có trong `agy models`).
- 2026-11-18: sửa lỗi người dùng báo: nhập tay tần số ở P01 (có nhập hay bỏ trống) đều ra ERROR "Mẫu thiếu, lỗi hoặc hết
  hạn". Nguyên nhân: số đo tự động của cùng bước (áp 3 pha, dòng) đọc trước khi hộp thoại hiện, quá `stale_ms` (1 s) khi
  người vận hành trả lời. Sửa: giữ nguyên các số đo đó lúc mở hộp thoại và đánh giá theo thời điểm đọc (`_manual_frozen`).
  Test hồi quy trả lời sau 2,5 s; 148/148 test.
- 2026-11-18: áp dụng phiếu xác nhận `docs/CAN_XAC_NHAN_TAM.md` (đã xóa sau khi chuyển hết nội dung vào cấu hình, tài liệu
  và mục "Cần kiểm khi lên phần cứng thật").
  - Cấu hình A45: rơ-le nguồn 12 kênh (mỗi cực DC một rơ-le, AC 36/22 V hai rơ-le có liên động), 2 bo matrix 8×4 qua
    `matrix_boards`/`sources`, lệnh mức trên `DOUT`, DAC ±1,5 V, MUX số kênh 2 bank, `di_update_ms` 100 → 150, `break_ms`.
  - Lõi: output `pin`, `off_value`/`null`, ngắt trước đóng sau, `interlocks`, `hmi_forced_bits`, `extra_write_registers`
    (`SW03`/`SW04` = đề xuất sửa FW), input `manual` + hộp thoại `src/ui/widgets/manual_input.py`, `loop_probe` (D02),
    check `absolute`, bài `stop_on_fail`, bước `stimulate` không đo.
  - 24 bài theo quyết định của người dùng (P01 3 bước, P21 hai bước, dung sai/dấu tạm có `basis`), không còn `issues`.
  - Tài liệu: STM32_MODBUS_PC mục 7, 8, 9.9, **9.10 (bảng đi dây)**, 10; CONFIGURATION; CHUYEN_GIA_THU_MOI mục 3a; README; CLAUDE.
  - Backup: `.backup/GUI_2026-11-18_23-11-36_UTC+07_before-apply-questionnaire.zip`. 147/147 test.
- 2026-11-18: rà soát firmware CPUv1.0 từ mã nguồn, gộp vào `docs/STM32_MODBUS_PC.md` mục 9 (luồng PC → CPU → bo con, vòng lặp
  và thời gian, bus USART1, chân DOUT/DIN/DAC/ADC, HMI mode/reset, stack slave, hướng dẫn điều khiển một rơ-le).
  Sửa trong tài liệu: SSI Enable là bit 15 (không phải bit 8); cập nhật lại các mục COM ảo bị mất khi tài liệu được viết lại.
  Chỉ sửa tài liệu, không sửa mã.
- 2026-11-18: mô phỏng STM32 = cổng COM ảo (`src/virtual_port.py`, `Stm32RtuSlave`, vòng lặp CPU `loop_ms`).
  - Bỏ đường mô phỏng đi tắt trong `Device`.
  - Kịch bản lỗi tạo trên đường truyền; timeout đóng COM ảo như cổng thật.
  - Đo chờ `di_update_ms + mux_settle_ms` kể từ ACK ghi cuối.
  - Màn hình hai mảng hiện khung RTU TX/RX.
  - Sửa lỗi `MainWindow._shutdown_ready`: `QTimer.singleShot` thiếu context làm lỗi rò sang test sau khi cửa sổ đã bị xóa.
  - Backup: `.backup/GUI_2026-11-18_06-57-11_UTC+07_before-virtual-com-port.zip` (807 file, CRC OK).
- 2026-11-18: nút Tạm dừng/Tiếp tục (logic thật trong backend), giữ giá trị tín hiệu sau khi bài xong,
  làm mới giao diện (nút có gradient/trạng thái, LED có quầng sáng, thẻ số đo chữ lớn + chip kết quả).
  Preview thêm `--state paused`. Backup: `.backup/GUI_2026-11-18_00-32-58_UTC+07_before-pause-and-signal-history.zip`.
  124/124 test.
- 2026-11-18: chuẩn hóa tài liệu.
  - Backup trước khi sửa: `.backup/GUI_2026-11-18_00-15-14_UTC+07_before-docs-consolidation.zip` (756 file, CRC OK).
  - Gộp `COMMUNICATION_PROTOCOL.md` và `MODBUS_CONTRACT.md` vào `docs/STM32_MODBUS_PC.md`; A45 v1 thành phụ lục A.
  - `CONFIGURATION.md` thành tham chiếu schema duy nhất; `CHUYEN_GIA_THU_MOI.md` chỉ còn quy trình.
  - README nhận phần sử dụng giao diện; rút gọn PROGRESS.
  - Chuyển `PHAN_TICH_GIAO_THUC_VA_LUONG_CODE.md` (giữ nguyên) và `Bai kiem tra.md`
    (→ `docs/BAI_KIEM_TRA_1101K.md`, giữ nguyên nội dung) vào `docs/`.
  - Thêm quy tắc tổ chức tài liệu vào AGENTS.md.
- 2026-11-18: thêm `docs/CHUYEN_GIA_THU_MOI.md`; cho phép dùng skill điều phối cho mọi loại việc.
- 2026-11-17: rà soát 24 bài 1101K; chuyển bộ chạy bài sang hai mảng STM32 (adapter stm32,
  map CPUv1.0 dạng giả định, simulator mức thanh ghi); 120/120 test.
  Backup: `.backup/GUI_2026-11-17_23-09-52_UTC+07_before-stm32-bench-runner.zip`.
- 2026-11-17: thêm quy tắc backup ZIP trước thay đổi lớn và quy tắc dọn file (đã xóa 103 file tạm/cache).
- 2026-11-17: chuyển giao tiếp MCU sang Modbus RTU chuẩn, hai mảng, màn hình đọc/ghi;
  sửa xác minh ACK ghi bằng `rawResult()`; 103/103 test.
- 2026-11-17: kết nối serial thật (74/74); giao thức A45 v1 và giả lập byte (90/90);
  sửa lớp phủ chuyển trang bị kẹt; lập nhật ký duy nhất này.
