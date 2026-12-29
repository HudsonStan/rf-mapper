import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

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
