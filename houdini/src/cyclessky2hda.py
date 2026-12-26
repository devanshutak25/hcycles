#!/usr/bin/env hython
"""
Generate the Cycles Sun & Sky LOP.

Usage:
    hython cyclessky2hda.py --hda-install-dir <output_dir>

The node authors a dome light whose Cycles world material is a Sky Texture through a Background
shader, like a Blender world with a sky: the sky's sun disc lights the scene, and Cycles samples
the sun directly. The sun is placed by elevation and azimuth, or by a location, date and time
(NOAA solar position, like Blender's Sun Position add-on). An optional fog box adds fog, and
distance haze fades far objects into the sky.

Houdini is Y-up: the sky's zenith is the light's +Y, north is -Z and east is +X (North Offset
rotates the compass around +Y). On a stage with Z up the light is turned: zenith +Z, north +Y.
The delegate orients sky textures of world materials this way (HdCyclesMaterial,
OrientWorldTextures).
"""

import argparse
import math
import os
import sys

import hou

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import node_help  # noqa: E402

NODE_TYPE = "cyclessky"
LABEL = "Cycles Sun & Sky"


def log(message):
    print("[cyclessky2hda] " + message)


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
    <toolSubmenu>Lighting</toolSubmenu>
    <script scriptType="python"><![CDATA[import loptoolutils

loptoolutils.genericTool(kwargs, '$HDA_NAME')]]></script>
  </tool>
</shelfDocument>
"""


# Solar position, shared by the node (PythonModule) and the self-check below.
SUN_POSITION = '''import math


def julian_day(year, month, day):
    if month <= 2:
        year -= 1
        month += 12
    a = year // 100
    b = 2 - a + a // 4
    return (math.floor(365.25 * (year + 4716)) + math.floor(30.6001 * (month + 1)) + day + b -
            1524.5)


def sun_position(latitude, longitude, utc_offset, year, month, day, hours):
    """Sun (elevation, azimuth) in degrees at a local clock time, NOAA's solar position
    equations. Azimuth is clockwise from north, longitude positive east of Greenwich, utc_offset
    in hours (daylight saving time included)."""
    jd = julian_day(year, month, day) + (hours - utc_offset) / 24.0
    t = (jd - 2451545.0) / 36525.0
    rad = math.radians
    l0 = (280.46646 + t * (36000.76983 + 0.0003032 * t)) % 360.0
    m = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    c = (math.sin(rad(m)) * (1.914602 - t * (0.004817 + 0.000014 * t)) +
         math.sin(rad(2 * m)) * (0.019993 - 0.000101 * t) + math.sin(rad(3 * m)) * 0.000289)
    omega = 125.04 - 1934.136 * t
    apparent_longitude = l0 + c - 0.00569 - 0.00478 * math.sin(rad(omega))
    obliquity = (23.0 + (26.0 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60.0) /
                 60.0 + 0.00256 * math.cos(rad(omega)))
    declination = math.asin(math.sin(rad(obliquity)) * math.sin(rad(apparent_longitude)))
    y = math.tan(rad(obliquity) / 2.0) ** 2
    equation_of_time = 4.0 * math.degrees(
        y * math.sin(2 * rad(l0)) - 2 * e * math.sin(rad(m)) +
        4 * e * y * math.sin(rad(m)) * math.cos(2 * rad(l0)) -
        0.5 * y * y * math.sin(4 * rad(l0)) - 1.25 * e * e * math.sin(2 * rad(m)))
    solar_minutes = (hours * 60.0 + equation_of_time + 4.0 * longitude - 60.0 * utc_offset) % 1440
    hour_angle = rad(solar_minutes / 4.0 - 180.0)
    lat = rad(latitude)
    cos_zenith = (math.sin(lat) * math.sin(declination) +
                  math.cos(lat) * math.cos(declination) * math.cos(hour_angle))
    elevation = 90.0 - math.degrees(math.acos(max(-1.0, min(1.0, cos_zenith))))
    azimuth = (math.degrees(math.atan2(
        math.sin(hour_angle),
        math.cos(hour_angle) * math.sin(lat) - math.tan(declination) * math.cos(lat))) + 180.0)
    return elevation, azimuth % 360.0


def sun_compass(node):
    """Sun elevation and azimuth (degrees, North Offset included) from the node's parameters."""
    if node.parm("sunmode").evalAsString() == "location":
        year, month, day = (int(v) for v in node.evalParmTuple("date"))
        elevation, azimuth = sun_position(node.evalParm("latitude"), node.evalParm("longitude"),
                                          node.evalParm("utcoffset"), year, month, day,
                                          node.evalParm("time"))
    else:
        elevation, azimuth = node.evalParm("elevation"), node.evalParm("azimuth")
    return elevation, azimuth + node.evalParm("northoffset")


def sun_light_rotation(elevation, azimuth, z_up=False):
    """rotateXYZ (degrees) of a distant light shining from the sun: its +Z toward the sun at
    (sin(az) cos(el), sin(el), -cos(az) cos(el)), Y-up with north on -Z and east on +X. Z-up has
    north on +Y."""
    if z_up:
        return (90.0 - elevation, 0.0, 180.0 - azimuth)
    return (-elevation, 180.0 - azimuth, 0.0)


def sun_angles(node):
    """Sky Texture sun elevation and rotation (radians) from the node's parameters."""
    elevation, azimuth = sun_compass(node)
    # Sky space is (z, x, y) of the light (OrientWorldTextures) and Cycles negates the rotation
    # (SkyTextureNode::simplify_settings): rotation 0 points along +X, 90 along +Z, so azimuth 0
    # (north) is -Z.
    rotation = azimuth - 90.0
    return math.radians(elevation), math.radians(rotation)


def wind_velocity(speed, direction, z_up=False):
    """Wind in units per second from the compass direction (degrees) it blows toward."""
    east = speed * math.sin(math.radians(direction))
    north = speed * math.cos(math.radians(direction))
    return (east, north, 0.0) if z_up else (east, 0.0, -north)
'''


# Authors the dome light, the world material and its shaders.
AUTHOR_SCRIPT = """import math

import hou
from pxr import Sdf, Usd, UsdGeom, UsdLux, UsdShade

top = hou.pwd().parent()
stage = hou.pwd().editableStage()
z_up = UsdGeom.GetStageUpAxis(stage) == UsdGeom.Tokens.z
# Values of animated parameters are time samples: a ROP merges the frames of a sequence.
animated = any(p.isTimeDependent() for p in top.parms())
when = Usd.TimeCode(hou.frame()) if animated else Usd.TimeCode.Default()
elevation, rotation = top.hdaModule().sun_angles(top)


def used(name):
    # An animated amount can be 0 at this frame only.
    return top.evalParm(name) > 0.0 or top.parm(name).isTimeDependent()


def set_only_transform(xformable, name, add, value):
    # An existing prim may have the operation already, in another precision or animated: reuse it
    # as the only transform, without its time samples.
    operation = xformable.GetPrim().GetAttribute("xformOp:" + name)
    operation = UsdGeom.XformOp(operation) if operation else add()
    xformable.SetXformOpOrder([operation])
    operation.GetAttr().Clear()
    operation.Set(value, when)


light_path = top.evalParm("lightpath")
material_path = top.evalParm("materialpath")

light = UsdLux.DomeLight.Define(stage, light_path)
light.CreateIntensityAttr(1.0)
light.GetPrim().CreateAttribute("inputs:cycles:light:world_material",
                                Sdf.ValueTypeNames.String).Set(material_path)
if z_up:
    # The zenith of the sky is the light's +Y.
    set_only_transform(light, "rotateXYZ", light.AddRotateXYZOp, (90.0, 0.0, 0.0))

material = UsdShade.Material.Define(stage, material_path)


def shader(name, node_id, inputs, parent=material_path):
    s = UsdShade.Shader.Define(stage, parent + "/" + name)
    s.CreateIdAttr(node_id)
    for input_name, value_type, value in inputs:
        socket = s.CreateInput(input_name, value_type)
        if isinstance(value, UsdShade.Output):
            socket.ConnectToSource(value)
        else:
            socket.Set(value, Usd.TimeCode.Default() if isinstance(value, str) else when)
    return s


# The haze comes from the coefficients of the Multiple Scattering sky, the other models have none.
if top.evalParm("haze") and top.parm("skytype").evalAsString() == "multiple_scattering":
    light.GetPrim().CreateAttribute("inputs:cycles:light:haze", Sdf.ValueTypeNames.Float).Set(
        top.evalParm("hazeamount"), when)

T = Sdf.ValueTypeNames
sky = shader("sky", "cycles_sky_texture", [
    ("sky_type", T.String, top.parm("skytype").evalAsString()),
    ("sun_disc", T.Bool, bool(top.evalParm("sundisc"))),
    ("sun_size", T.Float, math.radians(top.evalParm("sunsize"))),
    ("sun_intensity", T.Float, top.evalParm("sunintensity")),
    ("sun_elevation", T.Float, elevation),
    ("sun_rotation", T.Float, rotation),
    ("altitude", T.Float, top.evalParm("altitude")),
    ("air_density", T.Float, top.evalParm("air")),
    ("aerosol_density", T.Float, top.evalParm("aerosol")),
    ("ozone_density", T.Float, top.evalParm("ozone")),
    ("turbidity", T.Float, top.evalParm("turbidity")),
    ("ground_albedo", T.Float, top.evalParm("groundalbedo")),
])
sky_color = sky.CreateOutput("color", T.Color3f)

background = shader("background", "cycles_background_shader", [
    ("strength", T.Float, top.evalParm("strength")),
])
background.CreateInput("color", T.Color3f).ConnectToSource(sky_color)
material.CreateOutput("cycles:surface", T.Token).ConnectToSource(
    background.CreateOutput("background", T.Token))

# A Distant Light shining from the sky's sun, e.g. for light linking or a sharper sun than the
# disc. It adds to the sun disc like in Blender: turn Sun Disc off for a single sun.
if top.evalParm("sunlight"):
    sun = UsdLux.DistantLight.Define(stage, top.evalParm("sunlightpath"))
    sun.CreateIntensityAttr().Set(top.evalParm("sunlightintensity"), when)
    sun.CreateColorAttr().Set(tuple(top.evalParmTuple("sunlightcolor")), when)
    sun.CreateAngleAttr().Set(top.evalParm("sunsize"), when)
    xform = UsdGeom.Xformable(sun.GetPrim())
    xform.ClearXformOpOrder()
    set_only_transform(xform, "rotateXYZ", xform.AddRotateXYZOp,
                       top.hdaModule().sun_light_rotation(*top.hdaModule().sun_compass(top), z_up))

# Fog in a box around the scene, not as the world volume: Cycles fully absorbs the sky and sun
# (infinitely far) in a world volume, they light the fog through the box's sides.
if top.evalParm("fog"):
    fog_path = top.evalParm("fogpath")
    fog_material = UsdShade.Material.Define(stage, fog_path + "_material")
    density = top.evalParm("fogdensity")
    # An animated falloff can be 0 (off) at this frame only.
    falloff = top.evalParm("fogfalloff") or (1e9 if used("fogfalloff") else 0.0)
    noise_amount = top.evalParm("fognoise")

    def node(name, node_id, inputs, output, output_type=T.Float):
        return shader(name, node_id, inputs, parent=fog_path + "_material").CreateOutput(
            output, output_type)

    def math_node(name, math_type, *values):
        return node(name, "cycles_math", [("math_type", T.String, math_type)] + [
            ("value%d" % (i + 1), T.Float, value) for i, value in enumerate(values)], "value")

    # World space: moving the box does not move the fog.
    if falloff > 0 or used("fognoise"):
        position = node("position", "cycles_geometry", [], "position", T.Point3f)
    if falloff > 0:
        # density * exp(-max(height above the ground, 0) / falloff)
        height = node("height", "cycles_separate_xyz", [("vector", T.Vector3f, position)],
                      "z" if z_up else "y")
        exponent = math_node("exponent", "multiply_add", height, -1.0 / falloff,
                             top.evalParm("fogground") / falloff)
        below = math_node("below_ground", "minimum", exponent, 0.0)
        density = math_node("height_density", "multiply",
                            math_node("falloff", "exponent", below), density)
    if used("fognoise"):
        speed = top.evalParm("fogwindspeed")
        if speed != 0:
            # The offset is linear in time: far apart time samples move the noise at every frame,
            # without a cook per frame. The one at 0 keeps the interpolation precise.
            velocity = top.hdaModule().wind_velocity(
                speed, top.evalParm("fogwinddirection") + top.evalParm("northoffset"), z_up)
            wind = shader("wind", "cycles_vector_math", [
                ("math_type", T.String, "subtract"),
                ("vector1", T.Vector3f, position),
            ], parent=fog_path + "_material")
            offset = wind.CreateInput("vector2", T.Vector3f)
            for frame in (-1000000, 0, 1000000):
                seconds = frame / stage.GetTimeCodesPerSecond()
                offset.Set(tuple(v * seconds for v in velocity), frame)
            position = wind.CreateOutput("vector", T.Vector3f)
        noise = node("noise", "cycles_noise_texture", [
            ("vector", T.Point3f, position),
            ("scale", T.Float, 1.0 / top.evalParm("fognoisesize")),
            ("detail", T.Float, top.evalParm("fognoisedetail")),
        ], "fac")
        # The noise is symmetric around 0.5, mostly within 0.3 to 0.7: a factor around 1 keeps
        # the average density.
        breakup = node("breakup", "cycles_map_range", [
            ("range_type", T.String, "smoothstep"),
            ("value", T.Float, noise),
            ("from_min", T.Float, 0.3),
            ("from_max", T.Float, 0.7),
            ("to_min", T.Float, 1.0 - noise_amount),
            ("to_max", T.Float, 1.0 + noise_amount),
        ], "result")
        density = math_node("noise_density", "multiply", breakup, density)
    fog = shader("fog", "cycles_scatter_volume", [
        ("color", T.Color3f, top.evalParmTuple("fogcolor")),
        ("density", T.Float, density),
        ("anisotropy", T.Float, top.evalParm("foganisotropy")),
    ], parent=fog_path + "_material")
    fog_material.CreateOutput("cycles:volume", T.Token).ConnectToSource(
        fog.CreateOutput("volume", T.Token))
    box = UsdGeom.Cube.Define(stage, fog_path)
    box.CreateSizeAttr().Set(top.evalParm("fogsize"), when)
    set_only_transform(box, "translate", box.AddTranslateOp, tuple(top.evalParmTuple("fogcenter")))
    UsdShade.MaterialBindingAPI.Apply(box.GetPrim()).Bind(fog_material)
"""


def parameters():
    group = hou.ParmTemplateGroup()

    def hide(template, hide_when):
        if hide_when:
            template.setConditional(hou.parmCondType.HideWhen, hide_when)
        return template

    def float_parm(name, label, default, low, high, help, strict_low=False, strict_high=False,
                   hide_when=None, **kwargs):
        return hide(hou.FloatParmTemplate(name, label, 1, default_value=(default,), min=low,
                                          max=high, min_is_strict=strict_low,
                                          max_is_strict=strict_high, help=help, **kwargs),
                    hide_when)

    group.append(hou.StringParmTemplate(
        "lightpath", "Light Path", 1, default_value=("/lights/$OS",),
        string_type=hou.stringParmType.Regular,
        help="Dome light the sky is the world of."))
    group.append(hou.StringParmTemplate(
        "materialpath", "Material Path", 1, default_value=("/materials/$OS",),
        help="World material with the Sky Texture (and the fog)."))

    sky = hou.FolderParmTemplate("sky_folder", "Sky", folder_type=hou.folderType.Tabs)
    sky.addParmTemplate(hou.MenuParmTemplate(
        "skytype", "Sky Type",
        ("multiple_scattering", "single_scattering", "hosek_wilkie", "preetham"),
        ("Multiple Scattering", "Single Scattering", "Hosek / Wilkie", "Preetham"),
        default_value=0,
        help="Sky model, like Blender's Sky Texture. Multiple and Single Scattering are "
             "physically based (Nishita) and have a sun disc; Hosek / Wilkie and Preetham are "
             "analytic models without one.",
        store_default_value_as_string=True))
    sky.addParmTemplate(float_parm(
        "strength", "Strength", 1.0, 0, 10, "Strength of the world background (Background "
        "node). Physical skies are bright: lower it or the exposure for a darker image.",
        strict_low=True))
    physical = "{ skytype != multiple_scattering skytype != single_scattering }"
    analytic = "{ skytype == multiple_scattering } { skytype == single_scattering }"
    sky.addParmTemplate(float_parm(
        "altitude", "Altitude", 100.0, 0, 60000, "Height of the camera above sea level, in "
        "meters.", strict_low=True, disable_when=physical))
    sky.addParmTemplate(float_parm(
        "air", "Air", 1.0, 0, 10, "Density of air molecules (blue sky).", strict_low=True,
        disable_when=physical))
    sky.addParmTemplate(float_parm(
        "aerosol", "Aerosol", 1.0, 0, 10, "Density of dust, water droplets and pollutants "
        "(haze).", strict_low=True, disable_when=physical))
    sky.addParmTemplate(float_parm(
        "ozone", "Ozone", 1.0, 0, 10, "Density of ozone (sky color at sunset).",
        strict_low=True, disable_when=physical))
    sky.addParmTemplate(float_parm(
        "turbidity", "Turbidity", 2.2, 1, 10, "Atmospheric turbidity (haze) of the analytic "
        "models.", strict_low=True, disable_when=analytic))
    sky.addParmTemplate(float_parm(
        "groundalbedo", "Ground Albedo", 0.3, 0, 1, "Ground color reflected into the sky by "
        "the Hosek / Wilkie model.", strict_low=True, strict_high=True,
        disable_when="{ skytype != hosek_wilkie }"))
    group.append(sky)

    sun = hou.FolderParmTemplate("sun_folder", "Sun", folder_type=hou.folderType.Tabs)
    sun.addParmTemplate(hou.ToggleParmTemplate(
        "sundisc", "Sun Disc", default_value=True, disable_when=physical,
        help="Include the sun in the sky. It lights the scene (sampled directly by Cycles)."))
    sun.addParmTemplate(float_parm(
        "sunsize", "Sun Size", 0.545, 0, 90, "Angular diameter of the sun disc and the "
        "Distant Light, in degrees.", strict_low=True,
        disable_when="{ sunlight == 0 sundisc == 0 } { sunlight == 0 "
                     "skytype != multiple_scattering skytype != single_scattering }"))
    sun.addParmTemplate(float_parm(
        "sunintensity", "Sun Intensity", 1.0, 0, 10, "Strength of the sun disc.",
        strict_low=True, disable_when="{ sundisc == 0 } " + physical))
    sun.addParmTemplate(hou.MenuParmTemplate(
        "sunmode", "Sun Position", ("angles", "location"), ("Elevation and Azimuth",
                                                             "Location and Time"),
        default_value=0, store_default_value_as_string=True,
        help="Place the sun by angles, or by geographic location, date and time."))
    angles = "{ sunmode != angles }"
    location = "{ sunmode != location }"
    sun.addParmTemplate(float_parm(
        "elevation", "Elevation", 15.0, -90, 90, "Sun angle above the horizon, in degrees.",
        strict_low=True, strict_high=True, hide_when=angles))
    sun.addParmTemplate(float_parm(
        "azimuth", "Azimuth", 135.0, 0, 360, "Compass direction of the sun in degrees, "
        "clockwise from north (-Z) to east (+X), south (+Z) and west (-X).", hide_when=angles))
    sun.addParmTemplate(float_parm(
        "latitude", "Latitude", 48.8566, -90, 90, "Degrees north of the equator (negative "
        "south).", strict_low=True, strict_high=True, hide_when=location))
    sun.addParmTemplate(float_parm(
        "longitude", "Longitude", 2.3522, -180, 180, "Degrees east of Greenwich (negative "
        "west).", strict_low=True, strict_high=True, hide_when=location))
    sun.addParmTemplate(hide(hou.IntParmTemplate(
        "date", "Date (Y M D)", 3, default_value=(2026, 6, 21), min=1, max=2100,
        help="Year, month and day."), location))
    sun.addParmTemplate(float_parm(
        "time", "Local Time", 12.0, 0, 24, "Local clock time in hours (13.5 = 1:30 pm).",
        strict_low=True, strict_high=True, hide_when=location))
    sun.addParmTemplate(float_parm(
        "utcoffset", "UTC Offset", 2.0, -12, 14, "Time zone of the local time in hours, "
        "daylight saving time included (Paris in summer: 2).", strict_low=True,
        strict_high=True, hide_when=location))
    sun.addParmTemplate(float_parm(
        "northoffset", "North Offset", 0.0, -180, 180, "Rotates the compass around +Y, in "
        "degrees: 0 has north on -Z."))
    sun.addParmTemplate(hou.ToggleParmTemplate(
        "sunlight", "Distant Light", default_value=False,
        help="Also author a Distant Light shining from the sun's direction, with the Sun Size "
             "as its angle. It follows the sun position parameters. It adds to the Sun Disc: "
             "turn Sun Disc off for a single sun."))
    no_light = "{ sunlight == 0 }"
    sun.addParmTemplate(hou.StringParmTemplate(
        "sunlightpath", "Light Path", 1, default_value=("/lights/${OS}_sun",),
        disable_when=no_light, help="Distant light primitive."))
    sun.addParmTemplate(float_parm(
        "sunlightintensity", "Intensity", 1.0, 0, 10, "Intensity of the distant light.",
        strict_low=True, disable_when=no_light))
    sun.addParmTemplate(hou.FloatParmTemplate(
        "sunlightcolor", "Color", 3, default_value=(1, 1, 1), min=0, max=1,
        look=hou.parmLook.ColorSquare, naming_scheme=hou.parmNamingScheme.RGBA,
        disable_when=no_light, help="Color of the distant light."))
    group.append(sun)

    haze = hou.FolderParmTemplate("haze_folder", "Haze", folder_type=hou.folderType.Tabs)
    no_haze = "{ skytype != multiple_scattering }"
    haze.addParmTemplate(hou.ToggleParmTemplate(
        "haze", "Distance Haze", default_value=False, disable_when=no_haze,
        help="Fades far objects into the color of the sky at the horizon, by the air of the sky "
             "(Air, Aerosol, Altitude and the sun position). It adds no noise and almost no render "
             "time. Only with the Multiple Scattering sky."))
    haze.addParmTemplate(float_parm(
        "hazeamount", "Amount", 1.0, 0, 20, "Density of the haze. 1 is the real air of the sky: "
        "clear air shows after some kilometers, a scene of a few hundred meters looks the same. "
        "Raise it (5 to 50) for a visible effect in smaller scenes. World height 0 is at the "
        "sky's Altitude, higher up the haze is thinner.", strict_low=True,
        disable_when="{ haze == 0 } " + no_haze))
    group.append(haze)

    fog = hou.FolderParmTemplate("fog_folder", "Fog", folder_type=hou.folderType.Tabs)
    fog.addParmTemplate(hou.ToggleParmTemplate(
        "fog", "Fog", default_value=False,
        help="Fill a box around the scene with a homogeneous scattering volume, lit by the sky "
             "and sun through its sides. Keep the camera and scene inside it. (A world material "
             "volume would block the sky and sun completely: Cycles treats them as infinitely "
             "far away.)"))
    fog.addParmTemplate(hou.StringParmTemplate(
        "fogpath", "Fog Path", 1, default_value=("/fog/$OS",), disable_when="{ fog == 0 }",
        help="Fog box primitive (its material is <path>_material)."))
    fog.addParmTemplate(float_parm(
        "fogsize", "Size", 1000.0, 1, 10000, "Edge length of the fog box, in scene units.",
        strict_low=True, disable_when="{ fog == 0 }"))
    fog.addParmTemplate(hou.FloatParmTemplate(
        "fogcenter", "Center", 3, default_value=(0, 0, 0), disable_when="{ fog == 0 }",
        help="Center of the fog box."))
    fog.addParmTemplate(hou.FloatParmTemplate(
        "fogcolor", "Color", 3, default_value=(0.8, 0.8, 0.8), min=0, max=1,
        look=hou.parmLook.ColorSquare, naming_scheme=hou.parmNamingScheme.RGBA,
        disable_when="{ fog == 0 }"))
    fog.addParmTemplate(float_parm(
        "fogdensity", "Density", 0.002, 0, 1, "Volume density per scene unit.", strict_low=True,
        disable_when="{ fog == 0 }"))
    fog.addParmTemplate(float_parm(
        "foganisotropy", "Anisotropy", 0.0, -1, 1, "Scattering direction: negative back, "
        "positive forward.", strict_low=True, strict_high=True, disable_when="{ fog == 0 }"))
    fog.addParmTemplate(float_parm(
        "fogfalloff", "Height Falloff", 0.0, 0, 200, "Thins the fog out with height: full "
        "density up to the Ground Height, 37 % one Height Falloff above it, 5 % three above it. "
        "0 is off (the same density everywhere).", strict_low=True, disable_when="{ fog == 0 }"))
    fog.addParmTemplate(float_parm(
        "fogground", "Ground Height", 0.0, -100, 100, "World height where the Height Falloff "
        "starts.", disable_when="{ fog == 0 } { fogfalloff == 0 }"))
    no_noise = "{ fog == 0 } { fognoise == 0 }"
    fog.addParmTemplate(float_parm(
        "fognoise", "Noise Amount", 0.0, 0, 1, "Breaks the fog up into patches: 0 is even fog, 1 "
        "has clear gaps and patches of twice the Density. The average density stays about the "
        "same.", strict_low=True, strict_high=True, disable_when="{ fog == 0 }"))
    fog.addParmTemplate(float_parm(
        "fognoisesize", "Noise Size", 50.0, 0.001, 500, "Size of the patches, in scene units.",
        strict_low=True, disable_when=no_noise))
    fog.addParmTemplate(float_parm(
        "fognoisedetail", "Noise Detail", 2.0, 0, 15, "Layers of finer noise in the patches. "
        "More is slower.", strict_low=True, strict_high=True, disable_when=no_noise))
    fog.addParmTemplate(float_parm(
        "fogwindspeed", "Wind Speed", 0.0, 0, 50, "Moves the noise over time, in scene units per "
        "second. Do not animate it: the noise would jump.", strict_low=True,
        disable_when=no_noise))
    fog.addParmTemplate(float_parm(
        "fogwinddirection", "Wind Direction", 90.0, 0, 360, "Compass direction the wind blows "
        "toward in degrees, like Azimuth: 0 north, 90 east.",
        disable_when=no_noise + " { fogwindspeed == 0 }"))
    group.append(fog)
    return group


def check_sun_position():
    """Known solar positions (NOAA calculator)."""
    module = {}
    exec(SUN_POSITION, module)
    # Paris, 2026-06-21 14:00 CEST: solar noon is ~13:52, elevation ~64.7 degrees, south.
    elevation, azimuth = module["sun_position"](48.8566, 2.3522, 2.0, 2026, 6, 21, 14.0)
    if abs(elevation - 64.7) > 0.5 or abs(azimuth - 185.0) > 5.0:
        raise RuntimeError("Paris noon sun at %.2f / %.2f" % (elevation, azimuth))
    # Equator at an equinox, 06:00 local solar time: sun rising in the east.
    elevation, azimuth = module["sun_position"](0.0, 0.0, 0.0, 2026, 3, 20, 6.12)
    if abs(elevation) > 1.5 or abs(azimuth - 90.0) > 2.0:
        raise RuntimeError("Equinox sunrise at %.2f / %.2f" % (elevation, azimuth))


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hda-install-dir", required=True, help="Directory to write the HDA to")
    args = parser.parse_args()

    check_sun_position()

    os.makedirs(args.hda_install_dir, exist_ok=True)
    hda_path = os.path.join(args.hda_install_dir, "cycles-sky.hda")

    # Start from scratch, also when an earlier install of the node is loaded.
    lop_type = hou.lopNodeTypeCategory().nodeTypes().get(NODE_TYPE)
    if lop_type:
        for definition in lop_type.allInstalledDefinitions():
            hou.hda.uninstallFile(definition.libraryFilePath(), change_oplibraries_file=False)
    if os.path.exists(hda_path):
        os.remove(hda_path)

    stage = hou.node("/stage")
    subnet = stage.createNode("subnet", NODE_TYPE)
    script = subnet.createNode("pythonscript", "sun_and_sky")
    script.parm("python").set(AUTHOR_SCRIPT)
    script.setInput(0, subnet.indirectInputs()[0])
    outputs = [c for c in subnet.children() if c.type().name() == "output"]
    output = outputs[0] if outputs else subnet.createNode("output", "output0")
    output.setInput(0, script)

    hda_node = subnet.createDigitalAsset(
        name=NODE_TYPE, hda_file_name=hda_path, description=LABEL,
        min_num_inputs=0, max_num_inputs=1, ignore_external_references=True)
    definition = hda_node.type().definition()
    definition.setParmTemplateGroup(parameters())
    definition.setIcon("$CYCLES_ICON")
    definition.addSection("Tools.shelf", TOOL_XML)
    definition.addSection("PythonModule", SUN_POSITION)
    definition.setExtraFileOption("PythonModule/IsPython", True)
    definition.setExtraFileOption("UnlockOnCreate", False)
    node_help.add_help(definition, lambda: node_help.hda_wiki(
        definition, LABEL, "lop", "A Blender-like sky world: dome light with a Sky Texture.",
        ["Authors a dome light whose Cycles world material is a Sky Texture through a Background "
         "shader, like a Blender world with a sky: the sky's sun disc lights the scene, and Cycles "
         "samples the sun directly. The sun is placed by elevation and azimuth, or by a location, "
         "date and time (NOAA solar position, like Blender's Sun Position add-on). An optional fog "
         "box adds fog, and distance haze fades far objects into the sky.", "",
         "Houdini is Y-up: the sky's zenith is the light's +Y, north is -Z and east is +X (North "
         "Offset rotates the compass around +Y). A stage with Z up has the zenith at +Z, north at "
         "+Y and east at +X.", "",
         "See %s." % node_help.manual_link("World and environment shaders", "world.md")]), log)
    definition.save(hda_path)

    # Check the authored light, material, sun angles and fog.
    from pxr import Gf, UsdGeom, UsdShade
    hou.hda.installFile(hda_path, change_oplibraries_file=False)
    test = stage.createNode(NODE_TYPE)
    test.parm("elevation").set(30.0)
    test.parm("azimuth").set(90.0)
    test.parm("fog").set(True)
    usd = test.stage()
    light = usd.GetPrimAtPath("/lights/%s" % test.name())
    if not light or light.GetTypeName() != "DomeLight":
        raise RuntimeError("Dome light not created")
    material_path = "/materials/%s" % test.name()
    if light.GetAttribute("inputs:cycles:light:world_material").Get() != material_path:
        raise RuntimeError("World material not set on the dome light")
    sky = usd.GetPrimAtPath(material_path + "/sky")
    if abs(sky.GetAttribute("inputs:sun_elevation").Get() - math.radians(30.0)) > 1e-5:
        raise RuntimeError("Sun elevation not authored in radians")
    if abs(sky.GetAttribute("inputs:sun_rotation").Get()) > 1e-5:
        raise RuntimeError("East azimuth is not sky rotation 0")
    material = usd.GetPrimAtPath(material_path)
    if not material.GetAttribute("outputs:cycles:surface").HasAuthoredConnections():
        raise RuntimeError("outputs:cycles:surface not connected")
    # Haze: nothing is authored when it is off or the sky has no coefficients for it.
    haze_name = "inputs:cycles:light:haze"
    if light.HasAttribute(haze_name):
        raise RuntimeError("Haze authored while it is off")
    test.parm("haze").set(True)
    test.parm("hazeamount").set(5.0)
    if test.stage().GetPrimAtPath(light.GetPath()).GetAttribute(haze_name).Get() != 5.0:
        raise RuntimeError("Haze amount not authored on the dome light")
    test.parm("skytype").set("hosek_wilkie")
    if test.stage().GetPrimAtPath(light.GetPath()).HasAttribute(haze_name):
        raise RuntimeError("Haze authored for a Hosek / Wilkie sky")
    test.parm("skytype").set("multiple_scattering")
    test.parm("haze").set(False)
    usd = test.stage()
    fog_box = usd.GetPrimAtPath("/fog/%s" % test.name())
    if not fog_box or fog_box.GetTypeName() != "Cube":
        raise RuntimeError("Fog box not created")
    # Fog without height falloff and noise is one shader with a constant density.
    fog_material = "/fog/%s_material" % test.name()

    def fog_shaders():
        return sorted(p.GetName() for p in test.stage().GetPrimAtPath(fog_material).GetChildren())

    if fog_shaders() != ["fog"]:
        raise RuntimeError("Constant fog has more shaders: %s" % fog_shaders())
    test.parm("fogfalloff").set(20.0)
    test.parm("fogwindspeed").set(5.0)
    if fog_shaders() != ["below_ground", "exponent", "falloff", "fog", "height",
                         "height_density", "position"]:
        raise RuntimeError("Height falloff shaders: %s" % fog_shaders())
    test.parm("fognoise").set(1.0)
    usd = test.stage()
    for prim in usd.GetPrimAtPath(fog_material).GetChildren():
        for shader_input in UsdShade.Shader(prim).GetInputs():
            if not shader_input.GetAttr().HasValue() and not shader_input.HasConnectedSource():
                raise RuntimeError("%s has no value" % shader_input.GetAttr().GetPath())
    # Wind toward the east: 5 units per second along +X, without a cook per frame.
    wind = usd.GetPrimAtPath(fog_material + "/wind").GetAttribute("inputs:vector2")
    moved = wind.Get(1 + 2 * hou.fps()) - wind.Get(1)
    if (moved - Gf.Vec3f(10, 0, 0)).GetLength() > 1e-3:
        raise RuntimeError("Wind moves the noise by %s in two seconds" % moved)
    if test.isTimeDependent():
        raise RuntimeError("Wind makes the node cook on every frame")
    # Animated values are time samples.
    test.parm("fogdensity").setExpression("0.01 * $F")
    hou.setFrame(2)
    density = test.stage().GetPrimAtPath(fog_material + "/height_density").GetAttribute(
        "inputs:value2")
    if density.GetTimeSamples() != [2.0]:
        raise RuntimeError("Animated density is no time sample: %s" % density.GetTimeSamples())
    hou.setFrame(1)
    test.parm("fogdensity").deleteAllKeyframes()
    test.parm("sunlight").set(True)
    sun = test.stage().GetPrimAtPath("/lights/%s_sun" % test.name())
    if not sun or sun.GetTypeName() != "DistantLight":
        raise RuntimeError("Distant light not created")
    # Sun Size is also the angle of the Distant Light.
    test.parm("sundisc").set(False)
    test.updateParmStates()
    if test.parm("sunsize").isDisabled():
        raise RuntimeError("Sun Size is disabled while the Distant Light uses it")
    test.parm("sundisc").set(True)
    to_sun = UsdGeom.Xformable(sun).ComputeLocalToWorldTransform(0).TransformDir(Gf.Vec3d(0, 0, 1))
    # Elevation 30, azimuth 90 (east): toward (cos 30, sin 30, 0).
    if (to_sun - Gf.Vec3d(math.cos(math.radians(30)), 0.5, 0)).GetLength() > 1e-4:
        raise RuntimeError("Distant light not shining from the sun: +Z %s" % to_sun)
    test.parm("sunmode").set(1)
    test.parm("time").set(14.0)
    if test.stage().GetPrimAtPath(material_path + "/sky").GetAttribute(
            "inputs:sun_elevation").Get() < math.radians(60.0):
        raise RuntimeError("Location and Time does not place the Paris noon sun high")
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
