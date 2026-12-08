**Current WIP / what's left lives in `WORKING_DOC.md`.** This file is the *why*; that one is the
transient status map.

Coding Etiquette guidelines lives in CODING_ETIQUETTE.md. Read this when beginning a new session.

## Documentation Guidelines
**Keep documentation current. Update Working_Doc.md and any other relevant docs in the same change. Also update the working doc with current plans."**

"Significant" = alters an feature/behavior, changes what counts as success/failure, changes architecture, or resolves/adds an issue.

Do not use project memory. Anything that needs to be remembered should go into documentation.

Avoid using the words "always" and "never" without a high degree of confidence. 
Avoid saying "X, not Y" unless there is an important, useful, and defensible reason you are mentioning Y.
Prioritize concision and clarity. Avoid repetition. 

**Prefer to keep comments and explanations concise. Avoid putting historical references in Working_Doc.md or in code comments unless absolutely necessary. No code history lessons unless they serve a real, justifiable purpose.**

Tests go in their own folder

CLAUDE.md and WORKING_DOC.md should contain the rough architecture of the project and brief, higher level overviews of each part of the project. Think of each part as a relatively large, mostly separateable and abstractable section of the project. On a car, everything works together, but the engine, wheels, and safety system have their own detailed sections in the manual. Similar to how a driver only needs to know that the engine converts gas into energy, that the wheels turn to move the car, and that airbags and seatbelts exist, CLAUDE.md should briefly explain what one part of the project does, then point towards a part-specific README.md that details its behavior and implementation details.

# Design Philosophy and Important Guidelines

**Track what is silently wrong.**

When you disagree strongly with the user, push back on their ideas. Avoid sycophancy. 

**NEVER write something that is untrue into documentation. Do not invent a reason for doing something, or not doing something, if you don't know the reason.**

Package installs are limited to releases at least 7 days old. When setting up or adding to a project's dependencies (pip, uv, npm, pnpm, etc.), enforce this in the project's own package-manager config and don't loosen or bypass it. If the tool can't enforce it or you don't know the right way to set a minimum release age, say so rather than working around it.

## Working on a feature

1. **Plan it** — say what changes and where, first.
2. **Reuse before you build.** When the new feature resembles an existing one in design,
   structure, or behaviour, look *first* for code you can reuse or extend rather than writing
   parallel machinery. Check how the closest existing feature is modelled and copy its shape
   If nothing fits, say so, then move onto the next step.
3. **Look for a better alternative.** If a design needs a page of comments or a workaround
   to hold together, it's probably wrong.
4. **Ask what could go wrong** — edge cases, preconditions, and the failure modes the
   change *introduces*. Write them down before implementing; a named failure mode is one
   you can decide about, an unnamed one is a bug. (Steps 3–4 get skipped and cost the most.)
5. **Revise, then implement.** Update this file in the same change.
6. **Test on observed results, not predicted.** Cover plausible cases, not every
   permutation. A regression test must *discriminate* — prove it fails on the old code.
   Testing is a design input: a failure mode it surfaces goes back to step 4.
7. **Report** Summarise what changed, what was verified, anything you might be unsure on, and what was left undone.

**Nothing is frozen.** Plans, schemas, and existing code are all fair game when a better
approach appears — a design decision, *especially a placeholder one*, is a current best guess,
not a contract. Prefer changing a past choice to building a workaround around it (the simplest
fix may be to change the architecture, a function, or a model, not to add machinery). Update this doc when you do.

**If a test case is fighting you,** ask whether it's plausible. If not, drop it. If it is
and needs a convoluted workaround, **stop and report** instead of building it.

**Before asking about uncommitted changes or working-tree state, run `git status` (and `git log`)
first.** Don't ask the user what's committed or what's in the tree — check, then act or ask a
question that already accounts for the real state.

## When asked for a commit message

Two parts: 
(1) a short bulleted list of the important changes a reviewer needs. Use asterisks (*) as bullets. Skip mechanical churn unless it is the change, and flag behaviour/schema changes explicitly.
(2) the message in a copyable block and call out breaking changes (a renamed key or newly required flag silently breaks configs).

**Check `git status` first** so the message matches the actual changes. **Never
mention documentation changes** (this file, `WORKING_DOC.md`, `*/README.md`, code comments).
keeping docs current is expected, not a reviewable change. 
**Don't tell the user what to `git add`, stage, or commit**
**Never commit for the user; only write the message.**
Only use line breaks between list items or paragraphs. Do not hard-wrap the body at 72 characters.
Do not add coauthored by claude to the commit message

## Reporting bugs

(1) What it is, (2) impact and trigger, (3) location (files/methods/lines), (4) proposed
fix. Full structure for the top three, abbreviated after. **Verify before reporting** —
proposed fixes have been wrong until probed (one would have introduced a silent failure).

## Comments in code

Comments explain **the code**; rationale lives here. A 1–2 line note on a choice is fine, a
paragraph is not. Never narrate a deleted design in a comment. If
something needs a page to explain, question the design first.

## Coding etiquette

See CODING_ETIQUETTE.md. Always read the coding etiquette doc when starting a new session.

## Current state of the project

Current state of the project is in Working_Doc.md.

## CLAUDE.md guidelines
CLAUDE.md should contain a brief overview of the project, its current state, and a rough architecture/filestructure of the project.
You do not need to list every detail or file in CLAUDE.md, but this document should a high-level overview of each part of the project.

Detailed explanations on specific sections of the project should go in a section-specific README, which CLAUDE points to.

# Project: Battle Nations auto-battler

Farms resources in Battle Nations (a turn-based battle game on an isometric grid) by repeating a mission. Every tick the bot screenshots the game window, works out the game state from visible UI, and acts. It re-observes the board each turn rather than tracking damage itself.

## Running

Use the venv in `bn_venv/` (Windows). Copy `.env.example` to `.env` and set `MISSION_CONFIG`.

| Command | Purpose |
| :-- | :-- |
| `python state_machine.py` | Run the bot (`Esc` stop, `p` pause, `u` resume) |
| `python capture.py` | Save window screenshots for cropping templates (`s`) |
| `python test_matching.py` | Check template matches on the live window |
| `python -m unittest discover tests` | Run the automated tests |

Automated tests live in `tests/` and use the standard-library `unittest`. So far they cover config loading, masked template matching, the enemy search region, boss re-roll decisions, the scripted move queue, fallback moves, and drag reticle detection; image fixtures are in `tests/fixtures/`. `test_matching.py` is a manual tool.

## Architecture

| Part | Files | What it does | Details |
| :-- | :-- | :-- | :-- |
| State machine | `state_machine.py` | Decides state from templates, runs openers and priority attacks, passes turns, tracks cooldowns, counts runs, concedes stuck battles | [docs/state_machine.md](docs/state_machine.md) |
| Vision | `window_capture.py`, `template_matcher.py`, `templates/` | Captures the window and finds UI and units by template matching (grayscale, color, or color-keyed shape) | [docs/vision.md](docs/vision.md) |
| Configuration | `config.py`, `config_loader.py`, `battle_configs/`, `troops.toml`, `.env` | Global constants and template registry; validated loading of per-mission priorities and openers and per-unit cooldowns and attack types | [docs/configuration.md](docs/configuration.md) |
| Dev tools | `capture.py`, `test_matching.py` | Screenshot capture and template-match debugging | [docs/vision.md](docs/vision.md) |

Coordinates are window-relative pixels, including the title bar.

Unresolved questions about intent and behaviour are in `open_questions.md`.
