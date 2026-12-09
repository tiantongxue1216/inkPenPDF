"""Visual language for InkPen PDF (墨笔 PDF)."""

import os
import tempfile

# ---------------------------------------------------------------- palette
ACCENT = "#3D6DF6"
ACCENT_DARK = "#2F5BD8"
ACCENT_SOFT = "#E7EEFF"
ACCENT_BORDER = "#C6D8FF"

CANVAS_BG = "#E9EDF2"
PANEL = "#FFFFFF"
PANEL_ALT = "#FBFCFE"
BORDER = "#E3E7EE"
TEXT = "#232936"
TEXT_SOFT = "#5B6478"
MUTED = "#98A1B3"

#: ink colours offered in the context bar
PALETTE = [
    ("墨黑", "#1F2430"),
    ("朱红", "#E5484D"),
    ("琥珀", "#F2A33C"),
    ("竹绿", "#17A673"),
    ("湖蓝", "#2F6FEB"),
    ("紫罗兰", "#8B5CF6"),
    ("桃粉", "#E5529B"),
    ("白", "#FFFFFF"),
]

FONT_STACK = '"Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif'

APP_QSS = f"""
* {{
    font-family: {FONT_STACK};
    font-size: 13px;
    color: {TEXT};
}}
QWidget#Root {{
    background: {CANVAS_BG};
}}
QFrame#TopBar {{
    background: {PANEL};
    border-bottom: 1px solid {BORDER};
}}
QFrame#ContextBar {{
    background: {PANEL_ALT};
    border-bottom: 1px solid {BORDER};
}}
QFrame#SideBar {{
    background: {PANEL};
    border-right: 1px solid {BORDER};
}}
QFrame#StatusBar {{
    background: {PANEL};
    border-top: 1px solid {BORDER};
}}
QLabel#AppName {{
    font-size: 14px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#AppSub {{
    font-size: 11px;
    color: {MUTED};
}}
QLabel#Hint {{
    color: {MUTED};
    font-size: 12px;
}}
QLabel#Status {{
    color: {TEXT_SOFT};
    font-size: 12px;
}}
QLabel#Section {{
    color: {MUTED};
    font-size: 12px;
}}
QLabel#Value {{
    color: {TEXT_SOFT};
    font-size: 12px;
    min-width: 34px;
}}
QLabel#Title {{
    font-size: 23px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#SubTitle {{
    font-size: 13px;
    color: {TEXT_SOFT};
}}
QLabel#Bullet {{
    font-size: 13px;
    color: {TEXT_SOFT};
}}
QPushButton#Ghost {{
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 7px 10px;
    color: {TEXT_SOFT};
}}
QPushButton#Ghost:hover {{
    background: #F1F4FA;
    color: {TEXT};
}}
QPushButton#Ghost:pressed {{
    background: #E6EBF5;
}}
QPushButton#Ghost:checked {{
    background: {ACCENT_SOFT};
    color: {ACCENT_DARK};
}}
QPushButton#Ghost:disabled {{
    color: #C2C8D4;
}}
QPushButton#Primary {{
    background: {ACCENT};
    color: #FFFFFF;
    border: none;
    border-radius: 9px;
    padding: 10px 22px;
    font-weight: 600;
}}
QPushButton#Primary:hover {{
    background: {ACCENT_DARK};
}}
QPushButton#Primary:pressed {{
    background: #2749B8;
}}
QPushButton#Outline {{
    background: #FFFFFF;
    color: {TEXT_SOFT};
    border: 1px solid #D8DEE9;
    border-radius: 9px;
    padding: 10px 22px;
    font-weight: 600;
}}
QPushButton#Outline:hover {{
    border-color: {ACCENT_BORDER};
    color: {ACCENT_DARK};
    background: #F7FAFF;
}}
QToolButton#Tool {{
    background: transparent;
    border: none;
    border-radius: 11px;
}}
QToolButton#Tool:hover {{
    background: #F1F4FA;
}}
QToolButton#Tool:checked {{
    background: {ACCENT_SOFT};
}}
QFrame#VRule {{
    background: {BORDER};
    max-width: 1px;
    min-width: 1px;
}}
QSlider::groove:horizontal {{
    height: 4px;
    background: #E1E6F0;
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {ACCENT};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 7px;
    background: #FFFFFF;
    border: 1px solid #C6CEDC;
}}
QSlider::handle:horizontal:hover {{
    border-color: {ACCENT};
}}
QCheckBox {{
    color: {TEXT_SOFT};
    font-size: 12px;
    spacing: 7px;
}}
QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid #C6CEDC;
    background: #FFFFFF;
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
}}
QListWidget#Thumbs {{
    background: {PANEL};
    border: none;
    outline: none;
    padding: 6px 2px;
}}
QListWidget#Thumbs::item {{
    border-radius: 8px;
    margin: 3px 8px;
    padding: 4px;
}}
QListWidget#Thumbs::item:selected {{
    background: {ACCENT_SOFT};
}}
QListWidget#Thumbs::item:hover {{
    background: #F3F6FB;
}}
QScrollArea {{
    border: none;
    background: {CANVAS_BG};
}}
QScrollBar:vertical {{
    background: transparent;
    width: 12px;
    margin: 2px 2px 2px 0;
}}
QScrollBar::handle:vertical {{
    background: #C3CAD7;
    border-radius: 5px;
    min-height: 44px;
}}
QScrollBar::handle:vertical:hover {{
    background: #AEB7C7;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 12px;
    margin: 0 2px 2px 2px;
}}
QScrollBar::handle:horizontal {{
    background: #C3CAD7;
    border-radius: 5px;
    min-width: 44px;
}}
QScrollBar::handle:horizontal:hover {{
    background: #AEB7C7;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
}}
QToolTip {{
    background: #2A303C;
    color: #FFFFFF;
    border: none;
    padding: 6px 9px;
    border-radius: 6px;
    font-size: 12px;
}}
QFrame#WelcomeCard {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 18px;
}}
QDialog {{
    background: {PANEL};
}}
QTreeWidget {{
    background: #FFFFFF;
    border: 1px solid {BORDER};
    border-radius: 10px;
    outline: none;
    show-decoration-selected: 1;
}}
QTreeWidget::item {{
    padding: 4px 0;
    border-radius: 6px;
}}
QTreeWidget::item:hover {{
    background: #F3F6FB;
}}
QHeaderView::section {{
    background: {PANEL_ALT};
    color: {MUTED};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 7px 10px;
    font-size: 12px;
}}
QHeaderView::section:first {{
    border-top-left-radius: 10px;
}}
QMenu {{
    background: #FFFFFF;
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 6px;
}}QMenu::item {{
    padding: 7px 22px 7px 14px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background: {ACCENT_SOFT};
    color: {ACCENT_DARK};
}}
QMenu::separator {{
    height: 1px;
    background: {BORDER};
    margin: 5px 8px;
}}
"""

#: built once, the first time a stylesheet is requested
_QSS_CACHE: str | None = None


def _tick_icon() -> str | None:
    """A white checkmark for the checked checkbox indicator.

    Qt style sheets cannot draw a tick, so one small PNG is written to the temp
    folder once. It is regenerated whenever it is missing, so nothing has to be
    shipped alongside the executable.
    """
    try:
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
    except Exception:
        return None

    path = os.path.join(tempfile.gettempdir(), "inkpen-tick-15.png")
    if os.path.exists(path):
        return path.replace("\\", "/")
    try:
        img = QImage(15, 15, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(QColor("#FFFFFF"), 1.9)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        tick = QPainterPath()
        tick.moveTo(3.4, 7.9)
        tick.lineTo(6.3, 10.7)
        tick.lineTo(11.7, 4.4)
        p.drawPath(tick)
        p.end()
        if not img.save(path, "PNG"):
            return None
    except Exception:
        return None
    return path.replace("\\", "/")


def stylesheet() -> str:
    """APP_QSS plus the generated pieces that need a running QApplication."""
    global _QSS_CACHE
    if _QSS_CACHE is not None:
        return _QSS_CACHE
    qss = APP_QSS
    tick = _tick_icon()
    if tick:
        qss += (
            f'\nQCheckBox::indicator:checked {{\n    image: url("{tick}");\n}}\n'
            "QTreeView::indicator {\n"
            "    width: 15px;\n    height: 15px;\n    border-radius: 4px;\n"
            "    border: 1px solid #C6CEDC;\n    background: #FFFFFF;\n}\n"
            "QTreeView::indicator:checked {\n"
            f"    background: {ACCENT};\n    border-color: {ACCENT};\n"
            f'    image: url("{tick}");\n}}\n'
        )
    _QSS_CACHE = qss
    return qss
