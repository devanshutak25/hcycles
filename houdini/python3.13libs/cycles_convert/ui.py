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
        text = "No materials found."
    elif analyze:
        text += " No changes were made."
    else:
        text += f" Target: {_TARGETS[target]}."
        if complete < len(results) or any(result.message for result in results):
            text += "\nSee details for conversion notes."
    return text, "\n\n".join(details)


def run(node, target="both", *, analyze=False, scene=False, options=False):
    """Dispatch one batch. The API owns undo grouping and source discovery."""
    import hou
    from . import api

    selected = hou.selectedNodes()
    nodes = selected if node in selected else [node]
    assign = False
    if options or scene:
        choice = _options(hou.ui, scene)
        if not choice:
            return []
        target, assign = choice
    try:
        results = api.convert_nodes(api.scene_nodes() if scene else nodes,
                                    target=target, assign=assign, analyze=analyze)
    except Exception as exc:
        hou.ui.displayMessage(str(exc), title=_TITLE, severity=hou.severityType.Error)
        return []
    text, details = _summary(results, target, analyze)
    hou.ui.displayMessage(text, title="Analyze Materials" if analyze else _TITLE,
                          details=details or None, details_expanded=analyze)
    return results
