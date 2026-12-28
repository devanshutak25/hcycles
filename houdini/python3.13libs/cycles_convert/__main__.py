# SPDX-License-Identifier: Apache-2.0
"""Convert a USD stage, raw graph JSON or PBR texture directory."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import ParseError

from . import api, diagnostics, discovery, procedural, usd_overlay


def _json(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)


def _run(args, stack):
    src, dest = args.input.resolve(), args.output
    for path in (dest, args.report):
        if path and path.exists():
            raise FileExistsError(f"Refusing to replace {path}")
    if dest and args.report and dest.resolve() == args.report.resolve():
        raise ValueError("Use separate output and report paths")
    single = src.is_dir() or src.suffix.lower() not in (".usd", ".usda", ".usdc", ".usdz")
    json_out = dest and dest.suffix.lower() == ".json"
    xml_out = dest and dest.suffix.lower() == ".mtlx"
    if dest and not (single and (json_out or xml_out)) and dest.suffix.lower() not in (".usd", ".usda", ".usdc"):
        raise ValueError("Expected USD output or a single material in JSON or MaterialX XML")
    stage = None
    if single:
        extract_dir = args.extract_dir
        if extract_dir is None:
            if dest:
                extract_dir = dest.parent
            elif src.suffix.lower() in (".gltf", ".glb") or args.engine == "gltf":
                # Never infer ownership from metadata in a serialized graph.
                extract_dir = stack.enter_context(TemporaryDirectory())
        try:
            graph = api.load_material(src, args.engine, index=args.index, extract_dir=extract_dir,
                                      cache_dir=args.cache_dir, check_files=args.check_files)
        except (OSError, ValueError, RuntimeError, ImportError, ParseError) as exc:
            failure = diagnostics.failure(str(src), exc)
            if args.report:
                _json(args.report, [failure])
            print(diagnostics.format_report(failure), file=sys.stderr)
            return 1
        if dest and not (json_out or xml_out):
            from pxr import Usd
            stage = Usd.Stage.CreateInMemory()
        paths = ["/Materials/Converted"]
    else:
        from pxr import Usd, UsdShade
        original = Usd.Stage.Open(str(src))
        paths = [str(p.GetPath()) for p in original.Traverse() if p.IsA(UsdShade.Material)]
        if not paths:
            raise ValueError("No materials found")
        if dest:
            stage = usd_overlay.create(original, src)
    results = []
    failed = False
    for path in paths:
        try:
            if not single:
                raw = discovery.read_usd(original.GetPrimAtPath(path), args.context)
                graph = api.canonicalize(raw, args.engine, base_dir=src.parent,
                                     check_files=args.check_files)
            if dest and args.bake_dir:
                procedural.bake(graph, args.bake_dir, args.resolution)
            if args.analyze:
                data = api.analyze_graph(graph, args.target)
            elif xml_out:
                from .readers.mtlx_xml import write
                folder = stack.enter_context(TemporaryDirectory(dir=dest.parent))
                temp = Path(folder) / dest.name
                write(graph, temp)
            elif stage:
                api.write_usd(graph, stage, path, args.target)
            if not args.analyze:
                data = diagnostics.report(graph)
            results.append(dict(data, path=path, engine=graph.meta.get("engine", "canonical")))
            print(path, diagnostics.format_report(data))
        except Exception as exc:
            failed = True
            results.append(diagnostics.failure(path, exc))
            print(diagnostics.format_report(results[-1]), file=sys.stderr)
    if args.report:
        _json(args.report, results)
    if failed:
        return 1
    if json_out:
        _json(dest, graph.to_dict())
    elif xml_out:
        with temp.open("rb") as source, dest.open("xb") as output:
            shutil.copyfileobj(source, output)
    elif stage:
        usd_overlay.publish(stage, dest)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--index", type=int, default=0, help="glTF material index")
    parser.add_argument("--extract-dir", type=Path, help="embedded glTF images (default: beside output, temporary for analysis)")
    parser.add_argument("--cache-dir", type=Path, help="Substance texture cache")
    parser.add_argument("--target", choices=("both", "mtlx", "cycles"), default="both")
    parser.add_argument("--engine", choices=("auto", *api.READERS), default="auto",
                        help="source renderer, required for native JSON exports")
    parser.add_argument("--context", help="USD source render context, empty for universal")
    parser.add_argument("--analyze", action="store_true")
    parser.add_argument("--report", type=Path, help="write per-material JSON diagnostics and suggested fixes")
    parser.add_argument("--check-files", action="store_true")
    parser.add_argument("--bake-dir", type=Path)
    parser.add_argument("--resolution", type=int, default=512)
    args = parser.parse_args(argv)
    if args.analyze == bool(args.output):
        parser.error("Choose either an output path or --analyze")
    try:
        with ExitStack() as stack:
            return _run(args, stack)
    except (OSError, ValueError, RuntimeError, ImportError, ParseError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
