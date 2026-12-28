# SPDX-License-Identifier: Apache-2.0
"""Offline spectrum imports and catalog glass fits for cycles_spectral_sampling."""

import csv
import math
from types import MappingProxyType
from typing import NamedTuple

from cycles_spectral import _resample
from cycles_spectral_sampling import BK7, NM, XYZ, sellmeier_ior


class Spectrum(NamedTuple):
    name: str
    kind: str
    source: str
    samples: tuple[float, ...]
    source_range_nm: tuple[float, float]
    max_gap_nm: float

    def packet(self, wavelengths):
        """Gather samples in sample_wavelengths order, including repeated lanes."""
        return tuple(self.samples[w.index] for w in wavelengths)


def load_spectrum(path, column, kind, *, source):
    """Import one named CSV column, retaining caller-supplied attribution and sampling limits."""
    if kind not in ("reflectance", "illuminant"):
        raise ValueError("Expected reflectance or illuminant.")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Supply the measurement or reference source.")
    nm, values = [], []
    with open(path, encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        names = [s.strip() for s in next(reader, [])]
        if ("nm" not in names or column == "nm" or column not in names
                or not all(names) or len(set(names)) != len(names)):
            raise ValueError("Expected unique headers including nm and the selected spectrum.")
        x, y = names.index("nm"), names.index(column)
        for row in reader:
            if not row:
                continue
            try:
                w, value = float(row[x]), float(row[y])
            except (ValueError, IndexError):
                raise ValueError(f"Missing or nonnumeric sample on line {reader.line_num}.") from None
            if not math.isfinite(w) or w <= 0 or (nm and w <= nm[-1]):
                raise ValueError("Wavelengths must be finite, positive and strictly increasing.")
            if not math.isfinite(value) or value < 0 or (kind == "reflectance" and value > 1):
                raise ValueError(f"Invalid {kind} on line {reader.line_num}.")
            nm.append(w)
            values.append(value)
    if not nm or nm[0] > NM[0] or nm[-1] < NM[-1]:
        raise ValueError("Cover 380–780 nm without extrapolation.")
    samples = tuple(_resample(nm, values))
    if kind == "illuminant":
        white_y = sum(v * row[1] for v, row in zip(samples, XYZ))
        if not math.isfinite(white_y) or white_y <= 0:
            raise ValueError("Need positive finite illuminant luminance on the observer grid.")
    return Spectrum(column, kind, source.strip(), samples, (nm[0], nm[-1]),
                    max(b - a for a, b in zip(nm, nm[1:])))


class Glass(NamedTuple):
    name: str
    coefficients: tuple[tuple[float, float], ...]
    fit_range_nm: tuple[float, float]
    source: str

    def ior(self, nm):
        """Real index on the intersection of the catalog and observer ranges."""
        if not self.fit_range_nm[0] <= nm <= self.fit_range_nm[1]:
            raise ValueError(f"Outside the {self.name} fit range.")
        return sellmeier_ior(nm, self.coefficients)

    def grid(self):
        return tuple(self.ior(nm) for nm in NM)


# SCHOTT Zemax catalog 2017-01-20b, formula 2, B dimensionless and C in µm².
_SCHOTT = ("https://github.com/polyanskiy/refractiveindex.info-database/blob/master/"
           "database/data/specs/schott/optical/")
GLASSES = MappingProxyType({
    "N-BK7": Glass("N-BK7", BK7, (300, 2500), _SCHOTT + "N-BK7.yml"),
    "N-SF11": Glass("N-SF11", ((1.73759695, .013188707), (.313747346, .0623068142),
                              (1.89878101, 155.23629)), (370, 2500), _SCHOTT + "N-SF11.yml"),
})
