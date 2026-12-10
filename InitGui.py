# -*- coding: utf-8 -*-
"""ЕСКД for FreeCAD — регистрация верстака.

ВАЖНО: FreeCAD выполняет InitGui.py через exec() в собственном
пространстве имён. В зависимости от версии это пространство может:
  * не содержать переменную __file__;
  * не показывать переменные уровня модуля внутри тела класса
    и методов.
Поэтому этот файл написан в «пуленепробиваемом» стиле:
  * тело класса содержит только строковые литералы;
  * все импорты выполняются локально внутри методов;
  * путь к папке аддона вычисляется в момент вызова методов.
Так файл работает при любом способе загрузки.
"""

import FreeCADGui as Gui


class ESKDWorkbench(Gui.Workbench):
    """Верстак оформления конструкторской документации по ГОСТ (ЕСКД)."""

    # Название в меню переключения верстаков (только литералы!)
    MenuText = "ЕСКД"
    ToolTip = "Оформление чертежей по ГОСТ (ЕСКД): рамки, штампы, спецификации"

    def __init__(self):
        self.Icon = self._resource("icons", "ESKD_workbench.svg")

    # ----- служебные методы -----

    def _addon_dir(self):
        """Папка, в которую установлен аддон ESKD.

        Ищем по характерному файлу аддона: сначала в sys.path
        (FreeCAD добавляет туда все подпапки Mod), затем в обеих
        стандартных папках Mod (пользовательской и системной).
        """
        import os
        import sys

        marker = os.path.join("Resources", "icons", "ESKD_workbench.svg")
        for path in sys.path:
            if path and os.path.isfile(os.path.join(path, marker)):
                return path
        import FreeCAD
        candidates = [
            os.path.join(FreeCAD.getUserAppDataDir(), "Mod", "ESKD"),
            os.path.normpath(os.path.join(
                FreeCAD.getHomePath(), "..", "Mod", "ESKD")),
        ]
        for candidate in candidates:
            if os.path.isfile(os.path.join(candidate, marker)):
                return candidate
        raise RuntimeError(
            "ЕСКД: не удалось найти папку аддона. "
            "Проверьте, что папка ESKD лежит в папке Mod.")

    def _resource(self, *parts):
        """Абсолютный путь к файлу внутри папки Resources аддона."""
        import os
        return os.path.join(self._addon_dir(), "Resources", *parts)

    # ----- интерфейс верстака -----

    def Initialize(self):
        """Вызывается один раз, когда пользователь впервые открывает верстак."""
        import sys

        addon_dir = self._addon_dir()
        if addon_dir not in sys.path:
            sys.path.append(addon_dir)

        from ESKD_Commands import (annotation_links, cmd_about, cmd_ai_assistant, cmd_annotations,
                               cmd_assembly_drawing, cmd_help,
                               cmd_dim_style, cmd_dimension_tools, cmd_dimensions,
                               cmd_drawing_output, cmd_enterprise_settings, cmd_extended_annotations, cmd_fill_stamp, cmd_fit,
                               cmd_insert_view, cmd_material, cmd_new_drawing, cmd_new_sheet,
                               cmd_norm_control, cmd_position, cmd_proj_group, cmd_roughness,
                               cmd_spec, cmd_standard_part_array, cmd_standard_parts,
                               cmd_techreq, position_tools, spec_auto,
                               standard_part_tracking, workbench_guard)
        import FreeCADGui as Gui
        import TechDrawGui  # noqa: F401 — регистрирует штатные команды TechDraw

        Gui.addCommand("ESKD_InsertView", cmd_insert_view.InsertViewCommand())
        Gui.addCommand("ESKD_ProjGroup", cmd_proj_group.ProjGroupCommand())
        Gui.addCommand("ESKD_NewDrawing", cmd_new_drawing.NewDrawingCommand())
        Gui.addCommand("ESKD_AssemblyDrawing", cmd_assembly_drawing.AssemblyDrawingCommand())
        Gui.addCommand("ESKD_NewSheet", cmd_new_sheet.NewSheetCommand())
        Gui.addCommand("ESKD_DimStyle", cmd_dim_style.DimStyleCommand())
        Gui.addCommand("ESKD_Fit", cmd_fit.FitCommand())
        Gui.addCommand("ESKD_ExtendedFit", cmd_dimension_tools.ExtendedFitCommand())
        Gui.addCommand("ESKD_StandardPart", cmd_standard_parts.StandardPartCommand())
        Gui.addCommand("ESKD_StandardPartArray", cmd_standard_part_array.StandardPartArrayCommand())
        Gui.addCommand("ESKD_Spec", cmd_spec.SpecCommand())
        Gui.addCommand("ESKD_Position", cmd_position.PositionCommand())
        Gui.addCommand("ESKD_PositionAudit", cmd_position.PositionAuditCommand())
        Gui.addCommand("ESKD_NormControl", cmd_norm_control.NormControlCommand())
        Gui.addCommand("ESKD_PrintPage", cmd_drawing_output.PrintPageCommand())
        Gui.addCommand("ESKD_ExportPDF", cmd_drawing_output.ExportPdfCommand())
        Gui.addCommand("ESKD_ExportDXF", cmd_drawing_output.ExportDxfCommand())
        Gui.addCommand("ESKD_FillStamp", cmd_fill_stamp.FillStampCommand())
        Gui.addCommand("ESKD_Material", cmd_material.MaterialCommand())
        Gui.addCommand("ESKD_Roughness", cmd_roughness.RoughnessCommand())
        Gui.addCommand("ESKD_TechReq", cmd_techreq.TechReqCommand())
        Gui.addCommand("ESKD_EnterpriseSettings", cmd_enterprise_settings.EnterpriseSettingsCommand())
        Gui.addCommand("ESKD_AIAssistant", cmd_ai_assistant.AIAssistantCommand())
        Gui.addCommand("ESKD_Help", cmd_help.HelpCommand())
        Gui.addCommand("ESKD_About", cmd_about.AboutCommand())
        Gui.addCommand("ESKD_LineStyle", cmd_annotations.LineStyleCommand())
        Gui.addCommand("ESKD_SectionSymbol", cmd_annotations.AnnotationCommand("section"))
        Gui.addCommand("ESKD_BreakLine", cmd_annotations.AnnotationCommand("break"))
        Gui.addCommand("ESKD_DatumSymbol", cmd_annotations.AnnotationCommand("datum"))
        Gui.addCommand("ESKD_WeldSymbol", cmd_extended_annotations.ExtendedAnnotationCommand("weld"))
        Gui.addCommand("ESKD_FormTolerance", cmd_extended_annotations.ExtendedAnnotationCommand("tolerance"))
        Gui.addCommand("ESKD_ViewArrow", cmd_extended_annotations.ExtendedAnnotationCommand("view_arrow"))
        Gui.addCommand("ESKD_Marking", cmd_extended_annotations.ExtendedAnnotationCommand("marking"))
        Gui.addCommand("ESKD_ChainDimensions", cmd_dimension_tools.ChainDimensionCommand(False))
        Gui.addCommand("ESKD_BaselineDimensions", cmd_dimension_tools.ChainDimensionCommand(True))
        Gui.addCommand("ESKD_AutoDimensions", cmd_dimension_tools.AutoDimensionCommand())
        Gui.addCommand("ESKD_ThreadDimension", cmd_dimension_tools.ThreadDimensionCommand())

        for command_name, definition in cmd_dimensions.DIMENSIONS.items():
            Gui.addCommand(command_name, cmd_dimensions.DimensionCommand(*definition))

        # Новые размеры, созданные прямо из верстака ЕСКД, сразу получают
        # те же настройки, что и кнопка «Размеры по ГОСТ».
        cmd_dim_style._set_default_preferences()

        commands = ["ESKD_NewDrawing", "ESKD_AssemblyDrawing", "ESKD_NewSheet", "ESKD_InsertView",
                    "ESKD_ProjGroup", "ESKD_DimStyle", "ESKD_Fit", "ESKD_ExtendedFit",
                    "ESKD_Spec", "ESKD_StandardPart", "ESKD_StandardPartArray",
                    "ESKD_Position", "ESKD_PositionAudit",
                    "ESKD_NormControl", "ESKD_FillStamp", "ESKD_Material", "ESKD_Roughness", "ESKD_TechReq",
                    "ESKD_EnterpriseSettings", "ESKD_AIAssistant", "ESKD_Help", "ESKD_About"]
        self.appendToolbar("ЕСКД", commands)
        self.appendMenu("ЕСКД", commands)

        output_commands = ["ESKD_PrintPage", "ESKD_ExportPDF", "ESKD_ExportDXF"]
        self.appendToolbar("Вывод ЕСКД", output_commands)
        self.appendMenu("Вывод ЕСКД", output_commands)

        # При пустом выделении обёртки запускают штатный интерактивный размер,
        # при выбранной геометрии — точную команду соответствующего типа.
        dimensions = [name for name, definition in cmd_dimensions.DIMENSIONS.items()
                      if definition[0] in set(Gui.listCommands())]
        dimensions += ["ESKD_ChainDimensions", "ESKD_BaselineDimensions",
                       "ESKD_AutoDimensions", "ESKD_ThreadDimension"]
        self.appendToolbar("Размеры ЕСКД", dimensions)
        self.appendMenu("Размеры ЕСКД", dimensions)

        annotations = ["ESKD_LineStyle", "ESKD_SectionSymbol",
                       "ESKD_BreakLine", "ESKD_DatumSymbol", "ESKD_WeldSymbol",
                       "ESKD_FormTolerance", "ESKD_ViewArrow", "ESKD_Marking"]
        self.appendToolbar("Обозначения ЕСКД", annotations)
        self.appendMenu("Обозначения ЕСКД", annotations)

        views_and_annotations = [name for name in (
            "TechDraw_SectionView",
            "TechDraw_DetailView",
            "TechDraw_LeaderLine",
            "TechDraw_RichTextAnnotation",
            "TechDraw_Balloon",
        ) if name in set(Gui.listCommands())]
        self.appendToolbar("Виды и аннотации TechDraw", views_and_annotations)
        self.appendMenu("Виды и аннотации TechDraw", views_and_annotations)
        workbench_guard.install_page_open_guard()
        spec_auto.install_observer(use_timer=True)
        annotation_links.install_observer(use_timer=True)
        position_tools.install_observer(use_timer=True)
        standard_part_tracking.install_observer(use_timer=True)

    def Activated(self):
        """Вызывается при каждом переключении на этот верстак."""
        pass

    def Deactivated(self):
        """Вызывается при переключении на другой верстак."""
        pass

    def GetClassName(self):
        # Обязательный признак верстака на Python
        return "Gui::PythonWorkbench"


Gui.addWorkbench(ESKDWorkbench())
