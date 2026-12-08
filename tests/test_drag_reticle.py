import unittest
from pathlib import Path
from unittest import mock

import cv2

import state_machine
from fake_machine import fake_machine, match
from state_machine import CENTER, BattleState
from template_matcher import TemplateMatcher

FIXTURES = Path(__file__).parent / "fixtures"
# Reticle centers in the fixtures; the fixtures are 400x250 crops of full-window screenshots.
RAPTOR_RETICLE = (193, 127)
BIGFOOT_RETICLE = (188, 125)
UMG = {"name": "umg", "pos": (5, 5), "cooldowns": {1: 0}, "has_acted": False}


def fixture(name):
    return cv2.imread(str(FIXTURES / f"{name}.png"))


class ReticleMatchTest(unittest.TestCase):
    def setUp(self):
        self.matcher = TemplateMatcher()

    def test_reticle_found(self):
        for name, center in [("drag_reticle_raptor", RAPTOR_RETICLE), ("drag_reticle_bigfoot", BIGFOOT_RETICLE)]:
            with self.subTest(fixture=name):
                reticle = self.matcher.match_template(fixture(name), "drag_reticle")
                self.assertIsNotNone(reticle)
                self.assertEqual(reticle.center, center)

    def test_no_reticle_no_match(self):
        # Blue raptors are the closest color on the board.
        for name in ["blue_raptors", "raptor_lord", "orange_raptor"]:
            with self.subTest(fixture=name):
                self.assertIsNone(self.matcher.match_template(fixture(name), "drag_reticle"))


@mock.patch.object(state_machine.time, "sleep", lambda s: None)
class DragStartTest(unittest.TestCase):
    def test_drag_starts_at_reticle(self):
        sm = fake_machine({"drag_reticle"})
        sm.shoot(dict(UMG), match("sw_warrior"), 1, type="drag")
        self.assertEqual(sm.drags, [(match("drag_reticle").center, "sw_warrior")])
        self.assertEqual(sm.window_capture.capture.call_count, 1)
        self.assertEqual(sm.reticle_miss_count, 0)

    def test_missing_reticle_drags_from_center(self):
        sm = fake_machine(set())
        sm.shoot(dict(UMG), match("sw_warrior"), 1, type="drag")
        self.assertEqual(sm.drags, [(CENTER, "sw_warrior")])
        self.assertEqual(sm.reticle_miss_count, 1)

    def test_priority_attack_uses_drag_skill_type(self):
        sm = fake_machine({"pass_active", "sw_warrior", "drag_reticle"})
        sm.state = BattleState.EXECUTE_MOVE
        sm.troop_prio = ["umg"]
        sm.deployed_troops = [dict(UMG)]
        sm.troop_data = {"umg": {"skills": {1: {"cooldown": 0, "type": "drag"}}}}
        sm.step()
        self.assertEqual(sm.clicks, ["umg"])
        self.assertEqual(sm.drags, [(match("drag_reticle").center, "sw_warrior")])


if __name__ == "__main__":
    unittest.main()
