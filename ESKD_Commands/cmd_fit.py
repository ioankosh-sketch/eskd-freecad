# -*- coding: utf-8 -*-
"""Команда «Допуск/посадка»: штатный справочник ISO 286 TechDraw.

Выделите один линейный размер или размер диаметра. Команда открывает
штатную панель FreeCAD, где выбирается поле допуска отверстия или вала;
предельные отклонения рассчитывает сам TechDraw по ISO 286.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from ESKD_Commands.eskd_common import ICONS


def _selected_dimension():
    selected = [o for o in Gui.Selection.getSelection()
                if o.isDerivedFrom("TechDraw::DrawViewDimension")]
    return selected[0] if len(selected) == 1 else None


class FitCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_fit.svg"),
            "MenuText": "Допуск/посадка",
            "ToolTip": ("Добавить допуск отверстия или вала по ISO 286 "
                        "к выделенному линейному размеру или диаметру"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None and _selected_dimension() is not None

    def Activated(self):
        dim = _selected_dimension()
        if dim is None:
            QtWidgets.QMessageBox.information(
                Gui.getMainWindow(), "ЕСКД",
                "Выделите один линейный размер или размер диаметра.")
            return
        if str(getattr(dim, "Type", "")) not in (
                "Distance", "DistanceX", "DistanceY", "Diameter"):
            QtWidgets.QMessageBox.information(
                Gui.getMainWindow(), "ЕСКД",
                "Посадка применяется к линейному размеру или диаметру.")
            return
        import TechDrawGui  # noqa: F401
        Gui.runCommand("TechDraw_HoleShaftFit")
