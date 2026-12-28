# Classic USD hair curves

Classic exports open SOP polygons as linear USD BasisCurves by default. Closed
polygons stay on the mesh path. Cubic Bezier splines with unit weights and
compatible control counts retain their controls. Cubic unit-weight NURBS use
B-spline controls only when the SOP exposes a uniform knot sequence.
Clamped, rational, other-order and unrecognized splines keep the previous
evaluated linear approximation (at least eight steps, or four per control).
The exporter reports the number sampled. Closed splines use periodic wrap.

Two optional SOP string attributes control export. Primitive values take
precedence over detail values.

* `usd_basis` on open polygons treats the points as control vertices.
  Use `linear`, `bspline`, `catmullRom` or `bezier`. Cubics need at least
  four controls and open Beziers need 3n + 1. Invalid hints retain the polyline.
* `cycles_curve_shape` accepts `ribbon`, `oriented`, `thick` or `thick_linear`
  and writes the constant `primvars:cycles:object:curve_shape` token.
  By default valid vertex or point `N` selects oriented ribbons. Vertex
  normals win and are normalized per control or evaluated sample. With no
  usable normals the scene setting applies unless explicitly overridden.
  Explicit `oriented` without normals uses the delegate's object +Z fallback.
  Set `ribbon` for rounded ray-facing hair even when `N` exists.

`width` is an object-space diameter and wins over `pscale` (radius).
Each checks vertex, point, primitive, then detail. Vertex and point values
produce vertex widths, primitive values produce uniform widths and detail
or the default diameter 0.01 produces constant widths. Zero tips are valid.
Negative or nonfinite widths skip just the affected strand with a warning.
Material bindings and world transforms apply to each output group.

The in-memory hython fixtures in [test_usd_curves.py](../../test/s110/curves/test_usd_curves.py)
are unrun. Host intrinsic availability and rendered appearance remain unverified.
