# -*- coding: utf-8 -*-
"""Состав сборки и генерация спецификации по ГОСТ 2.106-96.

Спецификация рисуется как SVG-таблица (ширина 185 мм) и вставляется
на лист как символ TechDraw над основной надписью.

Откуда берутся данные (best-effort, как в Компасе «по умолчанию»):
  * состав — из контейнера App::Part («Создать стандартную деталь-контейнер»);
    если контейнера нет — все твёрдотельные объекты документа = «Детали»;
  * наименование — из метки объекта (Label);
  * обозначение — из свойства Label2, либо пользовательского свойства
    «Обозначение»/«Designation», если оно есть;
  * раздел («Сборочные единицы», «Стандартные изделия» и т.д.) —
    вложенный App::Part = сборочная единица; можно задать вручную,
    добавив объекту строковое свойство «ESKD_Раздел»;
  * количество — число одинаковых меток в составе.
"""

import json

# Разделы спецификации в порядке ГОСТ 2.106-96
SECTIONS = ["Документация", "Сборочные единицы", "Детали",
            "Стандартные изделия", "Прочие изделия", "Материалы"]

# Колонки таблицы: (заголовок, ширина мм) — сумма 185
COLUMNS = [("Формат", 15), ("Зона", 10), ("Поз.", 15), ("Обозначение", 65),
           ("Наименование", 55), ("Кол.", 10), ("Примечание", 15)]
ROW_H = 8.0
HEADER_H = 8.0

SPEC_LABEL = "Спецификация"


def _type_id(obj):
    return getattr(obj, "TypeId", "") or ""


def _has_solid(obj):
    """Есть ли у объекта непустая твёрдая геометрия."""
    shape = getattr(obj, "Shape", None)
    if shape is None:
        return False
    try:
        return bool(getattr(shape, "Solids", [])) and float(shape.Volume) > 0.0
    except Exception:
        return False


def _physical_products(doc):
    """Итоговые изделия без промежуточных операций и исходных тел.

    PartDesign::Body учитывается один раз, а его Pad/Pocket/Chamfer и другие
    признаки пропускаются. Для Part-операций исходный объект пропускается,
    если его геометрия использована другой твёрдотельной операцией.
    Видимость намеренно не проверяется: скрытая деталь остаётся в сборке.
    """
    solids = [obj for obj in doc.Objects
              if _has_solid(obj) and _type_id(obj) != "App::Part"]
    solid_set = set(solids)
    products = []
    for obj in solids:
        type_id = _type_id(obj)
        if type_id.startswith("PartDesign::") and type_id != "PartDesign::Body":
            continue
        try:
            # Пропускать исходную геометрию только для настоящих Part-операций.
            # Обычный Part::Feature может быть изделием с привязкой ЕСКД:
            # его ссылка на плиту не делает плиту промежуточной операцией.
            if any(parent in solid_set
                   and _type_id(parent).startswith("Part::")
                   and _type_id(parent) not in ("Part::Feature", "Part::FeaturePython")
                   for parent in (getattr(obj, "InList", []) or [])):
                continue
        except Exception:
            pass
        products.append(obj)
    return products


def _designation(obj):
    """Обозначение изделия: Label2 или пользовательское свойство."""
    for attr in ("Label2",):
        val = getattr(obj, attr, "")
        if val:
            return str(val)
    for attr in ("Обозначение", "Designation"):
        val = getattr(obj, attr, "")
        if val:
            return str(val)
    return ""


def _specification_name(obj):
    """Имя для спецификации; обычные детали сохраняют прежнее поведение."""
    custom = getattr(obj, "ESKD_SpecificationName", "")
    return str(custom) if custom else str(getattr(obj, "Label", ""))


def _section(obj, nested=False):
    custom = getattr(obj, "ESKD_Раздел", None) or getattr(obj, "ESKD_Section", None)
    if custom:
        return str(custom)
    if nested:
        return "Сборочные единицы"
    return "Детали"


def root_for_page(page):
    """Сборка, закреплённая за листом; старые листы используют прежний выбор."""
    root = getattr(page, "ESKD_AssemblyRoot", None) if page is not None else None
    return root if _type_id(root) == "App::Part" else None


def collect_items(doc, root=None):
    """Состав спецификации для выбранной или первой сборки документа."""
    containers = [o for o in doc.Objects if _type_id(o) == "App::Part"]
    raw = []  # (объект, раздел)
    products = set(_physical_products(doc))
    if root is not None and _type_id(root) == "App::Part":
        containers = [root]
    if containers:
        root = containers[0]
        children = getattr(root, "Group", None) or getattr(root, "OutList", []) or []
        for obj in children:
            if _type_id(obj) == "App::Part":
                raw.append((obj, "Сборочные единицы"))
            elif obj in products:
                raw.append((obj, _section(obj)))
    else:
        for obj in products:
            raw.append((obj, _section(obj)))

    # Группировка одинаковых изделий: ключ — обозначение+наименование
    grouped = {}
    for obj, section in raw:
        key = (_designation(obj), _specification_name(obj), section)
        entry = grouped.setdefault(key, {
            "obj_name": getattr(obj, "Name", ""),
            "obj_names": [],
            "designation": key[0],
            "title": key[1],
            "section": section,
            "qty": 0,
        })
        entry["obj_names"].append(getattr(obj, "Name", ""))
        entry["qty"] += 1

    # Сортировка: разделы по ГОСТ, внутри — по наименованию
    items = sorted(
        grouped.values(),
        key=lambda e: (SECTIONS.index(e["section"]) if e["section"] in SECTIONS else 99,
                       e["title"]))
    for i, entry in enumerate(items, start=1):
        entry["pos"] = i
    return items


def positions_json(items):
    """Соответствие имени каждого экземпляра изделия -> номер позиции."""
    result = {}
    for entry in items:
        for name in entry.get("obj_names", [entry["obj_name"]]):
            if name:
                result[name] = entry["pos"]
    return json.dumps(result, ensure_ascii=False)


def table_rows(items):
    """Строки таблицы, включая заголовки разделов."""
    rows = []
    last_section = None
    for entry in items:
        if entry["section"] != last_section:
            rows.append({"kind": "section", "title": entry["section"]})
            last_section = entry["section"]
        rows.append({"kind": "item", **entry})
    return rows


# Вместимость при рамке до y=292 мм и нижнем поле 5 мм:
# первый лист — штамп 40 мм, 29 строк по 8 мм + заголовок граф;
# последующий — штамп 15 мм, 31 строка по 8 мм + заголовок граф.
FIRST_PAGE_ROWS = 29
NEXT_PAGE_ROWS = 31


def paginate_spec_rows(items):
    """Разбить строки на листы без висячего заголовка раздела.

    Если раздел продолжается на следующем листе, его заголовок повторяется.
    Позиции и порядок исходных элементов не изменяются.
    """
    rows = table_rows(items)
    if not rows:
        return [[]]
    pages = []
    current = []
    capacity = FIRST_PAGE_ROWS
    index = 0
    while index < len(rows):
        row = rows[index]
        if len(current) >= capacity:
            pages.append(current)
            current = []
            capacity = NEXT_PAGE_ROWS
            continue
        if not current and row["kind"] == "item":
            current.append({"kind": "section", "title": row["section"]})
        if (row["kind"] == "section" and index + 1 < len(rows)
                and len(current) + 2 > capacity):
            pages.append(current)
            current = []
            capacity = NEXT_PAGE_ROWS
            continue
        current.append(row)
        index += 1
    if current:
        pages.append(current)
    return pages


def spec_svg(items, rows=None):
    """SVG-таблица: элементы сверху, заголовок граф снизу над штампом."""
    if rows is None:
        rows = table_rows(items)

    height = HEADER_H + ROW_H * max(len(rows), 1)
    header_y = height - HEADER_H
    xs = [0]
    for _title, wdt in COLUMNS:
        xs.append(xs[-1] + wdt)

    parts = ['<?xml version="1.0" encoding="UTF-8" standalone="no"?>',
             '<svg xmlns="http://www.w3.org/2000/svg" version="1.1"',
             '    width="185mm" height="%.1fmm" viewBox="0 0 185 %.1f">' % (height, height)]
    # Контур, вертикальные графы и верхняя линия заголовка.
    parts.append('<g style="fill:none;stroke:#000000;stroke-width:0.6">')
    parts.append('<rect width="185" height="%.1f" x="0" y="0" />' % height)
    for x in xs[1:-1]:
        parts.append('<path d="m %.1f,0 v %.1f" />' % (x, height))
    parts.append('<path d="m 0,%g h 185" />' % header_y)
    parts.append('</g>')
    parts.append('<g style="fill:none;stroke:#000000;stroke-width:0.3">')
    for i in range(1, len(rows)):
        parts.append('<path d="m 0,%g h 185" />' % (ROW_H * i))
    parts.append('</g>')

    def text(x, y, size, anchor, value, italic=True):
        style = ("font-style:%s;font-size:%spx;text-anchor:%s;fill:#000000;"
                 "font-family:'GOSTRUS'" % ("italic" if italic else "normal", size, anchor))
        return '<text x="%s" y="%s" style="%s">%s</text>' % (x, y, style, value)

    # Заголовок колонок по ГОСТ 2.106-96 находится в нижней строке.
    y = height - 2.2
    for (title, wdt), x0, x1 in zip(COLUMNS, xs[:-1], xs[1:]):
        size = min(3.5, (wdt - 2.0) / (len(title) * 0.62))
        size = max(size, 2.4)
        parts.append(text((x0 + x1) / 2.0, y, round(size, 2), "middle", title))

    # Разделы и элементы заполняются сверху вниз над заголовком граф.
    from xml.sax.saxutils import escape
    for i, row in enumerate(rows):
        ybase = ROW_H * i + ROW_H - 2.2
        if row["kind"] == "section":
            parts.append(text(xs[4] + 2, ybase, 4.5, "start", escape(row["title"])))
        else:
            parts.append(text((xs[2] + xs[3]) / 2.0, ybase, 4.5, "middle",
                              str(row["pos"])))
            parts.append(text(xs[3] + 2, ybase, 4.5, "start",
                              escape(row["designation"])))
            parts.append(text(xs[4] + 2, ybase, 4.5, "start",
                              escape(row["title"])))
            parts.append(text((xs[5] + xs[6]) / 2.0, ybase, 4.5, "middle",
                              str(row["qty"])))
    parts.append("</svg>")
    return "\n".join(parts), height
