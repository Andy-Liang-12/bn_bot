# Configuration

## `.env` (copy from `.env.example`)

| Variable | Meaning |
| :-- | :-- |
| `MISSION_CONFIG` | Name of the file in `battle_configs/`, without `.toml`. Required. |
| `LOG_LEVEL` | Python logging level (default `INFO`) |
| `LOG_TO_CONSOLE` / `LOG_TO_FILE` / `LOG_FILE_PATH` | Log destinations |

`.env` is loaded with `override=True`, so it wins over existing environment variables.

## `config.py`

Global constants:
- Paths, window title, match-threshold bounds.
- Timing: `CLICK_DELAY` (mouse hold), `SHORT_DELAY`, `LONG_DELAY`, `STATE_CHECK_INTERVAL` (loop tick), `RUN_TIMEOUT` (concede failsafe).
- `SKILL_COORDS`: window-relative skill buttons, keyed by integer skill id. `DEFAULT_SKILL` is the skill already selected when a troop is clicked, so it needs no button click.
- `TEMPLATES`: the template registry. Each entry has a `category` and `threshold`, and optionally a `click_offset`, `color`, or `hsv_range` (see [Vision](vision.md#template-matching-templatematcher)).
- `BATTLE_CONFIGS_DIR`, `TROOP_DATA_PATH`: where the config files live.
- `CONCEDE_RETRY_DELAY`, `BOSS_CHECK_FRAMES`: boss re-roll timing (see [Boss hunting](state_machine.md#boss-hunting)).
- `ENEMY_REGION`: where enemies are searched, as `(left, top, right, bottom)` fractions of the window (see [Vision](vision.md#enemy-search-region)).

## Loading and validation (`config_loader.py`)

Mission configs and troop data are TOML, read with the standard-library `tomllib`. `load_mission_config()` and `load_troop_data()` validate each file and raise one `ConfigError` listing every problem in it. The bot logs the error and exits at startup.

A file is rejected if it:
- is missing or isn't valid TOML;
- has a key not listed below (catches typos);
- is missing a required key, or a value has the wrong type. Integers must be TOML integers: `"1"`, `1.0`, and `true` are rejected;
- names a template that isn't registered in `config.TEMPLATES` under the expected category;
- uses a skill id with no button in `SKILL_COORDS`;
- has an opener or loop move whose troop isn't in `troop_priority`. Discovery only finds `troop_priority` troops, so that move could never run.

Skill ids are integers everywhere. `skill_priorities` may list troops that aren't in `troop_priority`; those entries are unused.

Tests: `python -m unittest discover tests`.

## Mission config (`battle_configs/<name>.toml`)

| Key | Required | Meaning |
| :-- | :-- | :-- |
| `mission_name` | yes | Used in logs |
| `pass_button` | yes | Inactive-Pass `battle` template that marks `ANIMATING` for this mission (`pass_inactive_gantas` or `pass_inactive_sarin`) |
| `check_waves` | no (default `false`) | Before clicking Fight, click the next-wave arrow until the last wave is showing. Set it for multi-wave missions. |
| `boss` | no | `[boss]` table: `template` (an `enemies` template) and `on_found` (`"pause"` or `"fight"`). The bot re-rolls the mission until the boss shows on the deployment screen, then pauses for the user or fights. See [Boss hunting](state_machine.md#boss-hunting). |
| `initial_moves` | no (default `[]`) | Opener list, run once per battle. Each step is a move, `{ troop, skill, target, type }`, or a pass, `{ pass = N }` (pass N turns). `type` is `"template"` (target is an `enemies` template name) or `"coordinate"` (target is `[x, y]` integers). |
| `loop` | no | `[loop]` table: `times` (positive integer) and `moves` (non-empty list of steps in the `initial_moves` format). After the openers, `moves` runs `times` times in a row, then the priority logic takes over. |
| `fallback` | no (default `[]`) | Moves in the `initial_moves` format, `type = "coordinate"` only. Used when no `enemy_priority` template is found: see [`EXECUTE_MOVE`](state_machine.md). Being a top-level list, it goes above the first `[table]` in the file. |
| `troop_priority` | yes, non-empty | Troop templates, in the order troops act. Also the discovery whitelist. |
| `enemy_priority` | yes, non-empty | Enemy templates, in the order they're targeted |
| `skill_priorities` | yes, non-empty | `[skill_priorities]` table of `troop = [1, ...]`. Defaults to `[DEFAULT_SKILL]` for unlisted troops. |
| `rewards` | no (default `{}`) | Integer amount of each resource gained per run, for the summary |

## Troop data (`troops.toml`)

One table per troop (a registered `troops` template), one inline table per skill. TOML table keys are strings, so the loader converts the skill keys to integers.

```toml
[heavy.skills]
1 = { cooldown = 3 }
2 = { cooldown = 3, type = "drag" }
```

- `cooldown` (required, non-negative integer): turns before the skill can be used again. Skills missing here, or with a cooldown of 0, aren't tracked. A large value such as `99` stands in for "once per battle".
- `type`: how the target is selected. Defaults to `click`.
