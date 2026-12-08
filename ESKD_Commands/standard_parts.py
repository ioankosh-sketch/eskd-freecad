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
FAMILY_SIZES = DATA.get("family_sizes", {})
DEFAULT_LENGTH = 40
SCREW_FAMILIES = (
    "screw_cheese_slot", "screw_round_slot",
    "screw_countersunk_slot", "screw_socket_head",
)
THREADED_FAMILIES = (
    "bolt_hex", "nut_hex", "stud_1d", "nut_wing", "eye_bolt",
    "set_screw_flat", "nut_castle", "nut_low", "nut_cap",
    "grease_nipple_straight",
) + SCREW_FAMILIES
SHANK_FAMILIES = {
    "bolt_hex", "stud_1d", "pin_cylindrical", "pin_taper",
    "rivet_round", "rivet_countersunk", "eye_bolt", "set_screw_flat",
    "pin_spring_slotted", "grease_nipple_straight",
}
INTERNAL_THREAD_FAMILIES = {"nut_hex", "nut_wing", "nut_castle", "nut_low", "nut_cap"}


def is_screw(family):
    return family in SCREW_FAMILIES


def has_length(family):
    return bool(FAMILIES.get(family, {}).get("lengths"))


def size_map_for(family=None):
    if is_screw(family):
        return SCREW_SIZES
    return FAMILY_SIZES.get(family, SIZES)


def size_key(value, family=None):
    """Сохранить дробные размеры и коды колец, принимая старые числовые вызовы."""
    data = size_map_for(family)
    text = str(value).strip()
    if text in data:
        return text
    try:
        number = float(text)
    except (TypeError, ValueError):
        raise ValueError("Размер %s отсутствует в проверенной таблице" % text)
    candidate = str(int(number)) if number.is_integer() else format(number, ".12g")
    if candidate in data:
        return candidate
    for key in data:
        try:
            if abs(float(key) - number) < 1.0e-9:
                return key
        except (TypeError, ValueError):
            pass
    raise ValueError("Размер %s отсутствует в проверенной таблице" % text)


def size_keys(family=None):
    data = size_map_for(family)

    def sort_key(value):
        try:
            return (0, float(value), value)
        except ValueError:
            return (1, value)

    return sorted(data, key=sort_key)


def get_size(diameter, family=None):
    key = size_key(diameter, family)
    row = dict(size_map_for(family)[key])
    row["_key"] = key
    return row


def lengths_for(family, diameter=None):
    values = list(FAMILIES[family].get("lengths", []))
    limits = FAMILIES[family].get("length_limits", {})
    if diameter is not None:
        key = size_key(diameter, family)
        if key in limits:
            minimum, maximum = limits[key]
            values = [value for value in values if minimum <= value <= maximum]
    return values


def _number(value):
    return format(float(value), ".12g")


def designation(family, diameter, length=DEFAULT_LENGTH, strength="8.8",
                washer_class="A"):
    row = get_size(diameter, family)
    d = float(row["d"])
    standard = FAMILIES[family]["standard"]
    strength_code = strength.replace(".", "")
    if family == "bolt_hex":
        return "Болт М%s-6g×%s.%s %s" % (
            _number(d), _number(length), strength_code, standard)
    if is_screw(family):
        accuracy = "" if family == "screw_socket_head" else "А."
        return "Винт %sМ%s-6g×%s.%s %s" % (
            accuracy, _number(d), _number(length), strength_code, standard)
    if family == "nut_hex":
        return "Гайка М%s-6H.5 %s" % (_number(d), standard)
    if family == "washer_flat":
        code = "А" if washer_class == "A" else "С"
        return "Шайба %s.%s.01.08кп %s" % (code, _number(d), standard)
    if family == "washer_spring":
        return "Шайба %sН.65Г %s" % (_number(d), standard)
    if family == "stud_1d":
        return "Шпилька М%s-6g×%s.%s %s" % (
            _number(d), _number(length), strength_code, standard)
    if family in ("pin_cylindrical", "pin_taper"):
        return "Штифт %s×%s %s" % (_number(d), _number(length), standard)
    if family == "key_prismatic":
        return "Шпонка 3-%s×%s×%s %s" % (
            _number(row["b"]), _number(row["h"]), _number(length), standard)
    if family == "cotter_pin":
        return "Шплинт %s×%s %s" % (_number(d), _number(length), standard)
    if family == "rivet_round":
        return "Заклёпка %s×%s.00 %s" % (_number(d), _number(length), standard)
    if family == "nut_wing":
        return "Гайка барашковая М%s-6H %s" % (_number(d), standard)
    if family == "retaining_ring_external":
        return "Кольцо %s %s" % (_number(d), standard)
    if family == "oring_rubber":
        return "Кольцо %s %s" % (row["code"], standard)
    if family == "eye_bolt":
        return "Рым-болт М%s %s" % (_number(d), standard)
    if family == "set_screw_flat":
        return "Винт М%s-6g×%s.%s %s" % (
            _number(d), _number(length), strength, standard)
    if family == "nut_castle":
        return "Гайка 2М%s-6H.5 %s" % (_number(d), standard)
    if family == "nut_low":
        return "Гайка М%s-6H.05 %s" % (_number(d), standard)
    if family == "nut_cap":
        return "Гайка М%s-6H.6 %s" % (_number(d), standard)
    if family == "retaining_ring_internal":
        return "Кольцо А%s %s" % (_number(d), standard)
    if family == "rivet_countersunk":
        return "Заклёпка %s×%s.00 %s" % (_number(d), _number(length), standard)
    if family == "washer_external_teeth":
        return "Шайба 2.%s.65Г %s" % (_number(d), standard)
    if family == "pin_spring_slotted":
        return "Штифт А.%s×%s.60С2 %s" % (_number(d), _number(length), standard)
    if family == "bearing_ball_single":
        return "Подшипник %s %s" % (row["_key"], standard)
    if family == "grease_nipple_straight":
        return "Масленка 1.%s %s" % (row["_key"], standard)
    raise ValueError("Неизвестное изделие: %s" % family)


def library_key(family, diameter, length=DEFAULT_LENGTH, strength="8.8",
                washer_class="A"):
    row = get_size(diameter, family)
    values = [family, row["_key"]]
    if has_length(family):
        values.append(_number(length))
    if FAMILIES[family].get("strengths"):
        values.append(strength)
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
    return solids[0].multiFuse(solids[1:]).removeSplitter()


def _chamfered_cylinder(diameter, length, chamfer, z=0.0):
    """Цилиндр в положительном направлении Z с фасками на обоих концах."""
    r = float(diameter) / 2.0
    c = max(0.0, min(float(chamfer), r * 0.45, float(length) * 0.2))
    if c <= 0.0:
        return Part.makeCylinder(r, float(length), App.Vector(0, 0, z))
    bottom = Part.makeCone(r - c, r, c, App.Vector(0, 0, z))
    middle = Part.makeCylinder(r, float(length) - 2.0 * c,
                               App.Vector(0, 0, z + c))
    top = Part.makeCone(r, r - c, c,
                        App.Vector(0, 0, z + float(length) - c))
    return bottom.fuse(middle).fuse(top).removeSplitter()


def bolt_end_chamfer(diameter, length):
    return min(float(diameter) * 0.12, get_size(diameter)["pitch"] * 0.8,
               float(length) * 0.10)


def bolt_thread_length(diameter, length):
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


def _stud_solid(row, length):
    d = float(row["d"])
    screw_in = float(row["b1"])
    chamfer = min(d * 0.10, float(row["pitch"]) * 0.6)
    lower = _chamfered_cylinder(d, screw_in, chamfer, z=-screw_in)
    upper = _chamfered_cylinder(d, length, chamfer, z=0.0)
    return lower.fuse(upper).removeSplitter()


def _key_solid(row, length):
    width = float(row["b"])
    height = float(row["h"])
    total = float(length)
    radius = width / 2.0
    straight = total - width
    if straight <= 0.0:
        raise ValueError("Длина шпонки должна быть больше её ширины")
    middle = Part.makeBox(straight, width, height,
                          App.Vector(-straight / 2.0, -radius, 0))
    left = Part.makeCylinder(radius, height, App.Vector(-straight / 2.0, 0, 0))
    right = Part.makeCylinder(radius, height, App.Vector(straight / 2.0, 0, 0))
    return middle.fuse(left).fuse(right).removeSplitter()


def _rivet_solid(row, length):
    d = float(row["d"])
    shank = Part.makeCylinder(d / 2.0, float(length),
                              App.Vector(0, 0, -float(length)))
    head_h = float(row["head_h"])
    head_r = float(row["head_r"])
    sphere = Part.makeSphere(head_r, App.Vector(0, 0, head_h - head_r))
    envelope = Part.makeCylinder(float(row["head_d"]) / 2.0, head_h)
    head = sphere.common(envelope)
    return shank.fuse(head).removeSplitter()


def _wing_nut_solid(row):
    h = float(row["h"])
    total_height = float(row["H"])
    wing_thickness = float(row["wing_b"])
    radius = float(row["R"])
    half_length = float(row["L"]) / 2.0
    body = Part.makeCone(float(row["D1"]) / 2.0, float(row["D"]) / 2.0, h)
    z0 = h * 0.35
    z1 = total_height - radius
    for sign in (-1.0, 1.0):
        center_x = sign * (half_length - radius)
        disk = Part.makeCylinder(
            radius, wing_thickness,
            App.Vector(center_x, -wing_thickness / 2.0, z1),
            App.Vector(0, 1, 0))
        x0 = 0.0 if sign > 0 else center_x
        connector = Part.makeBox(
            abs(center_x), wing_thickness, max(z1 - z0, radius * 0.35),
            App.Vector(x0, -wing_thickness / 2.0, z0))
        body = body.fuse(disk).fuse(connector)
    hole = Part.makeCylinder(float(row["d"]) / 2.0, total_height)
    return body.cut(hole).removeSplitter()


def _retaining_ring_solid(row):
    inner_r = float(row["d2"]) / 2.0
    outer_r = float(row["d3"]) / 2.0
    thickness = float(row["s"])
    eccentricity = max(0.0, float(row["b"]) - (outer_r - inner_r))
    outer = Part.makeCylinder(outer_r, thickness, App.Vector(0, eccentricity, 0))
    inner = Part.makeCylinder(inner_r, thickness)
    ring = outer.cut(inner)
    hole_d = float(row["d4"])
    gap = max(hole_d * 1.15, float(row["d"]) * 0.12)
    cutter = Part.makeBox(gap, outer_r * 2.0, thickness,
                          App.Vector(-gap / 2.0, -outer_r * 2.0, 0))
    ring = ring.cut(cutter)
    lug_radius = max(hole_d * 1.15, float(row["a"]) * 0.55)
    lug_y = -inner_r * 0.78
    # Лапки перекрывают внутреннюю кромку кольца на всех типоразмерах,
    # но не смыкаются друг с другом через монтажный разрыв.
    lug_x = max(gap * 0.65 + hole_d * 0.9, inner_r * 0.50)
    for sign in (-1.0, 1.0):
        center = App.Vector(sign * lug_x, lug_y, 0)
        lug = Part.makeCylinder(lug_radius, thickness, center)
        ring = ring.fuse(lug)
        hole = Part.makeCylinder(hole_d / 2.0, thickness, center)
        ring = ring.cut(hole)
    return ring.removeSplitter()


def _cotter_pin_solid(row, length):
    # В таблице d — отверстие, wire_d — габарит сложенного тела.
    wire = float(row["wire_d"]) / 2.0
    radius = wire / 2.0
    eye_outer = float(row["eye_d"])
    major = (eye_outer - wire) / 2.0
    eye = Part.makeTorus(major, radius, App.Vector(0, 0, 0), App.Vector(0, 1, 0))
    shape = eye
    for sign in (-1.0, 1.0):
        x = sign * radius
        start_z = -float(length)
        end_z = -major * 0.25
        leg = Part.makeCylinder(radius, end_z - start_z,
                                App.Vector(x, 0, start_z))
        end = Part.makeSphere(radius, App.Vector(x, 0, start_z))
        shape = shape.fuse(leg).fuse(end)
    return shape.removeSplitter()


def _eye_bolt_solid(row):
    length = float(row["length"])
    boss_h = float(row["h1"])
    stem = _shank_with_chamfer(
        row["d"], length, min(float(row["d"]) * 0.08, float(row["pitch"]) * 0.5))
    boss = Part.makeCylinder(float(row["boss_d"]) / 2.0, boss_h)
    outer = float(row["eye_outer"])
    inner = float(row["eye_inner"])
    major = (outer + inner) / 4.0
    minor = (outer - inner) / 4.0
    center_z = boss_h + outer / 2.0 - minor * 0.55
    eye = Part.makeTorus(major, minor, App.Vector(0, 0, center_z),
                         App.Vector(0, 1, 0))
    return stem.fuse(boss).fuse(eye).removeSplitter()


def _set_screw_solid(row, length):
    d = float(row["d"])
    total = float(length)
    transition = min(float(row["pitch"]) * 0.65, total * 0.12,
                     (d - float(row["flat_d"])) * 0.45)
    end = Part.makeCone(float(row["flat_d"]) / 2.0, d / 2.0, transition,
                        App.Vector(0, 0, -total))
    stem = Part.makeCylinder(d / 2.0, total - transition,
                             App.Vector(0, 0, -total + transition))
    body = end.fuse(stem)
    return _cut_straight_slot(body, d + 2.0, 0.0,
                              row["slot_n"], row["slot_t"])


def _castle_nut_solid(row):
    height = float(row["nut_h"])
    base_height = float(row["nut_m"])
    body = _chamfered_hex(row["nut_s"], base_height, both_faces=True)
    crown = Part.makeCylinder(float(row["crown_d"]) / 2.0,
                              height - base_height,
                              App.Vector(0, 0, base_height))
    body = body.fuse(crown)
    slot_length = float(row["crown_d"]) + 2.0
    for angle in (0.0, 60.0, 120.0):
        cutter = Part.makeBox(slot_length, float(row["slot_n"]),
                              height - base_height + 0.5,
                              App.Vector(-slot_length / 2.0,
                                         -float(row["slot_n"]) / 2.0,
                                         base_height))
        cutter.rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), angle)
        body = body.cut(cutter)
    hole = Part.makeCylinder(float(row["d"]) / 2.0, height)
    return body.cut(hole).removeSplitter()


def _cap_nut_solid(row):
    base = _chamfered_hex(row["nut_s"], row["nut_m"], both_faces=True)
    cap_radius = float(row["cap_d"]) / 2.0
    sphere_radius = float(row["cap_r"])
    cap_height = float(row["cap_h"])
    dome_center_z = cap_height - sphere_radius
    barrel_top = dome_center_z + sphere_radius * 0.5
    barrel = Part.makeCylinder(cap_radius, barrel_top - float(row["nut_m"]),
                               App.Vector(0, 0, float(row["nut_m"])))
    sphere = Part.makeSphere(sphere_radius, App.Vector(0, 0, dome_center_z))
    envelope = Part.makeCylinder(cap_radius, sphere_radius,
                                 App.Vector(0, 0, dome_center_z))
    dome = sphere.common(envelope)
    body = base.fuse(barrel).fuse(dome)
    hole = Part.makeCylinder(float(row["d"]) / 2.0, float(row["thread_l"]))
    return body.cut(hole).removeSplitter()


def _internal_retaining_ring_solid(row):
    outer_r = float(row["d2"]) / 2.0
    inner_r = float(row["d3"]) / 2.0
    thickness = float(row["s"])
    eccentricity = max(0.0, float(row["b"]) - (outer_r - inner_r))
    outer = Part.makeCylinder(outer_r, thickness, App.Vector(0, eccentricity, 0))
    inner = Part.makeCylinder(inner_r, thickness)
    ring = outer.cut(inner)
    hole_d = float(row["d4"])
    gap = max(hole_d * 1.15, float(row["d"]) * 0.12)
    cutter = Part.makeBox(gap, outer_r * 2.0, thickness,
                          App.Vector(-gap / 2.0, -outer_r * 2.0, 0))
    ring = ring.cut(cutter)
    lug_radius = max(hole_d * 1.15, float(row["a"]) * 0.55)
    lug_y = -inner_r * 0.78
    lug_x = max(gap * 0.65 + hole_d * 0.9, inner_r * 0.50)
    for sign in (-1.0, 1.0):
        center = App.Vector(sign * lug_x, lug_y, 0)
        ring = ring.fuse(Part.makeCylinder(lug_radius, thickness, center))
        ring = ring.cut(Part.makeCylinder(hole_d / 2.0, thickness, center))
    return ring.removeSplitter()


def _countersunk_rivet_solid(row, length):
    total = float(length)
    head_height = float(row["head_h"])
    shank_length = total - head_height
    if shank_length <= 0.0:
        raise ValueError("Общая длина заклёпки должна быть больше высоты головки")
    shank = Part.makeCylinder(float(row["d"]) / 2.0, shank_length,
                              App.Vector(0, 0, -total))
    head = Part.makeCone(float(row["d"]) / 2.0,
                         float(row["head_d"]) / 2.0, head_height,
                         App.Vector(0, 0, -head_height))
    return shank.fuse(head).removeSplitter()


def _external_tooth_washer_solid(row):
    root_radius = float(row["root_d"]) / 2.0
    tip_radius = float(row["outer_d"]) / 2.0
    teeth = int(row["teeth"])
    step = 2.0 * math.pi / teeth
    points = []
    for index in range(teeth):
        angle = index * step
        for fraction, radius in ((0.0, root_radius), (0.15, tip_radius),
                                 (0.60, tip_radius), (1.0, root_radius)):
            current = angle + fraction * step
            points.append(App.Vector(radius * math.cos(current),
                                     radius * math.sin(current), 0))
    points.append(points[0])
    face = Part.Face(Part.makePolygon(points))
    body = face.extrude(App.Vector(0, 0, float(row["s"])))
    hole = Part.makeCylinder(float(row["inner_d"]) / 2.0,
                             float(row["s"]) + 0.2, App.Vector(0, 0, -0.1))
    return body.cut(hole).removeSplitter()


def _spring_pin_solid(row, length):
    total = float(length)
    body = _chamfered_cylinder(row["outer_d"], total, row["chamfer"])
    hole = Part.makeCylinder(float(row["inner_d"]) / 2.0, total + 0.2,
                             App.Vector(0, 0, -0.1))
    body = body.cut(hole)
    slot_width = max(0.2, min(float(row["wall"]) * 0.45,
                              float(row["d"]) * 0.10))
    slot_length = float(row["outer_d"]) / 2.0 + 1.0
    slot = Part.makeBox(slot_length, slot_width, total + 0.4,
                        App.Vector(0, -slot_width / 2.0, -0.2))
    return body.cut(slot).removeSplitter()


def _bearing_solid(row):
    outer_d = float(row["D"])
    inner_d = float(row["d"])
    width = float(row["B"])
    body = _chamfered_cylinder(outer_d, width, row["r"])
    body = body.cut(Part.makeCylinder(inner_d / 2.0, width + 0.2,
                                      App.Vector(0, 0, -0.1)))
    pitch_diameter = (outer_d + inner_d) / 2.0
    groove_width = min((outer_d - inner_d) * 0.08, width * 0.12)
    groove_depth = min(width * 0.06, float(row["r"]) * 0.5)
    groove_inner = pitch_diameter - groove_width
    groove_outer = pitch_diameter + groove_width
    lower = _ring(groove_inner, groove_outer, groove_depth + 0.01)
    lower.translate(App.Vector(0, 0, -0.01))
    upper = _ring(groove_inner, groove_outer, groove_depth + 0.01)
    upper.translate(App.Vector(0, 0, width - groove_depth))
    return body.cut(lower).cut(upper).removeSplitter()


def _grease_nipple_solid(row):
    thread_length = float(row["h1"])
    overall = float(row["H"])
    top_z = overall - thread_length
    tail = _chamfered_cylinder(row["d"], thread_length,
                               float(row["pitch"]) * 0.25, z=-thread_length)
    hex_height = max(1.5, float(row["h"]) - thread_length)
    hex_height = min(hex_height, top_z - 1.5)
    hexagon = _hex_prism(row["nut_s"], hex_height)
    head_start = hex_height + 0.8
    waist = Part.makeCylinder(float(row["waist_d"]) / 2.0, 1.0,
                              App.Vector(0, 0, hex_height))
    head = Part.makeCone(float(row["head_d"]) / 2.0,
                         float(row["top_d"]) / 2.0, top_z - head_start,
                         App.Vector(0, 0, head_start))
    body = tail.fuse(hexagon).fuse(waist).fuse(head)
    channel_top = top_z - max(0.5, float(row["ball_d"]) * 0.2)
    channel = Part.makeCylinder(float(row["channel_d"]) / 2.0,
                                channel_top + thread_length + 0.1,
                                App.Vector(0, 0, -thread_length - 0.1))
    return body.cut(channel).removeSplitter()


def build_thread_edges(family, diameter, length=DEFAULT_LENGTH):
    if family not in THREADED_FAMILIES:
        return []
    row = get_size(diameter, family)
    d = float(row["d"])
    pitch = float(row["pitch"])

    def helix(start, height, radius):
        result = Part.makeHelix(pitch, height, radius)
        result.translate(App.Vector(0, 0, start))
        return [edge.copy() for edge in result.Edges]

    if family == "bolt_hex":
        height = bolt_thread_length(d, length)
        start = -float(length) + bolt_end_chamfer(d, length)
        return helix(start, height, d / 2.0 + 0.015)
    if is_screw(family):
        height = screw_thread_length(family, d, length)
        start = -float(length) + screw_end_chamfer(family, d, length)
        return helix(start, height, d / 2.0 + 0.015)
    if family == "stud_1d":
        c = min(d * 0.10, pitch * 0.6)
        edges = helix(-float(row["b1"]) + c, float(row["b1"]) - c,
                      d / 2.0 + 0.015)
        nut_height = min(float(row["b2"]), float(length) - c)
        edges += helix(float(length) - nut_height, nut_height, d / 2.0 + 0.015)
        return edges
    if family in INTERNAL_THREAD_FAMILIES:
        height_key = "nut_h" if family == "nut_castle" else (
            "thread_l" if family == "nut_cap" else (
                "h" if family == "nut_wing" else "nut_m"))
        height_total = float(row[height_key])
        height = max(pitch * 2.0, height_total - 0.5 * pitch)
        return helix(0.25 * pitch, height, d / 2.0 * 0.93)
    if family == "eye_bolt":
        c = min(d * 0.08, pitch * 0.5)
        height = min(float(row["thread_l"]), float(row["length"]) - c)
        return helix(-float(row["length"]) + c, height, d / 2.0 + 0.015)
    if family == "set_screw_flat":
        transition = min(pitch * 0.65, float(length) * 0.12,
                         (d - float(row["flat_d"])) * 0.45)
        start = -float(length) + transition
        return helix(start, float(length) - transition - 0.25 * pitch,
                     d / 2.0 + 0.015)
    if family == "grease_nipple_straight":
        c = min(0.25 * pitch, float(row["h1"]) * 0.15)
        return helix(-float(row["h1"]) + c, float(row["h1"]) - c,
                     d / 2.0 + 0.015)
    return []


def build_solid(family, diameter, length=DEFAULT_LENGTH, washer_class="A"):
    row = get_size(diameter, family)
    d = float(row["d"])
    if family == "bolt_hex":
        head = _chamfered_hex(row["bolt_s"], row["bolt_k"])
        end = bolt_end_chamfer(d, length)
        shank = Part.makeCylinder(d / 2.0, float(length) - end,
                                  App.Vector(0, 0, -float(length) + end))
        tip = Part.makeCone(d / 2.0 - end, d / 2.0, end,
                            App.Vector(0, 0, -float(length)))
        return head.fuse(shank).fuse(tip).removeSplitter()
    if is_screw(family):
        return _screw_solid(family, row, length)
    if family == "nut_hex":
        body = _chamfered_hex(row["nut_s"], row["nut_m"], both_faces=True)
        return body.cut(Part.makeCylinder(d / 2.0, float(row["nut_m"]))).removeSplitter()
    if family == "washer_flat":
        inner = row["flat_inner_a"] if washer_class == "A" else row["flat_inner_c"]
        return _ring(inner, row["flat_outer"], row["flat_thickness"])
    if family == "washer_spring":
        return _spring_washer(row["spring_inner"], row["spring_section"])
    if family == "stud_1d":
        return _stud_solid(row, length)
    if family == "pin_cylindrical":
        return _chamfered_cylinder(d, length, row["c"])
    if family == "pin_taper":
        return Part.makeCone(d / 2.0, (d + float(length) / 50.0) / 2.0, float(length))
    if family == "key_prismatic":
        return _key_solid(row, length)
    if family == "cotter_pin":
        return _cotter_pin_solid(row, length)
    if family == "rivet_round":
        return _rivet_solid(row, length)
    if family == "nut_wing":
        return _wing_nut_solid(row)
    if family == "retaining_ring_external":
        return _retaining_ring_solid(row)
    if family == "oring_rubber":
        radius = float(row["section"]) / 2.0
        return Part.makeTorus(float(row["inner_d"]) / 2.0 + radius, radius)
    if family == "eye_bolt":
        return _eye_bolt_solid(row)
    if family == "set_screw_flat":
        return _set_screw_solid(row, length)
    if family == "nut_castle":
        return _castle_nut_solid(row)
    if family == "nut_low":
        body = _chamfered_hex(row["nut_s"], row["nut_m"], both_faces=True)
        return body.cut(Part.makeCylinder(d / 2.0, float(row["nut_m"]))).removeSplitter()
    if family == "nut_cap":
        return _cap_nut_solid(row)
    if family == "retaining_ring_internal":
        return _internal_retaining_ring_solid(row)
    if family == "rivet_countersunk":
        return _countersunk_rivet_solid(row, length)
    if family == "washer_external_teeth":
        return _external_tooth_washer_solid(row)
    if family == "pin_spring_slotted":
        return _spring_pin_solid(row, length)
    if family == "bearing_ball_single":
        return _bearing_solid(row)
    if family == "grease_nipple_straight":
        return _grease_nipple_solid(row)
    raise ValueError("Неизвестное изделие: %s" % family)


def build_shape(family, diameter, length=DEFAULT_LENGTH, washer_class="A",
                thread_visible=True):
    solid = build_solid(family, diameter, length, washer_class)
    edges = build_thread_edges(family, diameter, length) if thread_visible else []
    if not edges:
        return solid
    return Part.Compound([solid] + edges)


def _add_property(obj, kind, name, value, group="Стандартное изделие"):
    obj.addProperty(kind, name, group)
    setattr(obj, name, value)


def _tree_label(family, row, length):
    data = FAMILIES[family]
    tree_name = data.get("tree_name", {
        "washer_flat": "Шайба плоская",
        "washer_spring": "Шайба пружинная",
    }.get(family, data["specification_name"]))
    if family == "oring_rubber":
        return "%s %s" % (tree_name, row["code"])
    if family == "key_prismatic":
        return "%s %s×%s×%s" % (
            tree_name, _number(row["b"]), _number(row["h"]), _number(length))
    if family == "bearing_ball_single":
        return "%s %s" % (tree_name, row["_key"])
    if family == "grease_nipple_straight":
        return "%s 1.%s" % (tree_name, row["_key"])
    text = "%s %s" % (tree_name, _number(row["d"]))
    if has_length(family):
        text += "×%s" % _number(length)
    threaded_labels = {
        "bolt_hex", "nut_hex", "nut_wing", "stud_1d", "eye_bolt",
        "set_screw_flat", "nut_castle", "nut_low", "nut_cap",
    }
    if family in threaded_labels or is_screw(family):
        text = "%s М%s" % (tree_name, _number(row["d"]))
        if has_length(family):
            text += "×%s" % _number(length)
    return text


def _add_row_properties(obj, family, row):
    """Сохранить специфические размеры, не заменяя ручные наименования свойств."""
    mapping = {
        "b1": "ESKD_ScrewInLength", "b2": "ESKD_NutEndThreadLength",
        "c": "ESKD_EndChamfer", "b": "ESKD_Width", "h": "ESKD_Height",
        "t1": "ESKD_ShaftGrooveDepth", "t2": "ESKD_HubGrooveDepth",
        "wire_d": "ESKD_FoldedDiameter", "eye_d": "ESKD_EyeOuterDiameter",
        "head_d": "ESKD_HeadDiameter", "head_h": "ESKD_Height",
        "head_r": "ESKD_HeadSphereRadius", "D": "ESKD_EnvelopeDiameter",
        "D1": "ESKD_LowerBodyDiameter", "L": "ESKD_WingSpan",
        "H": "ESKD_OverallHeight", "wing_b": "ESKD_WingThickness",
        "R": "ESKD_WingRadius", "d2": "ESKD_InnerDiameter",
        "d3": "ESKD_OuterDiameter", "d4": "ESKD_MountingHoleDiameter",
        "s": "ESKD_Thickness", "a": "ESKD_LugSize",
        "inner_d": "ESKD_InnerDiameter", "section": "ESKD_SectionDiameter",
        "eye_outer": "ESKD_EyeOuterDiameter", "eye_inner": "ESKD_EyeInnerDiameter",
        "eye_wire": "ESKD_EyeWireDiameter", "boss_d": "ESKD_BossDiameter",
        "h1": "ESKD_BossHeight", "thread_l": "ESKD_ThreadLength",
        "capacity": "ESKD_RatedCapacityKg", "nut_s": "ESKD_SizeAcrossFlats",
        "nut_m": "ESKD_Height", "nut_h": "ESKD_OverallHeight",
        "crown_d": "ESKD_CrownDiameter", "slot_n": "ESKD_SlotWidth",
        "slot_t": "ESKD_SlotDepth", "flat_d": "ESKD_FlatEndDiameter",
        "cap_d": "ESKD_CapDiameter", "cap_h": "ESKD_OverallHeight",
        "cap_r": "ESKD_CapSphereRadius", "outer_d": "ESKD_OuterDiameter",
        "root_d": "ESKD_RootDiameter", "tooth_h": "ESKD_ToothHeight",
        "teeth": "ESKD_ToothCount", "wall": "ESKD_WallThickness",
        "chamfer": "ESKD_EndChamfer", "B": "ESKD_Width",
        "r": "ESKD_CornerChamfer", "mass": "ESKD_ReferenceMassKg",
        "top_d": "ESKD_TopDiameter", "waist_d": "ESKD_WaistDiameter",
        "channel_d": "ESKD_ChannelDiameter", "ball_d": "ESKD_BallDiameter",
        "cone_angle": "ESKD_ConeAngle",
    }
    if family == "retaining_ring_internal":
        mapping["d2"] = "ESKD_OuterDiameter"
        mapping["d3"] = "ESKD_InnerDiameter"
    if family == "grease_nipple_straight":
        mapping["h1"] = "ESKD_ThreadLength"
    skip = {"d", "pitch", "code", "_key", "length", "thread"}
    for key, value in row.items():
        if key in skip or key not in mapping:
            continue
        name = mapping[key]
        if name in obj.PropertiesList:
            continue
        _add_property(obj, "App::PropertyFloat", name, float(value))


def create_standard_part(doc, family, diameter, length=DEFAULT_LENGTH,
                         strength="8.8", washer_class="A", placement=None,
                         thread_visible=True):
    if family not in FAMILIES:
        raise ValueError("Неизвестное изделие: %s" % family)
    row = get_size(diameter, family)
    if has_length(family) and int(length) not in lengths_for(family, diameter):
        raise ValueError("Длина %s мм не входит в проверенный ряд для размера %s" %
                         (length, row["_key"]))
    prefix = {
        "bolt_hex": "ESKD_Bolt", "nut_hex": "ESKD_Nut",
        "washer_flat": "ESKD_FlatWasher", "washer_spring": "ESKD_SpringWasher",
        "screw_cheese_slot": "ESKD_CheeseScrew", "screw_round_slot": "ESKD_RoundScrew",
        "screw_countersunk_slot": "ESKD_CountersunkScrew",
        "screw_socket_head": "ESKD_SocketScrew", "stud_1d": "ESKD_Stud",
        "pin_cylindrical": "ESKD_CylindricalPin", "pin_taper": "ESKD_TaperPin",
        "key_prismatic": "ESKD_PrismaticKey", "cotter_pin": "ESKD_CotterPin",
        "rivet_round": "ESKD_RoundRivet", "nut_wing": "ESKD_WingNut",
        "retaining_ring_external": "ESKD_RetainingRing", "oring_rubber": "ESKD_ORing",
        "eye_bolt": "ESKD_EyeBolt", "set_screw_flat": "ESKD_SetScrew",
        "nut_castle": "ESKD_CastleNut", "nut_low": "ESKD_LowNut",
        "nut_cap": "ESKD_CapNut", "retaining_ring_internal": "ESKD_InternalRing",
        "rivet_countersunk": "ESKD_CountersunkRivet",
        "washer_external_teeth": "ESKD_ToothedWasher",
        "pin_spring_slotted": "ESKD_SpringPin", "bearing_ball_single": "ESKD_Bearing",
        "grease_nipple_straight": "ESKD_GreaseNipple",
    }[family]
    obj = doc.addObject("Part::Feature", prefix)
    obj.Shape = build_shape(family, diameter, length, washer_class, thread_visible)
    base_label = _tree_label(family, row, length)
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
    _add_property(obj, "App::PropertyString", "ESKD_Standard", FAMILIES[family]["standard"])
    _add_property(obj, "App::PropertyString", "ESKD_PartType", family)
    _add_property(obj, "App::PropertyString", "ESKD_SizeKey", row["_key"])
    _add_property(obj, "App::PropertyString", "ESKD_LibraryKey",
                  library_key(family, diameter, length, strength, washer_class))
    _add_property(obj, "App::PropertyString", "ESKD_Source", FAMILIES[family]["source"])
    _add_property(obj, "App::PropertyFloat", "ESKD_ThreadDiameter", float(row["d"]))
    threaded = family in THREADED_FAMILIES
    _add_property(obj, "App::PropertyFloat", "ESKD_ThreadPitch",
                  float(row["pitch"]) if threaded else 0.0)
    _add_property(obj, "App::PropertyString", "ESKD_ThreadRepresentation",
                  "Условная" if threaded else "Нет резьбы")
    _add_property(obj, "App::PropertyBool", "ESKD_ThreadVisible",
                  bool(thread_visible and threaded))
    _add_property(obj, "App::PropertyString", "ESKD_ThreadMode",
                  "Косметические винтовые линии" if threaded else "Нет резьбы")
    if "thread" in row:
        _add_property(obj, "App::PropertyString", "ESKD_ThreadDesignation", row["thread"])
    if has_length(family) or family == "eye_bolt":
        _add_property(obj, "App::PropertyLength", "ESKD_Length",
                      float(row["length"] if family == "eye_bolt" else length))
    if FAMILIES[family].get("strengths"):
        _add_property(obj, "App::PropertyString", "ESKD_StrengthClass", strength)
    if family == "bolt_hex":
        _add_property(obj, "App::PropertyFloat", "ESKD_SizeAcrossFlats", float(row["bolt_s"]))
        _add_property(obj, "App::PropertyFloat", "ESKD_Height", float(row["bolt_k"]))
        _add_property(obj, "App::PropertyFloat", "ESKD_ThreadLength",
                      bolt_thread_length(diameter, length))
        _add_property(obj, "App::PropertyFloat", "ESKD_HeadChamfer",
                      _hex_chamfer_height(row["bolt_s"], row["bolt_k"]))
        _add_property(obj, "App::PropertyFloat", "ESKD_EndChamfer",
                      bolt_end_chamfer(diameter, length))
    elif is_screw(family):
        _add_property(obj, "App::PropertyFloat", "ESKD_HeadDiameter",
                      screw_head_diameter(row, family))
        _add_property(obj, "App::PropertyFloat", "ESKD_Height", screw_head_height(row, family))
        _add_property(obj, "App::PropertyFloat", "ESKD_ThreadLength",
                      screw_thread_length(family, diameter, length))
        _add_property(obj, "App::PropertyFloat", "ESKD_EndChamfer",
                      screw_end_chamfer(family, diameter, length))
        _add_property(obj, "App::PropertyBool", "ESKD_LengthIncludesHead",
                      bool(FAMILIES[family].get("length_includes_head")))
        if family == "screw_socket_head":
            _add_property(obj, "App::PropertyString", "ESKD_DriveType", "Внутренний шестигранник")
            _add_property(obj, "App::PropertyFloat", "ESKD_SocketSize", float(row["socket_s"]))
            _add_property(obj, "App::PropertyFloat", "ESKD_SocketDepth", float(row["socket_t"]))
        else:
            _add_property(obj, "App::PropertyString", "ESKD_DriveType", "Прямой шлиц")
            _add_property(obj, "App::PropertyFloat", "ESKD_SlotWidth", float(row["slot_n"]))
            depth_key = {"screw_cheese_slot": "slot_cheese_h",
                         "screw_round_slot": "slot_round_h",
                         "screw_countersunk_slot": "slot_csk_h"}[family]
            _add_property(obj, "App::PropertyFloat", "ESKD_SlotDepth", float(row[depth_key]))
        if family == "screw_round_slot":
            _add_property(obj, "App::PropertyFloat", "ESKD_HeadSphereRadius", float(row["round_r"]))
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
    else:
        _add_row_properties(obj, family, row)
    if FAMILIES[family].get("default_material"):
        _add_property(obj, "App::PropertyString", "ESKD_MaterialDesignation",
                      FAMILIES[family]["default_material"])
    if placement is not None:
        obj.Placement = placement
    doc.recompute()
    return obj


def edit_standard_part(obj, family, diameter, length=DEFAULT_LENGTH,
                       strength="8.8", washer_class="A", thread_visible=True):
    """Изменить изделие без замены Name, Placement, материала и посадочной связи."""
    doc = getattr(obj, "Document", None)
    if doc is None or not getattr(obj, "ESKD_StandardPart", False):
        raise ValueError("Выберите стандартное изделие, созданное верстаком ЕСКД.")
    reference = getattr(obj, "ESKD_AttachmentReference", None)
    if reference:
        target, subelements = reference
        if not subelements:
            raise ValueError("Посадочная ссылка не содержит FaceN или EdgeN.")
        from ESKD_Commands import standard_part_placement
        attachment = standard_part_placement.resolve_attachment(
            target, list(subelements)[0], getattr(obj, "ESKD_AttachmentPoint", None))
        standard_part_placement.validate_hole(attachment, family, diameter)

    old_family = str(getattr(obj, "ESKD_PartType", family))
    old_key = str(getattr(obj, "ESKD_LibraryKey", ""))
    key_parts = old_key.split("|") if old_key else []
    if len(key_parts) >= 2 and key_parts[0] == old_family:
        old_diameter = key_parts[1]
    else:
        old_diameter = getattr(obj, "ESKD_SizeKey", getattr(obj, "ESKD_ThreadDiameter", diameter))
    old_length_value = getattr(obj, "ESKD_Length", DEFAULT_LENGTH)
    old_length = int(round(float(getattr(old_length_value, "Value", old_length_value))))
    old_strength = str(getattr(obj, "ESKD_StrengthClass", "8.8"))
    old_washer_class = str(getattr(obj, "ESKD_AccuracyClass", "A"))
    old_thread_visible = bool(getattr(obj, "ESKD_ThreadVisible", True))

    temporary = App.newDocument("ESKDStandardPartEdit")
    try:
        replacement = create_standard_part(
            temporary, family, diameter, length, strength, washer_class,
            thread_visible=thread_visible)
        previous = create_standard_part(
            temporary, old_family, old_diameter, old_length, old_strength,
            old_washer_class, thread_visible=old_thread_visible)
        new_shape = replacement.Shape.copy()
        new_designation = replacement.Label2
        old_automatic_label = previous.Label
        new_automatic_label = replacement.Label
        new_properties = {}
        for name in replacement.PropertiesList:
            if name.startswith("ESKD_"):
                new_properties[name] = (
                    replacement.getTypeIdOfProperty(name),
                    replacement.getGroupOfProperty(name),
                    replacement.getDocumentationOfProperty(name), getattr(replacement, name))
        old_generated = {name for name in previous.PropertiesList if name.startswith("ESKD_")}
    finally:
        App.closeDocument(temporary.Name)

    attachment_properties = {name for name in obj.PropertiesList if name.startswith("ESKD_Attachment")}
    attachment_properties.add("ESKD_HoleDiameter")
    for name in sorted(old_generated - set(new_properties) - attachment_properties):
        if name in obj.PropertiesList:
            obj.removeProperty(name)
    for name, (kind, group, description, value) in new_properties.items():
        if name in obj.PropertiesList and obj.getTypeIdOfProperty(name) != kind:
            obj.removeProperty(name)
        if name not in obj.PropertiesList:
            obj.addProperty(kind, name, group, description)
        setattr(obj, name, value)
    original_placement = App.Placement(obj.Placement)
    obj.Shape = new_shape
    obj.Placement = original_placement
    obj.Label2 = new_designation
    automatic_label = (obj.Label == old_automatic_label or
                       (obj.Label.startswith(old_automatic_label + " (") and obj.Label.endswith(")")))
    if automatic_label:
        existing_labels = {str(item.Label) for item in doc.Objects if item != obj}
        unique_label = new_automatic_label
        suffix = 2
        while unique_label in existing_labels:
            unique_label = "%s (%d)" % (new_automatic_label, suffix)
            suffix += 1
        obj.Label = unique_label
    doc.recompute()
    return obj
