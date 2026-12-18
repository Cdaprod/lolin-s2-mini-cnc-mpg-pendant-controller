import unittest
from pathlib import Path
from src.display.round_ui.coordinate_font import (
    STRIKES, load_strike, fit_coordinate, glyph_pixels,
)


class AmbientCoordinateFontTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1] / "fonts"
        cls.strikes = {size: load_strike(root / ("DejaVuSans-ExtraLight-%d.bdf" % size))
                       for size in STRIKES}

    def test_all_glyphs_present(self):
        for glyphs in self.strikes.values():
            self.assertEqual(set(glyphs), set("0123456789+-. "))

    def test_coordinates_fit_without_losing_characters(self):
        for text in ("+24.800", "-124.520", "+123456.789", "---"):
            size, placements = fit_coordinate(text, self.strikes, 192, 52)
            self.assertEqual(len(placements), len(text))
            for char, placement in zip(text, placements):
                self.assertEqual(placement[2], self.strikes[size][char])
                self.assertTrue(all(2 <= x < 190 and 2 <= y < 50
                                    for x,y in glyph_pixels(placement)))

    def test_largest_strike_and_overflow(self):
        short = fit_coordinate("+1.000", self.strikes, 192, 52)
        long = fit_coordinate("+123456.789", self.strikes, 192, 52)
        self.assertGreaterEqual(short[0], long[0])
        self.assertIsNone(fit_coordinate("+" + "9"*100, self.strikes, 192, 52))
        self.assertIsNone(fit_coordinate("NaN", self.strikes, 192, 52))


    def test_malformed_strikes_rejected(self):
        import tempfile
        source = Path(__file__).resolve().parents[1] / "fonts" / "DejaVuSans-ExtraLight-24.bdf"
        original = source.read_text()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.bdf"
            for bad in (original.replace("ENDFONT", ""),
                        original.replace("ENCODING 48", "ENCODING 49", 1),
                        original.replace("BITMAP\n", "BITMAP\nFFFFFFFFFFFFFFFFFF\n", 1),
                        original.replace("DWIDTH ", "INVALID ", 1)):
                path.write_text(bad)
                with self.assertRaises(ValueError):
                    load_strike(path)

    def test_largest_available_fitting_strike(self):
        for text in ("+1.000", "-124.520", "+123456.789"):
            chosen = fit_coordinate(text, self.strikes, 192, 52)
            candidates = [size for size in STRIKES
                          if fit_coordinate(text, {size: self.strikes[size]}, 192, 52)]
            self.assertEqual(chosen[0], max(candidates))
