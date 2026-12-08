"""A BattleStateMachine with no window, game, or config, for driving step() in tests."""

import time
from unittest import mock

import numpy as np

from state_machine import BattleState, BattleStateMachine
from template_matcher import MatchResult

SCREEN = np.zeros((10, 10, 3), np.uint8)


def match(name):
    return MatchResult(name=name, confidence=0.95, location=(0, 0), size=(10, 10))


def fake_machine(visible):
    """`sm.visible` is the set of template names on screen; reassign it to change screens. Clicks go to `sm.clicks`."""
    sm = object.__new__(BattleStateMachine)
    sm.visible = set(visible)
    sm.paused = False
    sm.state = BattleState.PRE_BATTLE
    sm.last_run_time = time.time()
    sm.ui_roi_cache = {}
    sm.roi_padding = 20
    sm.pass_button_type = "pass_inactive_sarin"
    sm.was_animating = False
    sm.awaiting_turn_start = False
    sm.pending_action = None
    sm.conceded = False
    sm.reroll_pending = False
    sm.concede_clicked_at = None
    sm.run_count = 0
    sm.reroll_count = 0
    sm.concede_count = 0
    sm.check_waves = False
    sm.boss = None
    sm.fallback_moves = []
    sm.fallback_count = 0
    sm.reticle_miss_count = 0
    sm.mission_config = {"initial_moves": [], "loop": None}
    sm.troop_data = {}
    sm.initial_moves_queue = []
    sm.troops_discovered = True
    sm.deployed_troops = []
    sm.troop_prio = []
    sm.enemy_prio = ["sw_warrior"]
    sm.skill_prio = {}
    sm.clicks = []
    sm.matcher = mock.Mock()
    sm.matcher.match_template.side_effect = lambda img, name, roi=None: match(name) if name in sm.visible else None
    sm.matcher.match_whitelist.side_effect = (
        lambda img, names, multiple=False, roi=None: [match(name) for name in names if name in sm.visible])
    sm.window_capture = mock.Mock(capture=mock.Mock(return_value=SCREEN))
    sm.click_match = lambda m: sm.clicks.append(m.name)
    sm.click_coords = lambda coords, name="Coordinate": sm.clicks.append(name)
    sm.drags = []
    sm.click_and_drag = lambda start, m: sm.drags.append((start, m.name))
    return sm
