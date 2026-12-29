import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from iotmap.data_export import save_data_export
from iotmap.editor import Editor
from iotmap.store import Store


class DataExportTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "data.zip"
        self.store = Store(Path(":memory:"))
        self.addCleanup(self.store.close)

    def test_complete_snapshot(self):
        store = self.store
        main = store.add_location("Žďár", "a.png", b"\x89PNGabc", 100, 100)
        floor = store.add_floor(main, main, "Patro")
        store.add_location("Prázdná", "b.png", b"\x89PNGxyz", 10, 10)
        store.rename_floor(main, main, "Přízemí")
        pairs = [[0, 0, 1, 1], [10, 0, 11, 1], [0, 10, 1, 11]]
        store.save_floor_alignment(floor, pairs, 75)
        store.set_setting("data_root", "data")
        store.db.executescript("""
            INSERT INTO sources VALUES (1,'a','hash',0);
            INSERT INTO measurements VALUES (1,1,1,'{"mode":"WiFi","wifi":{"map_key":"z"},"results":[{"values":{"RSSI":-60}}]}');
            INSERT INTO measurements VALUES (2,1,2,'{"mode":"OPR"}');
            INSERT INTO measurements VALUES (3,1,3,'{"mode":"BASIC"}');
            INSERT INTO wifi_maps VALUES (1,1,'z','Síť',X'FFD812',1.25);
            INSERT INTO wifi_alignments VALUES (2,1,'{"pairs":[],"overlay":40}');
            INSERT INTO points VALUES (1,2,4.25,8);
            INSERT INTO assignments VALUES (2,1,1,'manual','','číslo 1','["uvnitř"]');
            INSERT INTO assignments(location_id,measurement_id) VALUES (1,2);
        """)
        save_data_export(self.path, store)
        with ZipFile(self.path) as archive:
            self.assertIsNone(archive.testzip())
            tables = json.loads(archive.read("manifest.json"))["rows"]
            names = {r[0] for r in store.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertEqual(set(tables), names)
            for table, count in tables.items():
                actual = json.loads(archive.read(f"data/{table}.json"))
                expected = [dict(r) for r in store.db.execute(f"SELECT * FROM {table} ORDER BY rowid")]
                self.assertEqual(count, len(expected))
                for record in expected:
                    for field in ("refs", "tags", "pairs", "payload"):
                        if field in record:
                            record[field] = json.loads(record[field])
                for record in actual:
                    if "image" in record:
                        record["image"] = archive.read(record["image"])
                self.assertEqual(actual, expected)

    def test_failure_preserves_previous_file(self):
        self.path.write_bytes(b"old")
        with patch.object(ZipFile, "writestr", side_effect=OSError), self.assertRaises(OSError):
            save_data_export(self.path, self.store)
        self.assertEqual(self.path.read_bytes(), b"old")
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertFalse(self.store.db.in_transaction)

    def test_button_without_location(self):
        self.app = QApplication.instance() or QApplication([])
        self.store.set_setting("skip_initial_location_import", "1")
        with patch.object(Editor, "refresh_sources"):
            editor = Editor(self.store, self.path.parent)
        self.addCleanup(editor.close)
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.path), "")), \
                patch.object(QMessageBox, "warning") as warning:
            editor.opt_out_button.click()
            warning.assert_not_called()
        with ZipFile(self.path) as archive:
            self.assertEqual(json.loads(archive.read("data/locations.json")), [])
