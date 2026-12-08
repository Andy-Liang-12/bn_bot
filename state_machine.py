"""Reactive State Machine for Battle Nations automation"""

import logging
import time
import sys
import os
from dotenv import load_dotenv
from enum import Enum, auto
from typing import Optional, Tuple, Dict, Any, List
import random
import winsound

import pyautogui
import pydirectinput
import numpy as np
from pynput import keyboard

from config import (
    STATE_CHECK_INTERVAL, SHORT_DELAY, 
    LONG_DELAY, CLICK_DELAY, STUCK_DETECTION_THRESHOLD,
    SKILL_COORDS, DEFAULT_SKILL, RUN_TIMEOUT, BOSS_CHECK_FRAMES, CONCEDE_RETRY_DELAY, ENEMY_REGION
)
from config_loader import load_mission_config, load_troop_data, ConfigError
from window_capture import WindowCapture
from template_matcher import TemplateMatcher, MatchResult, region_to_roi

# Constants
pyautogui.PAUSE = 0.05
pydirectinput.PAUSE = 0.05

EXIT_KEY = keyboard.Key.esc
PAUSE_KEY = 'p'
UNPAUSE_KEY = 'u'
CENTER = (1234, 409) # Center of enemy side
# CENTER = (1082, 483)

def build_move_queue(initial_moves: List[Dict], loop: Optional[Dict]) -> List[Dict]:
    """Openers, then the loop's moves `times` times. A { pass = N } step becomes N single passes."""
    moves = initial_moves + (loop["moves"] * loop["times"] if loop else [])
    queue = []
    for move in moves:
        if "pass" in move:
            queue += [{"pass": 1}] * move["pass"]
        else:
            queue.append(move)
    return queue

def setup_logging():
    # 1. Load settings (Assumes load_dotenv() was called before this!)
    log_level_str = os.getenv("LOG_LEVEL", "INFO").upper()
    log_to_console = os.getenv("LOG_TO_CONSOLE", "True").lower() == "true"
    log_to_file = os.getenv("LOG_TO_FILE", "False").lower() == "true"
    log_file_path = os.getenv("LOG_FILE_PATH", "logs/state_machine.log")
    
    level = getattr(logging, log_level_str, logging.INFO)
    handlers = []
    
    # 2. Add Console Handler
    if log_to_console:
        handlers.append(logging.StreamHandler(sys.stdout))
        
    # 3. Handle File Logging Logic
    if log_to_file:
        # Create directory if it doesn't exist
        log_dir = os.path.dirname(log_file_path)
        if log_dir and not os.path.exists(log_dir):
            # No logger.info here yet because logging isn't configured!
            os.makedirs(log_dir)
            
        handlers.append(logging.FileHandler(log_file_path))

    # 4. Final configuration
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=handlers
    )

logger = logging.getLogger(__name__)

class BattleState(Enum):
    """Possible states for the battle FSM."""
    UNKNOWN = auto()
    PRE_BATTLE = auto()     # Deployment/Fight button visible
    SCANNING = auto()       # Waiting for turn / UI settling
    EXECUTE_MOVE = auto()   # Turn started, can act
    ANIMATING = auto()      # Busy, no UI or high variance
    POST_BATTLE = auto()    # Victory/Defeat screen

class BattleStateMachine:
    """Orchestrates the battle loop using efficient visual feedback."""
    
    def __init__(self):
        self.window_capture = WindowCapture()
        self.matcher = TemplateMatcher()
        self.state = BattleState.UNKNOWN
        self.last_state_change = time.time()
        self.start_time = time.time()
        self.running = False
        self.paused = False
        self.run_count = 0
        self.concede_count = 0
        self.last_run_time = time.time() # Reset on each completed run; drives the concede timeout
        self.conceded = False # Set when we concede so the defeat screen isn't counted as a run
        self.reroll_count = 0
        self.fallback_count = 0
        self.reticle_miss_count = 0 # Drag attacks that started from CENTER because the reticle wasn't found
        self.reroll_pending = False # Boss missing: concede once the battle has started
        self.concede_clicked_at = None # When the re-roll concede was clicked; None until then

        # Determine mission config path from environment or default
        mission_config = os.getenv("MISSION_CONFIG")
        if mission_config is None:
            logger.warning("MISSION_CONFIG not found in .env file.")
            sys.exit(1)
        
        try:
            self.mission_config = load_mission_config(mission_config)
            self.troop_data = load_troop_data()
        except ConfigError as e:
            logger.error(e)
            sys.exit(1)

        self.rewards_config = self.mission_config["rewards"]
        self.pass_button_type = self.mission_config["pass_button"]
        self.initial_moves_queue = build_move_queue(self.mission_config["initial_moves"], self.mission_config["loop"])
        self.troop_prio = self.mission_config["troop_priority"]
        self.enemy_prio = self.mission_config["enemy_priority"]
        self.skill_prio = self.mission_config["skill_priorities"]
        self.check_waves = self.mission_config["check_waves"]
        self.boss = self.mission_config["boss"]
        self.fallback_moves = self.mission_config["fallback"]

        logger.debug(f"Mission Config Loaded: {self.mission_config['mission_name']}")
        logger.debug(f"Troop Data Loaded: {len(self.troop_data)} units")
        logger.debug(f"Pass Button Type: {self.pass_button_type}")
        logger.debug(f"Initial Moves Queue: {self.initial_moves_queue}")

        # State Tracking
        self.deployed_troops = []  # List of dicts: {"name", "pos", "cooldowns", "has_acted"}
        self.troops_discovered = False
        self.was_animating = False # Used to detect turn transitions
        self.awaiting_turn_start = False # Set when we click Pass; covers instant enemy-pass (no ANIMATING seen)
        self.pending_action = None # Used to confirm cooldowns only after animation starts
        
        # Performance Optimizations
        self.ui_roi_cache = {}    # Stores (x, y, w, h) for static buttons
        self.roi_padding = 20     # Padding factor for search boxes
        
        logger.info(f"Initialized State Machine with mission: {self.mission_config.get('mission_name')}")

    def on_press(self, key):
        """Handle key press events to stop or pause the state machine."""
        if key == EXIT_KEY:
            logger.info("Exit key pressed. Stopping state machine...")
            self.running = False
            return False
        
        elif hasattr(key, 'char') and key.char:
            char = key.char.lower()

            if char == PAUSE_KEY and not self.paused:
                self.paused = True
                logger.info("Bot PAUSED. Press 'u' to resume.")
                print("\n!! Bot PAUSED. Press 'u' to resume.")
            elif char == UNPAUSE_KEY and self.paused:
                self.paused = False
                self.last_run_time = time.time() # Don't count paused time toward the run timeout
                logger.info("Bot RESUMED.")
                print("\n>> Bot RESUMED.")

    def _check_cached_roi(self, screenshot: np.ndarray, name: str) -> Optional[MatchResult]:
        """Attempt a fast match using only the cached ROI."""
        roi = self.ui_roi_cache.get(name)
        if roi:
            return self.matcher.match_template(screenshot, name, roi=roi)
        return None

    def _full_scan_and_cache(self, screenshot: np.ndarray, name: str) -> Optional[MatchResult]:
        """Perform a full-screen scan and cache the location if found."""
        match = self.matcher.match_template(screenshot, name, roi=None)
        if match:
            mx, my = match.location
            mw, mh = match.size
            sh, sw = screenshot.shape[:2]
            rx = max(0, mx - self.roi_padding)
            ry = max(0, my - self.roi_padding)
            rw = min(mw + 2 * self.roi_padding, sw - rx)
            rh = min(mh + 2 * self.roi_padding, sh - ry)
            self.ui_roi_cache[name] = (rx, ry, rw, rh)
            logger.debug(f"Cached ROI for {name} at {self.ui_roi_cache[name]}")
        return match

    def _find_ui(self, screenshot: np.ndarray, name: str) -> Optional[MatchResult]:
        """Search the cached ROI once a template has been found, otherwise the full screen."""
        if name in self.ui_roi_cache:
            return self._check_cached_roi(screenshot, name)
        return self._full_scan_and_cache(screenshot, name)

    def determine_state(self, screenshot: np.ndarray) -> Tuple[BattleState, Optional[MatchResult]]:
        """Identify state by prioritizing overlays over backgrounds to prevent shadowing."""
        
        overlays = [
            ("finish_ok", BattleState.POST_BATTLE),
            ("sp_ok", BattleState.POST_BATTLE),
            ("fight_button", BattleState.PRE_BATTLE)
        ]
        
        backgrounds = [
            ("pass_active", BattleState.EXECUTE_MOVE),
            (self.pass_button_type, BattleState.ANIMATING)
        ]

        # 1. Check Overlays First
        for name, state in overlays:
            match = self._find_ui(screenshot, name)
            
            if match:
                return state, match

        # 2. Check Backgrounds
        for name, state in backgrounds:
            match = self._find_ui(screenshot, name)
                
            if match:
                return state, match

        logger.debug("Nothing found.")
        return BattleState.UNKNOWN, None

    def click_coords(self, coords: Tuple[int, int], name: str = "Coordinate"):
        """click on absolute coordinates relative to the window."""
        region = self.window_capture.get_window_region()
        if not region: return
        
        left, top, _, _ = region
        x, y = coords
        screen_x, screen_y = left + x, top + y
        
        logger.debug(f"Clicking {name} at ({screen_x}, {screen_y})")
        random_offset_x = random.randint(-5, 5)
        random_offset_y = random.randint(-5, 5)
        pyautogui.moveTo(screen_x + random_offset_x, screen_y + random_offset_y, duration=0.1)
        pyautogui.mouseDown()
        time.sleep(CLICK_DELAY) 
        pyautogui.mouseUp()

    def click_match(self, match: MatchResult):
        """Wrapper for click_coords using a MatchResult."""
        self.click_coords(match.center, match.name)

    def click_and_drag(self, coords: Tuple[int, int], match: MatchResult):
        """click and drag using pydirectinput for better game compatibility."""
        region = self.window_capture.get_window_region()
        if not region: return
        
        left, top, _, _ = region
        
        start_x, start_y = left + coords[0], top + coords[1]
        end_x, end_y = left + match.center[0], top + match.center[1]
        
        logger.debug(f"Dragging (DirectInput) from ({start_x}, {start_y}) to ({end_x}, {end_y})")
        random_offset_start_x = random.randint(-5, 5)
        random_offset_start_y = random.randint(-5, 5)
        random_offset_end_x = random.randint(-5, 5)
        random_offset_end_y = random.randint(-5, 5)
        # 1. Move to start and press down
        pydirectinput.moveTo(start_x + random_offset_start_x, start_y + random_offset_start_y)
        time.sleep(CLICK_DELAY)

        pydirectinput.mouseDown()
        time.sleep(CLICK_DELAY) 
        pydirectinput.moveTo(end_x + random_offset_end_x, end_y + random_offset_end_y, duration=.05)
        # time.sleep(CLICK_DELAY)
        pydirectinput.mouseUp()
        pydirectinput.click()
        

    def _discover_troops(self, screenshot: np.ndarray):
        """Scan board once to identify friendly unit positions."""
        logger.info(f"Discovery Phase: Scanning for {self.troop_prio}...")
        matches = self.matcher.match_whitelist(screenshot, self.troop_prio, multiple=True)
        
        self.deployed_troops = []
        for m in matches:
            logger.info(f"Discovered [{m.name}] at {m.center} with confidence {m.confidence:.2f}")
            self.deployed_troops.append({
                "name": m.name,
                "pos": m.center,
                "cooldowns": {skill_id: 0 for skill_id in SKILL_COORDS},
                "has_acted": False
            })
        if not self.deployed_troops:
            logger.info("Discovery failed: No troops from the whitelist were found on screen.")
        else:
            logger.info(f"Discovered {len(self.deployed_troops)} troops.")
        self.troops_discovered = True

    def _reset_battle_state(self):
        """Reset temporary battle variables for a new encounter."""
        logger.debug("--- Resetting battle state for new encounter ---")
        self.pending_action = None
        self.was_animating = False
        self.awaiting_turn_start = False
        self.conceded = False
        self.reroll_pending = False
        self.concede_clicked_at = None

        self.initial_moves_queue = build_move_queue(self.mission_config["initial_moves"], self.mission_config["loop"])

        for troop in self.deployed_troops:
            troop["has_acted"] = False
            for skill_id in troop["cooldowns"]:
                troop["cooldowns"][skill_id] = 0

    def _on_turn_start(self):
        """Reset troop 'has_acted' flags and decrement cooldowns."""
        logger.debug("--- New Player Turn Started ---")
        for troop in self.deployed_troops:
            troop["has_acted"] = False
            for skill_id in list(troop["cooldowns"].keys()):
                if troop["cooldowns"][skill_id] > 0:
                    troop["cooldowns"][skill_id] -= 1
                    logger.debug(f"  [{troop['name']}] Skill {skill_id} CD reduced to {troop['cooldowns'][skill_id]}")

    def shoot(self, troop_dict: Dict, enemy: MatchResult, skill_id: int, type: str = "click"):
        """Execute attack and prepare for cooldown confirmation."""
        logger.debug(f"ACT: {troop_dict['name']} (Skill {skill_id}) -> {enemy.name}")
        
        # 1. Select the troop
        self.click_coords(troop_dict["pos"], troop_dict["name"])
        time.sleep(SHORT_DELAY)

        # 2. Select the skill if it isn't the default one
        if skill_id != DEFAULT_SKILL:
            logger.debug(f"Selecting Skill {skill_id} at {SKILL_COORDS[skill_id]}")
            self.click_coords(SKILL_COORDS[skill_id], f"Skill_{skill_id}")
            time.sleep(SHORT_DELAY-0.05)

        # 3. Execute attack on target
        if type == "click":
            logger.debug(f"Executing click attack for {troop_dict['name']} Skill {skill_id} on {enemy.name}")
            self.click_match(enemy)
        elif type == "drag":
            logger.debug(f"Executing drag attack for {troop_dict['name']} Skill {skill_id} on {enemy.name}")
            self.click_and_drag(self._find_drag_start(), enemy)
        
        # 4. Mark as acted
        troop_dict["has_acted"] = True
        
        # 3. Prepare Pending Action (Confirm CD only if we see ANIMATING)
        unit_data = self.troop_data.get(troop_dict["name"], {})
        base_cd = unit_data.get("skills", {}).get(skill_id, {}).get("cooldown", 0)
        
        if base_cd > 0:
            self.pending_action = {
                "troop": troop_dict,
                "skill_id": skill_id,
                "base_cd": base_cd
            }
            logger.debug(f"  Action pending confirmation for {troop_dict['name']}")
            
        time.sleep(LONG_DELAY)

    def _find_drag_start(self) -> Tuple[int, int]:
        """Where the selected drag skill's reticle is, or CENTER if it isn't found."""
        screenshot = self.window_capture.capture()
        reticle = self.matcher.match_template(screenshot, "drag_reticle", roi=region_to_roi(screenshot, ENEMY_REGION))
        if reticle:
            return reticle.center
        self.reticle_miss_count += 1
        logger.warning(f"Drag reticle not found. Dragging from CENTER {CENTER}.")
        return CENTER

    def _skill_type(self, troop_name: str, skill_id: int) -> str:
        """How the skill picks its target ("click" or "drag"), from troops.toml."""
        return self.troop_data.get(troop_name, {}).get("skills", {}).get(skill_id, {}).get("type", "click")

    def _free_troop(self, name: str, skill_id: int) -> Optional[Dict]:
        """The first deployed troop with this name that hasn't acted and has the skill off cooldown."""
        return next((t for t in self.deployed_troops
                     if t["name"] == name and not t["has_acted"] and t["cooldowns"].get(skill_id, 0) == 0), None)

    def _run_fallback(self, screenshot: np.ndarray, pass_button: MatchResult):
        """No enemy template found: run the first fallback move with a free troop, or pass if none is free."""
        move = next((m for m in self.fallback_moves if self._free_troop(m["troop"], m["skill"])), None)
        if move is None:
            logger.info("No targets found and no fallback troop is free. Passing the turn.")
            self._pass_turn(pass_button)
            return
        self.fallback_count += 1
        logger.warning(f"No targets found. Fallback: {move['troop']} skill {move['skill']} on {move['target']}.")
        self._execute_hardcoded_move(move, screenshot)

    def _execute_hardcoded_move(self, move: Dict, screenshot: np.ndarray):
        """Executes a single move from the initial_moves_queue."""
        troop_name = move["troop"]
        skill_id = move["skill"]
        target = move["target"]
        target_type = move["type"]

        # 1. Find the troop in our deployed list
        troop = self._free_troop(troop_name, skill_id)
        
        if not troop:
            logger.warning(f"Opening Move Failed: {troop_name} already acted or not found.")
            return

        # 2. Determine target coordinates
        target_coords = None
        if target_type == "coordinate":
            target_coords = tuple(target)
        elif target_type == "template":
            # Match for the specific enemy
            match = self.matcher.match_template(screenshot, target, roi=region_to_roi(screenshot, ENEMY_REGION))
            if match:
                target_coords = match.center

        # 3. Shoot
        if target_coords:
            logger.info(f"Opener: {troop_name} using Skill {skill_id} on {target}")
            target_match = MatchResult(name=str(target), location=target_coords, confidence=1.0, size=(0,0))
            self.shoot(troop, target_match, skill_id, type=self._skill_type(troop_name, skill_id))
        else:
            logger.warning(f"Opener target {target} not found! Skipping move.")

    def _pass_turn(self, pass_button: MatchResult):
        self.click_match(pass_button)
        self.awaiting_turn_start = True
        time.sleep(SHORT_DELAY)

    def _show_next_wave(self, screenshot: np.ndarray) -> bool:
        """Click the next-wave arrow if it's showing. Returns True if clicked.

        The arrow is absent on the last wave and in battles without waves.
        """
        arrow = self._find_ui(screenshot, "wave_arrow")
        if not arrow:
            return False
        logger.info("Next-wave arrow visible. Showing the next wave.")
        self.click_match(arrow)
        time.sleep(SHORT_DELAY)
        return True

    def _find_boss(self, screenshot: np.ndarray) -> Optional[MatchResult]:
        """Look for the mission's boss, re-capturing frames since enemies animate on the deploy screen."""
        roi = region_to_roi(screenshot, ENEMY_REGION)
        for frame in range(BOSS_CHECK_FRAMES):
            if frame > 0:
                time.sleep(SHORT_DELAY)
                screenshot = self.window_capture.capture()
            boss = self.matcher.match_template(screenshot, self.boss["template"], roi=roi)
            if boss:
                return boss
        return None

    def _check_boss(self, screenshot: np.ndarray) -> bool:
        """On the deploy screen: pause if the boss should be left to the user. Returns True to hold off on Fight.

        Without the boss, flag a re-roll: the bot fights and then concedes once the battle has started.
        """
        boss = self._find_boss(screenshot)
        if not boss:
            if not self.reroll_pending:
                logger.info(f"No {self.boss['template']} on this wave. Starting the battle to concede and re-roll.")
            self.reroll_pending = True
            return False
        if self.boss["on_found"] == "fight":
            logger.info(f"Found {boss.name} (confidence {boss.confidence:.2f}). Fighting.")
            return False
        self._pause_for_user(f"Found {boss.name} (confidence {boss.confidence:.2f}). Your turn: press 'u' to resume the bot.")
        return True

    def _pause_for_user(self, message: str):
        self.paused = True
        # Resuming re-detects the current screen as a fresh state, so a new deploy screen is checked again.
        self.state = BattleState.UNKNOWN
        logger.warning(message)
        print(f"\n!! {message}")
        winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)

    def _concede(self, screenshot: np.ndarray) -> bool:
        """Concede the battle by clicking the white flag. Returns True if clicked.

        Refuses while the Fight button shows: conceding from the deploy screen leaves the mission.
        """
        match = self.matcher.match_template(screenshot, "concede")
        if not match or self._find_ui(screenshot, "fight_button"):
            logger.debug("Concede button not visible, or still on the deploy screen. Not conceding.")
            return False

        # First click opens the retreat prompt, second click confirms it
        self.click_match(match)
        time.sleep(2 * SHORT_DELAY)
        self.click_match(match)
        self.conceded = True
        self.pending_action = None
        # Restart the timer so we retry after another full timeout if the click didn't take
        self.last_run_time = time.time()
        time.sleep(2 * SHORT_DELAY)
        return True

    def _advance_reroll(self, screenshot: np.ndarray):
        """Concede the re-roll battle, then wait for its defeat screen. Concede again if it doesn't appear in time."""
        if self.concede_clicked_at is not None:
            if time.time() - self.concede_clicked_at < CONCEDE_RETRY_DELAY:
                return
            logger.warning(f"No defeat screen within {CONCEDE_RETRY_DELAY:.0f}s of conceding. Conceding again.")
            self.concede_clicked_at = None
        if self._concede(screenshot):
            self.concede_clicked_at = time.time()
            logger.info("Conceded to re-roll for the boss.")

    def step(self):
        """Main Observe-Think-Act iteration."""
        if self.paused:
            return

        try:
            screenshot = self.window_capture.capture()
            if screenshot is None: return

            # Hang/desync failsafe: concede if a run takes too long
            if time.time() - self.last_run_time > RUN_TIMEOUT and self._concede(screenshot):
                logger.warning(f"No run completed within {RUN_TIMEOUT:.0f}s. Conceded the battle.")
                self.concede_count += 1
                return

            new_state, match = self.determine_state(screenshot)

            # Turn Start Detection: fires exactly once per turn boundary, on
            # whichever signal reaches EXECUTE_MOVE first.
            #   - self.was_animating: we witnessed the ANIMATING state (normal case).
            #   - self.awaiting_turn_start: we clicked Pass ourselves while exhausted;
            #     covers the enemy-also-has-no-moves case, where the game can flip
            #     back to pass_active instantly with no ANIMATING frame to poll.
            # Checked every step (not just inside the state-change block below) so
            # a same-state poll (state reads EXECUTE_MOVE on consecutive ticks with
            # no detected change) still catches it. Both signals are cleared as
            # soon as consumed, so a turn already started this way can't double-fire
            # if the other signal also becomes true afterwards.
            if new_state == BattleState.EXECUTE_MOVE and (self.was_animating or self.awaiting_turn_start):
                self._on_turn_start()
                self.was_animating = False
                self.awaiting_turn_start = False

            # State Transition Logging
            if new_state != self.state:
                match_name = match.name if match else "None"
                roi_tag = " (ROI used)" if match and match.roi_used else ""
                logger.info(f"State: {self.state.name} -> {new_state.name} (Trigger: {match_name}{roi_tag})")

                # Reset state when a new battle is detected
                if new_state == BattleState.PRE_BATTLE:
                    self._reset_battle_state()

                # Confirm Pending Action if we enter ANIMATING
                if new_state == BattleState.ANIMATING and self.pending_action:
                    troop = self.pending_action["troop"]
                    skill_id = self.pending_action["skill_id"]
                    base_cd = self.pending_action["base_cd"]

                    troop["cooldowns"][skill_id] = base_cd
                    logger.debug(f"  CONFIRMED: {troop['name']} Skill {skill_id} CD set to {base_cd}")
                    self.pending_action = None

                self.was_animating = (new_state == BattleState.ANIMATING)
                self.state = new_state
                self.last_state_change = time.time()

            # Boss re-roll: in battle, only concede and wait for the defeat screen
            in_battle = self.state in (BattleState.EXECUTE_MOVE, BattleState.ANIMATING)
            if self.reroll_pending and in_battle:
                self._advance_reroll(screenshot)
                return

            # Execute behavior
            if self.state == BattleState.PRE_BATTLE and match:
                if self.check_waves and self._show_next_wave(screenshot):
                    return
                if self.boss and self._check_boss(screenshot):
                    return
                self.click_match(match)
                time.sleep(SHORT_DELAY)

            elif self.state == BattleState.EXECUTE_MOVE and match:

                # Discover troops if needed
                if not self.troops_discovered:
                    self._discover_troops(screenshot)
                    self._on_turn_start() # Initialize flags for Turn 1

                # Scripted openers and loop
                if self.initial_moves_queue:
                    move = self.initial_moves_queue.pop(0)
                    if "pass" in move:
                        logger.info("Scripted move: passing the turn.")
                        self._pass_turn(match)
                    else:
                        self._execute_hardcoded_move(move, screenshot)
                    return

                # Identify Enemies
                # enemies = self.matcher.match_category(screenshot, "enemies")
                enemies = self.matcher.match_whitelist(
                    screenshot,
                    self.enemy_prio,
                    multiple=True,
                    roi=region_to_roi(screenshot, ENEMY_REGION)
                )
    
                if enemies:
                    logger.debug(f"Detected Enemies: {', '.join([e.name for e in enemies])}")

                # Find first ready troop that hasn't acted (using pre-loaded priority)
                best_enemy = self._get_priority_match(enemies, self.enemy_prio)

                if best_enemy:
                    # Sort troops by pre-loaded priority list
                    def get_prio(troops):
                        try: return self.troop_prio.index(troops["name"])
                        except ValueError: return 999
                        
                    prioritized_troops = sorted(self.deployed_troops, key=get_prio)

                    for troop in prioritized_troops:
                        if not troop["has_acted"]:
                            # Check preferred skill using pre-loaded priority
                            prio_skills = self.skill_prio.get(troop["name"], [DEFAULT_SKILL])
                            skill_id = prio_skills[0]
                            
                            if troop["cooldowns"].get(skill_id, 0) == 0:
                                self.shoot(troop, best_enemy, skill_id, type=self._skill_type(troop["name"], skill_id))
                                return # Finish step to allow state to settle
                            else:
                                logger.debug(f"[{troop['name']}] Skill {skill_id} on cooldown, skipping...")
                                troop["has_acted"] = True # Skip for this turn
                    
                    # If we reach here, all troops are exhausted
                    logger.debug("All troops exhausted. Passing turn.")
                    self._pass_turn(match)
                elif self.fallback_moves:
                    self._run_fallback(screenshot, match)
                else:
                    logger.debug("No enemies found. Clicked on anti-air unit?")
                    # pick a random troop, we should click a unit without an active anti-air attack quickly
                    target = random.choice(self.deployed_troops)
                    
                    logger.debug(f"Random unit clicked: {target['name']}.")
                    # logger.info(f"UI Recovery: Clicking {target['name']} to clear target error symbols.")
                    self.click_coords(target["pos"], target["name"])

            elif self.state == BattleState.POST_BATTLE and match:
                if match.name in ["finish_ok", "sp_ok"]:
                    self.click_match(match)
                    
                    # Increment run count
                    if match.name == "finish_ok":
                        self.last_run_time = time.time()
                        if self.conceded and self.reroll_pending:
                            self.conceded = False
                            self.reroll_pending = False
                            self.concede_clicked_at = None
                            self.reroll_count += 1
                            logger.info(f"Re-roll #{self.reroll_count} done.")
                        elif self.conceded:
                            self.conceded = False
                            logger.info(f"Conceded battle closed ({self.concede_count} conceded so far).")
                        else:
                            self.run_count += 1
                            logger.info(f"Battle #{self.run_count} completed.")
                    
                    time.sleep(SHORT_DELAY)

            else:
                if self.state == BattleState.ANIMATING:
                    # logger.debug("Currently animating... waiting for state change.")
                    pass
                else:
                    logger.info("No matching template found.")
                time.sleep(SHORT_DELAY)

        except Exception as e:
            logger.error(f"Error in state machine step: {e}")
            time.sleep(1)

    def _print_summary(self):
        """Print a summary of the session gains and duration."""
        duration = time.time() - self.start_time
        hours = int(duration // 3600)
        minutes = int((duration % 3600) // 60)
        seconds = int(duration % 60)
        
        print("\n" + "=" * 60)
        print("BATTLE SUMMARY")
        print("=" * 60)
        print(f"Total Runs: {self.run_count}")
        print(f"Conceded Runs: {self.concede_count}")
        if self.boss:
            print(f"Boss Re-rolls: {self.reroll_count}")
        if self.fallback_moves:
            print(f"Fallback Attacks: {self.fallback_count}")
        print(f"Drag Reticle Misses: {self.reticle_miss_count}")
        print(f"Elapsed Time: {hours:02d}:{minutes:02d}:{seconds:02d}")
        print(f"Average Time per Run: {duration / self.run_count:.2f} seconds" if self.run_count > 0 else "Average Time per Run: N/A")
        print("-" * 60)
        
        if self.rewards_config:
            print("Total Rewards Gained:")
            for resource, amount in self.rewards_config.items():
                total = amount * self.run_count
                print(f"  • {resource.capitalize()}: {total:,}")
        else:
            print("No rewards configured for this mission.")
            
        print("=" * 60 + "\n")

    def _get_priority_match(self, matches: List[MatchResult], priority_list: List[str]) -> Optional[MatchResult]:
        for p_name in priority_list:
            for m in matches:
                if m.name == p_name: #  or m.name.startswith(p_name)
                    return m
        return None

    def run(self):
        if not self.window_capture.find_window(): return
        self.running = True
        logger.info("Battle State Machine Active. Press [ESC] to stop.")
        listener = keyboard.Listener(on_press=self.on_press)
        listener.start()
        try:
            while self.running:
                self.step()
                time.sleep(STATE_CHECK_INTERVAL)
        finally:
            self.running = False
            listener.stop()
            self._print_summary()

if __name__ == "__main__":
    load_dotenv(override=True)
    setup_logging()
    BattleStateMachine().run()
