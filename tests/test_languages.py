import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QDialogButtonBox
from iotmap.editor import Editor
from iotmap.export import render_html
from iotmap.i18n import language, set_language, tr
from iotmap.store import Store


class LanguageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        set_language("en")

    def test_default_and_translation(self):
        set_language("unsupported")
        self.assertEqual(language(), "en")
        self.assertEqual(tr("Lokality"), "Locations")
        set_language("cs")
        self.assertEqual(tr("Lokality"), "Lokality")
        cancel = QDialogButtonBox.StandardButton.Cancel
        box = QDialogButtonBox(cancel)
        self.assertEqual(box.button(cancel).text().replace("&", ""), "Zrušit")

    @patch("iotmap.i18n.preferences")
    def test_switch_preserves_data_and_selection(self, settings):
        store = Store(Path(":memory:"))
        self.addCleanup(store.close)
        location = store.add_location("Podklad", "map.png", b"", 200, 200)
        data = dict(mode="BASIC", date="2026-12-27", time="12:00:00", lat=50, lon=15)
        with store.db:
            store.db.execute("INSERT INTO sources(id, path, digest) VALUES (1, 'IoT/a.csv', 'x')")
            store.db.execute("INSERT INTO measurements VALUES (1, 1, 1, ?)", (json.dumps(data),))
        store.attach(location, [1])
        store.annotate(location, [1], "Poznámka", ["uvnitř", "v autě"])
        with patch.object(Editor, "refresh_sources"):
            editor = Editor(store, Path("."))
        self.addCleanup(editor.close)
        editor.tabs.setCurrentIndex(1)
        editor.tag_actions["uvnitř"].trigger()
        editor.select_measurements([1])
        editor.begin_place()
        self.assertEqual(editor.floor.currentText(), "Main map")
        for code, tab, tag in [("cs", "V lokalitě", "uvnitř"), ("en", "At location", "indoors")]:
            editor.language_box.setCurrentIndex(editor.language_box.findData(code))
            self.app.processEvents()
            settings.return_value.setValue.assert_called_with("language", code)
            self.assertEqual(editor.tabs.tabText(1), tab)
            self.assertEqual(editor.tag_filter.text(), tag)
            self.assertEqual(editor.map_id, location)
            self.assertEqual(editor.map_title.text(), "Podklad")
            self.assertEqual(editor.selected_ids(), [1])
            self.assertEqual(editor.to_place, [1])
            self.assertEqual(editor.rows[0]["note"], "Poznámka")
            self.assertEqual(editor.rows[0]["tags"], ["uvnitř", "v autě"])

    def test_export_language_and_verbatim_names(self):
        for code in ("cs", "en"):
            set_language(code)
            html = render_html(dict(name="Měření", floor_name="Podklad", width=5, height=5, image=b""), [])
            payload = json.loads(re.search(r'id="map-data">(.*?)</script>', html)[1])
            self.assertIn(f'<html lang="{code}">', html)
            self.assertEqual(payload["language"], code)
            self.assertEqual(payload["location"], "Měření")
            self.assertEqual(payload["maps"][0]["label"], "Podklad")
            self.assertEqual(payload["tagLabels"]["uvnitř"], "indoors")
