"""Small reusable widgets: icon buttons, spinner, toast, empty state, histogram."""

from __future__ import annotations

from typing import Optional

import numpy as np
from PyQt5.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QTransform,
)
from PyQt5.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .icons import icon
from .theme import (
    ACCENT,
    ACCENT_DEEP,
    ACCENT_HOVER,
    BG,
    BORDER,
    CARD,
    DANGER,
    INFO,
    PANEL,
    PANEL_RAISED,
    SUCCESS,
    TEXT,
    TEXT_DIM,
    TEXT_MUTED,
)


class ElidedLabel(QLabel):
    """A single-line label that ellipsizes instead of growing the layout."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None, mode=Qt.ElideMiddle):
        super().__init__(parent)
        self._full_text = text
        self._mode = mode
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802
        self._full_text = text or ""
        self.setToolTip(self._full_text)
        self._apply()

    def full_text(self) -> str:
        return self._full_text

    def _apply(self) -> None:
        width = max(0, self.width() - 2)
        if width <= 6:
            super().setText(self._full_text)
            return
        metrics = QFontMetrics(self.font())
        super().setText(metrics.elidedText(self._full_text, self._mode, width))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._apply()


class IconButton(QToolButton):
    def __init__(
        self,
        icon_name: str,
        tooltip: str = "",
        parent: Optional[QWidget] = None,
        size: int = 36,
        icon_size: int = 18,
        danger: bool = False,
        checkable: bool = False,
    ):
        super().__init__(parent)
        self.setObjectName("IconButton")
        self.setIcon(icon(icon_name, TEXT_DIM, icon_size))
        self.setIconSize(QSize(icon_size, icon_size))
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tooltip)
        self.setCheckable(checkable)
        self.setProperty("danger", "true" if danger else "false")
        self.setFocusPolicy(Qt.NoFocus)


class TextButton(QPushButton):
    def __init__(
        self,
        text: str,
        icon_name: str = "",
        kind: str = "Secondary",
        parent: Optional[QWidget] = None,
        icon_size: int = 17,
    ):
        super().__init__(text, parent)
        self.setObjectName(kind)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        if icon_name:
            fg = "#1B1208" if kind == "Primary" else TEXT_DIM
            self.setIcon(icon(icon_name, fg, icon_size, active_color=fg))
            self.setIconSize(QSize(icon_size, icon_size))
        self.setMinimumHeight(36)


class Spinner(QWidget):
    def __init__(self, parent: Optional[QWidget] = None, size: int = 34):
        super().__init__(parent)
        self._angle = 0.0
        self._size = size
        self.setFixedSize(size, size)
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)

    def start(self) -> None:
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        self._angle = (self._angle + 30) % 360
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.translate(self.width() / 2.0, self.height() / 2.0)
        radius = self._size * 0.34
        for i in range(12):
            angle = self._angle + i * 30
            alpha = 30 + int(215 * (i / 11.0))
            color = QColor(ACCENT)
            color.setAlpha(alpha)
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.save()
            painter.rotate(angle)
            painter.drawEllipse(QPointF(0, -radius), 1.8, 1.8)
            painter.restore()
        painter.end()


class Toast(QFrame):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFixedHeight(42)
        self._label = QLabel(self)
        self._label.setStyleSheet(f"color: {TEXT}; font-size: 12px; background: transparent;")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(15, 0, 18, 0)
        layout.setSpacing(10)
        self._dot = QLabel(self)
        self._dot.setFixedSize(7, 7)
        layout.addWidget(self._dot)
        layout.addWidget(self._label)
        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._effect.setOpacity(0.0)
        self._fade = QPropertyAnimation(self._effect, b"opacity", self)
        self._fade.setDuration(150)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._fade_out)
        self._bottom_offset = 148
        self.hide()

    def set_bottom_offset(self, value: int) -> None:
        self._bottom_offset = max(0, value)

    def reposition(self) -> None:
        if not self.parentWidget():
            return
        parent = self.parentWidget()
        x = max(12, (parent.width() - self.width()) // 2)
        y = max(12, parent.height() - self._bottom_offset - self.height())
        self.move(x, y)

    def popup(self, text: str, kind: str = "success", duration: int = 2400) -> None:
        color = {"success": SUCCESS, "danger": DANGER, "info": INFO}.get(kind, SUCCESS)
        self._dot.setStyleSheet(f"background: {color}; border-radius: 3px;")
        metrics = QFontMetrics(self._label.font())
        display = text
        max_text_width = 570
        if metrics.horizontalAdvance(display) > max_text_width:
            display = metrics.elidedText(display, Qt.ElideMiddle, max_text_width)
        self._label.setText(display)
        self.adjustSize()
        width = min(max(210, self._label.width() + 70), 640)
        self.setFixedWidth(width)
        self.setProperty("toastKind", kind)
        self.style().unpolish(self)
        self.style().polish(self)
        self.reposition()
        self.raise_()
        self.show()
        self._fade.stop()
        self._fade.setStartValue(self._effect.opacity())
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.OutCubic)
        self._fade.start()
        self._hide_timer.start(duration)

    def _fade_out(self) -> None:
        self._fade.stop()
        self._fade.setStartValue(self._effect.opacity())
        self._fade.setEndValue(0.0)
        self._fade.setDuration(220)
        self._fade.finished.connect(self._after_fade)
        self._fade.start()

    def _after_fade(self) -> None:
        try:
            self._fade.finished.disconnect(self._after_fade)
        except TypeError:
            pass
        if self._effect.opacity() < 0.05:
            self.hide()


class DropOverlay(QWidget):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self._active = False
        self._icon = icon("images", ACCENT, 52, active_color=ACCENT).pixmap(52, 52)
        self.hide()

    def set_active(self, active: bool) -> None:
        if active == self._active:
            return
        self._active = active
        if active:
            self.show()
            self.raise_()
        else:
            self.hide()

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self._active:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(7, 9, 12, 232))
        outer = QRectF(self.rect()).adjusted(28, 28, -28, -28)
        path = QPainterPath()
        path.addRoundedRect(outer, 18, 18)
        painter.fillPath(path, QColor(17, 21, 27, 235))
        pen = QPen(QColor(ACCENT), 2, Qt.DashLine)
        pen.setDashPattern([5, 4])
        painter.setPen(pen)
        painter.drawPath(path)

        cx = self.width() / 2
        cy = self.height() / 2 - 50
        painter.drawPixmap(int(cx - 26), int(cy - 26), self._icon)
        title_font = QFont("Segoe UI", 17)
        title_font.setWeight(QFont.DemiBold)
        painter.setFont(title_font)
        painter.setPen(QColor(TEXT))
        painter.drawText(
            QRectF(0, cy + 40, self.width(), 40), Qt.AlignHCenter | Qt.AlignVCenter, "松开以打开照片"
        )
        sub_font = QFont("Segoe UI", 10)
        painter.setFont(sub_font)
        painter.setPen(QColor(TEXT_MUTED))
        painter.drawText(
            QRectF(0, cy + 74, self.width(), 30),
            Qt.AlignHCenter | Qt.AlignVCenter,
            "支持单张、多选，或直接拖入整个文件夹",
        )
        painter.end()


class EmptyIllustration(QWidget):
    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedSize(168, 126)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.translate(self.width() / 2, self.height() / 2 + 4)

        glow = QRadialGradient(QPointF(0, 0), 82)
        glow.setColorAt(0.0, QColor(230, 154, 85, 44))
        glow.setColorAt(1.0, QColor(230, 154, 85, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(0, 0), 82, 70)

        # Back cards
        painter.save()
        painter.rotate(-8)
        painter.setBrush(QColor("#171C23"))
        painter.setPen(QPen(QColor("#2B323D"), 1))
        painter.drawRoundedRect(QRectF(-54, -43, 108, 84), 9, 9)
        painter.restore()
        painter.save()
        painter.rotate(5)
        painter.setBrush(QColor("#1C222B"))
        painter.setPen(QPen(QColor("#333B47"), 1))
        painter.drawRoundedRect(QRectF(-50, -40, 100, 80), 9, 9)
        painter.restore()

        # Front card
        card = QRectF(-55, -39, 110, 80)
        painter.setBrush(QColor("#202730"))
        painter.setPen(QPen(QColor("#434C5A"), 1.2))
        painter.drawRoundedRect(card, 9, 9)
        clip = QPainterPath()
        clip.addRoundedRect(card, 9, 9)
        painter.save()
        painter.setClipPath(clip)
        gradient = QLinearGradient(-55, -39, 55, 41)
        gradient.setColorAt(0.0, QColor("#28313C"))
        gradient.setColorAt(1.0, QColor("#14181E"))
        painter.fillRect(card, gradient)
        painter.setBrush(QColor(ACCENT))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(23, -19), 7, 7)
        painter.setBrush(QColor("#3A4653"))
        mountain = QPainterPath()
        mountain.moveTo(-58, 40)
        mountain.lineTo(-18, -4)
        mountain.lineTo(5, 20)
        mountain.lineTo(25, 3)
        mountain.lineTo(60, 40)
        mountain.closeSubpath()
        painter.drawPath(mountain)
        painter.setBrush(QColor("#2C3743"))
        mountain2 = QPainterPath()
        mountain2.moveTo(-58, 41)
        mountain2.lineTo(-8, 13)
        mountain2.lineTo(18, 35)
        mountain2.lineTo(40, 18)
        mountain2.lineTo(60, 41)
        mountain2.closeSubpath()
        painter.drawPath(mountain2)
        painter.restore()

        # Accent corner mark
        painter.setPen(QPen(QColor(ACCENT), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawLine(-46, 19, -46, 28)
        painter.drawLine(-46, 28, -37, 28)
        painter.end()


class EmptyState(QWidget):
    open_folder = pyqtSignal()
    open_files = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("ViewerSurface")
        self.setAcceptDrops(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 30, 40, 30)
        layout.setSpacing(0)
        layout.addStretch(1)
        layout.addWidget(EmptyIllustration(self), 0, Qt.AlignHCenter)
        layout.addSpacing(14)
        title = QLabel("开始选片", self)
        title.setObjectName("EmptyTitle")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        layout.addSpacing(8)
        subtitle = QLabel("把照片或文件夹拖进来，或者从磁盘打开", self)
        subtitle.setObjectName("EmptySub")
        subtitle.setAlignment(Qt.AlignCenter)
        layout.addWidget(subtitle)
        layout.addSpacing(24)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addStretch(1)
        self.folder_button = TextButton("打开文件夹", "folder-open", "Primary", self)
        self.folder_button.setFixedHeight(38)
        self.folder_button.clicked.connect(self.open_folder)
        buttons.addWidget(self.folder_button)
        self.files_button = TextButton("选择照片", "image", "Secondary", self)
        self.files_button.setFixedHeight(38)
        self.files_button.clicked.connect(self.open_files)
        buttons.addWidget(self.files_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        layout.addSpacing(22)
        hint = QLabel("ARW · CR2 · CR3 · NEF · RAF · ORF · RW2 · PEF · DNG · SRW · JPG · PNG · HEIC", self)
        hint.setObjectName("EmptyHint")
        hint.setAlignment(Qt.AlignCenter)
        layout.addWidget(hint)
        layout.addSpacing(6)
        hint2 = QLabel("首次运行会自动加入右键“打开方式”，也可以直接把照片拖进来", self)
        hint2.setObjectName("EmptyHint")
        hint2.setAlignment(Qt.AlignCenter)
        layout.addWidget(hint2)
        layout.addStretch(1)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        gradient = QRadialGradient(QPointF(self.width() * 0.5, self.height() * 0.38), max(self.width(), self.height()) * 0.7)
        gradient.setColorAt(0.0, QColor("#12171E"))
        gradient.setColorAt(0.65, QColor("#0C0F13"))
        gradient.setColorAt(1.0, QColor(BG))
        painter.fillRect(self.rect(), gradient)
        painter.end()


class HistogramWidget(QWidget):
    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumHeight(88)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._hists: Optional[tuple] = None
        self._luma: Optional[np.ndarray] = None
        self._empty_text = "选择一张照片后显示"

    def clear(self) -> None:
        self._hists = None
        self._luma = None
        self.update()

    def set_image(self, image) -> None:
        try:
            img = image
            if img.width() > 420:
                img = img.scaledToWidth(420, Qt.FastTransformation)
            img = img.convertToFormat(QImage.Format_RGB888)
            width, height = img.width(), img.height()
            if width <= 0 or height <= 0:
                self.clear()
                return
            stride = img.bytesPerLine()
            ptr = img.constBits()
            ptr.setsize(img.sizeInBytes())
            buffer = np.frombuffer(ptr, dtype=np.uint8).reshape((height, stride))
            rgb = buffer[:, : width * 3].reshape((height, width, 3)).astype(np.uint16, copy=False)
            if width > 220:
                rgb = rgb[::2, ::2, :]
            hists = []
            for channel in range(3):
                values = rgb[:, :, channel].ravel()
                hists.append(np.bincount(values, minlength=256)[:256].astype(np.float32))
            luma_values = (
                0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
            ).astype(np.uint8).ravel()
            self._hists = tuple(hists)
            self._luma = np.bincount(luma_values, minlength=256)[:256].astype(np.float32)
        except Exception:
            self.clear()
            return
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.fillRect(rect, QColor("#0D1117"))

        for fraction in (0.25, 0.5, 0.75):
            x = rect.left() + rect.width() * fraction
            painter.setPen(QPen(QColor("#1E252E"), 1))
            painter.drawLine(QPointF(x, rect.top() + 7), QPointF(x, rect.bottom() - 7))
        painter.setPen(QPen(QColor("#1A2028"), 1))
        painter.drawLine(
            QPointF(rect.left() + 7, rect.top() + rect.height() * 0.55),
            QPointF(rect.right() - 7, rect.top() + rect.height() * 0.55),
        )

        if not self._hists:
            painter.setPen(QColor("#5B6470"))
            painter.setFont(QFont("Segoe UI", 8))
            painter.drawText(rect, Qt.AlignCenter, self._empty_text)
            painter.end()
            return

        colors = (QColor(236, 91, 84), QColor(96, 196, 126), QColor(88, 142, 228))
        for hist, color in zip(self._hists, colors):
            path = self._hist_path(hist, rect)
            fill = QColor(color)
            fill.setAlpha(48)
            painter.fillPath(path, fill)
            stroke = QColor(color)
            stroke.setAlpha(150)
            painter.setPen(QPen(stroke, 1.05))
            painter.drawPath(path)

        if self._luma is not None:
            path = self._hist_path(self._luma, rect)
            pen = QPen(QColor(218, 224, 232, 95), 1.0)
            painter.setPen(pen)
            painter.drawPath(path)
        painter.end()

    @staticmethod
    def _hist_path(hist: np.ndarray, rect: QRectF) -> QPainterPath:
        path = QPainterPath()
        count = len(hist)
        peak = float(np.percentile(hist, 99.4)) if count else 1.0
        peak = max(peak, 1.0)
        values = np.sqrt(np.clip(hist / peak, 0.0, 1.0))
        bottom = rect.bottom() - 5
        usable = rect.height() - 13
        path.moveTo(rect.left() + 4, bottom)
        for index, value in enumerate(values):
            x = rect.left() + 4 + (rect.width() - 8) * (index / max(1, count - 1))
            y = bottom - usable * float(value)
            path.lineTo(x, y)
        path.lineTo(rect.right() - 4, bottom)
        path.closeSubpath()
        return path


class Divider(QFrame):
    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedHeight(1)
        self.setStyleSheet(f"background: {BORDER}; border: none;")
