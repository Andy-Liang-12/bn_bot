import unittest
from unittest import mock

import state_machine
from fake_machine import SCREEN, fake_machine
from state_machine import BattleState
from config import ENEMY_REGION
from template_matcher import region_to_roi

ENEMY_ROI = region_to_roi(SCREEN, ENEMY_REGION)


@mock.patch.object(state_machine.time, "sleep", lambda s: None)
class EnemyRegionTest(unittest.TestCase):
    def test_boss_searched_in_enemy_region(self):
        sm = fake_machine(set())
        sm.boss = {"template": "raptor_lord", "on_found": "fight"}
        sm._find_boss(SCREEN)
        rois = [c.kwargs.get("roi") for c in sm.matcher.match_template.call_args_list]
        self.assertEqual(rois, [ENEMY_ROI] * state_machine.BOSS_CHECK_FRAMES)

    def test_priority_targets_searched_in_enemy_region(self):
        sm = fake_machine({"pass_active", "sw_warrior"})
        sm.state = BattleState.EXECUTE_MOVE
        sm.step()
        sm.matcher.match_whitelist.assert_called_once()
        self.assertEqual(sm.matcher.match_whitelist.call_args.kwargs.get("roi"), ENEMY_ROI)

    def test_scripted_template_target_searched_in_enemy_region(self):
        sm = fake_machine({"sw_warrior"})
        sm.deployed_troops = [{"name": "tk", "pos": (5, 5), "cooldowns": {1: 0}, "has_acted": False}]
        move = {"troop": "tk", "skill": 1, "target": "sw_warrior", "type": "template"}
        sm._execute_hardcoded_move(move, SCREEN)
        sm.matcher.match_template.assert_called_once()
        self.assertEqual(sm.matcher.match_template.call_args.kwargs.get("roi"), ENEMY_ROI)
        self.assertEqual(sm.clicks, ["tk", "sw_warrior"])


if __name__ == "__main__":
    unittest.main()
