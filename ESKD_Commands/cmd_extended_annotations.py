# -*- coding: utf-8 -*-
"""Команды сварных швов, допусков формы, стрелок взгляда и маркировки."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from ESKD_Commands import extended_annotations
from ESKD_Commands.eskd_common import ICONS, find_page


def _geometry_target():
    for item in Gui.Selection.getSelectionEx():
        obj = item.Object
        if not obj.isDerivedFrom("TechDraw::DrawViewPart"):
            continue
        names = list(getattr(item, "SubElementNames", None)
                     or getattr(item, "SubNames", None) or [])
        for name in names:
            if str(name).startswith(("Vertex", "Edge")):
                return obj, str(name)
    return None


class ExtendedAnnotationCommand:
    def __init__(self, kind):
        self.kind = kind

    def GetResources(self):
        resources = {
            "weld": ("ESKD_weld.svg", "Сварной шов",
                     "Обозначение сварного шва с привязкой линии-выноски к геометрии"),
            "tolerance": ("ESKD_tolerance.svg", "Допуск формы/расположения",
                          "Рамка допуска формы или расположения с редактируемыми полями"),
            "view_arrow": ("ESKD_view_arrow.svg", "Стрелка взгляда",
                           "Стрелка направления взгляда с редактируемой буквой"),
            "marking": ("ESKD_marking.svg", "Маркировка",
                        "Полка маркировки с редактируемой надписью"),
        }
        icon, title, tooltip = resources[self.kind]
        return {"Pixmap": os.path.join(ICONS, icon), "MenuText": title,
                "ToolTip": tooltip + ". Без выделения создаётся свободный символ."}

    def IsActive(self):
        doc = App.ActiveDocument
        return bool(doc and any(obj.isDerivedFrom("TechDraw::DrawPage")
                                for obj in doc.Objects))

    def Activated(self):
        doc = App.ActiveDocument
        page = find_page(doc) if doc else None
        if page is None:
            return
        target = _geometry_target()
        titles = {"weld": "Сварной шов", "tolerance": "Допуск формы/расположения",
                  "view_arrow": "Стрелка взгляда", "marking": "Маркировка"}
        dlg = QtWidgets.QDialog(Gui.getMainWindow())
        dlg.setWindowTitle(titles[self.kind])
        form = QtWidgets.QFormLayout(dlg)
        form.addRow("Привязка:", QtWidgets.QLabel(
            "%s / %s" % (target[0].Label, target[1]) if target is not None
            else "Свободный символ"))
        combo = None
        if self.kind == "weld":
            combo = QtWidgets.QComboBox()
            combo.addItems([entry[0] for entry in extended_annotations.WELD_TYPES])
            form.addRow("Тип шва:", combo)
            value = QtWidgets.QLineEdit("4")
            form.addRow("Катет / размер:", value)
            values = [value]
        elif self.kind == "tolerance":
            combo = QtWidgets.QComboBox()
            combo.addItems([entry[0] for entry in extended_annotations.TOLERANCE_TYPES])
            form.addRow("Характеристика:", combo)
            value = QtWidgets.QLineEdit("0,1")
            datum = QtWidgets.QLineEdit("А")
            form.addRow("Допуск:", value)
            form.addRow("База:", datum)
            values = [value, datum]
        elif self.kind == "view_arrow":
            value = QtWidgets.QLineEdit("А")
            value.setMaxLength(3)
            form.addRow("Буква:", value)
            values = [value]
        else:
            value = QtWidgets.QLineEdit("М1")
            form.addRow("Обозначение:", value)
            values = [value]
        rotation = QtWidgets.QDoubleSpinBox()
        rotation.setRange(-360.0, 360.0)
        rotation.setSuffix("°")
        rotation.setSingleStep(90.0)
        form.addRow("Поворот:", rotation)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec_() != QtWidgets.QDialog.Accepted:
            return
        subtype = ""
        if self.kind == "weld":
            subtype = extended_annotations.WELD_TYPES[combo.currentIndex()][1]
        elif self.kind == "tolerance":
            subtype = extended_annotations.TOLERANCE_TYPES[combo.currentIndex()][1]
        view, subname = target if target is not None else (None, "")
        try:
            symbol = extended_annotations.create_extended_symbol(
                doc, page, self.kind, subtype, [field.text() for field in values],
                view, subname, rotation=rotation.value())
        except Exception as exc:
            QtWidgets.QMessageBox.warning(
                Gui.getMainWindow(), "ЕСКД", "Не удалось создать обозначение:\n%s" % exc)
            return
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(symbol)
