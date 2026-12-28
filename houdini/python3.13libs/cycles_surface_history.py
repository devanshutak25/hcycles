"""Conservative preview correspondence for static surfaces in previous-frame space.

Supply complete triangle sets for each stable chart, including overlapping faces.
Use distinct chart IDs across seams and invalidate on lighting or camera cuts.
All positions and positive linear depths use the same scene units. Face winding
must be consistent. This linear scan is intended for small charts.
"""
from dataclasses import dataclass
from math import dist, hypot, isfinite, sumprod

from cycles_preview_revision import HistoryRevision, validate_generations


@dataclass(frozen=True, slots=True)
class TemporalState:
    """Per-object motion epoch and path contributions for one observation.

    Advance motion on transform or deformation changes, even for subpixel
    movement. Only explicitly opaque, non-reflective paths are reusable.
    """
    motion: int
    reflection: float
    opacity: float

    def __post_init__(self):
        validate_generations(self.motion)
        for value in (self.reflection, self.opacity):
            if type(value) not in (int, float) or not 0 <= value <= 1:
                raise ValueError("expected a path fraction in [0, 1]")


@dataclass(frozen=True)
class Hit:
    object_id: int
    generation: int
    chart: int
    material: int
    face: int
    position: tuple
    normal: tuple
    depth: float
    revision: HistoryRevision | None = None
    temporal: TemporalState | None = None


@dataclass(frozen=True)
class Triangle:
    face: int
    uv: tuple
    positions: tuple


@dataclass(frozen=True)
class Chart:
    object_id: int
    current_generation: int
    previous_generation: int
    chart: int
    current: tuple[Triangle, ...]
    previous: tuple[Triangle, ...]


@dataclass(frozen=True)
class Match:
    face: int
    weights: tuple | None  # None for direct reuse of the same primitive.


def _area(a, b, c):
    return ((b[0] - a[0]) * (c[1] - a[1])
            - (b[1] - a[1]) * (c[0] - a[0]))


def _inside(weights):
    return (len(weights) == 3 and abs(sum(weights) - 1) <= 1e-9
            and all(-1e-9 <= w <= 1 + 1e-9 for w in weights))


def _point(weights, vertices):
    return tuple(sumprod(weights, axis) for axis in zip(*vertices))


def _normal(vertices):
    a, b, c = vertices
    x, y, z = (v - u for u, v in zip(a, b))
    i, j, k = (v - u for u, v in zip(a, c))
    n = (y*k - z*j, z*i - x*k, x*j - y*i)
    length = hypot(*n)
    if not isfinite(length) or length == 0:
        return None
    return tuple(v / length for v in n)


def _unique(triangles, uv, hit):
    result = None
    for tri in triangles:
        a, b, c = tri.uv
        area = _area(a, b, c)
        if not isfinite(area) or abs(area) < 1e-12:
            return None
        weights = (_area(uv, b, c) / area, _area(a, uv, c) / area,
                   _area(a, b, uv) / area)
        if not _inside(weights):
            continue
        # A split seam can leave only one UV candidate on a shared 3D edge.
        # Without adjacency metadata even an exterior edge is uncertain.
        if min(weights) <= 1e-9:
            return None
        # Never resolve an overlap by picking the closest sheet or first face.
        if result is not None or tri.face != hit.face:
            return None
        point = _point(weights, tri.positions)
        normal = _normal(tri.positions)
        if normal is None or not dist(point, hit.position) <= 0.001:
            return None
        result = weights, point, normal, area > 0
    return result


def lookup(current, previous, weights=None, chart=None, *, cut=False):
    """Return a previous-face Match or None. weights are current barycentrics.

    Stamp both hits or supply cut for global changes on unstamped pairs.
    Supplying temporal state on either hit requires safe states on both.
    """
    if cut or current.revision != previous.revision:
        return None
    if current.revision is not None and not isinstance(current.revision, HistoryRevision):
        return None
    # A matching primary face cannot establish secondary visibility. Apply
    # this before both direct reuse and chart remapping.
    state = current.temporal
    if state is not None or previous.temporal is not None:
        if (not isinstance(state, TemporalState) or state != previous.temporal
                or state.reflection != 0 or state.opacity != 1):
            return None
    if (current.object_id, current.chart, current.material) != (
            previous.object_id, previous.chart, previous.material):
        return None
    for hit in (current, previous):
        if not (isfinite(hit.depth) and hit.depth > 0
                and abs(hypot(*hit.normal) - 1) <= 1e-4):
            return None
    if not (abs(current.depth - previous.depth) <= 0.001
            and dist(current.normal, previous.normal) <= 0.1
            and dist(current.position, previous.position) <= 0.001):
        return None
    if current.generation == previous.generation:
        return Match(previous.face, None) if current.face == previous.face else None
    if chart is None or weights is None or not _inside(weights):
        return None
    if (chart.object_id, chart.current_generation, chart.previous_generation,
            chart.chart) != (current.object_id, current.generation,
                             previous.generation, current.chart):
        return None
    sources = [t for t in chart.current if t.face == current.face]
    if len(sources) != 1:
        return None
    uv = _point(weights, sources[0].uv)
    source = _unique(chart.current, uv, current)
    target = _unique(chart.previous, uv, previous)
    if source is None or target is None:
        return None
    old_weights, point, normal, orientation = target
    if not (orientation == source[3] and dist(normal, source[2]) <= 0.1
            and dist(point, current.position) <= 0.001
            and dist(point, source[1]) <= 0.001):
        return None
    return Match(previous.face, old_weights)
