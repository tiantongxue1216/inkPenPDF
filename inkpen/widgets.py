"""Small custom widgets used by the main window."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QListWidget, QListWidgetItem

from . import theme
from .canvas import PageCanvas

CELL_W, CELL_H = 112, 158
THUMB_W, THUMB_H = 108, 138


class SwatchButton(QAbstractButton):
    """A round colour chip."""

    picked = Signal(str)

    def __init__(self, colour: str, label: str = "", parent=None) -> None:
        super().__init__(parent)
        self.colour = colour
        self.label = label
        self.setCheckable(True)
        self.setFixedSize(26, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(label)
        self.clicked.connect(lambda: self.picked.emit(self.colour))

    def sizeHint(self) -> QSize:
        return QSize(26, 26)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(4.5, 4.5, -4.5, -4.5)
        c = QColor(self.colour)
        p.setPen(QPen(QColor(0, 0, 0, 45), 1))
        p.setBrush(c)
        p.drawEllipse(r)
        if self.colour.upper() == "#FFFFFF":
            p.setPen(QPen(QColor(0, 0, 0, 40), 1))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r)
        if self.isChecked():
            p.setPen(QPen(QColor(theme.ACCENT), 1.8))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r.adjusted(-2.6, -2.6, 2.6, 2.6))


class ThumbList(QListWidget):
    """Page thumbnails. Rendered in small batches so huge PDFs stay responsive."""

    pagePicked = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Thumbs")
        self.setIconSize(QSize(CELL_W, CELL_H))
        self.setUniformItemSizes(True)
        self.setSpacing(2)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.itemClicked.connect(self._on_click)
        self._doc = None
        self._stroke_source = None
        self._items: list[QListWidgetItem] = []
        self._pending: list[int] = []
        self._timer = QTimer(self)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._tick)

    def _on_click(self, item: QListWidgetItem) -> None:
        self.pagePicked.emit(item.data(Qt.UserRole))

    # ------------------------------------------------------------- building
    def set_pages(self, doc, current: int = 0, stroke_source=None) -> None:
        self._timer.stop()
        self.blockSignals(True)
        self.clear()
        self._items = []
        self._pending = []
        self._doc = doc
        self._stroke_source = stroke_source
        if doc is not None:
            for info in doc.pages:
                item = QListWidgetItem()
                item.setData(Qt.UserRole, info.index)
                item.setIcon(QIcon(self._placeholder(info.index)))
                item.setSizeHint(QSize(CELL_W + 6, CELL_H + 6))
                item.setToolTip(f"第 {info.index + 1} 页")
                self.addItem(item)
                self._items.append(item)
                self._pending.append(info.index)
        self.blockSignals(False)
        if self.count():
            self.setCurrentRow(max(0, min(current, self.count() - 1)))
        if self._pending:
            self._timer.start()

    def _tick(self) -> None:
        if self._doc is None:
            self._timer.stop()
            return
        budget = 6
        while budget > 0 and self._pending:
            index = self._pending.pop(0)
            if index < len(self._items):
                pm = self._render_cell(self._doc, self._doc.pages[index], self._strokes(index))
                self._items[index].setIcon(QIcon(pm))
            budget -= 1
        if not self._pending:
            self._timer.stop()

    @staticmethod
    def _label(p: QPainter, index: int) -> None:
        p.setPen(QColor(theme.MUTED))
        f = p.font()
        f.setPointSizeF(7.5)
        p.setFont(f)
        p.drawText(QRectF(0, THUMB_H + 2, CELL_W, 14), Qt.AlignHCenter | Qt.AlignVCenter, str(index + 1))

    def _placeholder(self, index: int) -> QPixmap:
        pm = QPixmap(CELL_W, CELL_H)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(QColor(0, 0, 0, 18), 1))
        p.setBrush(QColor("#F4F6FA"))
        p.drawRect(QRectF(2.5, 0.5, THUMB_W - 1, THUMB_H - 1))
        self._label(p, index)
        p.end()
        return pm

    def _strokes(self, index: int):
        if not self._stroke_source:
            return None
        try:
            return self._stroke_source().get(index)
        except Exception:
            return None

    def refresh(self, index: int) -> None:
        """Redraw one cell after its ink changed."""
        if self._doc is None or not (0 <= index < len(self._items)):
            return
        pm = self._render_cell(self._doc, self._doc.pages[index], self._strokes(index))
        self._items[index].setIcon(QIcon(pm))

    @staticmethod
    def _render_cell(doc, info, strokes=None) -> QPixmap:
        pm = QPixmap(CELL_W, CELL_H)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        img = doc.thumbnail(info.index, THUMB_H)
        if not img.isNull():
            scaled = img.scaled(THUMB_W, THUMB_H, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            x = (CELL_W - scaled.width()) / 2.0
            p.setPen(QPen(QColor(0, 0, 0, 30), 1))
            p.setBrush(QColor("#FFFFFF"))
            p.drawRect(QRectF(x - 0.5, 0.5, scaled.width() + 1, scaled.height() + 1))
            p.drawImage(QPointF(x, 0), scaled)
            if strokes:
                scale = scaled.width() / max(1.0, info.width)
                p.save()
                p.translate(x, 0.0)
                p.scale(scale, scale)
                for stroke in strokes:
                    PageCanvas._paint_stroke(p, stroke, QPointF(0, 0), 1.0)
                p.restore()
        ThumbList._label(p, info.index)
        p.end()
        return pm

    def highlight(self, index: int) -> None:
        if 0 <= index < self.count() and self.currentRow() != index:
            self.blockSignals(True)
            self.setCurrentRow(index)
            self.blockSignals(False)
