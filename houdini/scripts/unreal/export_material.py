# SPDX-License-Identifier: Apache-2.0
"""Run export_material.export(asset, filename) from Unreal Editor Python."""
import json
from pathlib import Path


def export(asset, filename):
    import unreal

    instance = isinstance(asset, unreal.MaterialInstanceConstant)
    if not instance and not isinstance(asset, unreal.Material):
        raise TypeError("Expected a Material or MaterialInstanceConstant")
    library = unreal.MaterialEditingLibrary
    prefix = "get_material_instance_" if instance else "get_material_default_"
    data = {"format": "unreal-material-v1", "name": asset.get_name(),
            "asset": asset.get_path_name(), "warnings": []}
    for kind in ("scalar", "vector", "texture"):
        params = data[kind + "s"] = {}
        getter = getattr(library, prefix + kind + "_parameter_value")
        for parameter in getattr(library, "get_" + kind + "_parameter_names")(asset):
            name = str(parameter)
            value = getter(asset, parameter)
            if kind == "vector":
                value = [value.r, value.g, value.b]
            elif kind == "texture":
                try:
                    info = value.get_editor_property("asset_import_data")
                    files = info.extract_filenames() if info else []
                    if len(files) != 1 or not files[0]:
                        raise ValueError("expected one imported source image")
                    value = {"file": str(Path(files[0]).resolve()), "asset": value.get_path_name(),
                             "srgb": value.get_editor_property("srgb"),
                             "flip_green": value.get_editor_property("flip_green_channel")}
                except (AttributeError, RuntimeError, ValueError, TypeError) as exc:
                    data["warnings"].append(f"{name}: {exc}")
                    continue
            params[name] = value
    Path(filename).write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")
