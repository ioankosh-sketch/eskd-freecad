# -*- coding: utf-8 -*-
"""Привязка обозначений ЕСКД к геометрии TechDraw и их автообновление."""

import math

import FreeCAD as App

from ESKD_Commands import eskd_annotations


DELAY_MS = 100
_observer = None
_timer = None
_pending = set()
_updating = set()
_letter_sources = {}
_refresh_counts = {}

_VIEW_PROPERTIES = {
    "X", "Y", "Scale", "ScaleType", "Rotation", "Direction", "XDirection",
    "Source", "XSource", "Perspective", "Focus", "CoarseView",
}
_SECTION_PROPERTIES = _VIEW_PROPERTIES | {
    "BaseView", "SectionNormal", "SectionOrigin", "SectionDirection",
    "SectionLineStretch", "SectionSymbol",
}


def _ensure(obj, prop_type, name, description):
    if name not in obj.PropertiesList:
        obj.addProperty(prop_type, name, "ЕСКД", description)


def _is_view(obj):
    try:
        return obj.isDerivedFrom("TechDraw::DrawViewPart")
    except Exception:
        return False


def _is_section(obj):
    try:
        return obj.isDerivedFrom("TechDraw::DrawViewSection")
    except Exception:
        return False


def _is_symbol(obj):
    try:
        return obj.isDerivedFrom("TechDraw::DrawViewSymbol")
    except Exception:
        return False


def _is_linked_symbol(obj):
    return (_is_symbol(obj)
            and bool(getattr(obj, "ESKD_AutoPosition", False)))


def _rotate(vector, angle_degrees):
    angle = math.radians(float(angle_degrees))
    cosine, sine = math.cos(angle), math.sin(angle)
    return App.Vector(vector.x * cosine - vector.y * sine,
                      vector.x * sine + vector.y * cosine, 0.0)


def _normalized(vector):
    length = math.hypot(vector.x, vector.y)
    if length < 1.0e-9:
        raise ValueError("Направление разреза не проецируется на базовый вид")
    return App.Vector(vector.x / length, vector.y / length, 0.0)


def _page_point(view, conventional_point):
    scale = float(view.getScale())
    local = App.Vector(conventional_point.x * scale,
                       conventional_point.y * scale, 0.0)
    local = _rotate(local, float(view.Rotation))
    return App.Vector(float(view.X) + local.x, float(view.Y) + local.y, 0.0)


def _set_number(obj, name, value):
    if abs(float(getattr(obj, name)) - float(value)) > 1.0e-7:
        setattr(obj, name, float(value))


def _place_symbol(symbol, anchor_page, rotation, anchor_local):
    """Совместить точку SVG-привязки с точкой на листе."""
    symbol_scale = float(getattr(symbol, "Scale", 1.0))
    offset = _rotate(App.Vector(anchor_local.x * symbol_scale,
                                anchor_local.y * symbol_scale, 0.0), rotation)
    _set_number(symbol, "Rotation", rotation)
    _set_number(symbol, "X", anchor_page.x - offset.x)
    _set_number(symbol, "Y", anchor_page.y - offset.y)
    symbol.LockPosition = True


def _section_svg(letter, tail):
    """Один конец разреза; хвост основной линии направлен наружу."""
    if tail == "right":
        main = '<path d="M 11,13 H 19" fill="none" stroke="#000000" stroke-width="0.6"/>'
        arrow_x, letter_x = 12.0, 5.0
    else:
        main = '<path d="M 1,13 H 9" fill="none" stroke="#000000" stroke-width="0.6"/>'
        arrow_x, letter_x = 8.0, 15.0
    body = "\n".join([
        main,
        '<path d="M %g,13 V 3" fill="none" stroke="#000000" stroke-width="0.35"/>' % arrow_x,
        '<path d="M %g,1 L %g,5 L %g,5 Z" fill="#000000" stroke="none"/>'
        % (arrow_x, arrow_x - 2.2, arrow_x + 2.2),
        eskd_annotations._editable_letter(letter, letter_x, 6.5),
    ])
    return eskd_annotations._svg_document(20, 14, body)


def _linked_section_symbols(section):
    return [obj for obj in section.Document.Objects
            if _is_symbol(obj)
            and getattr(obj, "ESKD_LinkedSection", None) == section]


def _visible_points(view):
    """Точки видимой геометрии в обычных, не перевёрнутых координатах."""
    points = []
    try:
        edges = view.getVisibleEdges(True)
    except Exception:
        edges = []
    for edge in edges:
        for vertex in edge.Vertexes:
            points.append(App.Vector(vertex.Point))
        box = edge.BoundBox
        points.extend([
            App.Vector(box.XMin, box.YMin, 0.0),
            App.Vector(box.XMin, box.YMax, 0.0),
            App.Vector(box.XMax, box.YMin, 0.0),
            App.Vector(box.XMax, box.YMax, 0.0),
        ])
    if not points:
        index = 0
        while True:
            try:
                vertex = view.getVertexByIndex(index)
            except Exception:
                break
            if vertex is None:
                break
            points.append(App.Vector(vertex.Point))
            index += 1
    if not points:
        raise ValueError("На базовом виде нет видимой геометрии")
    return points


def section_geometry(section):
    """Координаты двух концов линии разреза и направления стрелок."""
    base = getattr(section, "BaseView", None)
    if base is None:
        raise ValueError("У разреза не задан базовый вид")
    origin3 = App.Vector(section.SectionOrigin)
    normal3 = App.Vector(section.SectionNormal)
    center3 = App.Vector(base.getGeometricCenter())
    projected_center = base.projectPoint(center3)
    projected_origin = base.projectPoint(origin3)
    projected_normal_end = base.projectPoint(origin3 + normal3)
    scale = float(base.getScale())
    center = App.Vector((projected_origin.x - projected_center.x) * scale,
                        (projected_origin.y - projected_center.y) * scale, 0.0)
    normal = _normalized(App.Vector(
        projected_normal_end.x - projected_origin.x,
        projected_normal_end.y - projected_origin.y, 0.0))
    # При нулевом повороте стрелка смотрит вверх, локальная ось X — вправо.
    cut = App.Vector(normal.y, -normal.x, 0.0)
    points = _visible_points(base)
    projections = [(point.x * scale * cut.x + point.y * scale * cut.y)
                   for point in points]
    stretch = max(0.1, float(getattr(section, "SectionLineStretch", 1.0)))
    overhang = 5.0 * stretch
    ends = {}
    for end, distance in ((-1, min(projections) - overhang),
                          (1, max(projections) + overhang)):
        local_anchor = center + App.Vector(cut.x * distance, cut.y * distance, 0.0)
        page_anchor = App.Vector(float(base.X), float(base.Y), 0.0) + _rotate(
            local_anchor, float(base.Rotation))
        ends[end] = page_anchor
    angle = math.degrees(math.atan2(normal.y, normal.x)) - 90.0 + float(base.Rotation)
    return base, ends, angle


def _set_section_letter(symbol, letter):
    if list(symbol.EditableTexts) != [letter]:
        symbol.EditableTexts = [letter]
    end = int(getattr(symbol, "ESKD_SectionEnd", -1))
    suffix = "1" if end < 0 else "2"
    label = "Сечение %s (%s)" % (letter, suffix)
    if symbol.Label != label:
        symbol.Label = label


def _sync_section_letters(section, source=None):
    letter = ""
    if source is not None and list(getattr(source, "EditableTexts", [])):
        letter = str(source.EditableTexts[0]).strip()
    if not letter:
        letter = str(getattr(section, "SectionSymbol", "") or "").strip()
    symbols = _linked_section_symbols(section)
    if not letter and symbols and list(symbols[0].EditableTexts):
        letter = str(symbols[0].EditableTexts[0]).strip()
    if not letter:
        letter = "А"
    if str(getattr(section, "SectionSymbol", "")) != letter:
        section.SectionSymbol = letter
    for symbol in symbols:
        _set_section_letter(symbol, letter)


def _refresh_section_symbol(symbol):
    section = getattr(symbol, "ESKD_LinkedSection", None)
    if section is None:
        return False
    base, ends, rotation = section_geometry(section)
    end = int(getattr(symbol, "ESKD_SectionEnd", -1))
    end = -1 if end < 0 else 1
    tail = "left" if end < 0 else "right"
    # Точка привязки — основание стрелки на основной линии (y=13 в SVG).
    anchor_local = App.Vector((8.0 if end < 0 else 12.0) - 10.0, 7.0 - 13.0, 0.0)
    _place_symbol(symbol, ends[end], rotation, anchor_local)
    if getattr(symbol, "ESKD_LinkedView", None) != base:
        symbol.ESKD_LinkedView = base
    return True


def create_section_symbols(section, letter="А"):
    """Создать или обновить пару символов, привязанных к DrawViewSection."""
    if not _is_section(section):
        raise ValueError("Выберите штатный разрез TechDraw (DrawViewSection)")
    letter = str(letter or "").strip()
    if not letter:
        raise ValueError("Введите букву обозначения")
    base = getattr(section, "BaseView", None)
    if base is None:
        raise ValueError("У выбранного разреза не задан базовый вид")
    page = base.findParentPage()
    doc = section.Document
    existing = {int(getattr(obj, "ESKD_SectionEnd", 0)): obj
                for obj in _linked_section_symbols(section)}
    result = []
    for end in (-1, 1):
        symbol = existing.get(end)
        if symbol is None:
            symbol = eskd_annotations.create_annotation_symbol(
                doc, page, "section", letter, 0.0)
        _ensure(symbol, "App::PropertyBool", "ESKD_AutoPosition",
                "Автоматически сохранять привязку к геометрии")
        _ensure(symbol, "App::PropertyLink", "ESKD_LinkedView",
                "Базовый вид TechDraw")
        _ensure(symbol, "App::PropertyLink", "ESKD_LinkedSection",
                "Разрез TechDraw")
        _ensure(symbol, "App::PropertyInteger", "ESKD_SectionEnd",
                "Конец линии разреза: -1 или +1")
        symbol.ESKD_AutoPosition = True
        symbol.ESKD_LinkedView = base
        symbol.ESKD_LinkedSection = section
        symbol.ESKD_SectionEnd = end
        tail = "left" if end < 0 else "right"
        symbol.Symbol = _section_svg(letter, tail)
        _set_section_letter(symbol, letter)
        result.append(symbol)
    section.SectionSymbol = letter
    for symbol in result:
        _refresh_section_symbol(symbol)
    doc.recompute()
    return result


def _datum_point(view, subname):
    name = str(subname or "")
    if name.startswith("Vertex"):
        return eskd_annotations._vertex_point(view, name)
    if name.startswith("Edge"):
        index = int(name[4:]) - 1
        edge = view.getEdgeByIndex(index)
        if edge is None:
            raise ValueError("Выбранное ребро не найдено на виде")
        parameter = (float(edge.FirstParameter) + float(edge.LastParameter)) / 2.0
        return App.Vector(edge.valueAt(parameter))
    raise ValueError("Выберите вершину или ребро вида TechDraw")


def _datum_rotation(view, point):
    if math.hypot(point.x, point.y) < 1.0e-9:
        radial = 0.0
    else:
        radial = math.degrees(math.atan2(point.y, point.x))
        radial = round(radial / 90.0) * 90.0
    return radial + float(view.Rotation)


def _refresh_datum_symbol(symbol):
    view = getattr(symbol, "ESKD_LinkedView", None)
    if view is None:
        return False
    subname = str(getattr(symbol, "ESKD_AnchorSubelement", ""))
    point = _datum_point(view, subname)
    target = _page_point(view, point)
    rotation = _datum_rotation(view, point)
    # Остриё треугольника: SVG (1,6), центр символа: (12,6).
    _place_symbol(symbol, target, rotation, App.Vector(-11.0, 0.0, 0.0))
    return True


def create_datum_symbol(view, subname, letter="А"):
    """Создать обозначение базы на выбранной вершине или ребре вида."""
    if not _is_view(view):
        raise ValueError("Выберите геометрию вида TechDraw")
    letter = str(letter or "").strip()
    if not letter:
        raise ValueError("Введите букву обозначения")
    _datum_point(view, subname)  # Проверка до создания объекта.
    doc = view.Document
    page = view.findParentPage()
    symbol = eskd_annotations.create_annotation_symbol(
        doc, page, "datum", letter, 0.0)
    _ensure(symbol, "App::PropertyBool", "ESKD_AutoPosition",
            "Автоматически сохранять привязку к геометрии")
    _ensure(symbol, "App::PropertyLink", "ESKD_LinkedView",
            "Вид TechDraw, содержащий базу")
    _ensure(symbol, "App::PropertyString", "ESKD_AnchorSubelement",
            "Имя вершины или ребра вида")
    symbol.ESKD_AutoPosition = True
    symbol.ESKD_LinkedView = view
    symbol.ESKD_AnchorSubelement = str(subname)
    symbol.LockPosition = True
    _refresh_datum_symbol(symbol)
    doc.recompute()
    return symbol


def refresh_symbol(symbol):
    if not _is_linked_symbol(symbol):
        return False
    if getattr(symbol, "ESKD_LinkedSection", None) is not None:
        return _refresh_section_symbol(symbol)
    if str(getattr(symbol, "ESKD_AnnotationType", "")) == "datum":
        return _refresh_datum_symbol(symbol)
    from ESKD_Commands import extended_annotations
    return extended_annotations.refresh_extended_symbol(symbol)


def _refresh_document(doc):
    for key, source_name in list(_letter_sources.items()):
        if key[0] != doc.Name:
            continue
        section = doc.getObject(key[1])
        source = doc.getObject(source_name)
        if section is not None:
            _sync_section_letters(section, source)
        _letter_sources.pop(key, None)
    # Изменение SectionSymbol также синхронизирует обе половины обозначения.
    for section in [obj for obj in doc.Objects if _is_section(obj)]:
        if _linked_section_symbols(section):
            _sync_section_letters(section)
    refreshed = 0
    for symbol in list(doc.Objects):
        if refresh_symbol(symbol):
            refreshed += 1
    if refreshed:
        doc.recompute()
    _refresh_counts[doc.Name] = _refresh_counts.get(doc.Name, 0) + 1
    return refreshed


def refresh_linked_symbols(doc):
    """Обновить все привязанные символы документа без автосохранения."""
    if doc is None or doc.Name in _updating:
        return 0
    _updating.add(doc.Name)
    try:
        return _refresh_document(doc)
    except Exception as exc:
        App.Console.PrintError(
            "ЕСКД: не удалось обновить привязанные обозначения: %s\n" % exc)
        return 0
    finally:
        _updating.discard(doc.Name)


def refresh_count(doc):
    return _refresh_counts.get(doc.Name, 0)


def _has_linked_symbols(doc):
    return doc is not None and any(_is_linked_symbol(obj) for obj in doc.Objects)


def _schedule(doc):
    if doc is None or doc.Name in _updating or not _has_linked_symbols(doc):
        return
    _pending.add(doc.Name)
    if _timer is not None:
        _timer.start(DELAY_MS)


def process_pending():
    pending = sorted(_pending)
    _pending.clear()
    results = {}
    for name in pending:
        if name not in App.listDocuments() or name in _updating:
            continue
        doc = App.getDocument(name)
        _updating.add(name)
        try:
            results[name] = _refresh_document(doc)
        except Exception as exc:
            App.Console.PrintError(
                "ЕСКД: не удалось обновить привязанные обозначения: %s\n" % exc)
        finally:
            _updating.discard(name)
    return results


class AnnotationObserver:
    def slotChangedObject(self, obj, prop):
        doc = getattr(obj, "Document", None)
        if doc is None or doc.Name in _updating:
            return
        if _is_symbol(obj):
            section = getattr(obj, "ESKD_LinkedSection", None)
            if prop == "EditableTexts" and section is not None:
                _letter_sources[(doc.Name, section.Name)] = obj.Name
                _schedule(doc)
            elif prop in {"Scale", "ScaleType", "ESKD_AutoPosition"}:
                _schedule(doc)
            return
        if _is_section(obj):
            if prop in _SECTION_PROPERTIES:
                _schedule(doc)
            return
        if _is_view(obj):
            if prop in _VIEW_PROPERTIES:
                _schedule(doc)
            return
        type_id = str(getattr(obj, "TypeId", "") or "")
        if ((type_id.startswith("Part") or type_id == "App::Link")
                and prop in {"Shape", "Placement"}):
            _schedule(doc)

    def slotRecomputedObject(self, obj):
        """TechDraw обновляет часть производных свойств только при пересчёте."""
        if (_is_section(obj) or _is_view(obj)):
            _schedule(getattr(obj, "Document", None))


def install_observer(use_timer=True):
    """Установить один наблюдатель и один GUI-таймер."""
    global _observer, _timer
    if _observer is None:
        if not hasattr(App, "addDocumentObserver"):
            App.Console.PrintError(
                "ЕСКД: наблюдатели документа недоступны; привязанные "
                "обозначения обновляются только вручную.\n")
            return False
        _observer = AnnotationObserver()
        App.addDocumentObserver(_observer)
    if use_timer and _timer is None:
        from PySide import QtCore
        _timer = QtCore.QTimer()
        _timer.setSingleShot(True)
        _timer.timeout.connect(process_pending)
    return True
