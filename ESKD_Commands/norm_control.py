# -*- coding: utf-8 -*-
"""Расчётное ядро нормоконтроля документов FreeCAD/TechDraw.

Проверка только читает документ. Оформление и содержимое объектов не меняются.
"""

import json
import os

import FreeCAD as App

from ESKD_Commands import enterprise_settings, eskd_spec, position_tools
from ESKD_Commands.eskd_common import FORMATS

SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
SEVERITY_NAMES = {
    "error": "Ошибка",
    "warning": "Предупреждение",
    "info": "Информация",
}
FONT_SIZES_MM = (2.5, 3.5, 5.0, 7.0, 10.0, 14.0, 20.0)


def _is(obj, type_name):
    try:
        return obj.isDerivedFrom(type_name)
    except Exception:
        return False


def _number(value, default=0.0):
    try:
        if hasattr(value, "Value"):
            return float(value.Value)
        return float(value)
    except Exception:
        return float(default)


def _font_ok(value, expected="GOSTRUS"):
    return str(expected or "GOSTRUS").strip().upper() in str(value or "").upper()


def _label(obj):
    return str(getattr(obj, "Label", getattr(obj, "Name", "")))


def _page(template):
    try:
        return template.findParentPage()
    except Exception:
        return None


class Audit(object):
    def __init__(self):
        self.issues = []
        self.checks = 0

    def check(self, condition, severity, category, code, obj, message, recommendation):
        self.checks += 1
        if condition:
            return True
        self.add(severity, category, code, obj, message, recommendation)
        return False

    def add(self, severity, category, code, obj, message, recommendation=""):
        self.issues.append({
            "severity": severity,
            "severity_name": SEVERITY_NAMES[severity],
            "category": category,
            "code": code,
            "object": str(getattr(obj, "Name", "") or ""),
            "object_label": _label(obj) if obj is not None else "",
            "message": str(message),
            "recommendation": str(recommendation),
        })


def _audit_template(audit, page, template):
    category = "Форматка"
    path = str(getattr(template, "Template", "") or "")
    if not audit.check(bool(path), "error", category, "TEMPLATE_PATH_EMPTY", template,
                       "Не задан файл SVG-форматки.",
                       "Назначьте форматку ЕСКД или штатный шаблон TechDraw."):
        return
    if audit.check(os.path.isfile(path), "error", category, "TEMPLATE_FILE_MISSING", template,
                   "Файл форматки не найден: %s" % path,
                   "Восстановите файл шаблона или назначьте форматку заново."):
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as stream:
                svg = stream.read()
            audit.check("GOSTRUS" in svg.upper(), "warning", "Шрифт", "TEMPLATE_FONT",
                        template, "В SVG-форматке не указан шрифт GOSTRUS.",
                        "Используйте актуальную форматку ЕСКД со шрифтом GOSTRUS.")
        except Exception as exc:
            audit.add("error", category, "TEMPLATE_READ_ERROR", template,
                      "Не удалось прочитать форматку: %s" % exc)

    width = _number(getattr(template, "Width", 0.0))
    height = _number(getattr(template, "Height", 0.0))
    matched = None
    for name, (base_width, base_height) in FORMATS.items():
        for landscape in (False, True):
            expected = (base_height, base_width) if landscape else (base_width, base_height)
            if abs(width - expected[0]) < 0.2 and abs(height - expected[1]) < 0.2:
                matched = (name, landscape)
                break
        if matched:
            break
    audit.check(matched is not None, "error", category, "PAGE_SIZE", template,
                "Нестандартный размер листа: %.2f × %.2f мм." % (width, height),
                "Установите формат А4–А0 по ГОСТ 2.301.")
    if matched and matched[0] == "А4":
        audit.check(not matched[1], "warning", category, "A4_LANDSCAPE", template,
                    "Для А4 используется альбомная ориентация.",
                    "Для документов ЕСКД применяйте А4 в книжной ориентации.")


def _audit_page_fields(audit, page, drawing_pages_count):
    template = getattr(page, "Template", None)
    if template is None:
        return
    texts = dict(getattr(template, "EditableTexts", {}) or {})
    is_spec = bool(getattr(page, "ESKD_Specification", False))
    audit.check("Обозначение" in texts, "error", "Форматка", "FIELD_DESIGNATION_MISSING",
                template, "В форматке отсутствует поле «Обозначение».",
                "Используйте форматку с основной надписью ЕСКД.")
    if "Обозначение" in texts:
        audit.check(bool(str(texts.get("Обозначение", "")).strip()), "warning",
                    "Форматка", "DESIGNATION_EMPTY", template,
                    "Поле «Обозначение» не заполнено.",
                    "Заполните обозначение документа двойным щелчком по форматке.")
    if is_spec:
        if "Наименование строка 2" in texts:
            audit.check(str(texts.get("Наименование строка 2", "")).strip() == "Спецификация",
                        "warning", "Спецификация", "SPEC_TITLE", template,
                        "В основной надписи не указано наименование «Спецификация».",
                        "Обновите лист спецификации командой ЕСКД.")
    elif "Наименование строка 1" in texts:
        audit.check(bool(str(texts.get("Наименование строка 1", "")).strip()), "warning",
                    "Форматка", "TITLE_EMPTY", template,
                    "Наименование документа не заполнено.",
                    "Заполните наименование в основной надписи.")
    if "Номер листа" in texts:
        try:
            number = int(str(texts.get("Номер листа", "")).strip())
            valid = number > 0
        except Exception:
            valid = False
        audit.check(valid, "warning", "Форматка", "PAGE_NUMBER_INVALID", template,
                    "Номер листа отсутствует или не является положительным целым числом.",
                    "Проставьте сквозной номер листа.")
    if not is_spec and "Листов всего" in texts:
        try:
            total = int(str(texts.get("Листов всего", "")).strip())
        except Exception:
            total = -1
        audit.check(total == drawing_pages_count, "warning", "Форматка", "PAGE_TOTAL_MISMATCH",
                    template,
                    "Поле «Листов всего» содержит %s, листов чертежа в документе: %d." %
                    (texts.get("Листов всего", ""), drawing_pages_count),
                    "Обновите общее число листов кнопкой «Заполнить штамп по модели».")


def _audit_page_sequence(audit, pages, specification=False):
    category = "Спецификация" if specification else "Форматка"
    numbers = []
    for page in pages:
        if specification:
            number = int(getattr(page, "ESKD_SpecificationIndex", 0) or 0)
        else:
            template = getattr(page, "Template", None)
            texts = dict(getattr(template, "EditableTexts", {}) or {}) if template else {}
            try:
                number = int(str(texts.get("Номер листа", "")).strip())
            except Exception:
                number = 0
        numbers.append(number)
    expected = list(range(1, len(pages) + 1))
    audit.check(numbers == expected, "warning", category,
                "SPEC_PAGE_SEQUENCE" if specification else "PAGE_SEQUENCE", None,
                "Нумерация %s не образует последовательность %s: %s." %
                ("листов спецификации" if specification else "листов", expected, numbers),
                "Обновите нумерацию; она должна быть сквозной и без повторов.")


def _audit_dimensions(audit, doc, include_visual):
    settings = enterprise_settings.load_settings()
    expected_font = settings["dimension_font"]
    expected_size = settings["dimension_size_mm"]
    expected_arrow = settings["dimension_arrow_mm"]
    expected_line = settings["dimension_line_mm"]
    dimensions = [obj for obj in doc.Objects if _is(obj, "TechDraw::DrawViewDimension")]
    for dim in dimensions:
        audit.check(dim.findParentPage() is not None, "error", "Размер", "DIM_NO_PAGE", dim,
                    "Размер не принадлежит листу TechDraw.",
                    "Поместите размер на лист или создайте его заново.")
        refs2d = list(getattr(dim, "References2D", []) or [])
        refs3d = list(getattr(dim, "References3D", []) or [])
        audit.check(bool(refs2d or refs3d), "error", "Размер", "DIM_REFERENCES_EMPTY", dim,
                    "У размера отсутствуют ссылки на исходную геометрию.",
                    "Удалите неисправный размер и постройте его по геометрии вида.")
        if not include_visual:
            continue
        view = getattr(dim, "ViewObject", None)
        if view is None:
            continue
        if hasattr(view, "Font"):
            audit.check(_font_ok(view.Font, expected_font), "warning", "Шрифт", "DIM_FONT", dim,
                        "Шрифт размера: %s; в настройках задан %s." % (view.Font, expected_font),
                        "Примените команду «Размеры по ГОСТ» или измените настройки предприятия.")
        if hasattr(view, "Fontsize"):
            size = _number(view.Fontsize)
            audit.check(abs(size - expected_size) < 0.01, "warning", "Размер", "DIM_FONT_SIZE", dim,
                        "Высота размерного текста %.2f мм вместо %.2f мм." % (size, expected_size),
                        "Примените команду «Размеры по ГОСТ» или измените настройки предприятия.")
        if hasattr(view, "Arrowsize"):
            size = _number(view.Arrowsize)
            audit.check(abs(size - expected_arrow) < 0.01, "warning", "Размер", "DIM_ARROW_SIZE", dim,
                        "Длина стрелки %.2f мм вместо %.2f мм." % (size, expected_arrow),
                        "Измените оформление размера или настройки предприятия.")
        if hasattr(view, "LineWidth"):
            width = _number(view.LineWidth)
            audit.check(abs(width - expected_line) < 0.01, "warning", "Размер", "DIM_LINE_WIDTH", dim,
                        "Толщина размерной линии %.2f мм вместо %.2f мм." % (width, expected_line),
                        "Измените оформление размера или настройки предприятия.")
        if hasattr(view, "StandardAndStyle"):
            style = view.StandardAndStyle
            style_ok = str(style).strip() in ("0", "ISO Oriented")
            audit.check(style_ok, "warning", "Размер", "DIM_STYLE", dim,
                        "Размер использует оформление, отличное от ISO Oriented.",
                        "Примените стиль ISO Oriented командой «Размеры по ГОСТ».")
    return dimensions


def _audit_annotations(audit, doc, drawing_pages, include_visual):
    settings = enterprise_settings.load_settings()
    annotations = [obj for obj in doc.Objects if _is(obj, "TechDraw::DrawViewAnnotation")]
    for anno in annotations:
        text = "\n".join(str(value) for value in getattr(anno, "Text", []) or [])
        audit.check(bool(text.strip()), "warning", "Обозначение", "ANNOTATION_EMPTY", anno,
                    "Текстовая аннотация пуста.",
                    "Заполните текст или удалите пустую аннотацию.")
        is_techreq = str(getattr(anno, "Name", "")).startswith("TechReq") or \
                     "Технические требования" in _label(anno)
        expected_font = settings["techreq_font"] if is_techreq else "GOSTRUS"
        if hasattr(anno, "Font"):
            audit.check(_font_ok(anno.Font, expected_font), "warning", "Шрифт", "ANNOTATION_FONT", anno,
                        "Шрифт аннотации: %s; ожидается %s." % (anno.Font, expected_font),
                        "Установите нужный шрифт или измените настройки предприятия.")
        if hasattr(anno, "TextSize"):
            size = _number(anno.TextSize)
            audit.check(any(abs(size - allowed) < 0.01 for allowed in FONT_SIZES_MM),
                        "warning", "Шрифт", "ANNOTATION_FONT_SIZE", anno,
                        "Высота текста %.2f мм не входит в ряд ГОСТ 2.304." % size,
                        "Выберите стандартную высоту: 2,5; 3,5; 5; 7 мм и далее по ряду.")
        if is_techreq and hasattr(anno, "TextSize"):
            size = _number(anno.TextSize)
            expected = settings["techreq_size_mm"]
            audit.check(abs(size - expected) < 0.01, "warning", "Обозначение", "TECHREQ_SIZE", anno,
                        "Высота текста ТТ %.2f мм вместо %.2f мм." % (size, expected),
                        "Создайте ТТ командой ЕСКД или измените настройки предприятия.")

    for page in drawing_pages:
        views = list(getattr(page, "Views", []) or [])
        has_geometry = any(_is(view, "TechDraw::DrawViewPart") for view in views)
        if not has_geometry:
            continue
        has_techreq = any(obj.findParentPage() == page and (
            str(getattr(obj, "Name", "")).startswith("TechReq")
            or "Технические требования" in _label(obj)) for obj in annotations)
        audit.check(has_techreq, "warning", "Обозначение", "TECHREQ_MISSING", page,
                    "На листе с геометрическими видами не найдены технические требования.",
                    "Добавьте ТТ кнопкой «Техтребования» или отметьте исключение в отчёте.")
        if not any(dim.findParentPage() == page for dim in doc.Objects
                   if _is(dim, "TechDraw::DrawViewDimension")):
            audit.add("info", "Размер", "DIMENSIONS_NOT_FOUND", page,
                      "На листе нет размеров TechDraw.",
                      "Если они требуются по назначению чертежа, добавьте размеры.")
    return annotations


def _audit_linked_symbols(audit, doc):
    count = 0
    for obj in doc.Objects:
        if not bool(getattr(obj, "ESKD_AutoPosition", False)):
            continue
        if "ESKD_LinkedView" not in getattr(obj, "PropertiesList", []):
            continue
        count += 1
        view = getattr(obj, "ESKD_LinkedView", None)
        if not audit.check(view is not None, "error", "Обозначение", "LINK_VIEW_MISSING", obj,
                           "Связанное обозначение потеряло ссылку на вид.",
                           "Создайте обозначение заново по геометрии вида."):
            continue
        subname = str(getattr(obj, "ESKD_AnchorSubelement", "") or "")
        if _is(obj, "TechDraw::DrawViewBalloon") or subname:
            audit.check(subname.startswith(("Vertex", "Edge")), "error", "Обозначение",
                        "LINK_SUBELEMENT_INVALID", obj,
                        "Некорректная ссылка на геометрию: %s." % (subname or "пусто"),
                        "Повторно привяжите обозначение к VertexN или EdgeN.")
    return count


def _audit_specification(audit, doc, specification_pages):
    source_page = next((page for page in doc.Objects
                        if _is(page, "TechDraw::DrawPage")
                        and getattr(page, "ESKD_AssemblyRoot", None) is not None), None)
    items = eskd_spec.collect_items(doc, root=eskd_spec.root_for_page(source_page))
    raw_objects = []
    for obj in doc.Objects:
        raw = str(getattr(obj, "SpecificationPositions", "") or
                  getattr(obj, "PositionsJson", "") or "")
        if raw:
            raw_objects.append((obj, raw))
            try:
                mapping = json.loads(raw)
                valid = isinstance(mapping, dict) and all(
                    isinstance(key, str) and key and isinstance(value, int) and value > 0
                    for key, value in mapping.items())
            except Exception:
                valid = False
            audit.check(valid, "error", "Спецификация", "SPEC_POSITIONS_JSON", obj,
                        "Служебное соответствие объектов и позиций повреждено.",
                        "Сформируйте спецификацию заново.")

    for item in items:
        first_obj = doc.getObject(item.get("obj_name", ""))
        label = "%s — %s" % (item.get("pos"), item.get("title"))
        audit.check(bool(str(item.get("title", "")).strip()), "error", "Спецификация",
                    "SPEC_ITEM_TITLE", first_obj, "Пустое наименование позиции %s." % label,
                    "Заполните наименование исходной детали.")
        audit.check(bool(str(item.get("designation", "")).strip()), "warning", "Спецификация",
                    "SPEC_ITEM_DESIGNATION", first_obj,
                    "Пустое обозначение позиции %s." % label,
                    "Заполните Label2 или свойство «Обозначение» исходной детали.")
        audit.check(int(item.get("qty", 0)) > 0, "error", "Спецификация", "SPEC_ITEM_QTY",
                    first_obj, "Некорректное количество позиции %s." % label,
                    "Проверьте состав сборки.")

    containers = [obj for obj in doc.Objects if getattr(obj, "TypeId", "") == "App::Part"]
    has_assembly = any(len(list(getattr(obj, "Group", []) or [])) > 1 for obj in containers)
    if has_assembly:
        audit.check(bool(raw_objects), "warning", "Спецификация", "SPEC_MISSING", None,
                    "Для сборки не найдена сформированная спецификация.",
                    "Создайте спецификацию кнопкой «Спецификация».")
    if specification_pages:
        audit.check(bool(items) or not raw_objects, "error", "Спецификация", "SPEC_EMPTY", None,
                    "Листы спецификации существуют, но исходный состав пуст.",
                    "Проверьте документ источника и обновите спецификацию.")
    for page in specification_pages:
        symbols = [view for view in getattr(page, "Views", []) or []
                   if bool(getattr(view, "ESKD_SpecificationSymbol", False))]
        audit.check(len(symbols) == 1, "error", "Спецификация", "SPEC_SYMBOL_COUNT", page,
                    "На листе спецификации найдено таблиц: %d; требуется одна." % len(symbols),
                    "Обновите спецификацию; команда удалит лишние листы и символы.")

    position_report = position_tools.audit_positions(doc)
    for message in position_report["errors"]:
        audit.add("error", "Спецификация", "POSITION_MISMATCH", None, message,
                  "Выполните «Проверить позиции» и обновите выноски.")
    for message in position_report["warnings"]:
        audit.add("warning", "Спецификация", "POSITION_DUPLICATE", None, message)
    for entry in position_report["unrepresented"]:
        audit.add("warning", "Спецификация", "POSITION_NOT_REPRESENTED", None,
                  "Позиция %d — %s не имеет выноски." % (entry["pos"], entry["title"]),
                  "Добавьте автопозицию на подходящем виде.")
    return items, position_report


def _audit_installed_font(audit):
    try:
        from PySide import QtGui
        families = QtGui.QFontDatabase().families()
    except Exception:
        return
    audit.check(any(_font_ok(family) for family in families), "warning", "Шрифт",
                "FONT_NOT_INSTALLED", None,
                "В системе не найден шрифт GOSTRUS.",
                "Установите GOSTRUS type A и перезапустите FreeCAD.")


def audit_document(doc, include_visual=None):
    """Проверить документ и вернуть JSON-совместимый отчёт без изменений объектов."""
    if doc is None:
        raise ValueError("Нет активного документа для нормоконтроля")
    if include_visual is None:
        include_visual = bool(getattr(App, "GuiUp", False))
    audit = Audit()
    pages = [obj for obj in doc.Objects if _is(obj, "TechDraw::DrawPage")]
    specification_pages = sorted(
        [page for page in pages if bool(getattr(page, "ESKD_Specification", False))],
        key=lambda page: (int(getattr(page, "ESKD_SpecificationIndex", 0) or 0), page.Name))
    drawing_pages = [page for page in pages if page not in specification_pages]
    audit.check(bool(pages), "error", "Форматка", "DOC_NO_PAGES", None,
                "В документе нет листов TechDraw.",
                "Создайте первый лист кнопкой «Новый чертёж».")

    for page in pages:
        template = getattr(page, "Template", None)
        if audit.check(template is not None, "error", "Форматка", "PAGE_TEMPLATE_MISSING", page,
                       "У листа отсутствует форматка.",
                       "Назначьте SVG-форматку ЕСКД."):
            _audit_template(audit, page, template)
        _audit_page_fields(audit, page, len(drawing_pages))
    _audit_page_sequence(audit, drawing_pages)
    if specification_pages:
        _audit_page_sequence(audit, specification_pages, specification=True)

    dimensions = _audit_dimensions(audit, doc, include_visual)
    annotations = _audit_annotations(audit, doc, drawing_pages, include_visual)
    linked_symbols = _audit_linked_symbols(audit, doc)
    items, position_report = _audit_specification(audit, doc, specification_pages)
    if include_visual:
        _audit_installed_font(audit)

    errors = sum(issue["severity"] == "error" for issue in audit.issues)
    warnings = sum(issue["severity"] == "warning" for issue in audit.issues)
    infos = sum(issue["severity"] == "info" for issue in audit.issues)
    audit.issues.sort(key=lambda issue: (
        SEVERITY_ORDER[issue["severity"]], issue["category"],
        issue["object_label"], issue["code"]))
    return {
        "version": "0.22.0",
        "document": doc.Name,
        "document_label": doc.Label,
        "ok": errors == 0,
        "status": ("Обнаружены ошибки" if errors else
                   "Есть предупреждения" if warnings else "Замечаний не найдено"),
        "summary": {
            "checks": audit.checks,
            "passed": audit.checks - errors - warnings,
            "errors": errors,
            "warnings": warnings,
            "information": infos,
            "pages": len(pages),
            "drawing_pages": len(drawing_pages),
            "specification_pages": len(specification_pages),
            "dimensions": len(dimensions),
            "annotations": len(annotations),
            "linked_symbols": linked_symbols,
            "specification_items": len(items),
            "balloons": position_report["checked_balloons"],
            "visual_checks": bool(include_visual),
        },
        "issues": audit.issues,
    }
