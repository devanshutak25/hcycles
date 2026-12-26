# SPDX-FileCopyrightText: 2026 Cycles for Houdini authors
# SPDX-FileCopyrightText: 2026 Devanshu Tak
#
# SPDX-License-Identifier: Apache-2.0
#
# Structure from Cycles for Houdini (convert/principled.py), the mapping is the one of this plugin.

"""Houdini's Principled Shader 2.0 to a Cycles Principled BSDF.

The same mapping as UsdToCyclesVexPrincipled in cycles/src/hydra/material.cpp, which explains the
numbers (they were matched to Karma): change both together. The input is a snapshot of the shader's
parameters, see host.py.
"""

import math

from .plan import BLACK, WHITE, Plan, Socket, close

WRAP = {"clamp": "clamp", "streak": "clamp", "decal": "black", "black": "black"}
SPACES = {"linear": "raw", "auto": ""}

# Textures that multiply their parameter: name, input of the BSDF, label
MONO_MAPS = (
    ("rough", "roughness", "Roughness"),
    ("metallic", "metallic", "Metallic"),
    ("ior", "ior", "IOR"),
    ("reflect", "specular_ior_level", "Reflectivity"),
    ("aniso", "anisotropic", "Anisotropy"),
    ("anisodir", "anisotropic_rotation", "Anisotropy Direction"),
    ("coat", "coat_weight", "Coat"),
    ("coatrough", "coat_roughness", "Coat Roughness"),
    ("transparency", "transmission_weight", "Transparency"),
    ("dispersion", "transmission_dispersion_scale", "Dispersion"),
    ("sss", "subsurface_weight", "Subsurface"),
    ("sssdist", "subsurface_scale", "Subsurface Distance"),
    ("sheen", "sheen_weight", "Sheen"),
)
LABELS = {name: label for name, _, label in MONO_MAPS}
LABELS.update(basecolor="Base Color", ssscolor="Subsurface Color", emitcolor="Emission Color",
              opaccolor="Opacity Color", reflecttint="Reflect Tint", sheentint="Sheen Tint")


class Principled:
    def __init__(self, source):
        self.parms = source["parms"]
        self.source = source
        self.plan = Plan(source=source["name"])
        self.read = set()
        self.uv = self.uv_transform()

    def value(self, name, default=0.0):
        self.read.add(name)
        return self.parms.get(name, default)

    def on(self, name, default=0):
        return bool(self.value(name, default))

    # Textures

    def uv_transform(self):
        translate = self.value("uvtrans", (0.0, 0.0))
        rotate = self.value("uvrot")
        scale = self.value("uvscale", (1.0, 1.0))
        if tuple(translate) == (0.0, 0.0) and rotate == 0.0 and tuple(scale) == (1.0, 1.0):
            return None
        coordinates = self.plan.add("texture_coordinate", "texture_coordinate")
        # The Rotation of the Mapping node is shown in degrees.
        mapping = self.plan.add(
            "mapping", "uv_transform", mapping_type="texture",
            vector=Socket(coordinates, "UV", "vector"), location=(*translate, 0.0),
            rotation=(0.0, 0.0, rotate), scale=(*scale, 1.0))
        return Socket(mapping, "vector", "vector")

    def image(self, name, file, space, wrap, is_color, missing=None):
        """The color of a texture, None without a file."""
        filename = self.value(file, "")
        if not filename:
            return None
        colorspace = self.value(space, "repeat")
        if colorspace == "repeat":  # The wrong default of some of the shader's parameters
            colorspace = "auto" if is_color else "linear"
        parms = {"filename": filename, "colorspace": SPACES.get(colorspace, colorspace),
                 "extension": WRAP.get(self.value(wrap, "repeat"), "periodic")}
        if self.uv:
            parms["vector"] = self.uv
        if missing:
            parms["missing"] = missing
        return Socket(self.plan.image(name, **parms), "color")

    def texture(self, name, is_color=False):
        """The texture of a parameter if it is used: its color, or the chosen channel."""
        if not self.on(name + "_useTexture"):
            return None
        color = self.image(name + "_texture", name + "_texture", name + "_textureColorSpace",
                           name + "_textureWrap", is_color)
        if color is None:
            return None
        if is_color:
            return self.intensity(color, self.value(name + "_textureIntensity", 1.0), name)
        return self.pick(color, self.value(name + "_monoChannel", 0), name)

    def pick(self, color, index, name):
        """0 is the luminance, else 1-based."""
        return self.plan.channel(color, index - 1, name + "_channel") if 1 <= index <= 3 else \
            self.plan.to_float(color, name + "_luminance")

    def intensity(self, color, amount, name):
        amount = max(amount, 0.0)
        scaled = self.plan.multiply(color, amount, name + "_intensity")
        return scaled if amount >= 1.0 else \
            self.plan.add_values(scaled, 1.0 - amount, name + "_offset")

    def normal(self, layer, enabled):
        """The normal or bump map of a layer (base, coat), None without one."""
        plan = self.plan
        if not self.on(layer + "BumpAndNormal_enable", enabled):
            return None
        prefix = layer + "Normal_"
        if self.value(layer + "BumpAndNormal_type", "normal") == "normal":
            # A missing file is black, which leaves the normal.
            color = self.image(layer + "_normal_texture", prefix + "texture",
                               prefix + "colorspace", prefix + "wrap", False, BLACK)
            if color is None:
                return None
            if self.value(prefix + "vectorSpace", "uvtangent") != "uvtangent":
                plan.approx("Normal Map", "read in tangent space, as the renderer does")
            if self.on(prefix + "flipX"):
                flip = plan.add("vector_math", layer + "_flip_x", math_type="multiply_add",
                                vector1=color, vector2=(-1.0, 1.0, 1.0), vector3=(1.0, 0.0, 0.0))
                color = Socket(flip, "vector", "color")
            scale = self.value(prefix + "scale", 1.0)
            if scale != 1.0:
                plan.approx("Normal Map Effect Scale",
                            "the Strength of the Normal Map node changes the slope differently")
            node = plan.add(
                "normal_map", layer + "_normal_map", color=color, strength=scale, base="original",
                convention="directx" if self.on(prefix + "flipY") else "opengl")
            return Socket(node, "normal", "vector")
        prefix = layer + "Bump_"
        color = self.image(layer + "_bump_texture", prefix + "bumpTexture", prefix + "colorSpace",
                           prefix + "wrap", False)
        if color is None:
            return None
        node = plan.add("bump", layer + "_bump",
                        height=self.pick(color, self.value(prefix + "channel", 0), layer + "_bump"),
                        distance=self.value(prefix + "bumpScale", 0.05))
        return Socket(node, "normal", "vector")

    def point_attribute(self, name, output):
        kind = "color" if output == "color" else "float"
        return Socket(self.plan.attribute(name, name), output, kind)

    # The shader

    def build(self):
        plan, value = self.plan, self.value
        base = plan.multiply(value("basecolor", (0.2,) * 3), value("albedomult", 1.0))
        metallic, sss, transparency = value("metallic"), value("sss"), value("transparency")
        rough = value("rough", 0.3)
        # Karma's rough diffuse loses more light than Cycles'.
        diffuse = 1.0 / (1.0 + 0.345 * min(max(rough, 0.0), 1.0))
        surface = plan.lerp(plan.multiply(base, plan.lerp(diffuse, 1.0, sss)), WHITE, transparency)
        positive = tuple(max(c, 0.0) for c in base)
        luminance = sum(c * w for c, w in zip(positive, (0.2126, 0.7152, 0.0722)))
        hue = tuple(c / luminance for c in positive) if luminance > 0.0 else WHITE
        ior, aniso = value("ior", 1.5), value("aniso")
        mode = value("alphablendmode", "blend")
        alpha = sum(value("opaccolor", WHITE)) / 3.0 * value("opac", 1.0)
        inputs = {
            "base_color": plan.lerp(surface, base, metallic),
            "metallic": metallic,
            "roughness": rough,
            "diffuse_roughness": rough,
            "ior": ior,
            "specular_ior_level": 0.5 * value("reflect", 1.0),
            "anisotropic": abs(aniso),
            "anisotropic_rotation": 0.5 * value("anisodir"),
            "coat_weight": 0.25 * value("coat"),
            "coat_roughness": value("coatrough"),
            "transmission_weight": transparency,
            "transmission_dispersion_scale": value("dispersion"),
            "transmission_dispersion_abbe_number": 2.1 * (ior - 1.0),
            "subsurface_weight": sss,
            "subsurface_radius": value("ssscolor", WHITE),
            "subsurface_scale": value("sssdist", 0.1),
            "subsurface_anisotropy": value("sssphase"),
            "sheen_weight": value("sheen"),
            "emission_color": value("emitcolor", WHITE),
            "emission_strength": value("emitint"),
            "alpha": 1.0 if mode == "opaque" else alpha,
        }

        for name, input, default in (("basecolor", "base_color", 1),
                                     ("ssscolor", "subsurface_radius", 0),
                                     ("emitcolor", "emission_color", 0)):
            used = input == "base_color" or sss if name != "emitcolor" else value("emitint")
            if used and self.on(name + "_usePointColor", default):
                inputs[input] = plan.multiply(
                    inputs[input], self.point_attribute("displayColor", "color"), "point_color")
        if mode != "opaque" and self.on("opacpointalpha", 1):
            inputs["alpha"] = plan.multiply(
                inputs["alpha"], self.point_attribute("displayOpacity", "fac"), "point_alpha")

        for name, input, is_color in ([("basecolor", "base_color", True)] +
                                      [(name, input, False) for name, input, _ in MONO_MAPS] +
                                      [("ssscolor", "subsurface_radius", True),
                                       ("emitcolor", "emission_color", True)]):
            texture = self.texture(name, is_color)
            if texture is None:
                if self.on(name + "_useTexture"):
                    plan.skip(LABELS[name], "Use Texture is on without a file")
                continue
            if name == "basecolor" and mode != "opaque" and self.on("basecolor_useTextureAlpha"):
                image = self.image(name + "_texture", name + "_texture",
                                   name + "_textureColorSpace", name + "_textureWrap", True)
                inputs["alpha"] = plan.multiply(
                    inputs["alpha"], Socket(image.node, "alpha", "float"), "texture_alpha")
            inputs[input] = plan.multiply(inputs[input], texture, name + "_scale")
        if mode != "opaque":
            texture = self.texture("opaccolor")
            if texture is not None:
                inputs["alpha"] = plan.multiply(inputs["alpha"], texture, "opacity_scale")

        if mode == "mask":
            cutoff = value("alphacutoff", 0.5)
            if isinstance(inputs["alpha"], Socket):
                below = Socket(plan.add("math", "below_cutoff", math_type="less_than",
                                        value1=inputs["alpha"], value2=cutoff), "value", "float")
                inputs["alpha"] = plan.multiply(
                    inputs["alpha"], plan.subtract(1.0, below, "above_cutoff"), "cutout")
            elif inputs["alpha"] < cutoff:
                inputs["alpha"] = 0.0
        if aniso:
            if aniso < 0.0:
                inputs["anisotropic_rotation"] = plan.add_values(
                    inputs["anisotropic_rotation"], 0.25, "turn")
            tangent = plan.add("tangent", "uv_tangent", direction_type="uv_map")
            inputs["tangent"] = Socket(tangent, "tangent", "vector")
        inputs["coat_roughness"] = plan.add_values(
            plan.multiply(inputs["coat_roughness"], 0.45, "coat_roughness_scale"), 0.1,
            "coat_roughness")
        for name, input in (("reflecttint", "specular_tint"), ("sheentint", "sheen_tint")):
            texture = self.texture(name)
            amount = value(name)
            if texture is not None and amount:
                amount = plan.multiply(amount, texture, name + "_scale")
            inputs[input] = plan.lerp(WHITE, hue, amount, name)
        if (value("reflecttint") or (value("sheentint") and value("sheen"))) and \
                self.on("basecolor_useTexture"):
            plan.approx("Tints", "take the hue of the Base Color value, not of its texture")

        inputs["normal"] = normal = self.normal("base", 0)
        inputs["coat_normal"] = \
            self.normal("coat", 1) if self.on("separateCoatNormals") else normal
        if inputs["coat_weight"] == 0.0:
            inputs["coat_normal"] = None
        if value("emitint") and not self.on("emitillum", 1):
            light_path = Socket(plan.add("light_path", "light_path"), "is_camera_ray", "float")
            inputs["emission_strength"] = plan.multiply(
                inputs["emission_strength"], light_path, "emission_camera_only")

        surface = plan.add("principled_bsdf", "principled_bsdf", **inputs)
        plan.outputs["surface"] = Socket(surface, "BSDF", "closure")
        if transparency:
            self.absorption()
        self.displacement()
        self.report()
        return plan

    def absorption(self):
        color = self.value("transcolor", WHITE)
        for name, label in (("transcolor", "Transmission Color"), ("transdist", "At Distance")):
            if self.on(name + "_useTexture") and self.value(name + "_texture", ""):
                self.plan.skip(label, "its texture, volumes in Cycles have no UVs")
        if close(color, WHITE):
            return
        distance = max(self.value("transdist", 0.1), 1e-4)
        absorption = [-math.log(max(c, 1e-4)) / distance for c in color]
        density = max(absorption)
        if density <= 0.0:
            return
        node = self.plan.add("absorption_volume", "transmission_absorption", density=density,
                             color=tuple(1.0 - a / density for a in absorption))
        self.plan.outputs["volume"] = Socket(node, "volume", "closure")

    def displacement(self):
        plan, value = self.plan, self.value
        if self.on("dispInput_enable"):
            plan.skip("Input Displacement", "has to be made with Cycles nodes")
        if self.on("dispNoise_enable"):
            plan.skip("Noise Displacement", "Houdini's noises have no equal in Cycles")
        if not self.on("dispTex_enable"):
            return
        if value("dispTex_type", "disp") != "disp":
            plan.skip("Texture Displacement", "vector displacement")
            return
        color = self.image("displacement_texture", "dispTex_texture", "dispTex_colorSpace",
                           "dispTex_wrap", False)
        if color is None:
            return
        node = plan.add(
            "displacement", "displacement", space="object",
            height=self.pick(color, value("dispTex_channel", 0), "displacement"),
            midlevel=-value("dispTex_offset", -0.5), scale=value("dispTex_scale", 0.05))
        plan.outputs["displacement"] = Socket(node, "displacement", "closure")
        plan.settings["cycles_displacement_method"] = "both"

    def report(self):
        plan = self.plan
        for name, label in (("fakecausticsenabled", "Fake Caustics"),
                            ("roundedEdge_enable", "Rounded Edges"),
                            ("basecolor_usePackedColor", "Use Packed Color"),
                            ("opacpackedalpha", "Use Packed Alpha")):
            if self.on(name):
                plan.skip(label, "the renderer does not read it from this shader")
        if self.value("priority", 0):
            plan.skip("Surface Priority", "set Volume Stack Priority on the material's Settings tab")
        for name in self.source.get("connected", ()):
            plan.skip("Input %s" % name, "VOPs wired into the Principled Shader")
        for name in self.source.get("animated", ()):
            if name in self.read:
                plan.approx(name, "animated, has the value of the current frame")


def plan_principled(source):
    return Principled(source).build()
