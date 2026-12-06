# -*- coding: utf-8 -*-
"""Выбор листов и экспорт DXF без автоматического сохранения документа."""

import os
import re

import TechDraw


def drawing_pages(doc):
    """Все листы TechDraw документа в порядке дерева объектов."""
    if doc is None:
        return []
    return [obj for obj in doc.Objects if obj.isDerivedFrom("TechDraw::DrawPage")]


def page_for_selection(doc, selected_objects):
    """Найти лист по выделенной странице, форматке или виду."""
    pages = drawing_pages(doc)
    for selected in selected_objects or []:
        if selected.isDerivedFrom("TechDraw::DrawPage") and selected in pages:
            return selected
        for page in pages:
            if selected == getattr(page, "Template", None) or selected in list(page.Views):
                return page
    return None


def safe_file_stem(value):
    """Безопасная часть имени файла без служебных символов ОС."""
    text = re.sub(r"[<>:\"/\\|?*\x00-\x1f]", "_", str(value or "")).strip(" .")
    text = re.sub(r"\s+", " ", text)
    return (text or "Лист")[:120].rstrip(" .") or "Лист"


def suggested_filename(page, extension):
    """Имя по документу и листу; каталог всегда выбирает пользователь."""
    suffix = extension.lower().lstrip(".")
    if suffix not in ("pdf", "dxf"):
        raise ValueError("Поддерживаются только PDF и DXF.")
    return "%s_%s.%s" % (
        safe_file_stem(page.Document.Label), safe_file_stem(page.Label), suffix)


def ensure_extension(filename, extension):
    suffix = extension.lower().lstrip(".")
    if suffix not in ("pdf", "dxf"):
        raise ValueError("Поддерживаются только PDF и DXF.")
    path = os.fspath(filename).strip()
    if not path:
        raise ValueError("Имя файла не задано.")
    if not path.lower().endswith("." + suffix):
        path += "." + suffix
    return path


def export_dxf(page, filename):
    """Экспортировать один лист штатным средством TechDraw и проверить файл."""
    if page is None or not page.isDerivedFrom("TechDraw::DrawPage"):
        raise ValueError("Выберите лист TechDraw для экспорта DXF.")
    path = ensure_extension(filename, "dxf")
    page.Document.recompute()
    TechDraw.writeDXFPage(page, path)
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise RuntimeError("FreeCAD не создал файл DXF.")
    return path
