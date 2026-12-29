# SPDX-License-Identifier: Apache-2.0
"""Houdini node menu for universal material conversion."""

_TARGETS = {"mtlx": "MaterialX", "cycles": "Cycles", "both": "MaterialX and Cycles"}
_TITLE = "Convert Materials"


def available(node):
    """Keep menu construction cheap. Discovery runs only on invocation."""
    if node is None:
        return False
    import hou
    vop = hou.vopNodeTypeCategory()
    return node.type().category() == vop or node.childTypeCategory() == vop


def _options(ui, scene):
    choices = [(key, False) for key in _TARGETS] + [("mtlx", True), ("cycles", True)]
    labels = [f"{_TARGETS[key]} — " + ("update assignments" if assign else "create copies only")
              for key, assign in choices]
    scope = "all materials in the scene" if scene else "the selected materials"
    selection = ui.selectFromList(
        labels, default_choices=(2,), exclusive=True, clear_on_cancel=True,
        title=_TITLE, column_header="Conversion options",
        message=f"Convert {scope}. Original materials are kept.")
    return choices[selection[0]] if selection else None


def _summary(results, target, analyze):
    expected = ("mtlx", "cycles") if target == "both" else (target,)
    complete = 0
    details = []
    for result in results:
        paths = [f"{_TARGETS[key]}  {result.materials[key].path()}"
                 for key in expected if result.materials.get(key)]
        if analyze:
            success = result.graph is not None
        else:
            success = len(paths) == len(expected)
        complete += int(success)
        lines = [result.source, *paths]
        if not success:
            lines.append("Analysis unavailable" if analyze else "Conversion incomplete")
        if result.message:
            lines.append(result.message)
        details.append("\n".join(lines))
    verb = "Analyzed" if analyze else "Converted"
    noun = "material" if len(results) == 1 else "materials"
    text = f"{verb} {complete} of {len(results)} {noun}."
    if not results:
        text = "No materials found. Select a material shader, a builder or a Material Library."
    else:
        text += " No changes were made." if analyze else f" Target: {_TARGETS[target]}."
        limited = sum(r.report.get("status") in ("partial", "with limitations", "unsupported", "invalid")
                      for r in results)
        if limited:
            noun = "material" if limited == 1 else "materials"
            text += f"\n{limited} {noun} with compatibility warnings."
        skipped = sum(len(r.report.get("assignment_warnings", ())) for r in results)
        if skipped:
            noun = "warning" if skipped == 1 else "warnings"
            text += f"\n{skipped} scene assignment {noun}. Some references may still use the originals."
        if limited or skipped or complete < len(results):
            text += "\nReview Details for affected paths and conversion notes."
    return text, "\n\n".join(details)


def _confirm_scene(ui, sources, target, assign):
    from . import api

    preview = api.convert_sources(sources, target=target, analyze=True)
    if not preview:
        ui.displayMessage("No materials found in the scene. Check the shader connections "
                          "in /mat or your Material Library.", title=_TITLE)
        return False
    summary, details = _summary(preview, target, True)
    action = ("Update material assignments for editable, static node references. "
              "USD prim bindings stay unchanged." if assign else "Keep existing assignments.")
    message = (f"{summary}\nConvert all scene materials to {_TARGETS[target]}?\n"
               f"Keep original materials. {action}")
    return ui.displayMessage(message, title="Preview Scene Conversion", details=details,
                             buttons=("Convert", "Cancel"), default_choice=1,
                             close_choice=1) == 0


def run(node, target="both", *, analyze=False, scene=False, options=False, selection=None):
    """Dispatch one batch. The API owns undo grouping and source discovery."""
    import hou
    from . import api, discovery

    selected = hou.selectedNodes() if selection is None else selection
    nodes = selected if node in selected else [node]
    assign = False
    if options or scene:
        choice = _options(hou.ui, scene)
        if not choice:
            return []
        target, assign = choice
    try:
        if scene:
            sources = discovery.sources(api.scene_nodes())
            if not analyze and not _confirm_scene(hou.ui, sources, target, assign):
                return []
            results = api.convert_sources(sources, target=target, assign=assign, analyze=analyze)
        else:
            results = api.convert_nodes(nodes, target=target, assign=assign, analyze=analyze)
    except Exception as exc:
        hou.ui.displayMessage(str(exc), title=_TITLE, severity=hou.severityType.Error)
        return []
    text, details = _summary(results, target, analyze)
    hou.ui.displayMessage(text, title="Analyze Materials" if analyze else _TITLE,
                          details=details or None, details_expanded=analyze)
    return results
