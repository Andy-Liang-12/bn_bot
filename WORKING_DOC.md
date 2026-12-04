# Working Doc

## Current state

The bot runs full farming loops: Fight → openers → priority attacks and passes → OK → repeat. Troops are deployed manually once; the game remembers the deployment for later battles. Mission configs exist for bigfoot, farm_wood, gantas_iron, sarin_coal, and tronk_stone, some with several variants.

Error recovery is the active area. The only failsafe so far is the run-timeout concede (`RUN_TIMEOUT`, currently 45s), which has been confirmed working in-game. Goals include recovering from game crashes and network disconnects.

## To investigate before fixing

- **Skill fallback (confirmed bug):** only the first skill in `skill_priorities` is used. If it's on cooldown, the troop skips its turn instead of trying the next listed skill (e.g. heavy `[1, 2]`).
- **Drag attacks outside openers:** priority attacks in `EXECUTE_MOVE` always click, ignoring the skill's `type` in `troops.toml`. Openers respect it. Probably unintended. Affects drag troops in `troop_priority`, e.g. `samurai` and `apex_mauler` in `gantas_iron`.
- **Dead troops:** troops are never re-checked, to save processing, so a dead troop is still clicked. The trade-off is being reconsidered.

## Known issues

- **ROI cache never re-scans.** Once a UI template's region is cached, `determine_state()` only searches that region. If the element moves, it stops being detected and the bot sits in `UNKNOWN`.
- **`step()` swallows all exceptions** and retries every second. For example, a closed game window logs an error every second instead of stopping the bot.
- **Drag start tile can change.** Drags start from the fixed `CENTER`, but the in-game start tile occasionally changes.

## Later

- Move `RUN_TIMEOUT` into the mission config so it can be set per mission.
- Enforce the 7-day minimum package age, probably by switching from pip to uv.
- Stuck detection: `STUCK_DETECTION_THRESHOLD`, `MAX_STATE_RETRIES`, `last_state_change`, and `find_best_match` are kept for it but not used yet. Needs design first.
- Automatic troop deployment, to remove the manual-deploy limitation.
