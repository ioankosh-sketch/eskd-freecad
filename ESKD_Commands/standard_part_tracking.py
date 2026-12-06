# -*- coding: utf-8 -*-
"""Автоматическое слежение стандартных изделий за посадочной геометрией.

Ссылка FaceN/EdgeN должна оставаться действительной после изменения детали.
При топологической замене грани или кромки изделие не перемещается вслепую:
сохраняется последняя корректная посадка, а ошибка записывается в свойства.
Автоматическое сохранение документа не выполняется.
"""

import FreeCAD as App

from ESKD_Commands import standard_part_placement

AUTO_PROPERTY = "ESKD_AttachmentAutoUpdate"
STATUS_PROPERTY = "ESKD_AttachmentStatus"
ERROR_PROPERTY = "ESKD_AttachmentError"
DELAY_MS = 200

_observer = None
_timer = None
_pending = set()
_updating = set()
_update_counts = {}

_TARGET_PROPERTIES = {"Shape", "Placement", "Group", "AttachmentOffset"}


def tracked_parts(doc):
    """Все стандартные изделия документа, имеющие свойство привязки."""
    if doc is None:
        return []
    return [obj for obj in doc.Objects
            if getattr(obj, "ESKD_StandardPart", False)
            and "ESKD_AttachmentReference" in getattr(obj, "PropertiesList", [])]


def auto_update_enabled(obj):
    # Привязки версий 0.12–0.17 без нового свойства тоже поддерживаются.
    return bool(getattr(obj, AUTO_PROPERTY, True))


def ensure_tracking_properties(obj, enabled=True):
    defaults = (
        ("App::PropertyBool", AUTO_PROPERTY, bool(enabled),
         "Автоматически следить за посадочной гранью или отверстием"),
        ("App::PropertyString", STATUS_PROPERTY, "Активна",
         "Состояние автоматической привязки"),
        ("App::PropertyString", ERROR_PROPERTY, "",
         "Последняя ошибка автоматической привязки"),
    )
    for kind, name, value, description in defaults:
        if name not in obj.PropertiesList:
            obj.addProperty(kind, name, "Привязка ЕСКД", description)
            setattr(obj, name, value)


def set_auto_update(obj, enabled):
    """Включить или отключить слежение для отдельного изделия."""
    was_enabled = auto_update_enabled(obj)
    ensure_tracking_properties(obj, enabled)
    setattr(obj, AUTO_PROPERTY, bool(enabled))
    if enabled and not was_enabled:
        _set_status(obj, "Активна", "")
        _schedule(obj.Document)


def _set_status(obj, status, error=""):
    ensure_tracking_properties(obj)
    if str(getattr(obj, STATUS_PROPERTY, "")) != status:
        setattr(obj, STATUS_PROPERTY, status)
    if str(getattr(obj, ERROR_PROPERTY, "")) != error:
        setattr(obj, ERROR_PROPERTY, error)


def _reference(obj):
    reference = getattr(obj, "ESKD_AttachmentReference", None)
    if not reference:
        raise standard_part_placement.AttachmentError(
            "Ссылка на посадочную геометрию отсутствует.")
    try:
        target, subelements = reference
        subelement = list(subelements)[0]
    except Exception as exc:
        raise standard_part_placement.AttachmentError(
            "Некорректная ссылка на посадочную геометрию: %s" % exc)
    if target is None or not subelement:
        raise standard_part_placement.AttachmentError(
            "Посадочный объект или подэлемент не задан.")
    if target.Document != obj.Document:
        raise standard_part_placement.AttachmentError(
            "Посадочная геометрия находится в другом документе.")
    return target, subelement


def _parent_container(obj):
    for container in obj.Document.Objects:
        if container.TypeId == "App::Part" and obj in list(container.Group):
            return container
    return None


def _same_rotation(first, second, tolerance=1.0e-10):
    left = list(first.Q)
    right = list(second.Q)
    if sum(a * b for a, b in zip(left, right)) < 0.0:
        right = [-value for value in right]
    return max(abs(a - b) for a, b in zip(left, right)) <= tolerance


def _same_placement(first, second):
    return ((first.Base - second.Base).Length <= 1.0e-7
            and _same_rotation(first.Rotation, second.Rotation))


def _refresh_part(obj, force=False):
    ensure_tracking_properties(obj)
    if not auto_update_enabled(obj) and not force:
        return {"object": obj.Name, "ok": True, "changed": False,
                "status": "disabled", "error": ""}
    previous = App.Placement(obj.Placement)
    try:
        target, subelement = _reference(obj)
        picked_point = None
        if subelement.startswith("Face"):
            # Для цилиндра выбираем кромку, ближайшую к прежней посадке.
            picked_point = getattr(obj, "ESKD_AttachmentPoint", None)
        attachment = standard_part_placement.resolve_attachment(
            target, subelement, picked_point)
        standard_part_placement.validate_hole(
            attachment, str(getattr(obj, "ESKD_PartType", "")),
            float(getattr(obj, "ESKD_ThreadDiameter", 0.0)))
        container = _parent_container(obj) or _parent_container(target)
        placement = standard_part_placement.local_placement(
            attachment["placement"], container)
        changed = not _same_placement(previous, placement)
        if changed:
            obj.Placement = placement
        standard_part_placement.add_attachment_properties(
            obj, target, subelement, attachment)
        _set_status(obj, "Активна", "")
        if changed:
            key = (obj.Document.Name, obj.Name)
            _update_counts[key] = _update_counts.get(key, 0) + 1
        return {"object": obj.Name, "ok": True, "changed": changed,
                "status": "updated" if changed else "unchanged", "error": "",
                "point": [attachment["point"].x, attachment["point"].y,
                          attachment["point"].z],
                "normal": [attachment["normal"].x, attachment["normal"].y,
                           attachment["normal"].z]}
    except Exception as exc:
        # Не меняем Placement при повреждённой ссылке или недопустимом отверстии.
        obj.Placement = previous
        _set_status(obj, "Ошибка привязки", str(exc))
        App.Console.PrintError(
            "ЕСКД: %s: %s\n" % (getattr(obj, "Label", obj.Name), exc))
        return {"object": obj.Name, "ok": False, "changed": False,
                "status": "error", "error": str(exc)}


def refresh_part(obj, force=False):
    """Обновить одно изделие, включая ручной вызов с force=True."""
    doc = getattr(obj, "Document", None)
    if doc is None:
        return {"object": getattr(obj, "Name", ""), "ok": False,
                "changed": False, "status": "error",
                "error": "Объект не принадлежит документу."}
    if doc.Name in _updating:
        return {"object": obj.Name, "ok": True, "changed": False,
                "status": "busy", "error": ""}
    _updating.add(doc.Name)
    try:
        result = _refresh_part(obj, force=force)
        if result["changed"]:
            doc.recompute()
        return result
    finally:
        _updating.discard(doc.Name)


def refresh_document(doc, force=False):
    """Обновить все привязанные изделия документа одной группой."""
    empty = {"checked": 0, "changed": 0, "errors": 0, "results": []}
    if doc is None or doc.Name in _updating:
        return empty
    parts = tracked_parts(doc)
    if not parts:
        return empty
    _updating.add(doc.Name)
    results = []
    try:
        for obj in parts:
            results.append(_refresh_part(obj, force=force))
        changed = sum(1 for result in results if result["changed"])
        if changed:
            doc.recompute()
        return {"checked": len(results), "changed": changed,
                "errors": sum(1 for result in results if not result["ok"]),
                "results": results}
    finally:
        _updating.discard(doc.Name)


def update_count(obj):
    """Число фактических перемещений для диагностики и регрессий."""
    return _update_counts.get((obj.Document.Name, obj.Name), 0)


def _is_target(doc, candidate):
    for obj in tracked_parts(doc):
        try:
            reference = getattr(obj, "ESKD_AttachmentReference", None)
            if reference and reference[0] is candidate:
                return True
        except Exception:
            continue
    return False


def _schedule(doc):
    if doc is None or doc.Name in _updating or not tracked_parts(doc):
        return
    _pending.add(doc.Name)
    if _timer is not None:
        _timer.start(DELAY_MS)


def process_pending():
    """Выполнить отложенные обновления; используется таймером и тестами."""
    pending = sorted(_pending)
    _pending.clear()
    result = {}
    for name in pending:
        if name in App.listDocuments():
            result[name] = refresh_document(App.getDocument(name))
    return result


class StandardPartTrackingObserver:
    def slotChangedObject(self, obj, prop):
        doc = getattr(obj, "Document", None)
        if doc is None or doc.Name in _updating:
            return
        if getattr(obj, "ESKD_StandardPart", False):
            if prop in {AUTO_PROPERTY, "ESKD_AttachmentReference"}:
                if prop != AUTO_PROPERTY or auto_update_enabled(obj):
                    _schedule(doc)
            return
        if prop in _TARGET_PROPERTIES and _is_target(doc, obj):
            _schedule(doc)
        elif obj.TypeId == "App::Part" and prop in _TARGET_PROPERTIES:
            # Контейнер может изменить глобальную посадку вложенной детали.
            _schedule(doc)

    def slotRecomputedObject(self, obj):
        doc = getattr(obj, "Document", None)
        if doc is None or doc.Name in _updating:
            return
        if _is_target(doc, obj) or obj.TypeId == "App::Part":
            _schedule(doc)

    def slotDeletedObject(self, obj):
        doc = getattr(obj, "Document", None)
        if doc is not None and _is_target(doc, obj):
            _schedule(doc)


def install_observer(use_timer=True):
    """Установить один наблюдатель и, в GUI, один таймер задержки."""
    global _observer, _timer
    if _observer is None:
        if not hasattr(App, "addDocumentObserver"):
            App.Console.PrintError(
                "ЕСКД: эта версия FreeCAD не поддерживает наблюдатели документа; "
                "автослежение стандартных изделий недоступно.\n")
            return False
        _observer = StandardPartTrackingObserver()
        App.addDocumentObserver(_observer)
    if use_timer and _timer is None:
        from PySide import QtCore
        _timer = QtCore.QTimer()
        _timer.setSingleShot(True)
        _timer.timeout.connect(process_pending)
    return True
