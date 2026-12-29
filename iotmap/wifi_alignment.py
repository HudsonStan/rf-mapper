from .i18n import tr
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QHeaderView, QAbstractItemView,
)

from .geo import ImageAlignment, netspot_image_alignment, within_image
from .map_view import MapView
from .plans import Plan, plan_ink


def sample_position(item):
    return item["wifi"]["raw_x"], item["wifi"]["raw_y"]


def sample_label(item):
    wifi = item["wifi"]
    return f"#{wifi['sample']} · {item['time']} · {wifi['snapshot']}"


class WifiAlignmentDialog(QDialog):
    def __init__(self, parent, location, name, image, samples, saved, source_frame=None, *,
                 zone_scale=None, source_setup=False, overlay=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Párování WiFi · {}").format(location['name']))
        self.resize(1060, 735)
        self.setMinimumSize(780, 560)
        self.location = location
        self.samples = {item["id"]: item for item in samples if None not in sample_position(item)}
        if len(self.samples) < 3:
            raise ValueError(tr("Projekt potřebuje alespoň tři WiFi vzorky se souřadnicemi."))
        self.pairs = [list(pair) for pair in saved] if saved else [[None] * 4 for _ in range(3)]
        self.source_frame = source_frame or []
        self.zone_scale = zone_scale
        self.netspot_model = netspot_image_alignment(zone_scale)
        self.source_model = ImageAlignment(self.source_frame) if self.source_frame else self.netspot_model
        self.source_setup = source_setup
        self.name = name
        self.image = image

        layout = QVBoxLayout(self)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self._show_hint()
        layout.addWidget(self.hint)
        views = QHBoxLayout()
        self.source = self._view(views, name, image)
        self.target = self._view(views, location["name"], location["image"])
        if self.source.image.isNull():
            raise ValueError(tr("Vložený podklad projektu NetSpot nelze přečíst."))
        self.source.picked.connect(self._source_pick)
        self.target.picked.connect(self._target_pick)
        layout.addLayout(views, 1)
        self.source_positions = self._source_positions()
        self.position_ids = {sample_position(item): item_id for item_id, item in self.samples.items()}

        self.table = QTableWidget(3, 3)
        self.table.setHorizontalHeaderLabels([tr("Vzorek NetSpot"), tr("X v podkladu lokality"), tr("Y v podkladu lokality")])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.table.verticalHeader().setDefaultSectionSize(25)
        self.table.setFixedHeight(126)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        layout.addWidget(self.table)
        self.table.setCurrentCell(0, 0)
        self.table.currentCellChanged.connect(self._sync_sample)

        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel(tr("Vzorek pro vybranou dvojici")))
        self.sample_list = QComboBox()
        self.sample_list.addItem(tr("Vyber vzorek"), None)
        for item_id, item in self.samples.items():
            self.sample_list.addItem(sample_label(item), item_id)
        self.sample_list.currentIndexChanged.connect(self._choose_sample)
        toolbar.addWidget(self.sample_list, 1)
        clear = QPushButton(tr("Vymazat dvojici"))
        clear.clicked.connect(self._clear_pair)
        toolbar.addWidget(clear)
        layout.addLayout(toolbar)

        self.add_all = QCheckBox(tr("Přidat do lokality všechny vzorky z této zóny"))
        self.add_all.setChecked(not any(item["assigned"] is not None for item in samples))
        if not source_setup:
            options = QHBoxLayout()
            options.addWidget(self.add_all)
            options.addStretch()
            source_button = QPushButton(tr("Kalibrovat levý podklad…"))
            source_button.clicked.connect(self._calibrate_source_image)
            options.addWidget(source_button)
            self.reset_source_button = QPushButton(tr("Použít měřítko NetSpotu"))
            self.reset_source_button.clicked.connect(self._reset_source_image)
            self.reset_source_button.setVisible(bool(self.source_frame and self.netspot_model))
            options.addWidget(self.reset_source_button)
            layout.addLayout(options)
        self.overlay = None
        if overlay is not None and not source_setup:
            row = QHBoxLayout()
            self.overlay = QCheckBox(tr("Promítnout půdorys na hlavní podklad"))
            self.overlay.setChecked(bool(overlay))
            self.strength = QSpinBox()
            self.strength.setRange(1, 100)
            self.strength.setSuffix(" %")
            self.strength.setValue(overlay or 60)
            row.addWidget(self.overlay)
            row.addWidget(QLabel(tr("Ztmavení černých čar")))
            row.addWidget(self.strength)
            row.addStretch()
            layout.addLayout(row)
            self.base_plans = dict(location).get("plans", [])
            self.ink = None
            self.overlay.toggled.connect(self._refresh)
            self.strength.valueChanged.connect(self._refresh)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        controls = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.save_button = controls.button(QDialogButtonBox.StandardButton.Save)
        self.save_button.setText(tr("Uložit párování"))
        controls.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Zrušit"))
        controls.accepted.connect(self.accept)
        controls.rejected.connect(self.reject)
        layout.addWidget(controls)
        self._sync_sample()
        self._refresh()

    @staticmethod
    def _view(layout, name, image):
        column = QVBoxLayout()
        label = QLabel(name)
        label.setObjectName("section")
        label.setWordWrap(True)
        column.addWidget(label)
        view = MapView()
        view.set_image(image)
        view.mode = "reference"
        column.addWidget(view, 1)
        fit = QPushButton(tr("Celý podklad"))
        fit.clicked.connect(view.fit_image)
        column.addWidget(fit, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addLayout(column, 1)
        return view

    def _source_positions(self):
        if self.source_model is None:
            return {}
        return {key: self.source_model.pixel(*sample_position(item)) for key, item in self.samples.items()}

    def _show_hint(self):
        if self.source_setup:
            self.hint.setText(tr("Vyber tři známé vzorky podle čísla nebo času a klikni na jejich skutečná místa v podkladu vpravo."))
        elif self.source_model:
            self.hint.setText(tr("Klikni na známé místo v levé mapě a na odpovídající místo vpravo. Pro přepočet poloh vyber tři různé dvojice."))
        else:
            self.hint.setText(tr("Projekt nemá použitelné měřítko. Vyber tři známé vzorky podle čísla nebo času a klikni na jejich skutečná místa vpravo."))

    def _calibrate_source_image(self):
        location = {"name": self.name, "image": self.image, "width": self.source.image.width(),
                    "height": self.source.image.height()}
        dialog = WifiAlignmentDialog(self, location, tr("Vzorky NetSpot"), self.image, list(self.samples.values()),
                                     self.source_frame, zone_scale=self.zone_scale, source_setup=True)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._set_source_frame(dialog.pairs)

    def _reset_source_image(self):
        self._set_source_frame([])

    def _set_source_frame(self, pairs):
        self.source_frame = pairs
        self.source_model = ImageAlignment(pairs) if pairs else self.netspot_model
        self.source_positions = self._source_positions()
        self._show_hint()
        self.reset_source_button.setVisible(bool(pairs and self.netspot_model))
        for index, pair in enumerate(self.pairs):
            if tuple(pair[:2]) not in self.position_ids:
                self.pairs[index] = [None] * 4
        self._sync_sample()
        self._refresh()

    def _row(self):
        return max(0, self.table.currentRow())

    def _sync_sample(self, *_):
        pair = self.pairs[self._row()]
        self.sample_list.blockSignals(True)
        self.sample_list.setCurrentIndex(max(0, self.sample_list.findData(self.position_ids.get(tuple(pair[:2])))))
        self.sample_list.blockSignals(False)

    def _choose_sample(self, *_):
        self._set_sample(self.sample_list.currentData())

    def _set_sample(self, item_id):
        self.pairs[self._row()][:2] = sample_position(self.samples[item_id]) if item_id is not None else (None, None)
        self._sync_sample()
        self._refresh()

    def _source_pick(self, x, y, item_id):
        if item_id in self.samples:
            self._set_sample(item_id)
        elif self.source_model is not None and not self.source_setup:
            self.pairs[self._row()][:2] = self.source_model.source_point(x, y)
            self._sync_sample()
            self._refresh()
        else:
            self.status.setText(tr("Klikni na značku vzorku nebo jej vyber podle čísla v nabídce."))

    def _target_pick(self, x, y, _):
        row = self._row()
        if self.pairs[row][0] is None:
            self.status.setText(tr("Nejdřív vyber odpovídající vzorek NetSpot vlevo."))
            return
        self.pairs[row][2:] = [x, y]
        self._refresh()
        if row < 2 and self.pairs[row + 1][2] is None:
            self.table.setCurrentCell(row + 1, 0)

    def _clear_pair(self):
        self.pairs[self._row()] = [None] * 4
        self._sync_sample()
        self._refresh()

    def overlay_strength(self):
        return self.strength.value() if self.overlay and self.overlay.isChecked() and self.source_model else 0

    def _refresh(self):
        if self.overlay is not None:
            self.overlay.setEnabled(self.source_model is not None)
            self.overlay.setToolTip(tr("Bílá je průhledná.") if self.source_model else tr("Nejprve kalibrujte levý podklad."))
            self.strength.setEnabled(bool(self.overlay_strength()))
            self.target.plans = self.base_plans
            self.target.viewport().update()
        source_refs, target_refs = [], []
        for index, pair in enumerate(self.pairs):
            item_id = self.position_ids.get(tuple(pair[:2]))
            label = "" if item_id is None else sample_label(self.samples[item_id])
            if item_id is not None:
                if item_id in self.source_positions:
                    source_refs.append((*self.source_positions[item_id], index, item_id))
            elif pair[0] is not None and self.source_model is not None:
                x, y = self.source_model.pixel(*pair[:2])
                label = tr("Místo na mapě · {:.1f}, {:.1f}").format(x, y)
                source_refs.append((x, y, index, None))
            if pair[2] is not None:
                target_refs.append((pair[2], pair[3], index, None))
            fields = (label, *("" if value is None else f"{value:.1f}" for value in pair[2:]))
            for col, value in enumerate(fields):
                self.table.setItem(index, col, QTableWidgetItem(value))
        source_samples = [(*point, item_id, sample_label(self.samples[item_id]))
                          for item_id, point in self.source_positions.items()
                          if within_image(*point, self.source.image.width(), self.source.image.height())]
        self.source.show_alignment(source_samples, source_refs)

        target_samples = []
        complete = all(None not in pair for pair in self.pairs)
        self.save_button.setEnabled(False)
        if complete:
            try:
                model = ImageAlignment(self.pairs)
            except ValueError as error:
                self.status.setText(str(error))
            else:
                if self.overlay_strength():
                    if self.ink is None:
                        self.ink = plan_ink(QImage.fromData(self.image))
                    plan = Plan(self.ink, self.source_model, model, self.overlay_strength())
                    self.target.plans = [*self.base_plans, plan]
                for item in self.samples.values():
                    x, y = model.pixel(*sample_position(item))
                    if within_image(x, y, self.location["width"], self.location["height"]):
                        target_samples.append((x, y, item["id"], sample_label(item)))
                count = len(target_samples)
                self.status.setText(tr("Náhled přepočtu · {} vzorků na mapě, {} mimo podklad").format(count, len(self.samples) - count))
                self.save_button.setEnabled(True)
        else:
            self.status.setText(tr("Po třetí dvojici se zobrazí náhled všech přepočtených poloh."))
        self.target.show_alignment(target_samples, target_refs)


class FloorAlignmentDialog(QDialog):
    def __init__(self, parent, floor, main, saved, rows):
        super().__init__(parent)
        self.setWindowTitle(tr("Párování patra · {}").format(floor['name']))
        self.resize(1100, 720)
        self.pairs = saved[1] if saved else [[None] * 4 for _ in range(3)]
        self.ink = plan_ink(QImage.fromData(floor["image"]))
        self.points = {r["point_id"]: (r["x"], r["y"]) for r in rows if r["point_id"] is not None}
        layout = QVBoxLayout(self)
        hint = QLabel(tr("Klikni na bod v půdorysu vlevo a na stejné místo na hlavní mapě vpravo. Vyber tři vzdálené rohy budovy, které neleží na jedné přímce."))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        views = QHBoxLayout()
        self.source = WifiAlignmentDialog._view(views, floor["name"], floor["image"])
        self.target = WifiAlignmentDialog._view(views, tr("Hlavní podklad"), main["image"])
        layout.addLayout(views, 1)
        self.source.picked.connect(lambda x, y, _: self.pick(0, x, y))
        self.target.picked.connect(lambda x, y, _: self.pick(2, x, y))
        options = QHBoxLayout()
        self.index = QComboBox()
        self.index.addItems([tr("Dvojice 1"), tr("Dvojice 2"), tr("Dvojice 3")])
        options.addWidget(self.index)
        clear = QPushButton(tr("Vymazat dvojici"))
        clear.clicked.connect(self.clear_pair)
        options.addWidget(clear)
        options.addStretch()
        options.addWidget(QLabel(tr("Ztmavení černých čar")))
        self.strength = QSpinBox()
        self.strength.setRange(1, 100)
        self.strength.setSuffix(" %")
        self.strength.setValue(saved[2] if saved else 60)
        self.strength.valueChanged.connect(self.refresh)
        options.addWidget(self.strength)
        layout.addLayout(options)
        self.status = QLabel()
        layout.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.save = buttons.button(QDialogButtonBox.StandardButton.Save)
        self.save.setText(tr("Uložit párování"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Zrušit"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.refresh()

    def clear_pair(self):
        self.pairs[self.index.currentIndex()] = [None] * 4
        self.refresh()

    def pick(self, offset, x, y):
        i = self.index.currentIndex()
        self.pairs[i][offset:offset+2] = [x, y]
        if None not in self.pairs[i]:
            self.index.setCurrentIndex(next((j for j, p in enumerate(self.pairs) if None in p), i))
        self.refresh()

    def refresh(self):
        self.save.setEnabled(False)
        self.target.plans = []
        self.target.viewport().update()
        samples = []
        if any(None in p for p in self.pairs):
            self.status.setText(tr("Po výběru tří dvojic se vpravo zobrazí půdorys i měřicí body."))
        else:
            try:
                model = ImageAlignment(self.pairs)
            except ValueError as error:
                self.status.setText(str(error))
            else:
                self.target.plans = [Plan(self.ink, None, model, self.strength.value())]
                for key, point in self.points.items():
                    x, y = model.pixel(*point)
                    if self.target.sceneRect().contains(x, y):
                        samples.append((x, y, key, ""))
                self.status.setText(tr("Na hlavní mapě je {} z {} měřicích bodů.").format(len(samples), len(self.points)))
                self.save.setEnabled(True)
        self.source.show_references([(i, (p[0], p[1])) for i, p in enumerate(self.pairs, 1) if p[0] is not None])
        self.target.show_alignment(samples, [(p[2], p[3], i, None) for i, p in enumerate(self.pairs, 1)
                                             if p[2] is not None])
