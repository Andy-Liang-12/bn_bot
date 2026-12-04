# Configuration

## `.env` (copy from `.env.example`)

| Variable | Meaning |
| :-- | :-- |
| `MISSION_CONFIG` | Name of the file in `battle_configs/`, without `.json`. Required. |
| `LOG_LEVEL` | Python logging level (default `INFO`) |
| `LOG_TO_CONSOLE` / `LOG_TO_FILE` / `LOG_FILE_PATH` | Log destinations |

`.env` is loaded with `override=True`, so it wins over existing environment variables.

## `config.py`

Global constants:
- Paths, window title, match-threshold bounds.
- Timing: `CLICK_DELAY` (mouse hold), `SHORT_DELAY`, `LONG_DELAY`, `STATE_CHECK_INTERVAL` (loop tick), `RUN_TIMEOUT` (concede failsafe).
- `SKILL_COORDS`: window-relative skill buttons.
- `TEMPLATES`: the template registry. Each entry has a `category` and `threshold`, and optionally a `click_offset`.

## Mission config (`battle_configs/<name>.json`)

| Key | Meaning |
| :-- | :-- |
| `mission_name` | Used in logs |
| `pass_button` | Inactive-Pass template that marks `ANIMATING` for this mission (`pass_inactive_gantas` or `pass_inactive_sarin`) |
| `initial_moves` | Opener list: `{troop, skill, target, type}`. `type` is `"template"` (target is a template name) or `"coordinate"` (target is `[x, y]`). |
| `troop_priority` | Troop templates, in the order troops act. Also the discovery whitelist. |
| `enemy_priority` | Enemy templates, in the order they're targeted |
| `skill_priorities` | `{troop: [skill, ...]}`. Defaults to `["1"]` for unlisted troops. |
| `rewards` | Resources gained per run, for the summary |

The bot exits at startup if the config, `pass_button`, or any priority list is missing.

## Troop data (`troops.json`)

`{troop: {"skills": {"<id>": {"cooldown": N, "type": "click" | "drag"}}}}`

- `cooldown`: turns before the skill can be used again. Skills missing here, or with a cooldown of 0, aren't tracked. A large value such as `99` stands in for "once per battle".
- `type`: how the target is selected. Defaults to `click`.
