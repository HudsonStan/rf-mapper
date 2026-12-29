import json
import unittest
from contextlib import closing
from pathlib import Path

from iotmap import LICENSE_FILE
from iotmap.export import flatten_floors, render_html
from iotmap.geo import Reference
from iotmap.store import Store


def sample(number, x, y):
    return dict(id=number, assigned=number, point_id=number, x=x, y=y, mode="BASIC",
                path="BASIC_1.csv", ordinal=number, date="2026-12-23", time="09:30:00",
                duration=1, settings={}, note="", tags=[], results=[])


class FlatExportTest(unittest.TestCase):
    def setUp(self):
        self.main = dict(name="Dům", floor_name="Přízemí", width=400, height=300, image=b"map")
        self.floor = dict(self.main, name="Patro")

    def test_offline_viewer_retains_license(self):
        html = render_html(self.main, [sample(1, 10, 10)])
        self.assertIn("<title>RF-mapper</title>", html)
        self.assertIn("https://github.com/HudsonStan/rf-mapper", html)
        self.assertIn(LICENSE_FILE.read_text(encoding="utf-8"), html)
        self.assertNotIn("__MAP_LICENSE__", html)

    def test_wifi_selection_across_floors(self):
        def scan(number, name):
            return dict(sample(number, 10, 10), mode="WiFi",
                        wifi=dict(project="P", zone="Z", snapshot=1, sample=number),
                        results=[dict(oper="", rat="", band="5", values={"RSSI": -65},
                                      cell={"SSID": name, "BSSID": "ap-" + name})])

        mixed = scan(1, "Office")
        other = scan(2, "office-other")
        mixed["results"].extend(other["results"])
        other["results"][0]["values"]["SNR"] = 20
        mobile = sample(3, 5, 5)
        mobile["results"] = [dict(oper="123", rat="LTE-M", band="1", values={"RSRP": -91}, cell={})]
        html = render_html(self.main, [mixed, mobile], [(self.floor, [other])], ssids=["Office"])
        self.assertNotIn("office-other", html)
        payload = json.loads(html.split('id="map-data">')[1].split('</script>')[0])
        self.assertEqual(payload["ssids"], ["Office"])
        main, floor = payload["maps"]
        self.assertEqual(main["metrics"]["WiFi"], ["RSSI"])
        wifi, basic = [pt["measurements"][0] for pt in main["points"]]
        self.assertEqual(wifi["results"], mixed["results"][:1])
        self.assertEqual(basic["results"], mobile["results"])
        self.assertEqual(floor["points"][0]["measurements"][0]["results"], [])
        self.assertEqual(len(mixed["results"]), 2)

    def test_single_map_and_shared_marker_without_changing_originals(self):
        other = sample(2, 20, 40)
        main, rows, warnings = flatten_floors(
            self.main, [sample(1, 20, 40)], [(self.floor, [other, sample(3, 10, 30)])], lambda _: None)
        payload = json.loads(render_html(main, rows).split('id="map-data">')[1].split('</script>')[0])
        self.assertFalse(payload["showFloor"])
        self.assertEqual(len(payload["maps"]), 1)
        self.assertEqual(payload["maps"][0]["label"], "Main map")
        self.assertEqual([len(p["measurements"]) for p in payload["maps"][0]["points"]], [2, 1])
        self.assertFalse(warnings)
        self.assertEqual(other["point_id"], 2)
        self.assertEqual(self.main["floor_name"], "Přízemí")

    def test_map_scale_uses_each_background_calibration_without_publishing_gps(self):
        refs = [Reference(0, 0, 50, 15), Reference(100, 0, 50, 15.001), Reference(0, 100, 49.999, 15)]
        calibrated = dict(self.main, refs=json.dumps([vars(ref) for ref in refs]))
        html = render_html(calibrated, [], [(self.floor, [])])
        main, floor = json.loads(html.split('id="map-data">')[1].split('</script>')[0])["maps"]
        east, south = main["metricAxes"]
        self.assertAlmostEqual(east[0], 0.717, places=2)
        self.assertAlmostEqual(south[1], -1.112, places=2)
        self.assertNotIn("refs", main)
        self.assertIsNone(floor["metricAxes"])

    def test_relative_position_and_unplaced_csv_rows(self):
        floor = dict(self.floor, image=b"other", width=200, height=150)
        missing = dict(sample(2, None, None), point_id=None)
        unassigned = dict(sample(3, None, None), assigned=None)
        _, rows, warnings = flatten_floors(self.main, [], [(floor, [sample(1, 15, 20), missing, unassigned])],
                                          lambda _: None)
        self.assertEqual(warnings, ["Patro"])
        self.assertEqual(len(rows), 2)
        self.assertEqual((rows[0]["x"], rows[0]["y"]), (30, 40))
        self.assertEqual(rows[1], missing)

    def test_calibrated_shift_and_outside_point(self):
        with closing(Store(Path(":memory:"))) as store:
            root = store.add_location("Dům", "map.png", b"map", 400, 300)
            level = store.add_floor(root, root, "Patro")
            for key, shift in ((root, 50), (level, 0)):
                store.save_calibration(key, [Reference(20+shift, 20, 50.901, 15.099),
                                             Reference(320+shift, 20, 50.901, 15.103),
                                             Reference(20+shift, 270, 50.897, 15.099)])
            main, floor = store.location(root), store.location(level)
            _, rows, warnings = flatten_floors(main, [], [(floor, [sample(1, 20, 20)])], store._calibration)
            self.assertFalse(warnings)
            self.assertAlmostEqual(rows[0]["x"], 70, places=4)
            self.assertAlmostEqual(rows[0]["y"], 20, places=4)
            with self.assertRaises(ValueError):
                flatten_floors(main, [], [(floor, [sample(2, 390, 20)])], store._calibration)
