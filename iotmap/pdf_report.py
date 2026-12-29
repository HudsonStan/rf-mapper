"""Offline A4 measurement reports for one location."""
from .i18n import tr, language
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from math import isfinite
from statistics import median

from PySide6.QtCore import QIODevice, QPointF, QRectF, QSaveFile, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen

from . import DEFAULT_FLOOR_NAME, __version__
from .measurements import OPERATORS
from .wifi import ssid, wifi_counts


LIMITS = {"RSRP": -110, "RSSI": -75}
INK, GREEN, RED, AMBER, GREY = "#18342f", "#08735c", "#b52e39", "#975100", "#566671"
STATES = {"Slabý": RED, "Pokles": AMBER, "Bez hodnoty": GREY, "V limitu": GREEN}


@dataclass
class Reading:
    floor: str
    point: int
    network: str
    metric: str
    values: list = field(default_factory=list)
    samples: int = 0

    @property
    def signal(self):
        return median(self.values) if self.values else None

    @property
    def state(self):
        if not self.values:
            return "Bez hodnoty"
        if self.signal < LIMITS[self.metric]:
            return "Slabý"
        return "Pokles" if min(self.values) < LIMITS[self.metric] else "V limitu"


def wifi_name(name):
    return f"WiFi · {name}" if name else tr("WiFi · skryté SSID")


def analyze(floor, items, ssids=None):
    if ssids is None:
        ssids = [name for name, count in wifi_counts(items)]

    points, readings = {}, {}
    for item in items:
        number = points.setdefault(item["point_id"], (len(points) + 1, item["x"], item["y"]))[0]
        wifi = item["mode"] == "WiFi"
        metric = "RSSI" if wifi else "RSRP"
        # Each scan contributes at most one value per network, regardless of cell count.
        scan = defaultdict(list)
        if wifi:
            # Scans without the requested SSID still belong on its coverage map.
            for name in ssids:
                scan[wifi_name(name)] = []
            if not ssids:
                scan[tr("WiFi · bez zachycené sítě")] = []
        for cell in item["results"] or ([] if wifi else [{}]):
            if wifi:
                if ssid(cell) not in ssids:
                    continue
                network = wifi_name(ssid(cell))
            else:
                operator = cell.get("oper") or tr("neznámý operátor")
                network = " · ".join((OPERATORS.get(operator, operator), cell.get("rat") or tr("neuvedeno"), item["mode"]))
            values = scan[network]
            value = cell.get("values", {}).get(metric)
            if isinstance(value, (int, float)) and isfinite(value):
                values.append(value)
        for network, values in scan.items():
            row = readings.setdefault((number, network), Reading(floor, number, network, metric))
            row.samples += 1
            if values:
                row.values.append(max(values))
    return list(points.values()), list(readings.values())


def fmt(value):
    return "—" if value is None else f"{value:.1f}".replace(".", "," if language() == "cs" else ".")


class Report:
    def __init__(self, painter, writer, name):
        self.p = painter
        self.writer = writer
        self.name = name
        self.page = 0
        self.created = datetime.now().strftime("%d.%m.%Y  %H:%M")

    def text(self, x, y, width, text, size=21, color=INK, bold=False, height=40):
        font = QFont("Segoe UI")
        font.setPixelSize(size)
        font.setBold(bold)
        self.p.setFont(font)
        self.p.setPen(QColor(color))
        label = self.p.fontMetrics().elidedText(str(text), Qt.TextElideMode.ElideRight, int(width))
        self.p.drawText(QRectF(x, y, width, height), Qt.AlignmentFlag.AlignVCenter, label)

    def start(self, title, caption):
        if self.page and not self.writer.newPage():
            raise OSError(tr("Nelze přidat stránku do protokolu."))
        self.page += 1
        self.p.setWindow(0, 0, 1500, 1040)
        self.p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.text(24, 8, 320, tr("MĚŘENÍ  /  IoT + WiFi"), 20, GREEN, True)
        self.text(365, 8, 880, self.name, 20, GREY)
        self.text(1260, 8, 220, self.created, 19, GREY)
        self.p.fillRect(24, 54, 1452, 3, QColor(GREEN))
        size = 39 if len(title) < 45 else 31
        self.text(24, 66, 1452, title, size, INK, True, 60)
        self.text(24, 128, 1452, caption, 21, GREY)
        self.p.fillRect(24, 977, 1452, 2, QColor("#c7dad4"))
        self.text(24, 984, 1200, tr("Protokol měření    /    RF-mapper {}").format(__version__), 18, GREY)
        self.text(1330, 984, 145, tr("Strana {}").format(self.page), 18, GREEN, True)

    def line(self, y, widths, cells, header=False, shade=False, status=None):
        if header or shade:
            self.p.fillRect(24, y, 1452, 42, QColor(GREEN if header else "#edf5f2"))
        x = 33
        for i, (width, cell) in enumerate(zip(widths, cells)):
            color = STATES[status] if status and i == len(cells)-1 else INK
            self.text(x, y, width-16, tr(cell) if status and i == len(cells)-1 else cell, 19, "white" if header else color, header or i == 0)
            x += width

    def table(self, title, caption, widths, headers, rows, *, top=190, status=False):
        y = top
        for i, cells in enumerate(rows):
            if y > 921:
                self.start(title + tr("  /  pokračování"), caption)
                y = 190
            if not i or y == 190:
                self.line(y, widths, headers, header=True)
                y += 43
            self.line(y, widths, cells, shade=i % 2 == 0, status=cells[-1] if status else None)
            y += 43

    def overview(self, datasets, excluded, modes):
        dates = sorted(item["date"] for _, _, items, _, _ in datasets for item in items if item["date"])
        period = " – ".join(dict.fromkeys(dates[:1] + dates[-1:])) or tr("neuvedeno")
        caption = tr("Období měření  {}     /     Výběr  {}").format(period, ', '.join(modes))
        self.start(tr("Protokol měření"), caption)
        totals = (len(datasets), sum(len(d[2]) for d in datasets), sum(len(d[3]) for d in datasets),
                  sum(excluded.values()))
        for i, (label, count) in enumerate(zip((tr("Pater"), tr("Měření"), tr("Míst"), tr("Vynecháno")), totals)):
            x = 24 + i * 365
            self.p.fillRect(x, 190, 357, 116, QColor("#edf5f2"))
            self.text(x+18, 198, 310, label, 20, GREY)
            self.text(x+18, 237, 310, count, 38, GREEN, True, 56)
        self.text(24, 318, 1452, tr("Vynechaná měření podle důvodu     ") +
                  "  ·  ".join(f"{tr(key)} ({n})" for key, n in excluded.items()) if excluded else
                  tr("Z vybraných přiřazených měření nebylo žádné vynecháno."))
        self.text(24, 380, 1452, tr("Statistika signálu podle sítě"), 26, GREEN, True)
        self.text(24, 430, 1452, tr("V každém měření vybíráme nejsilnější buňku dané sítě nebo nejsilnější přístupový bod daného SSID."))
        self.text(24, 470, 1452, tr("Pro každé místo a síť počítáme medián těchto hodnot. Tabulka shrnuje mediány míst v dBm napříč patry."))
        self.text(24, 510, 1452, tr("Slabý signál znamená medián pod mezí. Pokles označuje jednotlivé hodnoty pod mezí při vyhovujícím mediánu."))
        self.text(24, 550, 1452, tr("Orientační meze    /    NB-IoT a LTE-M   RSRP {} dBm     /     WiFi   RSSI {} dBm").format(LIMITS['RSRP'], LIMITS['RSSI']), 21, GREEN, True)
        groups = defaultdict(list)
        for _, _, _, _, readings in datasets:
            for row in readings:
                groups[row.network].append(row)
        rows = []
        for network, group in sorted(groups.items()):
            values = [r.signal for r in group if r.values]
            rows.append((network, group[0].metric, len(group), len(group)-len(values),
                         fmt(min(values, default=None)), fmt(median(values) if values else None),
                         fmt(max(values, default=None)), sum(r.state == "Slabý" for r in group),
                         sum(r.state == "Pokles" for r in group)))
        self.table(tr("Statistika signálu podle sítě"), tr("Mediány míst v dBm napříč patry."),
                   [420, 130, 95, 155, 124, 135, 120, 136, 137],
                   [tr("Síť"), tr("Metrika"), tr("Míst"), tr("Bez hodnoty"), "Min.", tr("Medián"), "Max.", tr("Slabý"), tr("Pokles")], rows, top=620)

    def floor_map(self, floor, background, items, points, readings):
        if not readings:
            return
        image = QImage.fromData(background["image"])
        if image.isNull():
            raise ValueError(tr("Nelze načíst mapu patra {}.").format(floor))
        positions = {n: (x, y) for n, x, y in points}
        networks = defaultdict(list)
        for row in readings:
            networks[row.network].append(row)
        for network, group in sorted(networks.items()):
            metric = group[0].metric
            self.start(network, tr("Patro   {}     /     Medián {} v dBm     /     Mez slabého signálu   {} dBm     /     Míst   {}").format(floor, metric, LIMITS[metric], len(group)))
            # Focus on the measured area, keeping at least one fifth of the original map.
            area = QRectF(24, 186, 1070, 765)
            xs, ys = zip(*(positions[r.point] for r in group))
            width, height = background["width"], background["height"]
            scale = min(area.width()/max(width/5, (max(xs)-min(xs))*1.18),
                        area.height()/max(height/5, (max(ys)-min(ys))*1.18),
                        5*min(area.width()/width, area.height()/height))
            def origin(start, span, extent, values):
                size = extent*scale
                if size <= span:
                    return start + (span-size)/2
                shift = span/2 - (min(values)+max(values))*scale/2
                return start + max(span-size, min(0, shift))

            left = origin(area.left(), area.width(), width, xs)
            top = origin(area.top(), area.height(), height, ys)
            self.p.fillRect(area, QColor("#f2f5f4"))
            self.p.save()
            self.p.setClipRect(area.intersected(QRectF(left, top, width*scale, height*scale)))
            self.p.translate(left, top)
            self.p.scale(scale, scale)
            self.p.drawImage(QRectF(0, 0, width, height), image)
            for plan in dict(background).get("plans", ()):
                plan.draw(self.p, full_resolution=True)
            self.p.restore()
            markers = [(r, left + positions[r.point][0]*scale, top + positions[r.point][1]*scale)
                       for r in group]
            self.markers(markers, area)
            self.map_summary(group, metric)

    def markers(self, markers, area):
        # Draw weak points last. Keep labels clear of other dots and labels.
        occupied = []
        for row, x, y in sorted(markers, key=lambda m: list(STATES).index(m[0].state), reverse=True):
            radius = 7 if row.state == "Slabý" else 5
            self.p.setBrush(QColor(STATES[row.state]))
            self.p.setPen(QPen(QColor("white"), 1.6))
            self.p.drawEllipse(QPointF(x, y), radius, radius)
            occupied.append(QRectF(x-8, y-8, 16, 16))
        weak = sorted((m for m in markers if m[0].state == "Slabý"), key=lambda m: m[0].signal)
        font = QFont("Segoe UI")
        font.setPixelSize(16)
        font.setBold(True)
        self.p.setFont(font)
        for row, x, y in weak:
            label = str(row.point)
            w = self.p.fontMetrics().horizontalAdvance(label) + 10
            for dx, dy in [(9,-12), (-9-w,-12), (-w/2,-33), (-w/2,9),
                           (7,-31), (-w-7,-31), (7,7), (-w-7,7)]:
                box = QRectF(x+dx, y+dy, w, 24)
                if area.contains(box) and not any(box.intersects(other) for other in occupied):
                    occupied.append(box)
                    self.p.setPen(QPen(QColor(RED), 1))
                    self.p.setBrush(QColor("white"))
                    self.p.drawRoundedRect(box, 4, 4)
                    self.p.drawText(box, Qt.AlignmentFlag.AlignCenter, label)
                    break

    def map_summary(self, group, metric):
        self.p.fillRect(1112, 186, 364, 765, QColor("#edf5f2"))
        self.text(1134, 202, 320, tr("Stav signálu"), 24, GREEN, True)
        counts = Counter(r.state for r in group)
        for i, state in enumerate(("V limitu", "Pokles", "Slabý", "Bez hodnoty")):
            y = 257 + i*43
            self.p.setPen(Qt.PenStyle.NoPen)
            self.p.setBrush(QColor(STATES[state]))
            self.p.drawEllipse(QPointF(1143, y+20), 7, 7)
            self.text(1164, y, 215, tr(state), 20)
            self.text(1390, y, 78, counts[state], 21, STATES[state], True)
        self.text(1134, 444, 330, tr("Pokles = jednotlivá hodnota"), 18, GREY)
        self.text(1134, 470, 330, tr("pod mezí při dobrém mediánu."), 18, GREY)
        if metric == "RSSI":
            self.text(1134, 496, 330, tr("Šedá = bez RSSI této sítě."), 18, GREY)
        self.p.fillRect(1134, 540, 320, 2, QColor("#c7dad4"))
        weak = sorted((r for r in group if r.state == "Slabý"), key=lambda r: r.signal)
        self.text(1134, 549, 320, tr("Slabá místa"), 24, RED if weak else INK, True)
        if weak:
            self.text(1134, 598, 110, tr("Bod"), 18, GREY, True)
            self.text(1260, 598, 200, f"{metric} (dBm)", 18, GREY, True)
            for i, row in enumerate(weak[:7]):
                self.text(1134, 639+i*36, 110, row.point, 20, INK, True)
                self.text(1260, 639+i*36, 190, fmt(row.signal), 20, RED, True)
            if len(weak) > 7:
                self.text(1134, 899, 330, tr("Dalších {} míst v tabulce.").format(len(weak) - 7), 18, GREY)
        else:
            self.text(1134, 609, 330, tr("Žádný medián pod mezí.") if any(r.values for r in group)
                      else tr("Bez platného měření."), 20)

    def details(self, floor, readings):
        if not readings:
            return
        title = tr("Výsledky podle bodů  /  ") + floor
        caption = tr("Mapa čísluje slabá místa. Podíl udává počet platných hodnot z měření dané sítě. Signál je v dBm.")
        self.start(title, caption)
        rows = [(r.point, r.network, r.metric, f"{len(r.values)} / {r.samples}", fmt(min(r.values, default=None)),
                 fmt(r.signal), fmt(max(r.values, default=None)), r.state)
                for r in sorted(readings, key=lambda r: (r.point, r.network))]
        self.table(title, caption, [90, 460, 145, 140, 135, 145, 135, 202],
                   [tr("Bod"), tr("Síť"), tr("Metrika"), tr("Platné"), "Min.", tr("Medián"), "Max.", tr("Stav")], rows, status=True)

    def conclusion(self, datasets):
        rows = [r for *_, readings in datasets for r in readings]
        issues = sorted((r for r in rows if r.state != "V limitu"),
                        key=lambda r: (list(STATES).index(r.state), min(r.values, default=0)-LIMITS[r.metric]))
        weak, dips, missing = (sum(r.state == state for r in rows) for state in ("Slabý", "Pokles", "Bez hodnoty"))
        valid = len(rows)-missing
        title = tr("Závěrečné vyhodnocení")
        caption = tr("Každou síť hodnotíme v daném bodě zvlášť. Výsledky platí pouze pro měřená místa a zaznamenané sítě.")
        self.start(title, caption)
        result = (tr("Slabý signál u {} z {} hodnocených dvojic bod–síť ({} %).").format(weak, valid, fmt(100 * weak / valid))
                  if valid else tr("Bez platných hodnot nelze sílu signálu posoudit."))
        self.text(24, 198, 1452, result, 30, RED if weak else INK, True, 55)
        self.text(24, 266, 1452, tr("Pokles při vyhovujícím mediánu  {}    /    Bez platné hodnoty  {}    /    V limitu bez poklesu  {}").format(dips, missing, valid - weak - dips))
        self.text(24, 322, 1452, tr("Síla signálu sama o sobě nepotvrzuje dostupnost služby ani pokrytí celé plochy."))
        self.text(24, 380, 1452, tr("Problémová místa a chybějící hodnoty") if issues else tr("Všechna hodnocená místa splnila orientační meze."), 26, GREEN, True)
        if issues:
            self.text(24, 434, 1452, tr("Slabá místa ověřte opakovaným měřením. U poklesů prověřte stabilitu v čase a chybějící hodnoty doplňte."))
            self.table(tr("Problémová místa"), tr("Hodnoty v dBm. Číslo bodu se vztahuje k uvedenému patru."),
                       [300, 85, 440, 130, 135, 130, 232],
                       [tr("Patro"), tr("Bod"), tr("Síť"), "Min.", tr("Medián"), tr("Mez"), tr("Stav")],
                       [(r.floor, r.point, r.network, fmt(min(r.values, default=None)), fmt(r.signal),
                         LIMITS[r.metric], r.state) for r in issues], top=510, status=True)


def save_pdf(path, location, placed, floors, *, excluded, modes, ssids=None):
    first = dict(location).get("floor_name") or tr(DEFAULT_FLOOR_NAME)
    maps = [(first, location, placed)] + [(floor["name"], floor, items) for floor, items in floors]
    if ssids is None:
        ssids = [key for key, _ in wifi_counts(item for _, _, rows in maps for item in rows)]
    datasets = [(name, bg, items, *analyze(name, items, ssids)) for name, bg, items in maps]
    output = QSaveFile(str(path))
    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(output.errorString())
    writer = QPdfWriter(output)
    writer.setTitle(tr("Protokol měření – ") + location["name"])
    writer.setResolution(144)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageOrientation(QPageLayout.Orientation.Landscape)
    painter = QPainter()
    if not painter.begin(writer):
        raise OSError(tr("Nelze zahájit zápis PDF."))
    try:
        report = Report(painter, writer, location["name"])
        report.overview(datasets, excluded, modes)
        for data in datasets:
            report.floor_map(*data)
            report.details(data[0], data[-1])
        report.conclusion(datasets)
    finally:
        painter.end()
    if not output.commit():
        raise OSError(output.errorString())
