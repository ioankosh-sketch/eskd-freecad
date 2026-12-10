# -*- coding: utf-8 -*-
"""Автоматическое обновление спецификаций при изменении состава сборки.

Наблюдатель документа реагирует только на модельные объекты и их значимые
свойства. В GUI обновления объединяются таймером, чтобы серия изменений не
вызывала многократную перестройку таблицы. Автоматическое сохранение не
выполняется: пользователь сам сохраняет изменённые документы FreeCAD.
"""

import json

import FreeCAD as App


AUTO_PROPERTY = "SpecificationAutoUpdate"
MODE_PROPERTY = "SpecificationMode"
DELAY_MS = 700

_observer = None
_timer = None
_pending = set()
_updating = set()
_signatures = {}
_update_counts = {}

_RELEVANT_PROPERTIES = {
    "Group", "Label", "Label2", "Shape", "ShapeMaterial",
    "Designation", "Обозначение", "ESKD_Раздел", "ESKD_Section",
}
_MODES = {"sheet", "document", "overlay"}


def _ensure_property(obj, prop_type, name, description):
    if name not in obj.PropertiesList:
        obj.addProperty(prop_type, name, "ЕСКД", description)


def _is_page(obj):
    try:
        return obj.isDerivedFrom("TechDraw::DrawPage")
    except Exception:
        return False


def _is_model_object(obj):
    type_id = str(getattr(obj, "TypeId", "") or "")
    return (type_id in {"App::Part", "App::Link"}
            or type_id.startswith("Part"))


def _signature(items):
    """Состав, влияющий на таблицу, без параметров самой спецификации."""
    data = [(entry.get("obj_name", ""), entry.get("designation", ""),
             entry.get("title", ""), entry.get("section", ""),
             entry.get("qty", 0), entry.get("pos", 0)) for entry in items]
    return json.dumps(data, ensure_ascii=False)


def _has_specification(page):
    if str(getattr(page, MODE_PROPERTY, "") or "") in _MODES:
        return True
    if (str(getattr(page, "SpecificationPage", "") or "")
            or str(getattr(page, "SpecificationDocument", "") or "")):
        return True
    return any("PositionsJson" in getattr(view, "PropertiesList", [])
               for view in getattr(page, "Views", []))


def source_pages(doc):
    """Чертёжные листы-источники спецификаций в документе."""
    if doc is None:
        return []
    return [obj for obj in doc.Objects
            if _is_page(obj)
            and not getattr(obj, "ESKD_Specification", False)
            and _has_specification(obj)]


def _mode(page):
    mode = str(getattr(page, MODE_PROPERTY, "") or "")
    if mode in _MODES:
        return mode
    if str(getattr(page, "SpecificationDocument", "") or ""):
        return "document"
    if str(getattr(page, "SpecificationPage", "") or ""):
        return "sheet"
    return "overlay"


def auto_update_enabled(page):
    # Спецификации версий 0.7.x без нового свойства тоже поддерживаются.
    return bool(getattr(page, AUTO_PROPERTY, True))


def set_auto_update(page, enabled):
    was_enabled = auto_update_enabled(page)
    _ensure_property(page, "App::PropertyBool", AUTO_PROPERTY,
                     "Автоматически обновлять спецификацию при изменении сборки")
    setattr(page, AUTO_PROPERTY, bool(enabled))
    if enabled and not was_enabled:
        _schedule(page.Document)


def _source_signature(page, items):
    from ESKD_Commands import cmd_spec
    identity = cmd_spec._source_identity(page.Document, page)
    return _signature(items) + json.dumps(identity, ensure_ascii=False, sort_keys=True)


def register_source(page, mode):
    """Зарегистрировать лист после ручного создания/обновления таблицы."""
    if AUTO_PROPERTY not in page.PropertiesList:
        _ensure_property(page, "App::PropertyBool", AUTO_PROPERTY,
                         "Автоматически обновлять спецификацию при изменении сборки")
        setattr(page, AUTO_PROPERTY, True)
    _ensure_property(page, "App::PropertyString", MODE_PROPERTY,
                     "Способ размещения: sheet, document или overlay")
    setattr(page, MODE_PROPERTY, mode)
    install_observer(use_timer=False)
    from ESKD_Commands import eskd_spec
    items = eskd_spec.collect_items(
        page.Document, root=eskd_spec.root_for_page(page))
    _signatures[(page.Document.Name, page.Name)] = _source_signature(page, items)


def _schedule(doc):
    if doc is None or doc.Name in _updating or not source_pages(doc):
        return
    _pending.add(doc.Name)
    if _timer is not None:
        _timer.start(DELAY_MS)


def refresh_source_page(page, force=False):
    """Обновить одну спецификацию; вернуть результат ядра или None."""
    if not auto_update_enabled(page) and not force:
        return None
    doc = page.Document
    if doc.Name in _updating:
        return None
    mode = _mode(page)
    if mode == "document":
        target_name = str(getattr(page, "SpecificationDocument", "") or "")
        # Закрытый отдельный документ не создаём и не открываем автоматически.
        if target_name and target_name not in App.listDocuments():
            return None

    from ESKD_Commands import cmd_spec, eskd_spec
    items = eskd_spec.collect_items(doc, root=eskd_spec.root_for_page(page))
    signature = _source_signature(page, items)
    key = (doc.Name, page.Name)
    if not force and _signatures.get(key) == signature:
        return None

    _updating.add(doc.Name)
    try:
        result = cmd_spec.create_specification(doc, page, items, mode)
        _signatures[key] = signature
        _update_counts[key] = _update_counts.get(key, 0) + 1
        App.Console.PrintMessage(
            "ЕСКД: спецификация обновлена автоматически; позиций: %d.\n" % len(items))
        return result
    except Exception as exc:
        App.Console.PrintError(
            "ЕСКД: не удалось автоматически обновить спецификацию: %s\n" % exc)
        return None
    finally:
        _updating.discard(doc.Name)


def refresh_document(doc, force=False):
    """Обновить все включённые спецификации документа."""
    results = []
    for page in source_pages(doc):
        result = refresh_source_page(page, force=force)
        if result is not None:
            results.append(result)
    return results


def process_pending():
    """Выполнить отложенные обновления; используется таймером и тестами."""
    pending = sorted(_pending)
    _pending.clear()
    results = []
    for name in pending:
        if name not in App.listDocuments():
            continue
        results.extend(refresh_document(App.getDocument(name)))
    return results


def update_count(page):
    """Число автоматических обновлений (для диагностики и регрессий)."""
    return _update_counts.get((page.Document.Name, page.Name), 0)


class SpecificationObserver:
    def slotCreatedObject(self, obj):
        if _is_model_object(obj):
            _schedule(getattr(obj, "Document", None))

    def slotDeletedObject(self, obj):
        if _is_model_object(obj):
            _schedule(getattr(obj, "Document", None))

    def slotChangedObject(self, obj, prop):
        if _is_model_object(obj) and prop in _RELEVANT_PROPERTIES:
            _schedule(getattr(obj, "Document", None))
        elif (_is_page(obj) and prop == AUTO_PROPERTY
              and auto_update_enabled(obj)):
            _schedule(getattr(obj, "Document", None))


def install_observer(use_timer=True):
    """Установить один наблюдатель и, в GUI, один таймер задержки."""
    global _observer, _timer
    if _observer is None:
        if not hasattr(App, "addDocumentObserver"):
            App.Console.PrintError(
                "ЕСКД: эта версия FreeCAD не поддерживает наблюдатели документа; "
                "автообновление спецификации недоступно.\n")
            return False
        _observer = SpecificationObserver()
        App.addDocumentObserver(_observer)
    if use_timer and _timer is None:
        from PySide import QtCore
        _timer = QtCore.QTimer()
        _timer.setSingleShot(True)
        _timer.timeout.connect(process_pending)
    return True
