# SPDX-License-Identifier: Apache-2.0
"""Persistent Substance maps. A manifest atomically selects an immutable generation."""

from contextlib import contextmanager
from copy import deepcopy
import errno
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import time


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _json(value):
    def encode(item):
        if isinstance(item, os.PathLike):
            return os.fspath(item)
        raise TypeError(f"Unsupported Substance cache input: {type(item).__name__}")

    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False, default=encode)


def _key(source, graph, parameters, resolution, options, dependencies=()):
    # The renderer accepts numeric parameters and image paths. Capture both
    # path identity and content so an in-place edit invalidates a cached job.
    # Deduplicate reads within a snapshot only. Rehash after lookup or rendering.
    digests = {source: _digest(source)}

    def digest(path):
        if path not in digests:
            digests[path] = _digest(path)
        return digests[path]

    images = {}
    for name, value in parameters.items():
        if isinstance(value, (str, os.PathLike)):
            path = Path(value).resolve()
            images[name] = (str(path), digest(path) if path.is_file() else None)
    inputs = [3, str(source), digests[source], graph, parameters, images, resolution, options]
    if dependencies:
        files = {path.resolve(strict=True) for path in dependencies}
        inputs.append({str(path): digest(path) for path in files})
    return hashlib.sha256(_json(inputs).encode()).hexdigest()


@contextmanager
def _exclusive(path):
    # Keep the inode stable. The OS releases the lock even if a worker dies.
    with path.open("a+b") as stream:
        if os.name == "nt":
            import msvcrt

            stream.seek(0)
            while True:
                try:
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as exc:
                    if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                        raise
                    time.sleep(0.05)
        else:
            import fcntl

            fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def _texture(folder, filename):
    path = Path(filename).resolve(strict=True)
    if not path.is_relative_to(folder) or not path.is_file() or not path.stat().st_size:
        raise ValueError(f"Invalid Substance output: {filename}")
    return path


def _read(entry):
    try:
        data = json.loads((entry / "maps.json").read_text(encoding="utf-8"))
        folder = (entry / data["folder"]).resolve(strict=True)
        if folder.parent != entry or not folder.name.startswith("textures-"):
            return None
        maps = {}
        for usage, record in data["maps"].items():
            path = _texture(folder, folder / record["file"])
            if not usage or _digest(path) != record["sha256"]:
                return None
            maps[usage] = str(path)
        return maps or None
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return None


def generate(path, cache_dir, graph="", parameters=None, resolution=1024, **options):
    """Track extra files via dependencies and other external state via cache_version."""
    from . import runtime

    source = Path(path).resolve(strict=True)
    dependencies = options.pop("dependencies", ())
    if isinstance(dependencies, (str, os.PathLike)):
        dependencies = (dependencies,)
    dependencies = tuple(Path(file) for file in dependencies)
    parameters = deepcopy(runtime._parameters(parameters, options))
    resolution = deepcopy(resolution)
    reuse = options.pop("reuse_inspection", True)
    version = options.pop("cache_version", None)

    def key():
        return _key(source, graph, parameters, resolution, [version, options], dependencies)

    initial = key()
    entry = Path(cache_dir).resolve() / initial
    entry.mkdir(parents=True, exist_ok=True)
    with _exclusive(entry / "worker.lock"):
        maps = _read(entry)
        if maps:
            if key() != initial:
                raise RuntimeError("Substance inputs changed during cache lookup")
            return maps

        folder = Path(tempfile.mkdtemp(prefix="textures-", dir=entry))
        pending = entry / "maps.tmp"
        try:
            outputs = runtime.render_archive(str(source), str(folder), graph,
                                             parameters, resolution, reuse_inspection=reuse, **options)
            if not outputs:
                raise ValueError("Substance renderer returned no textures")
            records = {}
            maps = {}
            for usage, filename in outputs.items():
                if not isinstance(usage, str) or not usage or not Path(filename).is_absolute():
                    raise ValueError("Expected Substance usage and absolute output path")
                texture = _texture(folder, filename)
                maps[usage] = str(texture)
                records[usage] = {"file": texture.relative_to(folder).as_posix(),
                                  "sha256": _digest(texture)}
            if key() != initial:
                raise RuntimeError("Substance inputs changed during rendering")
            pending.write_text(_json({"folder": folder.name, "maps": records}),
                               encoding="utf-8")
            os.replace(pending, entry / "maps.json")
        except BaseException:
            pending.unlink(missing_ok=True)
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return maps
