"""Virtualized bottom filmstrip: RAW+JPEG pairs, ratings, flags and bursts."""

from __future__ import annotations

import os
from typing import Dict, List, Optional

from PyQt5.QtCore import QAbstractListModel, QItemSelectionModel, QModelIndex, QPoint, QRectF, QSize, Qt, QTimer, QMimeData, QUrl, pyqtSignal
from PyQt5.QtGui import QColor, QDrag, QFont, QPainter, QPainterPath, QPen, QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QListView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
)

from ..catalog import PhotoEntry
from ..filetypes import is_raw
from .icons import icon
from .theme import ACCENT, TEXT_DIM, TEXT_MUTED

INTERNAL_MIME = "application/x-imageview-entry"

EntryRole = Qt.UserRole + 1
PathRole = Qt.UserRole + 2
BadgeRole = Qt.UserRole + 3
ThumbRole = Qt.UserRole + 4
RawRole = Qt.UserRole + 5
SequenceRole = Qt.UserRole + 6
RatingRole = Qt.UserRole + 7
FlagRole = Qt.UserRole + 8
BurstRole = Qt.UserRole + 9
BurstPosRole = Qt.UserRole + 10
PairRole = Qt.UserRole + 11

ITEM_WIDTH = 108
ITEM_HEIGHT = 90
GRID_SPACING = 5


class FilmstripModel(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._entries: List[PhotoEntry] = []
        self._thumbs: Dict[str, QPixmap] = {}
        self._ratings: Dict[str, int] = {}
        self._flags: Dict[str, str] = {}

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._entries)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self._entries)):
            return None
        entry = self._entries[index.row()]
        primary = entry.primary
        if role == Qt.DisplayRole:
            return entry.display_name
        if role == EntryRole:
            return entry
        if role == PathRole:
            return primary
        if role == BadgeRole:
            return entry.badge
        if role == ThumbRole:
            return self._thumbs.get(primary)
        if role == RawRole:
            return is_raw(primary)
        if role == SequenceRole:
            return index.row() + 1
        if role == RatingRole:
            return self._ratings.get(primary, 0)
        if role == FlagRole:
            return self._flags.get(primary, "")
        if role == BurstRole:
            return entry.burst_size
        if role == BurstPosRole:
            return entry.burst_index
        if role == PairRole:
            return entry.is_pair
        if role == Qt.ToolTipRole:
            return "\n".join(entry.paths)
        return None

    def flags(self, index: QModelIndex):
        if not index.isValid():
            return Qt.NoItemFlags
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled

    def set_entries(
        self,
        entries: List[PhotoEntry],
        ratings: Optional[Dict[str, int]] = None,
        flags: Optional[Dict[str, str]] = None,
    ) -> None:
        self.beginResetModel()
        self._entries = list(entries)
        if ratings is not None:
            self._ratings.update(ratings)
        if flags is not None:
            self._flags.update(flags)
        self.endResetModel()

    def entry_at(self, row: int) -> Optional[PhotoEntry]:
        if 0 <= row < len(self._entries):
            return self._entries[row]
        return None

    def path_at(self, row: int) -> Optional[str]:
        entry = self.entry_at(row)
        return entry.primary if entry is not None else None

    def row_for_path(self, path: str) -> int:
        for index, entry in enumerate(self._entries):
            if entry.contains(path):
                return index
        return -1

    def paths(self) -> List[str]:
        return [entry.primary for entry in self._entries]

    def entries(self) -> List[PhotoEntry]:
        return list(self._entries)

    def set_thumbnail(self, path: str, image) -> None:
        row = self.row_for_path(path)
        if row < 0:
            return
        entry = self._entries[row]
        if isinstance(image, QPixmap):
            pixmap = image
        else:
            pixmap = QPixmap.fromImage(image)
        self._thumbs[entry.primary] = pixmap
        index = self.index(row, 0)
        self.dataChanged.emit(index, index, [ThumbRole])

    def set_rating(self, path: str, rating: int, flag: str) -> None:
        row = self.row_for_path(path)
        if row < 0:
            return
        primary = self._entries[row].primary
        self._ratings[primary] = max(0, min(5, int(rating)))
        self._flags[primary] = flag if flag in ("pick", "reject") else ""
        index = self.index(row, 0)
        self.dataChanged.emit(index, index, [RatingRole, FlagRole])

    def refresh(self) -> None:
        if not self._entries:
            return
        self.dataChanged.emit(self.index(0, 0), self.index(len(self._entries) - 1, 0))

    def remove_rows(self, rows: List[int]) -> None:
        if not rows:
            return
        remove = set(rows)
        self.beginResetModel()
        self._entries = [entry for index, entry in enumerate(self._entries) if index not in remove]
        self.endResetModel()


class FilmstripDelegate(QStyledItemDelegate):
    def __init__(self, view: "FilmstripView"):
        super().__init__(view)
        self.view = view
        self._check = icon("check", "#1B1208", 10, active_color="#1B1208").pixmap(10, 10)

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(ITEM_WIDTH, ITEM_HEIGHT)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(option.rect).adjusted(1.5, 1.5, -1.5, -1.5)
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        current = index == self.view.currentIndex()

        thumb = index.data(ThumbRole)
        badge = index.data(BadgeRole) or ""
        sequence = index.data(SequenceRole) or 0
        rating = int(index.data(RatingRole) or 0)
        flag = index.data(FlagRole) or ""
        burst = int(index.data(BurstRole) or 0)
        burst_pos = int(index.data(BurstPosRole) or 0)

        if current:
            fill = QColor("#241D16")
            border = QColor(ACCENT)
            width = 2.0
        elif selected:
            fill = QColor("#211D18")
            border = QColor("#7E5732")
            width = 1.2
        elif hover:
            fill = QColor("#1A2028")
            border = QColor("#333C48")
            width = 1.0
        else:
            fill = QColor("#14181E") if option.state & QStyle.State_Enabled else QColor("#111419")
            border = QColor("#20262F")
            width = 1.0

        path_rect = QPainterPath()
        path_rect.addRoundedRect(rect, 7, 7)
        painter.fillPath(path_rect, fill)
        painter.setPen(QPen(border, width))
        painter.drawPath(path_rect)

        if flag:
            color = QColor("#69C18B") if flag == "pick" else QColor("#E16A62")
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(QRectF(rect.left() + 1, rect.top() + 7, 2.4, rect.height() - 14), 1.2, 1.2)

        image_rect = QRectF(rect.left() + 5, rect.top() + 5, rect.width() - 10, rect.height() - 27)
        clip = QPainterPath()
        clip.addRoundedRect(image_rect, 5, 5)
        painter.save()
        painter.setClipPath(clip)
        painter.fillRect(image_rect, QColor("#090B0E"))
        if isinstance(thumb, QPixmap) and not thumb.isNull():
            if flag == "reject":
                painter.setOpacity(0.42)
            scaled = thumb.scaled(
                int(image_rect.width() * 2),
                int(image_rect.height() * 2),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
            scaled.setDevicePixelRatio(2.0)
            draw_w = min(scaled.width() / 2.0, image_rect.width())
            draw_h = min(scaled.height() / 2.0, image_rect.height())
            x = image_rect.center().x() - draw_w / 2.0
            y = image_rect.center().y() - draw_h / 2.0
            painter.drawPixmap(QRectF(x, y, draw_w, draw_h).toRect(), scaled)
            painter.setOpacity(1.0)
        else:
            painter.setPen(QColor("#3C4653"))
            font = QFont("Segoe UI", 11)
            font.setWeight(QFont.DemiBold)
            painter.setFont(font)
            painter.drawText(image_rect, Qt.AlignCenter, badge)
            painter.setPen(QPen(QColor("#252C35"), 1))
            painter.drawLine(
                QPoint(int(image_rect.left() + 12), int(image_rect.center().y() + 15)),
                QPoint(int(image_rect.right() - 12), int(image_rect.center().y() + 15)),
            )
        painter.restore()

        if burst > 0:
            pill = QRectF(rect.left() + 8, rect.top() + 8, 26, 14)
            painter.setPen(QPen(QColor("#6B4B2A"), 1))
            painter.setBrush(QColor("#2A2116"))
            painter.drawRoundedRect(pill, 4, 4)
            font = QFont("Segoe UI", 6, QFont.Bold)
            painter.setFont(font)
            painter.setPen(QColor("#E8B36F"))
            painter.drawText(pill, Qt.AlignCenter, f"B{burst}")
            if burst_pos == 1:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(ACCENT))
                painter.drawEllipse(QRectF(pill.right() - 4, pill.top() - 2, 4, 4))

        # Sequence number, rating and extension badge.
        number_rect = QRectF(rect.left() + 8, rect.bottom() - 20, 30, 15)
        font = QFont("Consolas", 8)
        font.setWeight(QFont.Medium)
        painter.setFont(font)
        painter.setPen(QColor(TEXT_MUTED) if not current else QColor(ACCENT))
        painter.drawText(number_rect, Qt.AlignLeft | Qt.AlignVCenter, f"{sequence:03d}")

        if rating:
            star_font = QFont("Segoe UI Symbol", 7)
            star_font.setWeight(QFont.DemiBold)
            painter.setFont(star_font)
            painter.setPen(QColor(ACCENT))
            painter.drawText(
                QRectF(rect.left() + 34, rect.bottom() - 20, 30, 15),
                Qt.AlignCenter,
                f"★{rating}",
            )

        badge_font = QFont("Segoe UI", 7)
        badge_font.setWeight(QFont.Bold)
        painter.setFont(badge_font)
        painter.setPen(QColor(TEXT_DIM) if not current else QColor(ACCENT))
        painter.drawText(
            QRectF(rect.right() - 44, rect.bottom() - 20, 36, 15),
            Qt.AlignRight | Qt.AlignVCenter,
            badge,
        )

        if selected and current:
            circle = QRectF(rect.right() - 23, rect.top() + 10, 14, 14)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(ACCENT))
            painter.drawEllipse(circle)
            painter.drawPixmap(int(circle.center().x() - 5), int(circle.center().y() - 5), self._check)
        elif selected:
            circle = QRectF(rect.right() - 22, rect.top() + 9, 13, 13)
            painter.setPen(QPen(QColor(ACCENT), 1.4))
            painter.setBrush(QColor("#1A1712"))
            painter.drawEllipse(circle)
            painter.setBrush(QColor(ACCENT))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(circle.adjusted(3.3, 3.3, -3.3, -3.3))

        painter.restore()


class FilmstripView(QListView):
    visible_range_changed = pyqtSignal(int, int)
    drag_started = pyqtSignal(str, str)
    drag_finished = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("FilmstripView")
        self.setViewMode(QListView.IconMode)
        self.setFlow(QListView.LeftToRight)
        self.setWrapping(False)
        self.setResizeMode(QListView.Adjust)
        self.setUniformItemSizes(True)
        self.setGridSize(QSize(ITEM_WIDTH + GRID_SPACING, ITEM_HEIGHT))
        self.setSpacing(2)
        self.setMovement(QListView.Static)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.NoFrame)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragOnly)
        self.setDefaultDropAction(Qt.CopyAction)
        self.setToolTip("单击切换照片；拖到画面左/右半边可进入或替换双图对比")
        self.setItemDelegate(FilmstripDelegate(self))
        self._range_timer = QTimer(self)
        self._range_timer.setSingleShot(True)
        self._range_timer.setInterval(70)
        self._range_timer.timeout.connect(self._emit_visible_range)
        self.horizontalScrollBar().valueChanged.connect(lambda _v: self._range_timer.start())
        self.setMinimumHeight(ITEM_HEIGHT + 28)
        self.setMaximumHeight(ITEM_HEIGHT + 30)
        self._drag_anchor_path = ""

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self._drag_anchor_path = ""
        if event.button() == Qt.LeftButton:
            index = self.indexAt(event.pos())
            if index.isValid():
                current = self.currentIndex()
                if index != current:
                    model = self.model()
                    previous = model.entry_at(current.row()) if current.isValid() and isinstance(model, FilmstripModel) else None
                    self._drag_anchor_path = previous.primary if previous is not None else ""
        super().mousePressEvent(event)

    def set_model(self, model: FilmstripModel) -> None:
        self.setModel(model)
        self.selectionModel().currentChanged.connect(lambda *_: self._range_timer.start())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._range_timer.start()

    def visible_range(self) -> tuple[int, int]:
        model = self.model()
        if model is None or model.rowCount() == 0:
            return -1, -1
        y = self.viewport().height() // 2
        first = self.indexAt(QPoint(3, y))
        last = self.indexAt(QPoint(max(3, self.viewport().width() - 4), y))
        if not first.isValid():
            first = model.index(0, 0)
        if not last.isValid():
            last = first
        left = max(0, first.row() - 4)
        right = min(model.rowCount() - 1, last.row() + 6)
        return left, right

    def _emit_visible_range(self) -> None:
        left, right = self.visible_range()
        if left >= 0:
            self.visible_range_changed.emit(left, right)

    def selected_rows(self) -> List[int]:
        selection = self.selectionModel()
        if selection is None:
            return []
        return sorted(index.row() for index in selection.selectedIndexes())

    def selected_entries(self) -> List[PhotoEntry]:
        model = self.model()
        if not isinstance(model, FilmstripModel):
            return []
        return [entry for row in self.selected_rows() if (entry := model.entry_at(row)) is not None]

    def set_current_row(self, row: int, clear_selection: bool = True) -> None:
        model = self.model()
        if model is None or not (0 <= row < model.rowCount()):
            return
        index = model.index(row, 0)
        if clear_selection:
            self.selectionModel().setCurrentIndex(
                index,
                QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows,
            )
        else:
            self.selectionModel().setCurrentIndex(index, QItemSelectionModel.NoUpdate)
        self.scrollTo(index, QAbstractItemView.EnsureVisible)

    def refresh_visible_range(self) -> None:
        self._range_timer.start()

    def startDrag(self, supported_actions) -> None:  # noqa: N802
        index = self.currentIndex()
        model = self.model()
        if not index.isValid() or not isinstance(model, FilmstripModel):
            return
        entry = model.entry_at(index.row())
        if entry is None:
            return
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(entry.primary)])
        mime.setData(INTERNAL_MIME, entry.primary.encode("utf-8"))
        self.drag_started.emit(entry.primary, self._drag_anchor_path)
        drag = QDrag(self)
        drag.setMimeData(mime)
        thumb = model.data(index, ThumbRole)
        if isinstance(thumb, QPixmap) and not thumb.isNull():
            preview = thumb.scaled(108, 84, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            drag.setPixmap(preview)
            drag.setHotSpot(QPoint(preview.width() // 2, preview.height() // 2))
        drag.exec_(Qt.CopyAction)
        self._drag_anchor_path = ""
        self.drag_finished.emit()
