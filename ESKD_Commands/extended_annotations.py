# -*- coding: utf-8 -*-
"""Дополнительные обозначения ЕСКД и общая привязка символов к TechDraw."""

import math
import os
from xml.sax.saxutils import escape

import FreeCAD as App

from ESKD_Commands import annotation_links, eskd_annotations
from ESKD_Commands.eskd_common import SYMBOLS


WELD_TYPES = [
    ("Угловой шов", "fillet"),
    ("Стыковой шов", "butt"),
    ("Точечный шов", "spot"),
]
TOLERANCE_TYPES = [
    ("Прямолинейность", "straightness"),
    ("Плоскостность", "flatness"),
    ("Перпендикулярность", "perpendicularity"),
    ("Параллельность", "parallelism"),
    ("Соосность", "coaxiality"),
    ("Позиционный допуск", "position"),
    ("Радиальное биение", "runout"),
]


def _editable(name, value, x, y, size=4.0, anchor="middle"):
    return ('<text freecad:editable="%s" x="%g" y="%g" '
            'style="font-style:normal;fill:#000000;font-family:\'GOSTRUS\';'
            'font-size:%gpx;text-anchor:%s"><tspan>%s</tspan></text>'
            % (name, x, y, size, anchor, escape(str(value))))


def weld_svg(kind="fillet", text="4"):
    symbols = {
        "fillet": '<path d="M 23,17 L 33,17 L 23,7 Z" fill="none" stroke="#000000" stroke-width="0.5"/>',
        "butt": '<path d="M 23,17 L 28,7 L 33,17" fill="none" stroke="#000000" stroke-width="0.5"/>',
        "spot": '<circle cx="28" cy="12" r="5" fill="none" stroke="#000000" stroke-width="0.5"/>',
    }
    body = "\n".join([
        '<path d="M 1,27 L 15,15 H 67" fill="none" stroke="#000000" stroke-width="0.35"/>',
        '<path d="M 1,27 L 6,25 L 4,21 Z" fill="#000000" stroke="none"/>',
        symbols.get(kind, symbols["fillet"]),
        _editable("WeldText", text, 49, 11, 4.5),
    ])
    return eskd_annotations._svg_document(70, 30, body)


def _characteristic_svg(kind):
    paths = {
        "straightness": '<path d="M 3,7 H 13" stroke="#000000" stroke-width="0.5"/>',
        "flatness": '<path d="M 4,10 L 10,10 L 14,4 L 8,4 Z" fill="none" stroke="#000000" stroke-width="0.5"/>',
        "perpendicularity": '<path d="M 5,11 V 3 M 3,11 H 13" stroke="#000000" stroke-width="0.5"/>',
        "parallelism": '<path d="M 5,11 L 9,3 M 9,11 L 13,3" stroke="#000000" stroke-width="0.5"/>',
        "coaxiality": '<circle cx="8" cy="7" r="5" fill="none" stroke="#000000" stroke-width="0.4"/><circle cx="8" cy="7" r="2" fill="none" stroke="#000000" stroke-width="0.4"/>',
        "position": '<circle cx="8" cy="7" r="4" fill="none" stroke="#000000" stroke-width="0.4"/><path d="M 8,1 V 13 M 2,7 H 14" stroke="#000000" stroke-width="0.4"/>',
        "runout": '<path d="M 3,12 L 10,2 M 7,12 H 14 M 10,2 L 14,12" fill="none" stroke="#000000" stroke-width="0.45"/>',
    }
    return paths.get(kind, paths["straightness"])


def tolerance_svg(kind="flatness", tolerance="0,1", datum="А"):
    body = "\n".join([
        '<rect x="1" y="1" width="68" height="12" fill="none" stroke="#000000" stroke-width="0.35"/>',
        '<path d="M 16,1 V 13 M 49,1 V 13" stroke="#000000" stroke-width="0.35"/>',
        _characteristic_svg(kind),
        _editable("Tolerance", tolerance, 32.5, 9.5, 4.5),
        _editable("Datum", datum, 59, 9.5, 4.5),
    ])
    return eskd_annotations._svg_document(70, 14, body)


def view_arrow_svg(letter="А"):
    body = "\n".join([
        '<path d="M 3,20 H 22" stroke="#000000" stroke-width="0.6"/>',
        '<path d="M 22,20 L 15,24 L 15,16 Z" fill="#000000" stroke="none"/>',
        _editable("Letter", letter, 15, 10, 5.0),
    ])
    return eskd_annotations._svg_document(30, 26, body)


def marking_svg(text="М1"):
    body = "\n".join([
        '<path d="M 2,13 H 12 L 18,3 H 58 V 13 H 18 Z" fill="none" stroke="#000000" stroke-width="0.35"/>',
        _editable("Marking", text, 39, 10, 4.5),
    ])
    return eskd_annotations._svg_document(60, 16, body)


def extended_svg(kind, subtype="", values=None):
    values = list(values or [])
    if kind == "weld":
        return weld_svg(subtype or "fillet", values[0] if values else "4")
    if kind == "tolerance":
        return tolerance_svg(subtype or "flatness", values[0] if values else "0,1",
                             values[1] if len(values) > 1 else "А")
    if kind == "view_arrow":
        return view_arrow_svg(values[0] if values else "А")
    if kind == "marking":
        return marking_svg(values[0] if values else "М1")
    raise ValueError("Неизвестный тип обозначения: %s" % kind)


def _link_properties(symbol, view, subname, offset=(20.0, 20.0), rotation=0.0):
    annotation_links._ensure(symbol, "App::PropertyBool", "ESKD_AutoPosition",
                             "Автоматически сохранять привязку к геометрии")
    annotation_links._ensure(symbol, "App::PropertyLink", "ESKD_LinkedView",
                             "Вид TechDraw")
    annotation_links._ensure(symbol, "App::PropertyString", "ESKD_AnchorSubelement",
                             "Вершина или ребро вида")
    annotation_links._ensure(symbol, "App::PropertyDistance", "ESKD_OffsetX",
                             "Смещение символа от точки привязки")
    annotation_links._ensure(symbol, "App::PropertyDistance", "ESKD_OffsetY",
                             "Смещение символа от точки привязки")
    annotation_links._ensure(symbol, "App::PropertyAngle", "ESKD_RotationOffset",
                             "Дополнительный поворот символа")
    symbol.ESKD_AutoPosition = view is not None
    symbol.ESKD_LinkedView = view
    symbol.ESKD_AnchorSubelement = str(subname or "")
    symbol.ESKD_OffsetX = float(offset[0])
    symbol.ESKD_OffsetY = float(offset[1])
    symbol.ESKD_RotationOffset = float(rotation)
    symbol.LockPosition = view is not None


def create_extended_symbol(doc, page, kind, subtype="", values=None,
                           view=None, subname="", offset=(20.0, 20.0), rotation=0.0):
    labels = {"weld": "Сварной шов", "tolerance": "Допуск формы",
              "view_arrow": "Стрелка взгляда", "marking": "Маркировка"}
    if kind not in labels:
        raise ValueError("Неизвестный тип обозначения")
    if view is not None:
        annotation_links._datum_point(view, subname)
    symbol = doc.addObject("TechDraw::DrawViewSymbol", "ESKD_ExtendedAnnotation")
    page.addView(symbol)
    symbol.Label = labels[kind]
    symbol.Symbol = extended_svg(kind, subtype, values)
    if "ESKD_AnnotationType" not in symbol.PropertiesList:
        symbol.addProperty("App::PropertyString", "ESKD_AnnotationType", "ЕСКД")
    if "ESKD_AnnotationSubtype" not in symbol.PropertiesList:
        symbol.addProperty("App::PropertyString", "ESKD_AnnotationSubtype", "ЕСКД")
    symbol.ESKD_AnnotationType = kind
    symbol.ESKD_AnnotationSubtype = str(subtype or "")
    symbol.EditableTexts = [str(value) for value in (values or [])]
    symbol.X = float(getattr(page, "PageWidth", 210.0)) / 2.0
    symbol.Y = float(getattr(page, "PageHeight", 297.0)) / 2.0
    _link_properties(symbol, view, subname, offset, rotation)
    if view is not None:
        refresh_extended_symbol(symbol)
    else:
        symbol.Rotation = float(rotation)
    doc.recompute()
    return symbol


def create_break_symbol(view, start, end, break_kind="zigzag"):
    if not all(str(name).startswith("Vertex") for name in (start, end)):
        raise ValueError("Для привязанного обрыва выберите две вершины одного вида")
    annotation_links._datum_point(view, start)
    annotation_links._datum_point(view, end)
    doc = view.Document
    page = view.findParentPage()
    symbol = eskd_annotations.create_annotation_symbol(
        doc, page, "break", break_kind=break_kind)
    _link_properties(symbol, view, start, (0, 0), 0)
    annotation_links._ensure(symbol, "App::PropertyString", "ESKD_BreakStart",
                             "Первая вершина линии обрыва")
    annotation_links._ensure(symbol, "App::PropertyString", "ESKD_BreakEnd",
                             "Вторая вершина линии обрыва")
    annotation_links._ensure(symbol, "App::PropertyString", "ESKD_BreakKind",
                             "Волнистая или с изломами")
    symbol.ESKD_BreakStart = str(start)
    symbol.ESKD_BreakEnd = str(end)
    symbol.ESKD_BreakKind = str(break_kind)
    refresh_extended_symbol(symbol)
    doc.recompute()
    return symbol


def create_roughness_symbol(doc, page, type_index, ra="3,2", view=None,
                            subname="", offset=(12.0, 12.0), rotation=0.0):
    from ESKD_Commands.cmd_roughness import ROUGH_TYPES
    if not 0 <= int(type_index) < len(ROUGH_TYPES):
        raise ValueError("Неизвестный тип шероховатости")
    _title, filename, has_ra = ROUGH_TYPES[int(type_index)]
    if view is not None:
        annotation_links._datum_point(view, subname)
    symbol = doc.addObject("TechDraw::DrawViewSymbol", "Roughness")
    page.addView(symbol)
    symbol.Label = "Шероховатость"
    with open(os.path.join(SYMBOLS, filename), encoding="utf-8") as stream:
        symbol.Symbol = stream.read()
    if "ESKD_AnnotationType" not in symbol.PropertiesList:
        symbol.addProperty("App::PropertyString", "ESKD_AnnotationType", "ЕСКД")
    if "ESKD_RoughnessType" not in symbol.PropertiesList:
        symbol.addProperty("App::PropertyInteger", "ESKD_RoughnessType", "ЕСКД")
    symbol.ESKD_AnnotationType = "roughness"
    symbol.ESKD_RoughnessType = int(type_index)
    if has_ra:
        symbol.EditableTexts = [str(ra)]
    symbol.X = float(getattr(page, "PageWidth", 210.0)) / 2.0
    symbol.Y = float(getattr(page, "PageHeight", 297.0)) / 2.0
    if int(type_index) == 3:
        symbol.X = float(getattr(page, "PageWidth", 210.0)) - 40.0
        symbol.Y = float(getattr(page, "PageHeight", 297.0)) - 25.0
        view = None
    _link_properties(symbol, view, subname, offset, rotation)
    if view is not None:
        refresh_extended_symbol(symbol)
    doc.recompute()
    return symbol


def _refresh_break(symbol):
    view = getattr(symbol, "ESKD_LinkedView", None)
    if view is None:
        return False
    start = str(getattr(symbol, "ESKD_BreakStart", ""))
    end = str(getattr(symbol, "ESKD_BreakEnd", ""))
    p1 = annotation_links._page_point(view, annotation_links._datum_point(view, start))
    p2 = annotation_links._page_point(view, annotation_links._datum_point(view, end))
    delta = p2 - p1
    length = math.hypot(delta.x, delta.y)
    if length < 1.0e-6:
        raise ValueError("Вершины обрыва совпадают")
    symbol.X = (p1.x + p2.x) / 2.0
    symbol.Y = (p1.y + p2.y) / 2.0
    symbol.Rotation = math.degrees(math.atan2(delta.y, delta.x))
    symbol.Scale = length / 60.0
    symbol.LockPosition = True
    return True


def refresh_extended_symbol(symbol):
    if not getattr(symbol, "ESKD_AutoPosition", False):
        return False
    kind = str(getattr(symbol, "ESKD_AnnotationType", ""))
    if kind == "break":
        return _refresh_break(symbol)
    if kind not in {"weld", "tolerance", "view_arrow", "marking", "roughness"}:
        return False
    view = getattr(symbol, "ESKD_LinkedView", None)
    if view is None:
        return False
    subname = str(getattr(symbol, "ESKD_AnchorSubelement", ""))
    point = annotation_links._datum_point(view, subname)
    target = annotation_links._page_point(view, point)
    target.x += float(getattr(symbol, "ESKD_OffsetX", 20.0))
    target.y += float(getattr(symbol, "ESKD_OffsetY", 20.0))
    rotation = float(view.Rotation) + float(getattr(symbol, "ESKD_RotationOffset", 0.0))
    annotation_links._place_symbol(symbol, target, rotation, App.Vector(0, 0, 0))
    return True
