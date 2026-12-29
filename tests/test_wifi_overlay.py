import unittest
from pathlib import Path

from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from iotmap.editor import png_image
from iotmap.store import Store
from iotmap.wifi_alignment import WifiAlignmentDialog
from iotmap.plans import Plan, load_plans
from iotmap.geo import ImageAlignment


def render(base, plans):
    image = QImage.fromData(base)
    with QPainter(image) as painter:
        for plan in plans:
            plan.draw(painter)
    return image


class OverlayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.store = Store(Path(":memory:"))
        self.addCleanup(self.store.close)
        base = QImage(40, 40, QImage.Format.Format_RGB32)
        base.fill(QColor(200, 150, 100))
        self.base = png_image(base, "base")[0]
        self.key = self.store.add_location("Test", "base", self.base, 40, 40)
        self.location = self.store.location(self.key)
        plan = QImage(12, 12, QImage.Format.Format_ARGB32)
        plan.fill(QColor("white"))
        plan.setPixel(2, 3, 0xff000000)
        plan.setPixel(3, 3, 0x00000000)
        plan.setPixel(4, 3, 0xff808080)
        self.plan = png_image(plan, "plan")[0]
        with self.store.db:
            self.store.db.execute("INSERT INTO sources(id,path,digest) VALUES(1,'test','test')")
            self.store.db.execute("INSERT INTO wifi_maps VALUES(1,1,'zone','plan',?,0.02)", (self.plan,))
        self.zone = self.store.wifi_maps(self.key)[0]
        self.pairs = [[0, 0, 20, 10], [4, 0, 20, 18], [0, 4, 12, 10]]

    def test_rotated_plan_and_disable(self):
        store = self.store
        self.assertFalse(load_plans(store, self.key))
        store.save_wifi_alignment(self.key, self.zone, self.pairs, False, overlay=50)
        self.assertEqual(store.overlay_strength(store.wifi_maps(self.key)[0]), 50)
        self.assertFalse(load_plans(store, self.key, exclude=1))
        image = render(self.base, load_plans(store, self.key))
        self.assertAlmostEqual(image.pixelColor(16, 12).red(), 100, delta=1)
        self.assertAlmostEqual(image.pixelColor(16, 14).red(), 150, delta=1)
        for y in [11, 13]:
            self.assertEqual(image.pixelColor(16, y), QColor(200, 150, 100))
        store.save_wifi_alignment(self.key, self.zone, self.pairs, False, overlay=0)
        self.assertFalse(load_plans(store, self.key))
        self.assertEqual(store.location(self.key)["image"], self.base)

    def test_manual_source_calibration_and_preview(self):
        frame = [[0, 0, 2, 2], [4, 0, 10, 2], [0, 4, 2, 10]]
        samples = [dict(id=i, time="", assigned=None,
                        wifi=dict(raw_x=x, raw_y=y, sample=i, snapshot=""))
                   for i, (x, y, *_) in enumerate(self.pairs)]
        dialog = WifiAlignmentDialog(None, self.location, "plan", self.plan, samples,
                                     self.pairs, frame, overlay=0)
        self.addCleanup(dialog.close)
        dialog.overlay.setChecked(True)
        dialog.strength.setValue(50)
        self.store.save_wifi_alignment(self.key, self.zone, self.pairs, False, frame,
                                       overlay=dialog.overlay_strength())
        image = render(self.base, load_plans(self.store, self.key))
        self.assertAlmostEqual(image.pixelColor(18, 10).red(), 100, delta=1)
        self.assertEqual(render(self.base, dialog.target.plans).pixel(18, 10), image.pixel(18, 10))
        dialog.overlay.setChecked(False)
        self.assertEqual(render(self.base, dialog.target.plans).pixelColor(18, 10).red(), 200)

    def test_subpixel_walls_at_overview_and_zoom(self):
        ink = QImage(256, 256, QImage.Format.Format_ARGB32_Premultiplied)
        ink.fill(0)
        for y in range(256):
            for x in (80, 83):
                ink.setPixel(x, y, 0xff000000)
        source = ImageAlignment([(0, 0, 0, 0), (1, 0, 1, 0), (0, 1, 0, 1)])
        target = ImageAlignment([(0, 0, 2, 1), (8, 0, 3, 1), (0, 8, 2, 2)])
        plan = Plan(ink, source, target, 100)
        small = render(self.base, [plan])
        self.assertAlmostEqual(small.pixelColor(12, 8).red(), 150, delta=2)
        large = QImage(320, 320, QImage.Format.Format_RGB32)
        large.fill(QColor("white"))
        with QPainter(large) as painter:
            painter.scale(8, 8)
            plan.draw(painter)
        self.assertEqual([large.pixelColor(x, 64).red() for x in range(96, 100)], [0, 255, 255, 0])
