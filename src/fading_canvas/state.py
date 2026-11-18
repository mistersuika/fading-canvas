"""On-disk canvas state. The live instance never stores a restorable original."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from . import DEFAULT_SEED, HEIGHT, WIDTH
from .painting import generate
from .wear import apply_step

STATE_NAME = "state.json"
CANVAS_NAME = "canvas.rgb"
WEAR_NAME = "wear.bin"
LOCK_NAME = "lock"

# Cross-platform file lock: fcntl on Unix, a no-op fallback otherwise.
try:
    import fcntl
except ImportError:  # pragma: no cover - Windows is not the target
    fcntl = None


class CanvasStore:
    """Locked store for one fading painting."""

    def __init__(
        self,
        data_dir: str | os.PathLike,
        seed: int = DEFAULT_SEED,
        width: int = WIDTH,
        height: int = HEIGHT,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.seed = int(seed)
        self.width = int(width)
        self.height = int(height)
        if self.width < 8 or self.height < 8:
            raise ValueError("canvas is too small")
        if self.width > 2048 or self.height > 2048:
            raise ValueError("canvas is too large")
        self._lock_handle = None
        self._cached = None

    def _paths(self) -> tuple[Path, Path, Path, Path]:
        return (
            self.data_dir / STATE_NAME,
            self.data_dir / CANVAS_NAME,
            self.data_dir / WEAR_NAME,
            self.data_dir / LOCK_NAME,
        )

    def _acquire(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        lock_path = self.data_dir / LOCK_NAME
        self._lock_handle = open(lock_path, "a+b")
        if fcntl is not None:
            fcntl.flock(self._lock_handle.fileno(), fcntl.LOCK_EX)

    def _release(self) -> None:
        handle = self._lock_handle
        self._lock_handle = None
        if handle is None:
            return
        try:
            if fcntl is not None:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()

    def _write_bytes(self, path: Path, data: bytes) -> None:
        fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=str(self.data_dir))
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def _fresh(self) -> dict:
        rgb = generate(self.seed, self.width, self.height)
        wear = bytearray(self.width * self.height)
        return {
            "meta": {
                "version": 1,
                "seed": self.seed,
                "width": self.width,
                "height": self.height,
                "views": 0,
            },
            "rgb": rgb,
            "wear": wear,
        }

    def _load_unlocked(self) -> dict:
        state_path, canvas_path, wear_path, _ = self._paths()
        if self._cached is not None:
            return self._cached
        if not state_path.exists() or not canvas_path.exists() or not wear_path.exists():
            self._cached = self._fresh()
            return self._cached
        meta = json.loads(state_path.read_text(encoding="utf-8"))
        if not isinstance(meta, dict):
            raise ValueError("state file is invalid")
        width = int(meta.get("width", 0))
        height = int(meta.get("height", 0))
        seed = int(meta.get("seed", self.seed))
        if width != self.width or height != self.height:
            raise ValueError("stored canvas size does not match this store")
        rgb = bytearray(canvas_path.read_bytes())
        wear = bytearray(wear_path.read_bytes())
        if len(rgb) != width * height * 3 or len(wear) != width * height:
            raise ValueError("stored buffers do not match the declared size")
        views = int(meta.get("views", 0))
        if views < 0:
            raise ValueError("view count cannot be negative")
        self._cached = {
            "meta": {
                "version": 1,
                "seed": seed,
                "width": width,
                "height": height,
                "views": views,
            },
            "rgb": rgb,
            "wear": wear,
        }
        return self._cached

    def _save_unlocked(self, bundle: dict) -> None:
        state_path, canvas_path, wear_path, _ = self._paths()
        self._write_bytes(canvas_path, bytes(bundle["rgb"]))
        self._write_bytes(wear_path, bytes(bundle["wear"]))
        payload = json.dumps(bundle["meta"], indent=2, sort_keys=True)
        self._write_bytes(state_path, payload.encode("utf-8"))

    def snapshot(self) -> dict:
        """Current painting, wear map and view count, without further wear."""
        self._acquire()
        try:
            bundle = self._load_unlocked()
            # A fresh painting is held in memory only. The first viewing
            # persists the already worn surface, never a pristine original.
            return {
                "rgb": bytearray(bundle["rgb"]),
                "wear": bytearray(bundle["wear"]),
                "views": int(bundle["meta"]["views"]),
                "seed": int(bundle["meta"]["seed"]),
                "width": int(bundle["meta"]["width"]),
                "height": int(bundle["meta"]["height"]),
            }
        finally:
            self._release()

    def view_once(self) -> dict:
        """Apply one irreversible viewing and persist the result."""
        self._acquire()
        try:
            bundle = self._load_unlocked()
            meta = bundle["meta"]
            apply_step(
                bundle["rgb"],
                bundle["wear"],
                meta["views"],
                meta["seed"],
                meta["width"],
                meta["height"],
            )
            meta["views"] = int(meta["views"]) + 1
            self._save_unlocked(bundle)
            return {
                "rgb": bytearray(bundle["rgb"]),
                "wear": bytearray(bundle["wear"]),
                "views": int(meta["views"]),
                "seed": int(meta["seed"]),
                "width": int(meta["width"]),
                "height": int(meta["height"]),
            }
        finally:
            self._release()
