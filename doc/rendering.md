# Rendering

This page covers final renders with `husk`, ROPs and TOPs, the render devices, image framing,
the denoisers, the texture cache, and tips for speed and viewport responsiveness.

## husk

`husk` is Houdini's command-line USD renderer. Render a USD file with Cycles like this:

```
husk -R Cycles scene.usd
```

`-R Cycles` (or `--renderer HdCyclesPlugin`) picks the Cycles delegate; `husk --list-renderers`
lists it. The usual `husk` options apply, for example:

| Option | Purpose |
|---|---|
| `-o <file>` | Output image, instead of the render product's file name |
| `-f <frame>`, `-n <count>` | First frame and number of frames |
| `-s <prim path>` | Render settings prim to use, instead of the stage's default |

Run `husk --help` for the full list.

**Several frames in one process** (`-n`, or the USD Render ROP's render all frames with a single
process) keep the Cycles scene between frames, like Blender's Persistent Data: each frame syncs
only what changed, and images and shaders stay loaded. Final renders use the dynamic BVH, like the
viewport, which refits moving geometry. Unlike Blender's final renders there is no static BVH by
default: it was not faster to trace on the CPU and took longer to load. `HD_CYCLES_BVH_TYPE=static`
builds it (for measurements): geometry used by one object gets its transform applied, so a frame
that moves it, changes its points or primvars, or instances it again syncs it in full.

Without an `-s` option, `husk` uses the stage's default render settings prim; the Cycles Render
Settings LOP sets itself as the default (see [render-settings.md](render-settings.md)). With no
render settings and no `-o`, the image is written to `cycles.exr`.

Environment variables that help with `husk`:

| Variable | Effect |
|---|---|
| `CYCLES_DEVICE=CPU` (or `OPTIX`, `CUDA`, `AUTO`) | Device to use when the render settings do not set one |
| `CYCLES_LOGGING=1` | Print Cycles' log; the line `Path tracing on: ...` names the device used |
| `CYCLES_LOGGING_LEVEL=debug` | More detailed log |
| `HD_CYCLES_TIMING_MATERIALS=1` | Print the time of each material sync and Cycles' update statistics (time of each scene update per manager: shaders, lights, geometry, ...) |
| `HD_CYCLES_TIMING_LOCK=1` | Print how long the prim syncs and the commit after them waited for the scene lock (held by Cycles' scene update: BVH, lights, images), once per sync, and how many viewport edits were deferred, which prims were sent to sync again and how many of those syncs ran |
| `HD_CYCLES_DEFER_SYNC=1` | Opt-in: in the viewport, edits of existing prims are deferred while Cycles' scene update runs (at most 2 seconds) instead of waiting for it to finish. Unset (or `0`), they wait, as in `husk`: measured, the deferral made the UI wait about 240 ms longer per edit, not shorter |
| `HD_CYCLES_SCENE_INDEX_OBSERVER=0` | Turn off the Hydra 2.0 scene index observer, which is on by default: materials, lights with their volume fields, meshes, curves, points and volumes, and instancers with the lights they instance are then created and synced by Hydra's render index (Hydra 1.0 path) as in earlier builds. The images are the same either way; use it to compare, or if a viewport feature misbehaves only with the observer. `materials`, `lights`, `geometry`, `instancers` (comma separated) turn on only those parts (`instancers` also turns on `lights` and `geometry`; without it, instancers and instanced lights stay render index prims); unset or `1` = all |
| `HD_CYCLES_MTLX_OPENPBR_PRINCIPLED=1` | Translate MaterialX OpenPBR Surface to the Principled BSDF approximation instead of the Cycles OpenPBR BSDF (for comparisons, see [materials.md](materials.md#materialx-and-karma-materials)) |
| `HD_CYCLES_MTLX_METAL_F82=1` | Render the `standard_surface` metal with the Principled BSDF's F82 tint model, as before session 68, instead of the `artistic_ior` conductor of its MaterialX graph (see [materials.md](materials.md#materialx-and-karma-materials)) |
| `HD_CYCLES_MTLX_OPENPBR_12=1` | Experimental: also map the OpenPBR 1.2 inputs `specular_haze`, `specular_haze_spread`, `specular_retroreflectivity` and `emission_weight` (unreleased specification; Houdini 22 ships OpenPBR 1.1.1 and Karma ignores them). Unset, authored ones are ignored with a warning |
| `HD_CYCLES_MTLX_LAYER_EXACT=0` | Turn off the default exact layering: a MaterialX `layer` of a coat over a diffuse or metal BSDF then weights the base by the coat's throughput (as Karma) instead of becoming the Layered BSDF node (light bounces between coat and base) (see [materials.md](materials.md#layered-bsdf-node)) |
| `CYCLES_LIGHT_TREE_REFIT=1` (or `0`) | Refit the light tree in final renders too (`0`: never refit, always rebuild). Unset, only interactive renders refit, see below |
| `CYCLES_LIGHT_TREE_VERIFY=1` | After each light tree refit, build the tree again and compare the energies (for tests; slow) |
| `CYCLES_LIGHT_OBJECT_GEOMETRY_UPDATE=1` | Light-only edits also run the geometry update, as in earlier builds (for comparisons) |
| `CYCLES_OPTIX_BVH_TEMP_PER_BUILD=1` | OptiX allocates the temporary memory of each BVH build on its own instead of reusing it (for comparisons) |
| `HD_CYCLES_DEBUG_WARNINGS=1` | Print warnings meant for developers: a Debug Render Time AOV rendered on the GPU (0 there, Cycles times CPU rendering only) |
| `HD_CYCLES_DEBUG_SKY=1` | Print how each dome light, generic light and Karma sky atmosphere reaches the delegate, and whether it is read as a Karma sky (for Karma Physical Sky bug reports) |

**Threads:** the **Threads** setting (`cycles:threads`, Performance panel) limits the CPU threads
of a `husk` render; 0 uses all cores. In the viewport it sets the render threads of a CPU device;
0 there leaves two threads free for the Houdini UI.

**Render passes:** `husk --pass <name>` renders a USD render pass with its prune, visibility and
matte collections, see [aovs.md](aovs.md#render-passes).

**Farm machines:**

- **GPU Devices** (Device panel) picks the GPUs of a husk job, for example one job per GPU on a
  multi-GPU machine; **Use CPU Too** adds the CPU to a husk render. See
  [render-settings.md](render-settings.md#device).
- **Abort Without GPU** and **Abort on Missing Textures** (Performance > Farm) fail the job with
  exit code 1 instead of rendering on the CPU or with magenta textures. The reason is printed in
  the husk log. See [render-settings.md](render-settings.md#performance--farm).
- Scenes set up for Karma keep its samples, bounce limits, denoiser and aborts, see
  [render-settings.md](render-settings.md#karma-render-settings).

**Checkpoints**: like Karma, a long husk render can save its progress and continue
after the job is stopped. Checkpoints are written only when the stage has a checkpoint render
product. Turn on **Output Checkpoint Files** in the Checkpointing folder of the Cycles Render
Settings LOP (off by default, unlike Karma). It adds a render product of type `cycles:checkpoint`
with:

| Parameter | USD attribute | Default | Description |
|---|---|---|---|
| Checkpoint File | `productName` | `$HIP/render/$HIPNAME.$OS.$F4.checkpoint` | File the render buffers are saved to, always an EXR whatever the extension. Keep the frame in the name, so that two processes never share a file |
| Save Frequency | `saveFrequency` | 60 | Seconds between two saves. 0 or less saves nothing, but an existing file is still resumed |
| Resume From Checkpoint | `resume` | On | When the file exists, was written with exactly the same render settings (the frame included; not husk's command line, USD file name or file time stamp), resolution and passes, and has no more samples than the render, continue from its samples; otherwise the log says "Checkpoint rejected" and the render starts from the first sample |

The file is written to a temporary file first and then renamed, so a job killed while saving keeps
the last good checkpoint. It is deleted when the frame finishes; a cancelled or failed render keeps it.
Rerun husk to resume; a re-exported or moved USD file and other husk arguments resume too. Only the render settings are compared, not the scene:
after editing geometry, materials or lights, delete the old checkpoint file. With a fixed number of samples the resumed image matches an uninterrupted render;
with adaptive sampling it matches within noise. Path guiding training, the render time and the
time limit start again. Only final renders save checkpoints, never the viewport, and renders
that Cycles splits into tiles (large images)<!--dlss--> or that use the denoiser's upscaling<!--/dlss--> render from
the start. The Karma Render Settings LOP's checkpoint product (`karma:checkpoint`, on by default
for the CPU engine) is read the same way, so a Karma scene rendered with Cycles in husk also
writes checkpoint files. Both product types are declared in `UsdRenderers.json`, so husk hands
them to Cycles instead of writing them itself. With several checkpoint products, the first is
used, with a warning. Karma's `ignored_checkpoint` AOV of that product is skipped.

**Large images** are rendered in tiles, like in Blender: Cycles writes finished tiles to temporary
files in the system's temporary folder and assembles the image at the end. Make sure that folder
has space for very large renders.

## USD Render ROP and TOPs

The **USD Render ROP** renders with Cycles when its renderer is set to Cycles. It writes the stage
and runs `husk`, so everything above applies.

In TOPs, Cycles works with:

- **USD Render Scene**, rendering a LOP node,
- **USD Render Files**, rendering USD files,
- **ROP Fetch** pointing at a USD Render ROP.

Work items report their output images like Karma's. Render settings, passes and frame ranges come
from the Cycles Render Settings LOP in the stage.

Avoid running two GPU renders at the same time on one GPU (for example two `husk` processes, or a
`husk` render next to the viewport): one of them can stall for minutes. Limit the TOP scheduler to
one GPU render at a time per GPU.

## Devices

| Device | Needs | Notes |
|---|---|---|
| GPU - OptiX | NVIDIA RTX 20 series or newer, driver 580 or newer | The default (Automatic picks it first). The only GPU device with OSL. The first render after an install or driver update loads the OptiX kernels and starts slower |
| GPU - CUDA | NVIDIA GPU, driver 580 or newer | Picked by Automatic when OptiX is not available. No OSL |
| CPU | Any 64-bit CPU | Used when no supported GPU is found. Supports everything, including OSL and path guiding |
| GPU - HIP, GPU - oneAPI | | Listed in the menu but not enabled in this build: they render on the CPU |

Set the device with **Device** in the Device panel of the render settings, or with the
`CYCLES_DEVICE` environment variable when no device setting is authored (see
[quickstart.md](quickstart.md#5-choose-the-device)). **GPU Devices** chooses among several GPUs,
**Use CPU Too** adds the CPU to husk renders, and **Abort Without GPU** (Performance > Farm) makes a
husk job fail instead of silently falling back to the CPU. The device that rendered is in the render
stats (`cyclesDevice`). The settings are described in
[render-settings.md](render-settings.md#device).

## Framing: resolution, crop and pixel aspect

The resolution, pixel aspect ratio and camera come from the render settings (Camera, Resolution and
Pixel Aspect Ratio on the Cycles Render Settings LOP).

- **Crop windows** (`dataWindowNDC` on the render settings or product) render only the region
  inside the window, framed exactly as in the full image, like Karma.
- **Non-square pixels** (`pixelAspectRatio`) match Karma.
- **Aspect ratio conform policy** (`aspectRatioConformPolicy`: expand aperture, crop aperture,
  adjust aperture width or height, adjust pixel aspect) is applied when the camera's aperture and
  the image have different aspect ratios.
- **Depth of field** comes from the camera's F-Stop and Focus Distance (F-Stop 0 turns it off).
  Perspective and orthographic cameras are supported; panoramic cameras are not.

## Viewport Render Region and click-to-focus

Houdini's **Render Region** tool of the Solaris viewer (the render region button of the viewer's
toolbar) works with Cycles. Drag a rectangle to render only that part of the image: the render is
faster in proportion to its area and framed exactly as the full image. Pan and resize it as with
Karma; **R** clears it. Each new region restarts the render. Pixels outside the region keep what
was rendered there before (turn on the tool's *Show GL Outside Region* to see the scene there).

A **click** inside the image focuses the render on the clicked area: Cycles first renders a box of
half the region's width and height around the click, until it has 16 samples (or the viewport's
Max Samples, if lower), then the whole region again. Cycles renders all pixels at once, so unlike
Karma's buckets the clicked area cannot come first within one render; the box's samples are not
kept. **F** clears the focus.

Both are viewport only (husk renders the crop window of its render settings) and *untested* in
the Houdini viewer: the region assumes Houdini sends it as the `dataWindowNDC` render setting, the
click as the `viewerMouseClick` setting in pixels of the render (y up). Set the environment
variable `HD_CYCLES_DEBUG_SETTINGS=1` to log every render setting Houdini sends.

## Viewport light mix

The viewport can scale light groups at once by remixing the render, then restarts once the edits
settle so the image is clean (**Display Options > Cycles > AOVs > Viewport Light Mix**, the
**Light Mix** toolbar button, or the **Cycles Light Mixer** pane tab with a slider per group), and
**Bake Light Mix** writes the weights onto the lights. See
[aovs.md](aovs.md#viewport-light-mix).

## Wire overlay

Houdini draws no mesh wireframes over a Hydra renderer's image (Karma included). The **Wire
Overlay** Tab tool of the Solaris viewer (Tab > Cycles > Wire Overlay) draws them, like Blender's
Wireframe overlay: a click toggles black wires on every mesh, **Shift**+click toggles orange wires
on the meshes of the selected prims only. Houdini hides wires behind surfaces with the render's
depth; the wires are drawn 0.2 % of their distance closer to the view (they do not move on
screen) so that they show on their own surface, so wires closer than that behind a surface show
through it. The wires follow stage edits, the frame and the selection (checked a few times a second;
large stages rebuild the wires on every edit and frame) and are hidden while the viewer shows a
network other than LOPs. The overlay works with any renderer and is off by default. From Python:
`import cycles_wire_overlay; cycles_wire_overlay.toggle(selected=False)` (also `enable(viewer,
selected, color)` and `disable(viewer)`).

Limits: meshes only (no curves, points or volumes), the mesh's base cage (no subdivision), point
instancers untested, and the overlay is not a display option, so it is not saved with the scene.

## Color

hCycles uses Houdini's OpenColorIO (OCIO) settings: the configuration of the `OCIO` variable, which Houdini sets to
its own unless you set another. It adds no view transform, gamma or exposure of its own. The viewport and MPlay show the
render through the view chosen in Houdini, and `husk` converts the colors it saves as it does for Karma.

- **Working space:** the `scene_linear` role of the configuration, Linear Rec.709 in Houdini's own and ACEScg in many
  studio ones. Light temperatures, the sky, dispersion and thin film are computed for it.
- **Images** on the automatic color space are read as Karma reads them:
  1. A color space set on the node, the texture or the light wins (`raw` for data).
  2. Else the **file rules** of the configuration decide by the file name. In Houdini's configuration `*ACEScg*` is
     ACEScg, `*srgb_texture*` sRGB, `*lin_rec709*` Linear Rec.709, `.exr` Linear Rec.709, and `.png`, `.jpg`, `.tga`
     and `.tif` (float files too) sRGB.
  3. Without a rule for the file (only the Default rule matches), `.exr` and `.hdr` are Linear Rec.709 and `.png`,
     `.jpg`, `.tga`, `.tif` and `.bmp` sRGB. Other formats go by their pixels: float is Linear Rec.709, integer sRGB.
     A half float `.tx` file is linear here, Karma reads it as sRGB.

  The color space a file names in its header is not used where 2 or 3 name one by the file type, as in Karma: name an
  ACEScg render that you use as a texture `*ACEScg*.exr`, or set its color space.
- **Data maps** on automatic: an image that only drives scalars, normals, bump, displacement, texture coordinates or
  mix factors does not use steps 2 and 3. Float files are read as stored in every configuration, 8-bit files are sRGB
  decoded (raw without a configuration). Karma does not look at the use: its UsdUVTexture on `auto` also converts a roughness or normal map, so with
  ACEScg an `.exr` roughness of 0.8 in red reads 0.64 there and 0.8 here. MaterialX images with a float or vector
  signature are never converted, in both.
  - To override it, set the color space: `raw` for 8-bit data maps, or the name of a space to convert a data map.
  - One image that drives a color and a scalar is read as a color for both, like in Karma. Use a second image node with
    `raw` for the scalar.
- **Colors** in parameters are in the working space. A color with `colorSpace` metadata (Houdini writes it on some
  lights) is converted from that space, on materials, lights and light filters. Primvars are not converted.
- **Without a configuration** (`OCIO` empty or a file that does not load) the working space is Linear Rec.709 and images
  follow 3. `colorSpace` metadata on constant colors has no effect then, as in Karma.
- **A changed configuration** in the Houdini session reaches a running viewport at its next redraw: it reads images and
  colors again and restarts the render.

## Denoising

Turn on **Denoise** in the Denoise tab, or with the denoise button on the viewport
toolbar. Denoising is on by default on the Cycles Render Settings LOP and in the viewport, and off
on the Cycles tab of the stock Render Settings LOP.

| Denoiser | Runs on | Notes |
|---|---|---|
| OpenImageDenoise (default) | GPU or CPU | High quality for final renders. **Quality** (High, Balanced, Fast) trades quality for speed. **Use GPU** runs it on the GPU when available |
| OptiX | NVIDIA GPU | Fast, good for the viewport |<!--dlss-->
| DLSS | NVIDIA RTX GPU, driver 620 or newer | DLSS Ray Reconstruction, viewport (final renders with **DLSS in Final Renders**) |<!--/dlss-->

The other denoise settings:

- **Prefilter** (Accurate, Fast, None) filters the albedo and normal guiding passes before they are
  used. Keep Accurate unless the guiding passes are free of noise.
- **Start Sample** is the sample at which the viewport starts denoising.

<!--dlss-->
**DLSS** denoises viewport renders, and final renders only with **DLSS in Final Renders** on (see
[DLSS in final renders](#dlss-in-final-renders)). Other final renders, and viewports on GPUs or
drivers without DLSS, use OpenImageDenoise (final) or the fastest available denoiser (viewport)
instead, and a warning says which one and why. When NVIDIA's NGX runtime fails to initialize (old driver, missing
runtime), the render falls back the same way and DLSS stays off until Houdini restarts.
**Viewport Upscale Mode** (Quality, Balanced, Performance, Ultra Performance) renders the viewport
at a lower resolution and lets DLSS upscale the denoised color; None, the default, denoises at full
resolution (*untested* in the GUI). Final renders have their own **Final Upscale Mode** (see
[DLSS upscaling in final renders](#dlss-upscaling-in-final-renders)). DLSS needs a build
made with the DLSS SDK: the release zips are built without it, so DLSS is only in builds made from
source with the SDK (see [Building with DLSS](developers.md#building-with-dlss)).
<!--/dlss-->

<!--dlss-->
### DLSS in final renders

**DLSS in Final Renders** (shown for the DLSS denoiser, off by default) denoises husk renders (the
USD Render ROP, husk on the command line) with DLSS Ray Reconstruction instead of OpenImageDenoise.
Each frame is path traced with all its samples as usual (pixel filter, no DLSS jitter) and denoised
once at the end, at full resolution (unless **Final Upscale Mode** is set, below). husk keeps one Cycles session
for all frames of a sequence, and DLSS keeps its history from one frame to the next, moved along the
motion vectors (Cycles exports the previous and next frame's positions for them). The first frame,
the first frame after a camera switch, after a skipped frame (frames 1, 2, 5: frame 5)
and after a resolution change start without history. With motion blur (on by default in husk
renders whose camera shutter is open, as in Karma) the motion vectors come from the motion over the
shutter, scaled to one frame, so the history is kept too. Turn on **Animated Seed**, so
the noise changes from frame to frame.

Without a GPU, driver or NGX runtime that supports DLSS Ray Reconstruction, the render uses
OpenImageDenoise and the log says why (`DLSS is not supported by this GPU or driver, denoising with
OpenImageDenoise instead`). Light groups and light passes stay noisy with DLSS, as in the viewport.
Large renders that Cycles splits into tiles keep the history too: the full image is denoised once
after its last tile.

In our tests (16-frame camera orbit, after eight frames of history) DLSS flickered 13 % less than
OpenImageDenoise at 4 samples, with 8 % less error against a converged image. At 16 samples it
flickered 5 % less, with 5 % more error. A single frame, or the first frame of a sequence, is
noticeably worse than OpenImageDenoise, so keep OpenImageDenoise for stills.

### DLSS upscaling in final renders

**Final Upscale Mode** (with **DLSS in Final Renders** on, None by default) path traces each frame of a
husk render at a lower resolution and lets DLSS Ray Reconstruction denoise and upscale it to the full
resolution of the render product: Quality renders at 1/1.5 of the resolution, Balanced at 0.58,
Performance at 1/2, Ultra Performance at 1/3 (2.25, 3, 4 and 9 times fewer pixels, so as many times
more samples in the same time). All samples of a frame go through one sub-pixel offset instead of the
pixel filter (**Final Upscale Filter** Point, the default; Pixel Filter spreads them with the pixel filter
around the offset, softer); the offset moves from frame to frame (a Halton sequence of 8 x factor² frames, taken from
the frame number, so a frame renders the same alone or in a sequence), and DLSS gathers the detail of
the full resolution from the history. The same history rules apply as above: the first frames,
and the frames after a restart of the history, are softer and show the aliasing of the lower resolution. Other AOVs
(depth, IDs, user AOVs, light groups) are rendered at the lower resolution and scaled up (nearest
pixel), and the render is not split into tiles. A scene with a shadow catcher renders at full
resolution (Cycles cannot upscale the shadow catcher passes), still with the moving offset.
<!--/dlss-->

### Temporal denoising

**Temporal** (OptiX only, off by default) aims to reduce the flicker of denoised frame sequences. husk keeps
one Cycles session for all frames of a sequence, and the OptiX denoiser keeps each frame's denoised
image: the next frame is denoised with OptiX's temporal model, from that image moved along the
motion vectors (Cycles renders a hidden motion pass for it). This needs:

- a final render (husk, the USD Render ROP) with the OptiX denoiser on an NVIDIA GPU (a CPU render denoises
  with OpenImageDenoise instead, so the setting does nothing there);
- the frame number (`houdini:frame`, which Houdini and husk set).

Otherwise a warning says why and each frame is denoised on its own. With motion blur the motion
vectors come from the motion over the shutter, scaled to one frame. The first frame of a sequence,
the first frame after a camera switch, after a skipped frame (frames 1, 2, 5: frame 5) and after a
resolution change have no previous frame and get the normal denoiser, and so do frames between whole
frames (1.5). Only the beauty is denoised
temporally; light groups and light passes are denoised per frame. Large renders that Cycles splits
into tiles are denoised per frame. Objects that deform without motion samples or velocities give
no motion vectors and can ghost. The viewport ignores the setting.

The gain is modest: in our tests (8 and 2 samples, animated seed) OptiX's temporal model reduced the
blotchy, low-frequency flicker by 8-15 %, with no change in the pixel-level flicker and a slightly
larger error against a converged image. Compare a few frames with it on and off before using it.

## Texture cache

Cycles can render from tiled, mipmapped `.tx` textures, loading only the tiles and mip levels a
render needs. This saves a lot of memory with large texture sets. The settings are in Performance >
Texture Cache:

| Setting | Effect |
|---|---|
| Texture Cache (on by default) | Use `.tx` files and other tiled, mipmapped images directly. For other images, use the cache file in the Cache Directory, or in a `blender_tx` folder next to the image, when one exists |
| Auto Generate (off by default) | Create missing cache files while rendering |
| Cache Directory | Where cache files are kept: an absolute folder, or a folder relative to each image. Empty uses a `blender_tx` folder next to each image |

**Geometry > Simplify > Texture Size Limit** scales down every texture larger than the chosen size (128 to
8192 pixels), for previews or when GPU memory runs out.

All texture cache settings and the size limit restart the render when changed.

Cache files belong to the OpenColorIO configuration they were made with. Another or an edited configuration makes new
ones; the old files stay on disk until you delete them.

**Changed texture files** are reloaded on the next material edit, or immediately with **Reload
Textures** in the viewport's renderer menu (for example after overwriting a texture from another
application).

## Render stats

The viewport's render stats overlay (and husk's render stats) shows the Cycles version, the
samples done and the total, the estimated remaining time and the device used (the GPU name, or
the device names joined by ` + ` with Use CPU Too). With Sample Subset on, the total is the
subset's sample count. The husk stats (`cyclesSamples`, `cyclesDevice`) were checked; the viewport
overlay is *untested* in the GUI.

**Warnings** (`cyclesWarningCount`) counts the different material and light translation warnings
of the render: MaterialX, Karma (`kma_*`, Karma Material Properties) and UsdPreviewSurface inputs
that are not supported, approximated or ignored, light filter and Karma sky inputs that are
approximated or ignored, and values that could not be converted to a Cycles node input (the
warning names the value type, the input and the node type). `cyclesWarnings` (only when there are
any, not in the overlay) has the count and the first three (each cut to 120 characters in the
middle, the prim's last 2 path elements in parentheses after the message); the console and the
husk output print each warning once, after the full prim path. husk writes both into the EXR
metadata with the other stats. The list is of the materials and lights as they are now: their
warnings are replaced when they are synced again (edited) and removed when they are deleted. At
most 64 messages are kept, the others are only counted. Conversion warnings of render settings
are only printed to the console.

husk also writes the image metadata Karma writes (`husk.metadata` in the plugin's
`UsdRenderers.json`): `worldToCamera` and `worldToNDC` (float and `_d` double matrices of the render
camera, for camera projections and cards in Nuke), `clipNear` and `clipFar`, `frame`,
`FramesPerSecond`, `husk:command`, `husk:usd_file`, `Software` (`Cycles 5.4.0 (husk 22.0.429)`),
`cycles:device` and `cycles:samples`, `renderMemory` and `renderTime`, `HostComputer` (host name and CPU), `Artist` (the user name),
`husk:usd_file_load_time`, `husk:usd_file_stats` and `husk:render_stats` (all render stats as JSON).

**husk report.** Cycles reports the render stats under Karma's names too (`percent_complete`,
`system_time`, `system_memory`, `load_time`, `render_settings`, `resolution`, `hostname`,
`cpu_brand`, `username`, `threads`, `engine` = the Cycles device type, `aov_buffers`), so:

- `husk -V 2` (or higher) prints a report at the end of each frame like Karma's: the frame heading
  with the host, Cycles' samples, device, load and render time, Cycles' peak memory and warnings,
  then the wall clock and CPU times and the process memory (`husk -V 3` also lists the AOV buffers
  and their memory; `-V 9` dumps every stat). The printer is `cycles_stats.py`
  (`husk.verbose_callback` in `UsdRenderers.json`), a subclass of Houdini's `karma_stats.py`.
- `renderstatsreport image.exr` writes the HTML render report of a Cycles image, with the render
  camera (`render_camera`), the time to first pixel (`ttfp`: seconds from the start of the frame,
  scene loading included, until Cycles first hands pixels to husk) and the scene counts of final
  renders: `object_counts` (meshes, subdivision meshes, curves, points, volumes, lights: total
  with instances, unique geometry), `light_types` (rect, disk, point, sphere, distant,
  environment) and `geometry_counts` (triangles after Cycles' tessellation, curves, points).
  Karma-only sections stay empty (ray depths, timings, shader calls); Cycles does not count rays,
  so the ray chart shows zeros. Cryptomatte ranks (`CryptoObject00`, ...) are listed as crypto
  data layers of `CryptoObject`, as Karma's.
- `system_memory` is the process memory (as Karma's); `peakMemory` / `totalMemory` (and the
  `renderMemory` metadata) stay the memory Cycles allocated.

## Performance and responsiveness

**Viewport:**

- Keep **Start at Low Resolution** on (Performance > Viewport): each change first renders at a
  lower resolution when the scene is slow, which keeps tumbling and editing responsive. Set
  **Navigation Resolution** to 1/2, 1/4 or 1/8 to always use that resolution while you navigate.
- The viewport image updates about every 0.2 seconds. Passes that are not displayed refresh about
  0.25 seconds after a change and then once per second.
- Use the OptiX denoiser for a clean viewport image early, with a low **Start Sample**.
- Like Blender, the viewport has its own noise threshold (**Viewport Threshold**, 0.1), so it stops
  sampling sooner than a final render; lower it for a cleaner settled viewport image.
- Editing only the emission of lights or emissive materials (color, strength) refits the light tree
  instead of rebuilding it, so these edits update sooner in scenes with many emitters. Moves,
  geometry and visibility changes still rebuild it.
- Lower **Max Samples** and the bounce limits in the viewport's display options for lookdev, or use
  **Fast GI Approximation**.
- **Pixel Size** (Performance > Viewport) renders the viewport with larger pixels (2x, 4x, 8x),
  for faster feedback in heavy scenes; final renders always use full resolution pixels.

**Final renders:**

- **Noise Threshold** (adaptive sampling, on by default) stops sampling pixels that are clean
  enough; lower the threshold for cleaner images, raise it for speed.
- **Light Tree** (on by default) is the most efficient way to sample many lights.
- Clamp **Indirect Light** (default 10) to reduce fireflies, at the cost of some energy.
- Turn **Filter Glossy** up to reduce caustic noise, or turn off **Reflective** and **Refractive**
  caustics where they are not needed.
- Use the texture cache and Texture Size Limit when memory is tight.

**First renders:** the first GPU render after installing or after a driver update loads the GPU
kernels, and the first OptiX render with Open Shading Language compiles every OSL shader; both can
take a while. Later renders start quickly.
