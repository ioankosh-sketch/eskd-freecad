# -*- coding: utf-8 -*-
"""Ассоциативные выноски-позиции и контроль связи со спецификацией."""

import json

import FreeCAD as App

from ESKD_Commands import annotation_links, eskd_spec

DELAY_MS = 150
_observer = None
_timer = None
_pending = set()
_updating = set()
_refresh_counts = {}


def _ensure(obj, prop_type, name, description):
    if name not in obj.PropertiesList:
        obj.addProperty(prop_type, name, "ЕСКД", description)


def _is_view(obj):
    try:
        return obj.isDerivedFrom("TechDraw::DrawViewPart")
    except Exception:
        return False


def _is_balloon(obj):
    try:
        return obj.isDerivedFrom("TechDraw::DrawViewBalloon")
    except Exception:
        return False


def _linked_balloons(doc):
    return [obj for obj in doc.Objects
            if _is_balloon(obj) and bool(getattr(obj, "ESKD_AutoPosition", False))]


def load_positions(doc, page=None):
    pages = [page] if page is not None else []
    pages += [obj for obj in doc.Objects
              if obj.isDerivedFrom("TechDraw::DrawPage") and obj not in pages]
    for candidate in pages:
        raw = getattr(candidate, "SpecificationPositions", "")
        if raw:
            try:
                return {str(key): int(value) for key, value in json.loads(raw).items()}
            except Exception:
                pass
        for view in getattr(candidate, "Views", []):
            raw = getattr(view, "PositionsJson", "")
            if raw:
                try:
                    return {str(key): int(value) for key, value in json.loads(raw).items()}
                except Exception:
                    pass
    for obj in doc.Objects:
        raw = getattr(obj, "PositionsJson", "")
        if raw:
            try:
                return {str(key): int(value) for key, value in json.loads(raw).items()}
            except Exception:
                continue
    return {}


def position_for_object(items, obj):
    if obj is None:
        return None
    name = str(getattr(obj, "Name", ""))
    designation = eskd_spec._designation(obj)
    title = str(getattr(obj, "Label", ""))
    for entry in items:
        if name in entry.get("obj_names", [entry.get("obj_name", "")]):
            return int(entry["pos"])
    for entry in items:
        if (entry.get("designation", "") == designation
                and entry.get("title", "") == title):
            return int(entry["pos"])
    return None


def create_position_balloon(view, subname, source, pos, offset=(25.0, 20.0)):
    if not _is_view(view):
        raise ValueError("Выберите вид TechDraw для выноски")
    if source is None:
        raise ValueError("Не выбрано изделие спецификации")
    point = annotation_links._datum_point(view, subname)
    doc = view.Document
    page = view.findParentPage()
    balloon = doc.addObject("TechDraw::DrawViewBalloon", "Position")
    page.addView(balloon)
    balloon.SourceView = view
    balloon.Label = "Позиция %s — %s" % (pos, getattr(source, "Label", ""))
    balloon.Text = str(int(pos))
    balloon.BubbleShape = "Circular"
    balloon.EndType = "Filled arrow"
    _ensure(balloon, "App::PropertyBool", "ESKD_AutoPosition",
            "Обновлять номер и положение по спецификации и виду")
    _ensure(balloon, "App::PropertyLink", "ESKD_SourceObject",
            "Изделие спецификации")
    _ensure(balloon, "App::PropertyString", "ESKD_SourceName",
            "Имя изделия спецификации")
    _ensure(balloon, "App::PropertyLink", "ESKD_LinkedView",
            "Вид TechDraw для привязки стрелки")
    _ensure(balloon, "App::PropertyString", "ESKD_AnchorSubelement",
            "Вершина или ребро вида")
    _ensure(balloon, "App::PropertyDistance", "ESKD_OffsetX",
            "Смещение выноски от точки привязки")
    _ensure(balloon, "App::PropertyDistance", "ESKD_OffsetY",
            "Смещение выноски от точки привязки")
    balloon.ESKD_AutoPosition = True
    balloon.ESKD_SourceObject = source
    balloon.ESKD_SourceName = source.Name
    balloon.ESKD_LinkedView = view
    balloon.ESKD_AnchorSubelement = str(subname)
    balloon.ESKD_OffsetX = float(offset[0])
    balloon.ESKD_OffsetY = float(offset[1])
    refresh_position(balloon, load_positions(doc, page))
    doc.recompute()
    return balloon


def refresh_position(balloon, positions=None):
    if not _is_balloon(balloon) or not getattr(balloon, "ESKD_AutoPosition", False):
        return False
    doc = balloon.Document
    view = getattr(balloon, "ESKD_LinkedView", None) or getattr(balloon, "SourceView", None)
    if view is None:
        return False
    subname = str(getattr(balloon, "ESKD_AnchorSubelement", ""))
    point = annotation_links._datum_point(view, subname)
    balloon.OriginX = point.x
    balloon.OriginY = point.y
    target = annotation_links._page_point(view, point)
    balloon.X = target.x + float(getattr(balloon, "ESKD_OffsetX", 25.0))
    balloon.Y = target.y + float(getattr(balloon, "ESKD_OffsetY", 20.0))
    source = getattr(balloon, "ESKD_SourceObject", None)
    source_name = str(getattr(balloon, "ESKD_SourceName", "")
                      or getattr(source, "Name", ""))
    if positions is None:
        positions = load_positions(doc, view.findParentPage())
    if source_name in positions:
        balloon.Text = str(positions[source_name])
        balloon.Label = "Позиция %s — %s" % (
            positions[source_name], getattr(source, "Label", source_name))
    return True


def audit_positions(doc, page=None):
    items = eskd_spec.collect_items(doc, root=eskd_spec.root_for_page(page))
    positions = load_positions(doc, page)
    expected = {name: pos for name, pos in positions.items()}
    errors = []
    warnings = []
    represented = set()
    seen = set()
    balloons = [obj for obj in doc.Objects if _is_balloon(obj)]
    for balloon in balloons:
        source = getattr(balloon, "ESKD_SourceObject", None)
        name = str(getattr(balloon, "ESKD_SourceName", "")
                   or getattr(source, "Name", ""))
        if not name:
            continue
        if name not in expected:
            errors.append("%s: изделие %s отсутствует в спецификации" % (balloon.Name, name))
            continue
        pos = expected[name]
        represented.add(pos)
        if str(balloon.Text).strip() != str(pos):
            errors.append("%s: указано %s, в спецификации %s" % (
                balloon.Name, balloon.Text, pos))
        view = getattr(balloon, "SourceView", None)
        key = (getattr(view, "Name", ""), name, pos)
        if key in seen:
            warnings.append("Повторная выноска позиции %s на виде %s" % (
                pos, getattr(view, "Label", "")))
        seen.add(key)
    unrepresented = [
        {"pos": int(entry["pos"]), "title": entry["title"]}
        for entry in items if int(entry["pos"]) not in represented
    ]
    return {
        "checked_balloons": len(balloons),
        "specification_items": len(items),
        "errors": errors,
        "warnings": warnings,
        "unrepresented": unrepresented,
        "ok": not errors,
    }


def refresh_linked_positions(doc):
    if doc is None or doc.Name in _updating:
        return 0
    _updating.add(doc.Name)
    try:
        positions = load_positions(doc)
        count = 0
        for balloon in _linked_balloons(doc):
            if refresh_position(balloon, positions):
                count += 1
        if count:
            doc.recompute()
        _refresh_counts[doc.Name] = _refresh_counts.get(doc.Name, 0) + 1
        return count
    except Exception as exc:
        App.Console.PrintError("ЕСКД: не удалось обновить позиции: %s\n" % exc)
        return 0
    finally:
        _updating.discard(doc.Name)


def _schedule(doc):
    if doc is None or doc.Name in _updating or not _linked_balloons(doc):
        return
    _pending.add(doc.Name)
    if _timer is not None:
        _timer.start(DELAY_MS)


def process_pending():
    pending = sorted(_pending)
    _pending.clear()
    result = {}
    for name in pending:
        if name in App.listDocuments():
            result[name] = refresh_linked_positions(App.getDocument(name))
    return result


class PositionObserver:
    def slotChangedObject(self, obj, prop):
        doc = getattr(obj, "Document", None)
        if doc is None or doc.Name in _updating:
            return
        if _is_balloon(obj):
            if prop in {"ESKD_AutoPosition", "ESKD_AnchorSubelement",
                        "ESKD_OffsetX", "ESKD_OffsetY"}:
                _schedule(doc)
            return
        if _is_view(obj) and prop in annotation_links._VIEW_PROPERTIES:
            _schedule(doc)
            return
        if prop in {"SpecificationPositions", "PositionsJson"}:
            _schedule(doc)
            return
        if prop in {"Label", "Label2", "Designation", "Обозначение"}:
            _schedule(doc)

    def slotRecomputedObject(self, obj):
        if _is_view(obj):
            _schedule(getattr(obj, "Document", None))


def install_observer(use_timer=True):
    global _observer, _timer
    if _observer is None:
        if not hasattr(App, "addDocumentObserver"):
            return False
        _observer = PositionObserver()
        App.addDocumentObserver(_observer)
    if use_timer and _timer is None:
        from PySide import QtCore
        _timer = QtCore.QTimer()
        _timer.setSingleShot(True)
        _timer.timeout.connect(process_pending)
    return True
