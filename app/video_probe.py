"""异步从视频里抓一帧作为封面缩略图（由界面排队串行执行，避免同时开多个解码器）。"""
from __future__ import annotations

import time

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtMultimedia import QMediaPlayer, QVideoSink

from . import imgutil
from .store import Library


class VideoThumbProbe(QObject):
    finished = Signal(str, bool)  # wallpaper id, 是否成功

    def __init__(self, lib: Library, entry: dict, parent: QObject | None = None):
        super().__init__(parent)
        self.lib = lib
        self.entry = entry
        self._done = False
        self._attempts = 0
        self._image = None
        self._started_at = 0.0

        # 探测封面同样不需要音频输出
        self.player = QMediaPlayer(self)
        self.sink = QVideoSink(self)
        self.player.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self._on_frame)
        self.player.errorOccurred.connect(self._on_error)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._attempt)

    def start(self) -> None:
        self._started_at = time.monotonic()
        self.player.setSource(QUrl.fromLocalFile(str(self.lib.file_path(self.entry))))
        self.player.play()
        self._timer.start(450)

    def _on_frame(self, frame) -> None:
        if self._done or frame is None or not frame.isValid():
            return
        try:
            img = frame.toImage()
        except Exception:
            return
        if img is None or img.isNull():
            return
        self._image = img
        # 已经拿到有效画面就不用等定时器，短暂延时后直接收尾
        if not self._timer.isActive() or time.monotonic() - self._started_at >= 0.18:
            if not imgutil.qimage_is_black(img):
                self._timer.start(60)

    def _attempt(self) -> None:
        if self._done:
            return
        self._attempts += 1
        if self._image is not None and not imgutil.qimage_is_black(self._image):
            ok = imgutil.save_qimage_thumb(self._image, self.lib.thumb_path(self.entry))
            self._finish(ok)
            return
        if self._attempts >= 10:
            self._finish(False)
            return
        self._timer.start(300)

    def _on_error(self, *args) -> None:
        self._finish(False)

    def _finish(self, ok: bool) -> None:
        if self._done:
            return
        self._done = True
        self._timer.stop()
        try:
            self.player.stop()
            self.player.setSource(QUrl())
        except Exception:
            pass
        self.finished.emit(self.entry["id"], ok)
        self.deleteLater()
