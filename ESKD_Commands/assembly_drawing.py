# -*- coding: utf-8 -*-
"""Ядро мастера сборочного чертежа без диалогов и сохранения документов."""

import FreeCAD as App

from ESKD_Commands import cmd_new_drawing, cmd_spec, eskd_spec, spec_auto


PROJECTION_NAMES = ("Front", "Top", "Left", "Right", "Bottom", "Rear")


def find_assemblies(doc):
    """Контейнеры App::Part, доступные как самостоятельные сборки."""
    if doc is None:
        return []
    return [obj for obj in doc.Objects
            if getattr(obj, "TypeId", "") == "App::Part"
            and list(getattr(obj, "Group", []) or [])]


def create_projection_group(doc, page, assembly, scale=0.0, views=None):
    """Создать связанную группу проекций выбранной сборки в первом угле."""
    selected = list(views or ("Front", "Top", "Left"))
    if "Front" not in selected:
        selected.insert(0, "Front")
    unknown = [name for name in selected if name not in PROJECTION_NAMES]
    if unknown:
        raise ValueError("Неизвестные проекции: %s" % ", ".join(unknown))
    selected = list(dict.fromkeys(selected))

    group = doc.addObject("TechDraw::DrawProjGroup", "AssemblyProjGroup")
    group.Label = "Проекции — %s" % assembly.Label
    page.addView(group)
    group.Source = [assembly]
    group.ProjectionType = "First angle"
    group.ScaleType = "Custom" if float(scale) > 0 else "Automatic"
    if float(scale) > 0:
        group.Scale = float(scale)

    anchor = group.addProjection("Front")
    anchor.Direction = App.Vector(0, -1, 0)
    anchor.XDirection = App.Vector(1, 0, 0)
    anchor.Label = "Главный вид"
    labels = {
        "Top": "Вид сверху",
        "Left": "Вид слева",
        "Right": "Вид справа",
        "Bottom": "Вид снизу",
        "Rear": "Вид сзади",
    }
    for name in selected:
        if name == "Front":
            continue
        item = group.addProjection(name)
        item.Label = labels[name]
    group.AutoDistribute = True
    template = getattr(page, "Template", None)
    group.X = float(getattr(template, "Width", 420.0)) * 0.5
    group.Y = float(getattr(template, "Height", 297.0)) * 0.58
    doc.recompute()
    return group


def create_assembly_drawing(doc, assembly, fmt="А3", orientation="Альбомная",
                            scale=0.0, views=None, spec_mode="sheet",
                            auto_update=True):
    """Создать лист, проекции и спецификацию для конкретной сборки."""
    if doc is None or assembly is None or assembly.Document != doc:
        raise ValueError("Выберите сборку из активного документа")
    if getattr(assembly, "TypeId", "") != "App::Part":
        raise ValueError("Сборка должна быть контейнером App::Part")
    if assembly not in find_assemblies(doc):
        raise ValueError("В выбранном контейнере App::Part нет компонентов")
    items = eskd_spec.collect_items(doc, root=assembly)
    if not items:
        raise ValueError(
            "В сборке нет готовых деталей для спецификации. "
            "Добавьте тела или стандартные изделия непосредственно в App::Part.")

    page = cmd_new_drawing.create_first_page(doc, fmt, orientation)
    page.Label = "Сборочный чертёж — %s" % assembly.Label
    fields = dict(page.Template.EditableTexts)
    values = {
        "Наименование строка 1": str(assembly.Label),
        "Обозначение": eskd_spec._designation(assembly),
    }
    if float(scale) > 0:
        value = float(scale)
        values["Масштаб"] = ("%g:1" % value) if value >= 1 else ("1:%g" % (1.0 / value))
    fields.update({key: value for key, value in values.items() if key in fields})
    page.Template.EditableTexts = fields

    group = create_projection_group(doc, page, assembly, scale=scale, views=views)
    target_doc, target_page, spec, height = cmd_spec.create_specification(
        doc, page, items, spec_mode, source_root=assembly)
    spec_auto.set_auto_update(page, bool(auto_update))
    doc.recompute()
    if target_doc != doc:
        target_doc.recompute()
    App.Console.PrintMessage(
        "ЕСКД: сборочный чертёж создан; проекций: %d, позиций: %d.\n"
        % (len(group.Views), len(items)))
    return {
        "page": page,
        "group": group,
        "items": items,
        "spec_document": target_doc,
        "spec_page": target_page,
        "spec": spec,
        "spec_height": height,
        "mode": spec_mode,
    }
