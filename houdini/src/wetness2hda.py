#!/usr/bin/env hython
"""
Generate the Cycles Wetness VOP.

Usage:
    hython wetness2hda.py --hda-install-dir <output_dir>

A digital asset made of Cycles VOPs: the material translator writes it to USD as a node graph of
standard Cycles nodes, so the render delegate needs no code for it.

Constant inputs that turn a feature off fold the nodes of that feature away when Cycles compiles
the shader: a dry node costs nothing and leaves the color, roughness and normal as they are.
"""

import argparse
import glob
import os
import sys

try:
    import hou
except ImportError:
    hou = None  # node_help.py reads the parameters without Houdini

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import node_help  # noqa: E402

NODE_TYPE = "cycles_wetness"
LABEL = "Cycles Wetness"

# (panel, name, label, type, default, range (low, high, low strict, high strict), help)
UNIT = (0, 1, True, True)
INPUTS = [
    ("Dry Material", "color", "Color", "color", (0.8, 0.8, 0.8), None,
     "Color of the dry material."),
    ("Dry Material", "roughness", "Roughness", "float", 0.5, UNIT,
     "Roughness of the dry material."),
    ("Dry Material", "normal", "Normal", "vector", (0, 0, 0), None,
     "Normal of the dry material, from a Normal Map or Bump node. Unconnected: the normal of the "
     "surface."),
    ("Dry Material", "height", "Height", "float", 0.5, UNIT,
     "Height map of the material, 0 = low and 1 = high. Puddles fill the low spots first. "
     "Unconnected: only the noise decides."),
    ("Wetness", "wetness", "Wetness", "float", 0.5, UNIT,
     "How wet the whole surface is: a darker, more saturated color and a lower roughness."),
    ("Wetness", "porosity", "Porosity", "float", 0.8, UNIT,
     "How much water soaks in and darkens the color: 1 for soil, asphalt or concrete, 0 for "
     "metal, glass or varnish."),
    ("Wetness", "wet_roughness", "Wet Roughness", "float", 0.15, UNIT,
     "Roughness at Wetness 1. A smoother material keeps its own roughness."),
    ("Puddles", "puddles", "Puddles", "float", 0.0, UNIT,
     "Amount of standing water: 0 none, 1 everything that is flat enough."),
    ("Puddles", "puddle_softness", "Edge Softness", "float", 0.1, (0.001, 1, True, True),
     "Width of the puddle edge, in units of the height."),
    ("Puddles", "puddle_slope", "Max Slope", "float", 10.0, (1, 90, True, True),
     "Angle to the ground, in degrees, from which no water stays. The water gets lower from half "
     "of this angle on."),
    ("Puddles", "puddle_noise", "Noise", "float", 1.0, UNIT,
     "How much a noise raises and lowers the height. 0: puddles follow Height only."),
    ("Puddles", "puddle_size", "Noise Size", "float", 1.0, (0.001, 10, True, False),
     "Size of the noise that places the puddles, in scene units."),
    ("Puddles", "z_up", "Z Up", "boolean", False, None,
     "Turn on in a stage whose up axis is Z. Puddles and ripples lie on the ground of a stage with "
     "Y up otherwise."),
    ("Rain Ripples", "ripples", "Ripples", "float", 0.0, (0, 1, True, False),
     "Strength of the rings that rain drops make in the puddles."),
    ("Rain Ripples", "ripple_density", "Density", "float", 0.5, UNIT,
     "How many drops fall."),
    ("Rain Ripples", "ripple_size", "Size", "float", 0.15, (0.001, 1, True, False),
     "Largest diameter of a ring, in scene units."),
    ("Rain Ripples", "time", "Time", "float", 0.0, (0, 10, False, False),
     "Time in seconds that moves the ripples. Enter $T to animate them."),
]
# An output cannot have the name of an input.
OUTPUTS = [("out_color", "Color", "color"), ("out_roughness", "Roughness", "float"),
           ("out_normal", "Normal", "vector"), ("out_mask", "Wet Mask", "float")]

# Share of the diffuse light that water (IOR 1.33) reflects back to the surface below it. That
# light hits the surface again and again, which makes a wet porous surface dark (Lekner and Dorf).
INTERNAL_REFLECTION = 0.472

# Ripples: every cell of a grid gets one drop at a time, at a random place that keeps its ring
# inside the cell. Lengths are in cells.
RING_RADIUS = 0.26
RING_WIDTH = 0.1
JITTER = 0.28
DROPS_PER_SECOND = 1.5
# Angle, scale and offset of the overlapping grids: turned against each other, so that no rows of
# rings show. The offset along Y selects their random numbers.
LAYERS = [(17.0, 1.0, (0.0, 1.0, 0.0)), (58.0, 1.27, (0.37, 2.0, 0.61)),
          (101.0, 1.61, (0.71, 3.0, 0.23))]


class Network:
    """Builds a VOP network. A value is a constant or an output (node, output name)."""

    def __init__(self, parent):
        self.parent = parent

    def node(self, type_name, output, menus=None, **inputs):
        node = self.parent.createNode(type_name)
        for name, value in (menus or {}).items():
            node.parm(name).set(value)
        for name, value in inputs.items():
            if isinstance(value, tuple) and isinstance(value[0], hou.Node):
                node.setNamedInput(name, *value)
            elif isinstance(value, tuple):
                node.parmTuple(name).set(value)
            else:
                node.parm(name).set(value)
        return node, output

    def math(self, operation, *values, clamp=False):
        return self.node("cycles_math", "value", {"math_type": operation, "use_clamp": clamp},
                         **{"value%d" % i: v for i, v in enumerate(values, 1)})

    def vector(self, operation, *values, output="vector", **inputs):
        return self.node("cycles_vector_math", output, {"math_type": operation},
                         **{"vector%d" % i: v for i, v in enumerate(values, 1)}, **inputs)


def turn(net, vector, z_up, back=False):
    """A vector of a stage with Z up as if Y was up, or back again."""
    parts = net.node("cycles_separate_xyz", "x", vector=vector)[0]
    y, z = ((parts, name) for name in "yz")
    if back:
        y, z = net.math("multiply", z, -1.0), y
    else:
        y, z = z, net.math("multiply", y, -1.0)
    turned = net.node("cycles_combine_xyz", "vector", x=(parts, "x"), y=y, z=z)
    return net.node("cycles_mix_vector", "result", fac=z_up, a=vector, b=turned)


def build_puddles(net, inputs, position, normal):
    """Mask of the standing water."""
    up = net.vector("dot_product", normal, (0.0, 1.0, 0.0), output="value")
    angle = net.math("degrees", net.math("arccosine", up))
    flat = net.math("multiply_add", net.math("divide", angle, inputs["puddle_slope"]), -2.0, 2.0,
                    clamp=True)

    noise = net.node("cycles_noise_texture", "fac", vector=position,
                     scale=net.math("divide", 1.0, inputs["puddle_size"]))
    # The noise is mostly between 0.3 and 0.7.
    noise = net.node("cycles_map_range", "result", value=noise, from_min=0.3, from_max=0.7,
                     to_min=-0.5, to_max=0.5)
    height = net.math("multiply_add", noise, inputs["puddle_noise"], inputs["height"], clamp=True)

    # The level goes past the highest point by the width of the edge, so that 1 covers all.
    softness = inputs["puddle_softness"]
    level = net.math("multiply", net.math("multiply_add", softness, inputs["puddles"],
                                          inputs["puddles"]), flat)
    mask = net.node("cycles_map_range", "result", {"range_type": "smoothstep"},
                    value=net.math("subtract", level, height), from_max=softness)
    return net.math("multiply", mask, net.math("greater_than", inputs["puddles"], 0.0))


def build_ripple_layer(net, inputs, position, rotation, scale, offset):
    """Slope of the rings of one grid, as a vector in the ground plane."""
    position = net.node("cycles_vector_rotate", "vector", {"rotate_type": "y_axis"},
                        vector=position, angle=rotation)
    position = net.vector("multiply_add", position, (scale, 0.0, scale), offset)
    cell = net.vector("floor", position)
    phase = net.node("cycles_white_noise_texture", "value", vector=cell)
    time = net.math("multiply_add", inputs["time"], DROPS_PER_SECOND, phase)
    age = net.math("fraction", time)
    # Another place for each drop of a cell, so nothing repeats.
    random = net.node("cycles_white_noise_texture", "color", {"dimensions": "4D"}, vector=cell,
                      w=net.math("floor", time))
    falls = net.math("less_than", net.node("cycles_separate_xyz", "y", vector=random),
                     inputs["ripple_density"])
    center = (0.5 - 0.5 * JITTER, 0.0, 0.5 - 0.5 * JITTER)
    away = net.vector("subtract", net.vector("fraction", position), center)
    away = net.vector("multiply_add", random, (-JITTER, 0.0, -JITTER), away)

    distance = net.math("divide", net.vector("length", away, output="value"), RING_WIDTH)
    ring = net.math("multiply_add", age, -RING_RADIUS / RING_WIDTH, distance)
    wave = net.math("sine", net.math("multiply", ring, 2.0 * 3.14159265))
    window = net.math("subtract", 1.0, net.math("absolute", ring), clamp=True)
    fade = net.math("subtract", 1.0, net.math("multiply", age, age))
    strength = net.math("multiply", net.math("multiply", wave, window),
                        net.math("multiply", falls, fade))
    # Divided by the distance the vector has length 1, except close to the center.
    strength = net.math("divide", strength, net.math("maximum", distance, 1.0))
    slope = net.vector("scale", away, scale=net.math("divide", strength, RING_WIDTH))
    return net.node("cycles_vector_rotate", "vector", {"rotate_type": "y_axis", "invert": True},
                    vector=slope, angle=rotation)


def build(net, inputs):
    """The wet values by output name."""
    geometry = net.parent.createNode("cycles_geometry")
    position, surface_normal = (geometry, "position"), (geometry, "normal")

    z_up = inputs["z_up"]
    position = turn(net, position, z_up)

    puddle = build_puddles(net, inputs, position, turn(net, surface_normal, z_up))
    wet = net.math("maximum", inputs["wetness"], puddle)

    # color * (1 - k) / (1 - k * color)
    k = net.math("multiply", net.math("multiply", inputs["porosity"], INTERNAL_REFLECTION), wet)
    color = net.vector("multiply", inputs["color"], net.math("subtract", 1.0, k))
    again = net.vector("multiply", net.vector("minimum", inputs["color"], (1.0, 1.0, 1.0)), k)
    color = net.vector("divide", color, net.vector("subtract", (1.0, 1.0, 1.0), again))

    roughness = net.node("cycles_mix_float", "result", fac=inputs["wetness"],
                         a=inputs["roughness"],
                         b=net.math("minimum", inputs["roughness"], inputs["wet_roughness"]))
    roughness = net.node("cycles_mix_float", "result", fac=puddle, a=roughness, b=0.0)

    ripples = None
    cells = net.vector("scale", position, scale=net.math(
        "divide", 2.0 * (RING_RADIUS + RING_WIDTH), inputs["ripple_size"]))
    for layer in LAYERS:
        layer = build_ripple_layer(net, inputs, cells, *layer)
        ripples = net.vector("add", ripples, layer) if ripples else layer
    ripples = net.vector("scale", ripples, scale=net.math("multiply", inputs["ripples"], 0.5))
    water_normal = net.vector("normalize", net.vector("add", surface_normal,
                                                      turn(net, ripples, z_up, back=True)))

    # An unconnected normal is 0.
    unset = net.math("less_than", net.vector("length", inputs["normal"], output="value"), 0.5)
    normal = net.vector("add", net.vector("scale", surface_normal, scale=unset), inputs["normal"])
    normal = net.node("cycles_mix_vector", "result", fac=puddle, a=normal, b=water_normal)
    return {"out_color": color, "out_roughness": roughness, "out_normal": normal, "out_mask": wet}


def parm_template(name, label, type_name, default, limits, text):
    if type_name == "float":
        template = hou.FloatParmTemplate(name, label, 1, default_value=(default,))
        low, high, low_strict, high_strict = limits
        template.setMinValue(low)
        template.setMaxValue(high)
        template.setMinIsStrict(low_strict)
        template.setMaxIsStrict(high_strict)
    elif type_name == "boolean":
        template = hou.ToggleParmTemplate(name, label, default_value=default)
    else:
        template = hou.FloatParmTemplate(name, label, 3, default_value=default)
        if type_name == "color":
            template.setLook(hou.parmLook.ColorSquare)
            template.setNamingScheme(hou.parmNamingScheme.RGBA)
    template.setHelp(text)
    return template


def parm_group():
    group = hou.ParmTemplateGroup()
    folders = {}
    for panel, *parm in INPUTS:
        folders.setdefault(panel, []).append(parm_template(*parm))
    for panel, templates in folders.items():
        group.append(hou.FolderParmTemplate(
            "folder_" + panel.lower().replace(" ", "_"), panel, templates,
            folder_type=hou.folderType.Collapsible, tags={"group_default": "1"}))
    return group


def reference():
    """The node for the shader node reference (node_help.markdown)."""
    return {"name": NODE_TYPE[len("cycles_"):], "label": LABEL[len("Cycles "):],
            "outputs": [{"name": name, "ui_name": label} for name, label, _ in OUTPUTS],
            "params": [{"socket": {"name": name, "type": type_name}, "label": label, "parm": name,
                        "default": default, "menu": None, "range": limits, "panel": panel,
                        "hidden": False, "help": text}
                       for panel, name, label, type_name, default, limits, text in INPUTS]}


TOOL_XML = """<?xml version="1.0" encoding="UTF-8"?>
<shelfDocument>
  <tool name="$HDA_DEFAULT_TOOL" label="$HDA_LABEL" icon="$HDA_ICON">
    <toolMenuContext name="network">
      <contextOpType>$HDA_TABLE_AND_NAME</contextOpType>
    </toolMenuContext>
    <toolSubmenu>Cycles/Utilities/Vector</toolSubmenu>
    <script scriptType="python"><![CDATA[import voptoolutils

voptoolutils.genericTool(kwargs, '$HDA_NAME')]]></script>
    <keywordList>
      <keyword>cycles</keyword>
      <keyword>puddles</keyword>
      <keyword>rain</keyword>
      <keyword>ripples</keyword>
    </keywordList>
  </tool>
</shelfDocument>
"""

HELP = [
    "Makes a Cycles material wet: a wet film, puddles and rain ripples. Connect the color, "
    "roughness and normal of the dry material here and the outputs to the Principled BSDF. With "
    "Wetness and Puddles at 0 the outputs are the inputs.", "",
    "Wet Mask is 1 where the surface is wet, to drive a coat or another effect.", "",
    "See %s." % node_help.manual_link("Materials", "materials.md#wetness-node")]


def connector(subnet, kind, name, label, type_name):
    node = subnet.createNode("subnetconnector", kind + "_" + name)
    node.parm("connectorkind").set(kind)
    node.parm("parmname").set(name)
    node.parm("parmlabel").set(label)
    node.parm("parmtype").set("toggle" if type_name == "boolean" else type_name)
    return node


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hda-install-dir", required=True, help="Directory to write the HDA to")
    args = parser.parse_args()

    hda_path = os.path.join(args.hda_install_dir, "cycles-wetness.hda").replace("\\", "/")
    os.makedirs(args.hda_install_dir, exist_ok=True)
    vop_type = hou.vopNodeTypeCategory().nodeTypes().get(NODE_TYPE)
    if vop_type:
        for definition in vop_type.allInstalledDefinitions():
            hou.hda.uninstallFile(definition.libraryFilePath(), change_oplibraries_file=False)
    if os.path.exists(hda_path):
        os.remove(hda_path)
    # The nodes it is made of, from the same install: the Cycles package may not be loaded.
    for path in glob.glob(os.path.join(args.hda_install_dir, "cycles-*.hda")):
        hou.hda.installFile(path.replace("\\", "/"), change_oplibraries_file=False)

    subnet = hou.node("/mat").createNode("subnet", "wetness")
    for child in subnet.children():
        child.destroy()
    inputs = {}
    for _, name, label, type_name, *_ in INPUTS:
        node = connector(subnet, "input", name, label, type_name)
        inputs[name] = (node, node.outputNames()[0])
    outputs = build(Network(subnet), inputs)
    for name, label, type_name in OUTPUTS:
        node = connector(subnet, "output", name, label, type_name)
        node.setInput(0, outputs[name][0], outputs[name][0].outputIndex(outputs[name][1]))
    subnet.layoutChildren()

    asset = subnet.createDigitalAsset(name=NODE_TYPE, hda_file_name=hda_path, description=LABEL,
                                      ignore_external_references=True)
    definition = asset.type().definition()
    definition.setParmTemplateGroup(parm_group())
    definition.setIcon("$CYCLES_ICON")
    definition.addSection("Tools.shelf", TOOL_XML)
    node_help.add_help(definition, lambda: node_help.hda_wiki(
        definition, LABEL, "vop", "Wet surface, puddles and rain ripples for a Cycles material.",
        HELP))
    definition.save(hda_path)
    print("[wetness2hda] Wrote %s" % hda_path)


if __name__ == "__main__":
    main()
