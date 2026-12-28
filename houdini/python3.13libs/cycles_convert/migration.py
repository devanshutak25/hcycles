# SPDX-License-Identifier: Apache-2.0
"""Migrate the active composition of a USD scene into a new overlay layer."""
import argparse
import json
from pathlib import Path
import sys

from . import api, diagnostics, discovery, usd_overlay


def _occupied(prim, context):
    for terminal in ("surface", "volume", "displacement"):
        attr = prim.GetAttribute(f"outputs:{context}:{terminal}")
        if attr and (attr.HasAuthoredConnections() or attr.HasAuthoredValueOpinion()):
            return True
    return False


def migrate(source, output=None, *, target="both", engine="auto", context=None,
            lights=True, strict=False, check_files=False):
    """Build an overlay and return a JSON-ready report. Omit output for a dry run.

    Existing target contexts are kept intact. Unreadable source materials
    remain composed from the source, with explicit diagnostics. Writer errors
    abort publication, so partially written shader networks cannot escape.
    """
    from pxr import Usd, UsdShade
    source = Path(source).resolve(strict=True)
    if output is not None:
        output = Path(output)
        if output.exists():
            raise FileExistsError(f"Refusing to overwrite {output}")
        if output.suffix.lower() not in (".usd", ".usda", ".usdc"):
            raise ValueError("Expected .usd, .usda or .usdc output")
    if engine != "auto" and engine not in api.READERS:
        raise ValueError(f"Unknown renderer {engine!r}")
    targets = api._targets(target)
    original = Usd.Stage.Open(str(source))
    stage = usd_overlay.create(original, source)
    report = {"source": str(source), "output": str(output) if output else None,
              "materials": [], "warnings": [], "cameras": [], "bindings": 0}
    for prim in original.Traverse():
        path = str(prim.GetPath())
        if prim.GetTypeName() == "Camera":
            report["cameras"].append(path)
        report["bindings"] += sum(1 for rel in prim.GetRelationships()
                                  if rel.GetName().split(":")[:2] == ["material", "binding"]
                                  and rel.HasAuthoredTargets())
        if not prim.IsA(UsdShade.Material):
            continue
        kept = [name for name in targets if _occupied(prim, name)]
        missing = [name for name in targets if name not in kept]
        entry = {"path": path, "preserved": kept, "added": []}
        report["materials"].append(entry)
        if not missing:
            continue
        try:
            raw = discovery.read_usd(prim, context)
            graph = api.canonicalize(raw, engine, base_dir=source.parent, check_files=check_files)
        except ValueError as exc:
            entry["skipped"] = str(exc)
            entry["diagnostics"] = diagnostics.failure(path, exc)
            report["warnings"].append(f"{path}: {exc}")
            continue
        material = api.write_usd(graph, stage, path, "both" if len(missing) == 2 else missing[0])
        for name in missing:
            if not material.GetSurfaceOutput(name).HasConnectedSource():
                raise ValueError(f"{path} has no connected {name} surface after migration")
        entry.update(added=missing, context=raw.meta.get("context"), engine=graph.meta.get("engine"),
                     diagnostics=diagnostics.report(graph))
    if lights:
        from . import lighting
        report["warnings"].extend(lighting.migrate(stage))
    if strict and (report["warnings"] or any(
            entry.get("diagnostics", {}).get("warnings") for entry in report["materials"])):
        raise ValueError("Migration has warnings. Run without --strict and omit output to inspect them.")
    if output is not None:
        usd_overlay.publish(stage, output)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("output", nargs="?", help="new USD layer, omit to preview")
    parser.add_argument("--target", choices=("both", "mtlx", "cycles"), default="both")
    parser.add_argument("--engine", choices=("auto", *api.READERS), default="auto")
    parser.add_argument("--context", help="exact source namespace, empty for universal")
    parser.add_argument("--no-lights", action="store_false", dest="lights")
    parser.add_argument("--strict", action="store_true", help="abort on warnings or approximations")
    parser.add_argument("--check-files", action="store_true")
    try:
        report = migrate(**vars(parser.parse_args(argv)))
    except (OSError, ImportError, RuntimeError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
