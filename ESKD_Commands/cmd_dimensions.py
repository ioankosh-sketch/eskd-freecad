# -*- coding: utf-8 -*-
"""Размеры TechDraw с поддержкой последовательности «инструмент → геометрия»."""

import FreeCAD as App
import FreeCADGui as Gui


# Имя команды ЕСКД: (штатная точная команда, русское название, значок).
DIMENSIONS = {
    "ESKD_LengthDimension": (
        "TechDraw_LengthDimension", "Линейный размер", "TechDraw_LengthDimension"),
    "ESKD_HorizontalDimension": (
        "TechDraw_HorizontalDimension", "Горизонтальный размер",
        "TechDraw_HorizontalDimension"),
    "ESKD_VerticalDimension": (
        "TechDraw_VerticalDimension", "Вертикальный размер",
        "TechDraw_VerticalDimension"),
    "ESKD_RadiusDimension": (
        "TechDraw_RadiusDimension", "Радиус", "TechDraw_RadiusDimension"),
    "ESKD_DiameterDimension": (
        "TechDraw_DiameterDimension", "Диаметр", "TechDraw_DiameterDimension"),
    "ESKD_AngleDimension": (
        "TechDraw_AngleDimension", "Угол", "TechDraw_AngleDimension"),
    "ESKD_3PtAngleDimension": (
        "TechDraw_3PtAngleDimension", "Угол по трём точкам",
        "TechDraw_3PtAngleDimension"),
    "ESKD_HorizontalExtentDimension": (
        "TechDraw_HorizontalExtentDimension", "Горизонтальный габарит",
        "TechDraw_HorizontalExtentDimension"),
    "ESKD_VerticalExtentDimension": (
        "TechDraw_VerticalExtentDimension", "Вертикальный габарит",
        "TechDraw_VerticalExtentDimension"),
}


def _has_geometry_selection():
    """Есть ли выбранные грани/вершины, а не только объект в дереве."""
    try:
        selection = Gui.Selection.getSelectionEx()
    except Exception:
        return False
    for item in selection:
        names = (getattr(item, "SubElementNames", None)
                 or getattr(item, "SubNames", None) or [])
        if any(str(name).startswith(("Edge", "Vertex", "Face")) for name in names):
            return True
    return False


def activate_dimension(native_command):
    """Пустой выбор — интерактивный размер; геометрия — точная команда.

    Штатный TechDraw_Dimension поддерживает интерактивный выбор. Тип размера
    определяется выбранной геометрией, клавиша M переключает доступные варианты.
    """
    command = native_command if _has_geometry_selection() else "TechDraw_Dimension"
    Gui.runCommand(command, 0)


class DimensionCommand:
    def __init__(self, native_command, title, icon):
        self.native_command = native_command
        self.title = title
        self.icon = icon

    def GetResources(self):
        return {
            "Pixmap": self.icon,
            "MenuText": self.title,
            "ToolTip": (self.title + ".\nМожно сначала нажать кнопку, затем выбрать "
                        "геометрию на виде. Клавиша M переключает варианты размера;\n"
                        "Esc отменяет команду. Можно также сначала выбрать геометрию — "
                        "тогда будет использован точный тип этой кнопки."),
        }

    def IsActive(self):
        doc = App.ActiveDocument
        return bool(doc and any(obj.isDerivedFrom("TechDraw::DrawViewPart")
                                for obj in doc.Objects))

    def Activated(self):
        activate_dimension(self.native_command)
