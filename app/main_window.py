"""主窗口：壁纸库、分类、设置页、底部状态栏。"""
from __future__ import annotations

import os
import threading
from collections import OrderedDict, deque
from pathlib import Path

from PySide6.QtCore import QSize, QThread, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QActionGroup, QDesktopServices, QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import autostart, icons, paths, shortcut, theme, winapi
from .engine import DynamicEngine
from .store import DEFAULT_MODES, IMPORT_FILTER, Config, Library, prepare_file
from .video_probe import VideoThumbProbe
from .widgets import (
    FlowLayout,
    SideItem,
    ThumbWidget,
    Toast,
    ToggleSwitch,
    WallpaperCard,
)

MODE_TITLES = {
    "pause_on_fullscreen": "全屏应用时自动暂停",
    "pause_on_lock": "锁屏或休眠时自动暂停",
    "power_saver": "省电模式",
    "silent": "静默模式",
}


def confirm(parent: QWidget, title: str, text: str, ok_text: str = "删除") -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.NoIcon)
    ok_btn = box.addButton(ok_text, QMessageBox.AcceptRole)
    cancel_btn = box.addButton("取消", QMessageBox.RejectRole)
    box.setDefaultButton(cancel_btn)
    box.exec()
    return box.clickedButton() is ok_btn


def ask_text(parent: QWidget, title: str, label: str, default: str = "") -> str | None:
    text, ok = QInputDialog.getText(parent, title, label, QLineEdit.Normal, default)
    if ok and text and text.strip():
        return text.strip()
    return None


class _ImportWorker(QThread):
    """后台逐个准备导入的文件：复制副本、生成封面、读取尺寸，界面保持流畅。"""

    itemDone = Signal(object, str)   # 准备好的条目（失败为 None）, 错误信息
    progress = Signal(int, int)      # 已完成数, 总数

    def __init__(self, root: Path, files: list[str], category: str, parent=None):
        super().__init__(parent)
        self._root = root
        self._files = list(files)
        self._category = category

    def run(self) -> None:
        total = len(self._files)
        for i, f in enumerate(self._files):
            entry, err = None, ""
            try:
                entry, err = prepare_file(self._root, Path(f), self._category)
            except Exception as exc:  # 单个文件出错不影响整批
                entry, err = None, str(exc)
            self.itemDone.emit(entry, f"{Path(f).name}：{err}" if err else "")
            self.progress.emit(i + 1, total)


class MainWindow(QMainWindow):
    hiddenToTray = Signal()
    shortcutCreated = Signal(bool, str)

    def __init__(self, lib: Library, cfg: Config, engine: DynamicEngine):
        super().__init__()
        self.lib = lib
        self.cfg = cfg
        self.engine = engine
        self._filter = "filter:all"
        self._search = ""
        self._state_text = "未设置壁纸 · 在壁纸库里挑一张设为桌面"
        self._state_level = "idle"
        self._cards: dict[str, WallpaperCard] = {}
        self._probes: dict[str, VideoThumbProbe] = {}
        self._cat_items: dict[str, SideItem] = {}
        self._mode_switches: dict[str, ToggleSwitch] = {}
        self._allow_close = False
        self._pix_cache: OrderedDict[tuple[str, float], QPixmap] = OrderedDict()
        self._probe_queue: deque[str] = deque()
        self._probe_running: str | None = None
        self._import_worker: _ImportWorker | None = None
        self._import_state: dict | None = None
        self._cat_snapshot: tuple[str, ...] = ()
        self._theme_buttons: dict[str, QPushButton] = {}
        self._shortcut_busy = False

        self.setWindowTitle("壁语 · 本地壁纸")
        self.setMinimumSize(1000, 660)
        w, h = self.cfg.window_size()
        self.resize(max(w, 1020), max(h, 680))
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.frameGeometry().moveCenter(screen.center())

        self._build_ui()
        self.toast = Toast(self)
        self.toast.hide()

        self.engine.stateChanged.connect(self._on_state)
        self.engine.currentChanged.connect(self._on_current_changed)
        self.engine.fallbackUpdated.connect(self._on_fallback)
        self.engine.errorOccurred.connect(self._on_error)
        self.shortcutCreated.connect(self._on_shortcut_created)
        app = QApplication.instance()
        if app is not None:
            try:
                app.styleHints().colorSchemeChanged.connect(self._on_system_scheme_signal)
            except Exception:
                pass

        self._refresh_sidebar()
        self._refresh_library()
        self._refresh_current_panel()
        self._refresh_status_buttons()

    # ================================================================ 界面搭建
    def _build_ui(self) -> None:
        root = QWidget(self)
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        outer.addWidget(self._build_sidebar())

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_library_page())
        self.stack.addWidget(self._build_settings_page())
        right.addWidget(self.stack, 1)
        right.addWidget(self._build_status_bar())
        outer.addLayout(right, 1)

    @staticmethod
    def _section_label(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("SectionLabel")
        return lbl

    def _build_sidebar(self) -> QFrame:
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(232)
        v = QVBoxLayout(side)
        v.setContentsMargins(14, 20, 14, 16)
        v.setSpacing(3)

        # 品牌区
        brand = QHBoxLayout()
        brand.setContentsMargins(4, 0, 0, 0)
        brand.setSpacing(11)
        logo = QLabel()
        logo.setFixedSize(38, 38)
        pm = QPixmap(str(paths.asset_path("icon.png")))
        if not pm.isNull():
            logo.setPixmap(pm.scaled(38, 38, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        brand.addWidget(logo)
        bcol = QVBoxLayout()
        bcol.setSpacing(0)
        bcol.setContentsMargins(0, 0, 0, 0)
        t = QLabel("壁语")
        t.setObjectName("BrandTitle")
        s = QLabel("本地壁纸 · 离线运行")
        s.setObjectName("BrandSub")
        bcol.addWidget(t)
        bcol.addWidget(s)
        brand.addLayout(bcol)
        brand.addStretch(1)
        v.addLayout(brand)
        v.addSpacing(20)

        # 壁纸库分类
        v.addWidget(self._section_label("壁纸库"))
        self.side_items: dict[str, SideItem] = {}
        for key, text, icon_name in (
            ("filter:all", "全部壁纸", "grid"),
            ("filter:static", "静态壁纸", "image"),
            ("filter:dynamic", "动态壁纸", "layers"),
        ):
            item = SideItem(key, text, icon_name, 0)
            item.clicked.connect(self._on_side_clicked)
            v.addWidget(item)
            self.side_items[key] = item

        self.cat_container = QWidget()
        self.cat_layout = QVBoxLayout(self.cat_container)
        self.cat_layout.setContentsMargins(0, 0, 0, 0)
        self.cat_layout.setSpacing(3)
        v.addWidget(self.cat_container)

        self.add_cat_btn = QPushButton("＋  新建分类")
        self.add_cat_btn.setObjectName("AddCatBtn")
        self.add_cat_btn.setCursor(Qt.PointingHandCursor)
        self.add_cat_btn.clicked.connect(self._new_category)
        v.addWidget(self.add_cat_btn)

        v.addSpacing(16)
        v.addWidget(self._section_label("软件"))
        self.settings_item = SideItem("nav:settings", "场景与设置", "sliders", None)
        self.settings_item.clicked.connect(self._on_side_clicked)
        v.addWidget(self.settings_item)

        v.addStretch(1)

        # 底部本地存储说明
        foot = QFrame()
        foot.setObjectName("SidebarFoot")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(12, 11, 12, 11)
        fl.setSpacing(10)
        ficon = QLabel()
        ficon.setFixedSize(20, 20)
        ficon.setPixmap(icons.pixmap("drive", theme.icon_color("muted"), 20))
        self.foot_icon = ficon
        fl.addWidget(ficon, 0, Qt.AlignTop)
        fcol = QVBoxLayout()
        fcol.setSpacing(2)
        ft = QLabel("本地存储 · 不联网")
        ft.setObjectName("FootTitle")
        fs = QLabel("壁纸与设置只保存在这台电脑，重启不丢。")
        fs.setObjectName("FootSub")
        fs.setWordWrap(True)
        fcol.addWidget(ft)
        fcol.addWidget(fs)
        fl.addLayout(fcol, 1)
        v.addWidget(foot)
        return side

    def _build_library_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(28, 24, 28, 12)
        v.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(12)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self.lib_title = QLabel("全部壁纸")
        self.lib_title.setObjectName("PageTitle")
        self.lib_sub = QLabel("")
        self.lib_sub.setObjectName("PageSub")
        title_col.addWidget(self.lib_title)
        title_col.addWidget(self.lib_sub)
        header.addLayout(title_col)
        header.addStretch(1)

        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText("搜索壁纸名称…")
        self.search.setFixedWidth(230)
        self._search_action = self.search.addAction(
            icons.icon("search", theme.icon_color("muted"), 16), QLineEdit.LeadingPosition
        )
        self.search.textChanged.connect(self._on_search)
        header.addWidget(self.search, 0, Qt.AlignVCenter)

        self.import_btn = QPushButton(" 导入壁纸")
        self.import_btn.setObjectName("Primary")
        self.import_btn.setIcon(icons.icon("plus", "#ffffff", 17))
        self.import_btn.setIconSize(QSize(17, 17))
        self.import_btn.setCursor(Qt.PointingHandCursor)
        self.import_btn.clicked.connect(self.import_wallpapers)
        header.addWidget(self.import_btn, 0, Qt.AlignVCenter)
        v.addLayout(header)

        self.lib_stack = QStackedWidget()

        # 网格
        self.scroll = QScrollArea()
        self.scroll.setObjectName("LibScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # 只让滚动区与内容宿主透明，不用裸样式表，避免影响卡片里的徽标背景
        self.scroll.setStyleSheet(
            "QScrollArea#LibScroll { background: transparent; border: none; }"
            "QScrollArea#LibScroll > QWidget > QWidget { background: transparent; }"
        )
        self.grid_host = QWidget()
        self.flow = FlowLayout(self.grid_host, margin=0, h_spacing=18, v_spacing=18)
        self.grid_host.setLayout(self.flow)
        self.scroll.setWidget(self.grid_host)
        self.lib_stack.addWidget(self.scroll)

        # 空状态
        empty = QWidget()
        ev = QVBoxLayout(empty)
        ev.setContentsMargins(0, 0, 0, 0)
        ev.setSpacing(10)
        ev.addStretch(1)
        icon_wrap = QLabel()
        icon_wrap.setFixedSize(86, 86)
        icon_wrap.setAlignment(Qt.AlignCenter)
        icon_wrap.setPixmap(icons.pixmap("image", theme.icon_color("accent"), 38))
        icon_wrap.setStyleSheet("background: rgba(109, 139, 255, 0.14); border-radius: 43px;")
        self.empty_icon = icon_wrap
        ev.addWidget(icon_wrap, 0, Qt.AlignHCenter)
        ev.addSpacing(6)
        self.empty_title = QLabel("壁纸库还是空的")
        self.empty_title.setObjectName("EmptyTitle")
        self.empty_title.setAlignment(Qt.AlignCenter)
        ev.addWidget(self.empty_title)
        self.empty_desc = QLabel("")
        self.empty_desc.setObjectName("EmptyDesc")
        self.empty_desc.setAlignment(Qt.AlignCenter)
        ev.addWidget(self.empty_desc)
        ev.addSpacing(8)
        self.empty_import_btn = QPushButton(" 导入壁纸")
        self.empty_import_btn.setObjectName("Primary")
        self.empty_import_btn.setIcon(icons.icon("plus", "#ffffff", 17))
        self.empty_import_btn.setIconSize(QSize(17, 17))
        self.empty_import_btn.setCursor(Qt.PointingHandCursor)
        self.empty_import_btn.clicked.connect(self.import_wallpapers)
        ev.addWidget(self.empty_import_btn, 0, Qt.AlignHCenter)
        ev.addStretch(2)
        self.lib_stack.addWidget(empty)

        v.addWidget(self.lib_stack, 1)
        return page

    def _build_status_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("StatusBar")
        bar.setFixedHeight(46)
        h = QHBoxLayout(bar)
        h.setContentsMargins(22, 0, 22, 0)
        h.setSpacing(10)

        self.dot = QLabel()
        self.dot.setObjectName("Dot")
        self.dot.setFixedSize(8, 8)
        self.dot.setProperty("level", "idle")
        h.addWidget(self.dot)

        self.status_text = QLabel(self._state_text)
        self.status_text.setObjectName("StatusText")
        h.addWidget(self.status_text)
        h.addStretch(1)

        self.status_pause_btn = QPushButton("暂停")
        self.status_pause_btn.setObjectName("StatusBtn")
        self.status_pause_btn.setIconSize(QSize(13, 13))
        self.status_pause_btn.setCursor(Qt.PointingHandCursor)
        self.status_pause_btn.clicked.connect(self.engine.toggle_user_pause)
        h.addWidget(self.status_pause_btn)

        self.status_stop_btn = QPushButton("停止动态壁纸")
        self.status_stop_btn.setObjectName("StatusBtn")
        self.status_stop_btn.setCursor(Qt.PointingHandCursor)
        self.status_stop_btn.clicked.connect(self._stop_dynamic)
        h.addWidget(self.status_stop_btn)
        return bar

    # ================================================================ 设置页
    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(28, 24, 28, 12)
        outer.setSpacing(14)

        head = QVBoxLayout()
        head.setSpacing(2)
        t = QLabel("场景与设置")
        t.setObjectName("PageTitle")
        s = QLabel("动态壁纸会按场景自动暂停或继续；这里的所有设置重启后都会保留")
        s.setObjectName("PageSub")
        head.addWidget(t)
        head.addWidget(s)
        outer.addLayout(head)

        scroll = QScrollArea()
        scroll.setObjectName("SettingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet(
            "QScrollArea#SettingsScroll { background: transparent; border: none; }"
            "QScrollArea#SettingsScroll > QWidget > QWidget { background: transparent; }"
        )
        self.settings_scroll = scroll
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(0, 2, 10, 24)
        v.setSpacing(16)
        v.addWidget(self._panel_current())
        v.addWidget(self._panel_appearance())
        v.addWidget(self._panel_modes())
        v.addWidget(self._panel_autostart())
        v.addWidget(self._panel_shortcut())
        v.addWidget(self._panel_data())
        v.addStretch(1)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)
        return page

    @staticmethod
    def _panel(title: str, sub: str | None = None) -> tuple[QFrame, QVBoxLayout]:
        panel = QFrame()
        panel.setObjectName("Panel")
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(22, 18, 22, 8)
        lay.setSpacing(0)
        t = QLabel(title)
        t.setObjectName("PanelTitle")
        lay.addWidget(t)
        if sub:
            s = QLabel(sub)
            s.setObjectName("PanelSub")
            s.setWordWrap(True)
            lay.addSpacing(3)
            lay.addWidget(s)
        lay.addSpacing(10)
        return panel, lay

    @staticmethod
    def _row(lay: QVBoxLayout, title: str, desc: str, control: QWidget | None = None, last: bool = False) -> None:
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 12, 0, 12)
        h.setSpacing(20)
        col = QVBoxLayout()
        col.setSpacing(3)
        col.setContentsMargins(0, 0, 0, 0)
        t = QLabel(title)
        t.setObjectName("RowTitle")
        t.setWordWrap(True)
        d = QLabel(desc)
        d.setObjectName("RowDesc")
        d.setWordWrap(True)
        col.addWidget(t)
        col.addWidget(d)
        h.addLayout(col, 1)
        if control is not None:
            h.addWidget(control, 0, Qt.AlignVCenter)
        lay.addWidget(row)
        if not last:
            line = QFrame()
            line.setObjectName("Divider")
            line.setFixedHeight(1)
            lay.addWidget(line)

    def _panel_current(self) -> QFrame:
        panel, lay = self._panel("当前壁纸", "当前生效的壁纸，以及动态壁纸的兜底静态图状态")
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 4, 0, 12)
        h.setSpacing(16)

        self.cur_thumb = ThumbWidget(row, radius=12)
        self.cur_thumb.setFixedSize(132, 76)
        h.addWidget(self.cur_thumb)

        col = QVBoxLayout()
        col.setSpacing(4)
        col.setContentsMargins(0, 0, 0, 0)
        self.cur_name = QLabel("还没有设置壁纸")
        self.cur_name.setObjectName("CurrentName")
        self.cur_meta = QLabel("")
        self.cur_meta.setObjectName("CurrentState")
        self.cur_meta.setWordWrap(True)
        col.addWidget(self.cur_name)
        col.addWidget(self.cur_meta)
        col.addSpacing(2)

        btns = QHBoxLayout()
        btns.setSpacing(8)
        btns.setContentsMargins(0, 0, 0, 0)
        self.btn_regrab = QPushButton(" 重新截取兜底图")
        self.btn_regrab.setObjectName("Ghost")
        self.btn_regrab.setIcon(icons.icon("refresh", theme.icon_color("btn"), 14))
        self.btn_regrab.setIconSize(QSize(14, 14))
        self.btn_regrab.setCursor(Qt.PointingHandCursor)
        self.btn_regrab.clicked.connect(self._regrab)
        btns.addWidget(self.btn_regrab)

        self.btn_stop = QPushButton(" 停止动态壁纸")
        self.btn_stop.setObjectName("Ghost")
        self.btn_stop.setIcon(icons.icon("stop", theme.icon_color("btn"), 12))
        self.btn_stop.setIconSize(QSize(12, 12))
        self.btn_stop.setCursor(Qt.PointingHandCursor)
        self.btn_stop.clicked.connect(self._stop_dynamic)
        btns.addWidget(self.btn_stop)

        self.btn_go = QPushButton(" 去壁纸库挑一张")
        self.btn_go.setObjectName("Ghost")
        self.btn_go.setIcon(icons.icon("layers", theme.icon_color("btn"), 14))
        self.btn_go.setIconSize(QSize(14, 14))
        self.btn_go.setCursor(Qt.PointingHandCursor)
        self.btn_go.clicked.connect(self.show_library)
        btns.addWidget(self.btn_go)
        btns.addStretch(1)

        col.addLayout(btns)
        h.addLayout(col, 1)
        lay.addWidget(row)
        lay.addSpacing(2)
        return panel

    def _panel_appearance(self) -> QFrame:
        panel, lay = self._panel("外观", "浅色、深色，或者跟随 Windows 系统主题自动切换")
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 12, 0, 12)
        h.setSpacing(20)
        col = QVBoxLayout()
        col.setSpacing(3)
        col.setContentsMargins(0, 0, 0, 0)
        t = QLabel("界面主题")
        t.setObjectName("RowTitle")
        d = QLabel("选“跟随系统”后，Windows 切换深浅色时壁语会自动跟着变，不需要手动再选。")
        d.setObjectName("RowDesc")
        d.setWordWrap(True)
        col.addWidget(t)
        col.addWidget(d)
        h.addLayout(col, 1)

        box = QWidget()
        bh = QHBoxLayout(box)
        bh.setContentsMargins(0, 0, 0, 0)
        bh.setSpacing(6)
        self._theme_group = QButtonGroup(self)
        self._theme_group.setExclusive(True)
        for mode, label, icon_name in (
            ("light", "浅色", "sun"),
            ("dark", "深色", "moon"),
            ("auto", "跟随系统", "monitor"),
        ):
            btn = QPushButton(" " + label)
            btn.setObjectName("ThemeOpt")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setIconSize(QSize(15, 15))
            btn.clicked.connect(lambda checked=False, m=mode: self._on_theme_selected(m))
            self._theme_group.addButton(btn)
            bh.addWidget(btn)
            self._theme_buttons[mode] = btn
        h.addWidget(box, 0, Qt.AlignVCenter)
        lay.addWidget(row)
        lay.addSpacing(10)
        self._refresh_theme_buttons()
        return panel

    def _refresh_theme_buttons(self) -> None:
        mode = self.cfg.theme_mode
        names = {"light": "sun", "dark": "moon", "auto": "monitor"}
        for m, btn in self._theme_buttons.items():
            btn.setChecked(m == mode)
            token = "icon_accent" if m == mode else "icon_muted"
            btn.setIcon(icons.icon(names[m], theme.color(token), 15))

    def _on_theme_selected(self, mode: str) -> None:
        if mode not in theme.THEME_MODES:
            return
        self.cfg.set_theme(mode)
        self._apply_theme()
        self._refresh_theme_buttons()
        eff = theme.effective()
        if mode == "auto":
            msg = f"已切换为跟随系统（当前{'浅色' if eff == 'light' else '深色'}）"
        else:
            msg = f"已切换为{theme.MODE_LABELS[mode]}"
        self.toast.show_message(msg)

    def _apply_theme(self) -> None:
        """把当前主题应用到整个应用，并刷新自绘图标与标题栏。"""
        app = QApplication.instance()
        try:
            eff = theme.apply(app, self.cfg.theme_mode)
        except Exception:
            eff = theme.effective()
        self._refresh_theme_assets()
        try:
            if self.isVisible():
                winapi.set_dark_titlebar(int(self.winId()), eff == "dark")
        except Exception:
            pass

    def _refresh_theme_assets(self) -> None:
        """QSS 之外的图标 / 自绘控件在换肤后重新设置颜色。"""
        try:
            self._search_action.setIcon(icons.icon("search", theme.icon_color("muted"), 16))
        except Exception:
            pass
        for widget, name, token, size in (
            (getattr(self, "foot_icon", None), "drive", "muted", 20),
            (getattr(self, "empty_icon", None), "image", "accent", 38),
            (getattr(self, "btn_regrab", None), "refresh", "btn", 14),
            (getattr(self, "btn_stop", None), "stop", "btn", 12),
            (getattr(self, "btn_go", None), "layers", "btn", 14),
            (getattr(self, "open_data_btn", None), "folder", "btn", 15),
            (getattr(self, "shortcut_btn", None), "shortcut", "btn", 15),
        ):
            if widget is None or name is None:
                continue
            try:
                widget.setPixmap(icons.pixmap(name, theme.icon_color(token), size))
            except Exception:
                pass
        for item in list(self.side_items.values()) + list(self._cat_items.values()):
            try:
                item._refresh_icon()
            except Exception:
                pass
        self._refresh_status_buttons()
        try:
            app = QApplication.instance()
            if app is not None:
                for w in app.allWidgets():
                    w.update()
        except Exception:
            pass

    def _on_system_scheme_signal(self, *args) -> None:
        self.on_system_theme_changed()

    def on_system_theme_changed(self) -> None:
        """系统深浅色变化（Windows 设置或 WM_SETTINGCHANGE 通知）时调用。"""
        if self.cfg.theme_mode != "auto":
            return
        if theme.resolve("auto") == theme.effective():
            return
        self._apply_theme()
        self._refresh_theme_buttons()

    def _panel_shortcut(self) -> QFrame:
        panel, lay = self._panel("桌面快捷方式", "在桌面上放一个「壁语」图标，以后双击就能打开")
        self.shortcut_btn = QPushButton(" 创建桌面快捷方式")
        self.shortcut_btn.setObjectName("Ghost")
        self.shortcut_btn.setIcon(icons.icon("shortcut", theme.icon_color("btn"), 15))
        self.shortcut_btn.setIconSize(QSize(15, 15))
        self.shortcut_btn.setCursor(Qt.PointingHandCursor)
        self.shortcut_btn.clicked.connect(self._create_shortcut)
        self._row(
            lay,
            "创建桌面快捷方式",
            "在桌面生成「壁语」快捷方式（.lnk）；已经存在时会更新为指向当前程序的位置，只影响当前用户。",
            self.shortcut_btn,
            last=True,
        )
        lay.addSpacing(8)
        self._refresh_shortcut_button()
        return panel

    def _refresh_shortcut_button(self) -> None:
        if not hasattr(self, "shortcut_btn"):
            return
        try:
            exists = shortcut.exists()
        except Exception:
            exists = False
        self.shortcut_btn.setText(" 重新创建桌面快捷方式" if exists else " 创建桌面快捷方式")
        self.shortcut_btn.setToolTip(f"将在桌面生成：{shortcut.shortcut_path()}")

    def _create_shortcut(self) -> None:
        if self._shortcut_busy:
            return
        self._shortcut_busy = True
        self.shortcut_btn.setEnabled(False)
        self.shortcut_btn.setText(" 正在创建…")

        def work() -> None:
            ok, msg = False, "创建快捷方式失败"
            try:
                ok, msg = shortcut.create()
            except Exception as exc:
                ok, msg = False, str(exc)
            self.shortcutCreated.emit(bool(ok), str(msg))

        threading.Thread(target=work, name="ShortcutCreate", daemon=True).start()

    def _on_shortcut_created(self, ok: bool, msg: str) -> None:
        self._shortcut_busy = False
        self.shortcut_btn.setEnabled(True)
        self._refresh_shortcut_button()
        if ok:
            self.toast.show_message("已在桌面创建「壁语」快捷方式")
        else:
            self.toast.show_message(msg or "创建快捷方式失败")

    def _panel_modes(self) -> QFrame:
        panel, lay = self._panel("运行场景", "打开后按场景自动切换；关闭则保持原来的播放状态")
        rows = [
            (
                "pause_on_fullscreen",
                "全屏应用或游戏时自动暂停",
                "检测到全屏窗口时暂停动态播放并露出兜底静态图，退出全屏后自动继续，不占用显卡。",
            ),
            (
                "pause_on_lock",
                "锁屏或休眠时自动暂停",
                "锁屏、睡眠或休眠时暂停动态壁纸；解锁或唤醒后自动恢复播放并重新挂载。",
            ),
            (
                "power_saver",
                "省电模式",
                "不播放动态壁纸，桌面只显示当前动态壁纸的兜底静态图，最省电。",
            ),
            (
                "silent",
                "静默模式",
                "不弹气泡通知，关闭主窗口后安静地待在托盘里继续工作。",
            ),
        ]
        for i, (key, title, desc) in enumerate(rows):
            sw = ToggleSwitch()
            sw.setChecked(bool(self.cfg.modes.get(key, DEFAULT_MODES[key])))
            sw.toggled.connect(lambda checked, k=key: self._on_mode_toggled(k, checked))
            self._mode_switches[key] = sw
            self._row(lay, title, desc, sw, last=(i == len(rows) - 1))
        lay.addSpacing(8)
        return panel

    def _panel_autostart(self) -> QFrame:
        panel, lay = self._panel("开机自启", "随 Windows 启动，开机后自动恢复到上次的状态")
        self.autostart_switch = ToggleSwitch()
        self.autostart_switch.setChecked(autostart.is_enabled())
        self.autostart_switch.toggled.connect(self._on_autostart_toggled)
        self._row(
            lay,
            "开机自动启动壁语",
            "写入当前用户的启动项，不需要管理员权限；重启电脑后壁纸、分类和场景设置都保持不变。",
            self.autostart_switch,
            last=True,
        )
        lay.addSpacing(8)
        return panel

    def _panel_data(self) -> QFrame:
        panel, lay = self._panel("本地数据", "完全离线运行，所有数据保存在这台电脑上")

        open_btn = QPushButton(" 打开文件夹")
        open_btn.setObjectName("Ghost")
        open_btn.setIcon(icons.icon("folder", theme.icon_color("btn"), 15))
        open_btn.setIconSize(QSize(15, 15))
        open_btn.setCursor(Qt.PointingHandCursor)
        open_btn.clicked.connect(self._open_data_dir)
        self.open_data_btn = open_btn
        self._row(
            lay,
            "数据保存位置",
            str(self.lib.root),
            open_btn,
        )

        self.lib_stat_label = QLabel("0 张")
        self.lib_stat_label.setObjectName("RowValue")
        self._row(
            lay,
            "壁纸库",
            "导入的壁纸副本、封面缩略图与兜底静态图都保存在这里，重启不会丢失。",
            self.lib_stat_label,
        )

        ver = QLabel("v1.0.0")
        ver.setObjectName("RowValue")
        self._row(
            lay,
            "关于壁语",
            f"{paths.APP_NAME} {paths.APP_VERSION} · 完全离线，不联网、不登录、不上传任何数据。",
            ver,
            last=True,
        )
        lay.addSpacing(8)
        return panel

    # ================================================================ 侧边栏逻辑
    def _on_side_clicked(self, key: str) -> None:
        if key == "nav:settings":
            self.show_settings()
            return
        self._filter = key
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self._search = ""
        self.stack.setCurrentIndex(0)
        self._refresh_library()
        self._update_side_selection()
        self.scroll.verticalScrollBar().setValue(0)

    def _update_side_selection(self) -> None:
        on_settings = self.stack.currentIndex() == 1
        self.settings_item.set_selected(on_settings)
        for key, item in self.side_items.items():
            item.set_selected((not on_settings) and key == self._filter)
        for key, item in self._cat_items.items():
            item.set_selected((not on_settings) and key == self._filter)

    def _rebuild_categories(self) -> None:
        snapshot = tuple(self.lib.categories)
        if snapshot == self._cat_snapshot and len(self._cat_items) == len(snapshot):
            for name in snapshot:
                item = self._cat_items.get(f"cat:{name}")
                if item is not None:
                    item.set_count(self.lib.category_count(name))
            if self._filter.startswith("cat:") and self._filter not in self._cat_items:
                self._filter = "filter:all"
            return
        self._cat_snapshot = snapshot
        while self.cat_layout.count():
            child = self.cat_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.deleteLater()
        self._cat_items = {}
        for name in snapshot:
            key = f"cat:{name}"
            item = SideItem(key, name, "folder", self.lib.category_count(name))
            item.clicked.connect(self._on_side_clicked)
            item.menuRequested.connect(self._on_side_context)
            self.cat_layout.addWidget(item)
            self._cat_items[key] = item
        if self._filter.startswith("cat:") and self._filter not in self._cat_items:
            self._filter = "filter:all"

    def _refresh_sidebar(self) -> None:
        self._rebuild_categories()
        static_n = sum(1 for e in self.lib.wallpapers if e.get("kind") == "static")
        dynamic_n = self.lib.count() - static_n
        self.side_items["filter:all"].set_count(self.lib.count())
        self.side_items["filter:static"].set_count(static_n)
        self.side_items["filter:dynamic"].set_count(dynamic_n)
        for name in self.lib.categories:
            item = self._cat_items.get(f"cat:{name}")
            if item is not None:
                item.set_count(self.lib.category_count(name))
        if hasattr(self, "lib_stat_label"):
            self.lib_stat_label.setText(f"{self.lib.count()} 张")
        self._update_side_selection()

    def _on_side_context(self, key: str, pos) -> None:
        if not key.startswith("cat:"):
            return
        name = key[4:]
        menu = QMenu(self)
        act_rename = menu.addAction(icons.icon("edit", theme.icon_color("btn"), 15), "重命名分类")
        act_delete = menu.addAction(icons.icon("trash", theme.icon_color("danger"), 15), "删除分类")
        chosen = menu.exec(pos)
        if chosen == act_rename:
            self._rename_category(name)
        elif chosen == act_delete:
            self._delete_category(name)

    def _new_category(self) -> None:
        name = ask_text(self, "新建分类", "给新分类起个名字：")
        if not name:
            return
        if name in self.lib.categories:
            self.toast.show_message("已经有同名分类了")
            return
        self.lib.add_category(name)
        self._refresh_sidebar()
        self.toast.show_message(f"已新建分类「{name}」")

    def _rename_category(self, name: str) -> None:
        new = ask_text(self, "重命名分类", "新的分类名称：", name)
        if not new or new == name:
            return
        if not self.lib.rename_category(name, new):
            self.toast.show_message("重命名失败：名称可能已存在")
            return
        if self._filter == f"cat:{name}":
            self._filter = f"cat:{new}"
        self._refresh_sidebar()
        self._refresh_library()
        self.toast.show_message("分类已重命名")

    def _delete_category(self, name: str) -> None:
        if not confirm(
            self,
            "删除分类",
            f"删除分类「{name}」？\n分类里的壁纸不会被删除，只会变成“未分类”。",
            "删除分类",
        ):
            return
        was_current_filter = self._filter == f"cat:{name}"
        self.lib.remove_category(name)
        if was_current_filter:
            self._filter = "filter:all"
        self._refresh_sidebar()
        self._refresh_library()
        self.toast.show_message("分类已删除")

    def _new_category_and_assign(self, wid: str) -> None:
        name = ask_text(self, "新建分类", "给新分类起个名字：")
        if not name:
            return
        if name not in self.lib.categories:
            self.lib.add_category(name)
        self.lib.set_category(wid, name)
        self._refresh_sidebar()
        self._refresh_library()
        self.toast.show_message(f"已归入分类「{name}」")

    # ================================================================ 壁纸库
    def _visible_entries(self) -> list[dict]:
        items = sorted(self.lib.wallpapers, key=lambda e: e.get("added_at", 0), reverse=True)
        if self._filter == "filter:static":
            items = [e for e in items if e.get("kind") == "static"]
        elif self._filter == "filter:dynamic":
            items = [e for e in items if e.get("kind") == "dynamic"]
        elif self._filter.startswith("cat:"):
            cat = self._filter[4:]
            items = [e for e in items if e.get("category") == cat]
        if self._search:
            q = self._search
            items = [
                e
                for e in items
                if q in e.get("title", "").lower() or q in (e.get("category") or "").lower()
            ]
        return items

    def _on_search(self, text: str) -> None:
        self._search = text.strip().lower()
        self._refresh_library()

    def _thumb_pixmap(self, path: str, reload: bool = False) -> QPixmap:
        """带 LRU 缓存的封面加载，切换分类/搜索/导入后刷新界面不用反复读盘解码。"""
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            return QPixmap()
        key = (path, mtime)
        pm = self._pix_cache.get(key)
        if pm is not None and not reload:
            self._pix_cache.move_to_end(key)
            return pm
        pm = QPixmap(path)
        if pm.isNull():
            return QPixmap()
        if reload:
            for old in [k for k in self._pix_cache if k[0] == path]:
                self._pix_cache.pop(old, None)
        self._pix_cache[key] = pm
        while len(self._pix_cache) > 64:
            self._pix_cache.popitem(last=False)
        return pm

    def _refresh_library(self) -> None:
        entries = self._visible_entries()
        while self.flow.count():
            item = self.flow.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._cards = {}
        current_id = self.cfg.current_id
        for entry in entries:
            card = WallpaperCard(
                entry, self._thumb_pixmap(str(self.lib.thumb_path(entry))), entry["id"] == current_id
            )
            card.applyRequested.connect(self._apply_wallpaper)
            card.deleteRequested.connect(self._delete_wallpaper)
            card.menuRequested.connect(self._show_card_menu)
            self.flow.addWidget(card)
            self._cards[entry["id"]] = card
        self.lib_stack.setCurrentIndex(0 if entries else 1)
        if not entries:
            if self.lib.count() == 0:
                self.empty_title.setText("壁纸库还是空的")
                self.empty_desc.setText("把电脑里的图片、GIF 或 MP4 视频导进来，点一下就能换成桌面壁纸。")
            else:
                self.empty_title.setText("没有找到匹配的壁纸")
                self.empty_desc.setText("换个关键词，或者切换左侧分类看看。")

        if self._filter == "filter:all":
            title = "全部壁纸"
        elif self._filter == "filter:static":
            title = "静态壁纸"
        elif self._filter == "filter:dynamic":
            title = "动态壁纸"
        else:
            title = self._filter[4:]
        self.lib_title.setText(title)
        sub = f"{len(entries)} 张壁纸"
        if entries:
            sub += " · 点击卡片设为桌面壁纸"
        self.lib_sub.setText(sub)
        self.grid_host.updateGeometry()

    def _update_current_marks(self) -> None:
        cur = self.cfg.current_id
        for wid, card in self._cards.items():
            card.set_current(wid == cur)

    def import_wallpapers(self) -> None:
        start_dir = Path.home() / "Pictures"
        files, _ = QFileDialog.getOpenFileNames(
            self, "导入壁纸", str(start_dir) if start_dir.exists() else str(Path.home()), IMPORT_FILTER
        )
        if files:
            self.import_files(files)

    def import_files(self, files: list[str]) -> None:
        files = [str(f) for f in files if str(f)]
        if not files:
            return
        if self._import_worker is not None and self._import_worker.isRunning():
            self.toast.show_message("上一批壁纸还在导入，请稍候")
            return
        if self._import_worker is not None:
            self._import_worker.deleteLater()
            self._import_worker = None
        category = self._filter[4:] if self._filter.startswith("cat:") else ""
        total = len(files)
        self._import_state = {"ok": [], "errors": [], "category": category, "total": total}
        worker = _ImportWorker(self.lib.root, files, category, self)
        worker.itemDone.connect(self._on_import_item)
        worker.progress.connect(self._on_import_progress)
        worker.finished.connect(self._on_import_finished)
        self._import_worker = worker
        self.import_btn.setEnabled(False)
        self.empty_import_btn.setEnabled(False)
        self.toast.show_message(f"正在导入 0/{total}…", 600000)
        worker.start()

    def _on_import_item(self, entry: object, err: str) -> None:
        st = self._import_state
        if st is None:
            return
        if isinstance(entry, dict):
            added = self.lib.add_prepared(entry, save=False)
            st["ok"].append(added)
            if added.get("format") == "video":
                self.start_probe(added)
        elif err:
            st["errors"].append(err)

    def _on_import_progress(self, done: int, total: int) -> None:
        if self._import_state is None:
            return
        if total > 1 and done < total:
            self.toast.show_message(f"正在导入 {done}/{total}…", 600000)

    def _on_import_finished(self) -> None:
        st = self._import_state or {"ok": [], "errors": [], "category": ""}
        self._import_state = None
        if self._import_worker is not None:
            self._import_worker.deleteLater()
            self._import_worker = None
        self.import_btn.setEnabled(True)
        self.empty_import_btn.setEnabled(True)
        added, errors = st["ok"], st["errors"]
        if added:
            self.lib.save()
            self._refresh_sidebar()
            self._refresh_library()
            msg = f"已导入 {len(added)} 张壁纸"
            if st.get("category"):
                msg += f"到「{st['category']}」"
            if errors:
                msg += f"，{len(errors)} 个未导入"
            self.toast.show_message(msg)
        elif errors:
            self.toast.show_message("导入失败：" + errors[0])
        else:
            self.toast._timer.stop()
            self.toast.hide()

    def start_probe(self, entry: dict) -> None:
        wid = entry.get("id")
        if not wid or entry.get("format") != "video":
            return
        if wid in self._probes or wid in self._probe_queue:
            return
        self._probe_queue.append(wid)
        self._pump_probe()

    def _pump_probe(self) -> None:
        """同一时间只跑一个封面探测，避免多个解码器同时占 CPU / 显存。"""
        if self._probe_running is not None:
            return
        while self._probe_queue:
            wid = self._probe_queue.popleft()
            entry = self.lib.get(wid)
            if not entry or entry.get("format") != "video" or wid in self._probes:
                continue
            probe = VideoThumbProbe(self.lib, entry, self)
            probe.finished.connect(self._on_probe_finished)
            self._probes[wid] = probe
            self._probe_running = wid
            probe.start()
            return

    def _on_probe_finished(self, wid: str, ok: bool) -> None:
        self._probes.pop(wid, None)
        if self._probe_running == wid:
            self._probe_running = None
        if ok:
            card = self._cards.get(wid)
            entry = self.lib.get(wid)
            if card is not None and entry is not None:
                card.thumb.set_pixmap(self._thumb_pixmap(str(self.lib.thumb_path(entry)), reload=True))
                if self.cfg.current_id == wid:
                    self._refresh_current_panel()
        QTimer.singleShot(0, self._pump_probe)

    def _apply_wallpaper(self, wid: str) -> None:
        entry = self.lib.get(wid)
        if not entry:
            return
        self.engine.apply(entry)
        if entry.get("kind") == "static":
            self.toast.show_message("已设为桌面壁纸")
        else:
            self.toast.show_message("动态壁纸已启用，正在自动截取兜底静态图…")

    def _delete_wallpaper(self, wid: str) -> None:
        entry = self.lib.get(wid)
        if not entry:
            return
        if not confirm(
            self,
            "删除壁纸",
            f"确定把「{entry.get('title', '未命名')}」从壁纸库移除吗？\n只会删除软件里的副本，不会动你电脑上的原文件。",
            "删除",
        ):
            return
        if self.cfg.current_id == wid:
            self.engine.clear()
        self.lib.remove(wid)
        self._refresh_sidebar()
        self._refresh_library()
        self._refresh_current_panel()
        self.toast.show_message("已从壁纸库移除")

    def _show_card_menu(self, wid: str, pos) -> None:
        entry = self.lib.get(wid)
        if not entry:
            return
        menu = QMenu(self)
        act_apply = menu.addAction(icons.icon("check", theme.icon_color("ok"), 16), "设为桌面壁纸")

        sub = menu.addMenu("移动到分类")
        group = QActionGroup(menu)
        group.setExclusive(True)
        cat_actions: dict = {}
        for cat in [""] + list(self.lib.categories):
            act = sub.addAction(cat or "未分类")
            act.setCheckable(True)
            act.setChecked((entry.get("category") or "") == cat)
            group.addAction(act)
            cat_actions[act] = cat
        sub.addSeparator()
        act_new_cat = sub.addAction("＋ 新建分类…")

        menu.addSeparator()
        act_regrab = None
        cur = self.engine.current
        if cur and cur.get("id") == wid and entry.get("kind") == "dynamic":
            act_regrab = menu.addAction(icons.icon("refresh", theme.icon_color("btn"), 15), "重新截取兜底静态图")
        act_del = menu.addAction(icons.icon("trash", theme.icon_color("danger"), 15), "从壁纸库删除")

        chosen = menu.exec(pos)
        if chosen is None:
            return
        if chosen == act_apply:
            self._apply_wallpaper(wid)
        elif chosen == act_new_cat:
            self._new_category_and_assign(wid)
        elif act_regrab is not None and chosen == act_regrab:
            self._regrab()
        elif chosen == act_del:
            self._delete_wallpaper(wid)
        elif chosen in cat_actions:
            new_cat = cat_actions[chosen]
            if (entry.get("category") or "") != new_cat:
                self.lib.set_category(wid, new_cat)
                self._refresh_sidebar()
                self._refresh_library()
                self.toast.show_message("已更新分类")

    # ================================================================ 设置页逻辑
    def _on_mode_toggled(self, key: str, checked: bool) -> None:
        self.cfg.set_mode(key, checked)
        self.engine.refresh_modes()
        title = MODE_TITLES.get(key, key)
        self.toast.show_message(("已开启「" if checked else "已关闭「") + title + "」")
        self._refresh_current_panel()

    def _on_autostart_toggled(self, checked: bool) -> None:
        ok = autostart.enable() if checked else autostart.disable()
        if not ok:
            self.autostart_switch.setChecked(not checked)
            self.toast.show_message("写入开机启动项失败，请检查系统设置")
            return
        self.toast.show_message("已开启开机自启" if checked else "已关闭开机自启")

    def _open_data_dir(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.lib.root)))

    def _regrab(self) -> None:
        if not (self.engine.current and self.engine.current.get("kind") == "dynamic"):
            return
        self.engine.regrab_fallback()
        self.toast.show_message("正在重新截取兜底静态图…")

    def _stop_dynamic(self) -> None:
        cur = self.engine.current
        if not (cur and cur.get("kind") == "dynamic"):
            return
        self.engine.stop_dynamic()
        self.toast.show_message("已停止动态壁纸，桌面保留兜底静态图")

    # ================================================================ 引擎信号
    def _on_state(self, text: str, level: str) -> None:
        self._state_text = text
        self._state_level = level
        self.status_text.setText(text)
        self.dot.setProperty("level", level)
        theme.repolish(self.dot)
        self._refresh_status_buttons()
        if self.stack.currentIndex() == 1:
            self._refresh_current_panel(meta_only=True)

    def _on_current_changed(self, wid: str) -> None:
        self._update_current_marks()
        self._refresh_current_panel()
        self._refresh_status_buttons()

    def _on_fallback(self, path: str) -> None:
        self._refresh_current_panel()
        if self.isVisible():
            self.toast.show_message("已自动截取兜底静态图并设为桌面底图")

    def _on_error(self, msg: str) -> None:
        if self.isVisible():
            self.toast.show_message(msg)

    def _refresh_status_buttons(self) -> None:
        cur = self.engine.current
        dynamic = bool(cur and cur.get("kind") == "dynamic")
        self.status_pause_btn.setVisible(dynamic)
        self.status_stop_btn.setVisible(dynamic)
        if dynamic:
            paused = self.cfg.dynamic_paused
            self.status_pause_btn.setText("继续播放" if paused else "暂停")
            self.status_pause_btn.setIcon(icons.icon("play" if paused else "pause", theme.icon_color("btn"), 13))

    def _refresh_current_panel(self, meta_only: bool = False) -> None:
        cur = self.engine.current
        entry = cur or self.lib.get(self.cfg.current_id)
        if entry is None:
            if not meta_only:
                self.cur_thumb.set_pixmap(None)
                self.cur_name.setText("还没有设置壁纸")
                self.cur_meta.setText("去壁纸库挑一张图片或动态壁纸吧")
                self.btn_regrab.setVisible(False)
                self.btn_stop.setVisible(False)
                self.btn_go.setVisible(True)
            return
        if not meta_only:
            pm = self._thumb_pixmap(str(self.lib.thumb_path(entry)))
            self.cur_thumb.set_pixmap(pm if not pm.isNull() else None)
            self.cur_name.setText(entry.get("title", "未命名"))
        kind = entry.get("kind")
        if kind == "static":
            w, h = entry.get("width") or 0, entry.get("height") or 0
            meta = "静态壁纸 · 已设为桌面背景"
            if w and h:
                meta = f"静态壁纸 · {w}×{h} · 已设为桌面背景"
            self.cur_meta.setText(meta)
            self.btn_regrab.setVisible(False)
            self.btn_stop.setVisible(False)
            self.btn_go.setVisible(False)
        else:
            fmt = "GIF" if entry.get("format") == "gif" else "视频"
            self.cur_meta.setText(f"{self._state_text} · {fmt}")
            self.btn_regrab.setVisible(True)
            self.btn_stop.setVisible(True)
            self.btn_go.setVisible(False)

    # ================================================================ 窗口行为
    def show_and_raise(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def show_settings(self) -> None:
        self.show_and_raise()
        self.stack.setCurrentIndex(1)
        self._update_side_selection()
        self._refresh_current_panel()

    def show_library(self) -> None:
        self.show_and_raise()
        self.stack.setCurrentIndex(0)
        self._update_side_selection()
        self._refresh_library()

    def set_allow_close(self, allow: bool) -> None:
        self._allow_close = allow

    def showEvent(self, event) -> None:
        super().showEvent(event)
        try:
            winapi.set_dark_titlebar(int(self.winId()), theme.is_dark())
        except Exception:
            pass

    def closeEvent(self, event) -> None:
        if self._allow_close:
            event.accept()
            return
        event.ignore()
        try:
            self.cfg.set_window_size(self.width(), self.height())
        except Exception:
            pass
        self.hide()
        self.hiddenToTray.emit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast._reposition()
