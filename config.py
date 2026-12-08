"""Configuration settings for Battle Nations automation."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
TEMPLATES_DIR = PROJECT_ROOT / "templates"
SCREENSHOTS_DIR = PROJECT_ROOT / "screenshots"
LOGS_DIR = PROJECT_ROOT / "logs"
BATTLE_CONFIGS_DIR = PROJECT_ROOT / "battle_configs"
TROOP_DATA_PATH = PROJECT_ROOT / "troops.toml"

WINDOW_NAME = "Battle Nations"

DEFAULT_MATCH_THRESHOLD = 0.8
MIN_MATCH_THRESHOLD = 0.6
MAX_MATCH_THRESHOLD = 0.95

SCREENSHOT_FORMAT = "png"
TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"

CLICK_DELAY = 0.07 # Time (s) to hold mouse down for a click
SHORT_DELAY = 0.12
LONG_DELAY = 0.8
STATE_CHECK_INTERVAL = 0.15
MAX_STATE_RETRIES = 10
STUCK_DETECTION_THRESHOLD = 20.0
RUN_TIMEOUT = 9999.0 # Max time (s) between completed runs before conceding the battle
CONCEDE_RETRY_DELAY = 2.0 # Wait (s) for the defeat screen after a re-roll concede before conceding again
BOSS_CHECK_FRAMES = 2 # Frames checked for the boss, SHORT_DELAY apart, before deciding it's absent
ENEMY_REGION = (0.30, 0.0, 1.0, 0.70) # Where enemies are searched: (left, top, right, bottom) as fractions of the window

# Hardcoded coordinates for skill buttons at the bottom of the screen
SKILL_COORDS = {
    1: (477, 1175), # Optional: usually default, but can be used for explicit selection
    2: (640, 1175),
    3: (797, 1175)
}
DEFAULT_SKILL = 1 # Selected when a troop is clicked, so it needs no skill-button click

TEMPLATES = {
    # Battle setup and flow
    "fight_button": {"category": "battle", "threshold": 0.92},
    "finish_ok": {"category": "battle", "threshold": 0.85},
    "concede": {"category": "battle", "threshold": 0.90},
    # no reason to search for victory, assume defeat is impossible
    # "victory": {"category": "battle", "threshold": 0.85},
    # "defeat": {"category": "battle", "threshold": 0.85},
    "sp_ok": {"category": "battle", "threshold": 0.92},
    # "opp_tile": {"category": "battle", "threshold": 0.92},
    "pass_active": {"category": "battle", "threshold": 0.92},
    "pass_inactive_gantas": {"category": "battle", "threshold": 0.95},
    "pass_inactive_sarin": {"category": "battle", "threshold": 0.95},
    "wave_arrow": {"category": "battle", "threshold": 0.90},
    # Binary shape of the drag-skill target reticle, matched against the screenshot's pixels in this HSV range
    "drag_reticle": {"category": "battle", "threshold": 0.50, "hsv_range": ((100, 190, 180), (112, 255, 255))},

    # Troops
    "heavy": {"category": "troops", "threshold": 0.90, "click_offset": (0, 10)},
    "soldier": {"category": "troops", "threshold": 0.88},
    "tk": {"category": "troops", "threshold": 0.88},
    "heavy_tank": {"category": "troops", "threshold": 0.90},
    "wimp": {"category": "troops", "threshold": 0.95},
    "field_agent": {"category": "troops", "threshold": 0.85},
    "umg": {"category": "troops", "threshold": 0.85},
    "mauler": {"category": "troops", "threshold": 0.90},
    "thresher": {"category": "troops", "threshold": 0.88},
    "nomad": {"category": "troops", "threshold": 0.90},
    "drill": {"category": "troops", "threshold": 0.90},
    "young_bigfoot": {"category": "troops", "threshold": 0.85},
    "pelican": {"category": "troops", "threshold": 0.80},
    "apex_mauler": {"category": "troops", "threshold": 0.88},
    "samurai": {"category": "troops", "threshold": 0.88},

    # Enemies
    "mammoth": {"category": "enemies", "threshold": 0.85},
    "wild_boar": {"category": "enemies", "threshold": 0.85},
    "dustwalker1": {"category": "enemies", "threshold": 0.85},
    "firebreather": {"category": "enemies", "threshold": 0.85},
    "raider_warrior": {"category": "enemies", "threshold": 0.85},
    "boom_boom": {"category": "enemies", "threshold": 0.85},
    "raider_canoneer": {"category": "enemies", "threshold": 0.85},
    "raider_skirmisher": {"category": "enemies", "threshold": 0.90},
    "sw_warrior": {"category": "enemies", "threshold": 0.85, "click_offset": (0, 20)},
    "sw_striker": {"category": "enemies", "threshold": 0.85, "click_offset": (-30, 120)},
    "raptor_lord": {"category": "enemies", "threshold": 0.92, "color": True},
    "prim_raptor": {"category": "enemies", "threshold": 0.92, "color": True},
}


def get_template_path(name: str) -> Path:
    """Get the file path for a template."""
    if name not in TEMPLATES:
        raise KeyError(f"Unknown template: {name}")
    category = TEMPLATES[name]["category"]
    return TEMPLATES_DIR / category / f"{name}.{SCREENSHOT_FORMAT}"


def get_template_threshold(name: str) -> float:
    """Get the matching threshold for a template."""
    if name not in TEMPLATES:
        raise KeyError(f"Unknown template: {name}")
    return TEMPLATES[name]["threshold"]


def is_template_color(name: str) -> bool:
    """Whether a template is matched in color (for units told apart by color) instead of grayscale."""
    return TEMPLATES.get(name, {}).get("color", False)


def get_template_hsv_range(name: str):
    """The (low, high) HSV bounds a shape template is matched within, or None for an image template."""
    return TEMPLATES.get(name, {}).get("hsv_range")


def get_template_offset(name: str) -> tuple[int, int]:
    """Get the manual click offset for a template."""
    if name not in TEMPLATES:
        return (0, 0)
    return tuple(TEMPLATES[name].get("click_offset", (0, 0)))
