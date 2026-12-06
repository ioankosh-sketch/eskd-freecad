# -*- coding: utf-8 -*-
"""Загрузка автономной Markdown-документации ЕСКД без GUI-зависимостей."""

import os
import re

from ESKD_Commands.eskd_common import ADDON_DIR

DOCUMENTS = (
    ("USER_GUIDE.md", "Руководство пользователя"),
    ("INSTALL.md", "Установка и обновление"),
    ("FAQ.md", "Вопросы и решения"),
    ("RELEASE_GUIDE.md", "Подготовка и публикация релиза"),
)


def _plain_title(value):
    value = re.sub(r"[*_`]", "", value).strip()
    return re.sub(r"\s+", " ", value)


def parse_markdown(path):
    """Разобрать H1/H2/H3 в дерево, сохраняя исходный Markdown разделов."""
    with open(path, "r", encoding="utf-8") as stream:
        lines = stream.read().splitlines()
    root = {"title": _plain_title(os.path.basename(path)), "text": "",
            "children": [], "source": str(path), "level": 0}
    current_h2 = None
    current_h3 = None
    in_fence = False
    for line in lines:
        if line.lstrip().startswith(("```", "~~~")):
            target = current_h3 or current_h2 or root
            target["text"] += line + "\n"
            in_fence = not in_fence
            continue
        if not in_fence and line.startswith("# "):
            root["title"] = _plain_title(line[2:])
            continue
        if not in_fence and line.startswith("## "):
            current_h2 = {"title": _plain_title(line[3:]), "text": line + "\n",
                          "children": [], "source": str(path), "level": 2}
            root["children"].append(current_h2)
            current_h3 = None
            continue
        if not in_fence and line.startswith("### "):
            parent = current_h2 if current_h2 is not None else root
            current_h3 = {"title": _plain_title(line[4:]), "text": line + "\n",
                          "children": [], "source": str(path), "level": 3}
            parent["children"].append(current_h3)
            continue
        target = current_h3 or current_h2 or root
        target["text"] += line + "\n"
    for node in flatten(root):
        node["text"] = node["text"].strip()
    return root


def flatten(root):
    """Плоский список разделов в порядке дерева."""
    result = []

    def visit(node):
        result.append(node)
        for child in node["children"]:
            visit(child)

    visit(root)
    return result


def load_library(addon_dir=ADDON_DIR):
    """Все книги справки; отсутствие необязательного файла не мешает остальным."""
    library = []
    for filename, fallback_title in DOCUMENTS:
        path = os.path.join(addon_dir, "docs", filename)
        if not os.path.isfile(path):
            continue
        book = parse_markdown(path)
        if book["title"].startswith(os.path.splitext(filename)[0]):
            book["title"] = fallback_title
        library.append(book)
    if not library:
        raise RuntimeError("Не найдены файлы справки в папке docs аддона ESKD.")
    return library


def searchable_text(node):
    """Текст раздела и всех потомков для поиска по дереву."""
    parts = [node["title"], node["text"]]
    for child in node["children"]:
        parts.append(searchable_text(child))
    return "\n".join(parts).lower()


def display_text(node):
    """Полный текст раздела, включая вложенные инструкции."""
    parts = [node["text"]]
    for child in node["children"]:
        parts.append(display_text(child))
    return "\n\n".join(part for part in parts if part).strip()
