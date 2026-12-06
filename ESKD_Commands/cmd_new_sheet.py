# -*- coding: utf-8 -*-
"""Команда «Новый лист»: последующий лист с основной надписью по форме 2а."""

import os

import FreeCAD as App
import FreeCADGui as Gui

from ESKD_Commands import dlg_format, enterprise_settings
from ESKD_Commands.eskd_common import ICONS, template_path


class NewSheetCommand:
    """Добавляет последующий лист (форма 2а) с автоматическим номером."""

    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_new_sheet.svg"),
            "MenuText": "Новый лист (последующий)",
            "ToolTip": ("Добавить последующий лист с основной надписью "
                        "по форме 2а (ГОСТ 2.104-2006)"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        doc = App.ActiveDocument
        choice = dlg_format.choose_format(Gui.getMainWindow(), first=False)
        if choice is None:
            return
        template, _w, _h = template_path(choice[0], choice[1], first=False)

        # Номер листа = текущее число листов + 1
        pages = [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawPage")]
        number = len(pages) + 1

        page = doc.addObject("TechDraw::DrawPage", "Page")
        page.Label = "Лист %d" % number

        template_obj = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template_obj.Label = "Форматка %s (форма 2а)" % choice[0]
        template_obj.Template = template
        page.Template = template_obj

        texts = dict(template_obj.EditableTexts)
        texts["Номер листа"] = str(number)
        texts = enterprise_settings.apply_enterprise_to_texts(texts, doc=doc)
        template_obj.EditableTexts = texts
        doc.recompute()
