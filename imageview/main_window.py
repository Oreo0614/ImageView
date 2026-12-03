"""ImageView main window: culling, ratings, pairs, bursts and compare."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Dict, List, Optional

from PyQt5.QtCore import QPoint, QRect, QSettings, Qt, QTimer, QUrl
from PyQt5.QtGui import QDesktopServices, QIcon, QKeySequence, QPixmap
from PyQt5.QtWidgets import (
    QAction,
    QActionGroup,
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QShortcut,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .bursts import BurstResult, BurstSignals, BurstTask
from .catalog import PhotoEntry, find_entry
from .filetypes import (
    APP_NAME,
    APP_VERSION,
    FILE_DIALOG_FILTER,
    ORG_NAME,
    format_badge,
    is_raw,
)
from .loader import ImageData, ImageLoadManager
from .memory import full_cache_budget_bytes, memory_tier_name, total_ram_gb
from .session import (
    SessionScanSignals,
    SessionSpec,
    paths_from_urls,
    scan_session_async,
)
from .single_instance import send_to_existing
from .ui.compare import CompareDropOverlay
from .ui.filmstrip import INTERNAL_MIME, FilmstripModel, FilmstripView
from .ui.info_panel import InfoPanel
from .ui.icons import icon
from .ui.theme import (
    ACCENT,
    BORDER,
    TEXT,
    TEXT_DIM,
    TEXT_MUTED,
    enable_dark_title_bar,
    resource_path,
)
from .ui.viewer import ViewerPage
from .ui.widgets import DropOverlay, ElidedLabel, IconButton, TextButton, Toast
from .util.trash import move_to_recycle_bin
from .winreg_assoc import (
    is_registered,
    register_file_association,
    unregister_file_association,
)
from .xmp import RatingInfo, RatingStore

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self, initial_inputs: Optional[List[str]] = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(resource_path("assets/app.ico")))
        self.setMinimumSize(1024, 640)
        self.setAcceptDrops(True)
        self._settings = QSettings(ORG_NAME, APP_NAME)
        self._spec: Optional[SessionSpec] = None
        self._entries: List[PhotoEntry] = []
        self._visible_entries: List[PhotoEntry] = []
        self._last_inputs: List[str] = []
        self._last_focus: Optional[str] = None
        self._scan_token = 0
        self._scan_pending: tuple[List[str], Optional[str]] = ([], None)
        self._scan_signals = SessionScanSignals(self)
        self._scan_signals.ready.connect(self._on_scan_ready)
        self._scan_signals.failed.connect(self._on_scan_failed)
        self._current_row = -1
        self._current_entry: Optional[PhotoEntry] = None
        self._current_data: Optional[ImageData] = None
        self._load_token = 0
        self._full_pending = False
        self._high_quality = True
        self._thumb_requested: set[str] = set()
        self._prefetched: set[str] = set()
        self._syncing_info = False
        self._syncing_compare = False
        self._first_show = True
        self._last_dir = str(Path.home() / "Pictures")

        self._ratings = RatingStore()
        self._min_rating = 0
        self._flag_filter = ""
        self._pair_raw_jpeg = True
        self._burst_enabled = True
        self._burst_token = 0

        self._compare_active = False
        self._compare_a: Optional[PhotoEntry] = None
        self._compare_b: Optional[PhotoEntry] = None
        self._compare_seq = 0
        self._compare_tokens: Dict[str, int] = {}
        self._compare_images: Dict[str, ImageData] = {}
        self._compare_full_pending: set[str] = set()
        self._drag_entry: Optional[PhotoEntry] = None
        self._drag_anchor: Optional[PhotoEntry] = None
        self._pending_compare_click_row = -1

        self.manager = ImageLoadManager(
            self,
            full_cache_bytes=full_cache_budget_bytes(),
        )
        self.model = FilmstripModel(self)

        self._full_timer = QTimer(self)
        self._full_timer.setSingleShot(True)
        self._full_timer.setInterval(420)
        self._full_timer.timeout.connect(self._request_full)
        self._prefetch_timer = QTimer(self)
        self._prefetch_timer.setSingleShot(True)
        self._prefetch_timer.setInterval(650)
        self._prefetch_timer.timeout.connect(self._prefetch_neighbors)
        self._full_prefetch_timer = QTimer(self)
        self._full_prefetch_timer.setSingleShot(True)
        self._full_prefetch_timer.setInterval(1800)
        self._full_prefetch_timer.timeout.connect(self._prefetch_full_next)
        self._compare_full_timer = QTimer(self)
        self._compare_full_timer.setSingleShot(True)
        self._compare_full_timer.setInterval(500)
        self._compare_full_timer.timeout.connect(self._request_compare_full)

        self._burst_pool = None
        self._burst_signals = BurstSignals(self)
        self._burst_signals.ready.connect(self._on_burst_ready)
        self._burst_signals.failed.connect(self._on_burst_failed)

        self._build_ui()
        self._build_actions()
        self._wire()
        self._restore_settings()
        self._show_empty()
        if initial_inputs:
            QTimer.singleShot(0, lambda: self.open_inputs(initial_inputs))
        QTimer.singleShot(1200, self._maybe_register_association)
        logger.info(
            "ImageView %s started (RAM %.1f GB, %s tier, full cache %.0f MB)",
            APP_VERSION,
            total_ram_gb(),
            memory_tier_name(),
            self.manager.full_cache_bytes_limit / (1024 * 1024),
        )

    # ---------------------------------------------------------------- UI --
    def _logo_pixmap(self) -> QPixmap:
        path = resource_path("assets/logo_64.png")
        pixmap = QPixmap(path)
        if pixmap.isNull():
            return icon("aperture", ACCENT, 60).pixmap(60, 60)
        pixmap.setDevicePixelRatio(2.0)
        return pixmap

    def _build_ui(self) -> None:
        root = QWidget(self)
        root.setObjectName("Root")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._build_topbar(root))
        body = QWidget(root)
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        self.viewer = ViewerPage(body)
        self.info_panel = InfoPanel(body)
        body_layout.addWidget(self.viewer, 1)
        body_layout.addWidget(self.info_panel, 0)
        layout.addWidget(body, 1)
        layout.addWidget(self._build_filmstrip(root))

        self.compare_drop_overlay = CompareDropOverlay(self.viewer)
        self.compare_drop_overlay.hide()
        self.toast = Toast(self)
        self.drop_overlay = DropOverlay(self)

    def _build_topbar(self, parent: QWidget) -> QWidget:
        bar = QFrame(parent)
        bar.setObjectName("TopBar")
        bar.setFixedHeight(68)
        row = QHBoxLayout(bar)
        row.setContentsMargins(18, 0, 14, 0)
        row.setSpacing(7)

        logo = QLabel(bar)
        logo.setPixmap(self._logo_pixmap())
        logo.setFixedSize(32, 32)
        logo.setScaledContents(False)
        row.addWidget(logo)

        brand = QWidget(bar)
        brand_layout = QVBoxLayout(brand)
        brand_layout.setContentsMargins(0, 0, 0, 0)
        brand_layout.setSpacing(0)
        wordmark = QLabel("ImageView", brand)
        wordmark.setObjectName("Wordmark")
        sub = QLabel("RAW CULLING", brand)
        sub.setObjectName("WordmarkSub")
        brand_layout.addWidget(wordmark)
        brand_layout.addWidget(sub)
        row.addWidget(brand)

        divider = QFrame(bar)
        divider.setFixedSize(1, 26)
        divider.setStyleSheet(f"background: {BORDER}; border: none;")
        row.addSpacing(2)
        row.addWidget(divider)
        row.addSpacing(5)

        file_block = QWidget(bar)
        file_block.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        file_layout = QVBoxLayout(file_block)
        file_layout.setContentsMargins(0, 0, 0, 0)
        file_layout.setSpacing(1)
        self.folder_label = ElidedLabel("未打开文件夹", file_block, Qt.ElideMiddle)
        self.folder_label.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10px;")
        self.folder_label.setMinimumWidth(60)
        self.folder_label.setMaximumWidth(420)
        self.file_label = ElidedLabel("拖入照片或文件夹开始", file_block, Qt.ElideMiddle)
        self.file_label.setStyleSheet(f"color: {TEXT}; font-size: 12px; font-weight: 600;")
        self.file_label.setMinimumWidth(60)
        self.file_label.setMaximumWidth(420)
        file_layout.addWidget(self.folder_label)
        file_layout.addWidget(self.file_label)
        row.addWidget(file_block, 1)

        self.counter_label = QLabel("0 / 0", bar)
        self.counter_label.setObjectName("Counter")
        self.counter_label.setTextFormat(Qt.RichText)
        self.counter_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.counter_label.setFixedWidth(78)
        row.addWidget(self.counter_label)

        self.open_button = TextButton("打开文件夹", "folder-open", "Primary", bar)
        self.open_button.setFixedWidth(110)
        self.open_button.setToolTip("打开文件夹  Ctrl+Shift+O")
        row.addWidget(self.open_button)

        self.filter_button = IconButton("filter", "按星级筛选", bar, checkable=True)
        row.addWidget(self.filter_button)

        self.compare_button = IconButton("compare", "双图对比  C", bar, checkable=True)
        row.addWidget(self.compare_button)

        self.info_button = IconButton("info", "显示 / 隐藏信息面板  I", bar, checkable=True)
        self.info_button.setChecked(True)
        row.addWidget(self.info_button)

        self.fit_button = IconButton("fit", "适应窗口  Space", bar)
        row.addWidget(self.fit_button)

        self.actual_button = QPushButton("1:1", bar)
        self.actual_button.setObjectName("Ghost")
        self.actual_button.setFixedSize(42, 36)
        self.actual_button.setCursor(Qt.PointingHandCursor)
        self.actual_button.setFocusPolicy(Qt.NoFocus)
        self.actual_button.setToolTip("实际像素 1:1  Ctrl+1")
        row.addWidget(self.actual_button)

        self.trash_button = IconButton("trash", "移入回收站  Delete", bar, danger=True)
        row.addWidget(self.trash_button)

        self.more_button = IconButton("more", "更多", bar)
        row.addWidget(self.more_button)
        return bar

    def _build_filmstrip(self, parent: QWidget) -> QWidget:
        frame = QFrame(parent)
        frame.setObjectName("Filmstrip")
        frame.setFixedHeight(130)
        wrap = QVBoxLayout(frame)
        wrap.setContentsMargins(0, 0, 0, 4)
        wrap.setSpacing(0)

        header = QWidget(frame)
        header.setFixedHeight(25)
        header_row = QHBoxLayout(header)
        header_row.setContentsMargins(16, 0, 16, 0)
        header_row.setSpacing(8)
        self.strip_count = QLabel("0 张", header)
        self.strip_count.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10px;")
        header_row.addWidget(self.strip_count)
        header_row.addStretch(1)
        self.selection_label = QLabel("", header)
        self.selection_label.setStyleSheet(f"color: {ACCENT}; font-size: 10px; font-weight: 600;")
        self.selection_label.hide()
        header_row.addWidget(self.selection_label)
        wrap.addWidget(header)

        self.strip = FilmstripView(frame)
        self.strip.set_model(self.model)
        wrap.addWidget(self.strip, 1)
        self.filmstrip = frame
        return frame

    def _build_actions(self) -> None:
        self.act_open_files = QAction(icon("image", TEXT_DIM, 18), "打开照片…", self)
        self.act_open_folder = QAction(icon("folder-open", TEXT_DIM, 18), "打开文件夹…", self)
        self.act_refresh = QAction(icon("refresh", TEXT_DIM, 18), "刷新文件夹", self)
        self.act_reveal = QAction(icon("external", TEXT_DIM, 18), "在资源管理器中显示", self)
        self.act_info = QAction(icon("info", TEXT_DIM, 18), "显示信息面板", self)
        self.act_info.setCheckable(True)
        self.act_info.setChecked(True)
        self.act_high_quality = QAction(icon("zap", ACCENT, 18), "高质量 RAW 解码", self)
        self.act_high_quality.setCheckable(True)
        self.act_pair = QAction("RAW+JPEG 自动配对", self)
        self.act_pair.setCheckable(True)
        self.act_burst = QAction("连拍自动分组", self)
        self.act_burst.setCheckable(True)
        self.act_compare = QAction(icon("compare", TEXT_DIM, 18), "双图对比", self)
        self.act_compare.setCheckable(True)
        self.act_clear_cache = QAction(icon("broom", TEXT_DIM, 18), "清理缩略图缓存", self)
        self.act_register = QAction(icon("check", TEXT_DIM, 18), "加入右键“打开方式”", self)
        self.act_unregister = QAction("从右键菜单移除", self)
        self.act_about = QAction("关于 ImageView", self)
        self.act_quit = QAction("退出", self)

        self.act_open_files.triggered.connect(self.open_files_dialog)
        self.act_open_folder.triggered.connect(self.open_folder_dialog)
        self.act_refresh.triggered.connect(self.refresh_session)
        self.act_reveal.triggered.connect(self.reveal_current)
        self.act_info.toggled.connect(self._set_info_visible)
        self.act_high_quality.toggled.connect(self._set_high_quality)
        self.act_pair.toggled.connect(self._set_pairing)
        self.act_burst.toggled.connect(self._set_burst_grouping)
        self.act_compare.toggled.connect(self._toggle_compare)
        self.act_clear_cache.triggered.connect(self.clear_thumbnail_cache)
        self.act_register.triggered.connect(self.register_association)
        self.act_unregister.triggered.connect(self.unregister_association)
        self.act_about.triggered.connect(self.show_about)
        self.act_quit.triggered.connect(self.close)

        self.filter_menu = QMenu(self)
        self.filter_group = QActionGroup(self)
        self.filter_group.setExclusive(True)
        self._filter_actions = {}
        for value, label in (
            (0, "全部星级"),
            (1, "★ ≥ 1"),
            (2, "★ ≥ 2"),
            (3, "★ ≥ 3"),
            (4, "★ ≥ 4"),
            (5, "★ ≥ 5"),
        ):
            action = QAction(label, self)
            action.setCheckable(True)
            action.triggered.connect(lambda _checked=False, value=value: self._set_min_rating(value))
            self.filter_group.addAction(action)
            self.filter_menu.addAction(action)
            self._filter_actions[value] = action

        self.filter_menu.addSeparator()
        self.flag_filter_group = QActionGroup(self)
        self.flag_filter_group.setExclusive(True)
        self._flag_filter_actions = {}
        for value, label in (
            ("", "全部旗标"),
            ("pick", "仅留用"),
            ("reject", "仅淘汰"),
            ("none", "未标记"),
        ):
            action = QAction(label, self)
            action.setCheckable(True)
            action.triggered.connect(lambda _checked=False, value=value: self._set_flag_filter(value))
            self.flag_filter_group.addAction(action)
            self.filter_menu.addAction(action)
            self._flag_filter_actions[value] = action
        self.filter_menu.addSeparator()
        self.act_clear_filters = QAction("清除全部筛选", self)
        self.act_clear_filters.triggered.connect(self._clear_filters)
        self.filter_menu.addAction(self.act_clear_filters)

        self.more_menu = QMenu(self)
        self.more_menu.addAction(self.act_open_files)
        self.more_menu.addAction(self.act_open_folder)
        self.more_menu.addSeparator()
        self.more_menu.addAction(self.act_refresh)
        self.more_menu.addAction(self.act_reveal)
        self.more_menu.addSeparator()
        self.more_menu.addAction(self.act_compare)
        self.more_menu.addAction(self.act_pair)
        self.more_menu.addAction(self.act_burst)
        self.more_menu.addAction(self.act_high_quality)
        self.more_menu.addAction(self.act_info)
        self.more_menu.addSeparator()
        self.more_menu.addAction(self.act_clear_cache)
        self.more_menu.addAction(self.act_register)
        self.more_menu.addAction(self.act_unregister)
        self.more_menu.addSeparator()
        self.more_menu.addAction(self.act_about)
        self.more_menu.addAction(self.act_quit)

        self._create_shortcuts()

    def _create_shortcuts(self) -> None:
        self._shortcuts = []
        bindings = [
            ("Left", self.previous_image),
            ("Right", self.next_image),
            ("Delete", self.delete_selected),
            ("Space", self._toggle_view_zoom),
            ("I", lambda: self._set_info_visible(not self.info_panel.isVisible())),
            ("F11", self.toggle_fullscreen),
            ("Escape", self._on_escape),
            ("Ctrl+O", self.open_files_dialog),
            ("Ctrl+Shift+O", self.open_folder_dialog),
            ("F5", self.refresh_session),
            ("Ctrl+1", self._actual_pixels),
            ("C", self._toggle_compare),
            ("Return", self._swap_if_compare),
            ("Ctrl+Left", lambda: self.jump_burst(-1)),
            ("Ctrl+Right", lambda: self.jump_burst(1)),
            ("P", lambda: self._set_flag("pick", toggle=True)),
            ("X", lambda: self._set_flag("reject", toggle=True)),
            ("U", lambda: self._set_flag("", toggle=False)),
            ("0", lambda: self._set_rating(0)),
        ]
        for value in range(1, 6):
            bindings.append((str(value), lambda value=value: self._set_rating(value)))
        for keys, handler in bindings:
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.setContext(Qt.WindowShortcut)
            shortcut.activated.connect(handler)
            self._shortcuts.append(shortcut)

    def _wire(self) -> None:
        self.open_button.clicked.connect(self.open_folder_dialog)
        self.filter_button.clicked.connect(self._show_filter_menu)
        self.compare_button.toggled.connect(self._on_compare_button)
        self.info_button.clicked.connect(self._on_info_button_clicked)
        self.fit_button.clicked.connect(self._fit_current_view)
        self.actual_button.clicked.connect(self._actual_pixels)
        self.trash_button.clicked.connect(self.delete_selected)
        self.more_button.clicked.connect(self._show_more_menu)

        self.info_panel.close_requested.connect(lambda: self._set_info_visible(False))
        self.info_panel.reveal_requested.connect(lambda path: self._reveal_path(path))
        self.viewer.prev_requested.connect(self.previous_image)
        self.viewer.next_requested.connect(self.next_image)
        self.viewer.open_folder_requested.connect(self.open_folder_dialog)
        self.viewer.open_files_requested.connect(self.open_files_dialog)
        self.viewer.zoom_changed.connect(self._on_zoom_changed)
        self.viewer.needs_full.connect(self._on_needs_full)
        self.viewer.toggle_zoom_requested.connect(self._toggle_view_zoom)
        self.viewer.rating_selected.connect(lambda value: self._set_rating(value, toggle=True))
        self.viewer.flag_selected.connect(lambda flag: self._set_flag(flag, toggle=False))
        self.viewer.compare.close_requested.connect(self.exit_compare)
        self.viewer.compare.swap_requested.connect(self.swap_compare)
        self.viewer.compare.needs_full.connect(self._on_compare_needs_full)

        self.strip.selectionModel().currentChanged.connect(self._on_strip_current)
        self.strip.selectionModel().selectionChanged.connect(self._on_selection_changed)
        self.strip.visible_range_changed.connect(self._ensure_thumbs)
        self.strip.clicked.connect(self._on_strip_clicked)
        self.strip.drag_started.connect(self._on_drag_started)
        self.strip.drag_finished.connect(self._on_drag_finished)

        self.manager.preview_ready.connect(self._on_preview_ready)
        self.manager.preview_failed.connect(self._on_preview_failed)
        self.manager.full_ready.connect(self._on_full_ready)
        self.manager.full_failed.connect(self._on_full_failed)
        self.manager.thumb_ready.connect(self._on_thumb_ready)
        self.manager.thumb_failed.connect(self._on_thumb_failed)

    # ------------------------------------------------------------- settings --
    def _restore_settings(self) -> None:
        geometry = self._settings.value("window/geometry")
        if geometry:
            self.restoreGeometry(geometry)
        else:
            screen = QApplication.primaryScreen().availableGeometry()
            width = min(1480, max(1024, screen.width() - 90))
            height = min(900, max(640, screen.height() - 90))
            self.resize(width, height)
            self.move(
                screen.x() + (screen.width() - width) // 2,
                screen.y() + (screen.height() - height) // 2,
            )
        info_visible = self._settings.value("ui/info_visible", True, type=bool)
        self._high_quality = self._settings.value("raw/high_quality", True, type=bool)
        self._min_rating = int(self._settings.value("view/min_rating", 0, type=int))
        self._flag_filter = self._settings.value("view/flag_filter", "", type=str)
        if self._flag_filter not in ("", "pick", "reject", "none"):
            self._flag_filter = ""
        self._pair_raw_jpeg = self._settings.value("view/pair_raw_jpeg", True, type=bool)
        self._burst_enabled = self._settings.value("view/burst_groups", True, type=bool)
        self._last_dir = self._settings.value("paths/last_dir", self._last_dir, type=str)

        for action, value in (
            (self.act_high_quality, self._high_quality),
            (self.act_pair, self._pair_raw_jpeg),
            (self.act_burst, self._burst_enabled),
        ):
            action.blockSignals(True)
            action.setChecked(value)
            action.blockSignals(False)
        self.filter_button.blockSignals(True)
        self.filter_button.setChecked(self._filter_active())
        self.filter_button.blockSignals(False)
        self._update_filter_action_checks()
        self._update_filter_tooltip()
        self._set_info_visible(info_visible, persist=False)

    def _save_settings(self) -> None:
        self._settings.setValue("window/geometry", self.saveGeometry())
        self._settings.setValue("ui/info_visible", self.info_panel.isVisible())
        self._settings.setValue("raw/high_quality", self._high_quality)
        self._settings.setValue("view/min_rating", self._min_rating)
        self._settings.setValue("view/flag_filter", self._flag_filter)
        self._settings.setValue("view/pair_raw_jpeg", self._pair_raw_jpeg)
        self._settings.setValue("view/burst_groups", self._burst_enabled)
        self._settings.setValue("paths/last_dir", self._last_dir)
        self._settings.sync()

    # ----------------------------------------------------------- session ----
    def open_inputs(self, inputs: List[str], focus: Optional[str] = None) -> None:
        inputs = [path for path in inputs if path]
        if not inputs:
            self._show_empty()
            return
        self._scan_token += 1
        token = self._scan_token
        pairs = self._pair_raw_jpeg
        self._scan_pending = (list(inputs), focus)
        self.toast.popup("正在扫描照片…", "info", 1400)
        threading.Thread(
            target=scan_session_async,
            args=(list(inputs), focus, pairs, token, self._scan_signals),
            daemon=True,
            name="ImageViewScan",
        ).start()

    def _on_scan_failed(self, token: int, message: str) -> None:
        if token != self._scan_token:
            return
        self.toast.popup(f"扫描失败：{message}", "danger", 3600)

    def _on_scan_ready(self, token: int, spec: SessionSpec) -> None:
        if token != self._scan_token:
            return
        inputs, focus = self._scan_pending
        if not spec.entries:
            self.toast.popup("没有找到支持的图片", "info", 2200)
            if self._spec is None:
                self._show_empty()
            return

        self.exit_compare(restore=False)
        self._load_token += 1
        self._full_timer.stop()
        self._prefetch_timer.stop()
        self._full_prefetch_timer.stop()
        self._compare_full_timer.stop()
        self._full_pending = False
        self._current_data = None
        self._current_entry = None
        self._current_row = -1
        self._spec = spec
        self._entries = list(spec.entries)
        self._last_inputs = list(inputs)
        self._last_focus = focus
        self._prefetched.clear()
        self._thumb_requested.clear()

        self.folder_label.setText(spec.label or spec.folder_display)
        self.folder_label.setToolTip(spec.folder_display)
        self.setWindowTitle(f"{APP_NAME} — {spec.label or spec.folder_display}")
        self.viewer.show_empty()
        self.viewer.view.clear()
        self.info_panel.set_empty()
        self._update_selection_label()
        self._apply_filter(focus_primary=spec.focus)
        self._start_burst_analysis()
        QTimer.singleShot(70, self._load_visible_thumbs)
        self._prefetch_timer.start(700)
        self._update_actions()

    def _show_empty(self) -> None:
        self._scan_token += 1
        self.exit_compare(restore=False)
        if hasattr(self, "compare_drop_overlay"):
            self.compare_drop_overlay.hide()
        self._load_token += 1
        self._full_timer.stop()
        self._prefetch_timer.stop()
        self._full_prefetch_timer.stop()
        self._compare_full_timer.stop()
        self._full_pending = False
        self._current_row = -1
        self._current_entry = None
        self._current_data = None
        self._spec = None
        self._entries = []
        self._visible_entries = []
        self._burst_token += 1
        self.model.set_entries([])
        self.viewer.show_empty()
        self.viewer.view.clear()
        self.info_panel.set_empty()
        self.folder_label.setText("未打开文件夹")
        self.file_label.setText("拖入照片或文件夹开始")
        self.counter_label.setText("0 / 0")
        self.strip_count.setText("0 张")
        self.selection_label.hide()
        self.setWindowTitle(APP_NAME)
        self._update_actions()

    def _filter_active(self) -> bool:
        return self._min_rating > 0 or bool(self._flag_filter)

    def _filter_description(self) -> str:
        terms = self._filter_terms()
        return f"没有符合「{terms}」的照片" if terms else ""

    def _filter_terms(self) -> str:
        parts = []
        if self._min_rating:
            parts.append(f"★≥{self._min_rating}")
        flag_label = {"pick": "留用", "reject": "淘汰", "none": "未标记"}.get(self._flag_filter, "")
        if flag_label:
            parts.append(flag_label)
        return " · ".join(parts)

    def _filtered_entries(self) -> List[PhotoEntry]:
        if not self._filter_active():
            return list(self._entries)
        result = []
        for entry in self._entries:
            info = self._ratings.get(entry.primary)
            if self._min_rating and info.rating < self._min_rating:
                continue
            if self._flag_filter == "pick" and info.flag != "pick":
                continue
            if self._flag_filter == "reject" and info.flag != "reject":
                continue
            if self._flag_filter == "none" and info.flag:
                continue
            result.append(entry)
        return result

    def _apply_filter(
        self,
        focus_primary: Optional[str] = None,
        preferred_row: Optional[int] = None,
    ) -> None:
        if self._filter_active():
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self._ratings.preload(entry.primary for entry in self._entries)
            finally:
                QApplication.restoreOverrideCursor()

        current_primary = focus_primary or (self._current_entry.primary if self._current_entry else None)
        old_row = self._current_row
        visible = self._filtered_entries()
        self._visible_entries = visible
        ratings: Dict[str, int] = {}
        flags: Dict[str, str] = {}
        for entry in visible:
            info = self._ratings.cached(entry.primary)
            if info is not None:
                ratings[entry.primary] = info.rating
                flags[entry.primary] = info.flag

        self._load_token += 1
        self._full_timer.stop()
        self._prefetch_timer.stop()
        self._full_prefetch_timer.stop()
        self._current_data = None
        self._current_entry = None
        self._current_row = -1
        self.model.set_entries(visible, ratings=ratings, flags=flags)
        self._update_strip_summary()
        self._update_filter_action_checks()
        if not visible:
            self.viewer.show_empty()
            self.viewer.view.clear()
            self.info_panel.set_empty()
            self.file_label.setText(
                self._filter_description() or "此文件夹没有照片"
            )
            self.counter_label.setText("0 / 0")
            self._update_actions()
            return

        row = 0
        if current_primary:
            found = self.model.row_for_path(current_primary)
            if found >= 0:
                row = found
            elif preferred_row is not None:
                row = max(0, min(preferred_row, len(visible) - 1))
            else:
                row = max(0, min(old_row, len(visible) - 1))
        elif preferred_row is not None:
            row = max(0, min(preferred_row, len(visible) - 1))
        self.strip.set_current_row(row, clear_selection=True)
        if self._current_row != row:
            self._activate_row(row, force=True)
        self._load_visible_thumbs()
        self._prefetch_timer.start(700)

    def _activate_row(self, row: int, force: bool = False) -> None:
        entry = self.model.entry_at(row)
        if entry is None:
            return
        if row == self._current_row and not force and self._current_entry is not None:
            self._update_actions()
            return

        self._current_row = row
        self._current_entry = entry
        path = entry.primary
        self._load_token += 1
        token = self._load_token
        self._full_timer.stop()
        self._prefetch_timer.stop()
        self._full_prefetch_timer.stop()
        self._full_pending = False
        self._current_data = None

        self.file_label.setText(entry.display_name)
        self.file_label.setToolTip("\n".join(entry.paths))
        self._update_counter(row, self.model.rowCount())
        info = self._ratings.get(entry.primary)
        self.viewer.set_rating_state(info.rating, info.flag)
        self.info_panel.set_loading(path, entry)
        self.viewer.show_photo()
        self.viewer.view.clear()
        self.viewer.set_stage("")
        self.viewer.set_zoom_text("")
        self.viewer.set_loading(True, "正在解码 RAW…" if is_raw(path) else "正在载入照片…")
        self.viewer.set_nav_enabled(row > 0, row < self.model.rowCount() - 1)
        self._update_actions()

        full_data = self.manager.cached_full(path)
        if full_data is not None:
            self._display_data(full_data, token, preserve_view=False)
            return
        preview = self.manager.cached_preview(path)
        if preview is not None:
            self._display_data(preview, token, preserve_view=False)
        else:
            self.manager.request_preview(path, token)

        self._load_visible_thumbs()
        self._prefetch_timer.start(700)

    def _display_data(self, data: ImageData, token: int, preserve_view: bool = False) -> None:
        if token != self._load_token:
            return
        entry = self._current_entry
        if entry is None or entry.primary != data.path:
            return
        self._current_data = data
        info = self._ratings.get(entry.primary)
        self.viewer.set_loading(False)
        self.viewer.set_image(data.image, preserve_view=preserve_view)
        self.viewer.set_rating_state(info.rating, info.flag)
        self.viewer.set_stage(f"{entry.badge} · {data.source_label}")
        self.info_panel.set_data(data, entry, info.rating, info.flag)
        self._update_counter(self._current_row, self.model.rowCount())
        self._update_actions()

        if data.is_raw and data.stage == "embedded":
            if not self._high_quality:
                self.viewer.set_stage(f"{entry.badge} · 相机内嵌预览")
            elif self.manager.cached_full(data.path) is not None:
                self._full_timer.stop()
                QTimer.singleShot(0, lambda: self._use_cached_full(token))
            else:
                self._full_timer.start(420)
        else:
            self._full_timer.stop()
        self._prefetch_timer.start(650)
        if data.stage == "raw":
            self._full_prefetch_timer.start(1800)

    def _use_cached_full(self, token: int) -> None:
        if token != self._load_token or self._current_entry is None:
            return
        data = self.manager.cached_full(self._current_entry.primary)
        if data is not None:
            self._display_data(data, token, preserve_view=True)

    def _request_full(self) -> None:
        if self._current_entry is None or self._current_data is None:
            return
        data = self._current_data
        if not data.is_raw or data.stage == "raw":
            return
        token = self._load_token
        cached = self.manager.cached_full(data.path)
        if cached is not None:
            self._display_data(cached, token, preserve_view=True)
            return
        if self._full_pending:
            return
        self._full_pending = True
        entry = self._current_entry
        self.viewer.set_stage(f"{entry.badge} · RAW 高质量解码中…")
        self.manager.request_full(data.path, token)

    # ------------------------------------------------------ manager events --
    def _on_preview_ready(self, token: int, data: ImageData) -> None:
        if self._compare_active and token in self._compare_tokens.values():
            self._on_compare_data(token, data, preserve=False)
            return
        if token < 0:
            return
        self._display_data(data, token, preserve_view=False)

    def _on_preview_failed(self, token: int, path: str, message: str) -> None:
        if self._compare_active and token in self._compare_tokens.values():
            which = "a" if token == self._compare_tokens.get("a") else "b"
            self.toast.popup(f"无法打开 {os.path.basename(path)}：{message}", "danger", 4200)
            self.viewer.compare.set_names(
                self._compare_a.display_name if self._compare_a else "",
                self._compare_b.display_name if self._compare_b else "",
                loading_a=which == "a",
                loading_b=which == "b",
            )
            return
        if token != self._load_token:
            return
        self._full_pending = False
        self._full_timer.stop()
        self.viewer.set_loading(False)
        self.viewer.set_stage("无法打开")
        self.toast.popup(f"无法打开 {os.path.basename(path)}：{message}", "danger", 4200)
        logger.warning("preview failed for %s: %s", path, message)
        self._update_actions()

    def _on_full_ready(self, token: int, data: ImageData) -> None:
        if self._compare_active and token in self._compare_tokens.values():
            self._on_compare_data(token, data, preserve=True)
            return
        if token != self._load_token:
            return
        self._full_pending = False
        self._display_data(data, token, preserve_view=True)

    def _on_full_failed(self, token: int, path: str, message: str) -> None:
        if self._compare_active and token in self._compare_tokens.values():
            self.toast.popup("对比图 RAW 解码失败，继续使用预览", "info", 3000)
            return
        if token != self._load_token:
            return
        self._full_pending = False
        entry = self._current_entry
        badge = entry.badge if entry is not None else format_badge(path)
        self.viewer.set_stage(f"{badge} · 相机内嵌预览")
        self.toast.popup("RAW 高质量解码失败，继续使用相机预览", "info", 3000)
        logger.warning("full RAW decode failed for %s: %s", path, message)

    def _on_thumb_ready(self, path: str, image) -> None:
        self.model.set_thumbnail(path, image)

    def _on_thumb_failed(self, path: str) -> None:
        logger.debug("thumbnail failed: %s", path)

    def _on_zoom_changed(self, percent: float, at_fit: bool) -> None:
        if (
            percent > 100.5
            and self._current_data is not None
            and self._current_data.is_raw
            and self._current_data.stage != "raw"
            and self._high_quality
            and not self._full_pending
        ):
            self._full_timer.stop()
            self._request_full()

    def _on_needs_full(self) -> None:
        if self._current_data is not None and self._current_data.is_raw:
            self._full_timer.stop()
            self._request_full()

    # -------------------------------------------------------- filmstrip ----
    def _on_strip_current(self, current, previous) -> None:
        if not current.isValid():
            return
        if self._compare_active:
            self._pending_compare_click_row = current.row()
            self._update_selection_label()
            self._update_actions()
            return
        row = current.row()
        if row != self._current_row:
            self._activate_row(row)
        self._update_selection_label()
        self._update_actions()

    def _on_strip_clicked(self, index) -> None:
        if not index.isValid():
            return
        if self._compare_active:
            self.exit_compare(restore=False)
            self._activate_row(index.row(), force=True)
            self._pending_compare_click_row = -1

    def _on_drag_started(self, entry_path: str, anchor_path: str) -> None:
        self._drag_entry = find_entry(self._entries, entry_path)
        self._drag_anchor = find_entry(self._entries, anchor_path) if anchor_path else None

    def _on_drag_finished(self) -> None:
        self._drag_entry = None
        self._drag_anchor = None
        self.compare_drop_overlay.hide()
        if self._compare_active and self._pending_compare_click_row >= 0:
            self._pending_compare_click_row = -1

    def _on_selection_changed(self, *args) -> None:
        self._update_selection_label()
        self._update_actions()

    def _update_selection_label(self) -> None:
        rows = self.strip.selected_rows()
        if len(rows) > 1:
            suffix = " · C 对比" if len(rows) == 2 else ""
            self.selection_label.setText(f"已选 {len(rows)} 张 · Delete 删除{suffix}")
            self.selection_label.show()
        else:
            self.selection_label.hide()

    def _ensure_thumbs(self, start: int, end: int) -> None:
        if start < 0 or end < 0:
            return
        self._ensure_ratings(start, end)
        for row in range(max(0, start), min(self.model.rowCount(), end + 1)):
            entry = self.model.entry_at(row)
            if entry is None:
                continue
            path = entry.primary
            if path in self._thumb_requested:
                continue
            if self.manager.cached_thumb(path) is not None:
                continue
            self._thumb_requested.add(path)
            self.manager.request_thumb(path)

    def _ensure_ratings(self, start: int, end: int) -> None:
        for row in range(max(0, start), min(self.model.rowCount(), end + 1)):
            entry = self.model.entry_at(row)
            if entry is None:
                continue
            info = self._ratings.get(entry.primary)
            self.model.set_rating(entry.primary, info.rating, info.flag)

    def _load_visible_thumbs(self) -> None:
        start, end = self.strip.visible_range()
        if start < 0:
            return
        self._ensure_thumbs(max(0, start - 4), end + 6)
        if self._current_row >= 0:
            self._ensure_thumbs(max(0, self._current_row - 8), self._current_row + 8)

    def _prefetch_neighbors(self) -> None:
        if self._current_row < 0:
            return
        for offset in (1, -1, 2, -2, 3, -3, 4, -4):
            row = self._current_row + offset
            entry = self.model.entry_at(row)
            if entry is None:
                continue
            path = entry.primary
            if path in self._prefetched:
                continue
            if self.manager.cached_full(path) or self.manager.cached_preview(path):
                continue
            self._prefetched.add(path)
            self.manager.request_preview(path, -1)

    def _prefetch_full_next(self) -> None:
        if self._current_entry is None or self._current_data is None:
            return
        if self._current_data.stage != "raw":
            return
        entry = self.model.entry_at(self._current_row + 1)
        if entry is None or not is_raw(entry.primary):
            return
        if self.manager.cached_full(entry.primary) is None:
            self.manager.request_full_prefetch(entry.primary)

    def _update_strip_summary(self) -> None:
        visible = self.model.rowCount()
        total = len(self._entries)
        if not self._entries:
            self.strip_count.setText("0 张")
            return
        parts = [f"{visible} 张" if visible == total else f"{visible} / {total} 张"]
        raw_count = sum(1 for entry in self._visible_entries if is_raw(entry.primary))
        if raw_count:
            parts.append(f"{raw_count} RAW")
        burst_groups = len({entry.burst_id for entry in self._visible_entries if entry.burst_id})
        if burst_groups:
            parts.append(f"{burst_groups} 组连拍")
        if self._min_rating:
            parts.append(f"★≥{self._min_rating}")
        flag_label = {"pick": "留用", "reject": "淘汰", "none": "未标记"}.get(self._flag_filter, "")
        if flag_label:
            parts.append(flag_label)
        self.strip_count.setText(" · ".join(parts))

    # -------------------------------------------------------- navigation ---
    def previous_image(self) -> None:
        if self._compare_active:
            self._step_compare_candidate(-1)
            return
        if self._current_row > 0 and self.model.rowCount():
            self.strip.set_current_row(self._current_row - 1, clear_selection=True)

    def next_image(self) -> None:
        if self._compare_active:
            self._step_compare_candidate(1)
            return
        if 0 <= self._current_row < self.model.rowCount() - 1:
            self.strip.set_current_row(self._current_row + 1, clear_selection=True)

    def jump_burst(self, direction: int) -> None:
        if self._compare_active or self.model.rowCount() == 0:
            return
        starts = [
            row
            for row, entry in enumerate(self._visible_entries)
            if entry.burst_id and entry.burst_index == 1
        ]
        if not starts:
            self.toast.popup("没有识别到连拍组", "info", 1600)
            return
        row = -1
        if direction > 0:
            for candidate in starts:
                if candidate > self._current_row:
                    row = candidate
                    break
        else:
            for candidate in reversed(starts):
                if candidate < self._current_row:
                    row = candidate
                    break
        if row >= 0:
            self.strip.set_current_row(row, clear_selection=True)
        else:
            self.toast.popup("这一方向没有连拍组", "info", 1400)

    def _update_counter(self, row: int, total: int) -> None:
        if total <= 0:
            self.counter_label.setText("0 / 0")
            return
        self.counter_label.setText(
            f"<span style='color:{TEXT};font-weight:600'>{row + 1}</span>"
            f"<span style='color:{TEXT_MUTED}'> / {total}</span>"
        )

    def _update_actions(self) -> None:
        has = self._current_row >= 0 and self._current_entry is not None
        self.fit_button.setEnabled(has and not self._compare_active)
        self.actual_button.setEnabled(has and not self._compare_active)
        self.trash_button.setEnabled((has or bool(self.strip.selected_rows())) and not self._compare_active)
        self.act_reveal.setEnabled(has)
        self.act_refresh.setEnabled(self._spec is not None)
        self.act_compare.setEnabled(self.model.rowCount() >= 2)
        self.compare_button.setEnabled(self.model.rowCount() >= 2)
        self.filter_button.setEnabled(bool(self._entries))
        self.strip.setEnabled(self.model.rowCount() > 0)
        self._sync_compare_button()
        if has and self._current_entry is not None:
            info = self._ratings.get(self._current_entry.primary)
            self.viewer.set_rating_state(info.rating, info.flag)

    def _sync_compare_button(self) -> None:
        self._syncing_compare = True
        try:
            self.compare_button.setChecked(self._compare_active)
            self.act_compare.setChecked(self._compare_active)
        finally:
            self._syncing_compare = False

    # ------------------------------------------------------------ ratings --
    def _set_rating(self, value: int, toggle: bool = False) -> None:
        if self._current_entry is None:
            return
        entry = self._current_entry
        current = self._ratings.get(entry.primary)
        new_rating = 0 if toggle and current.rating == value else max(0, min(5, value))
        try:
            info = self._ratings.set(entry.primary, rating=new_rating)
        except Exception as exc:
            self.toast.popup(f"评分写入失败：{exc}", "danger", 3600)
            return
        self.model.set_rating(entry.primary, info.rating, info.flag)
        self.viewer.set_rating_state(info.rating, info.flag)
        if self._current_data is not None:
            self.info_panel.set_data(self._current_data, entry, info.rating, info.flag)
        if self._min_rating and info.rating < self._min_rating:
            self.toast.popup(
                f"已标 ★{info.rating}，低于当前筛选 ★≥{self._min_rating}",
                "info",
                2200,
            )
            self._apply_filter(preferred_row=self._current_row)
        self._update_actions()

    def _set_flag(self, flag: str, toggle: bool = False) -> None:
        if self._current_entry is None:
            return
        entry = self._current_entry
        current = self._ratings.get(entry.primary)
        new_flag = "" if toggle and current.flag == flag else flag
        try:
            info = self._ratings.set(entry.primary, flag=new_flag)
        except Exception as exc:
            self.toast.popup(f"旗标写入失败：{exc}", "danger", 3600)
            return
        self.model.set_rating(entry.primary, info.rating, info.flag)
        self.viewer.set_rating_state(info.rating, info.flag)
        if self._current_data is not None:
            self.info_panel.set_data(self._current_data, entry, info.rating, info.flag)
        if self._flag_filter:
            hidden = (
                (self._flag_filter == "none" and bool(info.flag))
                or (self._flag_filter in ("pick", "reject") and info.flag != self._flag_filter)
            )
            if hidden:
                flag_text = {"pick": "留用", "reject": "淘汰"}.get(info.flag, "未标记")
                self.toast.popup(
                    f"已标{flag_text}，当前筛选：{self._filter_terms()}",
                    "info",
                    2200,
                )
                self._apply_filter(preferred_row=self._current_row)
        self._update_actions()

    def _set_min_rating(self, value: int) -> None:
        self._min_rating = max(0, min(5, int(value)))
        self._settings.setValue("view/min_rating", self._min_rating)
        self.filter_button.blockSignals(True)
        self.filter_button.setChecked(self._filter_active())
        self.filter_button.blockSignals(False)
        self._update_filter_action_checks()
        self._update_filter_tooltip()
        self._apply_filter(preferred_row=self._current_row)
        if self._filter_active():
            self.toast.popup(f"筛选：{self._filter_terms()}", "info", 1800)
        else:
            self.toast.popup("显示全部照片", "info", 1600)

    def _set_flag_filter(self, value: str) -> None:
        self._flag_filter = value if value in ("pick", "reject", "none") else ""
        self._settings.setValue("view/flag_filter", self._flag_filter)
        self.filter_button.blockSignals(True)
        self.filter_button.setChecked(self._filter_active())
        self.filter_button.blockSignals(False)
        self._update_filter_action_checks()
        self._update_filter_tooltip()
        self._apply_filter(preferred_row=self._current_row)
        if self._filter_active():
            self.toast.popup(f"筛选：{self._filter_terms()}", "info", 1800)
        else:
            self.toast.popup("显示全部照片", "info", 1600)

    def _clear_filters(self) -> None:
        self._min_rating = 0
        self._flag_filter = ""
        self._settings.setValue("view/min_rating", 0)
        self._settings.setValue("view/flag_filter", "")
        self.filter_button.blockSignals(True)
        self.filter_button.setChecked(False)
        self.filter_button.blockSignals(False)
        self._update_filter_action_checks()
        self._update_filter_tooltip()
        self._apply_filter(preferred_row=self._current_row)
        self.toast.popup("已清除全部筛选", "info", 1600)

    def _update_filter_action_checks(self) -> None:
        action = self._filter_actions.get(self._min_rating)
        if action is not None and not action.isChecked():
            action.setChecked(True)
        flag_action = self._flag_filter_actions.get(self._flag_filter)
        if flag_action is not None and not flag_action.isChecked():
            flag_action.setChecked(True)

    def _update_filter_tooltip(self) -> None:
        if not self._filter_active():
            self.filter_button.setToolTip("按星级 / 旗标筛选")
            return
        self.filter_button.setToolTip("筛选：" + self._filter_terms())

    def _show_filter_menu(self) -> None:
        self._update_filter_action_checks()
        pos = self.filter_button.mapToGlobal(QPoint(0, self.filter_button.height() + 5))
        self.filter_menu.exec_(pos)
        self.filter_button.blockSignals(True)
        self.filter_button.setChecked(self._filter_active())
        self.filter_button.blockSignals(False)

    def _set_pairing(self, enabled: bool) -> None:
        self._pair_raw_jpeg = bool(enabled)
        self._settings.setValue("view/pair_raw_jpeg", self._pair_raw_jpeg)
        if self._last_inputs:
            focus = self._current_entry.primary if self._current_entry else None
            self.open_inputs(self._last_inputs, focus=focus)
        self.toast.popup("RAW+JPEG 自动配对已开启" if enabled else "RAW+JPEG 自动配对已关闭", "info", 1800)

    def _set_burst_grouping(self, enabled: bool) -> None:
        self._burst_enabled = bool(enabled)
        self._settings.setValue("view/burst_groups", self._burst_enabled)
        if self._burst_enabled:
            self._start_burst_analysis()
        else:
            self._burst_token += 1
            for entry in self._entries:
                entry.burst_id = 0
                entry.burst_size = 0
                entry.burst_index = 0
            self.model.refresh()
            self._update_strip_summary()
        self.toast.popup("连拍自动分组已开启" if enabled else "连拍自动分组已关闭", "info", 1800)

    # ------------------------------------------------------------ bursts ---
    def _start_burst_analysis(self) -> None:
        self._burst_token += 1
        token = self._burst_token
        for entry in self._entries:
            entry.burst_id = 0
            entry.burst_size = 0
            entry.burst_index = 0
        self.model.refresh()
        self._update_strip_summary()
        if not self._burst_enabled or len(self._entries) < 3:
            return
        if len(self._entries) > 6000:
            self.toast.popup("文件夹超过 6000 张，已跳过连拍分析", "info", 3000)
            return
        task = BurstTask(self._burst_signals, list(self._entries), token)
        threading.Thread(target=task.run, daemon=True, name="ImageViewBursts").start()

    def _on_burst_ready(self, token: int, result: BurstResult) -> None:
        if token != self._burst_token:
            return
        for entry in self._entries:
            entry.burst_id = 0
            entry.burst_size = 0
            entry.burst_index = 0
            info = result.mapping.get(entry.primary)
            if info:
                entry.burst_id, entry.burst_size, entry.burst_index = info
        self.model.refresh()
        self._update_strip_summary()
        groups = len({entry.burst_id for entry in self._entries if entry.burst_id})
        if groups:
            self.toast.popup(f"已识别 {groups} 组连拍", "info", 1800)

    def _on_burst_failed(self, token: int, message: str) -> None:
        if token == self._burst_token:
            logger.warning("burst grouping failed: %s", message)

    # ------------------------------------------------------------ compare --
    def _on_compare_button(self, checked: bool) -> None:
        if self._syncing_compare:
            return
        if checked:
            self.enter_compare()
        else:
            self.exit_compare()

    def _toggle_compare(self) -> None:
        if self._syncing_compare:
            return
        if self._compare_active:
            self.exit_compare()
        else:
            self.enter_compare()

    def enter_compare(self) -> None:
        if self._compare_active:
            return
        if self.model.rowCount() < 2 or self._current_entry is None:
            self.toast.popup("至少需要两张照片才能对比", "info", 1800)
            self._sync_compare_button()
            return
        selected = self.strip.selected_entries()
        if len(selected) == 2:
            a, b = selected
        else:
            a = self._current_entry
            next_row = self._current_row + 1
            if next_row >= self.model.rowCount():
                next_row = self._current_row - 1
            b = self.model.entry_at(max(0, next_row))
        if a is None or b is None or a.primary == b.primary:
            self.toast.popup("没有可对比的第二张照片", "info", 1800)
            self._sync_compare_button()
            return
        self._begin_compare(a, b)

    def _begin_compare(self, a: PhotoEntry, b: PhotoEntry) -> None:
        logger.debug("begin compare A=%s B=%s", a.name, b.name)
        if a.primary == b.primary:
            self.toast.popup("这是同一张照片", "info", 1600)
            self._sync_compare_button()
            return
        self._compare_active = True
        self._compare_a = a
        self._compare_b = b
        self._compare_images.clear()
        self._compare_full_pending.clear()
        self._compare_seq += 1
        base = 10_000_000 + self._compare_seq * 10
        self._compare_tokens = {"a": base + 1, "b": base + 2}
        self._full_timer.stop()
        self._compare_full_timer.stop()
        self.viewer.show_compare()
        self.viewer.compare.clear()
        self.viewer.set_compare_names(a.display_name, b.display_name, True, True)
        self.file_label.setText(f"A  {a.name}   ↔   B  {b.name}")
        self.file_label.setToolTip(f"A: {a.display_name}\nB: {b.display_name}")
        self._sync_compare_button()
        self._update_actions()
        self._load_compare_entry("a", a)
        self._load_compare_entry("b", b)

    def _replace_compare_side(self, which: str, entry: PhotoEntry) -> None:
        if which == "a":
            self._compare_a = entry
        else:
            self._compare_b = entry
        self._compare_images.pop(which, None)
        self._compare_full_pending.discard(which)
        self._compare_seq += 1
        self._compare_tokens[which] = 10_000_000 + self._compare_seq * 10 + (1 if which == "a" else 2)
        pane = self.viewer.compare.a if which == "a" else self.viewer.compare.b
        pane.view.clear()
        pane.set_name(entry.display_name, True)
        self.viewer.set_compare_names(
            self._compare_a.display_name if self._compare_a else "",
            self._compare_b.display_name if self._compare_b else "",
            loading_a=which == "a",
            loading_b=which == "b",
        )
        if self._compare_a is not None and self._compare_b is not None:
            self.file_label.setText(
                f"A  {self._compare_a.name}   ↔   B  {self._compare_b.name}"
            )
            self.file_label.setToolTip(
                f"A: {self._compare_a.display_name}\nB: {self._compare_b.display_name}"
            )
        self._load_compare_entry(which, entry)

    def _drop_compare_entry(self, entry: PhotoEntry, side: str) -> None:
        logger.debug("drop compare entry=%s side=%s active=%s", entry.name, side, self._compare_active)
        if self._compare_active:
            target = self._compare_a if side == "left" else self._compare_b
            other = self._compare_b if side == "left" else self._compare_a
            if target is None or other is None:
                return
            if entry.primary == target.primary:
                self.toast.popup("这张已经在当前窗格中", "info", 1500)
                return
            if entry.primary == other.primary:
                self.swap_compare()
                return
            self._replace_compare_side("a" if side == "left" else "b", entry)
            self.toast.popup(f"已替换{'左' if side == 'left' else '右'}侧对比图", "info", 1600)
            return

        current = self._drag_anchor
        if current is None:
            self.toast.popup("请从胶片栏拖另一张照片到画面上", "info", 1800)
            return
        if entry.primary == current.primary:
            self.toast.popup("把胶片栏里的另一张照片拖到画面上", "info", 1800)
            return
        if side == "left":
            self._begin_compare(entry, current)
        else:
            self._begin_compare(current, entry)
        self.toast.popup("已进入双图对比", "info", 1600)

    def _load_compare_entry(self, which: str, entry: PhotoEntry) -> None:
        token = self._compare_tokens.get(which, 0)
        data = self.manager.cached_full(entry.primary) or self.manager.cached_preview(entry.primary)
        if data is not None:
            self._on_compare_data(token, data, preserve=False)
            return
        self.manager.request_preview(entry.primary, token)

    def _on_compare_data(self, token: int, data: ImageData, preserve: bool) -> None:
        if not self._compare_active:
            return
        which = ""
        for key, value in self._compare_tokens.items():
            if token == value:
                which = key
                break
        if not which:
            return
        entry = self._compare_a if which == "a" else self._compare_b
        if entry is None:
            return
        self._compare_images[which] = data
        self.viewer.set_compare_image(which, data.image, preserve=preserve)
        self.viewer.set_compare_names(
            self._compare_a.display_name if self._compare_a else "",
            self._compare_b.display_name if self._compare_b else "",
        )
        if which == "a":
            info = self._ratings.get(entry.primary)
            self.info_panel.set_data(data, entry, info.rating, info.flag)
        if data.is_raw and data.stage == "embedded" and self._high_quality:
            self._compare_full_timer.start(500)

    def _request_compare_full(self) -> None:
        if not self._compare_active:
            return
        for which, entry in (("a", self._compare_a), ("b", self._compare_b)):
            if entry is None:
                continue
            if not is_raw(entry.primary):
                continue
            token = self._compare_tokens.get(which)
            if token is None:
                continue
            cached = self.manager.cached_full(entry.primary)
            if cached is not None:
                self._on_compare_data(token, cached, preserve=True)
                continue
            if which in self._compare_full_pending:
                continue
            self._compare_full_pending.add(which)
            self.manager.request_full(entry.primary, token)

    def _on_compare_needs_full(self) -> None:
        if self._compare_active:
            self._compare_full_timer.stop()
            self._request_compare_full()

    def _step_compare_candidate(self, delta: int) -> None:
        if not self._compare_active or self._compare_b is None:
            return
        row = self.model.row_for_path(self._compare_b.primary)
        if row < 0:
            return
        next_row = row + delta
        while 0 <= next_row < self.model.rowCount():
            entry = self.model.entry_at(next_row)
            if entry is not None and (self._compare_a is None or entry.primary != self._compare_a.primary):
                self._compare_b = entry
                self._compare_seq += 1
                base = 10_000_000 + self._compare_seq * 10
                self._compare_tokens = {"a": base + 1, "b": base + 2}
                self._compare_images.pop("b", None)
                self._compare_full_pending.discard("b")
                self.viewer.compare.b.set_name(entry.display_name, True)
                self._load_compare_entry("b", entry)
                return
            next_row += delta
        self.toast.popup("这一方向没有更多候选", "info", 1400)

    def swap_compare(self) -> None:
        if not self._compare_active:
            return
        self._compare_a, self._compare_b = self._compare_b, self._compare_a
        self._compare_images["a"], self._compare_images["b"] = (
            self._compare_images.get("b"),
            self._compare_images.get("a"),
        )
        if self._compare_a is None or self._compare_b is None:
            return
        self._compare_seq += 1
        base = 10_000_000 + self._compare_seq * 10
        self._compare_tokens = {"a": base + 1, "b": base + 2}
        self._compare_full_pending.clear()
        self._compare_full_timer.stop()
        self.viewer.set_compare_names(self._compare_a.display_name, self._compare_b.display_name)
        self.file_label.setText(f"A  {self._compare_a.name}   ↔   B  {self._compare_b.name}")
        self.file_label.setToolTip(
            f"A: {self._compare_a.display_name}\nB: {self._compare_b.display_name}"
        )
        data_a = self._compare_images.get("a")
        data_b = self._compare_images.get("b")
        if data_a is not None:
            self.viewer.set_compare_image("a", data_a.image, preserve=True)
            info = self._ratings.get(self._compare_a.primary)
            self.info_panel.set_data(data_a, self._compare_a, info.rating, info.flag)
        if data_b is not None:
            self.viewer.set_compare_image("b", data_b.image, preserve=True)
        if data_a is None:
            self._load_compare_entry("a", self._compare_a)
        if data_b is None:
            self._load_compare_entry("b", self._compare_b)

    def exit_compare(self, restore: bool = True) -> None:
        if not self._compare_active:
            return
        self._compare_active = False
        self._compare_seq += 1
        self._compare_tokens = {}
        self._compare_images.clear()
        self._compare_full_pending.clear()
        self._compare_full_timer.stop()
        self._sync_compare_button()
        self.compare_drop_overlay.hide()
        if restore:
            self.viewer.show_photo()
            if self._current_data is not None and self._current_entry is not None:
                info = self._ratings.get(self._current_entry.primary)
                self.file_label.setText(self._current_entry.display_name)
                self.file_label.setToolTip("\n".join(self._current_entry.paths))
                self.viewer.set_image(self._current_data.image, preserve_view=False)
                self.viewer.set_rating_state(info.rating, info.flag)
                self.viewer.set_stage(f"{self._current_entry.badge} · {self._current_data.source_label}")
                self.info_panel.set_data(self._current_data, self._current_entry, info.rating, info.flag)
            elif self._current_row >= 0:
                self._activate_row(self._current_row, force=True)
        self._update_actions()

    def _fit_current_view(self) -> None:
        if self._compare_active:
            self.viewer.compare.a.view.fit_to_window()
        else:
            self.viewer.view.fit_to_window()

    def _actual_pixels(self) -> None:
        if self._compare_active:
            self.viewer.compare.a.view.zoom_to_percent(100.0)
        else:
            self.viewer.view.zoom_to_percent(100.0)

    def _toggle_view_zoom(self) -> None:
        if self._compare_active:
            self.viewer.compare.toggle_zoom()
        else:
            self.viewer.view.toggle_zoom()

    def _swap_if_compare(self) -> None:
        if self._compare_active:
            self.swap_compare()

    # ------------------------------------------------------------- delete --
    def delete_selected(self) -> None:
        if self._compare_active:
            self.toast.popup("对比模式下按 C 或 Esc 退出后再删除", "info", 2400)
            return
        if self.model.rowCount() == 0:
            return
        selected = self.strip.selected_rows()
        if len(selected) > 1:
            rows = selected
        elif len(selected) == 1:
            rows = selected
        elif self._current_row >= 0:
            rows = [self._current_row]
        else:
            return
        entries = [self.model.entry_at(row) for row in rows]
        entries = [entry for entry in entries if entry is not None]
        if not entries:
            return
        paths = [path for entry in entries for path in entry.paths]
        current_primary = self._current_entry.primary if self._current_entry else None

        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            result = move_to_recycle_bin(paths)
        finally:
            QApplication.restoreOverrideCursor()

        if not result.deleted:
            reason = result.failed[0][1] if result.failed else "未知错误"
            self.toast.popup(f"无法移入回收站：{reason}", "danger", 4200)
            return

        deleted_set = set(result.deleted)
        deleted_entries = 0
        for entry in entries:
            remaining = [path for path in entry.paths if path not in deleted_set]
            if not remaining:
                if entry in self._entries:
                    self._entries.remove(entry)
                deleted_entries += 1
            else:
                entry.primary = remaining[0]
                entry.companions = remaining[1:]
        self._spec.entries = self._entries if self._spec is not None else []
        self._spec.paths = [entry.primary for entry in self._entries] if self._spec is not None else []
        for path in deleted_set:
            self.manager.forget_path(path)

        focus = current_primary if current_primary not in deleted_set else None
        self._apply_filter(focus_primary=focus, preferred_row=min(rows))
        if result.failed:
            self.toast.popup(
                f"已将 {deleted_entries} 组移至回收站，{len(result.failed)} 个文件失败",
                "danger",
                4200,
            )
        else:
            if len(paths) != deleted_entries:
                self.toast.popup(
                    f"已将 {deleted_entries} 组（{len(result.deleted)} 个文件）移至回收站",
                    "success",
                    2400,
                )
            else:
                self.toast.popup(f"已将 {deleted_entries} 张照片移至回收站", "success", 2200)

    # ------------------------------------------------------------ dialogs --
    def open_files_dialog(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "打开照片", self._last_dir, FILE_DIALOG_FILTER
        )
        if not files:
            return
        self._last_dir = os.path.dirname(files[0])
        self._settings.setValue("paths/last_dir", self._last_dir)
        if len(files) == 1:
            self.open_inputs([files[0]], focus=files[0])
        else:
            self.open_inputs(files)

    def open_folder_dialog(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "打开照片文件夹", self._last_dir)
        if not folder:
            return
        self._last_dir = folder
        self._settings.setValue("paths/last_dir", self._last_dir)
        self.open_inputs([folder])

    def refresh_session(self) -> None:
        if not self._last_inputs:
            return
        focus = self._current_entry.primary if self._current_entry else None
        self.open_inputs(self._last_inputs, focus=focus)
        self.toast.popup("正在刷新文件夹…", "info", 1600)

    def reveal_current(self) -> None:
        if self._current_entry is not None:
            self._reveal_path(self._current_entry.primary)

    def _reveal_path(self, path: str) -> None:
        try:
            if os.path.isfile(path):
                subprocess.Popen(["explorer.exe", f"/select,{os.path.normpath(path)}"])
            elif os.path.isdir(path):
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        except Exception as exc:
            self.toast.popup(f"无法打开资源管理器：{exc}", "danger", 3000)

    def clear_thumbnail_cache(self) -> None:
        removed = self.manager.disk_cache.clear()
        self.manager._thumb_cache.clear()
        self._thumb_requested.clear()
        self.toast.popup(f"已清理 {removed} 个缩略图缓存文件", "info", 2200)

    # ------------------------------------------------------------- info ----
    def _on_info_button_clicked(self, checked: bool) -> None:
        self._set_info_visible(checked)

    def _set_info_visible(self, visible: bool, persist: bool = True) -> None:
        if self._syncing_info:
            return
        self._syncing_info = True
        try:
            self.info_panel.setVisible(bool(visible))
            self.info_button.setChecked(bool(visible))
            self.act_info.setChecked(bool(visible))
            if persist:
                self._settings.setValue("ui/info_visible", bool(visible))
        finally:
            self._syncing_info = False

    def _set_high_quality(self, enabled: bool) -> None:
        self._high_quality = bool(enabled)
        self._settings.setValue("raw/high_quality", self._high_quality)
        if self._high_quality:
            if (
                self._current_data is not None
                and self._current_data.is_raw
                and self._current_data.stage != "raw"
            ):
                self._full_timer.start(120)
            if self._compare_active:
                self._compare_full_timer.start(120)
            self.toast.popup("高质量 RAW 解码已开启", "info", 1800)
        else:
            self._full_timer.stop()
            if self._current_data is not None and self._current_data.is_raw and self._current_entry is not None:
                self.viewer.set_stage(f"{self._current_entry.badge} · 相机内嵌预览")
            self.toast.popup("高质量 RAW 解码已关闭，使用相机预览", "info", 2000)

    def _show_more_menu(self) -> None:
        self.act_info.setChecked(self.info_panel.isVisible())
        self.act_high_quality.setChecked(self._high_quality)
        self.act_pair.setChecked(self._pair_raw_jpeg)
        self.act_burst.setChecked(self._burst_enabled)
        self.act_compare.setChecked(self._compare_active)
        pos = self.more_button.mapToGlobal(QPoint(0, self.more_button.height() + 5))
        self.more_menu.exec_(pos)

    # ---------------------------------------------------------- associate --
    def _maybe_register_association(self) -> None:
        if not getattr(sys, "frozen", False):
            return
        if not self._settings.value("assoc/enabled", True, type=bool):
            return
        exe = os.path.abspath(sys.executable)
        stored = self._settings.value("assoc/path", "", type=str)
        if is_registered(exe) and os.path.normcase(stored) == os.path.normcase(exe):
            return
        ok, message = register_file_association(exe)
        if ok:
            self._settings.setValue("assoc/enabled", True)
            self._settings.setValue("assoc/path", exe)
            self.toast.popup("已加入右键“打开方式”", "success", 2600)
        else:
            logger.warning("association registration failed: %s", message)

    def register_association(self) -> None:
        if not getattr(sys, "frozen", False):
            self.toast.popup("请先打包为 ImageView.exe 再注册", "info", 2600)
            return
        exe = os.path.abspath(sys.executable)
        ok, message = register_file_association(exe)
        if ok:
            self._settings.setValue("assoc/enabled", True)
            self._settings.setValue("assoc/path", exe)
        self.toast.popup(message, "success" if ok else "danger", 3200)

    def unregister_association(self) -> None:
        ok, message = unregister_file_association()
        if ok:
            self._settings.setValue("assoc/enabled", False)
        self.toast.popup(message, "success" if ok else "danger", 3000)

    # ------------------------------------------------------------ window ---
    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _on_escape(self) -> None:
        if self._compare_active:
            self.exit_compare()
        elif self.isFullScreen():
            self.showNormal()
        elif len(self.strip.selected_rows()) > 1 and self._current_row >= 0:
            self.strip.set_current_row(self._current_row, clear_selection=True)

    def show_about(self) -> None:
        QMessageBox.about(
            self,
            "关于 ImageView",
            f"<h3>ImageView {APP_VERSION}</h3>"
            "<p>为快速选片而生的本地 RAW 浏览器。</p>"
            "<p style='color:#A6AEBA'>相机内嵌预览优先显示，后台生成高质量 RAW；"
            "方向键切换，1–5 星级，P/X 留用淘汰，C 双图对比，Delete 直接移入回收站。</p>"
            "<p style='color:#707986'>LibRaw · PyQt5 · 本机运行，不上传照片。"
            f"内存 {total_ram_gb():.0f} GB，RAW 缓存预算 "
            f"{self.manager.full_cache_bytes_limit / (1024 * 1024):.0f} MB。</p>",
        )

    # ----------------------------------------------------------- drag/drop --
    def _viewer_rect_in_window(self):
        return QRect(self.viewer.mapTo(self, QPoint(0, 0)), self.viewer.size())

    def _compare_drop_side(self, window_pos: QPoint) -> str:
        local = self.viewer.mapFrom(self, window_pos)
        return "left" if local.x() < self.viewer.width() / 2 else "right"

    def _begin_compare_drag(self) -> bool:
        if not self._compare_active:
            if (
                self._current_entry is None
                or self._drag_entry is None
                or self._drag_anchor is None
                or self._drag_anchor.primary == self._drag_entry.primary
            ):
                return False
        if self._compare_active and self._compare_a is not None and self._compare_b is not None:
            self.compare_drop_overlay.set_context(
                "compare",
                self._compare_a.display_name,
                self._compare_b.display_name,
            )
        else:
            self.compare_drop_overlay.set_context("single")
        self.compare_drop_overlay.setGeometry(self.viewer.rect())
        self.compare_drop_overlay.raise_()
        self.compare_drop_overlay.show()
        self.drop_overlay.set_active(False)
        return True

    def _update_compare_drag(self, window_pos: QPoint) -> None:
        self.compare_drop_overlay.setGeometry(self.viewer.rect())
        self.compare_drop_overlay.set_side(self._compare_drop_side(window_pos))

    def _can_accept_drag(self, mime) -> bool:
        if not mime.hasUrls():
            return False
        return any(url.isLocalFile() for url in mime.urls())

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        mime = event.mimeData()
        if mime.hasFormat(INTERNAL_MIME):
            if self._begin_compare_drag():
                self._update_compare_drag(event.pos())
                event.acceptProposedAction()
            else:
                event.ignore()
            return
        if self._can_accept_drag(mime):
            self.compare_drop_overlay.hide()
            event.acceptProposedAction()
            self.drop_overlay.setGeometry(self.rect())
            self.drop_overlay.set_active(True)

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        mime = event.mimeData()
        if mime.hasFormat(INTERNAL_MIME):
            if self._viewer_rect_in_window().contains(event.pos()):
                self._update_compare_drag(event.pos())
                self.compare_drop_overlay.show()
                event.acceptProposedAction()
            else:
                self.compare_drop_overlay.hide()
                event.ignore()
            return
        if self._can_accept_drag(mime):
            event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self.compare_drop_overlay.hide()
        self.drop_overlay.set_active(False)

    def dropEvent(self, event) -> None:  # noqa: N802
        mime = event.mimeData()
        logger.debug(
            "drop internal=%s pos=%s viewer_rect=%s",
            mime.hasFormat(INTERNAL_MIME),
            event.pos(),
            self._viewer_rect_in_window(),
        )
        self.compare_drop_overlay.hide()
        self.drop_overlay.set_active(False)
        if mime.hasFormat(INTERNAL_MIME):
            if not self._viewer_rect_in_window().contains(event.pos()):
                event.ignore()
                return
            raw = bytes(mime.data(INTERNAL_MIME)).decode("utf-8", "replace")
            entry = find_entry(self._entries, raw)
            if entry is None:
                self.toast.popup("这张照片已不在当前列表中", "info", 1800)
                event.ignore()
                return
            side = self._compare_drop_side(event.pos())
            event.acceptProposedAction()
            self._drop_compare_entry(entry, side)
            return
        urls = mime.urls() if mime.hasUrls() else []
        paths = paths_from_urls(urls)
        if not paths:
            return
        event.acceptProposedAction()
        if len(paths) == 1 and os.path.isfile(paths[0]):
            self.open_inputs([paths[0]], focus=paths[0])
        else:
            self.open_inputs(paths)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.drop_overlay.setGeometry(self.rect())
        if hasattr(self, "compare_drop_overlay"):
            self.compare_drop_overlay.setGeometry(self.viewer.rect())
        self.toast.set_bottom_offset(self.filmstrip.height() + 18)
        self.toast.reposition()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._first_show:
            self._first_show = False
            enable_dark_title_bar(self)
            self.toast.set_bottom_offset(self.filmstrip.height() + 18)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._save_settings()
        try:
            self.manager.shutdown()
        except Exception:
            pass
        super().closeEvent(event)
