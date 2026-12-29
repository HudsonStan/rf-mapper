from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QMessageBox

from iotmap.editor import Editor
from iotmap.store import Store

from iotmap.pdf_report import Report, analyze, save_pdf, wifi_counts


def sample(point, *signals, mode="OPR"):
    return dict(point_id=point, x=10, y=10, date="2026-12-22", mode=mode,
                results=[dict(oper="VFCZ", rat="LTE-M", values={"RSRP": v, "RSSI": v})
                         for v in signals])


class PdfReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        image = QImage(100, 100, QImage.Format.Format_RGB32)
        image.fill(0xffffff)
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, "PNG")
        cls.bg = dict(name="Přízemí", width=100, height=100, image=bytes(buffer.data()))

    def test_editor_exports_from_database_without_input_directory(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            source = root / "IoT" / "BASIC_1.csv"
            source.parent.mkdir()
            source.write_bytes(b"Date,Time,TesterID,Lat,Lon,Oper,RAT,BAND,RSRP\n"
                               b"2026-12-22,09:00:00,test,,,VFCZ,LTE-M,20,-90\n")
            db = root / "test.sqlite3"
            with closing(Store(db)) as store:
                location = store.add_location("Test", "test.png", self.bg["image"], 100, 100)
                self.assertEqual(store.refresh_sources(root), (1, []))
            with closing(Store(db)) as store:
                editor = Editor(store, root / "missing")
                try:
                    self.assertFalse(editor.rows[0]["available"])
                    self.assertEqual(editor.table.rowCount(), 1)
                    store.attach(location, [1])
                    store.place(location, [1], 10, 20)
                    store.annotate(location, [1], "offline-test-note", ["venku"])
                    editor.reload_rows()
                    editor.tabs.setCurrentIndex(1)
                    self.assertIn(editor.table.item(0, 2).text(), ("Manual", "Ruční"))
                    for suffix in (".html", ".pdf"):
                        target = root / ("map" + suffix)
                        with (
                            patch.object(editor, "choose_export_modes", return_value=(["BASIC"], False)),
                            patch.object(editor, "refresh_sources", side_effect=AssertionError),
                            patch("iotmap.editor.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes),
                            patch("iotmap.editor.QMessageBox.information", side_effect=AssertionError),
                            patch("iotmap.editor.QMessageBox.warning", side_effect=AssertionError),
                            patch("iotmap.editor.QFileDialog.getSaveFileName", return_value=(str(target), "")),
                            patch("iotmap.editor.QDesktopServices.openUrl"),
                        ):
                            editor._export_map(pdf=suffix == ".pdf")
                        self.assertIn(b"%PDF-" if suffix == ".pdf" else b"offline-test-note", target.read_bytes())
                    store.refresh_sources(root)
                    row, = store.measurement_rows(location)
                    self.assertTrue(row["available"])
                    self.assertEqual((row["note"], row["x"], row["y"]), ("offline-test-note", 10, 20))
                finally:
                    editor.close()

    def test_strongest_per_scan_then_median_by_point_and_network(self):
        points, rows = analyze("Patro", [sample(5, -127, -120), sample(5, -100),
                                         sample(5, -76, mode="WiFi"), sample(6, None),
                                         sample(7, -75, mode="WiFi")])
        self.assertEqual(len(points), 3)
        self.assertEqual(rows[0].signal, -110)
        self.assertEqual([r.state for r in rows], ["Pokles", "Slabý", "Bez hodnoty", "V limitu"])

    def test_multiple_floors_missing_values_dense_map_and_long_table(self):
        with tempfile.TemporaryDirectory() as work:
            target = Path(work) / "měření.pdf"
            items = [dict(sample(i, None), x=5+i%6*15, y=5+i//6*15) for i in range(25)]
            items.append(sample(26))
            items[-1].update(x=5, y=5)
            with patch.object(Report, "start", autospec=True, side_effect=Report.start) as pages:
                save_pdf(target, self.bg, items, [(dict(self.bg, name="Patro"), [])],
                         excluded={"Bez polohy": 1}, modes=["OPR"])
            titles = [call.args[1] for call in pages.call_args_list]
            self.assertEqual(titles.count("Vodafone · LTE-M · OPR"), 1)
            self.assertNotIn("Floor", titles)
            self.assertTrue(any("continued" in title for title in titles))
            data = target.read_bytes()
            self.assertTrue(data.startswith(b"%PDF-"))
            self.assertTrue(data.rstrip().endswith(b"%%EOF"))

    def test_ssids_and_all_scanned_positions(self):
        first = sample(1, -92, -83, -45, mode="WiFi")
        for cell, name in zip(first["results"], ["Office", "Office", "Guest"]):
            cell["cell"] = {"SSID": name}
        items = [first, sample(2, mode="WiFi")]
        self.assertEqual(wifi_counts(items), [("Guest", 1), ("Office", 1)])
        points, readings = analyze("1", items, ["Office"])
        self.assertEqual(len(points), 2)
        self.assertEqual([r.signal for r in readings], [-83, None])
        self.assertEqual([r.state for r in readings], ["Slabý", "Bez hodnoty"])
        self.assertEqual({r.network for r in readings}, {"WiFi · Office"})

    def test_distinct_maps_for_operator_technology_and_ssid(self):
        mobile = sample(1, -90, -120)
        mobile["results"][1].update(oper="O2CZ", rat="NB-IoT")
        wifi = sample(1, -80, -59, mode="WiFi")
        for cell, name in zip(wifi["results"], ["Office", "Guest"]):
            cell["cell"] = {"SSID": name}
        with tempfile.TemporaryDirectory() as work, patch.object(
                Report, "start", autospec=True, side_effect=Report.start) as pages:
            save_pdf(Path(work)/"nets.pdf", self.bg, [mobile, wifi], [], excluded={}, modes=["OPR", "WiFi"])
        captions = {call.args[1]: call.args[2] for call in pages.call_args_list}
        for name in ["O2 · NB-IoT · OPR", "Vodafone · LTE-M · OPR"]:
            self.assertIn("RSRP", captions[name])
        for name in ["WiFi · Office", "WiFi · Guest"]:
            self.assertIn("RSSI", captions[name])

    def test_invalid_map_preserves_original(self):
        with tempfile.TemporaryDirectory() as work:
            target = Path(work) / "report.pdf"
            target.write_bytes(b"original")
            with self.assertRaises(ValueError):
                save_pdf(target, dict(self.bg, image=b""), [sample(1, -101)], [],
                         excluded={}, modes=["OPR"])
            self.assertEqual(target.read_bytes(), b"original")
