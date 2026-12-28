# Changelog

Notable changes of hCycles for Houdini 22 (the plugin and its Cycles fork). The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Releases are tagged `hcycles-v<version>` in both
repositories. Changes against [cjhosken/hdCycles](https://projects.blender.org/cjhosken/hdCycles), commit by commit,
are in [HISTORY.md, Changes from the source repository](HISTORY.md#changes-from-the-source-repository). Features
marked *untested* are built in but have not been checked in a render yet.

## [Unreleased]

### Added

- [Cycles Classic](doc/classic.md) adds an optional OBJ/SOP render driver and a
  preview panel for a separately configured standalone Cycles executable.
- [Substance archives](doc/substance.md) can generate editable shader networks
  and Copernicus maps with a local Adobe renderer.
- The material browser and import tools support additional renderer exports,
  glTF, standalone MaterialX, OBJ/MTL and selected ASCII FBX materials.

- [Convert Materials](doc/conversion.md) creates editable MaterialX and Cycles builders
  from supported renderer networks. Analyze a selection before converting, or use
  the batch command to author additional USD render contexts in a separate layer.

- **Face Culling** in Render Geometry Settings hides the front or back of mesh faces for
  camera rays, reflections and shadows. Cycles also reads Karma's **Cull Backface** setting.
- Meshes read Karma's **Displacement Style** for bump, true displacement, both or neither.
- The following experimental options are off by default. Set the variable to `1` before startup.
  - `HD_CYCLES_ELLIPSOID_LIGHTS` preserves non-uniform scale on supported sphere lights.
    The default still warns and uses the mean scale.
  - `HD_CYCLES_NATIVE_WORK_LIGHTS` uses Houdini's temporary viewport lighting rigs when
    available. Explicit lighting overrides take precedence.
  - `HD_CYCLES_SHARE_PROTOTYPES` shares matching static instanced meshes with the default
    material or a single matching directly bound surface shader. Subdivision, motion, volume
    and true displacement are excluded.
  - `HD_CYCLES_REDICE` rebuilds pixel-based subdivision after a change to the dicing camera
    or mesh transform in a final render. This can increase frame time. Instances share a cage
    and use the first instance's transform.
  - `CYCLES_MESH_CANDIDATE_TARGET` uses triangle emission estimates when choosing among
    multiple light candidates for textured mesh lights. One candidate can still be quieter.
  - `CYCLES_LIGHT_TREE_WORLD_RADIANCE_ONLY` avoids counting World shader strength twice
    in light selection. This can raise or lower noise depending on the scene.
  - `CYCLES_VOLUME_GRID_BOUNDS` uses density data from supported NanoVDB grids to improve
    sampling of thin features. Bright outliers can remain on wide grids.
- OptiX now checks the configured OSL group allocation and reports the offending shader.
  See [troubleshooting](doc/troubleshooting.md) before increasing the default of 2048 bytes.
- A warning identifies geometry settings ignored on native instances and suggests where
  to set them on the shared asset.
- **Import Blender File** now imports orthographic and panoramic cameras, light and shadow
  links including collection instances, animated numeric shader inputs and animated Color Ramps.
  See [Blender import](doc/blender-import.md) for limits.
- **Decals**: the **Cycles Decal** LOP projects images on objects, over their own materials and without UVs: color,
  roughness and a normal map ([materials.md](doc/materials.md#decals)).
- **Aperture Image** of the camera: an image shapes the bokeh, also in color
  ([cameras.md](doc/cameras.md#depth-of-field--aperture)).
- **Shadow Catcher** switch of lights: a light that is not in the footage brightens the shadow catcher instead of
  being part of its unshadowed light ([lights.md](doc/lights.md#visibility--ray-visibility)).
- Nested dielectrics: the camera can be inside the media, and 7 instead of 3 media can be nested
  ([materials.md](doc/materials.md#nested-dielectrics)).
- **Two-Sided** rect and disk lights (Light LOP, Cycles tab, off by default), like Karma's Single Sided off
  ([lights.md](doc/lights.md#light)).
- Motion blur of more animated camera settings: apertures (the width of an orthographic camera), clipping range,
  panorama ranges and lenses, bokeh rotation and ratio ([cameras.md](doc/cameras.md)). They were taken at the frame.
- **Adaptive Space** Object with an **Edge Length** for Adaptive Subdivision: triangles that do not depend on the
  camera ([objects.md](doc/objects.md#subdivision)), and **Freeze Viewport Dicing**
  ([render-settings.md](doc/render-settings.md#subdivision)).
- **Generated From Bounds** for meshes (off by default): Generated coordinates from 0 to 1 over the bounding box
  like Blender's, on surfaces and in volumes inside meshes ([objects.md](doc/objects.md#shading--texture-coordinates)).
- **Dielectric Priority** on the Cycles tab of the Render Geometry Settings LOP
  ([objects.md](doc/objects.md#shading--nested-dielectrics)); it already worked as an attribute, also per point.
- Custom **Cryptomatte** names per object, asset, point instance and material
  ([aovs.md](doc/aovs.md#cryptomatte)).
- **Uniform Subdivision** for objects: subdivide exactly to the refinement level, independent of the camera
  ([objects.md](doc/objects.md#uniform-subdivision)).
- **Max Triangles** render setting: a limit for the triangles that subdivision makes of one mesh, off by default
  ([render-settings.md](doc/render-settings.md#subdivision)).
- **Blur Primvars** (per object, off by default): animated UV maps, colors and other primvars blur over the shutter, on
  meshes, curves, points and instances ([motion-blur.md](doc/motion-blur.md#primvars-and-displacement)).
- **Blur Displacement** (per object, off by default): true displacement is evaluated at every motion sample, for relief
  that changes over the shutter and surfaces that bend or turn.
- **Convert to Cycles Material** in the right-click menu of Principled Shader, MaterialX Standard Surface and OpenPBR
  materials: makes an editable Cycles material that renders the same, with a list of what is different
  ([materials.md](doc/materials.md#convert-houdini-materials-to-cycles-nodes)). Based on Cycles for Houdini by Karlis
  Stigis.
- **Import Blender File** Tab tool: loads a `.blend` file, or one collection of it with its animation, through your
  own Blender ([blender-import.md](doc/blender-import.md)).
- Color Ramp: **Color Mode** (RGB, HSV, HSL) and **Hue Interpolation**, like in Blender
  ([materials.md](doc/materials.md#ramps-curves-and-angles)).
- **Distance Haze** (Cycles Sun & Sky, Haze tab, and dome lights, off by default): far objects fade into the color of
  the sky at the horizon, without noise, also in reflections and behind glass
  ([world.md](doc/world.md#distance-haze)).
- **Parallax Occlusion**: the **Inside** output cuts the outline of flat cards and walls along the relief,
  also in their shadows ([materials.md](doc/materials.md#parallax-occlusion-node)).
- Image Texture: **Extension V**, another extension for the vertical direction, for example to repeat an image
  horizontally and clamp it vertically ([nodes.md](doc/nodes.md#cycles-image-texture)). The default, Same as U, renders
  as before.
- Manual: level of detail by the size on screen ([objects.md](doc/objects.md#level-of-detail)).
- EXR files have the render device and the samples as own metadata, `cycles:device` and `cycles:samples`.

### Changed

- Nested dielectrics: where media overlap, only the volume of the highest priority is rendered, and skipped surfaces
  cost no transparent bounce.
- Closing a viewport or stopping a render no longer waits until a heavy mesh is subdivided.
- The viewport updates meshes that deform faster, most of all beside heavy geometry that does not move.

### Fixed

- Texture baking skips unrelated hidden instances while retaining bake targets, named sources
  and cages. Light Mixer and Render Settings agree on the fallback for a malformed constant
  light-group array.
- A light-tree leaf with more than 32 distant lights could lose brightness. Large light-tree
  rebuilds now accumulate energy more accurately. Single-sample triangle emission estimates
  use the centroid.
- Shadow caustics handle a reflection-only Principled closure before transmission and a
  distant light aligned with the surface normal. Curved solid glass can still render too dark.
- Imported Blender spotlights follow Blender's cosine falloff. Ordinary USD spotlights retain
  their existing angular falloff.
- Generated texture coordinates on deforming meshes now follow the points each frame. Previously
  they could retain the positions from the first frame of a viewport session or husk sequence.
- Coplanar Gaussian splats now contribute independently to stochastic opacity. This also
  changes the noise pattern of stochastic splat renders.
- Parallax Occlusion: the relief was wrong when the height map reads the UVs of the node by name, as
  MaterialX images with a geometry property and the Attribute node do. This changes the image of such materials.
- Nested dielectrics: dispersion and thin films between two media, for example glass in water, use the IOR against air.
- Tapered Houdini volumes and frustum VDBs rendered as straight boxes ([volumes.md](doc/volumes.md#volume-sources)).
- Gaussian splat scans that were turned in SOPs after Bake GSplats had the view-dependent colors of the old orientation
  ([objects.md](doc/objects.md#gaussian-splats)).
- Boolean inputs of MaterialX nodes that Houdini writes as integers, such as `thin_walled` of the Standard Surface and
  `geometry_thin_walled` of OpenPBR, had no effect when turned on.
- Smoke with motion blur from a velocity field whose background value is not 0 was cut off at its bounds.
- Color spaces with an RGBA matrix changed the alpha of textures.
- Normal maps on deforming meshes with motion blur follow the surface over the shutter. They used the normals and
  tangents of the shutter center. This changes the image of such meshes.
- Edited or animated primvars of curves and points update in the viewport and in frame sequences. They kept their
  first values unless the points changed too.
- A material builder with both a surface and a volume shader on its output rendered only one of them.
- Gaussian splats (depth peeling) hid or dimmed lights in front of them that the camera or a reflection sees. This
  changes the image where such lights are in front of splats.
- Gaussian splats (depth peeling) ignored the Ray Visibility settings Camera, Glossy and Transmission on the CPU, and
  inside of a volume all of them.
- UsdUVTexture with different `wrapS` and `wrapT` used one of them for both directions, also those stored in the texture
  file. This changes the image of such textures outside 0..1, also where only one of the two is authored.
- MaterialX images with different `uaddressmode` and `vaddressmode` were not filtered across the image edge.
- Tiled textures (`.tx`, texture cache) that clamp or mirror had wrong pixels at the image edge where two tiles meet.
- GPU rendering with the texture cache could crash or hang when an edit added textures while the render was loading others.
- CryptoMaterial and CryptoAsset ranks were not sorted by coverage when several Cryptomatte types were in one render,
  so a pick at an edge could take the wrong material. The mattes stay the same.

## [1.0.0] - 2026-12-24

The first release. The Cycles core follows Blender's Cycles 5.4 (in development). What works is listed in the README,
[What works](README.md#what-works); the manual starts at [doc/index.md](doc/index.md). This entry lists what came
after the first documented builds (December 2026).

DLSS is not in the 1.0 release: the release zips are built without it (`WITH_CYCLES_DLSS=OFF`). The DLSS denoiser
below (viewport, DLSS in Final Renders, upscaling) stays in the source; builds made with your own NVIDIA DLSS SDK
have it ([Building with DLSS](doc/developers.md#building-with-dlss)).

### Added

**Weather, water and metal**
- **Cycles Sun & Sky** LOP: the fog box can thin out with height, break up into mist and drift with the wind. Off by
  default ([world.md](doc/world.md#height-fog-ground-mist-and-wind)).
- **Cycles Water** LOP: a water material with Sea, Pool and River presets: color by depth, murkiness, ripples, and foam
  with a bubble pattern from a primvar such as the `cusp` of Houdini's ocean tools
  ([materials.md](doc/materials.md#water)).
- **Cycles Brushed Metal** LOP: a brushed metal material with procedural brush lines, straight or in circles
  ([materials.md](doc/materials.md#brushed-metal)).
- **Cycles Camera Glass** LOP: a pane of glass in front of the camera with procedural rain drops, frost and dirt. Only
  the camera sees it; depth, normals and Cryptomatte see through the drops. Not rendered with a Material Override (clay)
  ([cameras.md](doc/cameras.md#glass-in-front-of-the-camera)).

**Materials**
- Light materials: a Cycles material bound to a USD light is its shader, like a node network on a Blender light
  ([lights.md](doc/lights.md#light-materials-node-networks)), with the **Cycles Light Material** Tab tool.
- Principled BSDF **Transmission Roughness**, also used for MaterialX `standard_surface`, which now reads all of its
  inputs ([materials.md](doc/materials.md)).
- **Layered BSDF** node: exact stochastic layering of a coat over a base, with Energy Compensation; MaterialX `layer`
  nodes of a coat over a diffuse or metal base use it by default (`HD_CYCLES_MTLX_LAYER_EXACT=0` for Karma parity,
  which renders a coated diffuse brighter). **Diffuse Roughness**: an Oren-Nayar diffuse base.
- **Glint BSDF** node: sparkling microfacets (car paint flakes, snow, glitter) that stay stable under camera
  motion and average to the Glossy BSDF ([materials.md](doc/materials.md#glint-bsdf-node)).
- **Ptex** textures in the Image Texture node, with SVM and OSL ([materials.md](doc/materials.md#ptex-textures)).
  Triangle-type files (Loop-subdivided assets) on triangle meshes, with or without bilinear or Catmull-Clark
  subdivision.
- Houdini's **VEX Principled Shader** and **VEX Classic Shader** translated to the Principled BSDF, with
  textures, coat, displacement and dispersion fitted to Karma's ([materials.md](doc/materials.md)). Noise, input
  and vector displacement.
- MaterialX: every Houdini 22 MaterialX node checked against Karma (MaterialX TestSuite included); many fixes, see
  Fixed. OpenPBR 1.2 inputs (specular haze, retroreflectivity, emission weight) behind `HD_CYCLES_MTLX_OPENPBR_12=1`;
  the coat darkening follows the specular haze (the haze roughness), with SVM and OSL.
  MaterialX Oren-Nayar `energy_compensation`, also with OSL shading.
- Warnings for MaterialX inputs the translation ignores.
- OSL Script nodes: string inputs with `filename` widget metadata load through Cycles' image manager, so a
  `<UDIM>` filename finds its tiles (from Blender's Cycles).
- The Cycles shader nodes are registered with USD's shader registry (Sdr discovery and parser plugins from
  Blender's Cycles Hydra), so `cycles_<node>` shader ids have typed inputs in USD.

**Karma compatibility**
- **Light path expressions** in Karma's syntax through a Cycles LPE engine: events, labels, `B`, `A`, `!`,
  `holdout;` and `unoccluded;` prefixes, Karma's AOV presets, Split per LPE Tag, unshadowed and shadow AOVs
  ([aovs.md](doc/aovs.md#light-path-expressions)). LPE preset packs and **Extra Render Vars** on the Cycles
  Render Settings LOP; rows whose name another render var took are skipped with a warning.
- **Deep EXR** output like Karma's Deep Camera Map: volumes, object ids, holdouts, shadow catchers, world volumes,
  Gaussian splats ([render-settings.md](doc/render-settings.md)). Deep colours in the OCIO file rule space of the
  output path, World Volume Depth.
- **Trace sets** (`karma:object:tracesets`) for AO, Bevel, Raycast and Karma's Rounded Edge, Curvature and Distance.
- **Override Lighting** for lookdev (emissive only, headlight, white dome).
- **Fake caustics** from Karma's material properties, per object and per instance.
- **Thin wall at the transmission limit**, like Karma's Thinwall at Refract Limit.
- **Checkpoints** to resume a stopped husk render.
- **Outline** node and outlines from the render settings, like Karma's ray-traced lines: secondary stencils, id
  threshold, debug AOVs like Karma's, outline ids from shader exports and textures (the node's **Id** input).
- Light filters: barndoor and blocker, also on dome, distant and cylinder lights; light filter linking. Light filters
  on geometry lights and their instances, like Karma 22 ([lights.md](doc/lights.md#light-filters)).
- Karma's **Dicing Z-Importance** for adaptive subdivision: surfaces seen edge-on dice more coarsely
  ([objects.md](doc/objects.md#karma-object-settings)).
- Karma's **Stencil Map** and **Stencil Threshold** on meshes, with UDIM tiles and on instances
  ([objects.md](doc/objects.md#karma-object-settings)).
- Render Curves As Oriented Ribbons and Render Points As Discs / Oriented Discs; per-object Karma Render Curves
  As / Render Points As settings.
- Karma's CPU Time and Indirect Ray Count AOVs; Cycles Ray Count passes.
- **Refracted Cryptomatte**: `CryptoObjectRefract`, `CryptoMaterialRefract` and `CryptoAssetRefract` layers where
  glass and transparent surfaces, rough glass included, are replaced by what is seen through them
  ([aovs.md](doc/aovs.md#refracted-cryptomatte)).
- husk EXR metadata and the husk render report like Karma's (camera matrices, clipping, memory, time, render stats).
- Warnings for Karma object, light and render settings that Cycles cannot follow.
- USD `motion:blurScale` (UsdGeomMotionAPI): per-object motion blur scale of transforms, points, velocities,
  instances and volume velocity, inherited, like Karma ([motion-blur.md](doc/motion-blur.md#blur-scale)).

**Rendering and performance**
- Native Hydra 2.0: materials, lights, geometry and instancers come straight from Houdini's scene index (on by
  default; `HD_CYCLES_SCENE_INDEX_OBSERVER=0` turns it off).
- **Instance Arrays** (on by default): each prototype of a large point instancer renders as one instance array
  object instead of one object per instance, with less memory and faster updates
  ([render-settings.md](doc/render-settings.md)).
- Gaussian splats: depth peeling (in every pass, deep and Cryptomatte) and relighting with scene lights.
- Faster Gaussian splat depth peeling: about 1.6 to 1.7 times as fast with OptiX (1.2 to 1.5 times on the CPU), same images.
- **Splat Transmittance Cutoff** (`cycles:integrator:gsplat_peel_transmittance_min`, 0.0001 by default): a higher cutoff renders depth-peeled splats faster ([render-settings.md](doc/render-settings.md)).
- **OptiX temporal denoising** of husk frame sequences (Temporal, off by default).
- The Vector pass (motion vectors) with motion blur on, from the motion over the shutter; DLSS in final renders
  and OptiX temporal denoising keep their history with motion blur ([motion-blur.md](doc/motion-blur.md#the-vector-pass)).
- **DLSS in Final Renders** (off by default), with **Final Upscale Mode** and **Final Upscale Filter** (Point by
  default, or the pixel filter around each frame's offset; *untested*); tiled renders keep the DLSS history.
- **Jackknife Transmittance** for volumes (off by default): shadows through heterogeneous volumes with a fixed number
  of density lookups: slightly biased, 3 to 20 % faster with OptiX (denser volumes gain more) ([volumes.md](doc/volumes.md#volume-settings)).
- Faster AOV readback: several passes read in one sweep, page-locked GPU copies.
- Faster scene updates: subdivision of meshes with millions of faces (2.8 times faster with 2 million quads), tangents of
  large meshes with normal maps, light and camera edits with hundreds of thousands of objects.
- The viewport makes its Cycles session once at the start instead of up to five times.
- *Experimental:* **Light Candidates** (Sampling > Lights, `int cycles:integrator:light_candidates`, 1 = off by default,
  1 to 16, 2 to 4 recommended): direct light at camera hits picks the best of several light samples, for less noise
  from many constant, mostly visible lights at low sample counts. Textured and mostly hidden lights can get noisier at
  high sample counts, and the gain shrinks with more samples ([render-settings.md](doc/render-settings.md#sampling--lights)).
- *Experimental:* **Volume Light Candidates** (Sampling > Lights, `int cycles:integrator:volume_light_candidates`, 1 = off
  by default, 1 to 16): the same for camera ray segments through volumes. Helps volumes lit mainly through direct light
  sampling (4 to 8); with multiple importance sampling about neutral at 2 and noisier at 4 and more.
- **Denoised Threshold** (Sampling > Render, off by default): final renders stop sampling where the denoised image is
  clean enough, from an error estimate made by denoising two halves of the samples
  ([render-settings.md](doc/render-settings.md#sampling--render)).
- **Guided Russian Roulette** (Path Guiding, off by default, CPU): paths end by the light the guiding cache expects from
  them instead of by their throughput alone; less noise per second in interiors lit through openings
  ([render-settings.md](doc/render-settings.md#sampling--path-guiding)).
- *Experimental, hidden:* World MIS compensation (`bool cycles:integrator:use_background_mis_compensation`, off by
  default): the dome's importance map samples only where the world is brighter than its average, and BSDF sampling
  covers the rest. Less noise from low-contrast HDRIs (1.5 times less on an interior HDRI in a test), 3 % more noise
  with a sun. No setting in the UI.
- Textured mesh lights in the light tree (`bool cycles:integrator:use_light_tree_textured_emission`, on by default,
  no UI): the light tree estimates the emission of every triangle of a mesh light with a textured emission
  (screens, signs) instead of one value per material, so dark parts of the texture get fewer light samples. 2 to 2.7
  times less noise in tests with mostly dark textures; renders with emissive Principled, OpenPBR or MaterialX
  materials on meshes also change at noise level.

**Viewport**
- Render region and click-to-focus ([rendering.md](doc/rendering.md)).
- **Navigation Resolution** (Performance > Viewport): always navigate at 1/2, 1/4 or 1/8 of the resolution, with the
  full resolution after the last change. The Pixel Size help says that its lower resolution is permanent.
- Viewport lighting buttons drive Override Lighting; Blender's studio HDRIs for Dome Light Only.
- Interactive **light mix**: light group weights without restarting, the **Bake Light Mix** tool and the
  **Cycles Light Mixer** panel ([aovs.md](doc/aovs.md#viewport-light-mix)).
- **Wire Overlay** Tab tool: mesh wireframes (all meshes or the selection) over the render in the Solaris viewer
  ([rendering.md](doc/rendering.md#wire-overlay)).

**User interface and documentation**
- Tabbed parameter panels: Cycles Render Settings LOP, object, camera and viewport settings, Principled BSDF,
  OpenPBR BSDF and Sun & Sky LOP.
- **Cycles Cryptomatte Properties** COP: Cryptomatte manifests from husk EXRs for Copernicus (Live Render
  *untested*).
- The Cycles Render Settings LOP warns about a camera that is missing from its input.
- F1 help on every Cycles node, linking to this manual online; F1 pages for shaders loaded in the Cycles Script
  node; help on the Cycles shelf tools. The manual is installed with the plugin (`hdCycles\doc`).
- Own icon instead of Blender's logo.
- The **AOVs** tab of the Cycles Render Settings LOP is laid out like Karma's: Karma's sections and labels, one AOV
  per row with Split per LPE Tag beside it, AOVs Enabled (with a note above 24) and Quick Select (None, Beauty
  Breakdown, Utility, All Common). **Extra Render Vars** add rows of light path expressions (with presets), shader
  AOVs, primvars or any Cycles pass, with a status check of each expression. Advanced holds the LPE tag options,
  the debug AOVs and Blender's light passes ([aovs.md](doc/aovs.md#passes-on-the-cycles-render-settings-lop)).
- The most used sections start open: Volumes and Motion Blur in the render settings; Emission (Principled BSDF,
  OpenPBR BSDF, Volume Coefficients) and Absorption / Scatter (Volume Coefficients) in the shader nodes. Caustics,
  Pixel Filter, Threads, Acceleration Structure, Texture Cache, Farm, Thin Film, Sheen, Fuzz and Texture Mapping
  start closed. Renders and authored USD do not change.
- Builds without DLSS (the release zips) have no DLSS in the user interface nor in the installed manual; a scene
  saved with the DLSS denoiser renders with OpenImageDenoise and the log says DLSS is not in the build.
- Warnings meant for developers, such as a Debug Render Time AOV rendered on the GPU (0 there), print only with
  `HD_CYCLES_DEBUG_WARNINGS=1` ([rendering.md](doc/rendering.md)).

### Changed

These change how existing scenes render (see also [HISTORY.md, Look changes](HISTORY.md#look-changes)).
- Depth Peel Gaussian Splats and Thin Wall at Transmission Limit are on by default.
- Layered BSDF Coat Energy Compensation is on by default, and renamed Energy Compensation.
- OSL `microfacet("ggx")` is multi-scatter GGX, matching OSL and MaterialX.
- Colors follow Houdini's OpenColorIO settings everywhere, like Karma ([rendering.md](doc/rendering.md#color)):
  - Images on the automatic color space use the file rules of the configuration, then the file type, and no longer the
    color space named in the file. With ACEScg as working space, `.exr` textures and HDRIs are converted from Linear
    Rec.709 (before: read as ACEScg, too saturated). With Houdini's own configuration, files named like a rule
    (`*ACEScg*`), float `.tif` colors, and 16-bit `.png` colors tagged linear change. Images that only drive data
    (normals, displacement, roughness, masks) are read as before.
  - Constant colors with `colorSpace` metadata are converted, on materials, lights and light filters.
  - Without an OCIO configuration, 8 and 16-bit color textures are sRGB (before: read raw).
  - The viewport's studio light images have their color space (before: read as scene linear).
  - A configuration changed in the Houdini session updates a running viewport.
  - Texture cache files are made once more, for each configuration.
- Bump, normal maps and displacement of MaterialX, Karma, UsdPreviewSurface and VEX shader materials match Karma
  ([materials.md](doc/materials.md#bump-and-normal-maps)). Cycles nodes still match Blender.
  - The MaterialX `bump` scale multiplies the height (before: below 1 it blended with the smooth normal, which left
    almost nothing of steep heights). The `normalmap` scale likewise.
  - A normal map adds to displacement (before: it removed the displacement from the shading).
  - The shading of displaced objects no longer changes with the scale of the object.
  - Normal maps are right on objects with a different scale per axis.
  - A black normal map leaves the surface plain (before: black), also a missing one.
  - Principled and Classic Shader (VEX): the red channel of normal maps is no longer inverted on ordinary UVs.
- 8-bit data maps tagged linear are read as sRGB by the automatic color space; 16-bit ones tagged linear stay linear.
- The Principled and Classic Shader's (VEX) displacement along the normal is in object space, as in Karma 22: it
  scales with the object ([materials.md](doc/materials.md)).
- No grey default world when emissive objects light the scene; the viewport's Dome Light Only has a transparent
  background.
- Cryptomatte manifests leave out lights and unused shaders.
- MaterialX: an uncompensated Oren-Nayar diffuse is MaterialX's qualitative model, and `standard_surface` diffuse
  has no energy compensation, as in MaterialX.
- Extra Render Vars come last in the render product.
- Sample Count, Render Time, Ray Count, Indirect Ray Count and Volume Scatter / Transmit / Majorant render only
  with the new Debug AOVs toggle (AOVs > Advanced) on. In scenes saved before 1.0 these toggles keep their values
  but render nothing until Debug AOVs is turned on.
- MaterialX `standard_surface` metal is the conductor of its MaterialX graph (`artistic_ior`), brighter towards
  grazing angles like Karma's; `HD_CYCLES_MTLX_METAL_F82=1` restores the earlier look.
- Polygon meshes without normals are smooth, with sharp edges where the faces turn more than Karma's Cusp Angle
  (60 degrees by default), like Karma (boxes, prisms and planks were rounded); a Cusp Angle of 0 renders them
  faceted ([objects.md](doc/objects.md)).
- Deep EXR: lights and emission seen through nothing opaque are samples with a tiny opacity (1e-6), and samples
  no longer overlap in depth, so Nuke flattens deep files to the beauty without DeepTidy
  ([render-settings.md](doc/render-settings.md)).
- Viewport sync deferral is off by default (`HD_CYCLES_DEFER_SYNC=1` turns it on).
- Viewport: the first picture after choosing Cycles comes about 225 ms sooner on CUDA and OptiX (about 400 instead of
  627 ms in a headless test of 1 million triangles): the device is made once, the CUDA kernel is read while the device
  is made, and the CUDA module loads while the scene syncs. The render stats name the device from the start.
- The Cycles core is synced with Blender's Cycles of December 2026 (blender/cycles `main` `21981b16b` and 15 later
  Cycles commits of blender/blender). OpenPBR BSDF: specular reflection on the back side of a surface no
  longer inverts the IOR (only transmission does), so the gloss and specular lobes seen from inside an object or
  through `geometry_opacity` < 1 change. Holdout closures in a world shader are skipped when
  the background is evaluated. Film accumulation skips zero-value pass writes (faster, same images).
- OSL `gettextureinfo()` reports `channels` as Cycles stores the image (an RGB 8-bit image reports 4) and now
  answers `averagecolor` from the file's average colour metadata (`.tx`).
- GPU rendering needs NVIDIA driver 580 or newer. With an older driver Cycles renders on the CPU. The manual said R535.

### Removed

- Cycles Render Settings LOP: the Custom LPEs, Shader AOV and Primvar AOV lists (Extra Render Vars replace them:
  in old scenes those parameters are gone, add the rows again), and the Diffuse, Glossy and Transmission Color
  toggles (the same images as the albedo AOVs; or use a Cycles Pass Extra Render Var).
- Cycles' GPL-2.0 `atomic_ops` code and its jemalloc-derived headers: atomic operations use C++20
  `std::atomic_ref`, as in Blender's Cycles. Renders do not change.

### Fixed

**After build `4a943f3`: existing scenes can look different or write other images**
- Concave polygons and polygons with holes (Hole, PolyExtrude, Boolean) render in their true shape; before, notches
  and holes were filled. Not yet with Adaptive Subdivision on a polygon mesh
  ([troubleshooting.md](doc/troubleshooting.md#known-issues)).
- **Cycles Sun & Sky** LOP: animated parameters, for example Local Time, kept the value of the first frame when a ROP
  wrote a sequence into one USD file.
- **Cycles Sun & Sky** LOP on a stage with Z up: the sky lay on its side, and the Distant Light shone from another
  direction than its sun ([world.md](doc/world.md)).
- Texture cache: 16-bit files tagged linear were sRGB decoded once their cache file existed, darker than without the cache.
- Karma **Create Separate Denoised AOVs** denoised the beauty `C` too, so it matched `C_denoise`. `C` is now noisy,
  as in Karma ([aovs.md](doc/aovs.md#denoising-and-passes)).
- OpenPBR: a dark `specular_color` brightened the diffuse, subsurface and glass under it (a white diffuse with a
  black `specular_color` was as bright as one without specular). The tint now absorbs, as in the OpenPBR paper and
  the MaterialX graph that Karma renders; such materials render up to 4 % darker (more at grazing angles).
  Coated metals with a `specular_weight` below 1 are a little less darkened by the coat
  ([materials.md](doc/materials.md)).
- OpenPBR follows the OpenPBR paper in three more places: a metal `specular_weight` above 1 brightens
  the metal (the Fresnel is clamped to 1, it was the weight); a rough coat roughens the specular under
  it a third as much at a coat IOR of 1.5; subsurface light enters through `specular_ior` and
  `specular_roughness` instead of a fixed IOR 1.4 ([materials.md](doc/materials.md)).
- **Light Group per Light** kept no Karma LPE tags: each tagged light got a group of its own, tagged objects went into
  `Rest`, and the images split per LPE tag were black. A tag is now the group: lights and objects that share a tag
  share one `Combined_<tag>` image. The image list changes only in scenes with tags
  ([aovs.md](doc/aovs.md#light-groups)).
- **Light Group per Light** gave no `Combined_<group>` image for objects and geometry lights with a Cycles Light Group
  of their own, so the light group images did not add up to the beauty. They get their image now; scenes with such
  groups write more images.
- VDB and native volume sequences rendered in one husk run, and an animated SOP Import of VDBs, showed the grid of the
  first frame on every frame. Each frame now shows its own, and an edit of a field's file or name shows at once.
- Several VDB grids with the same name in one file or SOP Import all showed the first one. Each now shows its own
  ([volumes.md](doc/volumes.md#field-names)).
- VEX Principled Shader, Alpha Mode Mask: textured cutouts and point alpha rendered as a blend, and a constant opacity
  above the cutoff became opaque. The Alpha Cutoff is now compared with the finished opacity, and opacity above it is
  kept, as in Karma ([materials.md](doc/materials.md)).
- Glass and liquids with a dielectric priority vanished behind a thin-walled window (Standard Surface, OpenPBR and
  Principled BSDF). Thin walls no longer count as a medium
  ([materials.md](doc/materials.md#nested-dielectrics)). Scenes without dielectric priorities do not change.
- Cylinder lights ignored **Enable Color Temperature**. Lights with it on change color and brightness.
- A Cycles material on an instanced light did not reach the instances with another scale (sphere lights, normalized
  rect and disk lights): they kept the light's own shading and got the color temperature twice.
- Geometry lights ignored a Karma LPE tag with the older name `karma:light:lpetag`, so their light was missing in the
  images of that tag.
- Primvars per instance (point instancers, native instances) did not reach materials bound to geometry subsets: the
  faces were black or had the fallback value.
- Parallax Occlusion: the relief did not match the color texture when their shared coordinate came from a vector output
  (Vector Math, Combine XYZ, Vector Rotate, Attribute), a Parallax Occlusion node inside the Height of another one gave
  wrong heights, and heights below 0 had no relief. Nested nodes now take longer to render
  ([materials.md](doc/materials.md#parallax-occlusion-node)).
- Volumes with a velocity field could move without motion blur, when motion vectors or the temporal denoiser were on and
  the shutter was not centered on the frame. They now stay in place.
- Curves whose number of `widths` does not fit their interpolation had a random thickness. They now have width 1 (times
  Karma's Width Scale), with the same warning as before.
- Render vars with fewer channels than their pass (a light path expression, the normal or the beauty as `float`, `uv` as
  `float2`, Cryptomatte as `float3`) had wrong pixels at the left edge.
- 8-bit render vars (`color3u8` and the like) wrapped around: highlights above 1 turned dark and negative
  values bright. They now clamp. Values are rounded to the nearest step, so a pixel can be one step brighter
  than before.
- Texture baking: the margin of Cryptomatte, `object_id` and `material_id` held IDs of nothing. These images now have no
  margin.
- Angles promoted to material parameters were written in degrees instead of radians when the parameter was renamed or
  inside a nested subnet, so the rotation was wrong. It changes when the material is written to USD again.
- A node or parameter wired into a Texture Mapping input (Location, Rotation, Scale), or a promoted angle wired through
  a network dot, removed the material's surface. The surface now stays
  ([materials.md](doc/materials.md#ramps-curves-and-angles)).
- Cycles Sun & Sky: the node failed when Fog Path named a box with a translate. The fog is now always placed at Center,
  also on a box that was moved, rotated or scaled before ([world.md](doc/world.md#cycles-sun--sky-lop)).
- Karma AO, Karma Rounded Edge and Karma Curvature had no effect with 256 samples. More than 255 samples now count as 255.
- Karma Ray Import: `ray:hitP_camera`, `ray:hitN_camera` and `ray:hitNg_camera` had the opposite Z sign of Karma.
- Principled BSDF and `standard_surface` with a separate transmission roughness could lose their diffuse part in final
  renders when all lobes were used at once.
- Material Override: `<UDIM>`, `.rat`, `op:` and USDZ textures and the fake caustics of the override material were missing
  on geometry without a material.
- `.rat` textures with `<UVTILE>` in the name did not load.
- UsdUVTexture: an authored `wrapS` was ignored when `wrapT` is `useMetadata`.
- OSL shader nodes: a parameter named `filepath` did not reach the shader.
- Sequences rendered in one husk run: animated normals now update displacement and normal maps, normal maps
  follow animated points, and Karma's Cusp Angle can be animated on polygon meshes without normals.
- A primvar that is removed, blocked or has no value in a later frame kept its old values on meshes, curves and points.
  This includes UV maps, normals of oriented curves and points, and the object color.
- Primvars of points showed garbage when the number of points changed.
- Instances of a prototype whose own `displayColor` or `displayOpacity` has no value got the default color or alpha in the
  Object Info node. They now get those of the instancer, as with other primvars.
- Render vars in the 16-bit integer formats (`u16`, `i16`, `color3u16` and the like) were black. They now hold 0 to 1,
  values outside are clamped, as in the 8-bit formats ([aovs.md](doc/aovs.md#authoring-render-vars-yourself)).
- Depth and material ID as a `half2` render var had pixels of another AOV in the second channel. It is now 0, as in Karma.
- A promoted Texture Mapping input (Location, Rotation, Scale and the others) started at 0 instead of the node's value,
  and two promoted inputs of the same name in one material shared one parameter. Scenes saved before keep the 0
  ([materials.md](doc/materials.md#ramps-curves-and-angles)).
- An angle inside a nested subnet that gets its value from a parameter outside of it was written in degrees instead of
  radians. It changes when the material is written to USD again.
- DLSS in Final Renders kept only the last batch of samples: 15 of 16 in a short render, 149 of 4096 in a longer one. The
  image, all AOVs and checkpoints now hold every sample.
- A hidden dome light with a world material (Cycles Sun & Sky, Cycles World) still lit the scene, and so did one with
  Intensity 0. Both now turn the world off, its volume too ([world.md](doc/world.md)).
- A Karma LPE tag on an instanceable prim, or on single points of a point instancer, was ignored. It now selects the light
  of these instances in light path expressions and light groups, as in Karma.
- Light groups, Karma LPE tags and other object settings on a point instancer had no effect when its prototypes are
  elsewhere in the stage. They now apply to all its instances ([objects.md](doc/objects.md)).
- Volumes: shaders that read `velocity` got nothing from native volumes (`vel.x`, `vel.y`, `vel.z`) with motion blur off.
- Point instancers that start without points, or lose all of them for a while, lost the prototype's `displayColor` and
  `displayOpacity` in the Object Info node.
- Cycles Render Settings LOP: light groups or LPE tags whose names only differ in characters like a space or a dash
  (`key light`, `key-light`) lost all images but one. Each now has its own image, the later ones with a number, and a
  warning names both ([aovs.md](doc/aovs.md#light-groups)).
- Cycles Render Settings LOP, **Split per LPE Tag**: a light tag `emission` replaced the image of the emissive objects. It
  now has its own, `C_emission_2`.
- Cycles Render Settings LOP, **Split Render Product by Render Var**: names with characters that a file name cannot have
  stopped husk, and tags such as `Key` and `key` were written to one file. These files now get other names.
- Cycles Render Settings LOP: **Split per LPE Tag** left out the tags of geometry lights.
- Bake Light Mix had no effect on dome lights with a world material (Cycles Sun & Sky, Cycles World). It now bakes into the
  Exposure of the dome's World folder. Geometry lights that shine with their own material cannot be baked and are named in a
  warning ([aovs.md](doc/aovs.md#bake-light-mix)).
- Bake Light Mix: a weight of 0 removed the mesh of a geometry light and everything below a light. These lights now get an
  Intensity of 0 and the geometry stays.
- Cycles Sun & Sky and Cycles World: the node failed when it named an existing light with a rotation in double or half
  precision, and an animated rotation of that light won over the node's without a message. The light now always points where
  the node says.
- A Constant VOP wired into an angle was read as radians. It is now in degrees, like the angle on the node and a Parameter
  VOP ([materials.md](doc/materials.md#ramps-curves-and-angles)). Scenes that typed radians into the Constant VOP need the
  degrees now. An integer Parameter VOP promoted to a subnet or material input was rounded to whole radians. Both change
  when the material is written to USD again.
- Karma's Render Visibility, Holdout Mode, Dielectric Priority, Enable Motion Blur and Instance Motion Samples had no effect
  on instanceable prims. They now do. Instances of one prototype with different Enable Motion Blur values all keep their
  blur.
- Simplify: prototypes with Use Camera Cull or Use Distance Cull were not culled when they had 1024 or more instances.
- OSL shading: thin-walled surfaces ignored dielectric priority, so a thin sheet inside glass of a higher priority showed.
- Polynomial fisheye cameras whose polynomial gives the image center an angle other than 0 had wrong window coordinates and
  motion vectors near the center.
- OptiX temporal denoising of sequences with a frame step below 1 took the history from the wrong frame. Frames between
  whole frames are now denoised on their own ([rendering.md](doc/rendering.md#temporal-denoising)).
- CPU renders of meshes with more than 10 000 faces that use tangents (normal maps, anisotropy) differed in the last bits
  from run to run.
- Bake Light Mix: weight 0 on all lights of the stage turned on the default light of husk and the viewport. One light now
  stays, with an Intensity of 0.
- World Exposure, World Saturation and the light mix had no effect on a world material with an Emission shader instead of a
  Background.
- A Karma LPE tag on a geometry light won over the Cycles light group of its instance. The
  light group now wins.
- Shader primvars with one value on a point instancer did not reach prototypes that are elsewhere in the stage.
- Layered BSDF: `.tx` textures reflected by a smooth coat or metal were blurred.
- Layered BSDF with a diffuse base, also from a MaterialX `layer`: the whole material was in the glossy passes. The base is
  now in the diffuse passes and the Albedo AOV, and the Diffuse and Specular multipliers of lights act on base and coat as
  on other materials ([materials.md](doc/materials.md#layered-bsdf-node)). A GPU render takes about 20 % longer where such
  a material fills the image.
- The motion vector AOV of a subdivision mesh was wrong in frames where the mesh has no motion after a frame with motion.
- Light and shadow linking on a dome light worked only in part, and not at all on a dome of one color. Both now work as
  on other lights. Only the links of the first visible dome count, and a dome with Multiple Importance off ignores its
  links ([lights.md](doc/lights.md#light-and-shadow-linking)).
- Shadow linking: light that a bounce found behind an object excluded from a light's shadow link was missing (about 1 %
  of a rect light in a test scene).
- CPU renders could differ from run to run where two surfaces lie exactly on top of each other. The lower object or
  primitive now always wins, so such pixels can change once. CPU renders take about 1 % longer.
- Curves whose `widths` hold one value without constant interpolation had width 1. The value is now the width of every
  curve.
- Geometry subsets whose indices are animated kept the faces of the first frame in a sequence rendered in one husk run.
- A World Material without a Cycles network (a UsdPreviewSurface or Karma material) gave a black world, also in a new
  viewport. It is now skipped: the material bound to the dome light or the dome's own color is the world.
- Render vars that have the name of another shader AOV, primvar AOV or Cryptomatte layer showed the data of that one.
- Gels: **Gamma**, **Contrast** and **Brightness** did not take the light's color temperature into account. They now do, as
  in Karma. Only lights that have both change ([lights.md](doc/lights.md#light-filters)).
- Images connected to a light filter's Tint or Intensity had the missing image color when they were UDIM sets, `.rat` files
  or files inside a USDZ package.
- Dome lights that share one World Material all had the rotation, exposure and saturation of one of them. Each now has its
  own ([world.md](doc/world.md#limits)).
- Subdivided meshes in large point instancers were diced as if they were at the origin, and subdivided meshes that move and
  deform in a sequence were diced where they were in the first frame. Both are now diced where they are.
- Karma's **Fix Shadow Terminator** had no effect on instances.
- A Cycles **Motion Blur** setting on an instance or a prototype now wins over Karma's Enable Motion Blur on the other, like
  the other object settings. Only scenes that set both, with different values, change ([objects.md](doc/objects.md)).
- Turning motion blur off had no effect on outer instancers, as an integer per point, or for one of several prototypes of a
  point instancer. Karma's Instance Time Samples had no effect on outer instancers. All of them now work.
- Object Info **Color** and **Alpha** of volumes ignored `displayColor` and `displayOpacity`.
- Models with the USD draw mode bounds or origin were invisible.
- Relit Gaussian splats wrote no primvar AOVs.
- **Light Candidates** and **Volume Light Candidates** above 1: a colored light with a texture could lose light when its
  color is rare in the texture. Volume Light Candidates also has less noise with textured lights, and with a uniform dome
  light that is light linked.
- **Sample Offset** (`cycles:sample_offset`) and **Sample Subset** in one scene gave a result that depended on the order in
  which they arrived. A Sample Offset above 0 now wins.
- Cycles Render Settings LOP, **Split per LPE Tag**: a light with a Cycles light group and a Karma LPE tag, or with two
  spellings of the tag, gave black images. A tag now gets an image only when a light is in a group of its name
  ([aovs.md](doc/aovs.md#aov-sections)).
- Cycles Render Settings LOP, **Light Group per Light**: geometry lights with a light group of their own gave an empty
  `Combined_<tag>` image, and an empty light group on the object lost the image of the light's tag. Objects with an empty
  light group are now in `Rest`. A group that nothing renders in gets no image.
- Light group images with point instancers: nested instancers, groups per point and prototypes below an `over` gave missing
  or black images, or an error on the node. The Light Mixer and Bake Light Mix missed lights below an `over` too.
- Animated light groups and LPE tags, also per point, now get an image for every group that a light is in at some time. Bake
  Light Mix leaves lights that change their group alone and says so ([aovs.md](doc/aovs.md#light-groups)).
- Light linking: a light that does not light every object made other lights count twice where a bounce hit them. Scenes
  with linked lights get darker: 3 % to 38 % less direct light in test scenes ([lights.md](doc/lights.md#light-and-shadow-linking)).
- Light linking: with three or more different links in a scene, a light could be missing on an object, or be very noisy.
- A shadow link on one light changed the noise of an unlinked dome light of one color.
- Point instancers hidden by visibility, their own or that of a parent, still rendered their instances, and instanced lights
  still lit. Both are now hidden. Karma also hides the objects, but keeps the light of sphere lights
  ([objects.md](doc/objects.md#instancing)).
- Meshes that deform under motion blur ignored the Cusp Angle and face-varying normals, and used vertex and constant normals
  only at the middle of the shutter.
- **Use Camera Cull** and **Use Distance Cull** had no effect on instanceable prims and point instancers. They now work there,
  also per point ([objects.md](doc/objects.md#visibility--culling)).
- Instances with **Cast Shadow Caustics** got Karma's fake caustics on top of their real ones. When the Cycles setting and
  Karma's Enable Caustics are on different prims, the Cycles one now wins ([render-settings.md](doc/render-settings.md#light-paths--caustics)).
- Karma's fake caustics settings on a point instancer did not reach prototypes that are elsewhere in the stage.
- Nested point instancers: an object setting with fewer values than points hid the setting of the outer instancer.
- Render vars of type `int` held wrong numbers in the images that husk writes.
- Render vars of type `i8` and `color3i8` were half as bright. They now hold 0 to 1, as in Karma.
- `ray:primid` and `ray:element` were -1 or 0 everywhere in render vars with two or more channels. These and `ray:objectid`
  now hold the ID in the first channel and 0 in the others, as in Karma ([aovs.md](doc/aovs.md#karmas-aovs)).
- Two render vars that read the same shader AOV, for example `primId` and `ray:objectid`, broke the AOVs after them, and meshes
  without a material could render black in the beauty too. One shader
  AOV bound as `float` and as a color was black in both. An AOV Output node with only a value was black in color render vars
  and is now gray.
- The background's ray visibility and light group (`cycles:background:visibility`, `cycles:background:lightgroup`) had no effect
  in scenes without a dome light. They now work there, also on the white world of **Override Lighting** Dome Light.
- A render var with an empty light path expression could show another AOV. It is now black, with a warning.
- Cycles Render Settings LOP, **Light Group per Light**: objects with an empty light group below a grouped parent could be in no
  group. They are now in `Rest`. What a hidden point instancer instances no longer adds a group image.

**After build `4a943f3`: crashes, viewport and tools**

Scenes that rendered correctly do not change. The viewport fixes were tested through Hydra and husk. Samples, Time Limit,
the restart settings, the Light Mixer, the Wire Overlay and deleted materials were also tested in the Houdini window. The
material menu was tested in hython only.
- Houdini crashed when the viewport was switched to Cycles, in builds `87ba60e` and `1f4d148`: the render stats were read
  from a session that the first sync was replacing.
- CPU renders crashed with a shadow catcher (Karma Background holdout) and a dielectric priority in the same scene.
- Linear curves with a vertex count of 0 crashed the render.
- Changing Motion Steps of curves with animated widths crashed or showed wrong widths.
- A truncated VDB file could hang the render while it wrote the error to the log. It now gives one
  message at once, that the file is truncated.
- **Split Render Product by Render Var** failed for AOVs with a space or dash in their name (Shadow Catcher, Denoising
  Data, Debug AOVs).
- Extra Render Vars: one malformed file in `lpe_presets` broke the Presets and Source menus. It is now skipped with a
  message.
- Cycles Script: **Load Shader** failed for shaders with an `int` parameter that has a `min` or `max`.
- **Add Cycles Material Settings** was offered for MaterialX, Karma and UsdPreviewSurface builders, where the settings
  do nothing.
- Viewport: raising **Max Samples** or **Time Limit** after the render had finished did nothing, and a value set while
  the GPU kernels loaded was lost. Every change of them now restarts the render.
- Viewport: changing Curve Subdivisions, Tile Size, Use Spatial Splits or Use Compact BVH was ignored; they are now on
  the list of settings that restart the render (*untested*).
- Viewport: the headlight of Override Lighting stayed at the old camera when the view moved while the GPU kernels loaded.
- Viewport: showing, hiding or soloing a dome light, or changing its light group, could leave the old world or a black
  one until the next light edit.
- Viewport: faces of a geometry subset turned black when they got a material that nothing used before (scenes with a
  dome light).
- Viewport: geometry stayed grey when the deletion of its material was undone at once.
- Viewport: a volume bound to another material missed the fields that only the new material reads, such as the
  temperature of a fire.
- Viewport: native Houdini volumes (`vel.x`, `vel.y`, `vel.z`) lost their motion blur after an edit of a field binding or
  after motion blur was switched off and on.
- Viewport: changing the type or name of a point instancer's primvar could show wrong values on its instances and on
  others, when the prototypes are not below the instancer in the stage.
- A light filter that is linked to objects is now named in the warning when a Cycles material replaces the light's
  shading.
- No more false "Unknown Cycles object setting" warnings for Transform Samples, Deformation Samples, Samples from Stage
  and the volume settings Clipping, Precision, Velocity Scale and Velocity Unit.
- Cycles Light Mixer: the weights are kept while the Solaris viewer is hidden, and a group that leaves the stage gets
  its weight back when it returns.
- Bake Light Mix and the Cycles Light Mixer find groups that come from the Karma LPE tag of objects, and the groups of
  geometry lights. Tags with the older name `karma:light:lpetag` are found too.
- Wire Overlay: outside LOP networks the wires are hidden, and the overlay can be turned off.
- Wire Overlay: the wires now follow the frame on animated USD files.
- Wire Overlay: the wires moved away from the meshes, toward the camera, with every camera move until the next edit.
- Subdivision meshes with inconsistent crease data crashed the render. They now render without creases, with a warning.
- Animated or edited normals on a subdivision mesh crashed the render.
- A mesh that got its points after the first frame, or later in the viewport, stayed invisible.
- Subdivision corners that are removed or moved stayed sharp.
- Points whose positions are removed or blocked kept the old points.
- Viewport: changing Karma's Cusp Angle did nothing on polygon meshes without normals.
- Viewport: curves and points that were bound to another material missed the primvars that it reads.
- Viewport: objects, lights and materials below a prim vanished when that prim was pruned or changed its type.
- Viewport: a light whose bound material got its Cycles surface later (an empty builder, a reconnected output) kept its
  own shading until the light was edited. It now takes the material at once, dome lights too.
- Viewport: the studio light (Dome Light Only, Physical Sky Only) lay on its side in Z-up stages. It now stands upright and
  follows a change of the stage's up axis.
- A Ptex file that was written again was not read again after Reload Textures or a material edit.
- Denoised light path expression AOVs were black until the first denoise. They now show their noisy image.
- The standalone `cycles` executable rendered USD lights without their bound Cycles materials and dome lights without their
  World Material, and lost Karma's dielectric priority and the sun of a Karma sky.
- A husk render that fails (GPU out of memory, kernels that do not load, temporary tile files that cannot be written)
  saved black images, or the picture of an earlier frame, with exit code 0. It now stops with exit code 1 and the reason in
  the log, and writes no wrong image. The viewport now reports "Cycles render failed" too
  ([troubleshooting.md](doc/troubleshooting.md#a-husk-job-fails-with-delegate-fatal-error-1-detected)).
- A deep EXR that could not be written left only a line in the log, and husk ended with exit code 0. The beauty and the
  other images are still written and the remaining frames render; then husk ends with exit code 1 and names the deep file
  in the log. The checkpoint is kept.
- The color space name `Non-Color` gave a warning and fell back to the automatic choice. It now means raw.
- Final renders in tiles (above 2048 x 2048 pixels, or a smaller Tile Size) with adaptive sampling wrote past the memory of
  their AOVs while they updated. This could crash husk or damage other data. With several devices, or Use CPU Too, the
  tiles in progress were sheared. Finished images were right.
- Changing the source of a render var while the viewport renders could write past the end of its image.
- Viewport: geometry stayed grey when its material was added, activated or loaded after the geometry, or when its deletion
  was undone, redone and undone quickly.
- Viewport: moving the points of a heavy polygon mesh without normals froze the picture during the drag (0.5 s per edit for
  1 million triangles, now about 10 ms).
- A husk render whose denoiser failed at the end of a frame deleted its checkpoint. The checkpoint now stays, so the job can
  continue when it is started again. In renders with tiles husk could also save the noisy image with exit code 0.
- A GPU render with **Denoise on GPU** off saved the noisy image with exit code 0 when the denoiser failed. It now stops
  with exit code 1, like all other renders.
- Volumes: Velocity Scale 0 and Deformation Samples 1 no longer load the velocity field. Changing one of the fields `vel.x`,
  `vel.y` and `vel.z`, or reading them from a second volume, keeps the motion blur.
- Viewport: textures of deleted materials and lights, of variants that are no longer selected and of the studio light stayed
  in memory until the viewport closed. A COP that only a deleted material read is no longer converted again at each change.
- Viewport: the scene stayed black after the last light was removed, until the render was started again. The grey default
  world now comes back.
- Viewport: switching the display of a purpose on or off left the wrong default world when only an emissive object lit the
  scene.
- Viewport: the light mix and the Cycles Light Mixer did not stay on dome lights with a world material. The sky went back to
  full brightness half a second after the edit.
- Viewport: turning motion blur on or off did nothing with a camera shutter of exactly -1 to 1 and a motion vector AOV.
- Viewport: a Sample Offset that was set while the render was paused was lost.
- Cycles Light Mixer: a panel that was closed and opened again showed Light Mix off and all weights at 1, while the viewport
  kept the mix. It now shows the mix again.
- Cycles Light Mixer: an edit after the render had finished often showed only when something else updated the viewport. It
  now shows at once.
- Cycles Light Mixer: a viewport render that was started anew did not get the mix of the panel (*untested* in the Houdini
  window).
- Bake Light Mix and the Cycles Light Mixer find groups that come from the Karma LPE tag of single points of a point
  instancer.
- Cycles World: **Apply Preset** is now one undo step.
- A network dot without an input, wired into a shader node, removed the material's surface. It now counts as no wire.
- **Add Cycles Material Settings** was offered for builders that a locked digital asset protects, where it fails.
- Adaptive subdivision crashed, or gave another mesh in each run, on faces that use an edge twice and on duplicated faces.
  Points that only hole faces use could give the mesh wrong bounds.
- Several GPUs: a render whose temporary tile file could not be written saved a wrong image. It now fails with the reason.
- An NVIDIA GPU that the install has no kernel for (GTX 10 series and older) stopped the render with an error. Cycles now
  leaves it out, renders on the other GPUs or the CPU, and a warning names it. A driver that is too old for GPU rendering is
  named in the same warning (*untested*).
- Builds with DLSS: Time Limit was ignored with an upscale mode, the viewport warned that DLSS only denoises final
  renders, and final renders with Temporal on warned that each frame is denoised on its own.
- Viewport: a light whose material loses its Cycles output stayed black until the light was edited. It now renders its own
  shading again, dome lights too.
- Viewport: edits of a Karma Physical Lens or Room Lens material, and binding another one to the camera, had no effect.
- Load Shader, in a temporary folder with non-ASCII characters, failed without a reason. The message now names the fix
  ([troubleshooting.md](doc/troubleshooting.md)).
- Cycles Light Material: the tool failed on a light with a non-ASCII name.
- Cycles Light Material: the tool bound its material to a mesh or dome light that was selected in the viewer, and lights
  with the same name in two assets shared one material. It now takes only sphere, rect, disk and distant lights, and names
  the material after the light's whole path ([lights.md](doc/lights.md#light-materials-node-networks)).
- Cycles Sun & Sky: Sun Size was greyed out when only the Distant Light used it (Sun Disc off, or a Hosek / Wilkie or
  Preetham sky).
- Cycles Render Settings LOP: the help of Resume From Checkpoint said that the scene is compared. Only the render settings,
  resolution, passes and samples are: after editing the scene, delete the old checkpoint file or turn the option off.
- Viewport: switching only Use Lens Shader on the camera had no effect until the next edit of the camera or its lens.
- Viewport: a Samples or Time Limit change could be lost when the render restarted at the same moment.
- Wire Overlay: the shelf tool took the first Scene Viewer of the session, also a hidden one. It now takes the viewer of
  its Context Viewer, or the Scene Viewer that is the current tab.
- Bake Light Mix: the shelf tool failed with a Python error below a LOP with an error. The node is kept and shows the
  error, and bakes once its input cooks.
- LPE presets: a preset pack saved with a UTF-8 BOM (Notepad, PowerShell) was skipped.
- `cycles.exe` rendered from Cycles' default camera instead of the USD stage camera, and did not expand point instancers
  and native instances. A stage camera there has no Cycles camera settings (panoramas) and no motion blur.
- Viewport: a render setting that arrived while the viewport took in scene changes could be lost, or crash Houdini. So could
  Reload Textures.
- Viewport: Houdini's window froze during scene updates (BVH, images, light tree) with a Cryptomatte render var.
- Viewport: pausing before the first image had no effect.
- Viewport: a Karma stencil map added to geometry without a material made the geometry invisible until the render was
  started again.
- The warning that refracted Cryptomatte pixels fill all ranks stayed after the levels were raised.
- Viewport: every light edit evaluated the emission of all textured mesh lights again (0.03 to 0.05 s per edit with a
  million textured triangles).
- Viewport: after the sample count was lowered, the render had 2 to 6 % more noise than one started with that count.
- Viewport: possible crashes, and lost edits of the light mix, the purpose, trace sets and render pass collections, while
  Houdini takes in scene changes in the background.
- Viewport: editing, adding or removing a light filter did not update geometry lights. An animated filter stayed at the first
  frame on them in a sequence rendered in one husk run.
- Viewport: a geometry light wrote its prim and instance IDs into other AOVs after the render vars changed.
- Viewport: a dome light did not follow its World Material or its bound material when they appeared, or got a Cycles network,
  later.
- Viewport: every edit of a World Material that many dome lights share also prepared it for the hidden ones.
- Viewport: with more than 32 light filter link collections, a waiting filter was not linked when a collection became free.
- Viewport: a finished render did not show changes of Karma's denoised AOVs and of Add Holdout Shadows To Beauty.
- Viewport: removing the shutter render settings did not give back the camera's shutter, and removing the Fast GI settings
  lost the authored AO settings.
- Viewport: the studio light did not load an image inside a USDZ package.
- Viewport: sending a render setting again with the same value restarted the render.
- husk: the deep EXR was missing for the frames of a sequence in which nothing changes.
- Karma's checkpoint render var and other render vars without a Cycles pass raised an error at each update.
- Volumes with a velocity field vanished in stages with a frame rate of 0.
- Karma's **Cull Backface** gave no warning on an instanced asset.
- Linux and macOS: the Cycles Light Mixer did not find the running render (*untested*).
- Light LOP: the help of **Camera** visibility says that dome lights are visible to the camera by default.
- husk and Houdini crashed with light path expressions that have nothing after a prefix (`shadow;`), an empty group or 0
  repetitions, or very many nested groups. They now render black with a warning.
- husk with a thread limit (`-j`) and Cycles ended with exit code 0xC0000409 after it had saved the image
  ([troubleshooting.md](doc/troubleshooting.md#husk-exits-with-0xc0000409-after-saved-image)).
- Viewport: turning **Motion Blur** on in a running render had no effect.
- Viewport: Film > **Transparent** set just after the render started could get lost.
- Viewport: an object setting taken off a point instancer, or set back to its default, kept its effect.
- Viewport: deleting a material left its meshes displaced, and geometry lights that used it rendered as a gray surface.
- Viewport: the render restarted for a material that no geometry subset used anymore.
- OSL on OptiX: the largest kernels of the first render compile about 2.5 times faster, and OSL renders with volumes take
  9 to 21 % less GPU time.
- A misspelled outline or viewport studio light setting gave no warning.
- The Python code of the Cycles Render Settings LOP is in the plugin now. A node without the installed plugin shows an error that
  names the missing package ([troubleshooting.md](doc/troubleshooting.md)).

**Up to build `4a943f3`**
- Holes of subdivision meshes (USD hole indices) were rendered.
- Normalized mesh lights with hole faces were an eighth too bright: their area now counts the holes, like Karma.
- MaterialX `standard_surface`: `coat_color` tints the layers below the coat equally at every angle, as Karma
  (coloured coats were up to 10 % darker at grazing angles).
- Viewport: no more UI stalls of 0.1-0.5 s per update with many AOVs bound.
- Viewport: edits stalled the Houdini UI while Cycles updated the scene (for example the light tree after an
  emissive material edit) with the scene index observer: its material and geometry syncs no longer run on the UI
  thread when nothing was added or removed.
- Reload Textures now re-reads the wrap mode stored in texture files.
- Viewport Pixel Size 2x / 4x / 8x with viewport denoising showed a black viewport with a distorted strip at the
  bottom in scenes with a dome light, a depth AOV, a Render Region or light mix; with a Pixel Size these viewports
  also did not update until the render finished.
- With a dome light (or a Render Region or light mix) the viewport did not follow a transform drag or a tumble
  live, only when the handle was released: the low resolution start of each change is now shown.
- Viewport: deleting a material while the viewport renders turned geometry black. Geometry subsets, point
  instances and geometry of deactivated material prims now get the default material, and their material again when
  it comes back (undo).
- Viewport: live topology edits (for example a mesh's Orientation flipped between right- and left-handed) made
  meshes vanish or render as garbage until the viewport restarted; subdivision meshes vanished on the first edit.
- Viewport: the render restarted at every redraw while Cycles loaded kernels (minutes the first time Outlines or
  another ray-traced shader node renders on OptiX); it now starts once the kernels are loaded.
- Left-handed subdivision meshes rendered inside out; invalid mesh and curve data from the scene no longer crash
  or corrupt renders.
- Displacement from a USD Cycles Material Builder (Cycles Displacement or Vector Displacement into the builder's
  displacement output) did nothing, neither true displacement nor bump: the builder's displacement output is now used.
- OptiX "Illegal address in cuStreamSynchronize" (and every render engine failing after it) when a displacement
  edit diced an adaptive subdivision mesh again after the camera moved.
- Crash (CPU) or illegal address (GPU) when a true-displaced mesh has no instance, such as a point instancer
  prototype without points.
- Deformation motion blur on polygon meshes with Adaptive Subdivision (for example for displacement) gave wrong
  shading normals: speckles that changed between two CPU renders of the same frame, and wrong shading on the GPU.
- UsdUVTexture wrap modes, UDIM tile edges and connected scale / bias.
- MaterialX: `standard_surface` inputs that were ignored, normal maps, tangents, view direction, anisotropy,
  glTF PBR alpha mask, iridescence and anisotropy, `sheen_bsdf`, image address modes and missing files, gamma color
  spaces, vector2 math, Karma Hair, Fur and Melanin.
- Material bindings for the full purpose were ignored.
- Rough refraction evaluated for directions it cannot reach (also fixed in Blender's Cycles).
- Subsurface scattering on points and curves: OptiX rendered points about 40 % too dark and curves were near black
  on every device. Points and curves now render subsurface materials as diffuse, the same on the CPU and the GPU
  ([troubleshooting.md](doc/troubleshooting.md#known-issues)).
- OptiX: surfaces touching the ray origin missed; hits behind the origin of curves, points and shadow rays.
- DLSS: crash in the guiding pass, jitter half a pixel off, motion pass with the upscale.
- OpenImageDenoise halos on denoised light passes.
- CPU renders with emissive meshes or the texture cache were not reproducible.
- Embree crash when meshes were edited during a render; teardown hang with one TBB thread.
- Invalid Cryptomatte manifest JSON when a layer has no names.
- Final renders without a render camera were black: they use the first scene camera and warn.
- Volumes bound to a material with only a surface shader were invisible: they use the default volume shader.
- Karma light settings without the `inputs:` prefix (such as `karma:light:renderlightgeo`) were ignored.
- Deep EXR colors were converted to the space of the OCIO Default rule.
- VEX Principled Shader transmission color textures were too bright.
- MaterialX `transformnormal` did not normalize.
- From Blender's Cycles: missing updates in parallel geometry sync, stack limit with many AOVs, AOVs written twice
  on a texture cache miss, volume sampling with some nodes, tangents from per-vertex UV maps, nodes inside a node
  graph not found, OpenPBR interior volumes with textures on generated coordinates, a connected scatter or a
  transmission depth of 0, OSL `gettextureinfo()` on constant or cached textures, OSL Vector Curves.

[1.0.0]: https://github.com/devanshutak25/hcycles/releases/tag/hcycles-v1.0
