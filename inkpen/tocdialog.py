"""Dialog that previews the detected headings before writing them into the PDF."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from . import theme


class TocDialog(QDialog):
    def __init__(self, entries, parent=None, has_bookmarks: bool = False) -> None:
        super().__init__(parent)
        self.setWindowTitle("生成目录")
        self.setMinimumSize(620, 560)
        self._entries = list(entries)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(12)

        head = QLabel(f"从文档中识别到 {len(self._entries)} 个标题")
        head.setStyleSheet("font-size:15px;font-weight:600;")
        hint = QLabel("取消勾选不需要的条目；层级由字号与编号规则推断。")
        hint.setObjectName("Hint")
        root.addWidget(head)
        root.addWidget(hint)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["标题", "页码"])
        self.tree.setRootIsDecorated(True)
        self.tree.setIndentation(16)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.NoSelection)
        self.tree.setAlternatingRowColors(False)
        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        self.tree.setColumnWidth(1, 74)
        self.tree.itemChanged.connect(self._on_item_changed)
        root.addWidget(self.tree, 1)
        self._build_tree()
        self.tree.expandAll()

        tools = QHBoxLayout()
        tools.setSpacing(8)
        btn_all = QPushButton("全选")
        btn_all.setObjectName("Ghost")
        btn_all.clicked.connect(lambda: self._set_all(Qt.Checked))
        btn_none = QPushButton("全不选")
        btn_none.setObjectName("Ghost")
        btn_none.clicked.connect(lambda: self._set_all(Qt.Unchecked))
        self.count_label = QLabel()
        self.count_label.setObjectName("Hint")
        tools.addWidget(btn_all)
        tools.addWidget(btn_none)
        tools.addStretch(1)
        tools.addWidget(self.count_label)
        root.addLayout(tools)

        self.chk_bookmarks = QCheckBox(
            "写入 PDF 书签（替换现有的书签树）" if has_bookmarks else "写入 PDF 书签（阅读器左侧的目录树）"
        )
        self.chk_bookmarks.setChecked(True)
        self.chk_page = QCheckBox("在文档开头插入一页目录")
        self.chk_page.setChecked(True)
        root.addWidget(self.chk_bookmarks)
        root.addWidget(self.chk_page)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setObjectName("Outline")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("生成目录")
        ok.setObjectName("Primary")
        ok.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(ok)
        root.addLayout(buttons)

        self._update_count()

    # ------------------------------------------------------------------ tree
    def _build_tree(self) -> None:
        self.tree.blockSignals(True)
        stack: list[tuple[int, QTreeWidgetItem]] = []
        for index, heading in enumerate(self._entries):
            while stack and stack[-1][0] >= heading.level:
                stack.pop()
            item = QTreeWidgetItem([heading.text, str(heading.page + 1)])
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(0, Qt.Checked)
            item.setData(0, Qt.UserRole, index)
            item.setToolTip(0, heading.text)
            if stack:
                stack[-1][1].addChild(item)
            else:
                self.tree.addTopLevelItem(item)
            stack.append((heading.level, item))
        self.tree.blockSignals(False)

    def _walk(self, item: QTreeWidgetItem):
        yield item
        for i in range(item.childCount()):
            yield from self._walk(item.child(i))

    def _all_items(self):
        for i in range(self.tree.topLevelItemCount()):
            yield from self._walk(self.tree.topLevelItem(i))

    def _set_all(self, state) -> None:
        self.tree.blockSignals(True)
        for item in self._all_items():
            item.setCheckState(0, state)
        self.tree.blockSignals(False)
        self._update_count()

    def _on_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if column != 0:
            return
        state = item.checkState(0)
        self.tree.blockSignals(True)
        for i in range(item.childCount()):
            self._set_children(item.child(i), state)
        self.tree.blockSignals(False)
        self._update_count()

    def _set_children(self, item: QTreeWidgetItem, state) -> None:
        item.setCheckState(0, state)
        for i in range(item.childCount()):
            self._set_children(item.child(i), state)

    def _update_count(self) -> None:
        self.count_label.setText(f"已选 {len(self.chosen())} 项")

    # --------------------------------------------------------------- results
    def chosen(self) -> list:
        out = []
        for item in self._all_items():
            if item.checkState(0) == Qt.Checked:
                out.append(self._entries[item.data(0, Qt.UserRole)])
        return out

    def want_bookmarks(self) -> bool:
        return self.chk_bookmarks.isChecked()

    def want_page(self) -> bool:
        return self.chk_page.isChecked()
