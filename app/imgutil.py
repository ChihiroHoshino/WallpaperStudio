"""QImage 相关的小工具。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage


def qimage_is_black(img: QImage | None, threshold: int = 8) -> bool:
    """粗略判断画面是否全黑（用于避开视频开头的黑场帧）。"""
    if img is None or img.isNull():
        return True
    small = img.scaled(24, 14, Qt.IgnoreAspectRatio, Qt.FastTransformation)
    total = 0
    n = 0
    for y in range(small.height()):
        for x in range(small.width()):
            c = small.pixelColor(x, y)
            total += (c.red() * 299 + c.green() * 587 + c.blue() * 114) // 1000
            n += 1
    return n == 0 or (total / n) < threshold


def save_qimage_thumb(qimg: QImage, dst) -> bool:
    """把视频帧裁成 16:9 并保存为缩略图。"""
    from pathlib import Path

    from .thumbs import THUMB_SIZE

    if qimg is None or qimg.isNull():
        return False
    w, h = qimg.width(), qimg.height()
    if w <= 0 or h <= 0:
        return False
    target = THUMB_SIZE[0] / THUMB_SIZE[1]
    if w / h > target:
        nw = int(h * target)
        qimg = qimg.copy((w - nw) // 2, 0, nw, h)
    else:
        nh = int(w / target)
        qimg = qimg.copy(0, (h - nh) // 2, w, nh)
    qimg = qimg.scaled(THUMB_SIZE[0], THUMB_SIZE[1], Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    return bool(qimg.save(str(dst), "JPG", 86))
