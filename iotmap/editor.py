from .i18n import LANGUAGES, language, preferences, set_language, tr
import argparse
import sqlite3
import sys
from datetime import datetime
from itertools import chain
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QItemSelectionModel, QSize, QStandardPaths, Qt, QUrl
from PySide6.QtGui import (
    QAction, QColor, QDesktopServices, QIcon, QImage, QImageReader, QKeySequence, QPainter,
    QPainterPath, QPen, QPixmap, QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QRadioButton, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QListWidget,
    QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTabBar, QTableWidget,
    QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from . import APP_NAME, LICENSE_FILE, __version__
from .csv_export import export_name, save_location_csv
from .data_export import save_data_export
from .export import export_rows, flatten_floors, project_rows, save_html
from .geo import Calibration, ImageAlignment, Reference, parse_coordinate_pair, valid_gps
from .map_view import MapView
from .measurements import ENVIRONMENTS, OPERATORS, OPTIONAL_TAGS, TAGS
from .pdf_report import save_pdf
from .wifi import wifi_counts
from .store import Store
from .wifi_alignment import FloorAlignmentDialog, WifiAlignmentDialog
from .plans import floor_plan, load_plans


STYLE = """
QMainWindow, QDialog { background: #f3f6f1; color: #172a25; }
QWidget#bar { background: #12392f; }
QLabel#brand { color: #ffffff; font-size: 21px; font-weight: 650; }
QLabel#where { color: #d7e8df; }
QLabel#section { color: #172a25; font-size: 16px; font-weight: 650; }
QLabel#muted { color: #51645c; }
QPushButton, QComboBox, QToolButton { color: #172a25; background: #ffffff; border: 1px solid #cbd9cf;
    border-radius: 6px; padding: 6px 9px; }
QPushButton:hover, QToolButton:hover { background: #e6f2e9; border-color: #60957d; }
QPushButton:disabled, QToolButton:disabled { background: #edf0ec; color: #69756e; border-color: #e0e6df; }
QPushButton#primary { color: #ffffff; background: #216853; border-color: #216853; font-weight: 650; }
QPushButton#primary:hover { background: #18503f; }
QPushButton#primary:disabled { background: #e3ebe5; border-color: #d7e2db; color: #69756e; }
QListWidget, QTableWidget, QGraphicsView, QPlainTextEdit { background: #ffffff;
    border: 1px solid #d3ded7; border-radius: 6px; color: #172a25;
    selection-background-color: #cee6d7; selection-color: #142a21; }
QListWidget#locations::item { padding: 1px 8px; }
QHeaderView::section { border: 0; border-bottom: 1px solid #d3ded7; background: #eef4ef; padding: 6px; }
QTabBar::tab { background: #e9efe9; border: 1px solid #d3ded7; padding: 7px 14px; }
QTabBar::tab:selected { background: #ffffff; color: #154e3c; }
QSplitter::handle { background: #e5ece5; }
"""

EXPORT_MODES = {
    "NB-IoT / LTE-M a WiFi": ("BASIC", "OPR", "WiFi"),
    "Pouze NB-IoT / LTE-M": ("BASIC", "OPR"),
    "Pouze WiFi": ("WiFi",),
}


CALIBRATION_WARNING = (
    "QLabel { color: #862b0a; background: #fff0d6; border: 1px solid #d87c2a;"
    " border-radius: 4px; padding: 5px 8px; font-weight: bold; }"
)


def calibration_icon(calibrated):
    pixmap = QPixmap(48, 48)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#19764e" if calibrated else "#ac550c"))
    painter.drawEllipse(3, 3, 42, 42)
    painter.setPen(QPen(QColor("white"), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    if calibrated:
        painter.drawLine(13, 24, 21, 32)
        painter.drawLine(21, 32, 35, 16)
    else:
        painter.drawLine(24, 13, 24, 25)
        painter.drawPoint(24, 34)
    painter.end()
    return QIcon(pixmap)


def satellite_icon(has_gps):
    icon = QIcon()
    color = QColor("#175cb6" if has_gps else "#68717d")
    for size in (20, 40, 60):
        image = QPixmap(size, size)
        image.fill(Qt.GlobalColor.transparent)
        with QPainter(image) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(size / 24, size / 24)
            painter.translate(10, 10)
            painter.rotate(-38)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(-2, -4, 4, 8, 1, 1)
            painter.drawRect(-9, -3, 5, 6)
            painter.drawRect(4, -3, 5, 6)
            painter.drawRect(-4, -1, 8, 2)
            painter.setPen(QPen(color, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            waves = QPainterPath()
            waves.moveTo(-2, 6)
            waves.quadTo(0, 8, 2, 6)
            waves.moveTo(-4, 8)
            waves.quadTo(0, 12, 4, 8)
            painter.drawPath(waves)
            if not has_gps:
                painter.resetTransform()
                painter.scale(size / 24, size / 24)
                painter.setPen(QPen(QColor("#c62030"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(4, 4, 20, 20)
        icon.addPixmap(image)
    return icon


def button(label, action, primary=False):
    widget = QPushButton(label)
    widget.clicked.connect(action)
    if primary:
        widget.setObjectName("primary")
    return widget


def environment_switch(layout, current=None):
    row = QHBoxLayout()
    row.addWidget(QLabel(tr("Prostředí")))
    group = QButtonGroup(layout)
    choices = ENVIRONMENTS if current is not None else ("Beze změny", *ENVIRONMENTS)
    for name in choices:
        button = QRadioButton(tr(name))
        button.setProperty("tag", name)
        group.addButton(button)
        row.addWidget(button)
        button.setChecked(name == (current or "Beze změny"))
    row.addStretch()
    layout.addLayout(row)
    return group


def tag_box(tag):
    box = QCheckBox(tr(tag))
    box.setProperty("tag", tag)
    return box


def title(label):
    widget = QLabel(label)
    widget.setObjectName("section")
    return widget


def import_image(path):
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise ValueError(f"{path.name} · {reader.errorString()}")
    return png_image(image, path.name)


def png_image(image, name):
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if image.isNull() or not image.save(buffer, "PNG"):
        raise ValueError(tr("Obrázek „{}“ nelze načíst jako podklad.").format(name))
    return bytes(buffer.data()), image.width(), image.height()


class CalibrationDialog(QDialog):
    def __init__(self, parent, location, references):
        super().__init__(parent)
        self.setWindowTitle(tr("Kalibrace · {}").format(location['name']))
        self.resize(850, 685)
        self.location = location
        self.references = references
        layout = QVBoxLayout(self)
        hint = QLabel(tr("Vyber řádek, klikni na známé místo v mapě a vlož souřadnice pomocí Ctrl+V. Například 50.1234567N, 15.7654321E. Pro posun drž prostřední tlačítko myši."))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.map = MapView()
        self.map.set_image(location["image"])
        self.map.mode = "reference"
        self.map.picked.connect(self.pick)
        layout.addWidget(self.map, 1)
        tools = QHBoxLayout()
        tools.addWidget(button(tr("Celý podklad"), self.map.fit_image))
        self.paste_status = QLabel()
        self.paste_status.setWordWrap(True)
        tools.addWidget(self.paste_status, 1)
        layout.addLayout(tools)
        self.table = QTableWidget(3, 4)
        self.table.setHorizontalHeaderLabels(["X (px)", "Y (px)", tr("Zeměpisná šířka"), tr("Zeměpisná délka")])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setMaximumHeight(126)
        for row in range(3):
            ref = references[row] if row < len(references) else None
            for col, field in enumerate(("x", "y", "lat", "lon")):
                self.table.setItem(row, col, QTableWidgetItem(str(getattr(ref, field)) if ref else ""))
        self.table.setCurrentCell(0, 0)
        self.table.cellChanged.connect(self.mark_references)
        layout.addWidget(self.table)
        self.paste_shortcut = QShortcut(QKeySequence(QKeySequence.StandardKey.Paste), self)
        self.paste_shortcut.activated.connect(self.paste_coordinates)
        self.mark_references()
        controls = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        controls.button(QDialogButtonBox.StandardButton.Save).setText(tr("Uložit kalibraci"))
        controls.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Zrušit"))
        controls.accepted.connect(self.validate)
        controls.rejected.connect(self.reject)
        layout.addWidget(controls)

    def _value(self, row, col):
        return float(self.table.item(row, col).text().strip().replace(",", "."))

    def pick(self, x, y, _):
        row = max(0, self.table.currentRow())
        for col, value in enumerate((x, y)):
            self.table.item(row, col).setText(f"{value:.3f}")
        self.table.setCurrentCell(row, 2)
        self.table.setFocus(Qt.FocusReason.OtherFocusReason)
        self.paste_status.clear()

    def paste_coordinates(self):
        try:
            lat, lon = parse_coordinate_pair(QApplication.clipboard().text())
        except ValueError as error:
            self.paste_status.setText(str(error))
            return
        row = max(0, self.table.currentRow())
        for col, value in enumerate((lat, lon), start=2):
            self.table.item(row, col).setText(str(value))
        self.paste_status.setText(tr("Souřadnice vloženy do bodu {}.").format(row + 1))

    def mark_references(self, _row=None, column=None):
        if column in (2, 3):
            return
        positions = []
        for row in range(3):
            try:
                x, y = self._value(row, 0), self._value(row, 1)
            except ValueError:
                continue
            if 0 <= x < self.location["width"] and 0 <= y < self.location["height"]:
                positions.append((row, (x, y)))
        self.map.show_references(positions)

    def validate(self):
        try:
            refs = []
            for row in range(3):
                try:
                    refs.append(Reference(*(self._value(row, col) for col in range(4))))
                except ValueError as error:
                    raise ValueError(tr("Na řádku {} vyplň všechny čtyři souřadnice číslem.").format(row + 1)) from error
            Calibration(refs, self.location["width"], self.location["height"])
        except ValueError as error:
            QMessageBox.warning(self, tr("Kalibrace"), str(error))
            return
        self.references = refs
        self.accept()


class PositionDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if not icon:
            super().paint(painter, option, index)
            return
        # Qt normally reserves space on the left for an icon, even with centered text.
        cell = QStyleOptionViewItem(option)
        self.initStyleOption(cell, index)
        cell.icon = QIcon()
        cell.features &= ~QStyleOptionViewItem.ViewItemFeature.HasDecoration
        cell.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, cell, painter, cell.widget)
        rect = QStyle.alignedRect(cell.direction, Qt.AlignmentFlag.AlignCenter, option.decorationSize, cell.rect)
        icon.paint(painter, rect)


def coordinate_cell(row, calibration):
    if row["position"] in ("manual", "wifi"):
        if calibration is None:
            return "—", tr("Pro převod polohy na GPS je třeba kalibrovat podklad.")
        lat, lon = calibration.gps(row["x"], row["y"])
        source = tr("Poloha na kalibrovaném podkladu")
    else:
        lat, lon = row["lat"], row["lon"]
        source = tr("GPS z měření")
    if not valid_gps(lat, lon):
        return "—", tr("GPS souřadnice nejsou k dispozici.")
    return f"{lat:.6f}, {lon:.6f}", f"{source} · {lat:.8f}, {lon:.8f}"


class MeasurementTable(QTableWidget):
    content_widths = ()

    def measure_columns(self):
        # Measure all filtered rows once, including Qt's cell margins and grid.
        self.content_widths = [self.sizeHintForColumn(i) + (10 if i in (1, 3) else 3)
                               for i in range(self.columnCount())]
        self.fit_columns()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_columns()

    def fit_columns(self):
        if not self.content_widths:
            return
        header = self.horizontalHeader()
        widths = [header.sectionSizeHint(i) for i in range(self.columnCount())]
        # Never elide seconds or coordinates, even when a long filename fills the panel.
        for i in (1, 3):
            widths[i] = max(widths[i], self.content_widths[i])
        remaining = max(0, self.viewport().width() - sum(widths))
        file_extra = min(remaining, max(0, self.content_widths[0] - widths[0]))
        position_extra = min(remaining - file_extra, max(0, self.content_widths[2] - widths[2]))
        widths[2] += position_extra
        widths[0] += remaining - position_extra
        for i, width in enumerate(widths):
            self.setColumnWidth(i, width)


class Editor(QMainWindow):
    def __init__(self, store, root):
        super().__init__()
        self.store = store
        self.root = root
        self.location_id = None
        self.time_orders = [None, None]
        self.rows = []
        self.calibration = None
        self.floor_transform = None
        self.shared_base = False
        self.to_place = []
        self.issues = []
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1340, 830)
        self.setMinimumSize(855, 550)
        self.setStyleSheet(STYLE)
        self._build()
        self.table.horizontalHeader().ensurePolished()
        self.refresh_sources()
        if not self.store.locations() and not self.store.setting("skip_initial_location_import"):
            self.import_directory(show_result=False)
        self.load_locations()

    def _build(self):
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = QWidget()
        header.setObjectName("bar")
        toolbar = QHBoxLayout(header)
        toolbar.setContentsMargins(16, 11, 16, 11)
        brand = QLabel(APP_NAME)
        brand.setObjectName("brand")
        toolbar.addWidget(brand)
        self.where = QLabel()
        self.where.setObjectName("where")
        toolbar.addWidget(self.where, 1)
        self.language_box = QComboBox()
        self.language_box.setObjectName("language")
        self.language_box.setAccessibleName(tr("Jazyk"))
        self.language_box.setToolTip("Language / Jazyk")
        for code, name in LANGUAGES.items():
            self.language_box.addItem(name, code)
        self.language_box.setCurrentIndex(self.language_box.findData(language()))
        self.language_box.currentIndexChanged.connect(self.change_language)
        toolbar.addWidget(self.language_box)
        toolbar.addWidget(button(tr("Složka data…"), self.choose_root))
        toolbar.addWidget(button(tr("Obnovit data"), self.refresh_sources))
        self.export_button = button(tr("Exportovat HTML…"), self.export_location, primary=True)
        toolbar.addWidget(self.export_button)
        self.pdf_button = button(tr("Exportovat PDF…"), self.export_pdf)
        toolbar.addWidget(self.pdf_button)
        self.csv_button = button(tr("Exportovat CSV…"), self.export_csv)
        toolbar.addWidget(self.csv_button)
        toolbar.addWidget(button(tr("O aplikaci"), self.show_about))
        layout.addWidget(header)

        split = QSplitter(Qt.Orientation.Horizontal)
        self.split = split
        split.setChildrenCollapsible(False)
        split.addWidget(self._locations_panel())
        split.addWidget(self._map_panel())
        split.addWidget(self._sources_panel())
        split.setSizes([205, 615, 590])
        split.setStretchFactor(1, 1)
        layout.addWidget(split, 1)
        self.status = QLabel()
        self.status.setObjectName("muted")
        self.status.setContentsMargins(15, 5, 15, 5)
        layout.addWidget(self.status)

    def change_language(self, *_):
        code = self.language_box.currentData()
        if code == language():
            return
        location, floor = self.location_id, self.map_id
        selected, pending = self.selected_ids(), self.to_place.copy()
        folder, mode = self.folder.currentData(), self.mode.currentData()
        tags = [key for key, action in self.tag_actions.items() if action.isChecked()]
        tab, unplaced = self.tabs.currentIndex(), self.unplaced.isChecked()
        sizes = self.split.sizes()
        transform = self.map.transform()
        center = self.map.mapToScene(self.map.viewport().rect().center())
        fitted = getattr(self.map, "fitted", True)
        set_language(code, remember=True)
        old = self.takeCentralWidget()
        old.hide()
        old.deleteLater()
        self._build()
        self.split.setSizes(sizes)
        self.table.horizontalHeader().ensurePolished()
        self.where.setText(tr("Složka: {}").format(self.root.name))
        self.where.setToolTip(str(self.root))
        self.issue_button.setEnabled(bool(self.issues))
        self.load_locations(location)
        if floor is not None:
            self.floor.setCurrentIndex(self.floor.findData(floor))
        for tag in tags:
            self.tag_actions[tag].setChecked(True)
        self.folder.setCurrentIndex(max(0, self.folder.findData(folder)))
        self.mode.setCurrentIndex(self.mode.findData(mode))
        self.unplaced.setChecked(unplaced)
        self.tabs.setCurrentIndex(tab)
        self.refill_table()
        self.select_measurements(selected)
        if pending:
            self.to_place = pending
            self.show_placement()
        if not fitted:
            self.map.fitted = False
            self.map.setTransform(transform)
            self.map.centerOn(center)
        self.status.setText(tr("Počet upozornění: {}").format(len(self.issues)))

    def show_about(self):
        box = QMessageBox(self)
        box.setWindowTitle(tr("O aplikaci {}").format(APP_NAME))
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        box.setText(tr("<b>{} {}</b><br>© 2026 Stanislav Hodaň · MIT<br><a href=\"https://github.com/HudsonStan/rf-mapper\">https://github.com/HudsonStan/rf-mapper</a><br><br>Mapování pokrytí LTE-M, NB-IoT a WiFi.<br><br>Používá Qt, PySide6 a Shiboken6 pod LGPLv3. © The Qt Company Ltd. a další přispěvatelé.<br>Licence a zdrojové kódy knihoven najdeš v THIRD_PARTY.md.").format(APP_NAME, __version__))
        box.setDetailedText(LICENSE_FILE.read_text(encoding="utf-8"))
        box.exec()

    def _locations_panel(self):
        pane = QWidget()
        pane.setMinimumWidth(140)
        layout = QVBoxLayout(pane)
        layout.addWidget(title(tr("Lokality")))
        self.locations = QListWidget()
        self.locations.setObjectName("locations")
        self.locations.setIconSize(QSize(16, 16))
        self.calibration_icons = {state: calibration_icon(state) for state in (False, True)}
        self.locations.currentItemChanged.connect(self.select_location)
        layout.addWidget(self.locations, 1)
        layout.addWidget(button(tr("Importovat podklady"), self.import_directory))
        layout.addWidget(button(tr("Nová lokalita…"), self.add_location))
        self.rename_button = button(tr("Přejmenovat…"), self.rename_location)
        layout.addWidget(self.rename_button)
        self.delete_button = button(tr("Smazat lokalitu…"), self.delete_location)
        layout.addWidget(self.delete_button)
        layout.addSpacing(10)
        self.opt_out_button = button("Data opt-out…", self.export_all_data)
        self.opt_out_button.setToolTip(
            tr("Uložit všechna data všech lokalit do ZIP včetně map, GPS a identifikátorů. Data v aplikaci zůstanou zachována."))
        layout.addWidget(self.opt_out_button)
        return pane

    def _map_panel(self):
        pane = QWidget()
        layout = QVBoxLayout(pane)
        self.map_title = title(tr("Podklad lokality"))
        layout.addWidget(self.map_title)
        floor_tools = QHBoxLayout()
        floor_tools.addWidget(QLabel(tr("Patro")))
        self.floor = QComboBox()
        self.floor.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.floor.setMinimumContentsLength(12)
        self.floor.currentIndexChanged.connect(self.select_floor)
        floor_tools.addWidget(self.floor, 1)
        self.add_floor_button = QToolButton()
        self.add_floor_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        add_floor = QAction(tr("Přidat patro…"), self.add_floor_button)
        add_floor.triggered.connect(self.add_floor)
        self.add_floor_button.setDefaultAction(add_floor)
        menu = QMenu(self.add_floor_button)
        menu.addAction(tr("Přidat patro z WiFi…"), self.add_wifi_floor)
        self.add_floor_button.setMenu(menu)
        self.add_floor_button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        floor_tools.addWidget(self.add_floor_button)
        self.rename_floor_button = button(tr("Přejmenovat…"), self.rename_floor)
        self.rename_floor_button.setToolTip(tr("Přejmenovat vybrané patro"))
        floor_tools.addWidget(self.rename_floor_button)
        layout.addLayout(floor_tools)
        tools = QHBoxLayout()
        self.floor_image_button = button(tr("Změnit podklad…"), self.replace_floor_image)
        tools.addWidget(self.floor_image_button)
        self.calibrate_button = button(tr("Kalibrace…"), self.calibrate)
        tools.addWidget(self.calibrate_button)
        self.wifi_button = button(tr("Párovat WiFi…"), self.align_wifi)
        tools.addWidget(self.wifi_button)
        tools.addWidget(button(tr("Celý podklad"), lambda: self.map.fit_image()))
        self.calibration_state = QLabel()
        self.calibration_state.setObjectName("muted")
        self.calibration_state.setWordWrap(True)
        tools.addWidget(self.calibration_state, 1)
        layout.addLayout(tools)
        self.calibration_warning = QLabel()
        self.calibration_warning.setWordWrap(True)
        self.calibration_warning.setStyleSheet(CALIBRATION_WARNING)
        layout.addWidget(self.calibration_warning)
        self.map = MapView()
        self.map.setObjectName("site-map")
        self.map.picked.connect(self.map_pick)
        self.map.point_moved.connect(self.move_point)
        self.map.point_selected.connect(self.select_point)
        layout.addWidget(self.map, 1)
        pending = QHBoxLayout()
        self.map_hint = QLabel(tr("Kolečko přibližuje mapu. Tažením bodu přesuneš všechna jeho měření."))
        self.map_hint.setObjectName("muted")
        self.map_hint.setWordWrap(True)
        pending.addWidget(self.map_hint, 1)
        self.cancel_place_button = button(tr("Zrušit umístění"), self.cancel_place)
        self.cancel_place_button.hide()
        pending.addWidget(self.cancel_place_button)
        layout.addLayout(pending)
        return pane

    def _sources_panel(self):
        pane = QWidget()
        pane.setMinimumWidth(440)
        layout = QVBoxLayout(pane)
        self.tabs = QTabBar()
        self.tabs.addTab(tr("Vstupy"))
        self.tabs.addTab(tr("V lokalitě"))
        layout.addWidget(self.tabs)
        filters = QGridLayout()
        self.folder = QComboBox()
        self.folder.setObjectName("folder-filter")
        self.folder.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.folder.setMinimumContentsLength(14)
        self.mode = QComboBox()
        self.mode.addItem(tr("Všechny režimy"), "")
        for mode in ("BASIC", "OPR", "BASIC+OPR", "WiFi"):
            self.mode.addItem(mode, mode)
        self.unplaced = QCheckBox(tr("Jen bez polohy"))
        filters.addWidget(QLabel(tr("Složka")), 0, 0)
        filters.addWidget(self.folder, 0, 1)
        filters.addWidget(self.mode, 0, 2)
        self.tag_filter = QPushButton(tr("Všechny štítky"))
        menu = QMenu(self.tag_filter)
        self.tag_filter.setMenu(menu)
        menu.addAction(tr("Zrušit filtr štítků"), self.clear_tag_filter)
        menu.addSeparator()
        self.tag_actions = {}
        for tag in TAGS:
            action = menu.addAction(tr(tag))
            action.setCheckable(True)
            action.triggered.connect(self.refill_table)
            self.tag_actions[tag] = action
        filters.addWidget(self.tag_filter, 1, 0, 1, 2)
        filters.addWidget(self.unplaced, 1, 2)
        layout.addLayout(filters)

        self.table = MeasurementTable(0, 4)
        self.table.setObjectName("measurements")
        self.table.setIconSize(QSize(20, 20))
        self.gps_status_icons = {tr("Má GPS"): satellite_icon(True), tr("Bez GPS"): satellite_icon(False)}
        self.table.setHorizontalHeaderLabels([tr("Soubor"), tr("Datum a čas"), tr("Poloha"), tr("GPS souřadnice")])
        self.table.horizontalHeader().setSectionsClickable(True)
        self.table.horizontalHeaderItem(1).setToolTip(
            tr("Kliknutím řadíš od nejstarších, od nejnovějších a zpět do původního pořadí."))
        self.table.horizontalHeader().sectionClicked.connect(self.toggle_time_order)
        self.table.horizontalHeaderItem(3).setToolTip(tr("Zeměpisná šířka, zeměpisná délka (WGS 84)"))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setResizeContentsPrecision(-1)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setWordWrap(False)
        self.table.setItemDelegateForColumn(2, PositionDelegate(self.table))
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.cellClicked.connect(self.reveal_measurement)
        self.table.doubleClicked.connect(self.edit_note)
        layout.addWidget(self.table, 1)

        self.attach_button = button(tr("Přidat do lokality"), self.attach, primary=True)
        layout.addWidget(self.attach_button)
        self.assignment_actions = QWidget()
        actions = QGridLayout(self.assignment_actions)
        actions.setContentsMargins(0, 0, 0, 0)
        self.place_button = button(tr("Umístit do mapy"), self.begin_place, primary=True)
        self.gps_button = button(tr("Použít GPS"), self.use_gps)
        self.paste_gps_button = button(tr("Vložit GPS ze schránky (Ctrl+V)"), self.paste_gps)
        self.paste_gps_button.setToolTip(tr("Umístí vybraná měření na jeden bod kalibrovaného podkladu. Např. 50.1234567N, 15.7654321E"))
        self.paste_gps_shortcut = QShortcut(QKeySequence.StandardKey.Paste, self.table)
        self.paste_gps_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.paste_gps_shortcut.activated.connect(self.paste_gps)
        self.note_button = button(tr("Poznámka a štítky…"), self.edit_note)
        self.detach_button = button(tr("Odebrat z lokality…"), self.detach)
        self.remove_tags_button = button(tr("Odebrat štítky…"), lambda: self.change_tags(self.selected_ids(), remove=True))
        for index, widget in enumerate((self.place_button, self.gps_button, self.note_button, self.remove_tags_button,
                                        self.paste_gps_button, self.detach_button)):
            actions.addWidget(widget, index // 2, index % 2)
        layout.addWidget(self.assignment_actions)
        self.issue_button = button(tr("Přehled importu…"), self.show_issues)
        layout.addWidget(self.issue_button, alignment=Qt.AlignmentFlag.AlignLeft)

        self.tabs.currentChanged.connect(self.refill_table)
        self.folder.currentIndexChanged.connect(self.refill_table)
        self.mode.currentIndexChanged.connect(self.refill_table)
        self.unplaced.toggled.connect(self.refill_table)
        return pane

    def choose_root(self):
        selected = QFileDialog.getExistingDirectory(self, tr("Vyber složku data"), str(self.root))
        if selected:
            candidate = Path(selected)
            if not any((candidate / kind).is_dir() for kind in ("IoT", "WiFi")):
                QMessageBox.warning(self, tr("Složka data"), tr("Vybraná složka musí obsahovat podsložku IoT nebo WiFi."))
                return
            self.root = candidate
            self.store.set_setting("data_root", str(candidate))
            self.refresh_sources()

    def refresh_sources(self):
        self.where.setText(tr("Složka: {}").format(self.root.name))
        self.where.setToolTip(str(self.root))
        try:
            count, self.issues = self.store.refresh_sources(self.root)
            loaded = True
            self.status.setText(tr("Načteno {} měření · {} upozornění").format(count, len(self.issues)))
        except (ValueError, OSError, sqlite3.Error) as error:
            loaded = False
            self.issues = [str(error)]
            self.status.setText(tr("Vstupy nelze načíst. Vyber složku data."))
        self.issue_button.setEnabled(bool(self.issues))
        if self.location_id is not None and self.shared_base:
            self.refresh_main_image()
        self.reload_rows()
        return loaded

    def show_issues(self):
        report = QMessageBox(self)
        report.setWindowTitle(tr("Přehled importu"))
        report.setText(tr("Počet upozornění: {}").format(len(self.issues)))
        report.setDetailedText("\n".join(self.issues))
        report.exec()

    def import_directory(self, show_result=True):
        directory = self.root / "lokality"
        origins = {location["origin"] for location in self.store.locations()}
        errors, added = [], []
        if directory.is_dir():
            for path in sorted(directory.iterdir()):
                if path.suffix.lower() not in (".png", ".jpg", ".jpeg") or path.name in origins or not path.is_file():
                    continue
                try:
                    added.append(self.store.add_location(path.stem.removesuffix("_geo"), path.name, *import_image(path)))
                except ValueError as error:
                    errors.append(str(error))
        if errors:
            QMessageBox.warning(self, tr("Podklady"), "\n".join(errors))
        if show_result:
            self.status.setText(tr("Importované podklady: {}").format(len(added)))
            self.load_locations(added[0] if added else self.location_id)

    def choose_background_file(self):
        file, _ = QFileDialog.getOpenFileName(self, tr("Vyber podkladový obrázek"), str(self.root / "lokality"),
                                             tr("Obrázky (*.png *.jpg *.jpeg)"))
        return Path(file) if file else None

    def add_location(self):
        path = self.choose_background_file()
        if path is not None:
            name, ok = QInputDialog.getText(self, tr("Nová lokalita"), tr("Název lokality"), text=path.stem.removesuffix("_geo"))
            if ok and name.strip():
                try:
                    location_id = self.store.add_location(name.strip(), path.name, *import_image(path))
                except ValueError as error:
                    QMessageBox.warning(self, tr("Podklad"), str(error))
                    return
                self.load_locations(location_id)

    def rename_location(self):
        old = self.store.location(self.location_id)["name"]
        value, ok = QInputDialog.getText(self, tr("Přejmenovat lokalitu"), tr("Název lokality"), text=old)
        if ok and value.strip():
            self.store.rename_location(self.location_id, value.strip())
            self.load_locations(self.location_id)

    def delete_location(self):
        location_id = self.location_id
        location = self.store.location(location_id)
        if location is None:
            return
        heading = tr("Smazat lokalitu")
        confirm = QMessageBox(QMessageBox.Icon.Question, heading, "", parent=self)
        confirm.setTextFormat(Qt.TextFormat.PlainText)
        confirm.setText(
            tr("Trvale smazat lokalitu „{}“ včetně všech pater, kalibrací, párování WiFi, umístění měření a poznámek se štítky? Zdrojové soubory zůstanou dostupné.").format(location['name'])
        )
        confirm.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        confirm.button(QMessageBox.StandardButton.Yes).setText(tr("Smazat lokalitu"))
        confirm.button(QMessageBox.StandardButton.No).setText(tr("Zrušit"))
        confirm.setDefaultButton(QMessageBox.StandardButton.No)
        if confirm.exec() != QMessageBox.StandardButton.Yes:
            return
        try:
            self.store.delete_location(location_id)
        except sqlite3.Error as error:
            QMessageBox.warning(self, heading, str(error))
            return
        self.load_locations()
        self.status.setText(tr("Lokalita „{}“ byla smazána.").format(location['name']))

    def rename_floor(self):
        floor_id = self.map_id
        value, ok = QInputDialog.getText(self, tr("Přejmenovat patro"), tr("Název patra"), text=self.floor.currentText())
        if ok and value.strip():
            try:
                self.store.rename_floor(self.location_id, floor_id, value.strip())
            except ValueError as error:
                QMessageBox.warning(self, tr("Přejmenovat patro"), str(error))
                return
            self.load_floors(floor_id)

    def mark_calibration(self, item, location):
        calibrated = len(self.store.references(location)) == 3
        state = tr("Kalibrováno") if calibrated else tr("Nekalibrováno")
        item.setIcon(self.calibration_icons[calibrated])
        item.setToolTip(tr("Hlavní podklad – {}\n{}").format(state, location['origin']))
        item.setData(Qt.ItemDataRole.AccessibleDescriptionRole, state)

    def load_locations(self, selected_id=None):
        self.locations.blockSignals(True)
        self.locations.clear()
        selected = 0
        for row, location in enumerate(self.store.locations()):
            item = QListWidgetItem(location["name"])
            item.setSizeHint(QSize(0, self.locations.fontMetrics().height() + 4))
            item.setData(Qt.ItemDataRole.UserRole, location["id"])
            self.mark_calibration(item, location)
            self.locations.addItem(item)
            if location["id"] == selected_id:
                selected = row
        self.locations.setCurrentRow(selected)
        self.locations.blockSignals(False)
        self.select_location(self.locations.currentItem())

    def select_location(self, item, _previous=None):
        self.location_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        self.load_floors()

    @property
    def map_id(self):
        return self.floor.currentData()

    def load_floors(self, selected_id=None):
        self.floor.blockSignals(True)
        self.floor.clear()
        if self.location_id is not None:
            name = self.store.location(self.location_id)["floor_name"] or tr("Hlavní podklad")
            self.floor.addItem(name, self.location_id)
            for floor in self.store.floors(self.location_id):
                self.floor.addItem(floor["name"], floor["id"])
        self.floor.setCurrentIndex(max(0, self.floor.findData(selected_id)))
        self.floor.setEnabled(self.floor.count() > 1)
        self.floor.blockSignals(False)
        self.select_floor()

    def refresh_main_image(self):
        self.map.plans = load_plans(self.store, self.map_id)
        self.map.viewport().update()

    def select_floor(self, *_):
        self.cancel_place()
        location_item = self.locations.currentItem()
        selected_map = self.store.location(self.map_id)
        self.floor_transform = None
        self.shared_base = False
        link = self.store.floor_alignment(self.map_id) if selected_map else None
        main = self.store.location(self.location_id) if selected_map else None
        if link:
            self.floor_transform = ImageAlignment(link[1])
            self.map.set_image(main["image"])
            self.map.plans = [floor_plan(selected_map, self.floor_transform, link[2])]
        else:
            self.map.set_image(selected_map["image"] if selected_map else None)
            self.shared_base = bool(selected_map and selected_map["image"] == main["image"])
            if self.shared_base:
                self.refresh_main_image()
        self.map_title.setText(location_item.text() if location_item else tr("Podklad lokality"))
        for widget in (self.calibrate_button, self.export_button, self.pdf_button, self.csv_button, self.rename_button, self.delete_button,
                       self.add_floor_button, self.rename_floor_button, self.floor_image_button):
            widget.setEnabled(selected_map is not None)
        self.update_calibration_label(selected_map)
        self.reload_rows()

    def update_calibration_label(self, location):
        self.calibration = self.store._calibration(location) if location else None
        extra = location is not None and self.map_id != self.location_id
        if location and not extra:
            self.mark_calibration(self.locations.currentItem(), location)
        self.calibrate_button.setText(tr("Párovat patro…") if extra else tr("Kalibrace…"))
        self.calibrate_button.setVisible(not extra or not self.shared_base)
        if extra:
            state = (tr("Spárováno s hlavním podkladem") if self.floor_transform else
                     tr("Shodný podklad") if self.shared_base else tr("Čeká na párování s hlavním podkladem"))
        else:
            state = (tr("Kalibrováno") if self.calibration else tr("Čeká na 3 referenční body")) if location else tr("Vyber podklad")
        warning = bool(location and not self.calibration)
        if warning:
            if extra and not (self.floor_transform or self.shared_base):
                state = tr("⚠ Je nutné spárovat patro s hlavním podkladem.")
            else:
                state = tr("⚠ Nutná kalibrace hlavního podkladu – zadejte 3 referenční body.")
        self.calibration_warning.setVisible(warning)
        self.calibration_warning.setText(state if warning else "")
        self.calibration_state.setVisible(not warning)
        self.calibration_state.setText(state)

    def add_floor(self):
        heading = tr("Přidat patro")
        name, ok = QInputDialog.getText(self, heading, tr("Název patra s kopií podkladu z „{}“").format(self.floor.currentText()))
        if not ok or not name.strip():
            return
        try:
            floor_id = self.store.add_floor(self.location_id, self.map_id, name.strip())
        except (ValueError, sqlite3.Error) as error:
            QMessageBox.warning(self, heading, str(error))
            return
        self.load_floors(floor_id)
        self.status.setText(tr("Přidáno patro {} s kopií podkladu.").format(name.strip()))

    def replace_floor_image(self):
        path = self.choose_background_file()
        if path is None:
            return
        heading = tr("Změnit podklad patra")
        map_id = self.map_id
        try:
            image, width, height = import_image(path)
            floor = self.store.location(map_id)
            changed = (image, width, height) != (floor["image"], floor["width"], floor["height"])
            if changed and (self.store.references(floor) or self.store.has_floor_positions(map_id)):
                answer = QMessageBox.question(
                    self, heading,
                    tr("Nahradit podklad patra „{}“? Výměna zruší jeho kalibraci a párování WiFi. Dříve umístěná měření s poznámkami najdeš pod Jen bez polohy.").format(self.floor.currentText())
                    + (tr(" Výměna hlavního podkladu zruší také zarovnání dalších pater.") if map_id == self.location_id else ""),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
            self.store.replace_floor_image(map_id, path.name, image, width, height)
        except (ValueError, sqlite3.Error) as error:
            QMessageBox.warning(self, heading, str(error))
            return
        self.select_floor()
        self.status.setText(tr("Podklad patra {} · {}").format(self.floor.currentText(), path.name))
        if changed and map_id != self.location_id and not self.shared_base:
            self.calibrate()

    def calibrate(self):
        if self.map_id != self.location_id:
            dialog = FloorAlignmentDialog(self, self.store.location(self.map_id), self.store.location(self.location_id),
                                          self.store.floor_alignment(self.map_id), self.rows)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                try:
                    self.store.save_floor_alignment(self.map_id, dialog.pairs, dialog.strength.value())
                except (ValueError, sqlite3.Error) as error:
                    QMessageBox.warning(self, tr("Párování patra"), str(error))
                    return
                self.select_floor()
                self.status.setText(tr("Patro {} je spárované s hlavním podkladem.").format(self.floor.currentText()))
            return
        location = dict(self.store.location(self.map_id), name=self.floor.currentText())
        dialog = CalibrationDialog(self, location, self.store.references(location))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.store.save_calibration(self.map_id, dialog.references)
            self.update_calibration_label(self.store.location(self.map_id))
            self.reload_rows()

    def choose_wifi_map(self, heading):
        maps = self.store.wifi_maps(self.map_id)
        if not maps:
            QMessageBox.information(self, heading, tr("Přidej projekt .netspu nebo ZIP s projektem do data/WiFi a obnov data."))
            return None
        labels = []
        for index, item in enumerate(maps, 1):
            strength = self.store.overlay_strength(item)
            suffix = tr(" · půdorys {} %").format(strength) if strength else ""
            labels.append(f"{index}. {item['path']} · {item['name']}{suffix}")
        selected, ok = QInputDialog.getItem(self, heading, tr("Projekt a zóna NetSpot"), labels, editable=False)
        return maps[labels.index(selected)] if ok else None

    def wifi_samples(self, wifi_map):
        return [item for item in self.rows if item["available"] and item["mode"] == "WiFi"
                and item["source_id"] == wifi_map["source_id"] and item["wifi"]["map_key"] == wifi_map["map_key"]]

    def add_wifi_floor(self):
        heading = tr("Přidat patro z WiFi")
        wifi_map = self.choose_wifi_map(heading)
        if wifi_map is None:
            return
        name, ok = QInputDialog.getText(self, heading, tr("Název patra (např. Přízemí nebo 2. NP)"), text=wifi_map["name"])
        if not ok or not name.strip():
            return
        try:
            image = QImage.fromData(self.store.wifi_map_image(wifi_map["id"]))
            floor_id = self.store.add_wifi_floor(self.location_id, name.strip(), wifi_map,
                                                 *png_image(image, wifi_map["name"]))
        except (ValueError, sqlite3.Error) as error:
            QMessageBox.warning(self, heading, str(error))
            return
        self.folder.setCurrentIndex(0)
        self.tabs.setCurrentIndex(1)
        self.mode.setCurrentIndex(self.mode.findData("WiFi"))
        self.load_floors(floor_id)
        assigned = [item for item in self.rows if item["assigned"] is not None]
        unplaced = sum(item["point_id"] is None for item in assigned)
        self.status.setText(tr("Přidáno patro {} · {} vzorků · {} bez polohy").format(name.strip(), len(assigned), unplaced))
        if not self.shared_base:
            self.calibrate()

    def align_wifi(self):
        wifi_map = self.choose_wifi_map(tr("Párování WiFi"))
        if wifi_map is None:
            return
        samples = self.wifi_samples(wifi_map)
        location = dict(self.store.location(self.map_id), name=self.floor.currentText())
        try:
            overlay = None
            if self.shared_base:
                overlay = self.store.overlay_strength(wifi_map)
                if self.map_id != self.location_id and not wifi_map["pairs"]:
                    overlay = 60
                location["plans"] = load_plans(self.store, self.map_id, exclude=wifi_map["id"])
            pairs, source_frame = self.store.wifi_references(wifi_map)
            dialog = WifiAlignmentDialog(self, location, wifi_map["name"],
                                         self.store.wifi_map_image(wifi_map["id"]), samples, pairs, source_frame,
                                         zone_scale=wifi_map["scale"], overlay=overlay)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            self.store.save_wifi_alignment(self.map_id, wifi_map, dialog.pairs,
                                           dialog.add_all.isChecked(), dialog.source_frame,
                                           overlay=dialog.overlay_strength())
            if overlay is not None:
                self.refresh_main_image()
        except ValueError as error:
            QMessageBox.warning(self, tr("Párování WiFi"), str(error))
            return
        self.status.setText(tr("Uloženo párování WiFi · {}").format(wifi_map['name']))
        self.tabs.setCurrentIndex(1)
        self.mode.setCurrentIndex(self.mode.findData("WiFi"))
        self.reload_rows()

    def reload_rows(self):
        self.rows = self.store.measurement_rows(self.map_id)
        previous = self.folder.currentData()
        folders = sorted({row["path"].rsplit("/", 1)[0] for row in self.rows})
        self.folder.blockSignals(True)
        self.folder.clear()
        self.folder.addItem(tr("Všechny složky"), "")
        for folder in folders:
            self.folder.addItem(folder, folder)
        self.folder.setCurrentIndex(max(0, self.folder.findData(previous)))
        self.folder.blockSignals(False)
        self.refill_table()

    def selected_ids(self):
        return [self.table.item(index.row(), 0).data(Qt.ItemDataRole.UserRole)
                for index in self.table.selectionModel().selectedRows() if self.table.item(index.row(), 0)]

    def clear_tag_filter(self):
        if not any(action.isChecked() for action in self.tag_actions.values()):
            return
        for action in self.tag_actions.values():
            action.setChecked(False)
        self.refill_table()

    def toggle_time_order(self, column):
        if column != 1:
            return
        tab = self.tabs.currentIndex()
        next_order = {None: Qt.SortOrder.AscendingOrder,
                      Qt.SortOrder.AscendingOrder: Qt.SortOrder.DescendingOrder,
                      Qt.SortOrder.DescendingOrder: None}
        self.time_orders[tab] = next_order[self.time_orders[tab]]
        self.refill_table()
        self.table.scrollToTop()

    def refill_table(self, *_):
        assigned_tab = self.tabs.currentIndex() == 1
        time_order = self.time_orders[self.tabs.currentIndex()]
        date_header = self.table.horizontalHeaderItem(1)
        arrow = {None: "↕", Qt.SortOrder.AscendingOrder: "↑", Qt.SortOrder.DescendingOrder: "↓"}
        date_header.setText(tr("Datum a čas ") + arrow[time_order])
        self.unplaced.setVisible(assigned_tab)
        self.tag_filter.setVisible(assigned_tab)
        tags = {tag for tag, action in self.tag_actions.items() if action.isChecked()} if assigned_tab else set()
        labels = [action.text() for tag, action in self.tag_actions.items() if tag in tags]
        self.tag_filter.setText(tr("Všechny štítky") if not labels else
                                labels[0] if len(labels) == 1 else tr("Vybrané štítky: {}").format(len(labels)))
        self.tag_filter.setToolTip(tr("Alespoň jeden z vybraných: ") + ", ".join(labels) if labels
                                   else tr("Filtrovat podle jednoho nebo více štítků"))
        self.attach_button.setVisible(not assigned_tab)
        self.assignment_actions.setVisible(assigned_tab)
        chosen = set(self.selected_ids())
        folder, mode = self.folder.currentData(), self.mode.currentData()
        modes = mode.split("+") if mode else ()
        filtered = [row for row in self.rows if (
            (bool(row["assigned"]) if assigned_tab else row["available"] and not row["assigned"])
            and (not folder or row["path"].rsplit("/", 1)[0] == folder)
            and (not modes or row["mode"] in modes)
            and (not assigned_tab or not self.unplaced.isChecked() or row["point_id"] is None)
            and (not tags or not tags.isdisjoint(row["tags"]))
        )]
        self.map.show_points(project_rows(filtered if assigned_tab else self.rows, self.floor_transform))
        if time_order is not None:
            dated, missing = [], []
            for row in filtered:
                try:
                    stamp = datetime.fromisoformat(f"{row['date']}T{row['time']}")
                except ValueError:
                    missing.append(row)
                else:
                    # Compare displayed local times, including fractional seconds.
                    dated.append((stamp.replace(tzinfo=None), row))
            dated.sort(key=lambda pair: pair[0], reverse=time_order == Qt.SortOrder.DescendingOrder)
            filtered = [row for _, row in dated] + missing
        self.table.blockSignals(True)
        self.table.clearContents()
        self.table.setRowCount(len(filtered))
        for index, row in enumerate(filtered):
            file = row["path"].rsplit("/", 1)[-1]
            if row["mode"] == "WiFi":
                file += f" · #{row['wifi']['sample']}"
            state = tr("Zdroj nedostupný") if not row["available"] else (
                tr("Ruční") if row["position"] == "manual" else "GPS" if row["position"] == "gps" else
                tr("Párování WiFi") if row["position"] == "wifi" else
                tr(row["reason"]) or (tr("Má GPS") if valid_gps(row["lat"], row["lon"]) else tr("Bez GPS"))
            )
            timestamp = f"{row['date']} {row['time']}"
            coordinates, detail = coordinate_cell(row, self.calibration)
            tooltip = tr("{} · měření {}\n{} · {}").format(row['path'], row['ordinal'], timestamp, state)
            if row["tags"]:
                tooltip += tr("\nŠtítky: ") + ", ".join(map(tr, row["tags"]))
            for col, text in enumerate((file, timestamp, state, coordinates)):
                item = QTableWidgetItem(text)
                if col in (1, 2, 3):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                item.setData(Qt.ItemDataRole.UserRole, row["id"])
                item.setToolTip(detail if col == 3 else tooltip)
                if col == 2 and state in self.gps_status_icons:
                    item.setIcon(self.gps_status_icons[state])
                    item.setData(Qt.ItemDataRole.AccessibleTextRole, state)
                    item.setText("")
                self.table.setItem(index, col, item)
            if row["id"] in chosen:
                self.table.selectionModel().select(self.table.model().index(index, 0),
                                                   QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
        self.table.measure_columns()
        self.table.blockSignals(False)
        self.update_buttons()

    def reveal_measurement(self, index, column):
        if self.tabs.currentIndex() == 1 and self.table.item(index, column).isSelected():
            measurement_id = self.table.item(index, 0).data(Qt.ItemDataRole.UserRole)
            self.map.reveal_point(next(row["point_id"] for row in self.rows if row["id"] == measurement_id))

    def update_buttons(self):
        ids = set(self.selected_ids())
        self.map.highlight_points({row["point_id"] for row in self.rows
                                   if row["id"] in ids and row["point_id"] is not None})
        count = len(ids)
        active = self.location_id is not None and count > 0
        for widget in (self.attach_button, self.place_button, self.detach_button):
            widget.setEnabled(active)
        self.note_button.setEnabled(active and self.tabs.currentIndex() == 1)
        self.remove_tags_button.setEnabled(active and self.tabs.currentIndex() == 1 and any(
            row["id"] in ids and not set(OPTIONAL_TAGS).isdisjoint(row["tags"]) for row in self.rows))
        self.note_button.setText(tr("Nastavit štítky…") if count > 1 else tr("Poznámka a štítky…"))
        self.paste_gps_button.setEnabled(active and self.tabs.currentIndex() == 1)
        self.wifi_button.setEnabled(self.location_id is not None)
        self.gps_button.setEnabled(active and self.calibration is not None and any(
            row["id"] in ids and valid_gps(row["lat"], row["lon"]) for row in self.rows
        ))

    def attach(self):
        ids = self.selected_ids()
        if ids and self.location_id is not None:
            self.store.attach(self.map_id, ids)
            self.clear_tag_filter()
            self.tabs.setCurrentIndex(1)
            self.reload_rows()
            self.select_measurements(ids)

    def select_measurements(self, ids):
        wanted = set(ids)
        self.table.clearSelection()
        first = None
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item.data(Qt.ItemDataRole.UserRole) in wanted:
                self.table.selectionModel().select(self.table.model().index(row, 0),
                                                   QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
                first = first or item
        if first is not None:
            self.table.scrollToItem(first)

    def select_point(self, point_id):
        if self.tabs.currentIndex() != 1:
            self.folder.setCurrentIndex(0)
            self.mode.setCurrentIndex(0)
            self.unplaced.setChecked(False)
            self.clear_tag_filter()
            self.tabs.setCurrentIndex(1)
        self.select_measurements([row["id"] for row in self.rows if row["point_id"] == point_id])

    def begin_place(self):
        self.to_place = self.selected_ids()
        self.show_placement()

    def show_placement(self):
        if self.to_place:
            self.map.mode = "place"
            self.map_hint.setText(tr("Klikni do mapy nebo na existující bod. Vybraná měření: {}").format(len(self.to_place)))
            self.cancel_place_button.show()

    def cancel_place(self):
        self.to_place = []
        self.map.mode = "normal"
        self.map_hint.setText(tr("Kolečko přibližuje mapu. Tažením bodu přesuneš všechna jeho měření."))
        self.cancel_place_button.hide()

    def map_pick(self, x, y, point_id):
        if self.to_place:
            ids = self.to_place.copy()
            try:
                if self.floor_transform:
                    x, y = self.floor_transform.source_point(x, y)
                self.store.place(self.map_id, ids, x, y, point_id)
            except ValueError as error:
                self.status.setText(str(error))
                return
            self.cancel_place()
            self.reload_rows()
            self.select_measurements(ids)

    def move_point(self, point_id, x, y):
        try:
            if self.floor_transform:
                x, y = self.floor_transform.source_point(x, y)
            self.store.move(self.map_id, point_id, x, y)
        except ValueError as error:
            self.status.setText(str(error))
        self.reload_rows()

    def matching_point(self, lat, lon, selected):
        # Match the table (6 decimals) or tooltip (8), independent of zoom and filters.
        digits = 6 if (round(lat, 6), round(lon, 6)) == (lat, lon) else 8
        target = round(lat, digits), round(lon, digits)
        points = {row["point_id"]: row for row in self.rows if row["point_id"] is not None}
        occupied = {row["point_id"] for row in self.rows if row["id"] not in selected}
        matches = []
        for point_id, row in points.items():
            a, b = self.calibration.gps(row["x"], row["y"])
            if (round(a, digits), round(b, digits)) == target:
                # Prefer a destination with other measurements when pasting again over a duplicate.
                distance = (lat - a) ** 2 + (lon - b) ** 2
                matches.append((point_id not in occupied, distance, point_id))
        return points[min(matches)[2]] if matches else None

    def paste_gps(self):
        ids = self.selected_ids()
        if not ids or self.tabs.currentIndex() != 1 or self.map_id is None:
            self.status.setText(tr("Na kartě V lokalitě vyber měření pro vložení GPS."))
            return
        if self.calibration is None:
            self.status.setText(tr("Pro vložení GPS nejprve kalibruj podklad aktuálního patra."))
            return
        try:
            lat, lon = parse_coordinate_pair(QApplication.clipboard().text())
            target = self.matching_point(lat, lon, set(ids))
            if target is not None:
                self.store.place(self.map_id, ids, target["x"], target["y"], target["point_id"])
            else:
                x, y = self.calibration.pixel(lat, lon)
                self.store.place(self.map_id, ids, x, y)
        except ValueError as error:
            self.status.setText(str(error))
            return
        self.cancel_place()
        self.reload_rows()
        self.select_measurements(ids)
        self.status.setText(tr("Vložena poloha {:.6f}, {:.6f} · Počet měření: {}").format(lat, lon, len(ids)))

    def use_gps(self):
        self.store.use_gps(self.map_id, self.selected_ids())
        self.reload_rows()

    def change_tags(self, ids, remove=False):
        operation = tr("Odebrat štítky") if remove else tr("Nastavit štítky")
        dialog = QDialog(self)
        dialog.setWindowTitle(operation)
        layout = QVBoxLayout(dialog)
        layout.addWidget(title(tr("Vybraná měření: {}").format(len(ids))))
        layout.addWidget(QLabel(tr("Z vybraných měření se odeberou jen zaškrtnuté štítky.\nOstatní štítky a poznámky zůstanou zachovány.") if remove else
                                tr("Zaškrtnuté štítky se přidají ke všem vybraným měřením.\nVolba uvnitř nebo venku nahradí dosavadní prostředí.")))
        selected = set(ids)
        present = {tag for row in self.rows if row["id"] in selected for tag in row["tags"]}
        environment = None if remove else environment_switch(layout)
        boxes = [tag_box(tag) for tag in OPTIONAL_TAGS if not remove or tag in present]
        controls = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        save = controls.button(QDialogButtonBox.StandardButton.Save)
        save.setText(operation)
        def update_save():
            changed = environment and environment.checkedButton().property("tag") in ENVIRONMENTS
            save.setEnabled(bool(changed) or any(box.isChecked() for box in boxes))

        save.setEnabled(False)
        if environment:
            environment.buttonClicked.connect(update_save)
        for box in boxes:
            layout.addWidget(box)
            box.toggled.connect(update_save)
        controls.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Zrušit"))
        controls.accepted.connect(dialog.accept)
        controls.rejected.connect(dialog.reject)
        layout.addWidget(controls)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            tags = [box.property("tag") for box in boxes if box.isChecked()]
            if environment and environment.checkedButton().property("tag") in ENVIRONMENTS:
                tags.insert(0, environment.checkedButton().property("tag"))
            self.store.change_tags(self.map_id, ids, tags, remove=remove)
            self.reload_rows()
            result = tr("Odebrané štítky") if remove else tr("Nastavené štítky")
            self.status.setText(tr("{}: {} · Vybraná měření: {}").format(result, ', '.join(map(tr, tags)), len(ids)))

    def edit_note(self, *_):
        ids = self.selected_ids()
        if not ids or self.tabs.currentIndex() != 1:
            return
        if len(ids) > 1:
            self.change_tags(ids)
            return
        row = next(item for item in self.rows if item["id"] == ids[0])
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Poznámka a štítky"))
        dialog.resize(495, 400)
        layout = QVBoxLayout(dialog)
        layout.addWidget(title(row["path"].rsplit("/", 1)[-1]))
        cells = (tr("WiFi · vzorek #{} · {} sítí").format(row['wifi']['sample'], len(row['results'])) if row["mode"] == "WiFi" else
                 " · ".join(dict.fromkeys(f"{OPERATORS.get(cell['oper'], cell['oper'])} / {cell['rat']}"
                                         for cell in row["results"])))
        info = QLabel(f"{row['date']} {row['time']} · {cells}")
        info.setWordWrap(True)
        layout.addWidget(info)
        note = QPlainTextEdit(row["note"])
        note.setPlaceholderText(tr("Poznámka k měření"))
        layout.addWidget(note, 1)
        environment = environment_switch(layout, row["tags"][0])
        checkboxes = [tag_box(tag) for tag in OPTIONAL_TAGS]
        for checkbox in checkboxes:
            checkbox.setChecked(checkbox.property("tag") in row["tags"])
            layout.addWidget(checkbox)
        controls = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        controls.button(QDialogButtonBox.StandardButton.Save).setText(tr("Uložit"))
        controls.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Zrušit"))
        controls.accepted.connect(dialog.accept)
        controls.rejected.connect(dialog.reject)
        layout.addWidget(controls)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            tags = [environment.checkedButton().property("tag")]
            tags.extend(checkbox.property("tag") for checkbox in checkboxes if checkbox.isChecked())
            self.store.annotate(self.map_id, ids, note.toPlainText(), tags)
            self.reload_rows()

    def detach(self):
        ids = self.selected_ids()
        if ids and QMessageBox.question(self, tr("Odebrat měření"),
                                       tr("Odebrat {} přiřazení včetně jejich poznámek z tohoto podkladu?").format(len(ids))) == QMessageBox.StandardButton.Yes:
            self.cancel_place()
            self.store.detach(self.map_id, ids)
            self.reload_rows()

    def rows_for_map(self, map_id):
        return self.rows if map_id == self.map_id else self.store.measurement_rows(map_id)

    def choose_export_modes(self, heading):
        dialog = QDialog(self)
        dialog.setWindowTitle(heading)
        layout = QVBoxLayout(dialog)
        main = self.store.location(self.location_id)
        missing = not self.store.references(main)
        floors = self.store.floors(self.location_id)
        unpaired = []
        for floor in floors:
            if self.store.floor_alignment(floor["id"]):
                continue
            background = self.store.location(floor["id"])
            if not self.store.references(background) and background["image"] != main["image"]:
                unpaired.append(floor)
        if missing or unpaired:
            reasons = []
            if missing:
                reasons.append(tr("Hlavní podklad není kalibrovaný."))
            if unpaired:
                reasons.append(tr("Chybí párování pater: ") + ", ".join(f["name"] for f in unpaired))
            warning = QLabel("⚠ " + "\n".join(reasons) +
                             tr("\nPro přesné umístění podle GPS a určení vzdáleností je nutná kalibrace. V exportu mohou některá měření chybět nebo být chybně umístěna."))
            warning.setTextFormat(Qt.TextFormat.PlainText)
            warning.setWordWrap(True)
            warning.setMinimumWidth(390)
            warning.setStyleSheet(CALIBRATION_WARNING)
            layout.addWidget(warning)
        layout.addWidget(QLabel(tr("Typ měření")))
        modes = QComboBox()
        modes.addItems([tr(label) for label in EXPORT_MODES])
        layout.addWidget(modes)
        flat = QCheckBox(tr("Plochý export – sloučit všechna patra na Hlavní podklad"))
        if floors:
            layout.addWidget(flat)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        if missing or unpaired:
            proceed = buttons.button(QDialogButtonBox.StandardButton.Ok)
            proceed.setText(tr("Pokračovat bez kalibrace") if missing else tr("Pokračovat bez párování"))
            fix = buttons.addButton(tr("Kalibrovat…") if missing else tr("Párovat patro…"),
                                    QDialogButtonBox.ButtonRole.ActionRole)
            fix.setDefault(True)

            def correct_background():
                dialog.reject()
                self.floor.setCurrentIndex(self.floor.findData(self.location_id if missing else unpaired[0]["id"]))
                self.calibrate()

            fix.clicked.connect(correct_background)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if not dialog.exec():
            return (), False
        return list(EXPORT_MODES.values())[modes.currentIndex()], flat.isChecked()

    def export_floor(self, main, floor_id, rows, modes, *, flat=False, csv=False):
        floor = self.store.location(floor_id)
        link = self.store.floor_alignment(floor_id)
        if link:
            alignment = ImageAlignment(link[1])
            plans = [] if flat or csv else [floor_plan(floor, alignment, link[2])]
            background = dict(main, name=floor["name"], plans=plans, on_main=True)
            return background, project_rows(rows, alignment)
        if not flat and not csv and "WiFi" in modes and main["image"] == floor["image"]:
            floor = dict(floor, plans=load_plans(self.store, floor_id))
        return floor, rows

    def flat_export_data(self, heading, location, items, floors, modes):
        selected = [(floor, [row for row in rows if row["mode"] in modes]) for floor, rows in floors]
        try:
            main, merged, approximate = flatten_floors(
                location, [row for row in items if row["mode"] in modes], selected, self.store._calibration)
        except ValueError as error:
            QMessageBox.warning(self, heading, str(error))
            return None
        if approximate:
            warning = (tr("U těchto pater nelze převést polohy pomocí GPS kalibrace:\n")
                       + "\n".join(approximate)
                       + tr("\n\nBody se přenesou podle poměru rozměrů obrázků. Při odlišném výřezu nebo natočení nemusí poloha odpovídat. Pokračovat?"))
            if QMessageBox.question(self, heading, warning, QMessageBox.StandardButton.Yes |
                                    QMessageBox.StandardButton.No, QMessageBox.StandardButton.No
                                    ) != QMessageBox.StandardButton.Yes:
                return None
        return main, merged, []

    def export_all_data(self):
        name = datetime.now().strftime("RF-mapper-vsechna-data-%Y-%m-%d-%H%M%S.zip")
        filename, _ = QFileDialog.getSaveFileName(
            self, tr("Data opt-out – všechny lokality včetně GPS a identifikátorů"), name, "ZIP (*.zip)")
        if not filename:
            return
        path = Path(filename)
        if path.suffix.lower() != ".zip":
            path = Path(filename + ".zip")
            if path.exists() and QMessageBox.question(
                    self, "Data opt-out", tr("Přepsat soubor {}?").format(path)) != QMessageBox.StandardButton.Yes:
                return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            try:
                counts = save_data_export(path, self.store)
            finally:
                QApplication.restoreOverrideCursor()
        except (OSError, ValueError, sqlite3.Error) as error:
            QMessageBox.warning(self, "Data opt-out", tr("Export se nezdařil.\n{}").format(error))
            return
        total = counts["locations"] - counts["location_floors"]
        self.status.setText(tr("Data opt-out – lokalit: {}, měření: {}. Uloženo do {}").format(total, counts['measurements'], path))

    def export_location(self):
        self._export_map(pdf=False)

    def export_pdf(self):
        self._export_map(pdf=True)

    def choose_export_ssids(self, counts, *, pdf):
        if len(counts) < 2:
            return [name for name, _ in counts]
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("WiFi sítě v PDF") if pdf else tr("WiFi sítě v HTML"))
        dialog.resize(510, 480)
        layout = QVBoxLayout(dialog)
        hint = QLabel(tr("Vyber SSID pro mapy, statistiky a tabulky. Číslo v závorce udává počet měření, ve kterých se síť objevila. Předvybraná je nejčastěji zachycená síť.") if pdf else
                      tr("Do HTML se uloží jen zaškrtnuté sítě. Číslo v závorce udává počet měření se signálem sítě. Při výběru jediné sítě se mapa otevře jako heatmapa WiFi RSSI."))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        networks = QListWidget()
        layout.addWidget(networks)
        for i, (name, count) in enumerate(counts):
            entry = QListWidgetItem(f"{name or tr("Skryté SSID")}  ({count})", networks)
            entry.setCheckState(Qt.CheckState.Checked if not pdf or not i else Qt.CheckState.Unchecked)
        actions = QHBoxLayout()
        layout.addLayout(actions)

        def select_all(checked):
            for i in range(networks.count()):
                networks.item(i).setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)

        def selected():
            return [name for i, (name, _) in enumerate(counts)
                    if networks.item(i).checkState() == Qt.CheckState.Checked]

        actions.addWidget(button(tr("Vybrat vše"), lambda: select_all(True)))
        actions.addWidget(button(tr("Zrušit výběr"), lambda: select_all(False)))
        actions.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        networks.itemChanged.connect(lambda: buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(bool(selected())))
        actions.addWidget(buttons)
        return selected() if dialog.exec() == QDialog.DialogCode.Accepted else None

    def _export_map(self, *, pdf):
        heading = "Export PDF" if pdf else "Export HTML"
        modes, flat = self.choose_export_modes(heading)
        if not modes:
            return
        location = self.store.location(self.location_id)
        if not self.refresh_sources():
            self.show_issues()
            return
        placed, excluded = export_rows(self.rows_for_map(self.location_id), modes)
        floors = []
        count = len(placed)
        for floor in self.store.floors(self.location_id):
            floor_placed, floor_excluded = export_rows(self.rows_for_map(floor["id"]), modes)
            floors.append(self.export_floor(location, floor["id"], floor_placed, modes, flat=flat))
            count += len(floor_placed)
            excluded.update(floor_excluded)
        if not count:
            QMessageBox.information(self, heading, tr("Vybrané typy nemají žádná umístěná měření s dostupným zdrojem."))
            return
        summary = "\n".join([tr("Exportovaná měření: {}").format(count), *[f"{tr(reason)}: {amount}" for reason, amount in excluded.items()]])
        if flat:
            data = self.flat_export_data(heading, location, placed, floors, modes)
            if data is None:
                return
            location, placed, floors = data
            summary = tr("Plochý export na Hlavní podklad\n") + summary
        ssids = None
        if "WiFi" in modes:
            counts = wifi_counts(chain(placed, *(rows for _, rows in floors)))
            ssids = self.choose_export_ssids(counts, pdf=pdf)
            if ssids is None:
                return
            if not pdf and len(ssids) > 1 and len(ssids) == len(counts):
                ssids = None
            if ssids and not pdf and len(ssids) > 8:
                summary += tr("\nPočet vybraných WiFi sítí: {}").format(len(ssids))
            elif ssids:
                summary += tr("\nVybrané WiFi sítě: ") + ", ".join(name or tr("Skryté SSID") for name in ssids)
        if QMessageBox.question(self, heading, summary) != QMessageBox.StandardButton.Yes:
            return
        name = export_name(location["name"]) + (tr("-plochy") if flat else "")
        if pdf:
            title, suffix, label = tr("Uložit protokol měření"), ".pdf", "PDF"
            name += tr("-protokol")
        else:
            title, suffix, label = tr("Uložit interaktivní mapu"), ".html", "HTML"
        filename, _ = QFileDialog.getSaveFileName(self, title, name + suffix, f"{label} (*{suffix})")
        if not filename:
            return
        path = Path(filename)
        if path.suffix.lower() != suffix:
            path = path.with_suffix(suffix)
        try:
            if "WiFi" in modes:
                location = dict(location, plans=load_plans(self.store, self.location_id))
            if pdf:
                save_pdf(path, location, placed, floors, excluded=excluded, modes=modes, ssids=ssids)
            else:
                save_html(path, location, placed, floors, modes=modes, ssids=ssids)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, heading, str(error))
            return
        self.status.setText(tr("Protokol uložen: {}").format(path) if pdf else tr("Mapa uložena: {}").format(path))
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))

    def export_csv(self):
        modes, flat = self.choose_export_modes("Export CSV")
        if not modes:
            return
        location = self.store.location(self.location_id)
        items = self.rows_for_map(self.location_id)
        floors = [self.export_floor(location, floor["id"], self.rows_for_map(floor["id"]), modes, csv=True)
                  for floor in self.store.floors(self.location_id)]
        if not any(row["assigned"] is not None and row["mode"] in modes
                   for row in chain(items, *(rows for _, rows in floors))):
            QMessageBox.information(self, "Export CSV", tr("Vybrané typy nemají v lokalitě žádná přiřazená měření."))
            return
        if flat:
            data = self.flat_export_data("Export CSV", location, items, floors, modes)
            if data is None:
                return
            location, items, floors = data
        selected = QFileDialog.getExistingDirectory(self, tr("Vyber cílovou složku pro export CSV"))
        if not selected:
            return
        try:
            directory, counts = save_location_csv(Path(selected), location, items, self.store.references(location),
                                                  [(floor, rows, self.store.references(floor)) for floor, rows in floors],
                                                  modes=modes)
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, "Export CSV", str(error))
            return
        summary = " · ".join(f"{mode}: {counts[mode]}" for mode in modes)
        self.status.setText(tr("CSV uložena: {} · Počet řádků · {}").format(directory, summary))
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory.resolve())))


def run(argv=None):
    parser = argparse.ArgumentParser(description=tr("{} – lokální editor map pokrytí").format(APP_NAME))
    parser.add_argument("--data", type=Path, help=tr("Cesta ke složce data"))
    parser.add_argument("--database", type=Path, help=tr("Umístění lokální databáze"))
    args = parser.parse_args(argv)
    app = QApplication(sys.argv[:1])
    set_language(preferences().value("language", "en"))
    # Preserve the existing database location across the rename.
    app.setApplicationName("MereniIoT")
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("icon.ico"))))
    database = args.database or Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)) / "lokality.sqlite3"
    store = Store(database)
    try:
        saved = store.setting("data_root")
        base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
        options = [base / "data", Path.cwd() / "data", base.parent / "data", base.parent.parent / "data"]
        root = args.data or (Path(saved) if saved else next((path for path in options if any(
            (path / kind).is_dir() for kind in ("IoT", "WiFi"))), options[0]))
        editor = Editor(store, root.resolve())
        editor.show()
        return app.exec()
    finally:
        store.close()
