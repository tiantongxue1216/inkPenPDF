"""Hand-drawn vector icons (no external assets, so the app stays self-contained)."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

_CACHE: dict[tuple[str, str, int], QIcon] = {}

ICON_COLOR = "#3C465A"
ICON_COLOR_ON = "#2F5BD8"


def _pen(color: str, width: float = 1.7) -> QPen:
    p = QPen(QColor(color), width)
    p.setCapStyle(Qt.RoundCap)
    p.setJoinStyle(Qt.RoundJoin)
    return p


def _arrow_head(p: QPainter, tip: QPointF, a: float, size: float = 4.4) -> None:
    """Draw a chevron at *tip* opening towards angle *a* (radians)."""
    for da in (-0.62, 0.62):
        p.drawLine(
            tip,
            QPointF(
                tip.x() + size * math.cos(a + da),
                tip.y() + size * math.sin(a + da),
            ),
        )


# ------------------------------------------------------------------ glyphs
def _g_open(p: QPainter) -> None:
    path = QPainterPath()
    path.moveTo(3.2, 9.6)
    path.lineTo(3.2, 7.6)
    path.quadTo(3.2, 6.8, 4.0, 6.8)
    path.lineTo(8.9, 6.8)
    path.lineTo(10.9, 8.8)
    path.lineTo(19.9, 8.8)
    path.quadTo(20.8, 8.8, 20.8, 9.7)
    path.lineTo(20.8, 18.2)
    path.quadTo(20.8, 19.2, 19.8, 19.2)
    path.lineTo(4.2, 19.2)
    path.quadTo(3.2, 19.2, 3.2, 18.2)
    path.closeSubpath()
    p.drawPath(path)


def _g_save(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(3.9, 3.9, 16.2, 16.2), 2.4, 2.4)
    p.drawRect(QRectF(7.6, 3.9, 8.8, 5.9))
    p.drawRoundedRect(QRectF(7.2, 13.4, 9.6, 6.7), 1.4, 1.4)


def _g_save_as(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(3.2, 3.4, 12.4, 12.4), 2.2, 2.2)
    p.drawRect(QRectF(5.6, 3.4, 6.8, 4.6))
    p.drawRoundedRect(QRectF(5.4, 10.6, 7.2, 5.2), 1.2, 1.2)
    path = QPainterPath()
    path.moveTo(12.4, 20.6)
    path.lineTo(13.2, 17.2)
    path.lineTo(19.6, 10.8)
    path.lineTo(22.0, 13.2)
    path.lineTo(15.6, 19.6)
    path.closeSubpath()
    p.drawPath(path)


def _g_undo(p: QPainter) -> None:
    path = QPainterPath()
    path.moveTo(4.6, 11.0)
    path.cubicTo(8.4, 4.6, 19.6, 6.0, 19.6, 14.6)
    p.drawPath(path)
    tip = QPointF(4.6, 11.0)
    p.drawLine(tip, QPointF(9.0, 6.9))
    p.drawLine(tip, QPointF(9.0, 15.1))


def _g_redo(p: QPainter) -> None:
    p.save()
    p.translate(24, 0)
    p.scale(-1, 1)
    _g_undo(p)
    p.restore()


def _g_pen(p: QPainter) -> None:
    path = QPainterPath()
    path.moveTo(17.6, 3.4)
    path.lineTo(20.6, 6.4)
    path.lineTo(9.8, 17.2)
    path.lineTo(5.2, 18.8)
    path.lineTo(6.8, 14.2)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(15.2, 5.8), QPointF(18.2, 8.8))


def _g_highlighter(p: QPainter) -> None:
    body = QPainterPath()
    body.moveTo(13.4, 3.6)
    body.lineTo(19.4, 9.6)
    body.lineTo(12.6, 16.4)
    body.lineTo(6.6, 10.4)
    body.closeSubpath()
    p.drawPath(body)
    tip = QPainterPath()
    tip.moveTo(6.6, 10.4)
    tip.lineTo(12.6, 16.4)
    tip.lineTo(4.0, 19.6)
    tip.closeSubpath()
    p.drawPath(tip)


def _g_eraser(p: QPainter) -> None:
    path = QPainterPath()
    path.moveTo(9.6, 19.8)
    path.lineTo(3.6, 13.8)
    path.lineTo(11.2, 6.2)
    path.lineTo(18.6, 13.6)
    path.lineTo(12.4, 19.8)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(7.4, 10.0), QPointF(14.8, 17.4))


def _g_pan(p: QPainter) -> None:
    c = QPointF(12, 12)
    p.drawLine(QPointF(12, 4.4), QPointF(12, 19.6))
    p.drawLine(QPointF(4.4, 12), QPointF(19.6, 12))
    _arrow_head(p, QPointF(12, 3.4), -math.pi / 2, 3.6)
    _arrow_head(p, QPointF(12, 20.6), math.pi / 2, 3.6)
    _arrow_head(p, QPointF(3.4, 12), math.pi, 3.6)
    _arrow_head(p, QPointF(20.6, 12), 0.0, 3.6)


def _g_thumbs(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(3.4, 4.2, 8.2, 15.6), 1.6, 1.6)
    p.drawRoundedRect(QRectF(14.2, 4.2, 6.4, 7.0), 1.4, 1.4)
    p.drawRoundedRect(QRectF(14.2, 12.8, 6.4, 7.0), 1.4, 1.4)


def _g_fit(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(3.2, 5.4, 17.6, 13.2), 2.0, 2.0)
    p.drawLine(QPointF(7.6, 12), QPointF(16.4, 12))
    _arrow_head(p, QPointF(7.0, 12), math.pi, 3.2)
    _arrow_head(p, QPointF(17.0, 12), 0.0, 3.2)


def _zoom(p: QPainter, plus: bool) -> None:
    p.drawEllipse(QRectF(4.2, 4.2, 11.6, 11.6))
    p.drawLine(QPointF(14.8, 14.8), QPointF(20.2, 20.2))
    p.drawLine(QPointF(7.4, 10.0), QPointF(12.6, 10.0))
    if plus:
        p.drawLine(QPointF(10.0, 7.4), QPointF(10.0, 12.6))


def _g_zoom_in(p: QPainter) -> None:
    _zoom(p, True)


def _g_zoom_out(p: QPainter) -> None:
    _zoom(p, False)


def _g_trash(p: QPainter) -> None:
    p.drawLine(QPointF(4.2, 6.6), QPointF(19.8, 6.6))
    p.drawLine(QPointF(9.4, 6.6), QPointF(9.8, 3.8))
    p.drawLine(QPointF(9.8, 3.8), QPointF(14.2, 3.8))
    p.drawLine(QPointF(14.2, 3.8), QPointF(14.6, 6.6))
    path = QPainterPath()
    path.moveTo(6.0, 6.6)
    path.lineTo(7.2, 19.6)
    path.quadTo(7.3, 20.6, 8.3, 20.6)
    path.lineTo(15.7, 20.6)
    path.quadTo(16.7, 20.6, 16.8, 19.6)
    path.lineTo(18.0, 6.6)
    p.drawPath(path)
    p.drawLine(QPointF(10.4, 10.2), QPointF(10.7, 16.8))
    p.drawLine(QPointF(13.6, 10.2), QPointF(13.3, 16.8))


def _g_toc(p: QPainter) -> None:
    """An outline: a spine with indented entries."""
    p.drawLine(QPointF(4.8, 4.8), QPointF(4.8, 19.2))
    for y, right in ((6.0, 20.8), (10.4, 17.4), (14.8, 20.8), (19.2, 15.8)):
        p.drawLine(QPointF(8.6, y), QPointF(right, y))


def _g_dot(p: QPainter) -> None:
    p.setBrush(QColor(p.pen().color()))
    p.drawEllipse(QRectF(9.0, 9.0, 6.0, 6.0))


_GLYPHS = {
    "open": _g_open,
    "save": _g_save,
    "save-as": _g_save_as,
    "undo": _g_undo,
    "redo": _g_redo,
    "pen": _g_pen,
    "highlighter": _g_highlighter,
    "eraser": _g_eraser,
    "pan": _g_pan,
    "thumbs": _g_thumbs,
    "fit": _g_fit,
    "zoom-in": _g_zoom_in,
    "zoom-out": _g_zoom_out,
    "trash": _g_trash,
    "toc": _g_toc,
    "dot": _g_dot,
}


def icon(name: str, color: str = ICON_COLOR, size: int = 24) -> QIcon:
    key = (name, color, size)
    hit = _CACHE.get(key)
    if hit is not None:
        return hit

    ratio = 2
    pm = QPixmap(size * ratio, size * ratio)
    pm.setDevicePixelRatio(float(ratio))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.scale(size / 24.0, size / 24.0)
    p.setPen(_pen(color, 1.7))
    p.setBrush(Qt.NoBrush)
    glyph = _GLYPHS.get(name)
    if glyph:
        glyph(p)
    p.end()
    ic = QIcon(pm)
    _CACHE[key] = ic
    return ic


def app_icon(size: int = 128) -> QIcon:
    """A small rounded-square mark used as the window icon."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#3D6DF6"))
    p.drawRoundedRect(QRectF(2, 2, size - 4, size - 4), size * 0.24, size * 0.24)

    # a sheet of paper
    p.setBrush(QColor("#FFFFFF"))
    p.drawRoundedRect(QRectF(size * 0.26, size * 0.18, size * 0.42, size * 0.58), size * 0.05, size * 0.05)

    # an ink stroke across the sheet
    s = size / 24.0
    p.setPen(_pen("#E5484D", 1.9 * s))
    path = QPainterPath()
    path.moveTo(6.6 * s, 15.4 * s)
    path.cubicTo(9.2 * s, 9.4 * s, 12.4 * s, 18.2 * s, 16.4 * s, 10.6 * s)
    p.drawPath(path)
    p.end()
    return QIcon(pm)
