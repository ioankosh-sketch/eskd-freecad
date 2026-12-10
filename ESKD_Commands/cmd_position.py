# -*- coding: utf-8 -*-
"""Автоматические выноски-позиции и контроль соответствия спецификации."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from ESKD_Commands import eskd_spec, position_tools
from ESKD_Commands.eskd_common import ICONS, find_page


def _load_positions(doc, page):
    return position_tools.load_positions(doc, page) or None


def _geometry_target():
    for item in Gui.Selection.getSelectionEx():
        obj = item.Object
        if not obj.isDerivedFrom("TechDraw::DrawViewPart"):
            continue
        names = list(getattr(item, "SubElementNames", None)
                     or getattr(item, "SubNames", None) or [])
        for name in names:
            if str(name).startswith(("Vertex", "Edge")):
                return obj, str(name)
    return None


def _selected_source(doc, positions):
    for obj in Gui.Selection.getSelection():
        if obj.isDerivedFrom("TechDraw::DrawView"):
            continue
        if obj.Name in positions:
            return obj
    return None


def _source_for_entry(doc, entry):
    for name in entry.get("obj_names", [entry.get("obj_name", "")]):
        obj = doc.getObject(name)
        if obj is not None:
            return obj
    return None


def _default_view(page, source):
    fallback = None
    for view in getattr(page, "Views", []):
        if not view.isDerivedFrom("TechDraw::DrawViewPart"):
            continue
        if fallback is None:
            fallback = view
        if source is not None and source in list(getattr(view, "Source", [])):
            return view
    return fallback


def _default_subname(view):
    try:
        if view.getVertexByIndex(0) is not None:
            return "Vertex1"
        if view.getEdgeByIndex(0) is not None:
            return "Edge1"
    except Exception:
        pass
    raise ValueError("На выбранном виде нет геометрии для стрелки выноски")


class PositionCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_position.svg"),
            "MenuText": "Автопозиция (выноска)",
            "ToolTip": ("Автоматический номер из спецификации и привязка стрелки "
                        "к выбранной вершине или ребру вида"),
        }

    def IsActive(self):
        doc = App.ActiveDocument
        return bool(doc and any(o.isDerivedFrom("TechDraw::DrawPage") for o in doc.Objects))

    def Activated(self):
        doc = App.ActiveDocument
        page = find_page(doc)
        if page is None:
            return
        positions = _load_positions(doc, page)
        if not positions:
            QtWidgets.QMessageBox.information(
                Gui.getMainWindow(), "ЕСКД",
                "Сначала создайте спецификацию (кнопка «Спецификация»).")
            return
        items = eskd_spec.collect_items(doc, root=eskd_spec.root_for_page(page))
        if not items:
            return

        source = _selected_source(doc, positions)
        target = _geometry_target()
        preselect = 0
        if source is not None:
            wanted = position_tools.position_for_object(items, source)
            for index, entry in enumerate(items):
                if int(entry["pos"]) == wanted:
                    preselect = index
                    break
        elif target is not None:
            view = target[0]
            sources = list(getattr(view, "Source", []))
            if sources:
                wanted = position_tools.position_for_object(items, sources[0])
                for index, entry in enumerate(items):
                    if int(entry["pos"]) == wanted:
                        preselect = index
                        source = sources[0]
                        break

        dlg = QtWidgets.QDialog(Gui.getMainWindow())
        dlg.setWindowTitle("Автоматическая выноска-позиция")
        layout = QtWidgets.QVBoxLayout(dlg)
        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        combo = QtWidgets.QComboBox()
        for entry in items:
            combo.addItem("%d — %s" % (entry["pos"], entry["title"]))
        combo.setCurrentIndex(preselect)
        form.addRow("Изделие:", combo)
        info = ("Номер обновляется по спецификации; стрелка следует за геометрией вида."
                if target is not None else
                "Стрелка будет привязана к первой доступной вершине вида.")
        form.addRow("Связь:", QtWidgets.QLabel(info))
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        layout.addWidget(buttons)
        if dlg.exec_() != QtWidgets.QDialog.Accepted:
            return

        entry = items[combo.currentIndex()]
        source = _source_for_entry(doc, entry)
        if target is None:
            view = _default_view(page, source)
            if view is None:
                QtWidgets.QMessageBox.information(
                    Gui.getMainWindow(), "ЕСКД", "На листе нет геометрического вида.")
                return
            try:
                subname = _default_subname(view)
            except Exception as exc:
                QtWidgets.QMessageBox.warning(Gui.getMainWindow(), "ЕСКД", str(exc))
                return
        else:
            view, subname = target
        try:
            balloon = position_tools.create_position_balloon(
                view, subname, source, int(entry["pos"]))
        except Exception as exc:
            QtWidgets.QMessageBox.warning(
                Gui.getMainWindow(), "ЕСКД", "Не удалось создать выноску:\n%s" % exc)
            return
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(balloon)


class PositionAuditCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_position.svg"),
            "MenuText": "Проверить позиции",
            "ToolTip": "Проверить соответствие номеров выносок составу спецификации",
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        doc = App.ActiveDocument
        page = find_page(doc)
        report = position_tools.audit_positions(doc, page)
        lines = [
            "Позиций в спецификации: %d" % report["specification_items"],
            "Выносок проверено: %d" % report["checked_balloons"],
        ]
        if report["errors"]:
            lines += ["", "Ошибки:"] + ["• " + text for text in report["errors"]]
        if report["warnings"]:
            lines += ["", "Предупреждения:"] + ["• " + text for text in report["warnings"]]
        if report["unrepresented"]:
            lines += ["", "Без выносок:"] + [
                "• %d — %s" % (entry["pos"], entry["title"])
                for entry in report["unrepresented"]]
        if report["ok"] and not report["warnings"] and not report["unrepresented"]:
            lines += ["", "Расхождений не найдено."]
        QtWidgets.QMessageBox.information(
            Gui.getMainWindow(), "Контроль позиций ЕСКД", "\n".join(lines))
