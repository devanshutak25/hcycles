# SPDX-FileCopyrightText: 2026 Devanshu Tak
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Export a .blend file to USD with its materials, light nodes and world as Cycles nodes.

Runs inside Blender, never in Houdini:

    blender --background --factory-startup --disable-autoexec scene.blend --python-exit-code 1
            --python cycles_blend_export.py -- scene.usdc [--collection Name]
            [--frames first last] [--list]

--collection exports the objects of one collection with the Y axis up, without the world. --frames
exports the animation, else the file has the current frame. --list writes no USD file but
scene_list.json with the collections and the frame range.

Blender's own USD exporter writes the scene. The hook below adds a Cycles network to every material
(outputs:cycles:surface, next to the exporter's preview network), the light settings that USD does
not have, and a dome light with the world's network. The file of a whole scene keeps Blender's Z up
axis. blender_nodes.json next to this script names the Cycles node and sockets of each Blender node.
Packed and generated images go to scene_textures. scene_report.txt lists everything that was not
carried over.
"""

import argparse
import json
import math
import os
import re
import sys
import traceback

import bpy
from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, UsdShade, Vt

SDF_TYPES = {
    "boolean": Sdf.ValueTypeNames.Bool, "int": Sdf.ValueTypeNames.Int,
    "uint": Sdf.ValueTypeNames.Int, "float": Sdf.ValueTypeNames.Float,
    "color": Sdf.ValueTypeNames.Color3f, "vector": Sdf.ValueTypeNames.Vector3f,
    "point": Sdf.ValueTypeNames.Point3f, "normal": Sdf.ValueTypeNames.Normal3f,
    "string": Sdf.ValueTypeNames.String, "menu": Sdf.ValueTypeNames.Token,
    "closure": Sdf.ValueTypeNames.Token,
}

# Primvars that the exporter does not write, see add_primvars().
GENERATED = "blender_generated"
ACTIVE_COLOR = "blender_active_color"

# Texture nodes that use the Generated coordinates without a link (the others: UV or position).
GENERATED_TEXTURES = {"brick_texture", "checker_texture", "gabor_texture", "gradient_texture",
                      "magic_texture", "noise_texture", "voronoi_texture", "wave_texture"}

# Samples of ramps and curves, as many as Cycles uses for them in Blender.
TABLE_SIZE = 256


def ramp_values(ramp):
    colors = [ramp.evaluate(i / (TABLE_SIZE - 1)) for i in range(TABLE_SIZE)]
    return (("ramp", Sdf.ValueTypeNames.Color3fArray,
             Vt.Vec3fArray([Gf.Vec3f(*c[:3]) for c in colors])),
            ("ramp_alpha", Sdf.ValueTypeNames.FloatArray, Vt.FloatArray([c[3] for c in colors])),
            ("interpolate", Sdf.ValueTypeNames.Bool, ramp.interpolation != "CONSTANT"))


# Names of the same color spaces in Houdini's OpenColorIO configurations. Others are reported.
COLOR_SPACES = {
    "sRGB": "sRGB", "Linear Rec.709": "lin_rec709_scene", "ACEScg": "lin_ap1_scene",
    "ACES2065-1": "lin_ap0_scene", "Linear Rec.2020": "lin_rec2020_scene",
    "Linear DCI-P3 D65": "lin_p3d65_scene",
}
ALPHA_TYPES = {"STRAIGHT": "unassociated", "PREMUL": "associated",
               "CHANNEL_PACKED": "channel_packed", "NONE": "ignore"}

# Node properties that export_special() reads, or that Cycles does not use.
HANDLED_PROPERTIES = {"attribute_type", "factor_mode", "filepath", "mode", "active_index",
                      "blend_type", "clamp_result", "use_alpha"}

# Outputs whose values are not in the USD file, or are different there.
UNAVAILABLE_OUTPUTS = {
    "ShaderNodeObjectInfo": {"Color", "Alpha", "Object Index", "Random"},
    "ShaderNodeParticleInfo": {"Index", "Random", "Age", "Lifetime", "Location", "Size",
                               "Velocity", "Angular Velocity"},
}

# EEVEE light nodes that inline_shader_nodes() removes: they are black in Cycles in Blender too.
EEVEE_NODES = {"ShaderNodeLightEvaluation", "ShaderNodeLightInfo", "ShaderNodeShadowRaycast"}


def identifier(name):
    """The name that the USD exporter gives to a primvar or prim (allow_unicode off)."""
    name = re.sub(r"[^A-Za-z0-9_]", "_", name)
    return "_" + name if not name or name[0].isdigit() else name


def normalize(name):
    """Key of the outputs in blender_nodes.json."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


class Report:
    def __init__(self):
        self.lines = []
        self.failed = False

    def add(self, line):
        if line not in self.lines:
            self.lines.append(line)

    def write(self, path):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(line + "\n" for line in self.lines or ["Everything was translated."])


class Images:
    """Files of Blender's images. Packed and generated ones are written to a folder of the export.
    Its list of them lets the next export replace these files, and no others."""

    def __init__(self, folder):
        self.folder = folder
        self.files = {}
        self.written = set()
        self.list_path = os.path.join(folder, "exported_files.txt")
        self.previous = set()
        if os.path.isfile(self.list_path):
            with open(self.list_path, encoding="utf-8") as f:
                self.previous = set(f.read().splitlines())

    def write_list(self):
        if self.written:
            with open(self.list_path, "w", encoding="utf-8", newline="\n") as f:
                f.writelines(name + "\n" for name in sorted(self.written | self.previous))

    def new_path(self, image, ext):
        os.makedirs(self.folder, exist_ok=True)
        base = identifier(os.path.splitext(image.name)[0])
        name = base + ext
        count = 0
        # Lower case: Wood.png and wood.png are one file on Windows and macOS.
        while name.lower() in self.written or (
                name.lower() not in self.previous and
                os.path.exists(os.path.join(self.folder, name))):
            count += 1
            name = "%s_%d%s" % (base, count, ext)
        self.written.add(name.lower())
        return os.path.join(self.folder, name)

    def unpack(self, image):
        if image.source == "TILED":
            # One packed file per tile: keep the file names, which the <UDIM> pattern matches.
            folder = self.new_path(image, "")
            os.makedirs(folder, exist_ok=True)
            for packed in image.packed_files:
                with open(os.path.join(folder, bpy.path.basename(packed.filepath)), "wb") as f:
                    f.write(packed.packed_file.data)
            return os.path.join(folder, bpy.path.basename(image.filepath_raw))
        if image.packed_file:
            ext = os.path.splitext(image.filepath_raw)[1] or (".exr" if image.is_float else ".png")
            path = self.new_path(image, ext)
            with open(path, "wb") as f:
                f.write(image.packed_file.data)
            return path
        path = self.new_path(image, ".exr" if image.is_float else ".png")
        image.file_format = "OPEN_EXR" if image.is_float else "PNG"
        image.save(filepath=path, save_copy=True)
        return path

    def path(self, image, image_user):
        if image.source == "SEQUENCE":
            # Not image.filepath_from_user(): the frame of the inlined node is not evaluated.
            frame = bpy.context.scene.frame_current - image_user.frame_start
            duration = max(image_user.frame_duration, 1)
            frame = frame % duration if image_user.use_cyclic else min(max(frame, 0), duration - 1)
            frame += 1 + image_user.frame_offset
            path = bpy.path.abspath(image.filepath_raw, library=image.library)
            folder, name = os.path.split(path)
            return os.path.join(folder, re.sub(
                r"\d+(?=\D*$)", lambda m: str(frame).zfill(len(m.group())), name))
        if len(image.packed_files) or image.source == "GENERATED":
            if image.name_full not in self.files:
                self.files[image.name_full] = self.unpack(image)
            return self.files[image.name_full]
        return bpy.path.abspath(image.filepath_raw, library=image.library)


class Network:
    """Translates the shader nodes of a material, light or world to Cycles nodes below a USD
    material."""

    def __init__(self, exporter, bl_id, usd_material):
        self.exporter = exporter
        self.material = usd_material
        self.stage = usd_material.GetPrim().GetStage()
        self.is_world = isinstance(bl_id, bpy.types.World)
        kind = "World" if self.is_world else "Light" if isinstance(bl_id, bpy.types.Light) else \
            "Material"
        self.label = "%s '%s'" % (kind, bl_id.name)
        self.shaders = {}
        self.samples = {}
        self.ramps = {}
        self.generated = None
        self.tangents = {}
        # Blender's copy of the tree without groups, reroutes, muted nodes, zones and constant
        # nodes. It is only valid while the object that owns it exists.
        inlined = bl_id.inline_shader_nodes()
        tree = inlined.node_tree
        self.output = tree.get_output_node("CYCLES")
        # Lights have no volume.
        self.volume_nodes = self.upstream("Volume") if kind != "Light" else set()

        for node in tree.nodes:
            if node.bl_idname not in ("ShaderNodeOutputMaterial", "ShaderNodeOutputWorld",
                                       "ShaderNodeOutputLight"):
                self.export_node(node)
        for node in tree.nodes:
            if node.name in self.shaders:
                self.export_links(node)
        self.export_outputs()
        self.check_removed(bl_id.node_tree, set())
        if exporter.frames and (self.samples or self.ramps) and exporter.animated_tree(bl_id.node_tree):
            exporter.networks.append((bl_id.original, self.label, self.samples, self.ramps))

    def check_removed(self, tree, done):
        done.add(tree)
        for node in tree.nodes:
            if node.mute or not any(s.is_linked for s in node.outputs):
                continue
            if node.bl_idname in EEVEE_NODES or \
                    "LIGHT" in (getattr(node, "convert_from", ""), getattr(node, "convert_to", "")):
                self.report(node, "not translated, it only works in EEVEE")
            group = getattr(node, "node_tree", None)
            if group and group not in done:
                self.check_removed(group, done)

    def report(self, node, text):
        name = re.sub(r"^\d+_", "", node.name)
        self.exporter.report.add("%s: node '%s' (%s): %s" % (self.label, name, node.bl_label, text))

    def upstream(self, socket_name):
        """Names of the nodes that feed an input of the output node."""
        names = set()
        pending = [self.output.inputs[socket_name]] if self.output else []
        while pending:
            for link in pending.pop().links:
                if link.from_node.name not in names:
                    names.add(link.from_node.name)
                    pending.extend(link.from_node.inputs)
        return names

    def new_shader(self, name, cycles_node):
        path = self.material.GetPath().AppendChild(identifier(name))
        shader = UsdShade.Shader.Define(self.stage, path)
        shader.CreateIdAttr("cycles_" + cycles_node)
        return shader

    def set_socket(self, node, shader, socket, value):
        """Author a Blender value on a Cycles socket, [name, type, menu tokens] of the table."""
        name, socket_type, tokens = socket
        if socket_type == "menu":
            if value not in tokens:
                self.report(node, "%s '%s' is not in Cycles for Houdini" % (name, value))
                return
            value = tokens[value]
        elif socket_type in ("color", "vector", "point", "normal"):
            # Blender has colors with alpha and vectors with 2 components.
            value = Gf.Vec3f(*(*value, 0.0)[:3]) if hasattr(value, "__len__") else Gf.Vec3f(value)
        elif socket_type == "string" and name in ("attribute", "layer_name") and value:
            value = identifier(value)
        shader.CreateInput(name, SDF_TYPES[socket_type]).Set(value)

    def export_node(self, node):
        variants = self.exporter.table.get(node.bl_idname, [])
        entry = next((v for v in variants
                      if all(getattr(node, p) == x for p, x in v["fixed"].items())), None)
        if entry is None:
            self.report(node, "not translated, no Cycles node for it")
            return
        if getattr(node, "attribute_type", "GEOMETRY") != "GEOMETRY":
            self.report(node, "not translated, attributes of the %s are not in the USD file"
                        % node.attribute_type.lower().replace("_", " "))
            return
        shader = self.new_shader(node.name, entry["cycles"])
        self.shaders[node.name] = (shader, entry)

        for prop in node.bl_rna.properties:
            key = prop.identifier
            if key in entry["property"]:
                self.set_socket(node, shader, entry["property"][key], getattr(node, key))
            elif key not in bpy.types.ShaderNode.bl_rna.properties and \
                    key not in entry["fixed"] and key not in HANDLED_PROPERTIES and \
                    prop.type not in ("POINTER", "COLLECTION") and \
                    not getattr(prop, "is_array", False) and getattr(node, key) != prop.default:
                self.report(node, "setting %s is not translated" % prop.name)

        for socket in node.inputs:
            if not socket.enabled or socket.type in ("SHADER", "CUSTOM"):
                continue
            if socket.identifier not in entry["input"]:
                self.report(node, "input %s is not translated" % socket.name)
            elif not socket.hide_value:
                self.set_socket(node, shader, entry["input"][socket.identifier],
                                socket.default_value)

                name, kind, _ = entry["input"][socket.identifier]
                if not socket.is_linked and kind in ("float", "color", "vector", "normal", "point"):
                    self.samples[node.name, socket.identifier] = (
                        shader.GetInput(name).GetAttr().GetPath(), kind)

        self.export_special(node, shader, entry["cycles"])

    def export_special(self, node, shader, cycles_node):
        """What is not a plain property or input in Blender."""
        types = Sdf.ValueTypeNames
        mapping = getattr(node, "texture_mapping", None)
        if mapping and (any(mapping.translation) or any(mapping.rotation) or
                        any(s != 1.0 for s in mapping.scale) or
                        (mapping.mapping_x, mapping.mapping_y, mapping.mapping_z) !=
                        ("X", "Y", "Z")):
            self.report(node, "the old Texture Mapping settings of the node are not translated")

        if cycles_node in ("image_texture", "environment_texture"):
            self.export_image(node, shader)
        elif cycles_node == "rgb_ramp":
            for name, sdf_type, value in ramp_values(node.color_ramp):
                shader.CreateInput(name, sdf_type).Set(value)
            self.ramps[node.name] = shader.GetPrim().GetPath()
        elif cycles_node in ("rgb_curves", "vector_curves", "float_curve"):
            self.export_curves(node.mapping, shader, cycles_node)
        elif cycles_node in ("value", "color"):
            socket_type = "float" if cycles_node == "value" else "color"
            self.set_socket(node, shader, ["value", socket_type, {}],
                            node.outputs[0].default_value)
        elif cycles_node == "normal":
            self.set_socket(node, shader, ["direction", "vector", {}],
                            node.outputs[0].default_value)
        elif cycles_node in ("separate_color", "combine_color"):
            # Not in the table: blender_node_layouts.py skips every "mode" property.
            shader.CreateInput("color_type", types.Token).Set(node.mode.lower())
        elif cycles_node == "vertex_color" and not node.layer_name:
            shader.CreateInput("layer_name", types.String).Set(ACTIVE_COLOR)
        elif cycles_node == "texture_coordinate" and node.object:
            shader.CreateInput("use_transform", types.Bool).Set(True)
            # USD matrices are for row vectors.
            shader.CreateInput("ob_tfm", types.Matrix4d).Set(
                Gf.Matrix4d([list(row) for row in node.object.matrix_world.transposed()]))
        elif cycles_node == "ies_light":
            if node.mode == "EXTERNAL":
                shader.CreateInput("filename", types.String).Set(bpy.path.abspath(node.filepath))
            elif node.ies:
                shader.CreateInput("ies", types.String).Set(node.ies.as_string())
        elif cycles_node == "raycast" and len(node.sample_attribute_items):
            self.report(node, "sampled attributes are not translated")

        for output in node.outputs:
            if output.is_linked and output.name in UNAVAILABLE_OUTPUTS.get(node.bl_idname, ()):
                self.report(node, "output %s has other values than in Blender" % output.name)

    def export_image(self, node, shader):
        image = node.image
        if image is None:
            self.report(node, "has no image")
            return
        if image.source in ("MOVIE", "VIEWER"):
            self.report(node, "image '%s': movies and render results are not translated" %
                        image.name)
            return
        if image.source == "SEQUENCE":
            self.report(node, "image sequence '%s': only the current frame is exported" %
                        image.name)
        path = self.exporter.images.path(image, node.image_user)
        if image.source != "TILED" and not os.path.isfile(path):
            self.report(node, "image file not found: %s" % path)
        space = image.colorspace_settings.name
        if image.colorspace_settings.is_data:
            space = "raw"
        elif space in COLOR_SPACES:
            space = COLOR_SPACES[space]
        else:
            self.report(node, "color space '%s' of image '%s' is not translated, the automatic one "
                        "is used" % (space, image.name))
            space = "auto"
        shader.CreateInput("filename", Sdf.ValueTypeNames.String).Set(path.replace("\\", "/"))
        shader.CreateInput("colorspace", Sdf.ValueTypeNames.String).Set(space)
        shader.CreateInput("alpha_type", Sdf.ValueTypeNames.Token).Set(
            ALPHA_TYPES[image.alpha_mode])

    def export_curves(self, mapping, shader, cycles_node):
        types = Sdf.ValueTypeNames
        mapping.initialize()
        curves = list(mapping.curves)
        min_x = min(c.points[0].location[0] for c in curves)
        max_x = max(c.points[-1].location[0] for c in curves)
        values = []
        for i in range(TABLE_SIZE):
            x = min_x + (max_x - min_x) * i / (TABLE_SIZE - 1)
            if cycles_node == "rgb_curves":
                x = mapping.evaluate(curves[3], x)  # The combined curve comes first.
            values.append([mapping.evaluate(c, x) for c in curves[:3]])
        if cycles_node == "float_curve":
            shader.CreateInput("curve", types.FloatArray).Set(
                Vt.FloatArray([v[0] for v in values]))
        else:
            array = types.Color3fArray if cycles_node == "rgb_curves" else types.Vector3fArray
            shader.CreateInput("curves", array).Set(Vt.Vec3fArray([Gf.Vec3f(*v) for v in values]))
        shader.CreateInput("min_x", types.Float).Set(min_x)
        shader.CreateInput("max_x", types.Float).Set(max_x)
        shader.CreateInput("extrapolate", types.Bool).Set(mapping.extend == "EXTRAPOLATED")

    def generated_source(self, node):
        """Output with Blender's Generated coordinates, or None to leave them to the Cycles node,
        where they are the direction in a world, else the object's coordinates."""
        if self.is_world:
            return None
        if node.name in self.volume_nodes:
            self.report(node, "Generated coordinates of a volume are the object's coordinates")
            return None
        return self.generated_output()

    def generated_output(self):
        if self.generated is None:
            shader = self.new_shader(GENERATED, "attribute")
            shader.CreateInput("attribute", Sdf.ValueTypeNames.String).Set(GENERATED)
            self.generated = shader.CreateOutput("vector", Sdf.ValueTypeNames.Vector3f)
        return self.generated

    def radial_tangent(self, axis):
        """Output with Blender's radial tangent around an axis, its default one around Z included.
        Cycles makes it from the Generated coordinates too."""
        if axis not in self.tangents:
            types = Sdf.ValueTypeNames

            def node(name, cycles_node, output, output_type, **inputs):
                shader = self.new_shader("radial_tangent_%s_%s" % (axis.lower(), name), cycles_node)
                for key, value in inputs.items():
                    if isinstance(value, UsdShade.Output):
                        shader.CreateInput(key, value.GetTypeName()).ConnectToSource(value)
                    else:
                        shader.CreateInput(key, types.Token if isinstance(value, str) else
                                           types.Float).Set(value)
                return shader.CreateOutput(output, output_type)

            def vector_math(name, operation, **inputs):
                return node(name, "vector_math", "vector", types.Vector3f, math_type=operation,
                            **inputs)

            split = UsdShade.Shader(node("split", "separate_xyz", "x", types.Float,
                                         vector=self.generated_output()).GetPrim())
            # The axes u, v around the tangent's axis: the tangent is (-v, u) from the center.
            u, v = {"X": "yz", "Y": "xz", "Z": "xy"}[axis]
            around = node("around", "combine_xyz", "vector", types.Vector3f, **{
                u: node("u", "math", "value", types.Float, math_type="subtract", value1=0.5,
                        value2=split.CreateOutput(v, types.Float)),
                v: node("v", "math", "value", types.Float, math_type="subtract",
                        value1=split.CreateOutput(u, types.Float), value2=0.5)})
            world = node("world", "vector_transform", "vector", types.Vector3f, vector=around,
                         transform_type="normal", convert_from="object", convert_to="world")
            normal = node("normal", "geometry", "normal", types.Normal3f)
            side = vector_math("side", "cross_product", vector1=world, vector2=normal)
            unit = vector_math("unit", "normalize", vector1=side)
            self.tangents[axis] = vector_math("tangent", "cross_product", vector1=normal,
                                              vector2=unit)
        return self.tangents[axis]

    def source(self, link):
        """USD output of a link's Cycles node, or None if the node was not translated."""
        if link.from_node.name not in self.shaders:
            return None
        shader, entry = self.shaders[link.from_node.name]
        if entry["cycles"] == "texture_coordinate" and link.from_socket.name == "Generated":
            source = self.generated_source(link.from_node)
            if source:
                return source
        if entry["cycles"] == "tangent" and link.from_node.direction_type == "RADIAL":
            return self.radial_tangent(link.from_node.axis)
        if entry["cycles"] == "geometry" and link.from_socket.name == "Tangent":
            return self.radial_tangent("Z")
        outputs = entry["outputs"]
        found = outputs.get(normalize(link.from_socket.name)) or \
            outputs.get(normalize(link.from_socket.identifier))
        if found is None and len({name for name, _ in outputs.values()}) == 1:
            found = next(iter(outputs.values()))
        if found is None:
            self.report(link.from_node, "output %s is not translated" % link.from_socket.name)
            return None
        return shader.CreateOutput(found[0], SDF_TYPES[found[1]])

    def export_links(self, node):
        shader, entry = self.shaders[node.name]
        for socket in node.inputs:
            if socket.identifier not in entry["input"]:
                continue
            source = None
            if socket.links:
                source = self.source(socket.links[0])
            elif socket.name == "Vector" and entry["cycles"] in GENERATED_TEXTURES:
                source = self.generated_source(node)
            elif socket.name == "Tangent" and any(
                    s.name in ("Anisotropic", "Anisotropy") and (s.links or s.default_value)
                    for s in node.inputs):
                source = self.radial_tangent("Z")
            if source:
                name, socket_type = entry["input"][socket.identifier][:2]
                shader.CreateInput(name, SDF_TYPES[socket_type]).ConnectToSource(source)

    def export_outputs(self):
        linked = False
        for name in ("Surface", "Volume", "Displacement"):
            socket = self.output.inputs.get(name) if self.output else None
            if not socket or not socket.links:
                continue
            linked = linked or name != "Displacement"
            source = self.source(socket.links[0])
            if source:
                self.material.CreateOutput("cycles:" + name.lower(),
                                           Sdf.ValueTypeNames.Token).ConnectToSource(source)
        if not linked:
            # Black in Blender, a default surface in Houdini.
            shader = self.new_shader("no_surface", "emission")
            shader.CreateInput("strength", Sdf.ValueTypeNames.Float).Set(0.0)
            self.material.CreateOutput("cycles:surface", Sdf.ValueTypeNames.Token).ConnectToSource(
                shader.CreateOutput("emission", Sdf.ValueTypeNames.Token))


class Exporter:
    def __init__(self, path, collection, frames):
        self.frames = frames
        self.networks = []
        self.cameras = []
        self.lights = []
        self.collection = collection
        self.report = Report()
        self.images = Images(os.path.splitext(path)[0] + "_textures")
        folder = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(folder, "blender_nodes.json"), encoding="utf-8") as f:
            self.table = json.load(f)

    def set_config(self, usd_material, name, sdf_type, value):
        usd_material.GetPrim().CreateAttribute("config:cycles:" + name, sdf_type).Set(value)

    def volume_settings(self, usd_material, settings):
        for name in ("sampling", "interpolation"):
            self.set_config(usd_material, "volume_%s_method" % name, Sdf.ValueTypeNames.Token,
                            getattr(settings, "volume_" + name).lower())

    def is_animated(self, bl_id):
        data = bl_id.animation_data if bl_id else None
        return bool(data and (data.action or data.drivers or data.nla_tracks))

    def animated_tree(self, tree):
        return tree and (self.is_animated(tree) or any(
            self.animated_tree(getattr(node, "node_tree", None)) for node in tree.nodes))

    def check_animation(self, label, bl_id):
        if self.frames and (self.is_animated(bl_id) or self.animated_tree(bl_id.node_tree)):
            self.report.add("%s: numeric inputs and color ramps are sampled, other node and Cycles "
                            "settings use the current frame" % label)

    def sample_value(self, attr, value, frame):
        # Keep constants as defaults. Anchor the frame before the first change to preserve holds.
        if attr.GetNumTimeSamples() == 0:
            if value == attr.Get():
                return
            if frame > self.frames[0]:
                attr.Set(attr.Get(), frame - 1)
        attr.Set(value, frame)

    def sample_animation(self, path, scene):
        # Changing frames inside the USD hook would invalidate its render depsgraph. Only keep
        # original IDs and USD paths across the export, never evaluated objects or inlined nodes.
        if not self.networks and not self.cameras and not self.lights:
            return
        stage = Usd.Stage.Open(path)
        current, subframe = scene.frame_current, scene.frame_subframe
        try:
            for frame in range(self.frames[0], self.frames[1] + 1):
                scene.frame_set(frame)
                for obj, camera_path in self.cameras:
                    self.camera_values(stage.GetPrimAtPath(camera_path), obj, scene, frame)
                for light, light_path in self.lights:
                    self.light_shape(stage.GetPrimAtPath(light_path), light, frame)
                for owner, label, sockets, ramps in self.networks:
                    inlined = owner.inline_shader_nodes()
                    for name, shader_path in ramps.items():
                        node = inlined.node_tree.nodes.get(name)
                        if not node or not hasattr(node, "color_ramp"):
                            self.report.add("%s: animated ramp '%s' was not found" % (label, name))
                            continue
                        shader = UsdShade.Shader.Get(stage, shader_path)
                        for key, _, value in ramp_values(node.color_ramp):
                            self.sample_value(shader.GetInput(key).GetAttr(), value, frame)
                    inputs = {(node.name, socket.identifier): socket
                              for node in inlined.node_tree.nodes for socket in node.inputs}
                    for key, (attr_path, kind) in sockets.items():
                        socket = inputs.get(key)
                        if not socket or socket.is_linked:
                            self.report.add("%s: changes to shader connections are not exported"
                                            % label)
                            continue
                        attr = stage.GetAttributeAtPath(attr_path)
                        if attr.HasAuthoredConnections():
                            continue
                        value = socket.default_value
                        if kind != "float":
                            value = Gf.Vec3f(*(*value, 0.0)[:3])
                        self.sample_value(attr, value, frame)
            stage.GetRootLayer().Save()
        finally:
            scene.frame_set(current, subframe=subframe)

    def export_material(self, bl_material, usd_material):
        types = Sdf.ValueTypeNames
        Network(self, bl_material, usd_material)
        self.check_animation("Material '%s'" % bl_material.name, bl_material)
        settings = bl_material.cycles
        displacement = {"BUMP": "bump", "DISPLACEMENT": "true", "BOTH": "both"}
        for name, sdf_type, value in (
                ("pass_id", types.Int, bl_material.pass_index),
                ("displacement_method", types.Token, displacement[bl_material.displacement_method]),
                ("emission_sampling_method", types.Token, settings.emission_sampling.lower()),
                ("use_transparent_shadow", types.Bool, bl_material.use_transparent_shadow),
                ("use_bump_map_correction", types.Bool, settings.use_bump_map_correction),
                ("volume_step_rate", types.Float, settings.volume_step_rate)):
            self.set_config(usd_material, name, sdf_type, value)
        self.volume_settings(usd_material, settings)

    def export_world(self, stage, world):
        types = Sdf.ValueTypeNames
        root = stage.GetDefaultPrim().GetPath()
        light = UsdLux.DomeLight.Define(stage, root.AppendChild("world"))
        if world is None:
            light.CreateIntensityAttr(0.0)  # Blender's background is black then.
            return
        material = UsdShade.Material.Define(stage, root.AppendChild("world_material"))
        Network(self, world, material)
        self.check_animation("World '%s'" % world.name, world)
        self.volume_settings(material, world.cycles)
        # Latlong images and skies have their zenith at the light's +Y and their center at its +Z,
        # in Blender at the world's +Z and +X.
        # shortcut: the tilt of 1e-5 keeps the delegate's OrientWorldTextures() from losing the turn
        # around Z in the gimbal lock of the exact rotation, drop it when that is fixed.
        light.AddTransformOp().Set(
            Gf.Matrix4d(0, 1, 1e-5, 0, 0, -1e-5, 1, 0, 1, 0, 0, 0, 0, 0, 0, 1))
        settings, visible = world.cycles, world.cycles_visibility
        resolution = settings.sample_map_resolution if settings.sampling_method == "MANUAL" else 0
        for name, sdf_type, value in (
                ("world_material", types.String, str(material.GetPath())),
                ("use_mis", types.Bool, settings.sampling_method != "NONE"),
                ("map_resolution", types.Int, resolution),
                ("max_bounces", types.Int, settings.max_bounces),
                ("lightgroup", types.String, world.lightgroup),
                ("visible_camera", types.Bool, visible.camera),
                ("visible_diffuse", types.Bool, visible.diffuse),
                ("visible_glossy", types.Bool, visible.glossy),
                ("visible_transmission", types.Bool, visible.transmission),
                ("visible_volume_scatter", types.Bool, visible.scatter)):
            light.GetPrim().CreateAttribute("inputs:cycles:light:" + name, sdf_type).Set(value)

    def is_plain(self, tree):
        """Whether the nodes of a light are the default ones, a white Emission of strength 1."""
        output = tree.get_output_node("CYCLES")
        links = output.inputs["Surface"].links if output else ()
        if not links or links[0].from_node.bl_idname != "ShaderNodeEmission":
            return False
        color, strength = links[0].from_node.inputs[:2]
        return not color.is_linked and not strength.is_linked and \
            tuple(color.default_value)[:3] == (1.0, 1.0, 1.0) and strength.default_value == 1.0

    def light_shape(self, prim, light, frame=None):
        def write(attr, value):
            if frame is None:
                attr.Clear()  # Remove native animation in Blender's units.
                attr.Set(value)
            else:
                self.sample_value(attr, value, frame)

        if light.type == "SPOT":
            # Blender blends in cosine space, USD uses a fraction of the cone angle.
            if frame is None:
                prim.CreateAttribute("inputs:cycles:light:spot_cosine", Sdf.ValueTypeNames.Bool).Set(True)
            half_angle = light.spot_size / 2.0
            cosine = math.cos(half_angle)
            inner = math.acos(cosine + (1.0 - cosine) * light.spot_blend)
            softness = 1.0 - inner / half_angle if light.spot_blend and half_angle else 0.0
            write(UsdLux.ShapingAPI.Apply(prim).CreateShapingConeSoftnessAttr(), softness)
        elif light.type == "AREA":
            if frame is None and light.shape == "ELLIPSE":
                radius = UsdLux.DiskLight(prim).GetRadiusAttr()
                radius.Clear()
                radius.Set(0.5)
                UsdGeom.Xformable(prim).AddScaleOp(opSuffix="ellipse")
            scale = prim.GetAttribute("xformOp:scale:ellipse")
            if scale:
                write(scale, Gf.Vec3f(light.size, light.size_y, 1.0))
            write(prim.CreateAttribute("inputs:cycles:light:spread", Sdf.ValueTypeNames.Float),
                  math.degrees(light.spread))

    def export_light(self, stage, prim, obj, frame):
        """What Blender's exporter leaves out or writes for other renderers."""
        types = Sdf.ValueTypeNames
        light, label = obj.data, "Light '%s'" % obj.name
        if self.frames and (self.is_animated(light) or self.animated_tree(light.node_tree)):
            self.report.add("%s: Cycles settings and light type use the current frame" % label)
        api = UsdLux.LightAPI(prim)
        if light.type == "SUN":
            # The exporter writes a quarter of the strength and half of the angle: scale them, which
            # keeps their animation.
            for attr, value, factor in ((api.GetIntensityAttr(), light.energy, 4.0),
                                        (UsdLux.DistantLight(prim).GetAngleAttr(),
                                         math.degrees(light.angle), 2.0)):
                exported = attr.Get(frame)
                if exported:
                    factor = value / exported  # Also right if the exporter changes.
                samples = attr.GetTimeSamples()
                for time, sample in [(t, attr.Get(t)) for t in samples] or \
                        [(Usd.TimeCode.Default(), exported or 0.0)]:
                    attr.Set(sample * factor, time)
        elif light.type in ("SPOT", "AREA"):
            self.light_shape(prim, light)
            if self.frames and self.is_animated(light):
                self.lights.append((light.original, prim.GetPath()))
        settings = light.cycles
        for name, sdf_type, value in (
                ("max_bounces", types.Int, settings.max_bounces),
                ("use_mis", types.Bool, settings.use_multiple_importance_sampling),
                ("is_portal", types.Bool, light.type == "AREA" and settings.is_portal),
                ("use_soft_falloff", types.Bool, getattr(light, "use_soft_falloff", False)),
                ("lightgroup", types.String, obj.lightgroup),
                ("visible_camera", types.Bool, obj.visible_camera),
                ("visible_diffuse", types.Bool, obj.visible_diffuse),
                ("visible_glossy", types.Bool, obj.visible_glossy),
                ("visible_transmission", types.Bool, obj.visible_transmission),
                ("visible_volume_scatter", types.Bool, obj.visible_volume_scatter)):
            prim.CreateAttribute("inputs:cycles:light:" + name, sdf_type).Set(value)
        if not light.use_shadow:
            UsdLux.ShadowAPI.Apply(prim).CreateShadowEnableAttr(False)
        for collection, links in (
                (obj.light_linking.receiver_collection, api.GetLightLinkCollectionAPI()),
                (obj.light_linking.blocker_collection, api.GetShadowLinkCollectionAPI())):
            if collection:
                self.export_links(collection, links, label)
        if light.use_nodes and light.node_tree and (
                self.animated_tree(light.node_tree) or not self.is_plain(light.node_tree)):
            if light.type == "SPOT":
                self.report.add("%s: its nodes are not exported, they would replace the cone"
                                % label)
                return
            path = stage.GetDefaultPrim().GetPath().AppendChild(
                identifier(prim.GetPath().pathString[1:].replace("/", "_")) + "_nodes")
            material = UsdShade.Material.Define(stage, path)
            Network(self, light, material)
            UsdShade.MaterialBindingAPI.Apply(prim).Bind(material)

    def export_links(self, collection, links, label):
        # An include list restricts the light even if all its members are outside this export.
        states = {}
        for child, entry in zip(collection.children, collection.collection_children):
            for member in child.all_objects:
                states[member.original] = entry.light_linking.link_state
        for member, entry in zip(collection.objects, collection.collection_objects):
            states[member.original] = entry.light_linking.link_state
        if not states:
            return
        # An explicit link on a collection instancer overrides links on its source objects.
        # A more specific USD target would otherwise win over the parent relationship.
        instancers = {path for obj in states if obj.instance_type == "COLLECTION"
                      for path in self.object_paths.get(obj, ())}
        links.CreateIncludeRootAttr().Set("INCLUDE" not in states.values())
        for state, rel in (("INCLUDE", links.CreateIncludesRel()),
                           ("EXCLUDE", links.CreateExcludesRel())):
            paths = []
            for obj, mode in states.items():
                if mode == state:
                    if obj not in self.object_paths:
                        self.report.add("%s: linked object '%s' is outside the export" %
                                        (label, obj.name))
                    else:
                        for path in self.object_paths[obj]:
                            if not instancers or not any(p in instancers
                                                        for p in path.GetPrefixes()[:-1]):
                                paths.append(path)
            rel.SetTargets(sorted(set(paths)))

    def camera_values(self, prim, obj, scene, time=Usd.TimeCode.Default()):
        data = obj.data
        camera = UsdGeom.Camera(prim)
        camera.CreateClippingRangeAttr().Set(Gf.Vec2f(data.clip_start, data.clip_end), time)
        # Millimeters to tenths of a stage unit, as for native perspective cameras.
        meters = UsdGeom.GetStageMetersPerUnit(prim.GetStage())
        camera.CreateFocalLengthAttr().Set(data.lens * 0.01 / meters, time)
        dof = data.dof
        camera.CreateFStopAttr().Set(dof.aperture_fstop if dof.use_dof else 0.0, time)
        distance = dof.focus_distance
        if dof.focus_object:
            matrix = obj.matrix_world.normalized()
            target = dof.focus_object.matrix_world
            if dof.focus_subtarget and dof.focus_object.pose:
                bone = dof.focus_object.pose.bones.get(dof.focus_subtarget)
                if bone:
                    target = target @ bone.matrix
            delta = target.translation - matrix.translation
            distance = abs(delta.dot(matrix.col[2].xyz))
        camera.CreateFocusDistanceAttr().Set(distance, time)
        if data.type == "ORTHO":
            # Blender resolves sensor fit, pixel aspect and shift. USD measures apertures
            # and offsets in tenths of a scene unit.
            corners = data.view_frame(scene=scene)
            for axis, size, offset in (
                    (0, camera.CreateHorizontalApertureAttr(),
                     camera.CreateHorizontalApertureOffsetAttr()),
                    (1, camera.CreateVerticalApertureAttr(),
                     camera.CreateVerticalApertureOffsetAttr())):
                values = [v[axis] for v in corners]
                size.Set(10 * (max(values) - min(values)), time)
                offset.Set(5 * (max(values) + min(values)), time)
        elif data.type == "PANO":
            # The delegate reads panorama sensor widths directly in millimeters.
            render = scene.render
            aspect = (render.resolution_x * render.pixel_aspect_x /
                      (render.resolution_y * render.pixel_aspect_y))
            vertical = data.sensor_fit == "VERTICAL"
            width = data.sensor_height if vertical else data.sensor_width
            if vertical or (data.sensor_fit == "AUTO" and aspect < 1):
                width *= aspect
            camera.CreateHorizontalApertureAttr().Set(width, time)
            camera.CreateVerticalApertureAttr().Set(width / aspect, time)
            prefix = "primvars:cycles:camera:"
            mode = data.panorama_type.lower()
            if mode == "central_cylindrical":
                mode = "panorama_central_cylindrical"
            prim.CreateAttribute(prefix + "panorama_type", Sdf.ValueTypeNames.Token).Set(mode, time)
            for key in ("fisheye_fov", "longitude_min", "longitude_max", "latitude_min",
                        "latitude_max", "central_cylindrical_range_u_min",
                        "central_cylindrical_range_u_max"):
                prim.CreateAttribute(prefix + key, Sdf.ValueTypeNames.Float).Set(
                    math.degrees(getattr(data, key)), time)
            for key in ("fisheye_lens", *("fisheye_polynomial_k%d" % i for i in range(5))):
                prim.CreateAttribute(prefix + key, Sdf.ValueTypeNames.Float).Set(
                    getattr(data, key), time)
            for key in ("central_cylindrical_range_v_min", "central_cylindrical_range_v_max"):
                prim.CreateAttribute(prefix + key, Sdf.ValueTypeNames.Float).Set(
                    getattr(data, key) / max(data.central_cylindrical_radius, 1e-8), time)

    def export_camera(self, prim, obj):
        types, dof = Sdf.ValueTypeNames, obj.data.dof
        if dof.use_dof and self.is_animated(obj.data):
            self.report.add("Camera '%s': the blades, rotation and ratio of the aperture are "
                            "exported for the current frame only" % obj.name)
        if dof.use_dof:
            for name, sdf_type, value in (
                    ("blades", types.Int, dof.aperture_blades),
                    ("blades_rotation", types.Float, math.degrees(dof.aperture_rotation)),
                    ("aperture_ratio", types.Float, dof.aperture_ratio)):
                prim.CreateAttribute("primvars:cycles:camera:" + name, sdf_type).Set(value)

    def uses_generated(self, prim):
        prims = [prim] + [s.GetPrim() for s in
                          UsdShade.MaterialBindingAPI(prim).GetMaterialBindSubsets()]
        materials = [UsdShade.MaterialBindingAPI(p).ComputeBoundMaterial()[0] for p in prims]
        return any(m and m.GetPrim().GetChild(GENERATED) for m in materials)

    def add_primvars(self, stage, depsgraph, prim_map):
        """Primvars for what Blender's shaders find without a name: the active UV map as "st", the
        active color attribute, and the Generated coordinates."""
        layer = stage.GetEditTarget().GetLayer()
        # The map has the instances, whose prim stack leads to the prototypes.
        objects = {spec.path: data[0] for path, data in prim_map.items()
                   if isinstance(data[0], bpy.types.Object)
                   for spec in stage.GetPrimAtPath(path).GetPrimStack()}
        for prim in stage.TraverseAll():  # With the prototypes of instances, in a class prim.
            if not prim.IsA(UsdGeom.Gprim):
                continue
            generated = self.uses_generated(prim)
            if not prim.IsA(UsdGeom.Mesh):
                if generated:
                    self.report.add("%s: Generated coordinates are only exported for meshes"
                                    % prim.GetPath())
                continue
            obj = objects.get(prim.GetPath()) or objects.get(prim.GetPath().GetParentPath())
            if obj is None:
                self.report.add("%s: no Blender object found, its default UV map and Generated "
                                "coordinates are not exported" % prim.GetPath())
                continue
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()

            colors = mesh.color_attributes
            names = [(x.name, "st") for x in mesh.uv_layers if x.active_render]
            if 0 <= colors.render_color_index < len(colors):
                names.append((colors[colors.render_color_index].name, ACTIVE_COLOR))
            for name, alias in names:
                for suffix in ("", ":indices"):
                    source = prim.GetPath().AppendProperty("primvars:" + identifier(name) + suffix)
                    target = prim.GetPath().AppendProperty("primvars:" + alias + suffix)
                    if source != target and layer.GetAttributeAtPath(source):
                        Sdf.CopySpec(layer, source, layer, target)

            if generated:
                points = UsdGeom.Mesh(prim).GetPointsAttr().Get()
                if len(points) == len(mesh.vertices):
                    # Blender's are from before the deformation by modifiers.
                    points = [v.undeformed_co for v in mesh.vertices]
                location, size = mesh.texspace_location, mesh.texspace_size
                UsdGeom.PrimvarsAPI(prim).CreatePrimvar(
                    GENERATED, Sdf.ValueTypeNames.Point3fArray, UsdGeom.Tokens.vertex).Set(
                        Vt.Vec3fArray([Gf.Vec3f(*((p[i] - location[i]) / (2.0 * size[i]) + 0.5
                                                  for i in range(3))) for p in points]))
            evaluated.to_mesh_clear()

    def export_scene(self, context):
        stage, depsgraph = context.get_stage(), context.get_depsgraph()
        prim_map = context.get_prim_map()
        self.object_paths = {}
        for path, data in prim_map.items():
            if isinstance(data[0], bpy.types.Object):
                prim = stage.GetPrimAtPath(path)
                shapes = [p.GetPath() for p in prim.GetChildren() if p.IsA(UsdGeom.Gprim)]
                # The same source object can appear at multiple collection instance paths.
                self.object_paths.setdefault(data[0].original, []).extend(shapes or [prim.GetPath()])
        # Not in the hook's on_material_export(), where inline_shader_nodes() crashes Blender 5.3.1.
        for path, data in prim_map.items():
            if isinstance(data[0], bpy.types.Material):
                self.export_material(data[0], UsdShade.Material.Get(stage, path))
            elif isinstance(data[0], bpy.types.Object):
                # The map has the prim of the transform or of the data.
                prim = stage.GetPrimAtPath(path)
                obj = data[0].evaluated_get(depsgraph)
                if obj.type == "CAMERA" and obj.data.type in ("ORTHO", "PANO"):
                    # Blender 5.3 writes just the transform for these projections.
                    camera = next((UsdGeom.Camera(p) for p in [prim, *prim.GetChildren()]
                                   if p.IsA(UsdGeom.Camera)), None)
                    if not camera:
                        name = identifier(obj.data.name)
                        while prim.GetChild(name):
                            name += "_"
                        camera = UsdGeom.Camera.Define(stage, prim.GetPath().AppendChild(name))
                    camera.CreateProjectionAttr().Set(
                        "orthographic" if obj.data.type == "ORTHO" else "perspective")
                    self.camera_values(camera.GetPrim(), obj, depsgraph.scene)
                    if self.frames and (self.is_animated(obj.data) or obj.data.dof.focus_object):
                        self.cameras.append((obj.original, camera.GetPath()))
                for p in [prim, *prim.GetChildren()]:
                    if obj.type == "LIGHT" and p.HasAPI(UsdLux.LightAPI) and \
                            not p.GetAttribute("inputs:cycles:light:use_mis"):
                        self.export_light(stage, p, obj, depsgraph.scene.frame_current)
                    elif obj.type == "CAMERA" and p.IsA(UsdGeom.Camera):
                        self.export_camera(p, obj)
        if not self.collection:
            self.export_world(stage, depsgraph.scene.world)
        for obj in depsgraph.objects:
            if obj.type == "CAMERA" and obj.data.type not in ("PERSP", "ORTHO", "PANO"):
                self.report.add("Camera '%s': custom cameras are not exported" % obj.name)
        self.add_primvars(stage, depsgraph, prim_map)


exporter = None


def guarded(function):
    """Blender only prints the exceptions of a hook and goes on: remember them."""
    def wrapper(*args):
        try:
            function(*args)
            return True
        except Exception:
            traceback.print_exc()
            exporter.report.add("Error: " + traceback.format_exc().strip().splitlines()[-1])
            exporter.report.failed = True
            return False
    return wrapper


class CyclesExportHook(bpy.types.USDHook):
    bl_idname = "cycles_blend_export"
    bl_label = "Cycles materials and world"

    @staticmethod
    @guarded
    def on_export(context):
        exporter.export_scene(context)


def parse_args():
    parser = argparse.ArgumentParser(prog="cycles_blend_export.py")
    parser.add_argument("path")
    parser.add_argument("--collection", default="")
    parser.add_argument("--frames", nargs=2, type=int)
    parser.add_argument("--list", action="store_true")
    return parser.parse_args(sys.argv[sys.argv.index("--") + 1:])


def write_list(path):
    scene = bpy.context.scene
    with open(os.path.splitext(path)[0] + "_list.json", "w", encoding="utf-8") as f:
        json.dump({"collections": [c.name for c in scene.collection.children_recursive
                                   if c.all_objects],
                   "frames": [scene.frame_start, scene.frame_end]}, f)


def main():
    global exporter
    args = parse_args()
    path = os.path.abspath(args.path)
    if args.list:
        write_list(path)
        return
    scene = bpy.context.scene
    if args.collection and args.collection not in \
            [c.name for c in scene.collection.children_recursive]:
        sys.exit("There is no collection '%s' in the scene" % args.collection)
    if args.frames:
        scene.frame_start, scene.frame_end = args.frames
    exporter = Exporter(path, args.collection, args.frames)
    if bpy.app.autoexec_fail:
        exporter.report.add("Python in the file did not run (%s): scripted drivers keep their last "
                            "value" % bpy.app.autoexec_fail_message)
    space = bpy.data.colorspace.working_space
    if space != "Linear Rec.709":
        exporter.report.add("The working space of the file is '%s': colors are not converted to "
                            "Linear Rec.709" % space)

    bpy.utils.register_class(CyclesExportHook)
    result = bpy.ops.wm.usd_export(
        filepath=path, evaluation_mode="RENDER", use_instancing=True, export_hair=True,
        convert_world_material=False, rename_uvmaps=False, allow_unicode=False,
        export_textures_mode="KEEP", collection=args.collection,
        export_animation=bool(args.frames),
        # Deformed points instead of skeletons, which also have the modifiers after the armature.
        export_armatures=False, export_shapekeys=False,
        # A collection is referenced into a stage of Houdini, which is Y up.
        convert_orientation=bool(args.collection), export_global_forward_selection="NEGATIVE_Z",
        export_global_up_selection="Y")
    bpy.utils.unregister_class(CyclesExportHook)

    if result == {"FINISHED"} and not exporter.report.failed:
        exporter.sample_animation(path, scene)
    report = os.path.splitext(path)[0] + "_report.txt"
    exporter.report.write(report)
    exporter.images.write_list()
    print("Report: " + report)
    if result != {"FINISHED"} or exporter.report.failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
