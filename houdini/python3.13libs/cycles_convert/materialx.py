# SPDX-FileCopyrightText: 2026 Cycles for Houdini authors
# SPDX-FileCopyrightText: 2026 Devanshu Tak
#
# SPDX-License-Identifier: Apache-2.0
#
# Structure and node conversions from Cycles for Houdini (convert/materialx.py), changed to the
# mapping of this plugin.

"""MaterialX Standard Surface and OpenPBR Surface networks to Cycles nodes.

Standard Surface becomes a Principled BSDF with the same mapping as StandardSurface() in
cycles/src/hydra/materialx.cpp, which explains the numbers: change both together. OpenPBR Surface
becomes the OpenPBR BSDF, which has the same inputs. Nodes before them become Cycles nodes where
there is an equal one. Others are copied, as MaterialX nodes also work in a Cycles material. The
input is a snapshot of the network, see host.py.
"""

from .plan import BLACK, WHITE, Plan, Socket, as_color, close, is_constant, kind

SURFACES = ("mtlxstandard_surface", "mtlxopen_pbr_surface")
ADDRESS = {"periodic": "periodic", "clamp": "clamp", "mirror": "mirror"}
COLOR_SPACES = {"data": "raw", "srgb_texture": "srgb_rec709_scene", "srgb_tx": "srgb_rec709_scene",
                "lin_rec709": "lin_rec709_scene", "acescg": "lin_ap1_scene"}
# Signatures whose values are a float or have three components.
SIMPLE = ("default", "float", "color3", "color3FA", "vector3", "vector3FA")


class Unsupported(Exception):
    """There is no Cycles node that does the same."""


def short(type_name):
    """mtlximage::2.0 -> mtlximage"""
    return type_name.split("::")[0]


class Network:
    def __init__(self, graph):
        self.graph = graph
        self.nodes = graph["nodes"]
        self.plan = Plan(source=graph["name"])
        self.done = {}

    # Values

    def parm(self, ident, name, default=0.0):
        """The value of an input's parameter for the signature of the node."""
        parms = self.nodes[ident]["parms"]
        value = parms.get("%s_%s" % (name, parms.get("signature", "default")),
                          parms.get(name, default))
        return float(value) if isinstance(value, int) else value

    def connected(self, ident, name):
        return name in self.nodes[ident]["inputs"]

    def value(self, ident, name, default=0.0):
        """The constant or the Socket of an input."""
        if self.connected(ident, name):
            result = self.convert(*self.nodes[ident]["inputs"][name])
            if result is not None:
                return result
            self.plan.skip("%s of %s" % (name, self.nodes[ident]["name"]),
                           "its input, the value of the parameter is used")
        return self.parm(ident, name, default)

    def convert(self, ident, output):
        """The Socket or constant of a node's output, None if it is not available."""
        if (ident, output) not in self.done:
            self.done[ident, output] = None
            node = self.nodes[ident]
            handler = getattr(self, "node_" + short(node["type"]).removeprefix("mtlx"), None)
            try:
                if handler is None or node["parms"].get("signature", "default") not in SIMPLE:
                    raise Unsupported
                result = handler(ident, output)
            except Unsupported:
                result = self.copy(ident, output)
            self.done[ident, output] = result
        return self.done[ident, output]

    def copy(self, ident, output):
        node = self.nodes[ident]
        if short(node["type"]) in ("subinput", "subnetconnector"):
            return None
        key = next((k for k, n in self.plan.nodes.items() if n.copy_of == ident), None)
        if key is None:
            key = self.plan.add("", node["name"], copy_of=ident)
            self.plan.keep(node["name"], short(node["type"]))
            for name in self.upstream(ident):
                if short(self.nodes[name]["type"]) in ("subinput", "parameter"):
                    self.plan.skip(self.nodes[name]["name"],
                                   "promoted parameters before nodes that are kept")
        return Socket(key, output, node["outputs"].get(output, "color"))

    def upstream(self, ident):
        found, pending = [], [ident]
        while pending:
            name = pending.pop()
            if name not in found:
                found.append(name)
                pending += [source for source, _ in self.nodes[name]["inputs"].values()]
        return found

    # Nodes

    def node_parameter(self, ident, output):
        """A promoted parameter: its value on the material."""
        value = self.nodes[ident].get("promoted")
        if value is None:
            raise Unsupported
        self.plan.approx(self.nodes[ident]["name"], "promoted parameter, has its current value")
        return value

    def node_null(self, ident, output):
        inputs = list(self.nodes[ident]["inputs"].values())
        return self.convert(*inputs[0]) if inputs else None

    node_dot = node_null

    def node_constant(self, ident, output):
        return self.parm(ident, "value")

    def coordinates(self, ident):
        """The texture coordinates of an image, None for the default UV map."""
        if not self.connected(ident, "texcoord"):
            return None
        source, output = self.nodes[ident]["inputs"]["texcoord"]
        node = self.nodes[source]
        kind_of_node = short(node["type"])
        if kind_of_node == "mtlxtexcoord" and not node["parms"].get("index", 0):
            return None
        if kind_of_node == "mtlxgeompropvalue" and node["parms"].get("geomprop"):
            name = node["parms"]["geomprop"]
            return Socket(self.plan.add("uvmap", name, attribute=name), "UV", "vector")
        copied = self.copy(source, output)
        if copied is None:
            raise Unsupported
        return Socket(copied.node, copied.output, "vector")

    def image(self, ident, vector, u_mode, v_mode):
        node = self.nodes[ident]
        parms = node["parms"]
        filename = self.parm(ident, "file", "")
        if not filename or u_mode not in ADDRESS or v_mode not in ADDRESS or \
                parms.get("layer") or parms.get("framerange") or self.connected(ident, "file"):
            raise Unsupported
        is_color = parms.get("signature") == "color3"
        space = (parms.get("filecolorspace") or "").lower()
        tiles = "<UDIM>" in filename or "<UVTILE>" in filename
        settings = {
            "filename": filename,
            "colorspace": COLOR_SPACES.get(space, space) if is_color else "raw",
            # As the delegate and Karma read MaterialX images.
            "alpha_type": "auto_scene_linear",
            "extension": "clamp" if tiles else ADDRESS[u_mode],
            "interpolation": parms.get("filtertype", "linear"),
        }
        if u_mode != v_mode and not tiles:
            settings["extension_t"] = ADDRESS[v_mode]
        if vector is not None:
            settings["vector"] = vector
        color = Socket(self.plan.image(node["name"], **settings), "color")
        if parms.get("signature", "default") == "default":
            return self.plan.channel(color, 0, node["name"] + "_red")
        return color

    def node_image(self, ident, output):
        modes = [self.parm(ident, axis + "addressmode", "periodic") for axis in "uv"]
        return self.image(ident, self.coordinates(ident), *modes)

    def node_tiledimage(self, ident, output):
        for name in ("uvtiling", "uvoffset", "realworldimagesize", "realworldtilesize"):
            if self.connected(ident, name):
                raise Unsupported
        tiling, offset = self.parm(ident, "uvtiling"), self.parm(ident, "uvoffset")
        factor = [tile / image if image else 0.0 for tile, image in
                  zip(self.parm(ident, "realworldtilesize"),
                      self.parm(ident, "realworldimagesize"))]
        scale = (tiling[0] * factor[0], tiling[1] * factor[1], 1.0)
        location = (-offset[0] * factor[0], -offset[1] * factor[1], 0.0)
        vector = self.coordinates(ident)
        if not (close(scale, WHITE) and close(location, BLACK)):
            if vector is None:
                node = self.plan.add("texture_coordinate", "texture_coordinate")
                vector = Socket(node, "UV", "vector")
            mapping = self.plan.add("mapping", self.nodes[ident]["name"] + "_tiling",
                                    mapping_type="point", vector=vector, location=location,
                                    scale=scale)
            vector = Socket(mapping, "vector", "vector")
        return self.image(ident, vector, "periodic", "periodic")

    def node_normalmap(self, ident, output):
        scale = self.parm(ident, "scale", 1.0)
        if any(self.connected(ident, name) for name in ("normal", "tangent", "bitangent", "scale")) \
                or not close(scale, 1.0):
            # The Strength of the Normal Map node also flattens Z.
            raise Unsupported
        color = self.value(ident, "in", (0.5, 0.5, 1.0))
        node = self.plan.add("normal_map", self.nodes[ident]["name"], color=color,
                             base="original")
        return Socket(node, "normal", "vector")

    def node_bump(self, ident, output):
        if any(self.connected(ident, name) for name in ("normal", "tangent", "bitangent")):
            raise Unsupported
        node = self.plan.add("bump", self.nodes[ident]["name"], height=self.value(ident, "height"),
                             distance=self.value(ident, "scale", 1.0))
        return Socket(node, "normal", "vector")

    def binary(operation, default):
        def convert(self, ident, output):
            return getattr(self.plan, operation)(
                self.value(ident, "in1"), self.value(ident, "in2", default),
                self.nodes[ident]["name"])
        return convert

    node_multiply = binary("multiply", 1.0)
    node_add = binary("add_values", 0.0)
    node_subtract = binary("subtract", 0.0)
    node_divide = binary("divide", 1.0)
    node_power = binary("power", 1.0)
    node_min = binary("minimum", 0.0)
    node_max = binary("maximum", 0.0)
    del binary

    def node_mincomponent(self, ident, output):
        return self.plan.component_extreme(self.value(ident, "in"), "mincomponent", self.nodes[ident]["name"])

    def node_maxcomponent(self, ident, output):
        return self.plan.component_extreme(self.value(ident, "in"), "maxcomponent", self.nodes[ident]["name"])

    def node_mix(self, ident, output):
        fac = self.value(ident, "mix")
        if kind(fac) != "float":
            raise Unsupported
        return self.plan.lerp(self.value(ident, "bg"), self.value(ident, "fg"), fac,
                              self.nodes[ident]["name"])

    def node_invert(self, ident, output):
        return self.plan.subtract(self.value(ident, "amount", 1.0), self.value(ident, "in"),
                                  self.nodes[ident]["name"])

    def node_clamp(self, ident, output):
        name = self.nodes[ident]["name"]
        value = self.plan.minimum(self.value(ident, "in"), self.value(ident, "high", 1.0),
                                  name + "_high")
        return self.plan.maximum(value, self.value(ident, "low"), name)

    def node_remap(self, ident, output):
        plan, name = self.plan, self.nodes[ident]["name"]
        value, *limits = (self.value(ident, input) for input in
                          ("in", "inlow", "inhigh", "outlow", "outhigh"))
        low, high, out_low, out_high = limits
        if is_constant(value):
            return plan.lerp(out_low, out_high, 1.0, name) if close(value, high) else \
                plan.add_values(out_low, plan.multiply(
                    plan.divide(plan.subtract(value, low), plan.subtract(high, low)),
                    plan.subtract(out_high, out_low)))
        if all(kind(v) == "float" for v in (value, *limits)):
            node = plan.add("map_range", name, value=value, from_min=low, from_max=high,
                            to_min=out_low, to_max=out_high, clamp=0)
            return Socket(node, "result", "float")
        node = plan.add("vector_map_range", name, vector=as_color(value), from_min=as_color(low),
                        from_max=as_color(high), to_min=as_color(out_low),
                        to_max=as_color(out_high), use_clamp=0)
        return Socket(node, "vector", "color")

    def node_separate3c(self, ident, output):
        if output[-1] not in "rgbxyz":
            raise Unsupported
        return self.plan.channel(self.value(ident, "in", BLACK), "rgbxyz".index(output[-1]) % 3,
                                 self.nodes[ident]["name"])

    node_separate3v = node_separate3c

    # Surfaces

    def surface(self, ident):
        """The closure of a surface shader node."""
        node = self.nodes[ident]
        surface = {"mtlxstandard_surface": self.standard_surface,
                   "mtlxopen_pbr_surface": self.open_pbr}[short(node["type"])](ident)
        return Socket(surface, "BSDF", "closure")

    def open_pbr(self, ident):
        plan, node = self.plan, self.nodes[ident]
        surface = plan.add("open_pbr_bsdf", node["name"])
        for name in self.graph["open_pbr_inputs"]:
            if self.connected(ident, name) or \
                    name in node["parms"] and not name.endswith(("normal", "tangent")):
                value = self.value(ident, name)
                if is_constant(value) and name.endswith(("normal", "tangent")):
                    continue
                plan.set(surface, name, value)
        return surface

    def standard_surface(self, ident):
        plan, name = self.plan, self.nodes[ident]["name"]

        def get(input):
            return self.value(ident, input)

        def is_zero(value):
            return is_constant(value) and close(value, 0.0)

        coat, metalness = get("coat"), get("metalness")
        diffuse, subsurface_color = get("base_color"), get("subsurface_color")
        affect_color, affect_roughness = get("coat_affect_color"), get("coat_affect_roughness")
        if not is_zero(coat) and not is_zero(affect_color):
            gamma = plan.add_values(1.0, plan.multiply(
                plan.multiply(plan.saturate(coat, "coat_amount"), affect_color, "coat_affect"),
                plan.subtract(1.0, plan.saturate(metalness, "metal_amount"), "dielectric"),
                "coat_affect_dielectric"), "coat_gamma")
            diffuse = plan.power(as_color(diffuse), gamma, "coat_affect_color")
            subsurface_color = plan.power(as_color(subsurface_color), gamma,
                                          "coat_affect_subsurface")
        subsurface, transmission = get("subsurface"), get("transmission")
        base = plan.lerp(plan.multiply(diffuse, get("base"), "base_weight"), subsurface_color,
                         subsurface, "subsurface_color")
        if not is_zero(transmission):
            base = plan.lerp(base, self.transmission_tint(ident), transmission,
                             "transmission_color")

        def under_coat(roughness):
            if is_zero(coat) or is_zero(affect_roughness):
                return roughness
            amount = plan.multiply(plan.multiply(affect_roughness, coat, "coat_roughening"),
                                   get("coat_roughness"), "coat_roughening_amount")
            return plan.lerp(roughness, 1.0, amount, "roughness_under_coat")

        dispersion = get("transmission_dispersion")
        if is_constant(dispersion) and dispersion <= 0:
            dispersion = 0.
        inputs = {
            "base_color": base,
            "metallic": metalness,
            "diffuse_roughness": get("diffuse_roughness"),
            "roughness": under_coat(get("specular_roughness")),
            "ior": get("specular_IOR"),
            "specular_ior_level": plan.multiply(get("specular"), 0.5, "specular_level"),
            "specular_tint": get("specular_color"),
            "anisotropic": get("specular_anisotropy"),
            "anisotropic_rotation": get("specular_rotation"),
            "transmission_weight": transmission,
            "transmission_dispersion_scale": 0.0 if is_zero(dispersion) else 1.0,
            "transmission_dispersion_abbe_number": None if is_zero(dispersion) else dispersion,
            "subsurface_weight": subsurface,
            "subsurface_radius": get("subsurface_radius"),
            "subsurface_scale": get("subsurface_scale"),
            "subsurface_anisotropy": get("subsurface_anisotropy"),
            "sheen_weight": get("sheen"),
            "sheen_tint": get("sheen_color"),
            "sheen_roughness": get("sheen_roughness"),
            "coat_weight": coat,
            "coat_tint": get("coat_color"),
            "coat_roughness": get("coat_roughness"),
            "coat_ior": get("coat_IOR"),
            "emission_strength": get("emission"),
            "emission_color": get("emission_color"),
            "thin_film_thickness": get("thin_film_thickness"),
            "thin_film_ior": get("thin_film_IOR"),
            "alpha": plan.to_float(get("opacity"), "opacity"),
            "thin_wall": get("thin_walled"),
            # Not inputs of the node in Blender: spare parameters, see host.py.
            "diffuse_energy_compensation": 0.0,
            "metallic_artistic_ior": 1.0,
            "coat_constant_tint": 1.0,
        }
        for input in ("normal", "coat_normal", "tangent"):
            if self.connected(ident, input):
                value = get(input)
                inputs[input] = value if isinstance(value, Socket) else None
        extra = get("transmission_extra_roughness")
        if not is_zero(transmission) and not is_zero(extra):
            inputs["transmission_roughness"] = under_coat(plan.saturate(plan.add_values(
                get("specular_roughness"), extra, "refraction_roughness"), "refraction_limit"))
        if not is_zero(coat) and not is_zero(get("coat_anisotropy")):
            plan.skip("Coat Anisotropy", "the coat of the Principled BSDF is isotropic")
        return plan.add("principled_bsdf", name, **inputs)

    def transmission_tint(self, ident):
        """The base color of the transmission. Also adds the volume of a transmission depth."""
        plan = self.plan
        color, thin = self.value(ident, "transmission_color"), self.value(ident, "thin_walled")
        depth = self.value(ident, "transmission_depth")
        if is_constant(thin) and thin:
            return color
        squared = plan.multiply(color, color, "transmission_color_squared")
        if is_constant(depth) and depth <= 0.0:
            return plan.lerp(squared, color, thin, "thin_walled_color")
        # The interior absorbs, the surface has no tint where the depth is above 0.
        inside = plan.greater_than(depth, 0.0, "has_depth")
        self.interior(color, depth, inside, self.value(ident, "transmission_scatter", BLACK),
                      self.value(ident, "transmission_scatter_anisotropy"))
        return plan.lerp(plan.lerp(squared, WHITE, inside, "depth_color"), color, thin,
                         "thin_walled_color")

    def interior(self, color, depth, inside, scatter, anisotropy):
        """InteriorVolume() of the delegate."""
        plan = self.plan
        if is_constant(color) and is_constant(scatter) and close(color, WHITE) and \
                close(scatter, BLACK):
            return
        density = plan.divide(inside, depth, "inverse_depth")
        scattering, absorption = [], []
        for i in range(3):
            extinction = plan.multiply(
                plan.logarithm(plan.maximum(plan.channel(color, i, "transmission_color"), 1e-6,
                                            "color_limit"), "log_color"),
                plan.multiply(density, -1.0, "negative"), "extinction")
            scattering.append(plan.multiply(plan.channel(scatter, i, "transmission_scatter"),
                                            density, "scattering"))
            absorption.append(plan.subtract(extinction, scattering[i], "absorption"))
        lowest = plan.minimum(plan.minimum(absorption[0], absorption[1], "lowest"),
                              plan.minimum(absorption[2], 0.0, "lowest"), "lowest")
        volume = plan.add(
            "volume_coefficients", "transmission_volume", emission_coeffs=BLACK,
            anisotropy=anisotropy, scatter_coeffs=plan.combine(scattering, "scatter_coefficients"),
            absorption_coeffs=plan.combine([plan.subtract(a, lowest, "absorption")
                                            for a in absorption], "absorption_coefficients"))
        plan.outputs["volume"] = Socket(volume, "volume", "closure")

    def displacement(self, ident):
        plan = self.plan
        height = self.value(ident, "displacement")
        if is_constant(height) and close(height, 0.0):
            return
        scale = self.value(ident, "scale", 1.0)
        if self.nodes[ident]["parms"].get("signature", "default") == "default":
            node = plan.add("displacement", "displacement", space="object", height=height,
                            midlevel=0.0, scale=scale)
        else:
            node = plan.add("vector_displacement", "displacement", space="object",
                            vector=as_color(height), midlevel=0.0, scale=scale)
        plan.outputs["displacement"] = Socket(node, "displacement", "closure")
        plan.settings["cycles_displacement_method"] = "both"


def plan_materialx(graph):
    network = Network(graph)
    network.plan.outputs["surface"] = network.surface(graph["surface"])
    if graph["displacement"]:
        network.displacement(graph["displacement"])
    for name in graph["animated"]:
        network.plan.approx(name, "animated, has the value of the current frame")
    return network.plan
