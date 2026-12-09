"""Screenshots for the table-of-contents feature, plus a scripted run-through."""

from __future__ import annotations

import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from inkpen import theme  # noqa: E402
from inkpen import mainwindow as mw  # noqa: E402
from inkpen.model import Stroke  # noqa: E402
from inkpen.tocdialog import TocDialog  # noqa: E402

SHOTS = os.path.join(ROOT, "shots")
os.makedirs(SHOTS, exist_ok=True)


def squiggle(page: int, x0: float, y0: float, width: float, amp: float, colour: str, size: float) -> Stroke:
    pts = []
    for i in range(161):
        t = i / 160
        pts.append((x0 + width * t, y0 + amp * math.sin(t * 7.5), 0.3 + 0.7 * abs(math.sin(t * 3.1))))
    return Stroke(page=page, color=colour, width=size, tool="pen", dynamic=True, opacity=1.0, points=pts)


class StubDialog:
    """Accepts immediately with everything selected."""

    def __init__(self, entries, parent=None, has_bookmarks: bool = False) -> None:
        self._entries = list(entries)

    def exec(self) -> int:
        return QDialog.Accepted

    def chosen(self):
        return self._entries

    def want_page(self) -> bool:
        return True

    def want_bookmarks(self) -> bool:
        return True


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    font = QFont("Microsoft YaHei UI")
    font.setPointSize(9)
    app.setFont(font)
    app.setStyleSheet(theme.stylesheet())

    win = mw.MainWindow()
    win.setAttribute(Qt.WA_DontShowOnScreen, True)
    win.resize(1320, 880)
    win.show()
    app.processEvents()

    win.open_pdf(os.path.join(ROOT, "assets", "demo.pdf"))
    app.processEvents()
    win.canvas.strokes[0] = [squiggle(0, 84, 486, 210, 26, "#E5484D", 3.0)]
    win.canvas.strokes[1] = [squiggle(1, 90, 300, 260, 18, "#1F2430", 2.4)]
    win.canvas._overlay_cache.clear()
    win.canvas.update()
    app.processEvents()

    # 1. the toolbar with the new 目录 button
    win.grab().save(os.path.join(SHOTS, "toc_01_toolbar.png"))

    # 2. the real dialog, rendered for inspection
    entries = win.canvas.doc.headings(3)
    dialog = TocDialog(entries, win)
    dialog.setAttribute(Qt.WA_DontShowOnScreen, True)
    dialog.resize(640, 580)
    dialog.show()
    app.processEvents()
    dialog.grab().save(os.path.join(SHOTS, "toc_02_dialog.png"))
    dialog.close()

    # 3. the whole flow, with the dialog stubbed out
    before = win.canvas.doc.count
    mw.TocDialog = StubDialog  # type: ignore[assignment]
    win.generate_toc()
    app.processEvents()

    after = win.canvas.doc.count
    print("pages:", before, "->", after)
    print("status:", win.status_hint.text())
    print("strokes on pages:", sorted(win.canvas.strokes))
    print("bookmarks:", len(win.canvas.doc._doc.get_toc(simple=True)))
    print("dirty:", win._dirty, "current page:", win._current_page)

    win.thumbs.setChecked = None  # not used; keep the panel hidden for the shot
    win.grab().save(os.path.join(SHOTS, "toc_03_result.png"))

    # 4. saving must keep the ink aligned with the shifted pages
    out = os.path.join(SHOTS, "toc_saved.pdf")
    win._export(out)
    print("saved:", os.path.getsize(out), "bytes ·", win.status_hint.text())

    win.btn_thumbs.setChecked(True)
    for _ in range(60):
        app.processEvents()
        if not win.thumbs._pending:
            break
    app.processEvents()
    win.grab().save(os.path.join(SHOTS, "toc_04_thumbs.png"))

    win._dirty = False
    win.canvas.doc.close()


if __name__ == "__main__":
    main()
