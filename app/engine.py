"""动态壁纸引擎：视频 / GIF 播放、自动截取兜底静态图、场景暂停与恢复。

性能要点：
- 设置系统壁纸（SystemParametersInfo 约 0.5~1 秒）与保存兜底图都在后台线程完成，界面不卡顿；
- 兜底图优先直接取自主播放器的视频帧，不再额外启动第二个解码器；
- 全屏/挂载监控定时器只在动态壁纸真正播放时运行，静态壁纸或暂停时完全停掉。
"""
from __future__ import annotations

import queue
import threading

from PySide6.QtCore import QObject, QRectF, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QImage, QMovie, QPainter
from PySide6.QtMultimedia import QMediaPlayer, QVideoFrame, QVideoSink
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QStackedLayout, QWidget

from . import imgutil, winapi
from .store import Config, Library


class StillGrabber(QObject):
    """备用抓帧器：当主播放器没有送出画面时，用独立的静音播放器抓一帧。"""

    grabbed = Signal(object)  # QImage
    failed = Signal(str)

    def __init__(self, path: str, delay_ms: int = 900, parent: QObject | None = None):
        super().__init__(parent)
        self.path = path
        self.delay_ms = delay_ms
        self._attempts = 0
        self._done = False
        self._image: QImage | None = None

        self.player = QMediaPlayer(self)
        self.sink = QVideoSink(self)
        self.player.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self._on_frame)
        self.player.errorOccurred.connect(self._on_error)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._attempt)

    def start(self) -> None:
        self.player.setSource(QUrl.fromLocalFile(self.path))
        self.player.play()
        self._timer.start(self.delay_ms)

    def cancel(self) -> None:
        if self._done:
            return
        self._done = True
        self._timer.stop()
        try:
            self.player.stop()
            self.player.setSource(QUrl())
        except Exception:
            pass
        self.deleteLater()

    def _on_frame(self, frame) -> None:
        if frame is None or not frame.isValid():
            return
        try:
            img = frame.toImage()
        except Exception:
            return
        if img is not None and not img.isNull():
            self._image = img

    def _attempt(self) -> None:
        if self._done:
            return
        self._attempts += 1
        if self._image is not None and not imgutil.qimage_is_black(self._image):
            img = self._image
            self._finish()
            self.grabbed.emit(img)
            return
        if self._attempts >= 14:
            self._finish()
            self.failed.emit("未能从视频中截取到画面")
            return
        self._timer.start(320)

    def _on_error(self, *args) -> None:
        if self._done:
            return
        self._finish()
        self.failed.emit("无法解码该视频")

    def _finish(self) -> None:
        self._done = True
        self._timer.stop()
        try:
            self.player.stop()
            self.player.setSource(QUrl())
        except Exception:
            pass
        self.deleteLater()


class GifSurface(QWidget):
    """把 GIF 按“铺满裁切”的方式画到桌面上。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.movie = QMovie(self)
        self.movie.frameChanged.connect(self._on_frame)
        self._image: QImage | None = None

    def load(self, path: str) -> None:
        self.movie.stop()
        self._image = None
        self.movie.setFileName(path)
        self.movie.start()

    def _on_frame(self) -> None:
        img = self.movie.currentImage()
        if img is not None and not img.isNull():
            self._image = img
            self.update()

    def current_image(self) -> QImage | None:
        return self._image

    def pause(self) -> None:
        self.movie.setPaused(True)

    def resume(self) -> None:
        self.movie.setPaused(False)

    def stop(self) -> None:
        self.movie.stop()
        self._image = None
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#000000"))
        img = self._image
        if img is None or img.isNull():
            return
        w, h = self.width(), self.height()
        iw, ih = img.width(), img.height()
        if w <= 0 or h <= 0 or iw <= 0 or ih <= 0:
            return
        scale = max(w / iw, h / ih)
        sw, sh = w / scale, h / scale
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.drawImage(
            QRectF(0, 0, w, h),
            img,
            QRectF((iw - sw) / 2, (ih - sh) / 2, sw, sh),
        )


class _DeskIO(QObject):
    """桌面 I/O 后台线程：保存兜底图、调用系统接口设置壁纸，避免阻塞界面。"""

    fallbackDone = Signal(int, str, bool)   # serial, path, ok
    setDone = Signal(str, bool, bool)       # path, ok, 是否需要报告失败

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._q: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self._serial = -1
        self._thread = threading.Thread(target=self._loop, name="WallpaperDeskIO", daemon=True)
        self._thread.start()

    def set_serial(self, serial: int) -> None:
        with self._lock:
            self._serial = serial

    def _is_current(self, serial: int) -> bool:
        with self._lock:
            return serial == self._serial

    def post_set(self, path: str, serial: int | None = None, notice: bool = False) -> None:
        self._q.put(("set", path, serial, notice))

    def post_fallback(self, image: QImage, path: str, serial: int) -> None:
        self._q.put(("fallback", image, path, serial))

    def stop(self) -> None:
        self._q.put(None)
        self._thread.join(timeout=3.0)

    def _loop(self) -> None:
        while True:
            task = self._q.get()
            if task is None:
                return
            try:
                if task[0] == "set":
                    _, path, serial, notice = task
                    if serial is not None and not self._is_current(serial):
                        continue
                    ok = bool(winapi.set_wallpaper(path))
                    self.setDone.emit(path, ok, bool(notice) and not ok)
                else:
                    _, image, path, serial = task
                    if not self._is_current(serial):
                        continue
                    try:
                        ok = bool(image.save(path, "JPG", 92))
                    except Exception:
                        ok = False
                    if not ok:
                        self.fallbackDone.emit(serial, path, False)
                        continue
                    if not self._is_current(serial):
                        continue
                    wok = bool(winapi.set_wallpaper(path))
                    self.fallbackDone.emit(serial, path, wok)
            except Exception:
                # 后台线程不能因单次失败退出
                continue


class DynamicEngine(QObject):
    stateChanged = Signal(str, str)      # 状态文字, 级别（play/paused/idle/static/error）
    currentChanged = Signal(str)         # 当前壁纸 id，空字符串表示无
    fallbackUpdated = Signal(str)        # 兜底静态图路径
    errorOccurred = Signal(str)

    def __init__(self, lib: Library, cfg: Config, parent: QObject | None = None):
        super().__init__(parent)
        self.lib = lib
        self.cfg = cfg
        self.current: dict | None = None
        self.mode: str | None = None  # "video" | "gif"
        self.reasons: set[str] = set()

        self._fs_now = False
        self._lock_now = False
        self._workerw = 0
        self._attached = False
        self._qt_shown = False
        self._still_ready = False
        self._error_text = ""
        self._serial = 0
        self._gif_attempts = 0
        self._grabber: StillGrabber | None = None
        self._capture_attempts = 0
        self._capture_active = False
        self._latest_frame: QVideoFrame | None = None
        self.last_fallback_source = ""   # sink / grabber / gif，记录兜底图来源便于自测

        # 后台 I/O
        self._io = _DeskIO(self)
        self._io.setDone.connect(self._on_set_done)
        self._io.fallbackDone.connect(self._on_fallback_done)

        # 承载动态壁纸的窗口，最终会被挂到桌面 WorkerW 下面
        self.container = QWidget(
            None,
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus,
        )
        self.container.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.container.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.container.setFocusPolicy(Qt.NoFocus)
        self.container.setStyleSheet("background:#000000;")
        self.container.setWindowTitle("壁语 · 动态壁纸")

        self._stack = QStackedLayout(self.container)
        self._stack.setContentsMargins(0, 0, 0, 0)
        self.video_widget = QVideoWidget(self.container)
        self.video_widget.setFocusPolicy(Qt.NoFocus)
        self.video_widget.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.video_widget.setStyleSheet("background:#000000;")
        self.video_widget.setAspectRatioMode(Qt.KeepAspectRatioByExpanding)
        self.gif_widget = GifSurface(self.container)
        self._stack.addWidget(self.video_widget)
        self._stack.addWidget(self.gif_widget)
        self._stack.setCurrentWidget(self.video_widget)

        # 主动态播放器（不创建音频输出，壁纸本身不需要声音，可少占一路音频管线）
        self.player = QMediaPlayer(self)
        self.player.setVideoOutput(self.video_widget)
        self.player.setLoops(QMediaPlayer.Loops.Infinite)
        self.player.errorOccurred.connect(self._on_player_error)

        # 复用主播放器送出的视频帧作为兜底图来源，避免重复解码
        try:
            self._main_sink = self.video_widget.videoSink()
            if self._main_sink is not None:
                self._main_sink.videoFrameChanged.connect(self._on_main_frame)
        except Exception:
            self._main_sink = None

        # 周期检查：全屏前台窗口、WorkerW 是否还有效（只在播放时运行）
        self._monitor_timer = QTimer(self)
        self._monitor_timer.setInterval(1500)
        self._monitor_timer.timeout.connect(self._tick)

    # ------------------------------------------------------------------ 公共接口
    def start(self) -> None:
        self.restore()
        self._update_timer()

    def restore(self) -> None:
        entry = self.lib.get(self.cfg.current_id)
        if entry:
            self.apply(entry)
        else:
            self._emit_state()

    def apply(self, entry: dict | None) -> None:
        if entry is None:
            self.clear()
            return
        if entry.get("kind") == "static" or entry.get("format") == "image":
            self._teardown_playback()
            self.current = entry
            self._apply_static(entry)
        else:
            self._start_dynamic(entry)

    def clear(self) -> None:
        """取消当前壁纸（停止动态播放；桌面保留已生效的静态画面）。"""
        self._teardown_playback()
        self.current = None
        self.cfg.set_current(None)
        if self.cfg.dynamic_paused:
            self.cfg.set_dynamic_paused(False)
        self.currentChanged.emit("")
        self._emit_state()

    def stop_dynamic(self) -> None:
        """停止动态壁纸：退出动态播放，桌面停留在兜底静态图。"""
        self.clear()

    def toggle_user_pause(self) -> None:
        self.set_user_paused(not self.cfg.dynamic_paused)

    def set_user_paused(self, paused: bool) -> None:
        self.cfg.set_dynamic_paused(bool(paused))
        self.refresh_modes()

    def refresh_modes(self) -> None:
        """根据设置与当前场景重新计算暂停原因。"""
        self.reasons = self._compute_reasons()
        self._sync()

    def _compute_reasons(self) -> set[str]:
        reasons: set[str] = set()
        if self.cfg.dynamic_paused:
            reasons.add("user")
        if self.cfg.modes.get("power_saver"):
            reasons.add("saver")
        if self.cfg.modes.get("pause_on_fullscreen", True) and self._fs_now:
            reasons.add("fullscreen")
        if self.cfg.modes.get("pause_on_lock", True) and self._lock_now:
            reasons.add("lock")
        return reasons

    def current_reasons(self) -> set[str]:
        return set(self.reasons)

    def shutdown(self) -> None:
        self._teardown_playback()
        self._monitor_timer.stop()
        try:
            self._io.stop()
        except Exception:
            pass
        try:
            winapi.detach_from_desktop(int(self.container.winId()))
        except Exception:
            pass

    # ------------------------------------------------------------------ 会话事件（锁屏 / 休眠）
    def on_session_lock(self) -> None:
        self._lock_now = True
        self.refresh_modes()

    def on_session_unlock(self) -> None:
        self._lock_now = False
        self.refresh_modes()
        self._after_resume()

    def on_suspend(self) -> None:
        self._lock_now = True
        self.refresh_modes()

    def on_resume(self) -> None:
        self._lock_now = False
        self.refresh_modes()
        self._after_resume()

    def _after_resume(self) -> None:
        if not self.current or self.current.get("kind") != "dynamic":
            return
        # 休眠/锁屏后 Windows 可能重绘桌面并重建 WorkerW，这里重新铺底图并挂载
        fb = self.lib.fallback_path(self.current["id"])
        if fb.is_file():
            self._io.post_set(str(fb), serial=self._serial)
        self._attached = False
        self._sync()

    # ------------------------------------------------------------------ 状态
    def _emit_state(self) -> None:
        text, level = self._state()
        self.stateChanged.emit(text, level)

    def _state(self) -> tuple[str, str]:
        cur = self.current
        if not cur:
            return "未设置壁纸 · 在壁纸库里挑一张设为桌面", "idle"
        if self._error_text:
            return self._error_text, "error"
        if cur.get("kind") != "dynamic":
            return "静态壁纸已生效", "static"
        if "lock" in self.reasons:
            return "已暂停 · 锁屏或休眠中", "paused"
        if "fullscreen" in self.reasons:
            return "已暂停 · 检测到全屏应用", "paused"
        if "saver" in self.reasons:
            return "省电模式 · 仅显示兜底静态图", "paused"
        if "user" in self.reasons:
            return "已手动暂停 · 显示兜底静态图", "paused"
        if not self._still_ready:
            return "动态壁纸启动中…", "play"
        kind = "GIF 动态壁纸播放中" if self.mode == "gif" else "动态壁纸播放中"
        return f"{kind} · 兜底静态图已同步", "play"

    # ------------------------------------------------------------------ 静态壁纸
    def _apply_static(self, entry: dict) -> None:
        self._serial += 1
        self._io.set_serial(self._serial)
        path = self._static_ready_path(entry)
        self._error_text = ""
        self.cfg.set_current(entry["id"])
        # 后台线程调用系统接口，界面立即响应
        self._io.post_set(str(path), serial=self._serial, notice=True)
        self.currentChanged.emit(entry["id"])
        self._emit_state()

    def _static_ready_path(self, entry: dict):
        path = self.lib.file_path(entry)
        if path.suffix.lower() in (".jpg", ".jpeg", ".png", ".bmp"):
            return path
        # webp 等格式 Windows 不能直接当壁纸，转成 JPG 放缓存（通常在导入时已生成）
        cache = self.lib.root / "cache" / f"static-{entry['id']}.jpg"
        if cache.is_file():
            return cache
        from . import thumbs

        if thumbs.convert_to_jpg(path, cache):
            return cache
        return path

    def _on_set_done(self, path: str, ok: bool, notice: bool) -> None:
        if not notice or not self.current or self.current.get("kind") != "static":
            return
        if ok:
            if self._error_text:
                self._error_text = ""
                self._emit_state()
            return
        self._error_text = "设置桌面壁纸失败"
        self._emit_state()
        self.errorOccurred.emit(self._error_text)

    # ------------------------------------------------------------------ 动态壁纸
    def _start_dynamic(self, entry: dict) -> None:
        self._serial += 1
        serial = self._serial
        self._io.set_serial(serial)
        self._cancel_capture()
        self._capture_active = False
        self._latest_frame = None
        self.player.stop()
        self.gif_widget.stop()
        self._still_ready = False
        self._error_text = ""
        self._gif_attempts = 0
        self._capture_attempts = 0
        self.last_fallback_source = ""

        self.current = entry
        fmt = entry.get("format")
        self.mode = "gif" if fmt == "gif" else "video"
        self.cfg.set_current(entry["id"])

        # 先把底图换成新的（有缓存用缓存，没有先用封面顶着），避免切换时露出旧壁纸
        fb = self.lib.fallback_path(entry["id"])
        if fb.is_file():
            self._io.post_set(str(fb), serial=serial)
        else:
            thumb = self.lib.thumb_path(entry)
            if thumb.is_file():
                self._io.post_set(str(thumb), serial=serial)

        url = QUrl.fromLocalFile(str(self.lib.file_path(entry)))
        if self.mode == "video":
            self._stack.setCurrentWidget(self.video_widget)
            self.player.setSource(url)
            # 只有当前不处于暂停场景时才真正起播；否则交给 _sync 释放解码器（暂停时不占资源）
            if not self._compute_reasons():
                self.player.play()
        else:
            self.player.setSource(QUrl())  # 释放上一个视频的解码器
            self._stack.setCurrentWidget(self.gif_widget)
            self.gif_widget.load(str(self.lib.file_path(entry)))

        self.reasons = self._compute_reasons()
        self.currentChanged.emit(entry["id"])
        self._sync()

        if self.mode == "video":
            self._begin_video_capture(serial, delay_ms=650)
        else:
            QTimer.singleShot(450, lambda s=serial: self._gif_capture(s))

    def _begin_video_capture(self, serial: int, delay_ms: int = 650) -> None:
        if serial != self._serial:
            return
        self._capture_active = True
        self._capture_attempts = 0
        QTimer.singleShot(delay_ms, lambda s=serial: self._video_capture(s))

    def _on_main_frame(self, frame) -> None:
        # 只在抓取窗口内记住最新一帧（持有引用开销极小，真正转图只在抓取时做一次）
        if self._capture_active and frame is not None and frame.isValid():
            self._latest_frame = frame

    def _video_capture(self, serial: int) -> None:
        if serial != self._serial or self.mode != "video" or not self.current:
            return
        img: QImage | None = None
        frame = self._latest_frame
        if frame is not None and frame.isValid():
            try:
                img = frame.toImage()
            except Exception:
                img = None
        if img is not None and not img.isNull() and not imgutil.qimage_is_black(img):
            self._capture_active = False
            self._latest_frame = None
            self._on_still(serial, img, "sink")
            return
        self._capture_attempts += 1
        if self._capture_attempts < 7:
            QTimer.singleShot(240, lambda s=serial: self._video_capture(s))
            return
        # 主播放器没有送出可用画面（例如启动时就被暂停）：退回独立播放器抓帧
        self._capture_active = False
        self._latest_frame = None
        self._start_grabber(serial, delay_ms=450)

    def _start_grabber(self, serial: int, delay_ms: int = 450) -> None:
        if serial != self._serial or not self.current:
            return
        grabber = StillGrabber(str(self.lib.file_path(self.current)), delay_ms=delay_ms, parent=self)
        grabber.grabbed.connect(lambda img, s=serial: self._on_still(s, img, "grabber"))
        grabber.failed.connect(lambda msg, s=serial: self._on_still_failed(s, msg))
        self._grabber = grabber
        grabber.start()

    def regrab_fallback(self) -> None:
        """对当前动态壁纸重新截取一张兜底静态图。"""
        if not self.current or self.current.get("kind") != "dynamic":
            return
        if self.mode not in ("video", "gif"):
            return
        self._serial += 1
        serial = self._serial
        self._io.set_serial(serial)
        self._cancel_capture()
        self._capture_active = False
        self._latest_frame = None
        if self.mode == "video":
            self._begin_video_capture(serial, delay_ms=120)
        else:
            self._gif_attempts = 0
            QTimer.singleShot(60, lambda s=serial: self._gif_capture(s))

    def _gif_capture(self, serial: int) -> None:
        if serial != self._serial or self.mode != "gif" or not self.current:
            return
        img = self.gif_widget.current_image()
        if img is None or img.isNull() or imgutil.qimage_is_black(img):
            self._gif_attempts += 1
            if self._gif_attempts < 10:
                QTimer.singleShot(220, lambda: self._gif_capture(serial))
            else:
                self._on_still_failed(serial, "未能截取 GIF 画面")
            return
        self._on_still(serial, img, "gif")

    def _on_still(self, serial: int, img: QImage, source: str = "") -> None:
        if serial != self._serial or not self.current:
            return
        self.last_fallback_source = source
        self._grabber = None
        self._capture_active = False
        fb = self.lib.fallback_path(self.current["id"])
        try:
            copy = img.copy()
        except Exception:
            copy = img
        # 编码与设置系统壁纸都放到后台线程
        self._io.post_fallback(copy, str(fb), serial)

    def _on_fallback_done(self, serial: int, path: str, ok: bool) -> None:
        if serial != self._serial or not self.current:
            return
        self._grabber = None
        if not ok:
            self._on_still_failed(serial, "兜底静态图保存或设置失败")
            return
        self._still_ready = True
        self._error_text = ""
        self.fallbackUpdated.emit(path)
        self._emit_state()
        self._sync()

    def _on_still_failed(self, serial: int, msg: str) -> None:
        if serial != self._serial:
            return
        self._grabber = None
        self._capture_active = False
        self._still_ready = True
        self._error_text = msg or "无法截取兜底静态图"
        self._emit_state()
        self.errorOccurred.emit(self._error_text)
        self._sync()

    def _on_player_error(self, error, error_string: str = "") -> None:
        if self.mode != "video" or not self.current:
            return
        detail = error_string or "无法播放该视频"
        self._error_text = f"播放失败 · {detail}"
        self._emit_state()

    def _cancel_capture(self) -> None:
        if self._grabber is not None:
            try:
                self._grabber.cancel()
            except Exception:
                pass
            self._grabber = None

    def _teardown_playback(self) -> None:
        self._serial += 1
        self._io.set_serial(self._serial)
        self._cancel_capture()
        self._capture_active = False
        self._latest_frame = None
        try:
            self.player.stop()
            self.player.setSource(QUrl())
        except Exception:
            pass
        self.gif_widget.stop()
        self._hide_surface()
        self.mode = None
        self._still_ready = False
        self._error_text = ""
        self.reasons = set()
        self._update_timer()

    # ---- 挂载与显隐 ----
    def _ensure_attached(self) -> bool:
        if not self.current:
            return False
        hwnd = int(self.container.winId())
        x, y, w, h = winapi.primary_monitor_rect()
        workerw = self._workerw
        if not self._attached or not workerw or not winapi.is_window(workerw) or winapi.window_parent(hwnd) != workerw:
            workerw = winapi.find_desktop_workerw()
            if not workerw:
                return False
        if not self._qt_shown:
            self.container.setGeometry(-32000, -32000, 320, 180)
            self.container.show()
            self._qt_shown = True
        ok = winapi.attach_to_desktop(hwnd, workerw, x, y, w, h)
        if ok:
            self._workerw = workerw
            self._attached = True
        return ok

    def _show_surface(self) -> None:
        hwnd = int(self.container.winId())
        if self._attached and winapi.window_parent(hwnd) == self._workerw:
            winapi.show_window_no_activate(hwnd)

    def _hide_surface(self) -> None:
        if self._qt_shown:
            try:
                hwnd = int(self.container.winId())
                winapi.hide_window(hwnd)
            except Exception:
                pass

    def _sync(self) -> None:
        if not self.current or self.mode not in ("video", "gif") or self.current.get("kind") != "dynamic":
            self._hide_surface()
            self._update_timer()
            self._emit_state()
            return

        active = (not self.reasons) and (not self._error_text)
        if active:
            self._ensure_attached()
            self._show_surface()
            if self.mode == "video":
                if self.player.source().isEmpty():
                    # 之前暂停时释放了解码器，这里重新载入并开始播放
                    self.player.setSource(QUrl.fromLocalFile(str(self.lib.file_path(self.current))))
                    self.player.play()
                elif self.player.playbackState() != QMediaPlayer.PlayingState:
                    self.player.play()
            else:
                self.gif_widget.resume()
        else:
            if self.mode == "video":
                # 暂停（手动 / 省电 / 锁屏 / 全屏）时直接停掉并释放视频解码器与显存，恢复时再重新载入
                self._release_video()
            else:
                # GIF 在等待截取兜底图时不要暂停，否则拿不到画面
                if self._still_ready or self._error_text:
                    self.gif_widget.pause()
            self._hide_surface()
        self._update_timer()
        self._emit_state()

    def _release_video(self) -> None:
        try:
            if self.player.playbackState() != QMediaPlayer.StoppedState:
                self.player.stop()
            if not self.player.source().isEmpty():
                self.player.setSource(QUrl())
        except Exception:
            pass

    # ---- 低频监控：只在播放动态壁纸时运行 ----
    def _update_timer(self) -> None:
        fs_on = bool(self.cfg.modes.get("pause_on_fullscreen", True))
        self._monitor_timer.setInterval(1500 if fs_on else 3000)
        if self._should_poll():
            if not self._monitor_timer.isActive():
                self._monitor_timer.start()
        elif self._monitor_timer.isActive():
            self._monitor_timer.stop()

    def _should_poll(self) -> bool:
        cur = self.current
        if not cur or cur.get("kind") != "dynamic" or self.mode not in ("video", "gif"):
            return False
        if self._error_text:
            return False
        if self.reasons & {"user", "saver", "lock"}:
            return False
        if self.cfg.modes.get("pause_on_fullscreen", True):
            # 播放中或仅因全屏而暂停，都需要继续轮询以检测退出全屏
            return True
        # 关闭了全屏检测时，仅需在播放中确认挂载没有失效
        return self._attached and not self.reasons

    def _tick(self) -> None:
        cur = self.current
        if not cur or cur.get("kind") != "dynamic":
            self._monitor_timer.stop()
            self._fs_now = False
            return
        if self.reasons & {"user", "saver", "lock"} or self._error_text:
            self._monitor_timer.stop()
            return
        fs = False
        if self.cfg.modes.get("pause_on_fullscreen", True):
            try:
                fs = winapi.foreground_is_fullscreen()
            except Exception:
                fs = False
        if fs != self._fs_now:
            self._fs_now = fs
            self.refresh_modes()  # 内部会 _sync 并重估定时器
            return
        if self._attached and not self.reasons:
            hwnd = int(self.container.winId())
            workerw = self._workerw
            if not workerw or not winapi.is_window(workerw) or winapi.window_parent(hwnd) != workerw:
                # 资源管理器重启或系统重建桌面后，自动重新挂载
                self._attached = False
                self._sync()
        else:
            self._update_timer()
