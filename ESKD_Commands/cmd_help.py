# -*- coding: utf-8 -*-
"""Немодальная автономная справка ЕСКД с деревом разделов и поиском."""

import os

import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from ESKD_Commands import help_content
from ESKD_Commands.eskd_common import ICONS

_ACTIVE_DIALOG = None


class HelpDialog(QtWidgets.QDialog):
    def __init__(self):
        super(HelpDialog, self).__init__(Gui.getMainWindow())
        self.setWindowTitle("Справка — ЕСКД for FreeCAD 0.22.0")
        self.resize(1180, 760)
        self.setModal(False)
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        self.nodes = {}
        self.current_item = None

        layout = QtWidgets.QVBoxLayout(self)
        intro = QtWidgets.QLabel(
            "Автономная справка: выберите раздел слева или найдите инструмент по названию. "
            "Окно не блокирует работу с моделью и чертежом.")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Поиск: например, шероховатость, PDF, материал, установка…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.apply_filter)
        layout.addWidget(self.search)

        splitter = QtWidgets.QSplitter()
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabel("Разделы и инструменты")
        self.tree.setMinimumWidth(290)
        self.tree.setMaximumWidth(430)
        self.tree.itemSelectionChanged.connect(self.show_selected)
        splitter.addWidget(self.tree)

        self.browser = QtWidgets.QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        self.browser.setReadOnly(True)
        self.browser.setFontPointSize(10.5)
        splitter.addWidget(self.browser)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([320, 860])
        layout.addWidget(splitter, 1)

        self.status = QtWidgets.QLabel()
        self.status.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        layout.addWidget(self.status)

        buttons = QtWidgets.QHBoxLayout()
        quick = QtWidgets.QPushButton("Быстрый старт")
        quick.clicked.connect(lambda: self.select_text("Быстрый старт"))
        buttons.addWidget(quick)
        tools = QtWidgets.QPushButton("Все инструменты")
        tools.clicked.connect(lambda: self.select_text("Основные инструменты"))
        buttons.addWidget(tools)
        native = QtWidgets.QPushButton("Открыть в справке FreeCAD")
        native.setToolTip("Открыть исходный Markdown-файл штатной системой Help FreeCAD")
        native.clicked.connect(self.open_native_help)
        buttons.addWidget(native)
        buttons.addStretch(1)
        close = QtWidgets.QPushButton("Закрыть")
        close.clicked.connect(self.close)
        buttons.addWidget(close)
        layout.addLayout(buttons)

        for book in help_content.load_library():
            self._add_book(book)
        self.tree.expandAll()
        self.status.setText("Загружено разделов: %d. Документация хранится локально в аддоне." % len(self.nodes))
        if self.tree.topLevelItemCount():
            first = self.tree.topLevelItem(0)
            target = first.child(0) if first.childCount() else first
            self.tree.setCurrentItem(target)
        self.search.setFocus()

    def _add_item(self, parent, node):
        item = QtWidgets.QTreeWidgetItem(parent, [node["title"]])
        node_id = len(self.nodes) + 1
        self.nodes[node_id] = node
        item.setData(0, QtCore.Qt.UserRole, node_id)
        for child in node["children"]:
            self._add_item(item, child)
        return item

    def _add_book(self, book):
        item = QtWidgets.QTreeWidgetItem(self.tree, [book["title"]])
        node_id = len(self.nodes) + 1
        self.nodes[node_id] = book
        item.setData(0, QtCore.Qt.UserRole, node_id)
        for child in book["children"]:
            self._add_item(item, child)

    def _node(self, item):
        return self.nodes.get(item.data(0, QtCore.Qt.UserRole)) if item is not None else None

    def show_selected(self):
        item = self.tree.currentItem()
        node = self._node(item)
        if node is None:
            return
        self.current_item = item
        text = help_content.display_text(node) or (
            "## %s\n\nВыберите нужный подраздел в дереве слева." % node["title"])
        try:
            base = os.path.dirname(os.path.abspath(node["source"])) + os.sep
            self.browser.document().setBaseUrl(QtCore.QUrl.fromLocalFile(base))
            self.browser.setMarkdown(text)
        except AttributeError:
            self.browser.setPlainText(text)
        self.browser.moveCursor(QtGui.QTextCursor.Start)
        self.status.setText("%s • %s" % (node["title"], os.path.basename(node["source"])))

    def _matches(self, item, query):
        node = self._node(item)
        own = query in help_content.searchable_text(node) if node is not None else False
        child_match = False
        for index in range(item.childCount()):
            if self._matches(item.child(index), query):
                child_match = True
        visible = own or child_match
        item.setHidden(not visible)
        if query and child_match:
            item.setExpanded(True)
        return visible

    def apply_filter(self, text):
        query = text.strip().lower()
        if len(query) < 2:
            for index in range(self.tree.topLevelItemCount()):
                root = self.tree.topLevelItem(index)
                root.setHidden(False)
                self._show_children(root)
            self.status.setText("Загружено разделов: %d." % len(self.nodes))
            return
        visible = 0
        for index in range(self.tree.topLevelItemCount()):
            if self._matches(self.tree.topLevelItem(index), query):
                visible += 1
        self.status.setText("Найдено книг: %d. Нажмите на раздел, чтобы прочитать инструкцию." % visible)

    def _show_children(self, item):
        for index in range(item.childCount()):
            child = item.child(index)
            child.setHidden(False)
            self._show_children(child)

    def select_text(self, fragment):
        fragment = fragment.lower()
        for item in self.all_items():
            if fragment in item.text(0).lower():
                self.tree.setCurrentItem(item)
                self.tree.scrollToItem(item)
                return True
        return False

    def all_items(self):
        result = []

        def visit(item):
            result.append(item)
            for index in range(item.childCount()):
                visit(item.child(index))

        for index in range(self.tree.topLevelItemCount()):
            visit(self.tree.topLevelItem(index))
        return result

    def open_native_help(self):
        node = self._node(self.current_item or self.tree.currentItem())
        if node is None:
            return
        try:
            import Help
            Help.show(node["source"])
        except Exception as exc:
            QtWidgets.QMessageBox.information(
                self, "Справка FreeCAD",
                "Не удалось открыть штатную справку FreeCAD.\n%s\n\n"
                "Текущий раздел по-прежнему доступен в этом окне." % exc)


def show_help():
    global _ACTIVE_DIALOG
    if _ACTIVE_DIALOG is not None:
        try:
            _ACTIVE_DIALOG.show()
            _ACTIVE_DIALOG.raise_()
            _ACTIVE_DIALOG.activateWindow()
            return _ACTIVE_DIALOG
        except RuntimeError:
            _ACTIVE_DIALOG = None
    dialog = HelpDialog()
    _ACTIVE_DIALOG = dialog

    def clear_reference():
        global _ACTIVE_DIALOG
        _ACTIVE_DIALOG = None

    dialog.destroyed.connect(clear_reference)
    dialog.show()
    return dialog


class HelpCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_help.svg"),
            "MenuText": "Справка",
            "ToolTip": "Установка, быстрый старт и подробная инструкция по каждому инструменту",
        }

    def IsActive(self):
        return True

    def Activated(self):
        show_help()
