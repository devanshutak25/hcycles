# SPDX-FileCopyrightText: 2026 Devanshu Tak
#
# SPDX-License-Identifier: Apache-2.0

"""Cycles shader translator (Houdini loads husdplugins/shadertranslators/*.py from HOUDINI_PATH).

Translates the Cycles shader nodes (render mask "cycles") like Houdini's default translator,
except for the parameters that shader2hda.py lays out like Blender: ramp parameters (tag
cycles_socket) are baked to the Cycles lookup table socket they edit, sampled at 256 positions
like Blender. The channels of RGB and Vector Curves (tag cycles_channel r/g/b/c or x/y/z) are
combined into one table, RGB Curves applying the combined curve "c" first like Blender.
Parameters tagged cycles_units=degrees are shown in degrees and authored in radians, also when
promoted to the material or fed by a Constant VOP.

Houdini's own ramp convention (key count, first key basis, keys and values) cannot be used: it
loses per-key and monotone cubic interpolation, and its key count input has the name of the
Cycles socket.
"""

import colorsys
import math

import hou
from pxr import Gf, Sdf, Vt

from husd import shaderutils
from husd.shadertranslator import (RampParmTranslator, ShaderTranslator, ShaderTranslatorHelper,
                                   SimpleParmTranslator)

# RAMP_TABLE_SIZE in Cycles (kernel/types.h), the size Blender bakes color ramps and curves to.
TABLE_SIZE = 256
POSITIONS = [i / (TABLE_SIZE - 1) for i in range(TABLE_SIZE)]


def eval_ramp(parm_tuple, time_code):
    parm = parm_tuple[0]
    if time_code.IsDefault():
        return parm.evalAsRamp()
    return parm.evalAsRampAtFrame(time_code.GetValue())


# Parameters of the Color Ramp node that change how its table is baked (blender_layout.py).
RAMP_MODE_PARMS = ("color_mode", "hue_interpolation")


def lookup_hue_ramp(ramp, mode, direction):
    """The table of a color ramp that Blender interpolates in HSV or HSL: linear between the keys,
    with the hue going the near, far, clockwise (cw) or counterclockwise (ccw) way around."""
    if mode == "hsv":
        encode, decode = colorsys.rgb_to_hsv, colorsys.hsv_to_rgb
    else:
        def encode(*rgb):  # Has no lightness above 1.
            return colorsys.rgb_to_hls(*(min(max(c, 0.0), 1.0) for c in rgb))
        decode = colorsys.hls_to_rgb
    keys = sorted(zip(ramp.keys(), ramp.values()), key=lambda key: key[0])
    positions = [key[0] for key in keys]
    colors = [encode(*key[1]) for key in keys]
    table = []
    for t in POSITIONS:
        i = sum(position <= t for position in positions)
        if i == 0 or i == len(keys):
            table.append(tuple(keys[min(i, len(keys) - 1)][1]))
            continue
        a, b = colors[i - 1], colors[i]
        fac = (t - positions[i - 1]) / (positions[i] - positions[i - 1])
        turn = b[0] - a[0]
        if direction == "near":
            turn -= round(turn)
        elif direction == "far":
            turn -= round(turn)
            if abs(turn) < 0.5:
                turn += -1.0 if turn > 0.0 else 1.0
        elif direction == "cw" and turn < 0.0:
            turn += 1.0
        elif direction == "ccw" and turn > 0.0:
            turn -= 1.0
        table.append(decode((a[0] + turn * fac) % 1.0,
                            *(x + (y - x) * fac for x, y in zip(a[1:], b[1:]))))
    return table


class TableParmTranslator(RampParmTranslator):
    """Bakes the ramps of one Cycles table socket. Every ramp of the socket authors the whole
    table, so editing any channel updates it."""

    def attribName(self):
        return self.parmTuple().parmTemplate().tags()["cycles_socket"]

    def isParmChanged(self, parm_names):
        # The input maps to one channel's parameter only: an edit of any channel authors it again.
        return any(RampParmTranslator(pt).isParmChanged(parm_names)
                   for pt in self.channels().values()) or \
            self.hue_mode() is not None and any(name in RAMP_MODE_PARMS for name in parm_names)

    def hue_mode(self):
        """rgb, hsv or hsl for the colors of a Color Ramp node, None for other ramps."""
        parm = self.parmTuple().node().parm("color_mode")
        return parm.evalAsString() if parm and self.attribName() == "ramp" else None

    def channels(self):
        socket = self.attribName()
        return {pt.parmTemplate().tags().get("cycles_channel"): pt
                for pt in self.parmTuple().node().parmTuples()
                if pt.parmTemplate().type() == hou.parmTemplateType.Ramp and
                pt.parmTemplate().tags().get("cycles_socket") == socket}

    def createAndSetAttrib(self, usd_shader, usd_time_code, metadata_infos=[]):
        time_code = self.adjustedTimeCode(usd_time_code)
        ramps = {c: eval_ramp(pt, time_code) for c, pt in self.channels().items()}
        if None in ramps:
            ramp = ramps[None]
            if ramp.isColor():
                sdf_type = Sdf.ValueTypeNames.Color3fArray
                mode = self.hue_mode() or "rgb"
                table = [ramp.lookup(t) for t in POSITIONS] if mode == "rgb" else lookup_hue_ramp(
                    ramp, mode, self.parmTuple().node().evalParm("hue_interpolation"))
                value = Vt.Vec3fArray([Gf.Vec3f(*color) for color in table])
            else:
                sdf_type = Sdf.ValueTypeNames.FloatArray
                value = Vt.FloatArray([ramp.lookup(t) for t in POSITIONS])
        else:
            is_vector = "x" in ramps
            xyz = [ramps[c] for c in ("xyz" if is_vector else "rgb")]
            combined = ramps.get("c")
            values = []
            for t in POSITIONS:
                t = combined.lookup(t) if combined else t
                values.append(Gf.Vec3f(*(ramp.lookup(t) for ramp in xyz)))
            sdf_type = (Sdf.ValueTypeNames.Vector3fArray if is_vector else
                        Sdf.ValueTypeNames.Color3fArray)
            value = Vt.Vec3fArray(values)
        shaderutils.createUsdInputAttrib(usd_shader, self.attribName(), sdf_type).Set(
            value, time_code)

        # A Color Ramp with only constant keys is not interpolated, like in Blender.
        if self.attribName() == "ramp" and None in ramps and ramps[None].isColor():
            constant = self.hue_mode() in (None, "rgb") and \
                all(b == hou.rampBasis.Constant for b in ramps[None].basis())
            shaderutils.createUsdInputAttrib(usd_shader, "interpolate",
                                             Sdf.ValueTypeNames.Bool).Set(not constant, time_code)


class RadiansParmTranslator(SimpleParmTranslator):
    """Angles shown in degrees, Cycles takes radians."""

    def valueFromParm(self, parm_tuple, usd_time_code):
        return tuple(math.radians(v) for v in
                     SimpleParmTranslator.valueFromParm(self, parm_tuple, usd_time_code))


def material_settings_node(shader_node):
    """The material builder whose parameters hold the material settings (tag
    cycles_material_setting, added by the USD Cycles Material Builder tool), if any."""
    node = shader_node.parent()
    while isinstance(node, hou.VopNode):
        if any("cycles_material_setting" in p.parmTemplate().tags() for p in node.parms()):
            return node
        node = node.parent()
    return None


def author_material_settings(prim, shader_node):
    """Material settings like Blender's Material Properties > Settings as config:cycles:<setting>
    attributes of the material, which the delegate reads (unauthored: the Cycles defaults)."""
    node = material_settings_node(shader_node)
    if node is None or not prim:
        return
    for parm in node.parms():
        setting = parm.parmTemplate().tags().get("cycles_material_setting")
        if not setting:
            continue
        name = "config:cycles:" + setting
        if parm.isAtDefault():
            prim.RemoveProperty(name)
            continue
        template = parm.parmTemplate()
        if template.type() == hou.parmTemplateType.Menu:
            prim.CreateAttribute(name, Sdf.ValueTypeNames.Token).Set(parm.evalAsString())
        elif template.type() == hou.parmTemplateType.Toggle:
            prim.CreateAttribute(name, Sdf.ValueTypeNames.Bool).Set(bool(parm.eval()))
        elif template.type() == hou.parmTemplateType.Int:
            prim.CreateAttribute(name, Sdf.ValueTypeNames.Int).Set(int(parm.eval()))
        elif template.type() == hou.parmTemplateType.String:
            prim.CreateAttribute(name, Sdf.ValueTypeNames.String).Set(parm.evalAsString())
        else:
            prim.CreateAttribute(name, Sdf.ValueTypeNames.Float).Set(float(parm.eval()))


def output_connections(node):
    """The input connections of the fed nodes, since outputConnections() ends at network dots."""
    return [c for fed_node in node.outputs() for c in fed_node.inputConnections()
            if c.inputNode() == node]


def feeds_degrees(connection):
    """Whether the wire ends in an angle that is shown in degrees, also inside nested subnets."""
    node = connection.outputNode()
    parm_tuple = node.parmTuple(connection.outputName().replace(".", "_"))
    if parm_tuple is not None and \
            parm_tuple.parmTemplate().tags().get("cycles_units") == "degrees":
        return True
    return any(feeds_degrees(c) for child in node.children()
               if shaderutils.isSubnetInputDefiner(child)
               for c in output_connections(child)
               if shaderutils.subnetInputName(c.inputName()) == connection.outputName())


def hold_radians(usd_input):
    """Integer inputs of subnets and materials cannot hold radians: make them float."""
    if usd_input.GetTypeName() == Sdf.ValueTypeNames.Int:
        usd_input.GetAttr().SetTypeName(Sdf.ValueTypeNames.Float)


def is_beside_surface(shader_node, output_name):
    """Whether this is a volume shader wired to the output of a material that also has a surface."""
    if output_name != "volume" or not isinstance(shader_node.parent(), hou.VopNode):
        return False
    return any(wire.inputDataType() == "surface" and wire.inputName() != "volume"
               for child in shader_node.parent().children() if child.type().name() == "suboutput"
               for wire in child.inputConnections() if wire.inputNode())


class CyclesShaderTranslatorHelper(ShaderTranslatorHelper):
    def usdShaderTypeToken(self, shader_node, shader_node_output_name, requested_shader_type):
        # Houdini knows volume shaders as surfaces: of a surface and a volume only one would stay.
        if is_beside_surface(shader_node, shader_node_output_name):
            return "volume"
        return ShaderTranslatorHelper.usdShaderTypeToken(
            self, shader_node, shader_node_output_name, requested_shader_type)

    def createAndConnectUsdTerminalShader(self, shader_node, requested_shader_type,
                                          shader_node_output_name):
        result = ShaderTranslatorHelper.createAndConnectUsdTerminalShader(
            self, shader_node, requested_shader_type, shader_node_output_name)
        author_material_settings(self.usdStage().GetPrimAtPath(self.usdMainAncestorPath()),
                                 shader_node)
        return result

    def inputNodeFromWire(self, wire):
        # A network dot without an input: the socket keeps its own value, as without the wire.
        if wire.inputNode() is None:
            return (None, None)
        return ShaderTranslatorHelper.inputNodeFromWire(self, wire)

    def inputConnectionInfo(self, usd_shader, shader_node, wire):
        self.wire = wire  # createConstantValue() comes next and does not get it
        return ShaderTranslatorHelper.inputConnectionInfo(self, usd_shader, shader_node, wire)

    def createConstantValue(self, usd_shader, usd_shader_input_name, usd_shader_input_type,
                            input_node, input_node_output_name):
        # A Constant VOP in an angle shows the degrees of the input it feeds.
        ShaderTranslatorHelper.createConstantValue(
            self, usd_shader, usd_shader_input_name, usd_shader_input_type, input_node,
            input_node_output_name)
        if feeds_degrees(self.wire):
            usd_input = usd_shader.GetInput(usd_shader_input_name)
            hold_radians(usd_input)
            value = shaderutils.valueFromConstantNode(input_node)
            shaderutils.setUsdAttribFromParmValue(usd_input, tuple(math.radians(v) for v in value))

    def usdShaderInputName(self, shader_node, shader_node_input_name):
        # Connectors have the name of the Cycles socket (tex_mapping.scale), and USD attribute names
        # cannot contain dots: use the name that the parameter of the same socket has.
        return ShaderTranslatorHelper.usdShaderInputName(
            self, shader_node, shader_node_input_name).replace(".", "_")

    def parameterTranslator(self, parm_tuple):
        tags = parm_tuple.parmTemplate().tags()
        if "cycles_socket" in tags:
            return TableParmTranslator(parm_tuple)
        if tags.get("cycles_units") == "degrees":
            return RadiansParmTranslator(parm_tuple)
        if parm_tuple.node().type().name() == "cycles_rgb_ramp" and \
                parm_tuple.name() in RAMP_MODE_PARMS:
            return None  # Baked into the table of the ramp.
        return ShaderTranslatorHelper.parameterTranslator(self, parm_tuple)

    def setUsdAncestorInputValue(self, parm_tuple, input_node, ancestor_input):
        # A promoted angle: the material parameter (or the Parameter VOP's default without one)
        # shows the degrees of the Cycles input it feeds, but has none of its tags.
        # A Subnet Input VOP feeds other inputs of the ancestor too: compare the names.
        ancestor_node = (input_node.parent() if shaderutils.isSubnetInputDefiner(input_node) else
                         input_node)

        if not any(feeds_degrees(c) for c in output_connections(input_node)
                   if self.usdShaderInputName(ancestor_node,
                                              shaderutils.subnetInputName(c.inputName())) ==
                   ancestor_input.GetBaseName()):
            ShaderTranslatorHelper.setUsdAncestorInputValue(self, parm_tuple, input_node,
                                                            ancestor_input)
            return
        hold_radians(ancestor_input)
        if parm_tuple:
            if shaderutils.isShaderParmActive(parm_tuple):
                RadiansParmTranslator(parm_tuple).setAttrib(ancestor_input.GetAttr(),
                                                            self.usdTimeCode())
        else:
            value_parm = shaderutils.valueParmTupleFromTypeParm(input_node, "parmtype")
            if value_parm:
                shaderutils.setUsdAttribFromParmValue(
                    ancestor_input, tuple(math.radians(v) for v in value_parm.eval()))


class CyclesShaderTranslator(ShaderTranslator):
    def matchesRenderMask(self, render_mask):
        return render_mask == "cycles"

    def shaderTranslatorHelper(self, translator_id, usd_stage, usd_material_path, usd_time_code):
        return CyclesShaderTranslatorHelper(translator_id, usd_stage, usd_material_path,
                                            usd_time_code)


cycles_translator = CyclesShaderTranslator()


def usdShaderTranslator():
    return cycles_translator
