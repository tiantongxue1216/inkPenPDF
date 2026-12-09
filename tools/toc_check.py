"""Headless check for the table-of-contents feature.

Runs detection, writes a contents page plus bookmarks, saves the file, reopens
it and verifies that the page count, the ink positions and the outline all
survived. Renders the new page to ``shots/toc_*.png`` so the layout can be
eyeballed.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pymupdf  # noqa: E402

from inkpen.model import Stroke  # noqa: E402
from inkpen.pdfdoc import PdfDocument  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "shots")
FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def main() -> int:
    os.makedirs(SHOTS, exist_ok=True)
    workdir = tempfile.mkdtemp(prefix="inkpen-toc-")
    target = os.path.join(workdir, "demo.pdf")
    shutil.copy(os.path.join(ROOT, "assets", "demo.pdf"), target)

    doc = PdfDocument(target)
    original_pages = doc.count
    original_w, original_h = doc.page(0).width, doc.page(0).height

    # an ink stroke on page 1, at a known spot, to prove re-indexing works
    mark = Stroke(
        page=1,
        color="#E5484D",
        width=6.0,
        tool="pen",
        dynamic=False,
        opacity=1.0,
        points=[(120 + 8 * i, 300 + 3 * i, 1.0) for i in range(12)],
    ).finish()
    strokes = {1: [mark]}

    entries = doc.headings(3)
    check("headings detected", len(entries) >= 5, f"{len(entries)} 条")
    check("first heading is level 1", entries[0].level == 1, f"level={entries[0].level}")
    levels = [h.level for h in entries]
    check("no level jumps", all(b - a <= 1 for a, b in zip(levels, levels[1:])), str(levels))

    added = doc.add_toc(entries, make_page=True, make_bookmarks=True)
    check("one contents page inserted", added == 1, f"added={added}")
    check("page count grew", doc.count == original_pages + added, f"{doc.count}")

    # strokes must be re-indexed by the caller, exactly like the window does
    for items in strokes.values():
        for s in items:
            s.page += added
    strokes = {1 + added: strokes[1]}

    # render the new first page for a visual check
    img = doc.render(0, 1.6, 1.0)
    img.save(os.path.join(SHOTS, "toc_page.png"))
    check("contents page renders", not img.isNull(), f"{img.width()}x{img.height()}")

    out = os.path.join(workdir, "with-toc.pdf")
    doc.export(out, strokes)
    doc.close()

    fresh = PdfDocument(out)
    check("saved page count matches", fresh.count == original_pages + 1, f"{fresh.count}")

    text = fresh._doc[0].get_text()
    check("contents page carries the caption", "目录" in text, text.strip().splitlines()[0][:20])
    check("contents page lists a heading", any(h.text[:6] in text for h in entries))
    check("page numbers are offset", str(original_pages + 1) in text)

    toc = fresh._doc.get_toc(simple=True)
    check("bookmarks written", len(toc) == len(entries), f"{len(toc)} 条")
    check("bookmark levels valid", all(1 <= row[0] <= 6 for row in toc))
    first_target = toc[0][2]
    check("first bookmark points past the contents page", first_target == 1 + added, str(first_target))

    restored = fresh.load_strokes()
    check("ink survived the insert", 1 + added in restored, str(sorted(restored)))
    if restored:
        stroke = restored[1 + added][0]
        xs = [p[0] for p in stroke.points]
        check("ink keeps its page coordinates", 118 < min(xs) < 122, f"x0={min(xs):.1f}")

    # the geometry of the original pages must be untouched
    check("page size unchanged", abs(fresh.page(1).width - original_w) < 0.5 and abs(fresh.page(1).height - original_h) < 0.5)
    check("original text intact", "这份文件用来做什么" in fresh._doc[1].get_text())

    # re-detecting must not treat the generated page as a heading source
    again = fresh.headings(3)
    check("contents page not re-detected", all(h.page != 0 for h in again), f"{len(again)} 条")

    # bookmarks-only run should not add pages
    before = fresh.count
    added2 = fresh.add_toc(entries, make_page=False, make_bookmarks=True)
    check("bookmarks-only adds no page", added2 == 0 and fresh.count == before, f"{added2}")

    fresh.close()
    print()
    if FAILS:
        print(f"{len(FAILS)} 项失败: " + ", ".join(FAILS))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
