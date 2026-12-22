"""Render vars, render products and light groups of the Cycles Render Settings LOP.

The LOP (src/cyclesrendersettings2hda.py) holds four Python Script LOPs that only call a function
here with themselves: author() after the beauty render var, then behind the render settings, in this
order, split_products() (only with Split Render Product by Render Var), checkpoint() and deep(),
whose products must not be split. Each reads the parameters of the LOP around it and edits the stage
of its node.
"""

import os

import hou
from pxr import Sdf, Tf, Usd, UsdGeom, UsdLux, UsdRender

from cycles_lightmix import LIGHT_GROUP_ATTRS, OBJECT_GROUP_ATTRS, LightGroups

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


def aov_passes():
    """(parm, render vars) of every AOV toggle."""
    return [(parm, render_vars) for _, _, entries in AOV_SECTIONS
            for parm, _, render_vars in section_toggles(entries)] + \
        [(parm, render_vars) for parm, _, render_vars in DEBUG_AOVS + CYCLES_PASSES]


def author(node):
    """Author a render var for every enabled AOV, light group and Extra Render Var, and add it to the
    render product."""
    top = node.parent()
    stage = node.editableStage()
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
        # Two names can give one prim name ("key light" and "key-light"). The second gets a number,
        # also in its image name: husk gives names that only differ as these do the same image. A
        # light tag "emission" even has the name of the emissive objects' split.
        wanted, first = name, var_prims.get(prim_name)
        while var_prims.setdefault(prim_name, (wanted, source)) != (wanted, source):
            prim_name += "_2"
            name += "_2"
        if name != wanted:
            warnings.append("Render vars %s and %s have the same prim name: %s (%s) is written as %s"
                            % (first[0], wanted, wanted, source, name))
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
    # tag (karma:light:lpetag of the visible lights, geometry lights included) but the omitted ones,
    # the first LPE Tag AOV Limit of them by name, and one for the emissive objects. Per AOV
    # (<aov>perlpe, Karma's names) or all.

    def split_on(name):
        return (name != "beauty" and top.evalParm("lpe_split")) or top.evalParm(name + "perlpe")

    # The enabled Extra Render Vars rows: (index, name, source type, source, data type, split)
    extra = [(i, top.evalParm("name%d" % i).strip(), top.parm("sourceType%d" % i).evalAsString(),
              top.evalParm("sourceName%d" % i).strip(), top.parm("dataType%d" % i).evalAsString(),
              top.evalParm("split%d" % i))
             for i in range(1, top.evalParm("extrarendervars") + 1) if top.evalParm("enable%d" % i)]

    splitting = any(split_on(name) for name in LPE_SPLIT) or any(
        row[5] and row[2] == "lpe" for row in extra)
    auto_groups = top.evalParm("lightgroups_auto")
    # The lights and objects with the light groups of their renders
    rows = []
    if splitting or auto_groups:
        scene = LightGroups(stage)
        for prim in scene.prims:
            # Procedurals and skeletons are boundable, but no Gprim
            if prim.HasAPI(UsdLux.LightAPI) or auto_groups and prim.IsA(UsdGeom.Boundable) and (
                    not prim.IsA(UsdGeom.PointInstancer)):
                rows.append((prim, scene.groups(prim)))

    # Light groups, with Blender's pass names
    groups = [top.evalParm("lightgroup_name%d" % i)
              for i in range(1, top.evalParm("lightgroups") + 1)]
    if auto_groups:
        # A group per light without one, named after the light, dome lights in "Environment", and
        # the objects without a group in "Rest": a constant primvar on the root prims, inherited by
        # every object below. As a Cycles group it beats tags and the groups of instances, so it is
        # written beside the prims that these decide about: `held` and their parents.
        group_attr, tag_attr = OBJECT_GROUP_ATTRS
        named = {}
        held = set()

        def hold(prim, held=held):
            for path in prim.GetPath().GetPrefixes():
                if path not in held:
                    held.add(path)
                    for instancer, _ in scene.prototypes.get(path, ()):
                        hold(instancer, held)

        def set_always(attr, name):
            # An animated empty group: the time samples win over the default
            for time in attr.GetTimeSamples():
                attr.Set(name, time)
            attr.Set(name)

        rest, mixed, mixed_lamps = [], [], []
        # Point instancers whose empty groups leave a light to its tag
        tagged = set()
        for row, (prim, found) in enumerate(rows):
            light = prim.HasAPI(UsdLux.LightAPI)
            if light and not prim.IsA(UsdGeom.Gprim):
                if found == {""}:
                    if prim.IsInstanceProxy():
                        warnings.append("Light %s is inside an instanceable prim: no light group"
                                        % prim.GetPath())
                        continue
                    attr = prim.CreateAttribute(LIGHT_GROUP_ATTRS[0], Sdf.ValueTypeNames.String)
                    if attr.GetTypeName() != Sdf.ValueTypeNames.String:
                        mixed_lamps.append(prim)
                        continue
                    dome = prim.GetTypeName() in ("DomeLight", "DomeLight_1")
                    name = "Environment" if dome else prim.GetName()
                    if not dome and named.setdefault(name, prim.GetPath()) != prim.GetPath():
                        warnings.append("Lights %s and %s share light group %s"
                                        % (named[name], prim.GetPath(), name))
                    set_always(attr, name)
                    found = {name}
                    rows[row] = prim, found
                groups.extend(sorted(found))
                if "" in found:
                    mixed_lamps.append(prim)
                continue
            groups.extend(sorted(found))
            if found == {""}:
                rest.append(prim)
            elif found:
                own = {""}
                if light:
                    own = scene.light_values(prim, LIGHT_GROUP_ATTRS[:1])
                # Not when its own group always decides. An empty one leaves a light to its tag
                if "" in own and not all(scene.state(prim)[0]):
                    hold(prim)
                    if light and scene.light_values(prim, LIGHT_GROUP_ATTRS[1:]) != {""}:
                        hold(prim, tagged)
                if "" in found:
                    mixed.append(prim)
        # A group per point is not inherited and hides those of the parents
        above = {path for prim in rest for path in prim.GetPath().GetPrefixes()}
        for prim in scene.instancers:
            if prim.GetPath() in above and scene.per_point(prim.GetAttribute(group_attr)):
                hold(prim)

        def children(prim):
            return [child for child in prim.GetFilteredChildren(
                        Usd.PrimIsActive & Usd.PrimIsLoaded & ~Usd.PrimIsAbstract)
                    if child.HasDefiningSpecifier() or child.GetPath() in scene.hidden]

        def writable(prim, name=group_attr):
            attr = prim.GetAttribute(name)
            return not prim.IsInstanceProxy() and (
                not attr or attr.GetTypeName() == Sdf.ValueTypeNames.String and
                not scene.per_point(attr))

        def set_rest(prim, name=group_attr):
            primvar = UsdGeom.PrimvarsAPI(prim).CreatePrimvar(name, Sdf.ValueTypeNames.String,
                                                              UsdGeom.Tokens.constant)
            set_always(primvar.GetAttr(), "Rest")

        def write_rest(prim):
            attr = prim.GetAttribute(group_attr)
            if not scene.per_point(attr) and any(scene.values(attr)):
                return
            if not writable(prim) or prim.GetPath() in held:
                for child in children(prim):
                    write_rest(child)
            else:
                set_rest(prim)

        for root in children(stage.GetPseudoRoot()):
            write_rest(root)
        unsure = mixed + mixed_lamps
        for prim in rest:
            if prim.IsInstanceProxy():
                unsure.append(prim)
            elif scene.state(prim)[0] != {None}:
                # An authored empty group below
                author = prim
                while not author.GetAttribute(group_attr).HasAuthoredValue():
                    author = author.GetParent()
                if not writable(author):
                    unsure.append(prim)
                elif author.GetPath() not in held:
                    set_rest(author)
        # Groups for some of the renders only: name the others at their point instancers. The prim's
        # tag is weaker than a group, but beats the tags of the instances.
        if mixed:
            for prim in scene.instancers:
                if prim.IsInstanceProxy():
                    continue
                for name in (tag_attr, group_attr):
                    attr = prim.GetAttribute(name)
                    if not scene.per_point(attr) or not attr.GetTypeName().isArray or (
                            not scene.is_text(attr) or name == group_attr and
                            prim.GetPath() in tagged):
                        continue
                    primvar = UsdGeom.Primvar(attr)
                    # At every time sample, a default would lose to them or hide them
                    samples = [(time, primvar.ComputeFlattened(time) or [])
                               for time in primvar.GetTimeSamples() or [Usd.TimeCode.Default()]]
                    if any("" in values for _, values in samples):
                        primvar.BlockIndices()
                        for time, values in samples:
                            primvar.Set([value or "Rest" for value in values], time)
            for prim in mixed:
                _, own_tags, box, visible = scene.state(prim)
                if writable(prim, tag_attr) and not any(own_tags) and not any(
                        tag and not group for group, tag in scene.contexts(box, visible)):
                    set_rest(prim, tag_attr)
        if unsure:
            after = LightGroups(stage)
            left = [str(prim.GetPath()) for prim in unsure if "" in after.groups(prim)]
            if left:
                warnings.append("Objects in no light group, their instances or animated or "
                                "unreadable groups decide: %s" % " ".join(left))
        groups.append("Rest")

    # Split per LPE Tag: after the automatic light groups, which can have the name of a tag
    tags = []
    if splitting:
        # The groups that hold a light: an expression finds a tag by the name of the light group, so
        # a tag that no light is in would give a black image
        found, used = set(), set()
        for prim, names in rows:
            if names and prim.HasAPI(UsdLux.LightAPI):
                used |= names
                for prop in prim.GetAttributes():
                    if prop.GetName().endswith("karma:light:lpetag"):
                        found.update(value for value in scene.values(prop) if value)
        found &= used
        if top.evalParm("doomitlpes"):
            found = [tag for tag in found
                     if not hou.text.patternMatch(top.evalParm("omitlpes"), tag)]
        tags = sorted(found)
        limit = top.evalParm("lpeaovlimit")
        if limit > 0 and len(tags) > limit:
            warnings.append("%d light tags, Split per LPE Tag uses the first %d: %s"
                            % (len(tags), limit, " ".join(tags[:limit])))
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
                light = "<L.'%s'>" % tag
                add_var(aov + "_" + tag, source.replace("[LO]", light) if "[LO]" in source else
                        source.replace("L", light), "lpe", data_type, name + "_" + tag)

    split_var("beauty", "C.*[LO]", "color3f")
    debug = top.evalParm(DEBUG_TOGGLE)
    debug_parms = [parm for parm, _, _ in DEBUG_AOVS]
    for parm, render_vars in aov_passes():
        if top.evalParm(parm) and (debug or parm not in debug_parms):
            for render_var in render_vars:
                add_var(*render_var)
                if render_var[2] == "lpe":
                    split_var(render_var[0], render_var[1], render_var[3])

    for parm, layer, levels_parm in CRYPTOMATTE:
        if top.evalParm(parm):
            levels = top.evalParm(levels_parm)
            for i in range((levels + 1) // 2):
                add_var("%s%02d" % (layer, i), "%s%02d" % (layer, i), "raw", "float4")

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

    bake_data, bake_light = bake_tables()
    # Blender's Bake Type: one more render var, the light ones by their Direct, Indirect and Color
    # influence (Blender's session.cpp bake passes; with Color, the light passes include the albedo)
    bake_type = top.parm("bake_type").evalAsString()
    if bake_type != "none" and not top.evalParm(hou.text.encodeParm("cycles:bake_object")):
        warnings.append("Bake type " + bake_type + " needs a Bake Object")
    if bake_type in bake_data:
        # Shadow: the delegate makes the Bake Object a shadow catcher, like Blender
        add_var(*bake_data[bake_type])
    elif bake_type in bake_light:
        name, lobe, lpe = bake_light[bake_type]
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

    # Extra Render Vars, last: a row or a split render var whose name (or prim name) an earlier
    # render var took is skipped, the earlier one stays (KNOWN_ISSUES #131). Light path expressions
    # are checked by the delegate's own parser (cycles_lpe.py); Split per LPE Tag as Karma's: the
    # light event [LO] (or a last L) per tag, and [LO] also as O for the emissive objects. Shader
    # AOVs (AOV Output names) and Cycles passes are raw sources, primvars are written to their AOV by
    # every shader.
    try:
        import cycles_lpe
    except ImportError:
        cycles_lpe = None

    def taken(name):
        return name in added or Tf.MakeValidIdentifier(name) in added

    SOURCE_TYPES = {"lpe": "lpe", "aov": "raw", "primvar": "primvar", "pass": "raw"}
    for i, name, source_type, source, data_type, split in extra:
        # An empty name (a row set from Python) is filled from the source, like the Source callback
        name = name or (cycles_lpe.auto_name(source) if cycles_lpe else
                        Tf.MakeValidIdentifier(source))
        if not name or not source:
            warnings.append("Extra render var %d needs a name and a source" % i)
            continue
        if taken(name):
            warnings.append("Extra render var %s skipped: a render var of that name exists already"
                            % name)
            continue
        error = None
        if source_type == "lpe":
            error = cycles_lpe.check(source) if cycles_lpe else None
            if error:
                warnings.append("Extra render var %s (%s) does not render as written: %s"
                                % (name, source, error))
        add_var(name, source, SOURCE_TYPES.get(source_type, "raw"), data_type)
        if source_type != "lpe" or not split or error:
            continue
        if "[LO]" in source:
            variants = [("emission", source.replace("[LO]", "O"))]
            variants += [(tag, source.replace("[LO]", "<L.'%s'>" % tag)) for tag in tags]
        elif source.endswith("L"):
            variants = [(tag, source[:-1] + "<L.'%s'>" % tag) for tag in tags]
        else:
            warnings.append("Extra render var %s: Split per LPE Tag needs [LO] or a last L" % name)
            variants = []
        for suffix, variant in variants:
            if taken(name + "_" + suffix):
                warnings.append("Extra render var %s: split %s_%s skipped: a render var of that "
                                "name exists already" % (name, name, suffix))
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
            node.addWarning("\n".join(warnings))
        except Exception:
            print("Cycles Render Settings: " + "; ".join(warnings))


def split_products(node):
    """Split Render Product by Render Var, like Karma's LOP: a product per render var, named
    renderproduct_<AOV> (as a valid prim name), writing <picture>_<AOV>.<ext>."""
    top = node.parent()
    stage = node.editableStage()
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


def checkpoint(node):
    """Checkpointing, like Karma's LOP (husd/karmautils.py): a disk product the delegate writes
    (UsdRenderers.json diskproducttypes), with Karma's saveFrequency and resume attributes. It
    targets the beauty var: the checkpoint holds all Cycles passes anyway."""
    top = node.parent()
    if top.evalParm("outputcheckpoint"):
        stage = node.editableStage()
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


def deep(node):
    """Deep output, like Karma's Deep Camera Map: a deep product the delegate writes
    (UsdRenderers.json diskproducttypes) from the beauty, with the slot settings as cycles:deep_*
    attributes."""
    top = node.parent()
    if top.evalParm("outputdeep"):
        stage = node.editableStage()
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
