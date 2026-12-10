"""Deterministic 2.5D isometric SVG primitives for InsightHub documentation."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

# Color semantics (pastel technology palette)
COLORS = {
    "cyan": ("#7EDCE2", "#5BC4CC", "#E8FAFC"),
    "teal": ("#6EC9A3", "#4AAB84", "#E8F7EF"),
    "lavender": ("#B8A8F0", "#9684E0", "#F1EDFF"),
    "coral": ("#F5A77A", "#E8875A", "#FFF0E6"),
    "yellow": ("#F2D676", "#E0BC4A", "#FFF7D6"),
    "neutral": ("#B8C2CC", "#8A96A3", "#F4F6F8"),
}

COS30 = math.cos(math.radians(30))
SIN30 = math.sin(math.radians(30))


def iso(cx: float, cy: float, ix: float, iy: float, iz: float, s: float = 22.0) -> tuple[float, float]:
    x = cx + (ix - iy) * COS30 * s
    y = cy + (ix + iy) * SIN30 * s - iz * s
    return x, y


@dataclass
class Node:
    ix: float
    iy: float
    label: str
    sub: str = ""
    kind: str = "module"  # module | db | optional
    palette: str = "teal"
    w: float = 1.2
    d: float = 0.75
    h: float = 0.55


def _face_points(cx: float, cy: float, n: Node, s: float) -> dict[str, list[tuple[float, float]]]:
    w, d, h = n.w, n.d, n.h
    base = [(0, 0, 0), (w, 0, 0), (w, d, 0), (0, d, 0)]
    top = [(0, 0, h), (w, 0, h), (w, d, h), (0, d, h)]
    bx, by = n.ix, n.iy
    bottom = [iso(cx, cy, bx + x, by + y, z, s) for x, y, z in base]
    upper = [iso(cx, cy, bx + x, by + y, z, s) for x, y, z in top]
    right = [bottom[1], bottom[2], upper[2], upper[1]]
    left = [bottom[0], bottom[1], upper[1], upper[0]]
    front = [bottom[2], bottom[3], upper[3], upper[2]]
    return {"top": upper, "right": right, "left": left, "front": front}


def _poly(points: Iterable[tuple[float, float]], fill: str, stroke: str = "#1A1A1A", sw: float = 1.2) -> str:
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    return f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"/>'


def draw_module(cx: float, cy: float, n: Node, s: float = 22.0) -> str:
    top_c, side_c, wash = COLORS.get(n.palette, COLORS["teal"])
    pad = Node(ix=n.ix - 0.08, iy=n.iy - 0.08, label="", palette=n.palette, w=n.w + 0.16, d=n.d + 0.16, h=0.12)
    base = _face_points(cx, cy, pad, s)
    faces = _face_points(cx, cy, n, s)
    parts = [
        _poly(base["left"], "#D5DEE8", sw=0.8),
        _poly(base["front"], "#C5D0DC", sw=0.8),
        _poly(base["right"], "#B7C3D0", sw=0.8),
        _poly(base["top"], wash, sw=0.8),
        _poly(faces["left"], side_c),
        _poly(faces["front"], top_c, sw=1.4),
        _poly(faces["right"], _shade(side_c), sw=1.4),
        _poly(faces["top"], "#FFFFFF", sw=1.4),
    ]
    lx, ly = iso(cx, cy, n.ix + n.w * 0.08, n.iy + n.d * 0.45, n.h + 0.12, s)
    label = f'<text x="{lx:.1f}" y="{ly:.1f}" font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="13" font-weight="600" fill="#1A1A1A">{_esc(n.label)}</text>'
    sub = ""
    if n.sub:
        sy = ly + 14
        sub = f'<text x="{lx:.1f}" y="{sy:.1f}" font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="10.5" fill="#4A4A4A">{_esc(n.sub)}</text>'
    return "\n".join(parts + [label, sub])


def _shade(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"#{max(r - 28, 0):02X}{max(g - 28, 0):02X}{max(b - 22, 0):02X}"


def draw_cylinder(cx: float, cy: float, n: Node, s: float = 22.0) -> str:
    top_c, side_c, _ = COLORS.get(n.palette, COLORS["cyan"])
    bx, by, h = n.ix, n.iy, n.h
    w = n.w
    ell_h = 0.22 * s
    left, top_mid = iso(cx, cy, bx, by + n.d * 0.5, h + 0.35, s)
    right, _ = iso(cx, cy, bx + w, by + n.d * 0.5, h + 0.35, s)
    body = (
        f'<ellipse cx="{(left + right) / 2:.1f}" cy="{top_mid - ell_h:.1f}" rx="{(right - left) / 2:.1f}" ry="{ell_h:.1f}" '
        f'fill="{top_c}" stroke="#1A1A1A" stroke-width="1.2"/>'
    )
    base_y = top_mid + h * s * 0.75
    rect = (
        f'<rect x="{left:.1f}" y="{top_mid - ell_h / 2:.1f}" width="{(right - left):.1f}" height="{base_y - top_mid:.1f}" '
        f'fill="{side_c}" stroke="#1A1A1A" stroke-width="1.2"/>'
    )
    base_ell = (
        f'<ellipse cx="{(left + right) / 2:.1f}" cy="{base_y:.1f}" rx="{(right - left) / 2:.1f}" ry="{ell_h:.1f}" '
        f'fill="{side_c}" stroke="#1A1A1A" stroke-width="1.2"/>'
    )
    cap = (
        f'<ellipse cx="{(left + right) / 2:.1f}" cy="{top_mid - ell_h:.1f}" rx="{(right - left) / 2:.1f}" ry="{ell_h:.1f}" '
        f'fill="#FFFFFF" stroke="#1A1A1A" stroke-width="1.2"/>'
    )
    tx, ty = (left + right) / 2, top_mid + 8
    label = f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="12" font-weight="600" fill="#1A1A1A">{_esc(n.label)}</text>'
    return "\n".join([rect, base_ell, cap, body, label])


def draw_pipe(p1: tuple[float, float], p2: tuple[float, float], dashed: bool = False) -> str:
    x1, y1 = p1
    x2, y2 = p2
    mx = (x1 + x2) / 2
    my = (y1 + y2) / 2 - 28
    dash = 'stroke-dasharray="7 5"' if dashed else ""
    path = f'<path d="M{x1:.1f},{y1:.1f} Q{mx:.1f},{my:.1f} {x2:.1f},{y2:.1f}" fill="none" stroke="#4A7FD4" stroke-width="2.2" marker-end="url(#arrow)" {dash}/>'
    glow = f'<path d="M{x1:.1f},{y1:.1f} Q{mx:.1f},{my:.1f} {x2:.1f},{y2:.1f}" fill="none" stroke="#9EC5FF" stroke-width="5" opacity="0.35"/>'
    return glow + path


def node_anchor(cx: float, cy: float, n: Node, s: float = 22.0) -> tuple[float, float]:
    return iso(cx, cy, n.ix + n.w / 2, n.iy + n.d, n.h * 0.6, s)


def wrap_svg(width: int, height: int, body: str, title: str = "") -> str:
    ttl = f'<title>{_esc(title)}</title>' if title else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img">
{ttl}
<defs>
  <marker id="arrow" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto">
    <path d="M0,0 L6,3 L0,6 Z" fill="#4A7FD4"/>
  </marker>
  <filter id="softShadow" x="-20%" y="-20%" width="140%" height="140%">
    <feDropShadow dx="0" dy="3" stdDeviation="4" flood-color="#9AA8B5" flood-opacity="0.35"/>
  </filter>
</defs>
<rect width="100%" height="100%" fill="#FAFCFE"/>
<g filter="url(#softShadow)">
{body}
</g>
</svg>
"""


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")