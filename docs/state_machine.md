# State Machine (`state_machine.py`)

The bot's "brain". Each tick it takes a screenshot, decides which state the game is in from visible UI templates, and acts on that state. It keeps only the minimum internal state needed between ticks: troop positions, cooldowns, and turn flags.

The game is unpredictable: animation times vary, and attacks can dodge or crit. So the bot never assumes an outcome. It confirms each step visually and re-scans the enemies every turn rather than tracking damage.

## Main loop

`BattleStateMachine.run()` finds the game window, starts a keyboard listener, then calls `step()` every `STATE_CHECK_INTERVAL` seconds until stopped. A session summary is printed on exit.

| Key | Effect |
| :-- | :-- |
| `Esc` | Stop the bot |
| `p` / `u` | Pause / resume (resume also restarts the run timer) |

`step()` order:
1. Capture the window.
2. Run-timeout failsafe (see [Concede failsafe](#concede-failsafe)).
3. `determine_state()` → `(state, match)`.
4. Turn-start detection.
5. On a state change: log it, reset battle state on `PRE_BATTLE`, confirm a pending cooldown on `ANIMATING`.
6. Act on the current state.

Exceptions inside `step()` are logged and swallowed, followed by a 1s sleep, and the loop continues.

## State detection

`determine_state()` checks templates in priority order. Overlays come first so a dialog on top of the board is not mistaken for the board underneath.

| Order | Template | State |
| :-- | :-- | :-- |
| 1 | `finish_ok` | `POST_BATTLE` |
| 2 | `sp_ok` | `POST_BATTLE` |
| 3 | `fight_button` | `PRE_BATTLE` |
| 4 | `pass_active` | `EXECUTE_MOVE` |
| 5 | mission's `pass_button` (an inactive Pass template) | `ANIMATING` |
| – | nothing matched | `UNKNOWN` |

**ROI caching:** the first time one of these templates (or the next-wave arrow) is found by a full-screen scan, its location (plus `roi_padding`) is cached in `ui_roi_cache`. After that, only the cached region is searched for that template; there is no fallback to a full scan.

## Turns and cooldowns

- **Cooldown counting:** a skill with cooldown N becomes usable again N of your turns after it's used, which matches the game.
- **Turn start** fires once when the state reads `EXECUTE_MOVE` and either `was_animating` (an `ANIMATING` frame was seen) or `awaiting_turn_start` (the bot clicked Pass itself) is set. `_on_turn_start()` clears every troop's `has_acted` and decrements each non-zero cooldown by 1.
- **Cooldown confirmation:** `shoot()` records a `pending_action` with the skill's cooldown from `troops.toml`. The cooldown is only applied when the next state change is into `ANIMATING`, which is taken as proof the game accepted the move.

## Behaviour per state

**`PRE_BATTLE`** — if the mission sets `check_waves`, step through the waves first: while the next-wave arrow (`wave_arrow`) is visible, click it and wait `SHORT_DELAY`, one click per tick. When the arrow is gone, the last wave is showing. If the mission has a `boss`, check for it next (see [Boss hunting](#boss-hunting)). Then click the Fight button. The arrow switches waves within about half a second in-game. If clicking it ever stops working, the bot keeps clicking until the run-timeout concede. The arrow uses the ROI cache: the first check is a full-screen scan (about 0.5s in testing), later ones take about 5ms. The bot doesn't deploy troops: they're deployed manually, and the game remembers the last deployment for each new battle. Entering this state resets battle state (cooldowns, `has_acted`, opener queue, pending action, concede flag). Troop positions are kept.

**`EXECUTE_MOVE`**
1. **Troop discovery** runs on the first `EXECUTE_MOVE` of the bot session. It matches `troop_priority` templates (multiple instances allowed) and stores each unit's position. It does not run again for later battles, which relies on the deployment staying the same. If you redeploy, restart the bot. Troops that die aren't removed from the list; the bot skips the check to save processing.
2. **Openers and loop:** each battle starts with a move queue of `initial_moves` followed by `loop.moves` repeated `loop.times` times (`build_move_queue`). A `{ pass = N }` step becomes N single passes. One step is popped and executed per tick. A pass step clicks Pass and sets `awaiting_turn_start`. A move is dropped with a warning if no matching troop is free (not acted, skill off cooldown) or the target template isn't found in the enemy search region, and the next step runs on the same turn. Scripted attacks use the skill's `type` from `troops.toml`. The priority logic below runs once the queue is empty.
3. **Priority attack:** find enemies from `enemy_priority` in the enemy search region (see [Vision](vision.md#enemy-search-region)), take the highest-priority one present, then walk troops in `troop_priority` order. The first troop that hasn't acted uses the first skill in its `skill_priorities` entry. If that skill is on cooldown, the troop is marked as acted for the turn. The attack clicks or drags per the skill's `type` in `troops.toml`.
4. If every troop has acted, click Pass and set `awaiting_turn_start`.
5. If no enemies are found and the mission has a `fallback`, run the first fallback move whose troop is free (not acted, skill off cooldown); if none is free, click Pass. Each fallback attack logs a warning and counts toward the summary's fallback total. No enemies found usually means a template is missing or the enemies have moved off the expected tiles.
6. If no enemies are found and there is no `fallback`, click a random deployed troop. Selecting a troop with an anti-air attack puts a red error symbol on ground enemies, which hides them from template matching. Selecting a different troop clears the symbols.

**`POST_BATTLE`** — after each battle the game shows two OK buttons in turn (`finish_ok` and `sp_ok`), and each is clicked when it appears. `finish_ok` increments `run_count` and restarts the run timer, unless the battle was conceded.

**`ANIMATING` / `UNKNOWN`** — wait.

## Attack execution (`shoot`)

1. Click the troop's stored position.
2. If the skill isn't `DEFAULT_SKILL`, click its button from `SKILL_COORDS`.
3. Target with a click on the enemy, or a drag from the skill's reticle to the enemy. Selecting a drag skill shows a blue reticle on an enemy tile, and the drag has to start there. The tile moves forward when the front enemy row dies, so the bot takes a new screenshot and finds the reticle (`drag_reticle`) in the enemy search region. If it isn't found, the drag starts from the fixed `CENTER`, with a warning, and counts as a reticle miss in the summary. Drags use `pydirectinput`; clicks use `pyautogui`.

Clicks get a random ±5px offset.

## Concede failsafe

If no run completes within `RUN_TIMEOUT` seconds, the bot looks for the white flag (`concede` template). If the flag is visible, the bot clicks it twice (2× `SHORT_DELAY` apart) to open and confirm the retreat. The normal `POST_BATTLE` handling then clicks OK. Conceded battles count toward `concede_count` instead of `run_count`. If the flag isn't visible, the step continues normally and the check repeats next tick. `_concede()` refuses while the Fight button is visible: the flag also shows on the deployment screen, and conceding there leaves the mission.

The timer restarts on each counted `finish_ok`, after each concede, and on resume from pause.

## Boss hunting

For a mission with a `boss` table, the deployment screen (on the last wave, if `check_waves` is set) is checked for the boss template. Enemies animate there, so up to `BOSS_CHECK_FRAMES` frames, `SHORT_DELAY` apart, are checked before the boss counts as absent. The first frame is the tick's screenshot; each later frame is a new capture. The boss is searched in the enemy search region (see [Vision](vision.md#enemy-search-region)), about 0.13s per frame.

- **Found, `on_found = "pause"`:** the bot pauses, beeps, and leaves the battle to the user. It resets its state to `UNKNOWN`, so after `u` the next deployment screen is treated as new and checked again.
- **Found, `on_found = "fight"`:** the bot clicks Fight and plays the battle as usual.
- **Not found:** the bot re-rolls. It sets `reroll_pending` and clicks Fight. While `reroll_pending` is set and the state is `EXECUTE_MOVE` or `ANIMATING`, the battle logic is skipped and `_advance_reroll()` runs instead: concede, then wait for the defeat screen. If it hasn't appeared `CONCEDE_RETRY_DELAY` after the concede, the bot concedes again. The defeat screen's OK counts toward `reroll_count` and ends the re-roll, and the game returns to the deployment screen with a new roll.

## Session summary

Printed on exit: total runs, conceded runs, boss re-rolls (missions with a `boss`), fallback attacks (missions with a `fallback`), drag reticle misses, elapsed time, average time per run, and rewards (mission `rewards` × `run_count`).
