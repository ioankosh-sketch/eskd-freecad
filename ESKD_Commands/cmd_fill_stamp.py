# -*- coding: utf-8 -*-
"""Команда «Заполнить штамп по модели».

Поддерживает старые карточки материалов и систему Materials FreeCAD 1.x.
Материал ищется у твёрдого объекта, его тела PartDesign, контейнера и связи.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from ESKD_Commands import enterprise_settings
from ESKD_Commands.eskd_common import ICONS, find_page


def _density_in_kg_m3(value):
    """Преобразовать Quantity или строку плотности в кг/м³."""
    if value is None:
        return None
    try:
        quantity = value if hasattr(value, "getValueAs") else App.Units.Quantity(str(value))
        converted = quantity.getValueAs("kg/m^3")
        result = float(converted.Value) if hasattr(converted, "Value") else float(converted)
        return result if result > 0 else None
    except Exception:
        # Старые карточки иногда содержат просто число в кг/м³.
        try:
            result = float(str(value).split()[0].replace(",", "."))
            return result if result > 0 else None
        except Exception:
            return None


def _try_material_name(mat):
    if mat is None:
        return ""
    if isinstance(mat, str):
        return mat.strip()
    try:
        if hasattr(mat, "get"):
            value = mat.get("CardName") or mat.get("Name") or ""
            if value and str(value).lower() != "default":
                return str(value)
    except Exception:
        pass
    for attr in ("CardName", "Name", "Label"):
        try:
            value = getattr(mat, attr, None)
            if value and str(value).lower() != "default":
                return str(value)
        except Exception:
            continue
    return ""


def _try_density(mat):
    """Плотность материала в кг/м³ или None."""
    if mat is None or not _try_material_name(mat):
        return None
    try:
        if hasattr(mat, "get"):
            value = mat.get("Density")
            if value:
                return _density_in_kg_m3(value)
    except Exception:
        pass

    # FreeCAD 1.x: единица библиотеки обычно kg/mm^3, поэтому обязательно
    # выполняем преобразование, а не просто читаем числовое Value.
    try:
        if mat.hasPhysicalProperty("Density"):
            value = mat.getPhysicalValue("Density")
            density = _density_in_kg_m3(value)
            if density is not None:
                return density
    except Exception:
        pass

    for attr in ("Density", "density"):
        try:
            density = _density_in_kg_m3(getattr(mat, attr, None))
            if density is not None:
                return density
        except Exception:
            continue
    return None


def _materials_for_object(obj):
    """Материалы объекта и его родителей, включая App::Link и PartDesign Body."""
    result = []
    queue = [obj]
    seen = set()
    while queue:
        current = queue.pop(0)
        if current is None:
            continue
        marker = getattr(current, "Name", id(current))
        if marker in seen:
            continue
        seen.add(marker)
        for attr in ("ShapeMaterial", "Material"):
            try:
                mat = getattr(current, attr, None)
                if mat is not None:
                    result.append(mat)
            except Exception:
                continue
        try:
            linked = getattr(current, "LinkedObject", None)
            if linked is not None:
                queue.append(linked)
        except Exception:
            pass
        try:
            queue.extend(getattr(current, "InList", []) or [])
        except Exception:
            pass
    return result


def _shape_objects(doc):
    """Верхние твёрдые объекты без двойного учёта Tip/исходных тел операций."""
    objects = []
    for obj in doc.Objects:
        shape = getattr(obj, "Shape", None)
        if shape is None:
            continue
        try:
            if float(shape.Volume) > 0:
                objects.append(obj)
        except Exception:
            continue

    # Дополнительно учитываем источники видов, в том числе внешние ссылки.
    for page in [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawPage")]:
        for view in getattr(page, "Views", []):
            for attr in ("Source", "XSource"):
                try:
                    sources = getattr(view, attr, []) or []
                    if not isinstance(sources, (list, tuple)):
                        sources = [sources]
                    for source in sources:
                        shape = getattr(source, "Shape", None)
                        if shape is not None and float(shape.Volume) > 0 and source not in objects:
                            objects.append(source)
                except Exception:
                    continue

    shape_set = set(objects)
    roots = []
    for obj in objects:
        try:
            if any(parent in shape_set for parent in getattr(obj, "InList", [])):
                continue
        except Exception:
            pass
        roots.append(obj)
    return roots or objects


def model_stats(doc):
    """Вернуть (масса_кг или None, наименование материала)."""
    material_name = ""
    for obj in doc.Objects:
        for mat in _materials_for_object(obj):
            material_name = _try_material_name(mat)
            if material_name:
                break
        if material_name:
            break

    shapes = _shape_objects(doc)
    if not shapes:
        return None, material_name

    mass_kg = 0.0
    for obj in shapes:
        try:
            volume_mm3 = float(obj.Shape.Volume)
        except Exception:
            return None, material_name
        materials = _materials_for_object(obj)
        density = next((d for d in (_try_density(m) for m in materials) if d is not None), None)
        if density is None:
            return None, material_name
        if not material_name:
            material_name = next((n for n in (_try_material_name(m) for m in materials) if n), "")
        mass_kg += volume_mm3 * density / 1.0e9
    return mass_kg, material_name


def format_scale(scale):
    """Масштаб в записи по ГОСТ 2.302: '1:1', '2:1', '1:2'."""
    if scale <= 0:
        return "1:1"
    if scale >= 1:
        return "%d:1" % round(scale)
    return "1:%d" % round(1.0 / scale)


class FillStampCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_fill_stamp.svg"),
            "MenuText": "Заполнить штамп по модели",
            "ToolTip": ("Подтянуть в основную надпись масштаб первого вида, "
                        "массу и материал из 3D-модели, количество листов"),
        }

    def IsActive(self):
        doc = App.ActiveDocument
        if doc is None:
            return False
        return any(o.isDerivedFrom("TechDraw::DrawPage") for o in doc.Objects)

    def Activated(self):
        doc = App.ActiveDocument
        page = find_page(doc)
        if page is None:
            return
        template = getattr(page, "Template", None)
        if template is None or not hasattr(template, "EditableTexts"):
            return

        existing = dict(template.EditableTexts)
        texts = dict(existing)

        source_obj = None
        for view in getattr(page, "Views", []):
            try:
                if view.isDerivedFrom("TechDraw::DrawViewPart") or view.isDerivedFrom("TechDraw::DrawProjGroup"):
                    texts["Масштаб"] = format_scale(float(view.Scale))
                    for attr in ("Source", "XSource"):
                        sources = getattr(view, attr, []) or []
                        if not isinstance(sources, (list, tuple)):
                            sources = [sources]
                        if sources:
                            source_obj = sources[0]
                            break
                    break
            except Exception:
                continue

        if source_obj is not None:
            if not str(texts.get("Наименование строка 1", "")).strip():
                texts["Наименование строка 1"] = str(getattr(source_obj, "Label", ""))
            if not str(texts.get("Обозначение", "")).strip():
                designation = str(getattr(source_obj, "Label2", "") or "").strip()
                if not designation:
                    for prop in ("Обозначение", "Designation"):
                        if prop in getattr(source_obj, "PropertiesList", []):
                            designation = str(getattr(source_obj, prop, "") or "").strip()
                            if designation:
                                break
                texts["Обозначение"] = designation

        mass_kg, material = model_stats(doc)
        if mass_kg is not None:
            mass = ("%.3f" % mass_kg).rstrip("0").rstrip(".")
            texts["Масса"] = mass.replace(".", ",")
        if material:
            texts["Материал строка 1"] = material

        pages = [o for o in doc.Objects
                 if o.isDerivedFrom("TechDraw::DrawPage")
                 and not getattr(o, "ESKD_Specification", False)]
        texts["Листов всего"] = str(len(pages))
        texts = {k: v for k, v in texts.items() if k in existing}
        texts = enterprise_settings.apply_enterprise_to_texts(texts, doc=doc)
        template.EditableTexts = texts
        doc.recompute()

        if not material:
            QtWidgets.QMessageBox.information(
                Gui.getMainWindow(), "ЕСКД",
                "Штамп обновлён, но материал в модели не найден.\n\n"
                "Назначьте материал телу или детали (свойство ShapeMaterial), "
                "затем повторите команду. Для расчёта массы в карточке "
                "материала должна быть задана плотность.")
        elif mass_kg is None:
            QtWidgets.QMessageBox.information(
                Gui.getMainWindow(), "ЕСКД",
                "Материал подставлен: %s.\n"
                "Масса не рассчитана: в карточке материала нет плотности "
                "или она задана не для всех твёрдых объектов." % material)
