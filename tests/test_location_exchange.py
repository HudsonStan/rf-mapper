import csv
import json
import re
import tempfile
import unittest
from contextlib import ExitStack, closing
from pathlib import Path
from unittest.mock import patch

from iotmap.csv_export import save_location_csv
from iotmap.export import export_rows, render_html
from iotmap.geo import Calibration, ImageAlignment, Reference, netspot_image_alignment
from iotmap.store import Store


class LocationExchangeTest(unittest.TestCase):
    def test_delete_location_removes_floors_but_keeps_shared_measurements(self):
        with closing(Store(Path(":memory:"))) as store:
            location = store.add_location("Dům", "dum.png", b"outer", 100, 100)
            store.rename_floor(location, location, "Přízemí")
            floor = store.add_floor(location, location, "Patro")
            other = store.add_location("Dílna", "dilna.png", b"other", 100, 100)
            with store.db:
                store.db.execute("INSERT INTO sources(id, path, digest) VALUES (1, 'IoT/BASIC_01.csv', 'fixture')")
                store.db.execute("INSERT INTO measurements VALUES (1, 1, 1, ?)",
                                 (json.dumps(dict(mode="BASIC", lat=None, lon=None)),))
                store.db.execute("INSERT INTO wifi_maps VALUES (1, 1, 'zone', 'Zóna', X'01', NULL)")
                store.db.execute("INSERT INTO wifi_alignments VALUES (?, 1, '[]')", (floor,))
            for map_id in (location, floor, other):
                store.attach(map_id, [1])
                store.place(map_id, [1], 10, 20)
            store.annotate(other, [1], "Zachovat", ["uvnitř"])

            store.delete_location(location)
            self.assertIsNone(store.location(location))
            self.assertIsNone(store.location(floor))
            self.assertEqual([row["id"] for row in store.locations()], [other])
            self.assertEqual(store.measurement_rows(other)[0]["note"], "Zachovat")
            self.assertEqual(store.db.execute("SELECT location_id FROM points").fetchone()[0], other)
            self.assertFalse(store.db.execute("SELECT 1 FROM wifi_alignments").fetchone())
            self.assertFalse(store.db.execute("SELECT 1 FROM first_floor_names").fetchone())
            self.assertEqual(len(store.wifi_maps(other)), 1)
            self.assertEqual(store.db.execute("PRAGMA foreign_key_check").fetchall(), [])

            store.delete_location(other)
            self.assertEqual(store.locations(), [])
            self.assertEqual(store.setting("skip_initial_location_import"), "1")
            self.assertIsNone(store.measurement_rows(None)[0]["assigned"])

    def test_floor_rename_and_background_calibration_are_independent(self):
        refs = [Reference(20, 20, 50.901, 15.099), Reference(370, 20, 50.901, 15.103),
                Reference(20, 270, 50.897, 15.099)]
        other_refs = [Reference(10, 10, 50.901, 15.099), Reference(190, 10, 50.901, 15.103),
                      Reference(10, 140, 50.897, 15.099)]
        with tempfile.TemporaryDirectory() as work:
            database = Path(work) / "lokality.sqlite3"
            with closing(Store(database)) as store:
                root = store.add_location("Dům", "Původní.png", b"before", 400, 300)
                store.save_calibration(root, refs)
                with store.db:
                    store.db.execute("DROP TABLE first_floor_names")
            with closing(Store(database)) as store:
                self.assertEqual(store.first_floor_name(root), "Hlavní podklad")
                store.rename_floor(root, root, "Přízemí")
                base = store.location(root)
                self.assertEqual(base["name"], "Dům")
                single = json.loads(re.search(r'id="map-data">(.*?)</script>', render_html(base, [])).group(1))
                self.assertTrue(single["showFloor"])
                self.assertEqual(single["maps"][0]["label"], "Přízemí")

                floor = store.add_floor(root, root, "2. NP")
                copied = store.location(floor)
                self.assertEqual((copied["image"], copied["width"], copied["height"]), (b"before", 400, 300))
                self.assertEqual(store.references(copied), refs)
                with self.assertRaises(ValueError):
                    store.rename_floor(root, root, "2. np")
                self.assertEqual(store.first_floor_name(root), "Přízemí")

                store.replace_floor_image(floor, "Vlastní.png", b"after", 200, 150)
                self.assertEqual(store.references(store.location(floor)), [])
                store.save_calibration(floor, other_refs)
                store.replace_floor_image(floor, "Přejmenovaný.png", b"after", 200, 150)
                self.assertEqual(store.references(store.location(floor)), other_refs)
                store.rename_floor(root, floor, "První patro")
                next_floor = store.add_floor(root, floor, "Podkroví")
                self.assertEqual(store.location(next_floor)["image"], b"after")
                self.assertEqual(store.references(store.location(next_floor)), other_refs)
                self.assertEqual(store.location(root)["image"], b"before")
                self.assertEqual(store.references(store.location(root)), refs)
                self.assertEqual([row["name"] for row in store.floors(root)], ["První patro", "Podkroví"])

    def test_wifi_floors_keep_rasters_points_and_export_rows_separate(self):
        def sample(map_key, ssid, raw_x, raw_y):
            return {
                "mode": "WiFi", "date": "2026-12-10", "time": "", "duration": None, "settings": {},
                "lat": None, "lon": None,
                "wifi": {"map_key": map_key, "project": "Dům", "zone": map_key, "snapshot": "",
                         "snapshot_id": 1, "sample": 1, "raw_x": raw_x, "raw_y": raw_y},
                "results": [{"oper": "", "rat": "WiFi", "band": "5", "cell": {"SSID": ssid},
                             "values": {"RSSI": -60}}],
            }

        with tempfile.TemporaryDirectory() as work, ExitStack() as stack:
            root = Path(work)
            (root / "WiFi").mkdir()
            database = root / "lokality.sqlite3"
            with closing(Store(database)) as store:
                location_id = store.add_location("Dům", "Venku.png", b"outer", 100, 100)
                # Use a database from before floors were introduced.
                with store.db:
                    store.db.execute("DROP TABLE location_floors")
            store = stack.enter_context(closing(Store(database)))
            items = [sample("a", "Síť A", 5, 6), sample("b", "Síť B", 10, 12), sample("c", "Síť C", 5, 6)]
            maps = [("a", "A", b"first", 0.02), ("b", "B", b"second", 0.01), ("c", "C", b"third", None)]
            with patch("iotmap.store.scan_wifi", return_value=([("WiFi/dum.zip", "digest", items, maps)], [])):
                store.refresh_sources(root)
            # Reopen the database with the original project folder gone.
            (root / "WiFi").rmdir()
            store.close()
            store = stack.enter_context(closing(Store(database)))
            store.refresh_sources(root)
            self.assertEqual(store.measurement_count(), 3)
            self.assertFalse(any(row["available"] for row in store.measurement_rows(location_id)))
            wifi = {row["map_key"]: row for row in store.wifi_maps(location_id)}
            first = store.add_wifi_floor(location_id, "Přízemí", wifi["a"], b"first", 120, 80)
            second = store.add_wifi_floor(location_id, "2. NP", wifi["b"], b"second", 90, 150)
            third = store.add_wifi_floor(location_id, "3. NP", wifi["c"], b"third", 90, 120)
            with self.assertRaises(ValueError):
                store.rename_location(second, "PŘÍZEMÍ")
            with self.assertRaises(ValueError):
                store.add_wifi_floor(location_id, "Přízemí", wifi["b"], b"second", 90, 150)
            self.assertEqual([row["id"] for row in store.locations()], [location_id])
            self.assertEqual([row["id"] for row in store.floors(location_id)], [first, second, third])

            location = store.location(location_id)
            base, _ = export_rows(store.measurement_rows(location_id))
            self.assertEqual(base, [])
            floors = [(store.location(floor_id), store.measurement_rows(floor_id)) for floor_id in (first, second, third)]
            html = render_html(location, base, [(floor, export_rows(rows)[0]) for floor, rows in floors])
            payload = json.loads(re.search(r'id="map-data">(.*?)</script>', html).group(1))
            self.assertEqual(payload["version"], 2)
            self.assertEqual([layer["label"] for layer in payload["maps"]],
                             ["Main map", "Přízemí", "2. NP", "3. NP"])
            a, b = [layer["points"][0] for layer in payload["maps"][1:3]]
            self.assertEqual([point["measurements"][0]["wifi"]["zone"] for point in (a, b)], ["a", "b"])
            self.assertNotEqual(a["id"], b["id"])
            for point in (a, b):
                self.assertAlmostEqual(point["x"], 10)
                self.assertAlmostEqual(point["y"], 12)
            self.assertEqual([(layer["width"], layer["height"]) for layer in payload["maps"][1:3]],
                             [(120, 80), (90, 150)])
            self.assertEqual(payload["maps"][3]["points"], [])

            destination, _ = save_location_csv(root, location, [], [], [(floor, rows, []) for floor, rows in floors])
            with (destination / "WiFi.csv").open(encoding="utf-8-sig", newline="") as file:
                wifi_rows = list(csv.DictReader(file, delimiter=";"))
            self.assertEqual([row["Patro"] for row in wifi_rows], ["Přízemí", "2. NP", "3. NP"])
            self.assertEqual(wifi_rows[2]["Poloha"], "Bez polohy")

            first_item = next(row for row in floors[0][1] if row["assigned"] is not None)
            store.annotate(first, [first_item["id"]], "Poznámka", ["uvnitř"])
            store.replace_floor_image(first, "Náhrada.png", b"replacement", 120, 80)
            changed = next(row for row in store.measurement_rows(first) if row["assigned"] is not None)
            self.assertEqual((changed["point_id"], changed["position"]), (None, "none"))
            self.assertEqual((changed["note"], changed["tags"]), ("Poznámka", ["uvnitř"]))
            self.assertFalse(store.has_floor_positions(first))
            self.assertTrue(store.has_floor_positions(second))

    def test_netspot_points_use_stored_map_scale_in_both_directions(self):
        frame = netspot_image_alignment(0.03765339404344559)
        stored = (130.169, 86.888)
        x, y = frame.pixel(*stored)
        self.assertAlmostEqual(x, 490.1305, places=4)
        self.assertAlmostEqual(y, 327.1628, places=4)
        raw_x, raw_y = frame.source_point(x, y)
        self.assertAlmostEqual(raw_x, stored[0])
        self.assertAlmostEqual(raw_y, stored[1])
        for invalid in (None, 0, -0.15, float("nan"), "unknown"):
            self.assertIsNone(netspot_image_alignment(invalid))

    def test_reference_pairs_map_the_source_triangle(self):
        pairs = [(5, 10, 100, 100), (25, 10, 250, 140), (5, 20, 80, 260)]
        transform = ImageAlignment(pairs)
        for x, y, target_x, target_y in pairs:
            self.assertEqual(transform.pixel(x, y), (target_x, target_y))
        self.assertEqual(transform.pixel(15, 15), (165, 200))
        self.assertEqual(transform.source_point(165, 200), (15, 15))
        with self.assertRaises(ValueError):
            ImageAlignment([(0, 0, 0, 0), (1, 1, 1, 2), (2, 2, 1, 3)])

    def test_csv_keeps_individual_results_position_and_annotations(self):
        location = {"name": "Zkušební lokalita", "origin": "Plánek.png", "width": 400, "height": 300, "image": b"map"}
        refs = [Reference(20, 20, 50.901, 15.099), Reference(370, 20, 50.901, 15.103),
                Reference(20, 270, 50.897, 15.099)]
        common = dict(assigned=1, available=1, point_id=1, path="IoT/BASIC_01.csv", date="2026-12-10",
                      time="09:01:02", lat=0, lon=0, x=140.75, y=180.0, position="manual", reason="",
                      tags=["uvnitř", "externí anténa"], note="Dvě řádky; ověřeno\nDruhá věta.",
                      ordinal=1, tester="fixture", duration=14, settings={}, iccid="0010001", ipv4="")
        op = {"oper": "VFCZ", "rat": "LTE-M", "band": "20", "cell": {"CellID": "0001"}, "values": {"RSRP": -91}}
        other = dict(op, oper="O2CZ", values={"RSRP": -84})
        network = {"oper": "", "rat": "WiFi", "band": "5",
                   "cell": {"SSID": "Síť A", "BSSID": "00:11:22:33:44:55"}, "values": {"RSSI": -67}}
        wifi = {"project": "Projekt", "zone": "Zóna", "snapshot": "Snímek", "snapshot_id": 1,
                "sample": 3, "raw_x": 12.25, "raw_y": 14.5}
        items = [dict(common, id=1, mode="BASIC", results=[op]),
                 dict(common, id=2, mode="OPR", results=[op, other]),
                 dict(common, id=3, mode="WiFi", results=[network], wifi=wifi, position="wifi"),
                 dict(common, id=4, mode="WiFi", results=[], wifi=wifi, position="none", reason="Mimo podklad",
                      available=0, x=None, y=None, point_id=None)]
        with tempfile.TemporaryDirectory() as work:
            target, counts = save_location_csv(Path(work), location, items, refs)
            self.assertEqual(dict(counts), {"BASIC": 1, "OPR": 2, "WiFi": 2})
            with (target / "OPR.csv").open(encoding="utf-8-sig", newline="") as file:
                op_rows = list(csv.DictReader(file, delimiter=";"))
            self.assertEqual([row["Oper"] for row in op_rows], ["VFCZ", "O2CZ"])
            self.assertEqual(op_rows[0]["Poznamka"], common["note"])
            self.assertEqual(op_rows[0]["Stitky"], "uvnitř | externí anténa")
            self.assertEqual(op_rows[0]["X_px"], "140,75")
            latitude = float(op_rows[0]["Lat_WGS84"].replace(",", "."))
            longitude = float(op_rows[0]["Lon_WGS84"].replace(",", "."))
            x, y = Calibration(refs, 400, 300).pixel(latitude, longitude)
            self.assertAlmostEqual(x, common["x"], places=2)
            self.assertAlmostEqual(y, common["y"], places=2)
            with (target / "WiFi.csv").open(encoding="utf-8-sig", newline="") as file:
                wifi_rows = list(csv.DictReader(file, delimiter=";"))
            self.assertEqual(wifi_rows[0]["RSSI"], "-67")
            self.assertEqual(wifi_rows[0]["NetSpot_X"], "12,25")
            self.assertEqual(wifi_rows[1]["Poloha"], "Bez polohy")
            self.assertEqual(wifi_rows[1]["Zdroj_dostupny"], "Ne")
            self.assertEqual(wifi_rows[1]["Lat_WGS84"], "")
            second, _ = save_location_csv(Path(work), location, items, refs)
            self.assertNotEqual(target, second)

            floor = dict(location, name="Patro")
            placed, _ = export_rows(items)
            for modes, expected_counts in [(("BASIC", "OPR"), {"BASIC": 1, "OPR": 2}), (("WiFi",), {"WiFi": 2})]:
                with self.subTest(modes=modes):
                    target, counts = save_location_csv(Path(work), location, [], refs,
                                                       [(floor, items, refs)], modes=modes)
                    self.assertEqual(dict(counts), expected_counts)
                    self.assertEqual({file.name for file in target.iterdir()}, {f"{mode}.csv" for mode in modes})
                    selected, excluded = export_rows(items, modes)
                    self.assertEqual([item["mode"] for item in selected], list(modes))
                    self.assertEqual(dict(excluded), {"Mimo podklad": 1} if "WiFi" in modes else {})
                    html = render_html(location, [], [(floor, placed)], modes=modes)
                    base_map, floor_map = json.loads(re.search(r'id="map-data">(.*?)</script>', html).group(1))["maps"]
                    self.assertEqual(base_map["points"], [])
                    self.assertEqual(set(base_map["metrics"]), set(modes))
                    self.assertEqual([item["mode"] for item in floor_map["points"][0]["measurements"]], list(modes))
