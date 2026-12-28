# Classic packed copies on USD

The caller skips expanded packed records only when `usd_instances.author` returns true.
Regular polygons, curves and points on the same SOP remain the caller's responsibility.

Repeated embedded packs share local polygon meshes beneath a PointInstancer.
Prototype order follows first use. A cook-local geometry ID plus packed material
override avoids re-exporting shared details. When unavailable, identical exported
mesh groups can still share a target. Each mesh gets its own binding, in order of
precedence from packed primitive to packed point to embedded face to object.
Copies with different effective bindings use separate targets.

The OBJ transform stays on the instancer. Packed full transforms supply position,
rotation and signed scale, including pivot offsets. Reflections use a negative
X scale. Older USD schemas use half precision orientations. Scalar string,
integer and float attributes and float tuples of size two through four become
vertex primvars, with primitive values preferred over point values. Cd and Alpha
also map to displayColor and displayOpacity. Unique integer ids populate USD ids.
This is a single-frame snapshot. Shader consumption of custom primvars depends
on the delegate and material.

Single packs, entirely unique groups, disk packs, fragments, nested or nonpolygon
contents, singular transforms and packed shear use existing expansion for the
whole packed subset. Expansion retains its existing geometry limitations.

## Pending checks

The unrun fixture in test/s110/instances uses a fake SOP and in-memory USD.
It exercises shared targets, material overrides, mirrored nonuniform rotation,
attribute order, fallback and cleanup. It substitutes the polygon extraction step.

When host testing resumes, inspect a Copy to Points SOP with Pack and Instance,
a nonzero source pivot, UV seams, two face materials and an unpacked control
polygon. Compare world-space corners and bindings to expanded output. Check
that no prototype renders independently. Add a nested pack to verify that only
expanded packed records remain and the control polygon appears once.
