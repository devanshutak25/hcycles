# SPDX-License-Identifier: Apache-2.0
"""Cook Classic op: image references on the Houdini thread before export."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
import hashlib
from pathlib import Path
import tempfile


_job = ContextVar("cycles_cop_job", default=None)


@lru_cache(maxsize=1)
def _session():
    # Hydra transfers layer contents to a persistent stage. A snapshot's
    # Python lifetime is therefore too short to own the delegate's files.
    return tempfile.TemporaryDirectory(prefix="cycles-cop-", ignore_cleanup_errors=True)


@contextmanager
def job_directory(directory):
    """Keep detached render assets with the job, even after Houdini exits."""
    token = _job.set(Path(directory).resolve() / "cop")
    try:
        yield
    finally:
        _job.reset(token)


def _write_layer(hou, layer, filename):
    import numpy as np
    import OpenImageIO as oiio

    width, height = layer.bufferResolution()
    channels = layer.channelCount()
    if layer.isMetadataOnly() or min(width, height) < 1 or channels not in (1, 2, 3, 4):
        raise ValueError("Expected a nonempty image layer")
    raw = layer.allBufferElements(hou.imageLayerStorageType.Float32, channels)
    # COP buffer coordinates start at the bottom left. EXR scanlines start at the top.
    pixels = np.frombuffer(raw, dtype=np.float32).reshape(height, width, channels)[::-1]
    if channels == 1:
        pixels = np.repeat(pixels, 3, axis=2)
    elif channels == 2:
        pixels = np.dstack((pixels, np.zeros((height, width), dtype=np.float32)))
    spec = oiio.ImageSpec(width, height, pixels.shape[2], oiio.FLOAT)
    writer = oiio.ImageOutput.create(filename)
    if not writer or not writer.open(filename, spec):
        raise OSError(writer.geterror() if writer else oiio.geterror())
    try:
        if not writer.write_image(np.ascontiguousarray(pixels)):
            raise OSError(writer.geterror())
    finally:
        closed = writer.close()
    if not closed:
        raise OSError(writer.geterror())


def _cook(hou, node, frame, filename):
    if isinstance(node, hou.Cop2Node):
        node.saveImage(filename, (frame, frame))
    elif isinstance(node, hou.CopNode):
        image = node.layerAtFrame(frame)
        if image is None:
            raise ValueError("No image on the first output")
        with image:
            if image.isConstant():
                with image.freeze() as dense:
                    dense.expandConstant()
                    _write_layer(hou, dense, filename)
            else:
                _write_layer(hou, image, filename)
    else:
        raise ValueError("Expected a COP or COP2 image node")


def resolve(path, frame):
    """Return an immutable file for this cook, or pass through ordinary paths."""
    if not path.startswith("op:"):
        return path
    import hou

    try:
        source = path[3:]
        if not source.startswith("/"):
            raise ValueError("Use an absolute COP path")
        node = hou.node(source)
        if node is None:
            raise ValueError("Node does not exist")
        directory = _job.get() or Path(_session().name)
        directory.mkdir(parents=True, exist_ok=True)
        # Re-cook even on the same frame. Publish only completed files, with
        # stable names for unchanged pixels and fresh names after edits.
        with tempfile.TemporaryDirectory(dir=directory) as scratch:
            image = Path(scratch) / "texture.exr"
            _cook(hou, node, frame, image.as_posix())
            if not image.stat().st_size:
                raise ValueError("Empty COP image")
            with image.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            target = directory / (digest + ".exr")
            if not target.exists():
                image.rename(target)
            return target.as_posix()
    except (hou.Error, OSError, ImportError, ValueError, RuntimeError, TypeError) as exc:
        raise ValueError(f"Cannot resolve {path} at frame {frame}: {exc}") from exc
