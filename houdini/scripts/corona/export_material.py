# SPDX-License-Identifier: Apache-2.0
"""Run in 3ds Max Python with one object selected, or call export_material."""
import json
from pathlib import Path


def extract(material, rt):
    nodes, notes = {}, []

    def visit(obj):
        key = str(rt.getHandleByAnim(obj))
        if key in nodes:
            return {"node": key}
        params = {}
        nodes[key] = {
            "op": str(rt.classOf(obj)),
            "kind": "surface" if rt.isKindOf(obj, rt.Material) else "color",
            "meta": {"name": str(obj.name)}, "inputs": params,
        }
        skipped = []
        for prop in rt.getPropNames(obj):
            name = str(prop)
            if name.lower() == "name":
                continue
            try:
                value = rt.getProperty(obj, prop)
                if value is None:
                    continue
                if isinstance(value, (str, int, float, bool)):
                    params[name] = value
                elif rt.isKindOf(value, rt.TextureMap) or rt.isKindOf(value, rt.Material):
                    params[name] = visit(value)
                elif rt.classOf(value) == rt.Color:
                    params[name] = [value.r / 255., value.g / 255., value.b / 255.]
                else:
                    skipped.append(name)
            except (RuntimeError, TypeError, AttributeError, ValueError):
                skipped.append(name)
        if skipped:
            notes.append(["unsupported", key, "Skipped Max properties: " + ", ".join(skipped)])
        return {"node": key}

    if str(rt.classOf(material)).lower() not in ("coronaphysicalmtl", "coronamtl", "coronalegacymtl"):
        raise ValueError("Choose a Corona Physical or legacy material")
    root = visit(material)
    return {"name": str(material.name), "nodes": nodes, "outputs": {"surface": root},
            "notes": notes, "meta": {"source": "3ds Max Corona"}}


def export_material(material, path):
    from pymxs import runtime as rt
    data = json.dumps(extract(material, rt), indent=2, allow_nan=False)
    Path(path).write_text(data, encoding="utf-8")


if __name__ == "__main__":
    from pymxs import runtime as rt
    if len(rt.selection) != 1 or rt.selection[0].material is None:
        raise ValueError("Select one object with a Corona material")
    destination = rt.getSaveFileName(caption="Export Corona graph", types="JSON (*.json)|*.json|")
    if destination:
        export_material(rt.selection[0].material, destination)
