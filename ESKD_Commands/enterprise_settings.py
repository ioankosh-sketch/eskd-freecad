# -*- coding: utf-8 -*-
"""Постоянные реквизиты предприятия, оформление и шаблоны ТТ.

Настройки хранятся в параметрах пользователя FreeCAD, а не в документе.
Реквизиты подставляются только в пустые поля форматки. Встроенные шаблоны
находятся в ресурсах аддона; пользовательские хранятся отдельным JSON-списком.
"""

import json
import math
import os

import FreeCAD as App

from ESKD_Commands.eskd_common import RESOURCES

PARAMETER_PATH = "User parameter:BaseApp/Preferences/Mod/ESKD/Enterprise"
TEMPLATE_FILE = os.path.join(RESOURCES, "data", "techreq_templates.json")
CUSTOM_TEMPLATES_KEY = "TechReqTemplates"

DEFAULTS = {
    "organization": "",
    "developer": "",
    "checker": "",
    "approver": "",
    "techreq_font": "GOSTRUS",
    "techreq_size_mm": 5.0,
    "dimension_font": "GOSTRUS",
    "dimension_size_mm": 5.0,
    "dimension_arrow_mm": 3.5,
    "dimension_line_mm": 0.35,
}
STRING_KEYS = (
    "organization", "developer", "checker", "approver",
    "techreq_font", "dimension_font",
)
FLOAT_KEYS = (
    "techreq_size_mm", "dimension_size_mm",
    "dimension_arrow_mm", "dimension_line_mm",
)
FLOAT_LIMITS = {
    "techreq_size_mm": (2.5, 20.0),
    "dimension_size_mm": (2.5, 20.0),
    "dimension_arrow_mm": (1.0, 20.0),
    "dimension_line_mm": (0.05, 2.0),
}
STAMP_FIELDS = {
    "organization": "Организация",
    "developer": "Разработал",
    "checker": "Проверил",
    "approver": "Утвердил",
}
FONT_SIZES_MM = (2.5, 3.5, 5.0, 7.0, 10.0, 14.0, 20.0)


def parameters():
    return App.ParamGet(PARAMETER_PATH)


def _number(key, value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return DEFAULTS[key]
    low, high = FLOAT_LIMITS[key]
    if not math.isfinite(number) or not low <= number <= high:
        return DEFAULTS[key]
    return number


def load_settings():
    """Вернуть все настройки с безопасными значениями по умолчанию."""
    params = parameters()
    result = dict(DEFAULTS)
    for key in STRING_KEYS:
        result[key] = params.GetString(key, DEFAULTS[key]).strip()
        if key.endswith("_font") and not result[key]:
            result[key] = DEFAULTS[key]
    for key in FLOAT_KEYS:
        result[key] = _number(key, params.GetFloat(key, DEFAULTS[key]))
    return result


def save_settings(values):
    """Сохранить только известные настройки и вернуть нормализованный словарь."""
    current = load_settings()
    params = parameters()
    for key in STRING_KEYS:
        value = str(values.get(key, current[key]) or "").strip()
        if key.endswith("_font") and not value:
            value = DEFAULTS[key]
        params.SetString(key, value)
        current[key] = value
    for key in FLOAT_KEYS:
        value = _number(key, values.get(key, current[key]))
        params.SetFloat(key, value)
        current[key] = value
    return current


def apply_enterprise_to_texts(texts, doc=None, only_empty=True):
    """Дополнить существующие поля форматки, не затирая ручной ввод.

    CreatedBy и Company документа имеют приоритет над постоянными настройками.
    Ключи, которых нет в конкретной SVG-форматке, не добавляются.
    """
    result = dict(texts or {})
    settings = load_settings()
    for setting_key, field in STAMP_FIELDS.items():
        if field not in result:
            continue
        if only_empty and str(result.get(field, "") or "").strip():
            continue
        value = settings[setting_key]
        if doc is not None and setting_key == "developer":
            value = str(getattr(doc, "CreatedBy", "") or "").strip() or value
        elif doc is not None and setting_key == "organization":
            value = str(getattr(doc, "Company", "") or "").strip() or value
        if value:
            result[field] = value
    return result


def apply_enterprise_to_template(template, doc=None, only_empty=True):
    """Дополнить реквизиты объекта DrawSVGTemplate, если он поддерживает поля."""
    if template is None or not hasattr(template, "EditableTexts"):
        return False
    fields = dict(template.EditableTexts or {})
    updated = apply_enterprise_to_texts(fields, doc=doc, only_empty=only_empty)
    if updated == fields:
        return False
    template.EditableTexts = updated
    return True


def _validate_template(record):
    if not isinstance(record, dict):
        raise ValueError("Шаблон ТТ должен быть объектом JSON.")
    name = str(record.get("name", "") or "").strip()
    text = str(record.get("text", "") or "").strip()
    if not name or not text:
        raise ValueError("Имя и текст шаблона ТТ не должны быть пустыми.")
    return {"name": name, "text": text}


def builtin_templates():
    path = TEMPLATE_FILE
    with open(path, "r", encoding="utf-8-sig") as stream:
        records = json.load(stream)
    if not isinstance(records, list):
        raise ValueError("Файл встроенных шаблонов ТТ должен содержать список.")
    return [_validate_template(record) for record in records]


def custom_templates():
    raw = parameters().GetString(CUSTOM_TEMPLATES_KEY, "[]").strip() or "[]"
    try:
        records = json.loads(raw)
        if not isinstance(records, list):
            return []
        result = []
        for record in records:
            try:
                result.append(_validate_template(record))
            except ValueError:
                continue
        return result
    except (TypeError, ValueError):
        # Повреждённая пользовательская строка не должна блокировать верстак.
        return []


def all_templates():
    """Встроенные шаблоны, затем пользовательские, в порядке сохранения."""
    return builtin_templates() + custom_templates()


def get_template(name):
    wanted = str(name or "").strip().casefold()
    for record in all_templates():
        if record["name"].casefold() == wanted:
            return dict(record)
    return None


def save_custom_template(name, text, previous_name=None):
    """Создать или обновить пользовательский шаблон, не меняя встроенные."""
    record = _validate_template({"name": name, "text": text})
    previous = str(previous_name or "").strip()
    builtins = {item["name"].casefold() for item in builtin_templates()}
    if record["name"].casefold() in builtins:
        raise ValueError("Встроенный шаблон нельзя перезаписать. Сохраните копию с новым именем.")
    customs = custom_templates()
    previous_index = None
    for index, item in enumerate(customs):
        folded = item["name"].casefold()
        if folded == record["name"].casefold() and item["name"].casefold() != previous.casefold():
            raise ValueError("Шаблон с таким именем уже существует.")
        if previous and folded == previous.casefold():
            previous_index = index
    if previous_index is None:
        customs.append(record)
    else:
        customs[previous_index] = record
    _write_custom_templates(customs)
    return dict(record)


def delete_custom_template(name):
    """Удалить только пользовательский шаблон; вернуть True при удалении."""
    wanted = str(name or "").strip().casefold()
    customs = custom_templates()
    filtered = [item for item in customs if item["name"].casefold() != wanted]
    if len(filtered) == len(customs):
        return False
    _write_custom_templates(filtered)
    return True


def _write_custom_templates(records):
    raw = json.dumps(records, ensure_ascii=False, indent=2)
    parameters().SetString(CUSTOM_TEMPLATES_KEY, raw)
