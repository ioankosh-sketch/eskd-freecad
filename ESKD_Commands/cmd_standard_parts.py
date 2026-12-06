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

    def __init__(self, parent=None):
        super(StandardPartDialog, self).__init__(parent)
        self.created_object = None
        self.created_objects = []
        self.attachment = None
        self.attachment_object = None
        self.attachment_subelement = ""
        self._shape_cache = {}
        self._diameter = 10
        self._updating = False
        self.setWindowTitle("Библиотека стандартных изделий ЕСКД — каталог")
        self.resize(1320, 780)

        main_layout = QtWidgets.QVBoxLayout(self)
        splitter = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        main_layout.addWidget(splitter, 1)

        tree_panel = QtWidgets.QWidget()
        tree_layout = QtWidgets.QVBoxLayout(tree_panel)
        tree_layout.setContentsMargins(0, 0, 0, 0)
        tree_layout.addWidget(QtWidgets.QLabel("<b>Разделы каталога</b>"))
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Поиск: винт, болт, ГОСТ, шайба…")
        self.search.setClearButtonEnabled(True)
        tree_layout.addWidget(self.search)
        self.catalog_tree = QtWidgets.QTreeWidget()
        self.catalog_tree.setHeaderLabels(["Изделие", "Стандарт"])
        self.catalog_tree.setColumnWidth(0, 175)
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
            ["Размер", "Шаг, мм", "Ключ / Ø, мм", "Высота / t, мм"])
        self.size_table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.size_table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.size_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.size_table.setAlternatingRowColors(True)
        self.size_table.verticalHeader().setVisible(False)
        self.size_table.horizontalHeader().setStretchLastSection(True)
        self.size_table.setColumnWidth(0, 75)
        self.size_table.setColumnWidth(1, 80)
        self.size_table.setColumnWidth(2, 115)
        table_layout.addWidget(self.size_table, 1)

        parameters = QtWidgets.QGroupBox("Параметры выбранного исполнения")
        form = QtWidgets.QFormLayout(parameters)
        table_layout.addWidget(parameters)
        self.length = QtWidgets.QComboBox()
        self.length_label = QtWidgets.QLabel("Длина болта:")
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
        splitter.setSizes([235, 475, 500])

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
            "Резьба условная: винтовые линии, без тяжёлой нарезки. Шлицы и "
            "шестигранные углубления винтов входят в твёрдое тело; у болтов и гаек "
            "смоделированы фаски головок. При сохранении ссылки FaceN/EdgeN привязка "
            "следует за деталью; модель остаётся самостоятельным Part::Feature.")
        note.setWordWrap(True)
        main_layout.addWidget(note)

        self.status_label = QtWidgets.QLabel("")
        self.status_label.setWordWrap(True)
        main_layout.addWidget(self.status_label)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText("Вставить")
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
        self.read_selection(silent=True)

    def _build_tree(self):
        root = QtWidgets.QTreeWidgetItem(["Крепёж", ""])
        root.setData(0, QtCore.Qt.UserRole, "group:fasteners")
        self.catalog_tree.addTopLevelItem(root)
        groups = {}
        for title, keys in (
            ("Болты", ("bolt_hex",)),
            ("Винты", standard_parts.SCREW_FAMILIES),
            ("Гайки", ("nut_hex",)),
            ("Шайбы", ("washer_flat", "washer_spring")),
        ):
            group = QtWidgets.QTreeWidgetItem(root, [title, ""])
            group.setData(0, QtCore.Qt.UserRole, "group:" + title)
            groups[title] = group
            for key in keys:
                data = standard_parts.FAMILIES[key]
                item = QtWidgets.QTreeWidgetItem(group, [data["title"], data["standard"]])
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
        diameter = int(diameter)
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
                row_data = standard_parts.get_size(int(size_key), family)
                row = self.size_table.rowCount()
                self.size_table.insertRow(row)
                values = self._table_values(family, row_data)
                for column, text in enumerate(values):
                    item = QtWidgets.QTableWidgetItem(text)
                    if column == 0:
                        item.setData(QtCore.Qt.UserRole, int(size_key))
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
        if family == "bolt_hex":
            return ("М%d" % row["d"], "%g" % row["pitch"],
                    "%g" % row["bolt_s"], "%g" % row["bolt_k"])
        if standard_parts.is_screw(family):
            return ("М%d" % row["d"], "%g" % row["pitch"],
                    "Ø%g" % standard_parts.screw_head_diameter(row, family),
                    "%g" % standard_parts.screw_head_height(row, family))
        if family == "nut_hex":
            return ("М%d" % row["d"], "%g" % row["pitch"],
                    "%g" % row["nut_s"], "%g" % row["nut_m"])
        if family == "washer_flat":
            return ("М%d" % row["d"], "—", "Ø%g" % row["flat_outer"],
                    "%g" % row["flat_thickness"])
        return ("М%d" % row["d"], "—", "Ø%g" % row["spring_inner"],
                "%g" % (2.0 * row["spring_section"]))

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
        """Обновить допустимые длины и классы без рекурсивных сигналов."""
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
                selected_length = (current_length if current_length in lengths
                                   else min(lengths, key=lambda value: abs(value - 40)))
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
        self.length_label.setText("Длина винта:" if standard_parts.is_screw(family)
                                  else "Длина болта:")

    def values(self):
        return {
            "family": self.family_key(),
            "diameter": self._diameter,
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
        self.length.setEnabled(is_bolt or is_screw)
        self.strength.setEnabled(is_bolt or is_screw)
        self.washer_class.setEnabled(is_flat)
        self.thread_visible.setEnabled(threaded)
        row = standard_parts.get_size(values["diameter"], family)
        data = standard_parts.FAMILIES[family]
        self.family_title.setText("<b>%s</b><br>%s" % (data["title"], data["standard"]))
        self.designation.setText(standard_parts.designation(**{
            key: values[key] for key in
            ("family", "diameter", "length", "strength", "washer_class")}))
        dimensions = []
        if threaded:
            dimensions.append("Крупный шаг резьбы: %g мм" % row["pitch"])
        if is_bolt:
            dimensions.append("Под ключ: %g мм; высота головки: %g мм"
                              % (row["bolt_s"], row["bolt_k"]))
            dimensions.append("Условная длина резьбы: %g мм"
                              % standard_parts.bolt_thread_length(values["diameter"],
                                                                 values["length"]))
            dimensions.append("Конические фаски головки и конца стержня")
        elif is_screw:
            dimensions.append("Диаметр головки: %g мм; высота головки: %g мм"
                              % (standard_parts.screw_head_diameter(row, family),
                                 standard_parts.screw_head_height(row, family)))
            dimensions.append("Нормальная длина резьбы: %g мм"
                              % standard_parts.screw_thread_length(
                                  family, values["diameter"], values["length"]))
            if family == "screw_socket_head":
                dimensions.append("Внутренний шестигранник: ключ %g мм; глубина %g мм"
                                  % (row["socket_s"], row["socket_t"]))
            else:
                depth_key = {"screw_cheese_slot": "slot_cheese_h",
                             "screw_round_slot": "slot_round_h",
                             "screw_countersunk_slot": "slot_csk_h"}[family]
                dimensions.append("Прямой шлиц: ширина %g мм; глубина %g мм"
                                  % (row["slot_n"], row[depth_key]))
            dimensions.append("Длина включает потайную головку"
                              if data.get("length_includes_head")
                              else "Длина указана под головкой")
        elif family == "nut_hex":
            dimensions.append("Под ключ: %g мм; высота: %g мм"
                              % (row["nut_s"], row["nut_m"]))
            dimensions.append("Конические фаски с двух сторон гайки")
        elif is_flat:
            inner = row["flat_inner_a"] if values["washer_class"] == "A" else row["flat_inner_c"]
            dimensions.append("Отверстие: %g мм; наружный диаметр: %g мм; толщина: %g мм"
                              % (inner, row["flat_outer"], row["flat_thickness"]))
        else:
            dimensions.append("Внутренний диаметр: %g мм; сечение: %g мм; высота: %g мм"
                              % (row["spring_inner"], row["spring_section"],
                                 2.0 * row["spring_section"]))
        self.details.setText(
            "%s<br><a href=\"%s\">Открыть источник размерной таблицы</a>"
            % ("<br>".join(dimensions), data["source"]))
        cache_key = (family, values["diameter"], values["length"],
                     values["washer_class"], values["thread_visible"])
        if cache_key not in self._shape_cache:
            self._shape_cache[cache_key] = standard_parts.build_shape(
                family, values["diameter"], values["length"],
                values["washer_class"], values["thread_visible"])
        self.preview.set_shape(self._shape_cache[cache_key],
                               internal_thread=(family == "nut_hex"))
        self.status_label.setText("")

    def read_selection(self, checked=False, silent=False):
        errors = []
        for selection in Gui.Selection.getSelectionEx():
            for index, subelement in enumerate(selection.SubElementNames):
                picked = (selection.PickedPoints[index]
                          if index < len(selection.PickedPoints) else None)
                try:
                    attachment = standard_part_placement.resolve_attachment(
                        selection.Object, subelement, picked)
                    standard_part_placement.validate_hole(
                        attachment, self.family_key(), self._diameter)
                except Exception as exc:
                    errors.append(str(exc))
                    continue
                self.attachment = attachment
                self.attachment_object = selection.Object
                self.attachment_subelement = subelement
                self.target_label.setText(standard_part_placement.describe(
                    attachment, selection.Object, subelement))
                self.attachment_mode.setChecked(True)
                self.status_label.setText("Посадочная геометрия считана.")
                return True
        if not silent:
            message = ("Выделите одну плоскую грань, круговую кромку отверстия "
                       "или внутреннюю цилиндрическую поверхность.")
            if errors:
                message += "\n" + errors[0]
            QtWidgets.QMessageBox.warning(self, "ЕСКД", message)
        return False

    def _container(self, doc):
        containers = [item for item in doc.Objects if item.TypeId == "App::Part"]
        return containers[0] if containers else None

    def create_part(self):
        doc = App.ActiveDocument
        if doc is None:
            QtWidgets.QMessageBox.warning(self, "ЕСКД", "Нет активного документа.")
            return
        if self.family_key() is None:
            QtWidgets.QMessageBox.warning(self, "ЕСКД", "Выберите изделие в каталоге.")
            return
        if self.attachment_mode.isChecked() and self.attachment is None:
            if not self.read_selection():
                return
        values = self.values()
        obj = None
        try:
            container = self._container(doc)
            if self.attachment_mode.isChecked():
                if self.attachment_object.Document != doc:
                    raise standard_part_placement.AttachmentError(
                        "Посадочная геометрия находится в другом документе.")
                standard_part_placement.validate_hole(
                    self.attachment, values["family"], values["diameter"])
            obj = standard_parts.create_standard_part(doc, **values)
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
            if obj is not None:
                doc.removeObject(obj.Name)
                doc.recompute()
            QtWidgets.QMessageBox.critical(
                self, "ЕСКД", "Не удалось создать изделие:\n%s" % exc)
            return
        self.created_object = obj
        self.created_objects.append(obj)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(obj)
        self.status_label.setText("Вставлено: %s. Можно выбрать следующую грань." % obj.Label)
        App.Console.PrintMessage("ЕСКД: создано изделие %s.\n" % obj.Label2)


class StandardPartCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONS, "ESKD_standard_part.svg"),
            "MenuText": "Стандартное изделие",
            "ToolTip": ("Каталог с таблицей типоразмеров, условной резьбой, "
                        "3D-предпросмотром и привязкой без смены верстака"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        dialog = StandardPartDialog(Gui.getMainWindow())
        _ACTIVE_DIALOGS.append(dialog)
        dialog.finished.connect(lambda _result, item=dialog: _release_dialog(item))
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()


def _release_dialog(dialog):
    if dialog in _ACTIVE_DIALOGS:
        _ACTIVE_DIALOGS.remove(dialog)
