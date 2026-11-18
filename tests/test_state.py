import tempfile
import unittest
from pathlib import Path

from fading_canvas.state import CANVAS_NAME, STATE_NAME, WEAR_NAME, CanvasStore


class StateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CanvasStore(self.tmp.name, seed=17, width=48, height=32)

    def tearDown(self):
        self.tmp.cleanup()

    def test_snapshot_does_not_persist_the_original(self):
        snap = self.store.snapshot()
        self.assertEqual(snap["views"], 0)
        self.assertEqual(len(snap["rgb"]), 48 * 32 * 3)
        root = Path(self.tmp.name)
        self.assertFalse((root / CANVAS_NAME).exists())
        self.assertFalse((root / STATE_NAME).exists())
        self.assertFalse(any(root.glob("original*")))

    def test_view_persists_only_the_worn_surface(self):
        before = self.store.snapshot()
        after = self.store.view_once()
        self.assertEqual(after["views"], 1)
        self.assertNotEqual(bytes(after["rgb"]), bytes(before["rgb"]))
        root = Path(self.tmp.name)
        self.assertTrue((root / CANVAS_NAME).exists())
        self.assertTrue((root / WEAR_NAME).exists())
        self.assertTrue((root / STATE_NAME).exists())
        self.assertFalse(any(root.glob("original*")))
        # A new store must load the worn state, not regenerate a fresh painting.
        other = CanvasStore(self.tmp.name, seed=17, width=48, height=32)
        loaded = other.snapshot()
        self.assertEqual(loaded["views"], 1)
        self.assertEqual(bytes(loaded["rgb"]), bytes(after["rgb"]))

    def test_two_views_accumulate(self):
        first = self.store.view_once()
        second = self.store.view_once()
        self.assertEqual(second["views"], 2)
        self.assertNotEqual(bytes(first["rgb"]), bytes(second["rgb"]))

    def test_size_mismatch_is_rejected(self):
        self.store.view_once()
        bad = CanvasStore(self.tmp.name, seed=17, width=64, height=32)
        with self.assertRaises(ValueError):
            bad.snapshot()


if __name__ == "__main__":
    unittest.main()
