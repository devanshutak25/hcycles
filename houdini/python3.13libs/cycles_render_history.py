# SPDX-License-Identifier: Apache-2.0
"""Panel-local history of tightly packed, display-encoded RGBA8 previews."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Snapshot:
    version: int
    width: int
    height: int
    rgba: bytes


class RenderHistory:
    """Retain newest captures within both limits. Never reuse a version."""

    def __init__(self, max_entries=8, max_bytes=128 * 1024 * 1024):
        if any(type(n) is not int or n <= 0 for n in (max_entries, max_bytes)):
            raise ValueError("History limits must be positive integers")
        self._limits = max_entries, max_bytes
        self._next = 1
        self.clear()

    def clear(self):
        self._frames = {}
        self._size = 0

    @property
    def versions(self):
        return tuple(self._frames)

    def capture(self, width, height, rgba):
        if any(type(n) is not int or n <= 0 for n in (width, height)):
            raise ValueError("Invalid preview dimensions")
        count, budget = self._limits
        size = width * height * 4
        if size > budget:
            raise ValueError("Preview exceeds history memory limit")
        pixels = memoryview(rgba)
        if pixels.nbytes != size:
            raise ValueError("Expected packed RGBA8 pixels")
        version = self._next
        frame = Snapshot(version, width, height, pixels.tobytes())
        while len(self._frames) >= count or self._size + size > budget:
            self._size -= len(self._frames.pop(next(iter(self._frames))).rgba)
        self._frames[version] = frame
        self._size += size
        self._next += 1
        return version

    def compare(self, mode, a, b, wipe=50):
        """Return (width, height, rgba). Wipe gives the percent occupied by A."""
        if mode not in ("A", "B", "Wipe", "Difference"):
            raise ValueError("Unknown comparison mode")
        first = self._frames[b if mode == "B" else a]
        w, h, left = first.width, first.height, first.rgba
        if mode in ("A", "B"):
            return w, h, left
        second = self._frames[b]
        if (w, h) != (second.width, second.height):
            raise ValueError("Comparison requires matching preview dimensions")
        right = second.rgba
        if mode == "Wipe":
            if not 0 <= wipe <= 100:
                raise ValueError("Wipe must be between 0 and 100")
            split = round(w * wipe / 100) * 4
            stride = w * 4
            pixels = b"".join(left[i:i+split] + right[i+split:i+stride]
                              for i in range(0, len(left), stride))
        else:
            pixels = bytearray(abs(x - y) for x, y in zip(left, right))
            pixels[3::4] = b"\xff" * (w * h)
            pixels = bytes(pixels)
        return w, h, pixels
