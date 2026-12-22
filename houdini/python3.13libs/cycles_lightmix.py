"""Bake Light Mix: write the weights of the viewport light mix onto the lights.

The Cycles viewport light mix (display options > Cycles > AOVs > Viewport Light Mix) shows the
beauty plus (weight - 1) times each light group, without restarting the render. Baking adds
log2(weight) to the exposure of every light of a weighted group, which scales its light by the
weight for any light type and keeps the authored intensity. A dome light whose world is a material
reads the Exposure of its World folder instead. A weight of 0 deactivates the lights of its group
(no exposure gives 0); geometry lights, and lights with other prims below them, get an intensity
of 0 instead. A Python LOP does it, so the bake is part of the network and its weights stay editable
(its Light Mix Weights parameter); bypassing or deleting it undoes it.

Groups that also hold objects (emissive objects, the "Rest" group of Light Group per Light) or
geometry lights that shine with their material cannot be baked onto lights, nor negative weights:
they are skipped with a warning. Used by the Bake Light Mix shelf tool (toolbar/cycles.shelf).
"""

import math

import hou
from pxr import Sdf, Usd, UsdGeom, UsdLux, UsdShade, UsdVol

# Where a light's group comes from, in the order the delegate reads them (hydra/light.cpp): the
# Karma LPE tag has an older name, which goes first (hydra/util.h GetKarmaLightValue)
LIGHT_GROUP_ATTRS = ("inputs:cycles:light:lightgroup", "karma:light:lpetag",
                     "inputs:karma:light:lpetag")
# The light group of objects (inherited, so authored on a parent such as the root prims), in the
# order the delegate reads them (hydra/geometry.inl)
OBJECT_GROUP_ATTRS = ("primvars:cycles:object:lightgroup", "primvars:karma:object:lpetag")
WORLD_MATERIAL = "inputs:cycles:light:world_material"
WEIGHTS_SETTING = "cycles:viewport_light_mix_weights"
WEIGHTS_PARM = "lightmix_weights"

# The Python LOP's code: bake the weights of its parameter into its input's lights.
LOP_CODE = """import cycles_lightmix
node = hou.pwd()
skipped = cycles_lightmix.bake_stage(node.editableStage(),
                                     cycles_lightmix.parse_weights(node.evalParm('%s'))[0])[1]
if skipped:
    raise hou.NodeWarning(cycles_lightmix.skipped_message(skipped))
""" % WEIGHTS_PARM


def parse_weights(text):
    """Weights from "<group>=<weight>" entries separated by spaces or commas, like the delegate
    (render_delegate.cpp ParseLightMixWeights). Returns ({group: weight}, [malformed entries])."""
    weights, bad = {}, []
    for entry in text.replace(",", " ").split():
        name, equals, value = entry.rpartition("=")
        try:
            weight = float(value)
        except ValueError:
            weight = None
        if not equals or not name or weight is None or not math.isfinite(weight):
            bad.append(entry)
            continue
        weights[name] = weight
    return weights, bad


def is_light(prim):
    return prim.HasAPI(UsdLux.LightAPI)


def object_groups(prim, names=OBJECT_GROUP_ATTRS):
    """The light groups of an object: one, or those of the points of a point instancer with
    per-point values (hydra/instancer.cpp). Arrays on other prims are none, like the delegate. An
    empty Cycles group beats the Karma tag too."""
    primvars = UsdGeom.PrimvarsAPI(prim)
    for name in names:
        primvar = primvars.FindPrimvarWithInheritance(name)
        value = primvar.Get() if primvar else None
        if isinstance(value, str):
            return {value} - {""}
        if value is not None:
            return {str(v) for v in value if v} if prim.IsA(UsdGeom.PointInstancer) else set()
    return set()


def object_group(prim, names=OBJECT_GROUP_ATTRS):
    """The light group of an object, "" for none."""
    return next(iter(object_groups(prim, names)), "")


def light_group(prim):
    """The light group of a light prim, "" for none."""
    cycles, old_karma, karma = (prim.GetAttribute(name).Get() if prim.HasAttribute(name) else None
                                for name in LIGHT_GROUP_ATTRS)
    if old_karma is not None:  # also an empty one
        karma = old_karma
    if prim.IsA(UsdGeom.Gprim):
        # A geometry light is an object too: its Cycles group beats the light's Karma tag, its
        # Karma tag comes last (hydra/mesh_light.cpp)
        return str(cycles or object_group(prim, OBJECT_GROUP_ATTRS[:1]) or karma or
                   object_group(prim))
    return str(cycles or karma or "")


def scene_prims(stage):
    """The prims of the stage, and the prototypes below an "over", which only their point instancers
    show. Prototypes below a "class" do not render."""
    predicate = Usd.TraverseInstanceProxies(Usd.PrimIsActive & Usd.PrimIsLoaded &
                                            ~Usd.PrimIsAbstract & Usd.PrimHasDefiningSpecifier)
    done = set()
    ranges = [stage.Traverse(Usd.TraverseInstanceProxies())]
    for prims in ranges:
        for prim in prims:
            yield prim
            if prim.IsA(UsdGeom.PointInstancer):
                for path in UsdGeom.PointInstancer(prim).GetPrototypesRel().GetForwardedTargets():
                    root = stage.GetPrimAtPath(path)
                    if root and not root.IsDefined() and path not in done:
                        done.add(path)
                        ranges.append(Usd.PrimRange(root, predicate))


def stage_groups(stage):
    """({group: [light prims]}, {groups also set on objects})."""
    lights, objects = {}, set()
    for prim in scene_prims(stage):
        if is_light(prim):
            group = light_group(prim)
            if group:
                lights.setdefault(group, []).append(prim)
            continue
        # Not where it is authored: the prims below can be lights or have their own group. Point
        # instancers can have a group per point.
        if prim.IsA(UsdGeom.Gprim) or prim.IsA(UsdGeom.PointInstancer):
            objects.update(object_groups(prim))
    return lights, objects


def bound_material(prim):
    return UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial(UsdShade.Tokens.full)[0]


def is_dome(prim):
    return prim.IsA(UsdLux.DomeLight) or prim.IsA(UsdLux.DomeLight_1)


def has_world_material(prim):
    """Whether a dome light's world is a material: its World Material, or a bound material with a
    Cycles network (hydra/light.cpp)."""
    if not is_dome(prim):
        return False
    if prim.HasAttribute(WORLD_MATERIAL) and prim.GetAttribute(WORLD_MATERIAL).Get():
        return True
    material = bound_material(prim)
    return bool(material) and any(output.GetBaseName().startswith("cycles:")
                                  for output in material.GetOutputs())


def keeps_material(prim):
    """Whether a geometry light shines with its material, which the light's exposure and
    intensity do not scale (hydra/mesh_light.cpp)."""
    if not prim.IsA(UsdGeom.Gprim):
        return False
    if prim.IsA(UsdVol.Volume):
        return True
    if UsdLux.LightAPI(prim).GetMaterialSyncModeAttr().Get() == UsdLux.Tokens.noMaterialResponse:
        return False
    subsets = UsdShade.MaterialBindingAPI(prim).GetMaterialBindSubsets()
    return any(bound_material(part) for part in [prim] + [s.GetPrim() for s in subsets])


def exposure_attr(prim):
    """The exposure that scales a light."""
    light = UsdLux.LightAPI(prim)
    if has_world_material(prim):
        return light.CreateInput("cycles:light:world_exposure", Sdf.ValueTypeNames.Float).GetAttr()
    return light.CreateExposureAttr()


def set_dark(prim):
    intensity = UsdLux.LightAPI(prim).CreateIntensityAttr()
    intensity.Clear()  # its time samples too
    intensity.Set(0.0)


def bake_stage(stage, weights):
    """Add log2(weight) to the exposure of the lights of each weighted group, deactivate the
    lights of groups weighted 0 (intensity 0 where that would remove more than lights). Returns
    ({group: [baked light paths]}, {group: why it was skipped})."""
    lights, objects = stage_groups(stage)
    baked, skipped, off = {}, {}, []
    for group, weight in sorted(weights.items()):
        if weight == 1.0:
            continue
        if group in objects:
            skipped[group] = "it also holds objects, which have no exposure"
        elif weight < 0.0:
            skipped[group] = "a negative weight is no light; 0 turns its lights off"
        elif group not in lights:
            skipped[group] = "no light of the stage is in it"
        # Instance proxies can't be edited: bake all of the group or none of it
        proxies = [str(prim.GetPath()) for prim in lights.get(group, ()) if prim.IsInstanceProxy()]
        if proxies:
            skipped[group] = "%d of its lights are inside instanceable prims: %s" % (
                len(proxies), " ".join(proxies))
        keep = [str(prim.GetPath()) for prim in lights.get(group, ()) if keeps_material(prim)]
        if keep:
            skipped[group] = "%d of its geometry lights shine with their material: %s" % (
                len(keep), " ".join(keep))
        if group in skipped:
            continue
        if weight == 0.0:
            # No exposure gives 0: the lights go, like the viewport mix shows it. Not the mesh of
            # a geometry light or other prims below a light, those lights stay with intensity 0.
            lamps = [prim for prim in lights[group] if not prim.IsA(UsdGeom.Gprim)]
            for prim in lights[group]:
                # Usd.PrimRange() is empty for a prototype below an over
                if not prim.IsDefined() or set(Usd.PrimRange(prim)).difference(lamps):
                    set_dark(prim)
                else:
                    off.append(prim)
                baked.setdefault(group, []).append(str(prim.GetPath()))
            continue
        stops = math.log2(weight)
        for prim in lights[group]:
            exposure = exposure_attr(prim)
            # Animated exposure: time samples override the default, shift each of them too.
            # Read them all first, the first write can hide weaker layers' samples.
            samples = [(time, exposure.Get(time)) for time in exposure.GetTimeSamples()]
            for time, value in samples:
                exposure.Set(float(value) + stops, time)
            exposure.Set(float(exposure.Get() or 0.0) + stops)
            baked.setdefault(group, []).append(str(prim.GetPath()))
    # A stage without lights gets the default light of husk and the viewport: one stays, dark
    gone = [prim.GetPath() for prim in off]
    if off and not any(is_light(prim) and not any(prim.GetPath().HasPrefix(path) for path in gone)
                       for prim in stage.Traverse(Usd.TraverseInstanceProxies())):
        # Not one below another light that goes
        keep = next(prim for prim in off if not any(
            path != prim.GetPath() and prim.GetPath().HasPrefix(path) for path in gone))
        off.remove(keep)
        set_dark(keep)
    # Last: it invalidates the prims below, which can be lights of the other groups
    for prim in off:
        if prim.IsValid():
            prim.SetActive(False)
    return baked, skipped


def skipped_message(skipped):
    return "Light mix weights not baked (they still apply in the viewport mix):\n" + "\n".join(
        "  %s: %s" % (group, why) for group, why in sorted(skipped.items()))


def weights_from_stage(stage):
    """The weights authored on a render settings prim (Render Settings LOP tab), "" for none."""
    if stage is None:
        return ""
    for prim in stage.Traverse():
        attr = prim.GetAttribute(WEIGHTS_SETTING)
        if prim.GetTypeName() == "RenderSettings" and attr and attr.Get():
            return str(attr.Get())
    return ""


def create_bake_lop(kwargs):
    """Shelf tool: a Python LOP below the selected LOP that bakes the weights asked for."""
    import loptoolutils
    node = loptoolutils.genericTool(kwargs, "pythonscript", nodename="cycles_bake_lightmix")
    if node is None:
        return None
    source = node.inputs()[0] if node.inputs() and node.inputs()[0] else None
    # Houdini has no Python access to the viewport display options: the weights are pasted, or
    # come from a render settings prim that authors them.
    default = weights_from_stage(source.stage()) if source else ""
    button, text = hou.ui.readInput(
        "Light mix weights to bake into the lights' exposure, as in Display Options > Cycles > "
        "AOVs > Viewport Light Mix > Weights (for example key=1.5 fill=0.4). A weight of 0 "
        "deactivates the lights of its group:",
        buttons=("Bake", "Cancel"), default_choice=0, close_choice=1,
        title="Bake Light Mix", initial_contents=default)
    if button != 0:
        node.destroy()
        return None
    weights, bad = parse_weights(text)
    node.addSpareParmTuple(hou.StringParmTemplate(
        WEIGHTS_PARM, "Light Mix Weights", 1, default_value=(text,),
        help="<group>=<weight> entries: each light of a group gets log2(weight) more exposure."))
    node.parm(WEIGHTS_PARM).set(text)
    node.parm("python").set(LOP_CODE)
    try:
        node.cook(force=True)
    except hou.OperationFailed:  # an error above the bake: it bakes once the input cooks
        pass
    lines = [("Not baked yet, %s has an error:" if node.errors() else "Baked into %s.")
             % node.path()] + list(node.errors())
    if bad:
        lines.append("Not <group>=<number>, ignored: " + " ".join(bad))
    if node.warnings():
        lines.extend(node.warnings())
    lines.append("Set the viewport Light Mix weights back to 1 (clear Weights): the lights now "
                 "carry them.")
    hou.ui.displayMessage("\n".join(lines), title="Bake Light Mix",
                          severity=hou.severityType.Error if node.errors() else
                          hou.severityType.Warning if (bad or node.warnings()) else
                          hou.severityType.Message)
    node.setCurrent(True)
    node.setSelected(True)
    return node
