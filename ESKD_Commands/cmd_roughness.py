# -*- coding: utf-8 -*-
"""Команда «Шероховатость»: свободный или привязанный знак ГОСТ 2.309."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from ESKD_Commands import extended_annotations
from ESKD_Commands.eskd_common import ICONS, find_page

ROUGH_TYPES = [
    ("С полкой (указание параметра Ra)", "rough_shelf.svg", True),
    ("Без указания параметра", "rough_plain.svg", False),
    ("Поверхность не обрабатывается (знак с кружком)", "rough_circle.svg", False),
    ("Неуказанная шероховатость (в скобках)", "rough_unspecified.svg", True),
]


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


class RoughnessCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_roughness.svg"),
            "MenuText": "Шероховатость",
            "ToolTip": ("Знак по ГОСТ 2.309 с текстом 5 мм. Выделите вершину или "
                        "ребро для автоматической привязки; Ra редактируется двойным щелчком"),
        }

    def IsActive(self):
        doc = App.ActiveDocument
        return bool(doc and any(o.isDerivedFrom("TechDraw::DrawPage") for o in doc.Objects))

    def Activated(self):
        doc = App.ActiveDocument
        page = find_page(doc)
        if page is None:
            return
        target = _geometry_target()
        dlg = QtWidgets.QDialog(Gui.getMainWindow())
        dlg.setWindowTitle("Шероховатость (ГОСТ 2.309)")
        layout = QtWidgets.QVBoxLayout(dlg)
        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        form.addRow("Привязка:", QtWidgets.QLabel(
            "%s / %s; обновляется автоматически" % (target[0].Label, target[1])
            if target is not None else "Свободный символ"))
        combo = QtWidgets.QComboBox()
        combo.addItems([entry[0] for entry in ROUGH_TYPES])
        form.addRow("Тип знака:", combo)
        edit_ra = QtWidgets.QLineEdit("3,2")
        form.addRow("Значение Ra:", edit_ra)

        def on_type_changed(index):
            edit_ra.setEnabled(ROUGH_TYPES[index][2])
        combo.currentIndexChanged.connect(on_type_changed)
        on_type_changed(combo.currentIndex())
        rotation = QtWidgets.QDoubleSpinBox()
        rotation.setRange(-360.0, 360.0)
        rotation.setSuffix("°")
        rotation.setSingleStep(90.0)
        form.addRow("Поворот:", rotation)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        layout.addWidget(buttons)
        if dlg.exec_() != QtWidgets.QDialog.Accepted:
            return
        view, subname = target if target is not None else (None, "")
        try:
            symbol = extended_annotations.create_roughness_symbol(
                doc, page, combo.currentIndex(), edit_ra.text(), view, subname,
                rotation=rotation.value())
        except Exception as exc:
            QtWidgets.QMessageBox.warning(
                Gui.getMainWindow(), "ЕСКД", "Не удалось создать знак:\n%s" % exc)
            return
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(symbol)
