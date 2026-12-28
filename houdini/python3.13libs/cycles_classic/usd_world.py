# SPDX-License-Identifier: Apache-2.0
"""Snapshot a native Cycles world on the Classic Houdini main thread."""
import math
import os

from pxr import Gf, Sdf, Tf, UsdGeom, UsdLux, UsdShade, Vt

from cycles_convert.discovery import _op, _wires

_ROOT = "/ClassicWorld"
_T = Sdf.ValueTypeNames
_OUTPUT_TYPES = {"surface": _T.Token, "volume": _T.Token, "color": _T.Color3f,
                 "vector": _T.Vector3f, "float": _T.Float, "int": _T.Int}
_LEAVES = {"cycles_background_shader": "surface", "cycles_scatter_volume": "volume",
           "cycles_absorption_volume": "volume", "cycles_principled_volume": "volume",
           "cycles_volume_coefficients": "volume"}


def _terminal(node, seen):
    # Houdini advertises volume closures as surfaces, including through Mix/Add.
    if node in seen:
        return seen[node]
    seen[node] = None
    kind = _LEAVES.get(_op(node))
    if _op(node) in ("cycles_mix_closure", "cycles_add_closure"):
        kinds = {_terminal(src, seen) for name, src, _ in _wires(node)
                 if name in ("closure1", "closure2")}
        if len(kinds) == 1:
            kind = kinds.pop()
    if not kind:
        raise ValueError(f"Expected Background or a world volume at {node.path()}")
    seen[node] = kind
    return kind


def _roots(node):
    if _op(node).startswith("cycles_"):
        yield node, 0
        return
    outputs = ("suboutput", "subnetconnector", "collect")
    for child in ([node] if _op(node) in outputs else node.children()):
        if _op(child) in outputs:
            for _, source, index in _wires(child):
                if _op(source).startswith("cycles_") and source.outputDataTypes()[index] in (
                        "surface", "volume"):
                    yield source, index


def _parameter(pt, frame):
    import hou

    types = hou.parmTemplateType
    template = pt.parmTemplate()
    kind = template.type()
    if kind in (types.String, types.Menu):
        value = pt[0].evalAsStringAtFrame(frame)
        if pt.name() != "filename":
            return _T.String, value
        if value.startswith("op:"):
            from .cop_textures import resolve
            value = resolve(value, frame)
            if not value:
                raise ValueError(f"Cannot resolve {pt[0].path()}")
        if value:
            value = os.path.abspath(value).replace(os.sep, "/")
        return _T.Asset, Sdf.AssetPath(value)
    if kind == types.Toggle:
        return _T.Bool, bool(pt[0].evalAtFrame(frame))
    if kind == types.Int:
        return _T.Int, int(pt[0].evalAtFrame(frame))
    if kind != types.Float:
        return None, None
    values = tuple(p.evalAtFrame(frame) for p in pt)
    if template.tags().get("cycles_units") == "degrees":
        values = tuple(map(math.radians, values))
    if len(values) == 16:
        # The HDA creates matrix controls with sixteen zero defaults. Leave
        # untouched sockets to Cycles, as the Solaris material library does.
        if values == tuple(template.defaultValue()):
            return None, None
        return _T.Matrix4d, Gf.Matrix4d(*values)
    if len(values) == 1:
        return _T.Float, values[0]
    if len(values) == 3:
        color = template.look() == hou.parmLook.ColorSquare
        return (_T.Color3f if color else _T.Vector3f), Gf.Vec3f(*values)
    if len(values) == 2:
        return _T.Float2, Gf.Vec2f(*values)
    raise ValueError(f"Unsupported world parameter {pt[0].path()}")


def _parameters(node, shader, wired, frame):
    import hou

    for pt in node.parmTuples():
        name = pt.name()
        if name in wired or pt[0].isMultiParmInstance():
            continue
        if pt.parmTemplate().type() == hou.parmTemplateType.Ramp:
            # Match the World LOP's Gradient preset and Cycles' 256-entry table.
            if _op(node) == "cycles_rgb_ramp" and name == "ramp_alpha":
                ramp = pt[0].evalAsRampAtFrame(frame)
                table = Vt.FloatArray([ramp.lookup(i / 255) for i in range(256)])
                shader.CreateInput(name, _T.FloatArray).Set(table)
                continue
            if (_op(node) != "cycles_rgb_ramp" or name != "ramp"
                    or node.parm("color_mode").evalAsStringAtFrame(frame) != "rgb"):
                raise ValueError(f"Unsupported world ramp {pt[0].path()}")
            ramp = pt[0].evalAsRampAtFrame(frame)
            table = Vt.Vec3fArray([Gf.Vec3f(*ramp.lookup(i / 255)) for i in range(256)])
            shader.CreateInput(name, _T.Color3fArray).Set(table)
            constant = all(b == hou.rampBasis.Constant for b in ramp.basis())
            shader.CreateInput("interpolate", _T.Bool).Set(not constant)
            continue
        if _op(node) == "cycles_rgb_ramp" and name in ("color_mode", "hue_interpolation"):
            continue
        dtype, value = _parameter(pt, frame)
        if dtype:
            shader.CreateInput(name, dtype).Set(value)


def _graph(stage, material, node, frame):
    shaders = {}
    active = set()

    def output(src, index):
        if src in active or not _op(src).startswith("cycles_"):
            raise ValueError(f"Cyclic or non-Cycles world input at {src.path()}")
        if src not in shaders:
            active.add(src)
            path = material.GetPath().AppendChild(f"n{len(shaders)}_{Tf.MakeValidIdentifier(src.name())}")
            shader = shaders[src] = UsdShade.Shader.Define(stage, path)
            shader.CreateIdAttr(_op(src))
            wired = set()
            for field, upstream, socket in _wires(src):
                field = field.replace(".", "_")
                link = output(upstream, socket)
                shader.CreateInput(field, link.GetTypeName()).ConnectToSource(link)
                wired.add(field)
            _parameters(src, shader, wired, frame)
            active.remove(src)
        dtype = _OUTPUT_TYPES[src.outputDataTypes()[index]]
        return shaders[src].CreateOutput(src.outputNames()[index], dtype)

    terminals = {}
    seen = {}
    for src, index in _roots(node):
        kind = _terminal(src, seen)
        if not kind or kind in terminals:
            raise ValueError(f"Ambiguous world output at {src.path()}")
        terminals[kind] = output(src, index)
    if not terminals:
        raise ValueError("No connected Cycles world outputs")
    for kind, link in terminals.items():
        material.CreateOutput("cycles:" + kind, _T.Token).ConnectToSource(link)


def author(stage, world, frame, warnings) -> bool:
    """Add one dome and its material to a fresh snapshot. Leave fallback to the caller."""
    if not world:
        return False
    import hou

    if stage.GetPrimAtPath(_ROOT):
        warnings.append(f"{world} cannot replace existing {_ROOT}")
        return False
    try:
        node = hou.node(world) if world.startswith("/") else None
        if node is None or not isinstance(node, hou.OpNode):
            raise ValueError("Expected an absolute path to an existing Houdini node")
        rotation = None
        if _op(node) == "cyclesworld":
            rotation = tuple(p.evalAtFrame(frame) for p in node.parmTuple("r"))
            node = node.node("world_material/world")
            if node is None:
                raise ValueError("Missing Cycles World builder")
        material = UsdShade.Material.Define(stage, _ROOT + "/Material")
        _graph(stage, material, node, frame)
        dome = UsdLux.DomeLight.Define(stage, _ROOT + "/Dome")
        dome.CreateIntensityAttr(1.0)
        dome.GetPrim().CreateAttribute("inputs:cycles:light:world_material", _T.String).Set(
            str(material.GetPath()))
        if rotation is not None:
            UsdGeom.Xformable(dome).AddRotateXYZOp().Set(Gf.Vec3f(*rotation))
        return True
    except (hou.Error, Tf.ErrorException, ImportError, LookupError, OSError,
            RuntimeError, TypeError, ValueError) as exc:
        if stage.GetPrimAtPath(_ROOT):
            stage.RemovePrim(_ROOT)
        warnings.append(f"Skipped Classic world {world} ({exc})")
        return False
