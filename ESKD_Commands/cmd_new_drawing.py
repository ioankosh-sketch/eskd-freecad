# -*- coding: utf-8 -*-
"""Команда «Новый чертёж»: первый лист с основной надписью по форме 1."""

from datetime import date

import FreeCAD as App
import FreeCADGui as Gui

from ESKD_Commands import dlg_format, enterprise_settings
from ESKD_Commands.eskd_common import ICONS, template_path
import os


class NewDrawingCommand:
    """Создаёт лист TechDraw с рамкой и штампом формы 1 (ГОСТ 2.104-2006).

    Наименование, разработчик и организация подставляются из свойств
    документа (Файл → Информация о проекте), дата — автоматически.
    Массу, материал и масштаб заполняйте после создания видов
    кнопкой «Заполнить штамп по модели».
    """

    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_new_drawing.svg"),
            "MenuText": "Новый чертёж (первый лист)",
            "ToolTip": ("Создать лист TechDraw с рамкой и основной надписью "
                        "по форме 1 (ГОСТ 2.104-2006)"),
        }

    def IsActive(self):
        return True

    def Activated(self):
        choice = dlg_format.choose_format(Gui.getMainWindow(), first=True)
        if choice is None:
            return
        template, _w, _h = template_path(choice[0], choice[1], first=True)

        doc = App.ActiveDocument
        if doc is None:
            doc = App.newDocument()

        # Внутренние имена объектов FreeCAD — только латиница;
        # русский текст задаём через Label (отображаемое имя)
        page = doc.addObject("TechDraw::DrawPage", "Page")
        page.Label = "Лист 1"

        template_obj = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template_obj.Label = "Форматка %s (форма 1)" % choice[0]
        template_obj.Template = template
        page.Template = template_obj

        texts = dict(template_obj.EditableTexts)
        texts.update({
            "Дата разработал": date.today().strftime("%d.%m.%y"),
            "Номер листа": "1",
            "Листов всего": "1",
        })
        if getattr(doc, "Label", "") and doc.Label != doc.Name:
            texts["Наименование строка 1"] = doc.Label
        texts = enterprise_settings.apply_enterprise_to_texts(texts, doc=doc)
        template_obj.EditableTexts = texts

        doc.recompute()
