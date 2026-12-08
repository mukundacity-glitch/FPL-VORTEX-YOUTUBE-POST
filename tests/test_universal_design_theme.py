import unittest
from design_system.theme import contrast, fdr_style, load_tokens, safe_bounds

class UniversalThemeTests(unittest.TestCase):
    def test_contrast(self):
        c = load_tokens()["color_system"]
        for bg in ("canvas_primary", "card_surface", "elevated_surface"):
            for fg in ("primary", "secondary", "muted"):
                self.assertGreaterEqual(contrast(c["text"][fg], c["surfaces"][bg]), 4.5)
        for tier in range(1, 6):
            for accent in (False, True):
                bg, fg = fdr_style(tier, accent=accent)
                self.assertGreaterEqual(contrast(fg, bg), 4.5)
    def test_invalid_tier(self):
        for value in (0, 6, True, 2.5):
            with self.assertRaises(ValueError):
                fdr_style(value)
    def test_safe_zone(self):
        self.assertEqual(safe_bounds(3840, 2160, "landscape_4k"), (192,108,3648,2052))
        self.assertEqual(safe_bounds(1080, 1920, "vertical_short"), (65,173,993,1612))

if __name__ == "__main__":
    unittest.main()
