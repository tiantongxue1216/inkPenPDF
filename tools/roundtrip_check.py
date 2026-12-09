"""End-to-end check: save -> reopen -> erase -> save again (with screenshots)."""

from __future__ import annotations

import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from inkpen import theme  # noqa: E402
from inkpen.mainwindow import MainWindow  # noqa: E402
from inkpen.model import Stroke  # noqa: E402

SHOTS = os.path.join(ROOT, "shots")
OUT = os.path.join(SHOTS, "roundtrip-demo.pdf")


def build_app():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    font = QFont("Microsoft YaHei UI")
    font.setPointSize(9)
    app.setFont(font)
    app.setStyleSheet(theme.stylesheet())
    return app


def main() -> int:
    app = build_app()

    win = MainWindow()
    win.setAttribute(Qt.WA_DontShowOnScreen, True)
    win.resize(1320, 880)
    win.show()
    app.processEvents()

    # ---- 1. annotate and save
    win.open_pdf(os.path.join(ROOT, "assets", "demo.pdf"))
    app.processEvents()
    win.btn_thumbs.setChecked(True)
    win.canvas.strokes[0] = [
        Stroke(page=0, color="#1F2430", width=3.0, dynamic=True,
               points=[(80 + i * 2.0, 470 + 22 * math.sin(i / 9.0), 0.25 + 0.75 * abs(math.sin(i / 7.0)))
                       for i in range(150)]),
        Stroke(page=0, color="#E5484D", width=2.4, dynamic=True,
               points=[(80 + i * 1.6, 520 + 12 * math.cos(i / 6.0), 0.3 + 0.7 * abs(math.cos(i / 5.0)))
                       for i in range(140)]),
    ]
    win.canvas._overlay_cache.clear()
    win.canvas.update()
    win._export(OUT)
    print("saved:", os.path.getsize(OUT), "bytes")

    # ---- 2. reopen the saved file: notes must come back editable
    win2 = MainWindow()
    win2.setAttribute(Qt.WA_DontShowOnScreen, True)
    win2.resize(1320, 880)
    win2.show()
    app.processEvents()
    win2.open_pdf(OUT)
    app.processEvents()
    win2.btn_thumbs.setChecked(True)
    for _ in range(40):
        app.processEvents()
        if not win2.thumbs._pending:
            break
    total = sum(len(v) for v in win2.canvas.strokes.values())
    print("restored strokes:", total)
    win2.scroll.verticalScrollBar().setValue(int(win2.canvas.page_rect(0).top() + 380))
    app.processEvents()
    win2.grab().save(os.path.join(SHOTS, "06_reopened.png"))

    # ---- 3. erase across both strokes
    win2._apply_tool("eraser")
    win2.width_slider.setValue(46)
    start = win2.canvas.canvas_pos(0, 150, 460).toPoint()
    end = win2.canvas.canvas_pos(0, 150, 560).toPoint()
    QTest.mousePress(win2.canvas, Qt.LeftButton, Qt.NoModifier, start)
    for i in range(1, 25):
        QTest.mouseMove(win2.canvas, QPoint(start.x(), start.y() + (end.y() - start.y()) * i // 24))
    QTest.mouseRelease(win2.canvas, Qt.LeftButton, Qt.NoModifier, end)
    app.processEvents()
    print("pieces after erase:", [len(v) for v in win2.canvas.strokes.values()])
    for _ in range(60):
        app.processEvents()
        import time
        time.sleep(0.01)
    win2.grab().save(os.path.join(SHOTS, "07_erased.png"))

    win2._export(OUT)
    print("re-saved:", os.path.getsize(OUT), "bytes")

    import pymupdf

    doc = pymupdf.open(OUT)
    print("drawings on page 1:", len(doc[0].get_drawings()))
    doc.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
