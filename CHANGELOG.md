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
  Fixed. OpenPBR 1.2 inputs (specular haze, retroreflectivity, emission weight) behind `HD_CYCLES_MTLX_OPENPBR_12=1`.
  MaterialX Oren-Nayar `energy_compensation`, also with OSL shading.
- Warnings for MaterialX inputs the translation ignores.

**Karma compatibility**
- **Light path expressions** in Karma's syntax through a Cycles LPE engine: events, labels, `B`, `A`, `!`,
  `holdout;` and `unoccluded;` prefixes, Karma's AOV presets, Split per LPE Tag, unshadowed and shadow AOVs
  ([aovs.md](doc/aovs.md#light-path-expressions)). LPE preset packs and **Custom LPEs** on the Cycles Render
  Settings LOP; rows whose name another render var took are skipped with a warning.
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
- **DLSS in Final Renders** (off by default), with **Final Upscale Mode**; tiled renders keep the DLSS history.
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
- Custom LPE render vars come last in the render product.
- MaterialX `standard_surface` metal is the conductor of its MaterialX graph (`artistic_ior`), brighter towards
  grazing angles like Karma's; `HD_CYCLES_MTLX_METAL_F82=1` restores the earlier look.
- Polygon meshes without normals are smooth, with sharp edges where the faces turn more than Karma's Cusp Angle
  (60 degrees by default), like Karma (boxes, prisms and planks were rounded); a Cusp Angle of 0 renders them
  faceted ([objects.md](doc/objects.md)).
- Deep EXR: lights and emission seen through nothing opaque are samples with a tiny opacity (1e-6), and samples
  no longer overlap in depth, so Nuke flattens deep files to the beauty without DeepTidy
  ([render-settings.md](doc/render-settings.md)).
- Viewport sync deferral is off by default (`HD_CYCLES_DEFER_SYNC=1` turns it on).

### Fixed

- Holes of subdivision meshes (USD hole indices) were rendered.
- Normalized mesh lights with hole faces were an eighth too bright: their area now counts the holes, like Karma.
- MaterialX `standard_surface`: `coat_color` tints the layers below the coat equally at every angle, as Karma
  (coloured coats were up to 10 % darker at grazing angles).
- Viewport: no more UI stalls of 0.1-0.5 s per update with many AOVs bound.
- Left-handed subdivision meshes rendered inside out; invalid mesh and curve data from the scene no longer crash
  or corrupt renders.
- UsdUVTexture wrap modes, UDIM tile edges and connected scale / bias.
- MaterialX: `standard_surface` inputs that were ignored, normal maps, tangents, view direction, anisotropy,
  glTF PBR alpha mask, iridescence and anisotropy, `sheen_bsdf`, image address modes and missing files, gamma color
  spaces, vector2 math, Karma Hair, Fur and Melanin.
- Material bindings for the full purpose were ignored.
- Rough refraction evaluated for directions it cannot reach (also fixed in Blender's Cycles).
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
  graph not found.

[1.0.0]: https://github.com/devanshutak25/hcycles/releases/tag/hcycles-v1.0
