# SPDX-License-Identifier: Apache-2.0
"""Strict CPU comparison for the two-frame objset visibility_edit fog scene.

Render both builds with the same husk, settings and thread count, each to its
own directory with NAME.$F4.exr as the output. Repeat with CYCLES_CPU_NO_AVX2=1
in both child environments. Pass the four directories in this order:

    python visibility_cpu.py ref_default new_default ref_noavx2 new_noavx2

Compare builds within each CPU mode. Changing modes can change the reference
itself. A clean fallback identifies a dispatch-sensitive difference but never
waives a failure in the default kernels. No reference data is written.
"""
import argparse
from pathlib import Path

import numpy as np
import OpenImageIO as oiio


def load_pair(directory):
    frames = []
    for frame in (1, 2):
        paths = list(directory.glob(f"*.{frame:04d}.exr"))
        if len(paths) != 1:
            raise ValueError(f"{directory}: expected one EXR for frame {frame}, got {paths}")
        path = paths[0]
        source = oiio.ImageInput.open(str(path))
        if not source:
            raise ValueError(f"{path}: {oiio.geterror()}")
        try:
            spec = source.spec()
            if (spec.width, spec.height, spec.x, spec.y) != (560, 140, 0, 0) or tuple(
                spec.channelnames
            ) != ("R", "G", "B", "A"):
                raise ValueError(f"{path}: expected 560x140 RGBA at origin")
            pixels = source.read_image(format=oiio.FLOAT)
            if pixels is None or not np.isfinite(pixels).all():
                raise ValueError(f"{path}: unreadable or nonfinite pixels")
            frames.append(pixels)
        finally:
            source.close()
    if np.array_equal(*frames):
        raise ValueError(f"{directory}: missing visibility edit, both frames are identical")
    return np.stack(frames)


def compare(mode, reference, candidate):
    delta = np.abs(candidate.astype(np.float64) - reference)
    rgb = delta[..., :3].max(axis=-1)
    changed = np.count_nonzero(rgb, axis=(1, 2))
    alpha = np.count_nonzero(delta[..., 3])
    frame, y, x = np.unravel_index(rgb.argmax(), rgb.shape)
    print(f"{mode}: RGB changes per frame {changed.tolist()}, alpha changes {alpha}, "
          f"peak {rgb.max():.9g} at frame {frame + 1} x={x} y={y}")
    return not (changed.any() or alpha)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ref_default", "new_default", "ref_noavx2", "new_noavx2"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    if len({path.resolve() for path in vars(args).values()}) != 4:
        parser.error("four separate render directories required")
    baseline = load_pair(args.ref_default)
    fallback = load_pair(args.ref_noavx2)
    if np.array_equal(baseline, fallback):
        parser.error("no reference dispatch contrast, check AVX2 support and child environment")
    default_ok = compare("default", baseline, load_pair(args.new_default))
    fallback_ok = compare("no AVX2", fallback, load_pair(args.new_noavx2))
    if fallback_ok and not default_ok:
        print("Default CPU drift isolated to the AVX2-enabled run.")
    return int(not (default_ok and fallback_ok))


if __name__ == "__main__":
    raise SystemExit(main())
