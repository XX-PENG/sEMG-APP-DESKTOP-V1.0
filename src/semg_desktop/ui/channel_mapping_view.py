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


def mac_to_key(text: str) -> str:
    compact = text.strip().replace(":", "").replace("-", "").upper()
    if not MAC_RE.fullmatch(text.strip()):
        raise ValueError(f"MAC 格式不正确：{text or '空'}")
    return f"semg@{compact.lower()}"


def key_to_mac(key: str) -> str:
    raw = key.split("@", 1)[-1].upper()
    return ":".join(raw[i:i + 2] for i in range(0, 12, 2)) if len(raw) == 12 else key


class ChannelMappingView(QWidget):
    mapping_applied = Signal(dict)

    def __init__(self, cfg, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self._editors: list[QLineEdit] = []
        self._rows_by_key: dict[str, dict] = {}
        self._applied: dict[str, int] = {}
        self._dirty = False

        hint = QLabel("每行固定一个显示通道。更换传感器时，把该通道的原 MAC 改成新 MAC 后应用；"
                      "交换两行 MAC 即可交换通道。留空表示暂不指定设备。")
        hint.setWordWrap(True)
        hint.setObjectName("PageHint")
        self.lbl_state = QLabel("修改尚未应用")
        self.lbl_state.setObjectName("Muted")
        box = QGroupBox("通道绑定")
        vl = QVBoxLayout(box)
        self.tbl = QTableWidget(cfg.semg.channel_count, 3)
        self.tbl.setHorizontalHeaderLabels(["通道 / 肌肉", "传感器 MAC", "数据状态"])
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tbl.setMinimumHeight(360)
        self.tbl.verticalHeader().setDefaultSectionSize(44)
        for ch in range(cfg.semg.channel_count):
            self.tbl.setRowHeight(ch, 44)
            muscle = muscle_by_channel(ch)
            label = QTableWidgetItem(f"CH{ch + 1}" + (f" · {muscle.label}" if muscle else ""))
            label.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            if muscle:
                label.setForeground(QColor(muscle.color))
            self.tbl.setItem(ch, 0, label)
            editor = QLineEdit()
            editor.setMinimumSize(220, 32)
            editor.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            editor.setPlaceholderText("例如 7C:DF:A1:A4:CF:01")
            editor.setAlignment(Qt.AlignCenter)
            editor.setFont(T.font(12, mono=True))
            editor.textChanged.connect(self._mark_dirty)
            self._editors.append(editor)
            self.tbl.setCellWidget(ch, 1, editor)
            status = QTableWidgetItem("等待数据")
            status.setTextAlignment(Qt.AlignCenter)
            self.tbl.setItem(ch, 2, status)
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

    def set_mapping(self, mapping: dict[str, int]) -> None:
        self._applied = {k: v for k, v in mapping.items() if v < self.cfg.semg.channel_count}
        self.reload_mapping()

    def reload_mapping(self) -> None:
        by_channel = {ch: key for key, ch in self._applied.items()}
        for ch, editor in enumerate(self._editors):
            editor.blockSignals(True)
            editor.setText(key_to_mac(by_channel[ch]) if ch in by_channel else "")
            editor.blockSignals(False)
        self.lbl_state.setText("当前映射已生效")
        self._dirty = False

    def _mark_dirty(self) -> None:
        self._dirty = True
        self.lbl_state.setText("有未应用的修改")

    def _swap(self, direction: int) -> None:
        row = self.tbl.currentRow()
        if row < 0:
            row = 0
        target = row + direction
        if not 0 <= target < len(self._editors):
            return
        source_text = self._editors[row].text()
        self._editors[row].setText(self._editors[target].text())
        self._editors[target].setText(source_text)
        self.tbl.selectRow(target)

    def _draft(self) -> dict[str, int]:
        mapping: dict[str, int] = {}
        for ch, editor in enumerate(self._editors):
            text = editor.text().strip()
            if not text:
                continue
            key = mac_to_key(text)
            if key in mapping:
                raise ValueError(f"MAC {key_to_mac(key)} 被绑定到了多个通道")
            mapping[key] = ch
        return mapping

    def apply_mapping(self) -> None:
        try:
            mapping = self._draft()
        except ValueError as exc:
            QMessageBox.warning(self, "映射未应用", str(exc))
            return
        self.mapping_applied.emit(mapping)

    def update_data(self, rows: list[dict]) -> None:
        self._rows_by_key = {row["key"]: row for row in rows if row["kind"] == "semg"}
        if not self._dirty:
            discovered = {row["key"]: row["index"] for row in rows
                          if row["kind"] == "semg" and row["key"] not in self._applied
                          and row["index"] is not None and row["index"] < self.cfg.semg.channel_count}
            if discovered:
                self._applied.update(discovered)
                self.reload_mapping()
        for ch, editor in enumerate(self._editors):
            try:
                key = mac_to_key(editor.text()) if editor.text().strip() else ""
            except ValueError:
                key = ""
            row = self._rows_by_key.get(key)
            if row is None:
                text, color = ("等待数据", T.C["dim"]) if key else ("未指定", T.C["dim"])
            elif row["online"]:
                text, color = ("在线", T.C["safe"])
            else:
                text, color = ("离线", T.C["danger"])
            item = self.tbl.item(ch, 2)
            item.setText(text)
            item.setForeground(T.color(color))
