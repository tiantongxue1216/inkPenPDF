"""PDF document wrapper: page rendering, thumbnails, vector export and ink round-trip.

Saved annotations are written as vector art *and* as a compact JSON payload inside
the PDF itself (catalog key ``InkPenInk``). The art lives in its own content
streams, tagged with a magic comment, so the next time the file is opened the app
can drop the baked-in copy and hand the strokes back to the editor — which is what
makes notes erasable after a save.
"""

from __future__ import annotations

import json
import os
import tempfile

import pymupdf
from PySide6.QtGui import QImage

from .model import Stroke, hex_to_rgb

INK_MAGIC = b"%InkPenPDF-ink-layer\n"
CATALOG_KEY = "InkPenInk"


class PageInfo:
    __slots__ = ("index", "width", "height", "rotation")

    def __init__(self, index: int, width: float, height: float, rotation: int) -> None:
        self.index = index
        self.width = width
        self.height = height
        self.rotation = rotation


class PdfDocument:
    """Keeps the file in memory so the source is never locked on Windows."""

    def __init__(self, path: str) -> None:
        self.path = os.path.abspath(path)
        with open(self.path, "rb") as fh:
            self._data = fh.read()
        self._doc = pymupdf.open(stream=self._data, filetype="pdf")
        if self._doc.needs_pass:
            self._doc.close()
            raise ValueError("该 PDF 已加密，需要密码才能打开")
        if self._doc.page_count == 0:
            self._doc.close()
            raise ValueError("该 PDF 没有任何页面")
        self.pages: list[PageInfo] = []
        for i, page in enumerate(self._doc):
            r = page.rect
            self.pages.append(PageInfo(i, float(r.width), float(r.height), int(page.rotation)))

        self.ink_payload = self._read_payload()
        self._ink_strokes: dict[int, list[Stroke]] = {}
        if self.ink_payload:
            parsed = self._parse_strokes(self.ink_payload)
            if parsed is None:
                # unreadable payload: keep the baked-in art rather than risk
                # stripping annotations we cannot redraw
                self.ink_payload = None
            else:
                self._ink_strokes = parsed
                # the strokes are editable again, so hide the baked-in copy
                for page in self._doc:
                    _strip_ink(self._doc, page)

    # ------------------------------------------------------------------ info
    @property
    def count(self) -> int:
        return len(self.pages)

    def page(self, index: int) -> PageInfo:
        return self.pages[index]

    def close(self) -> None:
        try:
            self._doc.close()
        except Exception:
            pass

    # ------------------------------------------------------------- ink data
    def _read_payload(self) -> bytes | None:
        try:
            kind, value = self._doc.xref_get_key(self._doc.pdf_catalog(), CATALOG_KEY)
            if kind != "xref":
                return None
            xref = int(value.split()[0])
            return self._doc.xref_stream(xref) or None
        except Exception:
            return None

    def load_strokes(self) -> dict[int, list[Stroke]]:
        """Recover the editable strokes stored by a previous save."""
        return {k: list(v) for k, v in self._ink_strokes.items()}

    def _parse_strokes(self, payload_bytes: bytes) -> dict[int, list[Stroke]] | None:
        try:
            payload = json.loads(payload_bytes.decode("utf-8"))
        except Exception:
            return None
        if not isinstance(payload, dict) or "strokes" not in payload:
            return None
        out: dict[int, list[Stroke]] = {}
        for item in payload.get("strokes", []):
            raw = item.get("points") or []
            if len(raw) < 1:
                continue
            try:
                points = [(float(a), float(b), float(c)) for a, b, c in raw]
                page = int(item.get("page", 0))
            except Exception:
                continue
            if page < 0 or page >= self.count:
                continue
            stroke = Stroke(
                page=page,
                color=str(item.get("color", "#1F2430")),
                width=float(item.get("width", 2.0)),
                tool=str(item.get("tool", "pen")),
                dynamic=bool(item.get("dynamic", True)),
                opacity=float(item.get("opacity", 1.0)),
                points=points,
            )
            out.setdefault(page, []).append(stroke)
        return out

    # --------------------------------------------------------------- render
    def render(self, index: int, zoom: float, dpr: float = 1.0) -> QImage:
        page = self._doc[index]
        scale = max(0.05, zoom) * max(1.0, dpr)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
        img.setDevicePixelRatio(dpr)
        return img

    def thumbnail(self, index: int, height: int = 150) -> QImage:
        page = self._doc[index]
        rect = page.rect
        if rect.height <= 0:
            return QImage()
        scale = height / rect.height
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        return QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()

    # ------------------------------------------------------------ contents
    def headings(self, max_level: int = 3):
        """Detected heading candidates, in document order."""
        from .toc import detect_headings

        return detect_headings(self._doc, max_level)

    def has_bookmarks(self) -> bool:
        try:
            return bool(self._doc.get_toc(simple=True))
        except Exception:
            return False

    def add_toc(self, headings, make_page: bool = True, make_bookmarks: bool = True) -> int:
        """Insert a table-of-contents page and/or PDF bookmarks.

        Returns the number of pages inserted at the front. The document stays in
        memory: the caller re-indexes the canvas strokes by the returned offset
        and then saves as usual, so the ink and the new page order are written
        in a single pass.
        """
        if not headings:
            return 0
        from .toc import build_toc_pages

        work = pymupdf.open(stream=self._data, filetype="pdf")
        try:
            if self.ink_payload:
                # the baked-in art would keep the old page order; the editable
                # strokes are redrawn on export anyway
                for page in work:
                    _strip_ink(work, page)
            added = build_toc_pages(work, headings) if make_page else 0
            if make_bookmarks:
                _write_bookmarks(work, headings, added)
            data = work.tobytes(garbage=3, deflate=True)
        finally:
            try:
                work.close()
            except Exception:
                pass

        fresh = pymupdf.open(stream=data, filetype="pdf")
        pages: list[PageInfo] = []
        for i, page in enumerate(fresh):
            r = page.rect
            pages.append(PageInfo(i, float(r.width), float(r.height), int(page.rotation)))

        try:
            self._doc.close()
        except Exception:
            pass
        self._data = data
        self._doc = fresh
        self.pages = pages
        self.ink_payload = self._read_payload()
        # stroke indices are stale from here on; the window owns the live set
        self._ink_strokes = {}
        return added

    # --------------------------------------------------------------- export
    def export(self, out_path: str, strokes_by_page: dict[int, list[Stroke]], progress=None) -> None:
        """Flatten every stroke into the PDF as vector art (text stays selectable)."""
        out_path = os.path.abspath(out_path)
        src = pymupdf.open(stream=self._data, filetype="pdf")
        temp_target: str | None = None
        try:
            if self.ink_payload:
                # drop the previous ink layer before painting the current one
                for page in src:
                    _strip_ink(src, page)

            pages = [i for i in sorted(strokes_by_page) if strokes_by_page.get(i)]
            for done, index in enumerate(pages):
                if progress:
                    progress(done, len(pages))
                if index < 0 or index >= src.page_count:
                    continue
                _paint_page(src, src[index], strokes_by_page[index])

            _write_payload(src, strokes_by_page, self.count)

            # Overwriting the file we opened: write beside it first, then swap it
            # in atomically, so a failure halfway never leaves a broken document.
            same_file = os.path.exists(out_path) and os.path.samefile(out_path, self.path)
            target = out_path
            if same_file:
                folder = os.path.dirname(out_path) or "."
                fd, target = tempfile.mkstemp(prefix=".inkpen-", suffix=".pdf", dir=folder)
                os.close(fd)
                temp_target = target
            try:
                src.save(target, garbage=3, deflate=True)
            finally:
                try:
                    src.close()
                except Exception:
                    pass
            if same_file:
                os.replace(target, out_path)
                temp_target = None
        finally:
            try:
                src.close()
            except Exception:
                pass
            if temp_target and os.path.exists(temp_target):
                try:
                    os.remove(temp_target)
                except Exception:
                    pass


# --------------------------------------------------------------------- ink
def _write_bookmarks(doc, headings, offset: int) -> None:
    """Replace the outline with the detected headings, shifted past the TOC page."""
    entries: list[list] = []
    prev = 1
    for heading in headings:
        title = (heading.text or "").strip()
        if not title:
            continue
        # a level may never skip more than one step, and must start at 1
        level = 1 if not entries else max(1, min(int(heading.level), prev + 1, 6))
        prev = level
        target = max(1, min(int(heading.page) + offset + 1, doc.page_count))
        entries.append([level, title, target])
    if not entries:
        return
    try:
        doc.set_toc(entries)
    except Exception:
        pass


def _paint_page(doc, page, strokes: list[Stroke]) -> None:
    if not strokes:
        return
    derot = page.derotation_matrix
    before = set(page.get_contents())

    # Solid strokes of the same colour can share one content stream; translucent
    # ones stay separate so overlaps build up exactly like they do on screen.
    solid: dict[str, list[Stroke]] = {}
    for stroke in strokes:
        if stroke.opacity >= 0.999:
            solid.setdefault(stroke.color, []).append(stroke)
        else:
            _fill_shape(page, [stroke], derot)
    for items in solid.values():
        _fill_shape(page, items, derot)

    for xref in page.get_contents():
        if xref in before:
            continue
        try:
            data = doc.xref_stream(xref)
        except Exception:
            continue
        if data and not data.startswith(INK_MAGIC):
            doc.update_stream(xref, INK_MAGIC + data, compress=True)


def _fill_shape(page, strokes: list[Stroke], derot) -> None:
    shape = page.new_shape()
    drew = False
    for stroke in strokes:
        for poly in stroke.fill_polygons():
            if len(poly) < 3:
                continue
            shape.draw_polyline([pymupdf.Point(x, y) * derot for x, y in poly])
            drew = True
    if not drew:
        return
    shape.finish(
        fill=hex_to_rgb(strokes[0].color),
        color=None,
        closePath=True,
        fill_opacity=float(strokes[0].opacity),
        even_odd=False,
    )
    shape.commit()


def _is_ink_stream(doc, xref: int) -> bool:
    try:
        data = doc.xref_stream(xref)
    except Exception:
        return False
    return bool(data) and data.startswith(INK_MAGIC)


def _strip_ink(doc, page) -> None:
    try:
        xrefs = page.get_contents()
    except Exception:
        return
    if not xrefs:
        return
    keep = [x for x in xrefs if not _is_ink_stream(doc, x)]
    if len(keep) == len(xrefs):
        return
    try:
        if keep:
            doc.xref_set_key(page.xref, "Contents", "[" + " ".join(f"{x} 0 R" for x in keep) + "]")
        else:
            doc.xref_set_key(page.xref, "Contents", "[]")
    except Exception:
        pass


def _write_payload(doc, strokes_by_page: dict[int, list[Stroke]], page_count: int) -> None:
    strokes = []
    for index in sorted(strokes_by_page):
        for s in strokes_by_page[index]:
            if not s.points:
                continue
            strokes.append(
                {
                    "page": int(s.page),
                    "color": s.color,
                    "width": round(float(s.width), 3),
                    "tool": s.tool,
                    "dynamic": bool(s.dynamic),
                    "opacity": round(float(s.opacity), 3),
                    "points": [[round(p[0], 2), round(p[1], 2), round(p[2], 3)] for p in s.points],
                }
            )
    payload = {"app": "InkPenPDF", "version": 1, "pages": page_count, "strokes": strokes}
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    try:
        xref = doc.get_new_xref()
        doc.update_object(xref, "<<>>")
        doc.update_stream(xref, raw, compress=True)
        doc.xref_set_key(doc.pdf_catalog(), CATALOG_KEY, f"{xref} 0 R")
    except Exception:
        pass
