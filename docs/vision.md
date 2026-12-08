# Vision (`window_capture.py`, `template_matcher.py`, `templates/`)

The bot's "eyes": captures the game window and finds UI elements and units by template matching.

## Window capture (`WindowCapture`)

- Finds the window titled `WINDOW_NAME` ("Battle Nations") with `pygetwindow`, and takes the first match.
- `capture()` screenshots the window region with `pyautogui` and returns a BGR `numpy` array. It raises `WindowCaptureError` if the window can't be found.
- `get_window_region()` returns `(left, top, width, height)`, which is used to convert window-relative coordinates to screen coordinates when clicking.

**Coordinate frame:** every coordinate in the project (`SKILL_COORDS`, `CENTER`, opener `coordinate` targets, match locations) is in pixels relative to the window's top-left corner, including the title bar. The game window is kept at a fixed size (1942×1256), and the hardcoded coordinates depend on it. They don't scale.

## Template matching (`TemplateMatcher`)

- Templates are loaded once, in grayscale, and cached. Screenshots are converted to grayscale before matching.
- **Color templates:** a template registered with `"color": True` is loaded and matched in BGR instead. Use it for units that mostly differ by color: the Raptor Lord is a recolored orange raptor, and its grayscale template scores about 0.905 on orange raptors against 0.97 on the boss, while in color orange raptors score at most 0.76. Color matching takes about 2.5× as long (about 0.3s full-screen, 0.13s in the enemy search region). `match_whitelist` passes color templates the BGR screenshot.
- **Shape templates:** a template registered with `"hsv_range": (low, high)` is a black-and-white shape. The screenshot is reduced to its pixels inside that HSV range, and the shape is matched against the result. Use it for a flat-colored overlay drawn over changing sprites: the drag reticle (`drag_reticle`) scores 0.75–1.00 where it shows and at most 0.19 elsewhere on the saved screenshots, in about 30ms in the enemy search region. A masked color template of the reticle scored 0.18–0.58 and took about 0.5s.
- **Masked templates:** a template PNG with transparent pixels is matched only on its opaque pixels, so the background behind a non-rectangular element (like the wave arrow) doesn't affect the score. Templates with no transparent pixels match the whole rectangle. Masked scores are undefined where the screenshot under the mask is a flat colour; those are set to 0, otherwise they hide real matches elsewhere.
- Matching uses OpenCV `TM_CCOEFF_NORMED`. A match counts if its score is ≥ the template's `threshold` in `config.TEMPLATES`.
- `MatchResult.center` is the click point: the match center plus the template's optional `click_offset`. The offset exists for sprites whose clickable tile isn't under the template.

| Method | Use |
| :-- | :-- |
| `match_template(screenshot, name, roi=None)` | Best single match, optionally limited to an `(x, y, w, h)` region |
| `match_multiple(screenshot, name)` | All instances, de-duplicated with `cv2.groupRectangles` |
| `match_whitelist(screenshot, names, multiple, roi=None)` | Match only the given names (used for troops and enemies), optionally limited to a region |
| `match_category` / `match_all_templates` | Used by the `test_matching.py` tool |
| `draw_matches` | Annotate a screenshot for debugging |

### Enemy search region

Enemies are only searched in `ENEMY_REGION`: the right 70% and top 70% of the window. On the isometric board, enemies stand above the line from the window's top-left to its bottom-right corner, and our troops below it (our front row reaches a little above). Matching time grows with the area searched, so the region halves the enemy searches: the boss check, priority targets, and scripted moves with a `template` target. `region_to_roi()` turns the fractions into an `(x, y, w, h)` ROI for the screenshot's size, and `roi` slices the tick's screenshot, so no extra capture is taken. Match locations stay in window coordinates.

An enemy is only found if its whole template lies inside the region. On the saved Gantas, Bigfoot, and Raptor Nest screenshots, every enemy is inside it with about 100px to spare on the left. An enemy outside the region is missed: no target for priority attacks, a boss that counts as absent and is re-rolled, and a scripted move skipped with a warning. Only the scripted move logs it. Troop discovery still searches the full window.

## Templates

- Path: `templates/<category>/<name>.png`. The category is one of `battle`, `troops`, `enemies`.
- A template file is only used if it's registered in `config.TEMPLATES` with its category and threshold.

**Adding a template:**
1. Run `python capture.py` and press `s` to save a window screenshot to `screenshots/`.
2. Crop the element and save it under the right category folder. For a non-rectangular element, make the background transparent. For a shape template, save the shape white on black.
3. Register it in `config.TEMPLATES`.
4. Check it with `python test_matching.py`: `t` matches all templates, `m` scans for troops and enemies, and `c` prints the cursor's window-relative coordinate. Annotated results are saved to `screenshots/`.
