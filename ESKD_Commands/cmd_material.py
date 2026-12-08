# -*- coding: utf-8 -*-
"""Немодальное окно назначения материала детали по ГОСТ-справочнику."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from ESKD_Commands import materials
from ESKD_Commands.eskd_common import ICONS

_ACTIVE_DIALOGS = []


class CustomMaterialDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super(CustomMaterialDialog, self).__init__(parent)
        self.setWindowTitle("Пользовательский материал")
        self.setModal(True)
        self.resize(520, 330)
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        self.fields = {}
        for key, title in (
                ("name", "Наименование, например «Сталь 30ХГСА»:"),
                ("mark", "Марка:"), ("category", "Категория:"),
                ("standard", "ГОСТ / ТУ (необязательно):")):
            editor = QtWidgets.QLineEdit()
            self.fields[key] = editor
            form.addRow(title, editor)
        self.fields["category"].setText("Пользовательские материалы")
        self.density = QtWidgets.QDoubleSpinBox()
        self.density.setRange(1.0, 25000.0)
        self.density.setDecimals(2)
        self.density.setValue(7850.0)
        self.density.setSuffix(" кг/м³")
        form.addRow("Плотность:", self.density)
        self.source = QtWidgets.QLineEdit()
        self.source.setPlaceholderText("https://… — источник марки или плотности")
        form.addRow("Источник:", self.source)
        note = QtWidgets.QLabel(
            "Запись сохраняется в пользовательском профиле FreeCAD и не удаляется "
            "при обновлении аддона. Плотность применяется для расчёта массы.")
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Save).setText("Сохранить")
        buttons.button(QtWidgets.QDialogButtonBox.Cancel).setText("Отмена")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def accept(self):
        values = {key: editor.text() for key, editor in self.fields.items()}
        values["density"] = self.density.value()
        values["source"] = self.source.text().strip()
        values["density_source"] = self.source.text().strip()
        try:
            self.record = materials.save_custom_material(values)
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, "Материал", str(exc))
            return
        super(CustomMaterialDialog, self).accept()


class MaterialDialog(QtWidgets.QDialog):
    def __init__(self, target=None, parent=None):
        super(MaterialDialog, self).__init__(parent)
        self.target = target
        self.records = []
        self.setWindowTitle("Материал детали — ГОСТ-справочник ЕСКД")
        self.resize(980, 650)
        layout = QtWidgets.QVBoxLayout(self)

        target_layout = QtWidgets.QHBoxLayout()
        self.target_label = QtWidgets.QLabel()
        self.target_label.setWordWrap(True)
        target_layout.addWidget(self.target_label, 1)
        refresh_target = QtWidgets.QPushButton("Использовать текущее выделение")
        refresh_target.clicked.connect(self.update_target)
        target_layout.addWidget(refresh_target)
        layout.addLayout(target_layout)

        filters = QtWidgets.QHBoxLayout()
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Поиск: 40Х, нержавеющая, Д16, ГОСТ…")
        self.search.setClearButtonEnabled(True)
        filters.addWidget(self.search, 1)
        self.category = QtWidgets.QComboBox()
        filters.addWidget(self.category)
        layout.addLayout(filters)

        self.table = QtWidgets.QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Марка", "Наименование", "Стандарт", "Плотность, кг/м³", "Раздел"])
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        self.table.setColumnWidth(0, 105)
        self.table.setColumnWidth(2, 150)
        self.table.setColumnWidth(3, 130)
        self.table.setColumnWidth(4, 190)
        layout.addWidget(self.table, 1)

        self.details = QtWidgets.QLabel("Выберите материал в таблице.")
        self.details.setWordWrap(True)
        self.details.setOpenExternalLinks(True)
        self.details.setTextInteractionFlags(QtCore.Qt.TextBrowserInteraction)
        layout.addWidget(self.details)
        self.status = QtWidgets.QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        buttons_layout = QtWidgets.QHBoxLayout()
        add_button = QtWidgets.QPushButton("Добавить свой материал…")
        add_button.clicked.connect(self.add_custom)
        buttons_layout.addWidget(add_button)
        self.delete_button = QtWidgets.QPushButton("Удалить пользовательский")
        self.delete_button.clicked.connect(self.delete_custom)
        buttons_layout.addWidget(self.delete_button)
        buttons_layout.addStretch(1)
        self.assign_button = QtWidgets.QPushButton("Назначить выбранной детали")
        self.assign_button.setDefault(True)
        self.assign_button.clicked.connect(self.assign)
        buttons_layout.addWidget(self.assign_button)
        close_button = QtWidgets.QPushButton("Закрыть")
        close_button.clicked.connect(self.reject)
        buttons_layout.addWidget(close_button)
        layout.addLayout(buttons_layout)

        self.search.textChanged.connect(self.populate)
        self.category.currentIndexChanged.connect(self.populate)
        self.table.itemSelectionChanged.connect(self.selection_changed)
        self.reload()
        self.update_target()

    def selected_record(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        material_id = self.table.item(rows[0].row(), 0).data(QtCore.Qt.UserRole)
        return next((row for row in self.records if row["id"] == material_id), None)

    def reload(self, select_id=None):
        self.records = materials.all_materials()
        current_category = self.category.currentText()
        categories = sorted(set(row["category"] for row in self.records))
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItem("Все категории")
        self.category.addItems(categories)
        index = self.category.findText(current_category)
        self.category.setCurrentIndex(max(0, index))
        self.category.blockSignals(False)
        self.populate(select_id=select_id)

    def populate(self, *args, **kwargs):
        select_id = kwargs.get("select_id")
        query = self.search.text().strip().casefold()
        category = self.category.currentText()
        rows = [row for row in self.records
                if (category in ("", "Все категории") or row["category"] == category)
                and (not query or query in " ".join(str(row[key]) for key in (
                    "name", "mark", "category", "standard")).casefold())]
        self.table.setRowCount(len(rows))
        for index, record in enumerate(rows):
            values = [record["mark"], record["name"] + (" •" if record["custom"] else ""),
                      record["standard"] or "Пользовательский", "%.12g" % record["density"],
                      record["category"]]
            for column, value in enumerate(values):
                item = QtWidgets.QTableWidgetItem(value)
                if column == 0:
                    item.setData(QtCore.Qt.UserRole, record["id"])
                self.table.setItem(index, column, item)
            if record["id"] == select_id:
                self.table.selectRow(index)
        if self.table.rowCount() and not self.table.selectionModel().selectedRows():
            self.table.selectRow(0)
        self.selection_changed()

    def selection_changed(self):
        record = self.selected_record()
        self.delete_button.setEnabled(bool(record and record["custom"]))
        if record is None:
            self.details.setText("Выберите материал в таблице.")
            return
        links = []
        if record["source"]:
            links.append('<a href="%s">источник марки</a>' % record["source"])
        if record["density_source"] and record["density_source"] != record["source"]:
            links.append('<a href="%s">источник плотности</a>' % record["density_source"])
        self.details.setText(
            "<b>%s</b><br>Плотность: %.12g кг/м³. В штамп: %s.<br>%s" % (
                record["name"], record["density"], materials.stamp_text(record),
                " · ".join(links) or "Источник не указан"))

    def update_target(self):
        selection = Gui.Selection.getSelection()
        self.target = materials.material_target(selection[0]) if selection else None
        if self.target is not None:
            self.target_label.setText("Деталь: <b>%s</b>" % self.target.Label)
        else:
            self.target_label.setText(
                "Выделите деталь или PartDesign::Body в дереве/3D-виде, затем обновите выделение.")
        self.assign_button.setEnabled(self.target is not None)

    def assign(self):
        record = self.selected_record()
        if record is None or self.target is None:
            return
        try:
            target = materials.assign_material(self.target, record)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Материал детали", str(exc))
            return
        self.status.setText(
            "Назначено: %s → %s. Нажмите «Заполнить штамп по модели» для обновления чертежа." % (
                materials.stamp_text(record), target.Label))

    def add_custom(self):
        dialog = CustomMaterialDialog(self)
        if dialog.exec_() == QtWidgets.QDialog.Accepted:
            self.reload(select_id=dialog.record["id"])

    def delete_custom(self):
        record = self.selected_record()
        if record is None or not record["custom"]:
            return
        answer = QtWidgets.QMessageBox.question(
            self, "Удаление материала", "Удалить «%s» из пользовательского справочника?" % record["name"])
        if answer == QtWidgets.QMessageBox.Yes:
            materials.delete_custom_material(record["id"])
            self.reload()


class MaterialCommand:
    def GetResources(self):
        return {"Pixmap": os.path.join(ICONS, "ESKD_material.svg"),
                "MenuText": "Материал детали",
                "ToolTip": "Назначить материал по ГОСТ-справочнику; плотность для массы и штампа"}

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        selection = Gui.Selection.getSelection()
        target = materials.material_target(selection[0]) if selection else None
        dialog = MaterialDialog(target, Gui.getMainWindow())
        _ACTIVE_DIALOGS.append(dialog)
        dialog.finished.connect(lambda _result: _ACTIVE_DIALOGS.remove(dialog)
                                if dialog in _ACTIVE_DIALOGS else None)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
