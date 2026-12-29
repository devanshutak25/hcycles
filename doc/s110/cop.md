# COP textures in Classic and Solaris IPR

Use an absolute reference such as `op:/img/comp1/OUT` in a material image filename or an environment map. Classic cooks the first Copernicus image output or saves a single legacy COP2 frame. Use a dedicated output node for other layers. Relative references and named output selectors are unsupported.

In the **Cycles IPR** panel, select **Solaris IPR (LOP)** and press **Refresh**
after changing an external COP. The panel bakes `op:` references into its
private preview at the current playhead frame. A shared texture cooks once
per snapshot. The source LOP and its USD files keep their original paths.
This covers asset inputs and string `file` or `filename` inputs on shaders,
node graphs, materials, dome and rectangle lights. Legacy COP2 requires a
whole frame. Use Copernicus for subframes.

This preview conversion does not run in the Solaris viewport renderer or
standalone husk. For a portable Solaris scene, bake the textures to disk
and author the resulting file paths in USD.

The material plan resolves filenames before XML serialization or USD authoring. Pass the snapshot frame to `materials._assigned(source, frame)` or `materials.shader(path, name, frame)` when the playhead differs. The default uses the current Houdini frame. Environment exporters call `cop_textures.resolve(filename, frame)` on the Houdini thread. A failed cook raises `ValueError` with the source and frame so callers can report the fallback. The resolver does not subscribe to node changes. The panel must request a new snapshot after edits.

Each snapshot cooks again, including at the same frame. Copernicus reuses the EXR when the exported float pixels, dimensions and channel count match. Legacy COP2 compares the encoded files, so metadata changes can produce a new path. Changed images get new paths so existing readers keep their original pixels. By default the private cache survives stage replacement and synchronous husk launches until interpreter shutdown. Disk usage grows with unique images during the session.

For a background job, wrap snapshot creation in `with cop_textures.job_directory(job_dir):` to put assets under the job's own directory. The context only selects the destination. The job must keep that directory until husk or the standalone process finishes, then remove it. Use this mode for any process that can outlive Houdini. A copied USD file alone is not self-contained.

## What the host test covers

The [snapshot test](../../test/s111/classic/cop_snapshots.py) checks a constant
HDR RGBA Copernicus layer through Classic environment XML, Classic USD and
a Solaris sublayer reading the baked asset. It verifies repeat reads, edits
on the same frame, retention of the earlier image and a missing-node warning.
It also compares all four corners of an asymmetric HDR image including alpha
after a Copernicus round trip. A cooked Solaris sublayer with direct `op:`
inputs verifies animated COP2 frames 1, 2 and 1 again, source-stage isolation
and shared image reuse between a material shader and a dome.

The [rendered UV test](../../test/s112/cop/render_uv.py) checks a four-color HDR chart on an emissive quad after the COP and source LOP are removed. It validates all 256 sampled interior pixels in the CPU render.

## Further checks

Check the rendered UV orientation on a dome, then edit a corner without changing frame. Compare IPR with a husk render started before the edit. Repeat with a scalar mask. Disconnect the output and check the warning and fallback. The fake fixtures cover path handling and snapshot ownership only.
