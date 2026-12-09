"""Table of contents: heading detection, a printable TOC page, PDF bookmarks."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

import pymupdf


@dataclass
class Heading:
    page: int  # 0-based page index
    text: str
    size: float
    level: int = 1
    y: float = 0.0


#: numbering style -> outline depth
_NUMBERING: list[tuple[int, re.Pattern]] = [
    (1, re.compile(r"^\s*第\s*[一二三四五六七八九十百千零〇\d]+\s*[章篇编部]")),
    (2, re.compile(r"^\s*第\s*[一二三四五六七八九十百千零〇\d]+\s*[节讲]")),
    (2, re.compile(r"^\s*[一二三四五六七八九十]+\s*[、.．]")),
    (3, re.compile(r"^\s*[（(]\s*[一二三四五六七八九十]+\s*[）)]")),
    (4, re.compile(r"^\s*\d+\s*\.\s*\d+\s*\.\s*\d+")),
    (3, re.compile(r"^\s*\d+\s*\.\s*\d+")),
    (2, re.compile(r"^\s*\d+\s*[、.．]\s*\S")),
    (1, re.compile(r"^\s*(?:appendix|chapter|part)\b", re.IGNORECASE)),
]

_SENTENCE_END = "。，、；：,;:"


def _numbering_depth(text: str) -> int | None:
    for depth, pattern in _NUMBERING:
        if pattern.match(text):
            return depth
    return None


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


_TOC_LINE = re.compile(r"(?:[·.…\u2026]{2,}|\s)\s*\d{1,4}\s*$")
_DOT_LINE = re.compile(r"^[·.…\u2026\s]{8,}$")
_BARE_NUMBER = re.compile(r"^\s*\d{1,4}\s*$")


def _looks_like_toc(lines: list[str]) -> bool:
    """A contents page: dot leaders with trailing page numbers."""
    if sum(1 for text in lines if _DOT_LINE.match(text)) >= 4:
        return True
    if len(lines) < 6:
        return False
    hits = sum(1 for text in lines if _TOC_LINE.search(text) or _BARE_NUMBER.match(text))
    return hits >= max(6, int(len(lines) * 0.6))


def detect_headings(doc, max_level: int = 3) -> list[Heading]:
    """Guess the heading structure from font size, weight and numbering."""
    raw: list[Heading] = []
    size_weight: Counter = Counter()

    for pno in range(doc.page_count):
        page = doc[pno]
        height = page.rect.height or 1.0
        try:
            blocks = page.get_text("dict")["blocks"]
        except Exception:
            continue
        page_lines: list[str] = []
        for block in blocks:
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                spans = [s for s in line.get("spans", []) if s.get("text", "").strip()]
                if not spans:
                    continue
                text = _clean("".join(s["text"] for s in spans))
                if not text:
                    continue
                page_lines.append(text)
                size = max(float(s["size"]) for s in spans)
                bold = any("bold" in s.get("font", "").lower() or (s.get("flags", 0) & 16) for s in spans)
                y0 = float(line["bbox"][1])
                size_weight[round(size, 1)] += len(text)
                raw.append(Heading(page=pno, text=text, size=round(size, 1), y=y0))
                raw[-1].__dict__["_bold"] = bold
                raw[-1].__dict__["_height"] = height
        if _looks_like_toc(page_lines):
            # an existing contents page must not become a heading source
            raw = [h for h in raw if h.page != pno]

    if not raw:
        return []

    body = size_weight.most_common(1)[0][0] if size_weight else 10.0

    # running headers/footers repeat verbatim on many pages — drop them
    seen_pages: dict[str, set[int]] = {}
    for h in raw:
        seen_pages.setdefault(h.text, set()).add(h.page)

    candidates: list[Heading] = []
    for h in raw:
        text = h.text
        height = h.__dict__.get("_height", 842.0)
        bold = h.__dict__.get("_bold", False)
        if len(text) > 60 or len(text) < 2:
            continue
        if text[-1] in _SENTENCE_END:
            continue
        if text.replace(".", "").replace(" ", "").isdigit():
            continue
        if len(seen_pages.get(text, ())) >= 3:
            continue
        # ignore the very top / bottom strip where page furniture lives
        if h.y < height * 0.06 or h.y > height * 0.94:
            continue
        depth = _numbering_depth(text)
        big = h.size > body * 1.06
        bold_head = bold and h.size >= body * 0.98 and depth is not None and len(text) <= 30
        if not (big or bold_head):
            continue
        candidates.append(h)
        h.__dict__["_depth"] = depth

    if not candidates:
        return []

    # fall back to ranking distinct sizes when the document has no numbering
    sizes = sorted({h.size for h in candidates}, reverse=True)
    rank = {s: i + 1 for i, s in enumerate(sizes)}

    out: list[Heading] = []
    last_level = 1
    for h in candidates:
        depth = h.__dict__.get("_depth")
        level = depth if depth else rank.get(h.size, 1)
        level = max(1, min(level, max_level, last_level + 1))
        last_level = level
        out.append(Heading(page=h.page, text=h.text, size=h.size, level=level, y=h.y))
    return out


# ------------------------------------------------------------------ drawing
def _cjk_font():
    for name in ("cjk", "china-ss", "china-s"):
        try:
            return pymupdf.Font(name)
        except Exception:
            continue
    return pymupdf.Font("helv")


def _fit(font, text: str, size: float, width: float) -> str:
    if font.text_length(text, size) <= width:
        return text
    while text and font.text_length(text + "…", size) > width:
        text = text[:-1]
    return text + "…"


def build_toc_pages(src, entries: list[Heading], title: str = "目录") -> int:
    """Insert one or more TOC pages at the front of *src*; returns how many."""
    if src.page_count:
        rect = src[0].rect
        width, height = float(rect.width), float(rect.height)
    else:
        width, height = 595.0, 842.0

    font = _cjk_font()
    margin = 68.0
    top = 122.0
    line_height = 27.0
    section_gap = 7.0
    bottom = height - 92.0

    # pack the entries by their real height, so the extra air above a
    # top-level section can never push a line past the bottom margin
    usable = bottom - top
    chunks: list[list[Heading]] = []
    current: list[Heading] = []
    used = 0.0
    for entry in entries:
        advance = line_height + (section_gap if (entry.level == 1 and current) else 0.0)
        if current and used + advance > usable:
            chunks.append(current)
            current = []
            used = 0.0
            advance = line_height
        current.append(entry)
        used += advance
    if current:
        chunks.append(current)
    total = len(chunks)

    for index, chunk in enumerate(chunks):
        page = src.new_page(pno=index, width=width, height=height)
        writer = pymupdf.TextWriter(page.rect)
        caption = title if index == 0 else f"{title}（续）"
        caption_size = 21.0
        writer.append(
            ((width - font.text_length(caption, caption_size)) / 2.0, 90.0),
            caption,
            font=font,
            fontsize=caption_size,
        )
        page.draw_line(
            pymupdf.Point(margin, 106.0),
            pymupdf.Point(width - margin, 106.0),
            color=(0.18, 0.24, 0.36),
            width=1.1,
        )

        y = top
        for entry in chunk:
            top_level = entry.level == 1
            if top_level and y > top:
                y += section_gap  # a little air before a new top-level section
            indent = margin + (entry.level - 1) * 20.0
            size = 14.0 if top_level else 10.5
            available = width - margin * 2 - 56.0 - (entry.level - 1) * 20.0
            label = _fit(font, entry.text, size, available)
            writer.append((indent, y), label, font=font, fontsize=size)

            number = str(entry.page + 1 + total)
            number_width = font.text_length(number, size)
            writer.append((width - margin - number_width, y), number, font=font, fontsize=size)

            start = indent + font.text_length(label, size) + 6.0
            end = width - margin - number_width - 6.0
            if end - start > 10.0:
                dot_width = font.text_length("·", size) or 4.0
                dots = "·" * max(0, int(round((end - start) / dot_width)))
                if dots:
                    writer.append((start, y), dots, font=font, fontsize=size)
            y += line_height

        writer.write_text(page, color=(0.12, 0.14, 0.18))
    return total
