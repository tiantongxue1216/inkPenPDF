"""Ink stroke model.

A stroke is stored in *page space* (PDF points, origin at the top-left of the
rendered page) so it can be replayed identically on screen at any zoom level and
written back into the PDF as a vector shape.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

Point = tuple  # (x, y, pressure)


def clamp(value: float, low: float, high: float) -> float:
    return low if value < low else (high if value > high else value)


def hex_to_rgb(value: str) -> tuple[float, float, float]:
    h = value.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def smooth(points: list[Point], passes: int = 1) -> list[Point]:
    """Light weighted smoothing; endpoints are preserved."""
    if len(points) < 3 or passes <= 0:
        return list(points)
    out = list(points)
    for _ in range(passes):
        cur = out
        out = [cur[0]]
        for i in range(1, len(cur) - 1):
            x0, y0, p0 = cur[i - 1]
            x1, y1, _p1 = cur[i]
            x2, y2, p2 = cur[i + 1]
            out.append(((x0 + 2 * x1 + x2) / 4.0, (y0 + 2 * y1 + y2) / 4.0, (p0 + 2 * _p1 + p2) / 4.0))
        out.append(cur[-1])
    return out


def resample(points: list[Point], step: float) -> list[Point]:
    """Insert intermediate points so no two neighbours are further than *step*."""
    if len(points) < 2 or step <= 0:
        return list(points)
    out = [points[0]]
    for i in range(1, len(points)):
        x0, y0, p0 = points[i - 1]
        x1, y1, p1 = points[i]
        dist = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(dist / step))
        for k in range(1, n + 1):
            t = k / n
            out.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, p0 + (p1 - p0) * t))
    return out


def _cap_points(cx: float, cy: float, radius: float, start_angle: float, steps: int = 7) -> list[tuple[float, float]]:
    pts = []
    for k in range(steps + 1):
        a = start_angle + math.pi * k / steps
        pts.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
    return pts


def _circle(cx: float, cy: float, radius: float, steps: int = 12) -> list[tuple[float, float]]:
    return [
        (cx + radius * math.cos(2 * math.pi * k / steps), cy + radius * math.sin(2 * math.pi * k / steps))
        for k in range(steps)
    ]


def _signed_area(poly: list[tuple[float, float]]) -> float:
    area = 0.0
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        area += x0 * y1 - x1 * y0
    return area / 2.0


def _ccw(poly: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Normalise winding so overlapping shapes add up under the non-zero rule."""
    return poly if _signed_area(poly) >= 0 else list(reversed(poly))


@dataclass
class Stroke:
    """A single ink stroke on one page."""

    page: int
    color: str = "#1F2430"
    width: float = 2.0
    tool: str = "pen"  # "pen" | "highlighter"
    dynamic: bool = True  # pressure modulates width
    opacity: float = 1.0
    points: list[Point] = field(default_factory=list)

    # ---------------------------------------------------------------- width
    def width_at(self, pressure: float) -> float:
        if self.tool == "highlighter":
            return max(1.2, self.width * 2.6)
        if not self.dynamic:
            return max(0.5, self.width)
        p = clamp(pressure if pressure is not None else 1.0, 0.0, 1.0)
        # A slight ease keeps light strokes visible but still gives expression.
        p = 0.22 + 0.78 * (p ** 0.85)
        return max(0.55, self.width * p)

    # -------------------------------------------------------------- outline
    def fill_polygons(self) -> list[list[tuple[float, float]]]:
        """Convex quads (one per segment) plus round caps, all wound the same way.

        A single ribbon outline (left side forward, right side back) is
        self-intersecting whenever the stroke folds back on itself — which
        handwriting does constantly. Filled with the non-zero rule, the folded
        region cancels out and the ink gets white holes in it. Filling a union
        of consistently wound convex quads instead gives a solid stroke.
        """
        pts = smooth(self.points, 1)
        n = len(pts)
        if n == 0:
            return []
        if n == 1:
            x, y, p = pts[0]
            return [_circle(x, y, max(0.3, self.width_at(p) / 2.0))]

        polys: list[list[tuple[float, float]]] = []
        dirs: list[tuple[float, float]] = []
        for i in range(n - 1):
            ax, ay, ap = pts[i]
            bx, by, bp = pts[i + 1]
            dx, dy = bx - ax, by - ay
            length = math.hypot(dx, dy)
            if length < 1e-9:
                dirs.append((1.0, 0.0))
                continue
            ux, uy = dx / length, dy / length
            dirs.append((ux, uy))
            nx, ny = -uy, ux
            ha = max(0.2, self.width_at(ap) / 2.0)
            hb = max(0.2, self.width_at(bp) / 2.0)
            # a short overshoot closes the hairline gap between neighbouring
            # quads; it stays inside the round join disc, so nothing bulges out
            ea = ha * 0.35
            eb = hb * 0.35
            quad = [
                (ax - ux * ea + nx * ha, ay - uy * ea + ny * ha),
                (bx + ux * eb + nx * hb, by + uy * eb + ny * hb),
                (bx + ux * eb - nx * hb, by + uy * eb - ny * hb),
                (ax - ux * ea - nx * ha, ay - uy * ea - ny * ha),
            ]
            polys.append(_ccw(quad))

        # round caps at both ends
        polys.append(_circle(pts[0][0], pts[0][1], max(0.2, self.width_at(pts[0][2]) / 2.0), 10))
        polys.append(_circle(pts[-1][0], pts[-1][1], max(0.2, self.width_at(pts[-1][2]) / 2.0), 10))

        # round joins only where the direction actually changes — gentle curves
        # are already covered by the quads, so this keeps the geometry small
        for i in range(1, n - 1):
            if i - 1 >= len(dirs) or i >= len(dirs):
                break
            u0 = dirs[i - 1]
            u1 = dirs[i]
            dot = max(-1.0, min(1.0, u0[0] * u1[0] + u0[1] * u1[1]))
            if dot > 0.87:  # < ~30 degrees
                continue
            polys.append(_circle(pts[i][0], pts[i][1], max(0.2, self.width_at(pts[i][2]) / 2.0), 10))
        return polys

    def outline(self) -> list[tuple[float, float]]:
        """Closed polygon (page space) describing the ink ribbon of this stroke."""
        pts = smooth(self.points, 1)
        n = len(pts)
        if n == 0:
            return []
        if n == 1:
            x, y, p = pts[0]
            r = max(0.3, self.width_at(p) / 2.0)
            return [
                (x + r * math.cos(a), y + r * math.sin(a))
                for a in [2 * math.pi * i / 10 for i in range(10)]
            ]

        left: list[tuple[float, float]] = []
        right: list[tuple[float, float]] = []
        for i in range(n):
            if i == 0:
                dx, dy = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
            elif i == n - 1:
                dx, dy = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
            else:
                dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
            length = math.hypot(dx, dy)
            if length < 1e-6:
                dx, dy, length = 1.0, 0.0, 1.0
            nx, ny = -dy / length, dx / length
            hw = self.width_at(pts[i][2]) / 2.0
            x, y = pts[i][0], pts[i][1]
            left.append((x + nx * hw, y + ny * hw))
            right.append((x - nx * hw, y - ny * hw))

        a0 = math.atan2(left[0][1] - pts[0][1], left[0][0] - pts[0][0])
        r0 = self.width_at(pts[0][2]) / 2.0
        a1 = math.atan2(right[-1][1] - pts[-1][1], right[-1][0] - pts[-1][0])
        r1 = self.width_at(pts[-1][2]) / 2.0

        poly: list[tuple[float, float]] = []
        poly.extend(_cap_points(pts[0][0], pts[0][1], r0, a0))
        poly.extend(right)
        poly.extend(_cap_points(pts[-1][0], pts[-1][1], r1, a1))
        poly.extend(reversed(left))
        return poly

    # ------------------------------------------------------------ geometry
    def bounds(self) -> tuple[float, float, float, float]:
        if not self.points:
            return (0.0, 0.0, 0.0, 0.0)
        widest = max(self.width_at(p[2]) for p in self.points) / 2.0 + 1.0
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        return (min(xs) - widest, min(ys) - widest, max(xs) + widest, max(ys) + widest)

    def hit(self, x: float, y: float, radius: float) -> bool:
        for px, py, pr in self.points:
            r = radius + self.width_at(pr) / 2.0
            if (px - x) ** 2 + (py - y) ** 2 <= r * r:
                return True
        return False

    def erase_at(self, x: float, y: float, radius: float) -> list["Stroke"]:
        """Return the sub-strokes that survive an eraser dab at (x, y)."""
        keep: list[bool] = []
        for px, py, pr in self.points:
            r = radius + self.width_at(pr) / 2.0
            keep.append((px - x) ** 2 + (py - y) ** 2 > r * r)
        if all(keep):
            return [self]
        runs: list[list[Point]] = []
        current: list[Point] = []
        for point, alive in zip(self.points, keep):
            if alive:
                current.append(point)
            else:
                if len(current) >= 2:
                    runs.append(current)
                current = []
        if len(current) >= 2:
            runs.append(current)
        return [
            Stroke(
                page=self.page,
                color=self.color,
                width=self.width,
                tool=self.tool,
                dynamic=self.dynamic,
                opacity=self.opacity,
                points=run,
            )
            for run in runs
        ]

    def finish(self) -> "Stroke":
        """Densify before committing so the eraser can cut strokes finely."""
        step = clamp(self.width * 0.45, 0.8, 2.2)
        if len(self.points) > 1:
            self.points = resample(self.points, step)
        return self
