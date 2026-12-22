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
geometry lights that shine with their material cannot be baked onto lights, nor groups of lights
that other instances put in another group, nor negative weights: they are skipped with a warning.
Used by the Bake Light Mix shelf tool (toolbar/cycles.shelf).
"""

import math

import hou
from pxr import Sdf, Usd, UsdGeom, UsdLux, UsdShade, UsdVol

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


# ---- light group rule: the generator of the Render Settings LOP copies this part into the node
# Where a light's group comes from, in the order the delegate reads them (hydra/light.cpp): the
# Karma LPE tag has an older name, which goes first (hydra/util.h GetKarmaLightValue)
LIGHT_GROUP_ATTRS = ("inputs:cycles:light:lightgroup", "karma:light:lpetag",
                     "inputs:karma:light:lpetag")
# The light group and tag of objects, inherited
OBJECT_GROUP_ATTRS = ("primvars:cycles:object:lightgroup", "primvars:karma:object:lpetag")


class LightGroups:
    """The light groups that the delegate gives to the lights and objects of a stage. The value a
    render uses, first match (hydra/light.cpp, mesh_light.cpp, geometry.inl, instancer.cpp):
    lamp:           its light group, its LPE tag
    geometry light: its light group, the prim's group, the instance's group, its LPE tag, then as an
                    object. Empty ones do not count, but an empty group of the prim hides the
                    instance's
    object:         the prim's group, the instance's group, the prim's tag, the instance's tag. An
                    authored empty one counts: no light group
    The prim's values are inherited, up to a native instance. The instance's are those of a native
    instance or point instancer (per point or constant), of the innermost that has the primvar."""

    def __init__(self, stage):
        self.stage = stage
        # Every prim that can render once, also prototypes below an "over", which only their point
        # instancers show. Those below a "class" do not render.
        self.prims = []
        self.instancers = []
        # {prototype root: [(point instancer, prototype index)]}
        self.prototypes = {}
        # Prototype roots below an "over" and the prims above them
        self.hidden = set()
        self._states = {}
        self._inherited = {}
        self._contexts = {}
        self._points = {}
        self._groups = {}
        predicate = Usd.TraverseInstanceProxies(Usd.PrimIsActive & Usd.PrimIsLoaded &
                                                ~Usd.PrimIsAbstract & Usd.PrimHasDefiningSpecifier)
        ranges = [stage.Traverse(Usd.TraverseInstanceProxies())]
        seen = set()
        for prims in ranges:
            for prim in prims:
                if prims is not ranges[0]:  # one range can be inside another
                    if prim.GetPath() in seen:
                        continue
                    seen.add(prim.GetPath())
                self.prims.append(prim)
                if not prim.IsA(UsdGeom.PointInstancer):
                    continue
                self.instancers.append(prim)
                targets = UsdGeom.PointInstancer(prim).GetPrototypesRel().GetForwardedTargets()
                for i, path in enumerate(targets):
                    root = stage.GetPrimAtPath(path)
                    if not root:
                        continue
                    if path not in self.prototypes:
                        self.prototypes[path] = []
                        if not root.IsDefined():
                            self.hidden.update(path.GetPrefixes())
                            ranges.append(Usd.PrimRange(root, predicate))
                    self.prototypes[path].append((prim, i))

    @staticmethod
    def values(attr):
        """The values of an attribute at all of its time samples."""
        if not attr or not attr.HasAuthoredValue():
            return []
        return [attr.Get(time) for time in attr.GetTimeSamples() or [Usd.TimeCode.Default()]]

    @staticmethod
    def per_point(attr):
        return bool(attr) and attr.HasAuthoredValue() and (
            UsdGeom.Primvar(attr).GetInterpolation() != UsdGeom.Tokens.constant)

    @staticmethod
    def is_text(attr):
        """Whether the delegate can read the attribute as a light group, or as one per point."""
        return attr.GetTypeName().scalarType in (Sdf.ValueTypeNames.String,
                                                 Sdf.ValueTypeNames.Token)

    def state(self, prim):
        """(groups, tags, box, visible) of a prim: its own and inherited values at all times, None
        for none, and what it renders in: "/" the stage, the path of a prototype root or of a native
        instance's child, or None, nothing by itself. Visible: at any time, in its box."""
        path = prim.GetPath()
        state = self._states.get(path)
        if state is None:
            state = self._outer(prim)
            authored = {"visibility", *OBJECT_GROUP_ATTRS}.intersection(
                prim.GetAuthoredPropertyNames())
            if path not in self.prototypes and not authored:
                self._states[path] = state
                return state
            groups, tags, box, visible = state
            if path in self.prototypes:
                box, visible = path, True
            for name in OBJECT_GROUP_ATTRS:
                attr = prim.GetAttribute(name) if name in authored else None
                if not attr or not attr.HasAuthoredValue():
                    continue
                group = name == OBJECT_GROUP_ATTRS[0]
                if self.per_point(attr):
                    # Not inherited, and hides those of the parents
                    values = {None}
                elif not self.is_text(attr):
                    # No light group, but hides that of the instance
                    values = {""} if group else {None}
                elif attr.GetTypeName().isArray:
                    values = {tuple(value or ()) for value in self.values(attr)}
                else:
                    values = set(self.values(attr))
                if group:
                    groups = frozenset(values)
                else:
                    tags = frozenset(values)
            if visible and "visibility" in authored:
                values = self.values(prim.GetAttribute("visibility"))
                visible = not values or any(value != "invisible" for value in values)
            state = self._states[path] = (groups, tags, box, visible)
        return state

    def _outer(self, prim):
        """state() of a prim without its own values, and not as a prototype."""
        parent = prim.GetParent()
        none = frozenset((None,))
        if not parent:
            return none, none, prim.GetPath(), True
        path = parent.GetPath()
        outer = self._inherited.get(path)
        if outer is None:
            outer = self.state(parent)
            if parent.IsA(UsdGeom.PointInstancer):
                outer = *outer[:2], None, False
            self._inherited[path] = outer
        if parent.IsInstance():
            return none, none, prim.GetPath(), True
        if not prim.HasDefiningSpecifier() or prim.IsAbstract():
            return *outer[:2], None, False
        return outer

    def contexts(self, box, visible=True, instancer=False):
        """The (group, tag) that the instances around a box give, None for none. The delegate shows
        what an invisible point instancer instances (`instancer`: for the contexts of one)."""
        if box is None or not (visible or instancer):
            return set()
        if box.IsAbsoluteRootPath():
            return {(None, None)}
        contexts = self._contexts.get((box, instancer))
        if contexts is None:
            contexts = self._contexts[box, instancer] = set()  # for a cycle of instancers
            prim = self.stage.GetPrimAtPath(box)
            found = set()
            if box in self.prototypes:
                # It renders by itself too
                found |= self.contexts(*self._outer(prim)[2:], instancer)
                for parent, i in self.prototypes[box]:
                    found |= self._compose(self.points(parent).get(i, ()), parent, True)
            else:
                instance = prim.GetParent()
                if self.state(instance)[3]:
                    found |= self._compose(self._constants(instance), instance, instancer)
            contexts |= found
        return contexts

    def _constants(self, instancer):
        """{(group, tag)} of an instancer's or native instance's constant values."""
        columns = []
        for values in self.state(instancer)[:2]:
            column = set()
            for value in values:
                if isinstance(value, tuple):
                    # A native instance takes one of the elements, which one depends on the others
                    column.add("")
                    if not instancer.IsA(UsdGeom.PointInstancer):
                        column.update(value)
                else:
                    column.add(value)
            columns.append(column)
        return {(group, tag) for group in columns[0] for tag in columns[1]}

    def _compose(self, values, prim, instancer):
        outer = self.contexts(*self.state(prim)[2:], instancer)
        return {(out_group if group is None else group, out_tag if tag is None else tag)
                for group, tag in values for out_group, out_tag in outer}

    def points(self, instancer):
        """{prototype index: {(group, tag) of its points}} of a point instancer, at all times."""
        points = self._points.get(instancer.GetPath())
        if points is None:
            points = self._points[instancer.GetPath()] = {}
            schema = UsdGeom.PointInstancer(instancer)
            attr = schema.GetProtoIndicesAttr()
            times = set(attr.GetTimeSamples()) | set(schema.GetInvisibleIdsAttr().GetTimeSamples())
            columns = []
            for name in OBJECT_GROUP_ATTRS:
                column = instancer.GetAttribute(name)
                varying = self.per_point(column)
                columns.append(UsdGeom.Primvar(column) if varying else None)
                if varying:
                    times.update(columns[-1].GetTimeSamples())
            rows = set()
            count = None
            for time in sorted(times) or [Usd.TimeCode.Default()]:
                indices = attr.Get(time) or []
                if count is None and len(times) * len(indices) > 2000000:
                    # shortcut: too much to match the points at all times, any prototype can have
                    # any of the values. It can name a group too many.
                    count = len(schema.GetPrototypesRel().GetForwardedTargets())
                values = [self._column(column, time, len(indices)) for column in columns]
                if count is not None:
                    rows.update((i, group, tag) for i in range(count)
                                for group in set(values[0]) for tag in set(values[1]))
                    continue
                mask = schema.ComputeMaskAtTime(time)
                if mask and len(mask) == len(indices):
                    rows.update(row for row, shown in zip(zip(indices, *values), mask) if shown)
                else:
                    rows.update(zip(indices, *values))
            constants = self._constants(instancer)
            for i, group, tag in rows:
                points.setdefault(i, set()).update(
                    (group if columns[0] else constant[0], tag if columns[1] else constant[1])
                    for constant in constants)
        return points

    def _column(self, primvar, time, count):
        values = []
        if primvar and primvar.GetTypeName().isArray:
            values = list(primvar.ComputeFlattened(time) or ())[:count]
            if not self.is_text(primvar.GetAttr()):
                values = [""] * len(values)
        return values + [None] * (count - len(values))

    def light_values(self, prim, names):
        """The light group or LPE tag of a light at all times, "" for none."""
        for name in names:
            attr = prim.GetAttribute(name)
            if attr and attr.GetTypeName() == Sdf.ValueTypeNames.String:
                values = self.values(attr)
                if values:
                    return {value or "" for value in values}
        return {""}

    def groups(self, prim):
        """The light groups of all renders of a light or object at all times, "" for none. Empty when
        it does not render."""
        groups, tags, box, visible = self.state(prim)
        contexts = self.contexts(box, visible)
        if not contexts:
            return set()
        light_tags = frozenset(("",))
        found = set()
        if prim.HasAPI(UsdLux.LightAPI):
            light_tags = frozenset(self.light_values(prim, LIGHT_GROUP_ATTRS[1:]))
            own = self.light_values(prim, LIGHT_GROUP_ATTRS[:1])
            if not prim.IsA(UsdGeom.Gprim):
                return own - {""} | (light_tags if "" in own else set())
            found = own - {""}
            if "" not in own:
                return found
        key = groups, tags, light_tags, box
        if key not in self._groups:
            self._groups[key] = {self._group(group, tag, light_tag, *context)
                                 for group in groups for tag in tags for light_tag in light_tags
                                 for context in contexts}
        return found | self._groups[key]

    @staticmethod
    def _group(group, tag, light_tag, instance_group, instance_tag):
        if isinstance(group, tuple):
            # An array is no light group, but its first element hides the light's tag
            return "" if group and group[0] else light_tag
        if group is not None:
            return group or light_tag
        if light_tag:
            return instance_group or light_tag
        if isinstance(tag, tuple):
            tag = None
        return next((value for value in (instance_group, tag, instance_tag) if value is not None),
                    "")
# ---- end of the light group rule


def is_light(prim):
    return prim.HasAPI(UsdLux.LightAPI)


def light_groups(stage):
    """([(light prim, its groups)], {groups of objects}). A light in point instancers or instances
    can be in several groups, "" for none."""
    scene = LightGroups(stage)
    lights, objects = [], set()
    for prim in scene.prims:
        if is_light(prim):
            lights.append((prim, scene.groups(prim)))
        elif prim.IsA(UsdGeom.Gprim):
            objects |= scene.groups(prim)
    return lights, objects - {""}


def stage_groups(stage):
    """({group: [light prims]}, {groups also set on objects})."""
    rows, objects = light_groups(stage)
    lights = {}
    for prim, groups in rows:
        for group in sorted(groups - {""}):
            lights.setdefault(group, []).append(prim)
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
    rows, objects = light_groups(stage)
    lights, shared = {}, set()
    for prim, groups in rows:
        for group in groups - {""}:
            lights.setdefault(group, []).append(prim)
            if len(groups) > 1:
                shared.add(prim.GetPath())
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
        # One exposure for all instances of the light
        mixed = [str(prim.GetPath()) for prim in lights.get(group, ()) if prim.GetPath() in shared]
        if mixed:
            skipped[group] = "%d of its lights are in other light groups or in none as well: %s" % (
                len(mixed), " ".join(mixed))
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
