import unittest
from unittest import mock

import state_machine
from fake_machine import fake_machine
from state_machine import BattleState, build_move_queue

OPENER = {"troop": "umg", "skill": 1, "target": "sw_warrior", "type": "template"}
ATTACK = {"troop": "apex_mauler", "skill": 3, "target": [1233, 408], "type": "coordinate"}
PASS = {"pass": 1}


class BuildMoveQueueTest(unittest.TestCase):
    def test_openers_then_loop_repeated(self):
        queue = build_move_queue([OPENER], {"times": 2, "moves": [ATTACK, PASS]})
        self.assertEqual(queue, [OPENER, ATTACK, PASS, ATTACK, PASS])

    def test_pass_expands_to_single_turns(self):
        self.assertEqual(build_move_queue([ATTACK, {"pass": 3}], None), [ATTACK, PASS, PASS, PASS])

    def test_no_loop_keeps_openers(self):
        self.assertEqual(build_move_queue([OPENER], None), [OPENER])


def machine(queue, troops):
    """On the player's turn, with the active Pass button and sw_warrior on screen."""
    sm = fake_machine({"pass_active", "sw_warrior"})
    sm.state = BattleState.EXECUTE_MOVE
    sm.troop_prio = ["umg"]
    sm.deployed_troops = troops
    sm.initial_moves_queue = queue
    return sm


@mock.patch.object(state_machine.time, "sleep", lambda s: None)
class ScriptedPassTest(unittest.TestCase):
    def test_pass_step_clicks_pass(self):
        sm = machine([PASS, ATTACK], troops=[])
        sm.step()
        self.assertEqual(sm.clicks, ["pass_active"])
        self.assertTrue(sm.awaiting_turn_start)
        self.assertEqual(sm.initial_moves_queue, [ATTACK])

    def test_exhausted_troops_pass(self):
        troop = {"name": "umg", "pos": (5, 5), "cooldowns": {1: 0}, "has_acted": True}
        sm = machine([], troops=[troop])
        sm.step()
        self.assertEqual(sm.clicks, ["pass_active"])
        self.assertTrue(sm.awaiting_turn_start)


if __name__ == "__main__":
    unittest.main()
