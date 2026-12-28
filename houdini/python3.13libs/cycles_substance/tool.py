# SPDX-License-Identifier: Apache-2.0
"""Houdini controls for an external Substance archive."""
from . import parameters, runtime, convert


def build(node):
    import hou
    parent = hou.node(node.evalParm("sbs_destination"))
    if parent is None or parent.childTypeCategory() != hou.vopNodeTypeCategory():
        raise ValueError("Choose a material network such as /mat")
    return convert(**_settings(node), parent=parent)


def _settings(node):
    inputs, preset = parameters.render_settings(node)
    return dict(path=node.evalParm("sbs_archive"), cache_dir=node.evalParm("sbs_cache"),
                graph=node.evalParm("sbs_graph"), parameters=inputs,
                resolution=node.evalParm("sbs_size"), preset=preset)


def create(source, descriptor, parent, *, dynamic=False):
    import hou
    with hou.undos.group("Create Substance controls"):
        node = parent.createNode("null", "substance_material")
        try:
            group = node.parmTemplateGroup()
            for key, label in (("archive", "Archive"), ("graph", "Graph"),
                               ("cache", "Texture Cache"), ("destination", "Material Network")):
                group.append(hou.StringParmTemplate("sbs_" + key, label, 1))
            group.append(hou.IntParmTemplate("sbs_size", "Resolution", 1, default_value=(1024,),
                                            min=1, max=8192))
            button = hou.ButtonParmTemplate("sbs_build", "Create MaterialX and Cycles Copies")
            button.setScriptCallback("from cycles_substance import tool; tool.build(kwargs['node'])")
            button.setScriptCallbackLanguage(hou.scriptLanguage.Python)
            group.append(button)
            node.setParmTemplateGroup(group)
            node.setParms({"sbs_archive": source, "sbs_graph": descriptor["id"],
                           "sbs_cache": "$HIP/substance_cache", "sbs_destination": "/mat"})
            node.parm("sbs_archive").lock(True)
            node.parm("sbs_graph").lock(True)
            skipped = parameters.configure(node, descriptor, render_only=True, dynamic=dynamic)
            if skipped:
                node.setComment("Omitted Substance inputs: " + ", ".join(skipped))
            node.moveToGoodPosition()
            node.setSelected(True, clear_all_selected=True)
            return node
        except Exception:
            node.destroy()
            raise


def choose(parent, *, dynamic=False):
    import hou
    source = hou.ui.selectFile(title="Select a Substance Archive", pattern="*.sbsar",
                               chooser_mode=hou.fileChooserMode.Read)
    if not source:
        return
    try:
        graphs = runtime.inspect_archive(hou.text.expandString(source))["graphs"]
        selected = (0,) if len(graphs) == 1 else hou.ui.selectFromList(
            [item["id"] for item in graphs], exclusive=True, title="Substance graph")
        if selected:
            return create(source, graphs[selected[0]], parent, dynamic=dynamic)
    except (OSError, RuntimeError, ValueError) as exc:
        hou.ui.displayMessage(str(exc), severity=hou.severityType.Error)


def refresh(node, builder):
    """Regenerate through the shared cache and retarget managed Cycles images."""
    from . import cache, native
    return native.refresh(builder, cache.generate(**_settings(node)))


def watch(node, builder, *, delay=0.3):
    """Opt into main-thread refresh after an edit burst. Keep the handle to stop."""
    from .live import Watch
    return Watch(node, builder, refresh, delay)
