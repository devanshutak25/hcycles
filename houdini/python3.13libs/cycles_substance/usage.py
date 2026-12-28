# SPDX-License-Identifier: Apache-2.0
"""Interpret Substance output usage without changing its original spelling."""

import re
from typing import NamedTuple


class Usage(NamedTuple):
    port: str
    token: str
    rank: int

    @property
    def kind(self) -> str:
        if self.port == "normal":
            return "vector"
        return "color" if self.port.endswith("_color") else "float"


# Earlier aliases win regardless of archive output order.
_USAGES = {
    "base_color": ("basecolor", "albedo", "diffuse", "diffusecolor"),
    "metalness": ("metallic", "metalness"),
    "specular_roughness": ("roughness", "specularroughness", "glossiness", "gloss"),
    "specular_color": ("specularcolor", "specular"),
    "opacity": ("opacity", "alpha"),
    "emission_color": ("emissive", "emission", "emissivecolor", "emissioncolor"),
    "normal": ("normalgl", "normalopengl", "normaldx", "normaldirectx", "normal", "normalmap"),
    "displacement": ("displacement", "height"),
    "transmission": ("transmission", "transmissive"),
    "subsurface": ("subsurface", "scattering"),
    "subsurface_color": ("subsurfacecolor", "scatteringcolor"),
    "coat": ("coat", "clearcoat"),
    "coat_roughness": ("coatroughness", "clearcoatroughness"),
    "specular_anisotropy": ("anisotropylevel", "anisotropy"),
    "specular_rotation": ("anisotropyangle",),
}
_BY_TOKEN = {
    token: Usage(port, token, rank)
    for port, aliases in _USAGES.items()
    for rank, token in enumerate(aliases)
}


def resolve(usage: str) -> Usage | None:
    """Return the matching alias or None for an unmapped archive output."""
    return _BY_TOKEN.get(re.sub("[^a-z0-9]", "", usage.lower()))
