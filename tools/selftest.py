"""Headless functional checks for the ink pipeline (no GUI interaction needed)."""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pymupdf  # noqa: E402
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from inkpen import theme  # noqa: E402
from inkpen.mainwindow import MainWindow, eraser_to_slider  # noqa: E402
from inkpen.model import Stroke  # noqa: E402
from inkpen.pdfdoc import PdfDocument  # noqa: E402

OUT = os.path.join(ROOT, "shots")
os.makedirs(OUT, exist_ok=True)
ok = True


def check(name: str, cond: bool, extra: str = "") -> None:
    global ok
    ok = ok and cond
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"  ({extra})" if extra else ""))


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.stylesheet())

    win = MainWindow()
    win.setAttribute(Qt.WA_DontShowOnScreen, True)
    win.resize(1320, 880)
    win.show()
    app.processEvents()

    win.open_pdf(os.path.join(ROOT, "assets", "demo.pdf"))
    app.processEvents()
    canvas = win.canvas
    check("document opened", canvas.doc is not None and canvas.doc.count == 3)

    # ---------------------------------------------------------- draw a line
    win._apply_tool("pen")
    start = canvas.canvas_pos(0, 100, 500).toPoint()
    end = canvas.canvas_pos(0, 400, 500).toPoint()
    QTest.mousePress(canvas, Qt.LeftButton, Qt.NoModifier, start)
    for i in range(1, 21):
        p = QPoint(start.x() + (end.x() - start.x()) * i // 20, start.y())
        QTest.mouseMove(canvas, p)
    QTest.mouseRelease(canvas, Qt.LeftButton, Qt.NoModifier, end)
    app.processEvents()

    strokes = canvas.strokes.get(0, [])
    check("stroke committed", len(strokes) == 1, f"{len(strokes)} strokes")
    check("stroke densified", strokes and len(strokes[0].points) > 40, f"{len(strokes[0].points) if strokes else 0} pts")
    check("undo enabled", canvas.can_undo())

    # ------------------------------------------------------------- erasing
    win._apply_tool("eraser")
    win.width_slider.setValue(20)
    pen_width = round(canvas.width, 2)
    win.eraser_slider.setValue(eraser_to_slider(14.0))
    check("eraser size is its own setting",
          abs(round(canvas.width, 2) - pen_width) < 1e-9 and abs(canvas.eraser_width - 14.0) < 0.35,
          f"pen {canvas.width:.2f} / eraser {canvas.eraser_width:.2f}")
    win.width_slider.setValue(60)
    check("pen width leaves eraser alone", abs(canvas.eraser_width - 14.0) < 0.35,
          f"eraser {canvas.eraser_width:.2f}")
    win.width_slider.setValue(20)
    mid = canvas.canvas_pos(0, 250, 500).toPoint()
    QTest.mousePress(canvas, Qt.LeftButton, Qt.NoModifier, mid)
    QTest.mouseMove(canvas, QPoint(mid.x(), mid.y() + 2))
    QTest.mouseRelease(canvas, Qt.LeftButton, Qt.NoModifier, mid)
    app.processEvents()
    after_erase = canvas.strokes.get(0, [])
    check("eraser splits stroke", len(after_erase) == 2, f"{len(after_erase)} pieces")

    canvas.undo()
    check("undo restores single stroke", len(canvas.strokes.get(0, [])) == 1)
    canvas.redo()
    check("redo re-applies erase", len(canvas.strokes.get(0, [])) == 2)

    # ------------------------------------------------------- width mapping
    s = Stroke(page=0, color="#000000", width=4.0, dynamic=True,
               points=[(0, 0, 0.1), (10, 0, 1.0)])
    thin, thick = s.width_at(0.1), s.width_at(1.0)
    check("pressure changes width", thick > thin * 2, f"{thin:.2f} -> {thick:.2f}")
    s.dynamic = False
    check("pressure can be disabled", abs(s.width_at(0.1) - s.width_at(1.0)) < 1e-9)

    # --------------------------------------------------------------- export
    target = os.path.join(OUT, "selftest.pdf")
    canvas.doc.export(target, canvas.strokes)
    check("export wrote file", os.path.getsize(target) > 1000, f"{os.path.getsize(target)} bytes")
    doc = pymupdf.open(target)
    page = doc[0]
    check("text layer preserved", len(page.get_text()) > 200, f"{len(page.get_text())} chars")
    check("vector ink written", len(page.get_drawings()) >= 2, f"{len(page.get_drawings())} drawings")
    doc.close()

    # ------------------------------------------------------- rotated pages
    src = pymupdf.open()
    pg = src.new_page(width=400, height=600)
    pg.set_rotation(90)
    tmp = os.path.join(OUT, "rotated.pdf")
    src.save(tmp)
    src.close()

    pdf = PdfDocument(tmp)
    check("rotated page rect swapped", abs(pdf.pages[0].width - 600) < 1 and abs(pdf.pages[0].height - 400) < 1,
          f"{pdf.pages[0].width}x{pdf.pages[0].height}")
    ink = Stroke(page=0, color="#000000", width=8.0, dynamic=False,
                 points=[(80, 200, 1.0), (520, 200, 1.0)])
    out_rot = os.path.join(OUT, "rotated-ink.pdf")
    pdf.export(out_rot, {0: [ink]})
    pdf.close()

    check_doc = pymupdf.open(out_rot)
    pix = check_doc[0].get_pixmap(dpi=72)
    hit = pix.pixel(300, 200)
    miss = pix.pixel(300, 60)
    check("ink lands at display coords on rotated page", sum(hit) < 200, f"hit={hit} miss={miss}")
    check_doc.close()

    # ------------------------------------------------ no holes when folding
    fold = Stroke(page=0, color="#000000", width=14.0, dynamic=False,
                  points=[(120 + i * 2.0, 300.0, 1.0) for i in range(91)]
                         + [(300 - i * 2.0, 307.0, 1.0) for i in range(86)])
    hole_doc = os.path.join(OUT, "fold.pdf")
    base = pymupdf.open()
    base.new_page(width=595, height=842)
    base_path = os.path.join(OUT, "fold-base.pdf")
    base.save(base_path)
    base.close()
    pdf_fold = PdfDocument(base_path)
    pdf_fold.export(hole_doc, {0: [fold]})
    pdf_fold.close()
    pix = pymupdf.open(hole_doc)[0].get_pixmap(dpi=150)
    scale = 150 / 72.0
    inside = pix.pixel(int(200 * scale), int(303 * scale))
    outside = pix.pixel(int(200 * scale), int(280 * scale))
    check("overlapping ink stays solid", sum(inside) < 200, f"inside={inside}")
    check("no ink outside the stroke", sum(outside) > 700, f"outside={outside}")

    # ------------------------------------ annotations remain editable on reopen
    rt = os.path.join(OUT, "roundtrip.pdf")
    baseline = len(pymupdf.open(os.path.join(ROOT, "assets", "demo.pdf"))[0].get_drawings())
    doc_a = PdfDocument(os.path.join(ROOT, "assets", "demo.pdf"))
    doc_a.export(rt, {0: [Stroke(page=0, color="#E5484D", width=3.0,
                                 points=[(100 + i * 4.0, 400.0, 0.8) for i in range(40)])]})
    doc_a.close()

    doc_b = PdfDocument(rt)
    loaded = doc_b.load_strokes()
    check("saved ink is editable again", sum(len(v) for v in loaded.values()) == 1,
          f"{sum(len(v) for v in loaded.values())} strokes")
    check("baked-in copy hidden while editing",
          len(doc_b._doc[0].get_drawings()) == baseline,
          f"{len(doc_b._doc[0].get_drawings())} vs baseline {baseline}")
    raw = pymupdf.open(rt)
    check("ink still visible to other viewers", len(raw[0].get_drawings()) > baseline,
          f"{len(raw[0].get_drawings())} drawings, baseline {baseline}")
    raw.close()

    rt2 = os.path.join(OUT, "roundtrip-erased.pdf")
    doc_b.export(rt2, {})
    doc_b.close()
    raw2 = pymupdf.open(rt2)
    check("erasing after save really removes the ink",
          len(raw2[0].get_drawings()) == baseline,
          f"{len(raw2[0].get_drawings())} drawings, baseline {baseline}")
    check("original text untouched", len(raw2[0].get_text()) > 200)
    raw2.close()

    # ------------------------------------------- save writes back in place
    import shutil

    inplace = os.path.join(OUT, "inplace.pdf")
    shutil.copy(os.path.join(ROOT, "assets", "demo.pdf"), inplace)
    before_size = os.path.getsize(inplace)
    before_drawings = len(pymupdf.open(inplace)[0].get_drawings())

    win._dirty = False  # avoid the "save first?" prompt
    win.open_pdf(inplace)
    win.canvas.strokes[0] = [Stroke(page=0, color="#000000", width=3.0, dynamic=False,
                                    points=[(100.0, 100.0, 1.0), (300.0, 200.0, 1.0)])]
    win.canvas._overlay_cache.clear()
    win._dirty = True
    saved = win.save()

    check("save returns success", saved)
    check("original file was rewritten", os.path.getsize(inplace) != before_size,
          f"{before_size} -> {os.path.getsize(inplace)}")
    after = pymupdf.open(inplace)
    check("ink landed in the original file", len(after[0].get_drawings()) > before_drawings,
          f"{before_drawings} -> {len(after[0].get_drawings())}")
    after.close()
    leftovers = [f for f in os.listdir(OUT) if f.startswith("inplace") and f != "inplace.pdf"]
    check("no extra copy left behind", not leftovers, str(leftovers))
    check("document path unchanged", os.path.normcase(win.canvas.doc.path) == os.path.normcase(inplace))

    win.canvas.doc.close()
    print("\nRESULT:", "ALL PASS" if ok else "FAILURES PRESENT")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
