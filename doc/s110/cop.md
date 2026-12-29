# Classic COP textures

Use an absolute reference such as `op:/img/comp1/OUT` in a material image filename or an environment map. Classic cooks the first Copernicus image output or saves a single legacy COP2 frame. Use a dedicated output node for other layers. Relative references and named output selectors are unsupported.

The material plan resolves filenames before XML serialization or USD authoring. Pass the snapshot frame to `materials._assigned(source, frame)` or `materials.shader(path, name, frame)` when the playhead differs. The default uses the current Houdini frame. Environment exporters call `cop_textures.resolve(filename, frame)` on the Houdini thread. A failed cook raises `ValueError` with the source and frame so callers can report the fallback. The resolver does not subscribe to node changes. The panel must request a new snapshot after edits.

Each snapshot cooks again, including at the same frame. Copernicus reuses the EXR when the exported float pixels, dimensions and channel count match. Legacy COP2 compares the encoded files, so metadata changes can produce a new path. Changed images get new paths so existing readers keep their original pixels. By default the private cache survives stage replacement and synchronous husk launches until interpreter shutdown. Disk usage grows with unique images during the session.

For a background job, wrap snapshot creation in `with cop_textures.job_directory(job_dir):` to put assets under the job's own directory. The context only selects the destination. The job must keep that directory until husk or the standalone process finishes, then remove it. Use this mode for any process that can outlive Houdini. A copied USD file alone is not self-contained.

## What the host test covers

The [snapshot test](../../test/s111/classic/cop_snapshots.py) checks a constant
HDR RGBA Copernicus layer through Classic environment XML, Classic USD and
a Solaris sublayer reading the baked asset. It verifies repeat reads, edits
on the same frame, retention of the earlier image and a missing-node warning.
For a Solaris scene that must travel, copy the baked files alongside the USD
and update the asset paths. This check does not exercise live `op:` references
inside Solaris.

## Further checks

Use an asymmetric HDR image with colored corners and alpha. Check orientation, numeric range and alpha in the material and dome, edit a corner without changing frame, then advance an animated COP. Compare IPR with a husk render started before the edit. Repeat with a scalar mask and a legacy COP2. Disconnect the output and check the warning and fallback. The fake fixtures cover path handling and snapshot ownership only.
