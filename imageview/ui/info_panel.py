"""Right-hand metadata inspector, styled like a compact Camera Raw panel."""

from __future__ import annotations

import os
from typing import Any, Dict, Optional

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..catalog import PhotoEntry
from ..loader import ImageData
from .theme import ACCENT, BORDER, PANEL, TEXT, TEXT_DIM, TEXT_MUTED
from .widgets import Divider, ElidedLabel, HistogramWidget, IconButton


def _label(text: str, object_name: str = "Value", parent: Optional[QWidget] = None) -> QLabel:
    label = QLabel(text, parent)
    label.setObjectName(object_name)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return label


class InfoPanel(QFrame):
    close_requested = pyqtSignal()
    reveal_requested = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("InfoPanel")
        self.setFixedWidth(312)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self._values: Dict[str, QLabel] = {}
        self._current_path = ""
        self._last_histogram_stage = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QWidget(self)
        header.setFixedHeight(58)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(18, 0, 12, 0)
        header_layout.setSpacing(8)
        title = QLabel("照片信息", header)
        title.setStyleSheet(f"color: {TEXT}; font-size: 13px; font-weight: 600;")
        header_layout.addWidget(title)
        self.format_tag = QLabel("—", header)
        self.format_tag.setObjectName("Tag")
        self.format_tag.setAlignment(Qt.AlignCenter)
        self.format_tag.setFixedHeight(22)
        self.format_tag.setMinimumWidth(36)
        header_layout.addWidget(self.format_tag, 0, Qt.AlignVCenter)
        header_layout.addStretch(1)
        close = IconButton("close", "收起信息面板  I", header, size=32, icon_size=16)
        close.clicked.connect(self.close_requested)
        header_layout.addWidget(close)
        root.addWidget(header)
        root.addWidget(Divider(self))

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget(scroll)
        content.setStyleSheet("background: transparent;")
        self._content_layout = QVBoxLayout(content)
        self._content_layout.setContentsMargins(14, 14, 14, 18)
        self._content_layout.setSpacing(12)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        # Histogram card
        hist_card = QFrame(content)
        hist_card.setObjectName("HistogramCard")
        hist_layout = QVBoxLayout(hist_card)
        hist_layout.setContentsMargins(10, 9, 10, 8)
        hist_layout.setSpacing(6)
        hist_header = QHBoxLayout()
        hist_header.setContentsMargins(0, 0, 0, 0)
        hist_title = QLabel("直方图", hist_card)
        hist_title.setObjectName("SectionTitle")
        hist_header.addWidget(hist_title)
        hist_header.addStretch(1)
        self.hist_stage = QLabel("", hist_card)
        self.hist_stage.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 9px;")
        hist_header.addWidget(self.hist_stage)
        hist_layout.addLayout(hist_header)
        self.histogram = HistogramWidget(hist_card)
        hist_layout.addWidget(self.histogram)
        self._content_layout.addWidget(hist_card)

        # File / capture cards
        file_card, file_grid = self._make_card("文件", content)
        self._file_grid = file_grid
        self._add_row(file_grid, 0, "文件名", "filename", "—")
        self._add_row(file_grid, 1, "格式", "format", "—")
        self._add_row(file_grid, 2, "尺寸", "dimensions", "—")
        self._add_row(file_grid, 3, "大小", "size", "—")
        self._add_row(file_grid, 4, "修改", "modified", "—")
        self._add_row(file_grid, 5, "评级", "rating", "—")
        self._add_row(file_grid, 6, "旗标", "flag", "—")
        self._add_row(file_grid, 7, "连拍", "burst", "—")
        self._content_layout.addWidget(file_card)

        capture_card, capture_grid = self._make_card("拍摄参数", content)
        self._capture_grid = capture_grid
        self._add_row(capture_grid, 0, "相机", "camera", "—")
        self._add_row(capture_grid, 1, "镜头", "lens", "—")
        self._add_row(capture_grid, 2, "光圈", "aperture", "—")
        self._add_row(capture_grid, 3, "快门", "shutter", "—")
        self._add_row(capture_grid, 4, "ISO", "iso", "—")
        self._add_row(capture_grid, 5, "焦距", "focal", "—")
        self._add_row(capture_grid, 6, "曝光", "ev", "—")
        self._add_row(capture_grid, 7, "拍摄", "date", "—")
        self._content_layout.addWidget(capture_card)

        path_card = QFrame(content)
        path_card.setObjectName("PanelCard")
        path_layout = QVBoxLayout(path_card)
        path_layout.setContentsMargins(12, 10, 12, 10)
        path_layout.setSpacing(6)
        path_header = QLabel("位置", path_card)
        path_header.setObjectName("SectionTitle")
        path_layout.addWidget(path_header)
        self.path_label = ElidedLabel("—", path_card, Qt.ElideMiddle)
        self.path_label.setObjectName("Value")
        path_layout.addWidget(self.path_label)
        self.reveal_button = self._link_button("在资源管理器中显示", path_card)
        self.reveal_button.clicked.connect(self._on_reveal)
        path_layout.addWidget(self.reveal_button)
        self._content_layout.addWidget(path_card)

        shortcut_card = QFrame(content)
        shortcut_card.setObjectName("PanelCard")
        shortcut_layout = QVBoxLayout(shortcut_card)
        shortcut_layout.setContentsMargins(12, 10, 12, 11)
        shortcut_layout.setSpacing(8)
        shortcut_title = QLabel("快捷键", shortcut_card)
        shortcut_title.setObjectName("SectionTitle")
        shortcut_layout.addWidget(shortcut_title)
        for keys, description in (
            ("← →", "切换照片"),
            ("1–5", "星级评分"),
            ("0", "清除星级"),
            ("P / X", "留用 / 淘汰"),
            ("C", "双图对比"),
            ("Del", "移入回收站"),
            ("滚轮", "缩放照片"),
            ("Space", "适应 / 100%"),
            ("Ctrl+1", "实际像素 1:1"),
            ("I", "显示 / 隐藏信息"),
        ):
            row = QHBoxLayout()
            row.setSpacing(8)
            key = QLabel(keys, shortcut_card)
            key.setObjectName("KeyCap")
            key.setAlignment(Qt.AlignCenter)
            key.setMinimumWidth(58)
            row.addWidget(key)
            desc = QLabel(description, shortcut_card)
            desc.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px;")
            row.addWidget(desc)
            row.addStretch(1)
            shortcut_layout.addLayout(row)
        self._content_layout.addWidget(shortcut_card)
        self._content_layout.addStretch(1)

    def _make_card(self, title: str, parent: QWidget) -> tuple[QFrame, QGridLayout]:
        card = QFrame(parent)
        card.setObjectName("PanelCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 11)
        layout.setSpacing(8)
        header = QLabel(title, card)
        header.setObjectName("SectionTitle")
        layout.addWidget(header)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(9)
        grid.setVerticalSpacing(6)
        grid.setColumnMinimumWidth(0, 40)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)
        return card, grid

    def _add_row(self, grid: QGridLayout, row: int, caption: str, key: str, value: str) -> None:
        caption_label = QLabel(caption, grid.parentWidget())
        caption_label.setObjectName("Muted")
        caption_label.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10px;")
        caption_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        value_label = QLabel(value, grid.parentWidget())
        value_label.setObjectName("Value")
        value_label.setWordWrap(True)
        value_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        value_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        grid.addWidget(caption_label, row, 0, Qt.AlignTop)
        grid.addWidget(value_label, row, 1)
        self._values[key] = value_label

    def _link_button(self, text: str, parent: QWidget):
        from PyQt5.QtWidgets import QPushButton

        button = QPushButton(text, parent)
        button.setObjectName("Link")
        button.setCursor(Qt.PointingHandCursor)
        button.setFocusPolicy(Qt.NoFocus)
        return button

    def _on_reveal(self) -> None:
        if self._current_path:
            self.reveal_requested.emit(self._current_path)

    def set_empty(self) -> None:
        self._current_path = ""
        self.format_tag.setText("—")
        self.hist_stage.setText("")
        self.histogram.clear()
        for label in self._values.values():
            label.setText("—")
        self.path_label.setText("—")
        self.reveal_button.setEnabled(False)
        self._last_histogram_stage = ""

    def set_loading(self, path: str, entry: Optional[PhotoEntry] = None) -> None:
        import os

        self._current_path = path
        badge = entry.badge if entry is not None else (os.path.splitext(path)[1].lstrip(".").upper() or "IMG")
        self.format_tag.setText(badge)
        for key, label in self._values.items():
            label.setText("…" if key in ("filename", "format", "dimensions", "size") else "—")
        self._values["filename"].setText(entry.display_name if entry is not None else os.path.basename(path))
        self.path_label.setText(os.path.dirname(path))
        self.reveal_button.setEnabled(True)
        self.histogram.clear()
        self.hist_stage.setText("读取中")
        self._last_histogram_stage = ""

    def set_data(
        self,
        data: ImageData,
        entry: Optional[PhotoEntry] = None,
        rating: int = 0,
        flag: str = "",
    ) -> None:
        meta = dict(data.meta)
        if entry is not None:
            meta["name"] = entry.display_name
            if entry.is_pair:
                meta["format_label"] = f"{data.meta.get('format_label', entry.badge)} + JPEG"
                total_size = 0
                for path in entry.paths:
                    try:
                        total_size += os.path.getsize(path)
                    except OSError:
                        pass
                from ..filetypes import human_size

                meta["size"] = human_size(total_size)
        self._current_path = data.path
        badge = entry.badge if entry is not None else str(meta.get("format") or "IMG")
        self.format_tag.setText(badge)
        self.format_tag.setMinimumWidth(max(36, self.format_tag.fontMetrics().horizontalAdvance(badge) + 18))
        burst_text = "—"
        if entry is not None and entry.burst_size:
            burst_text = f"{entry.burst_size} 张 · {entry.burst_index}/{entry.burst_size}"
        mapping = {
            "filename": meta.get("name", "—"),
            "format": f"{meta.get('format_label', '')}".strip() or meta.get("file_format", "—"),
            "dimensions": meta.get("dimensions", "—"),
            "size": meta.get("size", "—"),
            "modified": meta.get("modified", "—"),
            "rating": ("★" * rating) if rating else "—",
            "flag": {"pick": "留用", "reject": "淘汰"}.get(flag, "—"),
            "burst": burst_text,
            "camera": meta.get("camera", "—"),
            "lens": meta.get("lens", "—"),
            "aperture": meta.get("aperture", "—"),
            "shutter": meta.get("shutter", "—"),
            "iso": meta.get("iso", "—"),
            "focal": meta.get("focal", "—"),
            "ev": meta.get("ev", "—"),
            "date": meta.get("date", "—"),
        }
        for key, value in mapping.items():
            if key in self._values:
                self._values[key].setText(str(value))
                self._values[key].setToolTip(str(value))
        self.path_label.setText(meta.get("folder", "—"))
        self.path_label.setToolTip(meta.get("path", ""))
        self.reveal_button.setEnabled(True)
        stage_key = data.stage
        if stage_key != self._last_histogram_stage:
            self.histogram.set_image(data.image)
            self._last_histogram_stage = stage_key
        if data.is_raw:
            self.hist_stage.setText("RAW 预览" if data.stage == "embedded" else "RAW")
        else:
            self.hist_stage.setText("RGB")
