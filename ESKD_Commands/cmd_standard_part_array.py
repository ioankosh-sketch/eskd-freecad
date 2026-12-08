# -*- coding: utf-8 -*-
"""Команда прямоугольного или кругового массива стандартных изделий."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from ESKD_Commands import standard_part_array
from ESKD_Commands.eskd_common import ICONS


class StandardPartArrayDialog(QtWidgets.QDialog):
    def __init__(self, master, parent=None):
        super(StandardPartArrayDialog, self).__init__(parent)
        self.master = master
        self.copies = []
        self.setWindowTitle("Массив стандартных изделий ЕСКД")
        self.resize(460, 360)
        layout = QtWidgets.QVBoxLayout(self)
        title = QtWidgets.QLabel("<b>Исходное изделие:</b> %s<br>%s" % (
            master.Label, master.Label2))
        title.setWordWrap(True)
        layout.addWidget(title)

        self.tabs = QtWidgets.QTabWidget()
        linear = QtWidgets.QWidget()
        linear_form = QtWidgets.QFormLayout(linear)
        self.count_x = self._count(2)
        self.count_y = self._count(1)
        self.spacing_x = self._spacing(30.0)
        self.spacing_y = self._spacing(30.0)
        linear_form.addRow("Элементов по X, включая исходный:", self.count_x)
        linear_form.addRow("Элементов по Y, включая исходный:", self.count_y)
        linear_form.addRow("Шаг по X:", self.spacing_x)
        linear_form.addRow("Шаг по Y:", self.spacing_y)
        self.tabs.addTab(linear, "Прямоугольный")

        circular = QtWidgets.QWidget()
        circular_form = QtWidgets.QFormLayout(circular)
        self.count_circular = self._count(4)
        self.count_circular.setMaximum(standard_part_array.MAX_COPIES)
        self.angle = self._spacing(360.0)
        self.angle.setRange(-36000.0, 36000.0)
        self.angle.setSuffix(" °")
        self.center = []
        circular_form.addRow("Элементов, включая исходный:", self.count_circular)
        circular_form.addRow("Суммарный угол:", self.angle)
        for axis in ("X", "Y", "Z"):
            spin = self._spacing(0.0)
            self.center.append(spin)
            circular_form.addRow("Центр, %s:" % axis, spin)
        self.tabs.addTab(circular, "Круговой вокруг Z")
        layout.addWidget(self.tabs)

        note = QtWidgets.QLabel(
            "Создаются независимые копии, которые учитываются в спецификации. "
            "Исходное изделие остаётся первым элементом. Посадочная привязка "
            "не копируется, чтобы все элементы не переместились в одну точку. "
            "Линейные шаги учитывают поворот изделия; центр кругового массива "
            "и его ось Z задаются в координатах текущей сборки.")
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText("Создать массив")
        buttons.button(QtWidgets.QDialogButtonBox.Cancel).setText("Отмена")
        buttons.accepted.connect(self.create_copies)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def _count(value):
        spin = QtWidgets.QSpinBox()
        spin.setRange(1, 50)
        spin.setValue(value)
        return spin

    @staticmethod
    def _spacing(value):
        spin = QtWidgets.QDoubleSpinBox()
        spin.setRange(-100000.0, 100000.0)
        spin.setDecimals(3)
        spin.setValue(value)
        spin.setSuffix(" мм")
        return spin

    def create_copies(self):
        try:
            if self.tabs.currentIndex() == 0:
                copies = standard_part_array.create_linear_array(
                    self.master, self.count_x.value(), self.count_y.value(),
                    self.spacing_x.value(), self.spacing_y.value())
            else:
                copies = standard_part_array.create_circular_array(
                    self.master, self.count_circular.value(), self.angle.value(),
                    [spin.value() for spin in self.center])
        except Exception as exc:
            QtWidgets.QMessageBox.critical(
                self, "ЕСКД", "Не удалось создать массив:\n%s" % exc)
            return False
        self.copies = copies
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(self.master)
        for obj in copies:
            Gui.Selection.addSelection(obj)
        App.Console.PrintMessage(
            "ЕСКД: массив создан; исходное изделие и копии: %d.\n" % (len(copies) + 1))
        self.accept()
        return True


class StandardPartArrayCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_standard_part_array.svg"),
            "MenuText": "Массив изделий",
            "ToolTip": ("Прямоугольный или круговой массив выбранного стандартного "
                        "изделия с учётом всех копий в спецификации"),
        }

    def IsActive(self):
        return any(getattr(obj, "ESKD_StandardPart", False)
                   for obj in Gui.Selection.getSelection())

    def Activated(self):
        selection = [obj for obj in Gui.Selection.getSelection()
                     if getattr(obj, "ESKD_StandardPart", False)]
        if len(selection) != 1:
            QtWidgets.QMessageBox.warning(
                Gui.getMainWindow(), "ЕСКД",
                "Выделите одно исходное стандартное изделие в дереве или 3D-виде.")
            return
        dialog = StandardPartArrayDialog(selection[0], Gui.getMainWindow())
        dialog.exec_()
