"""Directional water caustics on a periodic square, in metres. CPU reference."""
import argparse
from pathlib import Path
import time

import numpy as np
import OpenImageIO as oiio


def heightfield(args):
    if args.height:
        image = oiio.ImageBuf(str(args.height))
        if not image.read():
            raise ValueError(image.geterror())
        h = image.get_pixels(oiio.FLOAT)[:, :, 0].astype(float)
        if min(h.shape) < 2 or not np.isfinite(h).all():
            raise ValueError("Need a finite 2D height map")
        return (h - h.mean()) * args.amplitude
    y, x = np.indices((args.grid, args.grid)) * (2*np.pi / args.grid)
    waves = [(3, 1, .44), (-2, 4, .3), (5, 4, .16), (7, -5, .10)]
    return args.amplitude * sum(w*np.sin(i*x + j*y - args.time*np.sqrt(
        9.81 * 2*np.pi*np.hypot(i, j)/args.size)) for i, j, w in waves)


def trace(a):
    h = heightfield(a)
    rows, cols = h.shape
    slope = np.tan(np.deg2rad(a.angle))
    if h.min() <= a.rise - a.depth:
        raise ValueError("Water intersects receiver")
    if abs(slope)*np.abs(np.roll(h, -1, 0)-h).max()*rows/a.size >= 1:
        raise ValueError("Possible self-shadowing. Reduce angle or wave amplitude.")
    # Uniform ray labels at z=0. Incoming direction is (0,sin(theta),-cos(theta)).
    y, x = (np.indices((a.grid, a.grid)) + .5) * (a.size/a.grid)
    u = x * cols/a.size - .5
    i = np.floor(u).astype(int)
    du = u-i
    left, right = i % cols, (i+1) % cols

    def sample(z):
        v = (y - slope*z)*rows/a.size - .5
        j = np.floor(v).astype(int)
        dv = v-j
        lo, hi = j % rows, (j+1) % rows
        bottom = h[lo, left]*(1-du) + h[lo, right]*du
        top = h[hi, left]*(1-du) + h[hi, right]*du
        return bottom*(1-dv) + top*dv

    z = sample(0)
    for _ in range(12):
        next_z = sample(z)
        if np.max(abs(next_z-z)) < 1e-8:
            break
        z = next_z
    else:
        low, high = h.min(), h.max()
        for _ in range(30):
            z = (low+high)*.5
            below = sample(z) > z
            low, high = np.where(below, z, low), np.where(below, high, z)
    y -= slope*z

    def derivative(field, axis, scale):
        return (np.roll(field, -1, axis)-np.roll(field, 1, axis)) * (.5*scale)

    # Derivatives in the ray-label domain, transformed back to world space.
    zy = derivative(z, 0, a.grid/a.size)
    jac = 1-slope*zy
    zx = derivative(z, 1, a.grid/a.size)/jac
    zy /= jac
    nz = 1/np.sqrt(1+zx*zx+zy*zy)
    cosine = 1/np.hypot(1, slope)
    ci = (1 + slope*zy)*cosine*nz
    ct = np.sqrt(1-(1-ci*ci)/a.ior**2)
    k = (ct-ci/a.ior)*nz
    down = cosine/a.ior+k
    dx, dy = k*zx/down, (slope*cosine/a.ior+k*zy)/down
    rs = (ci-a.ior*ct)/(ci+a.ior*ct)
    rp = (a.ior*ci-ct)/(a.ior*ci+ct)
    flux = a.sun*cosine*(a.size/a.grid)**2 * (1-.5*(rs**2+rp**2))

    hits = []
    for level in (0, a.rise):
        distance = z+a.depth-level
        # Differentiate each continuous hit plane before receiver selection.
        displacement = np.array([dx*distance, dy*distance-slope*z])*a.res/a.size
        jx = derivative(displacement, 2, 1)
        jy = derivative(displacement, 1, 1)
        jx[0] += a.res/a.grid
        jy[1] += a.res/a.grid
        hits.append((x+dx*distance, y+dy*distance, jx, jy))
    floor, top = hits
    raised = (top[0] % a.size >= a.step*a.size) & (a.rise > 0)
    wall = (~raised) & (np.floor(top[0]/a.size) != np.floor(floor[0]/a.size))
    wall |= (~raised) & (floor[0] % a.size >= a.step*a.size) & (a.rise > 0)
    hit = [np.where(raised, t, f) for t, f in zip(top, floor)]
    return hit, flux, raised, wall


def splat(a, hit, flux, raised, wall):
    x, y, jx, jy = hit
    r = a.res
    # Elliptical Gaussian covariance from both ray differentials plus pixel filter.
    xx, yy = (jx*jx+jy*jy)*a.blur**2 + .35**2
    xy = (jx[0]*jx[1]+jy[0]*jy[1])*a.blur**2
    if a.round:
        xx = yy = (xx+yy)*.5
        xy = np.zeros_like(xx)
    det = xx*yy-xy*xy
    fields = [x*r/a.size-.5, y*r/a.size-.5, yy/det, xx/det, -2*xy/det,
              flux, raised]
    px, py, aa, bb, ab, power, upper = [v[~wall] for v in fields]
    receiver = ((np.arange(r)+.5) >= a.step*r) & (a.rise > 0)
    out = np.zeros(r*r)
    # Bound temporary allocations even for stretched footprints.
    radii = np.ceil(3*np.sqrt(np.maximum(xx, yy)[~wall])).astype(int)
    if radii.max(initial=0) > 128:
        raise ValueError("Footprint too large. Increase grid or reduce blur.")
    for radius in np.unique(radii):
        ids = np.flatnonzero(radii == radius)
        oy, ox = np.mgrid[-radius:radius+1, -radius:radius+1].reshape(2, -1)
        batch = max(1, 250000//ox.size)
        for start in range(0, len(ids), batch):
            p = ids[start:start+batch, None]
            ix = np.rint(px[p]).astype(int)+ox
            iy = np.rint(py[p]).astype(int)+oy
            u, v = ix-px[p], iy-py[p]
            d = aa[p]*u*u+bb[p]*v*v+ab[p]*u*v
            ix %= r
            valid = receiver[ix] == upper[p]
            weights = np.where(valid & (d <= 9), np.exp(-.5*d), 0.)
            norm = weights.sum(axis=1, keepdims=True)
            if np.any(norm == 0):
                raise ValueError("Unresolved receiver edge. Align step to pixel boundary.")
            weights *= power[p]/norm
            indices = (iy % r)*r+ix
            if r*r <= 4*indices.size:
                out += np.bincount(indices.ravel(), weights.ravel(), minlength=r*r)
            else:
                np.add.at(out, indices, weights)
    return out.reshape(r, r)*(r/a.size)**2


def render(a):
    start = time.perf_counter()
    hit, flux, raised, wall = trace(a)
    mid = time.perf_counter()
    result = splat(a, hit, flux, raised, wall)
    end = time.perf_counter()
    return result, dict(trace_ms=(mid-start)*1000, splat_ms=(end-mid)*1000,
                        transmitted=flux.sum(), wall=flux[wall].sum(),
                        deposited=result.mean()*a.size**2)


def export(path, result, tint):
    rgb = np.ascontiguousarray(result[:, :, None]*np.array(tint), dtype=np.float32)
    spec = oiio.ImageSpec(rgb.shape[1], rgb.shape[0], 3, oiio.FLOAT)
    spec.attribute("compression", "zip")
    writer = oiio.ImageOutput.create(str(path))
    if not writer:
        raise RuntimeError(oiio.geterror())
    if not writer.open(str(path), spec):
        raise RuntimeError(writer.geterror())
    try:
        if not writer.write_image(rgb):
            raise RuntimeError(writer.geterror())
    finally:
        if not writer.close():
            raise RuntimeError(writer.geterror())


def options(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("water.exr"))
    p.add_argument("--height", type=Path, help="Periodic height image, raw first channel")
    p.add_argument("--grid", type=int, default=128)
    p.add_argument("--res", type=int, default=512)
    for name, default in dict(size=6, depth=2, rise=0, step=.5, time=0,
                              amplitude=.075, angle=20, ior=1.333, sun=1,
                              blur=.45).items():
        p.add_argument("--"+name, type=float, default=default)
    p.add_argument("--tint", nargs=3, type=float, default=(1, 1, 1))
    p.add_argument("--round", action="store_true", help="Isotropic comparison")
    a = p.parse_args(argv)
    if not (a.grid >= 4 and a.res >= 2 and a.size > 0 and a.depth > a.rise >= 0
            and 0 < a.step < 1 and abs(a.angle) < 90 and a.ior > 1
            and a.sun >= 0 and a.blur > 0 and min(a.tint) >= 0
            and a.out.suffix.lower() == ".exr"):
        p.error("Invalid geometry, light, sampling parameters or EXR extension")
    return a


if __name__ == "__main__":
    args = options()
    pixels, stats = render(args)
    export(args.out, pixels, args.tint)
    print(args.out, {key: round(float(v), 6) for key, v in stats.items()})



# The shelf starts at most one job. Keep HOM calls on the UI thread.
_pending = None


def bake_map(path, seconds, height=None, grid=96, resolution=256):
    """Write a complete preview texture, never a partial EXR. Refuse overwrites."""
    import os
    import tempfile

    path = Path(path)
    if path.suffix.lower() != ".exr" or path.exists():
        raise ValueError("Choose a new .exr file.")
    if grid < 4 or resolution < 2 or not np.isfinite(seconds):
        raise ValueError("Invalid grid, resolution or time")
    args = options([])
    args.grid, args.res, args.time = grid, resolution, seconds
    args.height = height
    pixels, stats = render(args)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        temp = Path(folder) / "preview.exr"
        export(temp, pixels, args.tint)
        # Atomic creation in the same directory, including on Windows.
        os.link(temp, path)
    return stats


def run():
    """Bake an animated procedural wave pattern or a raw periodic height map."""
    import hou
    from concurrent.futures import ThreadPoolExecutor

    global _pending
    if _pending is not None:
        hou.ui.setStatusMessage("A water caustic map is already baking.")
        return
    mode = hou.ui.displayMessage("Choose a water surface for the preview map.",
                                 buttons=("Waves at current time", "Height map", "Cancel"),
                                 close_choice=2)
    if mode == 2:
        return
    height = None
    if mode == 1:
        filename = hou.ui.selectFile(title="Periodic water height (raw first channel)",
                                     file_type=hou.fileType.Image, chooser_mode=hou.fileChooserMode.Read)
        if not filename:
            return
        height = Path(hou.text.expandString(filename))
    filename = hou.ui.selectFile(title="New caustic map (.exr)",
                                 pattern="*.exr", chooser_mode=hou.fileChooserMode.Write)
    if not filename:
        return
    path = Path(hou.text.expandString(filename))
    if not path.suffix:
        path = path.with_suffix(".exr")
    worker = ThreadPoolExecutor(max_workers=1)
    _pending = worker.submit(bake_map, path, hou.time(), height)

    def finish():
        global _pending
        if not _pending.done():
            return
        hou.ui.removeEventLoopCallback(finish)
        worker.shutdown(wait=False)
        task, _pending = _pending, None
        try:
            task.result()
        except Exception as exc:
            hou.ui.displayMessage(str(exc), severity=hou.severityType.Error)
        else:
            hou.ui.setStatusMessage(f"Water caustic preview saved to {path}")

    hou.ui.addEventLoopCallback(finish)
    hou.ui.setStatusMessage("Baking water caustic preview…")
