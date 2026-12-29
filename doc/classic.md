# Cycles Classic

Work with OBJ and SOP scenes through the Cycles IPR panel and the Classic
output driver in /out. No visible LOP network is needed. The experimental
Hydra path uses an in-memory stage for previews and a temporary USD file
for disk output. Standalone sends an XML snapshot to a separate Cycles
executable and remains the default disk backend.

## Standalone requirements

Use a Houdini package with the Cycles Classic output driver, Python modules and
matching standalone Cycles executable. Set `HCYCLES_STANDALONE` to the absolute
path of that executable before starting Houdini. The executable needs its
runtime libraries on the worker search path. The Solaris render delegate alone
does not supply a standalone executable. On a render farm, provide the same
package and texture paths on every worker.

## First render

1. In `/obj`, create a Geometry object with a polygon Box SOP at the origin.
   Turn on its display and render flags.
2. Create a Principled Shader in `/mat`. Set **Base Color** to red and assign
   the shader to the Geometry object's material parameter.
3. Place a camera at `(0, 0, 5)` with zero rotation and a point light at
   `(1, 1, 3)` with intensity 40. Keep both objects visible.
4. In `/out`, create **Cycles Classic**. Set **Scene Root** to `/obj` and
   **Camera** to your camera path. Choose **CPU**, 8 samples and a small
   resolution such as 320 × 240. Set **Output Image** to a writable path
   such as `$HIP/render/box.$F4.exr`.
5. Render one frame. Expect a red box against a dark background. For animation,
   select a frame range and use a frame token in the output path.

## Interactive preview

Open the **Cycles IPR** Python Panel. Choose a source, then click **Start**.

- **Classic IPR (OBJ)** translates the current /obj snapshot to an anonymous USD
  stage. When the camera field is empty, **Start** looks for a selected OBJ camera
  first, then the first camera in `/obj` by name. You can create the camera after
  opening the panel. No LOP nodes are created. Supported assigned
  shaders are translated automatically for rendering. This leaves the material
  networks and assignments in the HIP untouched.
- **Solaris IPR (LOP)** accepts a LOP path or **Use selected LOP**. With the
  path empty, **Start** uses the selected LOP. Enter a USD
  camera path, or leave it empty to use the render settings camera or first camera. The panel copies
  the composed stage on refresh. Large scenes can take time to flatten.
- **Classic standalone** keeps the XML worker available. Each changed
  snapshot starts a new render and publishes a completed PNG.

The first two modes are experimental. Both keep a Hydra engine between
scene updates, including progressive display and preview overrides. Choose
a device, sample budget and preview size. In Classic IPR select one Classic
ROP and click **Use selected Classic ROP** to follow its camera, root and
resolution. Samples, device and supported Hydra toggles follow the ROP until
overridden locally. Unlink to use an independent camera. Expand **IPR settings** for passes,
denoising, adaptive sampling, light tree and caustics. These overrides affect
only this panel. Exposure adjusts the display. **History → Save Live** captures the
current display input for A/B, wipe or difference comparisons.

Turn off **Live updates** to avoid re-export while editing. **Refresh**
rebuilds the session. Use it after external file changes or when scene
callbacks are unavailable. Camera selection follows authored cameras.
This panel does not replace the native viewport.

## Hydra disk output

On the regenerated Classic ROP, select **Hydra (Experimental)** and choose
an EXR destination. The driver exports an anonymous stage to a temporary
USDC for husk, then replaces the output after a successful render. No LOP
network is created. The standalone backend remains the default.

**Extra AOVs** takes comma-separated names. Beauty is included automatically.
Available names include depth, normal, position, mist, albedo, emission,
environment and shadow_catcher. Combine diffuse, glossy or transmission
with _direct, _indirect or _color. Unsupported names stop the render.
Enable Cryptomatte to request object, material or asset IDs, including
refracted layers. **Light Group per Light** adds separate EXR layers.
Validate EXR metadata and channels before relying on these experimental outputs.

## Classic workflow additions

- [Background Render](s110/background.md) runs a frame range serially on either
  backend. Each frame is captured on the Houdini UI thread before rendering.
  Later edits can affect frames that have not yet been captured.
- [Motion Blur](s110/motion.md) samples the shutter for Hydra disk renders.
  Try three samples for a centered shutter. Changing topology freezes the
  affected deformation. Keep point IDs and prototype ordering consistent.
- [World Shader](s110/world.md) accepts an absolute node path. Leave it blank
  for environment lights. [COP textures](s110/cop.md) accept absolute op: paths.
- **Shader AOVs** requests raw output names, e.g. mask:float, tint:color.
  The material must actually write the named channels. Requesting a render
  variable cannot add an AOV Output node to a material.
- [Instances](s110/instances.md), [curves and ribbons](s110/curves.md) and
  [Gaussian splats](s110/splats.md) describe input attributes and fallbacks.
  Named grids from a File SOP reading a VDB can pass through Null SOPs.
  Edited volumes still need baking.
- [OCIO display](s110/ocio.md) applies to the live beauty frame. Saved
  comparisons use display pixels. The [viewport overlay](s110/viewport.md)
  is separate from the dockable IPR panel and owns its own render session.
- [Spectral paths](s110/spectral.md) are an analytic Python research reference.
  Production Cycles rendering remains RGB.

These additions require a rebuilt package and host validation. Keep existing
outputs until camera framing, transitions, device support and EXR layers are verified.

## Scripted rendering

Run this in Houdini or hython with the scene loaded. Use the actual camera
path in your file.

```python
import hou
import cycles_classic

path = cycles_classic.render(
    hou.node("/obj"), hou.node("/obj/cam1"),
    hou.text.expandString("$HIP/render/box.$F4.exr"),
    frame=hou.frame(), device="CPU", samples=8, width=320, height=240,
)
print(path)
```

## Check the result

- A black frame can mean that the camera misses the object or that the scene
  lacks an enabled light. Check display flags, object visibility and render SOPs.
- A neutral grey object can indicate an unassigned or unsupported shader.
  Check the Houdini console and the material path. See [Converting materials](conversion.md)
  for other shader families.
- Validate complex geometry, animation and device support with a representative
  frame. The standalone XML path has different feature coverage from Solaris.
  Use the [Solaris workflow](quickstart.md) for USD render products and
  delegate-specific settings.

## When a render fails

- **Classic Hydra** launches Houdini’s `husk`. If it cannot start, check that
  `HFS` points to the running Houdini installation and that its `bin` folder
  contains `husk`. The standalone executable setting does not control Hydra.
- **Standalone** uses `HCYCLES_STANDALONE`. Check the executable and its runtime
  libraries on the machine running the job.
- If the process starts but fails, keep the exit code and the last log lines.
  A missing or empty image after a successful process exit is reported separately.
- For an OptiX OSL group data limit error, find the named material in the log.
  Simplify that shader, use CPU OSL, or use SVM if the graph supports it.
  Test a small frame before resuming a sequence.
