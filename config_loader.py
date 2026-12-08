"""Load and validate mission configs and troop data.

Every problem in a file is collected and raised together as one ConfigError.
"""

import tomllib
from pathlib import Path
from typing import Any, Dict, List

from config import TEMPLATES, SKILL_COORDS, BATTLE_CONFIGS_DIR, TROOP_DATA_PATH

MISSION_KEYS = {"mission_name", "pass_button", "check_waves", "boss", "initial_moves", "loop", "fallback",
                "troop_priority", "enemy_priority", "skill_priorities", "rewards"}
OPENER_KEYS = {"troop", "skill", "target", "type"}
PASS_KEYS = {"pass"}
LOOP_KEYS = {"times", "moves"}
OPENER_TYPES = {"template", "coordinate"}
SKILL_KEYS = {"cooldown", "type"}
ATTACK_TYPES = {"click", "drag"}
BOSS_KEYS = {"template", "on_found"}
BOSS_ACTIONS = {"pause", "fight"}


class ConfigError(Exception):
    """A config file is missing, malformed, or has invalid values."""


def load_mission_config(name: str, configs_dir: Path = BATTLE_CONFIGS_DIR) -> Dict[str, Any]:
    path = configs_dir / f"{name}.toml"
    mission = _read_toml(path)
    _raise_if_errors(path, _mission_errors(mission))
    mission.setdefault("check_waves", False)
    mission.setdefault("boss", None)
    mission.setdefault("initial_moves", [])
    mission.setdefault("loop", None)
    mission.setdefault("fallback", [])
    mission.setdefault("rewards", {})
    return mission


def load_troop_data(path: Path = TROOP_DATA_PATH) -> Dict[str, Any]:
    troops = _read_toml(path)
    _raise_if_errors(path, _troop_data_errors(troops))
    # TOML table keys are strings; skill ids are integers everywhere else.
    for troop in troops.values():
        troop["skills"] = {int(skill_id): info for skill_id, info in troop["skills"].items()}
    return troops


def _read_toml(path: Path) -> Dict[str, Any]:
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ConfigError(f"{path}: {e}") from e


def _raise_if_errors(path: Path, errors: List[str]):
    if errors:
        raise ConfigError(f"{path} is invalid:\n  " + "\n  ".join(errors))


def _is_int(value: Any) -> bool:
    # bool is a subclass of int in Python, but `true` is not a valid skill id or amount.
    return isinstance(value, int) and not isinstance(value, bool)


def _template_errors(where: str, name: Any, category: str) -> List[str]:
    if not isinstance(name, str):
        return [f"{where} must be a template name (string), got {name!r}"]
    if TEMPLATES.get(name, {}).get("category") != category:
        return [f"{where}: '{name}' is not a registered '{category}' template in config.TEMPLATES"]
    return []


def _template_list_errors(where: str, names: Any, category: str) -> List[str]:
    if not isinstance(names, list) or not names:
        return [f"{where} must be a non-empty list of template names"]
    errors = []
    for i, name in enumerate(names):
        errors += _template_errors(f"{where}[{i}]", name, category)
    return errors


def _skill_errors(where: str, skill: Any) -> List[str]:
    if not _is_int(skill):
        return [f"{where} must be an integer skill id, got {skill!r}"]
    if skill not in SKILL_COORDS:
        return [f"{where}: skill {skill} has no button in config.SKILL_COORDS"]
    return []


def _unknown_key_errors(where: str, table: Dict[str, Any], allowed: set) -> List[str]:
    return [f"{where}: unknown key '{key}'" for key in table if key not in allowed]


def _mission_errors(mission: Dict[str, Any]) -> List[str]:
    errors = _unknown_key_errors("mission", mission, MISSION_KEYS)

    if not isinstance(mission.get("mission_name"), str):
        errors.append("mission_name must be a string")
    if not isinstance(mission.get("check_waves", False), bool):
        errors.append(f"check_waves must be true or false, got {mission['check_waves']!r}")
    if "boss" in mission:
        errors += _boss_errors(mission["boss"])
    errors += _template_errors("pass_button", mission.get("pass_button"), "battle")
    errors += _template_list_errors("troop_priority", mission.get("troop_priority"), "troops")
    errors += _template_list_errors("enemy_priority", mission.get("enemy_priority"), "enemies")

    skill_priorities = mission.get("skill_priorities")
    if not isinstance(skill_priorities, dict) or not skill_priorities:
        errors.append("skill_priorities must be a non-empty table")
    else:
        for troop, skills in skill_priorities.items():
            where = f"skill_priorities.{troop}"
            errors += _template_errors(where, troop, "troops")
            if not isinstance(skills, list) or not skills:
                errors.append(f"{where} must be a non-empty list of skill ids")
                continue
            for i, skill in enumerate(skills):
                errors += _skill_errors(f"{where}[{i}]", skill)

    troop_priority = mission.get("troop_priority") or []
    openers = mission.get("initial_moves", [])
    if not isinstance(openers, list):
        errors.append("initial_moves must be a list")
    else:
        errors += _move_list_errors("initial_moves", openers, troop_priority)
    if "loop" in mission:
        errors += _loop_errors(mission["loop"], troop_priority)
    if "fallback" in mission:
        errors += _fallback_errors(mission["fallback"], troop_priority)

    rewards = mission.get("rewards", {})
    if not isinstance(rewards, dict):
        errors.append("rewards must be a table")
    else:
        errors += [f"rewards.{resource} must be an integer, got {amount!r}"
                   for resource, amount in rewards.items() if not _is_int(amount)]
    return errors


def _boss_errors(boss: Any) -> List[str]:
    if not isinstance(boss, dict):
        return ["boss must be a table"]
    errors = _unknown_key_errors("boss", boss, BOSS_KEYS)
    errors += [f"boss: missing '{key}'" for key in BOSS_KEYS if key not in boss]
    if "template" in boss:
        errors += _template_errors("boss.template", boss["template"], "enemies")
    if "on_found" in boss and boss["on_found"] not in BOSS_ACTIONS:
        errors.append(f"boss.on_found must be one of {sorted(BOSS_ACTIONS)}, got {boss['on_found']!r}")
    return errors


def _loop_errors(loop: Any, troop_priority: List[str]) -> List[str]:
    if not isinstance(loop, dict):
        return ["loop must be a table"]
    errors = _unknown_key_errors("loop", loop, LOOP_KEYS)
    errors += [f"loop: missing '{key}'" for key in LOOP_KEYS if key not in loop]
    if "times" in loop and not (_is_int(loop["times"]) and loop["times"] >= 1):
        errors.append(f"loop.times must be a positive integer, got {loop['times']!r}")
    if "moves" in loop:
        if not isinstance(loop["moves"], list) or not loop["moves"]:
            errors.append("loop.moves must be a non-empty list")
        else:
            errors += _move_list_errors("loop.moves", loop["moves"], troop_priority)
    return errors


def _fallback_errors(fallback: Any, troop_priority: List[str]) -> List[str]:
    if not isinstance(fallback, list) or not fallback:
        return ["fallback must be a non-empty list of moves"]
    errors = []
    for i, move in enumerate(fallback):
        where = f"fallback[{i}]"
        # Fallback runs when no enemy template is found, so a template target would not be found either.
        if isinstance(move, dict) and move.get("type") != "coordinate":
            errors.append(f"{where}.type must be 'coordinate', got {move.get('type')!r}")
            continue
        errors += _opener_errors(where, move, troop_priority)
    return errors


def _move_list_errors(where: str, moves: List[Any], troop_priority: List[str]) -> List[str]:
    errors = []
    for i, move in enumerate(moves):
        errors += _opener_errors(f"{where}[{i}]", move, troop_priority)
    return errors


def _pass_errors(where: str, step: Dict[str, Any]) -> List[str]:
    errors = _unknown_key_errors(where, step, PASS_KEYS)
    turns = step["pass"]
    if not (_is_int(turns) and turns >= 1):
        errors.append(f"{where}.pass must be a positive integer (turns to pass), got {turns!r}")
    return errors


def _opener_errors(where: str, move: Any, troop_priority: List[str]) -> List[str]:
    if not isinstance(move, dict):
        return [f"{where} must be a table"]
    if "pass" in move:
        return _pass_errors(where, move)
    errors = _unknown_key_errors(where, move, OPENER_KEYS)
    errors += [f"{where}: missing '{key}'" for key in OPENER_KEYS if key not in move]
    if errors:
        return errors

    # Troop discovery only finds troop_priority troops, so any other opener troop is never found.
    if move["troop"] not in troop_priority:
        errors.append(f"{where}.troop: '{move['troop']}' is not in troop_priority")
    errors += _skill_errors(f"{where}.skill", move["skill"])

    target = move["target"]
    if move["type"] == "template":
        errors += _template_errors(f"{where}.target", target, "enemies")
    elif move["type"] == "coordinate":
        if not (isinstance(target, list) and len(target) == 2 and all(_is_int(v) for v in target)):
            errors.append(f"{where}.target must be [x, y] integers for a coordinate move, got {target!r}")
    else:
        errors.append(f"{where}.type must be one of {sorted(OPENER_TYPES)}, got {move['type']!r}")
    return errors


def _troop_data_errors(troops: Dict[str, Any]) -> List[str]:
    errors = []
    for troop, data in troops.items():
        errors += _template_errors(f"troop '{troop}'", troop, "troops")
        if not isinstance(data, dict) or not isinstance(data.get("skills"), dict):
            errors.append(f"{troop} must have a [{troop}.skills] table")
            continue
        errors += _unknown_key_errors(troop, data, {"skills"})
        for skill_id, info in data["skills"].items():
            where = f"{troop}.skills.{skill_id}"
            if not skill_id.isdigit() or int(skill_id) not in SKILL_COORDS:
                errors.append(f"{where}: skill id must be one of {sorted(SKILL_COORDS)}")
            if not isinstance(info, dict):
                errors.append(f"{where} must be a table")
                continue
            errors += _unknown_key_errors(where, info, SKILL_KEYS)
            cooldown = info.get("cooldown")
            if not _is_int(cooldown) or cooldown < 0:
                errors.append(f"{where}.cooldown must be a non-negative integer, got {cooldown!r}")
            if info.get("type", "click") not in ATTACK_TYPES:
                errors.append(f"{where}.type must be one of {sorted(ATTACK_TYPES)}, got {info['type']!r}")
    return errors
