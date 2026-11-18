import unittest

from fading_canvas.painting import generate
from fading_canvas.wear import apply_step, apply_views, render_wear_map, step_seed


def _fresh(seed=21, w=48, h=40):
    return generate(seed=seed, width=w, height=h), bytearray(w * h), seed, w, h


class WearTests(unittest.TestCase):
    def test_step_seed_is_stable(self):
        self.assertEqual(step_seed(10, 3), step_seed(10, 3))
        self.assertNotEqual(step_seed(10, 3), step_seed(10, 4))

    def test_one_step_is_deterministic(self):
        rgb_a, wear_a, seed, w, h = _fresh()
        rgb_b, wear_b, *_ = _fresh()
        apply_step(rgb_a, wear_a, 0, seed, w, h)
        apply_step(rgb_b, wear_b, 0, seed, w, h)
        self.assertEqual(rgb_a, rgb_b)
        self.assertEqual(wear_a, wear_b)

    def test_batch_matches_incremental(self):
        rgb_a, wear_a, seed, w, h = _fresh()
        rgb_b, wear_b, *_ = _fresh()
        for i in range(25):
            apply_step(rgb_a, wear_a, i, seed, w, h)
        apply_views(rgb_b, wear_b, 0, 25, seed, w, h)
        self.assertEqual(rgb_a, rgb_b)
        self.assertEqual(wear_a, wear_b)

    def test_a_view_changes_the_surface(self):
        rgb, wear, seed, w, h = _fresh()
        before = bytes(rgb)
        apply_views(rgb, wear, 0, 8, seed, w, h)
        self.assertNotEqual(bytes(rgb), before)
        self.assertGreater(sum(wear), 0)

    def test_wear_map_size_and_range(self):
        wear = bytearray(48 * 32)
        wear[10] = 255
        wear[11] = 1
        image = render_wear_map(wear, 48, 32, seed=7)
        self.assertEqual(len(image), 48 * 32 * 3)
        self.assertTrue(all(0 <= v <= 255 for v in image))
        # A marked region is darker (more pigment) than an untouched one.
        self.assertLess(sum(image[30:33]), sum(image[0:3]))

    def test_many_views_stay_in_range(self):
        rgb, wear, seed, w, h = _fresh()
        apply_views(rgb, wear, 0, 80, seed, w, h)
        self.assertTrue(all(0 <= v <= 255 for v in rgb))
        self.assertTrue(all(0 <= v <= 255 for v in wear))
        self.assertGreater(sum(wear), 0)

    def test_rejects_bad_buffers(self):
        rgb, wear, seed, w, h = _fresh()
        with self.assertRaises(ValueError):
            apply_step(rgb, wear[:10], 0, seed, w, h)
        with self.assertRaises(ValueError):
            apply_views(rgb, wear, 0, -1, seed, w, h)


if __name__ == "__main__":
    unittest.main()
