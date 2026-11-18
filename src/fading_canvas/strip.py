"""Render a documentation strip of the painting as it wears."""

from __future__ import annotations

from . import DEFAULT_SEED, HEIGHT, WIDTH
from .painting import generate
from .pngutil import write_png
from .wear import apply_views, render_wear_map

# 5x7 glyphs for labels under each panel. Bits are rows of 5 pixels, MSB left.
_FONT: dict[str, tuple[int, ...]] = {
    " ": (0, 0, 0, 0, 0, 0, 0),
    "0": (0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E),
    "1": (0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "2": (0x0E, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1F),
    "3": (0x0E, 0x11, 0x01, 0x06, 0x01, 0x11, 0x0E),
    "4": (0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02),
    "5": (0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E),
    "6": (0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E),
    "7": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08),
    "8": (0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E),
    "9": (0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C),
    ",": (0x00, 0x00, 0x00, 0x00, 0x00, 0x04, 0x08),
    "v": (0x00, 0x00, 0x11, 0x11, 0x11, 0x0A, 0x04),
    "i": (0x00, 0x04, 0x00, 0x0C, 0x04, 0x04, 0x0E),
    "e": (0x00, 0x00, 0x0E, 0x11, 0x1F, 0x10, 0x0E),
    "w": (0x00, 0x00, 0x11, 0x11, 0x15, 0x15, 0x0A),
    "s": (0x00, 0x00, 0x0F, 0x10, 0x0E, 0x01, 0x1E),
    "t": (0x00, 0x04, 0x04, 0x0E, 0x04, 0x05, 0x02),
    "r": (0x00, 0x00, 0x16, 0x19, 0x10, 0x10, 0x10),
    "a": (0x00, 0x00, 0x0E, 0x01, 0x0F, 0x11, 0x0F),
    "c": (0x00, 0x00, 0x0E, 0x11, 0x10, 0x11, 0x0E),
}

DEFAULT_MILESTONES = (0, 100, 1000, 5000, 10000)
INK = (88, 72, 56)
PAPER = (236, 228, 214)


def _copy(src: bytearray) -> bytearray:
    return bytearray(src)


def downscale(rgb: bytes | bytearray, width: int, height: int, factor: int) -> tuple[bytearray, int, int]:
    if factor < 1:
        raise ValueError("factor must be at least 1")
    nw, nh = width // factor, height // factor
    if nw < 1 or nh < 1:
        raise ValueError("downscaled canvas is too small")
    out = bytearray(nw * nh * 3)
    area = factor * factor
    for y in range(nh):
        for x in range(nw):
            rs = gs = bs = 0
            for dy in range(factor):
                sy = (y * factor + dy) * width
                for dx in range(factor):
                    i = (sy + x * factor + dx) * 3
                    rs += rgb[i]
                    gs += rgb[i + 1]
                    bs += rgb[i + 2]
            j = (y * nw + x) * 3
            out[j] = rs // area
            out[j + 1] = gs // area
            out[j + 2] = bs // area
    return out, nw, nh


def _blit(dst: bytearray, dw: int, dh: int, src: bytes, sw: int, sh: int, ox: int, oy: int) -> None:
    for y in range(sh):
        ty = oy + y
        if ty < 0 or ty >= dh:
            continue
        for x in range(sw):
            tx = ox + x
            if tx < 0 or tx >= dw:
                continue
            i = (ty * dw + tx) * 3
            j = (y * sw + x) * 3
            dst[i] = src[j]
            dst[i + 1] = src[j + 1]
            dst[i + 2] = src[j + 2]


def _text_size(text: str, scale: int = 2) -> tuple[int, int]:
    return (6 * len(text) - 1) * scale, 7 * scale


def _draw_text(dst: bytearray, dw: int, dh: int, text: str, x: int, y: int, scale: int = 2) -> None:
    ink = bytes(INK)
    for index, ch in enumerate(text):
        glyph = _FONT.get(ch)
        if glyph is None:
            glyph = _FONT[" "]
        ox = x + index * 6 * scale
        for row, bits in enumerate(glyph):
            for col in range(5):
                if not (bits & (0x10 >> col)):
                    continue
                for dy in range(scale):
                    for dx in range(scale):
                        tx = ox + col * scale + dx
                        ty = y + row * scale + dy
                        if 0 <= tx < dw and 0 <= ty < dh:
                            i = (ty * dw + tx) * 3
                            dst[i : i + 3] = ink


def render_strip(
    milestones: tuple[int, ...] | list[int] = DEFAULT_MILESTONES,
    seed: int = DEFAULT_SEED,
    width: int = WIDTH,
    height: int = HEIGHT,
    factor: int = 3,
) -> tuple[bytearray, int, int]:
    """Build a two-row contact sheet: the painting above, traces below."""
    marks = [int(m) for m in milestones]
    if not marks or any(m < 0 for m in marks):
        raise ValueError("milestones must be a non-empty list of counts >= 0")
    rgb = generate(seed, width, height)
    wear = bytearray(width * height)
    current = 0
    panels_paint = []
    panels_wear = []
    for target in marks:
        if target < current:
            raise ValueError("milestones must not decrease")
        apply_views(rgb, wear, current, target - current, seed, width, height)
        current = target
        panels_paint.append(downscale(_copy(rgb), width, height, factor)[0])
        panels_wear.append(downscale(render_wear_map(wear, width, height, seed), width, height, factor)[0])

    pw, ph = width // factor, height // factor
    margin = 18
    gap = 14
    label_h = 28
    mid = 16
    n = len(marks)
    out_w = margin * 2 + n * pw + (n - 1) * gap
    out_h = margin + ph + label_h + mid + ph + label_h + margin
    out = bytearray(bytes(PAPER) * (out_w * out_h))

    for i, target in enumerate(marks):
        ox = margin + i * (pw + gap)
        _blit(out, out_w, out_h, panels_paint[i], pw, ph, ox, margin)
        label = f"{target:,} views" if target != 1 else "1 view"
        tw, _ = _text_size(label, 2)
        _draw_text(out, out_w, out_h, label, ox + max(0, (pw - tw) // 2), margin + ph + 8, 2)
        _blit(out, out_w, out_h, panels_wear[i], pw, ph, ox, margin + ph + label_h + mid)
        trace = "traces"
        tw, _ = _text_size(trace, 2)
        _draw_text(
            out,
            out_w,
            out_h,
            trace,
            ox + max(0, (pw - tw) // 2),
            margin + ph + label_h + mid + ph + 8,
            2,
        )
    return out, out_w, out_h


def write_strip(path: str, **kwargs) -> tuple[int, int]:
    rgb, width, height = render_strip(**kwargs)
    write_png(path, width, height, rgb)
    return width, height
