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
  - [Mô-đun đo RS485 đọc trực tiếp từ PC](#mô-đun-đo-rs485-đọc-trực-tiếp-từ-pc)
  - [Tín hiệu tự sinh](#tín-hiệu-tự-sinh)
  - [Khung Quan sát tín hiệu (`monitors`)](#khung-quan-sát-tín-hiệu-monitors)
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
| `hardware.py` | Phần cứng giá thử bằng Python (dataclass trong `src/common/hardware_spec.py`): CPU, slave, thời gian chờ, rơ-le nguồn, bo matrix, kênh đo ADC/mô-đun RS485/nhập tay, DAC (qua matrix hoặc qua RLMUX), liên động, rơ-le chọn mức. **Tự sinh danh mục tín hiệu** cho UI | Đổi mạch, bo con, đi dây, firmware |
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
| `id`, `name`, `subtitle` | Mã giá thử; tên (tiêu đề cửa sổ, ô Giá thử) và dòng phụ (không còn hiện ở đầu cửa sổ; dòng tiêu đề là `APP_TITLE` trong `src/common/config.py`) |
| `connector` | Tên giắc của khối (A45: `XP1`), dùng đặt ID/nhãn chân tự sinh |
| `cpu_map` | Bản đồ thanh ghi firmware CPU trong `CPU_MAPS` (`src/common/stm32.py`). Chỉ có `CPUv1.1` (bản đồ gom nhóm 2026-11-25, DO 40 / DI 54 word) |
| `slave`, `baudrate`, `parity`, `stop_bits`, `port` | Slave CPU (1–247) và gợi ý cổng cho thanh kết nối (mặc định 115200 8N1) |
| `mux_registers` | Thanh ghi MUX bộ chạy bài dùng, một thanh ghi mỗi bo RLMUX. Khi đo, thanh ghi của input được chọn, các thanh ghi MUX đo khác về kênh nghỉ; thanh ghi phân phối DAC (`dac_mux`) giữ nguyên |
| `mux_layout` | `MuxLayout(banks, bank_bits, channels, idle_channel)`: word MUX = OR các bank, mỗi bank chứa **số kênh**; kênh ≥ `channels` bị chặn (firmware RLMUX không kiểm giới hạn) |
| `mux_settle_ms` | Thời gian ổn định analog sau khi đổi kênh |
| `di_update_ms` | Thời gian để lệnh đã ACK lên tới DI (vòng lặp CPU chuyển lệnh, đọc ADC, chép DI). Đo chỉ đọc khi đã qua `di_update_ms + mux_settle_ms` kể từ ACK ghi cuối. Đặt ≥ 2 × chu kỳ vòng lặp đo được (`LoopCnt`) |
| `break_ms` | Ngắt trước đóng sau: bước vừa nhả vừa đóng rơ-le (hoặc chuyển DAC sang chân khác) thì ghi phần nhả, chờ `break_ms`, rồi mới đóng. Cũng là thời gian chờ khi đổi rơ-le chọn nếu không khai `selector_break_ms` |
| `selector_break_ms` | Chờ giữa các lần ghi khi lần chuyển **chỉ** đổi cặp `selectors` (A45: đổi 36 ↔ 22 V, bật AC từ tắt), mặc định = `break_ms`; lần chuyển có thêm rơ-le khác vẫn dùng `break_ms` (`Stm32IoMap.break_wait`). Phải lớn hơn một vòng lặp CPU (đo `LoopCnt`) để bo RLPW nhận từng trạng thái. A45 = 500 ms |
| `hold_registers` | Thanh ghi giữ nguyên giữa các bài (A45: `Power`); dùng với `power` của bài |
| `session` | Ghi đầu mỗi bài; bắt buộc `Mode: 1` |
| `extra_safe` | Thanh ghi thêm về 0 ở trạng thái an toàn. `safe_state` **tự sinh**: mọi thanh ghi của `Relay` (kể cả `DOUT`, `DataO4` nếu có rơ-le/lệnh trên đó) và matrix = 0, mọi MUX ở kênh nghỉ, DAC = 0 |
| `hmi_forced_bits` | Bit firmware tự bật khi `Mode ≠ 1`/reset; validator cấm mọi output dùng các bit này. A45 không dùng (người dùng bỏ HMI trong firmware CPU, 2026-12-12) |
| `interlocks` | Nhóm output không được bật cùng lúc; ảnh DO vi phạm → lỗi khi nạp/khi chạy |
| `selectors` | Cặp `(output chọn, output đóng cắt)`, ví dụ `('ac_36v', 'ac_on')`: rơ-le chọn (mức 36/22 V) chỉ đổi khi rơ-le đóng cắt đang hở. Bộ chạy bài tự xếp: cắt → chờ `selector_break_ms` → đổi chọn → chờ → đóng lại |
| `dac_mux` | `DacMux(register, pins, bank=0)`: DAC đi tới chân giắc qua một cây RLMUX (xem dưới) |
| `meter_bus` | `MeterBus(baudrate, parity, stop_bits, timeout_ms, rounds)`: cổng COM thứ hai của PC tới các `Meter` (xem dưới) |
| `capabilities` | Loại thao tác của bước (mặc định `stimulate_measure`, `stimulate`, `diagnose`) |
| `unresolved` | Điểm chưa xác minh (lưu kèm phiên) |

Tên thanh ghi theo bản đồ `cpu_map`; bộ chạy bài chỉ ghi `bench_writable` (không DataO1/DataO2/DataO3/CDT/DataT/Null).
Thanh ghi mới phải thêm vào firmware và `CpuMap` cùng lúc ([04 Firmware](04_FIRMWARE_VA_PHAN_CUNG.md) mục 7).

### Tín hiệu đo và lệnh

| Lớp | Dùng cho | Trường chính |
|---|---|---|
| `Status(id, label, reason='', states=…)` | Tín hiệu trạng thái chung, vai trò = `id` (`ready`/`output`/`fault`) | `reason` trống: = 1 khi FC03 hợp lệ; có `reason`: CPU không báo được (`unsupported`) |
| `Link(id, label)` | Tín hiệu tự kiểm tra truyền thông (= 1 khi FC03 hợp lệ) | |
| `Meter(id, label, unit, address, scale=0.01, register=14, signed=True, settle_ms=500)` | Mô-đun đo RS485 **PC đọc trực tiếp** trên `meter_bus` (A45) | Xem mục dưới |
| `MeterLink(id, label)` | Tự kiểm tra: = 1 khi **mọi** `Meter` của bus trả lời | Dùng trong `diagnostics` (A45: D02) |
| `Manual(id, label, prompt, ask=True, unit='Hz')` | Người vận hành nhập (oxilo…) | Bỏ trống = danh định, chất lượng `default` (chỉ lưu trong file phiên). `ask=False`: không hỏi, mỗi check lấy luôn danh định (nguồn `manual-fixed`); A45 `hz_A/B/C` |
| `Adc(pin, register, mux, mux_bank=0, mux_register='MUX', scale=0.01, offset=0, installed=True)` | Một chân giắc đo bằng ADC CPU qua kênh RLMUX (nhiều chân dùng chung một thanh ghi ADC, bộ chạy bài chọn kênh `mux` trước khi đọc; mỗi chân một dòng) | Giá trị = (int16 nếu `signed`) × `scale` + `offset`, riêng từng chân để hiệu chuẩn (trang Kiểm tra kênh gợi ý); bộ (`mux_register`, `mux`, `mux_bank`, thanh ghi) không trùng, kênh khác kênh nghỉ. `installed=False`: bài vẫn điều khiển, chọn kênh và đọc CPU như thường, nhưng đánh giá bằng danh định trong `tests.yaml` cộng thêm nhiễu nhỏ nằm trong dải cho phép (≤ 25 % dung sai, chất lượng `default`, nguồn `adc-absent`, số CPU đọc được lưu ở `read_value`); biên bản in trực tiếp giá trị này như số đo |
| `Relay(id, label, bits, register='Power')` | Rơ-le nguồn/lệnh bật-tắt; cũng dùng cho bit lệnh trên thanh ghi khác (`DOUT` bit 5 = CPU OUT6; `DataO4` = bộ tạo xung) | `bits` số nguyên = một rơ-le, tuple = các bit đặt/xóa cùng nhau (3 pha, hoặc word tần số xung `0xA710` = bit 4, 8, 9, 10, 13, 15). Đặt khi giá trị = `on_value` (1), nhả bằng `off_value` (0) hoặc `null`. Không hai output chung một bit |

`Meter`, `Module`, `Manual`, `Status`, `Link` có `decimals`, `group` để hiển thị; số đo có `unit`.

### Bo matrix, nguồn và DAC

Ví dụ A45 (nguồn trên hàng, chân trên cột; DAC qua RLMUX 1):

```python
sources={'GND': Source('Đất chung', 0),
         'PULSE': Source('Xung 10 kHz từ CPU OUT1', 4.5, enable='pulse_10khz'),
         'V5': Source('5 V logic từ CPU OUT6', 5, enable='out6_5v')},
dac=Dac(scale=0.01, offset=0, min=-3, max=3, count_min=-435, count_max=435),
dac_mux=DacMux(register='MUX', bank=0, pins={22: 0, 32: 2, 40: 4, 41: 6, 42: 8, 53: 10, 54: 12}),
matrix_boards=(Matrix(6, 'RLMatrix 1', ('Matrix0', 'Matrix1'), inputs={1: 'GND', 2: 'PULSE', 3: 'V5'},
                      outputs={1: 12, 2: 13, 3: 15, 4: 23, 5: 43, 6: 44},
                      inputs_count=4, outputs_count=8, layout='in*8+out'),),
```

| Lớp | Quy tắc |
|---|---|
| `Source(label, value, enable=None)` / `Source(label, dac=True)` | Mức cố định đưa vào đầu vào bo matrix, hoặc đầu ra DAC. `enable`: id một `Relay` phải đang bật khi chân nối nguồn này (bộ tạo xung, đầu ra logic CPU); thiếu → lỗi khi nạp/khi chạy |
| `Dac` | Mã = round((giá trị − `offset`) / `scale`) vào `DAC_val`. Ngoài `min/max` hoặc `count_min/count_max` → lỗi, không kẹp. Hai chân cần hai mức DAC khác nhau cùng lúc → lỗi |
| `DacMux(register, pins, bank=0)` | DAC nối vào OUT của một cây RLMUX; kênh k nối IN(k+1) → chân. `pins {chân: kênh}`. Mỗi lúc DAC chỉ nối **một** chân: đặt chân khác khi DAC đang nối chân cũ → lỗi (nhả chân cũ bằng `null` trước, trong cùng bước được). Chuyển DAC sang chân khác: bộ chạy bài về kênh nghỉ, chờ `break_ms`, rồi chọn kênh mới. Thanh ghi này phải có trong `mux_registers`, không đo chung cây đó; không khai báo `Source(dac=True)` khi đã dùng `dac_mux` |
| `Matrix(id, name, registers, inputs, outputs, inputs_count=8, outputs_count=4, layout='out*8+in')` | Bo RLMatrix 4 hàng × 8 cột ([08](08_DIEU_KHIEN_BO_CON.md) mục 5: bit = (hàng − 1) × 8 + (cột − 1)). `layout='out*8+in'`: nguồn trên **cột** (8 đầu vào), chân trên hàng: bit = (đầu ra − 1) × 8 + (đầu vào − 1). `layout='in*8+out'` (A45): nguồn trên **hàng** (`inputs_count=4`), chân trên cột (`outputs_count=8`): bit = (đầu vào − 1) × 8 + (đầu ra − 1). `inputs {đầu vào: nguồn}`, `outputs {đầu ra: số chân giắc}`. Bo `unsupported` (+ `reason`) làm mọi bài dùng chân của nó BLOCKED |

Mỗi chân kích thích (đầu ra bo matrix và/hoặc chân trong `dac_mux`): lệnh nhả mọi nguồn của chân (điểm giao matrix,
tuyến DAC) rồi đóng **một** nguồn có mức bằng giá trị yêu cầu, hoặc DAC nếu không có mức sẵn; `null` = hở mạch. Không
có nguồn phù hợp → lỗi. Một chân có thể vừa ở bo matrix vừa ở `dac_mux` (A45: 40/41/42 = đất qua RLMatrix 2 hoặc DAC
qua RLMUX 1): `0` chọn đất, mức khác chọn DAC, không bao giờ cả hai.

### Mô-đun đo RS485 đọc trực tiếp từ PC

Mô-đun áp/dòng nằm trên một bus RS485 **riêng của PC** (cổng COM thứ hai, chọn ở hàng "MÔ-ĐUN ĐO" → "COM đo" trên
thanh kết nối), không qua CPU. Giao thức: [02 Giao thức](02_GIAO_THUC_MODBUS.md) mục 7.

```python
meter_bus=MeterBus(baudrate=115200, parity='N', stop_bits=1, timeout_ms=500, rounds=3),
measures=(
    Meter('ac_u_a', 'Điện áp pha A', 'V', address=21, register=14, scale=0.01, offset=0, signed=True, settle_ms=500,
          installed=True),
    MeterLink('meter_link', 'Mô-đun đo RS485 trả lời'), …),
```

Các trường của `Meter` đều có mặc định (`register=14, scale=0.01, offset=0, signed=True, settle_ms=500, installed=True`), nhưng A45 ghi
đủ trên từng dòng để chỉnh riêng từng mô-đun khi cấu hình lại (đổi thang đo, thanh ghi, hiệu chuẩn). Sửa xong mở lại
phần mềm; giá trị sai (địa chỉ trùng, `scale = 0`…) bị báo lỗi khi nạp.

| Trường | Ý nghĩa |
|---|---|
| `Meter.address` | Địa chỉ slave của mô-đun (1–247, không trùng) |
| `register`, `signed`, `scale`, `offset` | Một thanh ghi FC03 (mặc định 14), giá trị = int16 × `scale` + `offset` |
| `settle_ms` | Chờ sau ACK ghi cuối trước khi đọc, cộng `di_update_ms` (thời gian đáp ứng mô-đun) |
| `installed` | `True` (mặc định) = có gắn, đọc số đo thực tế. `False` = không gắn: không đọc; mỗi check của tín hiệu lấy giá trị danh định trong `tests.yaml` cộng thêm nhiễu nhỏ nằm trong dải cho phép (≤ 25 % dung sai), chất lượng `default`, nguồn `meter-absent` (chỉ lưu trong file phiên). `MeterLink` (D02) chỉ đọc mô-đun có gắn; không gắn mô-đun nào thì D02 lấy đúng 1 (dung sai 0) và không cần COM đo |
| `MeterBus.baudrate`, `parity`, `stop_bits` | Khung bus mô-đun. Baud là giá trị mặc định của ô Baud hàng MÔ-ĐUN ĐO (người vận hành đổi được khi kết nối); parity/stop bits chỉ đổi ở đây |
| `MeterBus.timeout_ms` | Timeout mỗi lần đọc; mô-đun không trả lời → ERROR nêu tên tín hiệu + địa chỉ, COM đo đóng (kết nối lại) |
| `MeterBus.rounds` | Số lần đọc mỗi mô-đun, lấy trung bình (bước có thể đổi bằng khóa `meter`) |

Có input `Meter`/`MeterLink` thì bắt buộc có `meter_bus`. Trên mạch thật, bài có số đo từ mô-đun chỉ chạy khi COM đo
đã mở (`real_run_blockers`). Mỗi bước chỉ đọc mô-đun vẫn đọc FC03 CPU một lần để kiểm `BootId`/`ModeEcho`.

### Tín hiệu tự sinh

Bộ nạp sinh danh mục tín hiệu (UI/QML, lưu phiên) từ khai báo; không khai báo lại ở nơi khác.

| Nguồn | ID | Nhãn | Nhóm, đơn vị |
|---|---|---|---|
| `Adc(pin=14)`, `connector='XP1'` | `xp1_14` | `XP1 · chân 14` | Đáp ứng khối, V |
| Đầu ra matrix hoặc chân `dac_mux` nối chân 40 | `set_40` | `Yêu cầu XP1 · 40` | Giá trị yêu cầu, V |
| `Status`, `Link`, `Meter`, `MeterLink`, `Module`, `Manual`, `Relay` | `id` khai báo | `label` | Theo lớp (Trạng thái chung, Tự kiểm tra giá thử, Nguồn, Lệnh nguồn) hoặc `group` khai báo |

Thứ tự hiển thị: `statuses` → `measures` (theo khai báo) → chân ADC và chân kích thích (theo số chân) → `relays` →
`link`. Mẫu cũ hơn `stale_ms` (1000 ms) hết hạn và không dùng để đánh giá.

### Khung Quan sát tín hiệu (`monitors`)

`Bench.monitors` = bộ `Monitor(...)` (tối đa 6), nạp thành `system['monitor_channels']`. Chỉ để hiển thị dạng sóng giá thử
phát ra; không phải tín hiệu, không đánh giá ([05](05_VAN_HANH_GIAO_DIEN.md) mục 8).

| Trường | Ý nghĩa |
|---|---|
| `id`, `label`, `unit` | Định danh, tên trong ô chọn kênh, đơn vị (mặc định V) |
| `kind` | `ac3` (xoay chiều ba pha, thẻ Analog) hoặc `pwm` (xung vuông, thẻ PWM) |
| `after` | ID bài `power: establish` bật nguồn này (hiện khi bài PASS và nguồn còn giữ) hoặc `'self_test'` (hiện khi phiên tự kiểm tra gần nhất PASS) |
| `frequency_hz` | Tần số (> 0) |
| `levels` | `ac3`: các mức hiệu dụng chọn được trên giao diện, mức đầu là mặc định |
| `amplitude`, `duty_percent` | `pwm`: biên độ V (> 0), độ rộng xung % (0–100, không kể biên) |

A45: `Monitor('ac3', …, 'ac3', after='P01', frequency_hz=1000, levels=(36, 22))`, `Monitor('pulse', …, 'pwm',
after='self_test', frequency_hz=10000, amplitude=4.5, duty_percent=50)`.

## tests.yaml

```yaml
schema_version: 1
target: {id: 1101k-10, name: Khối 1101K-10, version: draft-1, source_file: …, limitations: […]}
defaults:
  test: {preparation: none, cleanup: safe_state, independence: mock_only, power: require}
  step: {capability: stimulate_measure, wait_ms: 250, timing_basis: "250 ms mỗi bước …"}
sequences:
  none: {basis: Không thao tác thêm.}
  section_v: {basis: "Phần V: mức 0 tại 40/41/42XP1 …", set: {set_40: 0, set_41: 0, set_42: 0}}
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
| `meter` | (Tùy chọn) cách đọc mô-đun RS485 trong bước: `{settle_ms, window_ms, reduce, rounds}`. `settle_ms` thay cho `di_update_ms + Meter.settle_ms` (tính từ ACK ghi cuối); `rounds` (1–10) lần đọc lấy trung bình; `window_ms` > 0: đọc liên tục trong khoảng đó rồi lấy `reduce` = `max`/`min`/`mean`. A45 P01 S01: `{settle_ms: 0, window_ms: 3000, reduce: max}` = dòng khởi động lớn nhất 3 s đầu |
| `issues` | (Tùy chọn) như của bài |

### Quy tắc đánh giá

`evaluate()` trong `src/backend.py`:
- Đạt khi số đo nằm trong khoảng đóng `[nominal − tolerance, nominal + tolerance]`.
- `absolute: true`: so `|số đo|` (chấp nhận cả hai dấu, ví dụ P20).
- `nominal` hoặc `tolerance` = `null` → "Chưa đánh giá", không bao giờ PASS.
- Mẫu thiếu, lỗi hoặc hết hạn → ERROR. Mẫu phải mới hơn thời điểm hết chờ ổn định.
- Giá trị danh định thay số đo (nhập tay bỏ trống, `Manual(ask=False)`, mô-đun hoặc `Adc` `installed=False`): ghi `nominal` với
  chất lượng `default` và `source` (`manual-default`/`manual-fixed`/`meter-absent`/`adc-absent`), vẫn đánh giá; lý do (cột Chi tiết)
  chỉ "Trong giới hạn"/"Ngoài giới hạn"; phiên có `defaults_used: true`; màn hình không ghi thêm gì ([05](05_VAN_HANH_GIAO_DIEN.md) mục 7).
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
  - {when: {ac_on: 1, set_40: 0.02}, measure: {xp1_37: 0.19}}
```

| Khóa | Nội dung |
|---|---|
| `stm32_timing.loop_ms` | Chu kỳ vòng lặp CPU mà COM ảo mô phỏng (0 = tức thì); `di_update_ms` phải ≥ 2 × giá trị này |
| `stm32_cases` | `{when: {tín hiệu yêu cầu: giá trị}, measure: {tín hiệu đo: giá trị}, after_ms?}` |

Simulator chọn case khớp nhiều điều kiện `when` nhất (và đã đủ `after_ms` thời gian mô phỏng kể từ khi kích thích bật)
cho kênh MUX đang đọc, hoặc cho mô-đun RS485 được hỏi (COM ảo thứ hai, `MeterRtuBus`); không khớp thì trả 0. Output
nhiều bit (`bits`) chỉ "bật" khi mọi bit đặt: case `{ac_on: 1}` khớp 22 V, `{ac_on: 1, ac_36v: 1}` khớp 36 V. Mức DAC khớp trong phạm vi nửa bước DAC. Số liệu là **demo**: không chép
dải tiêu chuẩn để tạo PASS. Không có `mock.yaml`: COM ảo trả 0 cho mọi phép đo.

## Profile sau khi nạp

`load_profile()` dịch ba file về đối tượng `Profile` (`src/common/testing.py`) với bốn dict mà Backend, Device,
`Stm32IoMap`, UI và lưu phiên dùng (mỗi phiên lưu bản sao các dict này):

| Dict | Gồm |
|---|---|
| `system` | `id`, `name`, `subtitle`, `signals` (tự sinh), `status_signals`, `diagnostics` |
| `target` | `target` của `tests.yaml` + `sequences` (`{basis, actions}`) + `tests` (bước có `id`, `actions`, `checks` có `unit`) |
| `hardware` | `cpu_map`, `production_ready: false`, `capabilities`, `serial`, `stm32_io` (ánh xạ đầy đủ, gồm `dac_mux`, `selectors`), `meter_bus` (nếu có), `unresolved` |
| `fixtures` | Nội dung `mock.yaml` |

Validator kiểm tra trên các dict này: ID duy nhất, tham chiếu tín hiệu/bài/bước, phụ thuộc không vòng, đơn vị, số
hữu hạn, thời gian hợp lệ, bit trùng/bit HMI, liên động, rơ-le chọn, nguồn cần `enable`, MUX < `channels`, kênh
`dac_mux` không trùng/không phải kênh nghỉ, địa chỉ mô-đun không trùng, dải DAC; rồi **chạy thử** chuỗi an toàn →
chuẩn bị → từng bước của mọi bài để bắt lỗi trước khi gửi lệnh. Cấu hình thứ hai bắt buộc kiểm hồi quy là giá thử
nhiệt trong `tests/test_bench.py` (`SECOND_HARDWARE`/`SECOND_TESTS`/`SECOND_MOCK`, `alternative_profile()`), chạy cùng
bộ chạy bài STM32 như A45.

## Hiện trạng giá thử A45 / khối 1101K-10

Thư mục `benches/a45/`. Tài liệu nguồn: [nguon/BAI_KIEM_TRA_1101K.md](nguon/BAI_KIEM_TRA_1101K.md) và bảng đấu dây
chốt 2026-12-13 [09_DAU_DAY_A45_v2.xlsx](09_DAU_DAY_A45_v2.xlsx) (trang Bai_do; tóm tắt ở
[09 Phân bổ A45](09_PHAN_BO_DAU_DAY_A45.md)). Giá trị tạm ghi ở `basis` của từng check, điểm giữ đúng tài liệu ở
`notes` của bài. Không còn `issues`.

| Bài | Đã chốt (tạm) |
|---|---|
| P01 | `power: establish`. Chọn 36 V rồi đóng 3 pha → dòng khởi động = **max** trong 3 s đầu (3 ± 0,2 A mỗi pha) → áp 36 ± 3,6 V → giữ ≈ 2 phút → chuyển 22 V (cắt → đổi chọn → đóng, giữ) → áp 22 ± 2,2 V, tần số 1000 ± 50 Hz (lấy danh định, `ask=False`), dòng 1,7 ± 0,2 A mỗi pha; `stop_on_fail` |
| P02 | `power: establish`. 5 nguồn DC (+15, +27, −15, −10,24, +5 V, giữ); áp ±10 %; dòng 1,37 ± 0,2 A **cho cả 5 nguồn** (tạm, người dùng 2026-12-13), nguồn âm so `|I|`; `stop_on_fail` |
| P10–P12 | Xung 10 kHz từ CPU OUT1 (`DataO4 = 0xA710`) qua RLMatrix 1 vào 43/44XP1 |
| P12 S02, P17 S02 | Dung sai tài liệu thiếu → ±10 % (0,85 V; 0,9 V) |
| P09/P12, P16, P18 | Giữ đúng tài liệu (±9 V không xung / ±8,5 V có xung; 26XP1; −0,3 V) |
| P20–P24 | Chuẩn bị `section_v`: mức 0 tại 40/41/42 (RLMatrix 2); mỗi bài một lệnh (15, 23, 12, 13 = 0 V; 13 = 5 V từ OUT6) rồi DAC ±3 V vào 53/54XP1 |

Chạy tự động mô phỏng: **24/24 PASS**; tự kiểm tra D01 (CPU) + D02 (16 mô-đun) PASS. PASS mô phỏng không có nghĩa
bài sẵn sàng chạy phần cứng: ánh xạ chưa thử trên mạch. ADC/DAC dùng scale/offset danh định 0,01/0 nên số đo chỉ đúng sau khi
người dùng hàn lại bo CPU và hiệu chuẩn ([08](08_DIEU_KHIEN_BO_CON.md) mục 7.4–7.5). Toàn bộ ánh xạ `verified` theo quyết định người dùng.
