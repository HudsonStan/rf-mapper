from collections import defaultdict

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QGraphicsEllipseItem, QGraphicsItem, QGraphicsScene, QGraphicsSimpleTextItem, QGraphicsView


class PointMarker(QGraphicsEllipseItem):
    highlighted = False

    def set_highlighted(self, active):
        if active != self.highlighted:
            self.highlighted = active
            self.setZValue(4 if active else 3)
            self.update()

    def boundingRect(self):
        return super().boundingRect().adjusted(-8, -8, 8, 8)

    def paint(self, painter, option, widget=None):
        if self.highlighted:
            painter.save()
            painter.setBrush(Qt.BrushStyle.NoBrush)
            ring = self.rect().adjusted(-5, -5, 5, 5)
            painter.setPen(QPen(QColor("#ffffff"), 6))
            painter.drawEllipse(ring)
            painter.setPen(QPen(QColor("#e55200"), 4))
            painter.drawEllipse(ring)
            painter.restore()
        super().paint(painter, option, widget)


class MapView(QGraphicsView):
    picked = Signal(float, float, object)
    point_selected = Signal(int)
    point_moved = Signal(int, float, float)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setBackgroundBrush(QBrush(QColor("#e1e9e3")))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setMinimumSize(250, 245)
        self.plans = []
        self.image = QPixmap()
        self.markers = []
        self.mode = "normal"
        self.drag_point = None
        self.pan_at = None
        self.fitted = True

    @property
    def mode(self):
        return self._mode

    @mode.setter
    def mode(self, mode):
        self._mode = mode
        if mode == "normal":
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        else:
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)

    def set_image(self, image):
        self.plans = []
        self.image = QPixmap()
        if image:
            self.image.loadFromData(image)
        self.scene().clear()
        self.markers.clear()
        self.scene().setSceneRect(0, 0, self.image.width(), self.image.height())
        if not self.image.isNull():
            self.fit_image()
        self.viewport().update()

    def drawBackground(self, painter, rect):
        super().drawBackground(painter, rect)
        if not self.image.isNull():
            painter.drawPixmap(QPointF(0, 0), self.image)
            if self.plans:
                painter.save()
                painter.setClipRect(self.sceneRect(), Qt.ClipOperation.IntersectClip)
                for plan in self.plans:
                    plan.draw(painter)
                painter.restore()

    def fit_image(self):
        if not self.image.isNull():
            self.resetTransform()
            self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
            self.fitted = True

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "fitted", False):
            self.fit_image()

    def _marker(self, x, y, color, label="", point_id=None, marker_type=QGraphicsEllipseItem):
        radius = 10 if label else 6
        marker = marker_type(-radius, -radius, 2 * radius, 2 * radius)
        marker.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        marker.setBrush(QBrush(QColor(color)))
        marker.setPen(QPen(QColor("#ffffff"), 2))
        marker.setPos(x, y)
        marker.setData(0, point_id)
        marker.setZValue(3)
        if label:
            text = QGraphicsSimpleTextItem(label, marker)
            text.setBrush(QBrush(QColor("#ffffff")))
            text.setPos(-text.boundingRect().width() / 2, -text.boundingRect().height() / 2)
        self.scene().addItem(marker)
        self.markers.append(marker)
        return marker

    def _clear_markers(self):
        for marker in self.markers:
            self.scene().removeItem(marker)
        self.markers.clear()

    def show_points(self, rows):
        self._clear_markers()
        groups = defaultdict(list)
        for row in rows:
            if row["point_id"] is not None:
                groups[row["point_id"]].append(row)
        for key, items in groups.items():
            first = items[0]
            color = "#87968f" if not any(item["available"] for item in items) else (
                "#216853" if any(item["position"] == "manual" for item in items) else "#245f86"
            )
            marker = self._marker(first["x"], first["y"], color, str(len(items)) if len(items) > 1 else "",
                                  key, PointMarker)
            marker.setToolTip("\n".join(f"{item['path'].rsplit('/', 1)[-1]} · {item['time']}"
                                        for item in items[:8]))

    def highlight_points(self, point_ids):
        for marker in self.markers:
            marker.set_highlighted(marker.data(0) in point_ids)

    def reveal_point(self, point_id):
        if point_id is None:
            return
        for marker in self.markers:
            if marker.data(0) == point_id:
                if not self.viewport().rect().contains(self.mapFromScene(marker.pos())):
                    self.centerOn(marker.pos())
                break

    def show_references(self, positions):
        self._clear_markers()
        for index, (x, y) in positions:
            self._marker(x, y, "#285e81", str(index + 1))

    def show_alignment(self, samples, references):
        self._clear_markers()
        selected = {sample_id for _, _, _, sample_id in references}
        for x, y, sample_id, tooltip in samples:
            if sample_id not in selected:
                marker = self._marker(x, y, "#35745d", point_id=sample_id)
                marker.setToolTip(tooltip)
        for x, y, index, sample_id in references:
            self._marker(x, y, "#285e81", str(index + 1), sample_id)

    def wheelEvent(self, event):
        level = self.transform().m11()
        adjustment = 1.18 if event.angleDelta().y() > 0 else 1 / 1.18
        if 0.02 <= level * adjustment <= 35:
            self.fitted = False
            self.scale(adjustment, adjustment)
        event.accept()

    def _point_under(self, pos):
        item = self.itemAt(pos)
        while item is not None and item.data(0) is None:
            item = item.parentItem()
        return item

    def mousePressEvent(self, event):
        pos = event.position().toPoint()
        if event.button() == Qt.MouseButton.MiddleButton:
            self.pan_at = pos
            return
        if event.button() == Qt.MouseButton.LeftButton:
            target = self._point_under(pos)
            mapped = self.mapToScene(pos)
            if self.mode != "normal":
                if self.sceneRect().contains(mapped):
                    self.picked.emit(mapped.x(), mapped.y(), target.data(0) if target else None)
                return
            if target:
                self.drag_point = (target, QPointF(target.pos()), mapped, pos)
                self.viewport().setCursor(Qt.CursorShape.CrossCursor)
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        if self.pan_at is not None:
            delta = pos - self.pan_at
            self.pan_at = pos
            for scroll, amount in ((self.horizontalScrollBar(), delta.x()), (self.verticalScrollBar(), delta.y())):
                scroll.setValue(scroll.value() - amount)
        elif self.drag_point:
            marker, original, start, _ = self.drag_point
            marker.setPos(original + self.mapToScene(pos) - start)
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton:
            self.pan_at = None
        elif self.drag_point and event.button() == Qt.MouseButton.LeftButton:
            marker, original, _, press = self.drag_point
            self.drag_point = None
            self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
            point_id = marker.data(0)
            pos = marker.pos()
            if (event.position().toPoint() - press).manhattanLength() < 5:
                marker.setPos(original)
                self.point_selected.emit(point_id)
            else:
                self.point_moved.emit(point_id, pos.x(), pos.y())
        else:
            super().mouseReleaseEvent(event)
