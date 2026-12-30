import unittest

from core.crop_view import crop_box, position_from_x


class CropMathTest(unittest.TestCase):

    def test_box_in_the_preview(self):
        box = crop_box((1920, 1080), 0, 640, 360)
        for value, expected in zip(box, (218.6, 0, 421.1, 360)):
            self.assertAlmostEqual(value, expected, delta=0.1)

    def test_position_follows_the_pointer(self):
        for x, expected in ((0, -1), (320, 0), (640, 1)):
            with self.subTest(x):
                position = position_from_x((1920, 1080), x, 640)
                self.assertAlmostEqual(position, expected, delta=0.01)

    def test_narrow_and_exact_9_16_sources_stay_centered(self):
        for size in ((1080, 2400), (1080, 1920)):
            self.assertEqual(position_from_x(size, 0, 640), 0.0)


if __name__ == "__main__":
    unittest.main()
