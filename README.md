hCycles: Cycles for Houdini 22
==============================

hCycles renders Houdini scenes with [Cycles](https://www.cycles-renderer.org), Blender's path tracer. Choose **Cycles**
in the Solaris viewport or render with husk, on an NVIDIA GPU or the CPU. It is a Hydra render delegate, like Karma,
and free.

[![Overgrown stepped pyramid in haze and low sun](gallery/jungle_temple.jpg)](gallery/jungle_temple.jpg)

About 2.9 million instances, translucent leaves, alpha cutouts and volumetric haze.<br>
<sub>Rendered with Cycles in Houdini 22: 3840 x 2160, up to 2,048 samples, 7 min 4 s, 12.8 GiB GPU memory. ["Jungle Ruins"](https://www.intel.com/content/www/us/en/developer/topic-technology/graphics-research/samples.html) by Cristiano Siqueira, Charlene Teets, Sebastian Herholz, Anton Sochenov and Anton Kaplanyan, Intel Sample Library (2024), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified. More in the [Gallery](#gallery).</sub>

**Will it work for you?**

| | |
|---|---|
| Houdini | 22.0 on Windows 10 or 11, built for 22.0.429. Not Houdini 21 or 22.5; Linux and macOS builds are untested |
| GPU | NVIDIA RTX 20 series or newer with driver 580 or newer. Without one, Cycles renders on the CPU |
| Materials | Karma, MaterialX and UsdPreviewSurface materials are translated to Cycles as you render; most look the same. For new ones there are all Cycles shader nodes, laid out like in Blender |
| Lights | USD lights, light linking and light filters work; brightness matches Karma |
| Settings | Laid out like Blender's render properties. Karma's common settings are used where no Cycles setting is authored |
| Output | AOVs, light path expressions, Cryptomatte and deep EXR, through husk, the USD Render ROP and TOPs |

**[Download version 1.0](https://github.com/devanshutak25/hcycles/releases/tag/hcycles-v1.0)** for Windows, or [build it](#building). Viewport, husk and TOPs renders work; read the
[known issues](#known-issues) first.

**Documentation:** [the manual](doc/index.md), with [installation](doc/install.md), [quick start](doc/quickstart.md),
[materials](doc/materials.md), [lights](doc/lights.md), [render settings](doc/render-settings.md),
[AOVs](doc/aovs.md), [troubleshooting](doc/troubleshooting.md) and [developer guide](doc/developers.md).

## Gallery

Rendered with husk on the GPU (OptiX), denoised with OpenImageDenoise, on builds from December 2026. Only Houdini's ACES 2.0 SDR
view and exposure were applied afterwards. Click an image to enlarge it. Times are render times on an
NVIDIA RTX 4090, without scene loading; see [render times and GPU memory](gallery/render-times.md) for the setup.

| | |
|---|---|
| [![Ink drawing of a harbour town with a cat and a glass ball](gallery/ink_outline.jpg)](gallery/ink_outline.jpg)<br>**Ink outline.** The Outline node: ray-traced ink lines, also in the water's reflection and inside the glass ball.<br><sub>2560 x 1440, up to 1,024 samples, 15 s, 1.6 GiB GPU memory.</sub><br><sub>Procedural.</sub> | [![Fireball in a stone courtyard](gallery/explosion.jpg)](gallery/explosion.jpg)<br>**Explosion.** Emissive VDB fire lighting the scene, smoke, instanced debris.<br><sub>2880 x 1620, up to 2,048 samples, 7 min 32 s, 7.7 GiB GPU memory.</sub><br><sub>["Sponza 2022"](https://www.intel.com/content/www/us/en/developer/topic-technology/graphics-research/samples.html) by Frank Meinl and Anton Kaplanyan, Intel Sample Library (2022), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified. Add-ons: Katica Putica, Cristiano Siqueira, Timothy Heath, Justin Prazen, Sebastian Herholz, Bruce Cherniak, Anton Kaplanyan.</sub> |
| [![Light shafts in a courtyard with cloth and ivy](gallery/sponza.jpg)](gallery/sponza.jpg)<br>**Courtyard.** Light shafts in a volume (the sun is split by a hidden cover), translucent cloth and leaves.<br><sub>2560 x 1440, up to 2,048 samples, 3 min 22 s, 8.2 GiB GPU memory.</sub><br><sub>["Sponza 2022"](https://www.intel.com/content/www/us/en/developer/topic-technology/graphics-research/samples.html) by Frank Meinl and Anton Kaplanyan, Intel Sample Library (2022), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified. Add-ons: Katica Putica, Cristiano Siqueira, Timothy Heath, Justin Prazen, Sebastian Herholz, Bruce Cherniak, Anton Kaplanyan.</sub> | [![Hot-air balloon above a sea of clouds](gallery/clouds_dusk.jpg)](gallery/clouds_dusk.jpg)<br>**Above the clouds.** VDB clouds with up to 32 volume bounces, Cycles Sun & Sky.<br><sub>2880 x 1620, up to 144 samples, 11 min 27 s, 14.8 GiB GPU memory.</sub><br><sub>Procedural.</sub> |
| [![Living room with low sun through tall windows](gallery/living_room.jpg)](gallery/living_room.jpg)<br>**Living room.** Indirect light through windows, portal light, true displacement.<br><sub>2880 x 1800, up to 2,048 samples, 2 min 40 s, 8.9 GiB GPU memory.</sub><br><sub>Models, textures and HDRI: [Poly Haven](https://polyhaven.com) (CC0).</sub> | [![Cut gemstones on black](gallery/gemstones.jpg)](gallery/gemstones.jpg)<br>**Gemstones.** Dispersion, coloured absorption, path-traced caustics.<br><sub>2880 x 1800, up to 24,576 samples, 14 min 10 s, 2.6 GiB GPU memory.</sub><br><sub>Procedural.</sub> |
| [![Chess king in sharp focus](gallery/chess_macro.jpg)](gallery/chess_macro.jpg)<br>**Chess.** MaterialX Standard Surface, subsurface, depth of field.<br><sub>2560 x 1440, up to 2,048 samples, 50 s, 11.3 GiB GPU memory.</sub><br><sub>["The Open Chess Set"](https://github.com/usd-wg/assets/tree/main/full_assets/OpenChessSet) by Moeen Sayed and Mujtaba Sayed, contributed by SideFX, Academy Software Foundation, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified. HDRI and wood: [Poly Haven](https://polyhaven.com) (CC0).</sub> | [![Furry creature on moss](gallery/fluffy_creature.jpg)](gallery/fluffy_creature.jpg)<br>**Creature.** Principled Hair with 1.1 million strands and a colour per strand.<br><sub>2560 x 1440, up to 2,048 samples, 4 min 17 s, 14.4 GiB GPU memory.</sub><br><sub>Creature: procedural. Moss, fern and HDRI: [Poly Haven](https://polyhaven.com) (CC0).</sub> |
| [![Iridescent metallic folds](gallery/iridescent_folds.jpg)](gallery/iridescent_folds.jpg)<br>**Iridescent folds.** Thin film and anisotropy in a MaterialX OpenPBR material.<br><sub>2560 x 1440, up to 2,048 samples, 1 min 3 s, 3.4 GiB GPU memory.</sub><br><sub>Procedural. HDRI: [Poly Haven](https://polyhaven.com) (CC0).</sub> | [![Candlelit still life with fruit, brass and red velvet](gallery/candlelight.jpg)](gallery/candlelight.jpg)<br>**Candlelight.** Subsurface scattering in wax and fruit (the amber of the wax is partly painted), VDB flames, velvet sheen.<br><sub>2700 x 2160, up to 2,048 samples, 1 min 39 s, 6.6 GiB GPU memory.</sub><br><sub>Candles, flames, grapes and velvet: procedural. Other models and textures: [Poly Haven](https://polyhaven.com) (CC0).</sub> |

## Install

- **From a zip** ([version 1.0](https://github.com/devanshutak25/hcycles/releases/tag/hcycles-v1.0)): close Houdini and unzip the file into `Documents\houdini22.0\packages`, so that
  `cycles.json` and the `hdCycles` folder are next to each other there. Start Houdini.
- **From your own build:** copy `install/houdini/packages/cycles.json` into `Documents/houdini22.0/packages`. If you move
  the install, adjust the path inside the file.

Remove other Cycles packages first (hdCycles, hcycles). More in [doc/install.md](doc/install.md): a script that checks the install,
other folders, Intel GPUs, updating and uninstalling.

## Quick start

1. In Solaris, choose **Cycles** in the renderer menu of the viewport. The first GPU render takes longer, while the
   kernels load.
2. Materials: existing Karma and MaterialX materials are translated as you render. For a Cycles material, create a **USD Cycles
   Material Builder** in a Material Library LOP and build the shader from the Cycles nodes inside it.
3. Settings: add a **Cycles Render Settings** LOP at the end of the network. **Max Samples** is 16 by default: raise it for
   final renders, or press **Blender Defaults**.
4. Render to disk with a USD Render ROP, or with `husk -R Cycles scene.usd`.

Cycles uses the best GPU it finds: OptiX, then CUDA, then the CPU. To choose, set **Device** in the render settings or the
`CYCLES_DEVICE` environment variable (`AUTO`, `OPTIX`, `CUDA`, `CPU`).

The [quick start](doc/quickstart.md) has each step in detail. Next: [motion blur](doc/motion-blur.md),
[OSL shaders](doc/osl.md), [light groups](doc/aovs.md#light-groups),
[primvars in shaders](doc/objects.md#primvars-in-shaders), [volumes](doc/volumes.md).

## What works

*Untested* means built in, but not checked in a render yet.

| Area | State | More |
|---|---|---|
| Rendering | Solaris viewport (free view and through a camera), husk, USD Render ROP, TOPs. Checkpoints to resume a stopped husk render, crop windows, non-square pixels | [rendering](doc/rendering.md) |
| Devices | NVIDIA GPUs with OptiX or CUDA, and the CPU, with matching results. A choice of GPUs; GPU and CPU together in husk | [devices](doc/rendering.md#devices) |
| Denoising | OpenImageDenoise and OptiX, also temporal for husk sequences. DLSS only in [builds made with the DLSS SDK](#building-with-dlss), not in the release zips | [denoising](doc/rendering.md#denoising) |
| Interactive edits | Lights, objects, materials and most settings update without a restart. Low resolution while navigating, render region, click to focus, light mix | [performance](doc/rendering.md#performance-and-responsiveness) |
| Cycles shaders | All 100 user-facing Cycles shader nodes, plus five of this project: Layered BSDF, Glint BSDF, Outline, Parallax Occlusion and Dome Texture. Blender's layout, menus and defaults | [materials](doc/materials.md), [nodes](doc/nodes.md) |
| Karma and MaterialX materials | Standard Surface, OpenPBR, glTF PBR, UsdPreviewSurface, Karma Hair, Houdini's VEX Principled and Classic Shader and about 100 MaterialX nodes. Within a few percent of Karma in the tests | [translation](doc/materials.md#materialx-and-karma-materials) |
| Ready-made materials | **Cycles Water** LOP (sea, pool and river, with foam) and **Cycles Brushed Metal** LOP | [water](doc/materials.md#water), [brushed metal](doc/materials.md#brushed-metal) |
| Decals | **Cycles Decal** LOP: images projected over the materials of objects, with color, roughness and normal map | [decals](doc/materials.md#decals) |
| Material settings | Bump and true displacement, emission sampling, transparent shadows, nested dielectrics, volume sampling, as in Blender's material settings | [settings](doc/materials.md#the-settings-tab) |
| Textures | UDIM, `.rat`, Ptex, Copernicus (`op:`) with live updates; tiled and mipmapped texture cache | [texture cache](doc/rendering.md#texture-cache) |
| OSL | On the CPU and with OptiX: **Cycles Script** node for `.osl` and `.oso` files, and Houdini's OSL shader nodes | [OSL](doc/osl.md) |
| Lights | Sphere, rect, disk, distant and dome lights within 1 % of Karma; cylinder and geometry lights, instanced lights, light materials, light filters, light and shadow linking, light groups | [lights](doc/lights.md) |
| World | Any Cycles material as the world, a physical sky (**Cycles Sun & Sky** LOP) with height fog, ground mist and wind, Karma's Physical Sky (Atmospheric mode is approximated) | [world](doc/world.md) |
| Camera glass | **Cycles Camera Glass** LOP: rain drops, frost and dirt on a pane in front of the camera | [camera glass](doc/cameras.md#glass-in-front-of-the-camera) |
| Geometry | Meshes, adaptive subdivision, curves, points, Gaussian splats, implicit shapes, point instancers and native instances. TetMesh and NURBS *untested* | [objects](doc/objects.md) |
| Volumes | VDB and `.bgeo` files, and volumes made in SOPs | [volumes](doc/volumes.md) |
| Primvars | Every numeric primvar as a shader attribute, also per instance. Houdini's names work (`Cd`, `uv`, `Alpha`, `v`) | [primvars](doc/objects.md#primvars-in-shaders) |
| Object settings | Ray visibility, shadow catcher, holdout, shadow terminator, also per instance; Karma's trace sets | [object settings](doc/objects.md#per-object-settings) |
| Motion blur | Transforms, deformation, instancers, volumes, cameras; motion vector pass. *Untested:* Karma-style samples and velocity blur modes, shutter curve, zoom blur, blur of splat scale, orientation and opacity | [motion blur](doc/motion-blur.md) |
| AOVs | Blender's passes, light path expressions in Karma's syntax, Cryptomatte, deep EXR, shader and primvar AOVs, one image per light group, USD render passes | [AOVs](doc/aovs.md) |
| Render settings | **Cycles Render Settings** LOP, a Cycles tab on the Render Settings LOP, viewport display options. Material and lighting overrides, farm aborts | [render settings](doc/render-settings.md) |
| Baking | Texture baking like Blender's, with Selected to Active, margin and tangent space normals | [bake](doc/render-settings.md#bake) |

**Tested with** Houdini 22.0.429 (USD 26.05) on Windows 11 with an NVIDIA RTX 4090; OptiX 8.0 SDK, CUDA 12.8. The
install, a CPU and an OptiX render also pass on 22.0.508. It loads next to Arnold, Redshift, Octane and RenderMan. No other
GPU has been tested yet.

**Different from Blender:** camera rays do not see lights by default, as in Karma. [HISTORY.md](HISTORY.md#look-changes)
lists what else can look different, also from older builds.

## Known issues

The full list is in [doc/troubleshooting.md](doc/troubleshooting.md#known-issues). The ones most likely to matter:

- **GPUs:** run one GPU render at a time. Two on the same GPU, for example the viewport and husk, can stall one of them.
  AMD GPUs are not enabled. Intel GPUs need the separate oneAPI zip, which is experimental and has not been tested on
  Intel hardware ([doc/install.md](doc/install.md#intel-gpus-the-oneapi-zip)).
- **OSL on the GPU** needs OptiX and cannot trace rays from shaders: Ambient Occlusion, Bevel and Raycast nodes, and Karma's
  AO, Curvature, Rounded Edge and Distance, do not work there. Turn OSL off for them. The first render with OSL compiles
  for several minutes.
- **Volumes:** very wide VDBs can show cuts and speckles. Turn on **Biased** in the Volumes settings.
- **World volumes** absorb the sky and distant lights completely, as in Blender. For fog lit by a sky or sun, use a fog box
  ([doc/world.md](doc/world.md#world-volumes)).
- **Memory:** every point instancer keeps its own copy of its prototypes. Merge instancers that share prototypes.
- **Animation:** husk dices subdivided meshes once per job, so farm chunks can differ. Set a **Dicing Camera**.
- **Geometry lights:** the camera sees them at their full brightness; Karma shows them at 1.
- **Live edits:** a changed material **Displacement** setting may need a restart of the render.
- **Viewport:** Houdini draws no wireframes over a Hydra render. Use the **Wire Overlay** tool
  ([doc/rendering.md](doc/rendering.md#wire-overlay)).

## Roadmap

Planned after 1.0: AMD (HIP) GPUs, Intel (oneAPI) GPUs beyond the experimental zip, Linux and macOS builds, ray tracing from
OSL shaders on OptiX, a caustics solver, Karma's Cull Backface and Cull Frontface, wireframes as a viewport display option,
and DLSS in the release zips (it needs NVIDIA's licence first; until then [build it yourself](#building-with-dlss)).

## Building

On Windows with Visual Studio 2022, CMake, Ninja, Git LFS, the CUDA Toolkit 12, the OptiX SDK 8 headers and Houdini 22.0.429:

```
git clone --recurse-submodules -b houdini-22 https://github.com/devanshutak25/hcycles.git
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

The full instructions, with OSL, path guiding and oneAPI, are in [doc/developers.md](doc/developers.md#building) and in the
Cycles fork's [BUILDING.md](https://github.com/devanshutak25/hcycles-cycles/blob/hc/hydra/BUILDING.md), section
*Hydra Render Delegate for Houdini*.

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

## Origin and repositories

hCycles is an independent project by Devanshu Tak. It started from Christopher Hosken's
[hdCycles](https://projects.blender.org/cjhosken/hdCycles) and [hcycles](https://projects.blender.org/cjhosken/hcycles), and
is released separately with Christopher's agreement. For support and bug reports, use
[this GitHub repository](https://github.com/devanshutak25/hcycles), not those projects.

- This repository holds the Houdini plugin (`houdini`) and the manual (`doc`).
- The `cycles` submodule is a fork of Cycles ([hcycles-cycles](https://github.com/devanshutak25/hcycles-cycles),
  branch `hc/hydra`) with the renderer and Hydra changes. It
  follows Blender's Cycles 5.4 (in development): blender/cycles `main` of December 2026 (`21981b16b`)
  and later Cycles fixes of Blender.
- [CHANGELOG.md](CHANGELOG.md) lists the changes of the releases, [HISTORY.md](HISTORY.md) the changes since
  cjhosken/hdCycles, commit by commit.

## License and credits

The Houdini plugin is licensed under the Apache License 2.0, see [LICENSE.md](LICENSE.md).
Copyright 2026 Christopher Hosken, Devanshu Tak and contributors.

Cycles is licensed under the Apache License 2.0, see [cycles/LICENSE](cycles/LICENSE). Cycles is developed by the Blender
Foundation and contributors ([cycles/AUTHORS](cycles/AUTHORS)); the Houdini Hydra integration builds on the work of
[cjhosken/hdCycles](https://projects.blender.org/cjhosken/hdCycles). Houdini is a product of SideFX; this project
is not affiliated with or endorsed by SideFX, the Blender Foundation or NVIDIA.

This software uses NVIDIA OptiX, provided by NVIDIA Corporation. NVIDIA, OptiX and CUDA are trademarks and/or
registered trademarks of NVIDIA Corporation in the U.S. and other countries. Other company and product names may be
trademarks of the respective companies with which they are associated.

[houdini/blender/cycles_blend_export.py](houdini/blender/cycles_blend_export.py), the script that Import Blender File runs
inside your own Blender, is licensed under the GNU General Public License, version 3 or later
([houdini/blender/LICENSE.txt](houdini/blender/LICENSE.txt)). The plugin's other code is under the Apache License 2.0.

The Convert to Cycles Material tool (`houdini/python3.13libs/cycles_convert`) is based on the material conversion of
[Cycles for Houdini](https://github.com/karlisstigis/Cycles-for-Houdini) by Karlis Stigis, Apache License 2.0.

The viewport studio light HDRIs in `houdini/studiolights/world` are Blender's studio lights, CC0 by
Greg Zaal for [Poly Haven](https://polyhaven.com) (see their `license.txt`).

The images in `gallery` are not covered by the Apache License. Some contain third-party assets, under the licenses named
below each image. The original authors do not endorse this project. "Modified" means new cameras, lights and materials, and:

- **Jungle Ruins** (`jungle_temple.jpg`): changed plant growth, unseen parts removed.
- **Sponza 2022** (`sponza.jpg`, `explosion.jpg`): explosion scaled and its heat grid smoothed, debris and sparks added. Intel's
  packages also state "Limited commercial use for marketing and print purposes."
- **The Open Chess Set** (`chess_macro.jpg`): pieces rearranged, subdivision added, the kings' crosses replaced.
