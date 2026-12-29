import json
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QRadioButton, QCheckBox, QDialog, QDialogButtonBox

from iotmap.editor import Editor, coordinate_cell
from iotmap.geo import Reference
from iotmap.store import Store


class CoordinateColumnTest(unittest.TestCase):
    def test_missing_coordinates(self):
        for position in ("manual", "wifi"):
            row = dict(position=position, lat=50, lon=15)
            self.assertEqual(coordinate_cell(row, None)[0], "—")
        self.assertEqual(coordinate_cell(dict(position=None, lat=0, lon=0), None)[0], "—")

    def open_editor(self):
        self.app = QApplication.instance() or QApplication([])
        store = Store(Path(":memory:"))
        self.addCleanup(store.close)
        location = store.add_location("Test", "test.png", b"", 200, 200)
        store.save_calibration(location, [Reference(10, 10, 50, 15), Reference(110, 10, 50, 15.01),
                                          Reference(10, 110, 49.99, 15)])
        data = dict(mode="BASIC", date="2026-12-27", time="12:00:00", lat=50, lon=15)
        with store.db:
            store.db.execute("INSERT INTO sources(id, path, digest) VALUES (1, 'IoT/a.csv', 'test')")
            store.db.execute("INSERT INTO measurements VALUES (1, 1, 1, ?)", (json.dumps(data),))
        with patch.object(Editor, "refresh_sources"):
            editor = Editor(store, Path("."))
        self.addCleanup(editor.close)
        editor.tabs.setCurrentIndex(0)
        self.assertEqual(editor.table.item(0, 3).text(), "50.000000, 15.000000")
        store.attach(location, [1])
        editor.reload_rows()
        editor.tabs.setCurrentIndex(1)
        return editor

    def test_combined_input_filter(self):
        editor = self.open_editor()
        basic = editor.rows[0]
        editor.rows.extend([dict(basic, id=2, mode="OPR"),
                            dict(basic, id=3, mode="WiFi", wifi={"sample": 1})])
        for mode, expected in [("BASIC+OPR", {1, 2}), ("WiFi", {3}), ("BASIC", {1}),
                               ("OPR", {2}), ("", {1, 2, 3})]:
            editor.mode.setCurrentIndex(editor.mode.findData(mode))
            self.assertEqual({editor.table.item(i, 0).data(Qt.ItemDataRole.UserRole)
                              for i in range(editor.table.rowCount())}, expected)

    def test_calibration_icon_and_export_override(self):
        editor = self.open_editor()
        item = editor.locations.currentItem()
        self.assertIn("Calibrated", item.toolTip())
        icon = item.icon().cacheKey()
        editor.store.replace_floor_image(editor.location_id, "new.png", b"", 201, 201)
        editor.select_floor()
        self.assertNotEqual(item.icon().cacheKey(), icon)
        self.assertIn("Not calibrated", item.toolTip())
        self.assertFalse(editor.calibration_warning.isHidden())
        self.assertIn("Calibrate the main map", editor.calibration_warning.text())

        def proceed(dialog):
            buttons = dialog.findChild(QDialogButtonBox)
            ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
            self.assertEqual(ok.text(), "Continue without calibration")
            ok.click()
            return dialog.result()

        with patch.object(QDialog, "exec", proceed):
            self.assertTrue(editor.choose_export_modes("Export HTML")[0])
        editor.store.save_calibration(editor.location_id, [
            Reference(10, 10, 50, 15), Reference(110, 10, 50, 15.01), Reference(10, 110, 49.99, 15)])
        editor.update_calibration_label(editor.store.location(editor.location_id))
        self.assertEqual(item.icon().cacheKey(), icon)
        self.assertEqual(editor.calibration_state.text(), "Calibrated")
        self.assertTrue(editor.calibration_warning.isHidden())

    def test_move_and_restore_gps(self):
        editor = self.open_editor()
        editor.move_point(editor.rows[0]["point_id"], 110, 10)
        self.assertEqual(editor.table.item(0, 3).text(), "50.000000, 15.010000")
        editor.table.selectRow(0)
        editor.use_gps()
        self.assertEqual(editor.table.item(0, 3).text(), "50.000000, 15.000000")

    def test_paste_only_changes_map_position(self):
        editor = self.open_editor()
        editor.table.selectRow(0)
        with patch.object(QApplication, "clipboard") as clipboard:
            clipboard.return_value.text.return_value = "49.99N, 15E"
            editor.paste_gps_button.click()
            self.assertEqual(editor.table.item(0, 3).text(), "49.990000, 15.000000")
            self.assertEqual(editor.rows[0]["position"], "manual")
            for value in ("invalid", "25, 30"):
                clipboard.return_value.text.return_value = value
                editor.paste_gps()
                self.assertEqual(editor.table.item(0, 3).text(), "49.990000, 15.000000")
            editor.use_gps()
            self.assertEqual(editor.table.item(0, 3).text(), "50.000000, 15.000000")

    def test_time_order_in_location(self):
        editor = self.open_editor()
        editor.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        editor.show()
        self.app.processEvents()
        row = editor.rows[0]
        editor.rows.extend([
            dict(row, id=2, date="2026-12-26", time="23:59:59"),
            dict(row, id=3, date="", time="", mode="WiFi", wifi={"sample": 1}),
            dict(row, id=4, time="12:00:00.001"),
            dict(row, id=5, time="00:00:00"),
        ])
        editor.refill_table()
        table = editor.table
        table.selectRow(0)
        header = table.horizontalHeader()
        for expected in ([2, 5, 1, 4, 3], [4, 1, 5, 2, 3], [1, 2, 3, 4, 5]):
            position = QPoint(header.sectionViewportPosition(1) + 10, header.height() // 2)
            QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton, pos=position)
            editor.refill_table()
            self.assertEqual([table.item(i, 0).data(Qt.ItemDataRole.UserRole) for i in range(5)], expected)
            self.assertEqual(editor.selected_ids(), [1])

    def test_input_order_is_independent(self):
        editor = self.open_editor()
        row = editor.rows[0]
        editor.rows.extend([dict(row, id=2, assigned=None), dict(row, id=3, assigned=None, time="01:00:00")])
        editor.tabs.setCurrentIndex(0)
        header = editor.table.horizontalHeader()
        header.sectionClicked.emit(1)
        self.assertEqual(editor.table.item(0, 1).text(), "2026-12-27 01:00:00")
        editor.tabs.setCurrentIndex(1)
        self.assertTrue(editor.table.horizontalHeaderItem(1).text().endswith("↕"))
        editor.tabs.setCurrentIndex(0)
        self.assertTrue(editor.table.horizontalHeaderItem(1).text().endswith("↑"))
        header.sectionClicked.emit(1)
        self.assertEqual(editor.table.item(0, 1).text(), "2026-12-27 12:00:00")
        header.sectionClicked.emit(1)
        self.assertTrue(editor.table.horizontalHeaderItem(1).text().endswith("↕"))

    def open_tag_editor(self):
        editor = self.open_editor()
        store = editor.store
        with store.db:
            for number in (2, 3):
                store.db.execute("INSERT INTO measurements SELECT ?, source_id, ?, payload FROM measurements WHERE id=1",
                                 (number, number))
        store.attach(editor.map_id, [2, 3])
        store.annotate(editor.map_id, [1], "A", ["uvnitř"])
        store.annotate(editor.map_id, [2], "B", ["ve skříni"])
        editor.reload_rows()
        return editor

    def test_paste_joins_existing_gps_point_and_updates_filtered_count(self):
        editor = self.open_tag_editor()
        target = editor.rows[0]["point_id"]
        editor.store.place(editor.map_id, [2, 3], 70, 80)
        editor.reload_rows()
        editor.tag_actions["ve skříni"].trigger()
        editor.select_measurements([2])
        with patch.object(QApplication, "clipboard") as clipboard:
            clipboard.return_value.text.return_value = "50.000000, 15.000000"
            editor.paste_gps()
        self.assertEqual(editor.rows[1]["point_id"], target)
        self.assertEqual(editor.rows[0]["position"], "gps")
        self.assertEqual(editor.rows[1]["position"], "manual")
        self.assertNotEqual(editor.rows[2]["point_id"], target)
        self.assertEqual(len(editor.map.markers), 1)
        self.assertFalse(editor.map.markers[0].childItems())
        editor.clear_tag_filter()
        marker = next(m for m in editor.map.markers if m.data(0) == target)
        self.assertEqual(marker.childItems()[0].text(), "2")
        editor.select_point(target)
        self.assertEqual(set(editor.selected_ids()), {1, 2})

    def test_paste_joins_manual_point_from_displayed_coordinates(self):
        editor = self.open_tag_editor()
        editor.store.place(editor.map_id, [1], 68.1234, 71.9876)
        editor.reload_rows()
        target = editor.rows[0]["point_id"]
        editor.select_measurements([2, 3])
        with patch.object(QApplication, "clipboard") as clipboard:
            clipboard.return_value.text.return_value = editor.table.item(0, 3).text()
            editor.paste_gps()
            editor.reload_rows()
            self.assertEqual({row["point_id"] for row in editor.rows}, {target})
            self.assertEqual(editor.map.markers[0].childItems()[0].text(), "3")
            editor.select_measurements([3])
            lat, lon = editor.calibration.gps(68.1234, 71.9876)
            clipboard.return_value.text.return_value = f"{lat + 0.000002:.8f}, {lon:.8f}"
            editor.paste_gps()
            self.assertNotEqual(editor.rows[2]["point_id"], target)

    def test_repaste_repairs_overlapping_points(self):
        editor = self.open_tag_editor()
        editor.store.place(editor.map_id, [1], 60, 75)
        editor.store.place(editor.map_id, [2], 60, 75)
        editor.reload_rows()
        target = editor.rows[1]["point_id"]
        editor.select_measurements([1])
        with patch.object(QApplication, "clipboard") as clipboard:
            clipboard.return_value.text.return_value = editor.table.item(1, 3).text()
            editor.paste_gps()
        self.assertEqual(editor.rows[0]["point_id"], target)
        self.assertEqual(len(editor.map.markers), 2)

    def test_map_filters_shared_points_and_preserves_filters_on_click(self):
        editor = self.open_tag_editor()
        editor.store.place(editor.map_id, [1, 2], 80, 90)
        editor.reload_rows()
        self.assertEqual(len(editor.map.markers), 2)
        editor.tag_actions["uvnitř"].trigger()
        self.assertEqual(len(editor.map.markers), 1)
        marker = editor.map.markers[0]
        self.assertEqual(len(marker.toolTip().splitlines()), 1)
        editor.map.point_selected.emit(marker.data(0))
        self.assertEqual(editor.selected_ids(), [1])
        self.assertTrue(marker.highlighted)
        self.assertTrue(editor.tag_actions["uvnitř"].isChecked())
        editor.tag_actions["ve skříni"].trigger()
        self.assertEqual(len(editor.map.markers[0].toolTip().splitlines()), 2)
        self.assertTrue(editor.map.markers[0].highlighted)
        editor.unplaced.setChecked(True)
        self.assertFalse(editor.map.markers)
        editor.tabs.setCurrentIndex(0)
        self.assertEqual(len(editor.map.markers), 2)

    def test_row_click_highlights_and_reveals_point(self):
        editor = self.open_tag_editor()
        editor.store.place(editor.map_id, [2], 170, 170)
        editor.reload_rows()
        editor.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        editor.show()
        self.app.processEvents()
        view = editor.map
        view.scene().setSceneRect(0, 0, 200, 200)
        view.scale(12, 12)
        view.centerOn(0, 0)
        table = editor.table
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton,
                         pos=table.visualItemRect(table.item(1, 1)).center())
        self.app.processEvents()
        selected = [marker for marker in view.markers if marker.highlighted]
        self.assertEqual(len(selected), 1)
        center = view.mapFromScene(selected[0].pos())
        self.assertTrue(view.viewport().rect().contains(center))
        self.assertEqual(selected[0].data(0), editor.rows[1]["point_id"])
        image = view.viewport().grab().toImage()
        self.assertEqual(image.pixelColor((center + QPoint(11, 0)) * image.devicePixelRatio()).name(), "#e55200")
        table.selectAll()
        self.assertTrue(all(marker.highlighted for marker in view.markers))
        table.clearSelection()
        self.assertFalse(any(marker.highlighted for marker in view.markers))

    def test_environment_switch(self):
        editor = self.open_tag_editor()
        editor.rows[2]["results"] = []
        editor.select_measurements([3])
        self.assertFalse(editor.remove_tags_button.isEnabled())

        def choose(dialog, initial, target):
            buttons = {b.text(): b for b in dialog.findChildren(QRadioButton)}
            self.assertEqual([k for k, b in buttons.items() if b.isChecked()], [initial])
            buttons[target].click()
            buttons[target].click()
            self.assertEqual([k for k, b in buttons.items() if b.isChecked()], [target])
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()
            return dialog.result()

        with patch.object(QDialog, "exec", lambda d: choose(d, "outdoors", "indoors")):
            editor.edit_note()
        self.assertEqual(editor.rows[2]["tags"], ["uvnitř"])
        editor.select_measurements([1, 2])
        with patch.object(QDialog, "exec", lambda d: choose(d, "No change", "outdoors")):
            editor.edit_note()
        self.assertEqual([r["tags"] for r in editor.rows], [["venku"], ["venku", "ve skříni"], ["uvnitř"]])

    def test_legacy_environments_and_bulk_preservation(self):
        editor = self.open_tag_editor()
        store = editor.store
        with store.db:
            store.db.executemany("UPDATE assignments SET tags = ? WHERE measurement_id = ?",
                                 [(json.dumps(["venku", "uvnitř"]), 1), ("[]", 2)])
        editor.reload_rows()
        self.assertEqual([r["tags"] for r in editor.rows], [["uvnitř"], ["venku"], ["venku"]])
        store.change_tags(editor.map_id, [1, 2], ["v autě"])
        store.change_tags(editor.map_id, [1, 2], ["uvnitř", "venku"], remove=True)
        editor.reload_rows()
        self.assertEqual([r["tags"] for r in editor.rows],
                         [["uvnitř", "v autě"], ["venku", "v autě"], ["venku"]])

    def test_bulk_tags_preserve_notes_and_selection(self):
        editor = self.open_tag_editor()
        editor.select_measurements([1, 2])
        self.assertEqual(editor.note_button.text(), "Set tags…")

        def choose_tags(dialog):
            for box in dialog.findChildren(QRadioButton) + dialog.findChildren(QCheckBox):
                if box.text() in ("indoors", "external antenna"):
                    box.click()
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()
            return dialog.result()

        with patch.object(QDialog, "exec", choose_tags):
            editor.note_button.click()
            editor.note_button.click()
        self.assertEqual(set(editor.selected_ids()), {1, 2})
        self.assertEqual([(r["note"], r["tags"]) for r in editor.rows],
                         [("A", ["uvnitř", "externí anténa"]),
                          ("B", ["uvnitř", "ve skříni", "externí anténa"]), ("", ["venku"])])

    def test_tag_filter(self):
        editor = self.open_tag_editor()
        def ids():
            return [editor.table.item(i, 0).data(Qt.ItemDataRole.UserRole)
                    for i in range(editor.table.rowCount())]
        editor.tag_actions["uvnitř"].trigger()
        self.assertEqual(ids(), [1])
        editor.tag_actions["ve skříni"].trigger()
        self.assertEqual(ids(), [1, 2])
        editor.unplaced.setChecked(True)
        self.assertEqual(ids(), [])
        editor.unplaced.setChecked(False)
        editor.tag_filter.menu().actions()[0].trigger()
        self.assertEqual(ids(), [1, 2, 3])
        editor.tag_actions["venku"].trigger()
        self.assertEqual(ids(), [2, 3])
        editor.rows.append(dict(editor.rows[0], assigned=None, id=4))
        editor.tabs.setCurrentIndex(0)
        self.assertEqual(ids(), [4])
        editor.tabs.setCurrentIndex(1)
        self.assertEqual(ids(), [2, 3])

    def test_remove_tags_with_filter(self):
        editor = self.open_tag_editor()
        editor.store.change_tags(editor.map_id, [1, 2, 3], ["externí anténa"])
        editor.reload_rows()
        editor.tag_actions["externí anténa"].trigger()
        editor.select_measurements([1, 2])
        def remove_antenna(dialog):
            for box in dialog.findChildren(QCheckBox):
                if box.text() == "external antenna":
                    box.click()
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()
            return dialog.result()
        with patch.object(QDialog, "exec", return_value=QDialog.DialogCode.Rejected):
            editor.remove_tags_button.click()
        self.assertEqual(editor.table.rowCount(), 3)
        with patch.object(QDialog, "exec", remove_antenna):
            editor.remove_tags_button.click()
        self.assertEqual(editor.table.rowCount(), 1)
        self.assertEqual(editor.selected_ids(), [])
        self.assertEqual([(r["note"], r["tags"]) for r in editor.rows],
                         [("A", ["uvnitř"]), ("B", ["venku", "ve skříni"]), ("", ["venku", "externí anténa"])])

    def test_date_and_coordinates_fit_even_with_long_filename(self):
        editor = self.open_editor()
        table = editor.table
        editor.rows[0].update(path="IoT/" + "long-name-" * 12 + ".csv")
        editor.rows.append(dict(editor.rows[0], id=2, time="23:59:58.123456", lat=-50.123457, lon=-115.765432))
        editor.refill_table()
        for width in (570, 420, 320, 900):
            table.viewport().resize(width, 200)
            table.fit_columns()
            for col in (1, 3):
                self.assertGreaterEqual(table.columnWidth(col), table.sizeHintForColumn(col) + 10)
                self.assertGreater(table.columnWidth(col), table.fontMetrics().horizontalAdvance(table.item(1, col).text()))

    def test_filename_keeps_priority_over_position(self):
        table = self.open_editor().table
        header = table.horizontalHeader()
        minimum = [header.sectionSizeHint(i) for i in range(4)]
        table.content_widths = [width + 50 for width in minimum]
        for space in (25, 100, 125, 175, 200):
            table.viewport().resize(sum(minimum) + space, 200)
            table.fit_columns()
            self.assertEqual([table.columnWidth(i) - minimum[i] for i in range(4)],
                             [min(50, max(0, space - 100)), 50, max(0, space - 150), 50])
