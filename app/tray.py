"""系统托盘图标与菜单。"""
from __future__ import annotations

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .engine import DynamicEngine
from .store import Config


class AppTray(QSystemTrayIcon):
    def __init__(self, icon, win, cfg: Config, engine: DynamicEngine, on_quit, parent: QObject | None = None):
        super().__init__(icon, parent)
        self.win = win
        self.cfg = cfg
        self.engine = engine
        self._on_quit = on_quit

        self.setToolTip("壁语 · 本地壁纸")
        menu = QMenu()
        self.act_open = menu.addAction("打开壁语")
        self.act_open.triggered.connect(self.win.show_and_raise)
        menu.addSeparator()
        self.act_pause = menu.addAction("暂停动态壁纸")
        self.act_pause.triggered.connect(self.engine.toggle_user_pause)
        self.act_regrab = menu.addAction("重新截取兜底静态图")
        self.act_regrab.triggered.connect(self.engine.regrab_fallback)
        menu.addSeparator()
        self.act_settings = menu.addAction("场景与设置")
        self.act_settings.triggered.connect(self.win.show_settings)
        menu.addSeparator()
        self.act_quit = menu.addAction("退出壁语")
        self.act_quit.triggered.connect(self._on_quit)
        self.setContextMenu(menu)

        self.activated.connect(self._on_activated)
        self.engine.currentChanged.connect(self._on_engine_changed)
        self.engine.stateChanged.connect(self._on_engine_changed)
        self.win.hiddenToTray.connect(self._on_hidden_to_tray)
        self.refresh()
        self.show()

    def _on_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.win.show_and_raise()

    def _on_engine_changed(self, *args) -> None:
        self.refresh()

    def refresh(self) -> None:
        cur = self.engine.current
        dynamic = bool(cur and cur.get("kind") == "dynamic")
        self.act_pause.setEnabled(dynamic)
        self.act_regrab.setEnabled(dynamic)
        if dynamic:
            self.act_pause.setText("继续动态壁纸" if self.cfg.dynamic_paused else "暂停动态壁纸")
        else:
            self.act_pause.setText("暂停动态壁纸")
        tip = "壁语 · 本地壁纸"
        if cur:
            tip += f"\n当前：{cur.get('title', '未命名')}（{'动态' if dynamic else '静态'}）"
        self.setToolTip(tip)

    def _on_hidden_to_tray(self) -> None:
        if self.cfg.silent:
            return
        try:
            self.showMessage(
                "壁语仍在后台运行",
                "动态壁纸会继续播放，点击托盘图标可以随时回来。",
                QSystemTrayIcon.Information,
                3500,
            )
        except Exception:
            pass
