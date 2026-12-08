# -*- coding: utf-8 -*-
"""Отдельное немодальное окно ИИ-помощника ЕСКД без внешних SDK."""

import os
import threading

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from ESKD_Commands import ai_assistant
from ESKD_Commands.eskd_common import ICONS

_ACTIVE_DIALOG = None
_PARAM_PATH = "User parameter:BaseApp/Preferences/Mod/ESKD/AIAssistant"


class AIRequestWorker(QtCore.QThread):
    succeeded = QtCore.Signal(str)
    failed = QtCore.Signal(str)

    def __init__(self, config, messages, parent=None):
        super(AIRequestWorker, self).__init__(parent)
        self.config = config
        self.messages = messages
        self.cancel_event = threading.Event()

    def cancel(self):
        self.cancel_event.set()
        self.requestInterruption()

    def run(self):
        try:
            answer = ai_assistant.request_completion(
                self.config["provider"], self.config["endpoint"], self.config["model"],
                self.config["api_key"], self.messages, self.config.get("folder_id", ""),
                cancel_event=self.cancel_event)
            if not self.cancel_event.is_set():
                self.succeeded.emit(answer)
        except Exception as exc:
            self.failed.emit(ai_assistant._safe_message(
                exc, (self.config.get("api_key", ""),)))


class AIAssistantDialog(QtWidgets.QDialog):
    def __init__(self):
        super(AIAssistantDialog, self).__init__(Gui.getMainWindow())
        self.setWindowTitle("ИИ помощник — ЕСКД")
        self.setWindowFlag(QtCore.Qt.Window, True)
        self.setModal(False)
        self.resize(790, 760)
        self.worker = None
        self.history = []
        self.session_keys = {}
        self._close_when_finished = False
        self.params = App.ParamGet(_PARAM_PATH)
        self._build_ui()
        self._restore_settings()
        self._provider_changed()
        self._refresh_context()

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        intro = QtWidgets.QLabel(
            "Текстовый помощник по FreeCAD и ЕСКД. Он только советует и не изменяет документ. "
            "Ответы ИИ могут содержать ошибки — ГОСТ и размеры проверяйте по первоисточнику.")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        provider_row = QtWidgets.QHBoxLayout()
        provider_row.addWidget(QtWidgets.QLabel("Сервис:"))
        self.provider = QtWidgets.QComboBox()
        for key, data in ai_assistant.PROVIDERS.items():
            self.provider.addItem(data["title"], key)
        self.provider.currentIndexChanged.connect(self._provider_changed)
        provider_row.addWidget(self.provider, 1)
        self.always_on_top = QtWidgets.QCheckBox("Поверх остальных окон")
        self.always_on_top.toggled.connect(self._set_on_top)
        provider_row.addWidget(self.always_on_top)
        layout.addLayout(provider_row)

        self.context_enabled = QtWidgets.QCheckBox("Передавать контекст активного документа")
        self.context_enabled.setChecked(True)
        self.context_enabled.toggled.connect(self._refresh_context)
        layout.addWidget(self.context_enabled)
        self.context_preview = QtWidgets.QPlainTextEdit()
        self.context_preview.setReadOnly(True)
        self.context_preview.setMaximumBlockCount(100)
        self.context_preview.setFixedHeight(108)
        self.context_preview.setPlaceholderText("Контекст документа не передаётся")
        layout.addWidget(self.context_preview)
        refresh = QtWidgets.QPushButton("Обновить сводку")
        refresh.clicked.connect(self._refresh_context)
        layout.addWidget(refresh)

        self.settings_box = QtWidgets.QGroupBox("Настройки API")
        self.settings_box.setCheckable(True)
        self.settings_box.setChecked(False)
        settings = QtWidgets.QFormLayout(self.settings_box)
        self.api_key = QtWidgets.QLineEdit()
        self.api_key.setEchoMode(QtWidgets.QLineEdit.Password)
        self.api_key.setClearButtonEnabled(True)
        self.api_key.textChanged.connect(self._key_changed)
        key_row = QtWidgets.QHBoxLayout()
        key_row.addWidget(self.api_key, 1)
        show_key = QtWidgets.QCheckBox("Показать")
        show_key.toggled.connect(lambda visible: self.api_key.setEchoMode(
            QtWidgets.QLineEdit.Normal if visible else QtWidgets.QLineEdit.Password))
        key_row.addWidget(show_key)
        settings.addRow("API-ключ:", key_row)
        self.folder_id = QtWidgets.QLineEdit()
        self.folder_id.setClearButtonEnabled(True)
        self.folder_label = QtWidgets.QLabel("Folder ID:")
        settings.addRow(self.folder_label, self.folder_id)
        self.endpoint = QtWidgets.QLineEdit()
        self.endpoint.setClearButtonEnabled(True)
        settings.addRow("Endpoint:", self.endpoint)
        self.model = QtWidgets.QLineEdit()
        self.model.setClearButtonEnabled(True)
        settings.addRow("Модель:", self.model)
        self.provider_help = QtWidgets.QLabel()
        self.provider_help.setOpenExternalLinks(True)
        self.provider_help.setWordWrap(True)
        settings.addRow("Документация:", self.provider_help)
        security = QtWidgets.QLabel(
            "Ключ не сохраняется в FCStd, журнале и настройках FreeCAD. Поле хранится только "
            "до закрытия FreeCAD. Доступ и расходы определяются тарифом сервиса; постоянная "
            "бесплатность API не гарантируется.")
        security.setWordWrap(True)
        settings.addRow(security)
        layout.addWidget(self.settings_box)

        layout.addWidget(QtWidgets.QLabel("<b>Ваш запрос</b>"))
        self.question = QtWidgets.QPlainTextEdit()
        self.question.setPlaceholderText(
            "Например: как оформить спецификацию для выделенного болта? Ctrl+Enter — отправить")
        self.question.setMaximumHeight(115)
        self.question.installEventFilter(self)
        layout.addWidget(self.question)
        layout.addWidget(QtWidgets.QLabel("<b>Ответ помощника</b>"))
        self.answer = QtWidgets.QTextBrowser()
        self.answer.setOpenExternalLinks(True)
        self.answer.setReadOnly(True)
        layout.addWidget(self.answer, 1)

        self.status = QtWidgets.QLabel("Готов к работе. Для запроса нужен ваш API-ключ.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QtWidgets.QHBoxLayout()
        self.send_button = QtWidgets.QPushButton("Отправить")
        self.send_button.clicked.connect(self.send_request)
        buttons.addWidget(self.send_button)
        self.stop_button = QtWidgets.QPushButton("Остановить")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_request)
        buttons.addWidget(self.stop_button)
        copy_button = QtWidgets.QPushButton("Копировать ответ")
        copy_button.clicked.connect(self.copy_answer)
        buttons.addWidget(copy_button)
        clear_button = QtWidgets.QPushButton("Очистить")
        clear_button.clicked.connect(self.clear_conversation)
        buttons.addWidget(clear_button)
        buttons.addStretch(1)
        close_button = QtWidgets.QPushButton("Закрыть")
        close_button.clicked.connect(self.close)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

    def _provider_key(self):
        return self.provider.currentData()

    def _provider_changed(self, *args):
        old_key = getattr(self, "_loaded_provider", None)
        if old_key:
            self.session_keys[old_key] = self.api_key.text()
            self._save_provider_settings(old_key)
        key = self._provider_key()
        data = ai_assistant.PROVIDERS[key]
        self._loaded_provider = key
        self.api_key.blockSignals(True)
        self.api_key.setText(self.session_keys.get(key, ""))
        self.api_key.blockSignals(False)
        env_present = bool(ai_assistant.environment_key(key))
        self.api_key.setPlaceholderText(
            "Используется %s из окружения" % data["env"] if env_present
            else "Ключ текущего сеанса; не сохраняется")
        self.endpoint.setText(self.params.GetString(key + "_endpoint", data["endpoint"]))
        self.model.setText(self.params.GetString(key + "_model", data["model"]))
        self.folder_id.setText(self.params.GetString("alice_folder", ""))
        is_alice = key == "alice"
        self.folder_id.setVisible(is_alice)
        self.folder_label.setVisible(is_alice)
        self.provider_help.setText(
            '<a href="%s">Открыть официальную инструкцию API</a>' % data["help"])

    def _key_changed(self, text):
        if hasattr(self, "_loaded_provider"):
            self.session_keys[self._loaded_provider] = text

    def _save_provider_settings(self, key):
        self.params.SetString(key + "_endpoint", self.endpoint.text().strip())
        self.params.SetString(key + "_model", self.model.text().strip())
        if key == "alice":
            self.params.SetString("alice_folder", self.folder_id.text().strip())

    def _save_settings(self):
        self._save_provider_settings(self._provider_key())
        self.params.SetInt("provider", self.provider.currentIndex())
        self.params.SetBool("context", self.context_enabled.isChecked())
        self.params.SetBool("on_top", self.always_on_top.isChecked())
        geometry = self.geometry()
        self.params.SetInt("x", geometry.x())
        self.params.SetInt("y", geometry.y())
        self.params.SetInt("width", geometry.width())
        self.params.SetInt("height", geometry.height())

    def _restore_settings(self):
        index = self.params.GetInt("provider", 0)
        self.provider.setCurrentIndex(max(0, min(self.provider.count() - 1, index)))
        self.context_enabled.setChecked(self.params.GetBool("context", True))
        width = self.params.GetInt("width", 790)
        height = self.params.GetInt("height", 760)
        self.resize(width, height)
        x = self.params.GetInt("x", -1)
        y = self.params.GetInt("y", -1)
        if x >= 0 and y >= 0:
            self.move(x, y)
        self.always_on_top.setChecked(self.params.GetBool("on_top", False))

    def _set_on_top(self, enabled):
        visible = self.isVisible()
        self.setWindowFlag(QtCore.Qt.WindowStaysOnTopHint, enabled)
        if visible:
            self.show()

    def _refresh_context(self):
        if not self.context_enabled.isChecked():
            self.context_preview.clear()
            self.context_preview.setEnabled(False)
            return
        self.context_preview.setEnabled(True)
        data = ai_assistant.context_summary(App.ActiveDocument, Gui.Selection.getSelection())
        self.context_preview.setPlainText(ai_assistant.format_context(data))

    def eventFilter(self, obj, event):
        if obj is self.question and event.type() == QtCore.QEvent.KeyPress:
            if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter) and \
                    event.modifiers() & QtCore.Qt.ControlModifier:
                self.send_request()
                return True
        return super(AIAssistantDialog, self).eventFilter(obj, event)

    def _busy(self, busy):
        self.send_button.setEnabled(not busy)
        self.stop_button.setEnabled(busy)
        self.provider.setEnabled(not busy)
        self.settings_box.setEnabled(not busy)

    def send_request(self):
        if self.worker is not None and self.worker.isRunning():
            return
        question = self.question.toPlainText().strip()
        if not question:
            self.status.setText("Введите текст запроса.")
            self.question.setFocus()
            return
        key = self._provider_key()
        api_key = self.api_key.text().strip() or ai_assistant.environment_key(key)
        if not api_key:
            self.settings_box.setChecked(True)
            self.api_key.setFocus()
            self.status.setText("Введите API-ключ: он не сохраняется после закрытия FreeCAD.")
            return
        self._refresh_context()
        context = self.context_preview.toPlainText() if self.context_enabled.isChecked() else ""
        messages = ai_assistant.build_messages(question, self.history, context)
        config = {
            "provider": key, "endpoint": self.endpoint.text().strip(),
            "model": self.model.text().strip(), "folder_id": self.folder_id.text().strip(),
            "api_key": api_key,
        }
        self._save_settings()
        self._pending_question = question
        self.worker = AIRequestWorker(config, messages, self)
        self.worker.succeeded.connect(self._request_succeeded)
        self.worker.failed.connect(self._request_failed)
        self.worker.finished.connect(self._request_finished)
        self._busy(True)
        self.answer.setPlainText("Ожидается ответ сервиса…")
        self.status.setText("Запрос отправлен в %s. Документ не блокируется." %
                            ai_assistant.PROVIDERS[key]["title"])
        self.worker.start()

    def stop_request(self):
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()
            self.stop_button.setEnabled(False)
            self.status.setText("Останавливаю запрос…")

    def _request_succeeded(self, text):
        self.history.append({"role": "user", "content": self._pending_question})
        self.history.append({"role": "assistant", "content": text})
        self.history = self.history[-20:]
        self.answer.setPlainText(text)
        self.status.setText("Ответ получен. Проверяйте инженерные сведения перед применением.")

    def _request_failed(self, message):
        self.answer.setPlainText("Не удалось получить ответ.\n\n" + message)
        self.status.setText("Запрос завершился с ошибкой. Ключ в сообщении скрыт.")

    def _request_finished(self):
        self._busy(False)
        if self.worker is not None:
            self.worker.deleteLater()
            self.worker = None
        if self._close_when_finished:
            self._close_when_finished = False
            self.close()

    def copy_answer(self):
        text = self.answer.toPlainText()
        if text:
            QtWidgets.QApplication.clipboard().setText(text)
            self.status.setText("Ответ скопирован в буфер обмена.")

    def clear_conversation(self):
        self.history = []
        self.question.clear()
        self.answer.clear()
        self.status.setText("История текущего диалога очищена.")

    def closeEvent(self, event):
        self._save_settings()
        if self.worker is not None and self.worker.isRunning():
            self._close_when_finished = True
            self.worker.cancel()
            self.status.setText("Окно закроется после остановки сетевого запроса…")
            event.ignore()
            return
        event.accept()


def show_assistant():
    global _ACTIVE_DIALOG
    if _ACTIVE_DIALOG is not None:
        try:
            _ACTIVE_DIALOG.show()
            _ACTIVE_DIALOG.raise_()
            _ACTIVE_DIALOG.activateWindow()
            return _ACTIVE_DIALOG
        except RuntimeError:
            _ACTIVE_DIALOG = None
    dialog = AIAssistantDialog()
    _ACTIVE_DIALOG = dialog

    def clear_reference():
        global _ACTIVE_DIALOG
        _ACTIVE_DIALOG = None

    dialog.destroyed.connect(clear_reference)
    dialog.show()
    return dialog


class AIAssistantCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_ai_assistant.svg"),
            "MenuText": "ИИ помощник",
            "ToolTip": "Отдельное текстовое окно: Квен, Кими, Алиса или Дипсик; контекст документа передаётся по выбору",
        }

    def IsActive(self):
        return True

    def Activated(self):
        show_assistant()
