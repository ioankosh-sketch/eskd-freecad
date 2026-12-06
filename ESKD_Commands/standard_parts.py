# -*- coding: utf-8 -*-
"""Параметрическая библиотека стандартных изделий ЕСКД."""

import json
import math
import os

import FreeCAD as App
import Part

_DATA_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                          "Resources", "data", "standard_parts.json")
with open(_DATA_PATH, "r", encoding="utf-8") as stream:
    DATA = json.load(stream)

FAMILIES = DATA["families"]
SIZES = DATA["sizes"]
SCREW_SIZES = DATA.get("screw_sizes", {})
DEFAULT_LENGTH = 40
SCREW_FAMILIES = (
    "screw_cheese_slot", "screw_round_slot",
    "screw_countersunk_slot", "screw_socket_head",
)
THREADED_FAMILIES = ("bolt_hex", "nut_hex") + SCREW_FAMILIES


def is_screw(family):
    return family in SCREW_FAMILIES


def size_keys(family=None):
    data = SCREW_SIZES if is_screw(family) else SIZES
    return sorted(data, key=lambda value: float(value))


def get_size(diameter, family=None):
    key = str(int(diameter))
    data = SCREW_SIZES if is_screw(family) else SIZES
    if key not in data:
        raise ValueError("Размер M%s отсутствует в проверенной таблице" % key)
    return dict(data[key])


def lengths_for(family, diameter=None):
    values = list(FAMILIES[family].get("lengths", []))
    limits = FAMILIES[family].get("length_limits", {})
    if diameter is not None and str(int(diameter)) in limits:
        minimum, maximum = limits[str(int(diameter))]
        values = [value for value in values if minimum <= value <= maximum]
    return values


def designation(family, diameter, length=DEFAULT_LENGTH, strength="8.8",
                washer_class="A"):
    row = get_size(diameter, family)
    d = int(row["d"])
    standard = FAMILIES[family]["standard"]
    strength_code = strength.replace(".", "")
    if family == "bolt_hex":
        return "Болт М%d-6g×%d.%s %s" % (d, int(length), strength_code, standard)
    if is_screw(family):
        accuracy = "" if family == "screw_socket_head" else "А."
        return "Винт %sМ%d-6g×%d.%s %s" % (
            accuracy, d, int(length), strength_code, standard)
    if family == "nut_hex":
        return "Гайка М%d-6H.5 %s" % (d, standard)
    if family == "washer_flat":
        return "Шайба А.%d.01.08кп %s" % (d, standard) if washer_class == "A" else \
               "Шайба С.%d.01.08кп %s" % (d, standard)
    if family == "washer_spring":
        return "Шайба %dН.65Г %s" % (d, standard)
    raise ValueError("Неизвестное изделие: %s" % family)


def library_key(family, diameter, length=DEFAULT_LENGTH, strength="8.8",
                washer_class="A"):
    values = [family, str(int(diameter))]
    if family == "bolt_hex" or is_screw(family):
        values += [str(int(length)), strength]
    if family == "washer_flat":
        values.append(washer_class)
    return "|".join(values)


def _hex_prism(across_flats, height, z=0.0):
    radius = float(across_flats) / math.sqrt(3.0)
    points = []
    for index in range(6):
        angle = math.radians(30.0 + index * 60.0)
        points.append(App.Vector(radius * math.cos(angle),
                                 radius * math.sin(angle), z))
    points.append(points[0])
    face = Part.Face(Part.makePolygon(points))
    return face.extrude(App.Vector(0, 0, float(height)))


def _hex_chamfer_height(across_flats, height):
    circumradius = float(across_flats) / math.sqrt(3.0)
    inradius = float(across_flats) / 2.0
    return min(float(height) * 0.18, (circumradius - inradius) * 1.25)


def _chamfered_hex(across_flats, height, both_faces=False):
    """Шестигранник с коническими фасками по описанной окружности."""
    s = float(across_flats)
    h = float(height)
    radius = s / math.sqrt(3.0)
    inradius = s / 2.0
    chamfer = _hex_chamfer_height(s, h)
    prism = _hex_prism(s, h)
    if both_faces:
        bottom = Part.makeCone(inradius, radius, chamfer)
        middle = Part.makeCylinder(radius, h - 2.0 * chamfer,
                                   App.Vector(0, 0, chamfer))
        top = Part.makeCone(radius, inradius, chamfer,
                            App.Vector(0, 0, h - chamfer))
        envelope = bottom.fuse(middle).fuse(top)
    else:
        middle = Part.makeCylinder(radius, h - chamfer)
        top = Part.makeCone(radius, inradius, chamfer,
                            App.Vector(0, 0, h - chamfer))
        envelope = middle.fuse(top)
    return prism.common(envelope).removeSplitter()


def _ring(inner_diameter, outer_diameter, thickness):
    outer = Part.makeCylinder(float(outer_diameter) / 2.0, float(thickness))
    inner = Part.makeCylinder(float(inner_diameter) / 2.0, float(thickness))
    return outer.cut(inner)


def _spring_washer(inner_diameter, section, segments=48, gap_degrees=12.0):
    """Открытое кольцо с квадратным сечением и осевым подъёмом s."""
    s = float(section)
    ri = float(inner_diameter) / 2.0
    ro = ri + s
    span = 360.0 - float(gap_degrees)
    solids = []
    for index in range(segments):
        a0 = math.radians(span * index / segments)
        a1 = math.radians(span * (index + 1) / segments)
        t0 = index / float(segments)
        t1 = (index + 1) / float(segments)
        bottom0, bottom1 = s * t0, s * t1
        vertices = []
        for z_offset in (0.0, s):
            vertices.extend([
                App.Vector(ri * math.cos(a0), ri * math.sin(a0), bottom0 + z_offset),
                App.Vector(ro * math.cos(a0), ro * math.sin(a0), bottom0 + z_offset),
                App.Vector(ro * math.cos(a1), ro * math.sin(a1), bottom1 + z_offset),
                App.Vector(ri * math.cos(a1), ri * math.sin(a1), bottom1 + z_offset),
            ])
        faces = []
        for indices in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
                        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            for triangle in ((indices[0], indices[1], indices[2]),
                             (indices[0], indices[2], indices[3])):
                wire = Part.makePolygon([vertices[i] for i in triangle]
                                        + [vertices[triangle[0]]])
                faces.append(Part.Face(wire))
        solids.append(Part.makeSolid(Part.Shell(faces)))
    shape = solids[0].multiFuse(solids[1:])
    return shape.removeSplitter()


def bolt_end_chamfer(diameter, length):
    return min(float(diameter) * 0.12, get_size(diameter)["pitch"] * 0.8,
               float(length) * 0.10)


def bolt_thread_length(diameter, length):
    """Условная длина резьбового участка b≈2d+6 для текущего ряда длин."""
    d = float(diameter)
    end = bolt_end_chamfer(d, length)
    available = float(length) - end - get_size(diameter)["pitch"] * 0.25
    return max(get_size(diameter)["pitch"] * 2.0, min(2.0 * d + 6.0, available))


def screw_head_height(row, family):
    return float(row[{"screw_cheese_slot": "cheese_k",
                      "screw_round_slot": "round_k",
                      "screw_countersunk_slot": "csk_k",
                      "screw_socket_head": "socket_k"}[family]])


def screw_head_diameter(row, family):
    return float(row["csk_d"] if family == "screw_countersunk_slot" else row["head_d"])


def screw_shank_length(family, diameter, length):
    row = get_size(diameter, family)
    shank = float(length)
    if FAMILIES[family].get("length_includes_head"):
        shank -= screw_head_height(row, family)
    if shank <= 0.0:
        raise ValueError("Длина винта должна быть больше высоты потайной головки")
    return shank


def screw_end_chamfer(family, diameter, length):
    row = get_size(diameter, family)
    shank = screw_shank_length(family, diameter, length)
    return min(float(row["d"]) * 0.12, float(row["pitch"]) * 0.8, shank * 0.10)


def screw_thread_length(family, diameter, length):
    """Нормальная длина резьбы b, ограниченная фактической длиной стержня."""
    row = get_size(diameter, family)
    nominal = row["socket_thread_b"] if family == "screw_socket_head" else row["thread_b"]
    shank = screw_shank_length(family, diameter, length)
    end = screw_end_chamfer(family, diameter, length)
    return max(float(row["pitch"]), min(float(nominal), shank - end))


def _shank_with_chamfer(diameter, shank_length, chamfer, top_z=0.0):
    bottom_z = float(top_z) - float(shank_length)
    radius = float(diameter) / 2.0
    body = Part.makeCylinder(radius, float(shank_length) - float(chamfer),
                             App.Vector(0, 0, bottom_z + float(chamfer)))
    tip = Part.makeCone(radius - float(chamfer), radius, float(chamfer),
                        App.Vector(0, 0, bottom_z))
    return body.fuse(tip)


def _cut_straight_slot(head, head_diameter, top_z, width, depth):
    length = float(head_diameter) + 2.0
    slot = Part.makeBox(
        length, float(width), float(depth) + 0.5,
        App.Vector(-length / 2.0, -float(width) / 2.0,
                   float(top_z) - float(depth)))
    return head.cut(slot).removeSplitter()


def _screw_solid(family, row, length):
    d = float(row["d"])
    end = screw_end_chamfer(family, d, length)
    shank_length = screw_shank_length(family, d, length)
    if family == "screw_countersunk_slot":
        k = screw_head_height(row, family)
        head = Part.makeCone(d / 2.0, screw_head_diameter(row, family) / 2.0,
                             k, App.Vector(0, 0, -k))
        head = _cut_straight_slot(head, row["csk_d"], 0.0,
                                  row["slot_n"], row["slot_csk_h"])
        shank = _shank_with_chamfer(d, shank_length, end, top_z=-k)
    else:
        if family == "screw_cheese_slot":
            k = float(row["cheese_k"])
            head = Part.makeCylinder(float(row["head_d"]) / 2.0, k)
            head = _cut_straight_slot(head, row["head_d"], k,
                                      row["slot_n"], row["slot_cheese_h"])
        elif family == "screw_round_slot":
            k = float(row["round_k"])
            radius = float(row["round_r"])
            sphere = Part.makeSphere(radius, App.Vector(0, 0, k - radius))
            envelope = Part.makeCylinder(float(row["head_d"]) / 2.0, k)
            head = sphere.common(envelope)
            head = _cut_straight_slot(head, row["head_d"], k,
                                      row["slot_n"], row["slot_round_h"])
        elif family == "screw_socket_head":
            k = float(row["socket_k"])
            head = Part.makeCylinder(float(row["head_d"]) / 2.0, k)
            socket = _hex_prism(row["socket_s"], float(row["socket_t"]) + 0.5,
                                z=k - float(row["socket_t"]))
            head = head.cut(socket).removeSplitter()
        else:
            raise ValueError("Неизвестное семейство винта: %s" % family)
        shank = _shank_with_chamfer(d, shank_length, end, top_z=0.0)
    return head.fuse(shank).removeSplitter()


def build_thread_edges(family, diameter, length=DEFAULT_LENGTH):
    """Вернуть облегчённые винтовые линии, не нарезая резьбу в теле."""
    if family not in THREADED_FAMILIES:
        return []
    row = get_size(diameter, family)
    d = float(row["d"])
    pitch = float(row["pitch"])
    if family == "bolt_hex":
        height = bolt_thread_length(d, length)
        start_z = -float(length) + bolt_end_chamfer(d, length)
        radius = d / 2.0 + 0.015
    elif is_screw(family):
        height = screw_thread_length(family, d, length)
        start_z = -float(length) + screw_end_chamfer(family, d, length)
        radius = d / 2.0 + 0.015
    else:
        height = max(pitch * 2.0, float(row["nut_m"]) - 0.5 * pitch)
        start_z = 0.25 * pitch
        radius = d / 2.0 * 0.93
    helix = Part.makeHelix(pitch, height, radius)
    helix.translate(App.Vector(0, 0, start_z))
    return [edge.copy() for edge in helix.Edges]


def build_solid(family, diameter, length=DEFAULT_LENGTH, washer_class="A"):
    row = get_size(diameter, family)
    d = float(row["d"])
    if family == "bolt_hex":
        head = _chamfered_hex(row["bolt_s"], row["bolt_k"])
        end = bolt_end_chamfer(d, length)
        shank = Part.makeCylinder(
            d / 2.0, float(length) - end,
            App.Vector(0, 0, -float(length) + end))
        tip = Part.makeCone(d / 2.0 - end, d / 2.0, end,
                            App.Vector(0, 0, -float(length)))
        return head.fuse(shank).fuse(tip).removeSplitter()
    if is_screw(family):
        return _screw_solid(family, row, length)
    if family == "nut_hex":
        body = _chamfered_hex(row["nut_s"], row["nut_m"], both_faces=True)
        hole = Part.makeCylinder(d / 2.0, float(row["nut_m"]))
        return body.cut(hole).removeSplitter()
    if family == "washer_flat":
        inner = row["flat_inner_a"] if washer_class == "A" else row["flat_inner_c"]
        return _ring(inner, row["flat_outer"], row["flat_thickness"])
    if family == "washer_spring":
        return _spring_washer(row["spring_inner"], row["spring_section"])
    raise ValueError("Неизвестное изделие: %s" % family)


def build_shape(family, diameter, length=DEFAULT_LENGTH, washer_class="A",
                thread_visible=True):
    solid = build_solid(family, diameter, length, washer_class)
    edges = build_thread_edges(family, diameter, length) if thread_visible else []
    if not edges:
        return solid
    # Одно твёрдое тело + косметические рёбра. FCStd самодостаточен.
    return Part.Compound([solid] + edges)


def _add_property(obj, kind, name, value, group="Стандартное изделие"):
    obj.addProperty(kind, name, group)
    setattr(obj, name, value)


def create_standard_part(doc, family, diameter, length=DEFAULT_LENGTH,
                         strength="8.8", washer_class="A", placement=None,
                         thread_visible=True):
    if family not in FAMILIES:
        raise ValueError("Неизвестное изделие: %s" % family)
    if (family == "bolt_hex" or is_screw(family)) and \
            int(length) not in lengths_for(family, diameter):
        raise ValueError("Длина %s мм не входит в проверенный ряд для M%s" %
                         (length, int(diameter)))
    row = get_size(diameter, family)
    prefix = {
        "bolt_hex": "ESKD_Bolt", "nut_hex": "ESKD_Nut",
        "washer_flat": "ESKD_FlatWasher", "washer_spring": "ESKD_SpringWasher",
        "screw_cheese_slot": "ESKD_CheeseScrew",
        "screw_round_slot": "ESKD_RoundScrew",
        "screw_countersunk_slot": "ESKD_CountersunkScrew",
        "screw_socket_head": "ESKD_SocketScrew",
    }[family]
    obj = doc.addObject("Part::Feature", prefix)
    obj.Shape = build_shape(family, diameter, length, washer_class, thread_visible)
    tree_name = FAMILIES[family].get("tree_name")
    if tree_name is None:
        tree_name = {"washer_flat": "Шайба плоская",
                     "washer_spring": "Шайба пружинная"}.get(
                         family, FAMILIES[family]["specification_name"])
    base_label = "%s М%d%s" % (
        tree_name, int(row["d"]),
        "×%d" % int(length) if family == "bolt_hex" or is_screw(family) else "")
    existing_labels = {str(item.Label) for item in doc.Objects if item != obj}
    unique_label = base_label
    suffix = 2
    while unique_label in existing_labels:
        unique_label = "%s (%d)" % (base_label, suffix)
        suffix += 1
    obj.Label = unique_label
    obj.Label2 = designation(family, diameter, length, strength, washer_class)
    _add_property(obj, "App::PropertyBool", "ESKD_StandardPart", True)
    _add_property(obj, "App::PropertyString", "ESKD_SpecificationName",
                  FAMILIES[family]["specification_name"])
    _add_property(obj, "App::PropertyString", "ESKD_Раздел", "Стандартные изделия")
    _add_property(obj, "App::PropertyString", "ESKD_Standard",
                  FAMILIES[family]["standard"])
    _add_property(obj, "App::PropertyString", "ESKD_PartType", family)
    _add_property(obj, "App::PropertyString", "ESKD_LibraryKey",
                  library_key(family, diameter, length, strength, washer_class))
    _add_property(obj, "App::PropertyString", "ESKD_Source",
                  FAMILIES[family]["source"])
    _add_property(obj, "App::PropertyFloat", "ESKD_ThreadDiameter", float(row["d"]))
    _add_property(obj, "App::PropertyFloat", "ESKD_ThreadPitch", float(row["pitch"]))
    _add_property(obj, "App::PropertyString", "ESKD_ThreadRepresentation", "Условная")
    threaded = family in THREADED_FAMILIES
    _add_property(obj, "App::PropertyBool", "ESKD_ThreadVisible",
                  bool(thread_visible and threaded))
    _add_property(obj, "App::PropertyString", "ESKD_ThreadMode",
                  "Косметические винтовые линии" if threaded else "Нет резьбы")
    if family == "bolt_hex":
        _add_property(obj, "App::PropertyLength", "ESKD_Length", float(length))
        _add_property(obj, "App::PropertyString", "ESKD_StrengthClass", strength)
        _add_property(obj, "App::PropertyFloat", "ESKD_SizeAcrossFlats", float(row["bolt_s"]))
        _add_property(obj, "App::PropertyFloat", "ESKD_Height", float(row["bolt_k"]))
        _add_property(obj, "App::PropertyFloat", "ESKD_ThreadLength",
                      bolt_thread_length(diameter, length))
        _add_property(obj, "App::PropertyFloat", "ESKD_HeadChamfer",
                      _hex_chamfer_height(row["bolt_s"], row["bolt_k"]))
        _add_property(obj, "App::PropertyFloat", "ESKD_EndChamfer",
                      bolt_end_chamfer(diameter, length))
    elif is_screw(family):
        _add_property(obj, "App::PropertyLength", "ESKD_Length", float(length))
        _add_property(obj, "App::PropertyString", "ESKD_StrengthClass", strength)
        _add_property(obj, "App::PropertyFloat", "ESKD_HeadDiameter",
                      screw_head_diameter(row, family))
        _add_property(obj, "App::PropertyFloat", "ESKD_Height",
                      screw_head_height(row, family))
        _add_property(obj, "App::PropertyFloat", "ESKD_ThreadLength",
                      screw_thread_length(family, diameter, length))
        _add_property(obj, "App::PropertyFloat", "ESKD_EndChamfer",
                      screw_end_chamfer(family, diameter, length))
        _add_property(obj, "App::PropertyBool", "ESKD_LengthIncludesHead",
                      bool(FAMILIES[family].get("length_includes_head")))
        if family == "screw_socket_head":
            _add_property(obj, "App::PropertyString", "ESKD_DriveType",
                          "Внутренний шестигранник")
            _add_property(obj, "App::PropertyFloat", "ESKD_SocketSize",
                          float(row["socket_s"]))
            _add_property(obj, "App::PropertyFloat", "ESKD_SocketDepth",
                          float(row["socket_t"]))
        else:
            _add_property(obj, "App::PropertyString", "ESKD_DriveType", "Прямой шлиц")
            _add_property(obj, "App::PropertyFloat", "ESKD_SlotWidth", float(row["slot_n"]))
            depth_key = {"screw_cheese_slot": "slot_cheese_h",
                         "screw_round_slot": "slot_round_h",
                         "screw_countersunk_slot": "slot_csk_h"}[family]
            _add_property(obj, "App::PropertyFloat", "ESKD_SlotDepth", float(row[depth_key]))
        if family == "screw_round_slot":
            _add_property(obj, "App::PropertyFloat", "ESKD_HeadSphereRadius",
                          float(row["round_r"]))
    elif family == "nut_hex":
        _add_property(obj, "App::PropertyFloat", "ESKD_SizeAcrossFlats", float(row["nut_s"]))
        _add_property(obj, "App::PropertyFloat", "ESKD_Height", float(row["nut_m"]))
        _add_property(obj, "App::PropertyFloat", "ESKD_HeadChamfer",
                      _hex_chamfer_height(row["nut_s"], row["nut_m"]))
    elif family == "washer_flat":
        inner = row["flat_inner_a"] if washer_class == "A" else row["flat_inner_c"]
        _add_property(obj, "App::PropertyString", "ESKD_AccuracyClass", washer_class)
        _add_property(obj, "App::PropertyFloat", "ESKD_InnerDiameter", float(inner))
        _add_property(obj, "App::PropertyFloat", "ESKD_OuterDiameter", float(row["flat_outer"]))
        _add_property(obj, "App::PropertyFloat", "ESKD_Thickness", float(row["flat_thickness"]))
    elif family == "washer_spring":
        _add_property(obj, "App::PropertyFloat", "ESKD_InnerDiameter", float(row["spring_inner"]))
        _add_property(obj, "App::PropertyFloat", "ESKD_Thickness", float(row["spring_section"]))
        _add_property(obj, "App::PropertyFloat", "ESKD_FreeHeight", float(row["spring_section"]) * 2.0)
    if placement is not None:
        obj.Placement = placement
    doc.recompute()
    return obj
