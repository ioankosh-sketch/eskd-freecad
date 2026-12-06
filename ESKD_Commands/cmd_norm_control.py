# -*- coding: utf-8 -*-
"""Команда и немодальный отчёт нормоконтроля ЕСКД."""

import json
import os
from pathlib import Path

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from ESKD_Commands import norm_control
from ESKD_Commands.eskd_common import ICONS

_ACTIVE_DIALOGS = []


class NormControlDialog(QtWidgets.QDialog):
    def __init__(self, doc):
        super(NormControlDialog, self).__init__(Gui.getMainWindow())
        self.doc_name = doc.Name
        self.report = None
        self.setWindowTitle("Нормоконтроль ЕСКД — %s" % doc.Label)
        self.resize(1100, 650)
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)

        layout = QtWidgets.QVBoxLayout(self)
        self.summary = QtWidgets.QLabel()
        self.summary.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        layout.addWidget(self.summary)

        controls = QtWidgets.QHBoxLayout()
        controls.addWidget(QtWidgets.QLabel("Показывать:"))
        self.filter = QtWidgets.QComboBox()
        self.filter.addItem("Все записи", "all")
        self.filter.addItem("Только ошибки", "error")
        self.filter.addItem("Ошибки и предупреждения", "problems")
        self.filter.addItem("Только предупреждения", "warning")
        self.filter.addItem("Только информация", "info")
        self.filter.currentIndexChanged.connect(self.populate)
        controls.addWidget(self.filter)
        controls.addStretch(1)
        controls.addWidget(QtWidgets.QLabel("Двойной щелчок по строке выделяет объект"))
        layout.addLayout(controls)

        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Уровень", "Категория", "Объект", "Замечание"])
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 135)
        self.table.setColumnWidth(1, 135)
        self.table.setColumnWidth(2, 210)
        self.table.itemDoubleClicked.connect(self.select_object)
        layout.addWidget(self.table, 1)

        note = QtWidgets.QLabel(
            "Проверка не изменяет документ. Рекомендация отображается в подсказке строки. "
            "Некоторые предупреждения могут быть обоснованным исключением для конкретного чертежа.")
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QtWidgets.QHBoxLayout()
        refresh = QtWidgets.QPushButton("Обновить проверку")
        refresh.clicked.connect(self.refresh)
        buttons.addWidget(refresh)
        export = QtWidgets.QPushButton("Сохранить отчёт JSON…")
        export.clicked.connect(self.export_json)
        buttons.addWidget(export)
        buttons.addStretch(1)
        close = QtWidgets.QPushButton("Закрыть")
        close.clicked.connect(self.close)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.refresh()

    def document(self):
        return App.listDocuments().get(self.doc_name)

    def refresh(self):
        doc = self.document()
        if doc is None:
            QtWidgets.QMessageBox.information(self, "Нормоконтроль ЕСКД",
                                              "Документ уже закрыт.")
            self.close()
            return
        try:
            doc.recompute()
            self.report = norm_control.audit_document(doc, include_visual=True)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Нормоконтроль ЕСКД",
                                           "Не удалось выполнить проверку:\n%s" % exc)
            return
        summary = dict(self.report["summary"], status=self.report["status"])
        self.summary.setText(
            "<b>%(status)s</b><br>Проверок: %(checks)d; без замечаний: %(passed)d; "
            "ошибок: <span style='color:#c62828'>%(errors)d</span>; "
            "предупреждений: <span style='color:#a05a00'>%(warnings)d</span>; "
            "информации: %(information)d.<br>"
            "Листов: %(pages)d; размеров: %(dimensions)d; "
            "позиций спецификации: %(specification_items)d." % summary)
        self.populate()

    def populate(self):
        if self.report is None:
            return
        mode = self.filter.currentData()
        issues = list(self.report["issues"])
        if mode == "problems":
            issues = [issue for issue in issues if issue["severity"] in ("error", "warning")]
        elif mode not in (None, "all"):
            issues = [issue for issue in issues if issue["severity"] == mode]
        self.table.setRowCount(len(issues))
        colors = {"error": "#c62828", "warning": "#a05a00", "info": "#356aa0"}
        for row, issue in enumerate(issues):
            values = [issue["severity_name"], issue["category"],
                      issue["object_label"] or "Документ", issue["message"]]
            for column, value in enumerate(values):
                item = QtWidgets.QTableWidgetItem(str(value))
                item.setForeground(QtGui.QColor(colors[issue["severity"]]))
                tooltip = issue["message"]
                if issue["recommendation"]:
                    tooltip += "\n\nРекомендация: " + issue["recommendation"]
                tooltip += "\n\nКод проверки: " + issue["code"]
                if issue["object"]:
                    tooltip += "\nВнутреннее имя: " + issue["object"]
                item.setToolTip(tooltip)
                if column == 0:
                    item.setData(QtCore.Qt.UserRole, issue["object"])
                self.table.setItem(row, column, item)
        self.table.resizeRowsToContents()
        self.export_enabled = bool(self.report)

    def select_object(self, item):
        if item.column() != 0:
            item = self.table.item(item.row(), 0)
        name = item.data(QtCore.Qt.UserRole) if item is not None else ""
        doc = self.document()
        obj = doc.getObject(name) if doc is not None and name else None
        if obj is None:
            return
        Gui.Selection.clearSelection()
        try:
            Gui.Selection.addSelection(obj)
        except Exception:
            return

    def export_json(self):
        if self.report is None:
            return
        default = "ESKD_normcontrol_%s.json" % self.doc_name
        filename, _selected = QtWidgets.QFileDialog.getSaveFileName(
            self, "Сохранить отчёт нормоконтроля", default,
            "Отчёт JSON (*.json)")
        if not filename:
            return
        try:
            Path(filename).write_text(
                json.dumps(self.report, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Нормоконтроль ЕСКД",
                                           "Не удалось сохранить отчёт:\n%s" % exc)
            return
        QtWidgets.QMessageBox.information(self, "Нормоконтроль ЕСКД",
                                          "Отчёт сохранён:\n%s" % filename)


class NormControlCommand(object):
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_norm_control.svg"),
            "MenuText": "Нормоконтроль",
            "ToolTip": ("Проверить форматки, шрифты, размеры, обозначения и "
                        "спецификации без изменения документа"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        doc = App.ActiveDocument
        if doc is None:
            return
        for dialog in list(_ACTIVE_DIALOGS):
            try:
                if dialog.doc_name == doc.Name and dialog.isVisible():
                    dialog.raise_()
                    dialog.activateWindow()
                    dialog.refresh()
                    return
            except Exception:
                _ACTIVE_DIALOGS.remove(dialog)
        dialog = NormControlDialog(doc)
        _ACTIVE_DIALOGS.append(dialog)
        dialog.destroyed.connect(lambda: _ACTIVE_DIALOGS.remove(dialog)
                                 if dialog in _ACTIVE_DIALOGS else None)
        dialog.show()
