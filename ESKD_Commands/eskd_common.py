# -*- coding: utf-8 -*-
"""Общие функции и константы аддона «ЕСКД for FreeCAD».

Это обычный Python-модуль (импортируется, а не выполняется через exec),
поэтому __file__ здесь работает нормально.
"""

import os

ADDON_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
RESOURCES = os.path.join(ADDON_DIR, "Resources")
TEMPLATES = os.path.join(RESOURCES, "templates")
SYMBOLS = os.path.join(RESOURCES, "symbols")
ICONS = os.path.join(RESOURCES, "icons")

# Формат: (ширина, высота) в книжной ориентации, мм (ГОСТ 2.301-68)
FORMATS = {
    "А4": (210, 297),
    "А3": (297, 420),
    "А2": (420, 594),
    "А1": (594, 841),
    "А0": (841, 1189),
}
FORMAT_NAMES = ["А4", "А3", "А2", "А1", "А0"]


def template_path(fmt, orientation, first):
    """Путь к SVG-форматке и размеры листа (мм) для выбранного формата."""
    width, height = FORMATS[fmt]
    if orientation == "Альбомная" and fmt != "А4":
        width, height = height, width
    orient = "Portrait" if height > width else "Landscape"
    form = "F1" if first else "F2a"
    name = "ESKD_%s_%s_%s.svg" % (fmt.replace("А", "A"), orient, form)
    return os.path.join(TEMPLATES, name), width, height


def find_page(doc):
    """Текущая страница TechDraw: выделенная либо первая в документе."""
    import FreeCADGui as Gui
    for obj in Gui.Selection.getSelection():
        if obj.isDerivedFrom("TechDraw::DrawPage"):
            return obj
    for obj in doc.Objects:
        if obj.isDerivedFrom("TechDraw::DrawPage"):
            return obj
    return None
