#!/usr/bin/env hython
"""
Generate the Cycles Brushed Metal LOP.

Usage:
    hython cyclesbrushedmetal2hda.py --hda-install-dir <output_dir>

The node authors a brushed metal material from standard Cycles nodes and optionally assigns it: a
Metallic BSDF and one noise, stretched along the brush lines, for the roughness and the normal.

The Tangent node cannot give the direction of a round brush: its Radial mode turns around the
middle of the object's bounding box, not of the UV map. Normal Map nodes turn a direction in UV
space into one on the surface instead, also with mirrored UVs. They tilt the normal as well: unlike
a Bump node that does not depend on the size of the UV map on the object.
"""

import argparse
import os
import sys

import hou

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import node_help  # noqa: E402

NODE_TYPE = "cyclesbrushedmetal"
LABEL = "Cycles Brushed Metal"


def log(message):
    print("[cyclesbrushedmetal2hda] " + message)


TOOL_XML = """<?xml version="1.0" encoding="UTF-8"?>
<shelfDocument>
  <tool name="$HDA_DEFAULT_TOOL" label="$HDA_LABEL" icon="$HDA_ICON">
    <toolMenuContext name="viewer">
      <contextNetType>LOP</contextNetType>
    </toolMenuContext>
    <toolMenuContext name="network">
      <contextOpType>$HDA_TABLE_AND_NAME</contextOpType>
    </toolMenuContext>
    <toolSubmenu>Cycles/Materials</toolSubmenu>
    <script scriptType="python"><![CDATA[import loptoolutils

loptoolutils.genericTool(kwargs, '$HDA_NAME')]]></script>
  </tool>
</shelfDocument>
"""


# Authors the material. The Assign Material LOP after it binds it.
AUTHOR_SCRIPT = """import math

import hou
from pxr import Sdf, Usd, UsdShade

top = hou.pwd().parent()
# Values of animated parameters are time samples: a ROP merges the frames of a sequence.
animated = any(p.isTimeDependent() for p in top.parms())
when = Usd.TimeCode(hou.frame()) if animated else Usd.TimeCode.Default()
path = top.evalParm("materialpath")
material = UsdShade.Material.Define(hou.pwd().editableStage(), path)
T = Sdf.ValueTypeNames
VECTOR = T.Vector3f


def shader(name, node_id, inputs, output, output_type):
    s = UsdShade.Shader.Define(material.GetPrim().GetStage(), path + "/" + name)
    s.CreateIdAttr(node_id)
    for input_name, value_type, value in inputs:
        if isinstance(value, UsdShade.Output):
            s.CreateInput(input_name, value_type).ConnectToSource(value)
        else:
            s.CreateInput(input_name, value_type).Set(
                value, Usd.TimeCode.Default() if isinstance(value, str) else when)
    return s.CreateOutput(output, output_type)


def vector_math(name, operation, *vectors, output="vector"):
    inputs = [("math_type", T.String, operation)]
    inputs += [("vector%d" % (i + 1), VECTOR, v) for i, v in enumerate(vectors)]
    return shader(name, "cycles_vector_math", inputs, output,
                  T.Float if output == "value" else VECTOR)


def map_noise(name, low, high):
    # The noise is nearly always between 0.25 and 0.75.
    return shader(name, "cycles_map_range", [
        ("value", T.Float, noise), ("from_min", T.Float, 0.25), ("from_max", T.Float, 0.75),
        ("to_min", T.Float, low), ("to_max", T.Float, high), ("clamp", T.Bool, True),
    ], "result", T.Float)


def surface_direction(name, color):
    # From the UV map's tangent space to the surface.
    return shader(name, "cycles_normal_map", [("color", T.Color3f, color)], "normal", T.Normal3f)


scale = top.evalParm("linescale")
strength = top.evalParm("linestrength")
roughness = top.evalParm("roughness")

uv = shader("uv", "cycles_texture_coordinate", [], "UV", T.Point3f)
# across: direction in UV space across the brush lines. position: noise position, which changes
# quickly across the lines and slowly along them.
if top.parm("pattern").evalAsString() == "radial":
    from_center = vector_math("from_center", "subtract", uv, (0.5, 0.5, 0.0))
    across = vector_math("across", "normalize", from_center)
    radius = vector_math("radius", "length", from_center, output="value")
    ring = shader("ring", "cycles_combine_xyz", [
        ("x", T.Float, 0.0), ("y", T.Float, 0.0), ("z", T.Float, radius)], "vector", VECTOR)
    position = vector_math("line_position", "multiply_add", ring, (0.0, 0.0, scale), across)
else:
    angle = math.radians(top.evalParm("angle"))
    c, s = math.cos(angle), math.sin(angle)
    across = (-s, c, 0.0)
    position = shader("line_position", "cycles_combine_xyz", [
        ("x", T.Float, vector_math("along_lines", "dot_product", uv,
                                   (0.01 * scale * c, 0.01 * scale * s, 0.0), output="value")),
        ("y", T.Float, vector_math("across_lines", "dot_product", uv,
                                   (-scale * s, scale * c, 0.0), output="value")),
        ("z", T.Float, 0.0)], "vector", VECTOR)
noise = shader("lines", "cycles_noise_texture", [
    ("vector", T.Point3f, position), ("scale", T.Float, 1.0)], "fac", T.Float)

tilt = map_noise("line_tilt", -0.05 * strength, 0.05 * strength)
normal = surface_direction("line_normal", vector_math(
    "line_normal_color", "multiply_add", across, tilt, (0.5, 0.5, 1.0)))
# The Metallic BSDF is rougher along its tangent, brushed metal across the lines.
tangent = surface_direction("across_tangent", vector_math(
    "across_tangent_color", "multiply_add", across, (0.5, 0.5, 0.5), (0.5, 0.5, 0.5)))


def math_node(name, operation, value1, value2):
    return shader(name, "cycles_math", [
        ("math_type", T.String, operation), ("value1", T.Float, value1),
        ("value2", T.Float, value2)], "value", T.Float)


# No anisotropy without UVs (0, 0 everywhere), nor where the direction is zero or the normal, as on
# curves: the Metallic BSDF would divide by zero.
side = vector_math("side", "cross_product", tangent,
                   shader("geometry", "cycles_geometry", [], "normal", T.Normal3f))
has_direction = math_node("has_direction", "greater_than",
                          vector_math("side_length", "length", side, output="value"), 0.5)
has_uv = math_node("has_uv", "greater_than",
                   vector_math("uv_length", "length", uv, output="value"), 0.0)
anisotropy = math_node("anisotropy", "multiply", top.evalParm("anisotropy"),
                       math_node("can_stretch", "multiply", has_direction, has_uv))

surface = shader("metal", "cycles_metallic_bsdf", [
    ("color", T.Color3f, top.evalParmTuple("color")),
    ("edge_tint", T.Color3f, (1.0, 1.0, 1.0)),
    ("roughness", T.Float, map_noise("line_roughness", roughness * (1.0 - 0.5 * strength),
                                     roughness * (1.0 + 0.5 * strength))),
    ("anisotropy", T.Float, anisotropy),
    ("tangent", VECTOR, tangent),
    ("normal", T.Normal3f, normal),
], "BSDF", T.Token)
material.CreateOutput("cycles:surface", T.Token).ConnectToSource(surface)
"""


def parameters(assign):
    group = hou.ParmTemplateGroup()

    def slider(name, label, value, help, high=1.0, strict_high=True, **kwargs):
        return hou.FloatParmTemplate(name, label, 1, default_value=(value,), min=0.0, max=high,
                                     min_is_strict=True, max_is_strict=strict_high, help=help,
                                     **kwargs)

    group.append(hou.StringParmTemplate(
        "materialpath", "Material Path", 1, default_value=("/materials/$OS",),
        help="Brushed metal material to create."))
    pattern = assign.parm("primpattern1").parmTemplate()
    pattern.setName("primpattern")
    pattern.setLabel("Assign To")
    pattern.setDefaultValue(("",))
    pattern.setDefaultExpression(("",))
    pattern.setConditional(hou.parmCondType.DisableWhen, "")
    pattern.setHelp("Primitives that get the material. Empty: only create the material.")
    group.append(pattern)
    group.append(hou.SeparatorParmTemplate("sep1"))

    group.append(hou.FloatParmTemplate(
        "color", "Metal Color", 3, default_value=(0.6, 0.6, 0.6), min=0, max=1,
        look=hou.parmLook.ColorSquare, naming_scheme=hou.parmNamingScheme.RGBA,
        help="Color of the reflection."))
    group.append(slider("roughness", "Roughness", 0.35, "Roughness of the metal."))
    group.append(slider(
        "anisotropy", "Anisotropy", 0.8,
        "How much highlights stretch across the brush lines. 0: round highlights."))
    group.append(hou.MenuParmTemplate(
        "pattern", "Brush Pattern", ("linear", "radial"), ("Linear", "Radial"), default_value=0,
        store_default_value_as_string=True,
        help="Linear: straight lines in the UV map. Radial: circles around the middle of the UV "
             "map (0.5, 0.5), for turned parts."))
    group.append(hou.FloatParmTemplate(
        "angle", "Brush Angle", 1, default_value=(0.0,), min=-180, max=180,
        disable_when="{ pattern == radial }",
        help="Direction of straight lines in the UV map, in degrees: 0 along U, 90 along V."))
    group.append(slider(
        "linescale", "Line Scale", 200.0, "About how many brush lines there are across the UV map. "
        "Use fewer for objects far from the camera.", high=1000.0, strict_high=False))
    group.append(slider(
        "linestrength", "Line Strength", 0.5,
        "How much the lines change the roughness and tilt the surface. 0: no visible lines."))
    return group


def check(node):
    """The authored material in both patterns and the assignment."""
    path = "/materials/%s" % node.name()

    def prim(shader):
        return node.stage().GetPrimAtPath(path + "/" + shader)

    def expect(condition, message):
        if not condition:
            raise RuntimeError(message)

    material = node.stage().GetPrimAtPath(path)
    expect(material and material.GetAttribute("outputs:cycles:surface").HasAuthoredConnections(),
           "outputs:cycles:surface not connected")
    for name in ("roughness", "anisotropy", "tangent", "normal"):
        expect(prim("metal").GetAttribute("inputs:" + name).HasAuthoredConnections(),
               "%s not connected" % name)
    expect(not node.stage().GetPrimAtPath("/panel").GetRelationship("material:binding"),
           "Assigned without a pattern")
    node.parm("primpattern").set("/nothing")
    node.cook(True)
    expect(node.warnings(), "No warning about a pattern without primitives")
    node.parm("primpattern").set("/panel")
    binding = node.stage().GetPrimAtPath("/panel").GetRelationship("material:binding")
    targets = [str(t) for t in binding.GetTargets()]
    expect(targets == [path], "Material not assigned: %s" % targets)

    node.parm("angle").setExpression("45 * $F")
    hou.setFrame(2)
    across = prim("across_tangent_color").GetAttribute("inputs:vector1")
    expect(across.GetTimeSamples() == [2.0], "An animated value is no time sample")
    hou.setFrame(1)
    node.parm("angle").deleteAllKeyframes()
    node.parm("angle").set(90.0)
    across = prim("across_tangent_color").GetAttribute("inputs:vector1").Get()
    expect(abs(across[0] + 1.0) < 1e-5 and abs(across[1]) < 1e-5,
           "Lines along V: wrong direction %s" % across)
    node.parm("pattern").set("radial")
    expect(prim("across") and
           prim("across_tangent_color").GetAttribute("inputs:vector1").HasAuthoredConnections(),
           "Radial pattern has no direction from the center")
    expect(not node.errors() and not node.warnings(), "Node has errors or warnings")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hda-install-dir", required=True, help="Directory to write the HDA to")
    args = parser.parse_args()

    os.makedirs(args.hda_install_dir, exist_ok=True)
    hda_path = os.path.join(args.hda_install_dir, "cycles-brushedmetal.hda")

    # Start from scratch, also when an earlier install of the node is loaded.
    lop_type = hou.lopNodeTypeCategory().nodeTypes().get(NODE_TYPE)
    if lop_type:
        for definition in lop_type.allInstalledDefinitions():
            hou.hda.uninstallFile(definition.libraryFilePath(), change_oplibraries_file=False)
    if os.path.exists(hda_path):
        os.remove(hda_path)

    stage = hou.node("/stage")
    subnet = stage.createNode("subnet", NODE_TYPE)
    script = subnet.createNode("pythonscript", "brushed_metal_material")
    script.parm("python").set(AUTHOR_SCRIPT)
    script.setInput(0, subnet.indirectInputs()[0])
    assign = subnet.createNode("assignmaterial", "assign")
    assign.setInput(0, script)
    group = parameters(assign)
    assign.parm("primpattern1").setExpression('chs("../primpattern")', hou.exprLanguage.Hscript)
    assign.parm("matspecpath1").setExpression('chs("../materialpath")', hou.exprLanguage.Hscript)
    assign.parm("enable1").setExpression('strcmp(chs("../primpattern"), "") != 0',
                                         hou.exprLanguage.Hscript)
    outputs = [c for c in subnet.children() if c.type().name() == "output"]
    output = outputs[0] if outputs else subnet.createNode("output", "output0")
    output.setInput(0, assign)
    subnet.layoutChildren()

    hda_node = subnet.createDigitalAsset(
        name=NODE_TYPE, hda_file_name=hda_path, description=LABEL,
        min_num_inputs=0, max_num_inputs=1, ignore_external_references=True)
    definition = hda_node.type().definition()
    definition.setParmTemplateGroup(group)
    definition.setIcon("$CYCLES_ICON")
    definition.addSection("Tools.shelf", TOOL_XML)
    # Shows its warning about a pattern without primitives on this node.
    definition.addSection("MessageNodes", "assign")
    definition.setExtraFileOption("UnlockOnCreate", False)
    node_help.add_help(definition, lambda: node_help.hda_wiki(
        definition, LABEL, "lop", "A brushed metal material with procedural brush lines.",
        ["Creates a Cycles material for brushed metal, and assigns it if you want: straight brush "
         "lines, or circles as on a turned part. The object needs UVs.", "",
         "See %s." % node_help.manual_link("Brushed metal", "materials.md#brushed-metal")]), log)
    definition.save(hda_path)

    hou.hda.installFile(hda_path, change_oplibraries_file=False)
    grid = stage.createNode("mesh")
    grid.parm("primpath").set("/panel")
    test = stage.createNode(NODE_TYPE)
    test.setInput(0, grid)
    check(test)
    log("Wrote %s" % hda_path)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        import traceback
        traceback.print_exc()
        log("Error: %s" % e)
        sys.exit(1)
