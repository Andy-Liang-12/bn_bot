import unittest
from pathlib import Path

import cv2
import numpy as np

from config import ENEMY_REGION
from template_matcher import TemplateMatcher, region_to_roi

FIXTURES = Path(__file__).parent / "fixtures"
# The fixtures are the window region x 700-1250, y 40-150, so the live arrow at (1140, 63) is at (440, 23).
ARROW_IN_BANNER = (440, 23)


def paste_arrow(matcher, background):
    """Paste the arrow's opaque pixels onto a grayscale background at (x=200, y=60)."""
    template = matcher._load_template("wave_arrow")
    mask = matcher._mask_cache["wave_arrow"]
    h, w = template.shape
    region = background[60:60 + h, 200:200 + w]
    region[mask > 0] = template[mask > 0]
    return cv2.cvtColor(background, cv2.COLOR_GRAY2BGR)


class WaveArrowMatchTest(unittest.TestCase):
    def setUp(self):
        self.matcher = TemplateMatcher()

    def test_arrow_found_on_wave_1(self):
        banner = cv2.imread(str(FIXTURES / "wave_1_of_3_banner.png"))
        match = self.matcher.match_template(banner, "wave_arrow")
        self.assertIsNotNone(match)
        self.assertEqual(match.location, ARROW_IN_BANNER)

    def test_no_arrow_on_last_wave(self):
        # The last wave still shows the back arrow, which must not match.
        banner = cv2.imread(str(FIXTURES / "wave_3_of_3_banner.png"))
        self.assertIsNone(self.matcher.match_template(banner, "wave_arrow"))

    def test_mask_loaded_only_for_transparent_templates(self):
        self.matcher._load_template("wave_arrow")
        self.matcher._load_template("fight_button")
        self.assertIsNotNone(self.matcher._mask_cache["wave_arrow"])
        self.assertIsNone(self.matcher._mask_cache["fight_button"])

    def test_background_ignored(self):
        noise = np.random.default_rng(0).integers(0, 256, (200, 300), np.uint8)
        image = paste_arrow(self.matcher, noise)
        match = self.matcher.match_template(image, "wave_arrow")
        self.assertIsNotNone(match)
        self.assertEqual(match.location, (200, 60))

    def test_found_next_to_uniform_area(self):
        # Masked scores are NaN over uniform areas, which hides the real peak unless zeroed.
        background = np.random.default_rng(0).integers(0, 256, (200, 300), np.uint8)
        background[:, :120] = 128
        image = paste_arrow(self.matcher, background)
        match = self.matcher.match_template(image, "wave_arrow")
        self.assertIsNotNone(match)
        self.assertEqual(match.location, (200, 60))

    def test_uniform_image_has_no_match(self):
        flat = np.full((200, 300, 3), 128, np.uint8)
        self.assertIsNone(self.matcher.match_template(flat, "wave_arrow"))
        self.assertEqual(self.matcher.match_multiple(flat, "wave_arrow"), [])


class ColorTemplateTest(unittest.TestCase):
    """The Raptor Lord is a recolored orange raptor: only color matching tells them apart."""

    def setUp(self):
        self.matcher = TemplateMatcher()

    def test_boss_found(self):
        image = cv2.imread(str(FIXTURES / "raptor_lord.png"))
        self.assertIsNotNone(self.matcher.match_template(image, "raptor_lord"))

    def test_recolored_raptor_not_matched(self):
        image = cv2.imread(str(FIXTURES / "orange_raptor.png"))
        self.assertIsNone(self.matcher.match_template(image, "raptor_lord"))

    def test_whitelist_matches_color_template(self):
        image = cv2.imread(str(FIXTURES / "raptor_lord.png"))
        names = [m.name for m in self.matcher.match_whitelist(image, ["raptor_lord"], multiple=True)]
        self.assertEqual(names, ["raptor_lord"])


def paste_boss(x, y):
    """The Raptor Lord fixture pasted at (x, y) on an 800x600 noise image."""
    image = np.random.default_rng(0).integers(0, 256, (600, 800, 3), np.uint8)
    boss = cv2.imread(str(FIXTURES / "raptor_lord.png"))
    h, w = boss.shape[:2]
    image[y:y + h, x:x + w] = boss
    return image


class RegionTest(unittest.TestCase):
    def setUp(self):
        self.matcher = TemplateMatcher()

    def test_region_to_roi(self):
        window = np.zeros((1256, 1942, 3), np.uint8)
        self.assertEqual(region_to_roi(window, (0.30, 0.0, 1.0, 0.70)), (582, 0, 1360, 879))

    def test_enemy_region_is_valid(self):
        region_to_roi(np.zeros((1256, 1942, 3), np.uint8), ENEMY_REGION)

    def test_bad_region_raises(self):
        window = np.zeros((100, 100, 3), np.uint8)
        for region in [(0.5, 0.0, 0.5, 1.0), (0.0, 0.8, 1.0, 0.2), (-0.1, 0.0, 1.0, 1.0), (0.0, 0.0, 1.0, 1.5)]:
            with self.assertRaises(ValueError):
                region_to_roi(window, region)

    def test_whitelist_ignores_enemy_outside_roi(self):
        image = paste_boss(0, 400)
        roi = region_to_roi(image, ENEMY_REGION)
        self.assertEqual(len(self.matcher.match_whitelist(image, ["raptor_lord"], multiple=True)), 1)
        self.assertEqual(self.matcher.match_whitelist(image, ["raptor_lord"], multiple=True, roi=roi), [])

    def test_whitelist_roi_match_in_window_coordinates(self):
        alone = self.matcher.match_template(cv2.imread(str(FIXTURES / "raptor_lord.png")), "raptor_lord")
        image = paste_boss(560, 0)
        roi = region_to_roi(image, ENEMY_REGION)
        matches = self.matcher.match_whitelist(image, ["raptor_lord"], multiple=True, roi=roi)
        self.assertEqual([m.location for m in matches], [(alone.location[0] + 560, alone.location[1])])


if __name__ == "__main__":
    unittest.main()
