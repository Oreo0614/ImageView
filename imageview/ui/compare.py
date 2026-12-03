"""Synchronized two-image compare view."""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QImage, QPainter, QPen
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from .icons import icon
from .theme import ACCENT, BORDER, TEXT, TEXT_DIM, TEXT_MUTED
from .viewer import PhotoView
from .widgets import ElidedLabel, IconButton


class ComparePane(QFrame):
    def __init__(self, tag: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("ComparePane")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        self.view = PhotoView(self)
        layout.addWidget(self.view)
        self.tag_label = QLabel(tag, self)
        self.tag_label.setObjectName("CompareTag")
        self.tag_label.setAlignment(Qt.AlignCenter)
        self.tag_label.setFixedSize(28, 22)
        self.tag_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.name_label = ElidedLabel("载入中…", self, Qt.ElideMiddle)
        self.name_label.setObjectName("CompareName")
        self.name_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.name_label.setMaximumWidth(240)

    def set_name(self, name: str, loading: bool = False) -> None:
        self.name_label.setText(f"{name} · 解码中…" if loading else name)

    def set_image(self, image: QImage, preserve: bool = False) -> None:
        self.view.set_photo(image, preserve_view=preserve)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.tag_label.move(12, 12)
        self.name_label.setGeometry(46, 12, max(40, min(240, self.width() - 110)), 22)
        self.tag_label.raise_()
        self.name_label.raise_()


class CompareView(QWidget):
    close_requested = pyqtSignal()
    swap_requested = pyqtSignal()
    needs_full = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._syncing = False
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        self.a = ComparePane("A", self)
        self.b = ComparePane("B", self)
        layout.addWidget(self.a, 1)
        layout.addWidget(self.b, 1)

        self.a.view.view_state_changed.connect(lambda *_: self._sync(self.a, self.b))
        self.b.view.view_state_changed.connect(lambda *_: self._sync(self.b, self.a))
        self.a.view.needs_full.connect(self.needs_full)
        self.b.view.needs_full.connect(self.needs_full)

        self.swap_button = IconButton("swap", "交换 A / B  Enter", self, size=34, icon_size=17)
        self.close_button = IconButton("close", "退出对比  C / Esc", self, size=34, icon_size=16)
        self.swap_button.clicked.connect(self.swap_requested)
        self.close_button.clicked.connect(self.close_requested)

        self.hint = QLabel(
            "滚轮同步缩放 · 拖动同步平移 · ← → 换候选 · Enter 交换 · Esc 退出",
            self,
        )
        self.hint.setObjectName("CompareBar")
        self.hint.setFixedHeight(26)
        self.hint.setStyleSheet(
            f"color: {TEXT_MUTED}; background: rgba(18,22,28,228); "
            f"border: 1px solid {BORDER}; border-radius: 8px; padding: 0 12px; font-size: 10px;"
        )
        self.hint.setAlignment(Qt.AlignCenter)

    def set_names(self, name_a: str, name_b: str, loading_a: bool = False, loading_b: bool = False) -> None:
        self.a.set_name(name_a, loading_a)
        self.b.set_name(name_b, loading_b)

    def set_image(self, which: str, image: QImage, preserve: bool = True) -> None:
        if which == "a":
            self.a.set_image(image, preserve=preserve)
        else:
            self.b.set_image(image, preserve=preserve)

    def clear(self) -> None:
        self.a.view.clear()
        self.b.view.clear()
        self.a.set_name("载入中…")
        self.b.set_name("载入中…")

    def toggle_zoom(self) -> None:
        self.a.view.toggle_zoom()

    def _sync(self, source: ComparePane, target: ComparePane) -> None:
        if self._syncing or not source.view.has_image() or not target.view.has_image():
            return
        self._syncing = True
        try:
            zoom, nx, ny = source.view.view_state()
            target.view.apply_view_state(zoom, nx, ny, source.view.at_fit)
        finally:
            self._syncing = False

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.swap_button.move(max(8, self.width() - 86), 14)
        self.close_button.move(max(8, self.width() - 46), 14)
        self.hint.adjustSize()
        self.hint.move(max(8, (self.width() - self.hint.width()) // 2), max(8, self.height() - 38))
        self.swap_button.raise_()
        self.close_button.raise_()
        self.hint.raise_()


class CompareDropOverlay(QWidget):
    """Shown while a filmstrip thumbnail is dragged over the viewer."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self._mode = "single"
        self._side = "right"
        self._left_name = ""
        self._right_name = ""
        self.hide()

    def set_context(self, mode: str, left_name: str = "", right_name: str = "") -> None:
        self._mode = mode
        self._left_name = left_name
        self._right_name = right_name
        self._side = "right"
        self.update()

    def set_side(self, side: str) -> None:
        if side not in ("left", "right"):
            return
        if side != self._side:
            self._side = side
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(7, 9, 12, 150))
        outer = QRectF(self.rect()).adjusted(12, 42, -12, -12)
        gap = 7.0
        half = (outer.width() - gap) / 2.0
        left = QRectF(outer.left(), outer.top(), half, outer.height())
        right = QRectF(left.right() + gap, outer.top(), half, outer.height())

        for rect, side, label, name in (
            (left, "left", "替换 A" if self._mode == "compare" else "放到左侧", self._left_name),
            (right, "right", "替换 B" if self._mode == "compare" else "放到右侧", self._right_name),
        ):
            active = side == self._side
            fill = QColor(36, 29, 22, 190) if active else QColor(16, 20, 26, 150)
            border = QColor(ACCENT) if active else QColor(47, 55, 66)
            painter.setBrush(fill)
            pen = QPen(border, 2.0 if active else 1.0)
            if not active:
                pen.setStyle(Qt.DashLine)
            painter.setPen(pen)
            painter.drawRoundedRect(rect, 12, 12)

            tag_font = QFont("Segoe UI", 14)
            tag_font.setWeight(QFont.DemiBold)
            painter.setFont(tag_font)
            painter.setPen(QColor(ACCENT) if active else QColor(TEXT_DIM))
            painter.drawText(
                QRectF(rect.left(), rect.center().y() - 46, rect.width(), 34),
                Qt.AlignHCenter | Qt.AlignVCenter,
                label,
            )
            if name:
                sub_font = QFont("Segoe UI", 10)
                painter.setFont(sub_font)
                painter.setPen(QColor(TEXT))
                painter.drawText(
                    QRectF(rect.left() + 18, rect.center().y() - 8, rect.width() - 36, 24),
                    Qt.AlignHCenter | Qt.AlignVCenter,
                    name,
                )
            hint_font = QFont("Segoe UI", 9)
            painter.setFont(hint_font)
            painter.setPen(QColor(TEXT_MUTED))
            painter.drawText(
                QRectF(rect.left() + 18, rect.center().y() + 22, rect.width() - 36, 24),
                Qt.AlignHCenter | Qt.AlignVCenter,
                "松开鼠标" if active else ("当前照片会留在另一侧" if self._mode == "single" else ""),
            )

        title_font = QFont("Segoe UI", 10)
        title_font.setWeight(QFont.DemiBold)
        painter.setFont(title_font)
        title_text = "松开：进入双图对比"
        title_width = painter.fontMetrics().horizontalAdvance(title_text) + 24
        title_rect = QRectF((self.width() - title_width) / 2.0, 7, title_width, 26)
        painter.setPen(QPen(QColor(ACCENT), 1))
        painter.setBrush(QColor(20, 24, 30, 240))
        painter.drawRoundedRect(title_rect, 8, 8)
        painter.setPen(QColor(TEXT))
        painter.drawText(title_rect, Qt.AlignCenter, title_text)
        painter.end()

