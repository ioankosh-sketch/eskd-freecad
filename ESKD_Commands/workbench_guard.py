# -*- coding: utf-8 -*-
"""Сохранение верстака ЕСКД при открытии листа двойным щелчком в дереве."""

import FreeCADGui as Gui
from PySide import QtCore


def _workbench_name(workbench):
    try:
        return str(workbench.name())
    except Exception:
        return workbench.__class__.__name__


def _is_eskd(workbench):
    return (_workbench_name(workbench) == "ESKDWorkbench"
            or getattr(workbench, "MenuText", "") == "ЕСКД")


def _restore_eskd():
    """Штатный обработчик уже открыл страницу — возвращаем только верстак."""
    try:
        if _workbench_name(Gui.activeWorkbench()) == "TechDrawWorkbench":
            Gui.activateWorkbench("ESKDWorkbench")
    except Exception as exc:
        print("ЕСКД: не удалось восстановить верстак: %s" % exc)


class PageOpenGuard(QtCore.QObject):
    def eventFilter(self, watched, event):
        try:
            if (event.type() == QtCore.QEvent.MouseButtonDblClick
                    and _is_eskd(Gui.activeWorkbench())):
                # Не проверяем выделение: при повторном открытии страницы FreeCAD
                # может снять его до обработки double-click. Само событие не
                # отменяем, а восстанавливаем ЕСКД только если реально открылся
                # TechDraw; обычные двойные щелчки в других верстаках не затрагиваются.
                QtCore.QTimer.singleShot(0, _restore_eskd)
        except Exception:
            # Фильтр не должен мешать обычной работе дерева FreeCAD.
            pass
        return False


def install_page_open_guard():
    app = QtCore.QCoreApplication.instance()
    if app is None or getattr(app, "_eskdPageOpenGuard", None) is not None:
        return
    guard = PageOpenGuard(app)
    app.installEventFilter(guard)
    # Постоянная ссылка не даёт Qt удалить фильтр после выхода из Initialize().
    app._eskdPageOpenGuard = guard
