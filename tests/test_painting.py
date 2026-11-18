import unittest

from fading_canvas.painting import generate, plaster_color


class PaintingTests(unittest.TestCase):
    def test_same_seed_is_deterministic(self):
        a = generate(seed=99, width=48, height=32)
        b = generate(seed=99, width=48, height=32)
        self.assertEqual(a, b)
        self.assertEqual(len(a), 48 * 32 * 3)

    def test_different_seeds_differ(self):
        a = generate(seed=1, width=48, height=32)
        b = generate(seed=2, width=48, height=32)
        self.assertNotEqual(a, b)

    def test_rejects_extreme_sizes(self):
        with self.assertRaises(ValueError):
            generate(width=4, height=32)
        with self.assertRaises(ValueError):
            generate(width=48, height=3000)

    def test_plaster_is_in_range(self):
        r, g, b = plaster_color(10, 10, seed=7, width=48, height=32)
        for channel in (r, g, b):
            self.assertIsInstance(channel, int)
            self.assertGreaterEqual(channel, 0)
            self.assertLessEqual(channel, 255)


if __name__ == "__main__":
    unittest.main()
