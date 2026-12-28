# S108 #10 — Spectral swatches in ACEScg

Use the Houdini Python library directory on sys.path. No host or third-party packages are needed.

```python
from cycles_spectral import read_spectra_csv
from cycles_spectral_color import spectral_to_acescg, xyz_to_acescg, white_xyz

paint, lamp, gap_nm = read_spectra_csv(path, "paint", "lamp")
balanced = spectral_to_acescg(paint, lamp)
lit = spectral_to_acescg(paint, lamp, adapt=False)
daylight = spectral_to_acescg(paint, "D65")
# For an S107 estimate_xyz result obtained with this lamp
packet_rgb = xyz_to_acescg(packet_xyz, white_xyz(lamp))
```

S107 integrates 81 reflectances in [0,1] against a nonnegative relative SPD at 380–780 nm in 5 nm steps. D65 uses the existing table, A uses [ISO/CIE 11664-2 §4](https://cdn.standards.iteh.ai/samples/68544/e57adac614114034a83e2c74cdb4ae08/oSIST-prEN-ISO-CIE-11664-2-2021.pdf#page=10), and E has constant power. Each perfect diffuser has Y = 1. The rounded observer and grid limit accuracy, especially for narrow peaks.

By default the spectral helper computes the source white from the same grid and applies full Bradford adaptation to ACES white (xy 0.32168, 0.33767). Passing adapt=False preserves the lamp cast. The XYZ helper applies adaptation only when given a source white. Whites are normalized to unit Y and require positive XYZ and Bradford responses. For unusual narrow-band lights where this fails, use the unadapted path. Output is scene-linear AP1 with signed and above-one components retained. No display transform is applied. The existing shelf and S107 sRGB outputs are unchanged.

## Reference checks

Run `python -B test/s108/color/test_color.py -v` from the worktree root. Five single-thread tests passed.

* Measured xy for D65 (0.312721, 0.329030), A (0.447579, 0.407445) and E (0.333334, 0.333330) agree with nominal (0.3127, 0.3290), (0.44758, 0.40745) and (1/3, 1/3) within 0.00005 per coordinate. A also matches relative powers at 380, 560 and 780 nm.
* All three basis vectors reproduce the unquantized [ICC Technical Note 02-2003](https://www.color.org/chadtag/) D65 to D50 Bradford matrix within 5e-10. The test uses the note's exact whites with deliberately different Y scales.
* [Published AP1 to XYZ columns](https://antlerpost.com/colour-spaces/ACEScg.html) recover the RGB primaries within 5e-10. The same tolerance covers black, 18% gray and white under each adapted lamp, a red step spectrum against S107, and SPD scale invariance.
* Invalid grids, powers, reflectance, white responses and unknown names raise ValueError.
