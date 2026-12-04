# Open Questions

Things I couldn't work out from the code. Answer inline under each question and the docs and code will be updated to match.

1. **Error policy (deferred).** When something goes wrong inside a tick, the bot logs the error, waits 1s, and tries again, indefinitely. For example, if the game window is closed, it prints an error every second instead of stopping. Should errors the bot can't recover from stop it instead?
   - Answer:

2. **Docs layout (deferred).** Part-specific docs are in `docs/` (`state_machine.md`, `vision.md`, `configuration.md`) because the code is a flat folder. Revisit later.
   - Answer:
