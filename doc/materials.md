# Materials

Cycles renders three kinds of materials in Houdini:

1. **Cycles materials**, built from the Cycles shader nodes inside a **USD Cycles Material
   Builder**. This gives you every Cycles feature and matches Blender.
2. **Karma and MaterialX materials** (Karma Material Builder, MaterialX Standard Surface, OpenPBR,
   ...), which the delegate translates to Cycles nodes.
3. **UsdPreviewSurface** materials, also translated.
4. Houdini's **Principled Shader** and **Classic Shader** VOPs (VEX), translated from their
   parameters (see [Principled Shader (VEX)](#principled-shader-vex) and
   [Classic Shader (VEX)](#classic-shader-vex)).

When a material has several networks, Cycles uses its own network (render context `cycles`) first,
then the MaterialX networks (render contexts `mtlx` and `kma`), then a Principled or Classic Shader
VEX network (render context `vex`), then the universal network (UsdPreviewSurface). So a material can carry a
Cycles version next to its Karma version, and each
renderer picks its own.

## USD Cycles Material Builder

To create a Cycles material:

1. In a **Material Library LOP** (or another material network), press Tab and choose
   **Cycles > USD Cycles Material Builder**.
2. Dive inside. The Tab menu has a **Cycles** sub-menu with all Cycles shader nodes. The builder
   also accepts Houdini's USD Preview nodes.
3. Connect your shader (for example a **Cycles Principled BSDF**) to the surface input of the
   builder's output node, and a displacement network (for example **Cycles Displacement**) to its
   displacement input.

Volume shaders (Principled Volume, Volume Scatter, ...) can be connected to the surface input as
well: Houdini's builder authors every Cycles shader as the surface terminal, and the delegate sends
a volume shader to the Volume input of the Cycles material. For a surface with a volume inside, like
Blender's Surface and Volume outputs, connect both to the output node (the volume to its next free
input).

Volumes on open meshes (for example the Ocean LOP's interior, or a flat plane) only absorb where a
ray ends on another surface: Cycles drops object volumes on rays that leave the scene, while Karma
treats the open side as an infinite medium. To match Karma, close the interior mesh (give it depth
or a floor).

The builder is a regular Houdini material builder. Its parameters can be promoted, and the nodes
inside can be wired like any VOP network. When Houdini writes the material to USD, it uses the
Cycles shader translator that comes with the plugin, which converts ramps and angles (see
[Ramps, curves and angles](#ramps-curves-and-angles)).

### The Settings tab

Builders made with the shelf tool have a **Settings** tab like Blender's Material Properties >
Settings panel. The settings are authored as `config:cycles:<setting>` attributes on the material
prim, and only when they differ from their default. Unset settings use the Cycles defaults, which
are Blender's. Materials that are not Cycles networks (MaterialX, Karma, UsdPreviewSurface) use
Displacement and Bump for their displacement output, so it displaces the surface like in Karma.

Bump, normal maps and displacement follow the renderer that a node comes from: a Cycles node behaves
exactly as in Blender, and a MaterialX, Karma, UsdPreviewSurface or VEX shader node as in Karma. In a
material that mixes them, each node follows its own rule. The differences are in
[Bump and normal maps](#bump-and-normal-maps).

| Setting | USD attribute | Default | Description |
|---|---|---|---|
| Pass Index | `config:cycles:pass_id` | 0 | Index number for the Material Index render pass (render var with source name `material_id`) |
| Volume Stack Priority | `config:cycles:volume_stack_priority` | 0 | Nested dielectrics (see below). 0 disables it |
| Surface > Displacement | `config:cycles:displacement_method` | Bump Only | How the displacement output is used: Bump Only (`bump`), Displacement Only (`true`, true displacement of the surface) or Displacement and Bump (`both`, true displacement with bump mapping for the finer details) |
| Surface > Emission Sampling | `config:cycles:emission_sampling_method` | Auto | Sampling strategy for emissive surfaces: None, Auto, Front, Back, Front and Back |
| Surface > Transparent Shadows | `config:cycles:use_transparent_shadow` | On | Use transparent shadows for this material if it contains a Transparent BSDF. Turning it off renders faster but shadows are not accurate |
| Surface > Bump Map Correction | `config:cycles:use_bump_map_correction` | On | Apply corrections to solve shadow terminator artifacts caused by bump mapping |
| Surface > Cryptomatte Pass Through | `config:cycles:use_cryptomatte_pass_through` | On | The [Refracted Cryptomatte](aovs.md#refracted-cryptomatte) layers see through this material's transmission and transparency, rough glass included. Off keeps the material's own ID there |
| Surface > Cryptomatte Name | `config:cycles:cryptomatte_name` | (empty) | Name in the [Cryptomatte](aovs.md#cryptomatte) Material layers instead of the material's prim path. Materials with the same name share one matte |
| Volume > Sampling | `config:cycles:volume_sampling_method` | Multiple Importance | Sampling method for volumes: Distance, Equiangular, Multiple Importance |
| Volume > Interpolation | `config:cycles:volume_interpolation_method` | Linear | Interpolation of smoke and fire volumes: Linear or Cubic |
| Volume > Step Rate | `config:cycles:volume_step_rate` | 1 | Scale of the distance between volume shader samples. Lower values give more accurate and detailed results, but take longer |

Builders created with older versions have no Settings tab: right-click the builder (or several
selected builders) and choose **Add Cycles Material Settings**. The entry is only there when the
builder's surface output is wired to a Cycles shader, and not on builders that a locked digital
asset protects.

The Settings tab needs a Cycles shader as the surface of the builder. With a MaterialX, Karma or
UsdPreviewSurface shader, or with a Cycles shader inside a nested subnet, it does nothing.

### Convert Houdini materials to Cycles nodes

Cycles renders Houdini's Principled Shader and MaterialX materials as they are (see
[MaterialX and Karma materials](#materialx-and-karma-materials)). To edit one with Cycles nodes, right-click
it and choose **Convert to Cycles Material**. It works on:

- a **Principled Shader** (version 2.0),
- a MaterialX **Standard Surface** or **OpenPBR Surface**, or a material builder with one of them
  (USD MaterialX Builder, Karma Material Builder),
- several selected materials, or a Material Library LOP or `/mat` network: all their materials.

Each material gets a new USD Cycles Material Builder `<name>_cycles` next to it. The original does
not change and nothing is assigned: assign the new material yourself. One undo removes all new
materials, and converting again makes another one. From Python:
`cycles_convert.convert([hou.node("/mat/principledshader1")])`.

The converted material renders like the original in Cycles, since it uses the mapping that Cycles
uses for the original. What is different is listed in the comment of the new node:

- **Not carried over:** VOPs wired into a Principled Shader, its noise, vector and input
  displacement, volumes and other shaders on the output of the material (a displacement that is not
  a single MaterialX Displacement node), textures on Transmission Color and At Distance, packed colors, rounded edges;
  Coat Anisotropy of Standard Surface.
- **Approximated:** animated parameters and promoted parameters have their current value; the
  strength of a Principled Shader's normal map.
- **Kept as MaterialX nodes:** nodes without an equal Cycles node (Color Correct, noises, ...) are
  copied with their inputs. MaterialX nodes also work in a Cycles material.

Standard Surface becomes a Principled BSDF with a **MaterialX** folder that has three switches of
the renderer: its diffuse, metal and coat tint are calculated differently in MaterialX and Blender.
Set Diffuse Energy Compensation on and the other two off for Blender's look. OpenPBR Surface
becomes the OpenPBR BSDF node, which has the same inputs.

Not converted: materials that mix two surfaces, and Classic Shader, glTF PBR and other surfaces.

### Nested dielectrics

Water in a glass with ice cubes is modeled with overlapping surfaces: the water surface goes a
little into the glass wall, and the ice cubes go a little out of the water. Give the materials a
**Volume Stack Priority**, higher for the medium that wins where they overlap, for example glass
3, ice 2, water 1. Inside a medium of higher priority, the Glass, Refraction and Principled BSDFs
(and the MaterialX and OSL dielectric closures) of a lower priority material are skipped like a
Transparent BSDF. The others refract with the IOR relative to the medium on the other side
(water to glass: 1.5 / 1.33), so there is no dark ring of total internal reflection at the
interfaces. Media of the same priority nest: inside a medium of its own priority a surface refracts
against that medium, so overlapping objects of one material merge. With a scene default priority
(Karma priorities, see below) they do not nest: overlapping objects of equal priority refract at
each of their surfaces, as in Karma. Thin-walled materials have no inside and are not entered,
whatever their priority, so a single sheet works as a window (with OSL, only a sheet that has
transmission or subsurface). Like Blender's proposed Volume Stack Priority (PR #118478).

Where media overlap, only the volume (absorption, scattering) of the highest priority is rendered. Dispersion and thin
films use the IOR of each medium against air, so enter the real values. A skipped surface costs no bounce, not even a
transparent one. The camera can be inside the media, for example under water: the mesh around it must be closed, with normals to the
outside, seen by camera rays, of a material that transmits light, and with a plain IOR value (a texture on it is not read there; the value below it counts). The media are found once, at the
middle of the shutter, for the middle of the lens and of the near clipping plane, and dispersion of the medium around the camera
starts at the first surface.

Limits: at most 7 nested media are tracked, and shadow rays, Shadow Caustics and subsurface scattering ignore
priorities.

Karma's **Dielectric Priority** also works, per object (`primvars:karma:object:dielectricpriority`,
Karma tab of the Render Geometry Settings LOP) and per material (`inputs:karma:dielectricpriority`,
Karma Material Properties). In Karma 0 is the highest priority and the default, so while any prim
has a Karma priority, the dielectrics without one take priority 0, as in Karma: for glass (unset),
ice 1 and water 2, the glass wins. The render setting `cycles:integrator:dielectric_default_priority`
(Cycles numbers, 0 none) sets this scene default instead. Karma priority `k` is Cycles priority
`1000 - k`. An object priority overrides the material's, as in Karma (geometry properties beat
Karma Material Properties): **Dielectric Priority** on the Cycles tab of the Render Geometry Settings LOP
(`primvars:cycles:object:dielectric_priority`) in Cycles numbers (higher
wins, 0 turns it off for the object), else the Karma one. A surface with only an object or the
default priority enters its medium only when it has a dielectric closure (an IOR other than 1) and
the path did not pass through its transparency: cutout cards (alpha), fog and volume boundaries
never mask the media they are in. A surface that entered its medium always leaves it at a back face. Limits: an open
surface (card, plane) with an object priority that is entered through a mask, for example a cutout
leaf with a priority from a Render Geometry Settings LOP on `/*` inside water, never leaves its
medium and masks the lower priority dielectrics after it on the path; give such cards no priority.
Any synced material with a Karma priority turns the scene default on, also when nothing is bound
to it, so equal priorities no longer nest in the whole scene. Not read: the global
Dielectric Priority of the Karma render settings.

Both object priorities can differ per point of a point instancer (an array on the instancer, for example
from a point attribute of the SOPs): each point is then an object of its own, not part of an instance array.

True displacement subdivides nothing by itself: Cycles displaces the vertices the mesh has. Turn
on **Adaptive Subdivision** for the object (Render Geometry Settings LOP, Cycles tab) so Cycles
dices the mesh finely enough, also for polygon meshes (see [objects.md](objects.md#subdivision)).

## The shader nodes

Every user-facing Cycles shader node is a VOP node named **Cycles <Blender name>** (node type
`cycles_<cycles name>`). The nodes are laid out like Blender 5.3's shader nodes: the same parameter
order, labels, menus, collapsible panels (tabs on the Principled BSDF and OpenPBR nodes), rules for hiding inputs and default values. Parameter
names are the Cycles socket names, so USD files are portable between Houdini and other Cycles
hosts. Every node's inputs, defaults, ranges and menu choices are listed in
[nodes.md](nodes.md), and F1 on a node shows the same list in Houdini's help browser.

The Tab menu groups the nodes like Blender's Add menu:

| Tab menu | Nodes |
|---|---|
| Cycles > Input | Ambient Occlusion, Attribute, Bevel, Camera Data, Color Attribute, Curves Info, Dome Texture (world materials, see [world.md](world.md)), Fresnel, Geometry, Layer Weight, Light Path, Object Info, Outline (not in Blender, see [below](#outline-node)), Particle Info, Point Info, Raycast, Scene Time, Tangent, Texture Coordinate, UV Map, Volume Info, Wireframe |
| Cycles > Input > Constant | Color, Value |
| Cycles > Output | AOV Output |
| Cycles > Shader | Add Shader, Background, Diffuse BSDF, Emission, Glass BSDF, Glint BSDF (not in Blender, see [below](#glint-bsdf-node)), Glossy BSDF, Hair BSDF, Holdout, Layered BSDF (not in Blender, see [below](#layered-bsdf-node)), Metallic BSDF, Mix Closure Weight, Mix Shader, Principled BSDF, Principled Hair BSDF, Principled Volume, Ray Portal BSDF, Refraction BSDF, Sheen BSDF, Subsurface Scattering, Toon BSDF, Translucent BSDF, Transparent BSDF, Volume Absorption, Volume Coefficients, Volume Scatter |
| Cycles > Displacement | Bump, Displacement, Normal Map, Vector Displacement |
| Cycles > Color | Blackbody, Brightness/Contrast, Color Ramp, Combine Color, Gamma, Hue/Saturation/Value, Invert Color, Light Falloff, Mix (color), Mix (Legacy), RGB Curves, RGB to BW, Separate Color, Wavelength |
| Cycles > Texture | Brick, Checker, Environment, Gabor, Gradient, IES, Image, Magic, Noise, Sky, Voronoi, Wave and White Noise Texture |
| Cycles > Utilities > Math | Boolean Math, Clamp, Float Curve, Integer Math, Map Range (float), Math, Mix (float) |
| Cycles > Utilities > Vector | Combine XYZ, Get Vector Component, Map Range (vector), Mapping, Mix (vector, uniform and non-uniform factor), Normal, Parallax Occlusion, Radial Tiling, Separate XYZ, Set Normal, Vector Curves, Vector Math, Vector Rotate, Vector Transform |
| Cycles > Script | Script (OSL), see [osl.md](osl.md) |

Blender's Mix and Map Range nodes switch their data type with a menu. In Cycles each data type is
a separate node, so the Tab menu has several nodes labelled **Cycles Mix** (one for colors under
Color, one for floats under Utilities > Math, two for vectors under Utilities > Vector: with a
single factor and with a per-component factor) and two labelled **Cycles Map Range** (float and
vector). The node type names tell them apart: `cycles_mix_color`, `cycles_mix_float`,
`cycles_mix_vector`, `cycles_mix_vector_non_uniform`, `cycles_map_range`, `cycles_vector_map_range`.
**Mix (Legacy)** (`cycles_mix`) is the old color mix node.

The **Background** shader is meant for world shaders, see [world.md](world.md).

The **Principled BSDF** has one input Blender does not have: **Transmission
Roughness** (`transmission_roughness`, Transmission panel) is the roughness of the refraction,
while Roughness stays the roughness of the reflection, for frosted glass with a sharp highlight.
The default -1 (any value below 0) uses Roughness for both, as in Blender. With the OSL shading
system the split is approximate: thin walls use the transmission roughness for both lobes, and
rough split glass is slightly darker.

### Defaults

Houdini only writes parameters that differ from the node's default value. The delegate applies the
same defaults as the UI (Blender's defaults, which sometimes differ from the raw Cycles defaults),
so an untouched parameter renders the value you see in the parameter editor.

### Ramps, curves and angles

- **Color Ramp**, **Float Curve**, **RGB Curves** and **Vector Curves** use Houdini ramp
  parameters. When the material is written to USD, the Cycles shader translator bakes each ramp to
  the 256-entry lookup table Cycles uses, with each key's own interpolation. Houdini's monotone
  cubic keys approximate Blender's curve handles, so curves can differ slightly from the same curve
  drawn in Blender. RGB Curves apply the combined curve (C) first and then the R, G and B curves,
  like Blender. Vector Curves map -1..1 to -1..1, like Blender. A Color Ramp whose keys are all
  Constant becomes a constant interpolation ramp.
- **Color Mode** of the Color Ramp interpolates the colors in RGB, HSV or HSL, and **Hue
  Interpolation** chooses the way around the color wheel, like in Blender. HSV and HSL are always
  linear between the keys. Houdini's ramp widget still draws the RGB colors.
- **Angles are in degrees**, like in Blender: Mapping and texture mapping rotation, Vector Rotate,
  Sky Texture, Gabor Texture, hair offsets and others. The translator writes radians to USD, so USD
  files keep Cycles units. A Parameter or Constant VOP wired into an angle is in degrees too. Hip
  files saved before angles were shown in degrees are converted once when they are loaded; animated
  angles in such files stay in radians and need to be fixed by hand.
- **Texture Mapping** inputs (Location, Rotation, Scale) can be promoted to material parameters and
  keep their value. A texture or other shader node wired into them has no effect.
- Ramps and degrees rely on the shader translator in the plugin's `husdplugins` folder. If it is
  missing (for example when an incomplete install is on the Houdini path), ramps fall back to
  Houdini's own ramp export, which loses per-key interpolation.

### Textures

The **Image Texture** and **Environment Texture** nodes read any image format OpenImageIO reads,
and Houdini's `.rat` files (also `<UDIM>` and `<UVTILE>` tiles, MaterialX/Karma images and
dome/rect light textures): those are converted once with Houdini's image library to TIFF files with the same data type in
`%TEMP%\hdCycles_houdini_images` (again when the `.rat` file changes), which Cycles reads like any
other file. Delete that folder to free the space.

- **Color space:** leave it on automatic for colors: the file rules of Houdini's OpenColorIO configuration decide, else
  the file type (`.exr` and `.hdr` Linear Rec.709, 8 and 16-bit files sRGB), as in Karma. Use a raw or non-color space
  for data textures (roughness, normal maps, masks). See [Color](rendering.md#color).
- **UDIMs:** file names with `<UDIM>` (`1001`, `1002`, ...) or `<UVTILE>` (`u1_v1`, `u2_v1`, ...)
  read all tiles found next to the file.
- **Missing files** render with the node's missing color.
- **Copernicus and COP images** (`op:` paths, in the Houdini session): converted with Houdini's
  image library into the same cache folder as `.rat` files, and converted again only when the COP
  cooks a different image. When the COP network changes (or the frame changes, for a time
  dependent COP), Houdini tells the render and the images update without a material edit, like
  with Karma. **Reload Textures** converts them again too.
- **Texture cache and size limit:** see [rendering.md](rendering.md#texture-cache).
- **Changed files:** a texture file that changes on disk is reloaded the next time the material is
  edited. To reload without editing anything, use **Reload Textures** in the viewport's renderer
  menu.

### Ptex textures

The **Image Texture** node reads Ptex files (`.ptx`, for example painted in Mari) like Karma: no UV
map is needed, every face of the mesh has its own texture in the file, found by the face's index.
Ptex is part of the Houdini builds (`WITH_CYCLES_PTEX`, using Houdini's Ptex library). Tested with
the Ptex sample files of ptex.us (teapot, pentagon, mixed quad/triangle mesh, holey cube, bunny).

- **Quad-type and triangle-type files.** Triangle-type files (for example from Loop-subdivided
  assets, like the bunny sample) need a mesh made only of triangles, with or without render-time
  subdivision (Loop meshes render without it; bilinear and Catmull-Clark, adaptive or not, read
  the file across the three sub-faces of each triangle). On a mesh without subdivision, quads and
  n-gons render the missing color; on a subdivided mesh that mixes triangles with quads or n-gons
  the file is read at the wrong faces. Each triangle texture is resampled to a square texture with
  the file's resolution, so it looks slightly softer than the file at close range. On Catmull-Clark
  meshes the texture follows the triangle linearly over each sub-face, while the surface is the
  smooth limit surface, so it can sit slightly differently than in the painting application.
- **Same faces as painted:** the mesh needs the face order and corner order the file was painted
  on (hole faces count too). Left-handed meshes (`orientation = leftHanded`) read the file like
  right-handed ones.
- **Meshes without subdivision:** quads work. With quad-type files, triangles and n-gons render
  the missing color, with one warning per mesh in the render log ("non-quad faces ... need
  subdivision"; meshes made only of triangles do not warn, they are taken for triangle-type
  files): their Ptex sub-faces come from the subdivision. Turn on render-time subdivision
  (bilinear or Catmull-Clark) for such meshes. On quads, the texture is interpolated over the two
  triangles of each quad: exact on parallelogram quads, slightly off on other quads.
- **Filtering:** **Linear**, **Closest**, and **Cubic** (**Smart** is cubic) like other images.
  Face edges blend with the neighboring faces, so seams do not show. Where the faces have different
  resolutions the edge is resampled linearly, which can differ slightly from Karma's Ptex filter.
  There are no mip levels: dense textures far from the camera alias like images without the
  texture cache (anti-aliasing averages it out).
- The **Vector** input and the projection are not used. Color space, alpha and the missing color
  work as with other images.
- **Memory:** the file is unpacked into one texture, about 2 to 6 times the file size, up to
  16384 x 65000 texels per file (bigger files render the missing color, with a warning). The
  texture size limit scales it like other images, and then face edges blur into each other.
- **OSL:** with **Open Shading Language** on (`cycles:shading_system`), Ptex files render the same
  as without it, on CPU and OptiX.
- Switching a material to a Ptex file in the viewport also updates subdivided meshes (they are
  diced again).

### Layered BSDF node

The **Layered BSDF** node (`cycles_layered_bsdf`, Cycles > Shader, not in Blender) is a rough
dielectric coat over a diffuse (Lambert or Oren-Nayar) or metal base, with an absorbing and scattering layer in
between. The Principled BSDF weights the base by the light its coat lets through; this node follows
the light bouncing between coat and base (a short random walk per evaluation), so a rough or
tinted coat darkens and saturates the base like a real varnish. **Base Type** is Diffuse or Metal,
**Base Color** the diffuse albedo or the metal's reflectance at normal incidence (Schlick),
**Base Roughness** the metal's roughness, **Diffuse Roughness** the diffuse base's Oren-Nayar roughness
(0, the default, is Lambert; the same model as the Diffuse BSDF's roughness), **Coat Tint** the transmittance of the layer at normal
incidence and **Coat Scatter** its scattering depth (0 to 4). **Coat IOR** is clamped to 1.05 to 4,
and a Coat Roughness below about 0.03 renders as 0.03. **Energy Compensation** (on by
default) adds the light a rough coat surface, a rough metal base and a rough diffuse base scatter more than once, so
a white base under any coat stays white in a white furnace (the metal base like Cycles' Metallic
BSDF with Multiscatter GGX, the diffuse base like the Diffuse BSDF's Oren-Nayar); off, rough coats and rough metal bases render darker, and a rough diffuse base uses MaterialX's uncompensated Oren-Nayar (a white base
under a coat of roughness 0.7 reflects about 56 %). The stack is opaque. It renders with SVM and OSL, on the
CPU and the GPU, and costs more than the Principled BSDF's coat.

MaterialX `layer` nodes of a coat over a diffuse or metal base reach it by default (`HD_CYCLES_MTLX_LAYER_EXACT=0` turns it off, see
[MaterialX](#materialx-and-karma-materials), BSDF layering).

With a diffuse base, the reflection of the coat is in the glossy passes and the light that went
through the coat is in the diffuse passes, the Albedo AOV included, as with other coated materials.
Light path expressions, the **Diffuse** and **Specular** multipliers of lights and the bounce limits
follow the same split. With a metal base everything is glossy. Where a coated diffuse fills the image,
a GPU render took about 20 % longer than with one closure for both parts (RTX 4090); a metal base and
scenes without the node cost nothing more.

### Glint BSDF node

The **Glint BSDF** node (`cycles_glint_bsdf`, Cycles > Shader, not in Blender) is the Glossy BSDF (multiscatter GGX)
made of a finite number of tiny mirror flakes, which sparkle: car paint flakes, snow, sand, glitter, brushed or
blasted metal. Each pixel counts the flakes inside its footprint that face the half vector (the counting method of
Deliot and Belcour, "Real-Time Rendering of Glinty Appearances using Distributed Binomial Laws on Anisotropic
Grids", 2023), so the sparkles stay put when the camera moves and fade into the plain glossy look with distance.

- **Vector** is the texture space of the flakes (the UV map by default); the footprint comes from its screen space
  derivatives, so scaling the UVs scales the flakes.
- **Density** is log10 of the flakes per unit of UV area (0 to 16, default 8): 8 is a hundred million flakes over the
  0 to 1 UV square. Low values give few, bright sparkles; high values converge to the Glossy BSDF.
- **Glint Roughness** is the angular size of one sparkle (0 to 1, default 0.2): small values give sharp pin points,
  large ones soft, dense glitter.
- **Randomness** varies the density from place to place (0 to 1).
- **Color**, **Roughness**, **Anisotropy**, **Rotation**, **Normal** and **Tangent** are those of the Glossy BSDF.
  Roughness is the spread of the flake directions.

On average over many pixels the node reflects exactly the light of the Glossy BSDF with the same settings (white
furnace test). For car paint, add it to a Principled BSDF with **Add Shader** (flakes in the coat) or mix it in;
for snow, mix a little of it into a white Diffuse BSDF. It renders with SVM and OSL, on the CPU and the GPU. In
reflections seen through a rough surface the sparkles turn into the plain glossy reflection when **Filter Glossy**
is on. MaterialX, OpenPBR and the Principled BSDF have no glint input: use the node.

### Raycast node

The **Raycast** node casts a ray and reads the hit point. Its **Attributes** panel has four slots:
type an attribute name into a slot, and the slot's color, factor and alpha outputs return that
attribute at the hit point (like the attribute outputs Blender adds to its Raycast node). Objects
can be hidden from Raycast rays with the **Raycast** toggle of their ray visibility (see
[objects.md](objects.md)).

Raycast rays stop at every surface, also at glass and water: a shader that casts a ray to the sun for its
shadows finds everything under a water surface in shadow. Turn the **Raycast** visibility of the water or
glass off. The [Outline node](#outline-node) casts such rays too.

### Parallax Occlusion node

The **Parallax Occlusion** node (Cycles > Utilities > Vector, not in Blender) returns the texture
coordinates where the view ray hits a height map below the surface, for bricks, tiles or cobbles
that look deep without displacement. Connect the height map (1 = the surface, 0 = the deepest
point; heights below 0 count as 0) into **Height** and the node's **Vector** output into the
Vector input of the color, normal and roughness textures. **Depth** is the depth of the height field in UV units, **Steps** the
number of layers searched (1 to 64, more is slower but avoids stepping at grazing angles), **UV Map** the
UV map of the tangent frame (empty: the default UV map, like the Normal Map node).

The delegate expands the node into standard nodes: Steps + 1 copies of the nodes linked to Height,
each reading the texture coordinates of one layer. In those copies, the inputs that read UVs
(unlinked texture Vector inputs, links from a Texture Coordinate or UV Map UV output, or from the
same output as the node's own Vector input, or from an Attribute or MaterialX node that reads
the same UV map by its name, `st` or `uv` for the default one) read the shifted coordinates; procedural textures on
Generated or Object coordinates are not shifted. A
Parallax Occlusion node inside the Height of another one multiplies the steps of both: keep Steps
low there. The node was tested on the CPU (SVM and OSL) and on the GPU with OptiX and SVM. With OSL on OptiX
the render stops with "Requested OSL group data size" above a few Steps (in a test 6, with Inside 4): use SVM there.

**Inside** cuts the outline of flat cards, walls and signs along the relief. It is 1 where the ray hits
the height map inside the rectangle from **Cut Min** to **Cut Max**, and 0 where the ray leaves the
rectangle first. Connect it to the **Alpha** of the Principled BSDF, or use it as the factor of a Mix
Shader between a Transparent BSDF (first) and the surface.

- The rectangle is in the texture coordinates of the Vector output. With a Mapping of scale 4 in front,
  set Cut Max to 4, 4.
- The shadow on other objects has the same outline, from the front and from behind. Depth in the cut is that of the
  object behind it. The relief casts no shadow on itself, and visible pixels keep the depth of the flat surface.
- At grazing angles raise Steps: thin parts of the relief can be missed with few layers. Against real geometry
  seen at 80 degrees, 0.2 % of the pixels were wrong with 16 Steps and 0.04 % with 64.
- Every shadow ray that meets the material searches the height map too: a floor completely in the shadow of a cut wall
  took 1.8 times as long to render (32 Steps, OptiX), the wall itself hardly longer than without the cut. Use Inside where the border of
  the wall shows, and leave it unconnected elsewhere: then nothing is added.
- The outline of a sphere or a column does not change. Use true displacement there
  ([Subdivision](objects.md#subdivision)).

### Outline node

The **Outline** node (`cycles_outline`, Cycles > Input, not in Blender) draws ray-traced lines like
Karma's outlines, for toon and technical renders. It casts rings of rays around the shading point
from the origin of the incoming ray and returns 1 where they find an edge:

| Output | Line where |
|---|---|
| Contour | the rays miss the object or hit another object (silhouettes and overlaps) |
| Crease | the normal at the hit turns by more than Crease Threshold (hard edges) |
| Depth | the hit is off the tangent plane by more than Depth Threshold (folds over a far surface) |
| Line | any of them (the largest of the three) |

Use Line as the factor of a Mix Shader between the shader and a black Emission. Lines are drawn
on the near side of an edge only. Like Karma's, a line is the share of the rays that find the
edge: a straight edge through the shading point gives 0.5, a corner up to 0.75, a strip thinner than
the stencil 1.

| Input | Default | Description |
|---|---|---|
| Radius | 0.002 | Width of the line, as the tangent of the cone angle around the incoming ray (so for the camera it does not depend on the distance or the resolution; see below for mirrors and glass) |
| Depth Threshold | 0.5 | Depth line limit, relative to the distance along the ray to the tangent plane |
| Crease Threshold | 0.1 | Crease line limit, as 1 - cos of the angle between the normals |
| Depth Blend | 0 | 0 keeps the line width constant on screen, 1 makes it a width in stage units |
| Id Threshold | 0.001 | With an Id: a contour line where the id at a hit on the same object differs by more than this |
| Id | 0 | Linked: the id (a texture, a primvar; Karma's `export_outline_id`), read at the shading point and, with the hit's attributes, position, normal and UV, at the hits. Unlinked: Id Attribute |
| Id Attribute | (empty) | A primvar read at the shading point and at the hits as an id, when Id is not linked; empty: no id lines |
| Samples | 4 | Rays in the first ring (1 to 64) |
| Stencils | 1 | Rings of rays (1 to 4); ring k has Samples * 2^k rays, so Stencils 3 casts 7 * Samples rays |
| Secondary Samples | 4 | Rays in the first ring for reflections and refractions (1 to 64) |
| Secondary Stencils | 1 | Rings of rays for reflections and refractions (1 to 4) |
| Primary | On | Lines seen by the camera |
| Secondary | On | Lines in glossy reflections and refractions |
| Random | Off | Rotate the rings randomly per point: less stepping, more noise |

**Lines in mirrors and behind glass:** the angle of Radius starts at the last bounce, not at the camera.
A line that is 2 units behind a mirror 8 units away is 5 times thinner than the same line seen
directly at 10 units. To even the widths out, set **Depth Blend** to 1, so that Radius is a length, and let
it grow with the distance to the camera:

1. **Camera Data** node, output View Distance.
2. **Math** node (Multiply) with the width as the second value, for example 0.002.
3. Its output into **Radius** of the Outline node, with Depth Blend 1.

Seen directly, the lines are as wide as with Radius 0.002 and Depth Blend 0. In the mirror of the example they
are 0.8 times as wide instead of 0.2 times, as View Distance is measured straight to the camera and not along the path.

Radius, the thresholds (Id Threshold too), Id and Depth Blend can be linked. Like Parallax Occlusion, the delegate
expands the node into standard Raycast and math nodes (about 17 nodes per ray), so it works with
SVM on every device and with OSL on the CPU, but not with OSL on OptiX: there the outputs are 0 (no Raycast there, see
[osl.md](osl.md#limits)). Rays for other ray types (diffuse bounces, shadows) are not traced, and
the outputs are 0 there. More samples and stencils give wider, smoother lines and cost render
time. To draw lines on every surface without editing materials, use the **Outlines** render
settings instead (they also read Karma's outline settings and write the outline AOVs): see
[Render settings](render-settings.md#outlines) and [AOVs](aovs.md#outlines). The lines were
compared with Karma's outlines on test scenes (contours, creases and depth lines on the near
side of an edge, same placement).

### Geometry node: Pointiness and Random Per Island

The **Geometry** node's **Pointiness** (convex edges bright, concave dark, for edge wear and dirt
masks) and **Random Per Island** (a random value per connected part of a mesh) work on meshes like
in Blender. They are computed only when a shader uses them, and again when the points move or the
topology changes. Subdivision meshes get them on the control mesh, interpolated by the
subdivision, like Blender. Pointiness matches Blender's on the same mesh; Random Per Island has the
same islands as Blender, but different values per island.

### AOV Output node

The **AOV Output** node writes a value to a shader AOV, which you render with a render var of the
same name (an Extra Render Var with Source Type Shader AOV on the Cycles Render Settings LOP, see
[aovs.md](aovs.md#extra-render-vars)). In
Houdini it is a pass-through node: connect your shader into its **shader** input and its output
into the material output. Houdini only exports nodes connected to the output, and the delegate
skips the pass-through when it builds the Cycles shader. You can chain several AOV Output nodes.

### Reading attributes (primvars)

The **Attribute**, **UV Map**, **Color Attribute**, **Normal Map** and **Tangent** nodes read USD
primvars by name, including Houdini's names (`Cd`, `uv`, `Alpha`, ...) and per-instance primvars of
instancers. See [objects.md](objects.md#primvars-in-shaders).

## Brushed metal

The **Cycles Brushed Metal** LOP (Tab menu: **Cycles > Cycles Brushed Metal**) creates a brushed
metal material with procedural brush lines, without image files, and assigns it to the primitives
in **Assign To**.

| Parameter | Default | Description |
|---|---|---|
| Material Path | `/materials/$OS` | Material to create |
| Assign To | (empty) | Primitives that get the material. Empty: only create it |
| Metal Color | 0.6, 0.6, 0.6 | Color of the reflection |
| Roughness | 0.35 | Roughness of the metal |
| Anisotropy | 0.8 | How much highlights stretch across the brush lines. 0: round highlights |
| Brush Pattern | Linear | Linear: straight lines in the UV map. Radial: circles around the middle of the UV map (0.5, 0.5), for turned parts |
| Brush Angle | 0 | Direction of straight lines in the UV map, in degrees: 0 along U, 90 along V |
| Line Scale | 200 | About how many brush lines there are across the UV map |
| Line Strength | 0.5 | How much the lines change the roughness and tilt the surface. 0: no visible lines |

- **UVs:** the lines and the highlight direction follow the object's default UV map. For the
  Radial pattern project the UVs flat along the axis of the part, with the axis at 0.5, 0.5.
  Without UVs the metal has no lines and round highlights. Curves have round highlights as well.
- **Line Scale depends on the UV map**, not on the size of the object: where the UVs run from 0 to 4 there
  are 4 times as many lines as where they run from 0 to 1. Give parts of one object the same UV size.
- **A turned knob needs two nodes:** Radial for the face, with flat UVs around 0.5, 0.5, and Linear for the
  side, with U around the axis (Brush Angle 0).
- **The fans of light on a turned face** need narrow lights that the face mirrors to the camera: in a test a
  small light near the mirror direction made the brightest direction 12 times as bright as the darkest. A
  wide light fills the whole face evenly (1.1 times), and a small light far from the mirror direction
  leaves it nearly black.
- **Far from the camera** many lines share a pixel and average out to a smooth surface with the
  same stretched highlight. If a render with few samples is noisier there, lower Line Strength or
  Line Scale.
- The values can be animated.
- For textures or other changes, build your own network: the Tangent node of a Cycles material
  gives the UV direction (UV Map), or circles around the middle of the object's bounding box
  (Radial), not around the middle of the UV map. The Metallic and Principled BSDFs stretch the
  highlight **along** the tangent, so it has to run across the brush lines.

## UsdPreviewSurface

UsdPreviewSurface materials are translated to a Principled BSDF, UsdUVTexture to an Image Texture
node and UsdPrimvarReader to an Attribute node. The results match Karma within a few percent.

| UsdPreviewSurface input | Cycles translation |
|---|---|
| `diffuseColor` | Base Color (USD's default 0.18) |
| `emissiveColor` | Emission Color, strength 1 |
| `metallic`, `roughness`, `ior` | Metallic, Roughness, IOR (metallic workflow) |
| `useSpecularWorkflow`, `specularColor` | Specular workflow: specularColor is the reflectance at normal incidence (F0) and becomes the Specular Tint; metallic and ior are not used |
| `clearcoat`, `clearcoatRoughness` | Coat Weight, Coat Roughness (USD's default 0.01) |
| `opacity`, `opacityThreshold` | Alpha; an opacityThreshold above 0 makes a cutout. `opacityMode` is not used: opacity is always presence (no refraction for `transparent`). In MaterialX materials the threshold and the specular workflow are applied the same way (untested) |
| `normal` | Tangent space normal, decoded as in Karma ([Bump and normal maps](#bump-and-normal-maps)) |
| `displacement` | Displacement node in object space: Height = displacement, Midlevel 0, Scale 1. How it is used follows the material's Displacement setting (Bump Only by default) |
| `occlusion` | Not translated |

| UsdUVTexture / UsdPrimvarReader | Cycles translation |
|---|---|
| `file`, `st`, `wrapS`/`wrapT` | Image file, texture coordinate, extension (`repeat` = periodic, `clamp`, `black`, `mirror`). Unauthored or `useMetadata` in both directions uses the wrap mode stored in the file, like Karma: OIIO's `wrapmodes` of `.exr`, `.tif` and `.tx` files (written by `maketx` or `imaketx --wrap`), the `swrap` texture option of `.rat` files. Cycles has one extension per image node, so the s mode is used for both directions. Files without a wrap mode are black outside 0..1, the UsdUVTexture spec's fallback. Black (also MaterialX `constant`) keeps the full texel values up to the image edge, as Karma: the image clamps and is multiplied by a 0..1 mask of the texture coordinate (6 more shader nodes), because Cycles' own black extension darkens the outer half texel. A mode authored in either direction is used instead of the file's. `<UDIM>` and `<UVTILE>` files always clamp to their tile edges, whatever the wrap, as in Karma (also for MaterialX `image` and `tiledimage`) |
| `sourceColorSpace` | `raw` reads data, `sRGB` is sRGB, `auto` and `unknown` are automatic ([Color](rendering.md#color)). USD's standard names (`srgb_rec709_scene`, `lin_rec709_scene`, ...) use the OpenColorIO space of that name; `srgb_rec709_scene` and `lin_rec709_scene` also work without it, other names are then read as scene linear |
| `scale`, `bias` | Applied to the outputs (for example to unpack normal maps), as values or connected, through a Vector Math node; a connection wins over a value authored next to it. A connected scale or bias applies to the color only: the alpha output uses the authored value |
| `fallback` | Color for missing files and UDIM tiles (black by default, like Karma), and for geometry without the primvar of a primvar reader |
| `rgb`, `a` | Color with associated alpha, and the file's alpha, as in Karma (see [Image alpha](#image-alpha)) |
| `r`, `g`, `b` | The channels of the color (with associated alpha, after scale and bias), through a Separate Color node. A single channel texture repeats its value in all three, a two channel texture its first channel, like the UsdUVTexture spec |
| `UsdTransform2d` | Mapping node (Point): `in` times `scale`, rotated counterclockwise by `rotation` degrees, both about the UV origin (0, 0), plus `translation` (untested). Connected `rotation`, `scale` and `translation` are ignored with a warning: their authored values are used |

### Image alpha

UsdUVTexture and the MaterialX image nodes (`image`, `tiledimage`, the hex tiled images) return the
color with associated (premultiplied) alpha, as Karma does, whether the alpha output is used or not.
The alpha output is the file's alpha.

- Files with straight alpha (PNG, TGA, straight TIFF) are premultiplied per texel in linear space
  when the image is loaded: the color space conversion first, then times alpha, before any filtering
  or mipmaps, so hard alpha edges (cutouts) have no colored fringe. 8- and 16-bit files with straight
  alpha are then stored as half float (twice the memory of an 8-bit RGBA image).
- Files with associated alpha (EXR, associated TIFF, Houdini's `.rat` and `op:` images) are converted
  as stored, without unpremultiplying first, as Karma does for `.rat` and sRGB-tagged EXR files. So an
  8-bit `.rat` (premultiplied in its sRGB encoding) reads darker at alpha < 1 than with Cycles'
  Automatic alpha.

These nodes use the Cycles alpha type `auto_scene_linear`. The Cycles Image Texture node of Cycles
shader networks and the light textures (rect light, dome) keep Blender's Automatic alpha, where 8-bit
files are premultiplied in their sRGB encoding and the color is unpremultiplied when the Alpha output
is connected. A file that is read by both kinds is loaded twice, once per alpha type.

Not like Karma: data images (MaterialX `vector`/`float` outputs, or the `raw` color space) with
straight alpha are read unpremultiplied; Karma premultiplies 8-bit ones in their sRGB encoding.

## Principled Shader (VEX)

Houdini's **Principled Shader** VOP (`principledshader::2.0`, in a Material Library or assigned
from `/mat`) is a VEX shader that Cycles cannot run. Houdini also writes a UsdPreviewSurface
version of it, but that preview has no subsurface, transmission, sheen, anisotropy or metallic.
So the delegate reads the VEX shader's parameters (render context `vex`) and builds a Principled
BSDF from them. The [Classic Shader](#classic-shader-vex) is translated the same way. Other VEX
shaders (Material Builders, the Hair, Toon, MatCap and Pyro shaders) render their UsdPreviewSurface
preview, as before, or the default material when Houdini writes none (Hair Shader).

| Principled Shader parameter | Cycles translation |
|---|---|
| Base Color, Albedo Multiplier, Use Point Color | Base Color (times `displayColor`, 1 without it) |
| Roughness, Metallic, IOR | Roughness and Diffuse Roughness (Karma's diffuse is rough too), Metallic, IOR. Karma's rough diffuse loses more light than Cycles' energy preserving one, so the diffuse part of the Base Color is darkened by 1 / (1 + 0.345 x Roughness), fitted to Karma CPU |
| Reflectivity, Reflect Tint | Specular IOR Level = 0.5 x Reflectivity (it scales the reflectance at normal incidence), Specular Tint = white mixed by Reflect Tint to the hue of the base color (the base color divided by its luminance, as in Karma) |
| Anisotropy, Anisotropy Direction | Anisotropic (absolute value; a negative anisotropy turns the direction by 90 degrees, Karma swaps the tangents), Anisotropic Rotation = Direction / 2 (Houdini's 1 is 180 degrees), along the UV tangent as in Karma (Cycles' default tangent without UVs) |
| Coat, Coat Roughness | Coat Weight = 0.25 x Coat and Coat Roughness = 0.1 + 0.45 x Coat Roughness (Karma's coat reflection weight and roughness remap) |
| Transparency, Transmission Color, At Distance | Transmission Weight; the transmission color is an absorption inside the object (Volume Absorption, the color reached after At Distance). With a texture on either, the glass surface absorbs instead where the ray enters (a volume has no UVs), with the textures read there as in Karma: by (color x texture) ^ (depth / (At Distance x distance texture)), the depth being the object's thickness along the refracted view direction, mixed in by Transparency (this uses a ray cast, like Ambient Occlusion and Bevel) |
| Dispersion | Transmission Dispersion Scale = Dispersion, Abbe number 2.1 x (IOR - 1): Karma spreads the IOR by the same amount whatever the IOR; the factor is fitted to Karma prism renders (red - blue spread within 10 % at IOR 1.5 and 1.8). No dispersion with an IOR of 1 or less |
| Subsurface, Subsurface Distance, Subsurface Color, Scattering Phase, Use Point Color | Subsurface Weight, Subsurface Scale = distance, Subsurface Radius = Subsurface Color (it scales the distance per channel; times `displayColor` with Use Point Color), Subsurface Anisotropy. The base color is the subsurface color, as in Karma (a thick slab looks the same with and without subsurface). Random walk, whatever the SSS Mode (see below) |
| Sheen, Sheen Tint | Sheen Weight, Sheen Tint = white mixed by Sheen Tint to the hue of the base color |
| Emission Color, Emission Intensity, Use Point Color | Emission Color (times `displayColor` with Use Point Color), Emission Strength |
| Emission Illuminates Objects | Off: only camera rays see the emission (Light Path Is Camera Ray), as in Karma |
| Opacity Scale, Opacity Color, Use Point Alpha, Alpha Mode, Alpha Cutoff | Alpha (the average of the opacity color, times `displayOpacity` with Use Point Alpha); Opaque ignores all of it. Mask cuts out where the result, textures and point alpha included, is below the cutoff, and keeps the opacity elsewhere (Houdini compares the luminance of a colored opacity, Cycles its average) |
| Textures (Use Texture) | Image Texture nodes that multiply their parameter: base color, roughness, metallic, IOR, reflectivity, anisotropy, anisotropy direction, coat, coat roughness, transparency, dispersion, subsurface, subsurface distance, subsurface color, sheen, emission color, opacity color; the Reflect Tint and Sheen Tint textures scale the tint amount. Color textures use their Tint Intensity (1 + (texture - 1) x intensity up to 1, texture x intensity above), mono textures their Channel (luminance, red, green or blue). Base color Use Texture Alpha multiplies the alpha. Color spaces `auto` and `linear`, wraps Repeat, Streak (extend) and Decal (black) |
| UV Transform (Translate, Rotate, Scale) | A Mapping node (Texture) on the UVs of every texture, bump, normal and displacement map |
| Bump & Normals, Base and Coat | Normal map in tangent space, as in Karma: Effect Scale blends with the smooth normal, Flip X and Flip Y invert the red and the green channel, and the red channel does not follow mirrored UVs; or Bump (Effect Scale = Distance, Channel) on Normal; the coat uses the base map, or its own with Separate Coat Normals (Coat Normal) |
| Displacement, Texture Displacement | The VEX displacement shader's texture displacement. Displacement Along Normal: a Displacement node, height = Channel, midlevel = -Offset, scale = Effect Scale, object space (as in Karma 22: the displacement scales with the object). Vector Displacement: a Vector Displacement node in the Vector Space (UV Tangent, Object, World), scale = Effect Scale, Channel Order XYZ or XZY (in UV tangent space X runs along the U tangent, Y along the V tangent and Z along the normal; X is inverted). On the material's displacement output (displaced and bump mapped, like other non-Cycles materials) |
| Displacement, Noise Displacement | Along the normal, object space: the noise at the object space position x Frequency - Offset, Turbulence octaves with Roughness, times Amplitude, to the power of Attenuation. Perlin, Simplex, Original Perlin and Sparse Convolution use Cycles' fBM Noise Texture, Alligator a fractal Voronoi F1 distance (high near the cell points), each scaled to the mean and spread of the VEX noise. Cycles' noises are not VEX's: the frequency, octaves, mean and spread match (surface heights within about 20 % of Karma at the default Roughness), the pattern does not; Alligator's sparse bumps are smoother in Cycles, which shows with an Attenuation other than 1. The `rest` primvar is not used |
| Displacement, Input Displacement | The authored Normal Displacement value along the normal (object space) and Vector Displacement value in its Vector Space (constant offsets). VOPs wired into these inputs are not followed |
| Displacement, several enabled | Their offsets add up, as in the VOP |

Not translated: VOPs wired into the input displacement, the normal map spaces other than tangent space, fake caustics, priority, the packed
color / alpha and the per-lobe labels. The SSS Mode is not translated: Cycles' random walk matches
Karma's **Random Walk** mode (the same albedo and distance remapping; within 0.76 to 0.96 of Karma
on the test grid), while Karma's default **Full Subsurface Scattering** (an approximate profile) is
darker and redder, and its **Single Scattering** much darker. Karma's lobes are not Cycles', so the
result is close to Karma, not equal: on test grids of about 50 spheres the materials are within
0.86 to 1.15 times Karma CPU's brightness, except the SSS modes above, a subsurface distance much
larger than the object (Karma darker and redder) and tinted sheen (Cycles' sheen is brighter).

## Classic Shader (VEX)

Houdini's **Classic Shader** VOP (`classicshader`, Mantra's layered surface model) is translated
like the Principled Shader: the delegate reads the VEX shader's parameters and builds a Principled
BSDF. In the VOP the layers add up (diffuse and refraction weighted by the transmittance of the base
reflection, the reflections, the subsurface) and **Conserve Energy** scales the sum down to an
albedo of 1; Cycles' Principled BSDF layers them. Diffuse, subsurface and refraction share Cycles'
Base Color.

| Classic Shader parameter | Cycles translation |
|---|---|
| Diffuse: Enable, Intensity, Base Color, Use Base Color, Use Point Color, Roughness | Base Color = color x intensity (times `displayColor` with Use Point Color), Diffuse Roughness; the diffuse part is darkened by 1 / (1 + 0.345 x Roughness) as for the Principled Shader |
| Inside IOR, Outside IOR | IOR = Inside / Outside (1.33 by default) of the base and coat reflections and the refraction |
| Base Reflections: Enable, Model, Intensity, Color, Roughness, Anisotropy, Direction, Minimum | Specular IOR Level = 0.5 x Intensity (0 when off), Specular Tint = Color, Roughness, Anisotropic (absolute value; negative turns the direction by 90 degrees), Anisotropic Rotation = Direction / 2, along the UV tangent. Phong and Cone become the GGX roughness of the same lobe width ((r^2 / (4 - 3 r^2))^(1/4)), Blinn and GGX keep it. Minimum raises the reflectance F to lerp(F, 1, Minimum) at normal incidence (a higher Specular IOR Level) |
| Metallic Reflection, Metallic Edge Tint | Metallic; the metal's color at normal incidence is the reflection Color, at grazing angles the Edge Tint (Base Color and Specular Tint mixed by Metallic) |
| Coat Reflections: Enable, Model, Intensity, Color, Roughness, Minimum | A GGX Glossy BSDF added to the Principled BSDF, as in Karma the coat does not darken what is under it: Color x Intensity x the Fresnel of the IOR raised to lerp(F, 1, Minimum), times the opacity; Roughness (Phong and Cone remapped as for the base); the Color and Roughness maps and the coat normal map apply to it |
| Refractions: Enable, Model, Intensity, Color, Roughness, Thin Film Refraction, Minimum, Dispersion | Transmission Weight = the refraction's share of the diffuse + refraction luminance, its color added to the Base Color, Transmission Roughness (1 for the Diffuse model, Phong and Cone remapped as for the reflection), Thin Wall. Dispersion (GGX model only, as in Karma) as for the Principled Shader |
| Diffuse Minimum, Refraction Minimum | Karma weights diffuse and refraction by lerp(1 - F, 1, Minimum): the delegate divides them by 1 - Minimum x the average Fresnel of the IOR. Subsurface Minimum is not translated (it weights the subsurface's extra diffuse only) |
| Transmittance Color, At Distance | An absorption inside the object (Volume Absorption), as for the Principled Shader |
| Subsurface: Enable, Model, Intensity, Scatter Distance, Subsurface Color, Scattering Phase | Subsurface Weight = Intensity (none for the Mantra-only Physically Based model), Subsurface Scale = distance, Subsurface Radius = Subsurface Color, Subsurface Anisotropy; random walk for every model, the albedo is the diffuse color |
| Conserve Energy | Diffuse, refraction and subsurface scaled by 1 / max(1, albedo) (the albedo counts the diffuse, the refraction and the subsurface's extra diffuse, not the reflections) |
| Emission: Enable, Intensity, Color, Emission Illuminates Objects | Emission Color, Emission Strength; without Illuminates Objects only camera rays see it |
| Opacity Scale, Color, Use Point Alpha, Opacity Falloff (Parallel, Perp, Rolloff) | Alpha (average of the opacity color, times `displayOpacity` with Use Point Alpha), times lerp(Perp, Parallel, \|N.I\|^(1 / Rolloff)) with Opacity Falloff |
| Maps (Use Map) | Image Texture nodes that multiply their parameter: diffuse color (Use Texture Alpha multiplies the alpha), reflection color, mask and roughness, metallic, edge tint, coat color and roughness, refraction color, mask and roughness, subsurface color, emission color, opacity color. Tint Intensity and Channel as for the Principled Shader |
| Bump & Normals, Base and Coat | As for the Principled Shader (tangent space normal maps, bump maps with Effect Scale and Channel) |
| Displacement, Texture and Noise Displacement | As for the Principled Shader (Displacement Along Normal, Vector Displacement, noise; the Classic Shader has no input displacement) |

Not translated: Reflect Lights / Objects and separate object reflection parameters, surface priority, fake caustics, Rounded Edge, the Mantra
point cloud subsurface settings and packed color / alpha. Cycles' metal has no diffuse under it and
the reflection Intensity does not scale it. Diffuse and refraction share one Base Color, so a
diffuse texture also tints the refraction. Against Karma CPU on test grids of 45 spheres the
materials are within 0.93 to 1.10 of its brightness, except Karma's default **Approximate**
subsurface (darker, 1.35; random walk 0.93, see the Principled Shader) and glass: Karma renders no
refractive caustics by default, so glass in front of the ground it lights is 1.2 to 1.7 times
brighter in Cycles (1.04 to 1.14 with Cycles' refractive caustics off, thin glass 1.57).

## MaterialX and Karma materials

Materials made with the Karma Material Builder or MaterialX nodes are translated when the scene is
rendered. Houdini's USD libraries build a MaterialX document per material, and the delegate turns
it into a Cycles shader graph.

**Supported:**

- Surface shaders: `standard_surface`, `UsdPreviewSurface`, `gltf_pbr` and the Disney shaders
  (`disney_principled`, `disney_brdf_2012`, `disney_bsdf_2015`; untested) are mapped to the Principled
  BSDF. `standard_surface` reads all 42 inputs of its definition (see the limits below). With a
  `transmission_depth` of 0, the `standard_surface` `transmission_color` tints every interface, as its
  graph and Karma do, so a closed object transmits it squared; a thin-walled surface tints it once per
  crossing. The Principled BSDF has one base color, so a partly transmissive surface mixes the squared
  color into it by the transmission weight.
- `open_pbr_surface` (OpenPBR 1.1.1) renders with the Cycles OpenPBR BSDF, which has every OpenPBR
  input (coat anisotropy and darkening, fuzz, thin film, dispersion, transmission depth and scatter)
  with Cycles' closures; see the limits below.
- About 100 nodes of the MaterialX standard and PBR libraries: images (`image`, with UDIM file
  names; colors have associated alpha like Karma's, see [Image alpha](#image-alpha)), math (add, multiply, mix, clamp, power, dot, cross product, normalize, transforms,
  comparisons, ...), noise (`noise2d/3d`, `fractal2d/3d`, `cellnoise2d/3d`, `worleynoise2d/3d`), `flake2d/3d`,
  color (luminance, HSV conversion, premultiply, blackbody), compositing (blend modes, `over`,
  `in`, `out`, `mask`, `matte`, `disjointover`), geometry (`texcoord`,
  `geompropvalue`, `geomcolor`, position, normal, tangent, bitangent, `time`), normal maps and
  height to normal, and closures (`dielectric_bsdf`, `conductor_bsdf`, `generalized_schlick_bsdf`,
  `subsurface_bsdf`, `sheen_bsdf`, `burley_diffuse_bsdf`, `translucent_bsdf`, `uniform_edf`,
  `conical_edf`, `measured_edf`, `generalized_schlick_edf` (untested), `multiply` of an EDF by a
  color (keeps the color), `surface`, `surface_unlit`, `displacement`), `artistic_ior` (reflectivity and edge color to the
  complex IOR, used by the artistic Fresnel mode of Lama Conductor and Lama Dielectric; untested),
  hair (`chiang_hair_bsdf` as the Principled Hair BSDF
  with the Chiang model, `chiang_hair_roughness`, `chiang_hair_absorption_from_color`,
  `deon_hair_absorption_from_melanin`), and volumes (`volumematerial`, `volume`,
  `anisotropic_vdf` and `absorption_vdf` as Cycles' Volume Coefficients, with `uniform_edf` as
  volume emission).
- Nodes that MaterialX defines as node graphs of other nodes (`tiledimage`, `place2d`,
  `colorcorrect`, `hsvadjust`, `checkerboard`, Houdini's `hmtlx` nodes and others) are expanded and translated node
  by node.
- MaterialX 1.38 nodes of old USD files that Houdini still defines: `swizzle`, `atan2_1_38` and
  `atan2` with the old `in1`/`in2` inputs, and `normalmap_1_38` or `normalmap` with the old `space`
  input (object space as Cycles' object space normal map) (untested).
- Karma's pattern nodes in a Karma Material Builder (untested), linked into a MaterialX surface
  or into a Karma Hair: Karma AO (`kma_ao`) and MtlX Ambient Occlusion as Cycles' Ambient
  Occlusion node; Karma Rounded Edge (`kma_roundededge`) as the Bevel node, Round Mask traced like
  Karma's (rays along the surface within the radius); Karma Voronoi Noise 2D/3D (`kma_voronoinoise2d/3d`) as the Voronoi
  Texture (F1 and F2, position * frequency - offset, all four metrics); Karma Ray Switch
  (`kma_rayswitch`) from the Light Path node; Karma Distance (`kma_distance`) as one Raycast along
  the normal; Karma Melanin (`kma_melanin`) with Karma's formula (both outputs match Karma); Karma Tangent Rotate
  (`kma_tangentrotate`) as Vector Rotate; Karma Camera Falloff (its ray direction and normal);
  Karma Ray Import 1.0 (`ray:level` as the Light Path's Ray Depth, `ray:isshadowray` as Is Shadow
  Ray) and 2.0 (`kma_rayimport`, not the 2x2 matrix type): `level`, `isshadowray`, `hitdist`
  (Ray Length), `direction`, `backface`, `hitP`, `hitN`, `hitNg` (not flipped toward the ray, as in
  Karma), their `_facing` and `_facingratio` variants and the `_camera` ones (the camera looks
  down -Z), and `primid`,
  `element` and `hituv` as in the Karma AOVs (see AOVs); other values (time, object ID, velocity,
  curve and fake caustics values) warn and give the node's default;
  Karma's ramps (`kma_ramp_float`, `kma_ramp_color`: Ramp Parameter VOPs in a Karma Material
  Builder, such as the Pyro Shader's density, fire and color ramps) as a Color Ramp of 256 samples
  of the ramp: Constant and Linear keys as in Houdini, Monotone Cubic as a monotone cubic, B-Spline
  as a uniform cubic B-spline of the values, and Catmull-Rom, Bezier and Hermite as Catmull-Rom
  (the spline shapes are not verified against Karma); `t` is clamped to 0..1, so the ends hold;
  Karma Curvature (`kma_curvature`) from two Ambient Occlusion nodes of the object itself within
  Max Distance, one outside the surface (Concave) and one inside it (Convex), about the
  surface's true (faceted) normal unless Normal is connected, each times its
  scale, clamped to 0..1 and with Houdini's `bias()` (the bias kept just inside 0..1); Curvature is Convex -
  Concave, mapped to 0..1 (flat 0.5) unless Space is -1 to 1. A Max Distance of 0 or less is flat.
- Karma Material Properties (untested): of the Karma Material Properties node (`karma:<property>`
  inputs that the Material Library LOP authors on the surface shader), Efficient Emissive Sampling
  sets the Emission Sampling (No: None, Yes: Front and Back, Auto: Auto) and Volume Step Rate the
  volume Step Rate (1 / Karma's rate: Karma's is samples per voxel, Cycles' is voxels per step, and
  Cycles only uses it with Biased volumes). An invalid value (Efficient Emissive Sampling other
  than 0, 1 or 2, a rate of 0 or less) is ignored with a warning. The `config:cycles:` settings win
  over them, and the surface shader's properties over those of the volume shader. The other
  properties have no per-material Cycles setting and are ignored with a warning: the sampling
  qualities, light sampling quality and diffuse/specular multipliers, the limits (Cycles' bounce
  limits are global, see the render settings), uniform volume (Cycles finds homogeneous volumes itself), LPE tag, MtlX image width and blur,
  thin wall at refract limit, the caustics roughness clamp and internal reflection. The caustics
  and fake caustics properties are read, see below. The Dielectric Priority sets the Volume Stack
  Priority (see [Nested dielectrics](#nested-dielectrics)).
- Karma fake caustics: the Karma Material Properties caustics settings
  (`karma:causticsenable`, `karma:fakecausticsbsdfenable`, `karma:fakecausticscolor`,
  `karma:fakecausticsopacity`, `karma:fakecausticsfresneldarken` on the surface shader) make glass
  cast a light, tinted shadow, like Karma's fake caustics. They are used only when at least one of
  them is authored, so materials without them render as before; native Cycles materials that carry
  these inputs get them too. With Caustics Enable (`causticsenable`) off, Karma's default, shadow
  rays see through the material's refractive lobes (Glass and Refraction BSDF, the transmission of
  the Principled BSDF and OpenPBR; a Transparent BSDF mixed in passes its color; diffuse, glossy,
  emission and OSL script closures stay opaque) with the transparency
  `1 - opacity * (1 - color * T)` per surface crossing, clamped to 0..1. Rays after a diffuse
  bounce see the same transparency, so no light path traces a caustic through the glass on top of
  the fake shadow; camera rays and glossy reflections still see the real glass. T is fitted to
  Karma (Karma CPU probes, within 0.002): the transmission color of the lobes times their weight
  and a Fresnel loss `(1 - F)^1.5` per crossing (`(1 - F)^2` for a thin wall; a glass sphere at
  IOR 1.5 lets through 0.884). With `fakecausticsbsdfenable` 0, T is white (no tint, weight or
  loss). `fakecausticsfresneldarken` darkens towards grazing angles: 0 none, 0.5 by `cos(theta)`
  per crossing, 1 a black shadow. With Caustics Enable on, Cycles' path-traced caustics are kept.
  Materials with no refractive lobe, and world materials, do not change. The Material Builder
  setting Transparent Shadows off (`config:cycles:use_transparent_shadow` 0) turns the effect off.
  Colors above 1, coat, sheen and specular tint are not part of T. Per-object and render setting
  fake caustics: see [Render settings](render-settings.md#light-paths--caustics).
- Karma AOVs (untested): the Karma AOV node (an `aov:<name>` input of the surface shader) and the
  legacy Karma AOV 1.0 (a `dot` node with the note `aov:<name>`) write their input to the shader
  AOV `<name>`, so the render var Houdini creates for it (source type `raw`) gets it. Not with
  OSL shading, which writes no shader AOVs.
- Geometry nodes read primvars with the same rules as the Cycles Attribute node.

**Limits:**

- Noise, fractal, cell and Worley noise (all output types, Worley's F1, F2, F3 distances and solid
  style) and flake render the same pattern as Karma CPU: the float noise with Cycles' Noise Texture,
  which has MaterialX's hash, the rest with the delegate's MaterialX noise and flake kernel nodes
  (SVM and OSL), ports of MaterialX's reference code. Fractal noise with more than 16 octaves keeps
  16 for the float output; the alpha of `color4`/`vector4` and both channels of `vector2` take their
  octaves as the vector output does. Where the tangent is zero (point clouds), flakes keep the
  shading normal. Karma Voronoi uses Cycles' Voronoi: the same character, but a different
  pattern than Karma's, and no third nearest point (F3, `p3`): the second is used, with a warning.
- Karma's pattern nodes are native code in Karma, so these are approximations: Karma AO and
  Ambient Occlusion sample the whole hemisphere (a cone angle other than 90 is ignored with a
  warning), and Karma AO, Rounded Edge and Curvature trace at most 255
  samples; Rounded Edge rounds concave and convex edges (mode warns; the cusp angle applies to
  the mask only); Distance traces one ray along the normal (samples, cone
  angle, mode and object space are ignored with a warning). The AO and Distance Trace Set and the
  Rounded Edge Trace Set (`scope`) work with the objects' trace sets (see
  [objects.md](objects.md#karma-object-settings)) on the CPU and on OptiX with SVM. As in Karma,
  the value is one bare set name, such as `s1` (no `scope:` prefix): only members of the set
  occlude, are hit or are rounded together, so add the shaded object to the set to let it
  occlude, hit or round itself (an object outside the set is not rounded at all). `scope:self`
  (the Rounded Edge default) is the shaded object; `*` (the AO and Distance default), an empty
  value and `scope:default` are all objects. Rounded Edge with all objects rounds the object
  itself, and AO and Distance with `scope:self` see every object, both with a warning. Lists,
  patterns and other `scope:` values match no set, as in Karma, with a warning. Other
  devices (CUDA without OptiX, HIP, HIP-RT, Metal, oneAPI), OSL shading, CPU with the BVH2
  layout and CPU+CUDA/HIP multi-device renders ignore them without a warning: AO and Distance
  see every object and Rounded Edge rounds the object itself. Distance with a trace set still
  hits objects hidden from raycast visibility and never hits curves or points. The Melanin color, the Tangent Rotate direction and the Voronoi frequency and offset
  order are not verified against Karma; Ray Switch sees subsurface exit rays as diffuse
  reflection; Curvature only finds edges and creases closer than Max Distance (convexity needs a
  closed surface behind the edge), and its scale, bias and occlusion weighting are not verified
  against Karma.
- With Open Shading Language on an OptiX device, Karma AO, Curvature, Rounded Edge and Distance
  do not work, like the Ambient Occlusion, Bevel and Raycast nodes they map to (see
  [osl.md](osl.md#limits)). Use SVM (OSL off) for materials with these nodes on the GPU.
- MtlX Curve Adjust (`curveadjust`, removed from MaterialX in 1.39.2) is not translated: its output
  is 0, as in Karma, which does not implement it either.
- Directional EDFs (untested): only MDL defines `conical_edf` and `measured_edf`, so Karma may not
  render them. Their color is the radiance at the peak, as for `uniform_edf` (MDL's factor pi is
  left out). `conical_edf` angles are full cone angles, as MDL uses them; with `outer_angle` above
  `inner_angle` a smoothstep falls off from the inner to the outer cone (MDL's falloff differs).
  `measured_edf` reads the IES profile with its nadir along the normal, normalized by its largest
  value; a missing or unreadable IES file emits uniformly, with a warning. The direction is evaluated per shading point: the light tree does not know it, so these
  emitters are noisier than lights.
- OpenPBR renders with the Cycles OpenPBR BSDF. Where it differs from the OpenPBR graph that Karma
  renders (OpenPBR 1.1.1 graph), where Cycles follows the OpenPBR paper (arXiv 2512.23696): a
  `specular_weight` above 1 on a metal scales the Fresnel, clamped to 1 (the graph does not clamp,
  so very bright metals can differ); a rough coat roughens the specular under it less, scaled by
  1 - 1/`coat_ior` (a third at IOR 1.5; the graph roughens fully); the coat darkens the base by the
  spec's estimate, which depends on how smooth the base is, while the graph always takes the rough
  case, so smooth coated metals and coloured coated diffuse surfaces are up to about 30 % darker in
  Karma; subsurface light enters through the specular interface (`specular_ior`,
  `specular_roughness`), the graph through a fixed IOR 1.4; a metal's edge tint
  (`specular_color`, F82) follows the OpenPBR spec, so the rim near grazing angles is less tinted
  than in Karma, which seems to use `specular_color` as the F82 color itself; and a thin-walled
  `subsurface_color` is not squared, as OpenPBR 1.1.2 specifies (Houdini 22.0's OpenPBR 1.1.1 graph
  squares it, so Karma renders it darker: half as bright at a colour of 0.5); and `coat_color` tints the layers under
  the coat by the length of the path through it, as the OpenPBR spec defines, so coloured coats are
  darker towards grazing angles (about 7 % darker than Karma at 45-80 degrees), while the graph and
  Karma tint by the same amount at every angle. A dark `specular_color` absorbs the light it does not
  reflect, as in the OpenPBR paper and the graph: the diffuse, subsurface and glass below are not
  brightened by it. The environment variable
  `HD_CYCLES_MTLX_OPENPBR_PRINCIPLED=1` maps OpenPBR to the Principled BSDF instead, for
  comparisons. That approximation roughens the base specular under the coat and reflects it
  against the coat IOR, but keeps `specular_ior` for the refraction; it ignores
  `coat_roughness_anisotropy` and `geometry_coat_tangent` with a warning (isotropic coat); it
  scales the metal reflectance by `specular_weight` (exact at normal incidence only); and a partial
  `transmission_weight` lightens the base color.
- Interior volume (OpenPBR and `standard_surface`): a
  `transmission_depth` above 0 (or connected) on a closed transmissive surface is an interior
  volume, as in the OpenPBR graph: homogeneous Volume Coefficients with extinction
  -ln(`transmission_color`) / depth (the color is transmitted after a path of `transmission_depth`,
  in scene units), scattering `transmission_scatter` / depth and `transmission_scatter_anisotropy`
  as the phase anisotropy, and the surface untinted. A white `transmission_color` without
  scattering absorbs nothing and builds no volume. A depth of 0 tints every interface (the color
  squared through a closed object). A thin wall ignores the depth and is tinted once per wall,
  like a depth of 0, as Karma renders it. A transmission weight of 0 has no volume. Limits: the
  mesh must be closed (an open mesh absorbs everything behind it, as in Karma); textured color,
  depth or scatter are evaluated at volume points, where UVs are undefined; only the first surface
  of a material gets a volume, the other surfaces of a mix are inside its medium, untinted; nested
  dielectrics with depth on both sides absorb twice where their volumes overlap; alpha cutouts
  (`geometry_opacity` below 1) still enter the medium and absorb; scattering needs enough volume
  bounces (`karma:object:volumelimit`).
  - OpenPBR: an authored volume terminal is added to the interior volume, and where a connected
    depth is 0 the volume is clear (untinted).
  - `standard_surface` (and OpenPBR with `HD_CYCLES_MTLX_OPENPBR_PRINCIPLED=1`): an authored volume
    terminal wins over the interior volume, with a warning; in a mixed Cycles/MaterialX network
    the color tints the surface once instead (not squared), with a warning.
  - `standard_surface` assets with a `transmission_depth` above 0 (often exported from Maya or
    Arnold) render darker in thick parts than with earlier versions, which ignored the depth.
    `transmission_scatter` is used, although Karma ignores it. The extinction is not yet
    compared with Karma.
- `standard_surface`: `diffuse_roughness` is the qualitative Oren-Nayar model without energy
  compensation, as in its MaterialX graph and Karma (the Principled BSDF's own diffuse roughness
  compensates and is brighter: about 1.4 times at roughness 1).
  The metal (`metalness`) is a physical conductor whose complex index of refraction comes from
  `base_color` x `base` and `specular_color` x `specular`, as the graph's `artistic_ior` (Gulbrandsen)
  and Karma: brighter towards grazing angles than the Principled BSDF's own F82 tint metal (a
  `base_color` of 0.05 reflects 0.18 instead of 0.08 at 60 degrees). `HD_CYCLES_MTLX_METAL_F82=1`
  renders the F82 tint metal of earlier versions.
  `transmission_dispersion` is the Abbe number (0 is off; thin walls
  have no dispersion). `transmission_extra_roughness` is added to `specular_roughness` for the
  refraction only, through the Principled BSDF's Transmission Roughness (see
  [The shader nodes](#the-shader-nodes)); the reflection keeps `specular_roughness`.
  `coat_color` tints everything under the coat by the same amount at every angle (`coat` blends
  it in), as the graph and Karma; the Principled BSDF's own Coat Tint is the color at normal
  incidence and darkens towards grazing angles (`open_pbr_surface` keeps that, as its
  specification). `coat_affect_color` darkens and saturates the diffuse and subsurface colors under the coat
  (approximated for a metalness between 0 and 1), and `coat_affect_roughness` roughens the
  specular, metal and transmission under it. `coat_anisotropy` and `coat_rotation` are ignored
  with a warning (the Cycles coat is isotropic). `opacity` is used as its luminance, as in the
  graph.
- `gltf_pbr` transmission is tinted by `base_color` at every interface (squared through a closed
  object), as in Houdini's graph and Karma. Attenuation (KHR_materials_volume, untested against
  Karma): with `transmission` above 0, a `thickness` above 0 (0 is thin walled) and an
  `attenuation_distance` above 0 (unset is infinite), the inside absorbs
  -ln(`attenuation_color`) / `attenuation_distance` per scene unit, with the same volume limits as
  OpenPBR. A white `attenuation_color` (the default) builds no volume, and a connected `thickness`
  gives the whole object the volume, also where it is 0. Houdini's `gltf_pbr` graph builds this
  volume but leaves it unconnected, so Karma renders the glass without it. `alpha_mode` MASK (1)
  cuts out where `alpha` is below `alpha_cutoff`, BLEND (2) uses `alpha`, OPAQUE (0) ignores it.
  Iridescence is the Principled BSDF's thin film (`iridescence_thickness` in nanometers,
  `iridescence_ior`) on the dielectric and metal reflections; a fractional or textured
  `iridescence` mixes two Principled BSDFs, with and without the film. Anisotropy follows the
  graph: alpha (mix(r², 1, `anisotropy_strength`²), r²) along the tangent turned counterclockwise
  by `anisotropy_rotation` (radians); the rotation direction is not verified against Karma.
- Anisotropic roughness (`roughness_anisotropy`, `roughness_dual`, or any `vector2` roughness of
  `dielectric_bsdf`, `conductor_bsdf` and `generalized_schlick_bsdf`): the Cycles roughness of the
  same area, (alpha x · alpha y)^¼, stretched by the anisotropy of the Principled, Metallic or Glass
  BSDF along the tangent (turned 90 degrees when y is the larger). The Principled and Metallic BSDFs
  stretch at most 10:1 (MaterialX `roughness_anisotropy` 50:1), so an `anisotropy` of 0.9 and
  above renders as 0.9. The refraction of `dielectric_bsdf` T stays isotropic (the Refraction BSDF
  has no anisotropy).
- Images: Cycles' Image Texture has one extension for both axes. With different `uaddressmode`
  and `vaddressmode` (also `latlongimage`, whose graph mirrors v), each coordinate is wrapped
  before the lookup (periodic, mirror, or clamped by the image) and `constant` blacks out only its
  own axis; the periodic and mirror axes then do not filter across the image edge (half a texel).
  A missing image file (also an empty file name) gives the image's `default` value, as Karma,
  instead of Cycles' magenta, with a warning for a file name that does not exist; `<UDIM>`
  patterns and `op:` paths are not checked. `layer` (EXR layers) and the frame inputs
  (`framerange`, `frameoffset`, `frameendaction`) are ignored with a warning.
- `surface_unlit`: the emission is weighted by `opacity` and seen through
  mix(1, `transmission` · `transmission_color`, `opacity`), as MaterialX's GLSL and Karma
  (MaterialX's OSL also dims the emission by the transmission).
- `sheen_bsdf`: `conty_kulla` (the default, LamaSheen) renders as Karma does it, a Diffuse BSDF of
  the color weighted by MaterialX's Imageworks sheen albedo (not MaterialX's sheen lobe; at
  Karma's brightness, measured on the MaterialX TestSuite's sheen tiles);
  `zeltner` (OpenPBR's fuzz) is Cycles' microfiber sheen.
- `oren_nayar_diffuse_bsdf`: `energy_compensation` (off by default, as in MaterialX and Karma)
  renders Cycles' energy preserving Oren-Nayar (Fujii's model with a multiple scattering term);
  off, MaterialX's qualitative Oren-Nayar model, darker (white, roughness 1: about 0.65 of the
  compensated brightness). Karma's uncompensated model is a little darker still (about 3 % in
  the middle of a lit sphere, up to 9 % at grazing view for roughness 0.5). Lama Diffuse mixes
  the two by Energy Compensation. SVM and OSL shading both follow it. Cycles' own Diffuse BSDF
  always compensates.
- `generalized_schlick_bsdf` reflects with Cycles' F82 Fresnel of `color0` and `color82`:
  `color90` and `exponent` (the Schlick curve) have no equivalent and only enter the layering
  albedo; an `exponent` other than 5 is ignored with a warning.
- Normal maps: `normalmap` builds normalize(T x sx + B y sy + N z), as Karma. `heighttonormal` takes
  the height's slope in world space, as Karma, so `texcoord` is ignored with a warning. Its output
  is, as MaterialX's, the bumped normal in tangent space encoded to 0..1 (flat 0.5, 0.5, 1) for a
  `normalmap` node. The `bump` node is the two together. See
  [Bump and normal maps](#bump-and-normal-maps).
- Geometry nodes: `texcoord`, `geomcolor`, `tangent` and `bitangent` read the first UV set and
  `displayColor` only; an `index` above 0 is ignored with a warning. `tangent` and `bitangent` are
  the UV map's tangent frame, as in Karma. `viewdirection` (also the default of `facingratio`)
  follows its `space` (world, or object/model). `geompropvalue` and `geompropvalueuniform` read 0 for a
  missing primvar, not their `default` (a set `default` warns). `time` is the scene time in seconds
  at the scene's frame rate; `fps` is unused, as in MaterialX 1.39. A `dot` node of a closure type passes
  its input through.
- Value nodes measured against Karma CPU (ROADMAP 74 value sweep: every value node definition
  Houdini ships, each input at non-default values, and the MaterialX TestSuite's node graphs): they
  match except where Karma 22.0.429 differs from MaterialX's own GLSL/OSL code, where Cycles follows
  MaterialX: `ramptb` and `splittb` (Karma puts the top value at the bottom), `blackbody`
  (luminance 1 as MaterialX; Karma about 11x brighter at 5000 K), vector `atan2` (Karma uses the
  x component for all), `reflect` with an authored normal (Karma ignores it), the alpha of
  `luminance`, `hsvadjust`, `rgbtohsv` and `hsvtorgb` on `color4` (passed through), compositing
  nodes (not supported by Karma), constant values on inputs that default to a geometry property
  (`position`, `texcoord`: Karma reads the geometry), and node definitions local to a document
  (custom nodes). Other differences: a split edge is hard (Karma antialiases it); the `flake` id
  numbering differs (the flakes match); `chiang_hair_roughness` outputs the raw roughness, which
  Cycles' hair BSDF maps itself; Cycles' safe math returns 0 where Karma gives NaN or inf (for
  example a degenerate `hinvlinear`, octaves or diminish below range); without a frame range,
  `frame` and `time` are one frame apart (Cycles frame 1, Karma frame 0). Images without a color
  space follow the [file rules](rendering.md#color) like Karma, not a tag in the file (the TestSuite's
  `cloth.tga`, tagged linear, is sRGB). The MaterialX color
  spaces `gamma18`, `gamma22` and `gamma24` are pure gamma curves on Rec.709 primaries (Karma
  reads them all alike). Image texels at a magnified or minified scale and the border of a
  `constant` address mode filter differently (Karma filters the texel footprint, Cycles samples it).
- Disney shaders (untested): the sheen is Cycles' microfiber sheen, the clearcoat a coat of IOR 1.5
  with roughness 1 - gloss (as MaterialX's `disney_principled` graph), and `disney_brdf_2012`'s subsurface
  is subsurface scattering with Cycles' default radius. `disney_bsdf_2015`: a scatter distance above 0
  turns on subsurface scattering, `diffTrans` applies to thin surfaces only, and `flatness` is ignored
  with a warning. Transmission uses the shared roughness (the graph refracts with roughness 0).
  `disney_principled` tints the transmission by `baseColor` at every interface, as its graph and
  Karma do (`baseColor` squared through a closed object); `disney_bsdf_2015` tints by its square
  root, as pbrt-v3. A partly transmissive `disney_principled` also squares the base color of its
  diffuse, subsurface and metal in proportion to `specTrans`.
- BSDF layering (`layer`, LamaLayer): a `layer` of a coat over a diffuse or metal base is exact by default (below);
  LamaLayer and other stacks weight the base by the throughput of the top, 1 - its
  directional albedo from MaterialX's fits (GGX for `dielectric_bsdf` and `generalized_schlick_bsdf` R,
  Zeltner for `sheen_bsdf`, without tint or color). Conductor, diffuse, translucent and subsurface tops
  hide the base. As in Karma, a base under `dielectric_bsdf` or `generalized_schlick_bsdf` T or RT is not
  seen: LamaLayer of a LamaDielectric over another material renders as the LamaDielectric glass. A
  reflection over the transmission of the same interface (LamaDielectric: the same IOR and normal) adds. Hair tops hide the base. `mix` and `add` combine
  the throughputs as MaterialX; `multiply` (LamaLayer's `topMix`) scales the albedo of the top as
  MaterialX's OSL, with each channel of the weight clamped to 0..1 (then averaged), so `topMix` 0 is the base alone (Karma 22.0.429 renders black there). Cycles'
  multiscatter GGX can differ from the fit by a few % at high roughness (untested).
  By default (`HD_CYCLES_MTLX_LAYER_EXACT=0` turns it off), a `layer` of `dielectric_bsdf` R (white tint, no thin film,
  no retroreflection) over `oren_nayar_diffuse_bsdf`, `burley_diffuse_bsdf`
  (their `roughness` as the Diffuse Roughness: Oren-Nayar, energy compensated with the node's switch even when the
  base's own `energy_compensation` is off) or `conductor_bsdf` (Schlick from the complex IOR) becomes one
  [Layered BSDF node](#layered-bsdf-node) with Energy Compensation, as MaterialX's
  `dielectric_bsdf` is energy compensated; a coat `weight` below 1 mixes in the base alone. The node has one
  normal and one roughness per interface, so a stack keeps the weighting above when the coat or the base has its
  own normal or bump, when the roughness of the coat or of the metal is anisotropic (also when its two values come from separate
  textures; `roughness_anisotropy` with anisotropy 0 stays exact), or when the metal has `retroreflective`
  or a thin film. Other stacks keep it too. The exact layering is more physical than Karma's (light bouncing between coat
  and base darkens and saturates the base), so a coated diffuse renders darker than in Karma; set
  `HD_CYCLES_MTLX_LAYER_EXACT=0` for Karma parity.
- `scatter_mode`: `dielectric_bsdf` T is a Refraction BSDF weighted by 1 - Fresnel and RT a Glass
  BSDF. `generalized_schlick_bsdf` T is that refraction with the IOR of the average `color0`, RT
  the Metallic BSDF (F82) plus that refraction (untested).
- Thin film (untested): `thinfilm_thickness` (nanometers) and `thinfilm_ior` of `dielectric_bsdf`,
  `conductor_bsdf` and `generalized_schlick_bsdf` map to the thin film of the Cycles BSDF, so
  **LamaIridescence** renders iridescent. Against a uniform environment its film is invisible, as
  in Karma: it only shows in reflections of lights and objects. On `dielectric_bsdf` and
  `generalized_schlick_bsdf` T alone the film is ignored with a warning (the Refraction BSDF has no
  film); on `generalized_schlick_bsdf` RT only the reflection has it (warned). A `dielectric_bsdf` RT or T
  of IOR 1 (LamaIridescence) is smooth, a constant roughness is ignored with a warning (Cycles cannot
  evaluate a rough refraction at IOR 1). Thicknesses authored in another `unit` than nanometers
  are converted; a `unit` on an input whose definition has none is ignored with a warning. The F82 film of `generalized_schlick_bsdf` can differ slightly in hue from MaterialX's.
  MaterialX 1.38's `thin_film_bsdf` on top of a `layer` applies its film to the base BSDF; over
  other bases, over a base not connected by node name, or not on top of a layer, it is ignored with
  a warning. It is found by node name
  only, not through the inputs of a node graph.
- Thin walls (untested): 1.38's `thin_surface` shows `front_bsdf`/`front_edf` on front faces and
  `back_bsdf`/`back_edf` on back faces (a missing side is black). Under it, and under a `surface`
  with `thin_walled` on, `dielectric_bsdf` RT is Cycles' thin glass (the Principled BSDF's Thin Wall
  transmission) and T, as `generalized_schlick_bsdf` T and RT, is its transmission alone
  (straight through, frosted by the roughness). Subsurface and translucent BSDFs are unchanged.
  MaterialX's GLSL and OSL ignore `thin_walled`; Karma's behaviour is not verified.
- `retroreflective` on `dielectric_bsdf`, `conductor_bsdf` and `generalized_schlick_bsdf` drives
  the Retroreflectivity input of the Cycles BSDF it maps to (the port of Blender PR 163031): the
  reflection bounces back toward the incoming direction, the refraction is unchanged. The input is
  a uniform bool in MaterialX 1.39, so it is a constant per material.
- `chiang_hair_bsdf`: the TT and TRT roughness follow the R roughness with the default scales (0.5
  and 2), and the average of the three lobe tints weights the whole BSDF. `roughness_TT`,
  `roughness_TRT`, `normal` and `curve_direction` of `chiang_hair_bsdf` and `scale_TT`, `scale_TRT`
  of `chiang_hair_roughness` are ignored with a warning (Cycles' hair BSDF follows the curve).
  Karma XPU does not render this BSDF; Karma CPU does.
- **Karma Hair** (`kma_hair`): Base darkens the dye, Thickness Scale scales the absorption,
  Diffuse mixes in a Diffuse BSDF of Diffuse Color, and Tint weights the whole hair by its average
  (Cycles closures have one scalar weight, so a strongly colored Tint only darkens). These four
  apply when they are values; linked, they keep their authored value. MaterialX nodes linked into
  other Karma Hair inputs (for example an image into Base Color) are translated like in a MaterialX
  material. Roughness Advanced is not supported (a warning says so): Cycles' TT and TRT roughness
  scales are fixed at Karma's defaults. A Karma Material Builder's MaterialX displacement next to a
  Karma Hair surface is translated on its own, so the hair keeps its surface. Against Karma CPU
  (round curves, equal bounce limits, separated strands) Karma Hair is within 5 % at melanin 0 to
  0.4 and 9 % at 0.8 when lit from the front. Lit from behind (transmission), Karma's TT lobe
  covers more of the strand width, so the azimuthal roughness is mapped as roughness^1.25: the
  light coming through a strand is then within 3-6 % of Karma's in total, but Cycles keeps more of
  it on the strand's centre line, so strand interiors average 15-20 % darker. In dense hair Karma
  shadows strand on strand much less than Cycles, so dense grooms differ more.
- **Karma Fur** (`kma_fur` 1.0 and 2.0): Karma Hair plus a medulla fitted to Karma CPU renders
  (Karma's is an analytic double cylinder). A part min(Medulla Radius x IOR, 1)^(1/4) x Medulla
  Opacity of each fiber keeps only the cuticle reflection and scatters in a medulla lobe instead of
  Chiang's transmission lobes: a Diffuse BSDF (back) and a Translucent BSDF (forward), the forward
  part ((1 + phase) / 2)^2 of Medulla Phase, Medulla Diffuse moving it to the back and darkening it.
  The lobe's color is the cortex transmittance of the melanin (after Thickness Scale) along the
  rays through the medulla, plus a pigmented medulla path with Medulla Pigment, times the dye. The
  defaults are within 5 % of Karma lit from the front and within 8 % lit from behind (direct and
  deep bounce limits); melanin, radius, pigment and diffuse within 15 % lit from the front, Medulla
  Phase about 35 % off at +-0.8. Fur 2.0's Wetness is a GGX layer of Wetness Color and Roughness
  over everything, weighted by its Fresnel (Wetness IOR). Medulla Radius 0 is Karma Hair. The
  medulla and wetness inputs apply when they are values (linked: their authored value), and
  per-strand randomness does not reach the medulla lobe. Cuticle Reflectance, Fur 1.0's extra R
  lobe (Extra R Color) and the cortex and medulla normals are ignored with a warning.
- **Karma Volume** (`kma_volume`): Emission matches Karma CPU exactly; with equal bounce limits the
  scattered light is about 11 % darker than Karma's (8 bounces; 18 % with none), the same as a
  MaterialX `anisotropic_vdf` with these coefficients in Cycles. With no limits authored both use a
  volume limit of 0. Cycles' Volume Coefficients of its Absorption,
  Scattering and Emission (per unit length, as `anisotropic_vdf`) and Anisotropy. Secondary Mix
  blends a second Henyey-Greenstein phase of Secondary Anisotropy linearly (two closures, mixed).
  Fields are read by MaterialX nodes linked into these inputs (MtlX Geometry Property Value with
  the field name). The Extinction and Contribution Modifiers (Karma scales them
  after Modifier Start Level volume bounces) have no Cycles equivalent and are ignored with a
  warning.
- **Karma Whitewater** (`kma_whitewater`, untested): the same Volume Coefficients of its
  Absorption, Scattering and Anisotropy. Its reflection about the Gradient (Reflect Color and
  Roughness) has no Cycles volume closure: it is dropped, with a warning unless Reflect Color is
  black, so lit whitewater lacks its highlights.
- Matrix nodes (untested): `matrix33` and `matrix44` values and `constant`s, `transformmatrix` (all four
  signatures, row vector times matrix as in MaterialX), `creatematrix`, `invertmatrix`, `determinant`,
  `transpose`, `add` and `subtract` (also with a float added to every element), `multiply` (matrix product),
  `divide` (times the inverse), `extract` (a row), `ifgreater`, `ifgreatereq`, `ifequal` and `switch`. So the
  cmlib colour transforms (`acescg_to_lin_rec709`, `lin_adobergb_to_lin_rec709`, `lin_displayp3_to_lin_rec709`,
  `srgb_displayp3_to_lin_rec709`) and Houdini's `hmtlxcomplementcolor` are translated. Matrices are built from
  vector math nodes that Cycles folds when they are constant; a matrix cannot be read from a primvar. Karma
  22.0.429 renders `divide`, `subtract` of a float and the `vector2` `transformmatrix` differently from
  MaterialX's GLSL and OSL code, which the delegate follows.
- Hex tiling (untested): MtlX Hex Tiled Image (`hextiledimage`, color3 and color4) and MtlX Hex
  Tiled Normal Map (`hextilednormalmap`) follow MaterialX's code as Karma runs it (the same tiles,
  rotations, scales, offsets and luminance blend; the normal map blends the surface gradients of
  the 3 normals). Karma Hex Tiled Texture (`kma_color_hextiling`, `kma_normalmap_hextiling`, both
  signatures) and Karma Hex Tiled Triplanar (`kma_hextiled_triplanar_color/normal`) follow
  Houdini's viewport port of Karma's code (its own grid, cell noise and contrast curve; its normal
  map blends the normals linearly, unnormalized, scaled by Height) and the triplanar node graphs
  Karma runs. The 3 lookups of each tile are filtered with the ray differentials turned and
  scaled with the tile, as in MaterialX, and have associated alpha (see [Image alpha](#image-alpha);
  a color4 alpha does not unpremultiply the color). A negative Karma `contrast` or `weightexp` counts as 0. A connected
  tangent is used as Karma renders it (Houdini's viewport port negates it). The tangents of the
  triplanar normal map planes follow the surface's true normal in object space, as Karma's
  derivatives of the position do. Not verified against Karma: the Direction input (its angle is
  computed in an orthonormal shading frame) and the object space normal map. Without a texture file the MaterialX nodes output
  their `default`, Karma's color 0 (alpha 1) and the unchanged normal. A file that does not exist
  reads `default` at every lookup, as Karma's lookups do, with a warning: Hex Tiled Image is
  `default`, Hex Tiled Normal Map decodes the `default` texel in every tile (the unchanged normal
  for the default 0.5, 0.5, 1). On mirrored UV islands the
  default bitangent of Hex Tiled Normal Map and of the Karma Direction angle follows the UV
  tangent sign, as Cycles' Normal Map node does.
- Karma Room Map (`kma_roommap`) is a node graph of Houdini's viewport port of it: the window
  frame from `position`, `tangent` and `bitangent` (the `roomP`, `tangentu`, `tangentv` primvars of
  the Room Map Frame SOP), the wall of the box behind the window that the view ray hits looked up
  in the packed room map (Karma Room Lens' layout, UDIM tiles by Room Offset), the enabled slices
  laid over it with their alpha, the fallback outside the window and black from behind, and the
  `normal` and `texcoord` outputs. The default file is found in `$HFS/houdini/pic`. Assumes an
  orthogonal frame (Room Map Frame's); slices with connected positions keep their declared order.
  With World Space on, the room stays in object units in a scaled object, like Karma's. World
  Space, the slice toggles, Room Offset and the slice offsets are read as constants (a connected
  one warns); the offsets pick other tiles of a `<UDIM>` file only (warned otherwise: a single
  image clamps to its edge pixels).
- Arrays (`arrayappend`) are not supported.
  Unsupported nodes output zero (an unsupported matrix node outputs the identity) and print a warning. A
  matrix value that does not parse is also read as the identity, with a warning.
- An input that is connected or set to a non-default value but that the translation of its node does not use prints "input `<name>` of `<node>` ... is not supported: ignored" (husk log and the `cyclesWarnings` render stat). Inputs without an effect in the chosen mode, in MaterialX too, do not warn (for example `retroreflective` of a `dielectric_bsdf` in `scatter_mode` T, UsdPreviewSurface `metallic` and `ior` in the specular workflow).
- Editing any parameter of a MaterialX material rebuilds the whole Cycles shader.

To see what the delegate receives, set the environment variable `HD_CYCLES_MTLX_DEBUG=1`; each
MaterialX document is then printed to the console.

### Bump and normal maps

Cycles nodes behave as in Blender, MaterialX, Karma, UsdPreviewSurface and VEX shader nodes as in Karma:

| | Cycles nodes | MaterialX, Karma, UsdPreviewSurface, VEX |
|---|---|---|
| Bump scale | Distance multiplies the height, Strength blends with the smooth normal | The scale multiplies the height, also below 1, at 0 and below 0 |
| Normal map scale | Strength, below 1 it blends with the smooth normal | The scale multiplies the slope (VEX Effect Scale blends below 1) |
| Normal map on an object with a different scale per axis | The slope changes with the scale | The scale has no influence |
| Normal map together with displacement | The map is applied to the undisplaced surface (Base: Original, the default) | The map adds to the displaced surface |
| Displacement and Bump on a scaled object | The slope is multiplied by the scale of the object | The slope is that of the displaced surface |
| Black or missing normal map | A black or pink map is decoded as it is | The surface stays plain |

Heights are in scene units in both. Not matched to Karma yet: the default tangent of anisotropic metals,
Karma's Displacement Style, vector displacement, the radius of Karma Rounded Edge, bump built by hand from
derivative nodes, and image heights on a single polygon without UVs.

## Water

The **Cycles Water** LOP (Tab menu: **Cycles > Cycles Water**) creates a Cycles water material and,
when **Assign To** is not empty, assigns it to those primitives. It uses ordinary Cycles nodes: a
Principled BSDF with IOR 1.333, Volume Coefficients for the color by depth, a noise bump for the
ripples, and a white Diffuse BSDF for the foam with Voronoi and noise textures for its pattern.

| Preset | Body | Water Color at Color Distance | Murkiness | Roughness | Ripples (height, size) | Foam (amount, pattern size) |
|---|---|---|---|---|---|---|
| Sea | Deep | 0.17, 0.7, 0.86 at 5 | 0.02 | 0.05 | 0.02, 0.5 | 1, 0.3 |
| Pool | Volume | 0.55, 0.89, 0.97 at 2 | 0 | 0 | 0.02, 0.6 | 0, 0.15 |
| River | Volume | 0.45, 0.48, 0.3 at 1 | 0.3 | 0.02 | 0.02, 0.3 | 1, 0.15 |

Choosing another preset sets these values, except the ones you changed (also expressions and
keyframes). The colors in the table are linear Rec.709, as in Houdini's default color setup; with
another OCIO working space, such as ACEScg, the node sets the same colors in that space. **Reset to
Preset** sets all of them. A script that sets `preset` must press it too:
`node.parm("preset").pressButton()`. All lengths are in scene units; the presets are for a scene
in meters.

| Parameter | Name | Description |
|---|---|---|
| Material Path | `materialpath` | The material to create, `/materials/$OS` by default |
| Assign To | `primpattern` | Primitives that get the material. Empty: only create it |
| Body | `body` | Volume or Deep, see below |
| Water Color, Color Distance | `color`, `colordistance` | White light has this color after this distance in the water. Half the distance gives the square root of the color, twice the distance its square |
| Murkiness | `murkiness` | Light scattered per scene unit by particles, the same in all directions. 0 is clear |
| Roughness | `roughness` | Roughness of the surface |
| Ripples: Height, Size | `rippleheight`, `ripplesize` | Bump mapping in scene units, fixed in world space. Height 0 turns it off |
| Ripples: Phase | `ripplephase` | Changes the ripples smoothly. They do not move on their own: use an expression such as `$T` |
| Foam: Amount | `foam` | Part of the surface that foam covers at the end of the range. 0 turns foam off |
| Foam: Pattern Size | `foamsize` | Size of the foam cells in scene units. The bubbles in them are about a quarter of it |
| Foam: Primvar | `foamprimvar` | Float primvar that sets how much foam covers the water, `cusp` by default. Without it on the geometry there is no foam |
| Foam: Range | `foamrange` | Primvar values where foam starts and where it is full, 0.3 to 0.7 by default |

### Volume or Deep

- **Volume** is clear water: you see through it, and it gets its color from the length of the way
  through the water. Use it on a closed mesh, or on an open surface that has a bottom and sides
  behind it, such as a pool or a river bed. Murkiness above 0 needs volume bounces
  (**Max Bounces > Volume**) for its full brightness.
- **Deep** is for an open surface with nothing below, such as an ocean grid. Cycles drops the volume
  on rays that leave the scene, so a Volume body has no color there. Deep is an opaque surface with
  the color that endless water of the same Water Color and Murkiness shows from above. Things under
  the surface are not visible.

The color depth is measured in the scene: scaling the mesh does not change the water.

### Foam pattern

The primvar sets the coverage, the part of the surface that is foam: at the start of the range thin
lace with water between, in the middle cells and bubbles, near the end solid foam with holes, and at
the end solid white. From far away, where the pattern is smaller than a pixel, the foam has the same
average coverage.

The pattern is seen from above (along the stage's up axis), so waves that go up and down do not change
it. On an animated ocean it stays in place in the world while the waves pass through it: foam appears
where a crest arrives and goes when it has passed, and the water slides a little under the pattern. To
make the pattern move with the water, give the geometry a `rest` point attribute from before the
deformation (a **Rest Position** SOP before the Ocean Evaluate SOP): it is used when it exists. The
pattern itself does not age or drift.

### Foam from Houdini's ocean tools

- **Ocean Evaluate SOP**: turn on **Cusp Attribute**. It writes the point attribute `cusp`, below 0 in
  stretched water and up to 1 or more on sharp crests. The default range fits it.
- **Ocean procedural** (Houdini Procedural: Ocean LOP): writes the primvar `cusp` when Cusp is on, and
  `foam` when it has foam particles. It has applied its own range, gamma and intensity already, so
  set Range to 0 and 1. The procedural binds its own materials for the full purpose, which win over
  Assign To: turn its material assignment off (**Assign Surface Material**).

### Shadows and caustics in pools

Water casts an opaque shadow for direct light, and the light that reaches the bottom comes from path
traced caustics, which are noisy with a small sun. For less noise turn on
**Fake Caustics** in the [render settings](render-settings.md#light-paths--caustics) lets the light through with a tinted
shadow. [Shadow Caustics](render-settings.md#light-paths--caustics) (MNEE) does **not** work with the
Pool and River presets: the method ignores the color that a Volume body gives the light, so the
render setting leaves such materials out and their caustics stay path traced.

## Decals

The **Cycles Decal** LOP (Tab menu: **Cycles > Cycles Decal**) projects an image on every surface inside
of a box: stickers, prints, dirt, scratches or bullet holes. The surfaces keep their own materials and need no
UVs. It works on Cycles, MaterialX, Karma, UsdPreviewSurface and Houdini's VEX materials, and on objects without a
material.

The node makes an orthographic camera, by default `/decals/<node name>`. What the camera frames is the picture, and
its clipping range is the depth of the box. Move it with the handles so that the surface is about in the middle of the
depth. To aim it, you can also look through the camera. Only Cycles shows decals; Karma and other renderers ignore
the camera.

| Parameter | Primvar `cycles:decal:` | Default | Description |
|---|---|---|---|
| Primitive Path | | `/decals/$OS` | The camera to create |
| Objects | `link` | (empty) | Objects that take the decal. Empty: all inside of the box |
| Translate, Rotate | | 0 | Middle of the front of the box. The decal goes from there along -Z, with X to the right and Y up |
| Size, Depth | | 1, 1 | The box in scene units. Nothing outside of it changes |
| Opacity | `opacity` | 1 | Amount of the whole decal |
| Color Map, Color | `color_map`, `color` | none, white | Image times color. The alpha of the image is part of the mask |
| Mask Map | `mask_map` | none | Its red channel multiplies the alpha |
| Color Amount | `color_amount` | 1 | How much the color covers that of the material |
| Metallic | `metallic` | 0 | The decal covers metal and glass like paint: by the Color Amount, metallic goes to this value and transmission to 0 |
| Roughness Amount | `roughness_amount` | 0 | How much the decal changes the roughness. 0 keeps that of the material |
| Roughness, Roughness Map | `roughness`, `roughness_map` | 0.5, none | Roughness of the decal. The map (red channel) replaces the value |
| Normal Map, Normal Strength | `normal_map`, `normal_strength` | none, 1 | Tangent space, +Y up. It is added to the bumps of the material |
| Order | `order` | 0 | Where decals overlap, the higher one is on top; equal ones by primitive path |
| Depth Fade | `depth_fade` | 0.1 | Part of the depth over which the decal fades at both ends |
| Angle Limit, Angle Fade | `angle_limit`, `angle_fade` | 80, 10 | No decal where the surface turns away from the projector by more degrees than the limit, with a fade before it |
| Both Sides | `both_sides` | Off | Also on surfaces that face away from the projector |

A camera from another tool is a decal too when it has `primvars:cycles:decal:enable` = 1 and the primvars above.

- **Several decals:** use one node per decal, in a chain. Many decals over the same place make the render slower: on one
  RTX 4090, 10 decals that all cover the picture took about 20 % longer than none, and 50 about 90 % longer. Every
  material tests every decal, but skips the ones that do not cover the pixel: 10 of those took about 7 % longer.
- **Turn decals off for an object** with **Receive Decals** ([objects.md](objects.md#shading--decals)), or name the
  objects of a decal in **Objects**. The node marks those objects with a primvar, so it must come after them.
- **Transparent border:** the box cuts the image off hard. Leave some transparent pixels around the picture.
- **Moving objects:** within the shutter a decal sticks to objects that move, turn or deform. From frame to frame the
  box stays where it is. Parent the camera to an object that moves as a whole to take the decal along. On a character
  that bends, the decal slides over the skin. An animated decal is taken at the center of the shutter: its own movement
  is not blurred.
- **Objects without motion blur:** the decal is always taken at the center of the shutter, but an object whose motion
  blur is off is taken at the frame. When the shutter is not centered on the frame, a decal that moves along with such
  an object is a part of a frame ahead of it.
- **Hide a decal** with the visibility of its camera, or of a parent: with the eye icon in the Scene Graph Tree, for
  example.
- **Rendering:** a final render never looks through the camera of a decal. When the render settings name one, or no
  camera that exists, it takes the first other camera of the scene and warns.
- **Instances:** the box is in world space, so a decal is on the copies that are inside of it. A decal inside of an
  instanced asset is not repeated with its copies.
- Coat, sheen and thin film stay above the decal, as varnish on a sticker. The decal follows displacement, but does
  not displace.
- An open sheet, such as a grid, shows the decal from both sides.
- Emission, volumes, hair materials, toon and glass BSDFs, OSL closures, the world and lights take no decals. The Glossy and
  Metallic BSDFs take only roughness and normal. A decal on glass does not change its fake caustics. The clay
  [material override](#material-override) shows no decals.
- With OSL on the GPU, moving a decal compiles all materials it is in again.

## Material override

To check the lighting with every material replaced, for example a clay render, set **Material
Override** in the render settings (Override panel) to `clay` or to a material prim path. See
[render-settings.md](render-settings.md#override).

## Materials and Cryptomatte

Cycles shaders are named after the material prim path, which is the name the CryptoMaterial layer
uses. See [aovs.md](aovs.md#cryptomatte).
