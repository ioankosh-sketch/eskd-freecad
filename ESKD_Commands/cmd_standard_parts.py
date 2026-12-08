# -*- coding: utf-8 -*-
"""Единый каталог стандартных изделий с таблицей типоразмеров и предпросмотром."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from ESKD_Commands import standard_part_placement, standard_parts
from ESKD_Commands.eskd_common import ICONS
from ESKD_Commands.standard_part_preview import PartPreviewWidget

_ACTIVE_DIALOGS = []


class StandardPartDialog(QtWidgets.QDialog):
    """Немодальный каталог: дерево, исполнения, параметры и повторная вставка."""

    def __init__(self, parent=None, edit_object=None):
        super(StandardPartDialog, self).__init__(parent)
        self.edit_object = edit_object
        self.created_object = None
        self.created_objects = []
        self.attachment = None
        self.attachment_object = None
        self.attachment_subelement = ""
        self._shape_cache = {}
        self._diameter = "10"
        self._updating = False
        self.setWindowTitle("Изменение стандартного изделия ЕСКД" if edit_object is not None
                            else "Библиотека стандартных изделий ЕСКД — каталог")
        self.resize(1320, 780)

        main_layout = QtWidgets.QVBoxLayout(self)
        splitter = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        main_layout.addWidget(splitter, 1)
        tree_panel = QtWidgets.QWidget()
        tree_layout = QtWidgets.QVBoxLayout(tree_panel)
        tree_layout.setContentsMargins(0, 0, 0, 0)
        tree_layout.addWidget(QtWidgets.QLabel("<b>Разделы каталога</b>"))
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Поиск: винт, шпонка, ГОСТ, кольцо…")
        self.search.setClearButtonEnabled(True)
        tree_layout.addWidget(self.search)
        self.catalog_tree = QtWidgets.QTreeWidget()
        self.catalog_tree.setHeaderLabels(["Изделие", "Стандарт"])
        self.catalog_tree.setColumnWidth(0, 205)
        self.catalog_tree.setRootIsDecorated(True)
        tree_layout.addWidget(self.catalog_tree, 1)
        splitter.addWidget(tree_panel)
        self._build_tree()

        table_panel = QtWidgets.QWidget()
        table_layout = QtWidgets.QVBoxLayout(table_panel)
        table_layout.setContentsMargins(0, 0, 0, 0)
        self.family_title = QtWidgets.QLabel()
        self.family_title.setWordWrap(True)
        table_layout.addWidget(self.family_title)
        table_layout.addWidget(QtWidgets.QLabel("<b>Типоразмеры и исполнения</b>"))
        self.size_table = QtWidgets.QTableWidget(0, 4)
        self.size_table.setHorizontalHeaderLabels(
            ["Размер", "Шаг, мм", "Габарит / Ø, мм", "Высота / t, мм"])
        self.size_table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.size_table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.size_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.size_table.setAlternatingRowColors(True)
        self.size_table.verticalHeader().setVisible(False)
        self.size_table.horizontalHeader().setStretchLastSection(True)
        self.size_table.setColumnWidth(0, 105)
        self.size_table.setColumnWidth(1, 80)
        self.size_table.setColumnWidth(2, 125)
        table_layout.addWidget(self.size_table, 1)

        parameters = QtWidgets.QGroupBox("Параметры выбранного исполнения")
        form = QtWidgets.QFormLayout(parameters)
        table_layout.addWidget(parameters)
        self.length = QtWidgets.QComboBox()
        self.length_label = QtWidgets.QLabel("Длина:")
        form.addRow(self.length_label, self.length)
        self.strength = QtWidgets.QComboBox()
        self.strength_label = QtWidgets.QLabel("Класс прочности:")
        form.addRow(self.strength_label, self.strength)
        self.washer_class = QtWidgets.QComboBox()
        self.washer_class.addItems(["A", "C"])
        form.addRow("Класс точности шайбы:", self.washer_class)
        self.thread_visible = QtWidgets.QCheckBox("Показывать условную резьбу")
        self.thread_visible.setChecked(True)
        self.thread_visible.setToolTip(
            "Лёгкие винтовые линии сохраняются в FCStd как косметические рёбра; "
            "спиральная канавка в теле не вырезается.")
        form.addRow("Резьба:", self.thread_visible)
        self.designation = QtWidgets.QLineEdit()
        self.designation.setReadOnly(True)
        form.addRow("Обозначение:", self.designation)
        self.details = QtWidgets.QLabel()
        self.details.setWordWrap(True)
        self.details.setOpenExternalLinks(True)
        table_layout.addWidget(self.details)
        splitter.addWidget(table_panel)

        preview_panel = QtWidgets.QWidget()
        preview_layout = QtWidgets.QVBoxLayout(preview_panel)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.addWidget(QtWidgets.QLabel("<b>3D-предпросмотр</b>"))
        self.preview = PartPreviewWidget()
        preview_layout.addWidget(self.preview, 1)
        preview_hint = QtWidgets.QLabel(
            "Вращение: перетаскивание · Масштаб: колесо · Сброс: двойной щелчок")
        preview_hint.setWordWrap(True)
        preview_layout.addWidget(preview_hint)
        splitter.addWidget(preview_panel)
        splitter.setSizes([255, 475, 500])

        placement_box = QtWidgets.QGroupBox("Размещение")
        placement_layout = QtWidgets.QVBoxLayout(placement_box)
        main_layout.addWidget(placement_box)
        mode_layout = QtWidgets.QHBoxLayout()
        placement_layout.addLayout(mode_layout)
        self.coordinates_mode = QtWidgets.QRadioButton("Свободно, по координатам")
        self.attachment_mode = QtWidgets.QRadioButton("На выбранную грань или отверстие")
        self.coordinates_mode.setChecked(True)
        mode_layout.addWidget(self.coordinates_mode)
        mode_layout.addWidget(self.attachment_mode)
        mode_layout.addStretch(1)
        target_layout = QtWidgets.QHBoxLayout()
        placement_layout.addLayout(target_layout)
        self.coordinates_widget = QtWidgets.QWidget()
        coordinates_form = QtWidgets.QFormLayout(self.coordinates_widget)
        coordinates_form.setContentsMargins(20, 0, 0, 0)
        self.placement = []
        for axis in ("X", "Y", "Z"):
            spin = QtWidgets.QDoubleSpinBox()
            spin.setRange(-100000.0, 100000.0)
            spin.setDecimals(3)
            spin.setSuffix(" мм")
            self.placement.append(spin)
            coordinates_form.addRow("Координата %s:" % axis, spin)
        target_layout.addWidget(self.coordinates_widget)
        self.select_target_button = QtWidgets.QPushButton("Взять грань/отверстие из выделения")
        self.select_target_button.setToolTip(
            "Выделите в 3D-виде плоскую грань, круговую кромку или внутреннюю "
            "цилиндрическую поверхность, затем нажмите эту кнопку.")
        target_layout.addWidget(self.select_target_button)
        self.target_label = QtWidgets.QLabel("Посадочная геометрия ещё не выбрана.")
        self.target_label.setWordWrap(True)
        target_layout.addWidget(self.target_label, 1)
        self.follow_attachment = QtWidgets.QCheckBox(
            "Автоматически следить за посадочной геометрией")
        self.follow_attachment.setChecked(True)
        self.follow_attachment.setToolTip(
            "После пересчёта детали изделие переместится вслед за связанной гранью "
            "или отверстием. Слежение можно отключить для каждого изделия.")
        placement_layout.addWidget(self.follow_attachment)
        note = QtWidgets.QLabel(
            "Резьба условная: винтовые линии, без тяжёлой нарезки. Каждое изделие — "
            "самостоятельный Part::Feature с одним твёрдым телом. При сохранении ссылки "
            "FaceN/EdgeN привязка следует за деталью. Размеры соответствуют указанному "
            "источнику; перед производством выполните нормоконтроль по действующему ГОСТ.")
        note.setWordWrap(True)
        main_layout.addWidget(note)
        self.status_label = QtWidgets.QLabel("")
        self.status_label.setWordWrap(True)
        main_layout.addWidget(self.status_label)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText(
            "Применить изменения" if edit_object is not None else "Вставить")
        buttons.button(QtWidgets.QDialogButtonBox.Cancel).setText("Закрыть")
        buttons.accepted.connect(self.create_part)
        buttons.rejected.connect(self.reject)
        main_layout.addWidget(buttons)

        self.catalog_tree.currentItemChanged.connect(self._family_changed)
        self.size_table.itemSelectionChanged.connect(self._size_selected)
        self.search.textChanged.connect(self.filter_tree)
        self.length.currentIndexChanged.connect(self.update_state)
        self.strength.currentIndexChanged.connect(self.update_state)
        self.washer_class.currentIndexChanged.connect(self.update_state)
        self.thread_visible.toggled.connect(self.update_state)
        self.coordinates_mode.toggled.connect(self.update_placement_mode)
        self.select_target_button.clicked.connect(self.read_selection)
        self.select_family("bolt_hex")
        self.update_placement_mode()
        if edit_object is not None:
            self.select_family(str(edit_object.ESKD_PartType))
            size_key = str(getattr(edit_object, "ESKD_SizeKey", ""))
            if not size_key:
                key = str(getattr(edit_object, "ESKD_LibraryKey", ""))
                parts = key.split("|") if key else []
                size_key = parts[1] if len(parts) > 1 else str(edit_object.ESKD_ThreadDiameter)
            self.select_diameter(size_key)
            length_value = getattr(edit_object, "ESKD_Length", standard_parts.DEFAULT_LENGTH)
            length_number = int(round(float(getattr(length_value, "Value", length_value))))
            length_index = self.length.findData(length_number)
            if length_index >= 0:
                self.length.setCurrentIndex(length_index)
            strength_index = self.strength.findText(
                str(getattr(edit_object, "ESKD_StrengthClass", "8.8")))
            if strength_index >= 0:
                self.strength.setCurrentIndex(strength_index)
            washer_index = self.washer_class.findText(
                str(getattr(edit_object, "ESKD_AccuracyClass", "A")))
            if washer_index >= 0:
                self.washer_class.setCurrentIndex(washer_index)
            self.thread_visible.setChecked(bool(getattr(edit_object, "ESKD_ThreadVisible", True)))
            placement_box.setEnabled(False)
            note.setText(
                "Режим изменения: обновляются модель, размеры и обозначение. "
                "Имя объекта, положение, материал и привязка сохраняются. "
                "Для вставки нового изделия закройте окно, снимите выделение "
                "и снова нажмите «Стандартное изделие».")
            self.update_state()
            self.status_label.setText("Изменяется: %s" % edit_object.Label)
        else:
            self.read_selection(silent=True)

    def _build_tree(self):
        root = QtWidgets.QTreeWidgetItem(["Стандартные изделия", ""])
        root.setData(0, QtCore.Qt.UserRole, "group:all")
        self.catalog_tree.addTopLevelItem(root)
        groups = {}
        order = []
        for key, data in standard_parts.FAMILIES.items():
            category = data.get("category", "Прочие изделия")
            if category not in groups:
                group = QtWidgets.QTreeWidgetItem(root, [category, ""])
                group.setData(0, QtCore.Qt.UserRole, "group:" + category)
                groups[category] = group
                order.append(category)
            item = QtWidgets.QTreeWidgetItem(groups[category], [data["title"], data["standard"]])
            item.setData(0, QtCore.Qt.UserRole, key)
            item.setToolTip(0, data["title"] + " " + data["standard"])
        root.setExpanded(True)
        for group in groups.values():
            group.setExpanded(True)

    def filter_tree(self, text=""):
        needle = str(text).strip().lower()
        for root_index in range(self.catalog_tree.topLevelItemCount()):
            root = self.catalog_tree.topLevelItem(root_index)
            root_visible = False
            for group_index in range(root.childCount()):
                group = root.child(group_index)
                group_visible = False
                for item_index in range(group.childCount()):
                    item = group.child(item_index)
                    key = item.data(0, QtCore.Qt.UserRole)
                    data = standard_parts.FAMILIES[key]
                    haystack = " ".join((data["title"], data["standard"],
                                         data["specification_name"])).lower()
                    visible = not needle or needle in haystack
                    item.setHidden(not visible)
                    group_visible = group_visible or visible
                group.setHidden(not group_visible)
                root_visible = root_visible or group_visible
            root.setHidden(not root_visible)

    def family_key(self):
        item = self.catalog_tree.currentItem()
        if item is None:
            return None
        key = item.data(0, QtCore.Qt.UserRole)
        return key if key in standard_parts.FAMILIES else None

    def select_family(self, family):
        for root_index in range(self.catalog_tree.topLevelItemCount()):
            root = self.catalog_tree.topLevelItem(root_index)
            for group_index in range(root.childCount()):
                group = root.child(group_index)
                for item_index in range(group.childCount()):
                    item = group.child(item_index)
                    if item.data(0, QtCore.Qt.UserRole) == family:
                        self.catalog_tree.setCurrentItem(item)
                        if self.family_key() == family:
                            self._populate_size_table()
                            self.update_state()
                        return item
        raise ValueError("Неизвестное семейство: %s" % family)

    def select_diameter(self, diameter):
        diameter = standard_parts.size_key(diameter, self.family_key())
        for row in range(self.size_table.rowCount()):
            item = self.size_table.item(row, 0)
            if item.data(QtCore.Qt.UserRole) == diameter:
                self.size_table.selectRow(row)
                self._diameter = diameter
                self.update_state()
                return True
        return False

    def _family_changed(self, current, previous=None):
        if current is None or self.family_key() is None:
            return
        self._populate_size_table()
        self.update_state()

    def _populate_size_table(self):
        family = self.family_key()
        if family is None:
            return
        self._updating = True
        try:
            self.size_table.setRowCount(0)
            for size_key in standard_parts.size_keys(family):
                row_data = standard_parts.get_size(size_key, family)
                row = self.size_table.rowCount()
                self.size_table.insertRow(row)
                values = self._table_values(family, row_data)
                for column, text in enumerate(values):
                    item = QtWidgets.QTableWidgetItem(text)
                    if column == 0:
                        item.setData(QtCore.Qt.UserRole, size_key)
                    item.setTextAlignment(QtCore.Qt.AlignCenter)
                    self.size_table.setItem(row, column, item)
            selected_row = 0
            for row in range(self.size_table.rowCount()):
                if self.size_table.item(row, 0).data(QtCore.Qt.UserRole) == self._diameter:
                    selected_row = row
                    break
            self.size_table.selectRow(selected_row)
            self._diameter = self.size_table.item(selected_row, 0).data(QtCore.Qt.UserRole)
        finally:
            self._updating = False

    @staticmethod
    def _table_values(family, row):
        num = standard_parts._number
        pitch = num(row["pitch"]) if "pitch" in row else "—"
        nominal = ("М" + num(row["d"])) if "pitch" in row else num(row["d"])
        if family == "oring_rubber":
            nominal = row["code"]
        if family == "bolt_hex":
            return nominal, pitch, num(row["bolt_s"]), num(row["bolt_k"])
        if standard_parts.is_screw(family):
            return nominal, pitch, "Ø" + num(standard_parts.screw_head_diameter(row, family)), \
                num(standard_parts.screw_head_height(row, family))
        if family == "nut_hex":
            return nominal, pitch, num(row["nut_s"]), num(row["nut_m"])
        if family == "washer_flat":
            return nominal, pitch, "Ø" + num(row["flat_outer"]), num(row["flat_thickness"])
        if family == "washer_spring":
            return nominal, pitch, "Ø" + num(row["spring_inner"]), num(2.0 * row["spring_section"])
        if family == "stud_1d":
            return nominal, pitch, "b₁ " + num(row["b1"]), "b₂ " + num(row["b2"])
        if family in ("pin_cylindrical", "pin_taper"):
            return nominal, pitch, "Ø" + num(row["d"]), "c " + num(row["c"])
        if family == "key_prismatic":
            return "b " + num(row["b"]), pitch, "h " + num(row["h"]), "t₁ " + num(row["t1"])
        if family == "cotter_pin":
            return num(row["d"]), pitch, "Ø " + num(row["eye_d"]), "l₁ " + num(row["l1"])
        if family == "rivet_round":
            return num(row["d"]), pitch, "Ø" + num(row["head_d"]), num(row["head_h"])
        if family == "nut_wing":
            return nominal, pitch, "L " + num(row["L"]), "H " + num(row["H"])
        if family == "retaining_ring_external":
            return num(row["d"]), pitch, "Ø" + num(row["d3"]), "s " + num(row["s"])
        if family == "oring_rubber":
            return nominal, pitch, "Ø" + num(row["inner_d"]), "Ø" + num(row["section"])
        if family == "eye_bolt":
            return nominal, pitch, "Ø" + num(row["eye_outer"]), "l " + num(row["length"])
        if family == "set_screw_flat":
            return nominal, pitch, "n " + num(row["slot_n"]), "Øп " + num(row["flat_d"])
        if family in ("nut_castle", "nut_low", "nut_cap"):
            height_key = "nut_h" if family == "nut_castle" else (
                "cap_h" if family == "nut_cap" else "nut_m")
            return nominal, pitch, "S " + num(row["nut_s"]), num(row[height_key])
        if family == "retaining_ring_internal":
            return num(row["d"]), pitch, "Ø" + num(row["d2"]), "s " + num(row["s"])
        if family == "rivet_countersunk":
            return num(row["d"]), pitch, "Ø" + num(row["head_d"]), num(row["head_h"])
        if family == "washer_external_teeth":
            return num(row["d"]), pitch, "Ø" + num(row["outer_d"]), "s " + num(row["s"])
        if family == "pin_spring_slotted":
            return num(row["d"]), pitch, "Ø" + num(row["outer_d"]), "s " + num(row["wall"])
        if family == "bearing_ball_single":
            return row["_key"], pitch, "Ø" + num(row["D"]), "B " + num(row["B"])
        if family == "grease_nipple_straight":
            return "1." + row["_key"], row["thread"], "S " + num(row["nut_s"]), "H " + num(row["H"])
        raise ValueError("Нет описания таблицы для %s" % family)

    def _size_selected(self):
        if self._updating:
            return
        items = self.size_table.selectedItems()
        if not items:
            return
        row = items[0].row()
        self._diameter = self.size_table.item(row, 0).data(QtCore.Qt.UserRole)
        self.update_state()

    def _configure_family_controls(self):
        family = self.family_key()
        data = standard_parts.FAMILIES[family]
        lengths = standard_parts.lengths_for(family, self._diameter)
        strengths = list(data.get("strengths", []))
        current_length = self.length.currentData()
        current_strength = self.strength.currentText()
        self.length.blockSignals(True)
        self.strength.blockSignals(True)
        try:
            self.length.clear()
            for value in lengths:
                self.length.addItem("%d мм" % value, value)
            if lengths:
                target = current_length if current_length is not None else standard_parts.DEFAULT_LENGTH
                selected_length = target if target in lengths else min(lengths, key=lambda value: abs(value - target))
                self.length.setCurrentIndex(lengths.index(selected_length))
            self.strength.clear()
            self.strength.addItems(strengths)
            if strengths:
                selected_strength = (current_strength if current_strength in strengths
                                     else data.get("default_strength", strengths[0]))
                self.strength.setCurrentIndex(strengths.index(selected_strength))
        finally:
            self.length.blockSignals(False)
            self.strength.blockSignals(False)
        self.length_label.setText(data.get("length_label", "Длина:"))

    def values(self):
        return {
            "family": self.family_key(), "diameter": self._diameter,
            "length": self.length.currentData() or standard_parts.DEFAULT_LENGTH,
            "strength": self.strength.currentText(),
            "washer_class": self.washer_class.currentText(),
            "thread_visible": self.thread_visible.isChecked(),
        }

    def update_placement_mode(self, *args):
        attached = self.attachment_mode.isChecked()
        self.coordinates_widget.setEnabled(not attached)
        self.select_target_button.setEnabled(attached)
        self.target_label.setEnabled(attached)
        self.follow_attachment.setEnabled(attached)

    def update_state(self, *args):
        family = self.family_key()
        if family is None:
            return
        self._configure_family_controls()
        values = self.values()
        is_bolt = family == "bolt_hex"
        is_screw = standard_parts.is_screw(family)
        is_flat = family == "washer_flat"
        threaded = family in standard_parts.THREADED_FAMILIES
        self.length.setEnabled(standard_parts.has_length(family))
        self.strength.setEnabled(bool(standard_parts.FAMILIES[family].get("strengths")))
        self.washer_class.setEnabled(is_flat)
        self.thread_visible.setEnabled(threaded)
        row = standard_parts.get_size(values["diameter"], family)
        data = standard_parts.FAMILIES[family]
        self.family_title.setText("<b>%s</b><br>%s" % (data["title"], data["standard"]))
        self.designation.setText(standard_parts.designation(**{
            key: values[key] for key in ("family", "diameter", "length", "strength", "washer_class")}))
        dimensions = []
        if threaded:
            if family == "grease_nipple_straight":
                dimensions.append("Резьба хвостовика: %s" % row["thread"])
            else:
                dimensions.append("Крупный шаг резьбы: %s мм" % standard_parts._number(row["pitch"]))
        if family == "set_screw_flat":
            dimensions.append("Полностью резьбовой стержень; длина: %s мм" % standard_parts._number(values["length"]))
            dimensions.append("Прямой шлиц: ширина %s мм; глубина %s мм" % (
                standard_parts._number(row["slot_n"]), standard_parts._number(row["slot_t"])))
            dimensions.append("Диаметр плоского конца: %s мм" % standard_parts._number(row["flat_d"]))
        elif is_bolt:
            dimensions.append("Под ключ: %g мм; высота головки: %g мм" % (row["bolt_s"], row["bolt_k"]))
            dimensions.append("Условная длина резьбы: %g мм" % standard_parts.bolt_thread_length(
                values["diameter"], values["length"]))
            dimensions.append("Конические фаски головки и конца стержня")
        elif is_screw:
            dimensions.append("Диаметр головки: %g мм; высота головки: %g мм" % (
                standard_parts.screw_head_diameter(row, family), standard_parts.screw_head_height(row, family)))
            dimensions.append("Нормальная длина резьбы: %g мм" % standard_parts.screw_thread_length(
                family, values["diameter"], values["length"]))
            if family == "screw_socket_head":
                dimensions.append("Внутренний шестигранник: ключ %g мм; глубина %g мм" % (
                    row["socket_s"], row["socket_t"]))
            else:
                depth_key = {"screw_cheese_slot": "slot_cheese_h", "screw_round_slot": "slot_round_h",
                             "screw_countersunk_slot": "slot_csk_h"}[family]
                dimensions.append("Прямой шлиц: ширина %g мм; глубина %g мм" % (row["slot_n"], row[depth_key]))
            dimensions.append("Длина включает потайную головку" if data.get("length_includes_head")
                              else "Длина указана под головкой")
        elif family == "nut_hex":
            dimensions += ["Под ключ: %g мм; высота: %g мм" % (row["nut_s"], row["nut_m"]),
                           "Конические фаски с двух сторон гайки"]
        elif is_flat:
            inner = row["flat_inner_a"] if values["washer_class"] == "A" else row["flat_inner_c"]
            dimensions.append("Отверстие: %g мм; наружный диаметр: %g мм; толщина: %g мм" % (
                inner, row["flat_outer"], row["flat_thickness"]))
        elif family == "washer_spring":
            dimensions.append("Внутренний диаметр: %g мм; сечение: %g мм; высота: %g мм" % (
                row["spring_inner"], row["spring_section"], 2.0 * row["spring_section"]))
        else:
            dimensions.extend(self._family_dimensions(family, row, values["length"]))
        self.details.setText("%s<br><a href=\"%s\">Открыть источник размерной таблицы</a>" % (
            "<br>".join(dimensions), data["source"]))
        cache_key = (family, values["diameter"], values["length"],
                     values["washer_class"], values["thread_visible"])
        if cache_key not in self._shape_cache:
            self._shape_cache[cache_key] = standard_parts.build_shape(
                family, values["diameter"], values["length"],
                values["washer_class"], values["thread_visible"])
        self.preview.set_shape(self._shape_cache[cache_key],
                               internal_thread=(family in standard_parts.INTERNAL_THREAD_FAMILIES))
        self.status_label.setText("")

    @staticmethod
    def _family_dimensions(family, row, length):
        n = standard_parts._number
        if family == "stud_1d":
            return ["Ввинчиваемый конец: %s мм; резьба гаечного конца: %s мм" % (n(row["b1"]), n(row["b2"])),
                    "Посадочная плоскость разделяет концы шпильки"]
        if family in ("pin_cylindrical", "pin_taper"):
            result = ["Длина: %s мм; фаска: %s мм" % (n(length), n(row["c"]))]
            if family == "pin_taper":
                result.append("Конусность 1:50; большой диаметр: %s мм" % n(float(row["d"]) + float(length) / 50.0))
            return result
        if family == "key_prismatic":
            return ["Ширина: %s мм; высота: %s мм; длина: %s мм" % (n(row["b"]), n(row["h"]), n(length)),
                    "Исполнение 3: оба торца скруглены радиусом b/2"]
        if family == "cotter_pin":
            return ["Диаметр отверстия: %s мм; длина: %s мм" % (n(row["d"]), n(length)),
                    "Наружный диаметр ушка: %s мм; модель неразведённая" % n(row["eye_d"])]
        if family == "rivet_round":
            return ["Стержень: Ø%s × %s мм" % (n(row["d"]), n(length)),
                    "Головка: Ø%s мм; высота %s мм" % (n(row["head_d"]), n(row["head_h"]))]
        if family == "nut_wing":
            return ["Размах лепестков: %s мм; полная высота: %s мм" % (n(row["L"]), n(row["H"])),
                    "Исполнение 1: литые округлые лепестки без отверстий"]
        if family == "retaining_ring_external":
            return ["Внутренний Ø%s мм; наружный Ø%s мм; толщина %s мм" % (n(row["d2"]), n(row["d3"]), n(row["s"])),
                    "Эксцентрическое разомкнутое кольцо с двумя монтажными отверстиями Ø%s мм" % n(row["d4"])]
        if family == "oring_rubber":
            return ["Фактический внутренний Ø%s мм; сечение Ø%s мм" % (n(row["inner_d"]), n(row["section"])),
                    "Материал по умолчанию: Резина МБС"]
        if family == "eye_bolt":
            return ["Проушина: наружный Ø%s мм, внутренний Ø%s мм" % (n(row["eye_outer"]), n(row["eye_inner"])),
                    "Стержень: %s мм; резьбовой участок: %s мм" % (n(row["length"]), n(row["thread_l"])),
                    "Справочная грузоподъёмность из таблицы: %s кг; перед подъёмом проверить по ГОСТ" % n(row["capacity"])]
        if family == "nut_castle":
            return ["Под ключ: %s мм; полная высота: %s мм" % (n(row["nut_s"]), n(row["nut_h"])),
                    "Коронка Ø%s мм; шесть прорезей шириной %s мм" % (n(row["crown_d"]), n(row["slot_n"]))]
        if family == "nut_low":
            return ["Под ключ: %s мм; высота: %s мм" % (n(row["nut_s"]), n(row["nut_m"])),
                    "Низкая шестигранная гайка с фасками с двух сторон"]
        if family == "nut_cap":
            return ["Под ключ: %s мм; полная высота: %s мм" % (n(row["nut_s"]), n(row["cap_h"])),
                    "Глухая резьба глубиной %s мм; сферический колпак Ø%s мм" % (n(row["thread_l"]), n(row["cap_d"]))]
        if family == "retaining_ring_internal":
            return ["Наружный Ø%s мм; внутренний Ø%s мм; толщина %s мм" % (n(row["d2"]), n(row["d3"]), n(row["s"])),
                    "Разомкнутое кольцо с двумя лапками и отверстиями Ø%s мм; материал 65Г" % n(row["d4"])]
        if family == "rivet_countersunk":
            return ["Общая длина: %s мм; головка Ø%s × %s мм" % (n(length), n(row["head_d"]), n(row["head_h"])),
                    "Длина включает потайную головку"]
        if family == "washer_external_teeth":
            return ["Наружный Ø%s мм; отверстие Ø%s мм; толщина %s мм" % (n(row["outer_d"]), n(row["inner_d"]), n(row["s"])),
                    "%d наружных зубьев; плоская условная модель без отгибки зубьев" % int(row["teeth"])]
        if family == "pin_spring_slotted":
            return ["Длина: %s мм; наружный Ø%s мм; стенка %s мм" % (n(length), n(row["outer_d"]), n(row["wall"])),
                    "Разрезная трубка с фасками; материал по умолчанию 60С2"]
        if family == "bearing_ball_single":
            return ["Обозначение %s: d %s × D %s × B %s мм" % (row["_key"], n(row["d"]), n(row["D"]), n(row["B"])),
                    "Облегчённая цельная модель с монтажными размерами и торцовыми канавками; без отдельных шариков",
                    "Справочная масса по таблице: %s кг; материал по умолчанию ШХ15" % n(row["mass"])]
        if family == "grease_nipple_straight":
            return ["Резьба: %s; общая высота %s мм" % (row["thread"], n(row["H"])),
                    "Наружная сборочная модель с каналом; шарик и пружина отдельно не моделируются",
                    "Справочная масса по таблице: %s кг" % n(row["mass"])]
        return []

    def read_selection(self, checked=False, silent=False):
        errors = []
        for selection in Gui.Selection.getSelectionEx():
            for index, subelement in enumerate(selection.SubElementNames):
                picked = selection.PickedPoints[index] if index < len(selection.PickedPoints) else None
                try:
                    attachment = standard_part_placement.resolve_attachment(selection.Object, subelement, picked)
                    standard_part_placement.validate_hole(attachment, self.family_key(), self._diameter)
                except Exception as exc:
                    errors.append(str(exc))
                    continue
                self.attachment = attachment
                self.attachment_object = selection.Object
                self.attachment_subelement = subelement
                self.target_label.setText(standard_part_placement.describe(attachment, selection.Object, subelement))
                self.attachment_mode.setChecked(True)
                self.status_label.setText("Посадочная геометрия считана.")
                return True
        if not silent:
            message = "Выделите одну плоскую грань, круговую кромку отверстия или внутреннюю цилиндрическую поверхность."
            if errors:
                message += "\n" + errors[0]
            QtWidgets.QMessageBox.warning(self, "ЕСКД", message)
        return False

    def _container(self, doc):
        containers = [item for item in doc.Objects if item.TypeId == "App::Part"]
        return containers[0] if containers else None

    def create_part(self):
        editing = self.edit_object is not None
        doc = getattr(self.edit_object, "Document", None) if editing else App.ActiveDocument
        if doc is None:
            QtWidgets.QMessageBox.warning(self, "ЕСКД", "Нет активного документа.")
            return
        if self.family_key() is None:
            QtWidgets.QMessageBox.warning(self, "ЕСКД", "Выберите изделие в каталоге.")
            return
        if not editing and self.attachment_mode.isChecked() and self.attachment is None:
            if not self.read_selection():
                return
        values = self.values()
        obj = None
        created = False
        try:
            if editing:
                obj = standard_parts.edit_standard_part(self.edit_object, **values)
            else:
                container = self._container(doc)
                if self.attachment_mode.isChecked():
                    if self.attachment_object.Document != doc:
                        raise standard_part_placement.AttachmentError(
                            "Посадочная геометрия находится в другом документе.")
                    standard_part_placement.validate_hole(
                        self.attachment, values["family"], values["diameter"])
                obj = standard_parts.create_standard_part(doc, **values)
                created = True
                if container is not None:
                    container.addObject(obj)
                if self.attachment_mode.isChecked():
                    obj.Placement = standard_part_placement.local_placement(
                        self.attachment["placement"], container)
                    standard_part_placement.add_attachment_properties(
                        obj, self.attachment_object, self.attachment_subelement, self.attachment)
                    obj.ESKD_AttachmentAutoUpdate = self.follow_attachment.isChecked()
                else:
                    obj.Placement = App.Placement(
                        App.Vector(*[spin.value() for spin in self.placement]), App.Rotation())
                doc.recompute()
        except Exception as exc:
            if created and obj is not None:
                doc.removeObject(obj.Name)
                doc.recompute()
            QtWidgets.QMessageBox.critical(self, "ЕСКД", "Не удалось %s изделие:\n%s" % (
                "изменить" if editing else "создать", exc))
            return
        self.created_object = obj
        if obj not in self.created_objects:
            self.created_objects.append(obj)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(obj)
        self.status_label.setText(("Изменено: %s. Можно выбрать другие параметры." if editing
                                   else "Вставлено: %s. Можно выбрать следующую грань.") % obj.Label)
        App.Console.PrintMessage("ЕСКД: %s изделие %s.\n" % (
            "изменено" if editing else "создано", obj.Label2))


class StandardPartCommand:
    def GetResources(self):
        return {"Pixmap": os.path.join(ICONS, "ESKD_standard_part.svg"),
                "MenuText": "Стандартное изделие",
                "ToolTip": "Вставка или изменение стандартного изделия: %d семейств, типоразмеры, условная резьба и привязка" % len(standard_parts.FAMILIES)}

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        selection = Gui.Selection.getSelection()
        edit_object = selection[0] if len(selection) == 1 and getattr(selection[0], "ESKD_StandardPart", False) else None
        dialog = StandardPartDialog(Gui.getMainWindow(), edit_object=edit_object)
        _ACTIVE_DIALOGS.append(dialog)
        dialog.finished.connect(lambda _result, item=dialog: _release_dialog(item))
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()


def _release_dialog(dialog):
    if dialog in _ACTIVE_DIALOGS:
        _ACTIVE_DIALOGS.remove(dialog)
