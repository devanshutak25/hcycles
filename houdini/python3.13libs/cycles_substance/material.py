# SPDX-License-Identifier: Apache-2.0
"""Convert rendered Substance outputs to the shared material graph."""

import os

from cycles_convert.graph import Graph

from .usage import resolve


def canonical(maps, name="Substance") -> Graph:
    """Map usage names to textures without reading files or importing a host."""
    graph = Graph(name)
    candidates = {}
    for usage, path in maps.items():
        match = resolve(usage)
        if match is None:
            graph.note("unsupported", usage, "Unmapped Substance output")
            continue
        filename = os.fspath(path)
        if not isinstance(filename, str) or not filename.strip():
            raise ValueError(f"Expected a texture filename for {usage}")
        candidates.setdefault(match.port, []).append((match, usage, filename))

    inputs = {}
    for port, choices in sorted(candidates.items()):
        choices.sort(key=lambda choice: (choice[0].rank, choice[1]))
        match, usage, filename = choices[0]
        token = match.token
        for _, skipped, _ in choices[1:]:
            graph.note("unsupported", skipped, f"Using {usage} for {port}")
        kind = match.kind
        space = "srgb_texture" if kind == "color" else "raw"
        value = graph.add(port + "_image", "image", {"file": filename}, kind,
                          {"colorspace": space, "usage": usage})
        if port == "normal":
            if token in ("normaldx", "normaldirectx"):
                value = graph.add("flip_y", "multiply",
                                  {"in1": value, "in2": (1., -1., 1.)}, "vector")
                value = graph.add("bias_y", "add",
                                  {"in1": value, "in2": (0., 1., 0.)}, "vector")
            elif token in ("normal", "normalmap"):
                graph.note("info", usage, "Assuming tangent-space OpenGL (+Y) normals")
            value = graph.add("normal", "normalmap", {"in": value}, "vector")
        elif port == "displacement":
            if token == "height":
                value = graph.add("center_height", "subtract", {"in1": value, "in2": .5}, "float")
                graph.note("info", usage, "Height midpoint 0.5, unit displacement scale")
            graph.outputs[port] = graph.add(port, "displacement",
                                            {"displacement": value, "scale": 1.}, "displacement")
            continue
        elif token in ("glossiness", "gloss"):
            value = graph.add("roughness", "invert", {"in": value}, "float")
        elif port == "emission_color":
            inputs["emission"] = 1.
        inputs[port] = value

    graph.outputs["surface"] = graph.add("surface", "standard_surface", inputs, "surface")
    return graph.validate()
