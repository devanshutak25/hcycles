# Objects and geometry

This page covers how USD geometry reaches Cycles: per-object Cycles settings, primvars that
shaders can read, instancing, implicit shapes, curves, points and subdivision.

## Supported geometry

| USD prim | Cycles geometry |
|---|---|
| Mesh | Triangle mesh, with optional subdivision; face sets (geometry subsets) with their own materials. Normals: vertex and face-varying normals are used, uniform (per face) normals shade the faces flat. Without normals a polygon mesh (`subdivisionScheme` `none`) is smooth with cusps, like Karma: edges whose faces turn more than the Cusp Angle (Karma setting below, 60 degrees by default) are sharp; a Cusp Angle of 0 renders it faceted, as USD specifies. A subdivision scheme mesh (catmullClark, bilinear, loop) without normals is smooth. Subdivision scheme meshes (catmullClark, loop) ignore authored normals when they are refined, and use them at refine level 0 (e.g. husk `--complexity low`), like Karma |
| BasisCurves | Curves (hair), rendered as ribbons or 3D curves |
| Points | Spheres, one per point, sized by `widths`; discs with Karma's Render Points As (see [Points](#points)) |
| ParticleField3DGaussianSplat | Gaussian splats (see [Gaussian splats](#gaussian-splats)) |
| Volume | Volume (see [volumes.md](volumes.md)) |
| Sphere, Cube, Cone, Cylinder, Capsule, Plane | Implicit shapes, converted to meshes |
| TetMesh | A mesh of its surface triangles (*untested*) |
| NurbsCurves, NurbsPatch | Curves and meshes approximating the NURBS, made by Hydra like for Houdini GL (Storm) (*untested*) |
| PointInstancer, native instances | Cycles instances |

Cycles renders the default and render purposes by default (proxy and guide prims are left out);
the viewport's purpose toggles change which purposes are drawn, also while rendering. USD
visibility (`invisible`) hides a prim.

## Per-object settings

The **Render Geometry Settings LOP** gets a **Cycles** tab with Blender's object visibility and
shading options. The settings are authored as constant primvars named
`primvars:cycles:object:<setting>`. Like any constant primvar they are inherited, so you can set
them on a parent prim to affect everything below it. Settings that are not authored use their
defaults (shown below), and removing a setting returns the object to its default.

The tables are generated from the same layout as the UI. The panels are grouped in 3 tabs:
**Visibility** (Relations and the Visibility panels), **Shading** (Shading, Subdivision, Motion Blur)
and **Volume** (Volume, Gaussian Splats).

### Relations

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Pass Index | `primvars:cycles:object:pass_id` | 0 | Index number for the Object Index pass (`IndexOB`) and the Object Index output of the Object Info node, like Blender's object Pass Index |
| Cryptomatte Name | `primvars:cycles:object:cryptomatte_name` | (empty) | Name in the [Cryptomatte](aovs.md#cryptomatte) Object layers instead of the prim path. Objects with the same name share one matte |
| Cryptomatte Asset | `primvars:cycles:object:cryptomatte_asset` | (empty) | Name in the Cryptomatte Asset layers instead of the path of the parent prim |

### Motion Blur

The **Motion Blur** toggle in the panel header turns the panel on; the other settings only apply
when it is on. See [motion-blur.md](motion-blur.md#transform-and-deformation-samples) for how the
sample settings work together.

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Motion Blur | `primvars:cycles:object:use_motion_blur` | On | Use motion blur for this object, when the Motion Blur render setting is on. Off, the object renders sharp at the shutter center and has no motion vectors |
| Steps | `primvars:cycles:object:motion_steps` | 0 | Motion steps of this object: 2^steps + 1 motion samples over the shutter, for curved motion. 0 uses the Motion Steps render setting |
| Transform Samples | `primvars:cycles:object:transform_samples` | 0 | Number of samples of the transform over the shutter, like Karma's Transform Time Samples. 1 is no transform blur, 0 uses the motion steps. Even numbers are rounded up to the next odd one, so that one sample is at the frame. *Untested* |
| Deformation Samples | `primvars:cycles:object:deform_samples` | 0 | Number of samples of the points over the shutter, like Karma's Geometry Time Samples. 1 is no deformation blur, 0 uses the motion steps. *Untested* |
| Samples from Stage | `primvars:cycles:object:samples_from_stage` | Off | Take the number of transform and deformation samples from the time samples of the stage inside the shutter, like Karma's Motion Samples from Stage. Off by default, unlike in Karma, so existing scenes keep their motion steps. *Untested* |
| Blur Primvars | `primvars:cycles:object:motion_primvars` | Off | Blur animated primvars (UV maps, colors and others the material reads) over the shutter, at the motion samples of the points, see [motion-blur.md](motion-blur.md#primvars-and-displacement) |
| Blur Displacement | `primvars:cycles:object:motion_displacement` | Off | Evaluate true displacement at every motion sample instead of once at the shutter center, for relief that changes over the shutter |

### Visibility > Ray Visibility

Turning off a ray type hides the object from that kind of ray, like Blender's object Ray
Visibility panel. For example, turn off **Camera** to hide an object from the camera while it still
casts shadows and shows in reflections.

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Camera | `primvars:cycles:object:visible_camera` | On | Object visibility for camera rays |
| Diffuse | `primvars:cycles:object:visible_diffuse` | On | Object visibility for diffuse reflection rays |
| Glossy | `primvars:cycles:object:visible_glossy` | On | Object visibility for glossy reflection rays |
| Transmission | `primvars:cycles:object:visible_transmission` | On | Object visibility for transmission rays |
| Volume Scatter | `primvars:cycles:object:visible_volume_scatter` | On | Object visibility for volume scatter rays |
| Shadow | `primvars:cycles:object:visible_shadow` | On | Object visibility for shadow rays (off: the object casts no shadows) |
| Raycast | `primvars:cycles:object:visible_raycast` | On | Object visibility for the rays of Raycast shader nodes |

Karma's **Render Visibility** (`primvars:karma:object:rendervisibility`, Karma tab of the Render
Geometry Settings LOP) also works, for the ray types without a Cycles setting: `primary` is
Camera, `shadow` Shadow, `diffuse` Diffuse, `reflect` Glossy, `refract` Transmission and `volume`
Volume Scatter, with Karma's patterns (`*`, `-shadow`, `primary|shadow`,
`-diffuse&-reflect&-refract&-volume&-sss`). Houdini's SOP Import sets `-shadow` on Gaussian splats.

### Visibility > Mask

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Shadow Catcher | `primvars:cycles:object:is_shadow_catcher` | Off | Only render shadows and reflections on this object, for compositing renders into real footage. Render the Shadow Catcher pass to get the shadows as a separate image (see [aovs.md](aovs.md)) |
| Holdout | `primvars:cycles:object:use_holdout` | Off | Render a hole in the image with transparent alpha instead of the object |

Karma's **Holdout Mode** (`primvars:karma:object:holdoutmode`) also works when these are not set:
Matte makes the object a Holdout, Background a Shadow Catcher.

### Visibility > Culling

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Use Camera Cull | `primvars:cycles:object:use_camera_cull` | Off | Allow this object and its instances to be culled by Simplify's Camera Culling (final renders) |
| Use Distance Cull | `primvars:cycles:object:use_distance_cull` | Off | Allow this object and its instances to be culled by Simplify's Distance Culling (final renders) |
| Face Culling | `primvars:cycles:object:face_culling` | Off | Show both sides (0), Cull Backface (1) or Cull Frontface (2) |

**Face Culling** works on meshes, in the viewport and in final renders. It uses the face winding,
so changing the shading normals leaves the visible side unchanged. A culled side is invisible
to the camera, reflections and shadows. Two objects can share a material and show different sides.
The setting works independently of Simplify. An authored Off overrides Karma's Cull Backface.

With `primvars:cycles:object:hide_on_material_override` = 1 (no parameter; the Cycles Camera Glass LOP writes
it) an object is not rendered while the [Material Override](render-settings.md#override) render setting is on.

Simplify tests each instance's bounding box. Camera Cull and Distance Cull also work on instanceable prims and
point instancers, and per point. While Simplify culls something, prototypes with these settings render
as one object per instance, not as an instance array. Lights are never culled.

### Visibility > Caustics

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Cast Shadow Caustics | `primvars:cycles:object:is_caustics_caster` | Off | With Manifold Next Event Estimation, cast shadow caustics from refractive surfaces onto caustics receivers |
| Receive Shadow Caustics | `primvars:cycles:object:is_caustics_receiver` | Off | With Manifold Next Event Estimation, receive shadow caustics from caustics casters |

Shadow caustics also need **Shadow Caustics** on the light (see [lights.md](lights.md)).

### Visibility > Fast GI Approximation

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| AO Distance | `primvars:cycles:object:ao_distance` | 0 | AO distance used for the Fast GI approximation (0 uses the setting of the render settings) |

### Shading > Shadow Terminator

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Geometry Offset | `primvars:cycles:object:shadow_terminator_geometry_offset` | 0.1 | Offset rays from the surface to reduce shadow terminator artifacts on low poly geometry. Only affects triangles at grazing angles to the light |
| Shading Offset | `primvars:cycles:object:shadow_terminator_shading_offset` | 0 | Push the shadow terminator towards the light to hide artifacts on low poly geometry |

### Shading > Curves

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Shape | `primvars:cycles:object:curve_shape` | (unset) | Form of this object's curves: Ribbons (`ribbon`) render them as flat ribbons with rounded normals, 3D Curves (`thick`) as circular 3D geometry, Linear 3D Curves (`thick_linear`) as circular 3D geometry with straight segments, Oriented Ribbons (`oriented`) as flat ribbons facing the curve `normals` (see [Curves](#curves); without normals, the object's +Z axis). Wins over Karma's Render Curves As. Unset (control off), the scene's Shape render setting is used, see [Curves](#curves). *Untested* |

### Shading > Nested Dielectrics

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Dielectric Priority | `primvars:cycles:object:dielectric_priority` | (unset) | Which medium wins where refractive objects overlap, higher wins, see [nested dielectrics](materials.md#nested-dielectrics). Set, it replaces the material's Volume Stack Priority and Karma's Dielectric Priority; 0 turns them off for the object. On a point instancer, one value for all points or an array with one per point |

### Shading > Texture Coordinates

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Generated From Bounds | `primvars:cycles:object:use_generated_bounds` | Off | Meshes only: the Generated output of the Texture Coordinate node, which textures without a linked Vector also use, runs from 0 to 1 over the bounding box of the mesh, on its surface and in a volume inside it, like in Blender. Off, it is the position in the space of the object. The box is that of the rendered frame, before subdivision and displacement |

### Shading > Decals

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Receive Decals | `primvars:cycles:object:decals` | On | [Decals](materials.md#decals) are projected on the object. Off, it keeps its own surface inside of their boxes. Also per point of a point instancer |

### Shading > Light Group

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Light Group | `primvars:cycles:object:lightgroup` | (empty) | Light group the object's emission belongs to. Render it with a light group pass on the Cycles Render Settings LOP, see [aovs.md](aovs.md#light-groups) |

### Subdivision

The **Adaptive Subdivision** toggle in the panel header turns the panel on. See
[Subdivision](#subdivision-1) below.

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Adaptive Subdivision | `primvars:cycles:object:use_adaptive_subdivision` | Off | Subdivide subdivision surfaces to the dicing rate of the render settings in pixels of the render camera, up to Max Subdivisions, also without a refinement level. Polygon meshes (`subdivisionScheme` `none`) are diced flat (bilinear). Off, they are subdivided up to their refinement level |
| Dicing Scale | `primvars:cycles:object:dicing_rate` | 1 | Multiplier for the dicing rate of the render settings. Adaptive Space Pixel only |
| Adaptive Space | `primvars:cycles:object:adaptive_space` | Pixel (`pixel`) | How the micropolygons are measured. Object (`object`): by their edge length in the space of the mesh, so the camera, the object's transform and its instances do not change the triangles |
| Edge Length | `primvars:cycles:object:adaptive_object_edge_length` | 0.01 | Adaptive Space Object only: longest edge of the micropolygons in final renders, in units of the mesh before its transform (at least 0.0001). The viewport uses longer edges, by the ratio of the Viewport and Render dicing rates (8 times by default). Max Subdivisions still limits it |

### Uniform Subdivision

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Uniform Subdivision | `primvars:cycles:object:subdivision_uniform` | Off | Subdivide every face exactly to the refinement level (2 to the power of the level segments on each edge), so the triangles do not change with the distance to the camera. Off, the refinement level is a maximum: faces get fewer triangles where these would be smaller than a pixel. Each level makes four times the triangles: level 1 is 8 for each quad, level 6 is 8192. Not used with Adaptive Subdivision. The render setting [Max Triangles](render-settings.md#subdivision) limits a mesh |

### Volume

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Step Size | `primvars:cycles:object:volume_step_size` | 0 | Distance between volume samples in the volume's Space, with Biased volume rendering. 0 computes it from the voxel size. See [volumes.md](volumes.md#volume-settings) |
| Space | `primvars:cycles:object:volume_space` | Object | Space of the Step Size and density, like Blender's volume Space: Object (`object`, the USD convention) scales them with the object's transform, World (`world`) keeps them in world units |
| Clipping | `primvars:cycles:object:volume_clipping` | 0.001 | Voxels below this value are empty space, like Blender's volume Clipping |
| Precision | `primvars:cycles:object:volume_precision` | Half | Precision of the scalar fields in memory, like Blender's volume Precision: Full (`full`), Half (`half`) or Variable (`variable`). See [volumes.md](volumes.md#volume-settings) |
| Velocity Scale | `primvars:cycles:object:volume_velocity_scale` | 1 | Factor of the motion blur from the velocity field, like Blender's volume Velocity Scale. 0 turns it off. See [volumes.md](volumes.md#motion-blur) |
| Velocity Unit | `primvars:cycles:object:volume_velocity_unit` | Second | Unit of the velocity field, like Blender's volume Velocity Unit: Second (`second`) or Frame (`frame`). See [volumes.md](volumes.md#motion-blur) |

**Instances:** a setting authored on an instanceable prim (or a parent of it) applies to the
geometry of that native instance, for example a Light Group or Holdout set with a Render Geometry
Settings LOP on an instanced asset. UsdImaging moves such settings onto the instancer, and the
delegate applies them per instance where the prototype has no setting of its own (the
prototype's value wins, like for shader primvars). Karma's LPE Tag works the same way; a
Cycles Light Group wins over it. A setting on a point instancer applies to all its instances, also
when the prototypes are elsewhere in the stage, and per-point values apply to single instances.
Karma's Render Visibility, Holdout Mode, Dielectric Priority and Fix Shadow Terminator work the same
way. A Cycles setting wins over a Karma one, also when the Karma one is on the prototype and the Cycles
one on its instances, or the other way round. Between two settings of the same kind, the one closer to
the geometry wins: the prim, then its instancer, then the outer instancers.
Turning motion blur off, with Karma's or Cycles' setting, needs the same value on all instances of a
prototype: instances that differ all keep their blur. It can also be set on an outer instancer, or per
point.

### Gaussian Splats

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Relight | `primvars:cycles:gsplat:relight` | Off | Light the splats with the scene's lights, their color as a diffuse albedo. See [Gaussian splats](#gaussian-splats) |
| Captured Light | `primvars:cycles:gsplat:emission` | 0 | Share of the captured radiance kept as emission on relit splats |

### Karma object settings

Karma's settings on the Render Geometry Settings LOP (its Karma tab) are read while the Cycles
setting of the same object is not authored:

| Karma setting | USD attribute | Cycles setting |
|---|---|---|
| Render Visibility | `primvars:karma:object:rendervisibility` | Ray Visibility (above) |
| Holdout Mode | `primvars:karma:object:holdoutmode` | Holdout (Matte) or Shadow Catcher (Background) |
| Dielectric Priority | `primvars:karma:object:dielectricpriority` | Nested dielectric priority of the object (`primvars:cycles:object:dielectric_priority`), see [materials.md](materials.md#nested-dielectrics). |
| Enable Motion Blur | `primvars:karma:object:mblur` | Motion Blur. *Untested* |
| Dicing Quality | `primvars:karma:object:dicingquality` | Dicing Scale (inverse: quality 2 dices twice as finely; approximate). *Untested* |
| Dicing Z-Importance | `primvars:karma:object:dicingzimportance` | With Adaptive Subdivision: how much the extent of an edge along the view direction counts when it is diced. 1 (default, Cycles' own dicing) measures the full 3D length; lower values dice surfaces seen edge-on, such as a ground plane, more coarsely, for less memory (0.5 / 0: about 63 % / 44 % of the triangles of a displaced ground plane at a grazing angle; Karma 71 % / 47 %). Per object only |
| Stencil Map, Stencil Threshold | `primvars:karma:object:stencilmap`, `primvars:karma:object:stencilthresh` | Polygon meshes: the surface is invisible to all rays where the map, read at the UV map, is not above the threshold (default 0), whatever the material. As in Karma: no map outside UV 0-1, nearest texel (sharp, aliased edges), UDIM and UVTILE tiles, works on instances. Each material used with a map gets a copy of its shader per map and threshold. Not on geometry lights |
| Transform Time Samples, Geometry Time Samples, Motion Samples from Stage | `primvars:karma:object:xformsamples`, `geosamples`, `samplesfromstage` | Transform Samples, Deformation Samples, Samples from Stage. *Untested* |
| Velocity Blur, Instance Velocity Blur | `primvars:karma:object:vblur`, `instance_vblur` | How velocities blur, see [motion-blur.md](motion-blur.md#velocity-blur-modes). |
| Instance Time Samples | `primvars:karma:object:instance_samples` (on a point instancer) | Motion samples of the instances. *Untested* |
| Render Curves As | `primvars:karma:object:curve_style` | Shape of the object's curves, see [Curves](#curves). |
| Render Points As | `primvars:karma:object:point_style` | Shape of the object's points, see [Points](#points). |
| Cusp Angle | `primvars:karma:object:cuspangle` | Polygon meshes without normals: edges whose faces turn more than this angle (degrees, default 60) are sharp, the rest is smooth; 0 = faceted. Under motion blur, a deforming mesh is cusped at each motion step. Per object only (not the render settings default) |
| Width Scale | `primvars:karma:object:width_scale` | Multiplies the radii of curves and points (not Gaussian splats). |
| Trace sets | `primvars:karma:object:custom_tracesets`, `primvars:karma:object:tracesets` | The trace sets the object belongs to (names separated by spaces, tabs or commas), for the trace set of Karma AO, Distance and Rounded Edge nodes (see [materials.md](materials.md#materialx-and-karma-materials)). Used on the CPU and on OptiX with SVM shading; other devices and OSL ignore them (see below). Instances take the prototype's sets. Karma's other form works too: a USD collection named `karma:traceset:<name>` on any prim (the Collection LOP's default prim is `/collections`; Collection Name `karma:traceset:roundedge` makes the set `roundedge`) puts the geometry in it into set `<name>`. As in Karma, the sets from collections replace the prim's own `karma:object:custom_tracesets`. |
| SSS Trace Set | `primvars:karma:object:sss_traceset` | The trace set that subsurface scattering of the object traces against; the object itself is always included (self hits kept). CPU and OptiX only; elsewhere subsurface scattering traces the object itself. |
| Fix Shadow Terminator | `primvars:karma:object:smoothp` | Off sets the Geometry Offset of Shading > Shadow Terminator to 0. On keeps Cycles' default offset (0.1); Karma's own fix works differently, so lit low poly shapes do not match exactly. |
| Cull Backface | `primvars:karma:object:cull_backface` | Sets Face Culling on meshes. Accepts Off (0), Cull Backface (1) or Cull Frontface (2). |

Karma's Linear Blur motion style has no Cycles equivalent: Cycles always blurs transforms with
rotation. Cull Backface set globally as a render setting gives a warning. Set it on the objects
instead. Thinwall at Refract Limit (`karma:object:thinwallatrefractlimit`) set on an object
gives a warning once per prim. Cycles has it only
as a render setting (Max Bounces > Thin Wall at Transmission Limit), which applies to all objects.

Cycles has 31 trace sets: a Houdini session (or husk process) takes the first 31 trace set names
it meets, from objects and nodes; more names are ignored, with one warning.
`*` and an empty name mean every object. Names are kept until Houdini quits, so a long session
that meets more than 31 different names needs a restart. Trace sets take effect on the CPU and on
OptiX with SVM shading. CUDA without OptiX, HIP, HIP-RT, Metal, oneAPI and CPU+CUDA/HIP
multi-device renders ignore them: AO and Distance nodes see every object, Rounded Edge and
subsurface scattering only the object itself. The first object in a trace set then gives one
warning per Houdini session or husk process: "Karma trace sets are ignored on <device>: only the
CPU and OptiX support them". With OSL shading the warning says AO and Rounded Edge trace sets are
ignored; SSS trace sets still work. CPU with the BVH2 layout also ignores them, without a warning.
The SSS trace set always includes the shaded object; AO, Distance and Rounded Edge trace sets
do not, unless it is a member (this controls self-occlusion, and whether Rounded Edge rounds the
object's own edges). Nodes take one bare set name, such as `s1`, see
[materials.md](materials.md#materialx-and-karma-materials). Distance with a trace
set still hits objects hidden from raycast visibility and never hits curves or points.

## Primvars in shaders

Every USD primvar can be read in a shader by name. This works with the Cycles **Attribute**,
**UV Map**, **Color Attribute**, **Normal Map** and **Tangent** nodes, the USD Primvar Reader,
MaterialX geometry nodes (`geompropvalue`, `texcoord`, `geomcolor`) and OSL `getattribute()`.

- **All interpolations** work on meshes (also subdivided), curves and points: constant, uniform,
  varying, vertex and face-varying. Volumes support constant primvars.
- **Types:** float, double, half, int and bool scalars, 2, 3 and 4 component vectors and colors,
  and arrays (with `elementSize`). Matrix, string and int64 primvars are not exported.
- **Houdini names work:** `Cd`, `Alpha`, `uv`, `v` and `accel` find `displayColor`,
  `displayOpacity`, `st`, `velocities` and `accelerations`, and the other way round. A shader can
  also ask for `primvars:<name>`.
- **UV maps:** `st` (or `uv`, or the first primvar with the texture coordinate role) is the default
  UV map, which the UV Map node, image textures and normal mapping use. Other UV sets are read by
  name.
- **Colors:** `displayColor` (or `Cd`) is the color attribute at every interpolation, which the
  Color Attribute node reads. A constant color also sets the Object Info node's Color, and a
  constant `displayOpacity` its Alpha (1 without one, like Blender's object color).
- **Normals:** face-varying normals (Houdini vertex normals `N`) are used as corner normals, so
  hard edges render as authored.
- Only primvars that a shader reads are sent to Cycles, so unused primvars cost no memory. When an
  edited material starts reading a new primvar, the geometry is updated without a restart.

An Extra Render Var with Source Type **Primvar** writes primvars to images without changing the
materials, see [aovs.md](aovs.md#extra-render-vars).

## Instancing

Point instancers (from the Instancer LOP, or SOP Import of packed primitives) and native USD
instances render as Cycles instances, which share their geometry in memory. Nested point
instancers work, and the instances' orientation (`orientations`), scale (`scales`) and position
are applied in USD's order.

**Instance primvars:** per-point primvars of a point instancer, and constant primvars on native
instances, reach the shaders of the prototypes as attributes. When a primvar exists at several
levels, the prototype's own primvar wins, then the innermost instancer, like in Karma. A
per-instance `displayColor` (or `Cd`) also gives each instance its Object Info color.

Instance primvars are stored only for the names that shaders read.

**Hidden instancers:** when a point instancer is invisible, itself or through a parent, its instances
are hidden from the camera, reflections, shadows and light, and lights that it instances are off.
Karma hides the objects too, but keeps the light of sphere lights.

## Implicit shapes

USD's implicit shapes (Sphere, Cube, Cone, Cylinder, Capsule and Plane) are converted to meshes:

- Spheres, cylinders, cones and capsules are smooth meshes with 64 segments and normals; a sphere
  of radius 1 matches the analytic size within 0.2%.
- The Cube has flat shaded faces.
- All shapes get texture coordinates (`st`) laid out like Blender's primitives: the sphere like a
  UV sphere, revolved shapes around their axis with planar caps, the cube in a cross layout. An
  authored UV primvar wins.

## Curves

Curves render in one of three shapes:

| Shape | Use |
|---|---|
| Rounded Ribbons (default) | Flat ribbons facing the camera with rounded normals. Fast, good for hair seen from a distance |
| 3D Curves | Round tubes. Accurate for close-ups and when hair is seen from different angles |
| Linear 3D Curves | Round tubes with straight segments between the curve's keys: 2 per B-spline or Catmull-Rom segment, 3 per Bezier segment. 1.24x to 1.25x faster sampling than 3D Curves with OptiX (RTX 4090, two hair grooms of 40 000 and 80 000 strands), but bends show corners in close-ups, and the ends are always round |

The shape of an object's curves is the first of these that is set:

1. **Shape** on the Cycles tab of the Render Geometry Settings LOP
   (`primvars:cycles:object:curve_shape`, see [Shading > Curves](#shading--curves)).
2. Karma's **Render Curves As** on the Render Geometry Settings LOP
   (`primvars:karma:object:curve_style`).
3. The scene's shape: Render Settings > Geometry > Curves > **Shape** (`cycles:curve_shape`).
4. Karma's Render Curves As render setting (`karma:object:curve_style`, Karma Render Settings LOP),
   used like a per-object value (all four styles, also Flat and Oriented Ribbons).
5. Rounded Ribbons.

Karma's Render Curves As maps to the Cycles shapes like this:

| Render Curves As (`karma:object:curve_style`) | Cycles shape |
|---|---|
| Flat Ribbons (0) | Ribbons facing the ray with flat normals (the normal of the ribbon), like Karma; Cycles' own Ribbons shape keeps rounded normals |
| Rounded Curves (1, Karma's default) | 3D Curves |
| Oriented Ribbons (2) | Oriented ribbons: flat ribbons facing the curve `normals`. Without normals they face the object's +Z axis, like Karma |
| USD Default Behaviour (3) | Oriented ribbons for curves with `normals` (USD's rule), else 3D Curves |

**Oriented ribbons** are flat bands as wide as the curve, whose width runs across the curve and its
`normals` (vertex or varying interpolation, as SOP Import writes Houdini's `N`): grass blades,
leaves, tape. They are two-sided and flat shaded: seen from behind they shade as a backface (the
**Backfacing** output of Geometry is 1). Normals along the curve make an edge-on ribbon invisible.
Unlike Karma CPU, linear curves render as oriented ribbons too (as Catmull-Rom ribbons through
their points). Moving oriented ribbons keep the normals of the frame for the whole shutter.
Oriented ribbons render on the CPU, with OptiX and with CUDA; other GPU devices are *untested* (not
built here), and oneAPI GPUs render ribbons facing the ray, with a warning once. As a render
setting (Karma Render Settings LOP), Render Curves As is the style of every curve object without
its own, as in Karma; the scene's shape it sets is 3D Curves for Oriented Ribbons and USD Default
Behaviour.

The Karma Render Settings LOP authors Render Curves As also at its default, so a scene with one
renders curves as 3D Curves, like Karma, unless a Cycles Shape is set. A scene with neither uses
Rounded Ribbons.

Changing the scene's shape (the Cycles Shape render setting or Karma's Render Curves As render
setting) restarts the render; a per-object shape changes without a restart (the curves and points
without their own style also follow Karma's Render Curves As and Render Points As render settings
without a restart). The Blender Defaults
button of the Cycles Render Settings LOP sets 3D Curves.

Curve width comes from `widths` (constant, uniform, varying or vertex), times Karma's Width Scale
(`karma:object:width_scale`) when it is set. Without `widths` the width is 1, and also, with a
warning, when the number of `widths` does not fit their interpolation. Every USD curve type
renders with its own shape: linear curves as Cycles' linear 3D curves (with both 3D Curves shapes),
cubic Bezier, B-spline and Catmull-Rom curves converted to Cycles' Catmull-Rom keys (Bezier curves
sampled 3 times per segment, B-splines twice), periodic curves closed and pinned curves through
their end points. Primvars follow the conversion. Use the **Curves Info** node (`hair_info`) and the hair BSDFs (**Principled Hair BSDF**,
**Hair BSDF**) for hair shading.

## Points

Points render as spheres with the radius `widths / 2`. All primvar interpolations work on points.

**Discs:** Karma's Render Points As (`primvars:karma:object:point_style`, Render Geometry
Settings LOP) renders the points of the object as discs of the same radius. Set as a render setting
(`karma:object:point_style`, Karma Render Settings LOP), it is the style of every point object
without its own, as in Karma:

| Render Points As | Cycles |
|---|---|
| Discs (0) | Discs facing the ray: from the camera they look like flat circles, and they cast round shadows |
| Spheres (1, the default) | Spheres |
| Oriented Discs (2) | Discs facing the point `normals` (vertex or varying interpolation). Without such normals the discs face the ray, like Karma, with a warning for the prim |

Discs are two-sided: seen from behind, an oriented disc shades as a backface (the **Backfacing**
output of Geometry is 1). Moving oriented discs keep the normals of the frame for the whole
shutter. Discs render on the CPU, with OptiX and with CUDA; other GPU devices are *untested*
(not built here), and oneAPI GPUs render spheres, with a warning once.

**Point lifetime:** with motion blur on, points and Gaussian splats with the primvars `age` and
`life` (seconds, as SOP Import writes Houdini's `age` and `life` point attributes) are born and die
within the shutter: a point exists from `-age` to `life - age` seconds after the frame, so a point
born or dying during the shutter is partly transparent, and its shadow too. Per point or constant
values, any float type. A `life` of 0 or less (or a value that is not finite) means no lifetime:
the point is always there. The lifetime follows the shutter and the Deformation Samples of the
object, with the frame rate of the scene; with motion blur off (or Deformation Samples 1), when a
primvar is missing or its size does not match, or when every point lives over the whole shutter,
nothing changes and nothing is added. Houdini's `dead` attribute is not read, and points whose ids
appear or disappear between time samples are not clipped (*untested*).

## Gaussian splats

`ParticleField3DGaussianSplat` prims (Houdini's SOP Import writes them for splats from the Bake
Gaussian Splats SOP or a PLY file) render as Cycles Gaussian splats: `positions`, `orientations`,
`scales` and `opacities` (float or half) and the spherical harmonics coefficients
(`radiance:sphericalHarmonicsCoefficients`, degree 0 to 3; higher degrees are cut at 3). Without
coefficients a splat has its `displayColor` (the Bake Gaussian Splats SOP writes only that unless
Compute SPH Coefficients is on), in scene linear like Karma reads it, else it is mid grey (USD's DC
signal of 0.5). A scan that was moved or turned in SOPs after Bake GSplats keeps its look: SOPs turn
the `orient` of the splats but not their coefficients, so Cycles turns those by the difference to the
`restorient` that Bake GSplats writes and SOP Import passes on (`primvars:restorient`). Cycles stores the degree 1 to 3
coefficients in 8 bits, clamped to [-1, 1]. Splats without a material use Cycles' default splat
shader (the splat's view-dependent radiance as emission); a bound material replaces it.

**Depth peeling:** with **Depth Peel Gaussian Splats** on (`cycles:integrator:use_gsplat_peeling`,
Sampling > Advanced in the render settings; on by default) splats are composited in depth order,
front to back, in the sRGB encoded space their colors were captured in, like Karma XPU's default
Depth Peeling and 3DGS itself: noise free at a few samples, with the darks and saturation of the
capture. Off, each sample hits one splat at random and the splats blend in linear light (Karma's
Stochastic mode, `KARMA_XPU_GSPLATS_RENDER_MODE=0`): grainier, and darker splats over brighter ones
come out lighter and greyer. Peeling applies to camera, glossy and transmission rays on the CPU and
with OptiX; diffuse and shadow rays, and other GPU backends, hit the splats stochastically. Peeled
splats are composited over what is behind them. They are in the deep output (one sample per splat
and depth bucket, flattening to the beauty exactly), in Cryptomatte (object, material, asset) and in
the depth, normal, position, object ID and material ID passes (the splat at which the splats' alpha
reaches the alpha threshold). Depth-peeled splats are also in mist, roughness, UV, motion vector and
the denoising passes (the splats have no albedo or normal: what is behind them counts at their
transmittance), as stochastic splats. Depth-peeled splats are also in the AO pass<!--dlss--> and in DLSS-RR's specular motion of
reflections<!--/dlss-->, with the expected values of stochastic splats (one splat per ray picked at random, so the
noise is that of stochastic splats). The default splat shader writes no shader
AOVs in either mode (primvar AOVs, and the `primId` and `instanceId` used for picking); relit splats
and splats with a bound material write them. Deep samples of peeled splats add up to the beauty also
with a direct light clamp. Splats with a bound material, relit splats, holdouts and shadow catchers stay stochastic. Checked against Karma XPU on synthetic
scenes and a 624k splat scan: tone, saturation and coverage within 3 % of Karma's depth peeling,
with less grain at 4 samples than stochastic at 64. Splats inside a volume are hit stochastically, so
that the volume dims them.
Depth peeling collects the splats of a ray in rounds of 24 (OptiX) or 64 (CPU) in depth order, like
3D Gaussian Ray Tracing: on a 624k splat scan and 1M synthetic splats it renders about 1.7 times as
fast with OptiX as in earlier builds, with the same image.

**Relighting:** splats normally show their captured radiance and ignore the scene's lights.
Turn on **Relight** in the Gaussian Splats folder on the Cycles tab of a Render Geometry Settings
LOP (`primvars:cycles:gsplat:relight`) to light them with the scene's lights: the splat's color,
the spherical harmonics DC term only (so it does not change with the view direction) or its display
color, at most 1, becomes the albedo of a diffuse surface. **Captured Light**
(`primvars:cycles:gsplat:emission`, 0 to 1, default 0) adds that share of the captured, view
dependent radiance as emission. Scanned splats keep the shading of the capture, so relit scans show
its shadows on top of the new light. A splat is lit from the side that faces the camera, with the
normal along its shortest axis, which suits flat splats better than round ones. Relit splats are
hit at random per sample (grainier), not depth peeled. For shadows from the splats turn on
**Shadow** in Ray Visibility (SOP Import turns splat shadows off). A bound material wins over
Relight. Materials can read the same albedo with an Attribute node named `gsplat_albedo` (a
primvar of that name authored on the prim wins).

To build the look by hand instead, bind a material to the splat prim: a Cycles **Attribute** node
with Name `radiance`, its Color into the Color of a **Diffuse BSDF** (or the Base Color of a
Principled BSDF), and that into the surface output. To keep the captured look and add the lights
on top, add an **Emission** shader with the same Color through an **Add Shader**. For relit splats
to cast shadows, turn on **Shadow** in Ray Visibility on the Cycles tab of a Render Geometry
Settings LOP (SOP Import turns splat shadows off; an authored Cycles setting wins over Karma's
Render Visibility). For splats without spherical harmonics, an Attribute node reading
`displayColor` also works as the color. Limits of this recipe: `radiance` includes the view
dependent spherical harmonics, so the color changes with the view direction (`gsplat_albedo` does
not); bright splats can exceed 1, which adds energy to indirect light; a splat is only lit from the
side that faces the camera. *Untested.*

Flat splats (2DGS style, a scale down to about 1e-9) keep their full opacity. Each splat is cut
where its response falls below 1/255, like 3DGS (Cycles' own cut is 0.01). Scans are often
captured close to the camera: give the camera a near clipping range below 1 (USD's default
`clippingRange` is 1 to 1e6), or the splats nearer than 1 are cut away.

With motion blur, animated splat positions blur, and so do animated scales, orientations and
opacities (time samples, like in Karma; *untested*). They follow the Deformation Samples of the
object. The spherical harmonics are taken at the frame. Splats with `age` and `life` primvars
are born and die within the shutter like [points](#points).

## Subdivision

Meshes with the `subdivisionScheme` `catmullClark` (or `bilinear`) are subdivided by Cycles. Creases,
corners and boundary interpolation rules are passed to Cycles. Cycles dices the surface into
micropolygons of a size in pixels of the camera you render through, or of the render settings'
**Dicing Camera** when it is set.

- **Without Adaptive Subdivision** (default), a mesh is subdivided when Hydra passes a refine level
  above 0 (Houdini's level of detail; `husk` passes one), up to that many levels, with micropolygons
  of 1 pixel. Otherwise it renders as its control mesh.
- **With Uniform Subdivision**, that refine level is exact, not a maximum: the triangles stay the
  same when the camera moves.
- **With Adaptive Subdivision** (Render Geometry Settings LOP, Cycles tab, Subdivision panel), the
  mesh is always subdivided, up to **Max Subdivisions** levels, with micropolygons of the
  **Dicing Rate** of the render settings (Render or Viewport) times the object's **Dicing Scale**.
  Geometry outside the camera view is diced more coarsely by **Offscreen Scale**. This is Blender's
  adaptive subdivision: detail where the camera sees it, for displacement-heavy assets. Polygon
  meshes (`subdivisionScheme` `none`, the SOP Import default unless **Import Polygons as
  Subdivision** is on) are diced too, with flat (bilinear) subdivision that keeps their shape,
  like Blender's Simple subdivision.

A mesh is diced again when it is edited or deforms, when its displacement changes and when a
dicing setting changes, not when only the camera or its own transform moves. A deforming mesh in
pixels therefore gets other triangles in every frame of a camera move. Set **Adaptive Space** to
Object, or use a **Dicing Camera** that does not move, to keep them; in the viewport also **Freeze
Viewport Dicing**.

The dicing settings are in the render settings' **Subdivision** panel (see
[render-settings.md](render-settings.md#subdivision)). Changing them dices the meshes again without
restarting the render.

For true displacement (material **Settings > Displacement**), the displaced detail is limited by
the mesh's resolution after subdivision, so use Adaptive Subdivision with a small dicing rate.

## Level of detail

Solaris picks the level of an asset, not Cycles: the levels are USD variants, and only the selected one is loaded.

- **Create LOD** (LOP) makes the variants `LOD_0`, `LOD_1` and so on with PolyReduce.
- **Auto Select LOD** (LOP) selects one by the distance from the camera to the origin of the asset, at the current
  frame. It does not know the size of the asset, the focal length or the resolution.
- The **Houdini Crowd Procedural** LOP does this for crowds of agents, by their size in pixels.

To select by the size on screen, use an Attribute Wrangle LOP after the camera. Set **Primitives** to the assets with
the variant set, paste this code and press **Create Spare Parameters**:

```c
string cam = chs("camera");
float px = 0;
for (float f = ch("start"); f <= ch("end"); f += max(ch("step"), 0.1)) {
    vector lo, hi;
    usd_getbounds(0, @primpath, {"default", "render"}, f, lo, hi);
    matrix world = usd_worldtransform(0, @primpath, f);
    lo *= world;
    hi *= world;
    vector eye = cracktransform(0, 0, 0, 0, usd_worldtransform(0, cam, f));
    float r = distance(lo, hi) / 2;
    float d = max(distance((lo + hi) / 2, eye) - r, 0.001);
    float focal = usd_attrib(0, cam, "focalLength", f);
    float aperture = usd_attrib(0, cam, "horizontalAperture", f);
    px = max(px, ch("resx") * focal / aperture * 2 * r / d);
}
int lod = clamp(int(floor(log(ch("fullpx") / max(px, 0.001)) / log(2.0))), 0, chi("levels") - 1);
usd_setvariantselection(0, @primpath, chs("variantset"), chs("prefix") + itoa(lod));
```

| Parameter | Meaning |
|---|---|
| `camera`, `resx` | Camera prim and width of the image in pixels |
| `variantset`, `prefix`, `levels` | Name of the variant set, `LOD_`, number of levels |
| `fullpx` | From this size in pixels on, level 0. Every halving of the size selects the next level |
| `start`, `end`, `step` | Frames that are looked at. The largest size counts |

The code is for perspective cameras. With an orthographic camera the size does not depend on the distance.

- **One level per shot** (`start` and `end` = the frame range) is the best choice for final frames: nothing pops, and one USD
  file holds the sequence.
- **A level per frame** (`start` and `end` = `$F`) needs a USD file per frame, or a script that selects the variants
  (**Husk Pre-Frame** of the USD Render ROP, `husk --preframe-script`), because USD cannot animate a variant
  selection. For the same reason a level never changes within the shutter.
- **Instances**: the wrangle works on instanceable prims. Assets of the same level share their geometry. A point instancer
  needs every level as a prototype; its `protoIndices` select them and can be animated.
- **Mirrors and lenses** can show a far or hidden asset large. The code looks at the distance only, so assets behind the
  camera keep their level, but leave assets seen in a close mirror out of Primitives.

LOD saves memory and loading time for heavy assets that are not instanced. Many instances of one asset are cheap
already, and more levels of it need more memory.

## Units

The scene renders in stage units (since Cycles 5.4 the delegate no longer scales it by the stage's
`metersPerUnit`), so Depth and Position passes are in stage units, like Karma's, and settings that
are distances (for example AO Distance, Mist Start and Depth, volume step sizes) are in stage units
too. Camera apertures and focal lengths are converted with `metersPerUnit`.
