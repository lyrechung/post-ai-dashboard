#!/usr/bin/env python3
"""Generate crisp anti-aliased PNG PWA icons (32, 180, 192, 512) using pure Python stdlib."""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

ICONS_DIR = Path(__file__).resolve().parent.parent / "icons"

# 7 sector node colors around the geometric heptagon emblem
NODE_COLORS = [
    (21, 128, 61),   # Food - emerald
    (2, 132, 199),   # Bio - sky
    (20, 184, 166),  # Quantum - teal
    (245, 158, 11),  # Energy - amber
    (59, 130, 246),  # Aerospace - blue
    (234, 88, 12),   # Robotics - orange
    (190, 18, 60),   # AI Security - crimson
]


def write_png(path: Path, width: int, height: int, rgba_rows: list[bytes]) -> None:
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw = b"".join(b"\x00" + row for row in rgba_rows)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, level=9))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def clamp(v: float, lo: float = 0.0, hi: float = 255.0) -> int:
    return int(max(lo, min(hi, round(v))))


def dist_seg(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    c1 = vx * wx + vy * wy
    if c1 <= 0:
        return math.hypot(px - ax, py - ay)
    c2 = vx * vx + vy * vy
    if c2 <= c1:
        return math.hypot(px - bx, py - by)
    t = c1 / c2
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def sample_pixel(nx: float, ny: float) -> tuple[float, float, float, float]:
    """Sample icon color at normalized coords nx, ny in [-1, 1]."""
    # Deep slate-navy background with subtle radial sheen
    r_dist = math.hypot(nx + 0.25, ny + 0.3)
    bg_r = 15 + max(0.0, 1.0 - r_dist * 0.85) * 16
    bg_g = 23 + max(0.0, 1.0 - r_dist * 0.85) * 26
    bg_b = 42 + max(0.0, 1.0 - r_dist * 0.85) * 40
    cr, cg, cb, ca = bg_r, bg_g, bg_b, 255.0

    def blend(sr: float, sg: float, sb: float, alpha: float) -> None:
        nonlocal cr, cg, cb
        a = max(0.0, min(1.0, alpha))
        cr = sr * a + cr * (1.0 - a)
        cg = sg * a + cg * (1.0 - a)
        cb = sb * a + cb * (1.0 - a)

    # Subtle outer orbital ring
    rad = math.hypot(nx, ny)
    ring_d = abs(rad - 0.57)
    if ring_d < 0.03:
        blend(148, 163, 184, max(0.0, (0.022 - ring_d) / 0.022) * 0.35)

    # 7 vertices of heptagon representing 7 Post-AI sectors
    n_nodes = len(NODE_COLORS)
    R = 0.57
    verts = [
        (R * math.cos(math.radians(i * (360.0 / n_nodes) - 90)), R * math.sin(math.radians(i * (360.0 / n_nodes) - 90)))
        for i in range(n_nodes)
    ]

    # Heptagon edges & spokes to center
    for i in range(n_nodes):
        ax, ay = verts[i]
        bx, by = verts[(i + 1) % n_nodes]
        d_edge = dist_seg(nx, ny, ax, ay, bx, by)
        if d_edge < 0.032:
            blend(226, 232, 240, max(0.0, (0.024 - d_edge) / 0.018) * 0.72)

        d_spoke = dist_seg(nx, ny, 0.0, 0.0, ax, ay)
        if d_spoke < 0.025:
            nr, ng, nb = NODE_COLORS[i]
            blend(nr, ng, nb, max(0.0, (0.018 - d_spoke) / 0.014) * 0.55)

    # Center Post-AI core diamond/circle
    if rad < 0.21:
        a_core = max(0.0, min(1.0, (0.185 - rad) / 0.02))
        blend(248, 250, 252, a_core)
    if rad < 0.11:
        a_inner = max(0.0, min(1.0, (0.095 - rad) / 0.018))
        blend(15, 23, 42, a_inner)

    # 6 colored sector nodes with crisp white rim
    for i, (vx, vy) in enumerate(verts):
        d = math.hypot(nx - vx, ny - vy)
        if d < 0.145:
            a_rim = max(0.0, min(1.0, (0.132 - d) / 0.018))
            blend(248, 250, 252, a_rim)
        if d < 0.108:
            nr, ng, nb = NODE_COLORS[i]
            a_dot = max(0.0, min(1.0, (0.096 - d) / 0.016))
            blend(nr, ng, nb, a_dot)

    return cr, cg, cb, ca


def render_icon(size: int, filename: str) -> None:
    # 2x2 supersampling for crisp anti-aliased edges
    ss = 2 if size <= 192 else 1
    rows: list[bytes] = []
    for y in range(size):
        row = bytearray(size * 4)
        for x in range(size):
            tr = tg = tb = ta = 0.0
            for sy in range(ss):
                for sx in range(ss):
                    u = (x + (sx + 0.5) / ss) / size * 2.0 - 1.0
                    v = (y + (sy + 0.5) / ss) / size * 2.0 - 1.0
                    r, g, b, a = sample_pixel(u, v)
                    tr += r
                    tg += g
                    tb += b
                    ta += a
            n = ss * ss
            idx = x * 4
            row[idx] = clamp(tr / n)
            row[idx + 1] = clamp(tg / n)
            row[idx + 2] = clamp(tb / n)
            row[idx + 3] = clamp(ta / n)
        rows.append(bytes(row))
    write_png(ICONS_DIR / filename, size, size, rows)


def main() -> None:
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    for sz, fname in [
        (32, "favicon-32.png"),
        (180, "icon-180.png"),
        (192, "icon-192.png"),
        (512, "icon-512.png"),
    ]:
        render_icon(sz, fname)
        print(f"Generated {ICONS_DIR / fname} ({sz}x{sz})")


if __name__ == "__main__":
    main()
