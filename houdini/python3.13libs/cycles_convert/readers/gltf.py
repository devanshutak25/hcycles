# SPDX-License-Identifier: Apache-2.0
"""Read one glTF 2 material without loading geometry or fetching network resources."""

import base64
import json
from math import isfinite
import os
from pathlib import Path
import shutil
import struct
import tempfile
from urllib.parse import unquote, unquote_to_bytes, urlsplit

from ..graph import Graph, Link, Node
from ..translate import translate


def _object(value, field):
    if not isinstance(value, dict):
        raise ValueError(f"Expected a glTF object for {field}")
    return value


def _document(path):
    data = path.read_bytes()
    binary = None
    if data[:4] == b"glTF":
        if len(data) < 20 or struct.unpack_from("<II", data, 4) != (2, len(data)):
            raise ValueError("Invalid GLB version or length")
        pos = 12
        payload = None
        while pos < len(data):
            if pos + 8 > len(data):
                raise ValueError("Truncated GLB chunk header")
            size, tag = struct.unpack_from("<I4s", data, pos)
            start = pos + 8
            pos = start + size
            if size % 4 or pos > len(data):
                raise ValueError("Invalid GLB chunk size")
            if tag == b"JSON" and start == 20:
                payload = data[start:pos]
            elif payload is None or tag == b"JSON":
                raise ValueError("Expected one leading GLB JSON chunk")
            elif tag == b"BIN\0":
                if binary is not None:
                    raise ValueError("Duplicate BIN chunk")
                binary = memoryview(data)[start:pos]
        data = payload
    doc = _object(json.loads(data), "document")
    if _object(doc.get("asset"), "asset").get("version") != "2.0":
        raise ValueError("Expected glTF 2.0")
    return doc, binary


def _uint(n):
    if type(n) is not int or n < 0:
        raise ValueError(f"Expected nonnegative integer, got {n!r}")
    return n


def _item(doc, key, index):
    items = doc.get(key, [])
    if not isinstance(items, list):
        raise ValueError(f"Expected a glTF array for {key}")
    if _uint(index) >= len(items):
        raise ValueError(f"Invalid {key} index {index}")
    return _object(items[index], f"{key}[{index}]")


def _local(root, uri):
    parts = urlsplit(uri)
    name = unquote(parts.path, errors="strict")
    if (parts.scheme or parts.netloc or parts.query or parts.fragment or not name
            or name.startswith("/") or ":" in name or "\\" in name or "\0" in name):
        raise ValueError("Expected a local relative glTF URI")
    if os.name == "nt":
        reserved = getattr(os.path, "isreserved", lambda part: Path(part).is_reserved())
        if any(reserved(part) for part in Path(name).parts):
            raise ValueError("Reserved Windows path")
    path = (root / name).resolve()
    if not path.is_relative_to(root) or path == root:
        raise ValueError("Unsafe glTF URI")
    return path


def _data(uri):
    header, sep, encoded = uri[5:].partition(",")
    if not sep:
        raise ValueError("Malformed data URI")
    data = unquote_to_bytes(encoded)
    if header.lower().endswith(";base64"):
        data = base64.b64decode(data, validate=True)
    return header.split(";")[0].lower(), data


_SUFFIX = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp",
           "image/ktx2": ".ktx2", "image/avif": ".avif"}


class _Images:
    def __init__(self, doc, root, binary, extract_dir):
        self.doc, self.root, self.binary = doc, root, binary
        self.parent = Path(extract_dir).resolve() if extract_dir is not None else None
        self.directory = None
        self.files = {}
        self.buffers = {}

    def view(self, index):
        view = _item(self.doc, "bufferViews", index)
        number = view["buffer"]
        buf = _item(self.doc, "buffers", number)
        length = _uint(buf["byteLength"])
        start = _uint(view.get("byteOffset", 0))
        end = start + _uint(view["byteLength"])
        if end > length or end == start:
            raise ValueError("Image view outside declared buffer")
        if number not in self.buffers:
            uri = buf.get("uri")
            if uri is None:
                if number != 0 or self.binary is None or len(self.binary) > length + 3:
                    raise ValueError("Invalid GLB buffer")
                data = self.binary
            elif uri.startswith("data:"):
                data = _data(uri)[1]
            else:
                data = _local(self.root, uri).read_bytes()
            if len(data) < length:
                raise ValueError("Truncated image buffer")
            self.buffers[number] = memoryview(data)
        return self.buffers[number][start:end]

    def file(self, index):
        image = _item(self.doc, "images", index)
        if index in self.files:
            return self.files[index]
        mime = image.get("mimeType")
        if "bufferView" in image:
            if "uri" in image:
                raise ValueError("Ambiguous image source")
            data = self.view(image["bufferView"])
        elif image["uri"].startswith("data:"):
            declared, data = _data(image["uri"])
            mime = mime or declared
        else:
            return str(_local(self.root, image["uri"]))
        if mime not in _SUFFIX or not data:
            raise ValueError(f"Invalid embedded image or unsupported MIME type {mime!r}")
        if self.directory is None:
            if self.parent is not None:
                self.parent.mkdir(parents=True, exist_ok=True)
            self.directory = Path(tempfile.mkdtemp(prefix="gltf-", dir=self.parent)).resolve()
        path = self.directory / f"image-{index}{_SUFFIX[mime]}"
        with path.open("xb") as stream:
            stream.write(data)
        self.files[index] = str(path)
        return str(path)


# Extension, parameter stem, Standard Surface socket, default, texture channel.
_FIELDS = (
    ("clearcoat", "clearcoat", "coat", 0., "r"),
    ("clearcoat", "clearcoatRoughness", "coat_roughness", 0., "g"),
    ("transmission", "transmission", "transmission", 0., "r"),
    ("specular", "specular", "specular", 1., "alpha"),
    ("specular", "specularColor", "specular_color", (1.,)*3, "out"),
    ("sheen", "sheenColor", "sheen_color", (0.,)*3, "out"),
    ("sheen", "sheenRoughness", "sheen_roughness", 0., "alpha"),
)
_OPS = {"material": "standard_surface", "texture": "image", "texcoord": "texcoord",
        "multiply": "multiply", "normalmap": "normalmap", "combine3": "combine3", "mix": "mix"}
_OPS = {"gltf:" + k: v for k, v in _OPS.items()}


def matches(op):
    return op in _OPS


def convert(raw):
    def mapper(key, node, inputs, out):
        if matches(node.op):
            return Node(_OPS[node.op], inputs, node.kind)
    return translate(raw, mapper)


def _material(doc, index, images):
    mat = _item(doc, "materials", index)
    pbr = _object(mat.get("pbrMetallicRoughness", {}), "pbrMetallicRoughness")
    ext = _object(mat.get("extensions", {}), "material extensions")
    graph = Graph(mat.get("name") or f"Material_{index}", meta={
        "materialIndex": index, "doubleSided": mat.get("doubleSided", False),
        "alphaMode": mat.get("alphaMode", "OPAQUE"), "extensions": ext})
    textures = {}

    def note(message, category="unsupported"):
        graph.note(category, "material", message)

    def texture(info, color=False, channel="out"):
        if info is None:
            return None
        if "index" not in _object(info, "texture info"):
            raise ValueError("Missing glTF texture index")
        number = info["index"]
        tex = _item(doc, "textures", number)
        transform = info.get("extensions", {}).get("KHR_texture_transform", {})
        uv = _uint(transform.get("texCoord", info.get("texCoord", 0)))
        if transform.keys() - {"texCoord"}:
            note("KHR_texture_transform offset, scale and rotation are not applied.")
        identity = (number, color, uv)
        if identity not in textures:
            source = tex.get("source")
            if source is None:
                for name in ("EXT_texture_webp", "KHR_texture_basisu", "EXT_texture_avif"):
                    if name in tex.get("extensions", {}):
                        source = tex["extensions"][name]["source"]
                        note(f"{name} requires target image decoder support.", "info")
                        break
            if source is None:
                raise ValueError(f"Missing glTF image source for texture {number}")
            filename = images.file(source)
            sampler = _item(doc, "samplers", tex["sampler"]) if "sampler" in tex else {}
            wrap = {10497: "periodic", 33071: "clamp", 33648: "mirror"}
            key = f"uv_{uv}"
            if key not in graph.nodes:
                graph.add(key, "gltf:texcoord", {"index": uv}, "vector")
            textures[identity] = graph.add(f"texture_{len(textures)}", "gltf:texture",
                {"file": filename, "texcoord": Link(key)}, meta={
                    "colorspace": "sRGB" if color else "raw",
                    "wrap_u": wrap[sampler.get("wrapS", 10497)],
                    "wrap_v": wrap[sampler.get("wrapT", 10497)]})
        return Link(textures[identity].node, channel)

    def scaled(key, factor, tex):
        if tex is None:
            return factor
        if factor in (1, (1.,)*3):
            return tex
        return graph.add(key, "gltf:multiply", {"in1": tex, "in2": factor},
                         "color" if isinstance(factor, tuple) else "float")

    rgba = pbr.get("baseColorFactor", [1., 1., 1., 1.])
    if not isinstance(rgba, list) or len(rgba) != 4:
        raise ValueError("Expected four glTF baseColorFactor components")
    base = texture(pbr.get("baseColorTexture"), True)
    rgb = scaled("baseColor", tuple(rgba[:3]), base)
    values = {"base": 1., "base_color": rgb}
    mode = graph.meta["alphaMode"]
    if mode in ("MASK", "BLEND"):
        alpha = scaled("alpha", rgba[3], Link(base.node, "alpha") if base else None)
        if mode == "MASK":
            cutoff = mat.get("alphaCutoff", .5)
            graph.meta["alphaCutoff"] = cutoff
            if isinstance(alpha, Link):
                note("Textured MASK uses continuous opacity.", "approximated")
            else:
                alpha = float(alpha >= cutoff)
        values["opacity"] = (graph.add("opacity", "gltf:combine3",
            dict.fromkeys(("in1", "in2", "in3"), alpha)) if isinstance(alpha, Link) else (alpha,)*3)
    elif mode != "OPAQUE":
        raise ValueError("Invalid glTF alphaMode")

    def extension(name):
        return ext.get("KHR_materials_" + name, {})

    known = {"ior", "dispersion", "emissive_strength", "unlit"} | {row[0] for row in _FIELDS}
    for name in ext.keys() - {"KHR_materials_" + k for k in known}:
        note(f"Unmapped material extension {name}")
    if "KHR_materials_unlit" in ext:
        values.update(base=0., specular=0., emission=1., emission_color=rgb)
        note("Unlit uses emission and may illuminate other objects.", "approximated")
    else:
        packed = pbr.get("metallicRoughnessTexture")
        values.update(
            metalness=scaled("metallic", pbr.get("metallicFactor", 1.), texture(packed, channel="b")),
            specular_roughness=scaled("roughness", pbr.get("roughnessFactor", 1.), texture(packed, channel="g")),
            specular_IOR=extension("ior").get("ior", 1.5),
            emission=extension("emissive_strength").get("emissiveStrength", 1.),
            emission_color=scaled("emissive", tuple(mat.get("emissiveFactor", [0.]*3)),
                                  texture(mat.get("emissiveTexture"), True)))
        for group, stem, socket, default, channel in _FIELDS:
            if "KHR_materials_" + group in ext:
                params = extension(group)
                factor = params.get(stem + "Factor", default)
                color = isinstance(default, tuple)
                values[socket] = scaled(stem, tuple(factor) if color else factor,
                    texture(params.get(stem + "Texture"), color, channel))
        dispersion = extension("dispersion").get("dispersion", 0.)
        if type(dispersion) not in (int, float) or not isfinite(dispersion) or dispersion < 0:
            raise ValueError("Invalid KHR_materials_dispersion dispersion")
        if dispersion:
            # glTF stores 20 / Abbe. Standard Surface expects the Abbe number.
            values["transmission_dispersion"] = 20. / dispersion
        if "sheen_color" in values:
            values["sheen"] = 1.
        for socket, info in (("normal", mat.get("normalTexture")),
                             ("coat_normal", extension("clearcoat").get("clearcoatNormalTexture"))):
            if info is not None:
                values[socket] = graph.add(socket, "gltf:normalmap",
                    {"in": texture(info), "scale": info.get("scale", 1.)}, "vector")
        ao = mat.get("occlusionTexture")
        if ao is not None:
            amount = texture(ao, channel="r")
            if ao.get("strength", 1.) != 1:
                amount = graph.add("strength", "gltf:mix",
                    {"bg": 1., "fg": amount, "mix": ao["strength"]}, "float")
            values["base_color"] = graph.add("occlusion", "gltf:multiply", {"in1": rgb, "in2": amount})
            note("Occlusion multiplies base color including direct lighting.", "approximated")
    graph.outputs["surface"] = graph.add("material", "gltf:material", values, "surface")
    if images and images.directory:
        graph.meta["extractionDirectory"] = str(images.directory)
        note(f"Embedded glTF images extracted to {images.directory}", "info")
    return graph.validate()


def load(path, index=0, extract_dir=None):
    """Return a raw graph. Caller owns any graph.meta['extractionDirectory']."""
    path = Path(path).resolve()
    doc, binary = _document(path)
    images = _Images(doc, path.parent, binary, extract_dir)
    try:
        return _material(doc, index, images)
    except Exception as exc:
        if images.directory is not None:
            shutil.rmtree(images.directory, ignore_errors=True)
        if isinstance(exc, KeyError):
            raise ValueError(f"Missing or invalid glTF field or enum {exc}") from exc
        if isinstance(exc, (AttributeError, TypeError, IndexError, OverflowError)):
            raise ValueError(f"Malformed glTF material {index}: {exc}") from exc
        raise


def sample():
    return _material({"materials": [{"name": "Copper", "pbrMetallicRoughness": {
        "baseColorFactor": [.9, .4, .2, 1.], "roughnessFactor": .3}}]}, 0, None)
