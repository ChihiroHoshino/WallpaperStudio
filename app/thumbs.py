"""缩略图与占位图生成（Pillow 按需延迟导入，启动时不加载图像库）。"""
from __future__ import annotations

from pathlib import Path

THUMB_SIZE = (480, 270)


def _pil():
    """延迟导入 Pillow：只有真正导入壁纸/生成占位图时才加载。"""
    from PIL import Image, ImageDraw, ImageOps

    return Image, ImageDraw, ImageOps


def _to_rgb(img):
    Image = _pil()[0]
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (18, 20, 26, 255))
        bg.alpha_composite(rgba)
        return bg.convert("RGB")
    return img.convert("RGB")


def _render_thumb(im):
    Image, _ImageDraw, ImageOps = _pil()
    try:
        im.seek(0)
    except Exception:
        pass
    rgb = _to_rgb(im.copy())
    # 超大图先快速降到 2 倍封面尺寸（JPEG 可利用解码降采样），再做精细裁切，导入更快
    tw, th = THUMB_SIZE
    if rgb.width > tw * 2 or rgb.height > th * 2:
        rgb.thumbnail((tw * 2, th * 2), Image.LANCZOS, reducing_gap=3.0)
    return ImageOps.fit(rgb, THUMB_SIZE, method=Image.LANCZOS, centering=(0.5, 0.5))


def make_image_thumb(src: Path, dst: Path) -> bool:
    """用图片（或 GIF 第一帧）生成 16:9 封面。"""
    try:
        Image = _pil()[0]
        with Image.open(src) as im:
            fitted = _render_thumb(im)
            dst.parent.mkdir(parents=True, exist_ok=True)
            fitted.save(dst, "JPEG", quality=86)
        return True
    except Exception:
        return False


def make_image_thumb_and_size(src: Path, dst: Path) -> tuple[bool, int, int]:
    """一次打开完成封面与尺寸读取（避免大图重复解码）。"""
    try:
        Image = _pil()[0]
        with Image.open(src) as im:
            width, height = int(im.width), int(im.height)
            fitted = _render_thumb(im)
            dst.parent.mkdir(parents=True, exist_ok=True)
            fitted.save(dst, "JPEG", quality=86)
        return True, width, height
    except Exception:
        return False, 0, 0


def image_size(src: Path) -> tuple[int, int]:
    try:
        Image = _pil()[0]
        with Image.open(src) as im:
            return int(im.width), int(im.height)
    except Exception:
        return 0, 0


def convert_to_jpg(src: Path, dst: Path, quality: int = 95) -> bool:
    """把 Windows 不能直接当壁纸的格式（如 WebP）转成 JPG 缓存。"""
    try:
        Image = _pil()[0]
        with Image.open(src) as im:
            dst.parent.mkdir(parents=True, exist_ok=True)
            _to_rgb(im).save(dst, "JPEG", quality=quality)
        return True
    except Exception:
        return False


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def make_video_placeholder(dst: Path, seed: int = 0, label: str = "") -> bool:
    """视频导入后、真实封面抓取完成前的占位封面。"""
    try:
        Image, ImageDraw, _ImageOps = _pil()
    except Exception:
        return False
    w, h = THUMB_SIZE
    palettes = [
        ((20, 28, 56), (64, 46, 112), (18, 16, 34)),
        ((10, 32, 44), (24, 76, 92), (10, 18, 26)),
        ((40, 20, 46), (98, 40, 82), (20, 14, 28)),
        ((16, 28, 40), (38, 62, 104), (12, 16, 24)),
    ]
    c1, c2, c3 = palettes[seed % len(palettes)]
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / (h - 1)
        d.line([(0, y), (w, y)], fill=_lerp(c1, c2, t) if t < 0.55 else _lerp(c2, c3, (t - 0.55) / 0.45))

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.polygon([(w * 0.02, h), (w * 0.42, 0), (w * 0.60, 0), (w * 0.20, h)], fill=(255, 255, 255, 12))
    od.ellipse([w * 0.62, -h * 0.15, w * 0.98, h * 0.55], fill=(140, 170, 255, 38))
    r = 32
    cx, cy = w // 2, h // 2
    od.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(8, 10, 16, 140))
    od.polygon([(cx - 9, cy - 14), (cx - 9, cy + 14), (cx + 15, cy)], fill=(255, 255, 255, 235))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        img.save(dst, "JPEG", quality=88, optimize=True)
        return True
    except Exception:
        return False
