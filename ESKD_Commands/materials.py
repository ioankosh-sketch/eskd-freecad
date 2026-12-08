# -*- coding: utf-8 -*-
"""ГОСТ-справочник материалов и интеграция со ShapeMaterial FreeCAD 1.x."""

import json
import math
import os
import uuid

import FreeCAD as App

from ESKD_Commands.eskd_common import RESOURCES

BUILTIN_FILE = os.path.join(RESOURCES, "data", "materials.json")
CUSTOM_FILENAME = "materials.json"


def custom_file():
    """Пользовательские материалы вне каталога аддона, переживают обновления."""
    return os.path.join(App.getUserAppDataDir(), "ESKD", CUSTOM_FILENAME)


def stamp_text(record):
    name = str(record.get("name", "") or "").strip()
    standard = str(record.get("standard", "") or "").strip()
    return (name + " " + standard).strip()


def validate_material(record, builtin=False):
    if not isinstance(record, dict):
        raise ValueError("Материал должен быть объектом JSON")
    result = {}
    for key in ("id", "name", "mark", "category", "standard", "source", "density_source"):
        result[key] = str(record.get(key, "") or "").strip()
    for key in ("name", "mark", "category"):
        if not result[key]:
            raise ValueError("Заполните наименование, марку и категорию материала")
    if builtin and not result["standard"]:
        raise ValueError("Для встроенного материала не указан ГОСТ")
    try:
        density = float(record.get("density"))
    except (TypeError, ValueError):
        raise ValueError("Плотность должна быть числом в кг/м³")
    if not math.isfinite(density) or not 1.0 <= density <= 25000.0:
        raise ValueError("Плотность должна быть в диапазоне 1…25000 кг/м³")
    result["density"] = density
    result["custom"] = bool(record.get("custom", False))
    return result


def builtin_materials():
    with open(BUILTIN_FILE, "r", encoding="utf-8-sig") as stream:
        data = json.load(stream)
    records = [validate_material(row, builtin=True) for row in data.get("materials", [])]
    ids = [row["id"] for row in records]
    if not records or len(set(ids)) != len(ids):
        raise ValueError("Пустой справочник или повторяющиеся идентификаторы")
    return records


def custom_materials():
    path = custom_file()
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8-sig") as stream:
            data = json.load(stream)
        rows = data if isinstance(data, list) else data.get("materials", [])
        result = []
        for row in rows:
            try:
                row = dict(row)
                row["custom"] = True
                result.append(validate_material(row))
            except (TypeError, ValueError):
                continue
        return result
    except (OSError, TypeError, ValueError):
        return []


def all_materials():
    return builtin_materials() + custom_materials()


def get_material(material_id):
    wanted = str(material_id or "")
    for record in all_materials():
        if record["id"] == wanted:
            return record
    raise KeyError("Материал не найден: %s" % wanted)


def save_custom_material(values):
    record = validate_material(values)
    record["id"] = "custom_" + uuid.uuid4().hex
    record["custom"] = True
    records = custom_materials()
    records.append(record)
    path = custom_file()
    directory = os.path.dirname(path)
    if not os.path.isdir(directory):
        os.makedirs(directory)
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as stream:
        json.dump({"schema": 1, "materials": records}, stream,
                  ensure_ascii=False, indent=2)
    os.replace(temporary, path)
    return record


def delete_custom_material(material_id):
    records = custom_materials()
    remaining = [row for row in records if row["id"] != material_id]
    if len(remaining) == len(records):
        return False
    path = custom_file()
    with open(path, "w", encoding="utf-8") as stream:
        json.dump({"schema": 1, "materials": remaining}, stream,
                  ensure_ascii=False, indent=2)
    return True


def material_target(obj):
    """Назначать всему Body, если выбрана его внутренняя операция."""
    if obj is None:
        return None
    body = getattr(obj, "_Body", None)
    if body is not None and "ShapeMaterial" in getattr(body, "PropertiesList", []):
        return body
    if getattr(obj, "TypeId", "").startswith("PartDesign::") and getattr(obj, "TypeId", "") != "PartDesign::Body":
        try:
            parent = obj.getParentGeoFeatureGroup()
            if parent is not None and parent.TypeId == "PartDesign::Body":
                return parent
        except Exception:
            pass
    if "ShapeMaterial" in getattr(obj, "PropertiesList", []):
        return obj
    try:
        parent = obj.getParentGeoFeatureGroup()
        if parent is not None and parent.TypeId == "PartDesign::Body":
            return parent
    except Exception:
        pass
    return None


def assign_material(obj, record):
    """Создать штатный Material FreeCAD и назначить его итоговому изделию."""
    target = material_target(obj)
    if target is None:
        raise ValueError("Выбранный объект не поддерживает материал ShapeMaterial")
    record = validate_material(record)
    try:
        import Materials
        material = Materials.Material()
        material.Name = stamp_text(record)
        material.Description = "%s; плотность %.12g кг/м³; %s" % (
            record["mark"], record["density"], record["standard"] or "пользовательский материал")
        material.URL = record["density_source"] or record["source"]
        material.addPhysicalModel(Materials.UUIDs().Density)
        material.setPhysicalValue("Density", "%.12g kg/m^3" % record["density"])
        target.ShapeMaterial = material
    except ImportError:
        # Совместимость с более старыми сборками: чтение имени уже поддержано.
        target.ShapeMaterial = stamp_text(record)
    for prop, value in (
            ("ESKD_Material", stamp_text(record)),
            ("ESKD_MaterialStandard", record["standard"]),
            ("ESKD_MaterialSource", record["source"] or record["density_source"])):
        if prop not in target.PropertiesList:
            target.addProperty("App::PropertyString", prop, "ESKD")
        setattr(target, prop, value)
    if "ESKD_MaterialDensity" not in target.PropertiesList:
        target.addProperty("App::PropertyFloat", "ESKD_MaterialDensity", "ESKD")
    target.ESKD_MaterialDensity = record["density"]
    target.Document.recompute()
    return target
