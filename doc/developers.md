# Developer guide

This page is for people who build hCycles for Houdini from source or change it. It summarizes the
build, explains how the source is organized, how the Houdini user interface is generated, and how
to add a render setting or a shader node. The full build instructions are in
[BUILDING.md](https://github.com/devanshutak25/hcycles-cycles/blob/hc/hydra/BUILDING.md), section *Hydra Render Delegate for Houdini*.

## Building

### Requirements (Windows)

- Visual Studio 2022 (or its Build Tools), CMake and Ninja, Git with Git LFS, Python 3.
- Houdini 22.0.429. The plugin must be built against Houdini's own USD libraries (`HOUDINI_ROOT`).
- For NVIDIA GPU rendering: the CUDA Toolkit (12.x) and the OptiX SDK headers (8.0 or newer).
- A Houdini license for the install step (see below).

### Configure, build and install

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

`make.bat update` downloads Blender's precompiled libraries into `cycles/lib/`. Where Houdini ships a
library (OpenImageIO, OpenColorIO, OpenVDB, OpenImageDenoise, TBB, USD, MaterialX, Python), the
build uses Houdini's copy instead, so that the plugin does not load a second version into
Houdini's process. A full clean build takes about ten to twenty minutes, most of it compiling the CUDA and
OptiX kernels.

### Embree

The precompiled Embree depends on the SYCL runtime, which clashes with other plugins that ship
their own (for example Arnold) and stops Cycles from loading. Build Embree 4 as a static library
without SYCL (`EMBREE_STATIC_LIB=ON`, `EMBREE_SYCL_SUPPORT=OFF`) and pass it with
`EMBREE_ROOT_DIR`. Never ship `embree4.dll` or `sycl8.dll` with the plugin.

### OSL

OSL is off for Houdini builds unless an OSL built against Houdini's OpenImageIO is given: the
precompiled OSL links Blender's OpenImageIO, which cannot be mixed with Houdini's. Build OSL 1.15
as static libraries with `BUILD_SHARED_LIBS=OFF`, `OSL_USE_OPTIX=ON` and `USE_LLVM_BITCODE=ON`,
against Houdini's OpenImageIO and Imath, then configure with `WITH_CYCLES_OSL=ON`, `OSL_ROOT_DIR`,
`OpenImageIO_DIR` and `Imath_DIR`. Two small changes to OSL are needed for Houdini's OpenImageIO
2.5; [BUILDING.md](https://github.com/devanshutak25/hcycles-cycles/blob/hc/hydra/BUILDING.md) lists them. `oslc` is installed with the plugin for the
Cycles Script node.

### Optional features

| Option | Purpose |
|---|---|
| `WITH_CYCLES_DEVICE_ONEAPI=ON`, `WITH_CYCLES_ONEAPI_BINARIES=OFF`, `CYCLES_ONEAPI_SYCL_TARGETS=spir64` | Intel GPUs. Uses the DPC++ compiler and Level Zero of Blender's precompiled libraries (`dpcpp`, `level-zero`); without `ocloc` (not in those libraries) only the SPIR-V kernel is built, which the Intel driver compiles on the first render. The plugin then needs `sycl8.dll`, so such a build is shipped only as the separate oneAPI zip, never in the standard one |
| `WITH_CYCLES_PATH_GUIDING`, `openpgl_DIR` | Path guiding. The precompiled OpenPGL is static and fails to link next to a static Embree; either turn path guiding off or build OpenPGL as a shared library against Houdini's TBB. On by default; CPU renders only. Guided Russian roulette also needs OpenPGL built with `OPENPGL_EF_RADIANCE_CACHES=ON` and `OPENPGL_EF_IMAGE_SPACE_GUIDING_BUFFER=ON` (links Houdini's OpenImageDenoise); `hdCycles.dll` and `openpgl.dll` must then come from the same build |<!--dlss-->
| `WITH_CYCLES_DLSS=ON`, `DLSS_SDK_ROOT` | DLSS Ray Reconstruction denoiser (off by default); see [Building with DLSS](#building-with-dlss) |<!--/dlss-->

<!--dlss-->
### Building with DLSS

The hCycles release zips are built without DLSS (`WITH_CYCLES_DLSS=OFF`, the default), so they have
no DLSS denoiser, and no DLSS in the user interface or in the installed manual. The DLSS code is part of
the source, and a build of your own can turn it on with your own copy of the NVIDIA DLSS SDK:

1. Get the NVIDIA DLSS SDK 310.9.1 (<https://github.com/NVIDIA/DLSS>). Only its `include` folder is
   needed to build.
2. Add these options to the configure command above (CUDA must be on, `WITH_CYCLES_DEVICE_CUDA=ON`):

   ```
   -DWITH_CYCLES_DLSS=ON ^
   -DDLSS_SDK_ROOT="<path to DLSS SDK>"
   ```

   `DLSS_SDK_ROOT` can also be an environment variable. `FindDLSS.cmake` looks for the headers in
   `<DLSS_SDK_ROOT>/include`; if they are not found, the build goes on without DLSS. Check the
   configure log, or `WITH_CYCLES_DLSS:BOOL=ON` in `CMakeCache.txt` and the **DLSS** item of the
   Denoiser menu after the install.
3. Build and install as usual. Nothing of the SDK is linked into or copied to the install: the
   plugin loads the DLSS Ray Reconstruction runtime from the NVIDIA driver when DLSS is picked.

At render time DLSS needs an NVIDIA RTX GPU and a driver of version 620 or newer, which brings the
DLSS Ray Reconstruction runtime. With an older driver, put `nvngx_dlssd.dll` of the SDK (from its
`lib\Windows_x86_64\rel` folder) in the root of the install, the `hdCycles` folder that holds `lib`,
`shader` and `doc`: hCycles asks NVIDIA's NGX to look for it there. Without either, DLSS falls back
to another denoiser with a warning (see [rendering.md](rendering.md#denoising)).

The DLSS SDK is NVIDIA's, under NVIDIA's licence. Getting it, accepting its licence and following it
when you share a build with DLSS (attribution, NVIDIA's trademark rules, shipping `nvngx_dlssd.dll`,
any notice NVIDIA asks for) is the responsibility of whoever makes that build. The hcycles
repositories and release zips contain no DLSS SDK file and no NGX DLL.
<!--/dlss-->

### The install step needs Houdini

`cmake --install` runs Houdini's `hython` to generate the shader nodes, the render settings UI,
the Cycles Render Settings LOP and the Cycles Script node (see
[Generated user interface](#generated-user-interface)). This needs a Houdini license, and the
generators report failures only as CMake warnings: check the install log for
`shader2hda.py failed`, `rendersettings2ds.py failed` and similar lines. The install also fails
while Houdini (or `husk`/`hython`) has `hdCycles.dll` loaded.

### Using a build

The install folder contains `houdini/packages/cycles.json` with the absolute install path filled
in. Copy it to your Houdini packages folder, or for a quick test start Houdini with
`PXR_PLUGINPATH_NAME=<install folder>/houdini/dso/usd_plugins` (this loads only the render
delegate, without the HDAs and UI). If you move the install folder, edit the path in
`cycles.json`.

Install layout:

```
<install folder>/
  lib/                          CUDA cubins and OptiX PTX kernels (*.zst)
  source/                       kernel sources
  shader/                       OSL headers and compiled shaders of the Cycles nodes
  shader_defaults.json          Blender defaults of the shader nodes (written by shader2hda.py)
  license/
  houdini/                      = $CYCLES_ROOT, added to HOUDINI_PATH
    bin/                        runtime DLLs and oslc
    dso/usd/hdCycles.dll        the render delegate
    dso/usd_plugins/            plugInfo.json files (resource path = the install folder)
    otls/                       generated HDAs
    soho/parameters/            generated HdCyclesPlugin_*.ds render settings tabs
    husdplugins/                Cycles shader translator
    toolbar/cycles.shelf        Tab tools (material builder, setups, light material)
    packages/cycles.json        Houdini package file
    UsdRenderers.json           renderer registration
```

## Source architecture

The Cycles fork (the `cycles` submodule, Blender's standalone Cycles repository plus the hcycles
patches) holds the Hydra render delegate in `src/hydra`. The Houdini plugin files are in this
repository's `houdini` folder, which the delegate's build adds.

### `src/hydra`: the render delegate

| File | Role |
|---|---|
| `plugin.cpp` | `HdRendererPlugin` entry point; registers the scene index plugins that run for the renderer "Cycles" (implicit shapes, light linking, re-sync) |
| `render_delegate.cpp` | `HdCyclesDelegate`: supported prim types, render settings (`SetRenderSetting`, `GetRenderSetting`; `ApplyGroups` gives the session what changed in `ResolvedSettings`), device selection, session settings, AOV descriptors, Cryptomatte metadata in the render stats, the Reload Textures command |
| `resolved_settings.cpp` | `ResolveRenderSettings()`: all render settings as plain values (`ResolvedSettings`) from the map of authored ones: precedence, viewport variants, clamps. Its initial values are the defaults. No scene, session or lock |
| `karma_settings.cpp` | Karma's render settings and image filters as Cycles settings: the table `GetKarmaFallbacks()` and `ParseKarmaImageFilters()` |
| `render_products.cpp` | `ParseDelegateRenderProducts()`: the checkpoint and deep products that husk leaves to the delegate |
| `session.cpp` | `HdCyclesSession` (the Hydra render param around `ccl::Session`): AOV bindings to Cycles passes, light path expression and Karma AOV mapping, Cryptomatte, light groups, primvar AOVs, motion times, background and transparency, light linking sets. `AovSource` (`GetAovSource`) is the one record of where the pixels of an AOV come from, `AddPass()` the one way to add a pass |
| `render_pass.cpp` | Drives rendering: camera, resolution, crop window, pixel aspect, render tags, convergence |
| `render_buffer.cpp`, `output_driver.cpp`, `display_driver.cpp` | AOV buffers; writing Cycles passes into them; the OpenGL display driver for the viewport |
| `int_pixel.h`, `deep_samples.h` | Arithmetic without USD, with unit tests: integers from averaged floats and Karma's IDs; the deep samples of a pixel (`deep_output.cpp` writes them) |
| `render_settings.cpp` | Render settings Bprim: primvar AOVs and the motion pass from the render settings prim, synced before materials and geometry |
| `camera.cpp` | USD camera to Cycles camera: projection, depth of field, shutter, motion |
| `geometry.inl`, `mesh.cpp`, `curves.cpp`, `pointcloud.cpp`, `volume.cpp`, `instancer.cpp` | Rprims: transforms and motion, primvars as attributes, instancing and instance primvars. `_positionTimes` holds the motion times of the positions for everything that must follow them |
| `object_settings.cpp` | `HdCyclesObjectSettings`: the `cycles:object:*` and `karma:object:*` settings of a prim and its instances. One table (`Rows()`) and one rule: a Cycles setting beats a Karma one, then the closer one wins. `ApplyObjectSettings()` writes them to the Cycles objects |
| `mesh_attributes.h` | Computed mesh attributes, with unit tests: normals with cusps for each motion step, normals against the winding, pointiness, random per island |
| `field.cpp`, `houdini_volume.cpp` | Volume fields: OpenVDB files, and (Houdini builds only) SOP volumes and native Houdini volumes through Houdini's libraries |
| `implicit_mesh.cpp` | Scene index that meshes implicit USD shapes, with normals and texture coordinates |
| `light.cpp` | USD lights, Karma-matching intensities, per-light settings (`inputs:cycles:light:*`). `cylinder_light.cpp` and `mesh_light.cpp` do the same for cylinder and geometry lights; what all of them share (radiance, ray visibility, light group) is in `util.h` |
| `light_filter.cpp` | `HdCyclesLightFilters`: the light filters of one light, for every kind of light. `Sync()`, then `ApplyColor()`, then `BuildNodes()` |
| `material.cpp` | Builds Cycles shader graphs from Hydra material networks: Cycles nodes, UsdPreviewSurface, OSL script and source asset nodes, AOV Output pass-through, material settings (`config:cycles:*`), shader defaults. `FinishGraph()` does the last steps of every graph: texture files, ID and primvar AOVs, fake caustics, decals, outlines |
| `decal.cpp` | Decals: reads them from cameras with `cycles:decal:*` primvars, and puts projection, image and mix nodes in front of the BSDF inputs of every surface graph. Moving a decal edits the finished graphs |
| `material_users.cpp` | `HdCyclesMaterialUsers`: which prim uses which material, and which prims sync again when a material comes, goes, or gains or loses its Cycles network |
| `materialx.cpp` | MaterialX translation (built when USD provides `hdMtlx`) |
| `resync_scene_index.cpp` | Pass-through scene index that lets the delegate re-sync prims it marks dirty, so motion, primvar AOV and material changes apply without a restart; also syncs lights again when one of their light filters changes, and volumes when one of their fields changes |
| `si_observer.cpp` | Hydra 2.0 scene index observer (on by default, `HD_CYCLES_SCENE_INDEX_OBSERVER=0` turns it off): renames the material, light, field and instancer prim types at the end of the chain so the render index skips them, then creates and syncs those prims and the geometry itself; geometry keeps a handle rprim in the render index (picking, render tags); instancer edits reach the prims they instance through the observer's own instancer dependencies (`instancers`, ROADMAP 44 option B) |
| `node_util.cpp`, `util.cpp` | Value conversion between USD and Cycles sockets; scene index and primvar helpers |
| `file_reader.cpp` | Loads a USD file into a Cycles session for the standalone `cycles` executable, at the stage's start frame, through the render settings camera like husk (else the first camera) |

### `houdini`: the Houdini integration

| File | Role |
|---|---|
| `CMakeLists.txt` | Installs the package file, `UsdRenderers.json`, icons, shelf and shader translator; builds `shaders_node_dump`; runs the generators with `hython` at install time |
| `UsdRenderers.json` | Registers `HdCyclesPlugin` as "Cycles": menu priority, render purpose, OpenGL depth style, default `husk` output and the settings that restart the delegate |
| `packages/cycles.json.in` | Package file template |
| `toolbar/cycles.shelf` | Tab tools: USD Cycles Material Builder (with its Settings tab), Cycles (Setup), Cycles Bake (Setup), Cycles Light Material |
| `husdplugins/shadertranslators/cycles.py` | Shader translator for render mask `cycles`: bakes ramp parameters into Cycles' 256-entry tables, writes degree parameters in radians |
| `src/shaders.cpp` | `shaders_node_dump`: writes the Cycles shader node registry to `shader_nodes.json` and the Integrator, Film and Background sockets to `render_settings.json` |
| `src/shader2hda.py` | One VOP HDA per shader node, with Blender's layout; writes `shader_defaults.json` |
| `src/blender_node_layouts.py`, `blender_node_layouts.json` | Run inside Blender to dump how Blender draws each shader node (labels, order, panels, menus, defaults, ranges, hide rules); the JSON is the committed result |
| `src/blender_layout.py` | Maps Blender's layouts onto the Cycles nodes (aliases, variants, Tab menus, ramps, angles, Raycast attributes); plain Python, testable without Houdini |
| `src/rendersettings2ds.py` | `LAYOUT`, `GEOMETRY_LAYOUT`, `LIGHT_LAYOUT` and `CAMERA_LAYOUT`; writes the `HdCyclesPlugin_Global/Viewport/Geometry/Light/Camera.ds` dialog scripts |
| `src/cyclesrendersettings2hda.py` | Builds the Cycles Render Settings LOP from the same layout, plus the AOV, bake, deep output and checkpointing parameters |
| `python3.13libs/cycles_rendervars.py` | What that LOP writes when it cooks: the AOV tables, render vars, light groups, split products, checkpoint and deep products. Its Python Script LOPs only call it; `write_light_groups()` and `light_tags()` need just a stage |
| `python3.13libs/cycles_lightmix.py` | Bake Light Mix, and `LightGroups`, the only copy of the delegate's light group rule in Python |
| `src/script2hda.py`, `src/script_node.py` | The Cycles Script node and its Load Shader logic |
| `src/node_help.py` | F1 help (wiki markup in each HDA's Help section) for the generated nodes, and the generated shader node reference `doc/nodes.md`; plain Python except `templates_wiki` |

## Generated user interface

Nothing in Houdini's UI for Cycles is drawn by hand; it is generated at install time so that the
UI defaults always equal what the delegate uses for unauthored values (Houdini only writes values
that differ from the default):

1. The build runs `shaders_node_dump`, which iterates Cycles' node type registry and writes
   `shader_nodes.json` and `render_settings.json` (socket names, types, defaults, menus)
   into the build folder.
2. `shader2hda.py` builds one HDA per user-facing shader node (`convert_*` and the output node are
   skipped) into `houdini/otls`, laid out with `blender_node_layouts.json`, and writes
   `shader_defaults.json`, the Blender defaults that differ from Cycles' socket defaults. The
   delegate loads this file from its resource folder and applies it to every Cycles node it
   creates.
3. `rendersettings2ds.py` writes the render settings tabs to `houdini/soho/parameters`. Houdini
   loads `<plugin name>_Global.ds` (Render Settings LOP tab), `_Viewport.ds` (display options),
   `_Geometry.ds` (Render Geometry Settings LOP), `_Light.ds` (Light LOP) and `_Camera.ds` (Camera
   LOP) for each render delegate. Each `cycles:...` parameter name is encoded with
   `hou.text.encodeParm`, and the Global, Geometry, Light and Camera tabs get Edit Properties style
   `_control` parameters.
4. `cyclesrendersettings2hda.py` builds the Cycles Render Settings LOP: a subnet of a Render Product,
   Render Var, Python Script (pass render vars), Render Settings LOP (every Cycles parameter set and
   referencing the top-level parameter), scripts for split products, checkpoint and deep output, and
   a Configure Layer LOP that sets the default render settings prim. The scripts call
   `cycles_rendervars.py`, so the node needs the installed package to cook, and an edit of the module
   needs no new HDA. It checks the authored prims of a test node.
5. `script2hda.py` builds the Cycles Script node.
6. Every generator stores a help page in its HDAs' Help section with `node_help.py`: shader nodes
   from their laid out sockets, the LOPs and the Script node from their parameter templates. A
   failure only logs `No help for ...` and keeps the HDA. Each page links to its manual chapter
   online (`node_help.MANUAL_URL`, with GitHub anchors into `nodes.md`). Types made by the Script
   node's Load Shader get their page from `script_node.help_page()`, which runs inside the HDA and
   keeps its own copy of `MANUAL_URL`: change both together.

## Adding a render setting

**A socket of Cycles' Integrator, Film or Background node** needs no C++ change: the delegate
forwards every `cycles:integrator:<socket>`, `cycles:film:<socket>` and
`cycles:background:<socket>` setting to that socket. Add an `S(name, label, help, ...)` entry to
the right panel of `LAYOUT` in `rendersettings2ds.py`:

- the type, default and menu come from `render_settings.json`, so do not copy them;
- `range=(min, max, min_strict, max_strict)` sets the slider range;
- `viewport=True` also puts it in the viewport display options;
- `hidewhen`/`disablewhen` take Houdini conditions with `cycles:...` names, which the writer
  encodes;
- better menu labels go into `MENU_ITEMS`.

The Cycles Render Settings LOP and all `.ds` files pick the new entry up on the next install.

**A setting that is not a socket** (a session or scene parameter, or a setting the delegate maps
itself):

1. Add its token to `HD_CYCLES_RENDER_SETTINGS_TOKENS` in `render_delegate.h`.
2. Add a member with its default to `ResolvedSettings` (`resolved_settings.h`), read it in
   `ResolveRenderSettings`, and apply it in `HdCyclesDelegate::ApplyGroups` when it differs. A removed
   setting then goes back to the default by itself. When a Karma setting stands in for it, add a row to
   `GetKarmaFallbacks` (`karma_settings.cpp`).
3. If it can only be applied when the session is created, read it in `GetSessionParams` or
   `GetSceneParams`, add it to `IsSessionSetting`, and add it to `restartrendersettings` in
   `UsdRenderers.json` so Houdini restarts the delegate when it changes.
4. Describe its type and default in `SESSION_SETTINGS` of `rendersettings2ds.py`, and add it to
   `LAYOUT`.

**Per-object settings** are in `GEOMETRY_SETTINGS` and `GEOMETRY_LAYOUT`. In the delegate, add one row to
`HdCyclesObjectSettings::Rows()` (`object_settings.cpp`): the Cycles name, the Karma name it falls back to with
its conversion, and the object socket or ray type it sets. It then works on prims, instanceable prims, point
instancers and per point. Settings of the shared geometry (subdivision, volume, curve shape, motion steps) are
read by the geometry itself and cannot differ per instance.

**Per-light settings** are in `LIGHT_SETTINGS` and `LIGHT_LAYOUT`, and are read in `light.cpp`; cylinder and geometry
lights read theirs in `cylinder_light.cpp` and `mesh_light.cpp`.

## Adding a shader node

New Cycles shader nodes appear automatically: `shaders_node_dump` finds every registered shader
node type, and `shader2hda.py` makes an HDA for it. To give it Blender's layout:

1. Update `blender_node_layouts.json` by running `src/blender_node_layouts.py` inside the matching
   Blender version, with the Blender source of the same commit for the socket ranges (see the
   script and [BUILDING.md](https://github.com/devanshutak25/hcycles-cycles/blob/hc/hydra/BUILDING.md)).
2. If the Cycles node does not match a Blender node one to one, add it to the tables in
   `blender_layout.py`: `ALIASES` (socket names), `VARIANT_MENUS` (Tab menu of nodes split by data
   type), `RAMPS` and `ANGLE_SOCKETS` (ramp and degree parameters), `LEADING_SOCKETS`,
   `INTERNAL_SOCKETS`.
3. If the node needs special handling in the delegate (outputs that depend on parameters, like
   the Raycast node, or a pass-through like AOV Output), add it to `material.cpp`.
4. Regenerate the shader node reference from the build's `shader_nodes.json`:
   `python houdini/src/node_help.py --json <build>/cycles/src/hydra/houdini/shader_nodes.json
   --layouts houdini/blender_node_layouts.json --markdown doc/nodes.md`.

Parameter names must stay the Cycles socket names: the delegate matches sockets by identifier or
UI name, ignoring case, spaces, underscores and dots, and existing scenes rely on the names.

## Testing

Every change is verified by rendering. The regression suites are kept outside the repository (they
contain machine-specific paths and reference renders); they follow these patterns:

- **husk renders of small USD scenes** checked numerically: each shader node on OptiX and the CPU
  with two seeds (noise, deviation and bias between devices), USD lights against Karma within 1%,
  render settings, AOVs and Cryptomatte IDs, motion blur, primvars, instancing, volumes,
  MaterialX and UsdPreviewSurface against Karma, crop windows, texture cache, light linking.
- **Interactive updates** with `husk` frame ranges: a multi-frame `husk` render runs in one
  delegate, like a viewport session, so a change between frames must give the same image as a
  fresh render of that frame.
- **hython tests** of the generated UI: HDA layouts and Tab menus, the parameters the LOPs author,
  ramps and angles, old hip files.
- **GUI tests** that start Houdini with private preferences and capture viewport flipbooks (never
  screen grabs), comparing Cycles with Karma, and a stress suite that compares the live viewport
  with a freshly restarted renderer after scripted edits.
- `check_install.py` in the shareable package is the minimal end-to-end test of an install.

When debugging a `husk` problem, render the same scene with Karma first to rule out a broken test
scene.
