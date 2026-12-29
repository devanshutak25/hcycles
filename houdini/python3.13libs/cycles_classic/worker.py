# SPDX-License-Identifier: Apache-2.0
"""File-based IPC with the Cycles standalone renderer, independent of Houdini."""

import os
from pathlib import Path
import subprocess
import tempfile


class RenderCancelled(RuntimeError):
    """The caller cancelled a render before publication."""


def _check_cancel(cancel):
    if cancel is not None and cancel():
        raise RenderCancelled("HCycles render cancelled")


def _writer_failed(log):
    """Look for complete diagnostics without holding a render log in memory."""
    markers = (b"Failed to create image file", b"Failed to read render pass pixels",
               b"Failed to write image file")
    # session_print separates records with CR and pads short messages with spaces.
    log.seek(0)
    prefix = b""
    limit = max(map(len, markers))
    while True:
        chunk = log.read(65536)
        lines = (prefix + chunk.replace(b"\r", b"\n")).split(b"\n")
        prefix = lines.pop()
        if any(line.rstrip(b" \t") in markers for line in lines):
            return True
        if not chunk:
            return prefix.rstrip(b" \t") in markers
        if len(prefix) > limit:
            if prefix.rstrip(b" \t") in markers:
                return True
            prefix = prefix[:limit + 1]


def _tail(log):
    log.seek(max(0, log.seek(0, os.SEEK_END) - 8192))
    return log.read().decode("utf-8", errors="replace").replace("\r", "\n").strip()


def _failure_reason(status, image, writer_failed=False):
    if status:
        return f"exit code {status} (0x{status & 0xffffffff:08X})"
    if writer_failed:
        return "image writer failed"
    if image.is_symlink():
        return "unexpected symbolic link in place of image"
    if not image.is_file() or not image.stat().st_size:
        return "missing or empty image"
    return None


def _run(command, stdout, stderr, cancel, *, husk=False):
    try:
        process = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError as exc:
        renderer = "Classic Hydra husk" if husk else "HCycles standalone"
        setting = "HFS" if husk else "HCYCLES_STANDALONE"
        raise RuntimeError(
            f"Cannot start {renderer} {command[0]!r}. "
            f"Check {setting} and renderer dependencies. {exc}"
        ) from exc

    try:
        while process.poll() is None:
            _check_cancel(cancel)
            try:
                process.wait(timeout=0.1 if cancel is not None else None)
            except subprocess.TimeoutExpired:
                continue
    finally:
        # Also reap the child if a callback raises or the caller interrupts us.
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
    return process.returncode


def render(xml, output, **options):
    """Render complete Cycles XML and return the absolute published image path.

    Use absolute asset paths in the XML. The scene lives in a private directory.
    The optional cancel callback runs on the calling thread.
    """
    cancel = options.get("cancel")
    _check_cancel(cancel)
    executable = options.get("executable") or os.environ.get("HCYCLES_STANDALONE")
    if not executable:
        raise RuntimeError("Set HCYCLES_STANDALONE or pass executable= with the renderer path")
    target = Path(output).absolute()
    if not target.suffix or target.suffix == ".":
        raise ValueError(f"Output requires an image extension: {target}")
    if not isinstance(xml, str) or not xml.strip():
        raise ValueError("Expected non-empty Cycles XML")

    command = [os.fspath(executable), "--background", "--quiet",
               "--device", str(options.get("device") or "CPU").upper()]
    for key in ("samples", "width", "height", "threads"):
        value = options.get(key)
        if value is None:
            continue
        minimum = 0 if key == "threads" else 1
        value = str(value)
        if not value.isascii() or not value.isdecimal() or not minimum <= int(value) <= 2147483647:
            raise ValueError(f"Invalid {key}: {value!r}")
        command.extend(["--" + key, str(int(value))])

    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".hcycles-") as directory:
        scene = Path(directory) / "scene.xml"
        staged = Path(directory) / ("image" + target.suffix)
        scene.write_text(xml, encoding="utf-8", newline="")
        command.extend(["--output", str(staged), str(scene)])
        _check_cancel(cancel)
        # Keep stderr visible even when the child flushes a large stdout on exit.
        with (scene.with_suffix(".out").open("w+b") as stdout,
              scene.with_suffix(".err").open("w+b") as stderr):
            status = _run(command, stdout, stderr, cancel)
            writer_failed = _writer_failed(stdout) or _writer_failed(stderr)
            tail = f"{_tail(stdout)}\n{_tail(stderr)}".strip()

        _check_cancel(cancel)
        reason = _failure_reason(status, staged, writer_failed)
        if reason:
            raise RuntimeError(f"HCycles {executable} rendering {target}: {reason}\n{tail}".rstrip())

        _check_cancel(cancel)
        os.replace(staged, target)
    return str(target)
