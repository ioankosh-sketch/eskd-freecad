# -*- coding: utf-8 -*-
"""Команда «Группа проекций»: обёртка над TechDraw_ProjectionGroup.

Выделите вид на листе и нажмите кнопку — получите классическую схему
проекций (спереди + сверху + слева и т.д., по ГОСТ 2.305 применяется
первый угол, как в ЕСКД).
"""

import os

import FreeCAD as App
import FreeCADGui as Gui

from ESKD_Commands.eskd_common import ICONS


class ProjGroupCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_proj_group.svg"),
            "MenuText": "Группа проекций",
            "ToolTip": ("Вставить группу проекций для выделенного вида "
                        "(штатная команда TechDraw)"),
        }

    def IsActive(self):
        doc = App.ActiveDocument
        if doc is None:
            return False
        return any(o.isDerivedFrom("TechDraw::DrawPage") for o in doc.Objects)

    def Activated(self):
        import TechDrawGui  # noqa: F401
        Gui.runCommand("TechDraw_ProjectionGroup")
