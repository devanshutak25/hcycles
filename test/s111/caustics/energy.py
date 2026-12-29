# SPDX-License-Identifier: Apache-2.0
"""Measure receiver energy for matching flagged and unflagged linear EXRs."""
import argparse

import numpy as np
import OpenImageIO as oiio


def image(path):
    buf = oiio.ImageBuf(path)
    if not buf.read():
        raise ValueError(buf.geterror())
    spec = buf.spec()
    if (spec.width, spec.height) != (128, 112) or tuple(spec.channelnames[:3]) != ("R", "G", "B"):
        raise ValueError(f"Expected 128x112 RGB beauty first in {path}")
    rgb = buf.get_pixels(oiio.FLOAT)[..., :3]
    if not np.isfinite(rgb).all():
        raise ValueError(f"Nonfinite pixel in {path}")
    return rgb


def measure(marked, reference, window=np.s_[36:76, 60:110]):
    if np.array_equal(marked, reference):
        raise ValueError("Identical renders. Check caster, receiver and light flags.")
    if reference[window].mean() <= 0 or reference.mean() <= 0:
        raise ValueError("Unlit reference")
    return marked[window].mean() / reference[window].mean(), marked.mean() / reference.mean()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("marked")
    parser.add_argument("reference")
    args = parser.parse_args()
    marked, reference = image(args.marked), image(args.reference)
    receiver, full = measure(marked, reference)
    print(f"Receiver ratio {receiver:.5f}, full image ratio {full:.5f}")
    # The line through the light and caster centers hits the floor at x=2.5,
    # exactly between columns 79 and 80 in these orthographic fixtures.
    for side, columns in (("Caster side", slice(60, 80)), ("Far side", slice(80, 110))):
        ratio, _ = measure(marked, reference, np.s_[36:76, columns])
        print(f"{side} receiver ratio {ratio:.5f}")
