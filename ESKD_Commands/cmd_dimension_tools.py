# -*- coding: utf-8 -*-
"""Команды расширенного нанесения размеров в верстаке ЕСКД."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from ESKD_Commands import dimension_tools
from ESKD_Commands.eskd_common import ICONS, find_page


def _selection(view_only=False):
    result = []
    for item in Gui.Selection.getSelectionEx():
        obj = item.Object
        if not obj.isDerivedFrom("TechDraw::DrawViewPart"):
            continue
        names = list(getattr(item, "SubElementNames", None)
                     or getattr(item, "SubNames", None) or [])
        if names or view_only:
            result.append((obj, [str(name) for name in names]))
    return result


def _first_view(doc):
    for item in _selection(view_only=True):
        return item[0]
    page = find_page(doc)
    if page is not None:
        for view in getattr(page, "Views", []):
            if view.isDerivedFrom("TechDraw::DrawViewPart"):
                return view
    return None


def _selected_dimension():
    selected = [obj for obj in Gui.Selection.getSelection()
                if obj.isDerivedFrom("TechDraw::DrawViewDimension")]
    return selected[0] if len(selected) == 1 else None


class ChainDimensionCommand:
    def __init__(self, baseline=False):
        self.baseline = bool(baseline)

    def GetResources(self):
        title = "Размеры от базы" if self.baseline else "Цепочка размеров"
        return {"Pixmap": "TechDraw_LengthDimension", "MenuText": title,
                "ToolTip": title + ": выберите вершины одного вида в нужном порядке"}

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        selection = _selection()
        if len(selection) != 1:
            QtWidgets.QMessageBox.information(
                Gui.getMainWindow(), "ЕСКД", "Выберите вершины одного вида.")
            return
        view, names = selection[0]
        vertices = [name for name in names if name.startswith("Vertex")]
        dlg = QtWidgets.QDialog(Gui.getMainWindow())
        dlg.setWindowTitle("Размеры от базы" if self.baseline else "Цепочка размеров")
        form = QtWidgets.QFormLayout(dlg)
        direction = QtWidgets.QComboBox()
        direction.addItems(["Горизонтальные", "Вертикальные", "Параллельные"])
        form.addRow("Направление:", direction)
        offset = QtWidgets.QDoubleSpinBox()
        offset.setRange(-500.0, 500.0)
        offset.setValue(-20.0)
        offset.setSuffix(" мм")
        form.addRow("Шаг / отступ:", offset)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec_() != QtWidgets.QDialog.Accepted:
            return
        dim_type = ["DistanceX", "DistanceY", "Distance"][direction.currentIndex()]
        try:
            if self.baseline:
                result = dimension_tools.create_baseline_dimensions(
                    view, vertices, dim_type, offset.value())
            else:
                result = dimension_tools.create_chain_dimensions(
                    view, vertices, dim_type, offset.value())
        except Exception as exc:
            QtWidgets.QMessageBox.warning(Gui.getMainWindow(), "ЕСКД", str(exc))
            return
        Gui.Selection.clearSelection()
        for dim in result:
            Gui.Selection.addSelection(dim)


class AutoDimensionCommand:
    def GetResources(self):
        return {"Pixmap": "TechDraw_Dimension", "MenuText": "Авторазмеры",
                "ToolTip": "Автоматически нанести габариты вида и диаметры окружностей"}

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        view = _first_view(App.ActiveDocument)
        if view is None:
            return
        try:
            result = dimension_tools.create_auto_dimensions(view)
        except Exception as exc:
            QtWidgets.QMessageBox.warning(Gui.getMainWindow(), "ЕСКД", str(exc))
            return
        QtWidgets.QMessageBox.information(
            Gui.getMainWindow(), "ЕСКД", "Создано авторазмеров: %d." % len(result))


class ThreadDimensionCommand:
    def GetResources(self):
        return {"Pixmap": "TechDraw_DiameterDimension", "MenuText": "Резьба",
                "ToolTip": "Метрическая резьба на выбранном диаметре или круговом ребре"}

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        dim = _selected_dimension()
        target = None
        if dim is None:
            selection = _selection()
            for view, names in selection:
                edges = [name for name in names if name.startswith("Edge")]
                if edges:
                    target = (view, edges[0])
                    break
            if target is None:
                QtWidgets.QMessageBox.information(
                    Gui.getMainWindow(), "ЕСКД",
                    "Выберите размер диаметра или круговое ребро вида.")
                return
        dlg = QtWidgets.QDialog(Gui.getMainWindow())
        dlg.setWindowTitle("Метрическая резьба")
        form = QtWidgets.QFormLayout(dlg)
        pitch = QtWidgets.QLineEdit("")
        pitch.setPlaceholderText("Пусто — крупный шаг, например 1,5")
        form.addRow("Шаг, мм:", pitch)
        internal = QtWidgets.QCheckBox("Внутренняя резьба")
        form.addRow(internal)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec_() != QtWidgets.QDialog.Accepted:
            return
        try:
            pitch_value = None if not pitch.text().strip() else float(pitch.text().replace(",", "."))
            if dim is not None:
                result = dimension_tools.apply_thread(dim, pitch_value, internal.isChecked())
            else:
                result = dimension_tools.create_thread_dimension(
                    target[0], target[1], pitch_value, internal.isChecked())
        except Exception as exc:
            QtWidgets.QMessageBox.warning(Gui.getMainWindow(), "ЕСКД", str(exc))
            return
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(result)


class ExtendedFitCommand:
    def GetResources(self):
        return {"Pixmap": os.path.join(ICONS, "ESKD_fit.svg"),
                "MenuText": "Расширенная посадка",
                "ToolTip": "H7, h6, H8, h7, f7, k6 или ручные неравные отклонения"}

    def IsActive(self):
        return _selected_dimension() is not None

    def Activated(self):
        dim = _selected_dimension()
        if dim is None:
            return
        dlg = QtWidgets.QDialog(Gui.getMainWindow())
        dlg.setWindowTitle("Расширенная посадка / отклонения")
        form = QtWidgets.QFormLayout(dlg)
        preset = QtWidgets.QComboBox()
        preset.addItems(dimension_tools.FIT_PRESETS + ["Ручные отклонения"])
        form.addRow("Поле допуска:", preset)
        upper = QtWidgets.QDoubleSpinBox()
        lower = QtWidgets.QDoubleSpinBox()
        for field in (upper, lower):
            field.setRange(-10.0, 10.0)
            field.setDecimals(4)
            field.setSingleStep(0.01)
            field.setSuffix(" мм")
        upper.setValue(0.025)
        lower.setValue(0.0)
        form.addRow("Верхнее:", upper)
        form.addRow("Нижнее:", lower)

        def update_fields(index):
            enabled = index == len(dimension_tools.FIT_PRESETS)
            upper.setEnabled(enabled)
            lower.setEnabled(enabled)
        preset.currentIndexChanged.connect(update_fields)
        update_fields(preset.currentIndex())
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec_() != QtWidgets.QDialog.Accepted:
            return
        try:
            if preset.currentIndex() < len(dimension_tools.FIT_PRESETS):
                dimension_tools.apply_fit(dim, preset.currentText())
            else:
                dimension_tools.apply_tolerance(dim, upper.value(), lower.value())
        except Exception as exc:
            QtWidgets.QMessageBox.warning(Gui.getMainWindow(), "ЕСКД", str(exc))
