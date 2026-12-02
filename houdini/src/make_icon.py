# SPDX-FileCopyrightText: 2026 Devanshu Tak
#
# SPDX-License-Identifier: Apache-2.0

"""
Draw the plug-in icon (CYCLES_ICON): an arrow running round a circle with a dot in the middle, on
a dark rounded square. Own work drawn from code, so the icon has a known origin and no trademark.

    python make_icon.py [out.png]    (default: ../icons/cycles.png)
"""

import math
import struct
import sys
import zlib
from pathlib import Path

SIZE = 128
SAMPLES = 4  # per axis, for anti-aliasing
BACKGROUND = (35, 41, 46)
RING = (77, 190, 170)
DOT = (240, 240, 240)
CENTER = SIZE / 2
RING_RADIUS, RING_WIDTH, DOT_RADIUS = 34.0, 12.0, 8.0
GAP = (40.0, 100.0)  # degrees, counter-clockwise from +X, the arrow head sits at the 40 end
HEAD_WIDTH, HEAD_LENGTH = 13.0, 15.0


def inside_rounded_square(x, y, margin=4.0, radius=24.0):
    dx = max(abs(x - CENTER) - (CENTER - margin - radius), 0.0)
    dy = max(abs(y - CENTER) - (CENTER - margin - radius), 0.0)
    return dx * dx + dy * dy <= radius * radius


def inside_arrow(x, y):
    # Image y points down: flip it so angles run counter-clockwise on screen.
    u, v = x - CENTER, CENTER - y
    r = math.hypot(u, v)
    angle = math.degrees(math.atan2(v, u)) % 360.0
    if abs(r - RING_RADIUS) <= RING_WIDTH / 2 and not GAP[0] < angle < GAP[1]:
        return True
    # Head: a triangle with its base across the ring at the gap's start, pointing along the ring.
    t = math.radians(GAP[0])
    radial, tangent = (math.cos(t), math.sin(t)), (-math.sin(t), math.cos(t))
    pu, pv = u - RING_RADIUS * radial[0], v - RING_RADIUS * radial[1]
    along = pu * tangent[0] + pv * tangent[1]
    across = pu * radial[0] + pv * radial[1]
    return 0.0 <= along <= HEAD_LENGTH and abs(across) <= HEAD_WIDTH * (1.0 - along / HEAD_LENGTH)


def pixel(px, py):
    rgb, covered = [0, 0, 0], 0
    for i in range(SAMPLES):
        for j in range(SAMPLES):
            x, y = px + (i + 0.5) / SAMPLES, py + (j + 0.5) / SAMPLES
            if not inside_rounded_square(x, y):
                continue
            if math.hypot(x - CENTER, y - CENTER) <= DOT_RADIUS:
                color = DOT
            elif inside_arrow(x, y):
                color = RING
            else:
                color = BACKGROUND
            rgb = [a + b for a, b in zip(rgb, color)]
            covered += 1
    if not covered:
        return bytes(4)
    return bytes([round(c / covered) for c in rgb] + [round(255 * covered / SAMPLES**2)])


def png(width, height, rows):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    raw = b"".join(b"\0" + row for row in rows)  # filter type 0 per row
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)  # 8-bit RGBA
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw, 9)) +
            chunk(b"IEND", b""))


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent.parent / "icons" / "cycles.png"
    rows = [b"".join(pixel(x, y) for x in range(SIZE)) for y in range(SIZE)]
    out.write_bytes(png(SIZE, SIZE, rows))
    print(out)


if __name__ == "__main__":
    main()
