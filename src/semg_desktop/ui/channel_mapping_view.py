"""通道与传感器 MAC 的对应关系编辑。"""

from __future__ import annotations

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..guard.model import muscle_by_channel
from . import theme as T

MAC_RE = re.compile(r"^(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$|^[0-9A-Fa-f]{12}$")


def mac_to_key(text: str, kind: str = "semg") -> str:
    compact = text.strip().replace(":", "").replace("-", "").upper()
    if not MAC_RE.fullmatch(text.strip()):
        raise ValueError(f"MAC 格式不正确：{text or '空'}")
    return f"{kind}@{compact.lower()}"


def key_to_mac(key: str) -> str:
    raw = key.split("@", 1)[-1].upper()
    return ":".join(raw[i:i + 2] for i in range(0, 12, 2)) if len(raw) == 12 else key


class ChannelMappingView(QWidget):
    mapping_applied = Signal(dict, str)

    def __init__(self, cfg, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self._editors: list[QLineEdit] = []
        self._rows_by_key: dict[str, dict] = {}
        self._applied: dict[str, int] = {}
        self._applied_imu = ""
        self._dirty = False

        hint = QLabel("每行固定一个显示通道。更换传感器时，把该通道的原 MAC 改成新 MAC 后应用；"
                      "交换两行 MAC 即可交换通道。IMU 单独绑定，不占用 sEMG 通道；留空表示自动选择。")
        hint.setWordWrap(True)
        hint.setObjectName("PageHint")
        self.lbl_state = QLabel("修改尚未应用")
        self.lbl_state.setObjectName("Muted")
        box = QGroupBox("通道与设备绑定")
        vl = QVBoxLayout(box)
        row_count = cfg.semg.channel_count + 1
        self.tbl = QTableWidget(row_count, 3)
        self.tbl.setHorizontalHeaderLabels(["通道 / 设备", "传感器 MAC", "数据状态"])
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tbl.setMinimumHeight(420)
        self.tbl.verticalHeader().setDefaultSectionSize(44)
        for row in range(row_count):
            self.tbl.setRowHeight(row, 44)
            if row < cfg.semg.channel_count:
                muscle = muscle_by_channel(row)
                label = QTableWidgetItem(f"CH{row + 1}" + (f" · {muscle.label}" if muscle else ""))
                if muscle:
                    label.setForeground(QColor(muscle.color))
            else:
                label = QTableWidgetItem("IMU · 大腿")
                label.setForeground(QColor(T.C["turf"]))
            label.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.tbl.setItem(row, 0, label)
            editor = QLineEdit()
            editor.setMinimumSize(220, 32)
            editor.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            editor.setPlaceholderText("例如 7C:DF:A1:A4:CF:01")
            editor.setAlignment(Qt.AlignCenter)
            editor.setFont(T.font(12, mono=True))
            editor.textChanged.connect(self._mark_dirty)
            self.tbl.setCellWidget(row, 1, editor)
            if row < cfg.semg.channel_count:
                self._editors.append(editor)
            else:
                self.imu_editor = editor
            status = QTableWidgetItem("等待数据")
            status.setTextAlignment(Qt.AlignCenter)
            self.tbl.setItem(row, 2, status)
        vl.addWidget(self.tbl)

        buttons = QHBoxLayout()
        self.btn_apply = QPushButton("应用映射")
        self.btn_apply.setObjectName("Primary")
        self.btn_apply.clicked.connect(self.apply_mapping)
        self.btn_reload = QPushButton("撤销修改")
        self.btn_reload.clicked.connect(self.reload_mapping)
        self.btn_up = QPushButton("上移交换")
        self.btn_up.clicked.connect(lambda: self._swap(-1))
        self.btn_down = QPushButton("下移交换")
        self.btn_down.clicked.connect(lambda: self._swap(1))
        for button in (self.btn_apply, self.btn_reload, self.btn_up, self.btn_down):
            buttons.addWidget(button)
        buttons.addStretch(1)
        vl.addLayout(buttons)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.addWidget(hint)
        root.addWidget(self.lbl_state)
        root.addWidget(box, 1)
        self.set_mapping({})

    def set_mapping(self, mapping: dict[str, int], imu_mac: str = "") -> None:
        self._applied = {k: v for k, v in mapping.items()
                         if k.startswith("semg@") and v < self.cfg.semg.channel_count}
        self._applied_imu = imu_mac if imu_mac.startswith("imu@") else ""
        self.reload_mapping()

    def reload_mapping(self) -> None:
        by_channel = {ch: key for key, ch in self._applied.items()}
        for ch, editor in enumerate(self._editors):
            editor.blockSignals(True)
            editor.setText(key_to_mac(by_channel[ch]) if ch in by_channel else "")
            editor.blockSignals(False)
        self.imu_editor.blockSignals(True)
        self.imu_editor.setText(key_to_mac(self._applied_imu) if self._applied_imu else "")
        self.imu_editor.blockSignals(False)
        self.lbl_state.setText("当前映射已生效")
        self._dirty = False

    def _mark_dirty(self) -> None:
        self._dirty = True
        self.lbl_state.setText("有未应用的修改")

    def _swap(self, direction: int) -> None:
        row = self.tbl.currentRow()
        if row < 0:
            row = 0
        if row >= len(self._editors):
            return
        target = row + direction
        if not 0 <= target < len(self._editors):
            return
        source_text = self._editors[row].text()
        self._editors[row].setText(self._editors[target].text())
        self._editors[target].setText(source_text)
        self.tbl.selectRow(target)

    def _draft(self) -> tuple[dict[str, int], str]:
        mapping: dict[str, int] = {}
        for ch, editor in enumerate(self._editors):
            text = editor.text().strip()
            if not text:
                continue
            key = mac_to_key(text)
            if key in mapping:
                raise ValueError(f"MAC {key_to_mac(key)} 被绑定到了多个通道")
            mapping[key] = ch
        imu_mac = ""
        if self.imu_editor.text().strip():
            imu_mac = mac_to_key(self.imu_editor.text(), "imu")
            if imu_mac.split("@", 1)[1] in {key.split("@", 1)[1] for key in mapping}:
                raise ValueError("IMU 与 sEMG 不能使用同一个 MAC")
        return mapping, imu_mac

    def apply_mapping(self) -> None:
        try:
            mapping, imu_mac = self._draft()
        except ValueError as exc:
            QMessageBox.warning(self, "映射未应用", str(exc))
            return
        self.mapping_applied.emit(mapping, imu_mac)

    @staticmethod
    def _status_for(row: dict | None, has_mac: bool) -> tuple[str, str]:
        if row is None:
            return ("等待数据", T.C["dim"]) if has_mac else ("未指定", T.C["dim"])
        return ("在线", T.C["safe"]) if row["online"] else ("离线", T.C["danger"])

    def update_data(self, rows: list[dict]) -> None:
        self._rows_by_key = {row["key"]: row for row in rows if row["kind"] in ("semg", "imu")}
        if not self._dirty:
            discovered = {row["key"]: row["index"] for row in rows
                          if row["kind"] == "semg" and row["key"] not in self._applied
                          and row["index"] is not None and row["index"] < self.cfg.semg.channel_count}
            imu = next((row for row in rows if row["kind"] == "imu"), None)
            changed = bool(discovered)
            self._applied.update(discovered)
            if imu is not None and not self._applied_imu:
                self._applied_imu = imu["key"]
                changed = True
            if changed:
                self.reload_mapping()
        for ch, editor in enumerate(self._editors):
            try:
                key = mac_to_key(editor.text()) if editor.text().strip() else ""
            except ValueError:
                key = ""
            text, color = self._status_for(self._rows_by_key.get(key), bool(key))
            item = self.tbl.item(ch, 2)
            item.setText(text)
            item.setForeground(T.color(color))
        try:
            imu_key = mac_to_key(self.imu_editor.text(), "imu") if self.imu_editor.text().strip() else ""
        except ValueError:
            imu_key = ""
        text, color = self._status_for(self._rows_by_key.get(imu_key), bool(imu_key))
        item = self.tbl.item(len(self._editors), 2)
        item.setText(text)
        item.setForeground(T.color(color))
