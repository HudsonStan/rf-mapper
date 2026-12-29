import unittest
from unittest.mock import patch

from PySide6.QtCore import QBuffer, QIODevice, QPointF, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from iotmap.editor import CalibrationDialog


class CalibrationViewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def open_dialog(self):
        image = QImage(600, 400, QImage.Format.Format_RGB32)
        image.fill(QColor("#cbad79"))
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        self.assertTrue(image.save(buffer, "PNG"))
        location = {"name": "Test", "image": bytes(buffer.data()), "width": 600, "height": 400}
        dialog = CalibrationDialog(None, location, [])
        self.addCleanup(dialog.close)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        dialog.show()
        self.app.setActiveWindow(dialog)
        self.app.processEvents()
        return dialog

    def test_map_stays_visible_when_reference_points_are_added_or_moved(self):
        dialog = self.open_dialog()
        view = dialog.map

        def verify_background():
            viewport = view.viewport().grab().toImage()
            probe = view.mapFromScene(QPointF(450, 305)) * viewport.devicePixelRatio()
            self.assertEqual(viewport.pixelColor(probe).name(), "#cbad79")

        verify_background()
        references = [(0, 100, 120), (1, 295, 120), (2, 100, 250), (0, 130, 105)]
        for row, x, y in references:
            with self.subTest(row=row, x=x, y=y):
                dialog.table.setCurrentCell(row, 0)
                pixel = view.mapFromScene(QPointF(x, y))
                QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pixel)
                self.app.processEvents()
                self.assertAlmostEqual(float(dialog.table.item(row, 0).text()), x, delta=2)
                self.assertAlmostEqual(float(dialog.table.item(row, 1).text()), y, delta=2)
                verify_background()

    def test_paste_coordinates_after_click_fills_the_selected_reference(self):
        dialog = self.open_dialog()
        dialog.table.setCurrentCell(1, 0)
        pixel = dialog.map.mapFromScene(QPointF(120, 110))
        QTest.mouseClick(dialog.map.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pixel)
        self.assertIs(self.app.focusWidget(), dialog.table)
        self.assertEqual(dialog.table.currentRow(), 1)

        with patch.object(QApplication, "clipboard") as clipboard:
            clipboard.return_value.text.return_value = "50.1234567N, 15.7654321E"
            QTest.keyClick(dialog.table, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
            self.assertEqual(dialog.table.item(1, 2).text(), "50.1234567")
            self.assertEqual(dialog.table.item(1, 3).text(), "15.7654321")
            self.assertEqual(dialog.table.item(0, 2).text(), "")

            clipboard.return_value.text.return_value = "91N, 15E"
            QTest.keyClick(dialog.table, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
            self.assertEqual(dialog.table.item(1, 2).text(), "50.1234567")
            self.assertEqual(dialog.table.item(1, 3).text(), "15.7654321")
            self.assertIn("out of range", dialog.paste_status.text())

            clipboard.return_value.text.return_value = "50.5S, 15.25W"
            QTest.keyClick(dialog.table, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
            self.assertEqual(dialog.table.item(1, 2).text(), "-50.5")
            self.assertEqual(dialog.table.item(1, 3).text(), "-15.25")
