# SPDX-License-Identifier: Apache-2.0
"""Exercise nested panel restoration in a disposable Houdini Build desktop."""
import json
import os
from pathlib import Path
import traceback

import hou
from PySide6 import QtCore

out = Path(os.environ["S86_OUT"]).resolve(strict=True)
pause = Path(os.environ["S114_PAUSE_FILE"])
if not __debug__ or int((out / "pid.txt").read_text()) != os.getpid():
    raise RuntimeError("This test requires assertions and its own supervised Houdini process.")


def log(*args):
    with (out / "result.txt").open("a", encoding="utf8") as stream:
        print(*args, file=stream)


def steps():
    if not hou.isUIAvailable() or not hou.hipFile.isNewFile() or hou.hipFile.hasUnsavedChanges():
        raise RuntimeError("Expected a new, unmodified GUI session.")
    desktop = hou.ui.curDesktop()
    if desktop.name() != "Build" or any(hou.node(path).children() for path in ("/obj", "/stage", "/mat", "/out")):
        raise RuntimeError("Expected an empty Build desktop.")
    install = Path(hou.getenv("CYCLES_ROOT")).resolve(strict=True)
    prefs = Path(hou.getenv("HOUDINI_USER_PREF_DIR")).resolve(strict=True)
    log(hou.applicationVersion(), desktop.name(), install, prefs)
    if install != out / "install/houdini" or prefs != out / "prefs/houdini22.0":
        raise RuntimeError("Expected a private installation and preferences under the run directory.")
    import cycles_tools
    assert Path(cycles_tools.__file__).resolve() == out / "overlay/python3.13libs/cycles_tools.py"
    parm = desktop.paneTabOfType(hou.paneTabType.Parm)
    leaf = parm.pane()
    viewer = desktop.paneTabOfType(hou.paneTabType.SceneViewer).pane()
    parent = leaf.getSplitParent()
    root = parent.getSplitParent()
    other = root.getSplitChild(0)
    sibling = parent.getSplitChild(1)
    assert parent.isSplit() and root.isSplit() and other.isSplit()
    assert other.id() != parent.id() and leaf.id() != sibling.id()
    assert not viewer.isSplit()
    tab = leaf.createTab(hou.paneTabType.PythonPanel, python_panel_interface="cycles_browser")
    yield 650
    widget = tab.activeInterfaceRootWidget()
    assert widget.isVisible()
    query = "copper s114"
    widget.search.setText(query)

    def layout():
        def branch(pane):
            return [pane.id(), pane.isSplitMinimized(), pane.isSplitMaximized(), pane.getSplitFraction()]
        return {name: branch(p) for name, p in (
            ("leaf", leaf), ("sibling", sibling), ("parent", parent), ("other", other),
            ("viewer", viewer), ("root", root))}

    def check(stage, visible):
        matches = []
        for t in (*hou.ui.paneTabs(), *desktop.paneTabs()):
            if t.type() == hou.paneTabType.PythonPanel and t.activeInterface() and (
                    t.activeInterface().name() == "cycles_browser" and t not in matches):
                matches.append(t)
        # Houdini 22.0.508 can crash on isMaximized() for a split container.
        maximized = [p.id() for p in desktop.panes() if not p.isSplit() and p.isMaximized()]
        same = matches == [tab] and tab.activeInterfaceRootWidget() == widget
        log(stage, json.dumps(dict(layout=layout(), maximized=maximized, current=tab.isCurrentTab(),
                                   visible=widget.isVisible(), count=len(matches), reused=same,
                                   search=widget.search.text(), geometry=widget.geometry().getRect())))
        assert same and widget.search.text() == query and not tab.activeInterfaceScriptErrors()
        assert widget.isVisible() == visible and tab.isCurrentTab() == visible
        assert maximized == ([viewer.id()] if stage == "whole hidden" else [])

    def restore(stage, expected):
        result = cycles_tools.run("materials")
        assert result == tab
        yield 550
        check(stage + " restored", True)
        assert layout() == expected

    check("baseline", True)
    initial = layout()
    geometry = widget.geometry().getRect()
    for stage, collapse in (("ancestor", [parent]), ("leaf", [leaf]), ("both", [leaf, parent])):
        for p in collapse:
            p.setIsSplitMaximized(False)
            yield 350
        check(stage + " hidden", False)
        assert leaf.isSplitMinimized() == (leaf in collapse)
        assert parent.isSplitMinimized() == (parent in collapse)
        yield from restore(stage, initial)
        assert widget.geometry().getRect() == geometry
    viewer.setIsMaximized(True)
    yield 400
    check("whole hidden", False)
    yield from restore("whole", initial)
    sibling.setIsSplitMaximized(False)
    yield 400
    assert sibling.isSplitMinimized()
    check("sibling collapsed", True)
    preserved = layout()
    parm.setIsCurrentTab()
    yield 350
    parent.setIsSplitMaximized(False)
    yield 350
    assert parent.isSplitMinimized() and not leaf.isSplitMinimized()
    check("inactive nested hidden", False)
    yield from restore("inactive nested", preserved)
    yield from restore("repeated", preserved)


gen = steps()


def step():
    try:
        assert not pause.exists(), "Tests paused"
        delay = next(gen)
    except StopIteration:
        log("PASS")
        log("finished")
    except BaseException:
        log(traceback.format_exc())
        log("finished")
    else:
        QtCore.QTimer.singleShot(delay, step)


QtCore.QTimer.singleShot(1550, step)
