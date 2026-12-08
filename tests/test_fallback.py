import unittest
from unittest import mock

import state_machine
from fake_machine import fake_machine
from state_machine import BattleState

UMG_MOVE = {"troop": "umg", "skill": 1, "target": [100, 100], "type": "coordinate"}
TK_MOVE = {"troop": "tk", "skill": 1, "target": [200, 200], "type": "coordinate"}


def battle(visible, fallback):
    """Our turn with a free umg and tk, the scripted moves used up."""
    sm = fake_machine(visible)
    sm.state = BattleState.EXECUTE_MOVE
    sm.troop_prio = ["umg", "tk"]
    sm.deployed_troops = [{"name": name, "pos": (5, 5), "cooldowns": {1: 0}, "has_acted": False}
                          for name in ("umg", "tk")]
    sm.fallback_moves = fallback
    return sm


@mock.patch.object(state_machine.time, "sleep", lambda s: None)
class FallbackTest(unittest.TestCase):
    def test_no_targets_runs_fallback(self):
        sm = battle({"pass_active"}, [UMG_MOVE])
        sm.step()
        self.assertEqual(sm.clicks, ["umg", "[100, 100]"])
        self.assertEqual(sm.fallback_count, 1)

    def test_fallback_skips_troop_that_acted(self):
        sm = battle({"pass_active"}, [UMG_MOVE, TK_MOVE])
        sm.deployed_troops[0]["has_acted"] = True
        sm.step()
        self.assertEqual(sm.clicks, ["tk", "[200, 200]"])

    def test_fallback_passes_when_no_troop_free(self):
        sm = battle({"pass_active"}, [UMG_MOVE])
        sm.deployed_troops[0]["cooldowns"][1] = 2
        sm.step()
        self.assertEqual(sm.clicks, ["pass_active"])
        self.assertEqual(sm.fallback_count, 0)

    def test_targets_found_skip_fallback(self):
        sm = battle({"pass_active", "sw_warrior"}, [UMG_MOVE])
        sm.step()
        self.assertEqual(sm.clicks, ["umg", "sw_warrior"])
        self.assertEqual(sm.fallback_count, 0)

    def test_without_fallback_clicks_a_troop(self):
        sm = battle({"pass_active"}, [])
        sm.step()
        self.assertEqual(len(sm.clicks), 1)
        self.assertIn(sm.clicks[0], ["umg", "tk"])


if __name__ == "__main__":
    unittest.main()
