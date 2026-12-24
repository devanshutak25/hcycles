Cycles for Houdini 22
=====================

Blender's [Cycles](https://www.cycles-renderer.org) path tracer as a **Hydra render delegate for Houdini 22
(Solaris and husk)**, with NVIDIA GPU rendering (OptiX / CUDA), denoising, Cycles shader nodes laid out like
Blender, and Blender-style render settings.

[![Overgrown stepped pyramid in haze and low sun](gallery/jungle_temple.jpg)](gallery/jungle_temple.jpg)

About 2.9 million instances, translucent leaves, alpha cutouts and volumetric haze.<br>
<sub>Rendered with Cycles in Houdini 22: 3840 x 2160, up to 2,048 samples, 7 min 4 s, 12.8 GiB GPU memory. ["Jungle Ruins"](https://www.intel.com/content/www/us/en/developer/topic-technology/graphics-research/samples.html) by Cristiano Siqueira, Charlene Teets, Sebastian Herholz, Anton Sochenov and Anton Kaplanyan, Intel Sample Library (2024), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified. More in the [Gallery](#gallery).</sub>

This is the `houdini-22` branch of [hcycles](https://projects.blender.org/cjhosken/hcycles), also on GitHub as
[devanshutak25/hcycles](https://github.com/devanshutak25/hcycles). The `cycles` submodule is a Cycles fork
([devanshutak25/cycles](https://projects.blender.org/devanshutak25/cycles), branch `hc/hydra`) carrying the Cycles and Hydra changes; this
repository holds the Houdini plugin (`houdini`) and its documentation (`doc`). It started as a fork of
[cjhosken/hdCycles](https://projects.blender.org/cjhosken/hdCycles).

> **Status: work in progress.** Daily lookdev with Cycles shaders, Karma/MaterialX materials, USD lights,
> light and shadow linking, volumes, primvars as shader attributes, AOVs, light groups, per-object and per-light
> settings, motion blur and OSL works, in the viewport, husk and TOPs; see [Known issues](#known-issues). The
> Cycles core follows Blender's Cycles 5.3 (blender/cycles `main`, October 2026, plus the later Cycles fixes of
> Blender `main`), including the DLSS denoiser for builds made with the NVIDIA DLSS SDK (the release zips are built
> without DLSS, see [Building with DLSS](#building-with-dlss)).

**Documentation:** [doc/index.md](doc/index.md) (install, quick start, render settings,
materials, lights, world, AOVs, troubleshooting, developer notes).

## Gallery

Rendered with husk on the GPU (OptiX), denoised with OpenImageDenoise, on a development build. Only Houdini's ACES 2.0 SDR
view and exposure were applied afterwards. Click an image to enlarge it. Times are render times on an
NVIDIA RTX 4090, without scene loading; see [render times and GPU memory](gallery/render-times.md) for the setup.

| | |
|---|---|
| [![Fireball in a stone courtyard](gallery/explosion.jpg)](gallery/explosion.jpg)<br>**Explosion.** Emissive VDB fire lighting the scene, smoke, instanced debris.<br><sub>2880 x 1620, up to 2,048 samples, 7 min 32 s, 7.7 GiB GPU memory.</sub><br><sub>["Sponza 2022"](https://www.intel.com/content/www/us/en/developer/topic-technology/graphics-research/samples.html) by Frank Meinl and Anton Kaplanyan, Intel Sample Library (2022), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified. Add-ons: Katica Putica, Cristiano Siqueira, Timothy Heath, Justin Prazen, Sebastian Herholz, Bruce Cherniak, Anton Kaplanyan.</sub> | [![Light shafts in a courtyard with cloth and ivy](gallery/sponza.jpg)](gallery/sponza.jpg)<br>**Courtyard.** Light shafts in a volume (the sun is split by a hidden cover), translucent cloth and leaves.<br><sub>2560 x 1440, up to 2,048 samples, 3 min 22 s, 8.2 GiB GPU memory.</sub><br><sub>["Sponza 2022"](https://www.intel.com/content/www/us/en/developer/topic-technology/graphics-research/samples.html) by Frank Meinl and Anton Kaplanyan, Intel Sample Library (2022), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified. Add-ons: Katica Putica, Cristiano Siqueira, Timothy Heath, Justin Prazen, Sebastian Herholz, Bruce Cherniak, Anton Kaplanyan.</sub> |
| [![Hot-air balloon above a sea of clouds](gallery/clouds_dusk.jpg)](gallery/clouds_dusk.jpg)<br>**Above the clouds.** VDB clouds with up to 32 volume bounces, Cycles Sun & Sky.<br><sub>2880 x 1620, up to 144 samples, 11 min 27 s, 14.8 GiB GPU memory.</sub><br><sub>Procedural.</sub> | [![Living room with low sun through tall windows](gallery/living_room.jpg)](gallery/living_room.jpg)<br>**Living room.** Indirect light through windows, portal light, true displacement.<br><sub>2880 x 1800, up to 2,048 samples, 2 min 40 s, 8.9 GiB GPU memory.</sub><br><sub>Models, textures and HDRI: [Poly Haven](https://polyhaven.com) (CC0).</sub> |
| [![Cut gemstones on black](gallery/gemstones.jpg)](gallery/gemstones.jpg)<br>**Gemstones.** Dispersion, coloured absorption, path-traced caustics.<br><sub>2880 x 1800, up to 24,576 samples, 14 min 10 s, 2.6 GiB GPU memory.</sub><br><sub>Procedural.</sub> | [![Chess king in sharp focus](gallery/chess_macro.jpg)](gallery/chess_macro.jpg)<br>**Chess.** MaterialX Standard Surface, subsurface, depth of field.<br><sub>2560 x 1440, up to 2,048 samples, 50 s, 11.3 GiB GPU memory.</sub><br><sub>["The Open Chess Set"](https://github.com/usd-wg/assets/tree/main/full_assets/OpenChessSet) by Moeen Sayed and Mujtaba Sayed, contributed by SideFX, Academy Software Foundation, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified. HDRI and wood: [Poly Haven](https://polyhaven.com) (CC0).</sub> |
| [![Furry creature on moss](gallery/fluffy_creature.jpg)](gallery/fluffy_creature.jpg)<br>**Creature.** Principled Hair with 1.1 million strands and a colour per strand.<br><sub>2560 x 1440, up to 2,048 samples, 4 min 17 s, 14.4 GiB GPU memory.</sub><br><sub>Creature: procedural. Moss, fern and HDRI: [Poly Haven](https://polyhaven.com) (CC0).</sub> | [![Iridescent metallic folds](gallery/iridescent_folds.jpg)](gallery/iridescent_folds.jpg)<br>**Iridescent folds.** Thin film and anisotropy in a MaterialX OpenPBR material.<br><sub>2560 x 1440, up to 2,048 samples, 1 min 3 s, 3.7 GiB GPU memory.</sub><br><sub>Procedural. HDRI: [Poly Haven](https://polyhaven.com) (CC0).</sub> |

[![Candlelit still life with fruit, brass and red velvet](gallery/candlelight.jpg)](gallery/candlelight.jpg)

**Candlelight.** Subsurface scattering in wax and fruit (the amber of the wax is partly painted), VDB flames, velvet sheen.<br>
<sub>2700 x 2160, up to 2,048 samples, 1 min 39 s, 6.6 GiB GPU memory.</sub><br>
<sub>Candles, flames, grapes and velvet: procedural. Other models and textures: [Poly Haven](https://polyhaven.com) (CC0).</sub>

## Tested with

| | |
|---|---|
| Houdini | 22.0.429 (USD 26.05), Windows 11 |
| GPU | NVIDIA RTX 4090, OptiX 8.0 SDK, CUDA 12.8, DLSS SDK 310.9.1 in our own builds (DLSS denoiser confirmed working with driver 621) |
| Other plugins | Loads alongside Arnold (HtoA): Embree is linked statically without SYCL |

Linux and macOS builds have not been tested on Houdini 22.

## What works

| Area | State |
|---|---|
| Rendering in the Solaris viewport and with husk | Works |
| GPU rendering | OptiX and CUDA, chosen automatically (OptiX > CUDA > CPU), results match the CPU. **GPU Devices** picks which GPUs render, **Use CPU Too** adds the CPU to husk renders (like Blender's Render Devices) |
| Denoising | OpenImageDenoise (GPU or CPU) and OptiX; **DLSS** Ray Reconstruction for the viewport, with a viewport **Upscale Mode** (needs an NVIDIA RTX GPU, driver 620 or newer and a build made with the DLSS SDK: the release zips are built without DLSS, see [Building with DLSS](#building-with-dlss); final renders and other GPUs fall back to OpenImageDenoise or the fastest available denoiser) |
| Shaders | All user-facing Cycles shader nodes (100, including Cycles 5.3's Integer Math, Boolean Math and Get Vector Component), as Houdini VOP nodes inside a **USD Cycles Material Builder**, plus three nodes of the delegate: **Parallax Occlusion**, **Dome Texture** and **Outline** (ray-traced lines like Karma's). The Geometry node's Pointiness and Random Per Island work like Blender's |
| Material settings | Displacement (bump, true displacement, both), Emission Sampling, Transparent Shadows, Bump Map Correction, Volume Stack Priority (nested dielectrics) and the volume Sampling, Interpolation and Step Rate: the Settings tab of the USD Cycles Material Builder, like Blender's material Settings panel (`config:cycles:*` attributes on the material) |
| Shader node UI | Blender 5.3 order, labels, menus, collapsible panels (tabs on the Principled BSDF and OpenPBR nodes), hide rules and default values. Color Ramp and Float/RGB/Vector Curves are Houdini ramp parameters, angles are in degrees like Blender, and the Raycast node reads up to 4 attributes at the hit point |
| MaterialX / Karma materials | Karma and MaterialX Material Builder materials are translated to Cycles nodes: Standard Surface, UsdPreviewSurface and glTF PBR as the Principled BSDF, OpenPBR as the Cycles OpenPBR BSDF, plus about 100 MaterialX nodes (images, math, noise, color, geometry, closures); node graph nodes from the MaterialX libraries are expanded. Karma Hair with Base, Tint, Thickness Scale, Diffuse and MaterialX nodes on its inputs. Matches Karma within a few percent in the tests |
| USD lights | Sphere, rect, disk, distant and dome lights match Karma within 1% (normalized and not). Point-instanced lights, one light per instance. Geometry lights (Geometry Light LOP, untested) |
| World shaders | A dome light's **World Material** (Cycles tab) makes any Cycles material the world, like a Blender world: Background shader surface (Sky Texture, HDRIs, procedurals) and world volume. **Cycles Sun & Sky LOP**: physical sky with sun disc, sun placed by elevation/azimuth or location, date and time, optional fog box and Distant Light (untested). Dome light Exposure, Saturation and Rotation quick adjustments (untested). Karma's **Physical Sky** LOP: Dome Light mode matches Karma, Atmospheric mode is approximated. See [doc/world.md](doc/world.md) |
| Light linking | Light and shadow linking from the lights' `lightLink` / `shadowLink` collections (Light Linker LOP), like Karma, also on native instances and point instancers |
| Render settings | **Cycles Render Settings LOP**, a Cycles tab on the stock Render Settings LOP, and viewport display options, all laid out like Blender's render properties. A **Blender Defaults** button on the LOP sets Blender's final-render defaults (keeping GPU denoising). Curve shape: Rounded Ribbons or 3D Curves. **Material Override** (clay renders), Karma's **Override Lighting**, farm aborts (**Abort Without GPU**, **Abort on Missing Textures**), and Karma's common render, object and light settings used when the Cycles ones are not set |
| Interactive edits | Moving/editing lights, objects, materials and settings updates the render. Motion blur, the shutter and primvar AOVs change without restarting the render. Texture files changed on disk reload on the next material edit or with **Reload Textures** in the viewport's renderer menu; Copernicus `op:` textures follow COP edits (untested in the GUI); UDIM (`<UDIM>`) textures |
| Viewport | Free view and looking through a camera. Starts each change at a lower resolution like Blender (**Start at Low Resolution** in Performance > Viewport), automatic or at a fixed **Navigation Resolution**. Image updates every 0.2 s (Cycles slows to 2 s after a while); on a 2K viewport about 15 images per second while tumbling |
| Stability | No crash on quit, renderer switch or device change |
| Units | Stages with `metersPerUnit` 1 and 0.01 |
| Volumes | VDB files, `.bgeo` volumes, and VDB or native Houdini volumes made in SOPs inside a LOP stage; volumes without a material show their density |
| Primvars | USD primvars are Cycles attributes for the Attribute, UV Map, Vertex Color, Normal Map/Tangent and USD Primvar Reader nodes, MaterialX geometry nodes and OSL `getattribute`: every interpolation on meshes (also subdivided), curves and points, constant primvars on volumes, float/double/half/int/bool scalars, vectors and arrays. Houdini's attribute names work too: `Cd`, `Alpha`, `uv`, `v`, `accel` find `displayColor`, `displayOpacity`, `st`, `velocities`, `accelerations` and the other way round. Face-varying normals (Houdini vertex `N`) are used. **Instance primvars:** per-point primvars of point instancers (Houdini Instancer LOP, SOP Import of packed primitives) and constant primvars on native instances reach the prototypes' shaders; the prototype's own primvar wins, then the innermost instancer, like Karma |
| Baking | Texture baking like Blender's: **Bake Object** (Bake panel) renders a mesh's UV space; every render var bakes (combined, albedo, normals in tangent/object/world space, AO, emission, AOVs), with a margin. **Cycles Bake (Setup)** Tab tool. UV map, instance and **Selected to Active** settings (untested). See [doc/render-settings.md](doc/render-settings.md) |
| Geometry | Meshes, curves (linear, Bezier, B-spline, Catmull-Rom; periodic and pinned), points, Gaussian splats (`ParticleField3DGaussianSplat`), and implicit USD shapes (Sphere, Cube, Cone, Cylinder, Capsule, Plane) as smooth meshes with texture coordinates laid out like Blender's primitives (UV sphere, cube cross layout); the cube is flat shaded. TetMesh, NurbsCurves and NurbsPatch through Hydra's conversions (untested) |
| Motion blur | Object transforms, deformation of meshes, curves and points (time samples, velocities, accelerations), point instancers (also nested; velocities and angular velocities), volumes with velocity fields (Houdini `vel` or `vel.x/y/z`) and the camera, over the camera shutter (Motion Blur in the render settings, with Motion Steps like Blender's). A **Vector** (motion vector) pass like Blender's when motion blur is off. Animated curve widths blur. Untested: Karma-style Transform / Deformation Samples and velocity blur modes, the camera Shutter Curve, zoom blur from an animated focal length, Gaussian splat scale / orientation / opacity blur |
| AOVs | AOV toggles on the Cycles Render Settings LOP in Karma's sections (Quick Select presets, Blender's light and debug passes under Advanced), Extra Render Vars (light path expressions with presets, shader AOVs from the AOV Output node, primvars, any Cycles pass), light path expressions in Karma's syntax (Karma's AOV presets, Split per LPE Tag, unshadowed and shadow) and the Karma Render Settings LOP's AOVs, Cryptomatte with manifests, one image per pass (Split Render Product by Render Var), husk image filters, **Light Group per Light** (one light group pass per light in one click), USD render passes (`husk --pass`: prune, visibility, camera visibility and matte collections). Every render var shows in the viewport's Render Outputs menu and in slap comps (live, and the Slap Comp Import COP). **Deep EXR** of the beauty in husk renders, like Karma's Deep Camera Map ([doc/render-settings.md](doc/render-settings.md)) |
| Batch rendering | husk, the USD Render ROP and TOPs (USD Render Scene, USD Render Files, ROP Fetch). The Cycles Render Settings LOP is the stage's default render settings, like Karma's. Crop windows (`dataWindowNDC`) and non-square pixels match Karma. Checkpoints to resume a stopped husk render |
| Textures | Texture cache: tiled, mipmapped `.tx` files are used, and can be generated automatically into a cache directory (Performance > Texture Cache); Texture Size Limit (Simplify) |
| Per-light settings | Max Bounces, Multiple Importance, Shadow Caustics, ray visibility and Light Group: Cycles tab of the Light LOP. USD/Karma Diffuse and Specular multipliers at any value, shadow enable and color, Karma light filters (gobo, gel, barndoor, blocker, attenuation) |
| Per-object settings | Ray visibility (also Raycast), shadow catcher, holdout, shadow caustics, shadow terminator, AO distance: Cycles tab of the Render Geometry Settings LOP. Settings on instanceable prims apply to their native instances |
| OSL | **Open Shading Language** render setting (CPU and OptiX). **Cycles Script** node for `.osl`/`.oso` files like Blender's Script node, and Houdini's own OSL shader nodes (OSL Generic Shader Builder) in Cycles materials |
| Tab menu | Cycles nodes grouped like Blender's Add menu (Input, Output, Shader, Displacement, Color, Texture, Utilities/Math, Utilities/Vector) |

## Known issues

The full, current list is in [doc/troubleshooting.md](doc/troubleshooting.md#known-issues). The ones most
likely to matter:

- **GPUs:** NVIDIA (OptiX, CUDA) and the CPU; Intel (oneAPI) GPUs only with the separate oneAPI zip, experimental
  and untested on Intel hardware ([doc/install.md](doc/install.md#intel-gpus-the-oneapi-zip)); AMD (HIP) GPUs are
  not enabled. Run one GPU render at a time: two renders on the same GPU (for example the viewport and a `husk` job)
  can stall one of them.
- **OSL:** on the GPU only OptiX runs OSL, and OSL shaders cannot trace rays there: the Ambient Occlusion, Bevel and
  Raycast nodes, and the Karma AO, Curvature, Rounded Edge and Distance nodes of Karma materials, do not work with
  OSL on OptiX. Use SVM (OSL off) for these nodes on the GPU. The first OptiX render compiles every OSL shader.
- **AOVs:** light path expressions use Karma's syntax, events, labels and prefixes; expressions that do not parse
  or can never match, and those above the limit of 256 per render, render black with a warning naming the render
  var (see [doc/aovs.md](doc/aovs.md#light-path-expressions)).
- **World volumes** absorb the sky and distant lights completely, as in Blender: for fog lit by a sky or sun, use a
  fog box (the Fog option of the Cycles Sun & Sky LOP), see [doc/world.md](doc/world.md#world-volumes).
- **Viewport:** Houdini 22 draws no viewport overlays (light guides, selection wireframes) over the Cycles image.
- Features marked *untested* in the manual are built in but have not been checked in a render yet.

## Roadmap

Planned after 1.0: AMD (HIP) GPUs, Intel (oneAPI) GPUs beyond the experimental oneAPI zip, selection wireframes
over the viewport image, Linux and macOS builds, OSL ray tracing on OptiX, a caustics solver, Karma's Cull
Backface / Cull Frontface, and DLSS in the release zips (it needs NVIDIA's licence first; until then build it
yourself, see [Building with DLSS](#building-with-dlss)).

## Building

Full instructions: the Cycles fork's [BUILDING.md](https://projects.blender.org/devanshutak25/cycles/src/branch/hc/hydra/BUILDING.md), section *Hydra Render Delegate for Houdini*.
In short, on Windows with Visual Studio 2022, CMake, Ninja, Git LFS, the CUDA Toolkit and the OptiX 8 SDK headers:

```
git clone --recurse-submodules -b houdini-22 https://projects.blender.org/cjhosken/hcycles.git
cd hcycles\cycles
.\make.bat update
cd ..
cmake -B build -G Ninja -DCMAKE_BUILD_TYPE=Release ^
  -DHOUDINI_ROOT="C:/Program Files/Side Effects Software/Houdini 22.0.429" ^
  -DWITH_CYCLES_HYDRA_RENDER_DELEGATE=ON ^
  -DWITH_CYCLES_DEVICE_CUDA=ON -DWITH_CYCLES_DEVICE_OPTIX=ON ^
  -DWITH_CYCLES_DEVICE_HIP=OFF -DWITH_CYCLES_DEVICE_ONEAPI=OFF ^
  -DWITH_CYCLES_STANDALONE_GUI=OFF ^
  -DWITH_CYCLES_CUDA_BINARIES=ON ^
  -DOPTIX_ROOT_DIR="<path to OptiX SDK>" ^
  -DCYCLES_CUDA_BINARIES_ARCH="sm_75;sm_86;sm_89;sm_120;compute_75" ^
  -DEMBREE_ROOT_DIR="<path to static Embree without SYCL>"
cmake --build build
cmake --install build
```

- Build Embree 4 as a static library without SYCL (`EMBREE_STATIC_LIB=ON`, `EMBREE_SYCL_SUPPORT=OFF`). The
  precompiled Embree needs the SYCL runtime, which conflicts with other plugins such as Arnold.
- The install step runs Houdini's `hython` to generate the shader nodes and render settings UI, so it needs a
  Houdini license.

### Building with DLSS

DLSS is not in the release zips: they are built with `WITH_CYCLES_DLSS=OFF` (the default), so they have no DLSS
denoiser, and no DLSS in the user interface or the installed manual. The DLSS code is in both repositories, and a
build of your own can turn it on with your own copy of the [NVIDIA DLSS SDK](https://github.com/NVIDIA/DLSS)
(310.9.1, only its `include` folder is needed): add `-DWITH_CYCLES_DLSS=ON -DDLSS_SDK_ROOT="<path to DLSS SDK>"`
to the configure command (with `WITH_CYCLES_DEVICE_CUDA=ON`). At render time DLSS needs an NVIDIA RTX GPU and
driver 620 or newer; with an older driver, put the SDK's `nvngx_dlssd.dll` in the root of the install (the
`hdCycles` folder). The DLSS SDK is under NVIDIA's licence: following it when you share a DLSS build is the
responsibility of whoever makes that build. Details:
[doc/developers.md, Building with DLSS](doc/developers.md#building-with-dlss).

## Using it in Houdini

1. Copy `install/houdini/packages/cycles.json` into `Documents/houdini22.0/packages` (adjust the path inside it if
   you move the install), or start Houdini with `PXR_PLUGINPATH_NAME=<install>/houdini/dso/usd_plugins`.
2. In Solaris, pick **Cycles** in the viewport's renderer menu.
3. Materials: in a Material Library LOP, create a **USD Cycles Material Builder** and build the shader from the
   Cycles nodes inside it.
4. Settings: use the **Cycles Render Settings** LOP (or the Cycles tab of the Render Settings LOP). Viewport-only
   settings are in the viewport's display options.
5. Batch rendering: `husk -R Cycles scene.usd`.
6. OSL: turn on **Open Shading Language** in the Device panel of the render settings (CPU or OptiX). Add a
   **Cycles Script** node (Tab menu Cycles > Script), pick an `.osl` or `.oso` file and press **Load Shader**: the
   node gets the shader's inputs and outputs (its type is saved in the hip file). Houdini's OSL Generic Shader
   Builder also works inside a Cycles material.
7. Motion blur: turn on **Motion Blur** in the render settings; the shutter is the camera's (Shutter Open/Close).
   Changing either no longer restarts the viewport render. Curves, points, instancers and volumes with velocity
   fields blur too. The **Vector** pass (Passes > Data) gives Blender-style motion vectors when Motion Blur is off;
   it needs samples at the previous and next frame (e.g. a Cache LOP).
   Animated LOP parameters only have the current frame: cache samples with the **Motion Blur LOP**, as for Karma.
8. Attributes: an **Attribute** node (or USD Primvar Reader, MaterialX geometry nodes, OSL `getattribute`) reads
   any primvar by name: Houdini names work (`Cd`, `uv`, `Alpha`), as do per-point attributes of instancers.
9. Textures: after overwriting a texture file, use **Reload Textures** in the viewport's renderer menu.
10. Light groups: set a **Light Group** on the Cycles tab of the Light LOP (Render Geometry Settings LOP for
   emissive objects), and add the same name under **Light Groups** in the passes of the Cycles Render Settings
   LOP, which writes it as `Combined_<name>`.

**Device:** `AUTO` by default (best GPU, then CPU). Override with the `cycles:device` render setting
(`AUTO`, `OPTIX`, `CUDA`, `CPU`) or the `CYCLES_DEVICE` environment variable, e.g.
`CYCLES_DEVICE=CPU husk -R Cycles scene.usd`.

## Changes from the source repository

[HISTORY.md](HISTORY.md) lists what this fork changed compared with
[cjhosken/hdCycles](https://projects.blender.org/cjhosken/hdCycles), with commits, and the changes that make a scene
render differently from older builds or from Blender. [CHANGELOG.md](CHANGELOG.md) has the changes of the releases.

## License and credits

Cycles is licensed under the Apache License 2.0, see [cycles/LICENSE](cycles/LICENSE). Cycles is developed by the Blender
Foundation and contributors ([cycles/AUTHORS](cycles/AUTHORS)); the Houdini Hydra integration builds on the work of
[cjhosken/hdCycles](https://projects.blender.org/cjhosken/hdCycles). Houdini is a product of SideFX; this project
is not affiliated with or endorsed by SideFX, the Blender Foundation or NVIDIA.

This software uses NVIDIA OptiX, provided by NVIDIA Corporation. NVIDIA, OptiX and CUDA are trademarks and/or
registered trademarks of NVIDIA Corporation in the U.S. and other countries. Other company and product names may be
trademarks of the respective companies with which they are associated.

The viewport studio light HDRIs in `houdini/studiolights/world` are Blender's studio lights, CC0 by
Greg Zaal for [Poly Haven](https://polyhaven.com) (see their `license.txt`).

The images in `gallery` are not covered by the Apache License. Some contain third-party assets, under the licenses named
below each image. The original authors do not endorse this project. "Modified" means new cameras, lights and materials, and:

- **Jungle Ruins** (`jungle_temple.jpg`): changed plant growth, unseen parts removed.
- **Sponza 2022** (`sponza.jpg`, `explosion.jpg`): explosion scaled and its heat grid smoothed, debris and sparks added. Intel's
  packages also state "Limited commercial use for marketing and print purposes."
- **The Open Chess Set** (`chess_macro.jpg`): pieces rearranged, subdivision added, the kings' crosses replaced.
