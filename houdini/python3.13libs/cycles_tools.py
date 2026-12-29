# SPDX-License-Identifier: Apache-2.0
"""Shared Houdini menu and shelf actions. Creating a setup never starts a render."""
import hou


_PANELS = {
    "ipr": "cycles_classic",
    "materials": "cycles_browser",
    "light_mixer": "cycles_light_mixer",
}


def _selection():
    # Houdini retains independent selections in other editors, even when hidden.
    nodes = hou.selectedNodes()
    if not nodes:
        return ()
    network = nodes[-1].parent()
    return tuple(node for node in nodes if node.parent() == network)


def _setup(solaris):
    source = None
    if solaris:
        source = next((node for node in reversed(_selection())
                       if node.type().category() == hou.lopNodeTypeCategory()), None)
        network = source.parent() if source is not None else hou.node("/stage")
        label = "Cycles Solaris"
    else:
        network = hou.node("/out")
        label = "Cycles Classic"
    if network is None or not network.isEditable():
        if solaris:
            raise ValueError("Select a LOP in an editable network or clear the selection to use /stage.")
        raise ValueError("Cycles Classic needs an editable /out network.")

    with hou.undos.group("Create " + label):
        node = network.createNode("cyclesrendersettings" if solaris else "cycles_classic")
        rop = None
        try:
            if source is not None:
                node.setInput(0, source)
            node.moveToGoodPosition(move_inputs=False, move_outputs=False)
            if solaris:
                rop = network.createNode("usdrender_rop")
                rop.setInput(0, node)
                rop.moveToGoodPosition(move_inputs=False, move_outputs=False)
                motion = hou.text.encodeParm("cycles:integrator:motion_blur")
                for target, names in ((node, ("primpath", motion)),
                                      (rop, ("renderer", "rendersettings", "husk_instantshutter"))):
                    for name in names:
                        if target.parm(name) is None:
                            raise ValueError(f"Missing {name} on {target.type().name()}. "
                                             "Check that Cycles matches this Houdini version.")
                rop.parm("renderer").set("HdCyclesPlugin")
                rop.parm("rendersettings").setExpression(
                    f'chs("../{node.name()}/primpath")', language=hou.exprLanguage.Hscript)
                rop.parm("husk_instantshutter").setExpression(
                    f'1 - ch("../{node.name()}/{motion}")', language=hou.exprLanguage.Hscript)
            node.setCurrent(True, clear_all_selected=True)
        except Exception:
            # Undo groups combine edits but do not roll back on failure.
            if rop is not None:
                rop.destroy()
            node.destroy()
            raise
    hou.ui.setStatusMessage("Created " + node.path() + (" and " + rop.path() if solaris else ""))
    return node


def _panel(name):
    desktop = hou.ui.curDesktop()
    # Visible floating panels may be detached. The desktop also includes hidden tabs.
    for tab in (*hou.ui.paneTabs(), *desktop.paneTabs()):
        if tab.type() != hou.paneTabType.PythonPanel:
            continue
        interface = tab.activeInterface()
        if interface is None or interface.name() != name:
            continue
        pane = tab.pane()
        if pane is not None:
            # Whole-pane maximization hides other panes without minimizing their
            # splits. Houdini's isMaximized() is only safe on leaf panes.
            for other in desktop.panes():
                if (not other.isSplit() and other.id() != pane.id()
                        and other.floatingPanel() == pane.floatingPanel() and other.isMaximized()):
                    other.setIsMaximized(False)
                    break
            # A collapsed ancestor can hide a tab while its leaf is still open.
            # Reopen only collapsed splits on the path to this tab.
            branch = pane
            while branch is not None:
                if branch.isSplitMinimized():
                    branch.setIsSplitMaximized(True)
                branch = branch.getSplitParent()
            tab.setIsCurrentTab()
        if tab.isFloating():
            window = tab.qtParentWindow()
            if window is not None:
                if window.isMinimized():
                    window.showNormal()
                window.raise_()
                window.activateWindow()
        return tab
    if hou.pypanel.interfaceByName(name) is None:
        raise ValueError(f"Missing Python Panel {name}. Check the Cycles package and restart Houdini.")
    return desktop.createFloatingPaneTab(
        hou.paneTabType.PythonPanel, python_panel_interface=name, size=(1000, 720))


def _convert():
    from cycles_convert import ui

    nodes = _selection()
    if not nodes or not all(ui.available(node) for node in nodes):
        raise ValueError("Select only material shaders, builders or Material Library nodes to convert.")
    return ui.run(nodes[-1], options=True, selection=nodes)


def _render_presets():
    import cycles_render_presets

    nodes = _selection()
    if (len(nodes) != 1 or nodes[0].type().category() != hou.lopNodeTypeCategory()
            or nodes[0].type().nameComponents()[2] != "cyclesrendersettings"):
        raise ValueError("Select one Cycles Render Settings LOP, then choose Render Presets.")
    return cycles_render_presets.choose(nodes[0])


def _scene_presets():
    tool = "lop_cycles_scene_presets"
    if tool not in hou.shelves.tools():
        raise ValueError("Missing Cycles Scene Presets tool. Check the Cycles shelf installation.")
    editors = {}
    for pane in hou.ui.currentPaneTabs():
        if (pane.type() == hou.paneTabType.NetworkEditor
                and pane.pwd().childTypeCategory() == hou.lopNodeTypeCategory()
                and pane.pwd().isEditable()):
            editors.setdefault(pane.pwd().path(), pane)
    nodes = _selection()
    if nodes and nodes[-1].type().category() == hou.lopNodeTypeCategory():
        path = nodes[-1].parent().path()
        if path not in editors:
            raise ValueError(f"Open {path} in an editable Network Editor to create the preset there.")
        return editors[path].runShelfTool(tool)
    if len(editors) == 1:
        return next(iter(editors.values())).runShelfTool(tool)
    if editors:
        raise ValueError("Select a node in the Solaris network where you want to create the preset.")
    raise ValueError("Open /stage or an editable LOP network in a Network Editor, then choose Scene Presets.")


def _show_shelf():
    shelf = hou.shelves.shelves().get("hcycles")
    if shelf is None:
        raise ValueError("Missing Cycles shelf. Check the Cycles package and restart Houdini.")
    dock = hou.ui.curDesktop().shelfDock()
    sets = dock.shelfSets() if dock is not None else ()
    if not sets:
        raise ValueError("Open a desktop with a shelf set, then choose Show Cycles Shelf.")
    if not any(item.name() == "hcycles" for group in sets for item in group.shelves()):
        group = next((group for group in sets
                      if any(item.name() == "lights_and_cameras" for item in group.shelves())), sets[0])
        group.setShelves((*group.shelves(), shelf))
    dock.show(True)
    return shelf


def run(action):
    """Run one Cycles action and report recoverable Houdini errors in the UI."""
    try:
        if action in ("classic", "solaris"):
            return _setup(action == "solaris")
        if action in _PANELS:
            return _panel(_PANELS[action])
        if action == "convert":
            return _convert()
        if action == "render_presets":
            return _render_presets()
        if action == "scene_presets":
            return _scene_presets()
        if action == "show_shelf":
            return _show_shelf()
        raise ValueError(f"Unknown Cycles action {action!r}. Check the installed menu and shelf versions.")
    except hou.OperationInterrupted:
        return None
    except (hou.Error, ValueError, ImportError, AttributeError, RuntimeError) as error:
        hou.ui.displayMessage(str(error), title="Cycles", severity=hou.severityType.Warning)
        return None
