# Changelog

Notable changes of hdCycles for Houdini 22 (the `houdini-22` branch of hcycles and its Cycles fork). The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Releases are tagged `hcycles-v<version>` in both
repositories. Changes against [cjhosken/hdCycles](https://projects.blender.org/cjhosken/hdCycles), commit by commit,
are in the README, [Changes from the source repository](README.md#changes-from-the-source-repository). Features
marked *untested* are built in but have not been checked in a render yet.

## [1.0.0] - Unreleased

The first release. The Cycles core follows Blender's Cycles 5.3. What works is listed in the README,
[What works](README.md#what-works); the manual starts at [doc/index.md](doc/index.md). This entry lists what came
after the first documented builds (December 2026).

DLSS is not in the 1.0 release: the release zips are built without it (`WITH_CYCLES_DLSS=OFF`). The DLSS denoiser
below (viewport, DLSS in Final Renders, upscaling) stays in the source; builds made with your own NVIDIA DLSS SDK
have it ([Building with DLSS](doc/developers.md#building-with-dlss)).

### Added

**Materials**
- Light materials: a Cycles material bound to a USD light is its shader, like a node network on a Blender light
  ([lights.md](doc/lights.md#light-materials-node-networks)), with the **Cycles Light Material** Tab tool.
- Principled BSDF **Transmission Roughness**, also used for MaterialX `standard_surface`, which now reads all of its
  inputs ([materials.md](doc/materials.md)).
- **Layered BSDF** node: exact stochastic layering of a coat over a base, with Energy Compensation; MaterialX `layer`
  nodes use it with `HD_CYCLES_MTLX_LAYER_EXACT=1`. **Diffuse Roughness**: an Oren-Nayar diffuse base.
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
- Light filters: barndoor and blocker, also on dome, distant and cylinder lights; light filter linking.
- Render Curves As Oriented Ribbons and Render Points As Discs / Oriented Discs; per-object Karma Render Curves
  As / Render Points As settings.
- Karma's CPU Time and Indirect Ray Count AOVs; Cycles Ray Count passes.
- husk EXR metadata and the husk render report like Karma's (camera matrices, clipping, memory, time, render stats).
- Warnings for Karma object, light and render settings that Cycles cannot follow.

**Rendering and performance**
- Native Hydra 2.0: materials, lights, geometry and instancers come straight from Houdini's scene index (on by
  default; `HD_CYCLES_SCENE_INDEX_OBSERVER=0` turns it off).
- **Instance Arrays** (on by default): each prototype of a large point instancer renders as one instance array
  object instead of one object per instance, with less memory and faster updates
  ([render-settings.md](doc/render-settings.md)).
- Gaussian splats: depth peeling (in every pass, deep and Cryptomatte) and relighting with scene lights.
- **OptiX temporal denoising** of husk frame sequences (Temporal, off by default).
- The Vector pass (motion vectors) with motion blur on, from the motion over the shutter; DLSS in final renders
  and OptiX temporal denoising keep their history with motion blur ([motion-blur.md](doc/motion-blur.md#the-vector-pass)).
- **DLSS in Final Renders** (off by default), with **Final Upscale Mode** and **Final Upscale Filter** (Point by
  default, or the pixel filter around each frame's offset; *untested*); tiled renders keep the DLSS history.
- Faster AOV readback: several passes read in one sweep, page-locked GPU copies.

**Viewport**
- Render region and click-to-focus ([rendering.md](doc/rendering.md)).
- Viewport lighting buttons drive Override Lighting; Blender's studio HDRIs for Dome Light Only.
- Interactive **light mix**: light group weights without restarting, the **Bake Light Mix** tool and the
  **Cycles Light Mixer** panel (*untested* in the Houdini viewer) ([aovs.md](doc/aovs.md#viewport-light-mix)).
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

These change how existing scenes render (see also the README, [Look changes](README.md#look-changes)).
- Depth Peel Gaussian Splats and Thin Wall at Transmission Limit are on by default.
- Layered BSDF Coat Energy Compensation is on by default, and renamed Energy Compensation.
- OSL `microfacet("ggx")` is multi-scatter GGX, matching OSL and MaterialX.
- 8-bit files tagged linear are read as sRGB by the automatic color space; 16-bit files tagged linear stay linear.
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
- The Cycles core is synced with Blender's Cycles of December 2026 (blender/cycles `main` `21981b16b` and 15 later
  Cycles commits of blender/blender). OpenPBR BSDF: specular reflection on the back side of a surface no
  longer inverts the IOR (only transmission does), so the gloss and specular lobes seen from inside an object or
  through `geometry_opacity` < 1 change. Holdout closures in a world shader are skipped when
  the background is evaluated. Film accumulation skips zero-value pass writes (faster, same images).
- OSL `gettextureinfo()` reports `channels` as Cycles stores the image (an RGB 8-bit image reports 4) and now
  answers `averagecolor` from the file's average colour metadata (`.tx`).

### Removed

- Cycles Render Settings LOP: the Custom LPEs, Shader AOV and Primvar AOV lists (Extra Render Vars replace them:
  in old scenes those parameters are gone, add the rows again), and the Diffuse, Glossy and Transmission Color
  toggles (the same images as the albedo AOVs; or use a Cycles Pass Extra Render Var).
- Cycles' GPL-2.0 `atomic_ops` code and its jemalloc-derived headers: atomic operations use C++20
  `std::atomic_ref`, as in Blender's Cycles. Renders do not change.

### Fixed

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
