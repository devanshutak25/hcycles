# SPDX-License-Identifier: Apache-2.0
"""Small CPU research reference for independent spectral camera paths in air."""
from dataclasses import dataclass
from math import cos, dist, exp, fsum, hypot, inf, isfinite, sin, sqrt, tau
from random import Random
from typing import NamedTuple

from cycles_spectral_color import white_xyz, xyz_to_acescg
from cycles_spectral_library import GLASSES
from cycles_spectral_sampling import D65, NM, XYZ, sample_wavelengths

BLACK = (0.,) * len(NM)
_WHITE_Y = fsum(e * xyz[1] for e, xyz in zip(D65, XYZ))
_EPS = 1.e-8  # metres, also the minimum feature separation assumed below


def _samples(values, limit=inf):
    values = tuple(values)
    if len(values) != len(NM) or any(not isfinite(x) or not 0 <= x <= limit for x in values):
        raise ValueError("Expected 81 nonnegative finite samples, reflectance at most one")
    return values


def _vec(values):
    v = tuple(values)
    if len(v) != 3 or not all(map(isfinite, v)):
        raise ValueError("Expected three finite coordinates")
    return v


def _unit(v):
    length = hypot(*v)
    if length == 0 or not isfinite(length):
        raise ValueError("Direction must have positive finite length")
    return tuple(x / length for x in v)


def _dot(a, b):
    return fsum(x*y for x, y in zip(a, b))


def _add(a, b, scale):
    return tuple(x + scale*y for x, y in zip(a, b))


def _cross(a, b):
    x, y, z = a
    i, j, k = b
    return y*k-z*j, z*i-x*k, x*j-y*i


@dataclass(frozen=True)
class Sphere:
    """A Lambertian emitter/reflector or a smooth dielectric. Distances in metres."""
    center: tuple
    radius: float
    reflectance: tuple = BLACK
    emission: tuple = BLACK
    glass: str | None = None
    absorption: tuple = BLACK  # Napierian extinction per metre

    def __post_init__(self):
        if not isfinite(self.radius) or self.radius <= _EPS:
            raise ValueError("Invalid sphere radius")
        object.__setattr__(self, "center", _vec(self.center))
        object.__setattr__(self, "reflectance", _samples(self.reflectance, 1.))
        object.__setattr__(self, "emission", _samples(self.emission))
        object.__setattr__(self, "absorption", _samples(self.absorption))
        if self.glass is None:
            if any(self.absorption):
                raise ValueError("Absorption requires a glass")
        elif self.glass not in GLASSES or any(self.reflectance) or any(self.emission):
            raise ValueError("Use a catalog glass with no diffuse or emission component")


class Path(NamedTuple):
    radiance: float
    direction: tuple
    bounces: int
    truncated: bool


class Estimate(NamedTuple):
    xyz: tuple
    acescg: tuple
    paths: int
    truncated: int


def _hit(origin, ray, spheres):
    nearest, surface = inf, None
    for sphere in spheres:
        to_center = _add(sphere.center, origin, -1)
        projection = _dot(to_center, ray)
        perpendicular = _add(to_center, ray, -projection)
        delta = sphere.radius**2 - _dot(perpendicular, perpendicular)
        if delta <= 0:
            continue
        half_chord = sqrt(delta)
        distance = projection - half_chord
        if distance <= _EPS:
            distance = projection + half_chord
        if _EPS < distance < nearest:
            nearest, surface = distance, sphere
    return nearest, surface


def _cosine(normal, rng):
    axis = (1, 0, 0) if abs(normal[0]) < .9 else (0, 1, 0)
    tangent = _unit(_cross(axis, normal))
    u, phi = rng.random(), tau*rng.random()
    radial, vertical = sqrt(u), sqrt(1-u)
    return _unit(tuple(radial*(cos(phi)*x + sin(phi)*y) + vertical*z
                       for x, y, z in zip(tangent, _cross(normal, tangent), normal)))


def _dielectric(ray, normal, eta, rng):
    """normal faces the incident medium. eta = n_incident / n_transmitted."""
    ci = min(1., max(0., -_dot(ray, normal)))
    ct2 = 1 - eta**2 * (1 - ci**2)
    if ct2 > 0:
        ct = sqrt(ct2)
        rs = (eta*ci - ct) / (eta*ci + ct)
        rp = (ci - eta*ct) / (ci + eta*ct)
        fresnel = .5*(rs*rs + rp*rp)
        if rng.random() >= fresnel:
            return _unit(tuple(eta*d + (eta*ci - ct)*n for d, n in zip(ray, normal))), True
    return _unit(_add(ray, normal, 2*ci)), False


@dataclass(frozen=True)
class Scene:
    """A homogeneous sky and disjoint spheres. Cameras must start in air."""
    spheres: tuple = ()
    sky: tuple = D65

    def __post_init__(self):
        object.__setattr__(self, "sky", _samples(self.sky))
        object.__setattr__(self, "spheres", tuple(self.spheres))
        for i, sphere in enumerate(self.spheres):
            for other in self.spheres[:i]:
                if dist(sphere.center, other.center) <= sphere.radius + other.radius + _EPS:
                    raise ValueError("Spheres must be separated and non-nested")

    def trace(self, origin, direction, nm, *, rng, max_bounces=16):
        """One stochastic path at a grid wavelength. No observer weighting yet."""
        origin, ray = _vec(origin), _unit(_vec(direction))
        if type(max_bounces) is not int or max_bounces < 0:
            raise ValueError("Use a nonnegative integer bounce limit")
        if any(dist(origin, s.center) <= s.radius + _EPS for s in self.spheres):
            raise ValueError("Start the camera in air, away from interfaces")
        i = NM.index(nm)
        medium = None
        radiance, weight = 0., 1.
        for bounce in range(max_bounces + 1):
            length, surface = _hit(origin, ray, self.spheres)
            if surface is None:
                return Path(radiance + weight*self.sky[i], ray, bounce, False)
            if medium is not None:
                weight *= exp(-medium.absorption[i]*length)
            radiance += weight*surface.emission[i]
            if not weight or (surface.glass is None and not surface.reflectance[i]):
                return Path(radiance, ray, bounce, False)
            if bounce == max_bounces:
                return Path(radiance, ray, bounce, True)
            origin = _add(origin, ray, length)
            normal = _unit(_add(origin, surface.center, -1.))
            if surface.glass is None:
                # Lambertian BRDF times projected cosine divided by cosine PDF.
                weight *= surface.reflectance[i]
                ray = _cosine(normal, rng)
            else:
                n = GLASSES[surface.glass].ior(nm)
                exiting = medium is surface
                if exiting:
                    normal = tuple(-x for x in normal)
                eta = n if exiting else 1/n
                ray, transmitted = _dielectric(ray, normal, eta, rng)
                if transmitted:
                    # Fresnel cancels against branch probability. The radiance
                    # Jacobians cancel over each completed glass crossing.
                    weight *= eta*eta
                    medium = None if exiting else surface

    def estimate(self, origin, direction, *, packets=64, lanes=4, seed=0, max_bounces=16):
        """Average CIE importance samples with a fixed D65 exposure and white."""
        if type(packets) is not int or packets < 1:
            raise ValueError("Use a positive integer packet count")
        rng = Random(seed)
        origin, direction = _vec(origin), _vec(direction)
        total = [0., 0., 0.]
        truncated = 0
        for _ in range(packets):
            for wave in sample_wavelengths(rng.random(), lanes):
                path = self.trace(origin, direction, wave.nm, rng=rng, max_bounces=max_bounces)
                truncated += path.truncated
                scale = path.radiance / (wave.pmf * _WHITE_Y)
                for k, response in enumerate(XYZ[wave.index]):
                    total[k] += scale*response
        count = packets*lanes
        xyz = tuple(v/count for v in total)
        return Estimate(xyz, xyz_to_acescg(xyz, white_xyz("D65")), count, truncated)
