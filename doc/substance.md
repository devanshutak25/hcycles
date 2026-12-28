# Substance archives

Cycles uses an external Adobe sbsrender executable to evaluate published
Substance graphs. Set SBSRENDER_PATH to the executable before starting Houdini
if it is outside PATH and the standard Adobe directories. The executable and
sample archives are separate installations. A compatible 7-Zip or tar lets the
reader recover published defaults and slider ranges from embedded metadata.

## In Houdini

1. In an OBJ network, press Tab and choose **Cycles Substance Material**.
2. Select a trusted .sbsar archive and choose a graph if prompted. An OBJ
   null holds the controls and remembers the selected graph.
3. Set the cache directory and a power-of-two resolution. Review the exposed
   inputs before rendering, particularly if the archive has stripped metadata.
4. Choose a material network such as /mat and press **Create MaterialX and
   Cycles Copies**. Each click creates two editable builders using cached
   textures. Changing a control takes effect on the next build.

Save the HIP file before using the default $HIP cache. Keep generated textures
accessible to your render machines. Undo removes scene edits and leaves the
disk cache in place. Fixed-resolution archives can ignore the chosen size.

## In Python

```python
import hou
from cycles_substance import convert, cache, copernicus, runtime

source = hou.text.expandString("$HIP/oak.sbsar")
folder = hou.text.expandString("$HIP/texture-cache")
graph = runtime.inspect_graph(source)
materials = convert(source, folder, graph=graph["id"], resolution=1024,
                    parent=hou.node("/mat"))
maps = cache.generate(source, folder, graph=graph["id"], resolution=1024)
network = hou.node("/img").createNode("copnet")
nodes = copernicus.create(network, maps, name="Oak")
```

Use `preset=` for a published preset and `parameters=` for a dictionary of
published values. Use `copernicus.refresh(network, maps, name="Oak")` after
regenerating textures. The cache key includes the archive contents, graph,
parameters, resolution and render options. Pre-rendered maps can be supplied
directly using `cycles_substance.from_maps({"baseColor": "/path/oak.png"})`.

## Batch conversion

```text
hython -m cycles_convert oak.sbsar oak.usda --cache-dir ./texture-cache
python -m cycles_convert oak.sbsar oak.mtlx --cache-dir ./texture-cache
```

Archive analysis also needs a renderer and can populate the cache. The
generated materials reference images. Editing the original procedural graph
requires its authoring application. Only supported numeric controls and image
inputs can be forwarded to the runtime. The OBJ controls omit unsupported
inputs. Test individual archives before submitting a sequence.
