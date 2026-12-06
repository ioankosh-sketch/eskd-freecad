# -*- coding: utf-8 -*-
"""Цепочки, размеры от базы, авторазмеры, резьбы и расширенные посадки."""

import math
import re

import FreeCAD as App


IT_GRADES = {
    6: [6, 8, 9, 11, 13, 16, 19, 22, 25, 29, 32, 36, 40],
    7: [10, 12, 15, 18, 21, 25, 30, 35, 40, 46, 52, 57, 63],
    8: [14, 18, 22, 27, 33, 39, 46, 54, 63, 72, 81, 89, 97],
}
RANGES = [3, 6, 10, 18, 30, 50, 80, 120, 180, 250, 315, 400, 500]
F_UPPER = [-6, -10, -13, -16, -20, -25, -30, -40, -50, -60, -72, -80, -90]
K6_LOWER = [0, 1, 1, 1, 2, 2, 2, 3, 3, 4, 4, 4, 4]
FIT_PRESETS = ["H7", "h6", "H8", "h7", "f7", "k6"]


def _is_dimension(obj):
    try:
        return obj.isDerivedFrom("TechDraw::DrawViewDimension")
    except Exception:
        return False


def _ensure(obj, prop_type, name, description):
    if name not in obj.PropertiesList:
        obj.addProperty(prop_type, name, "ЕСКД", description)


def create_dimension(view, references, dim_type="Distance", x=0.0, y=-20.0):
    if not references:
        raise ValueError("Не выбрана геометрия для размера")
    doc = view.Document
    page = view.findParentPage()
    dim = doc.addObject("TechDraw::DrawViewDimension", "ESKD_Dimension")
    page.addView(dim)
    dim.Type = str(dim_type)
    dim.References2D = [(view, tuple(references))]
    dim.X = float(x)
    dim.Y = float(y)
    _ensure(dim, "App::PropertyString", "ESKD_DimensionGroup",
            "Группа построения размеров ЕСКД")
    doc.recompute()
    return dim


def create_chain_dimensions(view, vertex_names, direction="DistanceX", offset=-20.0):
    names = list(vertex_names)
    if len(names) < 2 or not all(str(name).startswith("Vertex") for name in names):
        raise ValueError("Выберите не менее двух вершин одного вида в порядке цепочки")
    result = []
    for index in range(len(names) - 1):
        dim = create_dimension(view, [names[index], names[index + 1]], direction,
                               0.0, offset)
        dim.ESKD_DimensionGroup = "chain"
        dim.Label = "Цепочка %d" % (index + 1)
        result.append(dim)
    return result


def create_baseline_dimensions(view, vertex_names, direction="DistanceX", offset=-20.0):
    names = list(vertex_names)
    if len(names) < 2 or not all(str(name).startswith("Vertex") for name in names):
        raise ValueError("Выберите базовую вершину, затем остальные вершины одного вида")
    result = []
    for index, name in enumerate(names[1:], start=1):
        dim = create_dimension(view, [names[0], name], direction,
                               0.0, offset * index)
        dim.ESKD_DimensionGroup = "baseline"
        dim.Label = "От базы %d" % index
        result.append(dim)
    return result


def _line_endpoints(edge):
    try:
        return edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
    except Exception:
        return None


def create_auto_dimensions(view, include_diameters=True):
    """Габариты вида и диаметры видимых окружностей без повторов."""
    doc = view.Document
    doc.recompute()
    horizontal = None
    vertical = None
    horizontal_length = 0.0
    vertical_length = 0.0
    circles = []
    seen_circle = set()
    index = 0
    while True:
        try:
            edge = view.getEdgeByIndex(index)
        except Exception:
            break
        if edge is None:
            break
        name = "Edge%d" % (index + 1)
        curve_name = type(getattr(edge, "Curve", None)).__name__.lower()
        if "circle" in curve_name:
            try:
                radius = float(edge.Curve.Radius)
                center = getattr(edge.Curve, "Center", None)
                if center is None:
                    center = getattr(edge.Curve, "Location", App.Vector(0, 0, 0))
                key = (round(radius, 5), round(center.x, 5), round(center.y, 5))
                if key not in seen_circle:
                    circles.append((radius, name))
                    seen_circle.add(key)
            except Exception:
                pass
        endpoints = _line_endpoints(edge)
        if endpoints is not None:
            p1, p2 = endpoints
            dx = abs(p2.x - p1.x)
            dy = abs(p2.y - p1.y)
            if dy < 1.0e-6 and dx > horizontal_length:
                horizontal, horizontal_length = name, dx
            if dx < 1.0e-6 and dy > vertical_length:
                vertical, vertical_length = name, dy
        index += 1
    result = []
    if horizontal is not None:
        dim = create_dimension(view, [horizontal], "DistanceX", 0, -25)
        dim.ESKD_DimensionGroup = "auto"
        dim.Label = "Авторазмер — ширина"
        result.append(dim)
    if vertical is not None:
        dim = create_dimension(view, [vertical], "DistanceY", 25, 0)
        dim.ESKD_DimensionGroup = "auto"
        dim.Label = "Авторазмер — высота"
        result.append(dim)
    if include_diameters:
        for _radius, name in sorted(circles, reverse=True):
            dim = create_dimension(view, [name], "Diameter", 20, 20)
            dim.ESKD_DimensionGroup = "auto"
            dim.Label = "Авторазмер — диаметр"
            result.append(dim)
    if not result:
        raise ValueError("Не найдены линейные или круговые рёбра для авторазмеров")
    return result


def apply_thread(dim, pitch=None, internal=False):
    if not _is_dimension(dim) or str(getattr(dim, "Type", "")) != "Diameter":
        raise ValueError("Резьба применяется к размеру диаметра")
    designation = "M%.2w"
    if pitch not in (None, ""):
        pitch_text = ("%.3f" % float(pitch)).rstrip("0").rstrip(".").replace(".", ",")
        designation += "×" + pitch_text
    dim.Arbitrary = False
    dim.FormatSpec = designation
    dim.ShowUnits = False
    _ensure(dim, "App::PropertyString", "ESKD_ThreadDesignation",
            "Обозначение метрической резьбы")
    _ensure(dim, "App::PropertyLength", "ESKD_ThreadPitch",
            "Шаг резьбы; 0 — стандартный крупный шаг")
    _ensure(dim, "App::PropertyBool", "ESKD_InternalThread",
            "Внутренняя резьба")
    dim.ESKD_ThreadDesignation = designation
    dim.ESKD_ThreadPitch = float(pitch or 0.0)
    dim.ESKD_InternalThread = bool(internal)
    dim.Label = "Резьба " + ("внутренняя" if internal else "наружная")
    dim.Document.recompute()
    return dim


def create_thread_dimension(view, edge_name, pitch=None, internal=False):
    if not str(edge_name).startswith("Edge"):
        raise ValueError("Выберите круговое ребро вида")
    dim = create_dimension(view, [edge_name], "Diameter", 25, 25)
    dim.ESKD_DimensionGroup = "thread"
    return apply_thread(dim, pitch, internal)


def dimension_value(dim):
    """Номинал в мм из ассоциативной геометрии размера."""
    references = list(getattr(dim, "References2D", []))
    if not references:
        raise ValueError("У размера нет ссылок на геометрию")
    view, names = references[0]
    names = list(names)
    dim_type = str(getattr(dim, "Type", ""))
    if len(names) == 1 and names[0].startswith("Edge"):
        edge = view.getEdgeByIndex(int(names[0][4:]) - 1)
        if edge is None:
            raise ValueError("Ребро размера не найдено")
        if dim_type == "Diameter":
            return 2.0 * float(edge.Curve.Radius)
        if dim_type == "Radius":
            return float(edge.Curve.Radius)
        endpoints = _line_endpoints(edge)
        if endpoints is None:
            return float(edge.Length)
        p1, p2 = endpoints
        if dim_type == "DistanceX":
            return abs(p2.x - p1.x)
        if dim_type == "DistanceY":
            return abs(p2.y - p1.y)
        return math.hypot(p2.x - p1.x, p2.y - p1.y)
    if len(names) >= 2 and all(name.startswith("Vertex") for name in names[:2]):
        points = []
        for name in names[:2]:
            vertex = view.getVertexByIndex(int(name[6:]) - 1)
            points.append(App.Vector(getattr(vertex, "Point", vertex.Vertexes[0].Point)))
        delta = points[1] - points[0]
        if dim_type == "DistanceX":
            return abs(delta.x)
        if dim_type == "DistanceY":
            return abs(delta.y)
        return math.hypot(delta.x, delta.y)
    raise ValueError("Не удалось определить номинал размера")


def _range_index(nominal):
    value = abs(float(nominal))
    for index, upper in enumerate(RANGES):
        if value <= upper:
            return index
    raise ValueError("Табличная посадка поддерживается до 500 мм; задайте отклонения вручную")


def fit_deviations(nominal, designation):
    """Верхнее и нижнее отклонения в микрометрах для выбранного поля."""
    match = re.fullmatch(r"([A-Za-z]+)([678])", str(designation).strip())
    if not match:
        raise ValueError("Неизвестное обозначение поля допуска")
    field, grade_text = match.groups()
    grade = int(grade_text)
    index = _range_index(nominal)
    tolerance = IT_GRADES[grade][index]
    if field == "H":
        return float(tolerance), 0.0
    if field == "h":
        return 0.0, float(-tolerance)
    if field == "f" and grade == 7:
        upper = F_UPPER[index]
        return float(upper), float(upper - tolerance)
    if field == "k" and grade == 6:
        lower = K6_LOWER[index]
        return float(lower + tolerance), float(lower)
    raise ValueError("Эта посадка задаётся ручными отклонениями")


def apply_tolerance(dim, upper_mm, lower_mm, designation=""):
    if not _is_dimension(dim):
        raise ValueError("Выберите размер TechDraw")
    upper = float(upper_mm)
    lower = float(lower_mm)
    if upper < lower:
        raise ValueError("Верхнее отклонение меньше нижнего")
    dim.EqualTolerance = abs(upper + lower) < 1.0e-12
    dim.ArbitraryTolerances = False
    dim.OverTolerance = upper
    dim.UnderTolerance = lower
    def deviation_text(value):
        text = ("%.4f" % abs(value)).rstrip("0").rstrip(".").replace(".", ",")
        if value > 0:
            return "+" + text
        if value < 0:
            return "-" + text
        return "0"
    # Точные значения сохраняем в микрометрах без округления Quantity TechDraw.
    _ensure(dim, "App::PropertyInteger", "ESKD_UpperDeviationUm",
            "Точное верхнее отклонение, мкм")
    _ensure(dim, "App::PropertyInteger", "ESKD_LowerDeviationUm",
            "Точное нижнее отклонение, мкм")
    dim.ESKD_UpperDeviationUm = int(round(upper * 1000.0))
    dim.ESKD_LowerDeviationUm = int(round(lower * 1000.0))
    dim.ArbitraryTolerances = True
    dim.FormatSpecOverTolerance = deviation_text(upper)
    dim.FormatSpecUnderTolerance = deviation_text(lower)
    _ensure(dim, "App::PropertyString", "ESKD_FitDesignation",
            "Поле допуска или ручные отклонения")
    dim.ESKD_FitDesignation = str(designation or "Ручные отклонения")
    dim.Document.recompute()
    return dim


def apply_fit(dim, designation):
    nominal = dimension_value(dim)
    upper_um, lower_um = fit_deviations(nominal, designation)
    return apply_tolerance(dim, upper_um / 1000.0, lower_um / 1000.0, designation)
