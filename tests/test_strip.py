import tempfile
import unittest
from pathlib import Path

from fading_canvas.strip import render_strip, write_strip


class StripTests(unittest.TestCase):
    def test_strip_dimensions_and_two_rows(self):
        rgb, width, height = render_strip(
            milestones=(0, 3, 8),
            seed=3,
            width=48,
            height=32,
            factor=2,
        )
        # Three 24x16 panels, margins 18, gaps 14, labels, mid gutter.
        self.assertEqual(width, 18 * 2 + 3 * 24 + 2 * 14)
        self.assertEqual(len(rgb), width * height * 3)
        self.assertGreater(height, 16 * 2)

    def test_write_strip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "strip.png"
            w, h = write_strip(str(path), milestones=(0, 2), seed=3, width=48, height=32, factor=2)
            data = path.read_bytes()
            self.assertTrue(data.startswith(b"\x89PNG"))
            self.assertGreater(len(data), 100)
            self.assertEqual((w, h), (18 * 2 + 2 * 24 + 14, h))

    def test_rejects_decreasing_milestones(self):
        with self.assertRaises(ValueError):
            render_strip(milestones=(10, 2), width=48, height=32)


if __name__ == "__main__":
    unittest.main()
