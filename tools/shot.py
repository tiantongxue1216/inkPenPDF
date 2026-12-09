"""Offscreen render of the UI, used to eyeball the layout while building."""

from __future__ import annotations

import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from inkpen import theme  # noqa: E402
from inkpen.mainwindow import MainWindow  # noqa: E402
from inkpen.model import Stroke  # noqa: E402

SHOTS = os.path.join(ROOT, "shots")
os.makedirs(SHOTS, exist_ok=True)


def squiggle(page: int, x0: float, y0: float, width: float, amp: float, colour: str,
             size: float, phase: float = 0.0, highlighter: bool = False) -> Stroke:
    pts = []
    steps = 160
    for i in range(steps + 1):
        t = i / steps
        x = x0 + width * t
        y = y0 + amp * math.sin(t * 7.5 + phase) * (0.35 + 0.65 * math.sin(math.pi * t))
        pressure = 0.25 + 0.75 * abs(math.sin(t * 3.1 + 0.6))
        pts.append((x, y, pressure))
    return Stroke(
        page=page,
        color=colour,
        width=size,
        tool="highlighter" if highlighter else "pen",
        dynamic=True,
        opacity=0.34 if highlighter else 1.0,
        points=pts,
    )


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    font = QFont("Microsoft YaHei UI")
    font.setPointSize(9)
    app.setFont(font)
    app.setStyleSheet(theme.stylesheet())

    win = MainWindow()
    win.setAttribute(Qt.WA_DontShowOnScreen, True)
    win.resize(1320, 880)
    win.show()
    app.processEvents()
    print("window:", win.size(), "viewport:", win.scroll.viewport().size())
    win.grab().save(os.path.join(SHOTS, "01_welcome.png"))

    win.open_pdf(os.path.join(ROOT, "assets", "demo.pdf"))
    app.processEvents()

    # a little hand-written content on page 1
    win.canvas.strokes[0] = [
        squiggle(0, 58, 196, 452, 3.2, "#F2A33C", 9.0, highlighter=True),
        squiggle(0, 84, 486, 210, 26, "#1F2430", 3.0, phase=0.4),
        squiggle(0, 84, 516, 150, 12, "#E5484D", 2.2, phase=1.9),
        Stroke(page=0, color="#1F2430", width=1.8, tool="pen", dynamic=True,
               points=[(84 + i * 1.6, 546 + 16 * math.sin(i / 9.0), 0.4 + 0.6 * abs(math.sin(i / 7.0)))
                       for i in range(120)]),
    ]
    win.canvas._overlay_cache.clear()
    win.canvas.update()
    zoom = win.canvas.zoom
    win.scroll.verticalScrollBar().setValue(int(win.canvas.page_rect(0).top() + 330 * zoom))
    app.processEvents()
    win.grab().save(os.path.join(SHOTS, "02_canvas.png"))

    win.btn_thumbs.setChecked(True)
    for _ in range(40):
        app.processEvents()
        if not win.thumbs._pending:
            break
        import time
        time.sleep(0.01)
    app.processEvents()
    win.grab().save(os.path.join(SHOTS, "03_thumbs.png"))

    win._set_zoom(1.0)
    win.scroll.verticalScrollBar().setValue(int(win.canvas.page_rect(0).top() + 100))
    app.processEvents()
    win.grab().save(os.path.join(SHOTS, "04_zoom.png"))

    win._export(os.path.join(SHOTS, "exported.pdf"))
    print("exported:", os.path.getsize(os.path.join(SHOTS, "exported.pdf")), "bytes")
    win.canvas.doc.close()


if __name__ == "__main__":
    main()
