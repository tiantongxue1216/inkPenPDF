"""The drawing surface: page rendering, tablet input and ink editing."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QImage,
    QPainter,
    QPainterPath,
    QPixmap,
    QPointingDevice,
    QPolygonF,
)
from PySide6.QtWidgets import QWidget

from . import theme
from .model import Stroke
from .pdfdoc import PdfDocument

MARGIN_X = 30
MARGIN_Y = 26
GAP = 24


class PageCanvas(QWidget):
    pageChanged = Signal(int)
    historyChanged = Signal()
    edited = Signal()
    zoomChanged = Signal(float)
    penActivity = Signal(float)  # pressure 0..1 reported by the tablet

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setCursor(Qt.CrossCursor)

        self.doc: PdfDocument | None = None
        self.scroll = None  # QScrollArea, injected by the window
        self.zoom = 1.0

        self.strokes: dict[int, list[Stroke]] = {}
        self.tool = "pen"
        self.color = theme.PALETTE[0][1]
        self.width = 2.4  # pen / highlighter, in points
        self.eraser_width = 10.0  # eraser diameter, in points, independent of the pen
        self.dynamic = True

        self._tops: list[float] = []
        self._content_w = 1
        self._content_h = 1
        self._overlay_cache: dict[int, tuple[float, object]] = {}
        self._image_cache: dict[int, tuple[float, QImage]] = {}

        self._undo: list[dict] = []
        self._redo: list[dict] = []

        self._live: Stroke | None = None
        self._erasing = False
        self._erase_pre: dict | None = None
        self._erase_dirty = False
        self._panning = False
        self._pan_global = QPointF()
        self._pan_scroll = (0, 0)

        self._tablet_ts = 0.0
        self._tablet_down = False
        self._last_pressure = -1.0
        self._cursor_pos: QPointF | None = None

    # ------------------------------------------------------------ document
    def set_document(self, doc: PdfDocument | None, zoom: float = 1.0, strokes=None) -> None:
        self.doc = doc
        self.strokes = {k: list(v) for k, v in (strokes or {}).items()}
        self._undo.clear()
        self._redo.clear()
        self._live = None
        self._overlay_cache.clear()
        self._image_cache.clear()
        self.zoom = zoom
        self._layout_pages()
        self.update()

    def _layout_pages(self) -> None:
        if not self.doc:
            self._tops = []
            self._content_w = 1
            self._content_h = 1
            self.setMinimumSize(1, 1)
            self.resize(1, 1)
            return
        y = float(MARGIN_Y)
        self._tops = []
        widest = 0.0
        for page in self.doc.pages:
            self._tops.append(y)
            w = page.width * self.zoom
            h = page.height * self.zoom
            widest = max(widest, w)
            y += h + GAP
        self._content_w = widest + 2 * MARGIN_X
        self._content_h = y - GAP + MARGIN_Y
        self.setFixedSize(int(math.ceil(self._content_w)), int(math.ceil(self._content_h)))
        self.update()

    # -------------------------------------------------------------- mapping
    def page_rect(self, index: int) -> QRectF:
        page = self.doc.pages[index]
        w = page.width * self.zoom
        h = page.height * self.zoom
        x = (self._content_w - w) / 2.0
        return QRectF(x, self._tops[index], w, h)

    def canvas_pos(self, index: int, x: float, y: float) -> QPointF:
        r = self.page_rect(index)
        return QPointF(r.left() + x * self.zoom, r.top() + y * self.zoom)

    def pdf_at(self, pos: QPointF):
        if not self.doc:
            return None
        for i in self._visible_pages():
            r = self.page_rect(i)
            if r.contains(pos):
                return i, (pos.x() - r.left()) / self.zoom, (pos.y() - r.top()) / self.zoom
        return None

    def page_at_y(self, y: float) -> int:
        if not self.doc:
            return 0
        best = 0
        for i, top in enumerate(self._tops):
            if y >= top:
                best = i
        return best

    def _visible_pages(self):
        if not self.doc:
            return []
        top, bottom = 0.0, self._content_h
        if self.scroll is not None:
            top = float(self.scroll.verticalScrollBar().value())
            bottom = top + self.scroll.viewport().height()
        out = []
        for i in range(self.doc.count):
            r = self.page_rect(i)
            if r.bottom() >= top - 2 and r.top() <= bottom + 2:
                out.append(i)
        return out

    # ----------------------------------------------------------------- zoom
    def set_zoom(self, zoom: float, keep_top: bool = True) -> None:
        zoom = max(0.1, min(8.0, zoom))
        if abs(zoom - self.zoom) < 1e-6:
            return
        self.zoom = zoom
        self._overlay_cache.clear()
        self._image_cache.clear()
        self._layout_pages()
        self.zoomChanged.emit(self.zoom)

    # --------------------------------------------------------------- raster
    def _page_image(self, index: int) -> QImage:
        hit = self._image_cache.get(index)
        if hit and abs(hit[0] - self.zoom) < 1e-6:
            return hit[1]
        dpr = max(1.0, self.devicePixelRatioF())
        img = self.doc.render(index, self.zoom, dpr)
        if len(self._image_cache) > 5:
            self._image_cache.clear()
        self._image_cache[index] = (self.zoom, img)
        return img

    # -------------------------------------------------------------- overlay
    def _invalidate(self, page: int) -> None:
        self._overlay_cache.pop(page, None)

    def _overlay(self, index: int):
        hit = self._overlay_cache.get(index)
        if hit and abs(hit[0] - self.zoom) < 1e-6:
            return hit[1]
        rect = self.page_rect(index)
        dpr = max(1.0, self.devicePixelRatioF())
        pm = self.grab_page_layer(index, rect, dpr)
        if len(self._overlay_cache) > 6:
            self._overlay_cache.clear()
        self._overlay_cache[index] = (self.zoom, pm)
        return pm

    def grab_page_layer(self, index: int, rect: QRectF, dpr: float):
        pm = QPixmap(int(rect.width() * dpr) + 1, int(rect.height() * dpr) + 1)
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        items = self.strokes.get(index)
        if not items:
            return pm
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.scale(self.zoom, self.zoom)
        for stroke in items:
            self._paint_stroke(p, stroke, QPointF(0, 0), 1.0)
        p.end()
        return pm

    @staticmethod
    def _paint_stroke(p: QPainter, stroke: Stroke, origin: QPointF, scale: float) -> None:
        polys = stroke.fill_polygons()
        if not polys:
            return
        path = QPainterPath()
        path.setFillRule(Qt.WindingFill)
        ox, oy = origin.x(), origin.y()
        for poly in polys:
            path.addPolygon(QPolygonF([QPointF(ox + x * scale, oy + y * scale) for x, y in poly]))
        colour = QColor(stroke.color)
        colour.setAlphaF(max(0.02, min(1.0, stroke.opacity)))
        p.setPen(Qt.NoPen)
        p.fillPath(path, colour)

    # --------------------------------------------------------------- paint
    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.fillRect(event.rect(), QColor(theme.CANVAS_BG))
        if not self.doc:
            return

        for i in self._visible_pages():
            rect = self.page_rect(i)
            if not rect.intersects(QRectF(event.rect())):
                continue
            # soft drop shadow
            p.setPen(Qt.NoPen)
            for offset, alpha, grow in ((2.0, 18, 0.0), (6.0, 10, 4.0), (12.0, 6, 10.0)):
                p.setBrush(QColor(24, 32, 48, alpha))
                p.drawRoundedRect(
                    rect.adjusted(-grow, -grow + offset, grow, grow + offset),
                    3.0 + grow,
                    3.0 + grow,
                )
            p.setBrush(QColor(theme.PANEL))
            p.drawRect(rect)

            image = self._page_image(i)
            p.drawImage(rect.topLeft(), image)

            p.setPen(QColor(15, 23, 42, 28))
            p.setBrush(Qt.NoBrush)
            p.drawRect(rect.adjusted(-0.5, -0.5, 0.5, 0.5))

            layer = self._overlay(i)
            if layer is not None and not layer.isNull():
                p.drawPixmap(rect.topLeft(), layer)

            if self._live is not None and self._live.page == i:
                self._paint_stroke(p, self._live, rect.topLeft(), self.zoom)

        self._paint_cursor(p)

    def _brush_radius(self) -> float:
        if self.tool == "eraser":
            return max(3.0, self.eraser_width * self.zoom / 2.0)
        if self.tool == "highlighter":
            return max(2.0, self.width * 2.6 * self.zoom / 2.0)
        return max(1.5, self.width * self.zoom / 2.0)

    def _paint_cursor(self, p: QPainter) -> None:
        if self._cursor_pos is None or self.tool == "pan" or self._panning:
            return
        r = self._brush_radius()
        centre = self._cursor_pos
        p.setBrush(Qt.NoBrush)
        p.setPen(QColor(60, 70, 90, 150) if self.tool != "eraser" else QColor(229, 72, 77, 170))
        p.drawEllipse(centre, r, r)
        if r > 7:
            p.setPen(QColor(255, 255, 255, 120))
            p.drawEllipse(centre, r - 1, r - 1)

    # --------------------------------------------------------------- input
    def tabletEvent(self, event) -> None:
        etype = event.type()
        self._tablet_ts = time.monotonic()
        pos = event.position()
        gpos = event.globalPosition()
        pressure = float(event.pressure())
        if pressure <= 0.0:
            pressure = 1.0
        if abs(pressure - self._last_pressure) > 0.02:
            self._last_pressure = pressure
            self.penActivity.emit(pressure)
        is_eraser = event.pointerType() == QPointingDevice.PointerType.Eraser

        if etype == QEvent.Type.TabletPress:
            self._tablet_down = True
            self.setFocus()
            self._track_cursor(pos)
            self._begin(pos, gpos, pressure, eraser=is_eraser)
            event.accept()
        elif etype == QEvent.Type.TabletMove:
            self._track_cursor(pos)
            self._move(pos, gpos, pressure)
            event.accept()
        elif etype == QEvent.Type.TabletRelease:
            self._tablet_down = False
            self._end(pos, pressure)
            event.accept()
        else:
            event.ignore()

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.LeftButton:
            return
        if self._tablet_down or (time.monotonic() - self._tablet_ts) < 0.6:
            return  # the pen already produced this gesture
        self.setFocus()
        self._begin(event.position(), event.globalPosition(), 1.0, eraser=False)

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        if not (self._tablet_down or (time.monotonic() - self._tablet_ts) < 0.6):
            self._move(pos, event.globalPosition(), 1.0)
        self._track_cursor(pos)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.LeftButton:
            return
        if self._tablet_down or (time.monotonic() - self._tablet_ts) < 0.6:
            return
        self._end(event.position(), 1.0)

    def leaveEvent(self, event) -> None:
        if self._cursor_pos is not None:
            self.update(self._ring_rect(self._cursor_pos))
            self._cursor_pos = None
        super().leaveEvent(event)

    def _track_cursor(self, pos: QPointF) -> None:
        if self.tool == "pan":
            self._cursor_pos = None
            return
        if self._cursor_pos is None:
            self._cursor_pos = pos
            self._update_cursor_shape()
            self.update(self._ring_rect(pos))
            return
        self.update(self._ring_rect(self._cursor_pos))
        self._cursor_pos = pos
        self.update(self._ring_rect(pos))

    def _ring_rect(self, pos: QPointF) -> QRectF:
        r = self._brush_radius() + 6
        return QRectF(pos.x() - r, pos.y() - r, 2 * r, 2 * r).toAlignedRect()

    # ------------------------------------------------------------ gestures
    def _begin(self, pos: QPointF, gpos: QPointF, pressure: float, eraser: bool) -> None:
        tool = "eraser" if eraser else self.tool
        if tool == "pan":
            self._panning = True
            self._pan_global = QPointF(gpos)
            if self.scroll is not None:
                self._pan_scroll = (
                    self.scroll.horizontalScrollBar().value(),
                    self.scroll.verticalScrollBar().value(),
                )
            self.setCursor(Qt.ClosedHandCursor)
            return

        hit = self.pdf_at(pos)
        if hit is None:
            return
        page, x, y = hit

        if tool == "eraser":
            self._erase_pre = self._snapshot()
            self._erasing = True
            self._erase_dirty = False
            self._erase_at(page, x, y)
            return

        self._push_undo()
        stroke = Stroke(
            page=page,
            color=self.color,
            width=self.width,
            tool="highlighter" if tool == "highlighter" else "pen",
            dynamic=self.dynamic,
            opacity=0.34 if tool == "highlighter" else 1.0,
        )
        stroke.points = [(x, y, pressure)]
        self._live = stroke
        self.update()

    def _move(self, pos: QPointF, gpos: QPointF, pressure: float) -> None:
        if self._panning:
            if self.scroll is None:
                return
            delta = gpos - self._pan_global
            self.scroll.horizontalScrollBar().setValue(int(self._pan_scroll[0] - delta.x()))
            self.scroll.verticalScrollBar().setValue(int(self._pan_scroll[1] - delta.y()))
            return

        if self._erasing:
            hit = self.pdf_at(pos)
            if hit is not None:
                self._erase_at(*hit)
            return

        stroke = self._live
        if stroke is None:
            return
        hit = self.pdf_at(pos)
        if hit is not None and hit[0] == stroke.page:
            x, y = hit[1], hit[2]
        else:
            rect = self.page_rect(stroke.page)
            x = min(max((pos.x() - rect.left()) / self.zoom, 0.0), self.doc.pages[stroke.page].width)
            y = min(max((pos.y() - rect.top()) / self.zoom, 0.0), self.doc.pages[stroke.page].height)

        last = stroke.points[-1]
        min_step = 0.35
        if (x - last[0]) ** 2 + (y - last[1]) ** 2 < min_step * min_step:
            return
        stroke.points.append((x, y, pressure))
        self.update()

    def _end(self, pos: QPointF, pressure: float) -> None:
        if self._panning:
            self._panning = False
            self._update_cursor_shape()
            return

        if self._live is not None:
            stroke = self._live.finish()
            self._live = None
            if len(stroke.points) >= 1:
                self.strokes.setdefault(stroke.page, []).append(stroke)
                self._invalidate(stroke.page)
                self.edited.emit()
            self.update()

        if self._erasing:
            self._erasing = False
            if self._erase_dirty and self._erase_pre is not None:
                self._undo.append(self._erase_pre)
                self._redo.clear()
                self.historyChanged.emit()
                self.edited.emit()
            self._erase_pre = None
            self.update()

    # -------------------------------------------------------------- eraser
    def _erase_at(self, page: int, x: float, y: float) -> None:
        items = self.strokes.get(page)
        if not items:
            return
        radius = max(2.0, self.eraser_width / 2.0)
        survivors: list[Stroke] = []
        changed = False
        for stroke in items:
            if not stroke.hit(x, y, radius):
                survivors.append(stroke)
                continue
            changed = True
            survivors.extend(stroke.erase_at(x, y, radius))
        if changed:
            if survivors:
                self.strokes[page] = survivors
            else:
                self.strokes.pop(page, None)
            self._invalidate(page)
            self._erase_dirty = True
            self.update()

    # -------------------------------------------------------------- history
    def _snapshot(self) -> dict:
        return {k: tuple(v) for k, v in self.strokes.items()}

    def _restore(self, state: dict) -> None:
        self.strokes = {k: list(v) for k, v in state.items()}

    def _push_undo(self) -> None:
        self._undo.append(self._snapshot())
        if len(self._undo) > 200:
            self._undo.pop(0)
        self._redo.clear()
        self.historyChanged.emit()

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo(self) -> None:
        if not self._undo:
            return
        self._redo.append(self._snapshot())
        self._restore(self._undo.pop())
        self._overlay_cache.clear()
        self.update()
        self.historyChanged.emit()
        self.edited.emit()

    def redo(self) -> None:
        if not self._redo:
            return
        self._undo.append(self._snapshot())
        self._restore(self._redo.pop())
        self._overlay_cache.clear()
        self.update()
        self.historyChanged.emit()
        self.edited.emit()

    def clear_page(self, page: int) -> None:
        if not self.strokes.get(page):
            return
        self._push_undo()
        self.strokes.pop(page, None)
        self._invalidate(page)
        self.update()
        self.edited.emit()

    def has_ink(self) -> bool:
        return any(self.strokes.values())

    def shift_pages(self, delta: int) -> None:
        """Re-index every stroke after pages were inserted at the front."""
        if not delta:
            return
        regrouped: dict[int, list[Stroke]] = {}
        for items in self.strokes.values():
            for stroke in items:
                stroke.page += delta
                regrouped.setdefault(stroke.page, []).append(stroke)
        self.strokes = regrouped
        # the undo history refers to the old page order, so it is no longer valid
        self._undo.clear()
        self._redo.clear()
        self._live = None
        self._overlay_cache.clear()
        self._image_cache.clear()
        self._layout_pages()
        self.historyChanged.emit()

    # --------------------------------------------------------------- cursor
    def _update_cursor_shape(self) -> None:
        if self.tool == "pan":
            self.setCursor(Qt.OpenHandCursor)
        else:
            self.setCursor(Qt.BlankCursor if self._cursor_pos is not None else Qt.CrossCursor)

    def set_tool(self, tool: str) -> None:
        self.tool = tool
        self._update_cursor_shape()
        self.update()

    def set_width(self, width: float) -> None:
        self.width = width
        if self._cursor_pos is not None:
            self.update(self._ring_rect(self._cursor_pos))

    def set_eraser_width(self, size: float) -> None:
        self.eraser_width = size
        if self._cursor_pos is not None:
            self.update(self._ring_rect(self._cursor_pos))

    def set_color(self, color: str) -> None:
        self.color = color
