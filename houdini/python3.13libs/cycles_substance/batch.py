# SPDX-License-Identifier: Apache-2.0
"""Sample on the host, then distribute plain work items to cache workers."""

import json
import math
import os
from collections.abc import Mapping


def _sample(value, frame):
    if hasattr(value, "evalAtFrame"):
        value = value.evalAtFrame(frame)
    elif callable(value):
        value = value(frame)
    if isinstance(value, (list, tuple)):
        return [_sample(component, frame) for component in value]
    if isinstance(value, (str, bool, int)) or isinstance(value, float) and math.isfinite(value):
        return value
    raise ValueError(f"Invalid Substance value at frame {frame}: {value!r}")


def sample(parameters, frame):
    """Resolve literal, callable and hou.Parm values without changing host time."""
    if isinstance(frame, bool) or not isinstance(frame, (int, float)) or not math.isfinite(frame):
        raise ValueError("Expected a finite frame number")
    return {key: _sample(value, frame) for key, value in parameters.items()}


def work_items(path, cache_dir, frames, graph="", parameters=None, resolution=1024,
               *, presets=None, variations=None, seed=None):
    """Yield frame × preset × variation jobs. Override order is preset, base, variation.

    Passing seed assigns consecutive $randomseed values by variation index,
    stable across frames and presets. Omit it to preserve authored seeds.
    """
    if isinstance(presets, (str, Mapping)) or isinstance(variations, Mapping):
        raise TypeError("Wrap presets and variations in lists")
    presets = ({},) if presets is None else tuple(presets)
    variations = ({},) if variations is None else tuple(variations)
    if seed is not None and (type(seed) is not int or not 0 <= seed <= 2147483648 - len(variations)):
        raise ValueError("Variation seeds must fit in a nonnegative signed 32-bit integer")
    if not all(isinstance(v, Mapping) for v in variations):
        raise TypeError("Each variation must be a parameter mapping")
    if not all(isinstance(p, Mapping) or isinstance(p, str) and p for p in presets):
        raise TypeError("Each preset must be a parameter mapping or a nonempty archive preset name")
    for frame in frames:
        base = sample(parameters if parameters is not None else {}, frame)
        overrides = [sample(v, frame) for v in variations]
        for index, preset in enumerate(presets):
            defaults = sample(preset, frame) if isinstance(preset, Mapping) else {}
            for variation, changes in enumerate(overrides):
                values = {**defaults, **base, **changes}
                if seed is not None:
                    if "$randomseed" in values:
                        raise ValueError("Specify either seed or $randomseed")
                    values["$randomseed"] = seed + variation
                yield dict(path=str(path), cache_dir=str(cache_dir), graph=graph,
                           resolution=resolution, frame=frame, preset_index=index,
                           preset=preset if isinstance(preset, str) else "",
                           variation=variation, parameters=values)


def run_item(item, **options):
    """Execute one JSON work item in a headless process. Propagate cache failures."""
    from .cache import generate

    if item["preset"]:
        options["preset"] = item["preset"]
    maps = generate(item["path"], item["cache_dir"], item["graph"],
                    item["parameters"], item["resolution"], **options)
    return {**item, "maps": maps}


def run_batch(path, cache_dir, frames, graph="", parameters=None, resolution=1024,
              *, presets=None, variations=None, seed=None, **options):
    """Execute serially and return ordered records including generated map paths."""
    jobs = work_items(path, cache_dir, frames, graph, parameters, resolution,
                      presets=presets, variations=variations, seed=seed)
    if "dependencies" in options and not isinstance(options["dependencies"], (str, os.PathLike)):
        options["dependencies"] = tuple(options["dependencies"])
    return [run_item(job, **options) for job in jobs]


def main():
    """One JSON request on stdin, one JSON result per line on stdout."""
    import sys

    request = json.load(sys.stdin)
    options = request.pop("options", {})
    jobs = work_items(**request) if "frames" in request else [request]
    for item in jobs:
        print(json.dumps(run_item(item, **options), allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
