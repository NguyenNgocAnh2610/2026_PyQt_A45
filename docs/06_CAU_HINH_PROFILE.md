# Cấu hình giá thử (tham chiếu `hardware.py`, `tests.yaml`, `mock.yaml`)

Tài liệu tham chiếu **duy nhất** cho cấu hình một giá thử. Quy trình từng bước khi
tạo giá thử mới: [07 Chuyển giá thử](07_CHUYEN_GIA_THU_MOI.md). Ý nghĩa thanh ghi
STM32: [02 Giao thức](02_GIAO_THUC_MODBUS.md).

## Mục lục

- [Tổng quan](#tổng-quan)
- [hardware.py](#hardwarepy)
  - [Bench](#bench)
  - [Tín hiệu đo và lệnh](#tín-hiệu-đo-và-lệnh)
  - [Bo matrix, nguồn và DAC](#bo-matrix-nguồn-và-dac)
  - [Tín hiệu tự sinh](#tín-hiệu-tự-sinh)
- [tests.yaml](#testsyaml)
  - [`target`, `defaults`, `sequences`](#target-defaults-sequences)
  - [Bài (`tests`, `diagnostics`)](#bài-tests-diagnostics)
  - [Bước (`steps`)](#bước-steps)
  - [Quy tắc đánh giá](#quy-tắc-đánh-giá)
- [mock.yaml](#mockyaml)
- [Profile sau khi nạp](#profile-sau-khi-nạp)
- [Hiện trạng giá thử A45 / khối 1101K-10](#hiện-trạng-giá-thử-a45--khối-1101k-10)

## Tổng quan

Mỗi giá thử là một thư mục `benches/<gia_thu>/`, chọn khi khởi động:

```powershell
conda run -n qt_env python main.py --profile benches/a45
```

Không có `--profile` thì dùng `DEFAULT_PROFILE` (`src/common/testing.py`, hiện là `benches/a45`).
Chỉ một giá thử mỗi lần chạy; chưa đổi giá thử khi đang chạy.

| File | Nội dung | Sửa khi |
|---|---|---|
| `hardware.py` | Phần cứng giá thử bằng Python (dataclass trong `src/common/hardware_spec.py`): CPU, slave, thời gian chờ, rơ-le nguồn, bo matrix, kênh đo ADC/module/nhập tay, DAC, liên động. **Tự sinh danh mục tín hiệu** cho UI | Đổi mạch, bo con, đi dây, firmware |
| `tests.yaml` | Bài tự kiểm tra, bài kiểm tra khối, bước, kích thích, thời gian chờ, dải cho phép, trình tự chuẩn bị/kết thúc | Thêm/bớt bài, chỉnh dung sai, thời gian chờ (thường xuyên) |
| `mock.yaml` | (Tùy chọn) đáp ứng mô phỏng cho COM ảo | Đổi dữ liệu demo |

Quy ước chung:
- `id` (tín hiệu, bài) dùng chữ Latin và **cố định** (khóa lưu dữ liệu); `label`/`name` tiếng Việt chỉ để hiển thị.
- `hardware.py` là mã Python: chỉ khai báo, không viết logic; được review như mã trong `src/`. Bộ nạp chạy file này,
  nên chỉ dùng thư mục giá thử tin cậy.
- `tests.yaml`, `mock.yaml` chỉ là dữ liệu: đọc bằng bộ nạp an toàn của PyYAML (không thực thi mã), **từ chối khóa lặp**
  và **khóa không hỗ trợ** (gõ nhầm `wait_sm` báo lỗi, không âm thầm lấy mặc định). Có `schema_version: 1`.
- `src/common/profiles.py` nạp và kiểm tra toàn bộ (`validate_profile`); lỗi báo kèm file/vị trí (lỗi cú pháp YAML
  có số dòng), ứng dụng không mở.

## hardware.py

File khai báo một biến `HARDWARE = Bench(...)`. Mọi lớp import từ `src.common.hardware_spec`.
Mỗi mục có `status`: `verified` (mặc định, theo quyết định người dùng 2026-12-10: người dùng tự kiểm khi gắn CPU và bo
con) / `assumed` (chưa đo kiểm) / `unsupported` (+ `reason`: bài dùng nó BLOCKED). Trên mạch thật, bài chỉ chạy khi
mọi mục nó dùng là `verified`. Với giá thử mới chưa kiểm phần cứng, ghi `status=ASSUMED` cho từng mục.

### Bench

| Trường | Ý nghĩa |
|---|---|
| `id`, `name`, `subtitle` | Mã giá thử; tên và dòng phụ trên màn hình chính |
| `connector` | Tên giắc của khối (A45: `XP1`), dùng đặt ID/nhãn chân tự sinh |
| `cpu_map` | Bản đồ thanh ghi firmware CPU trong `CPU_MAPS` (`src/common/stm32.py`). Chỉ có `CPUv1.1` (bản đồ gom nhóm 2026-11-25, DO 40 / DI 54 word) |
| `slave`, `baudrate`, `parity`, `stop_bits`, `port` | Slave CPU (1–247) và gợi ý cổng cho thanh kết nối (mặc định 115200 8N1) |
| `mux_registers` | Thanh ghi chọn kênh đo, một thanh ghi mỗi bo RLMUX. Khi đo, thanh ghi của input được chọn, các thanh ghi MUX khác về kênh nghỉ |
| `mux_layout` | `MuxLayout(banks, bank_bits, channels, idle_channel)`: word MUX = OR các bank, mỗi bank chứa **số kênh**; kênh ≥ `channels` bị chặn (firmware RLMUX không kiểm giới hạn) |
| `mux_settle_ms` | Thời gian ổn định analog sau khi đổi kênh |
| `di_update_ms` | Thời gian để lệnh đã ACK lên tới DI (vòng lặp CPU chuyển lệnh, đọc ADC, chép DI). Đo chỉ đọc khi đã qua `di_update_ms + mux_settle_ms` kể từ ACK ghi cuối. Đặt ≥ 2 × chu kỳ vòng lặp đo được (`LoopCnt`) |
| `break_ms` | Ngắt trước đóng sau: bước vừa nhả vừa đóng rơ-le thì ghi phần nhả, chờ `break_ms`, rồi mới đóng |
| `hold_registers` | Thanh ghi giữ nguyên giữa các bài (A45: `Power`); dùng với `power` của bài |
| `session` | Ghi đầu mỗi bài; bắt buộc `Mode: 1` |
| `extra_safe` | Thanh ghi thêm về 0 ở trạng thái an toàn (A45: `DOUT`). Phần còn lại của `safe_state` **tự sinh**: mọi thanh ghi rơ-le và matrix = 0, mọi MUX ở kênh nghỉ, DAC = 0 |
| `hmi_forced_bits` | Bit firmware tự bật khi `Mode ≠ 1`/reset; validator cấm mọi output dùng các bit này |
| `interlocks` | Nhóm output không được bật cùng lúc; ảnh DO vi phạm → lỗi khi nạp/khi chạy |
| `capabilities` | Loại thao tác của bước (mặc định `stimulate_measure`, `stimulate`, `diagnose`) |
| `unresolved` | Điểm chưa xác minh (lưu kèm phiên) |

Tên thanh ghi theo bản đồ `cpu_map`; bộ chạy bài chỉ ghi `bench_writable` (không DataO1/DataO2/DataO3/CDT/DataT/Null).
Thanh ghi mới phải thêm vào firmware và `CpuMap` cùng lúc ([04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 7).

### Tín hiệu đo và lệnh

| Lớp | Dùng cho | Trường chính |
|---|---|---|
| `Status(id, label, reason='', states=…)` | Tín hiệu trạng thái chung, vai trò = `id` (`ready`/`output`/`fault`) | `reason` trống: = 1 khi FC03 hợp lệ; có `reason`: CPU không báo được (`unsupported`) |
| `Link(id, label)` | Tín hiệu tự kiểm tra truyền thông (= 1 khi FC03 hợp lệ) | |
| `Module(id, label, unit, register, scale, valid_bit, counter, settle_ms, mux_register?, mux?)` | Đồng hồ ngoài do CPU đọc, đặt vào DI | Chỉ nhận số đo khi bộ đếm `counter` đã tăng ≥ 2 sau khi chọn kênh và qua `settle_ms`; bit `valid_bit` của `MeasValid` tắt hoặc bộ đếm không tăng trong `settle_ms` + 3 s → ERROR. `mux_*`: chọn pha cho một đồng hồ dùng chung |
| `Manual(id, label, prompt, unit='Hz')` | Người vận hành nhập (oxilo…) | Bỏ trống = danh định, kết quả ghi "mặc định, chưa đo" |
| `Adc(pin, register, mux, mux_bank=0, mux_register='MUX', scale=0.01)` | Chân giắc đo bằng ADC CPU qua kênh RLMUX | Giá trị = (int16 nếu `signed`) × `scale` + `offset`; bộ (`mux_register`, `mux`, `mux_bank`, thanh ghi) không trùng, kênh khác kênh nghỉ |
| `Relay(id, label, bits, register='Power')` | Rơ-le nguồn/lệnh bật-tắt | `bits` số nguyên = một rơ-le, tuple = các rơ-le đóng/nhả cùng nhau (3 pha). Đặt khi giá trị = `on_value` (1), nhả bằng `off_value` (0) hoặc `null`. Không hai output chung một bit |

`Module`, `Manual`, `Status`, `Link` có `decimals`, `group` để hiển thị; số đo có `unit`.

### Bo matrix, nguồn và DAC

```python
sources={'P3V': Source('+3 V từ nguồn ngoài', 3), 'GND': Source('Đất chung', 0),
         'DAC': Source('DAC PA4 qua tầng khuếch đại', dac=True)},
dac=Dac(scale=-0.00155, min=-1.5, max=1.5, count_min=-1000, count_max=1000),
matrix_boards=(Matrix(6, 'Matrix tín hiệu 1', ('Matrix0', 'Matrix1'),
                      inputs={1: 'P3V', 3: 'DAC', 4: 'GND'}, outputs={1: 40, 4: 22}),),
```

| Lớp | Quy tắc |
|---|---|
| `Source(label, value)` / `Source(label, dac=True)` | Mức cố định đưa vào đầu vào bo matrix, hoặc đầu ra DAC |
| `Dac` | Mã = round((giá trị − `offset`) / `scale`) vào `DAC_val`. Ngoài `min/max` hoặc `count_min/count_max` → lỗi, không kẹp. Hai chân cần hai mức DAC khác nhau cùng lúc → lỗi |
| `Matrix(id, name, registers, inputs, outputs)` | Bo RLMatrix 8 đầu vào × 4 đầu ra, rơ-le bit = (đầu ra − 1) × 8 + (đầu vào − 1) trên `registers`. `inputs {đầu vào: nguồn}`, `outputs {đầu ra: số chân giắc}`. Bo `unsupported` (+ `reason`) làm mọi bài dùng chân của nó BLOCKED |

Mỗi đầu ra bo matrix là một chân kích thích: lệnh nhả mọi điểm giao của chân rồi đóng **một** đầu vào có mức bằng giá
trị yêu cầu, hoặc đầu vào DAC nếu không có mức sẵn; `null` = hở mạch. Không có nguồn phù hợp → lỗi.

### Tín hiệu tự sinh

Bộ nạp sinh danh mục tín hiệu (UI/QML, lưu phiên) từ khai báo; không khai báo lại ở nơi khác.

| Nguồn | ID | Nhãn | Nhóm, đơn vị |
|---|---|---|---|
| `Adc(pin=14)`, `connector='XP1'` | `xp1_14` | `XP1 · chân 14` | Đáp ứng khối, V |
| Đầu ra matrix nối chân 40 | `set_40` | `Yêu cầu XP1 · 40` | Giá trị yêu cầu, V |
| `Status`, `Link`, `Module`, `Manual`, `Relay` | `id` khai báo | `label` | Theo lớp (Trạng thái chung, Tự kiểm tra giá thử, Nguồn, Lệnh nguồn) |

Thứ tự hiển thị: `statuses` → `measures` (theo khai báo) → chân ADC và chân kích thích (theo số chân) → `relays` →
`link`. Mẫu cũ hơn `stale_ms` (1000 ms) hết hạn và không dùng để đánh giá.

## tests.yaml

```yaml
schema_version: 1
target: {id: 1101k-10, name: Khối 1101K-10, version: draft-1, source_file: …, limitations: […]}
defaults:
  test: {preparation: none, cleanup: safe_state, independence: mock_only, power: require}
  step: {capability: stimulate_measure, wait_ms: 250, timing_basis: "250 ms mỗi bước …"}
sequences:
  none: {basis: Không thao tác thêm.}
  section_v: {basis: "Tài liệu mục V: …", set: {set_4: 27, set_40: 0}}
diagnostics:
  - id: D01
    …
tests:
  - id: P04
    name: Tín hiệu quá tải kênh I
    group: I · Nguồn và truyền cảm quá tải
    source: Tham số 4
    steps:
      - title: Kích thích +0,02 V
        set: {set_40: 0.02}
        check: [[xp1_37, 0.19, 0.05]]
```

Chuỗi có `: ` hoặc `#` phải đặt trong ngoặc kép; chuỗi trong `[…]`/`{…}` có dấu phẩy cũng vậy.
YAML coi `yes/no/on/off` là true/false: không dùng làm ID.

### `target`, `defaults`, `sequences`

| Khóa | Ý nghĩa |
|---|---|
| `target` | `id`, `name` (hiển thị), `version`, `source_file` (tài liệu gốc; nguyên văn ở `docs/nguon/`), `limitations` |
| `defaults.test` | Giá trị mặc định cho mọi bài trong `tests` (không áp cho `diagnostics`) |
| `defaults.step` | Giá trị mặc định cho mọi bước (`capability`, `wait_ms`, `timing_basis`) |
| `sequences` | Trình tự chuẩn bị/kết thúc dùng chung: `{basis, set}`. `basis` bắt buộc: căn cứ tài liệu, hoặc ghi rõ "GIẢ ĐỊNH". Cleanup luôn kết thúc bằng trạng thái an toàn |

### Bài (`tests`, `diagnostics`)

`diagnostics` là bài **tự kiểm tra giá thử** (không được trống), `tests` là bài kiểm tra khối.

| Khóa | Ý nghĩa |
|---|---|
| `id`, `name`, `group`, `source` | Mã bài cố định, tên, nhóm hiển thị, tham chiếu tài liệu. Số thứ tự `number` tự đánh theo thứ tự trong `tests` |
| `preparation`, `cleanup` | Tên trong `sequences` |
| `independence` | `mock_only` / `verified` / `unknown` (`unknown` + có bài FAIL trước → BLOCKED) |
| `dependencies` | (Tùy chọn) ID bài phải PASS trước trong phiên; không được vòng; chưa PASS → SKIPPED |
| `issues` | (Tùy chọn) điểm chưa chốt; có issue ở bài hoặc bước → **BLOCKED**, không gửi lệnh |
| `stop_on_fail` | (Tùy chọn) bài FAIL thì về an toàn rồi **dừng cả lượt** (bài nguồn P01/P02) |
| `power` | `establish`: bài bật nguồn và **giữ** sau khi PASS (A45: P01, P02); `require`: chỉ chạy khi mọi bài `establish` đã PASS và nguồn còn giữ, nếu không → BLOCKED. Bỏ trống: bài bắt đầu và kết thúc bằng an toàn toàn bộ (ngắt nguồn) |
| `notes` | (Tùy chọn) ghi chú, ví dụ điểm còn nghi vấn nhưng người dùng giữ đúng tài liệu |
| `steps` | Danh sách bước |

### Bước (`steps`)

Bước tự đánh số `S01`, `S02`… theo thứ tự (ID lưu trong kết quả).

| Khóa | Ý nghĩa |
|---|---|
| `title` | Mô tả bước |
| `set` | `{tín_hiệu: giá trị}` ghi theo thứ tự viết; cộng dồn qua các bước trong cùng bài. `null` = nhả tiếp điểm/hở chân; rơ-le có `off_value` thì `0` cũng là nhả |
| `check` | Danh sách phép đo. Viết gọn `[tín_hiệu, danh định, dung sai]` hoặc `[tín_hiệu, danh định, dung sai, "căn cứ"]`; đầy đủ `{signal, nominal, tolerance, absolute, basis}`. Đơn vị lấy từ tín hiệu. Chỉ bước `capability: stimulate` (giữ/chuyển trạng thái) được không có phép đo |
| `capability` | Phải có trong `capabilities` của `hardware.py` |
| `wait_ms`, `timing_basis` | Thời gian chờ ổn định trước khi đo và nguồn gốc của nó |
| `issues` | (Tùy chọn) như của bài |

### Quy tắc đánh giá

`evaluate()` trong `src/backend.py`:
- Đạt khi số đo nằm trong khoảng đóng `[nominal − tolerance, nominal + tolerance]`.
- `absolute: true`: so `|số đo|` (chấp nhận cả hai dấu, ví dụ P20).
- `nominal` hoặc `tolerance` = `null` → "Chưa đánh giá", không bao giờ PASS.
- Mẫu thiếu, lỗi hoặc hết hạn → ERROR. Mẫu phải mới hơn thời điểm hết chờ ổn định.
- Giá trị nhập tay bỏ trống: ghi `nominal` với chất lượng `default`, vẫn đánh giá nhưng lý do ghi "mặc định, chưa đo";
  phiên có `defaults_used: true`.
- `basis`: nguồn gốc dung sai/dấu, bắt buộc ghi khi giá trị do người dùng chỉ định tạm.
- Chỉ hỗ trợ dải đối xứng; dải lệch hay so sánh hai tín hiệu cần sửa mã.

Hệ số ×1/×10/×60 (Cài đặt) chỉ rút ngắn thời gian chờ trong mô phỏng và được lưu vào phiên; không đổi timeout giao
dịch, không áp cho COM thật.

## mock.yaml

```yaml
schema_version: 1
description: Phản hồi mô phỏng …
stm32_timing: {loop_ms: 50}
stm32_cases:
  - {when: {ac_22v: 1, set_40: 0.02}, measure: {xp1_37: 0.19}}
```

| Khóa | Nội dung |
|---|---|
| `stm32_timing.loop_ms` | Chu kỳ vòng lặp CPU mà COM ảo mô phỏng (0 = tức thì); `di_update_ms` phải ≥ 2 × giá trị này |
| `stm32_cases` | `{when: {tín hiệu yêu cầu: giá trị}, measure: {tín hiệu đo: giá trị}, after_ms?}` |

Simulator chọn case khớp nhiều điều kiện `when` nhất (và đã đủ `after_ms` thời gian mô phỏng kể từ khi kích thích bật)
cho kênh MUX đang đọc; không khớp thì trả 0. Mức DAC khớp trong phạm vi nửa bước DAC. Số liệu là **demo**: không chép
dải tiêu chuẩn để tạo PASS. Không có `mock.yaml`: COM ảo trả 0 cho mọi phép đo.

## Profile sau khi nạp

`load_profile()` dịch ba file về đối tượng `Profile` (`src/common/testing.py`) với bốn dict mà Backend, Device,
`Stm32IoMap`, UI và lưu phiên dùng (mỗi phiên lưu bản sao các dict này):

| Dict | Gồm |
|---|---|
| `system` | `id`, `name`, `subtitle`, `signals` (tự sinh), `status_signals`, `diagnostics` |
| `target` | `target` của `tests.yaml` + `sequences` (`{basis, actions}`) + `tests` (bước có `id`, `actions`, `checks` có `unit`) |
| `hardware` | `cpu_map`, `production_ready: false`, `capabilities`, `serial`, `stm32_io` (ánh xạ đầy đủ), `unresolved` |
| `fixtures` | Nội dung `mock.yaml` |

Validator kiểm tra trên các dict này: ID duy nhất, tham chiếu tín hiệu/bài/bước, phụ thuộc không vòng, đơn vị, số
hữu hạn, thời gian hợp lệ, bit trùng/bit HMI, liên động, MUX < `channels`, dải DAC; rồi **chạy thử** chuỗi an toàn →
chuẩn bị → từng bước của mọi bài để bắt lỗi trước khi gửi lệnh. Cấu hình thứ hai bắt buộc kiểm hồi quy là giá thử
nhiệt trong `tests/test_bench.py` (`SECOND_HARDWARE`/`SECOND_TESTS`/`SECOND_MOCK`, `alternative_profile()`), chạy cùng
bộ chạy bài STM32 như A45.

## Hiện trạng giá thử A45 / khối 1101K-10

Thư mục `benches/a45/`. Tài liệu nguồn: [nguon/BAI_KIEM_TRA_1101K.md](nguon/BAI_KIEM_TRA_1101K.md). Các điểm chưa
đủ đặc tả đã được người dùng chốt tạm ngày 2026-11-18; giá trị tạm ghi ở `basis` của từng check, điểm còn nghi vấn ở
`notes` của bài. Không còn `issues`.

| Bài | Đã chốt (tạm) |
|---|---|
| P01 | `power: establish`. 3 rơ-le 36 V → đo dòng sau 1 s → giữ đủ 2 phút → nhả 36 V, đóng 3 rơ-le 22 V (giữ). Áp từng pha qua RLMUX 2 + module áp AC, 22 ± 2 V; tần số nhập tay; `stop_on_fail` |
| P02 | `power: establish`. +27 V, +15 V, −15 V (giữ); dòng DC của nguồn +27 V; `stop_on_fail` |
| P10–P12 | Xung 10 kHz từ bo tạo xung có sẵn qua rơ-le |
| P12, P17 | Dung sai nhánh còn thiếu = ±0,2 V |
| P16, P18, P23 | Giữ đúng tài liệu (26XP1; −0,3 V; cấp 5 V vào 13XP1), còn nghi vấn |
| P20 | Kiểm trị tuyệt đối U(50XP1) = 8,5 ± 0,2 V (`absolute`) |
| P21 | Hai bước ±3 V tại 54XP1 → 49XP1 = ±8,5 V |
| P22–P24 | Dấu tạm: 50XP1 dương, 49XP1 âm |

Chạy tự động mô phỏng: **24/24 PASS** (bỏ trống tần số thì ghi "có giá trị mặc định chưa đo"). PASS mô phỏng không có
nghĩa bài sẵn sàng chạy phần cứng: ánh xạ (CPUv1.1 slave 11, 4 bo matrix, bảng phân bổ đi dây ở
[04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 10) và trình tự `sequences` chưa thử trên mạch. Tự kiểm tra: D01
truyền thông (ghi có ACK + FC03). Toàn bộ ánh xạ `verified` theo quyết định người dùng (2026-11-25).
