import unittest
from unittest import mock

import numpy as np

import state_machine
from state_machine import BattleState, BattleStateMachine
from template_matcher import MatchResult

SCREEN = np.zeros((10, 10, 3), np.uint8)


def match(name):
    return MatchResult(name=name, confidence=0.95, location=(0, 0), size=(10, 10))


def machine(visible, on_found="pause"):
    """A state machine with no window: `visible` is the set of template names on screen."""
    sm = object.__new__(BattleStateMachine)
    sm.boss = {"template": "raptor_lord", "on_found": on_found}
    sm.state = BattleState.PRE_BATTLE
    sm.paused = False
    sm.reroll_pending = False
    sm.conceded = False
    sm.pending_action = None
    sm.ui_roi_cache = {}
    sm.roi_padding = 20
    sm.clicks = []
    sm.matcher = mock.Mock()
    sm.matcher.match_template.side_effect = lambda img, name, roi=None: match(name) if name in visible else None
    sm.window_capture = mock.Mock(capture=mock.Mock(return_value=SCREEN))
    sm.click_match = lambda m: sm.clicks.append(m.name)
    return sm


@mock.patch.object(state_machine.time, "sleep", lambda s: None)
@mock.patch.object(state_machine.winsound, "MessageBeep", lambda kind: None)
class BossLogicTest(unittest.TestCase):
    def test_boss_found_pauses(self):
        sm = machine({"raptor_lord"})
        self.assertTrue(sm._check_boss(SCREEN))
        self.assertTrue(sm.paused)
        self.assertEqual(sm.state, BattleState.UNKNOWN)
        self.assertFalse(sm.reroll_pending)

    def test_boss_found_fights(self):
        sm = machine({"raptor_lord"}, on_found="fight")
        self.assertFalse(sm._check_boss(SCREEN))
        self.assertFalse(sm.paused)
        self.assertFalse(sm.reroll_pending)

    def test_boss_missing_flags_reroll(self):
        sm = machine(set())
        self.assertFalse(sm._check_boss(SCREEN))
        self.assertTrue(sm.reroll_pending)
        self.assertEqual(sm.window_capture.capture.call_count, state_machine.BOSS_CHECK_FRAMES - 1)

    def test_no_concede_on_deploy_screen(self):
        # Conceding while the Fight button shows leaves the mission.
        sm = machine({"concede", "fight_button"})
        self.assertFalse(sm._concede(SCREEN))
        self.assertEqual(sm.clicks, [])

    def test_concede_in_battle(self):
        sm = machine({"concede"})
        self.assertTrue(sm._concede(SCREEN))
        self.assertEqual(sm.clicks, ["concede", "concede"])
        self.assertTrue(sm.conceded)


if __name__ == "__main__":
    unittest.main()
