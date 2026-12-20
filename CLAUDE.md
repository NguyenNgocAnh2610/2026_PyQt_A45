# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

**`AGENTS.md` là bộ quy tắc bắt buộc của project** (kiến trúc, an toàn giao tiếp, backup, dọn file, quy trình AI sửa mã). Đọc nó và `PROGRESS.md` (nhật ký/hiện trạng duy nhất) trước khi sửa. Mỗi đợt sửa mã phải cập nhật `PROGRESS.md`. Thay đổi lớn/rủi ro: tạo backup ZIP toàn project vào `.backup/` và kiểm tra trước khi sửa (chi tiết trong AGENTS.md). Tài liệu và UI viết tiếng Việt.

## Lệnh thường dùng

Luôn dùng Conda env `qt_env` (không dùng Python hệ thống/base, không tạo env mới).

```powershell
conda run -n qt_env python main.py                                  # Login (demo admin/123456) → MainWindow
conda run -n qt_env python main.py --profile benches/a45
conda run -n qt_env python -B -m unittest discover -s tests         # toàn bộ test
conda run -n qt_env python -B -m unittest tests.test_stm32_bench -v # một module
conda run -n qt_env python -B -m unittest tests.test_stm32_bench.Stm32RunnerTests.test_manual_p01_p02_then_p07_keeps_supplies_between_tests
conda run -n qt_env python -m tests.preview_main --state finished --capture <file.png>  # preview + chụp ảnh (--state channel: trang Kiểm tra kênh; step: cửa sổ từng bước)
conda run -n qt_env python -m tests.preview_stm32                   # màn hình hai mảng STM32, giả lập
conda run -n qt_env python -m tests.preview_widgets                 # gallery widget/QSS
conda run -n qt_env python -B -m tests.trace_bench_plan P01 P04     # kế hoạch thanh ghi từng bài, không I/O (docs/03 mục 17)
conda run -n qt_env python tools/meter_config.py                    # công cụ riêng: đọc/cấu hình mô-đun đo RS485 (docs/05 mục 4)
```

- Không có build, formatter hay linter. Test dùng `unittest` + `PySide6.QtTest`, không mở COM thật.
- Mẹo với `conda run`: không đưa xuống dòng vào `python -c` (lỗi), hãy ghi script ra file. Output tiếng Việt cần `PYTHONIOENCODING=utf-8` nếu không sẽ lỗi cp1252. Script ngoài project cần `PYTHONPATH=.` để import `src`.
- Dùng `-B` để không sinh `__pycache__`; xóa cache sau đợt làm việc (quy tắc dọn file).

## Kiến trúc tổng thể

Ứng dụng giá thử dùng chung cho nhiều giá thử, điều khiển bằng **thư mục giá thử** (`benches/<gia_thu>/`). A45 / khối 1101K-10 là cấu hình đầu tiên. Không rẽ nhánh theo tên `A45`/`1101K`/ID bài trong UI hay bộ chạy bài.

**Giá thử** (`benches/<gia_thu>/`, đổi 2026-12-10 từ 4 file JSON `configs/`): `hardware.py` khai báo `HARDWARE = Bench(...)` bằng dataclass của `src/common/hardware_spec.py` (CPU, slave, thời gian chờ, `Relay`, `Matrix`+`Source`+`Dac`, `Adc`, `Module`, `Manual`, `Status`, `Link`; tự sinh danh mục tín hiệu, `safe_state`, `wire_signals`); `tests.yaml` (`defaults`, `sequences`, `diagnostics` D01, 24 bài; `set: {sig: v}`, `check: [sig, nominal, tol(, basis)]`, bước tự đánh số S01…, đơn vị lấy từ tín hiệu); `mock.yaml` (`stm32_cases`). `src/common/profiles.py` `load_profile(thư mục)` dịch về `Profile` (bốn dict system/target/hardware/fixtures **giống hệt dạng JSON cũ**, lõi không đổi) rồi `validate_profile` kiểm tập trung và chạy thử toàn bộ chuỗi thao tác của mọi bài. YAML đọc bằng SafeLoader từ chối khóa lặp; khóa lạ bị từ chối. Mặc định `status=verified` (quyết định người dùng); giá thử mới chưa kiểm ghi `ASSUMED`.

**Tầng** (UI không bao giờ chạm I/O):
- `src/ui/` (Widgets + `qml/SignalDashboard.qml`) → chỉ gọi `Backend`.
- `src/backend.py`: nguồn trạng thái duy nhất (QObject/Signal) và **máy trạng thái chạy bài** điều khiển bằng `_tick` (timer 50 ms): `prepare → apply → settling → sampling → evaluate → finish`, với token/epoch để bỏ phản hồi trễ. `pause()` chạy finish (về an toàn) rồi vào phase `paused`, lần chạy ghi `PAUSED` (không tính verdict/progress), `resume()` chạy lại bài từ đầu. `measurement_history` giữ giá trị cuối cho dashboard (không dùng đánh giá). `evaluate()` là hàm thuần tính PASS/FAIL/ERROR/"Chưa đánh giá".
- `src/device.py`: thao tác nghiệp vụ. Có bộ tuần tự `bench_*` (một giao dịch tại một thời điểm, không retry) và đường chẩn đoán; mỗi request mang nhãn chủ `diag`/`bench`.
- `src/protocol.py`: codec thuần. `Stm32IoMap` ánh xạ tín hiệu logic ↔ word thanh ghi; CRC, PDU, khung RTU.
- `src/communication.py`: `SerialConnection` (Qt `QModbusRtuSerialClient`, sở hữu COM, timeout). Chỉ Modbus RTU.
- `src/simulator.py`: `Stm32Simulator` (mức thanh ghi, mô phỏng vòng lặp chính CPU `loop_ms`), `Stm32RtuSlave` (khung RTU byte như FreeModbus).
- `src/virtual_port.py`: **mô phỏng = cổng COM ảo**. `VirtualRtuClient` thay `QModbusRtuSerialClient` trong một `SerialConnection` thứ hai (`Device.virtual_connection`). Bộ chạy bài và chẩn đoán đi cùng một đường code cho cả mô phỏng và COM thật; lỗi mô phỏng được tạo trên đường truyền (`VirtualLine`). Đừng thêm nhánh "simulation" đi tắt trong `Device`.
- `src/storage.py`: checkpoint phiên JSON nguyên tử trong worker.

**Bộ chạy bài** (duy nhất, đường A45 v1 cũ/adapter `mock`/UART đã gỡ 2026-12-10):
- Ghi/đọc hai mảng STM32 qua Modbus RTU FC03/06/16, 115200 8N1. Bản đồ theo firmware chọn bằng `hardware.cpu_map` (`CPU_MAPS` trong `src/common/stm32.py`): A45 = **CPUv1.1 bản đồ gom nhóm 2026-11-25** (khớp firmware `D:\01_Projects\2026_DT_Chinh\PM_STM32\CPUv1.1 For DK_QDT` đã sửa; slave 11; DO 40 word: MUX…MUX4 11–14, Power 15, Matrix0…Matrix4_1 21–28, CDT 29; DI 54 word: 13–19 dự phòng `Reserved13…19` (khối module qua CPU bỏ 2026-12-14), DIN 20, DataR 27–49, BoardErr/LoopCnt/ModeEcho/BootId 50–53; mảng 64). Bảng đầy đủ: `Yeu cau gia thu.md` mục 11. CPUv1.1 là bản đồ duy nhất và là mặc định; CPUv1.0 đã gỡ hoàn toàn (2026-12-06, phần còn sót trong validator/test/tài liệu bỏ 2026-12-10); tên bản đồ khác bị báo lỗi khi nạp. DO và DI **độc lập**. Địa chỉ zero-based = chỉ số mảng. Tra địa chỉ bằng `cpu_map.write_index()`/`read_index()` (`decode_stm32` và simulator giải mã theo tên).
  - Mở COM thật ở chế độ Modbus RTU → `bench_connect(simulation=False)` (FC03, nhớ `BootId`) → `READY_REAL`. Bài đo cần mọi ánh xạ `verified` (`real_run_blockers()`) và `start(confirm_real=True)`. Không còn UART, trang Test Modbus (D02 hiện là bài đọc mô-đun đo RS485, khác D02 cũ). Bài dùng mô-đun đo cần mở **COM đo** (`connect_serial(meter_port=…)`). Thời gian chờ thật không chia `time_scale`.
  - PC chỉ nói chuyện với CPU: `Backend.check_cpu_slave()` từ chối mọi request stm32 tới slave khác `stm32_io.slave`; bo con chỉ điều khiển bằng thanh ghi CPU (`CpuMap.forwards` ghi CPU gửi tiếp tới bo nào).
  - Nguồn giữ qua các bài: `stm32_io.hold_registers` (Power); bài `power: establish` (P01, P02) bật và giữ, `power: require` (P03–P24) BLOCKED nếu `Backend.power_ready` sai. `bench_prepare(keep_hold)`/`bench_finish(full)`: an toàn tín hiệu (giữ Power) hoặc toàn bộ. Ngắt nguồn (`_finish_is_full`, phase `shutdown`, `Backend.power_off`, `request_disconnect`, `shutdown`) khi hết lượt tự động, Dừng, bài nguồn FAIL, nút Ngắt nguồn, ngắt kết nối, đóng app. Tạm dừng và bài bằng tay giữ nguồn.
  - Mỗi bài: FC03 → an toàn (toàn bộ, Mode=1 trước; hoặc an toàn tín hiệu giữ nguồn) → chuẩn bị → ghi diff DO từng bước (vừa nhả vừa đóng rơ-le thì ngắt trước, chờ `break_ms`, rồi đóng) → chờ → chọn kênh MUX (mỗi RLMUX một thanh ghi `mux_registers`, MUX khác về kênh 31) → FC03 → giải mã → so dung sai → an toàn. Không còn input `module` (CPU không đọc mô-đun, 2026-12-14). Mỗi lần đọc khi đo kiểm `BootId`, `ModeEcho` = 1 (KN-10). **PC chỉ làm việc với CPU: không xét `BoardErr`** (bo con do CPU quản lý, quyết định người dùng 2026-12-06); bài chạy được khi chỉ cắm CPU. Input `manual` hỏi người vận hành (bỏ trống = giá trị chuẩn có nhãn "mặc định, chưa đo"); `Manual(ask=False)` (A45 tần số) và `Meter(installed=False)` không đọc/không hỏi, lấy danh định (`Stm32IoMap.nominal_source`); `Adc(installed=False)` vẫn điều khiển + đọc CPU nhưng đánh giá bằng danh định (nguồn `adc-absent`, số đọc ở `read_value`), biên bản ghi "Không đo". Cột Chi tiết bảng kết quả: PASS/FAIL chỉ ghi "Trong/Ngoài giới hạn".
  - **Mô-đun đo RS485 của PC** (`hardware.meter_bus`, input `meter`/`meter_link`): cổng COM thứ hai do `Device.meter_connection` sở hữu (mô phỏng: `meter_line` → `MeterRtuBus`), FC03 một thanh ghi mỗi địa chỉ, đọc tuần tự sau các nhóm CPU (`bench_measure` op `meter`, `_meter_next`); bước `meter: {settle_ms, window_ms, reduce, rounds}`. Mô-đun không trả lời → ERROR. Vẫn đọc FC03 CPU để kiểm `BootId`/`ModeEcho`.
  - Ghi nhiều giai đoạn (`Stm32IoMap.phases`): ngắt trước đóng sau; `selectors` (rơ-le chọn chỉ đổi khi rơ-le đóng/cắt cắt: cắt → đổi chọn → đóng; chờ `selector_break_ms` nếu chỉ đổi cặp chọn, A45 500 ms, `Stm32IoMap.break_wait`); `dac_mux` (DAC qua một cây RLMUX, mỗi lúc một chân, về kênh nghỉ trước khi đổi; `null` để nhả); nguồn matrix có `enable` phải bật trước; matrix `layout` `out*8+in` hoặc `in*8+out`.
  - Ánh xạ A45 (chốt 2026-12-13, `docs/09_DAU_DAY_A45_v2.xlsx` + `docs/09_PHAN_BO_DAU_DAY_A45.md`): RLPW 11 rơ-le — DC +15/+27/−15/−10,24/+5 V bit 0–4, `ac_36v` (chọn) bits 5/7/9, `ac_on` (đóng/cắt) bits 6/8/10, `selectors=(('ac_36v','ac_on'),)`; RLMatrix 1 (ID 6) hàng = nguồn GND/PULSE/V5, cột = XP1 12,13,15,23,43,44 (`in*8+out`); RLMatrix 2 (ID 7) đất cho 40/41/42 (phần V); DAC ±3 V qua RLMUX 1 `MUX` (`dac_mux`, 7 chân); RLMUX 2 `MUX2`: MUX1 → `ADC0_val` (10 chân), MUX2 → `ADC1_val` (3 chân); xung = `DataO4 0xA710` (`pulse_10khz`), 5 V = `DOUT` bit 5 (`out6_5v`); 16 mô-đun đo RS485 115200 8N1 FC03 thanh ghi 14 ×0,01 (dải ≤ 300; > 300 → ×0,1, không phụ thuộc loại AC/DC), địa chỉ 21–23/31–33/41–45/51–55; D01 + D02. Không HMI (người dùng bỏ HMI trong firmware CPU), không `hmi_forced_bits`. Toàn bộ `verified` theo quyết định người dùng.
  - Runner không bao giờ ghi DataO1/DataO2 (encoder tự xóa), DataO3, CDT/DataT, index 0 (`bench_writable` của bản đồ).
  - ACK chỉ là biên nhận, không xác nhận đầu ra. Lỗi giữa chừng → ERROR, ảnh DO thành "chưa biết", không tự ghi lại.
  - Tín hiệu `unsupported` trong `stm32_io` làm bài BLOCKED trước khi gửi gì.
  - **Trang Kiểm tra kênh** (`Backend.check_*`, `src/ui/widgets/channel_check.py`, `src/common/calibration.py`): đặt đầu ra theo tên, đọc một kênh ADC/mô-đun (kể cả `installed=False`), mã thô (`raw` trong kết quả `bench_completed`), gợi ý scale/offset (không tự sửa `hardware.py`). Đi qua chính `Device.bench_prepare/apply/measure/finish` với `operation='check_*'` (ModeEcho kiểm cho `check_read`); vào/ra/rời trang/ngắt kết nối/đóng app ghi an toàn toàn bộ; `check_active` chặn `can_start` và ghi chẩn đoán. Mạch thật chỉ cho ánh xạ `verified`.
  - **Chạy từng bước** (`step_mode`/`step_run`, phase `step_hold` sau `_evaluate_step`, `step_next`/`step_remeasure`, thanh từng bước trong trang Kiểm tra `MainWindow._update_step_bar`, không có bỏ qua chờ; chỉ chế độ Bằng tay `step_allowed`, Tự động/Tự kiểm tra chạy hết lượt): giữ đầu ra sau mỗi bước đã đánh giá; đo lại chuyển số đo cũ sang `superseded`.
  - **Đèn Sẵn sàng / Quan sát tín hiệu**: `Backend.self_test_passed` (phiên SELF PASS, xóa khi ngắt kết nối) → `SignalModel.overrides` làm ô `ready` sáng. Khung Quan sát tín hiệu vẽ dạng sóng khai báo `Monitor` (`hardware.py` `monitors`, `src/common/monitor.py`), không phải số đo; `after` = bài `power: establish` (hiện khi ở `power_established`) hoặc `self_test`; chưa đạt → 0 V; có tín hiệu thì trôi theo thời gian (`SignalMonitor._animate`, 50 ms). A45: AC ba pha 36/22 V sau P01, xung 10 kHz 50 % sau tự kiểm tra.
  - Simulator trả số đo theo kích thích đọc ngược từ DO đã ghi (`mock.yaml` `stm32_cases`), không theo mã bài.
  - Đo chỉ đọc FC03 khi đã qua `stm32_io.di_update_ms + mux_settle_ms` kể từ ACK ghi cuối (MCU cần ~2 vòng lặp để DI phản ánh lệnh).
- Cấu hình thứ hai bắt buộc kiểm hồi quy khi sửa lõi: giá thử nhiệt `SECOND_*`/`alternative_profile()` trong `tests/test_bench.py` (thư mục giá thử tạm, cùng bộ chạy bài STM32).

## Hiện trạng cần nhớ
- Phần mềm PC đã sửa theo `Yeu cau gia thu.md` (2026-11-25). Firmware `CPUv1.1 For DK_QDT` đã được người dùng nạp và giao tiếp được với PC (2026-12-06); chưa chạy bài trên mạch thật, bo con chưa đổi `SLAVE_ADDRESS`. A45 từ 2026-12-13 đọc áp/dòng bằng mô-đun RS485 của PC (CPU không đọc mô-đun; firmware đã bỏ `Module_update`/`MODULE_PLACEHOLDER`, DI 13–19 dự phòng, 2026-12-14). Chưa đấu dây theo bảng mới; người dùng sẽ: bỏ HMI + tắt `USE_*` trong firmware CPU, đặt địa chỉ mô-đun, hàn lại bo CPU phần ADC/DAC (phương án 2026-12-16: firmware giữ đơn vị 0.01 V, H khớp mạch; DAC G = 3 ±4.35 V; docs/08 mục 7.4–7.5) rồi hiệu chuẩn scale/offset, chỉnh `di_update_ms`/`break_ms` (1500) theo `LoopCnt`. Hệ số mô-đun ×0,01, dấu nguồn âm, TS2 1,37 A cho 5 nguồn là tạm. `production_ready=false`.
- A45: `verified` toàn bộ theo quyết định người dùng. Giá thử khác: chỉ đổi `verified` sau khi đo kiểm thật. Không tự đổi giao thức/địa chỉ/baudrate, không tự điền dung sai để có PASS.
- Tài liệu (mỗi nội dung chỉ ở một nơi; gốc repo chỉ có README/AGENTS/CLAUDE/PROGRESS):
  - `docs/README.md`: mục lục, quy ước đặt tên (`NN_TEN.md` theo thứ tự đọc; `nguon/` giữ nguyên; `bao_cao/YYYY-MM-DD_TEN.md`). Mỗi file dài có `## Mục lục` ở đầu, cập nhật khi đổi tiêu đề.
  - `01_KIEN_TRUC_PHAN_MEM.md`: tầng, khởi động, máy trạng thái, "muốn sửa X thì vào đâu" (cập nhật khi đổi tên/luồng hàm).
  - `02_GIAO_THUC_MODBUS.md`: hợp đồng Modbus PC ↔ CPU (khung, hai mảng, mã hóa, quy tắc giao dịch, CRC).
  - `03_LUONG_MODBUS_TRONG_CODE.md`: hàm gửi/nhận, bộ chạy bài, COM ảo, log/debug, tùy biến khung, kiểm thử.
  - `04_FIRMWARE_VA_PHAN_CUNG.md`: firmware CPU/bo con (mục 1–8, 11), đề xuất sửa firmware (mục 9), bảng đi dây A45 (mục 10).
  - `05_VAN_HANH_GIAO_DIEN.md`: thanh kết nối, bảng thanh ghi, nguồn giữ, điều kiện chạy mạch thật.
  - `06_CAU_HINH_PROFILE.md`: schema.
  - `07_CHUYEN_GIA_THU_MOI.md`: quy trình chuyển giá thử; người dùng muốn tài liệu này được bổ sung dần mỗi khi profile/adapter/tiêu chí thay đổi.
  - `08_DIEU_KHIEN_BO_CON.md`: đối chiếu sơ đồ Altium (`D:\01_Projects\2026_DT_Chinh\Altium`) ↔ firmware; PC ghi word nào → CPU chuyển tới bo con nào → rơ-le → chân giắc. Chung cho mọi giá thử, không ghi phân bổ riêng.
  - `09_PHAN_BO_DAU_DAY_A45.md`: phân bổ đấu dây A45 (tín hiệu → bo → chân giắc → word). Đã chốt và cài 2026-12-13; bản gốc chi tiết là `09_DAU_DAY_A45_v2.xlsx` (Dau_day, Mo_dun, Bai_do, Van_de). Excel sửa bằng python base (qt_env không có openpyxl).
  - Mã nguồn firmware (ngoài repo): `D:\01_Projects\2026_DT_Chinh\PM_STM32\` → `CPUv1.1 For DK_QDT` (đã sửa theo bản đồ gom nhóm 2026-11-25, khôi phục từ backup 2026-12-06; CPUv1.0 không dùng nữa), `RLMatrixv1.0`, `RLMUXv1.0`, `RLPWv1.0` (bo con chỉ đổi `SLAVE_ADDRESS`). Bản cũ tham khảo: `D:\project\2026_DT_Chinh\ref\ref_AHung\A34_Phao37\Program\`.
  - `Yeu cau gia thu.md` (gốc repo): yêu cầu phần mềm do người dùng hoàn thiện, bản đồ thanh ghi CPU (mục 11); căn cứ để sửa phần mềm. Tài liệu nguồn giữ nguyên nội dung: `docs/nguon/BAI_KIEM_TRA_1101K.md` (24 bài đo thật).
- Giao diện bàn giao: không hiện chữ giữ chỗ ("mặc định, chưa đo", "chưa gắn", "demo", "chưa chốt"…; người dùng 2026-12-14). Dấu vết giá trị danh định chỉ lưu trong file phiên. Tín hiệu `unsupported` không có ô; không còn khung đồ thị demo trong trang Kiểm tra (docs/05 mục 7). Số thập phân dùng dấu chấm cả hiển thị và nhập (2026-12-15).
- **Biên bản / Lịch sử / In / Tổng quan** (2026-12-15, docs/05 mục 9): `src/report.py` (nội dung thuần từ phiên), `report_xlsx.py` (mẫu `Saves/Blt_inf_A4.xlsx`, openpyxl trong `qt_env`), `report_pdf.py` (QPdfWriter, tự chia trang bảng; in PDF qua QPdfDocument → QPrinter); nút Lưu lại kết quả → hộp Thông tin biên bản → Excel (+PDF); lượt mô phỏng ghi "KẾT QUẢ MÔ PHỎNG", tự kiểm tra không có biên bản, giá trị danh định in như số đo không ghi chú. Thông tin cố định ở Cài đặt (QSettings `report`). Lịch sử/Tổng quan chỉ hiện lượt đã bấm Lưu lại kết quả (`saved_at`, `storage.is_saved`); xóa từng lượt/toàn bộ kèm file Excel/PDF. Đầu cửa sổ một dòng `APP_TITLE` (`config.py`).
- Style Qt Widgets: `assets/styles/common.qss` nạp ở cấp `QApplication` qua `src/common/styles.py`; QSS trang chỉ ghi đè phần riêng, chọn bằng `objectName`/dynamic property.


## Multi-Agent Orchestration

Use the multi-agent-orchestrator skill (`.claude/skills/multi-agent-orchestrator`)
for programming tasks and also for non-code tasks (documentation, review,
analysis, research). Delegate only when it clearly saves effort; otherwise
Claude does the task directly and says briefly why.

Responsibilities:
- Claude is the primary orchestrator.
- SIMPLE tasks: Antigravity.
- MODERATE tasks: Codex.
- COMPLEX or CRITICAL tasks: Claude.
- Select models based on complexity and budget.
- Check token budget before delegation.
- Review and verify worker results.
- Follow existing AGENTS.md rules.
- Use PROGRESS.md as the sole progress journal.
- Do not automatically commit or push.
- Ask before high-risk or hardware operations.

Avoid unnecessary agent calls.
Prefer quality, consistency, and token efficiency.