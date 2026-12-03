"""Dark, warm-neutral visual system inspired by professional RAW tools."""

from __future__ import annotations

import ctypes
import os
import sys

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont, QPalette
from PyQt5.QtWidgets import QApplication

BG = "#0B0D10"
BG_SOFT = "#0E1115"
PANEL = "#12161C"
PANEL_RAISED = "#171C23"
CARD = "#1A2028"
BORDER = "#262D37"
BORDER_SOFT = "#1E242D"
TEXT = "#EAEDF1"
TEXT_DIM = "#A6AEBA"
TEXT_MUTED = "#707986"
ACCENT = "#E69A55"
ACCENT_HOVER = "#F2AC6C"
ACCENT_DEEP = "#B96F31"
ACCENT_SOFT = "#2B2118"
DANGER = "#E16A62"
DANGER_SOFT = "#2B1919"
SUCCESS = "#71C893"
INFO = "#6FA8DC"


def _font_family() -> str:
    return '"Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei", sans-serif'


QSS = f"""
* {{
    outline: none;
}}
QWidget {{
    color: {TEXT};
    font-family: {_font_family()};
    font-size: 13px;
}}
QMainWindow, QWidget#Root {{
    background: {BG};
}}
QWidget#ViewerSurface {{
    background: {BG};
}}
QFrame#TopBar {{
    background: {PANEL};
    border-bottom: 1px solid {BORDER_SOFT};
}}
QLabel#Wordmark {{
    color: {TEXT};
    font-size: 17px;
    font-weight: 600;
}}
QLabel#WordmarkSub {{
    color: {TEXT_MUTED};
    font-size: 10px;
    font-weight: 600;
}}
QLabel#FolderName {{
    color: {TEXT_DIM};
    font-size: 12px;
}}
QLabel#Counter {{
    color: {TEXT_DIM};
    font-size: 12px;
    font-weight: 500;
}}
QLabel#CounterStrong {{
    color: {TEXT};
    font-size: 13px;
    font-weight: 600;
}}
QLabel#Muted {{
    color: {TEXT_MUTED};
}}
QLabel#Dim {{
    color: {TEXT_DIM};
}}
QLabel#SectionTitle {{
    color: {TEXT_MUTED};
    font-size: 10px;
    font-weight: 700;
}}
QLabel#Value {{
    color: {TEXT_DIM};
    font-size: 12px;
}}
QLabel#ValueStrong {{
    color: {TEXT};
    font-size: 12px;
    font-weight: 600;
}}
QLabel#FileName {{
    color: {TEXT};
    font-size: 13px;
    font-weight: 600;
}}
QLabel#Tag {{
    color: {ACCENT};
    background: {ACCENT_SOFT};
    border: 1px solid #4A3421;
    border-radius: 4px;
    padding: 2px 6px;
    font-size: 10px;
    font-weight: 700;
}}
QLabel#StageTag {{
    color: {TEXT_DIM};
    background: rgba(18, 22, 28, 215);
    border: 1px solid {BORDER};
    border-radius: 11px;
    padding: 4px 10px;
    font-size: 11px;
}}
QLabel#KeyCap {{
    color: {TEXT_DIM};
    background: {CARD};
    border: 1px solid {BORDER};
    border-bottom-width: 2px;
    border-radius: 5px;
    padding: 2px 6px;
    font-family: "Consolas", "Segoe UI";
    font-size: 10px;
    font-weight: 600;
}}
QLabel#EmptyTitle {{
    color: {TEXT};
    font-size: 27px;
    font-weight: 600;
}}
QLabel#EmptySub {{
    color: {TEXT_MUTED};
    font-size: 13px;
}}
QLabel#EmptyHint {{
    color: #59616D;
    font-size: 11px;
}}
QFrame#InfoPanel {{
    background: {PANEL};
    border-left: 1px solid {BORDER_SOFT};
}}
QFrame#PanelCard {{
    background: {PANEL_RAISED};
    border: 1px solid {BORDER_SOFT};
    border-radius: 9px;
}}
QFrame#HistogramCard {{
    background: #0E1218;
    border: 1px solid {BORDER_SOFT};
    border-radius: 8px;
}}
QFrame#Filmstrip {{
    background: {BG_SOFT};
    border-top: 1px solid {BORDER_SOFT};
}}
QFrame#Toast {{
    background: #20262F;
    border: 1px solid #343C48;
    border-radius: 9px;
}}
QFrame#Toast[toastKind="danger"] {{
    background: #2A1C1D;
    border-color: #513033;
}}
QFrame#Toast[toastKind="info"] {{
    background: #1B222C;
    border-color: #344052;
}}
QFrame#RatingBar {{
    background: rgba(18, 22, 28, 232);
    border: 1px solid #2D3541;
    border-radius: 9px;
}}
QToolButton#StarButton {{
    background: transparent;
    border: none;
    color: #4A525E;
    font-size: 16px;
    padding: 0;
}}
QToolButton#StarButton[on="true"] {{
    color: {ACCENT};
}}
QToolButton#StarButton:hover {{
    color: {ACCENT_HOVER};
}}
QPushButton#FlagButton {{
    background: transparent;
    border: 1px solid #2C3440;
    border-radius: 5px;
    color: #7A838F;
    font-size: 10px;
    font-weight: 600;
    padding: 0 7px;
    min-height: 24px;
    min-width: 34px;
}}
QPushButton#FlagButton:hover {{
    color: {TEXT_DIM};
    border-color: #45505E;
}}
QPushButton#FlagButton[flag="pick"]:checked {{
    color: #77D29A;
    border-color: #3C6B4E;
    background: #18251D;
}}
QPushButton#FlagButton[flag="reject"]:checked {{
    color: #ED847D;
    border-color: #6B3A3A;
    background: #291A1A;
}}
QFrame#ComparePane {{
    background: #0B0D10;
    border: 1px solid {BORDER_SOFT};
    border-radius: 8px;
}}
QLabel#CompareTag {{
    color: {ACCENT};
    background: rgba(18, 22, 28, 225);
    border: 1px solid #4A3421;
    border-radius: 9px;
    padding: 2px 7px;
    font-size: 10px;
    font-weight: 700;
}}
QLabel#CompareName {{
    color: {TEXT};
    background: rgba(18, 22, 28, 210);
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 10px;
}}
QFrame#CompareBar {{
    background: rgba(18, 22, 28, 228);
    border: 1px solid {BORDER};
    border-radius: 9px;
}}
QToolButton#IconButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 7px;
}}
QToolButton#IconButton:hover {{
    background: #222832;
    border-color: #2D3541;
}}
QToolButton#IconButton:pressed {{
    background: #2B323E;
}}
QToolButton#IconButton:checked {{
    background: {ACCENT_SOFT};
    border-color: #4A3421;
}}
QToolButton#IconButton:disabled {{
    background: transparent;
    border-color: transparent;
}}
QToolButton#IconButton[danger="true"]:hover {{
    background: {DANGER_SOFT};
    border-color: #4A2B2B;
}}
QToolButton#NavButton {{
    background: rgba(18, 22, 28, 210);
    border: 1px solid {BORDER};
    border-radius: 21px;
    padding: 10px;
}}
QToolButton#NavButton:hover {{
    background: rgba(38, 45, 55, 235);
    border-color: {ACCENT};
}}
QToolButton#NavButton:disabled {{
    background: rgba(18, 22, 28, 80);
    border-color: {BORDER_SOFT};
}}
QPushButton {{
    border: none;
    border-radius: 8px;
    padding: 0 15px;
    min-height: 36px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#Primary {{
    color: #1B1208;
    background: {ACCENT};
}}
QPushButton#Primary:hover {{
    background: {ACCENT_HOVER};
}}
QPushButton#Primary:pressed {{
    background: #CE8141;
}}
QPushButton#Secondary {{
    color: {TEXT_DIM};
    background: transparent;
    border: 1px solid {BORDER};
}}
QPushButton#Secondary:hover {{
    color: {TEXT};
    background: #1D232B;
    border-color: #3A4350;
}}
QPushButton#Ghost {{
    color: {TEXT_DIM};
    background: transparent;
    padding: 0 9px;
}}
QPushButton#Ghost:hover {{
    color: {TEXT};
    background: #222832;
}}
QPushButton#Link {{
    color: {ACCENT};
    background: transparent;
    padding: 0 4px;
    min-height: 24px;
    text-align: left;
    font-weight: 500;
}}
QPushButton#Link:hover {{
    color: {ACCENT_HOVER};
    text-decoration: underline;
}}
QPushButton#Link:disabled {{
    color: #555D69;
}}
QPushButton#DangerGhost {{
    color: {DANGER};
    background: transparent;
    padding: 0 9px;
}}
QPushButton#DangerGhost:hover {{
    background: {DANGER_SOFT};
}}
QMenu {{
    background: {PANEL_RAISED};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 6px;
    color: {TEXT_DIM};
}}
QMenu::item {{
    background: transparent;
    padding: 7px 26px 7px 28px;
    border-radius: 5px;
}}
QMenu::item:selected {{
    background: #262D37;
    color: {TEXT};
}}
QMenu::separator {{
    height: 1px;
    background: {BORDER_SOFT};
    margin: 5px 10px;
}}
QMenu::icon {{
    left: 9px;
}}
QToolTip {{
    color: {TEXT};
    background: #20262F;
    border: 1px solid #39424F;
    border-radius: 5px;
    padding: 5px 8px;
    font-size: 11px;
}}
QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 9px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #333C48;
    border-radius: 3px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: #46515F;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 1px 8px;
}}
QScrollBar::handle:horizontal {{
    background: #303944;
    border-radius: 3px;
    min-width: 35px;
}}
QScrollBar::handle:horizontal:hover {{
    background: #46515F;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
}}
QListView#FilmstripView {{
    background: transparent;
    border: none;
    outline: none;
}}
QListView#FilmstripView::item {{
    background: transparent;
    border: none;
}}
QLineEdit {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 6px;
    color: {TEXT};
    padding: 6px 9px;
    selection-background-color: {ACCENT};
    selection-color: #1B1208;
}}
QMessageBox {{
    background: {PANEL};
}}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(BG))
    palette.setColor(QPalette.WindowText, QColor(TEXT))
    palette.setColor(QPalette.Base, QColor(PANEL))
    palette.setColor(QPalette.AlternateBase, QColor(PANEL_RAISED))
    palette.setColor(QPalette.ToolTipBase, QColor("#20262F"))
    palette.setColor(QPalette.ToolTipText, QColor(TEXT))
    palette.setColor(QPalette.Text, QColor(TEXT))
    palette.setColor(QPalette.Button, QColor(PANEL_RAISED))
    palette.setColor(QPalette.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.BrightText, QColor("#FFFFFF"))
    palette.setColor(QPalette.Link, QColor(ACCENT))
    palette.setColor(QPalette.Highlight, QColor(ACCENT))
    palette.setColor(QPalette.HighlightedText, QColor("#1B1208"))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor(TEXT_MUTED))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(TEXT_MUTED))
    app.setPalette(palette)
    app.setFont(QFont("Segoe UI", 9))
    app.setStyleSheet(QSS)


def enable_dark_title_bar(window) -> None:
    """Ask DWM for a dark caption on Windows 10 1809+ / Windows 11."""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(window.winId())
        value = ctypes.c_int(1)
        dwmapi = ctypes.windll.dwmapi
        for attribute in (20, 19):
            result = dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
            )
            if result == 0:
                break
    except Exception:
        pass


def resource_path(relative: str) -> str:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, relative)
    return os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        relative,
    )
