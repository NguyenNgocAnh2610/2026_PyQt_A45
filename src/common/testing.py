"""Shared, hardware-independent contracts for configured test benches."""
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

BENCHES_DIR = Path(__file__).resolve().parents[2] / "benches"
DEFAULT_PROFILE = BENCHES_DIR / "a45"  # Bench folder: hardware.py + tests.yaml (+ mock.yaml).
STALE_MS = 1000
TRANSACTION_TIMEOUT_MS = 1000
OPERATION_TIMEOUT_MS = 2500


class Mode(str, Enum):
    SELF = "Tự kiểm tra giá thử"
    MANUAL = "Kiểm tra bằng tay"
    AUTO = "Kiểm tra tự động"


class Result(str, Enum):
    PENDING = "Chưa chạy"
    RUNNING = "Đang chạy"
    PASS = "PASS"
    FAIL = "FAIL"
    ERROR = "ERROR"
    BLOCKED = "BLOCKED"
    SKIPPED = "SKIPPED"
    ABORTED = "ABORTED"


@dataclass(frozen=True)
class Sample:
    value: Any = None
    timestamp: float = 0.0
    quality: str = "unknown"
    source: str = ""


@dataclass(frozen=True)
class Profile:
    system: dict
    target: dict
    hardware: dict
    fixtures: dict
    path: Path

    @property
    def signals(self):
        return self.system["signals"]

    @property
    def tests(self):
        return self.target["tests"]

    @property
    def diagnostics(self):
        return self.system["diagnostics"]


SCENARIOS = {
    "normal": "Bình thường",
    "fail": "Một phép đo không đạt",
    "slow": "Phản hồi chậm",
    "timeout": "Timeout giao dịch",
    "disconnect": "Mất kết nối khi chạy",
    "stop_timeout": "Không xác nhận dừng",
}
READY_SIMULATION = "Sẵn sàng · MÔ PHỎNG"
# Real CPU answered FC03 on the open COM port.
READY_REAL = "Sẵn sàng · COM THẬT"
READY_STATES = (READY_SIMULATION, READY_REAL)
