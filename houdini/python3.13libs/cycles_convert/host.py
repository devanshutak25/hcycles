# SPDX-FileCopyrightText: 2026 Cycles for Houdini authors
# SPDX-FileCopyrightText: 2026 Devanshu Tak
#
# SPDX-License-Identifier: Apache-2.0
#
# Structure from Cycles for Houdini (convert/host.py), rewritten for the VOPs of this plugin.

"""Houdini side of the material conversion: reads the source shaders and builds the material."""

import hou

from .materialx import SURFACES, plan_materialx, short
from .plan import as_color
from .principled import plan_principled

PRINCIPLED = "principledshader"
OUTPUTS = ("suboutput", "subnetconnector")
KINDS = {"float": "float", "int": "float", "color": "color"}

# Sockets of the Principled BSDF that Blender's node does not have.
MATERIALX_TOGGLES = (
    ("diffuse_energy_compensation", "Diffuse Energy Compensation", True,
     "Off: the rough diffuse of MaterialX's Standard Surface, which loses light."),
    ("metallic_artistic_ior", "Metallic Artistic IOR", False,
     "The metal of MaterialX's Standard Surface: Base Color is the reflectivity and Specular Tint "
     "the edge color."),
    ("coat_constant_tint", "Coat Constant Tint", False,
     "The coat color tints the layers below by the same amount at every angle, as in MaterialX's "
     "Standard Surface."),
)


def type_of(node):
    return short(node.type().name())


def is_surface(node):
    return type_of(node) in SURFACES + (PRINCIPLED,)


def is_editable(network):
    return not network.isLockedHDA() and (
        not network.isInsideLockedHDA() or network.isEditableInsideLockedHDA())


def input_nodes(node):
    return [c.inputNode() for c in node.inputConnections() if c.inputNode()]


def terminals(node):
    """(surface, displacement or None, other nodes on the output) of a shader, material or material
    builder. The surface can be in several materials."""
    if is_surface(node):
        # The parent first: its output can have more than the material inside it.
        users = [node.parent()] if isinstance(node.parent(), hou.VopNode) else []
        users += [output for output in node.outputs() if type_of(output) == "mtlxsurfacematerial"]
        found = [t for user in users for t in terminals(user) if t[0] == node]
        return found or [(node, None, [])]
    if type_of(node) == "mtlxsurfacematerial":
        nodes = input_nodes(node)
    elif type_of(node) == "subnet":
        nodes = [n for child in node.children() if type_of(child) in OUTPUTS
                 for n in input_nodes(child)]
    else:
        return []
    others = [n for n in nodes if not is_surface(n) and type_of(n) != "mtlxsurfacematerial"]
    displacement = next((n for n in others if type_of(n) == "mtlxdisplacement"), None)
    unused = [n for n in others if n != displacement]
    found = [(n, displacement, unused) for n in nodes if is_surface(n)]
    for material in nodes:
        if type_of(material) == "mtlxsurfacematerial":
            # Its own displacement is used, those next to it are not.
            found += [(surface, inner, rest + others) for surface, inner, rest in
                      terminals(material)]
    return found


def sources(node):
    """The terminals() and the node to put the new material next to, of a VOP, or of the materials
    in a Material Library LOP or material network."""
    if not isinstance(node, hou.VopNode):
        if node.childTypeCategory() != hou.vopNodeTypeCategory():
            return []
        return [source for child in node.children() for source in sources(child)]
    found = terminals(node)
    anchor = node
    while isinstance(anchor.parent(), hou.VopNode):
        anchor = anchor.parent()
    return [(*terminal, anchor) for terminal in found] if is_editable(anchor.parent()) else []


# Snapshots


def parm_value(parm_tuple):
    if parm_tuple.parmTemplate().type() == hou.parmTemplateType.String:
        # Keeps $HIP and <UDIM>, but not expressions, whose references would be other nodes' then.
        try:
            text = parm_tuple[0].unexpandedString()
        except hou.OperationFailed:
            return parm_tuple[0].evalAsString()
        return parm_tuple[0].evalAsString() if "`" in text else text
    if parm_tuple.parmTemplate().type() == hou.parmTemplateType.Menu:
        return parm_tuple[0].evalAsString()
    value = parm_tuple.eval()
    return value[0] if len(value) == 1 else value


def snapshot_parms(node):
    skipped = (hou.parmTemplateType.Folder, hou.parmTemplateType.FolderSet,
               hou.parmTemplateType.Button, hou.parmTemplateType.Separator,
               hou.parmTemplateType.Label, hou.parmTemplateType.Ramp)
    parms = [p for p in node.parmTuples() if p.parmTemplate().type() not in skipped]
    return ({p.name(): parm_value(p) for p in parms},
            [p.name() for p in parms if any(q.isTimeDependent() for q in p)])


def promoted_value(node):
    """The value a Parameter VOP takes from the material."""
    name = node.evalParm("parmname") if node.parm("parmname") else ""
    parm_tuple = node.parent().parmTuple(name) if name else None
    if parm_tuple is None:
        return None
    value = parm_value(parm_tuple)
    return value if isinstance(value, (float, str)) or \
        isinstance(value, tuple) and len(value) == 3 else None


def snapshot_inputs(node):
    return {node.inputNames()[c.inputIndex()]:
            (c.inputNode().path(), c.inputNode().outputNames()[c.outputIndex()])
            for c in node.inputConnections() if c.inputNode()}


def snapshot(surface, displacement):
    nodes, animated = {}, []
    pending = [node for node in (surface, displacement) if node]
    while pending:
        node = pending.pop()
        if node.path() in nodes:
            continue
        parms, driven = snapshot_parms(node)
        animated += ["%s of %s" % (name, node.name()) for name in driven]
        nodes[node.path()] = {
            "type": node.type().name(), "name": node.name(), "parms": parms,
            "inputs": snapshot_inputs(node),
            "outputs": {name: KINDS.get(data_type, "vector") for name, data_type in
                        zip(node.outputNames(), node.outputDataTypes())}}
        if type_of(node) == "parameter":
            nodes[node.path()]["promoted"] = promoted_value(node)
        pending += input_nodes(node)
    open_pbr = hou.nodeType(hou.vopNodeTypeCategory(), "cycles_open_pbr_bsdf")
    return {"name": surface.path(), "surface": surface.path(), "nodes": nodes,
            "displacement": displacement.path() if displacement else None, "animated": animated,
            "open_pbr_inputs": [template.name() for template in open_pbr.parmTemplates()]}


def make_plan(surface, displacement, unused):
    if type_of(surface) == PRINCIPLED:
        parms, animated = snapshot_parms(surface)
        plan = plan_principled({"name": surface.path(), "parms": parms, "animated": animated,
                                "connected": sorted(snapshot_inputs(surface))})
        unused = [displacement, *unused] if displacement else unused
    else:
        plan = plan_materialx(snapshot(surface, displacement))
    for node in unused:
        plan.skip(node.name(), "%s on the output of the material" % type_of(node))
    return plan


# Building


def set_parm(node, name, value):
    parm_tuple = node.parmTuple(name)
    template = parm_tuple.parmTemplate()
    if len(parm_tuple) > 1:
        parm_tuple.set(as_color(value)[:len(parm_tuple)])
    elif template.type() in (hou.parmTemplateType.Toggle, hou.parmTemplateType.Int):
        parm_tuple[0].set(int(value))
    else:
        parm_tuple[0].set(value)


def add_materialx_toggles(node):
    group = node.parmTemplateGroup()
    group.append(hou.FolderParmTemplate(
        "folder_materialx", "MaterialX", folder_type=hou.folderType.Collapsible,
        parm_templates=[hou.ToggleParmTemplate(name, label, default_value=default, help=help)
                        for name, label, default, help in MATERIALX_TOGGLES]))
    node.setParmTemplateGroup(group)


def copy_nodes(plan, builder):
    """Copies the MaterialX nodes of the plan with everything before them."""
    found, pending = [], [hou.node(n.copy_of) for n in plan.nodes.values() if n.copy_of]
    while pending:
        node = pending.pop()
        if node not in found and type_of(node) not in ("subinput", "subnetconnector"):
            found.append(node)
            pending += input_nodes(node)
    copies = hou.copyNodesTo(found, builder) if found else ()
    return {node.path(): copy for node, copy in zip(found, copies)}


def build(plan, anchor, name):
    import cycles_material_settings
    import voptoolutils

    network = anchor.parent()
    builder = network.createNode("subnet", name)
    try:
        # As the USD Cycles Material Builder tool (toolbar/cycles.shelf), without its preview shader.
        voptoolutils._setupUsdPreviewBuilderSubnet(
            subnet_node=builder, name=name, mask="cycles " + voptoolutils.USDPREVIEW_TAB_MASK,
            folder_label="USD Cycles Material Builder", render_context="cycles")
        cycles_material_settings.add_settings(builder)
        output = next(n for n in builder.children() if type_of(n) == "suboutput")
        next(n for n in builder.children() if type_of(n) == "usdpreviewsurface").destroy()

        copies = copy_nodes(plan, builder)
        made = {}
        for key, item in plan.nodes.items():
            if item.copy_of:
                made[key] = copies[item.copy_of]
                continue
            node = made[key] = builder.createNode("cycles_" + item.type, item.name,
                                                  force_valid_node_name=True)
            if any(name in item.parms for name, *_ in MATERIALX_TOGGLES):
                add_materialx_toggles(node)
            for parm, value in item.parms.items():
                set_parm(node, parm, value)
        for key, input, socket in plan.links:
            made[key].setNamedInput(input, made[socket.node], socket.output)
        for index, terminal in enumerate(t for t in ("surface", "displacement", "volume")
                                         if t in plan.outputs):
            socket = plan.outputs[terminal]
            output.setInput(index, made[socket.node],
                            made[socket.node].outputNames().index(socket.output))
        for parm, value in plan.settings.items():
            builder.parm(parm).set(value)

        builder.layoutChildren()
        builder.setPosition(anchor.position() + hou.Vector2(3.0, 0.0))
        builder.moveToGoodPosition(relative_to_inputs=False, move_inputs=False,
                                   move_outputs=False, move_unconnected=False)
        if plan.message():
            builder.setComment(plan.message())
            builder.setGenericFlag(hou.nodeFlag.DisplayComment, True)
    except Exception:
        builder.destroy()
        raise
    return builder
