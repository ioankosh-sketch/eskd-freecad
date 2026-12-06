# -*- coding: utf-8 -*-
"""Ядро линий и обозначений ЕСКД, отделённое от диалогов GUI."""

from xml.sax.saxutils import escape

import FreeCAD as App


# Qt PenStyle используется TechDraw в CosmeticEdge.Format.
LINE_TYPES = [
    ("Сплошная основная (0,60 мм)", "solid_thick", 1, 0.60),
    ("Сплошная тонкая (0,35 мм)", "solid_thin", 1, 0.35),
    ("Штриховая (0,35 мм)", "dashed", 2, 0.35),
    ("Штрихпунктирная тонкая (0,35 мм)", "dashdot", 4, 0.35),
    ("Штрихпунктирная с двумя точками (0,35 мм)", "dashdotdot", 5, 0.35),
]
LINE_BY_KEY = {key: (title, style, weight) for title, key, style, weight in LINE_TYPES}


def _svg_document(width, height, body):
    return "\n".join([
        '<?xml version="1.0" encoding="UTF-8" standalone="no"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" version="1.1"',
        '    xmlns:freecad="http://www.freecadweb.org/wiki/index.php?title=Svg_Namespace"',
        '    width="%gmm" height="%gmm" viewBox="0 0 %g %g">' % (width, height, width, height),
        body,
        '</svg>',
    ])


def _editable_letter(letter, x, y):
    return ('<text freecad:editable="Letter" x="%g" y="%g" '
            'style="font-style:normal;fill:#000000;font-family:\'GOSTRUS\';'
            'font-size:5px;text-anchor:middle"><tspan>%s</tspan></text>'
            % (x, y, escape(letter)))


def datum_svg(letter="А"):
    """Обозначение базы: треугольник, соединительная линия и рамка 10×10."""
    body = "\n".join([
        '<path d="M 1,6 L 7,1 L 7,11 Z" fill="#000000" stroke="none"/>',
        '<path d="M 7,6 H 11" fill="none" stroke="#000000" stroke-width="0.35"/>',
        '<rect x="11" y="1" width="10" height="10" fill="none" stroke="#000000" stroke-width="0.35"/>',
        _editable_letter(letter, 16, 8.2),
    ])
    return _svg_document(24, 12, body)


def section_svg(letter="А"):
    """Один конец разреза: основная линия, стрелка направления и буква."""
    body = "\n".join([
        '<path d="M 1,13 H 9" fill="none" stroke="#000000" stroke-width="0.6"/>',
        '<path d="M 8,13 V 3" fill="none" stroke="#000000" stroke-width="0.35"/>',
        '<path d="M 8,1 L 5.8,5 L 10.2,5 Z" fill="#000000" stroke="none"/>',
        _editable_letter(letter, 15, 6.5),
    ])
    return _svg_document(20, 14, body)


def break_svg(kind="zigzag"):
    """Линия обрыва длиной 60 мм: тонкая волнистая или с изломами."""
    if kind == "wavy":
        path = ('M 0,6 C 3,1 6,1 9,6 S 15,11 18,6 '
                'S 24,1 27,6 S 33,11 36,6 S 42,1 45,6 S 51,11 54,6 S 59,1 60,5')
    else:
        path = ('M 0,6 H 8 L 12,2 L 18,10 L 24,2 L 30,10 L 36,2 '
                'L 42,10 L 48,2 L 52,6 H 60')
    return _svg_document(60, 12,
        '<path d="%s" fill="none" stroke="#000000" stroke-width="0.35"/>' % path)


def annotation_svg(kind, letter="А", break_kind="zigzag"):
    if kind == "datum":
        return datum_svg(letter)
    if kind == "section":
        return section_svg(letter)
    if kind == "break":
        return break_svg(break_kind)
    raise ValueError("Неизвестный тип обозначения: %s" % kind)


def create_annotation_symbol(doc, page, kind, letter="А", rotation=0.0,
                             break_kind="zigzag"):
    """Создать редактируемый символ на странице и вернуть объект."""
    symbol = doc.addObject("TechDraw::DrawViewSymbol", "ESKD_Annotation")
    labels = {"datum": "База", "section": "Сечение", "break": "Линия обрыва"}
    symbol.Label = labels[kind] + ((" " + letter) if kind != "break" else "")
    symbol.Symbol = annotation_svg(kind, letter, break_kind)
    page.addView(symbol)
    symbol.X = float(getattr(page, "PageWidth", 210.0)) / 2.0
    symbol.Y = float(getattr(page, "PageHeight", 297.0)) / 2.0
    symbol.Rotation = float(rotation)
    if "ESKD_AnnotationType" not in symbol.PropertiesList:
        symbol.addProperty("App::PropertyString", "ESKD_AnnotationType", "ЕСКД",
                           "Тип обозначения ЕСКД")
    symbol.ESKD_AnnotationType = kind
    if kind in ("datum", "section"):
        symbol.EditableTexts = [letter]
    doc.recompute()
    return symbol


def _vertex_point(view, subname):
    if not str(subname).startswith("Vertex"):
        raise ValueError("Ожидалась вершина, получено: %s" % subname)
    index = int(str(subname)[6:]) - 1
    shape = view.getVertexByIndex(index)
    point = getattr(shape, "Point", None)
    if point is None:
        point = shape.Vertexes[0].Point
    return App.Vector(point)


def apply_line_format(cosmetic_edge, line_key):
    """Применить стиль и толщину к существующей косметической линии."""
    if line_key not in LINE_BY_KEY:
        raise ValueError("Неизвестный тип линии: %s" % line_key)
    _title, style, weight = LINE_BY_KEY[line_key]
    line_format = dict(cosmetic_edge.Format)
    line_format.update({"style": style, "weight": weight,
                        "color": (0.0, 0.0, 0.0, 1.0), "visible": True})
    cosmetic_edge.Format = line_format
    return line_format


def create_cosmetic_line(view, vertex_names, line_key):
    """Создать линию между двумя вершинами в координатах вида."""
    if len(vertex_names) != 2:
        raise ValueError("Для построения линии нужны ровно две вершины одного вида")
    p1, p2 = [_vertex_point(view, name) for name in vertex_names]
    tag = view.makeCosmeticLine(p1, p2)
    edge = view.getCosmeticEdge(tag)
    apply_line_format(edge, line_key)
    view.Document.recompute()
    return tag
