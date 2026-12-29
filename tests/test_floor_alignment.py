import json
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from iotmap.editor import Editor, png_image
from iotmap.export import flatten_floors, render_html
from iotmap.geo import Reference
from iotmap.store import Store
from iotmap.wifi_alignment import FloorAlignmentDialog


def raster(size):
    image = QImage(size, size, QImage.Format.Format_RGB32)
    image.fill(0xffffffff)
    image.setPixel(10, 20, 0xff000000)
    return png_image(image, "test")


class FloorTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.store = s = Store(Path(":memory:"))
        self.addCleanup(s.close)
        self.root = s.add_location("Building", "main.png", *raster(400))
        self.floor = s.add_floor(self.root, self.root, "2.NP")
        s.replace_floor_image(self.floor, "plan.png", *raster(100))
        self.pairs = [[0, 0, 300, 20], [50, 0, 300, 120], [0, 50, 200, 20]]
        sample = dict(mode="BASIC", date="2026-12-27", time="12:00:00", lat=50, lon=15,
                      duration=1, settings={}, results=[])
        with s.db:
            s.db.execute("INSERT INTO sources(id,path,digest) VALUES (1,'IoT/a.csv','test')")
            s.db.execute("INSERT INTO measurements VALUES (1,1,1,?)", (json.dumps(sample),))
        s.attach(self.floor, [1])
        s.place(self.floor, [1], 10, 20)

    def test_alignment_preview_drag_and_export_without_gps(self):
        s = self.store
        main = s.location(self.root)
        dialog = FloorAlignmentDialog(None, s.location(self.floor), main, None, s.measurement_rows(self.floor))
        self.addCleanup(dialog.close)
        for u, v, x, y in self.pairs:
            self.assertFalse(dialog.save.isEnabled())
            dialog.source.picked.emit(u, v, None)
            dialog.target.picked.emit(x, y, None)
        self.assertTrue(dialog.save.isEnabled())
        self.assertEqual(len(dialog.target.plans), 1)
        s.save_floor_alignment(self.floor, dialog.pairs, 75)
        with patch.object(Editor, "refresh_sources"):
            editor = Editor(s, Path("."))
        self.addCleanup(editor.close)
        editor.load_floors(self.floor)
        self.assertEqual(editor.map.image.width(), 400)
        self.assertEqual(editor.map.plans[0].opacity, .75)
        self.assertEqual(editor.map.markers[0].pos().toTuple(), (260, 40))
        editor.move_point(editor.rows[0]["point_id"], 250, 50)
        self.assertEqual((editor.rows[0]["x"], editor.rows[0]["y"]), (15, 25))
        floor, rows = editor.export_floor(main, self.floor, editor.rows, ("BASIC",))
        html = render_html(main, [], [(floor, rows)])
        maps = json.loads(html.split('id="map-data">')[1].split('</script>')[0])["maps"]
        self.assertEqual(maps[0]["image"], maps[1]["image"])
        self.assertEqual(maps[1]["plans"][0]["matrix"], [0, 2, -2, 0, 300, 20])
        _, merged, warnings = flatten_floors(main, [], [(floor, rows)], s._calibration)
        self.assertFalse(warnings)
        self.assertEqual((merged[0]["x"], merged[0]["y"]), (250, 50))
        editor.load_floors(self.root)
        self.assertFalse(editor.map.plans)

    def test_gps_inheritance_and_replacement(self):
        s = self.store
        s.save_floor_alignment(self.floor, self.pairs, 60)
        self.assertIsNone(s._calibration(s.location(self.floor)))
        s.save_calibration(self.root, [Reference(260, 40, 50, 15), Reference(360, 40, 50, 15.01),
                                      Reference(260, 140, 49.99, 15)])
        calibration = s._calibration(s.location(self.floor))
        self.assertAlmostEqual(calibration.gps(10, 20)[0], 50)
        self.assertAlmostEqual(calibration.pixel(50, 15)[1], 20)
        with self.assertRaises(ValueError):
            s.save_floor_alignment(self.floor, [self.pairs[0]] * 3, 60)
        self.assertEqual(s.floor_alignment(self.floor)[1], self.pairs)
        s.replace_floor_image(self.root, "new.png", *raster(500))
        self.assertIsNone(s.floor_alignment(self.floor))
        self.assertEqual(s.measurement_rows(self.floor)[0]["x"], 10)
