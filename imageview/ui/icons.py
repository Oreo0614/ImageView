"""Vector icons rendered from inline SVG, so every icon matches the theme."""

from __future__ import annotations

from PyQt5.QtCore import QByteArray, QRectF, QSize, Qt
from PyQt5.QtGui import QIcon, QPainter, QPixmap
from PyQt5.QtSvg import QSvgRenderer

from .theme import ACCENT, TEXT, TEXT_DIM, TEXT_MUTED

_SVG_TEMPLATE = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
    'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
)

_ICONS = {
    "folder": '<path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H10l2 2.2h6.5A2.5 2.5 0 0 1 21 9.7v7.8a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"/>',
    "folder-open": '<path d="M3 8V6.5A2.5 2.5 0 0 1 5.5 4H10l2 2.2h6.3A2.4 2.4 0 0 1 20.7 8"/><path d="M3.2 10.2A1.8 1.8 0 0 1 5 8.4h16.1a1.4 1.4 0 0 1 1.35 1.78l-1.55 6.9a2.5 2.5 0 0 1-2.44 1.92H5.2a2.1 2.1 0 0 1-2.05-2.55z"/>',
    "image": '<rect x="3" y="4" width="18" height="16" rx="2.5"/><circle cx="8.4" cy="9.2" r="1.5"/><path d="M21 15.5 16 10 5 21"/>',
    "images": '<rect x="7" y="3" width="14" height="14" rx="2.2"/><path d="M17 21H5a2 2 0 0 1-2-2V7"/><circle cx="12" cy="7.5" r="1.3"/><path d="M21 13.5 17.5 10 11 17"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><circle cx="12" cy="7.7" r="0.7" fill="{color}" stroke="none"/>',
    "fit": '<path d="M8 3H5.5A2.5 2.5 0 0 0 3 5.5V8"/><path d="M16 3h2.5A2.5 2.5 0 0 1 21 5.5V8"/><path d="M8 21H5.5A2.5 2.5 0 0 1 3 18.5V16"/><path d="M16 21h2.5a2.5 2.5 0 0 0 2.5-2.5V16"/>',
    "trash": '<path d="M3.5 6.5h17"/><path d="M8.5 6.5V4.6c0-.9.7-1.6 1.6-1.6h3.8c.9 0 1.6.7 1.6 1.6v1.9"/><path d="M18.8 6.5 17.9 19a2 2 0 0 1-2 1.9H8.1a2 2 0 0 1-2-1.9L5.2 6.5"/><path d="M10 10.2v6.6M14 10.2v6.6"/>',
    "more": '<circle cx="5" cy="12" r="1.45" fill="{color}" stroke="none"/><circle cx="12" cy="12" r="1.45" fill="{color}" stroke="none"/><circle cx="19" cy="12" r="1.45" fill="{color}" stroke="none"/>',
    "chevron-left": '<path d="m15 18-6-6 6-6"/>',
    "chevron-right": '<path d="m9 18 6-6-6-6"/>',
    "close": '<path d="M18 6 6 18M6 6l12 12"/>',
    "refresh": '<path d="M20 7v5h-5"/><path d="M4.6 17A8 8 0 0 1 18.9 7.6L20 12"/><path d="M4 17h5v5"/><path d="M19.4 7A8 8 0 0 0 5.1 16.4L4 12"/>',
    "external": '<path d="M14 4h6v6"/><path d="M20 4 11 13"/><path d="M19 14v4.5A2.5 2.5 0 0 1 16.5 21h-11A2.5 2.5 0 0 1 3 18.5v-11A2.5 2.5 0 0 1 5.5 5H10"/>',
    "check": '<path d="m20 6.5-10.2 11L4 12.4"/>',
    "sliders": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2.2"/><circle cx="9" cy="17" r="2.2"/>',
    "grid": '<rect x="3.5" y="3.5" width="7" height="7" rx="1.4"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.4"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.4"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.4"/>',
    "aperture": '<circle cx="12" cy="12" r="9"/><path d="M14.3 3.2 10 12M20.5 8.2h-9.6M18.2 19.2l-4.8-8.3M9.3 20.8 12 12M3.5 15.8h9.6M5.8 4.8l4.8 8.3"/>',
    "zap": '<path d="M13 2 4.5 13H11l-1 9 8.5-11H12z"/>',
    "keyboard": '<rect x="2.5" y="6" width="19" height="12" rx="2.2"/><path d="M6 10h.01M9.5 10h.01M13 10h.01M16.5 10h.01M7 13.5h.01M10.5 13.5h.01M14 13.5h.01M17.5 13.5h.01M8 16.5h8"/>',
    "compare": '<rect x="3" y="4" width="8" height="16" rx="1.6"/><rect x="13" y="4" width="8" height="16" rx="1.6"/><path d="M12 3v18"/>',
    "filter": '<path d="M3 5h18l-7 8v6l-4 2v-8z"/>',
    "star": '<path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9z"/>',
    "swap": '<path d="M7 4 3 8l4 4"/><path d="M3 8h13a4 4 0 0 1 4 4"/><path d="m17 20 4-4-4-4"/><path d="M21 16H8a4 4 0 0 1-4-4"/>',
    "broom": '<path d="m14 4 6 6"/><path d="m17 7-7 7"/><path d="M9 12c-2 .5-4 2.5-5 6 3.5-1 5.5-3 6-5"/><path d="m7 17 2 2"/>',
}

_SIZES = (20, 24, 32, 40)


def _pixmap(svg_body: str, color: str, size: int, dpr: float = 2.0) -> QPixmap:
    body = svg_body.replace("{color}", color)
    svg = _SVG_TEMPLATE.format(color=color, body=body)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    px = QPixmap(int(size * dpr), int(size * dpr))
    px.setDevicePixelRatio(dpr)
    px.fill(Qt.transparent)
    painter = QPainter(px)
    painter.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return px


def icon(name: str, color: str = TEXT_DIM, size: int = 20, active_color: str = ACCENT) -> QIcon:
    body = _ICONS.get(name)
    if body is None:
        body = _ICONS["image"]
    result = QIcon()
    for px_size in _SIZES:
        result.addPixmap(_pixmap(body, color, px_size), QIcon.Normal, QIcon.Off)
        result.addPixmap(_pixmap(body, active_color, px_size), QIcon.Active, QIcon.Off)
        result.addPixmap(_pixmap(body, TEXT_MUTED, px_size), QIcon.Disabled, QIcon.Off)
        result.addPixmap(_pixmap(body, active_color, px_size), QIcon.Normal, QIcon.On)
        result.addPixmap(_pixmap(body, active_color, px_size), QIcon.Active, QIcon.On)
    return result
