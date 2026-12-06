# -*- coding: utf-8 -*-
"""Печать и экспорт выбранного листа без переключения верстака."""

import os

import FreeCAD as App
import FreeCADGui as Gui
import TechDrawGui
from PySide import QtWidgets

from ESKD_Commands import drawing_output
from ESKD_Commands.eskd_common import ICONS


def _restore_eskd():
    if Gui.activeWorkbench().__class__.__name__ != "ESKDWorkbench":
        Gui.activateWorkbench("ESKDWorkbench")


def _page_labels(pages):
    labels = []
    for page in pages:
        kind = "спецификация" if getattr(page, "ESKD_Specification", False) else "чертёж"
        labels.append("%s — %s" % (page.Label, kind))
    return labels


def choose_page(parent=None):
    """Выделенный или активный лист; при неоднозначности — выбор пользователем."""
    doc = App.ActiveDocument
    pages = drawing_output.drawing_pages(doc)
    if not pages:
        raise ValueError("В активном документе нет листов TechDraw.")
    selected = drawing_output.page_for_selection(doc, Gui.Selection.getSelection())
    if selected is not None:
        return selected
    try:
        active = Gui.getMainWindow().getActiveWindow()
        if active is not None and hasattr(active, "getPage"):
            page = active.getPage()
            if page.Document == doc and page in pages:
                return page
    except Exception:
        pass
    if len(pages) == 1:
        return pages[0]
    labels = _page_labels(pages)
    choice, accepted = QtWidgets.QInputDialog.getItem(
        parent or Gui.getMainWindow(), "Вывод листа ЕСКД",
        "Выберите лист:", labels, 0, False)
    if not accepted:
        return None
    return pages[labels.index(choice)]


def open_page_view(page):
    """Показать страницу и вернуть её MDI-представление, сохранив ЕСКД."""
    page.Document.recompute()
    TechDrawGui.getSceneForPage(page)
    page.ViewObject.show()
    QtWidgets.QApplication.processEvents()
    views = Gui.getDocument(page.Document.Name).mdiViewsOfType("TechDrawGui::MDIViewPage")
    for view in views:
        try:
            if view.getPage().Document.Name == page.Document.Name and view.getPage().Name == page.Name:
                try:
                    Gui.getMainWindow().setActiveWindow(view)
                except Exception:
                    pass
                _restore_eskd()
                return view
        except Exception:
            continue
    _restore_eskd()
    raise RuntimeError("Не удалось открыть представление выбранного листа.")


def _show_error(title, exc):
    QtWidgets.QMessageBox.critical(Gui.getMainWindow(), title, str(exc))


def _saved_message(title, path):
    QtWidgets.QMessageBox.information(
        Gui.getMainWindow(), title, "Файл сохранён:\n%s" % path)


class DrawingOutputCommand(object):
    icon = "ESKD_workbench.svg"
    menu_text = "Вывод листа"
    tooltip = "Печать или экспорт листа TechDraw"

    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, self.icon),
            "MenuText": self.menu_text,
            "ToolTip": self.tooltip,
        }

    def IsActive(self):
        return bool(drawing_output.drawing_pages(App.ActiveDocument))


class PrintPageCommand(DrawingOutputCommand):
    icon = "ESKD_print.svg"
    menu_text = "Печать листа"
    tooltip = "Открыть штатный диалог печати выбранного листа без смены верстака"

    def Activated(self):
        try:
            page = choose_page()
            if page is None:
                return
            view = open_page_view(page)
            view.printView()
            _restore_eskd()
        except Exception as exc:
            _show_error("Печать листа ЕСКД", exc)


class ExportPdfCommand(DrawingOutputCommand):
    icon = "ESKD_pdf.svg"
    menu_text = "Экспорт листа в PDF…"
    tooltip = "Экспортировать выбранный лист TechDraw в PDF без смены верстака"

    def Activated(self):
        try:
            page = choose_page()
            if page is None:
                return
            filename, _selected = QtWidgets.QFileDialog.getSaveFileName(
                Gui.getMainWindow(), "Экспорт листа в PDF",
                drawing_output.suggested_filename(page, "pdf"), "Документ PDF (*.pdf)")
            if not filename:
                return
            path = drawing_output.ensure_extension(filename, "pdf")
            open_page_view(page)
            TechDrawGui.exportPageAsPdf(page, path)
            if not os.path.isfile(path) or os.path.getsize(path) == 0:
                raise RuntimeError("FreeCAD не создал файл PDF.")
            _saved_message("Экспорт PDF", path)
        except Exception as exc:
            _show_error("Экспорт PDF ЕСКД", exc)


class ExportDxfCommand(DrawingOutputCommand):
    icon = "ESKD_dxf.svg"
    menu_text = "Экспорт листа в DXF…"
    tooltip = "Экспортировать выбранный лист TechDraw в DXF без смены верстака"

    def Activated(self):
        try:
            page = choose_page()
            if page is None:
                return
            filename, _selected = QtWidgets.QFileDialog.getSaveFileName(
                Gui.getMainWindow(), "Экспорт листа в DXF",
                drawing_output.suggested_filename(page, "dxf"), "Чертёж DXF (*.dxf)")
            if not filename:
                return
            path = drawing_output.export_dxf(page, filename)
            _saved_message("Экспорт DXF", path)
        except Exception as exc:
            _show_error("Экспорт DXF ЕСКД", exc)
