#!/usr/bin/env hython
"""
Generate the Cycles Camera Glass LOP.

Usage:
    hython cyclescameraglass2hda.py --hda-install-dir <output_dir>

The node authors a pane of glass as a child of a camera, across its view at a given distance, with
procedural rain drops, frost and dirt. Only camera rays see the pane.

The drops and the frost bend the camera ray with a Ray Portal BSDF at its own position instead of a
Refraction BSDF: Cycles treats it like transparency, so the ray stays a camera ray and the passes,
the alpha and the ray visibility of the scene behind work like without the pane.
"""

import argparse
import os
import sys

import hou

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import node_help  # noqa: E402

NODE_TYPE = "cyclescameraglass"
LABEL = "Cycles Camera Glass"


def log(message):
    print("[cyclescameraglass2hda] " + message)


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
    <script scriptType="python"><![CDATA[import loptoolutils

loptoolutils.genericTool(kwargs, '$HDA_NAME')]]></script>
  </tool>
</shelfDocument>
"""


AUTHOR_SCRIPT = '''import math

import hou
from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade

node = hou.pwd()
top = node.parent()
stage = node.editableStage()
T = Sdf.ValueTypeNames

animated = any(p.isTimeDependent() for p in top.parms())
# Values of animated parameters are time samples: a ROP merges the frames of a sequence.
when = Usd.TimeCode(hou.frame()) if animated else Usd.TimeCode.Default()
rain, frost, dirt = (top.evalParm(n) for n in ("rain", "frost", "dirt"))


def used(name):
    """Whether the material needs the layer. An animated amount can be 0 at this frame only."""
    return top.evalParm(name) > 0.0 or top.parm(name).isTimeDependent()


def check_camera(prim, time):
    if UsdGeom.Imageable(prim).ComputeVisibility(time) == "invisible":
        node.addWarning("The camera is invisible, and its glass with it: %s" % prim.GetPath())
    for name in ("primvars:cycles:camera:panorama_type", "cycles:camera:panorama_type"):
        if prim.GetAttribute(name).Get() not in (None, "", "none"):
            node.addWarning("The glass does not cover the view of a panoramic camera.")


def lens_scale(view, distance):
    """Scene units at the distance per unit of the aperture."""
    return 0.1 if view[0] == "orthographic" else distance / view[1]


def author_pane(prim):
    """The pane in camera space. Returns its mesh and the aspect ratio of the camera."""
    camera = UsdGeom.Camera(prim)
    lens = [camera.GetProjectionAttr(), camera.GetFocalLengthAttr(),
            camera.GetHorizontalApertureAttr(), camera.GetVerticalApertureAttr(),
            camera.GetHorizontalApertureOffsetAttr(), camera.GetVerticalApertureOffsetAttr(),
            camera.GetClippingRangeAttr(), camera.GetFStopAttr()]
    times = {t for attribute in lens for t in attribute.GetTimeSamples()}
    if len(times) > 1:
        # The points move in straight lines between their samples, a zoom does not.
        times.update(t / 4.0 for t in range(math.ceil(min(times) * 4.0),
                                            math.floor(max(times) * 4.0) + 1))
    if animated:
        times = {hou.frame()}
    times = [Usd.TimeCode(t) for t in sorted(times)] or [Usd.TimeCode.Default()]
    check_camera(prim, times[0])

    views = [[attribute.Get(t) for attribute in lens] for t in times]
    for view in views:
        if view[2] <= 0.0 or view[3] <= 0.0 or view[0] == "perspective" and view[1] <= 0.0:
            raise hou.NodeError("The camera has no focal length or aperture: %s" % prim.GetPath())
    near = [v[6][0] * 1.01 for v in views]
    if top.evalParm("distance") < max(near):
        # No warning: the camera sees nothing in front of its near clipping, so nothing is missing.
        node.addMessage("The glass is at %g instead of Distance %g, behind the near clipping of "
                        "the camera. Lower Clipping Range on the camera for closer glass." %
                        (max(near), top.evalParm("distance")))
    # The near clipping is in world space, also when the camera has a scale.
    to_world = camera.ComputeLocalToWorldTransform(times[0])
    unscale = 1.0 / (to_world.TransformDir(Gf.Vec3d(0, 0, 1)).GetLength() or 1.0)
    distances = [max(top.evalParm("distance"), n) * unscale for n in near]
    # Half size in units of the horizontal aperture, the same at all times: the texture
    # coordinates are fixed to the frame.
    size = (0.5 + top.evalParm("overscan")) * max(max(1.0, v[3] / v[2]) for v in views)
    # Rays from the edge of the lens leave the frame at the glass. All lengths of the lens are in
    # tenths of a scene unit.
    size += max(0.05 * v[1] / v[7] / (v[2] * lens_scale(v, d)) if v[7] > 0.0 else 0.0
                for v, d in zip(views, distances))

    pane = UsdGeom.Mesh.Define(stage, prim.GetPath().AppendChild(top.name()))
    pane.CreateFaceVertexCountsAttr([4])
    pane.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
    pane.CreateSubdivisionSchemeAttr("none")
    pane.CreateDoubleSidedAttr(True)
    # Not in the OpenGL viewport, where it would be in front of everything you select.
    pane.CreatePurposeAttr("render")
    corners = [(-size, -size), (size, -size), (size, size), (-size, size)]
    primvars = UsdGeom.PrimvarsAPI(pane)
    primvars.CreatePrimvar("st", T.TexCoord2fArray, "vertex").Set(corners, when)
    for ray in ("diffuse", "glossy", "transmission", "volume_scatter", "shadow", "raycast"):
        primvars.CreatePrimvar("cycles:object:visible_" + ray, T.Bool, "constant").Set(False)
    # The Shadow Caustics render setting would search a caustic at every hit on the pane.
    primvars.CreatePrimvar("cycles:object:is_caustics_receiver", T.Bool, "constant").Set(False)
    # The Material Override render setting (clay) would cover the whole image with its material.
    primvars.CreatePrimvar("cycles:object:hide_on_material_override", T.Bool, "constant").Set(True)

    for time, view, distance in zip(times, views, distances):
        width, x, y = view[2], view[4], view[5]
        scale = lens_scale(view, distance)
        points = [Gf.Vec3f((x + u * width) * scale, (y + v * width) * scale, -distance)
                  for u, v in corners]
        pane.CreatePointsAttr().Set(points, time)
        pane.CreateExtentAttr().Set(UsdGeom.PointBased.ComputeExtent(points), time)
    return pane, views[0][2] / views[0][3]


# The color of ice in linear Rec.709, marked as such for a working space like ACEScg.
FROST = (0.9, 0.95, 1.0)
VECTORS = ("vector", "position", "color", "UV", "incoming")
CLOSURES = ("BSDF", "closure")


class Material:
    def __init__(self, path):
        self.material = UsdShade.Material.Define(stage, path)
        self.count = 0

    def shader(self, node_id, output, **inputs):
        """Add a shader node, returns one of its outputs."""
        self.count += 1
        path = self.material.GetPath().AppendChild("%s%d" % (node_id, self.count))
        shader = UsdShade.Shader.Define(stage, path)
        shader.CreateIdAttr("cycles_" + node_id)
        for name, value in inputs.items():
            if isinstance(value, UsdShade.Output):
                shader.CreateInput(name, value.GetTypeName()).ConnectToSource(value)
            elif isinstance(value, bool):
                shader.CreateInput(name, T.Bool).Set(value)
            elif isinstance(value, str):
                shader.CreateInput(name, T.String).Set(value)
            elif value is FROST:
                attribute = shader.CreateInput(name, T.Color3f).GetAttr()
                attribute.Set(value)
                attribute.SetColorSpace("lin_rec709_scene")
            elif isinstance(value, tuple):
                shader.CreateInput(name, T.Float3).Set(value, when)
            else:
                shader.CreateInput(name, T.Float).Set(value, when)
        return shader.CreateOutput(output, T.Float3 if output in VECTORS else
                                   T.Token if output in CLOSURES else T.Float)

    def math(self, operation, *values):
        return self.shader("math", "value", math_type=operation,
                           **{"value%d" % (i + 1): v for i, v in enumerate(values)})

    def vector(self, operation, *values, output="vector", **inputs):
        return self.shader("vector_math", output, math_type=operation, **inputs,
                           **{"vector%d" % (i + 1): v for i, v in enumerate(values)})

    def scale(self, vector, factor):
        return self.vector("scale", vector, scale=factor)

    def ramp(self, value, low, high, to_low=0.0, to_high=1.0):
        return self.shader("map_range", "result", range_type="smoothstep", value=value,
                           from_min=low, from_max=high, to_min=to_low, to_max=to_high)

    def noise(self, vector, output="fac", dimensions="2D", **inputs):
        return self.shader("noise_texture", output, dimensions=dimensions, vector=vector,
                           scale=1.0, **inputs)

    def split(self, vector):
        parts = self.shader("separate_xyz", "x", vector=vector)
        shader = UsdShade.Shader(parts.GetPrim())
        return parts, shader.CreateOutput("y", T.Float), shader.CreateOutput("z", T.Float)

    def cells(self, vector, size, chance, low, high):
        """Round spots, at most one per cell of the size. Returns a mask, the vector from the
        center of the spot (length 1 at its edge) and that length."""
        point = self.scale(vector, 1.0 / size)
        warp = self.vector("subtract", self.noise(point, "color", detail=1.0), (0.5, 0.5, 0.5))
        point = self.vector("multiply_add", warp, (0.4, 0.4, 0.0), point)
        distance = self.shader("voronoi_texture", "distance", dimensions="2D", vector=point,
                               scale=1.0, randomness=0.75)
        voronoi = UsdShade.Shader(distance.GetPrim())
        random, random_size, _ = self.split(voronoi.CreateOutput("color", T.Float3))
        # More small spots than large ones.
        radius = self.math("multiply_add", self.math("power", random_size, 2.0), high - low, low)
        length = self.math("divide", distance, radius)
        mask = self.math("multiply", self.math("less_than", random, chance),
                         self.math("less_than", length, 1.0))
        offset = self.vector("subtract", point, voronoi.CreateOutput("position", T.Float3))
        return mask, self.scale(offset, self.math("divide", 1.0, radius)), length


def author_material(path, aspect):
    m = Material(path)
    # 0 in the middle, 1 unit = width of the frame. By name: with OSL the default UV map is empty.
    frame = m.shader("uvmap", "UV", attribute="st")
    seed = top.evalParm("seed")
    # Another place of the endless pattern for each seed.
    pattern = m.vector("add", frame, (seed * 12.9898 % 97.0, seed * 78.233 % 89.0, 0.0))
    bends, blurs = [], []  # of the ray's direction: vectors, and the width of random ones
    drop = rim = None
    covers = []  # opacity and color

    if used("rain"):
        size = top.evalParm("rainsize")
        big, big_offset, _ = m.cells(pattern, size * 2.0, rain * 0.75, 0.15, 0.45)
        small, small_offset, _ = m.cells(m.vector("add", pattern, (5.3, 7.1, 0.0)), size * 0.5,
                                         rain, 0.1, 0.4)
        small = m.math("multiply", small, m.math("subtract", 1.0, big))
        drop = m.math("maximum", big, small)
        offset = m.vector("add", m.scale(big_offset, big), m.scale(small_offset, small))
        length = m.vector("length", offset, output="value")
        # A dome of water on flat glass: (IOR - 1) x slope.
        slope = m.math("inversesqrt", m.math("subtract", 1.15, m.math(
            "multiply", length, length)))
        bends.append(m.scale(offset, m.math("multiply", slope, -0.33)))
        # The steep rim reflects a part of the light. Less than half, so that the data passes
        # (Alpha Threshold 0.5) see through all of the drop.
        rim = m.math("multiply_add", m.math("power", length, 6.0), -0.45, 1.0)

    if used("frost"):
        size = top.evalParm("frostsize")
        clouds = m.noise(m.scale(pattern, 0.2 / size), detail=5.0, roughness=0.55)
        # 1 at the edges of the frame, 0 in the middle.
        x, y, _ = m.split(m.vector("absolute", m.vector(
            "multiply", frame, (2.0, 2.0 * aspect, 0.0))))
        edge = m.math("smoothmax", x, y, 0.4)
        # Needles grow to the middle: noise around the direction from there, stretched along it.
        # In 3D, so that it has no seam. The warp bends and branches them.
        toward = m.vector("add", m.scale(m.vector("normalize", frame), 0.6 / size),
                          m.vector("multiply", m.shader("combine_xyz", "vector", x=0.0, y=0.0,
                                                        z=m.vector("length", frame,
                                                                   output="value")),
                                   (0.0, 0.0, 0.2 / size)))
        warp = m.noise(m.vector("add", m.scale(pattern, 0.4 / size), (seed * 3.7 % 53.0, 0.0, 0.0)),
                       "color", detail=3.0)
        needles = m.noise(m.vector("multiply_add", warp, (2.8, 2.8, 2.8), toward),
                          dimensions="3D", type="ridged_multifractal", use_normalize=False,
                          detail=6.0, roughness=0.6, lacunarity=2.1, offset=1.0, gain=2.0)
        barbs = m.noise(m.vector("multiply_add", warp, (4.0, 4.0, 4.0), m.scale(toward, 3.0)),
                        dimensions="3D", type="ridged_multifractal", use_normalize=False, detail=4.0,
                        roughness=0.6, lacunarity=2.1, offset=1.0, gain=2.0)
        needles = m.ramp(m.math("multiply_add", barbs, 0.6, needles), 1.3, 3.1)
        cover = m.math("multiply_add", clouds, 0.8, m.math("subtract", edge, 0.4))
        low = 1.0 - 0.75 * frost
        # Breath in front of the ice, with a soft edge, and the ice with a feathery one.
        breath = m.ramp(cover, low, low + 0.5)
        ice = m.ramp(m.math("multiply_add", needles, 0.6, cover), low + 0.55, low + 1.1)
        if drop:
            dry = m.math("subtract", 1.0, drop)
            breath = m.math("multiply", breath, dry)
            ice = m.math("multiply", ice, dry)
        # Small crystals bend the ray, smoothly from one to the next.
        grain = m.noise(m.scale(pattern, 6.0 / size), "color", detail=3.0)
        grain = m.vector("multiply", m.vector("subtract", grain, (0.5, 0.5, 0.5)),
                         (0.5, 0.5, 0.0))
        bends.append(m.scale(grain, ice))
        blurs.append(m.math("multiply_add", breath, 0.05, m.math("multiply", ice, 0.03)))
        covers.append((m.math("multiply_add", breath, 0.3, m.math(
            "multiply", ice, m.math("multiply_add", needles, 0.7, 0.05))), FROST))

    if used("dirt"):
        size = top.evalParm("dirtsize")
        smears = m.noise(m.vector("multiply", pattern, (1.0 / size, 0.2 / size, 0.0)), detail=5.0,
                         roughness=0.6, distortion=0.5)
        patches = m.ramp(m.noise(m.scale(pattern, 0.12 / size), detail=3.0),
                         0.65 - 0.4 * dirt, 0.85 - 0.4 * dirt)
        smears = m.math("multiply", patches, m.ramp(smears, 0.3, 0.75))
        speck, _, length = m.cells(m.vector("add", pattern, (3.7, 1.9, 0.0)), size * 0.5,
                                   dirt * 0.5, 0.05, 0.3)
        speck = m.math("multiply", speck, m.ramp(length, 0.4, 1.0, 0.85, 0.0))
        dust = m.math("multiply_add", smears, 0.6 * dirt, 0.05 * dirt)
        blurs.append(m.math("multiply", smears, 0.015 * dirt))
        covers.append((m.math("maximum", speck, dust), tuple(top.evalParmTuple("dirtcolor"))))

    bent = drop
    if blurs:
        # Rough glass: a random direction for each sample, as each one hits another point.
        blur = blurs[0] if len(blurs) == 1 else m.math("add", *blurs)
        u, v, _ = m.split(m.shader("white_noise_texture", "color", dimensions="2D",
                                   vector=m.scale(frame, 1000.0)))
        radius = m.math("multiply", blur, m.math("sqrt", m.math("multiply", m.math(
            "logarithm", m.math("maximum", u, 1e-6), math.e), -2.0)))
        angle = m.math("multiply", v, 2.0 * math.pi)
        bends.append(m.shader("combine_xyz", "vector",
                              x=m.math("multiply", radius, m.math("cosine", angle)),
                              y=m.math("multiply", radius, m.math("sine", angle)), z=0.0))
        blurred = m.math("greater_than", blur, 1e-5)
        bent = m.math("maximum", drop, blurred) if drop else blurred

    # The pane's object space is camera space: bend the ray there.
    ray = m.shader("vector_transform", "vector", transform_type="vector", convert_from="world",
                   convert_to="object", vector=m.scale(m.shader("geometry", "incoming"), -1.0))
    ray = m.vector("add", m.vector("normalize", ray),
                   bends[0] if len(bends) == 1 else m.vector("add", *bends))
    ray = m.shader("vector_transform", "vector", transform_type="vector", convert_from="object",
                   convert_to="world", vector=ray)
    color = {"color": m.shader("combine_xyz", "vector", x=rim, y=rim, z=rim)} if drop else {}
    surface = m.shader("mix_closure", "closure", fac=bent,
                       closure1=m.shader("transparent_bsdf", "BSDF"),
                       closure2=m.shader("ray_portal_bsdf", "BSDF", direction=ray, **color))
    for opacity, color in covers:
        # Lit from both sides.
        lit = m.shader("mix_closure", "closure", fac=0.5,
                       closure1=m.shader("diffuse_bsdf", "BSDF", color=color),
                       closure2=m.shader("translucent_bsdf", "BSDF", color=color))
        surface = m.shader("mix_closure", "closure", fac=opacity, closure1=surface, closure2=lit)
    m.material.CreateOutput("cycles:surface", T.Token).ConnectToSource(surface)

    # Other renderers: nothing instead of a gray pane.
    preview = UsdShade.Shader.Define(stage, m.material.GetPath().AppendChild("preview"))
    preview.CreateIdAttr("UsdPreviewSurface")
    preview.CreateInput("opacity", T.Float).Set(0.0)
    preview.CreateInput("opacityThreshold", T.Float).Set(0.5)
    m.material.CreateSurfaceOutput().ConnectToSource(preview.CreateOutput("surface", T.Token))
    return m.material


if any(used(n) for n in ("rain", "frost", "dirt")):
    path = top.evalParm("camera")
    prim = stage.GetPrimAtPath(path) if Sdf.Path.IsValidPathString(path) else None
    if not prim or not prim.IsA(UsdGeom.Camera):
        raise hou.NodeError("No camera at %s" % path)
    if prim.IsInstanceProxy() or prim.IsInstance():
        raise hou.NodeError("The camera is in an instance, nothing can be added to it: %s" % path)
    pane, aspect = author_pane(prim)
    material = author_material(pane.GetPath().AppendChild("material"), aspect)
    UsdShade.MaterialBindingAPI.Apply(pane.GetPrim()).Bind(material)
'''


def parameters():
    group = hou.ParmTemplateGroup()

    def float_parm(name, label, value, high, help, low=0.0, strict_high=False, **kwargs):
        return hou.FloatParmTemplate(name, label, 1, default_value=(value,), min=low, max=high,
                                     min_is_strict=True, max_is_strict=strict_high, help=help,
                                     **kwargs)

    camera = hou.StringParmTemplate(
        "camera", "Camera", 1, default_value=("/cameras/camera1",),
        help="Camera that looks through the glass. The glass is a child of it, with the name of "
             "this node.")
    camera.setTags({"script_action": "import loputils\nloputils.selectPrimsInParm(kwargs, False)",
                    "script_action_help": "Select a camera in the viewport or the scene graph.",
                    "script_action_icon": "BUTTONS_reselect"})
    group.append(camera)
    group.append(float_parm(
        "distance", "Distance", 0.1, 10,
        "Distance of the glass from the camera, in scene units. With depth of field, closer glass "
        "is more blurred; set the camera's Focus Distance to this value to focus on the glass. "
        "Glass in front of the camera's near clipping is moved behind it, with a message.",
        low=0.0001))
    group.append(float_parm(
        "overscan", "Overscan", 1.5, 5,
        "How far the glass continues outside the frame on each side, in widths of the frame. The "
        "default covers renders with another aspect ratio than the camera, up to 4 times as "
        "high as wide or wide as high. A larger pane does not render slower."))
    group.append(hou.IntParmTemplate(
        "seed", "Seed", 1, default_value=(0,), min=0, max=100,
        help="Another arrangement of drops, frost and dirt."))

    rain = hou.FolderParmTemplate("rain_folder", "Rain Drops", folder_type=hou.folderType.Simple)
    rain.addParmTemplate(float_parm(
        "rain", "Amount", 0.5, 1, "How much of the glass has drops. 0 is none.",
        strict_high=True))
    rain.addParmTemplate(float_parm(
        "rainsize", "Size", 0.04, 0.2, "Width of a large drop, as a part of the frame's width.",
        low=0.001, disable_when="{ rain == 0 }"))
    group.append(rain)

    frost = hou.FolderParmTemplate("frost_folder", "Frost", folder_type=hou.folderType.Simple)
    frost.addParmTemplate(float_parm(
        "frost", "Amount", 0.0, 1, "How far the frost has grown from the edges of the frame to the "
        "middle: breath at low amounts, ice with needles at high ones. 0 is none, 1 leaves only the "
        "middle clearer.", strict_high=True))
    frost.addParmTemplate(float_parm(
        "frostsize", "Size", 0.05, 0.2, "Size of the ice feathers, as a part of the frame's "
        "width.", low=0.001, disable_when="{ frost == 0 }"))
    group.append(frost)

    dirt = hou.FolderParmTemplate("dirt_folder", "Dirt", folder_type=hou.folderType.Simple)
    dirt.addParmTemplate(float_parm(
        "dirt", "Amount", 0.0, 1, "Amount of smudges, dust and specks. 0 is none.",
        strict_high=True))
    dirt.addParmTemplate(float_parm(
        "dirtsize", "Size", 0.05, 0.2, "Size of the smudges, as a part of the frame's width.",
        low=0.001, disable_when="{ dirt == 0 }"))
    dirt.addParmTemplate(hou.FloatParmTemplate(
        "dirtcolor", "Color", 3, default_value=(0.35, 0.3, 0.24), min=0, max=1,
        look=hou.parmLook.ColorSquare, naming_scheme=hou.parmNamingScheme.RGBA,
        disable_when="{ dirt == 0 }", help="Color of the dirt. The lights of the scene light it."))
    group.append(dirt)
    return group


def check(node):
    """The pane covers the camera's view, and its material is complete."""
    from pxr import Usd, UsdGeom, UsdShade

    def expect(condition, message):
        if not condition:
            raise RuntimeError(message)

    camera_node = node.input(0)
    camera_path = camera_node.evalParm("primpath")
    node.parm("camera").set(camera_path)
    path = camera_path + "/" + node.name()

    camera_node.parmTuple("clippingRange").set((0.01, 1000))
    camera_node.parm("focalLength").setExpression("20 + $F")
    camera_node.parm("horizontalApertureOffset").set(4)
    for amounts in ((1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 1)):
        node.parmTuple("dirtcolor").set((0.3, 0.3, 0.3))
        for name, amount in zip(("rain", "frost", "dirt"), amounts):
            node.parm(name).set(amount)
        stage = node.stage()
        expect(not node.errors() and not node.warnings(), "%s %s" % (node.errors(),
                                                                     node.warnings()))
        pane = UsdGeom.Mesh.Get(stage, path)
        surface = UsdShade.MaterialBindingAPI(pane).ComputeBoundMaterial()[0].GetOutput(
            "cycles:surface")
        expect(surface and surface.HasConnectedSource(), "outputs:cycles:surface not connected")
        expect(pane.GetPrim().GetAttribute(
            "primvars:cycles:object:hide_on_material_override").Get(), "Material Override marker")
    for frame in (1, 40):
        hou.setFrame(frame)
        stage = node.stage()
        window = UsdGeom.Camera.Get(stage, camera_path).GetCamera(frame).frustum.GetWindow()
        points = UsdGeom.Mesh.Get(stage, path).GetPointsAttr().Get(frame)
        for axis in (0, 1):
            sides = [p[axis] / -p[2] for p in points]
            expect(min(sides) < window.GetMin()[axis] and max(sides) > window.GetMax()[axis],
                   "The glass does not cover the view at frame %d" % frame)
            middle = (min(sides) + max(sides)) / 2
            expect(abs(middle - window.GetMin()[axis] / 2 - window.GetMax()[axis] / 2) < 1e-5,
                   "The glass is not in the middle of the view at frame %d" % frame)
    hou.setFrame(1)

    camera_node.parmTuple("clippingRange").set((1, 1000))
    points = UsdGeom.Mesh.Get(node.stage(), path).GetPointsAttr().Get(1)
    expect(points[0][2] < -1.0 and node.messages() and not node.warnings(),
           "Near clipping cuts the glass")
    for name in ("rain", "frost", "dirt"):
        node.parm(name).set(0)
    expect(not node.stage().GetPrimAtPath(path), "Glass without rain, frost and dirt")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hda-install-dir", required=True, help="Directory to write the HDA to")
    args = parser.parse_args()

    os.makedirs(args.hda_install_dir, exist_ok=True)
    hda_path = os.path.join(args.hda_install_dir, "cycles-camera-glass.hda")

    # Start from scratch, also when an earlier install of the node is loaded.
    lop_type = hou.lopNodeTypeCategory().nodeTypes().get(NODE_TYPE)
    if lop_type:
        for definition in lop_type.allInstalledDefinitions():
            hou.hda.uninstallFile(definition.libraryFilePath(), change_oplibraries_file=False)
    if os.path.exists(hda_path):
        os.remove(hda_path)

    stage = hou.node("/stage")
    subnet = stage.createNode("subnet", NODE_TYPE)
    script = subnet.createNode("pythonscript", "camera_glass")
    script.parm("python").set(AUTHOR_SCRIPT)
    script.setInput(0, subnet.indirectInputs()[0])
    outputs = [c for c in subnet.children() if c.type().name() == "output"]
    output = outputs[0] if outputs else subnet.createNode("output", "output0")
    output.setInput(0, script)

    hda_node = subnet.createDigitalAsset(
        name=NODE_TYPE, hda_file_name=hda_path, description=LABEL,
        min_num_inputs=1, max_num_inputs=1, ignore_external_references=True)
    definition = hda_node.type().definition()
    definition.setParmTemplateGroup(parameters())
    definition.setIcon("$CYCLES_ICON")
    definition.addSection("Tools.shelf", TOOL_XML)
    # Shows the warnings of the script on the node.
    definition.addSection("MessageNodes", "camera_glass")
    definition.setExtraFileOption("UnlockOnCreate", False)
    node_help.add_help(definition, lambda: node_help.hda_wiki(
        definition, LABEL, "lop", "Glass in front of a camera, with rain drops, frost and dirt.",
        ["Puts a pane of glass in front of a camera and moves it with the camera. The rain drops, "
         "the frost and the dirt are procedural and can be mixed. Where the glass is clean, and "
         "for every ray that does not come from the camera, it is not there: no shadows, no "
         "reflections of it.", "",
         "While the Material Override render setting is on (clay renders), the glass is not rendered.",
         "",
         "See %s." % node_help.manual_link("Glass in front of the camera",
                                           "cameras.md#glass-in-front-of-the-camera")]), log)
    definition.save(hda_path)

    hou.hda.installFile(hda_path, change_oplibraries_file=False)
    test = stage.createNode(NODE_TYPE)
    test.setInput(0, stage.createNode("camera"))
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
