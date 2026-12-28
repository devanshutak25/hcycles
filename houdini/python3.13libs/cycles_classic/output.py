# SPDX-License-Identifier: Apache-2.0
"""Classic output naming and post-render assembly of supplied flat EXR passes."""

import json
import os
from pathlib import Path
import re
import tempfile

_FRAME = re.compile(r"\$F(\d+|(?!\w))|\$\{F(\d*)\}|(#+)|%0?(\d*)d")


def output_path(pattern, frame):
    """Expand integer frame tokens and environment variables without loading hou."""
    pattern = os.fsdecode(pattern)
    if not pattern.strip():
        raise ValueError("Empty output path")

    def replace(match):
        width = len(match[3]) if match[3] else int(match[1] or match[2] or match[4] or 0)
        if width > 64:
            raise ValueError("Excessive frame padding")
        return str(int(frame)).zfill(width)

    return os.path.expanduser(os.path.expandvars(_FRAME.sub(replace, pattern)))


def _hash(name):
    """Cryptomatte MurmurHash3 x86_32, seed zero, UTF-8."""
    data = name.encode("utf-8")
    mask = 0xffffffff
    h = 0
    for start in range(0, len(data), 4):
        block = data[start:start + 4]
        k = int.from_bytes(block, "little") * 0xcc9e2d51 & mask
        k = ((k << 15) | (k >> 17)) & mask
        h ^= k * 0x1b873593 & mask
        if len(block) == 4:
            h = ((h << 13) | (h >> 19)) & mask
            h = (h * 5 + 0xe6546b64) & mask
    h ^= len(data)
    h = (h ^ (h >> 16)) * 0x85ebca6b & mask
    h = (h ^ (h >> 13)) * 0xc2b2ae35 & mask
    return f"{h ^ (h >> 16):08x}"


def _metadata(layers, cryptomatte):
    attrs = {}
    ranks = set()
    for base, names in cryptomatte.items():
        if not base or "/" in base or isinstance(names, str):
            raise ValueError("Expected a Cryptomatte base and a collection of names")
        found = {key for key in layers if re.fullmatch(re.escape(base) + r"[0-9]{2}", key)}
        if not found or found != {f"{base}{i:02}" for i in range(len(found))}:
            raise ValueError(f"{base} needs contiguous layers starting with {base}00")
        ranks.update(found)
        manifest = {name: _hash(name) for name in names}
        if isinstance(names, dict) and names != manifest:
            raise ValueError(f"Incorrect manifest hashes for {base}")
        prefix = f"cryptomatte/{_hash(base)[:7]}/"
        if prefix + "name" in attrs:
            raise ValueError("Cryptomatte layer key collision")
        attrs[prefix + "name"] = base
        attrs[prefix + "hash"] = "MurmurHash3_32"
        attrs[prefix + "conversion"] = "uint32_to_float32"
        attrs[prefix + "manifest"] = json.dumps(manifest, sort_keys=True, separators=(",", ":"))
    return attrs, ranks


def _read(oiio, path, rank):
    source = oiio.ImageInput.open(os.fsdecode(path))
    if not source:
        raise OSError(f"Cannot open {path}: {oiio.geterror()}")
    try:
        spec = source.spec()
        if source.format_name() != "openexr" or spec.deep or spec.depth != 1:
            raise ValueError(f"Expected flat EXR: {path}")
        if source.seek_subimage(1, 0) or source.seek_subimage(0, 1):
            raise ValueError(f"Expected single-part, single-resolution EXR: {path}")
        if rank and (tuple(spec.channelnames) != tuple("RGBA") or
                     any(t != oiio.FLOAT for t in (spec.channelformats or [spec.format]))):
            raise ValueError(f"Cryptomatte requires float32 RGBA: {path}")
        pixels = source.read_image(0, 0, 0, spec.nchannels, oiio.FLOAT)
        if pixels is None:
            raise OSError(f"Cannot read {path}: {source.geterror()}")
        return spec, pixels
    finally:
        source.close()


def assemble_exr(output, layers, *, cryptomatte=None):
    """Combine {layer: EXR path} into one float EXR. Use '' for unprefixed beauty.

    cryptomatte maps base names to source names or verified name-to-hex manifests.
    The caller supplies the actual ranked ID/coverage pixels in base00, base01, ...
    """
    import numpy as np
    import OpenImageIO as oiio

    target = Path(output).absolute()
    if target.suffix.lower() != ".exr" or not layers:
        raise ValueError("Expected an EXR destination and at least one layer")
    attrs, ranks = _metadata(layers, cryptomatte or {})
    channels, arrays = [], []
    geometry = ("width", "height", "x", "y", "full_x", "full_y", "full_width", "full_height")
    for layer, path in layers.items():
        src, pixels = _read(oiio, path, layer in ranks)
        window = {key: getattr(src, key) for key in geometry}
        aspect = src.get_float_attribute("PixelAspectRatio", 1.0)
        if not arrays:
            reference = window, aspect
        elif reference != (window, aspect):
            raise ValueError(f"Mismatched image windows or pixel aspect: {path}")
        channels.extend(f"{layer}.{c}" if layer else c for c in src.channelnames)
        arrays.append(pixels)
    if len(set(channels)) != len(channels):
        raise ValueError("Duplicate output channels")
    spec = oiio.ImageSpec(src.width, src.height, len(channels), oiio.FLOAT)
    for key, value in window.items():
        setattr(spec, key, value)
    spec.channelnames = channels
    spec.attribute("PixelAspectRatio", aspect)
    spec.attribute("compression", "zip")
    for key, value in attrs.items():
        spec.attribute(key, value)

    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as directory:
        tmp = os.path.join(directory, "assembled.exr")
        writer = oiio.ImageOutput.create(tmp)
        if not writer or not writer.open(tmp, spec):
            raise OSError(writer.geterror() if writer else oiio.geterror())
        try:
            if not writer.write_image(np.concatenate(arrays, axis=2)):
                raise OSError(writer.geterror())
        finally:
            closed = writer.close()
        if not closed:
            raise OSError(writer.geterror())
        os.replace(tmp, target)
    return str(target)
