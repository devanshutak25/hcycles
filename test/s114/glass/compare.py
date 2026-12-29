# SPDX-License-Identifier: Apache-2.0
"""Validate the S111 glass scene pairs and report linear RGB error by region."""
import argparse
from pathlib import Path
import re
import sys

import numpy as np

fixtures = Path(__file__).resolve().parents[2] / "s111/caustics"
sys.path.insert(0, str(fixtures))
from energy import image, measure


def load(root, shape, spp, seed=None):
    fixture = (fixtures / f"{shape}.usda").read_text(encoding="utf8")
    marked = re.sub(r"((?:cycles:samples|karma:global:(?:samplesperpixel|pathtracedsamples)) = )1024",
                    lambda match: match[1] + str(spp), fixture)
    reference = re.sub(r'    bool primvars:cycles:object:is_caustics_(?:receiver|caster) = 1 \(\n'
                       r'        interpolation = "constant"\n    \)\n', '', marked)
    reference = reference.replace("    bool inputs:cycles:light:use_caustics = 1\n", "")
    result = []
    for suffix, expected in (("on", marked), ("ref", reference)):
        name = f"e_{'rect' if shape == 'sphere' else shape}_{suffix}"
        base = root / name / name
        actual = base.with_suffix(".usda").read_text(encoding="utf8")
        if seed is not None:
            prefix, token, settings = actual.partition('def RenderSettings "settings"')
            assignment = rf"(?m)^[ \t]*int cycles:integrator:seed[ \t]*=[ \t]*{seed}[ \t]*\n"
            settings, count = re.subn(assignment, "", settings)
            if count != 1:
                raise ValueError(f"Expected exactly one matching seed {seed} in {base}.usda")
            actual = prefix + token + settings
        if actual != expected:
            raise ValueError(f"{base}.usda differs from the expected {spp}-sample {shape} fixture")
        result.append(image(str(base.with_suffix(".0001.exr"))).astype(np.float64))
    return result


def report(marked, reference):
    ratios = {}
    for title, window in (("receiver", np.s_[36:76, 60:110]),
                          ("near", np.s_[36:76, 60:80]),
                          ("far", np.s_[36:76, 80:110]),
                          ("full", np.s_[:, :])):
        ratio, _ = measure(marked, reference, window)
        ratios[title] = ratio
        diff = (marked - reference)[window]
        print(f"{title:8s} ratio {ratio:.6f}  MAE {np.abs(diff).mean():.6f}  "
              f"RMSE {np.sqrt(np.square(diff).mean()):.6f}  max abs {np.abs(diff).max():.6f}")
    return ratios


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Device directory containing the e_* render folders")
    parser.add_argument("--previous", type=Path, help="Previous device directory at the same sample count")
    parser.add_argument("--spp", type=int, default=1024)
    parser.add_argument("--seed", type=int, help="Require this explicit integrator seed on both scenes")
    parser.add_argument("--check", action="store_true",
                        help="Check each 1024-sample region against the unflagged render (3%%)")
    args = parser.parse_args()
    if args.check and args.spp != 1024:
        parser.error("--check requires the 1024-sample fixtures")
    failures = []
    for shape in ("sphere", "cylinder"):
        marked, reference = load(args.root, shape, args.spp, args.seed)
        if args.previous:
            old, old_ref = load(args.previous, shape, args.spp, args.seed)
            print(f"{shape} previous")
            report(old, old_ref)
            print(f"reference RGB pixels changed {np.any(reference != old_ref, axis=2).sum()}, "
                  f"max abs {np.abs(reference - old_ref).max():.8g}")
        print(f"{shape} candidate")
        ratios = report(marked, reference)
        if args.check:
            failures.extend(f"{shape} {name}: {ratio:.6f}" for name, ratio in ratios.items()
                            if not 0.97 <= ratio <= 1.03)
    if failures:
        sys.exit("Outside the glass fixture energy range: " + ", ".join(failures))
