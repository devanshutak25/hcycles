#!/usr/bin/env hython
"""
Generate the Cycles Render Settings LOP.

Usage:
    hython cyclesrendersettings2hda.py --json <render_settings.json> --ds-dir <soho/parameters>
        --hda-install-dir <output_dir>

Like the Karma Render Settings LOP, this creates the render settings, render product and render
var prims for rendering with Cycles in one node: output picture, camera and resolution at the top,
and the Cycles render settings below, laid out like Blender's Cycles render properties (the same
layout as the Cycles tab of the Render Settings LOP, see rendersettings2ds.py). Unlike that tab,
every setting is authored, so the node fully defines the render.

Inside, it is a Render Var, Render Product and Render Settings LOP with their parameters
referencing the parameters of the node. --ds-dir is the directory with HdCyclesPlugin_Global.ds,
which provides the Cycles parameters of the inner Render Settings LOP.
"""

import argparse
import os
import sys

import hou

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import node_help  # noqa: E402
import rendersettings2ds  # noqa: E402

NODE_TYPE = "cyclesrendersettings"
LABEL = "Cycles Render Settings"


def log(message):
    print("[cyclesrendersettings2hda] " + message)


TOOL_XML = """<?xml version="1.0" encoding="UTF-8"?>
<shelfDocument>
  <tool name="$HDA_DEFAULT_TOOL" label="$HDA_LABEL" icon="$HDA_ICON">
    <toolMenuContext name="viewer">
      <contextNetType>LOP</contextNetType>
    </toolMenuContext>
    <toolMenuContext name="network">
      <contextOpType>$HDA_TABLE_AND_NAME</contextOpType>
    </toolMenuContext>
    <toolSubmenu>Cycles</toolSubmenu>
    <toolSubmenu>Render</toolSubmenu>
    <script scriptType="python"><![CDATA[import loptoolutils

loptoolutils.genericTool(kwargs, '$HDA_NAME')]]></script>
  </tool>
</shelfDocument>
"""


# Converts nodes saved before the Fast GI settings (HDA version 2) when a scene is loaded: their
# integrator AO sockets (rendersettings2ds.LEGACY_SETTINGS, kept as invisible parameters) become
# the Fast GI settings, which the node always authors.
SYNC_NODE_VERSION = """import hou
if not kwargs["old_version"]:
    node = kwargs["node"]

    def parm(name):
        return node.parm(hou.text.encodeParm(name))

    bounces = parm("cycles:integrator:ao_bounces").eval()
    factor = parm("cycles:integrator:ao_factor").eval()
    additive = parm("cycles:integrator:ao_additive_factor").eval()
    if additive > 0 or (factor > 0 and bounces > 0):
        parm("cycles:fast_gi").set(True)
        parm("cycles:fast_gi_method").set("add" if additive > 0 else "replace")
        parm("cycles:ao_factor").set(additive if additive > 0 else factor)
        if bounces > 0:
            parm("cycles:ao_bounces").set(bounces)
    for name in %r:
        parm(name).revertToDefaults()
"""


def ensure_cycles_parms(node, ds_dir):
    """Make sure the Render Settings LOP has the Cycles tab, also when Houdini does not know
    the Cycles renderer yet in this session."""
    probe = hou.text.encodeParm("cycles:samples")
    if node.parm(probe) is None:
        import loputils
        loputils.addDialogScriptFolder(
            os.path.join(ds_dir, "HdCyclesPlugin_Global.ds").replace("\\", "/"), node, "Cycles")
    if node.parm(probe) is None:
        raise RuntimeError("Render Settings LOP has no Cycles parameters")


# Render passes, laid out like Blender's view layer passes: (folder, [(row, [(parm, label,
# [render var (name, source, source type, data type)])])]). Data and light passes have Blender's
# names. Light path expressions have the names of Karma's AOVs and include the albedo, like
# Karma's; Blender's light passes are divided by the color pass. Passes that hold data, not
# colors, have float types: husk converts color types from the OCIO scene_linear role to the
# output color space when saving (wrong for positions, IDs, ... unless scene_linear is the
# output space).
AOV_FOLDERS = [
    ("Data", [
        ("Include", [
            ("aov_depth", "Z", [("Depth", "depth", "raw", "float")]),
            ("aov_mist", "Mist", [("Mist", "mist", "raw", "float")]),
            ("aov_position", "Position", [("Position", "position", "raw", "float3")]),
            ("aov_normal", "Normal", [("Normal", "normal", "raw", "float3")]),
            ("aov_vector", "Vector", [("Vector", "motion", "raw", "float4")]),
            ("aov_uv", "UV", [("UV", "uv", "raw", "float3")]),
            ("aov_denoising", "Denoising Data", [
                ("Denoising Normal", "denoising_normal", "raw", "float3"),
                ("Denoising Albedo", "denoising_albedo", "raw", "color3f"),
                ("Denoising Depth", "denoising_depth", "raw", "float")]),
        ]),
        ("Indexes", [
            ("aov_object_index", "Object Index", [("IndexOB", "object_id", "raw", "float")]),
            ("aov_material_index", "Material Index",
             [("IndexMA", "material_id", "raw", "float")]),
        ]),
        ("Debug", [
            ("aov_sample_count", "Sample Count",
             [("Debug Sample Count", "sample_count", "raw", "float")]),
            # CPU only, like Blender's (milliseconds per pixel)
            ("aov_render_time", "Render Time",
             [("Debug Render Time", "render_time", "raw", "float")]),
            # Rays traced per pixel, summed over the samples (CPU and GPU)
            ("aov_ray_count", "Ray Count", [("Debug Ray Count", "ray_count", "raw", "float")]),
            ("aov_indirect_ray_count", "Indirect Ray Count",
             [("Debug Indirect Ray Count", "indirect_ray_count", "raw", "float")]),
        ]),
    ]),
    ("Light", [
        ("Diffuse", [
            ("aov_diffuse_direct", "Direct", [("DiffDir", "diffuse_direct", "raw", "color3f")]),
            ("aov_diffuse_indirect", "Indirect",
             [("DiffInd", "diffuse_indirect", "raw", "color3f")]),
            ("aov_diffuse_color", "Color", [("DiffCol", "diffuse_color", "raw", "color3f")]),
        ]),
        ("Glossy", [
            ("aov_glossy_direct", "Direct", [("GlossDir", "glossy_direct", "raw", "color3f")]),
            ("aov_glossy_indirect", "Indirect",
             [("GlossInd", "glossy_indirect", "raw", "color3f")]),
            ("aov_glossy_color", "Color", [("GlossCol", "glossy_color", "raw", "color3f")]),
        ]),
        ("Transmission", [
            ("aov_transmission_direct", "Direct",
             [("TransDir", "transmission_direct", "raw", "color3f")]),
            ("aov_transmission_indirect", "Indirect",
             [("TransInd", "transmission_indirect", "raw", "color3f")]),
            ("aov_transmission_color", "Color",
             [("TransCol", "transmission_color", "raw", "color3f")]),
        ]),
        ("Volume", [
            ("aov_volume_direct", "Direct", [("VolumeDir", "volume_direct", "raw", "color3f")]),
            ("aov_volume_indirect", "Indirect",
             [("VolumeInd", "volume_indirect", "raw", "color3f")]),
            # Blender's debug passes of volume path guiding and null scattering
            ("aov_volume_scatter", "Scatter",
             [("VolumeScatter", "volume_scatter", "raw", "float")]),
            ("aov_volume_transmit", "Transmit",
             [("VolumeTransmit", "volume_transmit", "raw", "float")]),
            ("aov_volume_majorant", "Majorant",
             [("VolumeMajorant", "volume_majorant", "raw", "float")]),
        ]),
        ("Other", [
            ("aov_emission", "Emission", [("Emit", "emission", "raw", "color3f")]),
            ("aov_environment", "Environment", [("Env", "background", "raw", "color3f")]),
            ("aov_ao", "Ambient Occlusion", [("AO", "ao", "raw", "color3f")]),
            ("aov_shadow_catcher", "Shadow Catcher",
             [("Shadow Catcher", "shadow_catcher", "raw", "color3f")]),
        ]),
    ]),
    ("Light Path Expressions", [
        ("Beauty", [
            ("aov_lpe_beautyunshadowed", "Unshadowed",
             [("beautyunshadowed", "unoccluded;C.*[LO]", "lpe", "color3f")]),
            ("aov_lpe_shadow", "Shadow", [("shadow", "shadow;C.*[LO]", "lpe", "color3f")]),
        ]),
        ("Diffuse", [
            ("aov_lpe_combineddiffuse", "Combined",
             [("combineddiffuse", "C<RD>.*L", "lpe", "color3f")]),
            ("aov_lpe_directdiffuse", "Direct", [("directdiffuse", "C<RD>L", "lpe", "color3f")]),
            ("aov_lpe_indirectdiffuse", "Indirect",
             [("indirectdiffuse", "C<RD>.+L", "lpe", "color3f")]),
        ]),
        ("Diffuse Unshadowed", [
            ("aov_lpe_combineddiffuseunshadowed", "Combined",
             [("combineddiffuseunshadowed", "unoccluded;C<RD>.*L", "lpe", "color3f")]),
            ("aov_lpe_directdiffuseunshadowed", "Direct",
             [("directdiffuseunshadowed", "unoccluded;C<RD>L", "lpe", "color3f")]),
            ("aov_lpe_indirectdiffuseunshadowed", "Indirect",
             [("indirectdiffuseunshadowed", "unoccluded;C<RD>.+L", "lpe", "color3f")]),
        ]),
        ("Diffuse Shadow", [
            ("aov_lpe_combineddiffuseshadow", "Combined",
             [("combineddiffuseshadow", "shadow;C<RD>.*L", "lpe", "color3f")]),
            ("aov_lpe_directdiffuseshadow", "Direct",
             [("directdiffuseshadow", "shadow;C<RD>L", "lpe", "color3f")]),
            ("aov_lpe_indirectdiffuseshadow", "Indirect",
             [("indirectdiffuseshadow", "shadow;C<RD>.+L", "lpe", "color3f")]),
        ]),
        ("Glossy Reflection", [
            ("aov_lpe_combinedglossyreflection", "Combined",
             [("combinedglossyreflection", "C<RG>.*L", "lpe", "color3f")]),
            ("aov_lpe_directglossyreflection", "Direct",
             [("directglossyreflection", "C<RG>L", "lpe", "color3f")]),
            ("aov_lpe_indirectglossyreflection", "Indirect",
             [("indirectglossyreflection", "C<RG>.+L", "lpe", "color3f")]),
            ("aov_lpe_albedoglossyreflection", "Albedo",
             [("albedoglossyreflection", "C<RG>A", "lpe", "color3f")]),
        ]),
        ("Glossy Transmission", [
            ("aov_lpe_glossytransmission", "Combined",
             [("glossytransmission", "C<TG>.*L", "lpe", "color3f")]),
            ("aov_lpe_albedoglossytransmission", "Albedo",
             [("albedoglossytransmission", "C<TG>A", "lpe", "color3f")]),
            ("aov_lpe_alphatransmission", "Alpha",
             [("alphatransmission", "!C<TG>*B", "lpe", "color3f")]),
        ]),
        ("Volume", [
            ("aov_lpe_combinedvolume", "Combined", [("combinedvolume", "CV.*L", "lpe", "color3f")]),
            ("aov_lpe_directvolume", "Direct", [("directvolume", "CVL", "lpe", "color3f")]),
            ("aov_lpe_indirectvolume", "Indirect",
             [("indirectvolume", "CV.+L", "lpe", "color3f")]),
        ]),
        ("Emission", [
            ("aov_lpe_combinedemission", "Combined",
             [("combinedemission", "C.*O", "lpe", "color3f")]),
            ("aov_lpe_directemission", "Direct", [("directemission", "CO", "lpe", "color3f")]),
            ("aov_lpe_indirectemission", "Indirect",
             [("indirectemission", "C.+O", "lpe", "color3f")]),
        ]),
        ("Albedo", [
            ("aov_lpe_albedo", "Diffuse", [("albedo", "CDA", "lpe", "color3f")]),
            ("aov_lpe_albedotransmitteddiffuse", "Transmitted Diffuse",
             [("albedotransmitteddiffuse", "C<TG>*DA", "lpe", "color3f")]),
        ]),
        ("Other", [
            ("aov_lpe_visiblelights", "Visible Lights",
             [("visiblelights", "CL", "lpe", "color3f")]),
            ("aov_lpe_sss", "SSS", [("sss", "C<TD>.*L", "lpe", "color3f")]),
            ("aov_lpe_coat", "Coat", [("coat", "C<...'coat'>.*L", "lpe", "color3f")]),
            ("aov_lpe_holdout", "Holdout", [("holdout", "holdout;C.*[LO]", "lpe", "color3f")]),
        ]),
    ]),
]

# Row label parameters are named after the row's first toggle. Rows whose first toggle changed
# keep the name older nodes saved, so their scenes load without unknown parameters.
ROW_LABEL_PARMS = {"aov_lpe_combinedemission": "aov_label_aov_lpe_directemission"}

# Karma's LPE Light Mode of its AOVs (karmautils._AOVS) for Split per LPE Tag: 1 = a render var per
# light tag, 2 = also one for the emissive objects. The others are not split.
LPE_SPLIT = {
    "beauty": 2, "beautyunshadowed": 2, "shadow": 2, "combineddiffuse": 2, "directdiffuse": 2,
    "indirectdiffuse": 2, "combineddiffuseunshadowed": 2, "directdiffuseunshadowed": 2,
    "indirectdiffuseunshadowed": 2, "combineddiffuseshadow": 1, "directdiffuseshadow": 1,
    "indirectdiffuseshadow": 1, "combinedglossyreflection": 2, "directglossyreflection": 2,
    "indirectglossyreflection": 2, "glossytransmission": 2, "visiblelights": 1,
    "combinedvolume": 2, "directvolume": 2, "indirectvolume": 2, "coat": 2, "sss": 2,
}

# Blender's bake types (Combined is the beauty): (menu token, label, render var (name, source,
# source type, data type)) of the data types, and (token, label, (name, Cycles pass, LPE prefix))
# of the light types, whose pass depends on the Direct, Indirect and Color toggles.
BAKE_DATA_TYPES = [
    ("ao", "Ambient Occlusion", ("BakeAO", "ao", "raw", "color3f")),
    ("shadow", "Shadow", ("BakeShadow", "shadow_catcher", "raw", "color3f")),
    ("position", "Position", ("BakePosition", "position", "raw", "float3")),
    ("normal", "Normal", ("BakeNormal", "normal", "raw", "float3")),
    ("uv", "UV", ("BakeUV", "uv", "raw", "float3")),
    ("roughness", "Roughness", ("BakeRoughness", "roughness", "raw", "float")),
    ("emit", "Emit", ("BakeEmit", "emission", "raw", "color3f")),
    ("environment", "Environment", ("BakeEnvironment", "background", "raw", "color3f")),
]
BAKE_LIGHT_TYPES = [
    ("diffuse", "Diffuse", ("BakeDiffuse", "diffuse", "C<.D>")),
    ("glossy", "Glossy", ("BakeGlossy", "glossy", "C<RG>")),
    ("transmission", "Transmission", ("BakeTransmission", "transmission", "C<TG>")),
]


def bake_tables():
    """(data types, light types) by token, for the AOV script."""
    return ({token: var for token, _, var in BAKE_DATA_TYPES},
            {token: var for token, _, var in BAKE_LIGHT_TYPES})


def bake_parameters(bake_folder):
    """Add Blender's Bake Type menu and its influence toggles at the top of the Bake folder."""
    types = [("none", "None")] + [(t, label) for t, label, _ in BAKE_DATA_TYPES +
                                  BAKE_LIGHT_TYPES]
    menu = hou.MenuParmTemplate(
        "bake_type", "Bake Type", [t for t, _ in types], [label for _, label in types],
        help="Blender's Bake Type: adds its render var (Bake<Type>) to the baked render vars. "
             "The beauty is Blender's Combined. Needs a Bake Object.")
    light = " ".join("bake_type != " + t for t, _, _ in BAKE_LIGHT_TYPES)
    toggles = []
    for i, (name, label, help) in enumerate((
            ("direct", "Direct", "Add direct lighting contribution."),
            ("indirect", "Indirect", "Add indirect lighting contribution."),
            ("color", "Color", "Multiply by the color (albedo): the light passes with the "
                               "albedo, or the color pass alone."))):
        toggle = hou.ToggleParmTemplate("bake_use_pass_" + name, label, default_value=True,
                                        help=help)
        toggle.setConditional(hou.parmCondType.HideWhen, "{ %s }" % light)
        toggle.setJoinWithNext(i < 2)
        toggles.append(toggle)
    bake_folder.setParmTemplates([menu] + toggles + list(bake_folder.parmTemplates()))


# Python Script LOP inside the node: authors a render var for every enabled pass and shader AOV
# and adds it to the render product.
AOV_SCRIPT = """import hou
from pxr import Sdf, Tf, Usd, UsdGeom, UsdLux, UsdRender

PASSES = %r
CRYPTOMATTE = %r
BAKE_DATA, BAKE_LIGHT = %r
LPE_SPLIT = %r

top = hou.pwd().parent()
stage = hou.pwd().editableStage()
vars_path = top.evalParm("rendervarsparentprimpath")
product = UsdRender.Product(stage.GetPrimAtPath(
    top.evalParm("renderproductsparentprimpath") + "/renderproduct"))
ordered_vars = product.GetOrderedVarsRel()
# The render var names and prim names authored so far
added = set()


def add_var(name, source, source_type, data_type, prim_name=None):
    prim_name = Tf.MakeValidIdentifier(prim_name or name)
    added.update((name, prim_name))
    var = UsdRender.Var.Define(stage, vars_path + "/" + prim_name)
    var.CreateSourceNameAttr(source)
    var.CreateSourceTypeAttr(source_type)
    var.CreateDataTypeAttr(data_type)
    prim = var.GetPrim()
    prim.CreateAttribute("driver:parameters:aov:husk:name", Sdf.ValueTypeNames.String).Set(name)
    prim.CreateAttribute("driver:parameters:aov:husk:format", Sdf.ValueTypeNames.String).Set(
        data_type)
    ordered_vars.AddTarget(var.GetPath())
    return prim


warnings = []
# Split per LPE Tag, like Karma's LOP (husd/karmautils.py _create_aov): a render var per light
# tag (karma:light:lpetag of the visible lights) but the omitted ones, the first LPE Tag AOV Limit
# of them by name, and one for the emissive objects. Per AOV (<aov>perlpe, Karma's names) or all.


def split_on(name):
    return (name != "beauty" and top.evalParm("lpe_split")) or top.evalParm(name + "perlpe")


# The enabled Custom LPEs rows: (index, name, expression, data type, split)
custom = [(i, top.evalParm("custom_lpe_name%%d" %% i).strip(),
           top.evalParm("custom_lpe_expr%%d" %% i).strip(),
           top.parm("custom_lpe_type%%d" %% i).evalAsString(),
           top.evalParm("custom_lpe_split%%d" %% i))
          for i in range(1, top.evalParm("custom_lpes") + 1)
          if top.evalParm("custom_lpe_enable%%d" %% i)]

tags = []
if any(split_on(name) for name in LPE_SPLIT) or any(row[4] for row in custom):
    found = set()
    for prim in stage.Traverse(Usd.TraverseInstanceProxies()):
        if not (prim.IsA(UsdLux.BoundableLightBase) or prim.IsA(UsdLux.NonboundableLightBase)):
            continue
        if UsdGeom.Imageable(prim).ComputeVisibility() == UsdGeom.Tokens.invisible:
            continue
        for prop in prim.GetProperties():
            if prop.GetName().endswith("karma:light:lpetag") and prop.Get():
                found.add(prop.Get())
    if top.evalParm("doomitlpes"):
        found = [tag for tag in found if not hou.text.patternMatch(top.evalParm("omitlpes"), tag)]
    tags = sorted(found)
    limit = top.evalParm("lpeaovlimit")
    if limit > 0 and len(tags) > limit:
        warnings.append("%%d light tags, Split per LPE Tag uses the first %%d: %%s"
                        %% (len(tags), limit, " ".join(tags[:limit])))
        tags = tags[:limit]


def split_var(name, source, data_type):
    # Karma names the beauty's AOVs C_<tag>, its prims beauty_<tag>
    aov = "C" if name == "beauty" else name
    mode = LPE_SPLIT.get(name, 0)
    if mode and tags and split_on(name):
        if mode > 1:
            add_var(aov + "_emission", source.replace("[LO]", "O").replace("L", "O"), "lpe",
                    data_type, name + "_emission")
        for tag in tags:
            light = "<L.'%%s'>" %% tag
            add_var(aov + "_" + tag, source.replace("[LO]", light) if "[LO]" in source else
                    source.replace("L", light), "lpe", data_type, name + "_" + tag)


split_var("beauty", "C.*[LO]", "color3f")
for parm, render_vars in PASSES:
    if top.evalParm(parm):
        for render_var in render_vars:
            add_var(*render_var)
            if render_var[2] == "lpe":
                split_var(render_var[0], render_var[1], render_var[3])

levels = top.evalParm("aov_cryptomatte_levels")
for parm, layer in CRYPTOMATTE:
    if top.evalParm(parm):
        for i in range((levels + 1) // 2):
            add_var("%%s%%02d" %% (layer, i), "%%s%%02d" %% (layer, i), "raw", "float4")

for i in range(1, top.evalParm("shader_aovs") + 1):
    name = top.evalParm("shader_aov_name%%d" %% i)
    if name:
        color = top.parm("shader_aov_type%%d" %% i).evalAsString() == "color"
        add_var(name, name, "raw", "color3f" if color else "float")

# Primvars, written to their AOV by every shader
for i in range(1, top.evalParm("primvar_aovs") + 1):
    name = top.evalParm("primvar_aov_name%%d" %% i)
    if name:
        color = top.parm("primvar_aov_type%%d" %% i).evalAsString() == "color"
        add_var(name, name, "primvar", "color3f" if color else "float")

# Light groups, with Blender's pass names
groups = [top.evalParm("lightgroup_name%%d" %% i)
          for i in range(1, top.evalParm("lightgroups") + 1)]
if top.evalParm("lightgroups_auto"):
    # A group per light without one, named after the light, dome lights in "Environment", and
    # the objects without a group in "Rest": a constant primvar on the root prims, inherited by
    # every object below that has none of its own.
    group_attr = "inputs:cycles:light:lightgroup"
    named = {}
    # Also the lights inside instanceable prims, which can only be read.
    for prim in stage.Traverse(Usd.TraverseInstanceProxies()):
        if not (prim.IsA(UsdLux.BoundableLightBase) or prim.IsA(UsdLux.NonboundableLightBase)):
            continue
        attr = prim.GetAttribute(group_attr)
        name = attr.Get() if attr else None
        if not name:
            if prim.IsInstanceProxy():
                warnings.append("Light %%s is inside an instanceable prim: no light group"
                                %% prim.GetPath())
                continue
            dome = prim.GetTypeName() in ("DomeLight", "DomeLight_1")
            name = "Environment" if dome else prim.GetName()
            if not dome and named.setdefault(name, prim.GetPath()) != prim.GetPath():
                warnings.append("Lights %%s and %%s share light group %%s"
                                %% (named[name], prim.GetPath(), name))
            prim.CreateAttribute(group_attr, Sdf.ValueTypeNames.String).Set(name)
        groups.append(name)
    for root in stage.GetPseudoRoot().GetChildren():
        primvars = UsdGeom.PrimvarsAPI(root)
        if not primvars.GetPrimvar("cycles:object:lightgroup").HasAuthoredValue():
            primvars.CreatePrimvar("cycles:object:lightgroup", Sdf.ValueTypeNames.String,
                                   UsdGeom.Tokens.constant).Set("Rest")
    groups.append("Rest")
seen_groups = set()
denoise_groups = top.evalParm("lightgroups_denoise")
for name in groups:
    if name and name not in seen_groups:
        seen_groups.add(name)
        prim = add_var("Combined_" + name, "lightgroup:" + name, "raw", "color3f")
        if denoise_groups:
            # Denoised like the beauty when Denoise is on (per render var setting)
            prim.CreateAttribute("driver:parameters:aov:cycles:denoise",
                                 Sdf.ValueTypeNames.Bool).Set(True)

# Blender's Bake Type: one more render var, the light ones by their Direct, Indirect and Color
# influence (Blender's session.cpp bake passes; with Color, the light passes include the albedo)
bake_type = top.parm("bake_type").evalAsString()
if bake_type != "none" and not top.evalParm(hou.text.encodeParm("cycles:bake_object")):
    warnings.append("Bake type " + bake_type + " needs a Bake Object")
if bake_type in BAKE_DATA:
    # Shadow: the delegate makes the Bake Object a shadow catcher, like Blender
    add_var(*BAKE_DATA[bake_type])
elif bake_type in BAKE_LIGHT:
    name, lobe, lpe = BAKE_LIGHT[bake_type]
    direct, indirect, color = (top.evalParm("bake_use_pass_" + p)
                               for p in ("direct", "indirect", "color"))
    part = "" if direct and indirect else "_direct" if direct else "_indirect"
    if (direct or indirect) and color:
        # Blender's light passes: also through diffuse transmission (C<.D>) and from emissive
        # objects (O)
        add_var(name, lpe + {"": ".*[LO]", "_direct": "[LO]", "_indirect": ".+[LO]"}[part],
                "lpe", "color3f")
    elif direct or indirect:
        add_var(name, lobe + part, "raw", "color3f")
    elif color:
        add_var(name, lobe + "_color", "raw", "color3f")
    else:
        warnings.append("Bake type " + bake_type + " needs Direct, Indirect or Color")

# Custom LPEs, checked by the delegate's own parser (cycles_lpe.py), last: a row or a split render
# var whose name (or prim name) an earlier render var took is skipped, the earlier one stays
# (KNOWN_ISSUES #131). Split per LPE Tag as Karma's: the light event [LO] (or a last L) per tag,
# and [LO] also as O for the emissive objects.
try:
    import cycles_lpe
except ImportError:
    cycles_lpe = None


def taken(name):
    return name in added or Tf.MakeValidIdentifier(name) in added


for i, name, expr, data_type, split in custom:
    if not name or not expr:
        warnings.append("Custom LPE %%d needs a name and an expression" %% i)
        continue
    if taken(name):
        warnings.append("Custom LPE %%s skipped: a render var of that name exists already" %% name)
        continue
    error = cycles_lpe.check(expr) if cycles_lpe else None
    if error:
        warnings.append("Custom LPE %%s (%%s) does not render as written: %%s"
                        %% (name, expr, error))
    add_var(name, expr, "lpe", data_type)
    if not split or error:
        continue
    if "[LO]" in expr:
        variants = [("emission", expr.replace("[LO]", "O"))]
        variants += [(tag, expr.replace("[LO]", "<L.'%%s'>" %% tag)) for tag in tags]
    elif expr.endswith("L"):
        variants = [(tag, expr[:-1] + "<L.'%%s'>" %% tag) for tag in tags]
    else:
        warnings.append("Custom LPE %%s: Split per LPE Tag needs [LO] or a last L" %% name)
        variants = []
    for suffix, variant in variants:
        if taken(name + "_" + suffix):
            warnings.append("Custom LPE %%s: split %%s_%%s skipped: a render var of that name "
                            "exists already" %% (name, name, suffix))
            continue
        add_var(name + "_" + suffix, variant, "lpe", data_type)

# Image filter lists (slap comps) husk applies to the rendered AOVs
filters = top.evalParm("imagefilters").split()
if filters:
    settings = stage.OverridePrim(top.evalParm("primpath"))
    settings.CreateRelationship("husk:orderedImageFilters").SetTargets(
        [Sdf.Path(path) for path in filters])

# A camera missing from the input (the default /cameras/camera1 on a scene with another camera),
# like the warning of Karma's LOP: husk then gets no camera and the delegate renders through the
# first camera of the scene by path. Searched only when missing (a traversal per cook).
camera = top.evalParm("camera")
if camera.startswith("/") and not UsdGeom.Camera(stage.GetPrimAtPath(camera)):
    cameras = sorted(p.GetPath() for p in stage.Traverse() if p.IsA(UsdGeom.Camera))
    warnings.append("Camera " + camera + " is not in the input: final renders use " +
                    (str(cameras[0]) if cameras else "no camera (black)"))

if warnings:
    try:
        hou.pwd().addWarning("\\n".join(warnings))
    except Exception:
        print("Cycles Render Settings: " + "; ".join(warnings))
"""


# Split Render Product by Render Var, like Karma's LOP: a product per render var, named
# renderproduct_<AOV>, writing <picture>_<AOV>.<ext>.
SPLIT_SCRIPT = """import os
import hou
from pxr import Usd, UsdRender

top = hou.pwd().parent()
stage = hou.pwd().editableStage()
parent = top.evalParm("renderproductsparentprimpath")
product = UsdRender.Product(stage.GetPrimAtPath(parent + "/renderproduct"))
name_attr = product.GetProductNameAttr()
time = Usd.TimeCode(hou.frame()) if name_attr.GetNumTimeSamples() else Usd.TimeCode.Default()
stem, ext = os.path.splitext(name_attr.Get(time))
products = []
for var_path in product.GetOrderedVarsRel().GetTargets():
    aov = stage.GetPrimAtPath(var_path).GetAttribute("driver:parameters:aov:husk:name").Get()
    split = UsdRender.Product.Define(stage, "%s/renderproduct_%s" % (parent, aov))
    split.CreateProductNameAttr().Set("%s_%s%s" % (stem, aov, ext), time)
    split.CreateOrderedVarsRel().SetTargets([var_path])
    products.append(split.GetPath())
UsdRender.Settings(stage.GetPrimAtPath(top.evalParm("primpath"))).GetProductsRel().SetTargets(
    products)
"""


# Checkpointing, like Karma's LOP (husd/karmautils.py): a disk product the delegate writes
# (UsdRenderers.json diskproducttypes), with Karma's saveFrequency and resume attributes. It
# targets the beauty var: the checkpoint holds all Cycles passes anyway. After the split, which
# must not split it.
CHECKPOINT_SCRIPT = """import hou
from pxr import Sdf, Usd, UsdRender

top = hou.pwd().parent()
if top.evalParm("outputcheckpoint"):
    stage = hou.pwd().editableStage()
    product = UsdRender.Product.Define(
        stage, top.evalParm("renderproductsparentprimpath") + "/checkpoint")
    name = top.parm("productName")
    time = Usd.TimeCode(hou.frame()) if name.isTimeDependent() else Usd.TimeCode.Default()
    product.CreateProductNameAttr().Set(name.evalAsString(), time)
    product.CreateProductTypeAttr().Set("cycles:checkpoint")
    product.CreateOrderedVarsRel().SetTargets(
        [Sdf.Path(top.evalParm("rendervarsparentprimpath") + "/beauty")])
    prim = product.GetPrim()
    prim.CreateAttribute("saveFrequency", Sdf.ValueTypeNames.Float).Set(
        top.evalParm("savefrequency"))
    prim.CreateAttribute("resume", Sdf.ValueTypeNames.Bool).Set(bool(top.evalParm("resume")))
    UsdRender.Settings(stage.GetPrimAtPath(top.evalParm("primpath"))).GetProductsRel().AddTarget(
        product.GetPath())
"""


# Deep output, like Karma's Deep Camera Map: a deep product the delegate writes (UsdRenderers.json
# diskproducttypes) from the beauty, with the slot settings as cycles:deep_* attributes.
DEEP_SCRIPT = """import hou
from pxr import Sdf, Usd, UsdRender

top = hou.pwd().parent()
if top.evalParm("outputdeep"):
    stage = hou.pwd().editableStage()
    product = UsdRender.Product.Define(
        stage, top.evalParm("renderproductsparentprimpath") + "/deep")
    name = top.parm("dcmfilename")
    time = Usd.TimeCode(hou.frame()) if name.isTimeDependent() else Usd.TimeCode.Default()
    product.CreateProductNameAttr().Set(name.evalAsString(), time)
    product.CreateProductTypeAttr().Set("cycles:deep")
    product.CreateOrderedVarsRel().SetTargets(
        [Sdf.Path(top.evalParm("rendervarsparentprimpath") + "/beauty")])
    prim = product.GetPrim()
    prim.CreateAttribute("cycles:deep_slots", Sdf.ValueTypeNames.Int).Set(
        top.evalParm("deepslots"))
    prim.CreateAttribute("cycles:deep_z_tolerance", Sdf.ValueTypeNames.Float).Set(
        top.evalParm("deepztolerance"))
    prim.CreateAttribute("cycles:deep_exclude_holdouts", Sdf.ValueTypeNames.Bool).Set(
        bool(top.evalParm("deepexcludeholdouts")))
    prim.CreateAttribute("cycles:deep_world_depth", Sdf.ValueTypeNames.Float).Set(
        top.evalParm("deepworlddepth"))
    UsdRender.Settings(stage.GetPrimAtPath(top.evalParm("primpath"))).GetProductsRel().AddTarget(
        product.GetPath())
"""


# Cryptomatte layers: (parm, layer name). Each render var holds two ranks of a layer.
CRYPTOMATTE = [
    ("aov_cryptomatte_object", "CryptoObject"),
    ("aov_cryptomatte_material", "CryptoMaterial"),
    ("aov_cryptomatte_asset", "CryptoAsset"),
]


def advanced_parameters(advanced_folder):
    """Add the deep output and checkpointing folders to the Advanced tab."""
    # Karma's Checkpointing parameters (names, labels, default file and frequency), but off by
    # default: the checkpoint costs a full buffer copy and write.
    checkpointing = hou.FolderParmTemplate("folder_checkpointing", "Checkpointing",
                                           folder_type=hou.folderType.Collapsible)
    checkpointing.addParmTemplate(hou.ToggleParmTemplate(
        "outputcheckpoint", "Output Checkpoint Files", default_value=False,
        help="Write the render buffers to a checkpoint file from time to time, for final renders "
             "(husk). If the process is stopped before the render completes, rerun it with "
             "Resume From Checkpoint on to continue from the last checkpoint. The file is "
             "deleted when the frame completes."))
    checkpointing.addParmTemplate(hou.StringParmTemplate(
        "productName", "Checkpoint File", 1,
        default_value=("$HIP/render/$HIPNAME.$OS.$F4.checkpoint",),
        string_type=hou.stringParmType.FileReference,
        disable_when="{ outputcheckpoint == 0 }",
        help="Checkpoint file to write to (always an EXR). Keep the frame in the name, so that "
             "two processes never share a file."))
    checkpointing.addParmTemplate(hou.FloatParmTemplate(
        "savefrequency", "Save Frequency", 1, default_value=(60,), min=0, max=300,
        disable_when="{ outputcheckpoint == 0 }",
        help="Seconds between two checkpoint writes."))
    checkpointing.addParmTemplate(hou.ToggleParmTemplate(
        "resume", "Resume From Checkpoint", default_value=True,
        disable_when="{ outputcheckpoint == 0 }",
        help="When the checkpoint file exists and matches the render (resolution, passes, "
             "samples, scene), continue from its samples. Otherwise the render starts from the "
             "first sample."))

    # Deep output: Karma's Deep Camera Map toggle and file, Cycles' slot settings.
    deep = hou.FolderParmTemplate("folder_deep", "Deep Output",
                                  folder_type=hou.folderType.Collapsible)
    deep.addParmTemplate(hou.ToggleParmTemplate(
        "outputdeep", "Deep Camera Map", default_value=False,
        help="Write a deep OpenEXR (R G B A Z ZBack id) of the beauty, for final renders (husk). "
             "Surfaces, volumes, lights and the background (at infinite depth)."))
    deep.addParmTemplate(hou.StringParmTemplate(
        "dcmfilename", "DCM Filename", 1,
        default_value=("$HIP/render/$HIPNAME.$OS.deep.$F4.exr",),
        string_type=hou.stringParmType.FileReference,
        disable_when="{ outputdeep == 0 }",
        help="Deep EXR file to write. Keep the frame in the name."))
    deep.addParmTemplate(hou.IntParmTemplate(
        "deepslots", "Deep Slots", 1, default_value=(8,), min=1, max=64, min_is_strict=True,
        max_is_strict=True, disable_when="{ outputdeep == 0 }",
        help="Deep samples per pixel. Each slot holds one object at one depth; more layers merge "
             "into the last slot. Each slot takes 32 bytes per pixel of device memory."))
    deep.addParmTemplate(hou.FloatParmTemplate(
        "deepztolerance", "Z Tolerance", 1, default_value=(0.001,), min=0.000001, max=0.1,
        disable_when="{ outputdeep == 0 }",
        help="Relative depth within which hits of one object share a deep sample."))
    deep.addParmTemplate(hou.ToggleParmTemplate(
        "deepexcludeholdouts", "Exclude Holdouts", default_value=False,
        disable_when="{ outputdeep == 0 }",
        help="Leave holdout objects out of the deep samples. By default they are black opaque "
             "samples, like Karma's."))
    deep.addParmTemplate(hou.FloatParmTemplate(
        "deepworlddepth", "World Volume Depth", 1, default_value=(3,), min=0.01, max=10,
        min_is_strict=True, disable_when="{ outputdeep == 0 }",
        help="How deep a world volume (or a volume with nothing behind it) is cut into slices, in "
             "mean free paths: the slices end where the volume lets exp(-depth) of the light "
             "through, and the last slice takes the rest. At most half the Deep Slots slices."))
    advanced_folder.setParmTemplates(
        list(advanced_folder.parmTemplates()) + [deep, checkpointing])


def cryptomatte_folder():
    folder = hou.FolderParmTemplate("folder_aov_cryptomatte", "Cryptomatte",
                                    folder_type=hou.folderType.Collapsible)
    label = hou.LabelParmTemplate("aov_label_cryptomatte", "Include", column_labels=("",))
    label.setJoinWithNext(True)
    folder.addParmTemplate(label)
    helps = {"CryptoObject": "objects (prim paths)", "CryptoMaterial": "materials (prim paths)",
             "CryptoAsset": "assets (parent prim paths)"}
    for i, (parm, layer) in enumerate(CRYPTOMATTE):
        toggle = hou.ToggleParmTemplate(
            parm, layer.replace("Crypto", ""), default_value=False,
            help="Render a Cryptomatte for %s: %s00, %s01, ... render vars." % (
                helps[layer], layer, layer))
        toggle.setJoinWithNext(i < len(CRYPTOMATTE) - 1)
        folder.addParmTemplate(toggle)
    folder.addParmTemplate(hou.IntParmTemplate(
        "aov_cryptomatte_levels", "Levels", 1, default_value=(6,), min=2, max=16,
        help="Number of unique objects, materials or assets per pixel, two per render var."))
    return folder


def custom_lpe_folder():
    """Custom LPEs: rows of render vars with any light path expression, filled from preset packs
    (lpe_presets/*.json on HOUDINI_PATH) and checked by the delegate (python3.13libs/cycles_lpe.py)."""
    python = hou.scriptLanguage.Python
    folder = hou.FolderParmTemplate("folder_aov_lpe_custom", "Custom LPEs",
                                    folder_type=hou.folderType.Collapsible)
    pack = hou.MenuParmTemplate(
        "lpe_pack", "Preset Pack", (), (),
        item_generator_script="import cycles_lpe\nreturn cycles_lpe.pack_menu()",
        item_generator_script_language=python,
        help="Preset packs: JSON files in the lpe_presets folders of HOUDINI_PATH (the shipped "
             "ones, and yours in $HOUDINI_USER_PREF_DIR/lpe_presets). The Lighting Breakdown, "
             "RenderMan, Redshift and V-Ray packs add up to the beauty.")
    pack.setJoinWithNext(True)
    folder.addParmTemplate(pack)
    add = hou.ButtonParmTemplate(
        "lpe_pack_add", "Add",
        script_callback="import cycles_lpe; cycles_lpe.add_pack(kwargs['node'])",
        script_callback_language=python,
        help="Append the pack's rows, but the names the list has already.")
    add.setJoinWithNext(True)
    folder.addParmTemplate(add)
    folder.addParmTemplate(hou.ButtonParmTemplate(
        "lpe_pack_save", "Save as Pack...",
        script_callback="import cycles_lpe; cycles_lpe.save_pack(kwargs['node'])",
        script_callback_language=python,
        help="Save the enabled rows as a pack in $HOUDINI_USER_PREF_DIR/lpe_presets, listed in "
             "Preset Pack from then on."))

    rows = hou.FolderParmTemplate("custom_lpes", "Custom LPEs",
                                  folder_type=hou.folderType.MultiparmBlock)
    rows.setHelp("A render var per row, with its light path expression (Karma's syntax, see the "
                 "AOVs documentation). Checked when edited (status bar) and at cook (node "
                 "warning) by the delegate's own parser: an expression it cannot render is black.")
    enable = hou.ToggleParmTemplate("custom_lpe_enable#", "", default_value=True)
    enable.setJoinWithNext(True)
    rows.addParmTemplate(enable)
    name = hou.StringParmTemplate(
        "custom_lpe_name#", "Name", 1,
        item_generator_script="import cycles_lpe\nreturn cycles_lpe.name_menu()",
        item_generator_script_language=python, menu_type=hou.menuType.StringReplace,
        script_callback="import cycles_lpe; cycles_lpe.on_name(kwargs)",
        script_callback_language=python,
        help="Render var (AOV) name. The menu lists the preset rows: picking one also sets its "
             "expression, type and split.")
    name.setConditional(hou.parmCondType.DisableWhen, "{ custom_lpe_enable# == 0 }")
    rows.addParmTemplate(name)
    expr = hou.StringParmTemplate(
        "custom_lpe_expr#", "Expression", 1,
        item_generator_script="import cycles_lpe\nreturn cycles_lpe.expr_menu()",
        item_generator_script_language=python, menu_type=hou.menuType.StringReplace,
        script_callback="import cycles_lpe; cycles_lpe.on_expr(kwargs)",
        script_callback_language=python,
        help="Light path expression, for example C<RD>.*[LO] (diffuse), C<RG>L (direct glossy), "
             "C<...'coat'>.*[LO] (coat), C.*<L.'key'> (lights tagged key), shadow;C.*[LO]. The "
             "menu lists the preset expressions.")
    expr.setConditional(hou.parmCondType.DisableWhen, "{ custom_lpe_enable# == 0 }")
    rows.addParmTemplate(expr)
    data_type = hou.MenuParmTemplate(
        "custom_lpe_type#", "Type", ("color3f", "color4f", "float"),
        ("Color", "Color with Alpha", "Float"),
        help="Data type. Color with Alpha adds the beauty's coverage (inverted for ! "
             "expressions).")
    data_type.setJoinWithNext(True)
    data_type.setConditional(hou.parmCondType.DisableWhen, "{ custom_lpe_enable# == 0 }")
    rows.addParmTemplate(data_type)
    split = hou.ToggleParmTemplate(
        "custom_lpe_split#", "Split per LPE Tag", default_value=False,
        help="One more render var per light tag (as Split per LPE Tag below: the same tags, "
             "omitted tags and limit), <name>_<tag> with [LO] (or a last L) as <L.'tag'>, and "
             "<name>_emission with O when the expression has [LO].")
    split.setConditional(hou.parmCondType.DisableWhen, "{ custom_lpe_enable# == 0 }")
    rows.addParmTemplate(split)
    folder.addParmTemplate(rows)
    return folder


def lpe_split_folder():
    """Split per LPE Tag, like Karma's LOP: a toggle per AOV Karma splits (<aov>perlpe), one for all
    of them, the omitted tags and the tag limit."""
    folder = hou.FolderParmTemplate("folder_aov_lpe_split", "Split per LPE Tag",
                                    folder_type=hou.folderType.Collapsible)
    folder.addParmTemplate(hou.ToggleParmTemplate(
        "lpe_split", "Split All per LPE Tag", default_value=False,
        help="Split every enabled light path expression AOV below that Karma splits, as if its own "
             "Split per LPE Tag toggle were on (not the beauty)."))
    names = [name for name in LPE_SPLIT]
    for i, name in enumerate(names):
        toggle = hou.ToggleParmTemplate(
            name + "perlpe", name, default_value=False,
            help="Karma's Split per LPE Tag of the %s AOV: one more render var per light tag (the "
                 "Karma LPE Tag of the visible lights above this node), <AOV>_<tag> with "
                 "<L.'tag'> for the light%s. Needs the AOV's toggle on%s." % (
                     name, ", and <AOV>_emission for the emissive objects"
                     if LPE_SPLIT[name] > 1 else "",
                     " (the beauty: always; Karma's C_<tag> and C_emission)"
                     if name == "beauty" else ""))
        toggle.setJoinWithNext(i % 3 != 2 and i < len(names) - 1)
        folder.addParmTemplate(toggle)
    folder.addParmTemplate(hou.IntParmTemplate(
        "lpeaovlimit", "LPE Tag AOV Limit", 1, default_value=(100,), min=0, max=256,
        min_is_strict=True,
        help="Split per LPE Tag uses the first this many light tags, by name, with a warning when "
             "there are more (0: all). Like Karma's LPE Tag AOV Limit."))
    omit = hou.ToggleParmTemplate("doomitlpes", "Omit LPE Tags", default_value=False,
                                  help="Leave out the light tags matching the pattern.")
    omit.setJoinWithNext(True)
    folder.addParmTemplate(omit)
    pattern = hou.StringParmTemplate(
        "omitlpes", "Omit LPE Tags", 1, default_value=("Untagged_Lights",),
        help="Light tags (patterns, as Karma's Omit LPE Tags) Split per LPE Tag leaves out.")
    pattern.setConditional(hou.parmCondType.DisableWhen, "{ doomitlpes == 0 }")
    folder.addParmTemplate(pattern)
    return folder


def aov_passes():
    """(parm, render vars) of every pass toggle."""
    return [(parm, render_vars) for _, rows in AOV_FOLDERS for _, toggles in rows
            for parm, _, render_vars in toggles]


def aov_parameters(passes_folder):
    """Add the pass toggles and shader AOVs to the Passes folder."""
    passes_folder.addParmTemplate(hou.ToggleParmTemplate(
        "splitrendervars", "Split Render Product by Render Var", default_value=False,
        help="Write each render var to its own image, named after the Output Picture with "
             "_<AOV> added, instead of one image with all of them (like the Karma LOP)."))
    for folder_label, rows in AOV_FOLDERS:
        if folder_label == "Light Path Expressions":
            passes_folder.addParmTemplate(cryptomatte_folder())
        folder = hou.FolderParmTemplate(
            "folder_aov_" + folder_label.lower().replace(" ", "_"), folder_label,
            folder_type=hou.folderType.Collapsible)
        if folder_label == "Light Path Expressions":
            folder.addParmTemplate(hou.LabelParmTemplate(
                "aov_lpe_note", "", column_labels=(
                    "Karma's AOVs, with the albedo, rendered by the light path expression "
                    "engine.",)))
            folder.addParmTemplate(custom_lpe_folder())
            folder.addParmTemplate(lpe_split_folder())
        for row_label, toggles in rows:
            label = hou.LabelParmTemplate(
                ROW_LABEL_PARMS.get(toggles[0][0], "aov_label_" + toggles[0][0]), row_label,
                column_labels=("",))
            label.setJoinWithNext(True)
            folder.addParmTemplate(label)
            for i, (parm, toggle_label, render_vars) in enumerate(toggles):
                names = ", ".join(v[0] for v in render_vars)
                toggle = hou.ToggleParmTemplate(
                    parm, toggle_label, default_value=False,
                    help="Render the %s render var%s (%s)." % (
                        names, "s" if len(render_vars) > 1 else "",
                        ", ".join(v[1] for v in render_vars)))
                toggle.setJoinWithNext(i < len(toggles) - 1)
                folder.addParmTemplate(toggle)
        passes_folder.addParmTemplate(folder)

    shader = hou.FolderParmTemplate("folder_aov_shader", "Shader AOV",
                                    folder_type=hou.folderType.Collapsible)
    aovs = hou.FolderParmTemplate("shader_aovs", "AOVs",
                                  folder_type=hou.folderType.MultiparmBlock)
    aovs.setHelp("Render vars for AOV Output shader nodes, matched by name.")
    name = hou.StringParmTemplate("shader_aov_name#", "Name", 1, default_value=("AOV",))
    name.setJoinWithNext(True)
    aovs.addParmTemplate(name)
    aovs.addParmTemplate(hou.MenuParmTemplate(
        "shader_aov_type#", "Type", ("color", "value"), ("Color", "Value")))
    shader.addParmTemplate(aovs)
    passes_folder.addParmTemplate(shader)

    primvar = hou.FolderParmTemplate("folder_aov_primvar", "Primvar AOV",
                                     folder_type=hou.folderType.Collapsible)
    primvars = hou.FolderParmTemplate("primvar_aovs", "Primvars",
                                      folder_type=hou.folderType.MultiparmBlock)
    primvars.setHelp("A render var per primvar (Cd, a custom attribute, ...), written by every "
                     "material and the default shader.")
    name = hou.StringParmTemplate("primvar_aov_name#", "Primvar", 1, default_value=("Cd",))
    name.setJoinWithNext(True)
    primvars.addParmTemplate(name)
    primvars.addParmTemplate(hou.MenuParmTemplate(
        "primvar_aov_type#", "Type", ("color", "value"), ("Color", "Value")))
    primvar.addParmTemplate(primvars)
    passes_folder.addParmTemplate(primvar)

    lightgroup = hou.FolderParmTemplate("folder_aov_lightgroup", "Light Groups",
                                        folder_type=hou.folderType.Collapsible)
    lightgroup.addParmTemplate(hou.ToggleParmTemplate(
        "lightgroups_auto", "Light Group per Light", default_value=False,
        help="Put every light without a Light Group in its own group, named after the light "
             "prim, dome lights in Environment, and every object without a Light Group in Rest "
             "(emissive objects), and render a Combined_<name> render var for each. Lights "
             "must be above this node."))
    lightgroup.addParmTemplate(hou.ToggleParmTemplate(
        "lightgroups_denoise", "Denoise Light Groups", default_value=False,
        help="Denoise the light group render vars too when Denoise is on (OpenImageDenoise or "
             "OptiX, with the beauty's albedo and normal). Their sum stays close to the "
             "denoised beauty. Not with DLSS or the denoiser upscale."))
    groups = hou.FolderParmTemplate("lightgroups", "Light Groups",
                                    folder_type=hou.folderType.MultiparmBlock)
    groups.setHelp("A Combined_<name> render var per light group: the light of the lights, "
                   "emissive objects and dome light whose Light Group is <name> (Cycles tab of "
                   "the Light LOP and the Render Geometry Settings LOP).")
    groups.addParmTemplate(hou.StringParmTemplate("lightgroup_name#", "Name", 1))
    lightgroup.addParmTemplate(groups)
    passes_folder.addParmTemplate(lightgroup)


def string_ref(parm_name):
    return '`chs("../%s")`' % parm_name


def build_contents(subnet, sockets, ds_dir):
    # Same prims as the Karma Render Settings LOP: Products/renderproduct, then Vars/beauty.
    product = subnet.createNode("renderproduct", "renderproduct")
    product.setInput(0, subnet.indirectInputs()[0])
    product.parm("primpath").set('`chs("../renderproductsparentprimpath")`/renderproduct')
    product.parm("productName").set(string_ref("picture"))
    product.parm("orderedVars").set('`chs("../rendervarsparentprimpath")`/beauty')

    var = subnet.createNode("rendervar", "beauty")
    var.setInput(0, product)
    var.parm("primpath").set('`chs("../rendervarsparentprimpath")`/beauty')
    var.parm("sourceName").set("color")
    var.parm("dataType").set("color4f")
    var.parm("sourceType").set("raw")
    # Write RGBA channels (husk defaults to one float channel).
    var.parm(hou.text.encodeParm("driver:parameters:aov:husk:format")).set("color4f")
    var.parm(hou.text.encodeParm("driver:parameters:aov:husk:name")).set("color")

    aovs = subnet.createNode("pythonscript", "aovs")
    aovs.setInput(0, var)
    aovs.parm("python").set(AOV_SCRIPT % (aov_passes(), CRYPTOMATTE, bake_tables(), LPE_SPLIT))

    settings = subnet.createNode("rendersettings", "settings")
    settings.setInput(0, aovs)
    settings.parm("primpath").set(string_ref("primpath"))
    settings.parm("camera").set(string_ref("camera"))
    settings.parm("res_mode").set("manual")
    # The node has the same camera and resolution parameters as the Render Settings LOP.
    # Automatic resolution modes lock the computed component.
    for parm in settings.parmTuple("resolution"):
        parm.lock(False)
        parm.setExpression('ch("../%s")' % parm.name())
    settings.parm("pixelAspectRatio").setExpression('ch("../pixelAspectRatio")')
    settings.parm("products").set('`chs("../renderproductsparentprimpath")`/renderproduct')

    ensure_cycles_parms(settings, ds_dir)
    for setting in rendersettings2ds.settings():
        socket = sockets[setting["name"]]
        parm_name = hou.text.encodeParm(setting["name"])
        settings.parm(hou.text.encodeParm(setting["name"] + "_control")).set("set")
        # Every component of a color: <name>r, <name>g, <name>b.
        for parm in settings.parmTuple(parm_name):
            if socket["type"] in ("menu", "string", "file"):
                parm.set(string_ref(parm.name()))
            else:
                parm.setExpression('ch("../%s")' % parm.name())

    # Like Karma's LOP: husk, TOPs and the viewport use the stage's default render settings when
    # none is chosen, which would otherwise be any other render settings upstream.
    split = subnet.createNode("pythonscript", "split_rendervars")
    split.setInput(0, settings)
    split.parm("python").set(SPLIT_SCRIPT)
    # Only with Split Render Product by Render Var
    split_switch = subnet.createNode("switch", "split_switch")
    split_switch.setInput(0, settings)
    split_switch.setInput(1, split)
    split_switch.parm("input").setExpression('ch("../splitrendervars")')

    checkpoint = subnet.createNode("pythonscript", "checkpoint")
    checkpoint.setInput(0, split_switch)
    checkpoint.parm("python").set(CHECKPOINT_SCRIPT)

    deep = subnet.createNode("pythonscript", "deep")
    deep.setInput(0, checkpoint)
    deep.parm("python").set(DEEP_SCRIPT)

    default = subnet.createNode("configurelayer", "default_rendersettings")
    default.setInput(0, deep)
    default.parm("setrendersettings").setExpression('ch("../setlayerrendersettings")')
    default.parm("rendersettings").set(string_ref("primpath"))

    outputs = [c for c in subnet.children() if c.type().name() == "output"]
    output = outputs[0] if outputs else subnet.createNode("output", "output0")
    output.setInput(0, default)
    output.setDisplayFlag(True)
    subnet.layoutChildren()


def top_parameters(sockets, reference):
    """Parameters of the node: prims, output, camera, resolution, then the Cycles settings."""
    group = hou.ParmTemplateGroup()

    prims = hou.FolderParmTemplate("folder_prims", "Render Settings Primitives",
                                   folder_type=hou.folderType.Collapsible)
    prims.addParmTemplate(hou.StringParmTemplate(
        "primpath", "Render Settings Path", 1, default_value=("/Render/$OS",),
        help="Path of the render settings primitive to create."))
    prims.addParmTemplate(hou.StringParmTemplate(
        "renderproductsparentprimpath", "Render Products Parent Path", 1,
        default_value=("/Render/$OS/Products",),
        help="Parent path of the render product primitive."))
    prims.addParmTemplate(hou.StringParmTemplate(
        "rendervarsparentprimpath", "Render Vars Parent Path", 1,
        default_value=("/Render/$OS/Vars",),
        help="Parent path of the render var primitives."))
    prims.addParmTemplate(hou.ToggleParmTemplate(
        "setlayerrendersettings", "Set as Default Render Settings Prim", default_value=True,
        help="Make these the stage's render settings, used by husk, TOPs and the viewport when "
             "no render settings are chosen."))
    group.append(prims)

    picture = hou.StringParmTemplate(
        "picture", "Output Picture", 1,
        default_value=("$HIP/render/$HIPNAME.$OS.$F4.exr",),
        string_type=hou.stringParmType.FileReference,
        file_type=hou.fileType.Image,
        help="Image file to render to.")
    group.append(picture)

    image_filters = hou.StringParmTemplate(
        "imagefilters", "Image Filters", 1,
        help="Image filter list primitives (made by the Image Filter LOP) that husk applies to "
             "the rendered AOVs, like a slap comp.")
    image_filters.setTags({"script_action": "import loputils\n"
                                            "loputils.selectPrimsInParm(kwargs, True)",
                           "script_action_icon": "BUTTONS_reselect",
                           "script_action_help": "Select image filter list primitives."})
    group.append(image_filters)


    # Camera and resolution like the Render Settings LOP, including its prim and resolution
    # choosers.
    for name in ("camera", "res_mode", "resolution", "resolutionMenu", "pixelAspectRatio"):
        template = reference.parm(name).parmTemplate() if reference.parm(name) else \
            reference.parmTuple(name).parmTemplate()
        template = template.clone()
        template.setConditional(hou.parmCondType.DisableWhen, "")
        group.append(template)

    # Sets Blender's values instead of changing the parameter defaults, see BLENDER_DEFAULTS.
    values = [(hou.text.encodeParm(name), value)
              for name, value in rendersettings2ds.BLENDER_DEFAULTS.items()]
    group.append(hou.ButtonParmTemplate(
        "blender_defaults", "Blender Defaults",
        script_callback="node = kwargs['node']; [node.parm(n).set(v) for n, v in %r]" % values,
        script_callback_language=hou.scriptLanguage.Python,
        help="Set Blender's defaults for final renders: 4096 samples, denoising, Light "
             "Threshold 0.01, bounces 12 total, 4 diffuse, 4 glossy, 12 "
             "transmission, 0 volume and 8 transparent, Filter Glossy 1, Blackman-Harris pixel "
             "filter of width 1.5, transparent glass Roughness Threshold 0.1 and 3D Curves. "
             "Denoising stays on the GPU (Blender denoises final renders on the CPU). Revert to "
             "Defaults returns to the node defaults (the same, but 16 samples, Min Samples 4, "
             "Denoise Start Sample 2, spatial splits and automatic texture cache)."))

    # The Cycles settings, in Blender's layout.
    ds = rendersettings2ds.Writer(sockets, "lop").generate()
    cycles = hou.ParmTemplateGroup()
    cycles.setToDialogScript(ds)
    # The AOVs, Bake and Advanced tabs of the layout get the passes, bake, deep and checkpointing
    # parameters. Found by label:
    # Houdini names the tabs of a strip after the first one (cycles_sampling_1_<n>).
    extended = {"AOVs": aov_parameters, "Bake": bake_parameters, "Advanced": advanced_parameters}
    for entry in cycles.entries():
        if entry.type() == hou.parmTemplateType.Folder and entry.label() in extended:
            entry = entry.clone()
            extended.pop(entry.label())(entry)
        group.append(entry)
    if extended:
        raise RuntimeError("Folders %s not in the layout" % sorted(extended))
    return group


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", required=True, help="Path to render_settings.json")
    parser.add_argument("--ds-dir", required=True,
                        help="Directory with HdCyclesPlugin_Global.ds (soho/parameters)")
    parser.add_argument("--hda-install-dir", required=True, help="Directory to write the HDA to")
    args = parser.parse_args()

    sockets = rendersettings2ds.load_sockets(args.json)
    os.makedirs(args.hda_install_dir, exist_ok=True)
    hda_path = os.path.join(args.hda_install_dir, "cycles-rendersettings.hda")

    # Start from scratch, also when an earlier install of the node is loaded.
    lop_type = hou.lopNodeTypeCategory().nodeTypes().get(NODE_TYPE)
    if lop_type:
        for definition in lop_type.allInstalledDefinitions():
            hou.hda.uninstallFile(definition.libraryFilePath(), change_oplibraries_file=False)
    if os.path.exists(hda_path):
        os.remove(hda_path)

    stage = hou.node("/stage")
    reference = stage.createNode("rendersettings")
    subnet = stage.createNode("subnet", NODE_TYPE)
    build_contents(subnet, sockets, args.ds_dir)

    hda_node = subnet.createDigitalAsset(
        name=NODE_TYPE, hda_file_name=hda_path, description=LABEL,
        min_num_inputs=0, max_num_inputs=1, ignore_external_references=True)
    definition = hda_node.type().definition()
    definition.setParmTemplateGroup(top_parameters(sockets, reference))
    definition.setIcon("$CYCLES_ICON")
    definition.addSection("Tools.shelf", TOOL_XML)
    # Show the warnings of the inner AOV script (camera, custom LPEs, light groups, bake) on the
    # node, like Karma's LOP does with its message nodes; inner node messages stay hidden otherwise.
    definition.addSection("MessageNodes", "aovs")
    definition.setVersion("2")
    definition.addSection("SyncNodeVersion", SYNC_NODE_VERSION % [
        setting["name"] for setting in rendersettings2ds.LEGACY_SETTINGS])
    definition.setExtraFileOption("SyncNodeVersion/IsPython", True)
    definition.setExtraFileOption("SyncNodeVersion/IsScript", True)
    definition.setExtraFileOption("UnlockOnCreate", False)
    node_help.add_help(definition, lambda: node_help.hda_wiki(
        definition, LABEL, "lop", "Render settings, product and render vars for Cycles in one node.",
        ["Like the Karma Render Settings LOP, this node creates the render settings, render product "
         "and render var primitives for rendering with Cycles: output picture, camera and "
         "resolution at the top, and the Cycles render settings below, laid out like Blender's "
         "Cycles render properties. Unlike the Cycles tab of the Render Settings LOP, every "
         "setting is authored, so the node fully defines the render.", "",
         "See %s and %s." % (node_help.manual_link("Render settings", "render-settings.md"),
                             node_help.manual_link("AOVs and render passes", "aovs.md"))]), log)
    definition.save(hda_path)

    # Check that the node creates the render prims with the expected settings.
    hou.hda.installFile(hda_path, change_oplibraries_file=False)
    test = stage.createNode(NODE_TYPE)
    test.parm(hou.text.encodeParm("cycles:samples")).set(64)
    stage_prims = test.stage()
    settings_prim = stage_prims.GetPrimAtPath("/Render/%s" % test.name())
    if not settings_prim:
        raise RuntimeError("Render settings prim not created")
    samples = settings_prim.GetAttribute("cycles:samples").Get()
    if samples != 64:
        raise RuntimeError("cycles:samples is %r instead of 64" % samples)
    for path, type_name in (("Products/renderproduct", "RenderProduct"),
                            ("Vars/beauty", "RenderVar")):
        prim = stage_prims.GetPrimAtPath("/Render/%s/%s" % (test.name(), path))
        if not prim or prim.GetTypeName() != type_name:
            raise RuntimeError("%s prim %s not created" % (type_name, path))
    default = stage_prims.GetMetadata("renderSettingsPrimPath")
    if default != settings_prim.GetPath().pathString:
        raise RuntimeError("Default render settings prim is %r" % default)
    test.parm("aov_diffuse_direct").set(True)
    test.parm("aov_lpe_combineddiffuse").set(True)
    test.parm("shader_aovs").set(1)
    test.parm("primvar_aovs").set(1)
    test.parm("lightgroups").set(1)
    test.parm("lightgroup_name1").set("key")
    stage_prims = test.stage()
    product = stage_prims.GetPrimAtPath("/Render/%s/Products/renderproduct" % test.name())
    targets = [str(t).rsplit("/", 1)[1]
               for t in product.GetRelationship("orderedVars").GetTargets()]
    if targets != ["beauty", "DiffDir", "combineddiffuse", "AOV", "Cd", "Combined_key"]:
        raise RuntimeError("Unexpected render vars %r" % targets)
    # Custom LPEs come last; a row whose name a render var took is skipped (KNOWN_ISSUES #131)
    test.parm("custom_lpes").set(2)
    for i, name in ((1, "Combined_key"), (2, "mine")):
        test.parm("custom_lpe_name%d" % i).set(name)
        test.parm("custom_lpe_expr%d" % i).set("C<RD>L")
    stage_prims = test.stage()
    product = stage_prims.GetPrimAtPath("/Render/%s/Products/renderproduct" % test.name())
    targets = [str(t).rsplit("/", 1)[1]
               for t in product.GetRelationship("orderedVars").GetTargets()]
    source = stage_prims.GetPrimAtPath("/Render/%s/Vars/Combined_key" % test.name()).GetAttribute(
        "sourceName").Get()
    if targets[5:] != ["Combined_key", "mine"] or source != "lightgroup:key":
        raise RuntimeError("Unexpected render vars with Custom LPEs %r (%s)" % (targets, source))
    test.parm("custom_lpes").set(0)
    test.parm("splitrendervars").set(True)
    stage_prims = test.stage()
    settings_prim = stage_prims.GetPrimAtPath("/Render/%s" % test.name())
    products = [str(t).rsplit("/", 1)[1]
                for t in settings_prim.GetRelationship("products").GetTargets()]
    if products != ["renderproduct_color", "renderproduct_DiffDir",
                    "renderproduct_combineddiffuse", "renderproduct_AOV",
                    "renderproduct_Cd", "renderproduct_Combined_key"]:
        raise RuntimeError("Unexpected split render products %r" % products)
    # Checkpoint: one more product, not split
    test.parm("outputcheckpoint").set(True)
    stage_prims = test.stage()
    settings_prim = stage_prims.GetPrimAtPath("/Render/%s" % test.name())
    targets = settings_prim.GetRelationship("products").GetTargets()
    checkpoint = stage_prims.GetPrimAtPath(targets[-1])
    file_name = checkpoint.GetAttribute("productName").Get(hou.frame())
    if len(targets) != 7 or checkpoint.GetName() != "checkpoint" or \
            checkpoint.GetAttribute("productType").Get() != "cycles:checkpoint" or \
            checkpoint.GetAttribute("saveFrequency").Get() != 60 or \
            not checkpoint.GetAttribute("resume").Get() or \
            not str(file_name).endswith(".0001.checkpoint"):
        raise RuntimeError("Unexpected checkpoint product %r, %r" % (targets, file_name))
    test.parm("outputcheckpoint").set(False)
    test.parm("splitrendervars").set(False)
    lights = stage.createNode("pythonscript")
    lights.parm("python").set("\n".join([
        "import hou",
        "from pxr import Sdf, UsdGeom, UsdLux",
        "stage = hou.pwd().editableStage()",
        "UsdLux.SphereLight.Define(stage, '/lights/key').GetPrim().CreateAttribute(",
        "    'inputs:karma:light:lpetag', Sdf.ValueTypeNames.String).Set('key')",
        "UsdLux.DomeLight.Define(stage, '/lights/dome')",
        "UsdGeom.Xform.Define(stage, '/geo')"]))
    test.setInput(0, lights)
    test.parm("lightgroups_auto").set(True)
    stage_prims = test.stage()
    product = stage_prims.GetPrimAtPath("/Render/%s/Products/renderproduct" % test.name())
    targets = [str(t).rsplit("/", 1)[1]
               for t in product.GetRelationship("orderedVars").GetTargets()]
    dome = stage_prims.GetPrimAtPath("/lights/dome").GetAttribute(
        "inputs:cycles:light:lightgroup").Get()
    rest = stage_prims.GetPrimAtPath("/geo").GetAttribute("primvars:cycles:object:lightgroup")
    if targets[5:] != ["Combined_key", "Combined_Environment", "Combined_Rest"] or \
            dome != "Environment" or rest.Get() != "Rest":
        raise RuntimeError("Unexpected automatic light groups %r, %r" % (targets, dome))
    # Split per LPE Tag: Karma's render vars per light tag and for the emissive objects
    test.parm("lightgroups_auto").set(False)
    test.parm("combineddiffuseperlpe").set(True)
    test.parm("beautyperlpe").set(True)
    stage_prims = test.stage()
    product = stage_prims.GetPrimAtPath("/Render/%s/Products/renderproduct" % test.name())
    split = [(str(t).rsplit("/", 1)[1], stage_prims.GetPrimAtPath(t).GetAttribute(
        "sourceName").Get()) for t in product.GetRelationship("orderedVars").GetTargets()]
    if split[1:3] + split[4:7] != [
            ("beauty_emission", "C.*O"), ("beauty_key", "C.*<L.'key'>"),
            ("combineddiffuse", "C<RD>.*L"), ("combineddiffuse_emission", "C<RD>.*O"),
            ("combineddiffuse_key", "C<RD>.*<L.'key'>")]:
        raise RuntimeError("Unexpected Split per LPE Tag render vars %r" % split)
    test.parm("combineddiffuseperlpe").set(False)
    test.parm("beautyperlpe").set(False)
    # Bake Type: Glossy without Color is the raw pass
    bake_object = test.parm(hou.text.encodeParm("cycles:bake_object"))
    bake_object.set("/geo")
    test.parm("bake_type").set("glossy")
    test.parm("bake_use_pass_color").set(False)
    glossy = test.stage().GetPrimAtPath("/Render/%s/Vars/BakeGlossy" % test.name())
    source = glossy.GetAttribute("sourceName").Get() if glossy else None
    if source != "glossy":
        raise RuntimeError("Unexpected bake type render var source %r" % source)
    # Bake Type: Shadow bakes the Shadow Catcher pass
    test.parm("bake_type").set("shadow")
    shadow = test.stage().GetPrimAtPath("/Render/%s/Vars/BakeShadow" % test.name())
    if not shadow or shadow.GetAttribute("sourceName").Get() != "shadow_catcher":
        raise RuntimeError("Unexpected Shadow bake type render var %r" % shadow)
    for parm in (bake_object, test.parm("bake_type"), test.parm("bake_use_pass_color")):
        parm.revertToDefaults()
    test.setInput(0, None)
    test.parm("blender_defaults").pressButton()
    settings_prim = test.stage().GetPrimAtPath("/Render/%s" % test.name())
    for name, value in rendersettings2ds.BLENDER_DEFAULTS.items():
        # Settings in disabled panels are not authored (Transparent Glass is off).
        authored = settings_prim.GetAttribute(name).Get()
        if authored is None:
            authored = test.parm(hou.text.encodeParm(name)).eval()
        same = (str(authored) == value if isinstance(value, str) else
                abs(authored - value) <= 1e-6)
        if not same:
            raise RuntimeError("Blender Defaults authored %s = %r instead of %r"
                               % (name, authored, value))
    log("Wrote %s (%d settings)" % (hda_path, len(list(rendersettings2ds.settings()))))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        import traceback
        traceback.print_exc()
        log("Error: %s" % e)
        sys.exit(1)
