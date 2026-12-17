"""Read-only signal model shared by QML and Widgets."""
import time

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt

from src.common.testing import Sample

QUALITY_TEXT = {"valid": "Hiện thời", "unknown": "Chưa biết", "stale": "Hết hạn", "error": "Lỗi"}
VERDICT_COLOR = {"PASS": "#3ee6a0", "FAIL": "#ff6b81", "Chưa đánh giá": "#f2c26b", "ACK": "#8ab4ff"}
LIVE_COLOR = "#38dcf0"
IDLE_COLOR = "#5f758a"


JUDGED = ("PASS", "FAIL", "Chưa đánh giá", "ERROR")


def limit_text(nominal, tolerance, unit):
    """"22 ± 2.2 V" (the reference value of one check)."""
    if nominal is None:
        return ""
    if tolerance is None:
        return f"{nominal:g} {unit}".rstrip()
    return f"{nominal:g} ± {tolerance:g} {unit}".rstrip()


class SignalModel(QAbstractListModel):
    """One row per profile signal; cards show only what the operator needs
    (user 2026-12-14): before a measurement the name and the reference value
    of the selected/running test (``nominals``); once measured the value with
    its verdict (PASS/FAIL) and the reference it was judged against.
    A live, valid sample shows its value without a verdict.
    """
    fields = ("signalId", "label", "group", "kind", "display", "unit", "quality", "stateColor", "highlight",
              "cardVisible", "sourceLabel", "pinned", "subtitle", "verdict", "live", "recorded")

    def __init__(self, definitions, parent=None, pinned=()):
        super().__init__(parent)
        self.definitions = definitions
        self.samples = {}
        self.history = {}
        self.related = set()
        self.filter_group = "Tất cả"
        self.only_related = False
        self.pinned = set(pinned)
        self.hidden = set()  # Signals never shown (hardware cannot provide them).
        self.nominals = {}  # {signal: "22 ± 2.2 V"} of the selected/running test (MainWindow).
        # {status signal: value} held by the backend between samples (e.g. "ready"
        # after a PASSed self-test): shown with its state colour when no live sample.
        self.overrides = {}

    def roleNames(self):
        return {Qt.UserRole + n + 1: name.encode() for n, name in enumerate(self.fields)}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.definitions)

    @staticmethod
    def _format(item, value):
        if item["kind"] == "number":
            return f"{value:.{item['decimals']}f}", {}
        state = item["states"].get(str(int(value)), {})
        return state.get("label", str(value)), state

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.definitions):
            return None
        item = self.definitions[index.row()]
        sample = self.samples.get(item["id"], Sample())
        quality = sample.quality
        if quality == "valid" and (time.monotonic() - sample.timestamp) * 1000 > item["stale_ms"]:
            quality = "stale"
        live = quality == "valid"
        override = None if live else self.overrides.get(item["id"])
        record = None if live or override is not None else self.history.get(item["id"])
        quality_text = QUALITY_TEXT.get(quality, quality)
        verdict = ""
        subtitle = self.nominals.get(item["id"], "")
        if live:
            display, state = self._format(item, sample.value)
            color = state.get("color", LIVE_COLOR)
        elif override is not None:
            display, state = self._format(item, override)
            color = state.get("color", VERDICT_COLOR["PASS"])
        elif record is not None:
            display, state = self._format(item, record["value"])
            status = record["status"]
            color = VERDICT_COLOR.get(status, state.get("color", LIVE_COLOR))
            if status in JUDGED:
                verdict = status
                subtitle = limit_text(record.get("nominal"), record.get("tolerance"), item["unit"]) or subtitle
        else:
            display, color = "—", IDLE_COLOR
        if subtitle:
            subtitle = "Chuẩn " + subtitle
        source = {"derived": "Yêu cầu", "confirmed": "Xác nhận",
                  "measured": "Đo · thiết bị" if sample.source in ("device", "stm32") else "Đo · mô phỏng"}[item["source"]]
        listed = ((self.filter_group == "Tất cả" or item["group"] == self.filter_group)
                  and (not self.only_related or item["id"] in self.related))
        visible = item["id"] not in self.hidden and (item["id"] in self.pinned or listed)
        values = (item["id"], item["label"], item["group"], item["kind"], display, item["unit"], quality_text,
                  color, item["id"] in self.related, visible, source, item["id"] in self.pinned,
                  subtitle, verdict, live or override is not None, record is not None)
        return values[role - Qt.UserRole - 1] if Qt.UserRole < role <= Qt.UserRole + len(values) else None

    def refresh(self, samples, related=None, nominals=None):
        self.samples = samples
        if related is not None:
            self.related = related
        if nominals is not None:
            self.nominals = nominals
        if self.definitions:
            self.dataChanged.emit(self.index(0), self.index(len(self.definitions) - 1), list(self.roleNames()))
