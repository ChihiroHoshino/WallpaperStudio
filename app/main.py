"""程序入口：单实例、托盘、会话事件监听、启动恢复。"""
from __future__ import annotations

import json
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QTimer, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QLinearGradient, QPainter, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QWidget

from . import autostart, paths, theme, winapi
from .engine import DynamicEngine
from .main_window import MainWindow
from .store import Config, Library
from .tray import AppTray

SERVER_NAME = "WallpaperStudio-SingleInstance"


def _fallback_logo() -> QPixmap:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    grad = QLinearGradient(0, 0, 64, 64)
    grad.setColorAt(0.0, QColor(theme.ACCENT))
    grad.setColorAt(1.0, QColor(theme.ACCENT_2))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(grad))
    p.drawRoundedRect(2, 2, 60, 60, 15, 15)
    p.setPen(QColor("#ffffff"))
    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(30)
    font.setBold(True)
    p.setFont(font)
    p.drawText(pm.rect(), Qt.AlignCenter, "壁")
    p.end()
    return pm


def make_icon() -> QIcon:
    ico = paths.asset_path("icon.ico")
    png = paths.asset_path("icon.png")
    if ico.is_file():
        icon = QIcon(str(ico))
        if not icon.isNull():
            return icon
    if png.is_file():
        icon = QIcon(str(png))
        if not icon.isNull():
            return icon
    return QIcon(_fallback_logo())


class _NativeFilter(QAbstractNativeEventFilter):
    """监听锁屏 / 解锁 / 休眠 / 唤醒消息。"""

    def __init__(self, engine: DynamicEngine, on_setting_change=None):
        super().__init__()
        self.engine = engine
        self.on_setting_change = on_setting_change

    def nativeEventFilter(self, eventType, message):
        addr = 0
        try:
            addr = int(message)
        except Exception:
            try:
                addr = int(message.__int__())
            except Exception:
                addr = 0
        if addr:
            try:
                msg = winapi.MSG.from_address(addr)
                m = msg.message
                w = int(msg.wParam)
                if m == winapi.WM_WTSSESSION_CHANGE:
                    if w == winapi.WTS_SESSION_LOCK:
                        self.engine.on_session_lock()
                    elif w == winapi.WTS_SESSION_UNLOCK:
                        self.engine.on_session_unlock()
                elif m == winapi.WM_POWERBROADCAST:
                    if w == winapi.PBT_APMSUSPEND:
                        self.engine.on_suspend()
                    elif w in (winapi.PBT_APMRESUMESUSPEND, winapi.PBT_APMRESUMEAUTOMATIC):
                        self.engine.on_resume()
                elif m == winapi.WM_SETTINGCHANGE:
                    # Windows 主题 / 个性化设置变化：由主窗口按“跟随系统”决定是否换肤
                    cb = self.on_setting_change
                    if cb is not None:
                        cb()
            except Exception:
                pass
        return False, 0


def _seed_samples_if_needed(lib: Library, cfg: Config) -> list[dict]:
    """首次运行时，把内置示例壁纸导入壁纸库（仍会复制到本机数据目录）。"""
    seeded_videos: list[dict] = []
    if cfg.first_run_done:
        return seeded_videos
    sample_root = paths.samples_dir()
    manifest = sample_root / "manifest.json"
    if manifest.is_file():
        try:
            items = json.loads(manifest.read_text(encoding="utf-8"))
        except Exception:
            items = []
        existing = {e.get("source_name") for e in lib.wallpapers}
        for item in items if isinstance(items, list) else []:
            src = sample_root / str(item.get("file", ""))
            if not src.is_file() or src.name in existing:
                continue
            entry, _err = lib.add_file(src, str(item.get("category", "")), str(item.get("title", "")) or None)
            if entry and entry.get("format") == "video":
                seeded_videos.append(entry)
    cfg.mark_first_run_done()
    return seeded_videos


def run(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv if argv is None else argv)
    if "--create-shortcut" in raw_argv:
        # 命令行快捷创建：壁语.exe --create-shortcut（成功返回 0，失败返回 2）
        from . import shortcut

        ok, _msg = shortcut.create()
        return 0 if ok else 2
    hidden = any(a in ("--autostart", "--hidden") for a in raw_argv)
    qt_argv = [a for a in raw_argv if a not in ("--autostart", "--hidden")]

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(qt_argv)
    app.setApplicationName(paths.APP_ID)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    icon = make_icon()
    app.setWindowIcon(icon)

    # 单实例：已有实例在运行时，让它把窗口显示出来
    probe = QLocalSocket()
    probe.connectToServer(SERVER_NAME)
    if probe.waitForConnected(200):
        probe.write(b"show\n")
        probe.flush()
        probe.waitForBytesWritten(300)
        probe.disconnectFromServer()
        return 0

    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer()
    server.listen(SERVER_NAME)

    root = paths.data_dir()
    cfg = Config(root)
    theme.apply(app, cfg.theme_mode)
    lib = Library(root)
    seeded_videos = _seed_samples_if_needed(lib, cfg)
    try:
        autostart.sync_command_if_enabled()
    except Exception:
        pass

    engine = DynamicEngine(lib, cfg)
    win = MainWindow(lib, cfg, engine)

    for entry in seeded_videos:
        entry = lib.get(entry["id"])
        if entry:
            win.start_probe(entry)

    quitting = {"done": False}

    def quit_app() -> None:
        if quitting["done"]:
            return
        quitting["done"] = True
        try:
            cfg.set_window_size(win.width(), win.height())
        except Exception:
            pass
        win.set_allow_close(True)
        try:
            win.close()
        except Exception:
            pass
        try:
            engine.shutdown()
        except Exception:
            pass
        try:
            tray.hide()
        except Exception:
            pass
        try:
            server.close()
        except Exception:
            pass
        app.quit()

    tray = AppTray(icon, win, cfg, engine, quit_app)

    def _on_new_connection() -> None:
        while server.hasPendingConnections():
            conn = server.nextPendingConnection()
            conn.waitForReadyRead(150)
            data = bytes(conn.readAll())
            conn.disconnectFromServer()
            if b"show" in data:
                QTimer.singleShot(0, win.show_and_raise)
            elif b"quit" in data:
                QTimer.singleShot(0, quit_app)

    server.newConnection.connect(_on_new_connection)

    # 监听锁屏 / 休眠（用于自动暂停动态壁纸）
    theme_debounce = QTimer()
    theme_debounce.setSingleShot(True)
    theme_debounce.setInterval(120)
    theme_debounce.timeout.connect(win.on_system_theme_changed)

    wts_widget = QWidget()
    wts_widget.setFixedSize(1, 1)
    try:
        wts_hwnd = int(wts_widget.winId())
        native_filter = _NativeFilter(engine, lambda: theme_debounce.start())
        app.installNativeEventFilter(native_filter)
        winapi.wts_register(wts_hwnd)
    except Exception:
        pass

    if not hidden:
        win.show()
        win.raise_()
        win.activateWindow()

    QTimer.singleShot(300, engine.start)
    return app.exec()
