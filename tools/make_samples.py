"""生成内置示例壁纸（静态图 / GIF / MP4）与应用图标。

只在开发阶段运行一次：python tools/make_samples.py
正式程序运行时不需要 numpy / ffmpeg。
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "app" / "samples"
ASSETS = ROOT / "assets"
SAMPLES.mkdir(parents=True, exist_ok=True)
ASSETS.mkdir(parents=True, exist_ok=True)


# ----------------------------------------------------------------- 基础工具
def grid(w, h):
    x = np.linspace(0.0, 1.0, w, dtype=np.float32)
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)
    return np.meshgrid(x, y)


def to_img(arr) -> Image.Image:
    return Image.fromarray((np.clip(arr, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGB")


def vgrad(h, w, stops):
    positions = [s[0] for s in stops]
    colors = np.array([s[1] for s in stops], dtype=np.float32)
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)
    col = np.stack([np.interp(ys, positions, colors[:, i]) for i in range(3)], axis=1)
    return (col[:, None, :] / 255.0).repeat(w, axis=1)


def save_jpg(arr, path: Path, quality: int = 92):
    to_img(arr).save(path, "JPEG", quality=quality, subsampling=0, optimize=True)
    print("  wrote", path.name, f"{path.stat().st_size // 1024} KB")


# ----------------------------------------------------------------- 静态壁纸
def render_aurora(w, h, t=0.0, stars=True):
    X, Y = grid(w, h)
    img = vgrad(h, w, [(0.0, (4, 8, 24)), (0.45, (7, 16, 40)), (0.74, (10, 28, 52)), (1.0, (5, 10, 22))])
    bands = [
        (0.34, 0.06, 4.2, 0.4, 2.0, (70, 235, 170), 0.80, 0.060),
        (0.44, 0.09, 3.1, 2.1, 1.0, (40, 190, 230), 0.60, 0.075),
        (0.27, 0.05, 5.1, 4.0, 3.0, (160, 100, 240), 0.50, 0.045),
        (0.53, 0.07, 2.4, 1.2, 2.0, (80, 220, 190), 0.40, 0.085),
        (0.22, 0.04, 6.3, 2.6, 4.0, (120, 140, 250), 0.30, 0.040),
    ]
    for y0, amp, freq, phase, cyc, col, inten, width in bands:
        ph = phase + 2 * math.pi * cyc * t
        cy = y0 + amp * np.sin(freq * X + ph) + 0.035 * np.sin(9 * X + ph * 1.7) + 0.02 * np.sin(17 * X - ph * 0.6)
        d = (Y - cy) / width
        band = np.exp(-d * d)
        curtain = 0.62 + 0.38 * np.sin(60 * X + 2.0 * np.sin(7 * X + ph) + ph * 0.5)
        band = band * curtain
        band = band * (0.75 + 0.25 * np.sin(3 * X + ph))
        img += band[..., None] * (np.array(col, np.float32) / 255.0) * inten
    xline = X[0]
    yline = Y[:, 0:1]
    ridge = 0.86 + 0.028 * np.sin(5.3 * xline + 0.4) + 0.016 * np.sin(12.7 * xline + 1.3) + 0.008 * np.sin(29 * xline)
    mask = yline > ridge
    img = np.where(mask[..., None], np.array([6, 10, 22], np.float32)[None, None, :] / 255.0, img)
    if stars:
        rng = np.random.default_rng(7)
        n = int(w * h * 0.0012)
        sy = rng.integers(0, int(h * 0.80), n)
        sx = rng.integers(0, w, n)
        bright = rng.uniform(0.25, 1.0, n).astype(np.float32)
        img[sy, sx] += bright[:, None] * np.array([0.88, 0.94, 1.0], np.float32) * 0.95
        img = np.maximum(img, 0.0)
    vig = 1.0 - 0.28 * ((X - 0.5) ** 2 + (Y - 0.5) ** 2)
    return np.clip(img * vig[..., None], 0.0, 1.0)


def render_sunset(w, h):
    X, Y = grid(w, h)
    img = vgrad(
        h,
        w,
        [
            (0.00, (18, 12, 44)),
            (0.25, (56, 28, 86)),
            (0.45, (128, 52, 104)),
            (0.58, (214, 96, 96)),
            (0.66, (250, 150, 96)),
            (0.74, (96, 44, 74)),
            (1.00, (12, 8, 24)),
        ],
    )
    sx, sy = 0.64, 0.585
    dx = (X - sx) * (w / h)
    dy = Y - sy
    r = np.sqrt(dx * dx + dy * dy)
    glow = np.exp(-((r / 0.20) ** 2))
    img += glow[..., None] * np.array([1.0, 0.60, 0.30], np.float32) * 0.50
    disc = np.clip((0.072 - r) * 300.0, 0.0, 1.0)
    sun = np.array([1.0, 0.82, 0.58], np.float32)
    img = img * (1 - disc[..., None]) + sun[None, None, :] * disc[..., None]

    for y0, wid, amp, col, ph in [
        (0.27, 0.016, 0.018, (240, 120, 150), 0.5),
        (0.37, 0.020, 0.014, (255, 150, 118), 2.0),
        (0.47, 0.012, 0.010, (255, 185, 140), 4.0),
        (0.53, 0.010, 0.007, (255, 210, 170), 1.1),
    ]:
        cy = y0 + amp * np.sin(7 * X + ph) + 0.5 * amp * np.sin(15 * X + ph * 2)
        band = np.exp(-((Y - cy) / wid) ** 2) * (0.50 + 0.50 * np.sin(22 * X + ph * 3) ** 2)
        img += band[..., None] * (np.array(col, np.float32) / 255.0) * 0.28

    xline = X[0]
    yline = Y[:, 0:1]
    layers = [
        (0.640, 0.050, 2.4, 0.4, (92, 44, 88)),
        (0.690, 0.058, 3.2, 1.7, (60, 28, 68)),
        (0.755, 0.050, 4.5, 3.2, (36, 17, 46)),
        (0.830, 0.052, 2.9, 5.1, (16, 9, 26)),
    ]
    for base, amp, freq, phase, col in layers:
        ridge = (
            base
            + amp * np.sin(freq * xline + phase)
            + 0.45 * amp * np.sin(freq * 2.7 * xline + phase * 1.9)
            + 0.22 * amp * np.sin(freq * 6.3 * xline + phase)
        )
        m = np.clip((yline - ridge) * 420.0, 0.0, 1.0)[..., None]
        c = np.array(col, np.float32)[None, None, :] / 255.0
        rim = np.exp(-np.clip(yline - ridge, 0.0, None) * 70.0)[..., None] * 0.20
        img = img * (1 - m) + (c + rim * np.array([1.0, 0.62, 0.42], np.float32)[None, None, :]) * m
    fog = np.clip((Y - 0.76) / 0.24, 0.0, 1.0)[..., None] * 0.28
    img = img * (1 - fog) + np.array([0.22, 0.12, 0.22], np.float32)[None, None, :] * fog
    return np.clip(img, 0.0, 1.0)


def render_waves(w, h, t=0.0):
    X, Y = grid(w, h)
    ph = 2 * math.pi * t
    img = vgrad(h, w, [(0.0, (6, 4, 18)), (0.5, (11, 7, 30)), (1.0, (4, 3, 12))])
    ribbons = [
        (0.50, 0.16, 2.2, 0.0, 1, (255, 70, 170), 0.95, 0.055),
        (0.58, 0.14, 2.7, 1.8, 1, (70, 180, 255), 0.85, 0.065),
        (0.43, 0.12, 3.2, 3.4, 2, (150, 90, 255), 0.78, 0.045),
        (0.67, 0.10, 3.7, 5.0, 1, (255, 150, 90), 0.68, 0.075),
        (0.35, 0.09, 2.5, 2.6, 2, (80, 255, 220), 0.58, 0.040),
    ]
    for base, amp, freq, phase, cyc, col, inten, width in ribbons:
        cy = (
            base
            + amp * np.sin(freq * X + phase + ph * cyc)
            + amp * 0.35 * np.sin(freq * 2.3 * X - phase * 1.7 - ph * cyc)
        )
        d = (Y - cy) / width
        band = np.exp(-d * d)
        sheen = 0.70 + 0.30 * np.sin(18 * X + phase * 3 + ph * cyc)
        img += (band * sheen * inten)[..., None] * (np.array(col, np.float32) / 255.0)[None, None, :]
    asp = w / h
    img += np.exp(-(((X - 0.5) * asp) ** 2 + (Y - 0.55) ** 2) / 0.22)[..., None] * np.array([0.10, 0.08, 0.22], np.float32)[None, None, :]
    vig = 1.0 - 0.35 * ((X - 0.5) ** 2 + (Y - 0.5) ** 2)
    return np.clip(img * vig[..., None], 0.0, 1.0)


# ----------------------------------------------------------------- GIF 动画
def render_blobs(w, h, t=0.0):
    X, Y = grid(w, h)
    asp = w / h
    u = (X - 0.5) * asp
    v = Y - 0.5
    img = vgrad(h, w, [(0.0, (6, 8, 26)), (1.0, (14, 8, 30))]) * 0.85
    blobs = [
        (0.00, 0.00, (255, 110, 170), 0.16, 1, 0.0),
        (0.11, 0.07, (60, 200, 255), 0.14, 1, 2.1),
        (0.09, -0.08, (150, 100, 255), 0.15, -1, 4.0),
        (0.03, 0.02, (255, 180, 110), 0.10, 1, 5.2),
    ]
    for oy, ox, col, sigma, cyc, off in blobs:
        ang = 2 * math.pi * t * cyc + off
        cx = ox + 0.16 * math.cos(ang) + 0.05 * math.sin(2 * ang + off)
        cy = oy + 0.14 * math.sin(ang) + 0.04 * math.cos(2 * ang + off * 0.7)
        dx = u - cx
        dy = v - cy
        b = np.exp(-(dx * dx + dy * dy) / (2 * sigma * sigma))
        img += b[..., None] * (np.array(col, np.float32) / 255.0) * 0.95
    grid_h = ((X - 0.5) ** 2 + (Y - 0.5) ** 2) * 0.55
    img = 1.0 - np.exp(-img * 1.25)
    img *= (1.0 - grid_h * 0.55)[..., None]
    return np.clip(img, 0.0, 1.0)


def render_rings(w, h, t=0.0):
    X, Y = grid(w, h)
    asp = w / h
    dx = (X - 0.5) * asp
    dy = Y - 0.5
    r = np.sqrt(dx * dx + dy * dy)
    ph = 2 * math.pi * t
    img = vgrad(h, w, [(0.0, (5, 6, 18)), (1.0, (9, 6, 24))])
    rings = 0.5 + 0.5 * np.sin(r * 42.0 - ph * 2.0)
    fall = np.exp(-r * 3.0)
    img += (rings * fall)[..., None] * np.array([0.34, 0.52, 1.0], np.float32)[None, None, :] * 1.15
    core = np.exp(-((r / 0.055) ** 2)) * (0.62 + 0.38 * math.sin(ph))
    img += core[..., None] * np.array([0.55, 0.74, 1.0], np.float32)[None, None, :] * 0.85
    halo = np.exp(-((r / 0.24) ** 2)) * (0.42 + 0.22 * math.sin(ph + 1.0))
    img += halo[..., None] * np.array([0.36, 0.18, 0.62], np.float32)[None, None, :] * 0.65
    vig = 1.0 - 0.30 * ((X - 0.5) ** 2 + (Y - 0.5) ** 2)
    return np.clip(img * vig[..., None], 0.0, 1.0)


def save_gif(render_frame, out_path: Path, w: int, h: int, frames: int, duration_ms: int, colors: int = 128):
    imgs = []
    for i in range(frames):
        arr = render_frame(w, h, i / frames)
        im = to_img(arr).convert("P", palette=Image.ADAPTIVE, colors=colors)
        imgs.append(im)
    imgs[0].save(
        out_path,
        save_all=True,
        append_images=imgs[1:],
        duration=duration_ms,
        loop=0,
        optimize=True,
        disposal=2,
    )
    print("  wrote", out_path.name, f"{out_path.stat().st_size // 1024} KB")


# ----------------------------------------------------------------- MP4 动画
def encode_mp4(render_frame, out_path: Path, w: int, h: int, fps: int, seconds: int):
    import imageio_ffmpeg

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    frames = fps * seconds
    cmd = [
        ffmpeg, "-y", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "25",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(out_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for i in range(frames):
        arr = render_frame(w, h, i / frames)
        proc.stdin.write(to_img(arr).tobytes())
    proc.stdin.close()
    code = proc.wait()
    if code != 0:
        raise RuntimeError(f"ffmpeg failed: {code}")
    print("  wrote", out_path.name, f"{out_path.stat().st_size // 1024} KB")


# ----------------------------------------------------------------- 图标
def make_icon():
    S = 1024
    xs = np.linspace(0.0, 1.0, S, dtype=np.float32)
    gx, gy = np.meshgrid(xs, xs)
    t = np.clip((gx + gy) / 2.0, 0.0, 1.0)
    c1 = np.array([109, 139, 255], np.float32)
    c2 = np.array([154, 123, 255], np.float32)
    rgb = c1[None, None, :] * (1 - t[..., None]) + c2[None, None, :] * t[..., None]
    # 左上角柔和高光
    hl = np.exp(-(((gx - 0.25) ** 2 + (gy - 0.22) ** 2) / 0.10))[..., None]
    rgb = rgb + hl * np.array([70, 60, 100], np.float32)[None, None, :]
    base = Image.fromarray(np.clip(rgb, 0, 255).astype("uint8"), "RGB").convert("RGBA")

    mask = Image.new("L", (S, S), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([0, 0, S, S], radius=int(S * 0.27), fill=255)
    icon = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    icon.paste(base, (0, 0), mask)
    d = ImageDraw.Draw(icon)

    # 太阳
    d.ellipse([int(S * 0.60), int(S * 0.20), int(S * 0.80), int(S * 0.40)], fill=(255, 250, 240, 236))
    # 远山
    d.polygon(
        [(int(S * 0.08), int(S * 0.80)), (int(S * 0.36), int(S * 0.46)), (int(S * 0.52), int(S * 0.65)), (int(S * 0.64), int(S * 0.52)), (int(S * 0.94), int(S * 0.84))],
        fill=(255, 255, 255, 120),
    )
    # 近山
    d.polygon(
        [(int(S * 0.02), int(S * 0.90)), (int(S * 0.28), int(S * 0.64)), (int(S * 0.46), int(S * 0.78)), (int(S * 0.60), int(S * 0.70)), (int(S * 0.98), int(S * 0.94)), (int(S * 0.98), S), (int(S * 0.02), S)],
        fill=(255, 255, 255, 236),
    )
    # 圆角裁剪
    icon.putalpha(Image.composite(icon.getchannel("A"), Image.new("L", (S, S), 0), mask))

    master = icon.resize((256, 256), Image.LANCZOS)
    master.save(ASSETS / "icon.png")
    master.save(ASSETS / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("  wrote icon.png / icon.ico")


def main():
    print("icon...")
    make_icon()

    print("static wallpapers...")
    save_jpg(render_aurora(1920, 1080), SAMPLES / "aurora_night.jpg")
    save_jpg(render_sunset(1920, 1080), SAMPLES / "sunset_peaks.jpg")
    save_jpg(render_waves(1920, 1080, 0.0), SAMPLES / "neon_tides.jpg")

    print("gif wallpapers...")
    save_gif(render_blobs, SAMPLES / "gif_flow.gif", 960, 540, 24, 90)
    save_gif(render_rings, SAMPLES / "gif_aura.gif", 720, 405, 24, 90)

    print("mp4 wallpapers...")
    encode_mp4(render_aurora, SAMPLES / "aurora_drift.mp4", 1280, 720, 24, 10)
    encode_mp4(render_waves, SAMPLES / "neon_waves.mp4", 1280, 720, 24, 10)

    manifest = [
        {"file": "aurora_night.jpg", "title": "极光夜空", "category": "自然风景"},
        {"file": "sunset_peaks.jpg", "title": "暮色群山", "category": "自然风景"},
        {"file": "neon_tides.jpg", "title": "霓虹流光", "category": "抽象霓虹"},
        {"file": "gif_flow.gif", "title": "流光溢彩", "category": "抽象霓虹"},
        {"file": "gif_aura.gif", "title": "呼吸光环", "category": "抽象霓虹"},
        {"file": "aurora_drift.mp4", "title": "极光流动", "category": "自然风景"},
        {"file": "neon_waves.mp4", "title": "彩色波浪", "category": "抽象霓虹"},
    ]
    (SAMPLES / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("done.")


if __name__ == "__main__":
    main()
