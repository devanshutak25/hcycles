# Cycles preview tools

Open the Cycles submenu in a Houdini network editor. Tools appear in the network contexts they support.

## Raster Inspector

In SOPs, select a polygon mesh or use the display node. In Solaris, display the LOP to inspect. Orbit with the left button, pan with the right, zoom with the wheel, press F to fit or C to toggle culling. Reopen to take a fresh snapshot.

The separate OpenGL window shows triangle geometry with simple shading. Extraction runs on the main thread and can take time on dense scenes. Unpack packed geometry first. Use the Cycles viewport for final materials, lights, curves and volumes.

## Level Set Surface

Select one SOP containing a signed-distance VDB and enter its grid name, usually surface. The tool creates a polygon conversion branch. Keep the input for further edits. Inspect resolution and topology before rendering. The resulting surface uses normal mesh intersections.

## Water Caustic Map

Choose procedural waves or a periodic height image (raw first channel), then choose a new EXR on a local filesystem that supports hard links. The background bake captures the current time and writes a 256 × 256 map. Existing files are preserved. Use it as a projected light texture for a preview. This directional approximation assumes a fixed receiver and does not track scene geometry or occluders. Disable it when evaluating physical caustics to avoid counting light twice.

## Spectral Swatches

Select a CSV with a header such as nm,fabric,studioLight and wavelengths covering 380–780 nm in ascending order. Choose reflectance (0 to 1) and relative illuminant power. Compare the results under D65 and your light, then copy the report or swatch values. The 5 nm integration can miss narrow peaks.

The reported linear sRGB values include illumination. Convert to your working color space and avoid applying the light color twice. This tool leaves the RGB renderer unchanged.
