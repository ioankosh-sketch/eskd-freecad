# -*- coding: utf-8 -*-
"""Лёгкий интерактивный 3D-предпросмотр Part.Shape средствами Qt."""

import math

from PySide import QtCore, QtGui, QtWidgets


class PartPreviewWidget(QtWidgets.QWidget):
    """Ортографическая проекция тела с косметическими линиями и вращением мышью."""

    def __init__(self, parent=None):
        super(PartPreviewWidget, self).__init__(parent)
        self.setMinimumSize(330, 330)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding,
                           QtWidgets.QSizePolicy.Expanding)
        self.setToolTip("Вращение — перетаскивание левой кнопкой мыши\n"
                        "Масштаб — колесо мыши\n"
                        "Исходный ракурс — двойной щелчок")
        self._vertices = []
        self._triangles = []
        self._cosmetic_lines = []
        self._internal_thread = False
        self._center = QtCore.QPointF()
        self._last_mouse = None
        self._zoom = 1.0
        self._angle_x = 24.0
        self._angle_y = -32.0
        self.triangle_count = 0
        self.cosmetic_segment_count = 0

    def sizeHint(self):
        return QtCore.QSize(390, 390)

    def reset_view(self):
        self._zoom = 1.0
        self._angle_x = 24.0
        self._angle_y = -32.0
        self.update()

    @staticmethod
    def _solid_edge_hashes(shape):
        hashes = set()
        for solid in shape.Solids:
            for edge in solid.Edges:
                try:
                    hashes.add(edge.hashCode())
                except Exception:
                    pass
        return hashes

    def set_shape(self, shape, internal_thread=False):
        self._vertices = []
        self._triangles = []
        self._cosmetic_lines = []
        self._internal_thread = bool(internal_thread)
        self.triangle_count = 0
        self.cosmetic_segment_count = 0
        if shape is None or shape.isNull():
            self.update()
            return
        box = shape.BoundBox
        longest = max(box.XLength, box.YLength, box.ZLength, 1.0e-6)
        diagonal = max(box.DiagonalLength, 1.0e-6)
        center = AppVector(
            (box.XMin + box.XMax) / 2.0,
            (box.YMin + box.YMax) / 2.0,
            (box.ZMin + box.ZMax) / 2.0,
        )
        # Тесселлируем только твёрдое тело: свободные винтовые рёбра не должны
        # участвовать в построении поверхностей и расчёте освещения.
        tessellated = shape.Solids[0] if len(shape.Solids) == 1 else shape
        vertices, triangles = tessellated.tessellate(max(0.06, diagonal / 450.0))

        def normalized(point):
            return ((point.x - center.x) / longest,
                    (point.y - center.y) / longest,
                    (point.z - center.z) / longest)

        self._vertices = [normalized(point) for point in vertices]
        self._triangles = list(triangles)
        self.triangle_count = len(self._triangles)

        solid_hashes = self._solid_edge_hashes(shape)
        for edge in shape.Edges:
            try:
                if edge.hashCode() in solid_hashes:
                    continue
            except Exception:
                pass
            try:
                count = max(8, min(360, int(edge.Length / longest * 240.0) + 8))
                points = edge.discretize(Number=count)
            except Exception:
                continue
            if len(points) < 2:
                continue
            line = [normalized(point) for point in points]
            self._cosmetic_lines.append(line)
            self.cosmetic_segment_count += len(line) - 1
        self.reset_view()

    @staticmethod
    def _rotate(vertex, angle_x, angle_y):
        x, y, z = vertex
        rx, ry = math.radians(angle_x), math.radians(angle_y)
        y, z = y * math.cos(rx) - z * math.sin(rx), y * math.sin(rx) + z * math.cos(rx)
        x, z = x * math.cos(ry) + z * math.sin(ry), -x * math.sin(ry) + z * math.cos(ry)
        return x, y, z

    @staticmethod
    def _normal(a, b, c):
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        length = math.sqrt(nx * nx + ny * ny + nz * nz)
        if length < 1.0e-12:
            return 0.0, 0.0, 0.0
        return nx / length, ny / length, nz / length

    def _cosmetic_segment_visible(self, a, b):
        middle = tuple((a[index] + b[index]) / 2.0 for index in range(3))
        radial = self._rotate((middle[0], middle[1], 0.0),
                              self._angle_x, self._angle_y)
        if math.hypot(middle[0], middle[1]) < 1.0e-8:
            return True
        # Для наружной резьбы видна ближняя половина цилиндра, для внутренней —
        # дальняя стенка отверстия. Это убирает эффект «прозрачной» детали.
        return radial[2] <= 0.03 if self._internal_thread else radial[2] >= -0.03

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), QtGui.QColor(248, 250, 252))
        if not self._vertices or not self._triangles:
            painter.setPen(QtGui.QColor(90, 100, 110))
            painter.drawText(self.rect(), QtCore.Qt.AlignCenter, "Нет геометрии")
            return
        scale = 0.80 * min(self.width(), self.height()) * self._zoom
        cx, cy = self.width() / 2.0, self.height() / 2.0
        rotated = [self._rotate(vertex, self._angle_x, self._angle_y)
                   for vertex in self._vertices]
        rendered = []
        for triangle in self._triangles:
            try:
                a, b, c = [rotated[index] for index in triangle]
            except (IndexError, TypeError):
                continue
            normal = self._normal(a, b, c)
            if normal[2] <= 0.0:
                continue
            depth = (a[2] + b[2] + c[2]) / 3.0
            rendered.append((depth, (a, b, c), normal))
        rendered.sort(key=lambda item: item[0])
        light = (-0.30, -0.35, 0.888)
        pen = QtGui.QPen(QtGui.QColor(75, 88, 102, 95))
        pen.setWidthF(0.35)
        pen.setCosmetic(True)
        painter.setPen(pen)
        for _depth, points, normal in rendered:
            brightness = max(0.0, min(1.0, sum(
                normal[index] * light[index] for index in range(3))))
            value = int(125 + 105 * (0.35 + 0.65 * brightness))
            color = QtGui.QColor(
                max(0, min(255, int(value * 0.86))),
                max(0, min(255, int(value * 0.93))),
                max(0, min(255, value)),
            )
            polygon = QtGui.QPolygonF([
                QtCore.QPointF(cx + point[0] * scale, cy - point[1] * scale)
                for point in points
            ])
            painter.setBrush(QtGui.QBrush(color))
            painter.drawPolygon(polygon)

        thread_pen = QtGui.QPen(QtGui.QColor(45, 55, 65, 220))
        thread_pen.setWidthF(1.05)
        thread_pen.setCosmetic(True)
        painter.setPen(thread_pen)
        painter.setBrush(QtCore.Qt.NoBrush)
        for line in self._cosmetic_lines:
            rotated_line = [self._rotate(point, self._angle_x, self._angle_y)
                            for point in line]
            for a, b in zip(rotated_line, rotated_line[1:]):
                if not self._cosmetic_segment_visible(a, b):
                    continue
                painter.drawLine(
                    QtCore.QPointF(cx + a[0] * scale, cy - a[1] * scale),
                    QtCore.QPointF(cx + b[0] * scale, cy - b[1] * scale))

    @staticmethod
    def _position(event):
        return event.position() if hasattr(event, "position") else event.pos()

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self._last_mouse = self._position(event)
        super(PartPreviewWidget, self).mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._last_mouse is not None and event.buttons() & QtCore.Qt.LeftButton:
            position = self._position(event)
            delta = position - self._last_mouse
            self._angle_y += delta.x() * 0.65
            self._angle_x += delta.y() * 0.65
            self._last_mouse = position
            self.update()
        super(PartPreviewWidget, self).mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self._last_mouse = None
        super(PartPreviewWidget, self).mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        self.reset_view()
        super(PartPreviewWidget, self).mouseDoubleClickEvent(event)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        self._zoom = max(0.25, min(5.0, self._zoom * (1.12 if delta > 0 else 1.0 / 1.12)))
        self.update()
        event.accept()


class AppVector:
    """Небольшой контейнер центра, чтобы модуль предпросмотра не зависел от GUI FreeCAD."""

    def __init__(self, x, y, z):
        self.x = x
        self.y = y
        self.z = z
