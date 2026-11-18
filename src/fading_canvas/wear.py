"""Irreversible, deterministic wear: each viewing thins the pigment a little."""

from __future__ import annotations

import hashlib
import math
import random

from . import DEFAULT_SEED, HEIGHT, WIDTH
from .painting import PIGMENT, PIGMENT_DEEP, ground_color, hash2

_KINDS = ("erode", "scuff", "edge")
_WEIGHTS = (82, 10, 8)


def step_seed(seed: int, view_index: int) -> int:
    """Return a deterministic RNG seed for the given viewing."""
    payload = f"{int(seed)}:{int(view_index)}".encode("ascii")
    digest = hashlib.sha256(payload).digest()
    return int.from_bytes(digest[:8], "little") & 0x7FFFFFFFFFFFFFFF


def _clamp_int(v: int, lo: int, hi: int) -> int:
    return lo if v < lo else hi if v > hi else v


def _add_wear(wear: bytearray, index: int, amount: int) -> None:
    wear[index] = min(255, wear[index] + amount)


def _erode(
    rgb: bytearray,
    wear: bytearray,
    width: int,
    height: int,
    seed: int,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    strength: float,
) -> None:
    """Soft Gaussian thinning of pigment toward the linen ground."""
    rx = max(rx, 1.0)
    ry = max(ry, 1.0)
    # exp(-2 d^2) falls below 0.001 at d ~= 1.86, so this bound is tight.
    reach = 1.86
    x0 = max(0, int(cx - rx * reach - 1))
    x1 = min(width, int(cx + rx * reach + 2))
    y0 = max(0, int(cy - ry * reach - 1))
    y1 = min(height, int(cy + ry * reach + 2))
    inv_x = 1.0 / (rx * rx)
    inv_y = 1.0 / (ry * ry)
    for y in range(y0, y1):
        dy2 = (y - cy) * (y - cy) * inv_y
        row = y * width
        for x in range(x0, x1):
            d2 = (x - cx) * (x - cx) * inv_x + dy2
            amt = strength * math.exp(-2.0 * d2)
            if amt < 0.001:
                continue
            pr, pg, pb = ground_color(x, y, seed)
            i = (row + x) * 3
            rgb[i] = int(rgb[i] + (pr - rgb[i]) * amt)
            rgb[i + 1] = int(rgb[i + 1] + (pg - rgb[i + 1]) * amt)
            rgb[i + 2] = int(rgb[i + 2] + (pb - rgb[i + 2]) * amt)
            _add_wear(wear, row + x, max(1, int(42 * amt)))


def _pick_center(
    rng: random.Random, width: int, height: int, mode: str
) -> tuple[float, float]:
    if mode == "gaze":
        x = rng.gauss(0.50, 0.13) * width
        y = rng.gauss(0.44, 0.15) * height
    elif mode == "edge":
        side = rng.choice("nsew")
        inset = rng.uniform(0.025, 0.09) * min(width, height)
        if side == "n":
            x, y = rng.uniform(0, width - 1), inset
        elif side == "s":
            x, y = rng.uniform(0, width - 1), height - 1 - inset
        elif side == "w":
            x, y = inset, rng.uniform(0, height - 1)
        else:
            x, y = width - 1 - inset, rng.uniform(0, height - 1)
    else:
        x = rng.random() * (width - 1)
        y = rng.random() * (height - 1)
    return (
        _clamp_int(int(x), 0, width - 1) + (x - math.floor(x)),
        _clamp_int(int(y), 0, height - 1) + (y - math.floor(y)),
    )


def apply_step(
    rgb: bytearray,
    wear: bytearray,
    view_index: int,
    seed: int = DEFAULT_SEED,
    width: int = WIDTH,
    height: int = HEIGHT,
) -> None:
    """Apply one viewing of wear in place. view_index is 0 for the first viewing."""
    if len(rgb) != width * height * 3:
        raise ValueError("rgb buffer does not match canvas size")
    if len(wear) != width * height:
        raise ValueError("wear buffer does not match canvas size")
    rng = random.Random(step_seed(seed, view_index))
    kind = rng.choices(_KINDS, weights=_WEIGHTS, k=1)[0]
    if kind == "edge":
        cx, cy = _pick_center(rng, width, height, "edge")
    elif rng.random() < 0.82:
        cx, cy = _pick_center(rng, width, height, "gaze")
    else:
        cx, cy = _pick_center(rng, width, height, "random")

    scale = min(width, height) / 900.0
    if kind == "erode":
        rx = rng.uniform(32.0, 78.0) * scale
        ry = rx * rng.uniform(0.82, 1.22)
        strength = rng.uniform(0.022, 0.048)
    elif kind == "scuff":
        rx = rng.uniform(36.0, 80.0) * scale
        ry = rx * rng.uniform(0.22, 0.40)
        strength = rng.uniform(0.018, 0.036)
    else:
        rx = rng.uniform(22.0, 50.0) * scale
        ry = rx * rng.uniform(0.55, 1.30)
        strength = rng.uniform(0.020, 0.040)
    _erode(rgb, wear, width, height, seed, cx, cy, rx, ry, strength)


def apply_views(
    rgb: bytearray,
    wear: bytearray,
    start_index: int,
    count: int,
    seed: int = DEFAULT_SEED,
    width: int = WIDTH,
    height: int = HEIGHT,
) -> None:
    """Apply a sequence of viewings, starting at start_index."""
    if count < 0:
        raise ValueError("count must be zero or positive")
    for i in range(count):
        apply_step(rgb, wear, start_index + i, seed, width, height)


def _blur_gray(src: bytes | bytearray, width: int, height: int, radius: int) -> bytearray:
    """Separable box blur with edge clamping."""
    if radius < 1:
        return bytearray(src)
    tmp = bytearray(width * height)
    out = bytearray(width * height)
    span = 2 * radius + 1
    for y in range(height):
        row = y * width
        acc = 0
        for x in range(-radius, radius + 1):
            acc += src[row + _clamp_int(x, 0, width - 1)]
        for x in range(width):
            tmp[row + x] = acc // span
            acc += src[row + _clamp_int(x + radius + 1, 0, width - 1)]
            acc -= src[row + _clamp_int(x - radius, 0, width - 1)]
    for x in range(width):
        acc = 0
        for y in range(-radius, radius + 1):
            acc += tmp[_clamp_int(y, 0, height - 1) * width + x]
        for y in range(height):
            out[y * width + x] = acc // span
            acc += tmp[_clamp_int(y + radius + 1, 0, height - 1) * width + x]
            acc -= tmp[_clamp_int(y - radius, 0, height - 1) * width + x]
    return out


def render_wear_map(
    wear: bytes | bytearray,
    width: int,
    height: int,
    seed: int = DEFAULT_SEED,
) -> bytearray:
    """Print the traces of the gaze: the same pigment, settling on the linen."""
    if len(wear) != width * height:
        raise ValueError("wear buffer does not match canvas size")
    radius = max(3, min(width, height) // 200)
    soft = _blur_gray(wear, width, height, radius)
    out = bytearray(width * height * 3)
    for i, value in enumerate(soft):
        t = value / 255.0
        # Compress the core so the map stays a stain, not a solid disc.
        t = t / (t + 0.38) * 1.12
        if t > 0.78:
            t = 0.78
        y, x = divmod(i, width)
        ground = ground_color(x, y, seed)
        col = (
            ground[0] + (PIGMENT[0] - ground[0]) * t,
            ground[1] + (PIGMENT[1] - ground[1]) * t,
            ground[2] + (PIGMENT[2] - ground[2]) * t,
        )
        if t > 0.5:
            u = (t - 0.5) * 0.28
            col = (
                col[0] + (PIGMENT_DEEP[0] - col[0]) * u,
                col[1] + (PIGMENT_DEEP[1] - col[1]) * u,
                col[2] + (PIGMENT_DEEP[2] - col[2]) * u,
            )
        j = i * 3
        out[j] = _clamp_int(int(col[0]), 0, 255)
        out[j + 1] = _clamp_int(int(col[1]), 0, 255)
        out[j + 2] = _clamp_int(int(col[2]), 0, 255)
    return out


# Retained for readability at call sites that once imported the private hash.
_hash2 = hash2
