# SPDX-License-Identifier: Apache-2.0
"""Resolve MaterialX OpenPBR distances once at the scene boundary."""

from dataclasses import replace
from math import isfinite

from .graph import Link

_METERS = {"meter": 1., "centimeter": .01, "millimeter": .001, "micrometer": 1e-6,
           "kilometer": 1000., "inch": .0254, "foot": .3048, "yard": .9144,
           "m": 1., "cm": .01, "mm": .001, "um": 1e-6, "km": 1000.}
DISTANCES = ("transmission_depth", "subsurface_radius")


def scene_graph(graph, meters_per_unit=None, stage=None):
    # Other readers already supply scene values. Only XML declares this convention.
    surfaces = [(key, node) for key, node in graph.nodes.items()
                if node.op == "open_pbr_surface" and "distance_units" in node.meta]
    if not surfaces:
        return graph
    if meters_per_unit is None and stage is not None:
        from pxr import UsdGeom
        meters_per_unit = UsdGeom.GetStageMetersPerUnit(stage)
    if meters_per_unit is None:
        meters_per_unit = graph.meta.get("meters_per_unit", .01)
    if not isfinite(meters_per_unit) or meters_per_unit <= 0:
        raise ValueError("Expected positive finite meters_per_unit")
    result = replace(graph, nodes=graph.nodes.copy())
    for key, node in surfaces:
        inputs, meta = node.inputs.copy(), node.meta.copy()
        units = meta.pop("distance_units")
        for field in DISTANCES:
            if field not in inputs and field == "transmission_depth":
                continue
            unit = units.get(field, "centimeter") if field in inputs else "centimeter"
            if unit not in _METERS:
                raise ValueError(f"Unknown distance unit {unit!r} on {key}.{field}")
            scale = _METERS[unit] / meters_per_unit
            if scale == 1:
                continue
            value = inputs.get(field, 1.)  # OpenPBR default radius is one centimeter.
            if isinstance(value, Link):
                name = f"{key}_{field}_units"
                while name in result.nodes:
                    name += "_"
                inputs[field] = result.add(name, "multiply", {"in1": value, "in2": scale}, "float")
            else:
                inputs[field] = value * scale
        result.nodes[key] = replace(node, inputs=inputs, meta=meta)
    return result
