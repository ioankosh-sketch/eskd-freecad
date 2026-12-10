# -*- coding: utf-8 -*-
"""Спецификация по ГОСТ 2.106-96: одностраничная или многостраничная."""

import os
from datetime import date

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from ESKD_Commands import enterprise_settings, eskd_spec, spec_auto
from ESKD_Commands.eskd_common import ICONS, find_page, template_path


SPEC_FIRST_TEMPLATE = "ESKD_A4_Portrait_Spec_F2.svg"


def _ensure_property(obj, prop_type, name, group="ЕСКД", description=""):
    if name not in obj.PropertiesList:
        obj.addProperty(prop_type, name, group, description)


def _stamp_height(page):
    template = getattr(page, "Template", None)
    label = str(getattr(template, "Label", "")) + str(getattr(template, "Template", ""))
    if "Spec_F2" in label or "форма 2)" in label:
        return 40.0
    return 15.0 if ("2а" in label or "F2a" in label) else 55.0


def _remove_spec_symbols(page):
    doc = page.Document
    for view in list(getattr(page, "Views", [])):
        if (getattr(view, "ESKD_SpecificationSymbol", False)
                or "PositionsJson" in getattr(view, "PropertiesList", [])):
            doc.removeObject(view.Name)


def _spec_template_file(first):
    if first:
        folder = os.path.dirname(template_path("А4", "Книжная", first=True)[0])
        return os.path.join(folder, SPEC_FIRST_TEMPLATE)
    return template_path("А4", "Книжная", first=False)[0]


def _create_spec_page(doc, first=True):
    page = doc.addObject("TechDraw::DrawPage", "SpecificationPage")
    page.Label = eskd_spec.SPEC_LABEL
    _ensure_property(page, "App::PropertyBool", "ESKD_Specification",
                     description="Лист спецификации ЕСКД")
    page.ESKD_Specification = True
    _ensure_property(page, "App::PropertyInteger", "ESKD_SpecificationIndex",
                     description="Порядковый номер листа спецификации")
    page.ESKD_SpecificationIndex = 1

    template = doc.addObject("TechDraw::DrawSVGTemplate", "SpecificationTemplate")
    template.Label = "Форматка спецификации А4"
    template.Template = _spec_template_file(first)
    page.Template = template
    return page


def _spec_pages(doc):
    pages = [p for p in doc.Objects
             if p.isDerivedFrom("TechDraw::DrawPage")
             and getattr(p, "ESKD_Specification", False)]
    return sorted(pages, key=lambda p: (max(0, getattr(p, "ESKD_SpecificationIndex", 0)),
                                        p.Name))


def _separate_page(source_doc, source_page, separate_document):
    """Найти для обновления или создать первый отдельный лист спецификации."""
    target_doc = source_doc
    target_page = None

    if separate_document:
        document_name = getattr(source_page, "SpecificationDocument", "")
        if document_name and document_name in App.listDocuments():
            target_doc = App.getDocument(document_name)
        else:
            target_doc = App.newDocument("Specification")
            target_doc.Label = "Спецификация — %s" % source_doc.Label
        _ensure_property(source_page, "App::PropertyString", "SpecificationDocument",
                         description="Документ отдельной спецификации")
        source_page.SpecificationDocument = target_doc.Name
    else:
        page_name = getattr(source_page, "SpecificationPage", "")
        if page_name:
            target_page = source_doc.getObject(page_name)
        _ensure_property(source_page, "App::PropertyString", "SpecificationPage",
                         description="Первый отдельный лист спецификации")

    if target_page is None:
        pages = _spec_pages(target_doc)
        target_page = pages[0] if pages else None
    if target_page is None:
        target_page = _create_spec_page(target_doc, first=True)
    if not separate_document:
        source_page.SpecificationPage = target_page.Name
    return target_doc, target_page


def _source_identity(source_doc, source_page, source_root=None):
    """Наименование и обозначение выбранной сборки для штампов спецификации."""
    identity = {"name": "", "designation": ""}
    root = source_root or eskd_spec.root_for_page(source_page)
    if root is None:
        root = next((obj for obj in source_doc.Objects if obj.TypeId == "App::Part"), None)
    if root is not None:
        identity["name"] = str(getattr(root, "Label", "") or "")
        identity["designation"] = eskd_spec._designation(root)

    if not identity["name"] or not identity["designation"]:
        for view in getattr(source_page, "Views", []):
            try:
                if not (view.isDerivedFrom("TechDraw::DrawViewPart")
                        or view.isDerivedFrom("TechDraw::DrawProjGroup")):
                    continue
            except Exception:
                continue
            for attr in ("Source", "XSource"):
                sources = getattr(view, attr, []) or []
                if not isinstance(sources, (list, tuple)):
                    sources = [sources]
                if sources:
                    if not identity["name"]:
                        identity["name"] = str(getattr(sources[0], "Label", "") or "")
                    if not identity["designation"]:
                        identity["designation"] = eskd_spec._designation(sources[0])
                    break
            if identity["name"] and identity["designation"]:
                break

    template = getattr(source_page, "Template", None)
    fields = dict(getattr(template, "EditableTexts", {}) or {})
    if not identity["designation"]:
        identity["designation"] = str(fields.get("Обозначение", "") or "")
    if not identity["name"]:
        identity["name"] = str(fields.get("Наименование строка 1", "") or source_doc.Label)
    return identity


def _configure_spec_page(page, first, number, total, identity):
    page.Label = (eskd_spec.SPEC_LABEL if number == 1
                  else "%s — лист %d" % (eskd_spec.SPEC_LABEL, number))
    _ensure_property(page, "App::PropertyInteger", "ESKD_SpecificationIndex",
                     description="Порядковый номер листа спецификации")
    page.ESKD_SpecificationIndex = number

    template = getattr(page, "Template", None)
    if template is None:
        template = page.Document.addObject("TechDraw::DrawSVGTemplate", "SpecificationTemplate")
        page.Template = template
    desired = _spec_template_file(first)
    if str(getattr(template, "Template", "")) != desired:
        template.Template = desired
    template.Label = ("Форматка спецификации А4 (форма 2)" if first
                      else "Форматка спецификации А4 (форма 2а)")

    fields = dict(template.EditableTexts)
    values = {
        "Обозначение": identity["designation"],
        "Обозначение повернутое": identity["designation"],
        "Номер листа": str(number),
        "Листов всего": str(total),
    }
    if first:
        values.update({
            "Наименование строка 1": identity["name"],
            "Наименование строка 2": eskd_spec.SPEC_LABEL,
            "Дата разработал": date.today().strftime("%d.%m.%y"),
        })
    fields.update({key: value for key, value in values.items() if key in fields})
    fields = enterprise_settings.apply_enterprise_to_texts(fields, doc=page.Document)
    template.EditableTexts = fields


def _remove_spec_page(page):
    doc = page.Document
    template = getattr(page, "Template", None)
    _remove_spec_symbols(page)
    template_name = getattr(template, "Name", "")
    doc.removeObject(page.Name)
    if template_name and doc.getObject(template_name) is not None:
        doc.removeObject(template_name)


def _put_spec(target_doc, target_page, items, rows=None, positions=None):
    _remove_spec_symbols(target_page)
    svg, height = eskd_spec.spec_svg(items, rows=rows)
    spec = target_doc.addObject("TechDraw::DrawViewSymbol", "Specification")
    spec.Label = eskd_spec.SPEC_LABEL
    _ensure_property(spec, "App::PropertyBool", "ESKD_SpecificationSymbol",
                     description="Символ таблицы спецификации ЕСКД")
    spec.ESKD_SpecificationSymbol = True
    spec.Symbol = svg
    target_page.addView(spec)

    template = getattr(target_page, "Template", None)
    width = float(getattr(template, "Width", 210.0))
    spec.X = width - 5.0 - 92.5
    spec.Y = 5.0 + _stamp_height(target_page) + height / 2.0
    _ensure_property(spec, "App::PropertyString", "PositionsJson",
                     description="Соответствие объектов и позиций (служебное)")
    spec.PositionsJson = positions if positions is not None else eskd_spec.positions_json(items)
    return spec, height


def create_specification(source_doc, source_page, items, mode="sheet", source_root=None):
    """Тестируемое ядро команды. mode: sheet, document или overlay."""
    if source_root is not None:
        _ensure_property(source_page, "App::PropertyLink", "ESKD_AssemblyRoot",
                         description="Сборка App::Part, связанная с этим чертежом")
        source_page.ESKD_AssemblyRoot = source_root
    spec_auto.register_source(source_page, mode)
    positions = eskd_spec.positions_json(items)
    _ensure_property(source_page, "App::PropertyString", "SpecificationPositions",
                     description="Номера позиций для выносок ЕСКД")
    source_page.SpecificationPositions = positions

    if mode == "overlay":
        spec, height = _put_spec(source_doc, source_page, items)
        source_doc.recompute()
        return source_doc, source_page, spec, height

    target_doc, first_page = _separate_page(
        source_doc, source_page, separate_document=(mode == "document"))
    row_pages = eskd_spec.paginate_spec_rows(items)
    pages = _spec_pages(target_doc)
    if first_page not in pages:
        pages.insert(0, first_page)
    while len(pages) < len(row_pages):
        pages.append(_create_spec_page(target_doc, first=False))
    for page in pages[len(row_pages):]:
        _remove_spec_page(page)
    pages = pages[:len(row_pages)]

    identity = _source_identity(source_doc, source_page)
    first_spec = None
    first_height = 0.0
    for index, (page, rows) in enumerate(zip(pages, row_pages), start=1):
        _configure_spec_page(page, index == 1, index, len(pages), identity)
        spec, height = _put_spec(target_doc, page, items, rows=rows, positions=positions)
        if index == 1:
            first_spec, first_height = spec, height

    _ensure_property(source_page, "App::PropertyStringList", "SpecificationPages",
                     description="Все листы спецификации в порядке следования")
    source_page.SpecificationPages = [page.Name for page in pages]
    if mode == "sheet":
        source_page.SpecificationPage = first_page.Name
    source_doc.recompute()
    if target_doc != source_doc:
        target_doc.recompute()
    return target_doc, first_page, first_spec, first_height


class SpecCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_spec.svg"),
            "MenuText": "Спецификация",
            "ToolTip": ("Сформировать спецификацию по ГОСТ 2.106-96: автоматическое "
                        "разбиение на листы А4, отдельный FCStd или блок на чертеже"),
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
        items = eskd_spec.collect_items(doc, root=eskd_spec.root_for_page(page))
        if not items:
            QtWidgets.QMessageBox.information(
                Gui.getMainWindow(), "ЕСКД",
                "В документе не найдено компонентов для спецификации.\n"
                "Соберите изделие в контейнер App::Part или добавьте детали.")
            return

        dlg = QtWidgets.QDialog(Gui.getMainWindow())
        dlg.setWindowTitle("Размещение спецификации")
        layout = QtWidgets.QVBoxLayout(dlg)
        layout.addWidget(QtWidgets.QLabel("Где разместить спецификацию?"))
        sheet = QtWidgets.QRadioButton("На отдельных листах текущего документа")
        document = QtWidgets.QRadioButton("В отдельном документе FreeCAD (FCStd)")
        overlay = QtWidgets.QRadioButton("Над основной надписью сборочного чертежа")
        sheet.setChecked(True)
        layout.addWidget(sheet)
        layout.addWidget(document)
        layout.addWidget(overlay)
        automatic = QtWidgets.QCheckBox(
            "Автоматически обновлять при изменении сборки")
        automatic.setChecked(spec_auto.auto_update_enabled(page))
        automatic.setToolTip(
            "Изменения добавляют, удаляют или переименовывают позиции. "
            "Файлы автоматически не сохраняются.")
        layout.addWidget(automatic)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        layout.addWidget(buttons)
        if dlg.exec_() != QtWidgets.QDialog.Accepted:
            return

        mode = "document" if document.isChecked() else ("overlay" if overlay.isChecked() else "sheet")
        target_doc, target_page, _spec, height = create_specification(doc, page, items, mode)
        spec_auto.set_auto_update(page, automatic.isChecked())
        if mode == "overlay" and height > 220.0:
            QtWidgets.QMessageBox.warning(
                Gui.getMainWindow(), "ЕСКД",
                "Таблица высотой %.1f мм может не поместиться над основной надписью.\n"
                "Для автоматического разбиения выберите отдельные листы." % height)
        page_count = 1 if mode == "overlay" else len(eskd_spec.paginate_spec_rows(items))
        App.Console.PrintMessage(
            "ЕСКД: спецификация сформирована, листов: %d.\n" % page_count)

        if mode == "document" and not target_doc.FileName:
            filename, _selected = QtWidgets.QFileDialog.getSaveFileName(
                Gui.getMainWindow(), "Сохранить спецификацию",
                "Спецификация.FCStd", "Документ FreeCAD (*.FCStd)")
            if filename:
                if not filename.lower().endswith(".fcstd"):
                    filename += ".FCStd"
                target_doc.saveAs(filename)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(target_page)
