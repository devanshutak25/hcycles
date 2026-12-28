"""Single-threaded preview of linear internal scattering in one repeated asset.

Each input bin represents a local surface patch and incident direction. Supply
fresh incident RGB flux per bin per rigid instance, including distance falloff,
external visibility and quadrature weights. Output bins identify local exit
patches and view directions. Only internal transport is shared. Use ordinary
tracing for unsupported transforms, unresolved lighting, finals, picks and AOVs.
"""

from dataclasses import dataclass
from math import isfinite
from operator import index
from struct import Struct

from cycles_preview_revision import validate_generations


_RGB = Struct("<3f")


@dataclass(frozen=True)
class Revision:
    asset: str
    geometry: int  # Includes deformation.
    material: int
    basis: int  # Patch/direction layout, normalization and bake settings.

    def __post_init__(self):
        # Lighting and camera vary per query, independent of the local bake.
        validate_generations(self.geometry, self.material, self.basis)


class AssetTransport:
    """One dense table shared by all copies. Budget covers packed payload only."""

    def __init__(self, max_bytes):
        self._limit = index(max_bytes)
        if self._limit < 0:
            raise ValueError("Negative storage budget")
        self.invalidate()

    def invalidate(self):
        self._revision = None
        self._data = bytearray()
        self._inputs = self._outputs = 0

    @property
    def storage_bytes(self):
        return len(self._data)

    def prepare(self, revision, inputs, outputs, response, *, instances):
        """Bake once using response(exit, entry) for unit white incident flux.

        The caller supplies independent per-channel transport coefficients.
        Missing or invalid coefficients cancel the entire bake. Programming
        errors in the callback propagate with the old table already discarded.
        """
        inputs, outputs = index(inputs), index(outputs)
        if not isinstance(revision, Revision) or min(inputs, outputs) < 1:
            raise ValueError("Expected a revision and positive bin counts")
        if (revision, inputs, outputs) == (self._revision, self._inputs, self._outputs):
            return True
        self.invalidate()
        size = inputs * outputs * _RGB.size
        if index(instances) < 2 or size > self._limit:
            return False
        data = bytearray(size)
        offset = 0
        for out in range(outputs):
            for entry in range(inputs):
                rgb = response(out, entry)
                if rgb is None or len(rgb) != 3 or not all(
                        isfinite(v) and v >= 0 for v in rgb):
                    return False
                try:
                    _RGB.pack_into(data, offset, *rgb)
                except OverflowError:
                    return False
                offset += _RGB.size
        self._data = data
        self._inputs, self._outputs = inputs, outputs
        self._revision = revision
        return True

    def preview(self, revision, exit_bin, incident):
        """Return RGB or None to trace. None in incident means unknown, not black."""
        if revision != self._revision:
            self.invalidate()
            return None
        if (exit_bin is None or not 0 <= index(exit_bin) < self._outputs
                or incident is None or len(incident) != self._inputs):
            return None
        offset = index(exit_bin) * self._inputs * _RGB.size
        result = [0.0, 0.0, 0.0]
        for flux in incident:
            if flux is None or len(flux) != 3:
                return None
            weights = _RGB.unpack_from(self._data, offset)
            for channel, value in enumerate(flux):
                if not isfinite(value) or value < 0:
                    return None
                result[channel] += value * weights[channel]
            offset += _RGB.size
        return tuple(result) if all(map(isfinite, result)) else None


def break_even_instances(*, setup_ns, trace_ns, lookup_ns):
    """First copy count covering incremental setup, or None without savings.

    Use integer costs per equivalent instance against instanced path tracing.
    Include incident sampling, lookup misses and fallback tracing in lookup_ns.
    Shared geometry and acceleration storage cancel. Add storage_bytes to the
    tracing baseline since fallback still requires it. Recount after each bake.
    """
    setup, trace, lookup = map(index, (setup_ns, trace_ns, lookup_ns))
    if min(setup, trace, lookup) < 0:
        raise ValueError("Negative cost")
    savings = trace - lookup
    return None if savings <= 0 else max(2, (setup + savings - 1) // savings)
