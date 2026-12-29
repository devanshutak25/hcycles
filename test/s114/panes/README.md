# Nested Material Browser regression

Run `restore.py` at UI startup in a fresh Houdini 22.0.508 process using the default Build desktop. The fixture changes pane state and leaves the disposable session for its supervisor to close. Never run it in an artist session.

From the external test workspace, use the serialized S114 launcher.

    python -B test/heavy_lock.py run s114-panes -- python -B test/s114/panes/launch.py

To use another supervisor, set `S86_OUT` to a new run directory and `S114_PAUSE_FILE` to the shared pause flag path. Record the Houdini process ID in `pid.txt` under that directory before the startup script runs. Place the private Cycles package at `install/houdini`, use `prefs/houdini22.0` for Houdini preferences and load the worktree version of `cycles_tools.py` from `overlay/python3.13libs` first. Keep Python assertions enabled. Execute the fixture from `scripts/python/uiready.py` and stop only the supervised process after completion or timeout.

Require both `PASS` and `finished` in `result.txt`. The fixture calls the menu and shelf dispatcher directly. It checks a collapsed ancestor, a collapsed leaf, both together, whole-pane maximization, an inactive browser with a collapsed sibling and repeated activation. It verifies tab and widget identity, search text, visibility, tab count and split layout.
