# -*- coding: utf-8 -*-
"""Массивы независимых копий стандартных изделий ЕСКД."""

import FreeCAD as App

MAX_COPIES = 500


def _validate(master, total):
    doc = getattr(master, "Document", None)
    if doc is None or not getattr(master, "ESKD_StandardPart", False):
        raise ValueError("Выберите стандартное изделие, созданное верстаком ЕСКД.")
    if total < 1 or total > MAX_COPIES:
        raise ValueError("Общее число элементов должно быть от 1 до %d." % MAX_COPIES)
    return doc


def _container(master):
    for obj in master.Document.Objects:
        if obj.TypeId == "App::Part" and master in list(obj.Group):
            return obj
    return None


def _copy_at(master, placement, index):
    """Скопировать изделие без посадочной ссылки, чтобы копии не наложились."""
    doc = master.Document
    copied = doc.copyObject(master, False)
    for name in list(copied.PropertiesList):
        if name.startswith("ESKD_Attachment") or name == "ESKD_HoleDiameter":
            copied.removeProperty(name)
    if "ESKD_ArraySource" not in copied.PropertiesList:
        copied.addProperty("App::PropertyString", "ESKD_ArraySource",
                           "Массив ЕСКД", "Имя исходного изделия")
    if "ESKD_ArrayIndex" not in copied.PropertiesList:
        copied.addProperty("App::PropertyInteger", "ESKD_ArrayIndex",
                           "Массив ЕСКД", "Номер элемента массива")
    copied.ESKD_ArraySource = master.Name
    copied.ESKD_ArrayIndex = int(index)
    copied.Placement = placement
    container = _container(master)
    if container is not None and copied not in list(container.Group):
        container.addObject(copied)
    return copied


def create_linear_array(master, count_x=2, count_y=1, spacing_x=30.0, spacing_y=30.0):
    """Создать прямоугольный массив; исходный объект остаётся элементом (0, 0)."""
    count_x, count_y = int(count_x), int(count_y)
    if count_x < 1 or count_y < 1:
        raise ValueError("Число элементов по X и Y должно быть не меньше 1.")
    doc = _validate(master, count_x * count_y)
    spacing_x, spacing_y = float(spacing_x), float(spacing_y)
    if abs(spacing_x) < 1.0e-9 and abs(spacing_y) < 1.0e-9 and count_x * count_y > 1:
        raise ValueError("Задайте ненулевой шаг хотя бы по одной оси.")
    base = App.Placement(master.Placement)
    copies = []
    try:
        index = 2
        for row in range(count_y):
            for column in range(count_x):
                if row == 0 and column == 0:
                    continue
                placement = App.Placement(base)
                offset = base.Rotation.multVec(App.Vector(
                    column * spacing_x, row * spacing_y, 0.0))
                placement.Base = base.Base + offset
                copies.append(_copy_at(master, placement, index))
                index += 1
        doc.recompute()
    except Exception:
        for obj in reversed(copies):
            if obj.Name in [item.Name for item in doc.Objects]:
                doc.removeObject(obj.Name)
        doc.recompute()
        raise
    return copies


def create_circular_array(master, count=4, angle=360.0, center=None):
    """Создать круговой массив вокруг оси Z в координатах сборки."""
    count = int(count)
    doc = _validate(master, count)
    angle = float(angle)
    if abs(angle) < 1.0e-9 and count > 1:
        raise ValueError("Для кругового массива задайте ненулевой угол.")
    if center is None:
        center = App.Vector()
    elif not isinstance(center, App.Vector):
        center = App.Vector(*center)
    base = App.Placement(master.Placement)
    step = angle / count if abs(abs(angle) - 360.0) < 1.0e-7 else angle / max(1, count - 1)
    copies = []
    try:
        for index in range(1, count):
            rotation = App.Rotation(App.Vector(0, 0, 1), step * index)
            placement = App.Placement(base)
            placement.Base = center + rotation.multVec(base.Base - center)
            placement.Rotation = rotation.multiply(base.Rotation)
            copies.append(_copy_at(master, placement, index + 1))
        doc.recompute()
    except Exception:
        for obj in reversed(copies):
            if obj.Name in [item.Name for item in doc.Objects]:
                doc.removeObject(obj.Name)
        doc.recompute()
        raise
    return copies
