"""Build the sample PDF that ships with the app."""

from __future__ import annotations

import os

import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "assets", "demo.pdf")

INK = (0.13, 0.15, 0.19)
SOFT = (0.42, 0.46, 0.53)
ACCENT = (0.24, 0.43, 0.96)
RULE = (0.88, 0.90, 0.93)

FONT = pymupdf.Font("cjk")
BOLD = pymupdf.Font("cjk")


def text(page, x, y, s, size=10.5, color=INK, font=None):
    tw = pymupdf.TextWriter(page.rect)
    tw.append((x, y), s, font=font or FONT, fontsize=size)
    tw.write_text(page, color=color)


def line(page, x0, y0, x1, y1, color=RULE, width=0.8):
    page.draw_line(pymupdf.Point(x0, y0), pymupdf.Point(x1, y1), color=color, width=width)


def wrap(page, x, y, s, size=10.5, width=470, leading=17, color=INK):
    """Very small CJK-aware wrapper: break by character count."""
    per_line = max(8, int(width / (size * 1.02)))
    lines = []
    for paragraph in s.split("\n"):
        while len(paragraph) > per_line:
            cut = paragraph[:per_line]
            lines.append(cut)
            paragraph = paragraph[per_line:]
        lines.append(paragraph)
    for i, row in enumerate(lines):
        text(page, x, y + i * leading, row, size, color)
    return y + len(lines) * leading


def page_one(doc):
    page = doc.new_page(width=595, height=842)
    text(page, 56, 90, "手写批注演示文档", 24, INK)
    text(page, 56, 116, "InkPen PDF · 用数位板在 PDF 上直接写画", 10.5, SOFT)
    line(page, 56, 132, 539, 132, ACCENT, 1.4)

    y = 168
    text(page, 56, y, "一、这份文件用来做什么", 13.5, INK)
    y += 26
    y = wrap(
        page,
        56,
        y,
        "打开这份示例后，可以直接用数位板、触控笔或鼠标在纸面上书写。笔迹会跟随压力变化粗细，"
        "荧光笔可以压在半透明色块上突出重点，橡皮擦能精确擦掉笔画的任意一段。",
        10.5,
    )
    y += 26
    text(page, 56, y, "二、值得试一试的几件事", 13.5, INK)
    y += 24
    for item in (
        "1. 用钢笔在下面的空白处写几个字，感受笔锋的粗细变化。",
        "2. 换成荧光笔，把第三段的重点句子涂出来。",
        "3. 用橡皮擦在刚才的笔迹中间擦一刀，看看笔画被切开的效果。",
        "4. 按 Ctrl+S 保存，再用其它阅读器打开，文字依然可以选中和搜索。",
    ):
        y = wrap(page, 62, y, item, 10.5, width=460, leading=18) + 6

    y += 18
    page.draw_rect(pymupdf.Rect(56, y, 539, y + 150), color=RULE, width=0.9, dashes="[3 3] 0")
    text(page, 70, y + 22, "在这里试写：", 9.5, SOFT)
    return page


def page_two(doc):
    page = doc.new_page(width=595, height=842)
    text(page, 56, 92, "会议纪要", 18, INK)
    text(page, 56, 114, "2026-12-08 · 产品评审", 9.5, SOFT)
    line(page, 56, 128, 539, 128)

    y = 156
    text(page, 56, y, "结论", 12.5, ACCENT)
    y += 22
    y = wrap(page, 56, y, "本轮评审通过批注工具的交互方案，优先保证书写延迟低于 16ms，并保留矢量导出能力。", 10.5)
    y += 24

    text(page, 56, y, "待办", 12.5, ACCENT)
    y += 22
    rows = [
        ("负责人", "事项", "截止"),
        ("林舟", "压感笔迹平滑算法调优", "12/12"),
        ("陈见", "橡皮擦局部擦除的撤销栈", "12/13"),
        ("苏黎", "导出文件的体积压缩", "12/15"),
    ]
    col = [56, 150, 420, 539]
    for i, row in enumerate(rows):
        top = y + i * 26
        if i == 0:
            page.draw_rect(pymupdf.Rect(56, top - 15, 539, top + 9), color=None, fill=(0.96, 0.97, 0.99))
        for j, cell in enumerate(row):
            text(page, col[j] + 8, top, cell, 9.5, SOFT if i == 0 else INK)
        line(page, 56, top + 9, 539, top + 9)
    y += len(rows) * 26 + 20

    text(page, 56, y, "备注", 12.5, ACCENT)
    y += 22
    wrap(page, 56, y, "以上排期不含测试与灰度时间，如遇阻塞会在每周例会上同步。", 10.5)
    return page


def page_three(doc):
    page = doc.new_page(width=595, height=842)
    text(page, 56, 92, "附录：条款摘录", 18, INK)
    line(page, 56, 112, 539, 112)
    body = (
        "第一条 本协议所称“文档”，指用户通过本工具打开并进行手写标注的 PDF 文件。\n"
        "第二条 标注内容以矢量图形方式写入文档，不改变原有文字层，因此原文依旧可以被选中、复制与检索。\n"
        "第三条 用户对标注内容享有完整权利，本工具不上传、不分析任何文档内容。\n"
        "第四条 保存时如选择覆盖原文件，将先写入临时文件再替换，避免中途失败导致文档损坏。\n"
        "第五条 本工具支持数位板压感输入；未连接数位板时，使用鼠标或触控板同样可以完成标注。"
    )
    wrap(page, 56, 150, body, 10.5, width=470, leading=22)
    return page


def main() -> None:
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    doc = pymupdf.open()
    page_one(doc)
    page_two(doc)
    page_three(doc)
    doc.set_metadata({"title": "手写批注演示文档", "author": "InkPen PDF"})
    doc.save(OUT, garbage=3, deflate=True)
    doc.close()
    print("wrote", OUT, os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main()
