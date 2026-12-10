# Tiến trình phát triển A45

Cập nhật: 2026-12-10. Nhật ký duy nhất của dự án; đọc cùng AGENTS.md trước khi làm.
Chi tiết kỹ thuật nằm trong `docs/` (bản đồ tài liệu: README.md) và `Yeu cau gia thu.md` (yêu cầu phần mềm, bản đồ thanh
ghi CPU mới); file này chỉ ghi hiện trạng, quyết định, việc tiếp theo và lịch sử.

## Bắt đầu phiên làm việc tiếp theo
- Kiểm tra `git status`; giữ nguyên thay đổi có sẵn của người dùng.
- Thay đổi lớn/rủi ro: backup ZIP toàn project vào `.backup/` và kiểm tra trước khi sửa (AGENTS.md).
- **Căn cứ yêu cầu: `Yeu cau gia thu.md`** (người dùng hoàn thiện dần; cột Trạng thái ghi phần đã làm). Phần mềm PC đã sửa
  theo bản 2026-11-25.
- Phần cứng: CPU **CPUv1.1 For DK_QDT** (slave 11) + 1 RLPW (ID 3) + 4 RLMatrix (ID 6–9) + 4 RLMUX (ID 10–13) + module đo
  dòng AC, dòng DC, áp AC (chung bus USART1 của CPU). Firmware: `D:\01_Projects\2026_DT_Chinh\PM_STM32\` (CPU đã sửa
  2026-11-25; bo con chỉ cần đổi `SLAVE_ADDRESS`).
- Người dùng cho phép dùng skill `multi-agent-orchestrator` cho cả việc code và ngoài code.

## Hiện trạng
- **Đã có:**
  - Login → MainWindow (Widgets + QML), 3 chế độ chạy, lưu phiên nguyên tử; cấu hình giá thử `benches/<gia_thu>/`
    (`hardware.py` + `tests.yaml` + `mock.yaml`, từ 2026-12-10) + validator tập trung.
  - Kết nối: **Mô phỏng** (COM ảo) và **Modbus RTU** (mở cổng tự đọc FC03 → "Sẵn sàng · COM THẬT"). Không còn UART
    và giao thức A45 v1 cũ (gỡ 2026-12-10). Chẩn đoán: Đọc thử, Hai mảng STM32.
  - Bản đồ thanh ghi **CPUv1.1 gom nhóm** khớp firmware đã sửa (DO 40 / DI 54, mảng 64); giải mã theo tên thanh ghi.
  - Bộ chạy bài 1101K (adapter `stm32`) trên COM ảo và COM thật: tự kiểm tra **chỉ D01**; bài đo khi ánh xạ `verified`
    (A45: toàn bộ, theo quyết định người dùng) + người vận hành xác nhận. Không còn D02/D03, không còn trang Test Modbus.
  - RLPW 9 rơ-le: AC 36 V và AC 22 V mỗi nguồn 3 rơ-le (output `bits`, liên động, ngắt trước đóng sau), +27/+15/−15 V;
    ±12/±5 V luôn cấp.
  - **Nguồn giữ qua các bài**: P01/P02 (`power: establish`) bật và giữ; P03–P24 (`power: require`) BLOCKED nếu chưa có nguồn;
    ngắt nguồn khi hết lượt tự động, Dừng, P01/P02 FAIL, nút **Ngắt nguồn**, ngắt kết nối, đóng ứng dụng; tạm dừng/bằng tay
    giữ nguồn. Màn hình chính hiện trạng thái nguồn theo ACK.
  - Đo: RLMUX 1 MUX1 → ADC3 (9 chân ±9 V), MUX2 → ADC4 (4 chân nhỏ); RLMUX 2 chọn pha A/B/C cho một module áp AC; dòng AC/DC
    và áp AC là input `module` (chờ bộ đếm cập nhật, kiểm bit hợp lệ). Tần số nhập tay.
  - Kiểm khối trạng thái CPU khi đọc: BootId đổi (CPU reset), ModeEcho ≠ 1 → ERROR, không tự ghi lại.
    PC không xét `BoardErr` (bo con do CPU quản lý; chạy được khi chỉ cắm CPU).
- **Kết quả mô phỏng tự động A45:** 24/24 PASS (bỏ trống tần số → "có giá trị mặc định chưa đo"), nguồn tắt khi hết lượt.
  Tự kiểm tra: D01 PASS.
- **Chưa có / giới hạn:**
  - Firmware CPU mới đã nạp, PC giao tiếp được (người dùng kiểm 2026-12-06); chưa chạy bài trên mạch thật; bo con chưa
    đổi ID.
  - Firmware CPU **chưa đọc module đo**: `MODULE_PLACEHOLDER = 1` (`System_Register.h`) cho `Meas_I_AC`/`Meas_I_DC`/
    `Meas_U_AC` = **giá trị chuẩn theo nguồn đang đóng** (36 V → 3 A; 22 V → 1,7 A và 22 V/pha; +27 V → 1,37 A), bit hợp
    lệnh bật, bộ đếm tăng mỗi vòng → P01, P02 PASS trên mạch thật **không phải số đo thật**. Viết code đọc module trong
    `Module_update()` (main.c) rồi đặt `MODULE_PLACEHOLDER 0`.
  - Lịch sử, xuất biên bản, Tổng quan, đăng nhập thật: chưa có.

## Đang làm
- Không có.

## Cần kiểm khi lên phần cứng thật
1. Firmware CPU mới đã nạp và giao tiếp được (2026-12-06). Còn đổi `SLAVE_ADDRESS` bo con: RLMatrix 6/7/8/9,
   RLMUX 10/11/12/13, RLPW 3. Bo nào chưa lắp: tắt cờ `USE_*` trong `System_Register.h` (nếu không,
   vòng lặp chậm thêm 100 ms/bo; `BoardErr` báo bo vắng nhưng PC không xét).
2. Mở COM (Modbus RTU) → "Sẵn sàng · COM THẬT" → Chi tiết → Hai mảng STM32: đọc DI, kiểm `LoopCnt` tăng, `ModeEcho`, `BoardErr = 0`
   (xem bằng mắt khi kiểm bo con) sau khi chạy D01.
3. Đo chu kỳ vòng lặp (LoopCnt trong vài giây) rồi chỉnh `stm32_io.di_update_ms` (≥ 2 chu kỳ) và `break_ms` (> 1 chu kỳ +
   thời gian nhả rơ-le) trong `benches/a45/hardware.py`; hiện cả hai = 1500 ms (`mux_settle_ms` 20 ms).
4. Kiểm bằng đồng hồ: RLPW (bit 0–2 = AC 36 V A/B/C, 3–5 = AC 22 V A/B/C, 6 = +27 V, 10 = +15 V, 11 = −15 V), điểm giao
   matrix (giả định bit = (ra−1)×8 + (vào−1)), kênh RLMUX 1/2, DAC (hệ số −1,55 mV/mã), hệ số ADC3/ADC4.
5. Firmware CPU: viết đọc 3 module đo (slave ID < 16, đề xuất 5, 14, 15) trong `Module_update()` (đã có khung, biến
   `Meas_*`, gợi ý trong nhánh `#else`), đặt `MODULE_PLACEHOLDER 0`; chỉnh `settle_ms` của module áp AC theo thời gian cập
   nhật thật. Trước đó kết quả PASS của P01/P02 là giá trị gán sẵn.
6. Các giá trị tạm của bài đo (dung sai/dấu P12, P17, P20–P24, NG-03 22 ± 2 V, đo dòng khởi động tại 1 s, 250 ms/bước) vẫn
   như cũ; nghi vấn P16 (26XP1), P18 (−0,3 V), P23 (CX3).

## Tiếp theo
- Người dùng: build/nạp firmware CPU mới, đổi ID bo con, chạy D01 và các bước ở mục trên; gửi giao thức module đo để thêm
  phần đọc module vào firmware CPU.
- Hoàn thiện tiếp `Yeu cau gia thu.md` (các mục ❓), sau đó sửa phần mềm theo phần mới.

## Vấn đề còn mở
- File chưa xóa, chờ người dùng xem xét: `tests/preview_protocol.py`, `Giao diện kiểm tra tự động neon xanh.png`, `cmd`,
  `git_daily.ps1`, `git_daily.sh`, `docs/bao_cao/2026-11-19_RA_SOAT_TRUOC_CHAY_THAT.md` (đã lỗi thời một phần sau đợt
  2026-11-25; còn nhắc đường dẫn `configs/`, giữ nguyên vì là báo cáo theo ngày).
- `tests/test_stm32_bench.py` `test_auto_runs_all_24_tests_and_switches_supplies_off_at_the_end` FAIL do quá giới hạn 60 s
  của test khi `break_ms`/`di_update_ms` = 1500 ms (có từ 2026-12-06, không phải lỗi chức năng).
- `src/ui/widgets/modbus_test.py` đã xóa nhưng chưa commit (hiện ` D` trong `git status`).
- `tests/test_serial_connection.py` `test_watchdog_closes_stalled_transaction_and_gui_keeps_processing` phụ thuộc thời gian:
  có lúc FAIL khi chạy toàn bộ bộ test trên máy bận, chạy riêng đạt. Tương tự `tests/test_preview_widgets.py`
  `test_real_login_auth_and_atomic_qss_reload_preserve_input` đôi khi lỗi "Access is denied" khi đổi tên file QSS tạm
  (khóa file Windows), chạy riêng đạt.
- Nút "Tạm dừng" của đồ thị demo trùng tên với nút Tạm dừng quy trình.
- Orchestrator: ngân sách mềm trong `.agent-orchestrator/config.json` nhỏ so với mức dùng thật; người dùng quyết định.

## Kiểm chứng gần nhất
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
