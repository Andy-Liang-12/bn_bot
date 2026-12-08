# Working Doc

## Current state

The bot runs full farming loops: Fight → openers → priority attacks and passes → OK → repeat. Troops are deployed manually once; the game remembers the deployment for later battles. Mission configs exist for bigfoot, farm_wood, gantas_iron, raptor_nest, sarin_coal, and tronk_stone, some with several variants. Configs are TOML and are validated at startup (`config_loader.py`); an invalid config stops the bot with a list of every problem.

Error recovery is ongoing. The only failsafe so far is the run-timeout concede (`RUN_TIMEOUT`), which has been confirmed working in-game. It is set to 9999s for now, which effectively turns it off. Goals include recovering from game crashes and network disconnects.

## Next

1. **Wave detection before Fight** (multi-wave missions such as raptor_nest). Done: for missions with `check_waves = true`, the bot clicks the next-wave arrow (masked `wave_arrow` template) in `PRE_BATTLE` until it disappears, then clicks Fight; tested in-game on raptor_nest.
   - Observed: later waves arrive mid-battle with no new Fight screen. A "Wave N of 3" banner shows briefly at the top.
2. **Boss hunting** (raptor_nest, `[boss]` table). On the last wave the bot looks for the boss (color template `raptor_lord`). Found: pause for the user (or fight, per `on_found`). Missing: click Fight, concede in battle, OK, re-roll. Conceding is blocked while the Fight button shows, because conceding from the deployment screen leaves the mission.
   - Tested: the pause on a live boss screen; the template on 22 boss frames (animation, two rolls, selected) and 100 normal frames; the Fight → concede → OK re-roll sequence via a scratch script, about 8s per roll, with the boss in roughly 2 of 41 rolls.
   - Not tested in-game: the bot's own re-roll loop, and resuming with `u` after a boss pause.
   - Unverified: whether 2 frames `SHORT_DELAY` apart still catch the animating boss, and whether the 0.12s wait after a wave-arrow click lets the boss check run before the last wave has finished appearing (a missed boss is conceded silently).
   - Observed: a concede clicked right as the battle starts sometimes doesn't register. raptor_nest rolls have 2 or 3 waves.
   - In a re-roll battle the bot only concedes and waits for the defeat screen, conceding again if it hasn't appeared within `CONCEDE_RETRY_DELAY` (2s, a guess to tune from logs). Unit-tested; not tested in-game.
   - Unverified: if only the first concede click registers, the retreat prompt stays open. If the prompt hides the Pass button, the state reads `UNKNOWN` and no retry happens. A template for the prompt would let the bot see this step.
3. **Phase-change timeout.** Replace the run timeout as the hang failsafe with a timeout on how long the bot goes without an attack or a state change, so long battles aren't conceded but a stuck one still is.
4. **raptor_nest can't finish a battle on its own yet.** Its `enemy_priority` has no raptor templates, so after the openers the bot finds no targets and waits.
5. **Enemy search region.** Done: the boss check, priority-target search, and scripted `template` targets only look at `ENEMY_REGION` (right 70%, top 70% of the window), about 2× faster. Unit-tested; no enemy match lost on the saved screenshots. Not tested in-game.
   - Unverified: whether the region still covers the enemies at another window size or shape. All saved screenshots are 1942×1256.
6. **Fallback moves.** Done: a mission's `fallback` list of coordinate moves runs when no `enemy_priority` template is found, then the bot passes once no fallback troop is free. Unit-tested; not tested in-game.
   - A single tick with no matches triggers it, so a frame where enemies are briefly unmatchable (hit animations, anti-air error symbols) gets a fallback attack at a fixed tile.
7. **Drag attacks after the front row dies.** With the front enemy row wiped out, the remaining rows move forward, and the drag reticle (the tile drag attacks start from) moves with them. Done: after selecting a drag skill, the bot takes one more screenshot, finds the reticle (`drag_reticle` shape template), and drags from it; if it isn't found, it drags from `CENTER` and logs a warning. Priority attacks now use the skill's `type` too, so drag skills drag. Unit-tested on 2 saved reticles (Raptor Nest, Bigfoot); not tested in-game.
   - Unverified: whether the reticle is already drawn when the bot captures, 0.07–0.12s after selecting the skill. A miss shows as a warning and in the summary's reticle-miss count.
   - Unverified: whether priority attacks with drag skills worked by clicking before. They now drag.
8. **Scripted pass and loop.** Done: `{ pass = N }` steps in `initial_moves`, and a `[loop]` table (`times`, `moves`) that runs after the openers, then hands over to priority targeting. Unit-tested; not tested in-game.
   - Unverified: a step runs on the first tick that reads `EXECUTE_MOVE`. If the game still shows the active Pass button just after an attack or a Pass click, the next step could run before the turn has ended. Openers have the same exposure and work in-game.

## To investigate before fixing

- **Skill fallback (confirmed bug):** only the first skill in `skill_priorities` is used. If it's on cooldown, the troop skips its turn instead of trying the next listed skill (e.g. heavy `[1, 2]`).
- **Dead troops:** troops are never re-checked, to save processing, so a dead troop is still clicked. The trade-off is being reconsidered.

## Known issues

- **ROI cache never re-scans.** Once a UI template's region is cached, `determine_state()` only searches that region. If the element moves, it stops being detected and the bot sits in `UNKNOWN`.
- **`step()` swallows all exceptions** and retries every second. For example, a closed game window logs an error every second instead of stopping the bot.
- **The game window must stay in front and uncovered.** Screenshots copy the screen area where the window sits, and clicks go to whatever is on top there, so a covering window gets both the screenshots and the clicks. Nothing checks which window is in front.

## Later

- Enforce the 7-day minimum package age, probably by switching from pip to uv.
- Stuck detection: `STUCK_DETECTION_THRESHOLD`, `MAX_STATE_RETRIES`, `last_state_change`, and `find_best_match` are kept for it but not used yet. Needs design first.
- Automatic troop deployment, to remove the manual-deploy limitation.
- **Running without focus.** Tested in-game: Windows `PrintWindow` captures the game correctly while it is covered, but mouse messages posted or sent to the game window (`WM_LBUTTONDOWN`/`UP`) are ignored, even with the game focused, because the game (Unity) uses the real cursor position. The workable option is a brief takeover per click: remember the active window and cursor, bring the game to the front (`SetForegroundWindow` only works reliably after `AttachThreadInput` to the foreground window's thread), click with `SendInput`, then restore both. Fully hands-off use would need the game in a separate session such as a VM.
