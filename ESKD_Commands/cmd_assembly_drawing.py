# -*- coding: utf-8 -*-
"""Мастер «Сборочный чертёж»: сборка, лист, проекции и спецификация."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from ESKD_Commands import assembly_drawing
from ESKD_Commands.eskd_common import FORMAT_NAMES, ICONS


class AssemblyDrawingDialog(QtWidgets.QDialog):
    def __init__(self, doc, parent=None):
        super(AssemblyDrawingDialog, self).__init__(parent)
        self.doc = doc
        self.assemblies = assembly_drawing.find_assemblies(doc)
        self.setWindowTitle("Сборочный чертёж — ЕСКД")
        self.setMinimumWidth(470)

        layout = QtWidgets.QVBoxLayout(self)
        intro = QtWidgets.QLabel(
            "Выберите контейнер App::Part. Будут созданы лист с основной надписью, "
            "связанные проекции всей сборки и спецификация её непосредственного состава.")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        self.assembly = QtWidgets.QComboBox()
        for obj in self.assemblies:
            self.assembly.addItem("%s — компонентов: %d" % (obj.Label, len(obj.Group)), obj.Name)
        selected = [obj for obj in Gui.Selection.getSelection() if obj in self.assemblies]
        if selected:
            self.assembly.setCurrentIndex(self.assemblies.index(selected[0]))
        form.addRow("Сборка App::Part:", self.assembly)

        self.format = QtWidgets.QComboBox()
        self.format.addItems(FORMAT_NAMES)
        self.format.setCurrentText("А3")
        form.addRow("Формат:", self.format)
        self.orientation = QtWidgets.QComboBox()
        self.orientation.addItems(["Книжная", "Альбомная"])
        self.orientation.setCurrentText("Альбомная")
        form.addRow("Ориентация:", self.orientation)

        self.scale = QtWidgets.QComboBox()
        for title, value in (("Автоматически", 0.0), ("1:1", 1.0), ("2:1", 2.0),
                             ("5:1", 5.0), ("1:2", 0.5), ("1:5", 0.2), ("1:10", 0.1)):
            self.scale.addItem(title, value)
        form.addRow("Масштаб:", self.scale)

        self.spec_mode = QtWidgets.QComboBox()
        self.spec_mode.addItem("На отдельных листах текущего документа", "sheet")
        self.spec_mode.addItem("В отдельном документе FreeCAD (FCStd)", "document")
        self.spec_mode.addItem("Над основной надписью чертежа", "overlay")
        form.addRow("Спецификация:", self.spec_mode)

        views_box = QtWidgets.QGroupBox("Проекции (первый угол)")
        views_layout = QtWidgets.QGridLayout(views_box)
        self.views = {}
        labels = (("Front", "Главный вид"), ("Top", "Сверху"), ("Left", "Слева"),
                  ("Right", "Справа"), ("Bottom", "Снизу"), ("Rear", "Сзади"))
        for index, (name, title) in enumerate(labels):
            checkbox = QtWidgets.QCheckBox(title)
            checkbox.setChecked(name in ("Front", "Top", "Left"))
            if name == "Front":
                checkbox.setEnabled(False)
            self.views[name] = checkbox
            views_layout.addWidget(checkbox, index // 3, index % 3)
        layout.addWidget(views_box)

        self.auto_update = QtWidgets.QCheckBox(
            "Автоматически обновлять спецификацию при изменении сборки")
        self.auto_update.setChecked(True)
        layout.addWidget(self.auto_update)

        note = QtWidgets.QLabel(
            "После создания расставьте позиции командой «Автопозиция (выноска)». "
            "Документы автоматически не сохраняются.")
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText("Создать чертёж")
        buttons.button(QtWidgets.QDialogButtonBox.Cancel).setText("Отмена")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.format.currentTextChanged.connect(self._format_changed)
        self._format_changed(self.format.currentText())

    def _format_changed(self, fmt):
        self.orientation.setEnabled(fmt != "А4")
        if fmt == "А4":
            self.orientation.setCurrentText("Книжная")
        elif fmt in ("А3", "А2", "А1", "А0"):
            self.orientation.setCurrentText("Альбомная")

    def values(self):
        return {
            "assembly": self.assemblies[self.assembly.currentIndex()],
            "fmt": self.format.currentText(),
            "orientation": self.orientation.currentText(),
            "scale": float(self.scale.currentData()),
            "views": [name for name, checkbox in self.views.items() if checkbox.isChecked()],
            "spec_mode": self.spec_mode.currentData(),
            "auto_update": self.auto_update.isChecked(),
        }


class AssemblyDrawingCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_assembly_drawing.svg"),
            "MenuText": "Сборочный чертёж",
            "ToolTip": ("Мастер: выбрать App::Part и создать лист, проекции "
                        "и спецификацию всей сборки"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        doc = App.ActiveDocument
        if doc is None:
            return
        if not assembly_drawing.find_assemblies(doc):
            QtWidgets.QMessageBox.information(
                Gui.getMainWindow(), "Сборочный чертёж — ЕСКД",
                "Сначала поместите детали в контейнер App::Part.\n\n"
                "Непосредственное содержимое контейнера станет составом спецификации. "
                "Затем повторно запустите «Сборочный чертёж».")
            return
        dialog = AssemblyDrawingDialog(doc, Gui.getMainWindow())
        if dialog.exec_() != QtWidgets.QDialog.Accepted:
            return
        try:
            result = assembly_drawing.create_assembly_drawing(doc, **dialog.values())
        except Exception as exc:
            QtWidgets.QMessageBox.warning(
                Gui.getMainWindow(), "Сборочный чертёж — ЕСКД",
                "Не удалось создать сборочный чертёж:\n%s" % exc)
            return

        page = result["page"]
        if result["mode"] == "overlay" and result["spec_height"] > 220.0:
            QtWidgets.QMessageBox.warning(
                Gui.getMainWindow(), "Сборочный чертёж — ЕСКД",
                "Спецификация может не поместиться над основной надписью. "
                "Для автоматического разбиения выберите отдельные листы.")
        target_doc = result["spec_document"]
        if result["mode"] == "document" and not target_doc.FileName:
            filename, _selected = QtWidgets.QFileDialog.getSaveFileName(
                Gui.getMainWindow(), "Сохранить спецификацию",
                "Спецификация.FCStd", "Документ FreeCAD (*.FCStd)")
            if filename:
                if not filename.lower().endswith(".fcstd"):
                    filename += ".FCStd"
                target_doc.saveAs(filename)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(page)
