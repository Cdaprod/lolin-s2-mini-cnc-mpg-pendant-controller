import unittest
from pathlib import Path
from src.display.round_ui.display import _CoordinateLine


class Bitmap:
    def __init__(self, w, h, colors):
        self.w, self.h = w, h
        self.pixels = set()

    def fill(self, value):
        self.pixels.clear()

    def __setitem__(self, point, value):
        x, y = point
        assert 0 <= x < self.w and 0 <= y < self.h
        self.pixels.add(point)


class Palette(list):
    def __init__(self, count):
        super().__init__([0]*count)

    def make_transparent(self, index):
        pass


class FakeDisplayIO:
    Bitmap = Bitmap
    Palette = Palette

    @staticmethod
    def TileGrid(bitmap, **kwargs):
        return object()


class EmbeddedCoordinateTests(unittest.TestCase):
    def test_retained_numeric_and_overflow(self):
        root = str(Path(__file__).resolve().parents[1] / "fonts")
        line = _CoordinateLine(FakeDisplayIO, 24, 84, 192, 52, 0xffffff, root)
        bitmap = line.bitmap
        self.assertTrue(line.set_text("-124.520"))
        self.assertEqual(line.status, "ok")
        self.assertTrue(bitmap.pixels)
        self.assertFalse(line.set_text("-124.520"))
        self.assertTrue(line.set_text("+" + "9"*100))
        self.assertEqual(line.status, "overflow")
        self.assertIs(line.bitmap, bitmap)
        self.assertLessEqual(len(line.strikes), 4)

    def test_missing_fonts_clear_stale_value(self):
        line = _CoordinateLine(FakeDisplayIO, 24, 84, 192, 52, 0xffffff,
                               "/nonexistent-font-directory")
        line.set_text("+24.800")
        self.assertEqual(line.status, "font unavailable")
        self.assertEqual(len(line.bitmap.pixels), 48)


    def test_host_runtime_pixel_parity(self):
        from src.display.round_ui.coordinate_font import (
            STRIKES, load_strike, fit_coordinate, coordinate_pixels)
        root = Path(__file__).resolve().parents[1] / "fonts"
        strikes = {size: load_strike(root / ("DejaVuSans-ExtraLight-%d.bdf" % size))
                   for size in STRIKES}
        line = _CoordinateLine(FakeDisplayIO, 24, 84, 192, 52, 0xffffff, str(root))
        for value in ("+124.520", "-0.001", "+123456.789", "---", "+"+"9"*100):
            line.set_text(value)
            result = fit_coordinate(value, strikes, 192, 52) if len(value) <= 32 else None
            self.assertEqual(line.bitmap.pixels, set(coordinate_pixels(result, 192, 52)))
