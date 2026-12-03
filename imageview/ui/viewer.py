"""The center photo canvas and its overlays."""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QBrush,
    QColor,
    QFont,
    QImage,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt5.QtWidgets import (
    QFrame,
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from .icons import icon
from .rating_bar import RatingBar
from .theme import ACCENT, BG, BORDER, PANEL, TEXT, TEXT_DIM, TEXT_MUTED
from .widgets import EmptyState, IconButton, Spinner


class PhotoView(QGraphicsView):
    zoom_changed = pyqtSignal(float, bool)
    needs_full = pyqtSignal()
    toggle_zoom_requested = pyqtSignal()
    view_state_changed = pyqtSignal(float, float, float, bool)

    MIN_ZOOM = 0.02
    MAX_ZOOM = 8.0

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("PhotoView")
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setAlignment(Qt.AlignCenter)
        self.setDragMode(QGraphicsView.NoDrag)
        self.setInteractive(False)
        self.setTransformationAnchor(QGraphicsView.NoAnchor)
        self.setResizeAnchor(QGraphicsView.NoAnchor)
        self.setViewportUpdateMode(QGraphicsView.MinimalViewportUpdate)
        self.setOptimizationFlag(QGraphicsView.DontAdjustForAntialiasing, True)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setRenderHints(
            QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing
        )
        self.setBackgroundBrush(QBrush(Qt.NoBrush))

        self._scene = QGraphicsScene(self)
        self._item = QGraphicsPixmapItem()
        self._item.setTransformationMode(Qt.SmoothTransformation)
        # A device-coordinate cache on a 60 MP image at 800% zoom can balloon
        # into gigabytes.  Qt's clipped pixmap drawing is fast enough for a
        # culling viewer, so keep memory predictable instead.
        self._item.setCacheMode(QGraphicsItem.NoCache)
        self._scene.addItem(self._item)
        self.setScene(self._scene)

        self._image: Optional[QImage] = None
        self._fit_scale = 1.0
        self._at_fit = True
        self._panning = False
        self._last_pos = QPoint()
        self._syncing = False

    # ---- geometry -------------------------------------------------------
    def has_image(self) -> bool:
        return self._image is not None and not self._image.isNull()

    def current_image(self) -> Optional[QImage]:
        return self._image

    def _compute_fit_scale(self) -> float:
        if not self.has_image():
            return 1.0
        width = max(40, self.viewport().width() - 40)
        height = max(40, self.viewport().height() - 40)
        scale = min(width / self._image.width(), height / self._image.height(), 1.0)
        return max(self.MIN_ZOOM, scale)

    def set_photo(self, image: QImage, preserve_view: bool = False) -> None:
        old_w = self._image.width() if self.has_image() else 0
        old_h = self._image.height() if self.has_image() else 0
        old_zoom = self.transform().m11()
        was_at_fit = self._at_fit
        center = self.mapToScene(self.viewport().rect().center())
        norm_x = (center.x() / old_w) if old_w else 0.5
        norm_y = (center.y() / old_h) if old_h else 0.5

        self._image = image
        pixmap = QPixmap.fromImage(image)
        self._item.setPixmap(pixmap)
        self._scene.setSceneRect(QRectF(0, 0, pixmap.width(), pixmap.height()))
        self._fit_scale = self._compute_fit_scale()

        if not preserve_view or was_at_fit or old_w <= 0:
            QTimer.singleShot(0, self.fit_to_window)
            return

        target = max(self._fit_scale, min(old_zoom, self.MAX_ZOOM))
        self.setTransformationAnchor(QGraphicsView.NoAnchor)
        self.resetTransform()
        self.scale(target, target)
        self.centerOn(QPointF(norm_x * image.width(), norm_y * image.height()))
        self._at_fit = abs(target - self._fit_scale) < 0.002
        self._apply_cursor()
        self._emit_zoom()

    def clear(self) -> None:
        self._image = None
        self._item.setPixmap(QPixmap())
        self._scene.setSceneRect(QRectF())
        self._at_fit = True
        self._fit_scale = 1.0
        self.unsetCursor()

    # ---- zoom -----------------------------------------------------------
    @property
    def at_fit(self) -> bool:
        return self._at_fit

    def fit_to_window(self) -> None:
        if not self.has_image():
            return
        self._apply_transform(1.0, 0.5, 0.5, at_fit=True, emit=True)

    def _apply_transform(
        self,
        zoom: float,
        norm_x: float,
        norm_y: float,
        at_fit: bool,
        emit: bool,
    ) -> None:
        if not self.has_image():
            return
        self._fit_scale = self._compute_fit_scale()
        target = self._fit_scale if at_fit else max(self._fit_scale, min(zoom, self.MAX_ZOOM))
        self.setTransformationAnchor(QGraphicsView.NoAnchor)
        self.resetTransform()
        self.scale(target, target)
        self.centerOn(
            max(0.0, min(1.0, norm_x)) * self._image.width(),
            max(0.0, min(1.0, norm_y)) * self._image.height(),
        )
        self._at_fit = abs(target - self._fit_scale) < 0.002
        self._apply_cursor()
        if emit:
            self._emit_zoom()

    def zoom_to_percent(self, percent: float) -> None:
        if not self.has_image():
            return
        self._fit_scale = self._compute_fit_scale()
        target = max(self._fit_scale, min(percent / 100.0, self.MAX_ZOOM))
        current = self.transform().m11()
        if current <= 0:
            return
        self.setTransformationAnchor(QGraphicsView.AnchorViewCenter)
        self.scale(target / current, target / current)
        self._at_fit = abs(target - self._fit_scale) < 0.002
        self._apply_cursor()
        self._emit_zoom()
        if target > 1.02:
            self.needs_full.emit()

    def _zoom_by(self, factor: float) -> None:
        if not self.has_image():
            return
        current = self.transform().m11()
        minimum = min(self._fit_scale, 1.0)
        target = max(minimum, min(current * factor, self.MAX_ZOOM))
        if abs(target - current) < 0.00001:
            return
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.scale(target / current, target / current)
        self._at_fit = abs(target - self._fit_scale) < 0.002
        self._apply_cursor()
        self._emit_zoom()
        if target > 1.02:
            self.needs_full.emit()

    def toggle_zoom(self) -> None:
        if not self.has_image():
            return
        if self._at_fit:
            self.zoom_to_percent(100.0)
        else:
            self.fit_to_window()

    def _apply_cursor(self) -> None:
        if not self.has_image():
            self.unsetCursor()
        elif self._at_fit:
            self.setCursor(Qt.ArrowCursor)
        else:
            self.setCursor(Qt.OpenHandCursor)

    def _emit_zoom(self) -> None:
        if self._syncing:
            return
        self.zoom_changed.emit(self.transform().m11() * 100.0, self._at_fit)
        zoom, nx, ny = self.view_state()
        self.view_state_changed.emit(zoom, nx, ny, self._at_fit)

    def view_state(self) -> tuple[float, float, float]:
        if not self.has_image():
            return 1.0, 0.5, 0.5
        center = self.mapToScene(self.viewport().rect().center())
        return (
            self.transform().m11(),
            center.x() / max(1, self._image.width()),
            center.y() / max(1, self._image.height()),
        )

    def apply_view_state(self, zoom: float, norm_x: float, norm_y: float, at_fit: bool) -> None:
        if not self.has_image():
            return
        self._syncing = True
        try:
            self._apply_transform(zoom, norm_x, norm_y, at_fit=at_fit, emit=False)
        finally:
            self._syncing = False

    # ---- events ---------------------------------------------------------
    def wheelEvent(self, event) -> None:  # noqa: N802
        if not self.has_image():
            event.ignore()
            return
        delta = event.angleDelta().y()
        if delta == 0:
            delta = event.pixelDelta().y() * 6
        if delta == 0:
            event.accept()
            return
        steps = delta / 120.0
        factor = 1.22 ** steps
        self._zoom_by(factor)
        event.accept()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self.has_image() and not self._at_fit:
            self._panning = True
            self._last_pos = event.pos()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._panning:
            delta = event.pos() - self._last_pos
            self._last_pos = event.pos()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            self._emit_zoom()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._panning and event.button() == Qt.LeftButton:
            self._panning = False
            self._apply_cursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self.has_image():
            self.toggle_zoom_requested.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.has_image() and self._at_fit:
            QTimer.singleShot(0, self.fit_to_window)
        elif self.has_image():
            self._emit_zoom()

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: N802
        gradient = QRadialGradient(self.viewport().rect().center(), max(self.width(), self.height()) * 0.8)
        gradient.setColorAt(0.0, QColor("#12171D"))
        gradient.setColorAt(0.58, QColor("#0C0F13"))
        gradient.setColorAt(1.0, QColor(BG))
        painter.fillRect(rect, gradient)

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: N802
        if not self.has_image():
            return
        pen = QPen(QColor(78, 89, 103, 110), 1)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(QRectF(0, 0, self._image.width(), self._image.height()))


class LoadingCard(QFrame):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setStyleSheet(
            "QFrame { background: #171C23; border: 1px solid #2C3541; border-radius: 10px; }"
            "QLabel { color: #A6AEBA; background: transparent; border: none; font-size: 12px; }"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 11, 20, 11)
        layout.setSpacing(11)
        self.spinner = Spinner(self, 24)
        layout.addWidget(self.spinner)
        self.label = QLabel("正在载入…", self)
        layout.addWidget(self.label)
        self.adjustSize()

    def set_text(self, text: str) -> None:
        self.label.setText(text)
        self.adjustSize()


class ViewerPage(QWidget):
    prev_requested = pyqtSignal()
    next_requested = pyqtSignal()
    open_folder_requested = pyqtSignal()
    open_files_requested = pyqtSignal()
    zoom_changed = pyqtSignal(float, bool)
    needs_full = pyqtSignal()
    toggle_zoom_requested = pyqtSignal()
    rating_selected = pyqtSignal(int)
    flag_selected = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("ViewerSurface")
        self._has_photo = False

        self._stack = QStackedLayout(self)
        self._stack.setContentsMargins(0, 0, 0, 0)

        self.empty = EmptyState(self)
        self.empty.open_folder.connect(self.open_folder_requested)
        self.empty.open_files.connect(self.open_files_requested)
        self._stack.addWidget(self.empty)

        self.photo_page = QWidget(self)
        self.photo_page.setObjectName("ViewerSurface")
        photo_layout = QVBoxLayout(self.photo_page)
        photo_layout.setContentsMargins(0, 0, 0, 0)
        photo_layout.setSpacing(0)
        self.view = PhotoView(self.photo_page)
        photo_layout.addWidget(self.view)
        self._stack.addWidget(self.photo_page)

        from .compare import CompareView

        self.compare = CompareView(self)
        self._stack.addWidget(self.compare)
        self._stack.setCurrentWidget(self.empty)

        self.prev_button = IconButton(
            "chevron-left", "上一张  ←", self.photo_page, size=42, icon_size=21
        )
        self.prev_button.setObjectName("NavButton")
        self.prev_button.clicked.connect(self.prev_requested)
        self.next_button = IconButton(
            "chevron-right", "下一张  →", self.photo_page, size=42, icon_size=21
        )
        self.next_button.setObjectName("NavButton")
        self.next_button.clicked.connect(self.next_requested)

        self.stage_label = QLabel("", self.photo_page)
        self.stage_label.setObjectName("StageTag")
        self.stage_label.hide()
        self.zoom_label = QLabel("", self.photo_page)
        self.zoom_label.setObjectName("StageTag")
        self.zoom_label.hide()

        self.loading = LoadingCard(self.photo_page)
        self.loading.hide()

        self.rating_bar = RatingBar(self.photo_page)
        self.rating_bar.hide()
        self.rating_bar.rating_clicked.connect(self.rating_selected)
        self.rating_bar.flag_clicked.connect(self.flag_selected)

        self.view.zoom_changed.connect(self._on_zoom)
        self.view.needs_full.connect(self.needs_full)
        self.view.toggle_zoom_requested.connect(self.toggle_zoom_requested)

    def show_empty(self) -> None:
        self._has_photo = False
        self.loading.hide()
        self.loading.spinner.stop()
        self.stage_label.hide()
        self.zoom_label.hide()
        self.rating_bar.hide()
        self.prev_button.hide()
        self.next_button.hide()
        self._stack.setCurrentWidget(self.empty)

    def show_photo(self) -> None:
        self._has_photo = True
        self._stack.setCurrentWidget(self.photo_page)
        self.prev_button.show()
        self.next_button.show()
        self.rating_bar.show()
        self.loading.hide()
        self.loading.spinner.stop()
        self._position_overlays()

    def show_compare(self) -> None:
        self._has_photo = True
        self.loading.hide()
        self.loading.spinner.stop()
        self.stage_label.hide()
        self.zoom_label.hide()
        self.rating_bar.hide()
        self.prev_button.hide()
        self.next_button.hide()
        self._stack.setCurrentWidget(self.compare)
        self.compare.raise_()

    def set_rating_state(self, rating: int, flag: str) -> None:
        self.rating_bar.set_state(rating, flag)

    def set_compare_names(self, name_a: str, name_b: str, loading_a: bool = False, loading_b: bool = False) -> None:
        self.compare.set_names(name_a, name_b, loading_a, loading_b)

    def set_compare_image(self, which: str, image: QImage, preserve: bool = True) -> None:
        self.compare.set_image(which, image, preserve=preserve)

    def set_image(self, image: QImage, preserve_view: bool = False) -> None:
        self.show_photo()
        self.view.set_photo(image, preserve_view=preserve_view)

    def set_stage(self, text: str) -> None:
        if text:
            self.stage_label.setText(text)
            self.stage_label.adjustSize()
            self.stage_label.show()
        else:
            self.stage_label.hide()
        self._position_overlays()

    def set_zoom_text(self, text: str) -> None:
        if text:
            self.zoom_label.setText(text)
            self.zoom_label.adjustSize()
            self.zoom_label.show()
        else:
            self.zoom_label.hide()
        self._position_overlays()

    def set_nav_enabled(self, previous: bool, following: bool) -> None:
        self.prev_button.setEnabled(previous)
        self.next_button.setEnabled(following)

    def set_loading(self, visible: bool, text: str = "正在载入…") -> None:
        if visible:
            self.loading.set_text(text)
            self.loading.adjustSize()
            self.loading.show()
            self.loading.raise_()
            self.loading.spinner.start()
            self._position_loading()
        else:
            self.loading.spinner.stop()
            self.loading.hide()

    def _on_zoom(self, percent: float, at_fit: bool) -> None:
        suffix = " · 适应" if at_fit else ""
        self.set_zoom_text(f"{percent:.0f}%{suffix}")
        self.zoom_changed.emit(percent, at_fit)

    def _position_loading(self) -> None:
        x = (self.photo_page.width() - self.loading.width()) // 2
        y = (self.photo_page.height() - self.loading.height()) // 2
        self.loading.move(max(0, x), max(0, y))

    def _position_overlays(self) -> None:
        width, height = self.photo_page.width(), self.photo_page.height()
        margin = 18
        self.prev_button.move(margin, max(0, (height - self.prev_button.height()) // 2))
        self.next_button.move(
            max(0, width - margin - self.next_button.width()),
            max(0, (height - self.next_button.height()) // 2),
        )
        if self.stage_label.isVisible():
            self.stage_label.move(24, 20)
        if self.zoom_label.isVisible():
            self.zoom_label.move(
                max(0, width - self.zoom_label.width() - 24), 20
            )
        if self.rating_bar.isVisible():
            self.rating_bar.move(24, max(0, height - self.rating_bar.height() - 22))
        self._position_loading()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._position_overlays()
