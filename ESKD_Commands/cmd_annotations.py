# -*- coding: utf-8 -*-
"""Команды линий ГОСТ 2.303 и обозначений сечений, разрывов и баз."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from ESKD_Commands import annotation_links, eskd_annotations
from ESKD_Commands.eskd_common import ICONS, find_page


def _view_selection():
    """[(DrawViewPart, [подэлементы])] без повторов вида."""
    result = []
    for item in Gui.Selection.getSelectionEx():
        obj = item.Object
        if not obj.isDerivedFrom("TechDraw::DrawViewPart"):
            continue
        names = list(getattr(item, "SubElementNames", None)
                     or getattr(item, "SubNames", None) or [])
        for old_obj, old_names in result:
            if old_obj == obj:
                old_names.extend(name for name in names if name not in old_names)
                break
        else:
            result.append((obj, names))
    return result


def _section_candidates(doc):
    """Выбранный разрез либо разрезы выбранного базового вида."""
    if doc is None:
        return []
    selected = list(Gui.Selection.getSelection())
    direct = [obj for obj in selected
              if obj.isDerivedFrom("TechDraw::DrawViewSection")]
    if direct:
        return direct
    bases = [obj for obj in selected
             if obj.isDerivedFrom("TechDraw::DrawViewPart")]
    return [obj for obj in doc.Objects
            if obj.isDerivedFrom("TechDraw::DrawViewSection")
            and getattr(obj, "BaseView", None) in bases]


def _datum_target():
    for view, names in _view_selection():
        for name in names:
            if name.startswith("Vertex") or name.startswith("Edge"):
                return view, name
    return None


class LineStyleCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_line_style.svg"),
            "MenuText": "Линия по ГОСТ 2.303",
            "ToolTip": ("Создать косметическую линию между двумя выбранными "
                        "вершинами вида или изменить выбранную косметическую линию"),
        }

    def IsActive(self):
        doc = App.ActiveDocument
        return bool(doc and any(obj.isDerivedFrom("TechDraw::DrawViewPart")
                                for obj in doc.Objects))

    def Activated(self):
        doc = App.ActiveDocument
        if doc is None:
            return
        selection = _view_selection()
        dlg = QtWidgets.QDialog(Gui.getMainWindow())
        dlg.setWindowTitle("Линия по ГОСТ 2.303")
        layout = QtWidgets.QVBoxLayout(dlg)
        layout.addWidget(QtWidgets.QLabel(
            "Выберите две вершины одного вида для новой линии\n"
            "или косметическую линию для изменения её оформления."))
        combo = QtWidgets.QComboBox()
        combo.addItems([entry[0] for entry in eskd_annotations.LINE_TYPES])
        layout.addWidget(combo)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        layout.addWidget(buttons)
        if dlg.exec_() != QtWidgets.QDialog.Accepted:
            return
        key = eskd_annotations.LINE_TYPES[combo.currentIndex()][1]

        try:
            for view, names in selection:
                vertices = [name for name in names if name.startswith("Vertex")]
                if len(vertices) == 2:
                    eskd_annotations.create_cosmetic_line(view, vertices, key)
                    return
            changed = 0
            for view, names in selection:
                for name in names:
                    if not name.startswith("Edge"):
                        continue
                    try:
                        edge = view.getCosmeticEdgeBySelection(name)
                        if edge is not None:
                            eskd_annotations.apply_line_format(edge, key)
                            changed += 1
                    except Exception:
                        continue
            if changed:
                doc.recompute()
                return
            QtWidgets.QMessageBox.information(
                Gui.getMainWindow(), "ЕСКД",
                "Не найдено подходящего выделения.\n\n"
                "Выделите две вершины одного вида либо ранее созданную "
                "косметическую линию и повторите команду.")
        except Exception as exc:
            QtWidgets.QMessageBox.warning(
                Gui.getMainWindow(), "ЕСКД", "Не удалось создать линию:\n%s" % exc)


class AnnotationCommand:
    def __init__(self, kind):
        self.kind = kind

    def GetResources(self):
        resources = {
            "section": ("ESKD_section.svg", "Обозначение сечения",
                        "Два конца разреза с привязкой к выбранному SectionView"),
            "break": ("ESKD_break.svg", "Линия обрыва",
                      "Обрыв между двумя вершинами вида или свободная линия ГОСТ 2.303"),
            "datum": ("ESKD_datum.svg", "Обозначение базы",
                      "База с привязкой к выбранной вершине или ребру вида"),
        }
        icon, title, tooltip = resources[self.kind]
        return {"Pixmap": os.path.join(ICONS, icon), "MenuText": title,
                "ToolTip": tooltip + ". Без подходящего выделения создаётся свободный символ."}

    def IsActive(self):
        doc = App.ActiveDocument
        return bool(doc and any(obj.isDerivedFrom("TechDraw::DrawPage")
                                for obj in doc.Objects))

    def Activated(self):
        doc = App.ActiveDocument
        page = find_page(doc) if doc else None
        if page is None:
            return
        sections = _section_candidates(doc) if self.kind == "section" else []
        datum_target = _datum_target() if self.kind == "datum" else None
        break_target = None
        if self.kind == "break":
            for view, names in _view_selection():
                vertices = [name for name in names if name.startswith("Vertex")]
                if len(vertices) == 2:
                    break_target = (view, vertices[0], vertices[1])
                    break
        dlg = QtWidgets.QDialog(Gui.getMainWindow())
        titles = {"section": "Обозначение сечения", "break": "Линия обрыва",
                  "datum": "Обозначение базы"}
        dlg.setWindowTitle(titles[self.kind])
        form = QtWidgets.QFormLayout(dlg)
        letter = None
        break_kind = None
        section_combo = None
        if sections:
            if len(sections) > 1:
                section_combo = QtWidgets.QComboBox()
                section_combo.addItems([obj.Label for obj in sections])
                form.addRow("Разрез:", section_combo)
            form.addRow("Привязка:", QtWidgets.QLabel(
                "Выбранный разрез TechDraw; два конца расставляются автоматически."))
        elif self.kind == "section":
            form.addRow("Привязка:", QtWidgets.QLabel(
                "Свободный символ. Для привязки выберите разрез TechDraw."))
        if datum_target is not None:
            view, subname = datum_target
            form.addRow("Привязка:", QtWidgets.QLabel(
                "%s / %s; положение обновляется автоматически." % (view.Label, subname)))
        elif self.kind == "datum":
            form.addRow("Привязка:", QtWidgets.QLabel(
                "Свободный символ. Для привязки выберите вершину или ребро вида."))
        if break_target is not None:
            form.addRow("Привязка:", QtWidgets.QLabel(
                "%s / %s — %s" % (break_target[0].Label, break_target[1], break_target[2])))
        elif self.kind == "break":
            form.addRow("Привязка:", QtWidgets.QLabel(
                "Свободная линия. Для привязки выберите две вершины одного вида."))
        if self.kind in ("section", "datum"):
            initial = "А"
            if sections:
                initial = str(getattr(sections[0], "SectionSymbol", "") or "А")
            letter = QtWidgets.QLineEdit(initial)
            letter.setMaxLength(3)
            form.addRow("Буква:", letter)
        if self.kind == "break":
            break_kind = QtWidgets.QComboBox()
            break_kind.addItems(["С изломами", "Волнистая"])
            form.addRow("Тип линии:", break_kind)
        rotation = QtWidgets.QDoubleSpinBox()
        rotation.setRange(-360.0, 360.0)
        rotation.setSuffix("°")
        rotation.setSingleStep(90.0)
        rotation.setEnabled(not sections and datum_target is None and break_target is None)
        form.addRow("Поворот:", rotation)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec_() != QtWidgets.QDialog.Accepted:
            return
        value = letter.text().strip() if letter is not None else "А"
        if self.kind in ("section", "datum") and not value:
            QtWidgets.QMessageBox.information(
                Gui.getMainWindow(), "ЕСКД", "Введите букву обозначения.")
            return
        section = None
        if sections:
            index = section_combo.currentIndex() if section_combo is not None else 0
            section = sections[index]
        kind = "wavy" if break_kind is not None and break_kind.currentIndex() == 1 else "zigzag"
        try:
            if section is not None:
                symbols = annotation_links.create_section_symbols(section, value)
            elif datum_target is not None:
                view, subname = datum_target
                symbols = [annotation_links.create_datum_symbol(view, subname, value)]
            elif break_target is not None:
                from ESKD_Commands import extended_annotations
                view, start, end = break_target
                symbols = [extended_annotations.create_break_symbol(view, start, end, kind)]
            else:
                symbols = [eskd_annotations.create_annotation_symbol(
                    doc, page, self.kind, value, rotation.value(), kind)]
        except Exception as exc:
            QtWidgets.QMessageBox.warning(
                Gui.getMainWindow(), "ЕСКД", "Не удалось создать обозначение:\n%s" % exc)
            return
        Gui.Selection.clearSelection()
        for symbol in symbols:
            Gui.Selection.addSelection(symbol)
