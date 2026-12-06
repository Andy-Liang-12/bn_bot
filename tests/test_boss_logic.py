import time
import unittest
from unittest import mock

import state_machine
from fake_machine import SCREEN, fake_machine
from state_machine import BattleState

BATTLE = {"pass_active", "concede"}
ATTACK = {"troop": "umg", "skill": 1, "target": [100, 100], "type": "coordinate"}


def machine(visible, on_found="pause"):
    sm = fake_machine(visible)
    sm.boss = {"template": "raptor_lord", "on_found": on_found}
    return sm


def rerolling_battle():
    """In a battle the bot is re-rolling, with a scripted attack queued and a troop free to make it."""
    sm = machine(BATTLE)
    sm.state = BattleState.EXECUTE_MOVE
    sm.reroll_pending = True
    sm.deployed_troops = [{"name": "umg", "pos": (5, 5), "cooldowns": {1: 0}, "has_acted": False}]
    sm.initial_moves_queue = [ATTACK]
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

    def test_reroll_battle_only_concedes_and_waits(self):
        sm = rerolling_battle()
        sm.step()
        sm.step()
        self.assertEqual(sm.clicks, ["concede", "concede"])
        self.assertEqual(sm.initial_moves_queue, [ATTACK])

    def test_concedes_again_when_no_defeat_screen(self):
        sm = rerolling_battle()
        sm.concede_clicked_at = time.time() - state_machine.CONCEDE_RETRY_DELAY - 1
        sm.step()
        self.assertEqual(sm.clicks, ["concede", "concede"])
        self.assertEqual(sm.initial_moves_queue, [ATTACK])

    def test_next_reroll_concedes_immediately(self):
        sm = rerolling_battle()
        sm.step()
        sm.visible = {"finish_ok"}
        sm.step()
        sm.visible = {"fight_button", "concede"}
        sm.step()
        sm.visible = BATTLE
        sm.step()
        self.assertEqual(sm.clicks, ["concede", "concede", "finish_ok", "fight_button", "concede", "concede"])
        self.assertEqual(sm.reroll_count, 1)


if __name__ == "__main__":
    unittest.main()
