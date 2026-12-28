# SPDX-License-Identifier: Apache-2.0
"""Offline, scene-linear ACEScg swatches on the S107 5 nm observer grid."""

import math

from cycles_spectral_sampling import D65, NM, swatch

# ISO/CIE 11664-2, standard illuminant A, relative power 100 at 560 nm.
_A_SCALE = 1.435e7 / 2848
A = tuple(100 * (560 / nm)**5 * math.expm1(_A_SCALE / 560)
          / math.expm1(_A_SCALE / nm) for nm in NM)
E = (100.0,) * len(NM)
ILLUMINANTS = {"D65": D65, "A": A, "E": E}

# ACES white xy = (0.32168, 0.33767), normalized to Y = 1.
ACES_WHITE = (0.32168 / 0.33767, 1.0, 0.34065 / 0.33767)
_XYZ_TO_AP1 = (
    (1.6410233797, -0.3248032942, -0.2364246952),
    (-0.6636628587, 1.6153315917, 0.0167563477),
    (0.0117218943, -0.0082844420, 0.9883948585),
)
_BRADFORD = (
    (0.8951, 0.2664, -0.1614),
    (-0.7502, 1.7135, 0.0367),
    (0.0389, -0.0685, 1.0296),
)
_BRADFORD_INV = (
    (0.9869929055, -0.1470542564, 0.1599626517),
    (0.4323052697, 0.5183602715, 0.0492912282),
    (-0.0085286646, 0.0400428217, 0.9684866958),
)


def _triple(values):
    values = tuple(values)
    if len(values) != 3 or not all(map(math.isfinite, values)):
        raise ValueError("Expected three finite components.")
    return values


def _transform(matrix, values):
    x, y, z = _triple(values)
    return _triple(a*x + b*y + c*z for a, b, c in matrix)


def _white_response(white):
    x, y, z = _triple(white)
    if min(x, y, z) <= 0:
        raise ValueError("White XYZ must be positive.")
    response = _transform(_BRADFORD, (x/y, 1, z/y))
    if min(response) <= 0:
        raise ValueError("White must have positive Bradford responses.")
    return response


def adapt_xyz(xyz, source_white, target_white=ACES_WHITE):
    """Bradford adaptation between XYZ whites, each normalized independently."""
    source = _white_response(source_white)
    target = _white_response(target_white)
    cones = _transform(_BRADFORD, xyz)
    return _transform(_BRADFORD_INV, (v * (t/s) for v, s, t in zip(cones, source, target)))


def xyz_to_acescg(xyz, source_white=None):
    """Convert XYZ to unclipped AP1. Supply an XYZ white to adapt to ACES."""
    if source_white is not None:
        xyz = adapt_xyz(xyz, source_white)
    return _transform(_XYZ_TO_AP1, xyz)


def _light(illuminant):
    if isinstance(illuminant, str):
        try:
            return ILLUMINANTS[illuminant.upper()]
        except KeyError:
            raise ValueError("Use D65, A, E or a sampled SPD.") from None
    return tuple(illuminant)


def white_xyz(illuminant="D65"):
    """Integrate the perfect diffuser using the same observer as the swatch."""
    return swatch((1.0,) * len(NM), _light(illuminant))["xyz"]


def spectral_to_acescg(reflectance, illuminant="D65", *, adapt=True):
    """Return AP1 RGB for 81 reflectances and a named or sampled light, white Y=1."""
    light = _light(illuminant)
    xyz = swatch(reflectance, light)["xyz"]
    return xyz_to_acescg(xyz, white_xyz(light) if adapt else None)
