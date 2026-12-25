"""自定义控件：开关、流式布局、缩略图、壁纸卡片、侧边项、提示条。"""
from __future__ import annotations

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import icons, theme


class ToggleSwitch(QAbstractButton):
    """圆角拨动开关。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(46, 26)
        self.setCursor(Qt.PointingHandCursor)
        self._offset = 0.0
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def _get_offset(self) -> float:
        return self._offset

    def _set_offset(self, value: float) -> None:
        self._offset = float(value)
        self.update()

    offset = Property(float, _get_offset, _set_offset)

    def _animate(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def setChecked(self, checked: bool) -> None:
        blocked = self.blockSignals(True)
        super().setChecked(checked)
        self.blockSignals(blocked)
        self._anim.stop()
        self._offset = 1.0 if checked else 0.0
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        radius = self.height() / 2
        body = QRectF(1, 1, self.width() - 2, self.height() - 2)
        if self.isChecked():
            grad = QLinearGradient(0, 0, self.width(), 0)
            grad.setColorAt(0.0, QColor(theme.ACCENT))
            grad.setColorAt(1.0, QColor(theme.ACCENT_2))
            p.setBrush(QBrush(grad))
            p.setPen(Qt.NoPen)
        else:
            p.setBrush(QColor(theme.color("switch_off")))
            p.setPen(Qt.NoPen)
        p.drawRoundedRect(body, radius, radius)
        knob = 20.0
        x = 3 + self._offset * (self.width() - knob - 6)
        p.setBrush(QColor("#ffffff"))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QRectF(x, 3, knob, knob))


class FlowLayout(QLayout):
    """自动换行的流式布局，用于壁纸卡片网格。"""

    def __init__(self, parent=None, margin=0, h_spacing=18, v_spacing=18):
        super().__init__(parent)
        self._items: list = []
        self._h = h_spacing
        self._v = v_spacing
        self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int):
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):
        return Qt.Orientations(Qt.Orientation(0))

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        size += QSize(margins.left() + margins.right(), margins.top() + margins.bottom())
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        margins = self.contentsMargins()
        effective = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x = effective.x()
        y = effective.y()
        line_height = 0
        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width() + self._h
            if next_x - self._h > effective.right() and line_height > 0:
                x = effective.x()
                y = y + line_height + self._v
                next_x = x + hint.width() + self._h
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + margins.bottom()


class ThumbWidget(QWidget):
    """圆角封面图，等比铺满裁切。"""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None, radius: int = 10, seed: int = 0):
        super().__init__(parent)
        self.radius = radius
        self._seed = seed
        self._pix: QPixmap | None = None
        self._clickable = False
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_clickable(self, on: bool) -> None:
        self._clickable = on
        self.setCursor(Qt.PointingHandCursor if on else Qt.ArrowCursor)

    def set_pixmap(self, pm: QPixmap | None) -> None:
        self._pix = pm if (pm is not None and not pm.isNull()) else None
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        rect = QRectF(0, 0, self.width(), self.height())
        path = QPainterPath()
        path.addRoundedRect(rect, self.radius, self.radius)
        p.setClipPath(path)
        if self._pix is None:
            palettes = [
                ("#26305a", "#3e2f70"),
                ("#12303f", "#20506a"),
                ("#3a2142", "#58254d"),
                ("#1d2b40", "#2e4372"),
            ]
            c1, c2 = palettes[self._seed % len(palettes)]
            grad = QLinearGradient(0, 0, self.width(), self.height())
            grad.setColorAt(0.0, QColor(c1))
            grad.setColorAt(1.0, QColor(c2))
            p.fillRect(rect, QBrush(grad))
            p.setPen(QColor(255, 255, 255, 70))
            font = QFont("Microsoft YaHei UI")
            font.setPixelSize(max(12, int(self.height() * 0.22)))
            font.setBold(True)
            p.setFont(font)
            p.drawText(rect, Qt.AlignCenter, "壁语")
        else:
            iw, ih = self._pix.width(), self._pix.height()
            w, h = self.width(), self.height()
            if w > 0 and h > 0 and iw > 0 and ih > 0:
                scale = max(w / iw, h / ih)
                sw, sh = w / scale, h / scale
                p.drawPixmap(
                    QRectF(0, 0, w, h),
                    self._pix,
                    QRectF((iw - sw) / 2, (ih - sh) / 2, sw, sh),
                )
        p.end()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._clickable:
            event.accept()
            self.clicked.emit()
            return
        super().mouseReleaseEvent(event)


class WallpaperCard(QFrame):
    """壁纸库中的一张卡片。"""

    applyRequested = Signal(str)
    deleteRequested = Signal(str)
    menuRequested = Signal(str, object)

    def __init__(self, entry: dict, thumb: "QPixmap | str", is_current: bool, parent: QWidget | None = None):
        super().__init__(parent)
        self.entry = entry
        self._is_current = is_current
        self.setObjectName("Card")
        self.setProperty("current", "true" if is_current else "false")
        self.setFixedSize(256, 201)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("点击设为桌面壁纸 · 右键更多操作")

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        self.thumb = ThumbWidget(self, radius=11, seed=abs(hash(entry["id"])) % 4)
        self.thumb.setFixedSize(240, 135)
        if isinstance(thumb, QPixmap):
            pm = thumb
        elif thumb:
            pm = QPixmap(str(thumb))
        else:
            pm = QPixmap()
        self.thumb.set_pixmap(pm if (pm is not None and not pm.isNull()) else None)
        self.thumb.clicked.connect(lambda: self.applyRequested.emit(self.entry["id"]))
        root.addWidget(self.thumb)

        grid = QGridLayout(self.thumb)
        grid.setContentsMargins(8, 8, 8, 8)
        grid.setSpacing(6)
        grid.setRowStretch(1, 1)

        kind_text = "动态壁纸" if entry.get("kind") == "dynamic" else "静态壁纸"
        self.kind_badge = QLabel(kind_text, self.thumb)
        self.kind_badge.setObjectName("KindBadge")
        self.kind_badge.setProperty("kind", "dynamic" if entry.get("kind") == "dynamic" else "static")
        self.kind_badge.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        grid.addWidget(self.kind_badge, 0, 0, Qt.AlignLeft | Qt.AlignTop)

        self.current_badge = QLabel("使用中", self.thumb)
        self.current_badge.setObjectName("CurrentBadge")
        self.current_badge.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.current_badge.setVisible(is_current)
        grid.addWidget(self.current_badge, 1, 0, Qt.AlignLeft | Qt.AlignBottom)

        self.delete_btn = QPushButton(self.thumb)
        self.delete_btn.setObjectName("CircleBtn")
        self.delete_btn.setProperty("danger", "true")
        self.delete_btn.setFixedSize(28, 28)
        self.delete_btn.setIcon(icons.icon("trash", "#ffe1e4", 15))
        self.delete_btn.setIconSize(QSize(15, 15))
        self.delete_btn.setCursor(Qt.PointingHandCursor)
        self.delete_btn.setToolTip("从壁纸库删除")
        self.delete_btn.clicked.connect(lambda: self.deleteRequested.emit(self.entry["id"]))

        self.more_btn = QPushButton(self.thumb)
        self.more_btn.setObjectName("CircleBtn")
        self.more_btn.setFixedSize(28, 28)
        self.more_btn.setIcon(icons.icon("more", "#ffffff", 16))
        self.more_btn.setIconSize(QSize(16, 16))
        self.more_btn.setCursor(Qt.PointingHandCursor)
        self.more_btn.setToolTip("分类与更多操作")
        self.more_btn.clicked.connect(self._open_menu)

        top_btns = QHBoxLayout()
        top_btns.setContentsMargins(0, 0, 0, 0)
        top_btns.setSpacing(6)
        top_btns.addWidget(self.more_btn)
        top_btns.addWidget(self.delete_btn)
        grid.addLayout(top_btns, 0, 1, Qt.AlignRight | Qt.AlignTop)

        self.apply_btn = QPushButton("设为壁纸", self.thumb)
        self.apply_btn.setObjectName("ApplyBtn")
        self.apply_btn.setCursor(Qt.PointingHandCursor)
        self.apply_btn.clicked.connect(lambda: self.applyRequested.emit(self.entry["id"]))
        grid.addWidget(self.apply_btn, 2, 0, 1, 2, Qt.AlignHCenter | Qt.AlignBottom)

        info = QHBoxLayout()
        info.setContentsMargins(2, 0, 2, 0)
        info.setSpacing(6)
        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(1)

        self.title_label = QLabel(self)
        self.title_label.setObjectName("CardTitle")
        self.title_label.ensurePolished()
        fm = self.title_label.fontMetrics()
        self.title_label.setText(fm.elidedText(entry.get("title", "未命名"), Qt.ElideRight, 190))

        self.sub_label = QLabel(self)
        self.sub_label.setObjectName("CardSub")
        parts = [self._format_text(entry)]
        cat = entry.get("category") or "未分类"
        parts.append(cat)
        self.sub_label.setText(" · ".join(parts))

        col.addWidget(self.title_label)
        col.addWidget(self.sub_label)
        info.addLayout(col, 1)
        root.addLayout(info)

        self._overlay_visible = False
        self._apply_overlay_visibility()

    @staticmethod
    def _format_text(entry: dict) -> str:
        suffix = ""
        name = entry.get("source_name") or entry.get("file") or ""
        if "." in name:
            suffix = name.rsplit(".", 1)[-1].upper()
        if entry.get("kind") == "static":
            w, h = entry.get("width") or 0, entry.get("height") or 0
            if w and h:
                return f"{suffix} · {w}×{h}"
            return suffix or "图片"
        return suffix or ("GIF" if entry.get("format") == "gif" else "视频")

    def set_current(self, current: bool) -> None:
        if self._is_current == current:
            return
        self._is_current = current
        self.setProperty("current", "true" if current else "false")
        theme.repolish(self)
        self._apply_overlay_visibility()

    def _open_menu(self) -> None:
        pos = self.more_btn.mapToGlobal(QPoint(self.more_btn.width(), self.more_btn.height()))
        self.menuRequested.emit(self.entry["id"], pos)

    def _apply_overlay_visibility(self) -> None:
        v = self._overlay_visible
        self.delete_btn.setVisible(v)
        self.more_btn.setVisible(v)
        self.apply_btn.setVisible(v)
        self.current_badge.setVisible(self._is_current)

    def enterEvent(self, event) -> None:
        self._overlay_visible = True
        self._apply_overlay_visibility()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._overlay_visible = False
        self._apply_overlay_visibility()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            event.accept()
            self.applyRequested.emit(self.entry["id"])
            return
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event) -> None:
        self.menuRequested.emit(self.entry["id"], event.globalPos())
        event.accept()


class SideItem(QFrame):
    """侧边栏的一行（导航或分类）。"""

    clicked = Signal(str)
    menuRequested = Signal(str, object)

    def __init__(
        self,
        key: str,
        text: str,
        icon_name: str = "",
        count: int | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.key = key
        self._icon_name = icon_name
        self._selected = False
        self.setObjectName("SideItem")
        self.setFixedHeight(38)
        self.setCursor(Qt.PointingHandCursor)
        self.setProperty("selected", "false")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 10, 0)
        lay.setSpacing(10)

        self.icon_label = QLabel(self)
        self.icon_label.setFixedSize(18, 18)
        self.icon_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.icon_label)

        self.text_label = QLabel(text, self)
        self.text_label.setObjectName("SideItemText")
        self.text_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.text_label, 1)

        self.count_label = QLabel("" if count is None else str(count), self)
        self.count_label.setObjectName("SideItemCount")
        self.count_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.count_label)

        self._refresh_icon()

    def _refresh_icon(self) -> None:
        if not self._icon_name:
            self.icon_label.clear()
            return
        token = "icon_side_sel" if self._selected else "icon_side"
        self.icon_label.setPixmap(icons.pixmap(self._icon_name, theme.color(token), 18))
        self.icon_label.setVisible(True)

    def set_text(self, text: str) -> None:
        self.text_label.setText(text)

    def set_count(self, n: int | None) -> None:
        self.count_label.setText("" if n is None else str(n))

    def set_selected(self, on: bool) -> None:
        if self._selected == on:
            return
        self._selected = on
        self.setProperty("selected", "true" if on else "false")
        theme.repolish(self)
        self._refresh_icon()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            event.accept()
            self.clicked.emit(self.key)
            return
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event) -> None:
        self.menuRequested.emit(self.key, event.globalPos())
        event.accept()


class Toast(QLabel):
    """窗口底部的轻提示。"""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAlignment(Qt.AlignCenter)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str, ms: int = 2300) -> None:
        self.setText(text)
        self.adjustSize()
        self._reposition()
        self.show()
        self.raise_()
        self._timer.start(ms)

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is not None:
            self.move((parent.width() - self.width()) // 2, parent.height() - self.height() - 68)
