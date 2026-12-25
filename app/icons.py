"""内联 SVG 图标，避免依赖外部图标资源或字体。"""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_ICONS: dict[str, str] = {
    "plus": '<path d="M12 5v14M5 12h14" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "search": '<circle cx="11" cy="11" r="6.5" stroke="{c}" stroke-width="1.9"/><path d="M20 20l-4.3-4.3" stroke="{c}" stroke-width="1.9" stroke-linecap="round"/>',
    "image": '<rect x="3" y="4.5" width="18" height="15" rx="3" stroke="{c}" stroke-width="1.8"/><circle cx="8.6" cy="10" r="1.5" fill="{c}"/><path d="M20.5 15.2l-4.6-4.4-8.4 8.7" stroke="{c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>',
    "sliders": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9" stroke="{c}" stroke-width="1.8" stroke-linecap="round"/><circle cx="15" cy="7" r="2.2" stroke="{c}" stroke-width="1.8"/><circle cx="9" cy="17" r="2.2" stroke="{c}" stroke-width="1.8"/>',
    "play": '<path d="M8.5 5.6v12.8a.8.8 0 0 0 1.2.7l10-6.4a.8.8 0 0 0 0-1.4l-10-6.4a.8.8 0 0 0-1.2.7z" fill="{c}"/>',
    "pause": '<rect x="6.5" y="5" width="4" height="14" rx="1.2" fill="{c}"/><rect x="13.5" y="5" width="4" height="14" rx="1.2" fill="{c}"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2.5" fill="{c}"/>',
    "trash": '<path d="M4 7h16M9.5 7V4.8h5V7M6.4 7l.9 12.2h9.4L17.6 7M10 11v5M14 11v5" stroke="{c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>',
    "more": '<circle cx="5.5" cy="12" r="1.7" fill="{c}"/><circle cx="12" cy="12" r="1.7" fill="{c}"/><circle cx="18.5" cy="12" r="1.7" fill="{c}"/>',
    "folder": '<path d="M3 7.5A2.5 2.5 0 0 1 5.5 5h3.6l2 2.2h7.4A2.5 2.5 0 0 1 21 9.7v7.8A2.5 2.5 0 0 1 18.5 20h-13A2.5 2.5 0 0 1 3 17.5z" stroke="{c}" stroke-width="1.8" stroke-linejoin="round"/>',
    "monitor": '<rect x="2.5" y="4" width="19" height="12.5" rx="2.4" stroke="{c}" stroke-width="1.8"/><path d="M8.5 20.5h7M12 16.5v4" stroke="{c}" stroke-width="1.8" stroke-linecap="round"/>',
    "lock": '<rect x="4.5" y="10.5" width="15" height="9.5" rx="2.4" stroke="{c}" stroke-width="1.8"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5" stroke="{c}" stroke-width="1.8" stroke-linecap="round"/>',
    "bolt": '<path d="M13.2 2.5L4.8 13.6h6.4l-1 7.9 8.6-11.4h-6.5z" fill="{c}"/>',
    "moon": '<path d="M20.5 14.2A8.6 8.6 0 1 1 9.8 3.5a7 7 0 0 0 10.7 10.7z" stroke="{c}" stroke-width="1.8" stroke-linejoin="round"/>',
    "power": '<path d="M12 3v8" stroke="{c}" stroke-width="2" stroke-linecap="round"/><path d="M6.6 6.6a7.8 7.8 0 1 0 10.8 0" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "refresh": '<path d="M20 11a8 8 0 0 0-14.6-4.2M4 4v4h4M4 13a8 8 0 0 0 14.6 4.2M20 20v-4h-4" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7" stroke="{c}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
    "grid": '<rect x="4" y="4" width="7" height="7" rx="1.8" stroke="{c}" stroke-width="1.8"/><rect x="13" y="4" width="7" height="7" rx="1.8" stroke="{c}" stroke-width="1.8"/><rect x="4" y="13" width="7" height="7" rx="1.8" stroke="{c}" stroke-width="1.8"/><rect x="13" y="13" width="7" height="7" rx="1.8" stroke="{c}" stroke-width="1.8"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "drive": '<path d="M3.5 7.5A2.5 2.5 0 0 1 6 5h12a2.5 2.5 0 0 1 2.5 2.5v9A2.5 2.5 0 0 1 18 19H6a2.5 2.5 0 0 1-2.5-2.5z" stroke="{c}" stroke-width="1.8"/><path d="M3.5 14.5h17" stroke="{c}" stroke-width="1.8"/><circle cx="16.8" cy="16.7" r="1" fill="{c}"/>',
    "edit": '<path d="M4 20h4.2L19.6 8.6a2.1 2.1 0 0 0 0-3l-1.2-1.2a2.1 2.1 0 0 0-3 0L4 15.8z" stroke="{c}" stroke-width="1.8" stroke-linejoin="round"/><path d="M13.8 6l4.2 4.2" stroke="{c}" stroke-width="1.8"/>',
    "film": '<rect x="3" y="4.5" width="18" height="15" rx="3" stroke="{c}" stroke-width="1.8"/><path d="M8 4.5v15M16 4.5v15M3 9.5h5M3 14.5h5M16 9.5h5M16 14.5h5" stroke="{c}" stroke-width="1.5"/>',
    "chevron": '<path d="M8 10l4 4 4-4" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
    "layers": '<path d="M12 3.2l8.6 4.6L12 12.4 3.4 7.8z" stroke="{c}" stroke-width="1.8" stroke-linejoin="round"/><path d="M3.8 12.2L12 16.6l8.2-4.4M3.8 16.2L12 20.6l8.2-4.4" stroke="{c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>',
    "sun": '<circle cx="12" cy="12" r="4.1" stroke="{c}" stroke-width="1.8"/><path d="M12 2.6v2.3M12 19.1v2.3M2.6 12h2.3M19.1 12h2.3M5.4 5.4l1.6 1.6M17 17l1.6 1.6M18.6 5.4L17 7M7 17l-1.6 1.6" stroke="{c}" stroke-width="1.8" stroke-linecap="round"/>',
    "shortcut": '<path d="M13.5 4.5H19.5V10.5M19.5 4.5L11.5 12.5" stroke="{c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/><path d="M18 14.2v3.3a2 2 0 0 1-2 2H6.5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h3.3" stroke="{c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>',
}


@lru_cache(maxsize=256)
def pixmap(name: str, color: str = "#ffffff", size: int = 20) -> QPixmap:
    body = _ICONS.get(name, _ICONS["image"]).replace("{c}", color)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none">'
        + body
        + "</svg>"
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(painter)
    painter.end()
    return pm


@lru_cache(maxsize=128)
def icon(name: str, color: str = "#ffffff", size: int = 20) -> QIcon:
    return QIcon(pixmap(name, color, size))
