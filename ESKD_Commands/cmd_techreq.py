# -*- coding: utf-8 -*-
"""Команда «Техтребования» с пользовательскими шаблонами и оформлением."""

import os
import textwrap

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from ESKD_Commands import enterprise_settings
from ESKD_Commands.cmd_enterprise_settings import TechReqTemplatesPanel
from ESKD_Commands.eskd_common import ICONS, find_page

# Сохранено для совместимости с прежними сценариями и проверками.
TYPICAL = enterprise_settings.builtin_templates()[0]["text"].splitlines()


def create_techreq_annotation(doc, page, text):
    """Создать ТТ с текущими настройками, не открывая диалог и не сохраняя документ."""
    text = str(text or "").strip()
    if not text:
        raise ValueError("Текст технических требований пуст.")
    settings = enterprise_settings.load_settings()
    text_size = settings["techreq_size_mm"]
    max_width = 180.0
    # TechDraw иначе уменьшает всю аннотацию, если длинная строка не помещается.
    # Переносим текст заранее и фиксируем масштаб, сохраняя заданные миллиметры.
    wrap_width = max(20, int(max_width / (text_size * 0.65)))
    lines = []
    for source_line in text.splitlines():
        wrapped = textwrap.wrap(source_line, width=wrap_width,
                                break_long_words=False, break_on_hyphens=False,
                                subsequent_indent="   ")
        lines.extend(wrapped or [""])
    anno = doc.addObject("TechDraw::DrawViewAnnotation", "TechReq")
    anno.Label = "Технические требования"
    anno.Text = lines
    anno.Font = settings["techreq_font"]
    anno.TextSize = text_size
    anno.LineSpace = 120
    anno.MaxWidth = max_width
    page.addView(anno)
    # Присоединение к странице может вернуть автоматический масштаб,
    # поэтому фиксируем его именно после addView.
    if hasattr(anno, "ScaleType"):
        anno.ScaleType = "Custom"
    if hasattr(anno, "Scale"):
        anno.Scale = 1.0

    # ТТ располагаем над основной надписью и выравниваем по её левой
    # стороне. X/Y вида в TechDraw — координаты центра, ось Y идёт вверх.
    template = getattr(page, "Template", None)
    width = float(getattr(template, "Width", 210.0))
    tlabel = (str(getattr(template, "Label", ""))
              + str(getattr(template, "Template", "")))
    stamp_h = 15.0 if ("2а" in tlabel or "F2a" in tlabel) else 55.0
    block_h = max(10.0, len(lines) * settings["techreq_size_mm"] * 1.2)
    anno.X = width - 5.0 - 185.0 + 90.0
    anno.Y = 5.0 + stamp_h + 5.0 + block_h / 2.0
    doc.recompute()
    return anno


class TechReqCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_techreq.svg"),
            "MenuText": "Техтребования",
            "ToolTip": "Вставить ТТ на лист с выбором и сохранением пользовательских шаблонов",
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

        dlg = QtWidgets.QDialog(Gui.getMainWindow())
        dlg.setWindowTitle("Технические требования")
        dlg.resize(680, 590)
        layout = QtWidgets.QVBoxLayout(dlg)
        settings = enterprise_settings.load_settings()
        layout.addWidget(QtWidgets.QLabel(
            "Шрифт: %s; высота: %s мм. Изменить можно в настройках предприятия." % (
                settings["techreq_font"],
                str(settings["techreq_size_mm"]).replace(".", ","))))

        panel = TechReqTemplatesPanel()
        layout.addWidget(panel, 1)

        layout.addWidget(QtWidgets.QLabel(
            "Отдельные типовые строки (двойной щелчок — добавить):"))
        typical = QtWidgets.QListWidget()
        typical.addItems(TYPICAL)
        typical.setMaximumHeight(145)
        typical.itemDoubleClicked.connect(
            lambda item: panel.editor.appendPlainText(item.text()))
        layout.addWidget(typical)

        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText("Вставить на лист")
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        layout.addWidget(buttons)

        if dlg.exec_() != QtWidgets.QDialog.Accepted:
            return
        text = panel.editor.toPlainText().strip()
        if not text:
            return
        create_techreq_annotation(doc, page, text)
