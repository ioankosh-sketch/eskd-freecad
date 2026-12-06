# -*- coding: utf-8 -*-
"""Диалог выбора формата и ориентации листа."""

from PySide import QtWidgets

from ESKD_Commands.eskd_common import FORMAT_NAMES


def choose_format(parent, first=True):
    """Показывает диалог. Возвращает (формат, ориентация) или None."""
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle("Первый лист" if first else "Последующий лист")
    dlg.setMinimumWidth(260)

    layout = QtWidgets.QVBoxLayout(dlg)
    form = QtWidgets.QFormLayout()
    layout.addLayout(form)

    combo_format = QtWidgets.QComboBox()
    combo_format.addItems(FORMAT_NAMES)
    form.addRow("Формат:", combo_format)

    combo_orient = QtWidgets.QComboBox()
    combo_orient.addItems(["Книжная", "Альбомная"])
    form.addRow("Ориентация:", combo_orient)

    def on_format_changed(fmt):
        # По ГОСТ 2.301-68 формат А4 — только книжный
        combo_orient.setEnabled(fmt != "А4")
        if fmt == "А4":
            combo_orient.setCurrentText("Книжная")
        elif fmt in ("А3", "А2", "А1", "А0"):
            combo_orient.setCurrentText("Альбомная")
    combo_format.currentTextChanged.connect(on_format_changed)
    on_format_changed(combo_format.currentText())

    buttons = QtWidgets.QDialogButtonBox(
        QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    buttons.button(QtWidgets.QDialogButtonBox.Ok).setText("Создать")
    buttons.button(QtWidgets.QDialogButtonBox.Cancel).setText("Отмена")
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    layout.addWidget(buttons)

    if dlg.exec_() == QtWidgets.QDialog.Accepted:
        return combo_format.currentText(), combo_orient.currentText()
    return None
