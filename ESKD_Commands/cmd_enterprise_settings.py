# -*- coding: utf-8 -*-
"""Настройки предприятия, оформления и пользовательских шаблонов ТТ."""

import os

import FreeCADGui as Gui
from PySide import QtWidgets

from ESKD_Commands import enterprise_settings
from ESKD_Commands.eskd_common import ICONS


class TechReqTemplatesPanel(QtWidgets.QWidget):
    """Общий редактор шаблонов для настроек и команды вставки ТТ."""

    def __init__(self, parent=None):
        super(TechReqTemplatesPanel, self).__init__(parent)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Шаблон:"))
        self.template_combo = QtWidgets.QComboBox()
        row.addWidget(self.template_combo, 1)
        layout.addLayout(row)

        self.editor = QtWidgets.QPlainTextEdit()
        self.editor.setPlaceholderText("Введите или выберите текст технических требований")
        layout.addWidget(self.editor)

        buttons = QtWidgets.QHBoxLayout()
        self.replace_button = QtWidgets.QPushButton("Загрузить")
        self.replace_button.setToolTip("Заменить текст в поле выбранным шаблоном")
        self.append_button = QtWidgets.QPushButton("Добавить в текст")
        self.append_button.setToolTip("Добавить выбранный шаблон после текущего текста")
        self.save_button = QtWidgets.QPushButton("Сохранить как…")
        self.delete_button = QtWidgets.QPushButton("Удалить")
        buttons.addWidget(self.replace_button)
        buttons.addWidget(self.append_button)
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.delete_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self.template_combo.currentIndexChanged.connect(self.load_selected)
        self.replace_button.clicked.connect(self.load_selected)
        self.append_button.clicked.connect(self.append_selected)
        self.save_button.clicked.connect(self.save_as)
        self.delete_button.clicked.connect(self.delete_selected)
        self.refresh_templates()

    def refresh_templates(self, select_name=None):
        previous = select_name or self.template_combo.currentText()
        self.template_combo.blockSignals(True)
        self.template_combo.clear()
        for record in enterprise_settings.all_templates():
            kind = "встроенный" if record in enterprise_settings.builtin_templates() else "пользовательский"
            self.template_combo.addItem(record["name"], record)
        self.template_combo.blockSignals(False)
        index = self.template_combo.findText(previous)
        self.template_combo.setCurrentIndex(max(0, index))
        self.load_selected()
        self._update_buttons()

    def selected_template(self):
        return self.template_combo.currentData()

    def is_custom_selected(self):
        name = self.template_combo.currentText()
        return any(item["name"] == name for item in enterprise_settings.custom_templates())

    def load_selected(self, *args):
        record = self.selected_template()
        if record:
            self.editor.setPlainText(record["text"])
        self._update_buttons()

    def append_selected(self):
        record = self.selected_template()
        if not record:
            return
        current = self.editor.toPlainText().strip()
        self.editor.setPlainText((current + "\n" + record["text"]).strip())

    def save_as(self):
        current_name = self.template_combo.currentText()
        suggested = current_name if self.is_custom_selected() else current_name + " — пользовательский"
        name, accepted = QtWidgets.QInputDialog.getText(
            self, "Сохранить шаблон ТТ", "Имя пользовательского шаблона:",
            QtWidgets.QLineEdit.Normal, suggested)
        if not accepted:
            return
        try:
            record = enterprise_settings.save_custom_template(
                name, self.editor.toPlainText(), previous_name=current_name)
        except ValueError as exc:
            QtWidgets.QMessageBox.warning(self, "Шаблоны ТТ", str(exc))
            return
        self.refresh_templates(record["name"])

    def delete_selected(self):
        record = self.selected_template()
        if not record or not self.is_custom_selected():
            QtWidgets.QMessageBox.information(
                self, "Шаблоны ТТ", "Встроенный шаблон удалить нельзя. Можно сохранить и изменить его копию.")
            return
        answer = QtWidgets.QMessageBox.question(
            self, "Удаление шаблона", "Удалить пользовательский шаблон «%s»?" % record["name"])
        if answer != QtWidgets.QMessageBox.Yes:
            return
        enterprise_settings.delete_custom_template(record["name"])
        self.refresh_templates()

    def _update_buttons(self):
        custom = self.is_custom_selected()
        self.delete_button.setEnabled(custom)
        self.save_button.setText("Сохранить" if custom else "Сохранить как…")


class EnterpriseSettingsDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super(EnterpriseSettingsDialog, self).__init__(parent)
        self.setWindowTitle("Настройки предприятия — ЕСКД")
        self.resize(680, 590)
        layout = QtWidgets.QVBoxLayout(self)
        self.tabs = QtWidgets.QTabWidget()
        layout.addWidget(self.tabs)

        details = QtWidgets.QWidget()
        details_layout = QtWidgets.QVBoxLayout(details)
        details_layout.addWidget(QtWidgets.QLabel(
            "Реквизиты сохраняются для текущего пользователя FreeCAD.\n"
            "Заполняются только пустые поля; ручной ввод и данные документа не затираются."))
        form = QtWidgets.QFormLayout()
        self.organization_edit = QtWidgets.QLineEdit()
        self.developer_edit = QtWidgets.QLineEdit()
        self.checker_edit = QtWidgets.QLineEdit()
        self.approver_edit = QtWidgets.QLineEdit()
        form.addRow("Организация:", self.organization_edit)
        form.addRow("Разработал:", self.developer_edit)
        form.addRow("Проверил:", self.checker_edit)
        form.addRow("Утвердил:", self.approver_edit)
        details_layout.addLayout(form)
        details_layout.addStretch(1)
        self.tabs.addTab(details, "Реквизиты")

        style = QtWidgets.QWidget()
        style_form = QtWidgets.QFormLayout(style)
        self.techreq_font_edit = QtWidgets.QLineEdit()
        self.techreq_size_combo = self._size_combo()
        self.dimension_font_edit = QtWidgets.QLineEdit()
        self.dimension_size_combo = self._size_combo()
        self.arrow_spin = QtWidgets.QDoubleSpinBox()
        self.arrow_spin.setRange(1.0, 20.0)
        self.arrow_spin.setDecimals(2)
        self.arrow_spin.setSingleStep(0.5)
        self.arrow_spin.setSuffix(" мм")
        self.line_spin = QtWidgets.QDoubleSpinBox()
        self.line_spin.setRange(0.05, 2.0)
        self.line_spin.setDecimals(2)
        self.line_spin.setSingleStep(0.05)
        self.line_spin.setSuffix(" мм")
        style_form.addRow("Шрифт ТТ:", self.techreq_font_edit)
        style_form.addRow("Высота ТТ:", self.techreq_size_combo)
        style_form.addRow("Шрифт размеров:", self.dimension_font_edit)
        style_form.addRow("Высота размерного текста:", self.dimension_size_combo)
        style_form.addRow("Длина стрелки:", self.arrow_spin)
        style_form.addRow("Толщина размерной линии:", self.line_spin)
        self.tabs.addTab(style, "Оформление")

        self.templates_panel = TechReqTemplatesPanel()
        self.tabs.addTab(self.templates_panel, "Шаблоны ТТ")

        self.defaults_button = QtWidgets.QPushButton("Значения по умолчанию")
        self.defaults_button.setToolTip("Сбросить значения полей диалога; пользовательские шаблоны сохраняются")
        self.defaults_button.clicked.connect(self.reset_fields)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Save).setText("Сохранить")
        buttons.addButton(self.defaults_button, QtWidgets.QDialogButtonBox.ResetRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.load()

    @staticmethod
    def _size_combo():
        combo = QtWidgets.QComboBox()
        for size in enterprise_settings.FONT_SIZES_MM:
            combo.addItem(("%s мм" % str(size).replace(".", ",")), size)
        return combo

    @staticmethod
    def _select_size(combo, value):
        index = combo.findData(float(value))
        combo.setCurrentIndex(index if index >= 0 else combo.findData(5.0))

    def values(self):
        return {
            "organization": self.organization_edit.text(),
            "developer": self.developer_edit.text(),
            "checker": self.checker_edit.text(),
            "approver": self.approver_edit.text(),
            "techreq_font": self.techreq_font_edit.text(),
            "techreq_size_mm": self.techreq_size_combo.currentData(),
            "dimension_font": self.dimension_font_edit.text(),
            "dimension_size_mm": self.dimension_size_combo.currentData(),
            "dimension_arrow_mm": self.arrow_spin.value(),
            "dimension_line_mm": self.line_spin.value(),
        }

    def populate(self, values):
        self.organization_edit.setText(values["organization"])
        self.developer_edit.setText(values["developer"])
        self.checker_edit.setText(values["checker"])
        self.approver_edit.setText(values["approver"])
        self.techreq_font_edit.setText(values["techreq_font"])
        self._select_size(self.techreq_size_combo, values["techreq_size_mm"])
        self.dimension_font_edit.setText(values["dimension_font"])
        self._select_size(self.dimension_size_combo, values["dimension_size_mm"])
        self.arrow_spin.setValue(values["dimension_arrow_mm"])
        self.line_spin.setValue(values["dimension_line_mm"])

    def load(self):
        self.populate(enterprise_settings.load_settings())

    def reset_fields(self):
        self.populate(enterprise_settings.DEFAULTS)
        self.templates_panel.refresh_templates("Типовые требования")

    def accept(self):
        enterprise_settings.save_settings(self.values())
        # Настройки применяются к новым размерам; существующие объекты и документ
        # не изменяются до явного запуска соответствующих команд.
        from ESKD_Commands import cmd_dim_style
        cmd_dim_style._set_default_preferences()
        super(EnterpriseSettingsDialog, self).accept()


class EnterpriseSettingsCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_enterprise_settings.svg"),
            "MenuText": "Настройки предприятия",
            "ToolTip": "Реквизиты организации, оформление и пользовательские шаблоны ТТ",
        }

    def IsActive(self):
        return True

    def Activated(self):
        dialog = EnterpriseSettingsDialog(Gui.getMainWindow())
        dialog.exec_()
