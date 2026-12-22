#!/usr/bin/env hython
"""
Generate the Cycles Render Settings LOP.

Usage:
    hython cyclesrendersettings2hda.py --json <render_settings.json> --ds-dir <soho/parameters>
        --hda-install-dir <output_dir> [--no-dlss]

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
from pxr import UsdGeom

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


# The AOV toggles, in Karma's sections (Karma Render Settings LOP, Image Output > AOVs) with Karma's
# labels: (section, open by default, [(parm, label, [render var (name, source, source type, data
# type)])]). A (label, [toggles]) entry is a collapsed subsection. Light path expressions have the
# names of Karma's AOVs and include the albedo, like Karma's. Passes that hold data, not colors,
# have float types: husk converts color types from the OCIO scene_linear role to the output color
# space when saving (wrong for positions, IDs, ... unless scene_linear is the output space).
# Blender's light passes are under Advanced > Cycles Passes (CYCLES_PASSES); its color passes are
# the albedo AOVs (bit for bit), an Extra Render Var with Source Type Cycles Pass renders any pass.
def lpe(parm, label, name, expr):
    return ("aov_lpe_" + parm, label, [(name, expr, "lpe", "color3f")])


AOV_SECTIONS = [
    ("Beauty", True, [
        lpe("beautyunshadowed", "Beauty Unshadowed", "beautyunshadowed", "unoccluded;C.*[LO]"),
        lpe("shadow", "Shadow", "shadow", "shadow;C.*[LO]"),
    ]),
    ("Diffuse", True, [
        lpe("combineddiffuse", "Combined Diffuse", "combineddiffuse", "C<RD>.*L"),
        lpe("directdiffuse", "Direct Diffuse", "directdiffuse", "C<RD>L"),
        lpe("indirectdiffuse", "Indirect Diffuse", "indirectdiffuse", "C<RD>.+L"),
        ("Unshadowed", [
            lpe("combineddiffuseunshadowed", "Combined Diffuse Unshadowed",
                "combineddiffuseunshadowed", "unoccluded;C<RD>.*L"),
            lpe("directdiffuseunshadowed", "Direct Diffuse Unshadowed",
                "directdiffuseunshadowed", "unoccluded;C<RD>L"),
            lpe("indirectdiffuseunshadowed", "Indirect Diffuse Unshadowed",
                "indirectdiffuseunshadowed", "unoccluded;C<RD>.+L"),
        ]),
        ("Shadow", [
            lpe("combineddiffuseshadow", "Combined Diffuse Shadow", "combineddiffuseshadow",
                "shadow;C<RD>.*L"),
            lpe("directdiffuseshadow", "Direct Diffuse Shadow", "directdiffuseshadow",
                "shadow;C<RD>L"),
            lpe("indirectdiffuseshadow", "Indirect Diffuse Shadow", "indirectdiffuseshadow",
                "shadow;C<RD>.+L"),
        ]),
    ]),
    ("Glossy Reflection", True, [
        lpe("combinedglossyreflection", "Combined Glossy Reflection", "combinedglossyreflection",
            "C<RG>.*L"),
        lpe("directglossyreflection", "Direct Glossy Reflection", "directglossyreflection",
            "C<RG>L"),
        lpe("indirectglossyreflection", "Indirect Glossy Reflection", "indirectglossyreflection",
            "C<RG>.+L"),
    ]),
    ("Glossy Transmission", True, [
        lpe("glossytransmission", "Glossy Transmission", "glossytransmission", "C<TG>.*L"),
        lpe("alphatransmission", "Alpha Transmission", "alphatransmission", "!C<TG>*B"),
    ]),
    ("Volume", True, [
        lpe("combinedvolume", "Combined Volume", "combinedvolume", "CV.*L"),
        lpe("directvolume", "Direct Volume", "directvolume", "CVL"),
        lpe("indirectvolume", "Indirect Volume", "indirectvolume", "CV.+L"),
    ]),
    ("Emission", True, [
        lpe("combinedemission", "Combined Emission", "combinedemission", "C.*O"),
        lpe("directemission", "Direct Emission", "directemission", "CO"),
        lpe("indirectemission", "Indirect Emission", "indirectemission", "C.+O"),
    ]),
    ("Albedo", True, [
        lpe("albedo", "Albedo", "albedo", "CDA"),
        lpe("albedoglossyreflection", "Albedo Glossy Reflection", "albedoglossyreflection",
            "C<RG>A"),
        lpe("albedoglossytransmission", "Albedo Glossy Transmission", "albedoglossytransmission",
            "C<TG>A"),
        lpe("albedotransmitteddiffuse", "Albedo Transmitted Diffuse", "albedotransmitteddiffuse",
            "C<TG>*DA"),
    ]),
    ("Other", True, [
        lpe("visiblelights", "Visible Lights", "visiblelights", "CL"),
        lpe("sss", "SSS", "sss", "C<TD>.*L"),
        lpe("coat", "Coat", "coat", "C<...'coat'>.*L"),
        lpe("holdout", "Holdout", "holdout", "holdout;C.*[LO]"),
        ("aov_environment", "Environment", [("Env", "background", "raw", "color3f")]),
        ("aov_ao", "Ambient Occlusion", [("AO", "ao", "raw", "color3f")]),
        ("aov_shadow_catcher", "Shadow Catcher",
         [("Shadow Catcher", "shadow_catcher", "raw", "color3f")]),
    ]),
    ("Ray / Data", True, [
        ("aov_depth", "Depth", [("Depth", "depth", "raw", "float")]),
        ("aov_position", "Position", [("Position", "position", "raw", "float3")]),
        ("aov_normal", "Normal", [("Normal", "normal", "raw", "float3")]),
        ("aov_uv", "UV", [("UV", "uv", "raw", "float3")]),
        ("aov_vector", "Motion Vector", [("Vector", "motion", "raw", "float4")]),
        ("aov_mist", "Mist", [("Mist", "mist", "raw", "float")]),
        ("aov_object_index", "Object ID", [("IndexOB", "object_id", "raw", "float")]),
        ("aov_material_index", "Material ID", [("IndexMA", "material_id", "raw", "float")]),
        ("aov_denoising", "Denoising Data", [
            ("Denoising Normal", "denoising_normal", "raw", "float3"),
            ("Denoising Albedo", "denoising_albedo", "raw", "color3f"),
            ("Denoising Depth", "denoising_depth", "raw", "float")]),
    ]),
]

# Blender's light passes, under Advanced > Cycles Passes: not the light of the LPE AOVs above
# (session 70 check, doc/aovs.md): divided by the color, with diffuse transmission in Diffuse and the
# emissive objects (O) in every row, which Karma's AOVs leave out.
CYCLES_PASSES = [
    ("aov_diffuse_direct", "Diffuse Direct", [("DiffDir", "diffuse_direct", "raw", "color3f")]),
    ("aov_diffuse_indirect", "Diffuse Indirect",
     [("DiffInd", "diffuse_indirect", "raw", "color3f")]),
    ("aov_glossy_direct", "Glossy Direct", [("GlossDir", "glossy_direct", "raw", "color3f")]),
    ("aov_glossy_indirect", "Glossy Indirect",
     [("GlossInd", "glossy_indirect", "raw", "color3f")]),
    ("aov_transmission_direct", "Transmission Direct",
     [("TransDir", "transmission_direct", "raw", "color3f")]),
    ("aov_transmission_indirect", "Transmission Indirect",
     [("TransInd", "transmission_indirect", "raw", "color3f")]),
    ("aov_volume_direct", "Volume Direct", [("VolumeDir", "volume_direct", "raw", "color3f")]),
    ("aov_volume_indirect", "Volume Indirect",
     [("VolumeInd", "volume_indirect", "raw", "color3f")]),
    ("aov_emission", "Emission", [("Emit", "emission", "raw", "color3f")]),
]

# Blender's debug passes, under Advanced > Debug AOVs: rendered only with its section toggle on.
DEBUG_TOGGLE = "aov_debug"
DEBUG_AOVS = [
    ("aov_sample_count", "Sample Count",
     [("Debug Sample Count", "sample_count", "raw", "float")]),
    # CPU only, like Blender's (milliseconds per pixel)
    ("aov_render_time", "Render Time", [("Debug Render Time", "render_time", "raw", "float")]),
    # Rays traced per pixel, summed over the samples (CPU and GPU)
    ("aov_ray_count", "Ray Count", [("Debug Ray Count", "ray_count", "raw", "float")]),
    ("aov_indirect_ray_count", "Indirect Ray Count",
     [("Debug Indirect Ray Count", "indirect_ray_count", "raw", "float")]),
    # Volume path guiding and null scattering
    ("aov_volume_scatter", "Volume Scatter",
     [("VolumeScatter", "volume_scatter", "raw", "float")]),
    ("aov_volume_transmit", "Volume Transmit",
     [("VolumeTransmit", "volume_transmit", "raw", "float")]),
    ("aov_volume_majorant", "Volume Majorant",
     [("VolumeMajorant", "volume_majorant", "raw", "float")]),
]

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


def section_toggles(entries):
    """The toggles of a section, with those of its subsections."""
    for entry in entries:
        if len(entry) == 2:
            yield from entry[1]
        else:
            yield entry


# Quick Select: the toggles each button turns on (all the other AOV toggles off). Beauty Breakdown
# adds up to the beauty (light ends L, emissive objects O; coat is part of Glossy Reflection).
QUICK_SELECT = [
    ("none", "None", []),
    ("breakdown", "Beauty Breakdown", [
        "aov_lpe_directdiffuse", "aov_lpe_indirectdiffuse", "aov_lpe_directglossyreflection",
        "aov_lpe_indirectglossyreflection", "aov_lpe_glossytransmission", "aov_lpe_sss",
        "aov_lpe_combinedvolume", "aov_lpe_combinedemission", "aov_lpe_visiblelights"]),
    ("utility", "Utility", [
        "aov_depth", "aov_position", "aov_normal", "aov_uv", "aov_vector", "aov_object_index",
        "aov_material_index", "aov_lpe_albedo", "aov_cryptomatte_object",
        "aov_cryptomatte_material"]),
]
QUICK_SELECT.append(("common", "All Common", QUICK_SELECT[1][2] + QUICK_SELECT[2][2] + [
    "aov_lpe_shadow", "aov_environment", "aov_ao"]))

# More enabled AOVs than this: a note that the viewport renders every one (ROADMAP 93, 102)
AOV_COUNT_WARNING = 24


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


# Python Script LOP inside the node: authors a render var for every enabled AOV and Extra Render
# Var and adds it to the render product.
AOV_SCRIPT = """import hou
from pxr import Sdf, Tf, Usd, UsdGeom, UsdLux, UsdRender

PASSES = %r
DEBUG, DEBUG_TOGGLE = %r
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
# The name asked for by each render var prim, and its source
var_prims = {}
warnings = []


def add_var(name, source, source_type, data_type, prim_name=None):
    prim_name = Tf.MakeValidIdentifier(prim_name or name)
    # Two names can give one prim name ("key light" and "key-light"). The second gets a number, also
    # in its image name: husk gives names that only differ as these do the same image. A light tag
    # "emission" even has the name of the emissive objects' split.
    wanted, first = name, var_prims.get(prim_name)
    while var_prims.setdefault(prim_name, (wanted, source)) != (wanted, source):
        prim_name += "_2"
        name += "_2"
    if name != wanted:
        warnings.append("Render vars %%s and %%s have the same prim name: %%s (%%s) is written as %%s"
                        %% (first[0], wanted, wanted, source, name))
    added.update((wanted, name, prim_name))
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


# Split per LPE Tag, like Karma's LOP (husd/karmautils.py _create_aov): a render var per light
# tag (karma:light:lpetag of the visible lights, geometry lights included) but the omitted ones, the
# first LPE Tag AOV Limit of them by name, and one for the emissive objects. Per AOV (<aov>perlpe,
# Karma's names) or all.


def split_on(name):
    return (name != "beauty" and top.evalParm("lpe_split")) or top.evalParm(name + "perlpe")


# The enabled Extra Render Vars rows: (index, name, source type, source, data type, split)
extra = [(i, top.evalParm("name%%d" %% i).strip(), top.parm("sourceType%%d" %% i).evalAsString(),
          top.evalParm("sourceName%%d" %% i).strip(), top.parm("dataType%%d" %% i).evalAsString(),
          top.evalParm("split%%d" %% i))
         for i in range(1, top.evalParm("extrarendervars") + 1) if top.evalParm("enable%%d" %% i)]

group_attr = "inputs:cycles:light:lightgroup"


def own_group(prim):
    attr = prim.GetAttribute(group_attr)
    return attr.Get() if attr else None


def cycles_group(prim):
    # A light's Cycles light group, for geometry lights also the object's (hydra/mesh_light.cpp, of
    # an array the first element)
    group = own_group(prim)
    if not group and prim.IsA(UsdGeom.Gprim):
        primvar = UsdGeom.PrimvarsAPI(prim).FindPrimvarWithInheritance("cycles:object:lightgroup")
        group = primvar.Get() if primvar else None
        if group and not isinstance(group, str):
            group = group[0]
    return group


def light_tag(prim):
    # A Cycles light group wins over the tag, as in the delegate
    if cycles_group(prim):
        return None
    # The older name first, like the delegate (hydra/util.h GetKarmaLightValue)
    for attr_name in ("karma:light:lpetag", "inputs:karma:light:lpetag"):
        attr = prim.GetAttribute(attr_name)
        tag = attr.Get() if attr else None
        if tag is not None:
            return tag
    return None


# The roots of prototypes below an "over" (USD's way to hide them: only their point instancers show
# them), and the prims above them. Prototypes below a "class" do not render
hidden = set()


def prototype_range(root):
    return Usd.PrimRange(root, Usd.TraverseInstanceProxies(
        Usd.PrimIsActive & Usd.PrimIsLoaded & ~Usd.PrimIsAbstract & Usd.PrimHasDefiningSpecifier))


def scene_prims():
    # stage.Traverse() and the hidden prototypes
    done = set()
    ranges = [stage.Traverse(Usd.TraverseInstanceProxies())]
    for prims in ranges:
        for prim in prims:
            if prim.IsA(UsdGeom.PointInstancer):
                for path in UsdGeom.PointInstancer(prim).GetPrototypesRel().GetForwardedTargets():
                    root = stage.GetPrimAtPath(path)
                    if root and not root.IsDefined() and path not in done:
                        done.add(path)
                        hidden.update(path.GetPrefixes())
                        ranges.append(prototype_range(root))
            yield prim


# Per prototype below its point instancer or hidden, the Cycles light groups of its points, "" for
# none: they beat the tag of a geometry light, and those of an outer instancer
point_groups = {}
splitting = any(split_on(name) for name in LPE_SPLIT) or any(
    row[5] and row[2] == "lpe" for row in extra)
if splitting or top.evalParm("lightgroups_auto"):
    for prim in scene_prims():
        if not prim.IsA(UsdGeom.PointInstancer):
            continue
        group = UsdGeom.PrimvarsAPI(prim).FindPrimvarWithInheritance("cycles:object:lightgroup")
        values = group.ComputeFlattened() if group else None
        instancer = UsdGeom.PointInstancer(prim)
        indices = instancer.GetProtoIndicesAttr().Get() or []
        for i, path in enumerate(instancer.GetPrototypesRel().GetForwardedTargets()):
            inside = path.HasPrefix(prim.GetPath())
            if not inside and path not in hidden:
                continue
            if values and not isinstance(values, str):
                point_groups.setdefault(path, set()).update(
                    value for value, index in zip(values, indices) if index == i)
            elif not inside:
                # Outside it, prototypes inherit nothing from the instancer
                point_groups.setdefault(path, set()).add(values or "")


def instance_groups(prim):
    return next((point_groups[path] for path in reversed(prim.GetPath().GetPrefixes())
                 if path in point_groups), None)


# Light groups, with Blender's pass names
groups = [top.evalParm("lightgroup_name%%d" %% i)
          for i in range(1, top.evalParm("lightgroups") + 1)]
if top.evalParm("lightgroups_auto"):
    # A group per light without one, named after the light, dome lights in "Environment", and
    # the objects without a group in "Rest": a constant primvar on the root prims, inherited by
    # every object below that has none of its own. A Karma LPE tag is a group, as in the delegate.
    named = {}
    tagged = []
    # Instanceable prims with a tagged object inside, and the prims above them
    held = set()
    # Prims without "Rest": point instancers with a group per point, and the prototypes outside
    # their point instancer that has a group: one of their own would beat it (hydra/geometry.inl)
    no_rest = set()
    point_tags = []

    def hold_prototypes(instancer):
        for path in UsdGeom.PointInstancer(instancer).GetPrototypesRel().GetForwardedTargets():
            root = stage.GetPrimAtPath(path)
            if not root or path in no_rest:
                continue
            if not path.HasPrefix(instancer.GetPath()):
                no_rest.add(path)
                held.update(path.GetPrefixes()[:-1])
            for prim in prototype_range(root):
                if prim.IsA(UsdGeom.PointInstancer) and prim != instancer:
                    hold_prototypes(prim)

    # Also the lights inside instanceable prims, which can only be read.
    for prim in scene_prims():
        if not (prim.IsA(UsdLux.BoundableLightBase) or prim.IsA(UsdLux.NonboundableLightBase)):
            # A Cycles group of its own (object, point instancer, geometry light) also gets its
            # Combined image, so the light group images add up to the beauty (KNOWN_ISSUES #194)
            for own in (UsdGeom.PrimvarsAPI(prim).GetPrimvar("cycles:object:lightgroup"),
                        prim.GetAttribute(group_attr)):
                value = own.Get() if own and own.HasAuthoredValue() else None
                groups.extend(sorted(set(value)) if value and not isinstance(value, str) else
                              [value])
            # An object's tag, for geometry lights the light's, unless a Cycles group beats it. An
            # empty one of the object beats only the object's tag (hydra/mesh_light.cpp)
            attr = prim.GetAttribute("primvars:karma:object:lpetag")
            tag = light_tag(prim) or (attr.Get() if attr else None)
            group = UsdGeom.PrimvarsAPI(prim).FindPrimvarWithInheritance("cycles:object:lightgroup")
            if isinstance(tag, str) and not own_group(prim) and (
                    light_tag(prim) or not (group and group.HasAuthoredValue())):
                points = instance_groups(prim)
                if points and any(points) and (light_tag(prim) or "" not in points):
                    # Not written: a group of its own would replace those of the points
                    if "" in points:
                        groups.append(tag)
                else:
                    tagged.append((prim, tag))
                    if tag and prim.IsInstanceProxy():
                        held.update(prim.GetPath().GetPrefixes())
            if prim.IsA(UsdGeom.PointInstancer):
                # Its group or else its tag, also a parent's: one value, or one per point
                primvars = UsdGeom.PrimvarsAPI(prim)
                group = primvars.FindPrimvarWithInheritance("cycles:object:lightgroup")
                # Invalid below a parent with values per point
                grouped = bool(group) and group.HasAuthoredValue()
                if not grouped:
                    group = primvars.FindPrimvarWithInheritance("karma:object:lpetag")
                value = group.ComputeFlattened() if group else None
                if value and (isinstance(value, str) or any(value) and
                              group.GetInterpolation() != UsdGeom.Tokens.constant):
                    hold_prototypes(prim)
                    if not grouped and not isinstance(value, str):
                        point_tags.append((prim, group.GetInterpolation(), value))
                        no_rest.add(prim.GetPath())
                        if prim.IsInstanceProxy():
                            held.update(prim.GetPath().GetPrefixes())
            continue
        name = own_group(prim) or light_tag(prim)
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
    # The delegate reads an object's tag only without a light group, also an inherited one: write
    # the tag as the group, or "Rest" would replace it. An empty tag clears the parent's.
    object_groups = {}

    def children(prim):
        return [child for child in prim.GetFilteredChildren(
                    Usd.PrimIsActive & Usd.PrimIsLoaded & ~Usd.PrimIsAbstract)
                if child.IsDefined() or child.GetPath() in hidden]

    def add_object_group(prim, name):
        # Objects inside an instance can't be edited and lose their tag to any group it inherits,
        # also a blocked one: write the group on the prims beside the instance.
        if prim.GetPath() in held:
            for child in children(prim):
                if child.GetPath() not in no_rest:
                    add_object_group(child, name)
        elif not UsdGeom.PrimvarsAPI(prim).GetPrimvar(
                "cycles:object:lightgroup").HasAuthoredValue():
            object_groups[prim] = name

    for root in children(stage.GetPseudoRoot()):
        if root.GetPath() not in no_rest:
            add_object_group(root, "Rest")
    for prim, tag in tagged:
        if not prim.IsInstanceProxy():
            add_object_group(prim, tag or "Rest")
        groups.append(tag)
    for prim, name in object_groups.items():
        UsdGeom.PrimvarsAPI(prim).CreatePrimvar(
            "cycles:object:lightgroup", Sdf.ValueTypeNames.String,
            UsdGeom.Tokens.constant).Set(name)
    # Prototypes below the instancer do not inherit a group per point, nor one from above it
    for prim, interpolation, values in point_tags:
        if not prim.IsInstanceProxy():
            UsdGeom.PrimvarsAPI(prim).CreatePrimvar(
                "cycles:object:lightgroup", Sdf.ValueTypeNames.StringArray,
                interpolation).Set([value or "Rest" for value in values])
        groups.extend(sorted(set(values)))
    instances = [str(path) for path in sorted(held) if stage.GetPrimAtPath(path).IsInstance() and
                 not stage.GetPrimAtPath(path).IsInstanceProxy()]
    if instances:
        warnings.append("Objects without an LPE tag inside instanceable prims that hold LPE tags "
                        "are in no light group: %%s" %% " ".join(instances))
    groups.append("Rest")

# After the automatic light groups, which can have the name of a tag
tags = []
if splitting:
    # The groups that hold a light: an expression finds a tag by the name of the light group, so a
    # tag that no light is in would give a black image
    found, used = set(), set()
    for prim in scene_prims():
        if not prim.HasAPI(UsdLux.LightAPI):
            continue
        if UsdGeom.Imageable(prim).ComputeVisibility() == UsdGeom.Tokens.invisible:
            continue
        for prop in prim.GetProperties():
            if prop.GetName().endswith("karma:light:lpetag") and prop.Get():
                found.add(prop.Get())
        points = instance_groups(prim) if prim.IsA(UsdGeom.Gprim) else None
        used.update(cycles_group(prim) or group or light_tag(prim)
                    for group in ([""] if points is None else points))
    found &= used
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
debug = top.evalParm(DEBUG_TOGGLE)
for parm, render_vars in PASSES:
    if top.evalParm(parm) and (debug or parm not in DEBUG):
        for render_var in render_vars:
            add_var(*render_var)
            if render_var[2] == "lpe":
                split_var(render_var[0], render_var[1], render_var[3])

for parm, layer, levels_parm in CRYPTOMATTE:
    if top.evalParm(parm):
        levels = top.evalParm(levels_parm)
        for i in range((levels + 1) // 2):
            add_var("%%s%%02d" %% (layer, i), "%%s%%02d" %% (layer, i), "raw", "float4")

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

# Extra Render Vars, last: a row or a split render var whose name (or prim name) an earlier render
# var took is skipped, the earlier one stays (KNOWN_ISSUES #131). Light path expressions are checked
# by the delegate's own parser (cycles_lpe.py); Split per LPE Tag as Karma's: the light event [LO]
# (or a last L) per tag, and [LO] also as O for the emissive objects. Shader AOVs (AOV Output
# names) and Cycles passes are raw sources, primvars are written to their AOV by every shader.
try:
    import cycles_lpe
except ImportError:
    cycles_lpe = None


def taken(name):
    return name in added or Tf.MakeValidIdentifier(name) in added


SOURCE_TYPES = {"lpe": "lpe", "aov": "raw", "primvar": "primvar", "pass": "raw"}
for i, name, source_type, source, data_type, split in extra:
    # An empty name (a row set from Python) is filled from the source, like the Source callback
    name = name or (cycles_lpe.auto_name(source) if cycles_lpe else Tf.MakeValidIdentifier(source))
    if not name or not source:
        warnings.append("Extra render var %%d needs a name and a source" %% i)
        continue
    if taken(name):
        warnings.append("Extra render var %%s skipped: a render var of that name exists already"
                        %% name)
        continue
    error = None
    if source_type == "lpe":
        error = cycles_lpe.check(source) if cycles_lpe else None
        if error:
            warnings.append("Extra render var %%s (%%s) does not render as written: %%s"
                            %% (name, source, error))
    add_var(name, source, SOURCE_TYPES.get(source_type, "raw"), data_type)
    if source_type != "lpe" or not split or error:
        continue
    if "[LO]" in source:
        variants = [("emission", source.replace("[LO]", "O"))]
        variants += [(tag, source.replace("[LO]", "<L.'%%s'>" %% tag)) for tag in tags]
    elif source.endswith("L"):
        variants = [(tag, source[:-1] + "<L.'%%s'>" %% tag) for tag in tags]
    else:
        warnings.append("Extra render var %%s: Split per LPE Tag needs [LO] or a last L" %% name)
        variants = []
    for suffix, variant in variants:
        if taken(name + "_" + suffix):
            warnings.append("Extra render var %%s: split %%s_%%s skipped: a render var of that name "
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
# renderproduct_<AOV> (as a valid prim name), writing <picture>_<AOV>.<ext>.
SPLIT_SCRIPT = """import os
import hou
from pxr import Tf, Usd, UsdRender

top = hou.pwd().parent()
stage = hou.pwd().editableStage()
parent = top.evalParm("renderproductsparentprimpath")
product = UsdRender.Product(stage.GetPrimAtPath(parent + "/renderproduct"))
name_attr = product.GetProductNameAttr()
time = Usd.TimeCode(hou.frame()) if name_attr.GetNumTimeSamples() else Usd.TimeCode.Default()
stem, ext = os.path.splitext(name_attr.Get(time))
products = []
files = set()
for var_path in product.GetOrderedVarsRel().GetTargets():
    aov = stage.GetPrimAtPath(var_path).GetAttribute("driver:parameters:aov:husk:name").Get()
    split = UsdRender.Product.Define(
        stage, "%s/renderproduct_%s" % (parent, Tf.MakeValidIdentifier(aov)))
    # A light group or LPE tag can have characters that a file name cannot
    aov = aov.translate({ord(c): "_" for c in '<>:"/|?*' + chr(92)})
    # "Key" and "key" are two render vars, but one file on Windows
    while os.path.normcase(aov) in files:
        aov += "_2"
    files.add(os.path.normcase(aov))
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


# Extra Render Vars: Source Type (menu token, label) and Data Type (render var data type, label)
SOURCE_TYPES = [("lpe", "Light Path Expression"), ("aov", "Shader AOV"), ("primvar", "Primvar"),
                ("pass", "Cycles Pass")]
DATA_TYPES = [("color3f", "Color"), ("color4f", "Color with Alpha"), ("float", "Float"),
              ("float3", "Vector")]

# Cryptomatte layers: (parm, layer name, levels parm). Each render var holds two ranks of a layer.
# The Refract layers see through glass and transparency (refracted Cryptomatte).
CRYPTOMATTE = [
    ("aov_cryptomatte_object", "CryptoObject", "aov_cryptomatte_levels"),
    ("aov_cryptomatte_material", "CryptoMaterial", "aov_cryptomatte_levels"),
    ("aov_cryptomatte_asset", "CryptoAsset", "aov_cryptomatte_levels"),
    ("aov_cryptomatte_object_refract", "CryptoObjectRefract", "aov_cryptomatte_refract_levels"),
    ("aov_cryptomatte_material_refract", "CryptoMaterialRefract",
     "aov_cryptomatte_refract_levels"),
    ("aov_cryptomatte_asset_refract", "CryptoAssetRefract", "aov_cryptomatte_refract_levels"),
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
             "samples, render settings), continue from its samples. Otherwise the render starts "
             "from the first sample. The scene is not compared: after editing it, delete the old "
             "file or turn this off."))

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


def collapsible(name, label, open_=False):
    folder = hou.FolderParmTemplate(name, label, folder_type=hou.folderType.Collapsible)
    if open_:
        folder.setTags({"group_default": "1"})
    return folder


def aov_help(label, render_vars):
    """Help of an AOV toggle: Karma's AOV (render var name and LPE) or the Cycles pass."""
    texts = []
    for name, source, source_type, _ in render_vars:
        texts.append("the %s render var (%s %s)" % (
            name, "light path expression" if source_type == "lpe" else "Cycles pass", source))
    return "Render %s." % ", ".join(texts)


def add_aov_toggle(folder, parm, label, render_vars, conditions=()):
    """A toggle per row, like Karma's LOP; the AOVs Karma splits get its Split per LPE Tag toggle
    (<aov>perlpe) in a second column, after a blank label."""
    toggle = hou.ToggleParmTemplate(parm, label, default_value=False,
                                    help=aov_help(label, render_vars))
    name = render_vars[0][0]
    split = render_vars[0][2] == "lpe" and name in LPE_SPLIT
    for kind, condition in conditions:
        toggle.setConditional(kind, condition)
    toggle.setJoinWithNext(split)
    folder.addParmTemplate(toggle)
    if not split:
        return
    spacer = hou.LabelParmTemplate("aov_spacer_" + name, "Label", column_labels=("",),
                                   is_label_hidden=True)
    spacer.setJoinWithNext(True)
    folder.addParmTemplate(spacer)
    split_toggle = hou.ToggleParmTemplate(
        name + "perlpe", "Split per LPE Tag", default_value=False,
        help="Karma's Split per LPE Tag: one more render var per light tag (the Karma LPE Tag of "
             "the visible lights above this node), %s_<tag> with <L.'tag'> for the light%s. "
             "Advanced > LPE Tag Options sets the omitted tags and the limit." % (
                 name, ", and %s_emission for the emissive objects" % name
                 if LPE_SPLIT[name] > 1 else ""))
    split_toggle.setConditional(hou.parmCondType.DisableWhen, "{ %s == 0 }" % parm)
    folder.addParmTemplate(split_toggle)


def cryptomatte_folder():
    folder = collapsible("folder_aov_cryptomatte", "Cryptomatte")
    helps = {"CryptoObject": "objects (prim paths)", "CryptoMaterial": "materials (prim paths)",
             "CryptoAsset": "assets (parent prim paths)"}
    refract = collapsible("folder_aov_cryptomatte_refract", "Refracted")
    for parm, layer, _ in CRYPTOMATTE:
        base = layer.replace("Refract", "")
        target = refract if base != layer else folder
        target.addParmTemplate(hou.ToggleParmTemplate(
            parm, base.replace("Crypto", ""), default_value=False,
            help=("Render a Cryptomatte for %s: %s00, %s01, ... render vars." % (
                helps[base], layer, layer)) + (
                " Glass and transparent surfaces are replaced by what is seen through them, "
                "rough glass included (Material Settings > Cryptomatte Pass Through)."
                if target is refract else "")))
    folder.addParmTemplate(hou.IntParmTemplate(
        "aov_cryptomatte_levels", "Levels", 1, default_value=(6,), min=2, max=16,
        help="Number of unique objects, materials or assets per pixel, two per render var."))
    refract.addParmTemplate(hou.IntParmTemplate(
        "aov_cryptomatte_refract_levels", "Levels", 1, default_value=(8,), min=2, max=16,
        help="Number of unique objects, materials or assets per pixel of the Refracted layers, "
             "two per render var. A pixel sees more objects through glass: the render warns when "
             "a pixel fills all levels."))
    folder.addParmTemplate(refract)
    return folder


def extra_render_vars_folder():
    """Extra Render Vars, like Karma's: a render var per row from a light path expression, a shader
    AOV, a primvar or a Cycles pass. Preset packs (lpe_presets/*.json on HOUDINI_PATH) fill the
    rows; expressions are checked by the delegate (python3.13libs/cycles_lpe.py)."""
    python = hou.scriptLanguage.Python
    folder = collapsible("folder_aov_extra", "Extra Render Vars", True)
    preset = hou.MenuParmTemplate(
        "rendervar_preset", "Presets", (), (),
        item_generator_script="import cycles_lpe\nreturn cycles_lpe.pack_menu()",
        item_generator_script_language=python,
        help="Preset packs: JSON files in the lpe_presets folders of HOUDINI_PATH (the shipped "
             "ones, and yours in $HOUDINI_USER_PREF_DIR/lpe_presets). The Lighting Breakdown, "
             "RenderMan, Redshift and V-Ray packs add up to the beauty.")
    preset.setJoinWithNext(True)
    folder.addParmTemplate(preset)
    buttons = [
        ("add", "Add", "add_pack(kwargs['node'])",
         "Append the preset's render vars, but the names the list has already."),
        ("replace", "Replace", "add_pack(kwargs['node'], replace=True)",
         "Replace the list with the preset's render vars."),
        ("save", "Save as Preset...", "save_pack(kwargs['node'])",
         "Save the enabled render vars as a preset in $HOUDINI_USER_PREF_DIR/lpe_presets, listed "
         "in Presets from then on."),
    ]
    for i, (name, label, call, help) in enumerate(buttons):
        button = hou.ButtonParmTemplate(
            "rendervar_preset_" + name, label, script_callback="import cycles_lpe; cycles_lpe." + call,
            script_callback_language=python, help=help)
        button.setJoinWithNext(i < len(buttons) - 1)
        folder.addParmTemplate(button)

    rows = hou.FolderParmTemplate("extrarendervars", "Render Vars",
                                  folder_type=hou.folderType.MultiparmBlock)
    rows.setHelp("A render var per row (Karma's Extra Render Vars, with the fields Cycles uses).")
    enable = hou.ToggleParmTemplate("enable#", "Enable", default_value=True, is_label_hidden=True)
    enable.setJoinWithNext(True)
    rows.addParmTemplate(enable)
    off = "{ enable# == 0 }"
    name = hou.StringParmTemplate(
        "name#", "Name", 1,
        help="Render var (AOV) name. Filled from the Source when empty. A name an AOV toggle "
             "above (or an earlier row) has already is skipped, with a warning.")
    name.setConditional(hou.parmCondType.DisableWhen, off)
    rows.addParmTemplate(name)
    source_type = hou.MenuParmTemplate(
        "sourceType#", "Source Type", tuple(t for t, _ in SOURCE_TYPES),
        tuple(label for _, label in SOURCE_TYPES),
        script_callback="import cycles_lpe; cycles_lpe.on_source_type(kwargs)",
        script_callback_language=python,
        help="Light Path Expression: Karma's LPE syntax (see the AOVs documentation). Shader AOV: "
             "the value of the AOV Output shader nodes of that name. Primvar: a primvar (Cd, a "
             "custom attribute, ...), written by every material and the default shader. Cycles "
             "Pass: a render pass of Cycles by name (diffuse_direct, mist, ...), Blender's view "
             "layer passes.")
    source_type.setConditional(hou.parmCondType.DisableWhen, off)
    rows.addParmTemplate(source_type)
    source = hou.StringParmTemplate(
        "sourceName#", "Source", 1,
        item_generator_script="import cycles_lpe\nreturn cycles_lpe.source_menu(kwargs)",
        item_generator_script_language=python, menu_type=hou.menuType.StringReplace,
        script_callback="import cycles_lpe; cycles_lpe.on_source(kwargs)",
        script_callback_language=python,
        help="What the render var holds. The menu follows the Source Type: the preset expressions "
             "(picking one also sets the name, data type and split), the AOV Output names in "
             "the input stage, its primvars, or the Cycles passes. Light path expressions, for "
             "example C<RD>.*[LO] (diffuse), C<RG>L (direct glossy), C<...'coat'>.*[LO] (coat), "
             "C.*<L.'key'> (lights tagged key), shadow;C.*[LO].")
    source.setConditional(hou.parmCondType.DisableWhen, off)
    rows.addParmTemplate(source)
    data_type = hou.MenuParmTemplate(
        "dataType#", "Data Type", tuple(t for t, _ in DATA_TYPES),
        tuple(label for _, label in DATA_TYPES),
        help="Color (husk converts it to the output color space), Color with Alpha (adds the "
             "beauty's coverage, inverted for ! expressions), Float, or Vector (three floats, "
             "never color converted: positions, normals, UVs).")
    data_type.setConditional(hou.parmCondType.DisableWhen, off)
    rows.addParmTemplate(data_type)
    not_lpe = "{ sourceType# != lpe }"
    split = hou.ToggleParmTemplate(
        "split#", "Split per LPE Tag", default_value=False,
        help="One more render var per light tag (the tags, omitted tags and limit of Advanced > "
             "LPE Tag Options), <name>_<tag> with [LO] (or a last L) as <L.'tag'>, and "
             "<name>_emission with O when the expression has [LO].")
    split.setConditional(hou.parmCondType.DisableWhen, off)
    split.setConditional(hou.parmCondType.HideWhen, not_lpe)
    rows.addParmTemplate(split)
    status = hou.StringParmTemplate(
        "status#", "Status", 1, default_expression=(
            "import cycles_lpe\nreturn cycles_lpe.row_status(hou.pwd(), hou.evaluatingParm())",),
        default_expression_language=(python,),
        help="The delegate's check of the expression (its own parser): OK, or why the render var "
             "would be black. Read only.")
    # Shown for expressions only, and never editable
    status.setConditional(hou.parmCondType.DisableWhen, "{ sourceType# == lpe }")
    status.setConditional(hou.parmCondType.HideWhen, not_lpe)
    rows.addParmTemplate(status)
    folder.addParmTemplate(rows)
    return folder


def advanced_aov_folder():
    """Advanced: Karma's LPE tag options, Blender's debug passes and light passes."""
    folder = collapsible("folder_aov_advanced", "Advanced")
    tags = collapsible("folder_aov_lpe_tags", "LPE Tag Options")
    tags.addParmTemplate(hou.ToggleParmTemplate(
        "lpe_split", "Split All per LPE Tag", default_value=False,
        help="Split every enabled AOV that has a Split per LPE Tag toggle, as if it were on "
             "(not the beauty)."))
    tags.addParmTemplate(hou.ToggleParmTemplate(
        "beautyperlpe", "Split Beauty per LPE Tag", default_value=False,
        help="Karma's Split per LPE Tag of the beauty: C_<tag> (C.*<L.'tag'>) per light tag and "
             "C_emission (C.*O) for the emissive objects."))
    tags.addParmTemplate(hou.IntParmTemplate(
        "lpeaovlimit", "LPE Tag AOV Limit", 1, default_value=(100,), min=0, max=256,
        min_is_strict=True,
        help="Split per LPE Tag uses the first this many light tags, by name, with a warning when "
             "there are more (0: all). Like Karma's LPE Tag AOV Limit."))
    omit = hou.ToggleParmTemplate("doomitlpes", "Omit LPE Tags", default_value=False,
                                  is_label_hidden=True,
                                  help="Leave out the light tags matching the pattern.")
    omit.setJoinWithNext(True)
    tags.addParmTemplate(omit)
    pattern = hou.StringParmTemplate(
        "omitlpes", "Omit LPE Tags", 1, default_value=("Untagged_Lights",),
        help="Light tags (patterns, as Karma's Omit LPE Tags) Split per LPE Tag leaves out.")
    pattern.setConditional(hou.parmCondType.DisableWhen, "{ doomitlpes == 0 }")
    tags.addParmTemplate(pattern)
    folder.addParmTemplate(tags)

    debug = collapsible("folder_aov_debug", "Debug AOVs")
    debug.setTags({"sidefx::header_toggle": DEBUG_TOGGLE})
    debug.addParmTemplate(hou.ToggleParmTemplate(
        DEBUG_TOGGLE, "Debug AOVs", default_value=False,
        help="Render the debug AOVs turned on below. Off: none of them, and they are hidden (they "
             "keep their state)."))
    for parm, label, render_vars in DEBUG_AOVS:
        add_aov_toggle(debug, parm, label, render_vars,
                       [(hou.parmCondType.HideWhen, "{ %s == 0 }" % DEBUG_TOGGLE)])
    folder.addParmTemplate(debug)

    passes = collapsible("folder_aov_cycles_passes", "Cycles Passes")
    for toggle in CYCLES_PASSES:
        add_aov_toggle(passes, *toggle)
    folder.addParmTemplate(passes)
    return folder


def aov_passes():
    """(parm, render vars) of every AOV toggle."""
    return [(parm, render_vars) for _, _, entries in AOV_SECTIONS
            for parm, _, render_vars in section_toggles(entries)] + \
        [(parm, render_vars) for parm, _, render_vars in DEBUG_AOVS + CYCLES_PASSES]


def quick_select_toggles():
    """Every toggle Quick Select sets."""
    return [parm for parm, _ in aov_passes()] + [DEBUG_TOGGLE] + [p for p, _, _ in CRYPTOMATTE]


def aov_count_expression():
    """Python expression of the AOVs Enabled count: the toggles (debug ones with their section
    toggle), Cryptomatte layers, enabled Extra Render Vars and light groups."""
    main = [p for p in quick_select_toggles() if p != DEBUG_TOGGLE and
            p not in {d for d, _, _ in DEBUG_AOVS}]
    return ("n = hou.pwd()\n"
            "count = sum(n.evalParm(p) for p in %r)\n"
            "if n.evalParm(%r):\n"
            "    count += sum(n.evalParm(p) for p in %r)\n"
            "count += sum(n.evalParm('enable%%d' %% i) for i in range(1, n.evalParm('extrarendervars') + 1))\n"
            "return count + n.evalParm('lightgroups')" % (
                main, DEBUG_TOGGLE, [d for d, _, _ in DEBUG_AOVS]))


def aov_parameters(passes_folder):
    """Add the AOV sections (Karma's layout) to the AOVs folder: the count and Quick Select at the
    top, then the Cycles settings of the folder, the AOV toggles, Cryptomatte, Light Groups, Extra
    Render Vars and Advanced."""
    settings = list(passes_folder.parmTemplates())
    count = hou.IntParmTemplate(
        "aov_count", "AOVs Enabled", 1, default_expression=(aov_count_expression(),),
        default_expression_language=(hou.scriptLanguage.Python,),
        help="AOV toggles, Cryptomatte layers, Extra Render Vars and light groups turned on (not "
             "the beauty, nor the split render vars). Each is a render pass: many of them slow "
             "the viewport. Read only.")
    count.setConditional(hou.parmCondType.DisableWhen, "{ aov_count >= 0 }")
    count.setJoinWithNext(True)
    warning = hou.LabelParmTemplate(
        "aov_count_warning", "Label", column_labels=(
            "More than %d: the viewport renders every AOV" % AOV_COUNT_WARNING,),
        is_label_hidden=True)
    warning.setConditional(hou.parmCondType.HideWhen, "{ aov_count <= %d }" % AOV_COUNT_WARNING)
    templates = [count, warning]
    quick = hou.LabelParmTemplate("aov_quick_select", "Quick Select", column_labels=("",))
    quick.setJoinWithNext(True)
    templates.append(quick)
    every = quick_select_toggles()
    labels = dict((p, label) for _, _, entries in AOV_SECTIONS
                  for p, label, _ in section_toggles(entries))
    labels.update((p, label) for p, label, _ in CYCLES_PASSES)
    labels.update((p, "Cryptomatte " + layer[6:].replace("Refract", " Refracted"))
                  for p, layer, _ in CRYPTOMATTE)
    for i, (token, label, on) in enumerate(QUICK_SELECT):
        button = hou.ButtonParmTemplate(
            "aov_quick_" + token, label,
            script_callback="node = kwargs['node']; on = %r; [node.parm(p).set(p in on) for p in "
                            "%r]" % (on, every),
            script_callback_language=hou.scriptLanguage.Python,
            help="Replace the AOV selection (the toggles above and Debug AOVs; Extra Render Vars "
                 "and light groups stay): %s." % (
                     ", ".join(labels[p] for p in on) if on else "every toggle off"))
        button.setJoinWithNext(i < len(QUICK_SELECT) - 1)
        templates.append(button)
    templates.append(hou.ToggleParmTemplate(
        "splitrendervars", "Split Render Product by Render Var", default_value=False,
        help="Write each render var to its own image, named after the Output Picture with "
             "_<AOV> added, instead of one image with all of them (like the Karma LOP)."))
    templates += settings
    for label, open_, entries in AOV_SECTIONS:
        folder = collapsible("folder_aov_" + label.lower().replace(" / ", "_").replace(" ", "_"),
                             label, open_)
        for entry in entries:
            if len(entry) == 2:
                sub = collapsible("folder_aov_%s_%s" % (label.lower(), entry[0].lower()),
                                  entry[0])
                for toggle in entry[1]:
                    add_aov_toggle(sub, *toggle)
                folder.addParmTemplate(sub)
            else:
                add_aov_toggle(folder, *entry)
        templates.append(folder)
    templates.append(cryptomatte_folder())

    lightgroup = collapsible("folder_aov_lightgroup", "Light Groups")
    lightgroup.addParmTemplate(hou.ToggleParmTemplate(
        "lightgroups_auto", "Light Group per Light", default_value=False,
        help="Put every light without a Light Group in its own group, named after the light "
             "prim, dome lights in Environment, and every object without a Light Group in Rest "
             "(emissive objects), and render a Combined_<name> render var for each. A Karma LPE "
             "Tag counts as the Light Group. Lights must be above this node."))
    lightgroup.addParmTemplate(hou.ToggleParmTemplate(
        "lightgroups_denoise", "Denoise Light Groups", default_value=False,
        help="Denoise the light group render vars too when Denoise is on (OpenImageDenoise or "
             "OptiX, with the beauty's albedo and normal). Their sum stays close to the "
             "denoised beauty." + (" Not with DLSS or the denoiser upscale."
                                   if rendersettings2ds.WITH_DLSS else "")))
    groups = hou.FolderParmTemplate("lightgroups", "Light Groups",
                                    folder_type=hou.folderType.MultiparmBlock)
    groups.setHelp("A Combined_<name> render var per light group: the light of the lights, "
                   "emissive objects and dome light whose Light Group is <name> (Cycles tab of "
                   "the Light LOP and the Render Geometry Settings LOP).")
    groups.addParmTemplate(hou.StringParmTemplate("lightgroup_name#", "Name", 1))
    lightgroup.addParmTemplate(groups)
    templates.append(lightgroup)
    templates.append(extra_render_vars_folder())
    templates.append(advanced_aov_folder())
    passes_folder.setParmTemplates(templates)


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
    aovs.parm("python").set(AOV_SCRIPT % (aov_passes(), ([p for p, _, _ in DEBUG_AOVS], DEBUG_TOGGLE),
                                          CRYPTOMATTE, bake_tables(), LPE_SPLIT))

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
        # Builds without DLSS do not know the Upscaler and warn about it: only authored when used
        settings.parm(hou.text.encodeParm(setting["name"] + "_control")).set(
            '`ifs(strcmp(chs("../%s"), "none"), "set", "none")`' % parm_name
            if setting["name"] == "cycles:denoising_upscaler" else "set")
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
             "transmission, 0 volume and 8 transparent, Blackman-Harris pixel "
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
    parser.add_argument("--no-dlss", action="store_true", help="Build without DLSS: no DLSS UI")
    args = parser.parse_args()

    if args.no_dlss:
        rendersettings2ds.drop_dlss()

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
    def render_vars():
        prims = test.stage()
        product = prims.GetPrimAtPath("/Render/%s/Products/renderproduct" % test.name())
        return [(str(t).rsplit("/", 1)[1], prims.GetPrimAtPath(t).GetAttribute(
            "sourceName").Get(), prims.GetPrimAtPath(t).GetAttribute("sourceType").Get())
            for t in product.GetRelationship("orderedVars").GetTargets()]

    test.parm("aov_lpe_combineddiffuse").set(True)
    test.parm("aov_depth").set(True)
    test.parm("lightgroups").set(1)
    test.parm("lightgroup_name1").set("key")
    # Extra Render Vars of each source type come last; a row whose name a render var took is
    # skipped (KNOWN_ISSUES #131), a row without a name is named after its source
    rows = [("AOV", "aov", "AOV"), ("Cd", "primvar", "Cd"), ("Combined_key", "lpe", "C<RD>L"),
            ("mine", "lpe", "C<RD>L"), ("DiffDir", "pass", "diffuse_direct"), ("", "pass", "mist")]
    test.parm("extrarendervars").set(len(rows))
    for i, (name, source_type, source) in enumerate(rows, 1):
        test.parm("name%d" % i).set(name)
        test.parm("sourceType%d" % i).set(source_type)
        test.parm("sourceName%d" % i).set(source)
    targets = render_vars()
    if targets != [("beauty", "color", "raw"), ("combineddiffuse", "C<RD>.*L", "lpe"),
                   ("Depth", "depth", "raw"), ("Combined_key", "lightgroup:key", "raw"),
                   ("AOV", "AOV", "raw"), ("Cd", "Cd", "primvar"), ("mine", "C<RD>L", "lpe"),
                   ("DiffDir", "diffuse_direct", "raw"), ("mist", "mist", "raw")]:
        raise RuntimeError("Unexpected render vars %r" % targets)
    if test.evalParm("aov_count") != 2 + 6 + 1:
        raise RuntimeError("AOVs Enabled is %d" % test.evalParm("aov_count"))
    test.parm("extrarendervars").set(0)
    # Debug AOVs: only with the section toggle
    test.parm("aov_sample_count").set(True)
    if "Debug_Sample_Count" in [t[0] for t in render_vars()]:
        raise RuntimeError("Debug AOV rendered with Debug AOVs off")
    test.parm("aov_debug").set(True)
    if "Debug_Sample_Count" not in [t[0] for t in render_vars()]:
        raise RuntimeError("Debug AOV not rendered with Debug AOVs on")
    # Quick Select replaces the selection
    test.parm("aov_quick_utility").pressButton()
    on = {p for p in quick_select_toggles() if test.evalParm(p)}
    if on != set(QUICK_SELECT[2][2]):
        raise RuntimeError("Quick Select Utility turned on %r" % sorted(on))
    test.parm("aov_quick_none").pressButton()
    if any(test.evalParm(p) for p in quick_select_toggles()):
        raise RuntimeError("Quick Select None left toggles on")
    test.parm("aov_lpe_combineddiffuse").set(True)
    test.parm("aov_depth").set(True)
    # An AOV whose name is not a valid prim name: the file keeps the name
    test.parm("aov_shadow_catcher").set(True)
    test.parm("splitrendervars").set(True)
    stage_prims = test.stage()
    settings_prim = stage_prims.GetPrimAtPath("/Render/%s" % test.name())
    products = [str(t).rsplit("/", 1)[1]
                for t in settings_prim.GetRelationship("products").GetTargets()]
    if products != ["renderproduct_color", "renderproduct_combineddiffuse",
                    "renderproduct_Shadow_Catcher", "renderproduct_Depth",
                    "renderproduct_Combined_key"]:
        raise RuntimeError("Unexpected split render products %r" % products)
    file_name = stage_prims.GetPrimAtPath(
        "/Render/%s/Products/renderproduct_Shadow_Catcher" % test.name()).GetAttribute(
            "productName").Get(hou.frame())
    if not str(file_name).endswith("_Shadow Catcher.exr"):
        raise RuntimeError("Unexpected split render product file %r" % file_name)
    test.parm("aov_shadow_catcher").set(False)
    # Light groups whose names give the same prim name: a render var and a product each
    test.parm("lightgroups").set(3)
    test.parm("lightgroup_name2").set("key light")
    test.parm("lightgroup_name3").set("key-light")
    stage_prims = test.stage()
    products = [stage_prims.GetPrimAtPath(t) for t in stage_prims.GetPrimAtPath(
        "/Render/%s" % test.name()).GetRelationship("products").GetTargets()]
    files = [str(p.GetAttribute("productName").Get(hou.frame())) for p in products]
    sources = [stage_prims.GetPrimAtPath(p.GetRelationship("orderedVars").GetTargets()[0])
               .GetAttribute("sourceName").Get() for p in products]
    if sources[3:] != ["lightgroup:key", "lightgroup:key light", "lightgroup:key-light"] or \
            not files[4].endswith("_Combined_key light.exr") or \
            not files[5].endswith("_Combined_key-light_2.exr"):
        raise RuntimeError("Unexpected light groups %r, %r" % (sources, files))
    test.parm("lightgroups").set(1)
    # Checkpoint: one more product, not split
    test.parm("outputcheckpoint").set(True)
    stage_prims = test.stage()
    settings_prim = stage_prims.GetPrimAtPath("/Render/%s" % test.name())
    targets = settings_prim.GetRelationship("products").GetTargets()
    checkpoint = stage_prims.GetPrimAtPath(targets[-1])
    file_name = checkpoint.GetAttribute("productName").Get(hou.frame())
    if len(targets) != 5 or checkpoint.GetName() != "checkpoint" or \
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
        "for path in ('/lights/left', '/lights/right'):",
        "    UsdLux.SphereLight.Define(stage, path).GetPrim().CreateAttribute(",
        "        'inputs:karma:light:lpetag', Sdf.ValueTypeNames.String).Set('key')",
        "UsdLux.DomeLight.Define(stage, '/lights/dome')",
        "UsdGeom.Xform.Define(stage, '/geo')",
        "UsdGeom.PrimvarsAPI(UsdGeom.Xform.Define(stage, '/geo/panel')).CreatePrimvar(",
        "    'karma:object:lpetag', Sdf.ValueTypeNames.String).Set('neon')",
        "UsdGeom.PrimvarsAPI(UsdGeom.Xform.Define(stage, '/geo/own')).CreatePrimvar(",
        "    'cycles:object:lightgroup', Sdf.ValueTypeNames.String).Set('cyc')",
        "lamp = UsdGeom.Mesh.Define(stage, '/geo/lamp').GetPrim()",
        "UsdLux.MeshLightAPI.Apply(lamp)",
        "lamp.CreateAttribute('inputs:karma:light:lpetag', Sdf.ValueTypeNames.String).Set('glow')",
        "stage.CreateClassPrim('/Lamp')",
        "UsdGeom.PrimvarsAPI(UsdGeom.Xform.Define(stage, '/Lamp/bulb')).CreatePrimvar(",
        "    'karma:object:lpetag', Sdf.ValueTypeNames.String).Set('bulb')",
        "lamp = UsdGeom.Xform.Define(stage, '/lamps/lamp').GetPrim()",
        "lamp.GetReferences().AddInternalReference('/Lamp')",
        "lamp.SetInstanceable(True)",
        "UsdGeom.Xform.Define(stage, '/protos/leaf')",
        "points = UsdGeom.PointInstancer.Define(stage, '/scatter')",
        "points.CreatePrototypesRel().SetTargets(['/protos/leaf'])",
        "UsdGeom.PrimvarsAPI(points).CreatePrimvar('karma:object:lpetag',",
        "    Sdf.ValueTypeNames.StringArray, UsdGeom.Tokens.varying).Set(['near', ''])"]))
    test.setInput(0, lights)
    test.parm("lightgroups_auto").set(True)
    stage_prims = test.stage()
    product = stage_prims.GetPrimAtPath("/Render/%s/Products/renderproduct" % test.name())
    targets = [str(t).rsplit("/", 1)[1]
               for t in product.GetRelationship("orderedVars").GetTargets()]
    dome = stage_prims.GetPrimAtPath("/lights/dome").GetAttribute(
        "inputs:cycles:light:lightgroup").Get()
    rest = stage_prims.GetPrimAtPath("/geo").GetAttribute("primvars:cycles:object:lightgroup")
    # Lights and objects with a Karma LPE tag keep it as their group, also inside an instance,
    # which must inherit no group
    neon = stage_prims.GetPrimAtPath("/geo/panel").GetAttribute("primvars:cycles:object:lightgroup")
    bulb = UsdGeom.PrimvarsAPI(stage_prims.GetPrimAtPath(
        "/lamps/lamp/bulb")).FindPrimvarWithInheritance("cycles:object:lightgroup")
    # Tags per point of a point instancer too, whose prototype must have no group
    leaf, scatter = (UsdGeom.PrimvarsAPI(stage_prims.GetPrimAtPath(
        path)).FindPrimvarWithInheritance("cycles:object:lightgroup")
        for path in ("/protos/leaf", "/scatter"))
    # An object with a Cycles group of its own gets its image too (KNOWN_ISSUES #194)
    if targets[3:] != ["Combined_key", "Combined_Environment", "Combined_cyc", "Combined_neon",
                       "Combined_glow",
                       "Combined_bulb", "Combined_near", "Combined_Rest"] or \
            dome != "Environment" or rest.Get() != "Rest" or neon.Get() != "neon" or \
            bulb.HasAuthoredValue() or leaf.HasAuthoredValue() or \
            list(scatter.Get()) != ["near", "Rest"]:
        raise RuntimeError("Unexpected automatic light groups %r, %r" % (targets, dome))
    # Split per LPE Tag: Karma's render vars per light tag and for the emissive objects
    test.parm("lightgroups_auto").set(False)
    test.parm("combineddiffuseperlpe").set(True)
    test.parm("beautyperlpe").set(True)
    stage_prims = test.stage()
    product = stage_prims.GetPrimAtPath("/Render/%s/Products/renderproduct" % test.name())
    split = [(str(t).rsplit("/", 1)[1], stage_prims.GetPrimAtPath(t).GetAttribute(
        "sourceName").Get()) for t in product.GetRelationship("orderedVars").GetTargets()]
    if split[1:8] != [
            ("beauty_emission", "C.*O"), ("beauty_glow", "C.*<L.'glow'>"),
            ("beauty_key", "C.*<L.'key'>"), ("combineddiffuse", "C<RD>.*L"),
            ("combineddiffuse_emission", "C<RD>.*O"),
            ("combineddiffuse_glow", "C<RD>.*<L.'glow'>"),
            ("combineddiffuse_key", "C<RD>.*<L.'key'>")]:
        raise RuntimeError("Unexpected Split per LPE Tag render vars %r" % split)
    test.parm("combineddiffuseperlpe").set(False)
    # A light tag with the name of the emissive objects' split: an image each
    emission = stage.createNode("pythonscript")
    emission.parm("python").set("\n".join([
        "import hou",
        "from pxr import Sdf, UsdLux",
        "UsdLux.SphereLight.Define(hou.pwd().editableStage(), '/light').GetPrim().CreateAttribute(",
        "    'inputs:karma:light:lpetag', Sdf.ValueTypeNames.String).Set('emission')"]))
    test.setInput(0, emission)
    stage_prims = test.stage()
    split = [tuple(stage_prims.GetPrimAtPath("/Render/%s/Vars/%s" % (test.name(), name)).GetAttribute(
        attr).Get() for attr in ("driver:parameters:aov:husk:name", "sourceName"))
        for name in ("beauty_emission", "beauty_emission_2")]
    if split != [("C_emission", "C.*O"), ("C_emission_2", "C.*<L.'emission'>")]:
        raise RuntimeError("Unexpected split render vars of the tag emission %r" % split)
    test.setInput(0, lights)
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
