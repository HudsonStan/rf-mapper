from .i18n import tr
from base64 import b64encode
from math import ceil, hypot

from PySide6.QtCore import QBuffer, QIODevice, QRectF, QSize, Qt
from PySide6.QtGui import QImage, QPainter, QTransform

from .geo import ImageAlignment, netspot_image_alignment


def plan_ink(image):
    # Convert white paper to transparent ink, retaining any original transparency.
    gray = image.convertToFormat(QImage.Format.Format_Grayscale8)
    gray.invertPixels()
    ink = QImage(image.size(), QImage.Format.Format_ARGB32_Premultiplied)
    ink.fill(Qt.GlobalColor.black)
    ink.setAlphaChannel(gray)
    if image.hasAlphaChannel():
        ink.setAlphaChannel(image.convertToFormat(QImage.Format.Format_Alpha8))
    return ink


class Plan:
    def __init__(self, ink, source, target, strength):
        # Map source pixels to NetSpot coordinates, then to main map pixels.
        def project(u, v):
            return target.pixel(*source.source_point(u, v)) if source else target.pixel(u, v)

        x, y = project(0, 0)
        ax, ay = project(1, 0)
        bx, by = project(0, 1)
        self.matrix = (ax-x, ay-y, bx-x, by-y, x, y)
        self.opacity = strength / 100
        self.ink = ink
        self.filtered = None

    def draw(self, painter, *, full_resolution=False):
        painter.save()
        painter.setWorldTransform(QTransform(*self.matrix), True)
        painter.setOpacity(self.opacity)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        image = self.ink
        if not full_resolution:
            # Average subpixel strokes before rotation. Keep the original extent
            # even when the intermediate raster has rounded dimensions.
            t = painter.deviceTransform()
            w, h = image.width(), image.height()
            width = max(1, min(w, ceil(w * hypot(t.m11(), t.m12()))))
            height = max(1, min(h, ceil(h * hypot(t.m21(), t.m22()))))
            if width < w or height < h:
                if self.filtered is None or self.filtered.size() != QSize(width, height):
                    self.filtered = image.scaled(width, height, Qt.AspectRatioMode.IgnoreAspectRatio,
                                                 Qt.TransformationMode.SmoothTransformation)
                image = self.filtered
        painter.drawImage(QRectF(0, 0, self.ink.width(), self.ink.height()), image)
        painter.restore()

    def payload(self):
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not self.ink.save(buffer, "PNG"):
            raise ValueError(tr("Půdorys WiFi nelze uložit do PNG."))
        return dict(matrix=self.matrix, opacity=self.opacity,
                    image="data:image/png;base64," + b64encode(buffer.data()).decode("ascii"))


def load_plans(store, location_id, exclude=None):
    result = []
    for zone in store.wifi_maps(location_id):
        strength = store.overlay_strength(zone)
        if not strength or zone["id"] == exclude:
            continue
        pairs, frame = store.wifi_references(zone)
        source = ImageAlignment(frame) if frame else netspot_image_alignment(zone["scale"])
        image = QImage.fromData(store.wifi_map_image(zone["id"]))
        if source is None or image.isNull():
            continue
        result.append(Plan(plan_ink(image), source, ImageAlignment(pairs), strength))
    return result

def floor_plan(floor, alignment, strength):
    return Plan(plan_ink(QImage.fromData(floor["image"])), None, alignment, strength)
