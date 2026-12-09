"""Main window: chrome, tool state and the save pipeline."""

from __future__ import annotations

import math
import os
import sys

from PySide6.QtCore import QPointF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import icons, theme
from .canvas import MARGIN_X, PageCanvas
from .pdfdoc import PdfDocument
from .tocdialog import TocDialog
from .widgets import SwatchButton, ThumbList

if getattr(sys, "frozen", False):  # packaged with PyInstaller
    BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIN_WIDTH, MAX_WIDTH = 0.6, 24.0
LOG_SPAN = math.log(MAX_WIDTH / MIN_WIDTH)

#: the eraser is measured as a diameter in points and kept apart from the pen
ERASER_MIN, ERASER_MAX = 2.0, 40.0
ERASER_SPAN = math.log(ERASER_MAX / ERASER_MIN)


def width_to_slider(width: float) -> int:
    width = max(MIN_WIDTH, min(MAX_WIDTH, width))
    return int(round(100 * math.log(width / MIN_WIDTH) / LOG_SPAN))


def slider_to_width(value: int) -> float:
    return MIN_WIDTH * math.exp(LOG_SPAN * value / 100.0)


def eraser_to_slider(size: float) -> int:
    size = max(ERASER_MIN, min(ERASER_MAX, size))
    return int(round(100 * math.log(size / ERASER_MIN) / ERASER_SPAN))


def slider_to_eraser(value: int) -> float:
    return ERASER_MIN * math.exp(ERASER_SPAN * value / 100.0)


class MainWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("Root")
        self.setWindowTitle("墨笔 PDF")
        self.setWindowIcon(icons.app_icon())
        self.setAcceptDrops(True)
        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            self.resize(min(1360, max(1040, avail.width() - 120)), min(920, max(700, avail.height() - 120)))
        else:
            self.resize(1280, 860)
        self.setMinimumSize(980, 620)

        self._out_path: str | None = None
        self._dirty = False
        self._current_page = 0
        self._pen_timer = QTimer(self)
        self._pen_timer.setSingleShot(True)
        self._pen_timer.timeout.connect(self._reset_device_label)
        self._thumb_timer = QTimer(self)
        self._thumb_timer.setSingleShot(True)
        self._thumb_timer.timeout.connect(lambda: self.thumbs.refresh(self._current_page))

        self.canvas = PageCanvas()
        self._build_ui()
        self._build_shortcuts()
        self._wire()
        self._apply_tool("pen")
        self._sync_history()
        self._update_title()
        self._update_actions()
        self.status_hint.setText("打开一个 PDF 开始批注")

    # ------------------------------------------------------------------ ui
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_top_bar())
        root.addWidget(self._build_context_bar())

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.sidebar = self._build_sidebar()
        body.addWidget(self.sidebar)

        self.thumb_panel = self._build_thumb_panel()
        self.thumb_panel.setVisible(False)
        body.addWidget(self.thumb_panel)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(False)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.scroll.setWidget(self.canvas)
        self.scroll.setFocusPolicy(Qt.NoFocus)
        self.canvas.scroll = self.scroll

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_welcome())
        self.stack.addWidget(self.scroll)
        body.addWidget(self.stack, 1)
        root.addLayout(body, 1)
        root.addWidget(self._build_status_bar())

    def _build_top_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("TopBar")
        bar.setFixedHeight(58)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(16, 0, 14, 0)
        lay.setSpacing(6)

        mark = QLabel()
        mark.setPixmap(icons.app_icon(30).pixmap(30, 30))
        mark.setFixedSize(30, 30)
        name = QLabel("墨笔 PDF")
        name.setObjectName("AppName")
        sub = QLabel("手写批注")
        sub.setObjectName("AppSub")
        brand = QVBoxLayout()
        brand.setContentsMargins(0, 0, 0, 0)
        brand.setSpacing(0)
        brand.addWidget(name)
        brand.addWidget(sub)
        lay.addWidget(mark)
        lay.addSpacing(2)
        lay.addLayout(brand)
        lay.addSpacing(10)
        lay.addWidget(self._vrule())
        lay.addSpacing(4)

        self.btn_open = self._ghost("打开", "open", "打开 PDF（Ctrl+O）")
        self.btn_save = self._ghost("保存", "save", "保存到原文件（Ctrl+S）")
        self.btn_save_as = self._ghost("另存为", "save-as", "另存为新的 PDF（Ctrl+Shift+S）")
        self.btn_toc = self._ghost("目录", "toc", "识别标题并生成目录（Ctrl+T）")
        lay.addWidget(self.btn_open)
        lay.addWidget(self.btn_save)
        lay.addWidget(self.btn_save_as)
        lay.addWidget(self.btn_toc)
        lay.addSpacing(2)
        lay.addWidget(self._vrule())
        lay.addSpacing(2)
        self.btn_undo = self._ghost("", "undo", "撤销（Ctrl+Z）")
        self.btn_redo = self._ghost("", "redo", "重做（Ctrl+Y）")
        for b in (self.btn_undo, self.btn_redo):
            b.setFixedSize(36, 34)
            b.setIconSize(QSize(19, 19))
            lay.addWidget(b)

        lay.addStretch(1)

        self.btn_thumbs = self._ghost("", "thumbs", "显示页面缩略图", checkable=True)
        self.btn_thumbs.setFixedSize(36, 34)
        self.btn_thumbs.setIconSize(QSize(19, 19))
        self.btn_fit = self._ghost("", "fit", "适应宽度（Ctrl+0）")
        self.btn_fit.setFixedSize(36, 34)
        self.btn_fit.setIconSize(QSize(19, 19))
        self.btn_zoom_out = self._ghost("", "zoom-out", "缩小（Ctrl+-）")
        self.btn_zoom_out.setFixedSize(32, 34)
        self.btn_zoom_out.setIconSize(QSize(18, 18))
        self.btn_zoom_in = self._ghost("", "zoom-in", "放大（Ctrl+=）")
        self.btn_zoom_in.setFixedSize(32, 34)
        self.btn_zoom_in.setIconSize(QSize(18, 18))
        self.zoom_label = self._ghost("100%", None, "恢复 100%（Ctrl+1）")
        self.zoom_label.setFixedWidth(58)

        lay.addWidget(self.btn_thumbs)
        lay.addWidget(self.btn_fit)
        lay.addWidget(self._vrule())
        lay.addWidget(self.btn_zoom_out)
        lay.addWidget(self.zoom_label)
        lay.addWidget(self.btn_zoom_in)
        return bar

    def _build_context_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("ContextBar")
        bar.setFixedHeight(52)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(16, 0, 14, 0)
        lay.setSpacing(8)

        self.color_group = QButtonGroup(self)
        self.color_group.setExclusive(True)
        self.swatches: list[SwatchButton] = []
        lay.addWidget(self._section("墨色"))
        lay.addSpacing(2)
        for label, colour in theme.PALETTE:
            sw = SwatchButton(colour, label)
            sw.picked.connect(self._pick_colour)
            self.color_group.addButton(sw)
            self.swatches.append(sw)
            lay.addWidget(sw)
            lay.addSpacing(1)
        self.swatches[0].setChecked(True)
        self.btn_custom = self._ghost("自定义", None, "选择自定义颜色")
        self.btn_custom.setFixedHeight(30)
        lay.addSpacing(4)
        lay.addWidget(self.btn_custom)

        lay.addSpacing(6)
        lay.addWidget(self._vrule())
        lay.addSpacing(6)

        # pen width and eraser size are two independent settings
        self.width_label = self._section("画笔")
        lay.addWidget(self.width_label)
        self.width_slider = QSlider(Qt.Horizontal)
        self.width_slider.setRange(0, 100)
        self.width_slider.setValue(width_to_slider(2.4))
        self.width_slider.setFixedWidth(116)
        self.width_slider.setCursor(Qt.PointingHandCursor)
        self.width_slider.setToolTip("画笔粗细（与橡皮大小互不影响）")
        self.width_value = QLabel("2.4")
        self.width_value.setObjectName("Value")
        lay.addWidget(self.width_slider)
        lay.addWidget(self.width_value)

        lay.addSpacing(6)
        self.eraser_label = self._section("橡皮")
        lay.addWidget(self.eraser_label)
        self.eraser_slider = QSlider(Qt.Horizontal)
        self.eraser_slider.setRange(0, 100)
        self.eraser_slider.setValue(eraser_to_slider(10.0))
        self.eraser_slider.setFixedWidth(116)
        self.eraser_slider.setCursor(Qt.PointingHandCursor)
        self.eraser_slider.setToolTip("橡皮大小（与画笔粗细互不影响）")
        self.eraser_value = QLabel("10.0")
        self.eraser_value.setObjectName("Value")
        lay.addWidget(self.eraser_slider)
        lay.addWidget(self.eraser_value)

        lay.addSpacing(6)
        lay.addWidget(self._vrule())
        lay.addSpacing(6)
        self.pressure_box = QCheckBox("笔压感")
        self.pressure_box.setChecked(True)
        self.pressure_box.setToolTip("开启后，笔迹粗细随数位板压感变化")
        lay.addWidget(self.pressure_box)

        lay.addStretch(1)
        self.btn_clear = self._ghost("清空本页", "trash", "清除当前页的所有手写内容")
        self.btn_clear.setFixedHeight(30)
        lay.addWidget(self.btn_clear)
        return bar

    def _build_sidebar(self) -> QWidget:
        side = QFrame()
        side.setObjectName("SideBar")
        side.setFixedWidth(62)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(9, 12, 9, 12)
        lay.setSpacing(8)

        self.tool_group = QButtonGroup(self)
        self.tool_group.setExclusive(True)
        self.tool_buttons: dict[str, QToolButton] = {}
        tools = [
            ("pen", "pen", "钢笔  B"),
            ("highlighter", "highlighter", "荧光笔  H"),
            ("eraser", "eraser", "橡皮擦  E"),
            ("pan", "pan", "平移画布  V"),
        ]
        for key, icon_name, tip in tools:
            btn = QToolButton()
            btn.setObjectName("Tool")
            btn.setCheckable(True)
            btn.setAutoRaise(True)
            btn.setIcon(icons.icon(icon_name, icons.ICON_COLOR, 22))
            btn.setIconSize(QSize(22, 22))
            btn.setFixedSize(44, 44)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(tip)
            btn.clicked.connect(lambda _=False, k=key: self._apply_tool(k))
            self.tool_group.addButton(btn)
            self.tool_buttons[key] = btn
            lay.addWidget(btn)
            if key == "eraser":
                lay.addSpacing(4)

        lay.addStretch(1)

        self.ink_preview = QLabel()
        self.ink_preview.setFixedSize(44, 44)
        self.ink_preview.setAlignment(Qt.AlignCenter)
        self.ink_preview.setToolTip("当前笔迹预览")
        lay.addWidget(self.ink_preview)
        return side

    def _build_thumb_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("SideBar")
        panel.setFixedWidth(150)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 10, 0, 8)
        lay.setSpacing(4)
        caption = QLabel("页面")
        caption.setObjectName("Section")
        caption.setContentsMargins(14, 0, 0, 0)
        lay.addWidget(caption)
        self.thumbs = ThumbList()
        self.thumbs.pagePicked.connect(self.goto_page)
        lay.addWidget(self.thumbs, 1)
        return panel

    def _build_status_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("StatusBar")
        bar.setFixedHeight(30)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(16, 0, 16, 0)
        lay.setSpacing(12)
        self.status_page = QLabel("未打开文档")
        self.status_page.setObjectName("Status")
        self.status_hint = QLabel("打开一个 PDF 开始批注")
        self.status_hint.setObjectName("Hint")
        self.status_device = QLabel("输入设备：鼠标 / 触控笔")
        self.status_device.setObjectName("Status")
        lay.addWidget(self.status_page)
        lay.addWidget(self._vrule())
        lay.addWidget(self.status_hint)
        lay.addStretch(1)
        lay.addWidget(self.status_device)
        return bar

    def _build_welcome(self) -> QWidget:
        page = QWidget()
        page.setObjectName("Root")
        outer = QVBoxLayout(page)
        outer.setContentsMargins(40, 40, 40, 40)
        outer.addStretch(1)

        card = QFrame()
        card.setObjectName("WelcomeCard")
        card.setFixedWidth(560)
        card.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        inner = QVBoxLayout(card)
        inner.setContentsMargins(40, 38, 40, 34)
        inner.setSpacing(0)

        mark = QLabel()
        mark.setPixmap(icons.app_icon(64).pixmap(64, 64))
        mark.setFixedHeight(70)
        title = QLabel("墨笔 PDF")
        title.setObjectName("Title")
        sub = QLabel("在 PDF 上手写批注，保留矢量清晰度")
        sub.setObjectName("SubTitle")

        inner.addWidget(mark)
        inner.addSpacing(6)
        inner.addWidget(title)
        inner.addSpacing(6)
        inner.addWidget(sub)
        inner.addSpacing(22)
        for text in (
            "支持数位板压感书写，笔锋随力度变化",
            "钢笔 / 荧光笔 / 橡皮，笔头与橡皮大小各自独立调节",
            "标注以矢量方式写回 PDF，原文依旧可选可搜",
        ):
            row = QLabel("·   " + text)
            row.setObjectName("Bullet")
            inner.addWidget(row)
            inner.addSpacing(7)

        inner.addSpacing(22)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        btn_open = QPushButton("打开 PDF")
        btn_open.setObjectName("Primary")
        btn_open.setCursor(Qt.PointingHandCursor)
        btn_open.clicked.connect(lambda: self.open_pdf())
        btn_demo = QPushButton("打开示例")
        btn_demo.setObjectName("Outline")
        btn_demo.setCursor(Qt.PointingHandCursor)
        demo = os.path.join(BASE_DIR, "assets", "demo.pdf")
        if os.path.exists(demo):
            btn_demo.clicked.connect(lambda: self.open_pdf(demo))
        else:
            btn_demo.setEnabled(False)
        buttons.addWidget(btn_open)
        buttons.addWidget(btn_demo)
        buttons.addStretch(1)
        inner.addLayout(buttons)
        inner.addSpacing(14)
        tip = QLabel("也可以把 PDF 文件直接拖进窗口")
        tip.setObjectName("Hint")
        inner.addWidget(tip)

        holder = QHBoxLayout()
        holder.addStretch(1)
        holder.addWidget(card)
        holder.addStretch(1)
        outer.addLayout(holder)
        outer.addStretch(1)
        return page

    # ------------------------------------------------------------- helpers
    def _vrule(self) -> QFrame:
        line = QFrame()
        line.setObjectName("VRule")
        line.setFrameShape(QFrame.VLine)
        line.setFixedHeight(20)
        return line

    def _section(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("Section")
        return label

    def _ghost(self, text: str, icon_name: str | None, tip: str, checkable: bool = False) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName("Ghost")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setCheckable(checkable)
        btn.setToolTip(tip)
        if icon_name:
            btn.setIcon(icons.icon(icon_name, "#3C465A", 18))
            btn.setIconSize(QSize(18, 18))
        return btn

    def _build_shortcuts(self) -> None:
        pairs = [
            ("Ctrl+O", lambda: self.open_pdf()),
            ("Ctrl+S", self.save),
            ("Ctrl+Shift+S", self.save_as),
            ("Ctrl+T", self.generate_toc),
            ("Ctrl+Z", self.canvas.undo),
            ("Ctrl+Y", self.canvas.redo),
            ("Ctrl+Shift+Z", self.canvas.redo),
            ("B", lambda: self._apply_tool("pen")),
            ("H", lambda: self._apply_tool("highlighter")),
            ("E", lambda: self._apply_tool("eraser")),
            ("V", lambda: self._apply_tool("pan")),
            ("Ctrl+0", self.fit_width),
            ("Ctrl+1", lambda: self._set_zoom(1.0)),
            ("Ctrl+=", lambda: self._step_zoom(1)),
            ("Ctrl++", lambda: self._step_zoom(1)),
            ("Ctrl+-", lambda: self._step_zoom(-1)),
            ("[", lambda: self._nudge_width(-1)),
            ("]", lambda: self._nudge_width(1)),
        ]
        self._shortcuts = []
        for keys, slot in pairs:
            sc = QShortcut(QKeySequence(keys), self)
            sc.activated.connect(slot)
            self._shortcuts.append(sc)

    def _wire(self) -> None:
        self.btn_open.clicked.connect(lambda: self.open_pdf())
        self.btn_save.clicked.connect(self.save)
        self.btn_save_as.clicked.connect(self.save_as)
        self.btn_toc.clicked.connect(self.generate_toc)
        self.btn_undo.clicked.connect(self.canvas.undo)
        self.btn_redo.clicked.connect(self.canvas.redo)
        self.btn_thumbs.toggled.connect(self.thumb_panel.setVisible)
        self.btn_fit.clicked.connect(self.fit_width)
        self.btn_zoom_in.clicked.connect(lambda: self._step_zoom(1))
        self.btn_zoom_out.clicked.connect(lambda: self._step_zoom(-1))
        self.zoom_label.clicked.connect(lambda: self._set_zoom(1.0))
        self.btn_custom.clicked.connect(self._custom_colour)
        self.btn_clear.clicked.connect(self._clear_current_page)
        self.width_slider.valueChanged.connect(self._on_width_changed)
        self.eraser_slider.valueChanged.connect(self._on_eraser_changed)
        self.pressure_box.toggled.connect(self._on_pressure_toggled)

        self.canvas.historyChanged.connect(self._sync_history)
        self.canvas.edited.connect(self._on_edited)
        self.canvas.zoomChanged.connect(self._on_zoom_changed)
        self.canvas.penActivity.connect(self._on_pen_activity)

        self.scroll.verticalScrollBar().valueChanged.connect(self._sync_page)
        self.scroll.horizontalScrollBar().valueChanged.connect(lambda _v: None)

    # ------------------------------------------------------------ documents
    def open_pdf(self, path: str | None = None) -> None:
        if not self._maybe_save():
            return
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "打开 PDF", "", "PDF 文件 (*.pdf)")
        if not path:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            doc = PdfDocument(path)
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "无法打开", f"{os.path.basename(path)}\n\n{exc}")
            return
        QApplication.restoreOverrideCursor()

        old = self.canvas.doc
        restored = doc.load_strokes()
        self.canvas.set_document(doc, 1.0, restored)
        if old is not None:
            old.close()
        restored_count = sum(len(v) for v in restored.values())
        self.thumbs.set_pages(doc, 0, lambda: self.canvas.strokes)
        self.stack.setCurrentIndex(1)
        self._out_path = doc.path
        self._dirty = False
        self._current_page = 0
        self._update_title()
        self.fit_width()
        QTimer.singleShot(0, self.fit_width)
        self.canvas.setFocus()
        self._sync_page()
        if restored_count:
            self.status_hint.setText(
                f"已载入 {restored_count} 笔历史标注，可直接擦除或继续书写 · Ctrl+S 保存"
            )
        else:
            self.status_hint.setText(f"已打开 {os.path.basename(path)} · {doc.count} 页")
        self._update_actions()

    def goto_page(self, index: int) -> None:
        if not self.canvas.doc:
            return
        index = max(0, min(index, self.canvas.doc.count - 1))
        r = self.canvas.page_rect(index)
        self.scroll.verticalScrollBar().setValue(int(r.top() - 20))
        self._current_page = index
        self._sync_page()

    # ---------------------------------------------------------------- zoom
    def fit_width(self) -> None:
        if not self.canvas.doc:
            return
        available = self.scroll.viewport().width() - 2 * MARGIN_X - 26
        page = self.canvas.doc.pages[self._current_page]
        if available <= 0 or page.width <= 0:
            return
        self._set_zoom(available / page.width)

    def _set_zoom(self, zoom: float) -> None:
        zoom = max(0.1, min(8.0, zoom))
        if not self.canvas.doc:
            self.canvas.set_zoom(zoom)
            self._on_zoom_changed(zoom)
            return
        hbar = self.scroll.horizontalScrollBar()
        vbar = self.scroll.verticalScrollBar()
        vp = self.scroll.viewport()
        cx, cy = vp.width() / 2.0, vp.height() / 2.0
        anchor = self.canvas.pdf_at(QPointF(hbar.value() + cx, vbar.value() + cy))
        self.canvas.set_zoom(zoom)
        if anchor:
            page, x, y = anchor
            pos = self.canvas.canvas_pos(page, x, y)
            hbar.setValue(int(pos.x() - cx))
            vbar.setValue(int(pos.y() - cy))

    def _step_zoom(self, direction: int) -> None:
        self._set_zoom(self.canvas.zoom * (1.2 if direction > 0 else 1 / 1.2))

    def _on_zoom_changed(self, zoom: float) -> None:
        self.zoom_label.setText(f"{round(zoom * 100)}%")

    # ---------------------------------------------------------------- tools
    def _apply_tool(self, tool: str) -> None:
        self.canvas.set_tool(tool)
        btn = self.tool_buttons.get(tool)
        if btn and not btn.isChecked():
            btn.setChecked(True)
        self._refresh_ink_preview()

    def _pick_colour(self, colour: str) -> None:
        self.canvas.set_color(colour)
        for sw in self.swatches:
            sw.setChecked(sw.colour.lower() == colour.lower())
        self._refresh_ink_preview()

    def _custom_colour(self) -> None:
        colour = QColorDialog.getColor(QColor(self.canvas.color), self, "选择墨色")
        if colour.isValid():
            hex_value = colour.name().upper()
            for sw in self.swatches:
                sw.setChecked(sw.colour.upper() == hex_value)
            self.canvas.set_color(hex_value)
            self.btn_custom.setStyleSheet(
                f"QPushButton#Ghost {{ color: {hex_value}; font-weight: 600; }}"
            )
            self._refresh_ink_preview()

    def _on_width_changed(self, value: int) -> None:
        width = slider_to_width(value)
        self.canvas.set_width(width)
        self.width_value.setText(f"{width:.1f}")
        self._refresh_ink_preview()

    def _on_eraser_changed(self, value: int) -> None:
        size = slider_to_eraser(value)
        self.canvas.set_eraser_width(size)
        self.eraser_value.setText(f"{size:.1f}")
        self._refresh_ink_preview()

    def _nudge_width(self, direction: int) -> None:
        """[ / ] adjust the pen, or the eraser while the eraser is selected."""
        if self.canvas.tool == "eraser":
            self.eraser_slider.setValue(max(0, min(100, self.eraser_slider.value() + direction * 4)))
        else:
            self.width_slider.setValue(max(0, min(100, self.width_slider.value() + direction * 4)))

    def _on_pressure_toggled(self, checked: bool) -> None:
        self.canvas.dynamic = checked
        self._refresh_ink_preview()

    def _refresh_ink_preview(self) -> None:
        if not hasattr(self, "ink_preview"):
            return
        from PySide6.QtGui import QPolygonF
        from PySide6.QtCore import QPointF

        from .model import Stroke

        pm = QPixmap(88, 88)
        pm.setDevicePixelRatio(2.0)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.scale(0.5, 0.5)
        colour = QColor(self.canvas.color)
        tint = QColor(colour)
        tint.setAlpha(28)
        p.setPen(Qt.NoPen)
        p.setBrush(tint)
        p.drawRoundedRect(2, 2, 84, 84, 16, 16)

        if self.canvas.tool == "eraser":
            radius = max(3.0, min(26.0, self.canvas.eraser_width * 1.1))
            p.setBrush(Qt.NoBrush)
            p.setPen(QColor(90, 100, 118, 200))
            p.drawEllipse(QPointF(44, 44), radius, radius)
            p.setPen(QColor(90, 100, 118, 60))
            p.drawEllipse(QPointF(44, 44), max(1.5, radius * 0.35), max(1.5, radius * 0.35))
        else:
            points = []
            for i in range(19):
                t = i / 18.0
                points.append((14 + 60 * t, 58 - 26 * math.sin(math.pi * t), 0.25 + 0.75 * math.sin(math.pi * t)))
            sample = Stroke(
                page=0,
                color=self.canvas.color,
                width=min(self.canvas.width, 9.0),
                tool="highlighter" if self.canvas.tool == "highlighter" else "pen",
                dynamic=self.canvas.dynamic,
                opacity=0.34 if self.canvas.tool == "highlighter" else 1.0,
                points=points,
            )
            poly = [QPointF(x, y) for x, y in sample.outline()]
            fill = QColor(self.canvas.color)
            fill.setAlphaF(sample.opacity)
            p.setBrush(fill)
            p.drawPolygon(QPolygonF(poly))
        p.end()
        self.ink_preview.setPixmap(pm)

    # --------------------------------------------------------------- state
    def _on_edited(self) -> None:
        if not self._dirty:
            self._dirty = True
            self._update_title()
        self._update_actions()
        self._thumb_timer.start(350)

    def _sync_history(self) -> None:
        self.btn_undo.setEnabled(self.canvas.can_undo())
        self.btn_redo.setEnabled(self.canvas.can_redo())

    def _update_actions(self) -> None:
        has_doc = self.canvas.doc is not None
        for btn in (self.btn_save, self.btn_save_as, self.btn_toc, self.btn_fit, self.btn_thumbs,
                    self.btn_zoom_in, self.btn_zoom_out, self.zoom_label, self.btn_clear):
            btn.setEnabled(has_doc)
        for btn in self.tool_buttons.values():
            btn.setEnabled(has_doc)
        self.pressure_box.setEnabled(has_doc)
        self.width_slider.setEnabled(has_doc)
        self.eraser_slider.setEnabled(has_doc)
        for sw in self.swatches:
            sw.setEnabled(has_doc)
        self.btn_custom.setEnabled(has_doc)
        self._sync_history()

    def _sync_page(self) -> None:
        if not self.canvas.doc:
            self.status_page.setText("未打开文档")
            return
        y = self.scroll.verticalScrollBar().value() + self.scroll.viewport().height() / 2
        index = self.canvas.page_at_y(y)
        self._current_page = index
        self.status_page.setText(f"第 {index + 1} / {self.canvas.doc.count} 页")
        self.thumbs.highlight(index)

    def _clear_current_page(self) -> None:
        if not self.canvas.doc:
            return
        self.canvas.clear_page(self._current_page)
        self._on_edited()

    def _on_pen_activity(self, pressure: float) -> None:
        self.status_device.setText(f"压感笔 · 压力 {int(pressure * 100)}%")
        self._pen_timer.start(1200)

    def _reset_device_label(self) -> None:
        self.status_device.setText("输入设备：鼠标 / 触控笔")

    def _update_title(self) -> None:
        if self.canvas.doc:
            name = os.path.basename(self._out_path or self.canvas.doc.path)
            mark = "• " if self._dirty else ""
            self.setWindowTitle(f"{mark}{name} — 墨笔 PDF")
        else:
            self.setWindowTitle("墨笔 PDF")

    # ----------------------------------------------------------------- toc
    def generate_toc(self) -> None:
        """Detect headings, let the user prune them, then write the contents in."""
        doc = self.canvas.doc
        if doc is None:
            return

        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            entries = doc.headings(3)
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "无法分析文档", str(exc))
            return
        QApplication.restoreOverrideCursor()

        if not entries:
            QMessageBox.information(
                self,
                "没有找到标题",
                "这份文档里没有可识别的标题。\n\n"
                "目录依据「字号比正文大，或带 第X章 / 一、/ 1.1 这类编号」的文字推断。\n"
                "扫描件、纯图片的 PDF 没有文字层，无法自动识别。",
            )
            return

        dialog = TocDialog(entries, self, has_bookmarks=doc.has_bookmarks())
        if dialog.exec() != QDialog.Accepted:
            return
        chosen = dialog.chosen()
        make_page = dialog.want_page()
        make_bookmarks = dialog.want_bookmarks()
        if not chosen:
            self.status_hint.setText("没有勾选任何条目，目录未生成")
            return
        if not (make_page or make_bookmarks):
            self.status_hint.setText("请至少勾选一种输出方式：目录页或书签")
            return

        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            added = doc.add_toc(chosen, make_page=make_page, make_bookmarks=make_bookmarks)
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "生成目录失败", str(exc))
            return
        QApplication.restoreOverrideCursor()

        if added:
            # every existing stroke now lives that many pages further down
            self.canvas.shift_pages(added)
        self.thumbs.set_pages(doc, 0 if added else self._current_page, lambda: self.canvas.strokes)
        self._dirty = True
        self._update_title()
        self._update_actions()
        if added:
            self.goto_page(0)

        parts = [f"已生成目录 · {len(chosen)} 个条目"]
        if added:
            parts.append(f"开头插入 {added} 页")
        if make_bookmarks:
            parts.append("已写入书签")
        self.status_hint.setText(" · ".join(parts) + " · Ctrl+S 保存到原文件")

    # ---------------------------------------------------------------- save
    def save(self) -> bool:
        """Write the annotations straight back into the PDF that was opened."""
        if not self.canvas.doc:
            return False
        if not self._dirty:
            self.status_hint.setText("没有需要保存的更改")
            return True
        return self._export(self._out_path or self.canvas.doc.path)

    def save_as(self) -> bool:
        if not self.canvas.doc:
            return False
        stem, _ = os.path.splitext(os.path.basename(self.canvas.doc.path))
        default = os.path.join(os.path.dirname(self.canvas.doc.path), f"{stem}-副本.pdf")
        path, _ = QFileDialog.getSaveFileName(self, "另存为副本", default, "PDF 文件 (*.pdf)")
        if not path:
            return False
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        return self._export(path)

    def _export(self, path: str) -> bool:
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.canvas.doc.export(path, self.canvas.strokes)
        except PermissionError:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(
                self,
                "保存失败",
                f"无法写入：\n{path}\n\n"
                "文件可能正被其它程序占用，或者是只读的。\n"
                "请关闭占用它的程序后重试，或用「另存为」保存一份副本。",
            )
            return False
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "保存失败", f"无法写入文件：\n{path}\n\n{exc}")
            return False
        QApplication.restoreOverrideCursor()
        self._out_path = path
        self._dirty = False
        self._update_title()
        same = os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(self.canvas.doc.path))
        if same:
            self.status_hint.setText(f"已保存到原文件 · {os.path.basename(path)}")
        else:
            self.status_hint.setText(f"已另存为 · {path}")
        return True

    def _maybe_save(self) -> bool:
        if not self._dirty or not self.canvas.doc:
            return True
        box = QMessageBox(self)
        box.setWindowTitle("还有未保存的修改")
        box.setText(
            "当前文档有未保存的修改（手写标注或目录）。\n\n"
            f"保存会直接写回原文件：{os.path.basename(self.canvas.doc.path)}"
        )
        box.setIcon(QMessageBox.Question)
        save_btn = box.addButton("保存", QMessageBox.AcceptRole)
        skip_btn = box.addButton("不保存", QMessageBox.DestructiveRole)
        box.addButton("取消", QMessageBox.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is save_btn:
            return self.save()
        return clicked is skip_btn

    def closeEvent(self, event) -> None:
        if self._maybe_save():
            if self.canvas.doc:
                self.canvas.doc.close()
            event.accept()
        else:
            event.ignore()

    # ---------------------------------------------------------------- drops
    def dragEnterEvent(self, event) -> None:
        if self._pdf_from_mime(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        path = self._pdf_from_mime(event.mimeData())
        if path:
            event.acceptProposedAction()
            self.open_pdf(path)

    @staticmethod
    def _pdf_from_mime(mime) -> str | None:
        if not mime.hasUrls():
            return None
        for url in mime.urls():
            path = url.toLocalFile()
            if path.lower().endswith(".pdf") and os.path.exists(path):
                return path
        return None
