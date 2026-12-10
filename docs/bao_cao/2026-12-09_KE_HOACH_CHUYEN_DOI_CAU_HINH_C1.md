# Kế hoạch thay thế cấu hình JSON sang mô hình `hardware.py` + `tests.yaml`

> **Ngày lập:** 2026-12-09 · **Trạng thái:** Đã thực hiện 2026-12-10 (cấu hình hiện hành: `benches/<gia_thu>/`, schema ở `docs/06_CAU_HINH_PROFILE.md`; chỗ làm khác kế hoạch ghi trong `PROGRESS.md` mục Lịch sử 2026-12-10). Nội dung dưới đây giữ nguyên như lúc lập.
> **Mục tiêu:** **Bỏ hoàn toàn bộ 4 file JSON cũ** (~3.500 dòng), thay thế thống nhất bằng mô hình cấu hình mới gồm **Phần cứng/mạch bằng Python thuần (`hardware.py`)** + **Bài kiểm tra & giới hạn đo bằng YAML gọn (`tests.yaml`)**. Giữ nguyên 100% phần lõi điều hành (`Backend`, `Device`, `Protocol`, `Communication`, `Storage`, `UI/QML`).

---

## Mục lục
1. [Tư tưởng kiến trúc & Lợi ích](#1-tư-tưởng-kiến-trúc--lợi-ích)
2. [Cấu trúc thư mục & Đặt tên file theo đúng chức năng](#2-cấu-trúc-thư-mục--đặt-tên-file-theo-đúng-chức-năng)
3. [Thiết kế chi tiết các module mới](#3-thiết-kế-chi-tiết-các-module-mới)
   - [3.1. Đặc tả phần cứng (`src/common/hardware_spec.py` & `benches/a45/hardware.py`)](#31-đặc-tả-phần-cứng-srccommonhardware_specpy--benchesa45hardwarepy)
   - [3.2. Kịch bản bài kiểm tra (`benches/a45/tests.yaml`)](#32-kịch-bản-bài-kiểm-tra-benchesa45testsyaml)
   - [3.3. Bộ nạp & kiểm tra tập trung (`src/common/profiles.py`)](#33-bộ-nạp--kiểm-tra-tập-trung-srccommonprofilespy)
4. [Lộ trình thực hiện chi tiết từ đầu đến cuối (6 Pha)](#4-lộ-trình-thực-hiện-chi-tiết-từ-đầu-đến-cuối-6-pha)
5. [Quy trình tạo giá thử / thiết bị mới sau khi chuyển đổi](#5-quy-trình-tạo-giá-thử--thiết-bị-mới-sau-khi-chuyển-đổi)
6. [Rủi ro, nguyên tắc an toàn & điểm cần kiểm soát](#6-rủi-ro-nguyên-tắc-an-toàn--điểm-cần-kiểm-soát)

---

## 1. Tư tưởng kiến trúc & Lợi ích

### Vấn đề của mô hình 4 file JSON cũ
- Bộ cấu hình A45 hiện tại dài ~3.500 dòng chia rải rác ở 4 file (`system.json`, `1101k.json`, `hardware.json`, `mock.json`).
- Thêm 1 tín hiệu hoặc 1 bài đo mới phải đồng bộ ID thủ công qua 3–4 file.
- JSON không có comment nên phải tạo nhiều khóa `*_note`, lặp lại dày đặc giá trị mặc định (`stale_ms`, `decimals`, `capability`, `preparation`, `cleanup`...).
- Khi chuyển sang **giá thử cho thiết bị mới**, thực tế phần mạch con, số lượng bo, công thức quy đổi hoặc firmware CPU cũng thay đổi — cố nhồi toàn bộ đặc tả mạch vào JSON làm phình to validator mà không tránh được việc sửa code.

### Kiến trúc thống nhất mới (không duy trì song song JSON cũ)
Tách cấu hình của mỗi giá thử thành **2 phần đúng theo bản chất thay đổi**, biên dịch trực tiếp về đối tượng `Profile` chuẩn trong `src/common/profiles.py`:

```text
┌─────────────────────────────────────────────────────────────────────────┐
│  benches/a45/hardware.py  (Python thuần · dataclass)                    │
│  • Mô tả mạch: CPU map, Slave ID, RLPW, RLMatrix, RLMUX, DAC, ADC, ... │
│  • Tự sinh luôn danh mục tín hiệu (label, unit, group) cho UI/QML      │
│  • Sửa khi chuyển giá thử mới / thay đổi bo con / đổi đi dây           │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │
┌───────────────────────────────┴─────────────────────────────────────────┐
│  benches/a45/tests.yaml   (YAML gọn + giá trị mặc định)                 │
│  • Mô tả bài đo, các bước, kích thích, thời gian chờ, giới hạn đo       │
│  • Hỗ trợ comment #, cực ngắn gọn                                       │
│  • Sửa thường xuyên khi chỉnh dung sai, thời gian ổn định, thêm/bớt bài │
└───────────────────────────────┬─────────────────────────────────────────┘
                                ▼
             src/common/profiles.py (load_profile + validate_profile)
                                │
                                ▼
              Đối tượng Profile chuẩn (src/common/testing.py)
                                │
                                ▼
     Backend ─► Device ─► Protocol (Stm32IoMap) ─► SerialConnection ─► UI/QML
                   (GIỮ NGUYÊN 100% — KHÔNG PHẢI SỬA LÕI)
```

### Hiệu quả đạt được
| Hạng mục | Trước (4 file JSON) | Sau (Mô hình mới) |
| --- | --- | --- |
| Tổng số dòng cấu hình A45 | ~3.500 dòng | ~400–500 dòng (~150 dòng `.py` + ~250 dòng `.yaml`) |
| Số chuẩn cấu hình phải bảo trì | JSON phức tạp + di sản A45 v1 | **1 chuẩn duy nhất** (`hardware.py` + `tests.yaml`) |
| Số file sửa khi thêm 1 bài đo | 2–4 file | **1 file duy nhất** (`tests.yaml`) |
| Số file sửa khi thêm 1 chân đo | 3 file (`system`, `hardware`, `1101k`) | **1 chỗ trong `hardware.py`** + dùng ngay ở `tests.yaml` |
| Tác động tới `Backend` / `Device` / `UI` | — | **0 dòng sửa đổi** |

---

## 2. Cấu trúc thư mục & Đặt tên file theo đúng chức năng

Toàn bộ tên file được đặt trực tiếp theo đúng nhiệm vụ của nó, không đẻ thêm lớp trung gian thừa:

```text
PM_GUI/
├── main.py                         # Khởi chạy: python main.py [--profile benches/a45]
├── requirements.txt                # Bổ sung: PyYAML
├── benches/                        # Thư mục chứa cấu hình từng giá thử (thay thế configs/)
│   ├── __init__.py
│   └── a45/
│       ├── __init__.py
│       ├── hardware.py             # Đặc tả phần cứng giá thử A45 + danh mục tín hiệu hiển thị
│       ├── tests.yaml              # Quy trình tự kiểm tra (D01) + 24 bài kiểm tra (P01–P24) + sequences
│       └── mock.yaml               # Dữ liệu đáp ứng mô phỏng cho Stm32Simulator (tùy chọn)
└── src/
    └── common/
        ├── hardware_spec.py        # [MỚI] Dataclass đặc tả phần cứng (BenchHardware, PowerRelay, MatrixBoard, AdcInput...)
        ├── profiles.py             # [CẬP NHẬT] Thay loader JSON cũ bằng loader nạp hardware.py + tests.yaml + mock.yaml
        ├── testing.py              # Cập nhật DEFAULT_PROFILE = Path("benches/a45")
        └── ...                     # Toàn bộ backend.py, device.py, protocol.py, ui/ giữ nguyên
```

*(Thư mục `configs/a45/*.json` cũ sẽ được **xóa hẳn** ở Pha 5 sau khi hoàn tất kiểm thử đối chiếu 100% và đã có bản sao lưu ZIP trong `.backup/`.)*

---

## 3. Thiết kế chi tiết các module mới

### 3.1. Đặc tả phần cứng (`src/common/hardware_spec.py` & `benches/a45/hardware.py`)

#### Các dataclass trong `src/common/hardware_spec.py`
Thiết kế gọn, bất biến (`@dataclass(frozen=True)`), có giá trị mặc định hợp lý:

- `DacConfig(register="DAC_val", scale=-0.00155, offset=0.0, min_v=-1.5, max_v=1.5, count_min=-1000, count_max=1000, status="verified")`
- `PowerRelay(bits, label, register="Power", group="Lệnh nguồn", status="verified")`
- `MatrixBoard(id, regs, inputs, outputs, size=(8, 4), status="verified")` — tự sinh luôn các tín hiệu yêu cầu (`set_40`, `set_41`...) vào danh mục `signals` với `group="Giá trị yêu cầu"`, `unit="V"`, `source="derived"`.
- `AdcInput(register, mux, bank=0, label="", unit="V", group="Đáp ứng khối", scale=0.01, offset=0.0, signed=True, mux_register="MUX", decimals=3, stale_ms=1000, status="verified")`
- `ModuleInput(register, valid_bit, counter, settle_ms, label="", unit="", group="Nguồn", scale=0.01, offset=0.0, signed=True, mux_register=None, mux=None, mux_bank=0, decimals=2, stale_ms=1000, status="verified")`
- `ManualInput(prompt, label="", unit="Hz", group="Nguồn", decimals=2, status="verified")`
- `LinkInput(label="Truyền thông CPU", group="Tự kiểm tra giá thử", status="verified")`
- `BenchHardware(...)`: gom toàn bộ cấu hình giá thử (`id`, `name`, `subtitle`, `cpu_map`, `slave`, `baudrate`, `di_update_ms`, `break_ms`, `mux_settle_ms`, `hold_registers`, `session`, `safe_state`, `hmi_forced_bits`, `interlocks`, `sources`, `dac`, `power_relays`, `matrix_boards`, `inputs`).

#### Hàm biên dịch `BenchHardware.to_profile_dicts()`
Sinh ra 2 dict `system_dict` và `hardware_dict` **khớp 100% hợp đồng** của `Stm32IoMap` và `SignalModel`:
1. Tự gom toàn bộ `inputs` + `power_relays` + các chân `outputs` của `matrix_boards` thành mảng `system["signals"]` (loại bỏ hoàn toàn việc khai báo trùng ở `system.json`).
2. Tự tạo `hardware["stm32_io"]` đầy đủ các khóa `slave`, `mux_registers`, `mux_layout`, `safe_state`, `session`, `dac`, `sources`, `matrix_boards`, `outputs`, `inputs`...
3. Giữ nguyên trạng thái `status="verified" | "assumed" | "unsupported"` trên từng kênh/bo để cổng an toàn chạy mạch thật (`Backend.real_run_blockers` / `stm32_unverified`) hoạt động y hệt cũ.

---

### 3.2. Kịch bản bài kiểm tra (`benches/a45/tests.yaml`)

File `tests.yaml` chỉ tập trung vào **quy trình & giới hạn đo** của đối tượng, bỏ toàn bộ trường lặp nhờ mục `defaults`:

```yaml
schema_version: 1
target:
  id: 1101k-10
  name: Khối 1101K-10

defaults:
  power: require
  preparation: none
  cleanup: safe_state
  wait_ms: 250
  capability: stimulate_measure
  independence: mock_only

sequences:
  none: {}
  safe_state: {}
  power_off: { ac_22v: 0, dc_27v: 0, dc_15v_pos: 0, dc_15v_neg: 0 }
  section_v: { set_4: 27, set_40: 0, set_41: 0, set_42: 0 }

diagnostics:
  - id: D01
    name: Truyền thông CPU (FC03 + ghi có ACK)
    group: Tự kiểm tra giá thử · cơ bản
    source: Tự kiểm tra cơ bản
    power: null
    steps:
      - id: S01
        title: Ghi Mode/trạng thái an toàn (ACK) rồi đọc FC03
        capability: diagnose
        check: [[diag_link, 1, 0]]

tests:
  - id: P01
    name: Nguồn AC ba pha và dòng tiêu thụ
    group: I · Nguồn và truyền cảm quá tải
    source: Tham số 1
    power: establish
    stop_on_fail: true
    preparation: power_off
    steps:
      - id: S01
        title: Đóng 3 rơ-le ~36 V / 1000 Hz (pha A/B/C); đo dòng khởi động sau 1 s
        set: { ac_36v: 1 }
        wait_ms: 1000
        check: [[ac_current, 3.0, 0.2]]
      - id: S02
        title: Giữ ~36 V cho đủ 2 phút
        capability: stimulate
        wait_ms: 119000
      - id: S03
        title: Nhả 36 V, đóng ~22 V (giữ cho các bài sau); đo áp, tần số và dòng
        set: { ac_36v: 0, ac_22v: 1 }
        check:
          - [ac_A, 22, 2]
          - [hz_A, 1000, 50]
          - [ac_B, 22, 2]
          - [hz_B, 1000, 50]
          - [ac_C, 22, 2]
          - [hz_C, 1000, 50]
          - [ac_current, 1.7, 0.2]

  - id: P04
    name: Tín hiệu quá tải kênh I
    group: I · Nguồn và truyền cảm quá tải
    source: Tham số 4
    steps:
      - id: S01
        title: Kích thích +0,02 V
        set: { set_40: 0.02 }
        check: [[xp1_37, 0.19, 0.05]]
      - id: S02
        title: Kích thích +0,5 V
        set: { set_40: 0.5 }
        check: [[xp1_37, 0.35, 0.05]]

  - id: P20
    name: Ngắt K1 khi có ОТКЛ ΩI, không CX4
    group: V · Panel 1101K.19-4
    source: Tham số 20
    preparation: section_v
    steps:
      - id: S01
        title: Cấp mức 0 tại 15XP1; đo 50XP1
        set: { set_15: 0 }
        check:
          - { signal: xp1_50, nominal: 8.5, tol: 0.2, abs: true }
```

#### Quy tắc chuẩn hóa tự động khi nạp `tests.yaml`
1. **Đơn vị (`unit`)**: Tự động lấy từ định nghĩa tín hiệu trong `hardware.py` — loại bỏ lỗi lệch đơn vị.
2. **Viết gọn `set`**: `{ set_40: 0.02 }` tự bung thành `[{"signal": "set_40", "value": 0.02}]`.
3. **Viết gọn `check`**:
   - Dạng list `[xp1_37, 0.19, 0.05]` → `{"signal": "xp1_37", "nominal": 0.19, "tolerance": 0.05, "unit": <tự lấy>}`.
   - Dạng dict `{ signal: xp1_50, nominal: 8.5, tol: 0.2, abs: true }` → tự gán `"absolute": True`.
4. **Dùng `yaml.safe_load()`**: đảm bảo `tests.yaml` chỉ là dữ liệu tĩnh an toàn.

---

### 3.3. Bộ nạp & kiểm tra tập trung (`src/common/profiles.py`)

Thay thế hoàn toàn hàm đọc 4 file JSON cũ trong `src/common/profiles.py` bằng bộ nạp duy nhất cho mô hình mới:

1. `load_profile(path=DEFAULT_PROFILE)` nhận đường dẫn thư mục giá thử (ví dụ `benches/a45`):
   - Kiểm tra tồn tại `hardware.py` và `tests.yaml` trong thư mục đó.
   - Nạp `HARDWARE: BenchHardware` từ `hardware.py` và gọi `HARDWARE.to_profile_dicts()`.
   - Đọc `tests.yaml` bằng `yaml.safe_load()`, chuẩn hóa `defaults`, `sequences`, `diagnostics`, `tests`.
   - Đọc `mock.yaml` nếu có (không có thì dùng fixtures rỗng cho chế độ chạy mạch thật).
   - Tạo `Profile(system_dict, target_dict, hardware_dict, fixtures_dict, path)` và chạy qua `validate_profile(profile)`.
2. Gọn hóa `validate_profile()` trong `src/common/profiles.py`:
   - Giữ toàn bộ kiểm tra an toàn phần cứng (trùng bit, khóa chéo `interlocks`, phụ thuộc không vòng, giới hạn kênh MUX < 32, dải DAC, kiểm tra mô phỏng encode toàn bộ bài đo).
   - Gỡ bỏ ràng buộc bắt buộc khai báo `registers` / `wire_signals` của giao thức A45 v1 cũ cho các profile `stm32`.

---

## 4. Lộ trình thực hiện chi tiết từ đầu đến cuối (6 Pha)

### Pha 0 — Sao lưu & Chuẩn bị môi trường
1. **Sao lưu toàn bộ project** (gồm `.git`, code, `configs/`, `assets/`, `docs/`, `tests/`, trừ `.backup/`) thành file ZIP trong `.backup/`:
   `PM_GUI_YYYY-MM-DD_HH-mm-ss_UTC+07_before-replace-json-config.zip`, kiểm tra CRC toàn vẹn và ghi vào `PROGRESS.md`.
2. **Chạy `pytest` trong Conda `qt_env`** xác nhận mốc xanh ban đầu và trích xuất snapshot đối chiếu (danh sách khung Modbus RTU TX/RX của D01 + P01–P24 từ bản JSON hiện tại để kiểm tra ở Pha 4).
3. **Cài đặt `PyYAML`** vào Conda `qt_env` (`pip install pyyaml`) và cập nhật `requirements.txt`.

> **Tiêu chí xong Pha 0:** Backup ZIP hợp lệ, `pytest` xanh 100%, `import yaml` chạy được trong `qt_env`.

---

### Pha 1 — Xây dựng `src/common/hardware_spec.py`
1. Tạo `src/common/hardware_spec.py` với đầy đủ các dataclass (`BenchHardware`, `DacConfig`, `PowerRelay`, `MatrixBoard`, `AdcInput`, `ModuleInput`, `ManualInput`, `LinkInput`).
2. Cài đặt `BenchHardware.to_profile_dicts()` sinh đúng `system_dict` và `hardware_dict` khớp hợp đồng `Stm32IoMap` / `SignalModel`.

> **Tiêu chí xong Pha 1:** Unit test xác nhận `BenchHardware.to_profile_dicts()` biên dịch sạch sang `Stm32IoMap`.

---

### Pha 2 — Viết bộ cấu hình mới cho A45 (`benches/a45/`)
1. Tạo `benches/a45/hardware.py`: chuyển đầy đủ thông số phần cứng A45 (Slave 11, CPUv1.1, RLPW 5 nguồn, RLMatrix 1–4 với 13 chân `set_*`, RLMUX 1–2, DAC PA4, 13 chân ADC, 5 kênh module đo, 3 kênh tần số nhập tay, `diag_link`).
2. Tạo `benches/a45/tests.yaml`: chuyển đầy đủ `D01` và 24 bài `P01 – P24` cùng 4 `sequences` (`none`, `safe_state`, `power_off`, `section_v`).
3. Tạo `benches/a45/mock.yaml`: chuyển `stm32_timing` và `stm32_cases` từ `mock.json` sang YAML gọn.

> **Tiêu chí xong Pha 2:** Đủ toàn bộ 40 tín hiệu, D01 và 24 bài đo, cấu trúc rõ ràng, không sót bất kỳ tham số hay dung sai nào.

---

### Pha 3 — Thay thế bộ nạp trong `src/common/profiles.py` & cập nhật `DEFAULT_PROFILE`
1. Viết lại `load_profile()` trong `src/common/profiles.py` đọc trực tiếp từ thư mục giá thử (`hardware.py` + `tests.yaml` + `mock.yaml`), bỏ hẳn nhánh đọc 4 file JSON cũ.
2. Cập nhật `DEFAULT_PROFILE` trong `src/common/testing.py` trỏ tới `benches/a45`.
3. Cập nhật `main.py` mô tả tham số `--profile` (nhận đường dẫn thư mục giá thử, mặc định `benches/a45`).

> **Tiêu chí xong Pha 3:** `load_profile()` nạp `benches/a45` thành công và vượt qua toàn bộ `validate_profile()`.

---

### Pha 4 — Kiểm thử đối chiếu 100% & Cập nhật bộ `tests/`
1. **Đối chiếu khung Modbus RTU**: so sánh từng khung byte TX/RX + CRC16 của `D01` và `P01 → P24` sinh ra từ `benches/a45` với snapshot đã lưu ở Pha 0 (và báo cáo `2026-12-08_QUY_TRINH_VA_KHUNG_MODBUS_BAI_KIEM_TRA_A45.md`) — **bắt buộc khớp 100% từng byte**.
2. **Cập nhật bộ test trong `tests/`**:
   - Chuyển `alternative_profile` trong `tests/test_bench.py` và các test đang đọc `configs/a45/*.json` sang mô hình mới (`BenchHardware` + `tests.yaml`).
   - Bổ sung test riêng cho `hardware_spec.py` và bộ nạp YAML (kiểm tra lỗi cú pháp YAML, thiếu trường, trùng bit, lệch tên tín hiệu).
3. Chạy toàn bộ `pytest` và kiểm thử giao diện trực tiếp bằng `python main.py` (chạy đủ 3 chế độ `Tự kiểm tra`, `Bằng tay`, `Tự động` P01–P24, nhập tay tần số, `Tạm dừng`, `Dừng`, `Ngắt nguồn`, hộp thoại *Hai mảng STM32*).

> **Tiêu chí xong Pha 4:** Khớp 100% khung Modbus RTU; toàn bộ `pytest` xanh 100%; ứng dụng chạy mượt trên giao diện thật.

---

### Pha 5 — Gỡ bỏ hoàn toàn cấu hình JSON cũ & dọn dẹp
1. Kiểm tra toàn bộ mã nguồn (`src/`, `tests/`, `main.py`) đảm bảo không còn nơi nào tham chiếu tới `configs/a45/*.json`.
2. **Xóa thư mục `configs/`** (đã có bản sao lưu nguyên vẹn trong `.backup/` từ Pha 0).
3. Chạy lại `pytest` và `python main.py` một lần nữa sau khi xóa để chắc chắn không còn phụ thuộc sót.

> **Tiêu chí xong Pha 5:** Không còn file JSON cấu hình cũ, `pytest` và `main.py` chạy sạch hoàn toàn.

---

### Pha 6 — Cập nhật tài liệu dự án
1. Cập nhật `docs/06_CAU_HINH_PROFILE.md`: tài liệu tham chiếu chuẩn cho `hardware.py` (`hardware_spec.py`) và `tests.yaml`.
2. Cập nhật `docs/07_CHUYEN_GIA_THU_MOI.md`: hướng dẫn từng bước tạo giá thử mới trong `benches/<gia_thu>/`.
3. Cập nhật `AGENTS.md`, `README.md` (chỗ nhắc đường dẫn `configs/<gia_thu>/system.json`) và ghi tóm tắt kết quả + mốc backup vào `PROGRESS.md`.

---

## 5. Quy trình tạo giá thử / thiết bị mới sau khi chuyển đổi

Khi cần xây dựng phần mềm cho một **giá thử / khối thiết bị mới** (ví dụ `benches/b50/`):

1. **Copy thư mục mẫu**: nhân bản `benches/a45/` thành `benches/b50/`.
2. **Chỉnh phần cứng (`benches/b50/hardware.py`)**:
   - Đổi `name`, `slave`, `cpu_map` (nếu firmware CPU mới có thanh ghi khác thì khai báo `CpuMap` mới trong `src/common/stm32.py`).
   - Sửa `power_relays`, `matrix_boards`, `inputs` theo sơ đồ đi dây mới; giữ `status="assumed"` cho mọi ánh xạ chưa đo kiểm thực tế.
3. **Viết bài kiểm tra (`benches/b50/tests.yaml`)**:
   - Khai báo `sequences` và danh sách `tests` theo bảng tham số thiết bị mới.
4. **Chạy thử ngay không cần sửa UI/Backend**:
   ```powershell
   conda activate qt_env
   python main.py --profile benches/b50
   ```
5. *(Chỉ khi thiết bị mới có loại bo/giao thức hoàn toàn mới chưa có trong `Stm32IoMap`)*: bổ sung thêm dataclass tương ứng ở `src/common/hardware_spec.py` và logic điều khiển ở `src/protocol.py` / `src/device.py`.

---

## 6. Rủi ro, nguyên tắc an toàn & điểm cần kiểm soát

1. **Giữ nguyên 100% cổng an toàn chạy mạch thật**:
   - `Backend.real_run_blockers()` (`stm32_unverified`) và hộp thoại xác nhận chạy mạch thật không thay đổi. Mọi ánh xạ ở giá thử mới mặc định là `"assumed"`, chỉ đổi sang `"verified"` sau khi đã đo kiểm thực tế.
2. **Không làm mất cài đặt & lịch sử phiên cũ**:
   - Giữ nguyên `SETTINGS_ORGANIZATION = "A54"` trong `src/common/config.py` và định dạng lưu phiên trong `src/storage.py`.
3. **Bắt lỗi cú pháp YAML rõ ràng**:
   - Luôn dùng `yaml.safe_load()`, bắt `yaml.YAMLError` và báo rõ file + số dòng trên `QMessageBox.critical` nếu gõ nhầm thụt lề trong `tests.yaml`.
4. **Giữ bài test cấu hình thứ hai (`alternative_profile`)**:
   - Chuyển `alternative_profile` trong `tests/test_bench.py` sang định dạng mới để tiếp tục đảm bảo UI và `Backend` không bị gắn cứng vào A45.
5. **Sao lưu bắt buộc trước khi thay thế**:
   - Vì bỏ hẳn `configs/` và loader JSON cũ là thay đổi lớn, bắt buộc tạo và kiểm tra toàn vẹn bản backup ZIP trong `.backup/` ở **Pha 0** trước khi sửa bất kỳ dòng code nào.
