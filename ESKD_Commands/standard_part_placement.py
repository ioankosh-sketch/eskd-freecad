# -*- coding: utf-8 -*-
"""Геометрическая привязка стандартных изделий к граням и отверстиям."""

import FreeCAD as App
import Part


class AttachmentError(ValueError):
    """Ошибка выбора посадочной геометрии."""


def _global_shape(obj):
    if not hasattr(obj, "Shape") or obj.Shape.isNull():
        raise AttachmentError("Выбранный объект не имеет твёрдотельной геометрии.")
    shape = obj.Shape.copy()
    try:
        placement = obj.getGlobalPlacement()
    except Exception:
        placement = getattr(obj, "Placement", App.Placement())
    shape.Placement = placement
    return shape


def _normal_at(face, u, v):
    # FreeCAD normalAt уже учитывает ориентацию топологической грани.
    normal = face.normalAt(u, v)
    normal.normalize()
    return normal


def _plane_normal(shape, face):
    u0, u1, v0, v1 = face.ParameterRange
    normal = _normal_at(face, (u0 + u1) / 2.0, (v0 + v1) / 2.0)
    if face.Vertexes and shape.Solids:
        point = face.Vertexes[0].Point
        epsilon = 1.0e-4
        for solid in shape.Solids:
            plus = solid.isInside(point + normal * epsilon, 1.0e-7, False)
            minus = solid.isInside(point - normal * epsilon, 1.0e-7, False)
            if minus and not plus:
                return normal
            if plus and not minus:
                return normal.multiply(-1.0)
    return normal


def _is_plane(face):
    return isinstance(face.Surface, Part.Plane)


def _is_cylinder(face):
    return isinstance(face.Surface, Part.Cylinder)


def _circle(edge):
    return edge.Curve if isinstance(edge.Curve, Part.Circle) else None


def _cylinder_is_internal(face):
    u0, u1, v0, v1 = face.ParameterRange
    u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    point = face.valueAt(u, v)
    normal = _normal_at(face, u, v)
    surface = face.Surface
    relative = point - surface.Center
    axial = surface.Axis * relative.dot(surface.Axis)
    radial = relative - axial
    return radial.Length > 1.0e-7 and normal.dot(radial) < 0.0


def _planar_neighbour(shape, edge, excluded=None):
    for face in shape.ancestorsOfType(edge, Part.Face):
        if excluded is not None and face.isSame(excluded):
            continue
        if _is_plane(face):
            return face
    return None


def _cylindrical_neighbour(shape, edge):
    for face in shape.ancestorsOfType(edge, Part.Face):
        if _is_cylinder(face):
            return face
    return None


def _target(shape, point, normal, kind, hole_diameter=None):
    if normal.Length < 1.0e-9:
        raise AttachmentError("Не удалось определить нормаль посадочной грани.")
    normal = App.Vector(normal)
    normal.normalize()
    return {
        "point": App.Vector(point),
        "normal": normal,
        "placement": App.Placement(
            App.Vector(point), App.Rotation(App.Vector(0, 0, 1), normal)),
        "kind": kind,
        "hole_diameter": float(hole_diameter) if hole_diameter is not None else None,
    }


def _from_circular_edge(shape, edge):
    circle = _circle(edge)
    if circle is None:
        raise AttachmentError("Выделенное ребро не является окружностью.")
    cylinder = _cylindrical_neighbour(shape, edge)
    if cylinder is None:
        raise AttachmentError(
            "Круговая кромка не принадлежит цилиндрическому отверстию.")
    if not _cylinder_is_internal(cylinder):
        raise AttachmentError("Выбрана наружная цилиндрическая поверхность, а не отверстие.")
    plane = _planar_neighbour(shape, edge, cylinder)
    if plane is None:
        raise AttachmentError("У отверстия не найдена плоская посадочная грань.")
    normal = _plane_normal(shape, plane)
    return _target(shape, circle.Center, normal, "hole", 2.0 * circle.Radius)


def _from_cylindrical_face(shape, face, picked_point=None):
    if not _cylinder_is_internal(face):
        raise AttachmentError("Выбрана наружная цилиндрическая поверхность, а не отверстие.")
    candidates = []
    for edge in face.Edges:
        circle = _circle(edge)
        if circle is None:
            continue
        plane = _planar_neighbour(shape, edge, face)
        if plane is None:
            continue
        normal = _plane_normal(shape, plane)
        distance = ((circle.Center - picked_point).Length
                    if picked_point is not None else 0.0)
        candidates.append((distance, circle, normal))
    if not candidates:
        raise AttachmentError("У отверстия не найдена плоская посадочная кромка.")
    candidates.sort(key=lambda item: item[0])
    _distance, circle, normal = candidates[0]
    return _target(shape, circle.Center, normal, "hole", 2.0 * circle.Radius)


def resolve_attachment(obj, subelement, picked_point=None):
    """Вернуть глобальную посадку по имени FaceN/EdgeN выбранного объекта."""
    shape = _global_shape(obj)
    if not subelement:
        raise AttachmentError("Выделите плоскую грань, круговую кромку или отверстие.")
    try:
        selected = shape.getElement(subelement)
    except Exception as exc:
        raise AttachmentError("Не удалось прочитать %s: %s" % (subelement, exc))
    if subelement.startswith("Face"):
        if _is_plane(selected):
            return _target(shape, selected.CenterOfMass,
                           _plane_normal(shape, selected), "face")
        if _is_cylinder(selected):
            return _from_cylindrical_face(shape, selected, picked_point)
        raise AttachmentError("Поддерживаются плоские грани и цилиндрические отверстия.")
    if subelement.startswith("Edge"):
        return _from_circular_edge(shape, selected)
    raise AttachmentError("Выделите FaceN или круговую EdgeN, а не %s." % subelement)


def validate_hole(attachment, family, diameter):
    """Не допустить вставку стержня в заведомо меньшее отверстие."""
    hole_diameter = attachment.get("hole_diameter")
    shank_families = {
        "bolt_hex", "stud_1d", "pin_cylindrical", "pin_taper",
        "rivet_round", "rivet_countersunk", "eye_bolt", "set_screw_flat",
        "pin_spring_slotted", "grease_nipple_straight",
    }
    threaded_shank = (family in {"bolt_hex", "set_screw_flat", "grease_nipple_straight"}
                      or family.startswith("screw_"))
    if family not in shank_families and not threaded_shank:
        return
    if hole_diameter is None:
        return
    try:
        nominal = float(diameter)
    except (TypeError, ValueError):
        from ESKD_Commands import standard_parts
        nominal = float(standard_parts.get_size(diameter, family)["d"])
    if hole_diameter + 1.0e-6 < nominal:
        raise AttachmentError(
            "Диаметр отверстия %.3f мм меньше номинального диаметра стержня %s мм."
            % (hole_diameter, format(nominal, ".12g")))


def local_placement(global_placement, container=None):
    """Перевести глобальную посадку в координаты контейнера App::Part."""
    if container is None:
        return global_placement
    try:
        return container.getGlobalPlacement().inverse().multiply(global_placement)
    except Exception:
        return container.Placement.inverse().multiply(global_placement)


def describe(attachment, obj, subelement):
    kind = "Отверстие" if attachment["kind"] == "hole" else "Плоская грань"
    text = "%s: %s.%s" % (kind, obj.Label, subelement)
    if attachment["hole_diameter"] is not None:
        text += "; Ø%.3f мм" % attachment["hole_diameter"]
    point = attachment["point"]
    text += "; X/Y/Z %.3f/%.3f/%.3f мм" % (point.x, point.y, point.z)
    return text


def _ensure_global_attachment_reference(obj):
    """Использовать глобальную ссылку между App::Part и PartDesign::Body.

    Обычная App::PropertyLinkSub имеет локальную область и вызывает предупреждение
    FreeCAD, когда крепёж в App::Part ссылается на Pocket внутри Body. Глобальная
    разновидность сохраняет подэлемент FaceN/EdgeN и не ограничивает такую связь.
    Старые динамические свойства переносятся без потери выбранной геометрии.
    """
    name = "ESKD_AttachmentReference"
    global_type = "App::PropertyLinkSubGlobal"
    if name not in obj.PropertiesList:
        return
    actual_type = obj.getTypeIdOfProperty(name)
    if actual_type == global_type:
        return
    if actual_type != "App::PropertyLinkSub":
        raise AttachmentError(
            "Неожиданный тип свойства %s: %s" % (name, actual_type))
    reference = getattr(obj, name, None)
    obj.removeProperty(name)
    obj.addProperty(global_type, name, "Привязка ЕСКД")
    if reference:
        setattr(obj, name, reference)


def add_attachment_properties(obj, target_obj, subelement, attachment):
    """Сохранить ссылку, фактическую геометрию и настройки слежения."""
    _ensure_global_attachment_reference(obj)
    properties = (
        ("App::PropertyLinkSubGlobal", "ESKD_AttachmentReference",
         (target_obj, [subelement])),
        ("App::PropertyString", "ESKD_AttachmentKind",
         "Отверстие" if attachment["kind"] == "hole" else "Плоская грань"),
        ("App::PropertyVector", "ESKD_AttachmentPoint", attachment["point"]),
        ("App::PropertyVector", "ESKD_AttachmentNormal", attachment["normal"]),
        ("App::PropertyBool", "ESKD_AttachmentAutoUpdate", True),
        ("App::PropertyString", "ESKD_AttachmentStatus", "Активна"),
        ("App::PropertyString", "ESKD_AttachmentError", ""),
    )
    if attachment["hole_diameter"] is not None:
        properties += (("App::PropertyFloat", "ESKD_HoleDiameter",
                        attachment["hole_diameter"]),)
    tracking_properties = {
        "ESKD_AttachmentAutoUpdate", "ESKD_AttachmentStatus", "ESKD_AttachmentError"}
    for kind, name, value in properties:
        if name not in obj.PropertiesList:
            obj.addProperty(kind, name, "Привязка ЕСКД")
            setattr(obj, name, value)
        elif name not in tracking_properties:
            setattr(obj, name, value)
