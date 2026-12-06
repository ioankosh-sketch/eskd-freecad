# -*- coding: utf-8 -*-
"""Команда «Вставить вид»: обёртка над штатной TechDraw_View.

Выделите деталь в дереве документа и нажмите кнопку — вид встанет
на активный лист. Если ничего не выделено, TechDraw покажет
свой диалог выбора объектов.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui

from ESKD_Commands.eskd_common import ICONS


class InsertViewCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_insert_view.svg"),
            "MenuText": "Вставить вид",
            "ToolTip": ("Вставить вид выделенной детали на лист "
                        "(штатная команда TechDraw)"),
        }

    def IsActive(self):
        doc = App.ActiveDocument
        if doc is None:
            return False
        return any(o.isDerivedFrom("TechDraw::DrawPage") for o in doc.Objects)

    def Activated(self):
        # Подгружаем команды TechDraw, если верстак ещё не открывали
        import TechDrawGui  # noqa: F401
        Gui.runCommand("TechDraw_View")
