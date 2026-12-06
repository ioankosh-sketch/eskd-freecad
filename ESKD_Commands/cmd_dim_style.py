# -*- coding: utf-8 -*-
"""Оформление размеров TechDraw по настройкам предприятия.

Если размеры выделены, изменяются только они. Иначе изменяются все
размеры текущего листа. Значения также становятся настройками по умолчанию
для вновь создаваемых размеров TechDraw.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from ESKD_Commands import enterprise_settings
from ESKD_Commands.eskd_common import ICONS, find_page

# Значения по умолчанию сохранены как публичные константы для совместимости.
FONT_NAME = enterprise_settings.DEFAULTS["dimension_font"]
FONT_SIZE_MM = enterprise_settings.DEFAULTS["dimension_size_mm"]
ARROW_SIZE_MM = enterprise_settings.DEFAULTS["dimension_arrow_mm"]
LINE_WIDTH_MM = enterprise_settings.DEFAULTS["dimension_line_mm"]
ARROW_FILLED = 0
STYLE_ISO_ORIENTED = 0


def _is_dimension(obj):
    try:
        return obj.isDerivedFrom("TechDraw::DrawViewDimension")
    except Exception:
        return False


def _dimensions_on_page(doc, page):
    result = []
    for obj in doc.Objects:
        if not _is_dimension(obj):
            continue
        try:
            if page is not None and obj.findParentPage() != page:
                continue
        except Exception:
            # Для старых/особых объектов без findParentPage не исключаем
            # размер из документа, если другого способа проверки нет.
            pass
        result.append(obj)
    return result


def _set_default_preferences(settings=None):
    settings = settings or enterprise_settings.load_settings()
    labels = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Labels")
    labels.SetString("LabelFont", settings["dimension_font"])
    dims = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions")
    dims.SetFloat("FontSize", settings["dimension_size_mm"])
    dims.SetFloat("ArrowSize", settings["dimension_arrow_mm"])
    dims.SetInt("ArrowStyle", ARROW_FILLED)
    dims.SetInt("StandardAndStyle", STYLE_ISO_ORIENTED)


def apply_gost_style(dim, settings=None):
    """Применить настройки представления к одному размеру."""
    view = getattr(dim, "ViewObject", None)
    if view is None:
        return False
    settings = settings or enterprise_settings.load_settings()
    values = {
        "Font": settings["dimension_font"],
        "Fontsize": settings["dimension_size_mm"],
        "Arrowsize": settings["dimension_arrow_mm"],
        "ArrowStyle": ARROW_FILLED,
        "LineWidth": settings["dimension_line_mm"],
        "StandardAndStyle": STYLE_ISO_ORIENTED,
        "GapFactorISO": 0.0,
        "FlipArrowheads": False,
    }
    changed = False
    for prop, value in values.items():
        try:
            if hasattr(view, prop):
                setattr(view, prop, value)
                changed = True
        except Exception:
            # Часть свойств зависит от конкретной версии TechDraw. Остальные
            # настройки всё равно должны быть применены.
            continue
    return changed


class DimStyleCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_dim_style.svg"),
            "MenuText": "Размеры по ГОСТ",
            "ToolTip": ("Оформить выделенные размеры или все размеры листа "
                        "по настройкам предприятия; применить их к новым размерам"),
        }

    def IsActive(self):
        doc = App.ActiveDocument
        if doc is None:
            return False
        return any(o.isDerivedFrom("TechDraw::DrawPage") for o in doc.Objects)

    def Activated(self):
        doc = App.ActiveDocument
        page = find_page(doc)
        if page is None:
            return

        selected = [o for o in Gui.Selection.getSelection() if _is_dimension(o)]
        dimensions = selected or _dimensions_on_page(doc, page)
        if not dimensions:
            QtWidgets.QMessageBox.information(
                Gui.getMainWindow(), "ЕСКД",
                "На листе нет размеров.\n"
                "Сначала добавьте размеры штатными инструментами TechDraw, "
                "затем нажмите эту кнопку.")
            return

        settings = enterprise_settings.load_settings()
        _set_default_preferences(settings)
        changed = sum(1 for dim in dimensions if apply_gost_style(dim, settings))
        doc.recompute()
        try:
            Gui.updateGui()
        except Exception:
            pass

        if changed == 0:
            QtWidgets.QMessageBox.warning(
                Gui.getMainWindow(), "ЕСКД",
                "Не удалось изменить оформление размеров. "
                "Откройте чертёж в графическом интерфейсе FreeCAD и повторите.")
            return
        QtWidgets.QMessageBox.information(
            Gui.getMainWindow(), "ЕСКД",
            ("Оформлено размеров: {count}.\n\n"
             "Шрифт: {font}, {size} мм\n"
             "Стрелки: заполненные, {arrow} мм\n"
             "Линии: {line} мм\n\n"
             "Эти настройки сохранены для новых размеров TechDraw.").format(
                count=changed, font=settings["dimension_font"],
                size=settings["dimension_size_mm"],
                arrow=settings["dimension_arrow_mm"],
                line=settings["dimension_line_mm"]))
