"""A single field of deep pigment on raw linen, generated from a numeric seed."""

from __future__ import annotations

import math

from . import DEFAULT_SEED, HEIGHT, WIDTH

# Restrained palette: a deep oxblood mass on a warm linen ground.
LINEN = (230.0, 219.0, 200.0)
PIGMENT = (96.0, 16.0, 28.0)
PIGMENT_DEEP = (50.0, 6.0, 14.0)
PIGMENT_LIT = (138.0, 38.0, 40.0)


def _u32(n: int) -> int:
    return n & 0xFFFFFFFF


def hash2(x: int, y: int, seed: int) -> float:
    n = _u32(x * 374761393 + y * 668265263 + seed * 1274126177)
    n = _u32((n ^ (n >> 13)) * 1274126177)
    n = n ^ (n >> 16)
    return n / 4294967296.0


def _fade(t: float) -> float:
    return t * t * (3.0 - 2.0 * t)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else hi if v > hi else v


def _smoothstep(e0: float, e1: float, x: float) -> float:
    if e0 == e1:
        return 0.0 if x < e0 else 1.0
    return _fade(_clamp((x - e0) / (e1 - e0)))


def _mix(
    a: tuple[float, float, float], b: tuple[float, float, float], t: float
) -> tuple[float, float, float]:
    t = _clamp(t)
    return (_lerp(a[0], b[0], t), _lerp(a[1], b[1], t), _lerp(a[2], b[2], t))


def _value_noise(x: float, y: float, seed: int) -> float:
    x0 = math.floor(x)
    y0 = math.floor(y)
    u = _fade(x - x0)
    v = _fade(y - y0)
    n00 = hash2(x0, y0, seed)
    n10 = hash2(x0 + 1, y0, seed)
    n01 = hash2(x0, y0 + 1, seed)
    n11 = hash2(x0 + 1, y0 + 1, seed)
    return _lerp(_lerp(n00, n10, u), _lerp(n01, n11, u), v)


def _fbm(x: float, y: float, seed: int, octaves: int = 4) -> float:
    total = 0.0
    amp = 0.5
    freq = 1.0
    for i in range(octaves):
        total += amp * _value_noise(x * freq, y * freq, seed + i * 19)
        freq *= 2.0
        amp *= 0.5
    return total


def _noise_map(
    width: int,
    height: int,
    scale: float,
    seed: int,
    octaves: int = 4,
    down: int = 4,
) -> list[float]:
    """Low-resolution fBm, bilinearly upsampled. Keeps the field soft, not noisy."""
    lw = max(8, width // down)
    lh = max(8, height // down)
    grid = [0.0] * (lw * lh)
    for y in range(lh):
        for x in range(lw):
            grid[y * lw + x] = _fbm(x * down / scale, y * down / scale, seed, octaves)
    out = [0.0] * (width * height)
    for y in range(height):
        gy = y * (lh - 1) / max(1, height - 1)
        y0 = int(gy)
        y1 = min(lh - 1, y0 + 1)
        fy = gy - y0
        row = y * width
        for x in range(width):
            gx = x * (lw - 1) / max(1, width - 1)
            x0 = int(gx)
            x1 = min(lw - 1, x0 + 1)
            fx = gx - x0
            v = _lerp(
                _lerp(grid[y0 * lw + x0], grid[y0 * lw + x1], fx),
                _lerp(grid[y1 * lw + x0], grid[y1 * lw + x1], fx),
                fy,
            )
            out[row + x] = v
    return out


def ground_color(x: int, y: int, seed: int) -> tuple[float, float, float]:
    """Warm linen ground, used in the margins and wherever pigment is worn away."""
    g = hash2(x, y, seed + 7)
    b = hash2(x // 6, y // 6, seed + 11)
    c = hash2(x // 18, y // 18, seed + 13)
    return (
        LINEN[0] + (g - 0.5) * 8 + (b - 0.5) * 6 + (c - 0.5) * 5,
        LINEN[1] + (g - 0.5) * 7 + (b - 0.5) * 5 + (c - 0.5) * 4,
        LINEN[2] + (g - 0.5) * 6 + (b - 0.5) * 4 + (c - 0.5) * 4,
    )


def plaster_color(
    x: int,
    y: int,
    seed: int,
    width: int = WIDTH,
    height: int = HEIGHT,
) -> tuple[int, int, int]:
    """Integer linen sample; width and height are accepted for a stable API."""
    del width, height
    r, g, b = ground_color(x, y, seed)
    return (
        int(_clamp(r, 0, 255)),
        int(_clamp(g, 0, 255)),
        int(_clamp(b, 0, 255)),
    )


def generate(
    seed: int = DEFAULT_SEED,
    width: int = WIDTH,
    height: int = HEIGHT,
) -> bytearray:
    """Return packed RGB bytes for a fresh color-field painting."""
    if width < 8 or height < 8:
        raise ValueError("canvas is too small")
    if width > 2048 or height > 2048:
        raise ValueError("canvas is too large")
    veil = _noise_map(width, height, 180, seed + 3, octaves=4, down=4)
    edge = _noise_map(width, height, 70, seed + 9, octaves=4, down=3)
    pixels = bytearray(width * height * 3)
    for y in range(height):
        ny = y / max(1, height - 1)
        row = y * width
        for x in range(width):
            nx = x / max(1, width - 1)
            i = row + x
            jag = (edge[i] - 0.5) * 0.016
            left = 0.028 + jag
            right = 0.972 + jag * 0.6
            top = 0.026 + (edge[i] - 0.5) * 0.012
            bot = 0.975 + jag * 0.5
            soft = 0.007
            dist = min(nx - left, right - nx, ny - top, bot - ny)
            field = _smoothstep(-soft * 0.15, soft, dist)
            lift = math.exp(-((nx - 0.50) ** 2) / 0.42 - ((ny - 0.34) ** 2) / 0.40)
            v = (veil[i] - 0.48) * 0.35
            col = _mix(PIGMENT_DEEP, PIGMENT, 0.40 + 0.60 * lift + v * 0.4)
            col = _mix(col, PIGMENT_LIT, lift * 0.32 + max(0.0, v) * 0.12)
            corner = ((nx - 0.5) * 1.15) ** 2 + ((ny - 0.48) * 0.95) ** 2
            col = _mix(col, PIGMENT_DEEP, 0.10 * ny + 0.16 * _smoothstep(0.35, 1.05, corner))
            grain = hash2(x, y, seed + 99)
            shade = 0.988 + 0.024 * grain
            col = (
                col[0] * shade,
                col[1] * shade,
                col[2] * (shade * 0.998 + 0.004 * hash2(x, y, seed + 130)),
            )
            out = _mix(ground_color(x, y, seed), col, field)
            j = i * 3
            pixels[j] = int(_clamp(out[0], 0, 255))
            pixels[j + 1] = int(_clamp(out[1], 0, 255))
            pixels[j + 2] = int(_clamp(out[2], 0, 255))
    return pixels
