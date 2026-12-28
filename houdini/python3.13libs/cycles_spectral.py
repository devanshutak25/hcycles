# SPDX-FileCopyrightText: 2011-2022 Blender Foundation (CIE tables)
#
# SPDX-License-Identifier: Apache-2.0

"""Compare a measured diffuse swatch under D65 and a second illuminant.

Call run() from a Python shelf tool. compare_csv() also runs outside Houdini.
CSV columns must include nm, one or more reflectances and a relative light SPD.
"""

from bisect import bisect_left
import csv
import math

# Adapted from Cycles kernel/tables.h, sampled at 380 to 780 nm every 5 nm.
# CIE 1931 2 degree observer https://doi.org/10.25039/CIE.DS.xvudnb9b
# Standard illuminant D65 https://doi.org/10.25039/CIE.DS.hjfjmt59
_OBSERVER = (
    (0.0014, 0.0000, 0.0065, 49.9755),
    (0.0022, 0.0001, 0.0105, 52.3118),
    (0.0042, 0.0001, 0.0201, 54.6482),
    (0.0076, 0.0002, 0.0362, 68.7015),
    (0.0143, 0.0004, 0.0679, 82.7549),
    (0.0232, 0.0006, 0.1102, 87.1204),
    (0.0435, 0.0012, 0.2074, 91.486),
    (0.0776, 0.0022, 0.3713, 92.4589),
    (0.1344, 0.0040, 0.6456, 93.4318),
    (0.2148, 0.0073, 1.0391, 90.057),
    (0.2839, 0.0116, 1.3856, 86.6823),
    (0.3285, 0.0168, 1.6230, 95.7736),
    (0.3483, 0.0230, 1.7471, 104.865),
    (0.3481, 0.0298, 1.7826, 110.936),
    (0.3362, 0.0380, 1.7721, 117.008),
    (0.3187, 0.0480, 1.7441, 117.41),
    (0.2908, 0.0600, 1.6692, 117.812),
    (0.2511, 0.0739, 1.5281, 116.336),
    (0.1954, 0.0910, 1.2876, 114.861),
    (0.1421, 0.1126, 1.0419, 115.392),
    (0.0956, 0.1390, 0.8130, 115.923),
    (0.0580, 0.1693, 0.6162, 112.367),
    (0.0320, 0.2080, 0.4652, 108.811),
    (0.0147, 0.2586, 0.3533, 109.082),
    (0.0049, 0.3230, 0.2720, 109.354),
    (0.0024, 0.4073, 0.2123, 108.578),
    (0.0093, 0.5030, 0.1582, 107.802),
    (0.0291, 0.6082, 0.1117, 106.296),
    (0.0633, 0.7100, 0.0782, 104.79),
    (0.1096, 0.7932, 0.0573, 106.239),
    (0.1655, 0.8620, 0.0422, 107.689),
    (0.2257, 0.9149, 0.0298, 106.047),
    (0.2904, 0.9540, 0.0203, 104.405),
    (0.3597, 0.9803, 0.0134, 104.225),
    (0.4334, 0.9950, 0.0087, 104.046),
    (0.5121, 1.0000, 0.0057, 102.023),
    (0.5945, 0.9950, 0.0039, 100.0),
    (0.6784, 0.9786, 0.0027, 98.1671),
    (0.7621, 0.9520, 0.0021, 96.3342),
    (0.8425, 0.9154, 0.0018, 96.0611),
    (0.9163, 0.8700, 0.0017, 95.788),
    (0.9786, 0.8163, 0.0014, 92.2368),
    (1.0263, 0.7570, 0.0011, 88.6856),
    (1.0567, 0.6949, 0.0010, 89.3459),
    (1.0622, 0.6310, 0.0008, 90.0062),
    (1.0456, 0.5668, 0.0006, 89.8026),
    (1.0026, 0.5030, 0.0003, 89.5991),
    (0.9384, 0.4412, 0.0002, 88.6489),
    (0.8544, 0.3810, 0.0002, 87.6987),
    (0.7514, 0.3210, 0.0001, 85.4936),
    (0.6424, 0.2650, 0.0000, 83.2886),
    (0.5419, 0.2170, 0.0000, 83.4939),
    (0.4479, 0.1750, 0.0000, 83.6992),
    (0.3608, 0.1382, 0.0000, 81.863),
    (0.2835, 0.1070, 0.0000, 80.0268),
    (0.2187, 0.0816, 0.0000, 80.1207),
    (0.1649, 0.0610, 0.0000, 80.2146),
    (0.1212, 0.0446, 0.0000, 81.2462),
    (0.0874, 0.0320, 0.0000, 82.2778),
    (0.0636, 0.0232, 0.0000, 80.281),
    (0.0468, 0.0170, 0.0000, 78.2842),
    (0.0329, 0.0119, 0.0000, 74.0027),
    (0.0227, 0.0082, 0.0000, 69.7213),
    (0.0158, 0.0057, 0.0000, 70.6652),
    (0.0114, 0.0041, 0.0000, 71.6091),
    (0.0081, 0.0029, 0.0000, 72.979),
    (0.0058, 0.0021, 0.0000, 74.349),
    (0.0041, 0.0015, 0.0000, 67.9765),
    (0.0029, 0.0010, 0.0000, 61.604),
    (0.0020, 0.0007, 0.0000, 65.7448),
    (0.0014, 0.0005, 0.0000, 69.8856),
    (0.0010, 0.0004, 0.0000, 72.4863),
    (0.0007, 0.0002, 0.0000, 75.087),
    (0.0005, 0.0002, 0.0000, 69.3398),
    (0.0003, 0.0001, 0.0000, 63.5927),
    (0.0002, 0.0001, 0.0000, 55.0054),
    (0.0002, 0.0001, 0.0000, 46.4182),
    (0.0001, 0.0000, 0.0000, 56.6118),
    (0.0001, 0.0000, 0.0000, 66.8054),
    (0.0001, 0.0000, 0.0000, 65.0941),
    (0.0000, 0.0000, 0.0000, 63.3828),
)
_D65 = tuple(row[3] for row in _OBSERVER)
_XYZ_RGB = ((3.2404542, -1.5371385, -0.4985314),
            (-0.9692660, 1.8760108, 0.0415560),
            (0.0556434, -0.2040259, 1.0572252))


def _header(reader):
    names = [s.strip() for s in next(reader, [])]
    if "nm" not in names or len(names) < 3 or not all(names) or len(set(names)) != len(names):
        raise ValueError("Use unique CSV headers including nm, a reflectance and a light SPD.")
    return names


def _resample(nm, values):
    result = []
    for target in range(380, 781, 5):
        i = bisect_left(nm, target)
        if nm[i] == target:
            result.append(values[i])
        else:
            t = (target - nm[i-1]) / (nm[i] - nm[i-1])
            result.append(values[i-1] * (1-t) + values[i] * t)
    return result


def _swatch(refl, light):
    white_y = sum(row[1] * e for row, e in zip(_OBSERVER, light))
    if not math.isfinite(white_y) or white_y <= 0:
        raise ValueError("The light needs positive, finite luminance on the 5 nm grid.")
    xyz = tuple(sum(row[c] * r * (e / white_y)
                    for row, r, e in zip(_OBSERVER, refl, light)) for c in range(3))
    rgb = tuple(sum(a*b for a, b in zip(row, xyz)) for row in _XYZ_RGB)
    if not all(map(math.isfinite, rgb)):
        raise ValueError("Rescale the light SPD to a moderate range.")
    return {"xyz": xyz, "linear_srgb": rgb}


def read_spectra_csv(path, reflectance, illuminant):
    """Return reflectance, SPD (380–780 nm every 5 nm) and largest source gap in nm."""
    nm, paint, lamp = [], [], []
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        header = _header(reader)
        if len({"nm", reflectance, illuminant}) != 3:
            raise ValueError("Choose different columns for reflectance and light.")
        columns = [header.index(k) for k in ("nm", reflectance, illuminant)]
        for row in reader:
            if not row:
                continue
            try:
                w, r, e = (float(row[i]) for i in columns)
            except (ValueError, IndexError):
                raise ValueError(f"Missing or nonnumeric value on line {reader.line_num}.") from None
            if not all(map(math.isfinite, (w, r, e))) or not 0 <= r <= 1 or e < 0:
                raise ValueError(f"Line {reader.line_num} needs finite nm, reflectance 0–1 "
                                 "and nonnegative light power.")
            if nm and w <= nm[-1]:
                raise ValueError("Wavelengths must be strictly increasing.")
            nm.append(w)
            paint.append(r)
            lamp.append(e)
    if not nm or nm[0] > 380 or nm[-1] < 780:
        raise ValueError("Include the entire 380–780 nm range. No extrapolation is performed.")
    return (tuple(_resample(nm, paint)), tuple(_resample(nm, lamp)),
            max(b-a for a, b in zip(nm, nm[1:])))


def compare_csv(path, reflectance, illuminant):
    """Return two unclipped swatches and the largest input wavelength interval."""
    paint, lamp, gap = read_spectra_csv(path, reflectance, illuminant)
    return {"daylight": _swatch(paint, _D65), "second": _swatch(paint, lamp),
            "max_gap_nm": gap}


def _numbers(values):
    return " ".join(f"{v:.7g}" for v in values)


def report(result, reflectance, illuminant):
    lines = [f"Reflectance: {reflectance}"]
    for name, key in (("Standard D65", "daylight"), (illuminant, "second")):
        swatch = result[key]
        rgb = swatch["linear_srgb"]
        lines.extend(["", name, "XYZ   " + _numbers(swatch["xyz"]),
                      "Linear sRGB   " + _numbers(rgb)])
        if any(v < 0 or v > 1 for v in rgb):
            lines.append("Outside 0–1. Values kept unclipped.")
    lines.extend(["", "Each light normalized to white Y = 1. No chromatic adaptation.",
                  "Use a linear sRGB working space or convert before use.",
                  "These are lit swatches. Using them as albedo can apply light color twice.",
                  "5 nm integration may miss narrow peaks."])
    if result["max_gap_nm"] > 5:
        lines.append(f'Interpolated gaps up to {result["max_gap_nm"]:g} nm.')
    return "\n".join(lines)


def run():
    """Choose a spectrum CSV and optionally copy a swatch or the report."""
    import hou

    title = "Compare Spectral Swatches"
    path = hou.ui.selectFile(title="CSV with nm, reflectance and light SPD", pattern="*.csv",
                             chooser_mode=hou.fileChooserMode.Read)
    if not path:
        return
    path = hou.text.expandString(path)
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            names = _header(csv.reader(f, strict=True))
        names.remove("nm")
        selected = []
        for prompt in ("Pick a reflectance column (0–1)", "Pick a light spectrum to compare with D65"):
            choice = hou.ui.selectFromList(names, exclusive=True, title=title, message=prompt)
            if not choice:
                return
            selected.append(names.pop(choice[0]))
        result = compare_csv(path, *selected)
    except (OSError, ValueError, csv.Error) as exc:
        hou.ui.displayMessage(str(exc), severity=hou.severityType.Error, title=title)
        return
    text = report(result, *selected)
    action = hou.ui.displayMessage(text, title=title, close_choice=3, default_choice=3,
                                   buttons=("Copy D65 RGB", "Copy Second RGB", "Copy Report", "Close"))
    if action in (0, 1):
        hou.ui.copyTextToClipboard(_numbers(result[("daylight", "second")[action]]["linear_srgb"]))
    elif action == 2:
        hou.ui.copyTextToClipboard(text)
    return result
