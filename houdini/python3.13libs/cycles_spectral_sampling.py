# SPDX-License-Identifier: Apache-2.0
"""Opt-in offline spectral sampling on the cycles_spectral observer grid."""

from bisect import bisect_right
from itertools import accumulate
import math
from typing import NamedTuple

from cycles_spectral import _OBSERVER, _D65, _swatch, read_spectra_csv

NM = tuple(range(380, 781, 5))
D65 = _D65
XYZ = tuple(row[:3] for row in _OBSERVER)
# Omit zero-response bins from the inverse CDF, including its upper boundary.
_ACTIVE = tuple(i for i, row in enumerate(XYZ) if sum(row))
_CDF = tuple(accumulate(sum(XYZ[i]) for i in _ACTIVE))
PMF = tuple(sum(row) / _CDF[-1] for row in XYZ)


class Wavelength(NamedTuple):
    index: int
    nm: int
    pmf: float


def sample_wavelengths(u, lanes=4):
    """Rotate equally spaced CDF samples by a caller-supplied uniform u in [0,1)."""
    if not 0 <= u < 1 or type(lanes) is not int or lanes < 1:
        raise ValueError("Use 0 <= u < 1 and a positive integer lane count.")
    packet = []
    for lane in range(lanes):
        target = ((u + lane / lanes) % 1) * _CDF[-1]
        i = _ACTIVE[min(bisect_right(_CDF, target), len(_ACTIVE) - 1)]
        packet.append(Wavelength(i, NM[i], PMF[i]))
    return tuple(packet)


def _grid(values, upper=math.inf):
    values = tuple(values)
    if len(values) != len(NM) or not all(math.isfinite(x) and 0 <= x <= upper for x in values):
        raise ValueError("Expected 81 finite nonnegative samples, reflectance at most 1.")
    return values


def swatch(reflectance, light=D65):
    """Exact grid comparison for arrays ordered like NM, with white Y = 1."""
    return _swatch(_grid(reflectance, 1), _grid(light))


def estimate_xyz(packet, throughput, light=D65):
    """Estimate white-normalized XYZ. Supply one path multiplier per retained lane."""
    light = _grid(light)
    white_y = math.fsum(row[1] * e for row, e in zip(XYZ, light))
    if white_y <= 0 or not packet:
        raise ValueError("Need positive white luminance and at least one wavelength.")
    terms = []
    for lane, value in zip(packet, throughput, strict=True):
        if not math.isfinite(value) or value < 0:
            raise ValueError("Throughput must be finite and nonnegative.")
        weight = value * (light[lane.index] / white_y) / lane.pmf
        terms.append(tuple(weight * c for c in XYZ[lane.index]))
    return tuple(math.fsum(channel) / len(packet) for channel in zip(*terms))


# SCHOTT N-BK7 fit from test/s104/spectral/reference.py. C is in micrometers squared.
BK7 = ((1.03961212, .00600069867), (.231792344, .0200179144), (1.01046945, 103.560653))


def sellmeier_ior(nm, coefficients=BK7):
    """Visible-band refractive index from (B, C) pairs."""
    coefficients = tuple(coefficients)
    if not NM[0] <= nm <= NM[-1] or not coefficients:
        raise ValueError("Supply a visible wavelength (380–780 nm) and Sellmeier pairs.")
    squared = (nm / 1000) ** 2
    n2 = 1.0
    for b, c in coefficients:
        if not math.isfinite(b) or not math.isfinite(c):
            raise ValueError("Use finite Sellmeier coefficients.")
        if squared == c:
            raise ValueError("Sellmeier pole at requested wavelength.")
        n2 += b * squared / (squared - c)
    if not math.isfinite(n2) or n2 <= 0:
        raise ValueError("Invalid squared refractive index.")
    return math.sqrt(n2)


def refract_degrees(incident, n_from, n_to):
    """Snell angle relative to the normal, or None for total internal reflection."""
    if not -90 <= incident <= 90 or not all(math.isfinite(n) and n > 0 for n in (n_from, n_to)):
        raise ValueError("Use signed angles within ±90 degrees and positive finite indices.")
    sine = math.sin(math.radians(incident)) * n_from / n_to
    return None if abs(sine) > 1 else math.degrees(math.asin(sine))
