# Troubleshooting

Start with the install check: it tells you whether the package loads, which device renders and
whether materials come out right.

```python
exec(open(hou.text.expandString("$CYCLES_ROOT/../test/check_install.py")).read())
```

(run it in **Windows > Python Shell**; see [install.md](install.md#checking-the-install) for the
command-line version). To see what Cycles is doing, start Houdini or `husk` with the environment
variable `CYCLES_LOGGING=1` (and `CYCLES_LOGGING_LEVEL=debug` for more detail); warnings from the
delegate are printed to the console either way. Material translation warnings are also counted in
the viewport's render stats and the EXR metadata (`cyclesWarningCount`, `cyclesWarnings`,
see [rendering.md](rendering.md#render-stats)).

## Common problems

### Cycles is not in the renderer menu

- Houdini was open while you installed: restart it.
- `cycles.json` is not in a folder Houdini reads packages from, or the `hdCycles` folder is not next
  to it, or it was renamed. `check_install.py` reports "package loaded (CYCLES_ROOT)" as failed.
- The Houdini version is not 22.0. The plugin is built against the USD libraries of 22.0.429 and does
  not load in Houdini 21 or 22.5.
- Another plugin's libraries clash with Cycles. The shareable build avoids the known case (the SYCL
  runtime shipped with Arnold); if you built from source, see [developers.md](developers.md).

### The Cycles Render Settings LOP says that the Cycles package is not loaded

The node calls Python code of the plugin when it cooks. The error comes up when the hip file or an
`.hda` file brings the node to a Houdini without the plugin, or with an older version of it. Install
the current version ([install.md](install.md)) and restart Houdini.

### The viewport stays black, or the render does not start

- **First render:** the first GPU render after installing or a driver update loads the GPU kernels,
  and the first OptiX render with Open Shading Language compiles all OSL shaders. Wait a little
  (with OSL, possibly minutes).
- **First Outlines on OptiX:** the first time Outlines (or the Ambient Occlusion, Bevel or Raycast
  shader nodes) render on OptiX after installing hCycles or a new NVIDIA driver, Cycles compiles
  an extra kernel once: the viewport waits about 2-3 minutes before it draws (the render stats
  say "Loading render kernels"). Later sessions load it from the OptiX cache in a fraction of a
  second. To compile these kernels before you open Houdini, run once (it takes about 5-10 minutes):

  ```
  "C:\Program Files\Side Effects Software\Houdini 22.0.429\bin\hython.exe" "%USERPROFILE%\Documents\houdini22.0\packages\hdCycles\test\warm_optix_kernels.py"
  ```

  It renders four tiny scenes with Outlines on: plain, with curves, with points, with both. Run it
  again after a driver update. It does not cover OSL shading or motion blur.
- **Another Cycles package:** an older hCycles build can be loaded instead of this one, with its
  own bugs. Remove other Cycles packages (see [install.md](install.md#other-cycles-packages)) and
  run `check_install.py`: it checks "render delegate from this package" and "no other Cycles
  UsdRenderers.json".
- **Dome light and Display Environment Maps:** with a dome light, Houdini draws the dome's texture
  behind the Cycles image, and where the render is transparent you see only the texture. Turn off
  *Display Environment Maps* in the viewport's display options to check.
- **Exposure:** check Film > Exposure in the render settings and the exposure of your lights.
- **No GPU:** if the GPU is not supported (or the driver is too old), Cycles renders on the CPU,
  which is slower but not black. Check the device with `CYCLES_LOGGING=1`.

### Orbiting pivots around the camera

The viewport tumbles around the camera instead of the object under the cursor. This happens with
older Cycles packages, whose registration describes the depth differently. Remove other Cycles
packages; this build's registration fixes it.

### The render uses the CPU instead of the GPU

- Device is set to CPU in the render settings or display options, or `CYCLES_DEVICE=CPU` is set in
  your environment or `houdini.env`.
- The GPU is not an NVIDIA RTX 20 series or newer, or the driver is older than 580. Other GPUs
  (GTX 10 series, AMD, Intel) render on the CPU. HIP devices are not enabled, and oneAPI devices
  only in the separate oneAPI zip (experimental, see
  [install.md](install.md#intel-gpus-the-oneapi-zip)); choosing them otherwise falls back to the CPU.
- A device chosen explicitly that is not available also falls back to the CPU.
- **GPU Devices** names no GPU of this machine: all GPUs are used, and husk prints
  `WARNING: No GPU matches cycles:gpu_devices ...`.
- On a farm, turn on **Abort Without GPU** (Performance > Farm) so such jobs fail instead.

### Changing a setting does nothing in the viewport

Some settings are only read when the render session is created (Device, Threads, Open Shading
Language, Curves Shape, Start at Low Resolution, the texture cache settings and Texture Size
Limit). Houdini restarts the viewport render when they change; if a render does not pick up the
new value, restart it from the viewport's renderer menu. In the viewport, **Threads** sets only
the render threads of a CPU device, and 0 leaves two threads free for the Houdini UI.

### The install fails because a file is in use

Windows locks `hdCycles.dll` while any process uses it: Houdini, `husk`, `hython` or a TOPs
render. Close them all before unzipping a new version (or before installing a build from source).

### License errors when running check_install.py

`hython` needs a Houdini license like Houdini itself. If the command-line check fails with a
license error, run the Python Shell version inside Houdini instead.

### Colors look wrong with an ACES / ACEScg OpenColorIO configuration

- **Image textures:** leave the color space on automatic for color textures and use a raw or non-color
  space for data textures. An `.exr` texture or HDRI is read as Linear Rec.709 unless a file rule matches
  its name: name ACEScg files `*ACEScg*.exr`, or set their color space ([Color](rendering.md#color)).
- **Cryptomatte and data passes:** `husk` converts render vars with color types from the OCIO
  `scene_linear` role to the output color space. The Cycles Render Settings LOP authors Cryptomatte,
  Position, Normal, UV, Vector and denoising normal render vars with float types so they are
  written untouched. If you author render vars yourself, use `float`, `float3` or `float4` for data
  passes, not `color3f` or `color4f`.

### Cryptomatte does not work

- Use the Cryptomatte toggles of the Cycles Render Settings LOP. The Cryptomatte render vars of the
  Karma Render Settings LOP do not produce Cryptomatte with Cycles.
- Write EXR files; the metadata and manifest go into the EXR header.
- Three render vars per layer (`CryptoObject00`, `01`, `02`) is normal for the default of 6 levels.

### An AOV is black

- Light path expressions that do not parse (see [aovs.md](aovs.md#light-path-expressions)), that
  can never match (`S` events: specular is `G`, as in Karma) or above the 256 expression limit render black with a
  warning naming the render var and the reason (render stats, Houdini console, `husk` log), as
  do Karma AOVs without a Cycles pass (see [aovs.md](aovs.md#karmas-aovs)).
- A shader AOV is black on materials without an AOV Output node of that name.

### Nothing is motion blurred

- Turn on Motion Blur in the render settings and give the camera an open shutter (Shutter Open
  lower than Shutter Close).
- Motion from LOP parameter expressions exists only at the current frame: cache it with a Motion
  Blur LOP. See [motion-blur.md](motion-blur.md).

### Displacement does nothing

- The material's **Settings > Displacement** is Bump Only by default (USD Cycles Material
  Builder): set it to Displacement Only or Displacement and Bump for true displacement
  (see [materials.md](materials.md#the-settings-tab)).
- True displacement moves only the vertices the mesh has: turn on **Adaptive Subdivision**
  (Render Geometry Settings LOP, Cycles tab, Subdivision), also for polygon meshes.
- The Cycles Displacement node's Scale is 0.01 by default, as in Blender: raise it for heights
  in scene units.
- A height map must be read as raw data: set the Image Texture's color space to Non-Color / raw,
  and a Copernicus **File** COP used through `op:` to Color Space **Raw** (its default linearizes
  an 8-bit image, which changes the heights).

### A texture does not update after I changed the file

Use **Reload Textures** in the viewport's renderer menu, or edit the material. A true displacement
map changed on disk (also UDIM tiles) then displaces the meshes again.

### Building materials is slow in a Material Library with many materials

When a node is created in a Material Library LOP on Auto Update, the whole library is translated again, not only
the edited material. The time grows with the number of nodes in the library, with MaterialX nodes as with Cycles
nodes. In a test with scripts (hython), a new node took about 1 s in a library with 8 materials of 150 nodes each.
What helps:

- Set Houdini to **Manual** update while you build; in scripts, `hou.setUpdateMode(hou.updateMode.Manual)`.
- Use one Material Library LOP per material: 0.12 s per new node in the same test.

### Load Shader fails: "Houdini cannot change the type of nodes"

Houdini 22 cannot change node types (its own *Change Type* included) while its temporary folder has
non-ASCII characters, for example from the Windows user name. Create a folder such as
`C:/houdini_temp`, add `HOUDINI_TEMP_DIR = "C:/houdini_temp"` to `houdini.env` in your Houdini
preferences folder and restart Houdini.

### A husk job fails with "Delegate fatal error (1) detected"

A farm abort applied (Performance > Farm, or Karma's abort settings on a Karma Render Settings
LOP), or the render failed. The line before it, `ERROR: Cycles render aborted: ...`, gives the
reason: the missing texture, that no GPU works, or `render failed:` and the error. See
[render-settings.md](render-settings.md#performance--farm).

### The render keeps restarting without edits

Set the environment variable `HD_CYCLES_DEBUG_RESTART=1` before starting Houdini or husk. Every
restart then writes a `HD_CYCLES_DEBUG_RESTART: reset by ...` line to the Cycles log (husk prints
it): the trigger, and the scene parts that changed, with the changed camera, film, integrator and
background settings and the first changed object, geometry and shader. Include it in a bug report.

### A viewer tool does nothing with Cycles

Set the environment variable `HD_CYCLES_DEBUG_SETTINGS=1` before starting Houdini. Every render
setting Houdini sends then writes a `HD_CYCLES_DEBUG_SETTINGS: <name> (<type>) = <value>` line to
the Cycles log: for example `dataWindowNDC` for the Render Region tool, `viewerMouseClick` for
its click-to-focus and `lighting_mode` for the viewport Lighting buttons. Include them in a bug
report.

### Selection, a light or a material behaves differently than in earlier builds

Materials, lights, geometry and instancers are now Hydra 2.0 prims managed by the delegate's scene
index observer. To check whether a viewport or render problem comes from it, set the environment
variable `HD_CYCLES_SCENE_INDEX_OBSERVER=0` before starting Houdini or husk (the Hydra 1.0 path of
earlier builds; `materials`, `lights`, `geometry` or `instancers` turn on one part at a time), and
mention the result in the bug report.

### A scene set up for Karma renders differently

Cycles reads Karma's common render, object and light settings when the Cycles ones are not
authored (see [render-settings.md](render-settings.md#karma-render-settings)). An authored Cycles
setting wins over the Karma one, also from an older Cycles Render Settings LOP in the network.

### A hython script exits with code 139

End hython scripts normally or with `hou.exit()`. `os._exit()` exits with 139 (a crash in
Houdini's teardown) also in plain Houdini without Cycles.

### husk exits with 0xC0000409 after "Saved Image"

With a thread limit (most often with `-j 1` or `-j 2`), husk may end with 0xC0000409 after it printed
"Saved Image". The image is complete. The fault is in how Houdini and USD end the process. With Cycles
hCycles works around it. With Karma it still happens: leave out `-j`, or set the environment variable
`WORK_SYNCHRONIZE_ASYNC_DESTROY_CALLS=1`.

### Renders differ with another renderer's package installed

A package of another renderer can change Cycles renders in husk and hython. The Redshift 2027 package, for
example, loads Redshift into every husk run: very small values in Cycles EXRs then come out as 0, and its `bin`
folder on PATH ships its own `tbb.dll`<!--dlss--> and NVIDIA DLSS DLLs<!--/dlss-->, which Windows may load instead of the ones Cycles
expects. To check, start Houdini or husk with the variable `HOUDINI_PACKAGE_SKIPLIST` set to the package's
name (for example `HOUDINI_PACKAGE_SKIPLIST=redshift`), and mention the result in a bug report.

## Known issues

These are the open limits of the current version that affect users.

**Lights and world**

- Cylinder lights are mesh lights: shaping (IES, cone), spread and textures do not apply to them.
- Geometry lights: the camera sees them at their full brightness (Karma shows them at 1). With Material Glow Tints Light or Independent, the light's
  Intensity and Color are not applied; curves and points are not light sampled. Instanced lights
  are not motion blurred.
- Dome lights with a Z pole axis (`poleAxis` of DomeLight_1) are not supported.
- The viewport's Work Lights > Properties do not change the Cycles render: the lighting buttons
  only pick the mode ([world.md](world.md#viewport-lighting-buttons-and-studio-lights)).
- At most 64 light linking and 64 shadow linking sets; all points of a point instancer follow the
  point instancer's links (single points cannot be linked on their own).
- Karma Physical Sky, Atmospheric mode: an approximation (sky near and opposite a low sun is
  darker than Karma's), see [world.md](world.md#karma-physical-sky).
- A world volume (a volume shader on the world material) absorbs the sky and distant lights
  completely, as in Blender. For fog lit by a sky or sun, use a fog box: the Fog option of the
  Cycles Sun & Sky LOP, or any closed mesh around the scene with a volume material, like Karma's
  Fog Box. See [world.md](world.md#world-volumes).
- A very wide VDB (2100 voxels in the case seen) can show flat cuts and speckles with the default volume
  method. Turn on **Biased** in the Volumes settings; it renders slower.
- Karma Physical Sky, Atmospheric mode: the color temperature of the sun does not color the sky.
- Shadow Caustics (Cast and Receive Shadow Caustics) of solid glass come out too dark, for example 65 % of the
  light for a glass ball under a rect light. They are black through a Principled BSDF whose Transmission
  Roughness is set.

**Materials and textures**

- UsdPreviewSurface: `occlusion` is not translated; `opacityMode` is ignored; `ior` is ignored in the
  specular workflow; a connected UsdUVTexture scale or bias does not change the alpha output (the
  authored value does); UsdTransform2d uses only authored values (connected inputs are ignored).
- MaterialX: layering from fitted albedos, unfiltered hex tiling; some compositing nodes and
  volume materials are not supported; MtlX Curve Adjust outputs 0, as in Karma. Editing a parameter
  rebuilds the whole shader.
- Copernicus (`op:`) textures follow COP changes in the viewport; husk renders of USD
  files cannot read them.
- Ramps: Houdini's monotone cubic keys approximate Blender's curve handles; Min X and Max X stay
  visible. Animated angles in hip files saved before angles were shown in degrees stay in radians.
  The Raycast node has 4 attribute slots.
- Some shader nodes show their inputs in an unexpected order in the network editor.
- Subsurface scattering needs meshes: points and curves render subsurface materials as diffuse, on
  the CPU and the GPU alike.

**OSL**

- A UV Map node without a UV map name can give 0 with OSL: type the name (`st`).
- On the GPU only OptiX supports OSL, and OSL shaders cannot trace rays there: the Ambient
  Occlusion, Bevel and Raycast nodes, and the Karma AO, Curvature, Rounded Edge and Distance nodes
  of Karma materials, do not work. OSL is a render setting for the whole scene, so this affects
  every material, not only the ones with a Script node. Use SVM (OSL off) for these nodes on the
  GPU. The first OptiX render compiles every OSL shader.
- OptiX allocates 2048 bytes per OSL group by default. If a group exceeds that limit,
  the error identifies the shader, stage and requested byte count. A single oversized group
  can stop the render. Simplify the shader, use SVM or render with OSL on the CPU.
  To try a larger allocation, set `CYCLES_OSL_GROUPDATA_ALLOC` to a positive decimal byte
  count at least as large as the largest request and restart Houdini or husk. Larger values
  can increase memory use and compilation time and remain subject to GPU limits.
- `getattribute()` in a Script node only finds attribute names given as string constants or
  parameter defaults.

**Geometry**

- **Adaptive Subdivision** on a polygon mesh (subdivision scheme `none`) still fills the notches and holes of concave
  faces. Divide such faces into convex ones, or turn the setting off. Without it, and without subdivision, they
  render in their true shape.
- Catmull-Clark on a face with a hole closes the thin gap at the edge that connects the hole with the outline; Karma leaves
  a sliver open.
- A deforming face that is convex at the frame and becomes concave within the shutter keeps its shape of the frame in
  the motion blur.
- Every point instancer keeps its own copy of its prototypes in memory. Merge instancers that share
  prototypes if GPU memory runs out.
- Subdivision meshes without Adaptive Subdivision can need a lot of memory at high resolutions. Turn it on
  for them and raise the Dicing Scale, for example to 2.
- A husk job does not dice a mesh again when only the camera or the mesh's transform moves: a sequence
  keeps the density of its first frame, and farm chunks can differ. Set a **Dicing Camera**, or render one
  frame per husk job.
- Motion samples, subdivision, dicing, volume and curve settings on an instanceable prim are ignored
  without a warning: set them on the geometry inside the asset.
- Matrix, string and int64 primvars are not exported. For per-object settings on instances see
  [objects.md](objects.md).
- Gaussian splats: spherical harmonics are not motion blurred, and degrees above 3 are ignored.
- Render passes: natively instanced geometry ignores the visibility and matte collections.

**Motion blur**

- Point widths do not blur; instancers that change their instance count within the shutter get
  no motion; Karma's Linear Blur style is not supported; zoom blur ignores an animated aperture.
- Transform and deformation samples, velocity blur modes, the shutter curve and zoom blur are
  *untested*.

**AOVs**

- Velocity AOVs render black (see
  [aovs.md](aovs.md#karmas-aovs) for the ones that work).

**Viewport**

- An edit of a material's **Displacement** setting, or of a geometry light's Material Sync Mode, may not
  reach a running render. Restart the render from the viewport's renderer menu.
- Passes the viewport does not display refresh about 0.25 seconds after a change and then once per
  second.
- Under heavy CPU load (for example a large compile running beside Houdini) a LOP edit may not
  reach the viewport render. Change a parameter again, or restart the render from the viewport's
  renderer menu.
- With a dome light, transparent pixels show Houdini's environment map display.<!--dlss-->
- DLSS needs an RTX GPU with driver 620 or newer and a build made with the DLSS SDK (the
  release zips are built without it, see
  [Building with DLSS](developers.md#building-with-dlss)). Viewport Upscale Mode is *untested* in the GUI; with it,
  AOVs other than the color are scaled up from the lower resolution (nearest pixel).<!--/dlss-->
- Houdini 22 draws no mesh wireframes over any Hydra delegate's image, Cycles included: use the
  **Wire Overlay** Tab tool ([rendering.md](rendering.md#wire-overlay)).
- Camera LOPs saved with earlier builds author `cycles:camera:*` attributes: changes to them need
  a render restart. Cameras from this build author `primvars:cycles:camera:*` and update live.

**Other**

- Path guiding works on the CPU only (like in Blender); GPU renders ignore it. With the
  Directional Sampling Type Diffuse Product MIS (Path Guiding > Debug) guided renders come out a
  few percent darker; keep the default, Re-sampled Importance Sampling.
- AMD (HIP) GPUs are not supported yet (planned after 1.0). Intel (oneAPI) GPUs render only with
  the separate oneAPI zip, which is experimental and untested on Intel hardware
  ([install.md](install.md#intel-gpus-the-oneapi-zip)).
- OptiX renders of the same frame can differ in the last bit of a few hundred pixels (the GPU adds
  up samples in a varying order). CPU renders are bit-identical, except where two surfaces lie
  exactly on top of each other: which of them is hit can change from run to run. Move one of them a
  little, or set `HD_CYCLES_BVH_TYPE=static`.
- The Huang hair model gives a slightly different noise pattern on the CPU and the GPU for the same
  seed (the average is the same).
- Run one GPU render at a time: two renders on the same GPU (for example the viewport and a
  `husk` job, or two `husk` jobs) can stall one of them for minutes.
- The Cycles Render Settings LOP still needs some layout polish.
