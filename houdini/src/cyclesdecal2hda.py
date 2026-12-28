#!/usr/bin/env hython
"""
Generate the Cycles Decal LOP.

Usage:
    hython cyclesdecal2hda.py --hda-install-dir <output_dir>

The node authors an orthographic camera with "primvars:cycles:decal:<setting>" primvars, which the
Cycles render delegate projects on the surfaces inside its window and clipping range
(hydra/decal.cpp). Other renderers see a camera that they do not use.
"""

import argparse
import os
import sys

import hou

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import node_help  # noqa: E402

NODE_TYPE = "cyclesdecal"
LABEL = "Cycles Decal"


def log(message):
    print("[cyclesdecal2hda] " + message)


TOOL_XML = """<?xml version="1.0" encoding="UTF-8"?>
<shelfDocument>
  <tool name="$HDA_DEFAULT_TOOL" label="$HDA_LABEL" icon="$HDA_ICON">
    <toolMenuContext name="viewer">
      <contextNetType>LOP</contextNetType>
    </toolMenuContext>
    <toolMenuContext name="network">
      <contextOpType>$HDA_TABLE_AND_NAME</contextOpType>
    </toolMenuContext>
    <toolSubmenu>Cycles/Effects</toolSubmenu>
    <script scriptType="python"><![CDATA[import loptoolutils

loptoolutils.genericTool(kwargs, '$HDA_NAME')]]></script>
  </tool>
</shelfDocument>
"""

# The Transformer handle of the viewport moves and turns the decal. Houdini does not bind its scale to
# the size and the depth.
HANDLE = "".join('    bindhandle %s lopxform "Transformer" %s ""\n' % pair for pair in (
    ("tx", "tx"), ("ty", "ty"), ("tz", "tz"), ("rx", "rx"), ("ry", "ry"), ("rz", "rz")))

AUTHOR_SCRIPT = """import hou
from pxr import Gf, Sdf, Tf, Usd, UsdGeom

node = hou.pwd()
top = node.parent()
stage = node.editableStage()
T = Sdf.ValueTypeNames
# Values of animated parameters are time samples: a ROP merges the frames of a sequence.
animated = any(p.isTimeDependent() for p in top.parms())
when = Usd.TimeCode(hou.frame()) if animated else Usd.TimeCode.Default()

path = Sdf.Path(top.evalParm("primpath"))
if not path.IsAbsoluteRootOrPrimPath() or path == Sdf.Path.absoluteRootPath:
    raise hou.NodeError("Not a path of a primitive: %s" % top.evalParm("primpath"))
for parent in path.GetParentPath().GetPrefixes():
    if not stage.GetPrimAtPath(parent):
        UsdGeom.Xform.Define(stage, parent)

camera = UsdGeom.Camera.Define(stage, path)
prim = camera.GetPrim()
transform = hou.hmath.buildTransform({"translate": top.evalParmTuple("t"),
                                      "rotate": top.evalParmTuple("r")})
camera.MakeMatrixXform().Set(Gf.Matrix4d(transform.asTupleOfTuples()), when)
camera.CreateProjectionAttr("orthographic")
# Apertures are in tenths of a scene unit.
camera.CreateHorizontalApertureAttr().Set(top.evalParm("sizex") * 10.0, when)
camera.CreateVerticalApertureAttr().Set(top.evalParm("sizey") * 10.0, when)
camera.CreateClippingRangeAttr().Set(Gf.Vec2f(0.0, top.evalParm("depth")), when)
prim.CreateAttribute("houdini:inviewermenu", T.Bool, False, Sdf.VariabilityUniform).Set(False)

primvars = UsdGeom.PrimvarsAPI(prim)


def setting(name, value_type, value):
    primvars.CreatePrimvar("cycles:decal:" + name, value_type, "constant").Set(value, when)


primvars.CreatePrimvar("cycles:decal:enable", T.Bool, "constant").Set(True)
for name in ("opacity", "color_amount", "metallic", "roughness", "roughness_amount",
             "normal_strength", "depth_fade", "angle_limit", "angle_fade"):
    setting(name, T.Float, top.evalParm(name))
setting("color", T.Color3f, Gf.Vec3f(top.evalParmTuple("color")))
setting("both_sides", T.Bool, bool(top.evalParm("both_sides")))
setting("order", T.Int, top.evalParm("order"))
for name in ("color_map", "mask_map", "roughness_map", "normal_map"):
    if top.evalParm(name):
        setting(name, T.Asset, Sdf.AssetPath(top.evalParm(name)))

# The objects that take the decal are marked with a primvar of its name.
pattern = top.evalParm("objects").strip()
if pattern:
    link = "cycles:decal:link:" + Tf.MakeValidIdentifier(str(path)[1:])
    primvars.CreatePrimvar("cycles:decal:link", T.String, "constant").Set(link)
    rule = hou.LopSelectionRule()
    rule.setPathPattern(pattern)
    objects = [stage.GetPrimAtPath(p) for p in rule.expandedPaths(stage=stage)]
    copies = [p for p in objects if p.IsInstanceProxy()]
    objects = [p for p in objects if not p.IsInstanceProxy()]
    for item in objects:
        UsdGeom.PrimvarsAPI(item).CreatePrimvar(link, T.Float, "constant").Set(1.0)
    if copies:
        node.addWarning("Objects inside of instances can not be marked, name the instance: %s" %
                        copies[0].GetPath())
    elif not objects:
        node.addWarning("No objects match, nothing takes the decal: %s" % pattern)
"""


def parameters(pattern):
    group = hou.ParmTemplateGroup()

    def float_parm(name, label, value, high, help, low=0.0, strict_low=True, strict_high=False,
                   **kwargs):
        return hou.FloatParmTemplate(name, label, 1, default_value=(value,), min=low, max=high,
                                     min_is_strict=strict_low, max_is_strict=strict_high,
                                     help=help, **kwargs)

    def image_parm(name, label, help):
        return hou.StringParmTemplate(
            name, label, 1, string_type=hou.stringParmType.FileReference,
            file_type=hou.fileType.Image, help=help,
            tags={"filechooser_mode": "read", "filechooser_pattern": "$IMG"})

    group.append(hou.StringParmTemplate(
        "primpath", "Primitive Path", 1, default_value=("/decals/$OS",),
        help="Camera to create, the projector of the decal."))
    pattern.setName("objects")
    pattern.setLabel("Objects")
    pattern.setDefaultValue(("",))
    pattern.setDefaultExpression(("",))
    pattern.setConditional(hou.parmCondType.DisableWhen, "")
    pattern.setHelp("Objects that take the decal. Empty: everything inside of its box. The node "
                    "marks them with a primvar, so they must come before it in the network.")
    group.append(pattern)
    group.append(hou.SeparatorParmTemplate("sep1"))

    box = hou.FolderParmTemplate("box_folder", "Box", folder_type=hou.folderType.Simple)
    xyzw = hou.parmNamingScheme.XYZW
    box.addParmTemplate(hou.FloatParmTemplate(
        "t", "Translate", 3, default_value=(0, 0, 0), min=-1, max=1, naming_scheme=xyzw,
        help="Middle of the front of the box. The decal is projected from there along -Z, and its "
             "image has X to the right and Y up."))
    box.addParmTemplate(hou.FloatParmTemplate(
        "r", "Rotate", 3, default_value=(0, 0, 0), min=0, max=360, naming_scheme=xyzw,
        help="Rotation of the box in degrees, in the order X, Y, Z."))
    box.addParmTemplate(hou.FloatParmTemplate(
        "size", "Size", 2, default_value=(1, 1), min=0.001, max=10, min_is_strict=True,
        naming_scheme=xyzw, help="Width and height of the image in scene units."))
    box.addParmTemplate(float_parm(
        "depth", "Depth", 1.0, 10, "Length of the box in scene units. Surfaces behind it do not "
        "get the decal, so keep it from going through to the other side of thin objects.",
        low=0.001))
    group.append(box)

    look = hou.FolderParmTemplate("look_folder", "Decal", folder_type=hou.folderType.Simple)
    look.addParmTemplate(float_parm(
        "opacity", "Opacity", 1.0, 1, "Amount of the whole decal. 0 turns it off.",
        strict_high=True))
    look.addParmTemplate(image_parm(
        "color_map", "Color Map", "Color image. Its alpha is part of the mask of the decal, also "
        "for the roughness and the normal. Leave a transparent border around the picture: the box "
        "cuts the image hard."))
    look.addParmTemplate(hou.FloatParmTemplate(
        "color", "Color", 3, default_value=(1, 1, 1), min=0, max=1,
        look=hou.parmLook.ColorSquare, naming_scheme=hou.parmNamingScheme.RGBA,
        help="Color of the decal, multiplies the Color Map."))
    look.addParmTemplate(image_parm(
        "mask_map", "Mask Map", "Where the decal is: the red channel, read as data, multiplies the "
        "alpha of the Color Map."))
    look.addParmTemplate(float_parm(
        "color_amount", "Color Amount", 1.0, 1, "How much the color covers that of the material. 0 "
        "for a decal that only changes the roughness or the normal.", strict_high=True))
    look.addParmTemplate(float_parm(
        "metallic", "Metallic", 0.0, 1, "The decal covers metal and glass like paint, by the Color "
        "Amount: the surface gets this metallic and is not transparent. 1 for metal foil.",
        strict_high=True))
    look.addParmTemplate(float_parm(
        "roughness_amount", "Roughness Amount", 0.0, 1, "How much the decal changes the roughness. "
        "0 keeps that of the material.", strict_high=True))
    look.addParmTemplate(float_parm(
        "roughness", "Roughness", 0.5, 1, "Roughness of the decal without a Roughness Map.",
        strict_high=True))
    look.addParmTemplate(image_parm(
        "roughness_map", "Roughness Map", "Roughness of the decal: the red channel, read as "
        "data."))
    look.addParmTemplate(image_parm(
        "normal_map", "Normal Map", "Tangent space normal map with +Y up, added to the bumps of "
        "the material."))
    look.addParmTemplate(float_parm(
        "normal_strength", "Normal Strength", 1.0, 2, "Strength of the Normal Map.",
        strict_low=False))
    look.addParmTemplate(hou.IntParmTemplate(
        "order", "Order", 1, default_value=(0,), min=-10, max=10, help="Where decals overlap, the "
        "one of higher order is on top. Of equal ones, the last by primitive path."))
    group.append(look)

    limits = hou.FolderParmTemplate("limits_folder", "Limits", folder_type=hou.folderType.Simple)
    limits.addParmTemplate(float_parm(
        "depth_fade", "Depth Fade", 0.1, 0.5, "Part of the depth over which the decal fades at "
        "both ends of the box.", strict_high=True))
    limits.addParmTemplate(float_parm(
        "angle_limit", "Angle Limit", 80.0, 180, "No decal where the surface turns away from the "
        "projector by more degrees than this, where the image would be stretched.",
        strict_high=True))
    limits.addParmTemplate(float_parm(
        "angle_fade", "Angle Fade", 10.0, 90, "Degrees before the Angle Limit over which the decal "
        "fades."))
    limits.addParmTemplate(hou.ToggleParmTemplate(
        "both_sides", "Both Sides", default_value=False, help="Also project on surfaces that face "
        "away from the projector, for example the back of an object inside of the box."))
    group.append(limits)
    return group


def check(node):
    """The projector, its settings and the marked objects."""
    def expect(condition, message):
        if not condition:
            raise RuntimeError(message)

    dialog = node.type().definition().sections()["DialogScript"].contents()
    expect(dialog.count("bindhandle") == HANDLE.count("bindhandle"), "The viewport handle is lost")

    path = "/decals/%s" % node.name()

    def value(name):
        return node.stage().GetPrimAtPath(path).GetAttribute(name).Get(hou.frame())

    node.parmTuple("size").set((2.0, 0.5))
    node.parmTuple("t").set((1.0, 2.0, 3.0))
    expect(node.stage().GetPrimAtPath(path).GetTypeName() == "Camera", "No camera")
    expect(value("projection") == "orthographic" and value("horizontalAperture") == 20.0 and
           value("verticalAperture") == 5.0 and tuple(value("clippingRange")) == (0.0, 1.0),
           "Wrong box")
    expect(tuple(value("xformOp:transform").ExtractTranslation()) == (1.0, 2.0, 3.0),
           "Wrong transform")
    expect(value("primvars:cycles:decal:enable") is True, "Not marked as a decal")
    expect(value("primvars:cycles:decal:color_map") is None, "An empty Color Map is authored")
    expect(value("primvars:cycles:decal:link") is None, "Linked without Objects")

    node.parm("objects").set("/nothing")
    node.cook(True)
    messages = [m for c in node.allSubChildren() for m in c.warnings()] + list(node.warnings())
    expect(messages, "No warning about a pattern without objects")
    node.parm("objects").set("/wall")
    link = value("primvars:cycles:decal:link")
    marked = node.stage().GetPrimAtPath("/wall").GetAttribute("primvars:" + link)
    expect(marked and marked.Get() == 1.0, "The object is not marked")

    node.parm("tx").setExpression("$F")
    hou.setFrame(2)
    samples = node.stage().GetPrimAtPath(path).GetAttribute("xformOp:transform").GetTimeSamples()
    expect(samples == [2.0], "An animated value is no time sample")
    hou.setFrame(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hda-install-dir", required=True, help="Directory to write the HDA to")
    args = parser.parse_args()

    os.makedirs(args.hda_install_dir, exist_ok=True)
    hda_path = os.path.join(args.hda_install_dir, "cycles-decal.hda")

    # Start from scratch, also when an earlier install of the node is loaded.
    lop_type = hou.lopNodeTypeCategory().nodeTypes().get(NODE_TYPE)
    if lop_type:
        for definition in lop_type.allInstalledDefinitions():
            hou.hda.uninstallFile(definition.libraryFilePath(), change_oplibraries_file=False)
    if os.path.exists(hda_path):
        os.remove(hda_path)

    stage = hou.node("/stage")
    assign = stage.createNode("assignmaterial")
    group = parameters(assign.parm("primpattern1").parmTemplate())
    assign.destroy()

    subnet = stage.createNode("subnet", NODE_TYPE)
    script = subnet.createNode("pythonscript", "decal")
    script.parm("python").set(AUTHOR_SCRIPT)
    script.setInput(0, subnet.indirectInputs()[0])
    outputs = [c for c in subnet.children() if c.type().name() == "output"]
    output = outputs[0] if outputs else subnet.createNode("output", "output0")
    output.setInput(0, script)
    subnet.layoutChildren()

    hda_node = subnet.createDigitalAsset(
        name=NODE_TYPE, hda_file_name=hda_path, description=LABEL,
        min_num_inputs=0, max_num_inputs=1, ignore_external_references=True)
    definition = hda_node.type().definition()
    definition.setParmTemplateGroup(group)
    dialog = definition.sections()["DialogScript"]
    before, found, after = dialog.contents().partition("    inputlabel")
    if not found:
        raise RuntimeError("No place for the handle in the dialog script")
    dialog.setContents(before + HANDLE + found + after)
    definition.setIcon("$CYCLES_ICON")
    definition.addSection("Tools.shelf", TOOL_XML)
    # Shows its warning about a pattern without objects on this node.
    definition.addSection("MessageNodes", "decal")
    definition.setExtraFileOption("UnlockOnCreate", False)
    node_help.add_help(definition, lambda: node_help.hda_wiki(
        definition, LABEL, "lop", "Projects an image on the surfaces inside of a box.",
        ["Puts stickers, dirt, prints or damage on objects, over their own materials and without "
         "UVs: color, roughness and a normal map. The materials stay as they are. Move the box in "
         "the viewport so that the surface is inside of it.", "",
         "The projector is an orthographic camera. Only Cycles shows the decal.", "",
         "See %s." % node_help.manual_link("Decals", "materials.md#decals")]), log)
    definition.save(hda_path)

    hou.hda.installFile(hda_path, change_oplibraries_file=False)
    mesh = stage.createNode("mesh")
    mesh.parm("primpath").set("/wall")
    test = stage.createNode(NODE_TYPE)
    test.setInput(0, mesh)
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
