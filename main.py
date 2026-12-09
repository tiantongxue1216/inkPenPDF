"""Entry point for 墨笔 PDF (InkPen PDF)."""

from __future__ import annotations

import datetime
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _log_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "InkPenPDF")
    try:
        os.makedirs(path, exist_ok=True)
    except Exception:
        path = os.path.expanduser("~")
    return path


def _message_box(text: str, title: str = "墨笔 PDF") -> None:
    """Works even when Qt never got a chance to start."""
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)
    except Exception:
        try:
            print(text, file=sys.stderr)
        except Exception:
            pass


def _report(exc: BaseException) -> None:
    detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    log_path = os.path.join(_log_dir(), "crash.log")
    try:
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(f"\n===== {datetime.datetime.now():%Y-%m-%d %H:%M:%S} =====\n")
            fh.write(f"python: {sys.version}\nargv: {sys.argv}\n")
            fh.write(detail + "\n")
    except Exception:
        log_path = "(日志写入失败)"

    _message_box(
        "墨笔 PDF 启动失败。\n\n"
        f"{type(exc).__name__}: {exc}\n\n"
        f"详细信息已写入：\n{log_path}\n\n"
        "把这份日志发给我就能定位问题。"
    )


def _run() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    from inkpen import theme
    from inkpen.mainwindow import MainWindow

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("墨笔 PDF")
    app.setApplicationDisplayName("墨笔 PDF")
    app.setOrganizationName("InkPen")
    app.setStyle("Fusion")

    font = QFont("Microsoft YaHei UI")
    font.setPointSize(9)
    app.setFont(font)
    app.setStyleSheet(theme.stylesheet())

    window = MainWindow()
    window.show()

    for arg in sys.argv[1:]:
        if arg.lower().endswith(".pdf") and os.path.exists(arg):
            window.open_pdf(arg)
            break

    return app.exec()


def _selfcheck() -> int:
    """Headless smoke test: open a PDF, write ink, read it back. No GUI needed."""
    import tempfile

    lines = []
    code = 0
    try:
        from inkpen.model import Stroke
        from inkpen.pdfdoc import PdfDocument

        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        demo = os.path.join(base, "assets", "demo.pdf")
        lines.append(f"demo: {demo} exists={os.path.exists(demo)}")

        doc = PdfDocument(demo)
        lines.append(f"pages: {doc.count}")
        out = os.path.join(tempfile.gettempdir(), "inkpen-selfcheck.pdf")
        doc.export(out, {0: [Stroke(page=0, color="#000000", width=3.0,
                                     points=[(100, 100, 0.8), (200, 150, 1.0)])]})
        doc.close()
        size = os.path.getsize(out)
        lines.append(f"export: {out} {size} bytes")

        doc2 = PdfDocument(out)
        restored = sum(len(v) for v in doc2.load_strokes().values())
        lines.append(f"restored strokes: {restored}")

        # table of contents: detect, insert a page, write bookmarks
        headings = doc2.headings(3)
        pages_before = doc2.count
        added = doc2.add_toc(headings, make_page=True, make_bookmarks=True) if headings else 0
        marks = len(doc2._doc.get_toc(simple=True))
        pages_after = doc2.count
        lines.append(f"headings: {len(headings)} | toc pages: {added} | bookmarks: {marks}")
        doc2.close()

        ok = (
            size > 1000
            and restored == 1
            and added == 1
            and marks == len(headings)
            and pages_after == pages_before + 1
        )
        code = 0 if ok else 2
        lines.append("RESULT: OK" if code == 0 else "RESULT: FAILED")
    except Exception as exc:  # noqa: BLE001
        lines.append("RESULT: EXCEPTION")
        lines.append(traceback.format_exc())
        code = 3

    text = "\n".join(lines)
    print(text)
    try:
        with open(os.path.join(_log_dir(), "selfcheck.log"), "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    except Exception:
        pass
    return code


def main() -> int:
    if "--selfcheck" in sys.argv:
        return _selfcheck()
    try:
        return _run()
    except SystemExit:
        raise
    except BaseException as exc:  # noqa: BLE001 - last-resort reporter
        _report(exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
