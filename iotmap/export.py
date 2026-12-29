from .english import EN
from .i18n import tr, language
import base64
import json
import os
import re
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import DEFAULT_FLOOR_NAME, LICENSE_FILE
from .geo import Calibration, Reference
from .measurements import METRICS, OPERATORS, TAGS
from .wifi import WIFI_METRICS, ssid


ASSETS = Path(__file__).with_name("web")


def flatten_floors(location, items, floors, calibration):
    """Prepare a single export map without changing assignments in the editor."""
    width, height = location["width"], location["height"]
    target = calibration(location)
    merged = []
    positions = {}
    approximate = set()
    for background, rows in [(location, items), *floors]:
        on_main = background is location or dict(background).get("on_main")
        source = target if on_main else calibration(background)
        for row in rows:
            if row["assigned"] is None:
                continue
            if row["point_id"] is None:
                merged.append(row)
                continue
            x, y = row["x"], row["y"]
            if not on_main:
                if source and target:
                    projected = target.pixel(*source.gps(x, y))
                    if projected is None or not (0 <= projected[0] <= width and 0 <= projected[1] <= height):
                        raise ValueError(tr("Bod z patra „{}“ leží mimo hlavní podklad. Zkontrolujte kalibraci nebo exportujte po patrech.").format(background['name']))
                    x, y = projected
                elif background["image"] != location["image"]:
                    approximate.add(background["name"])
                    x *= width / background["width"]
                    y *= height / background["height"]
            # Share a marker for coincident points, including calibration round-off.
            point = positions.setdefault((round(x, 6), round(y, 6)), len(positions) + 1)
            merged.append(dict(row, point_id=point, x=x, y=y))
    return dict(location, floor_name=None), merged, sorted(approximate)


def export_rows(items, modes=None):
    placed = []
    excluded = Counter()
    for item in items:
        if item["assigned"] is None or (modes is not None and item["mode"] not in modes):
            continue
        if not item["available"]:
            excluded["Zdroj nedostupný"] += 1
        elif item["point_id"] is None:
            excluded[item["reason"] or "Bez polohy"] += 1
        else:
            placed.append(item)
    return placed, excluded


def _map_payload(label, background, placed, modes, selected):
    points = {}
    wifi_metrics = set()
    has_wifi = False
    fields = ("id", "path", "ordinal", "mode", "date", "time", "duration", "settings", "note", "tags")
    for item in placed:
        if modes is not None and item["mode"] not in modes:
            continue
        point_id = item["point_id"]
        point = points.setdefault(point_id, dict(id=point_id, x=item["x"], y=item["y"], measurements=[]))
        measurement = {key: item[key] for key in fields}
        measurement["results"] = [
            {key: result[key] for key in ("oper", "rat", "band", "values", "cell")}
            for result in item["results"]
            if selected is None or item["mode"] != "WiFi" or ssid(result) in selected
        ]
        if item["mode"] == "WiFi":
            has_wifi = True
            wifi = item["wifi"]
            measurement["wifi"] = {key: wifi[key] for key in ("project", "zone", "snapshot", "sample")}
            wifi_metrics.update(key for result in measurement["results"] for key, value in result["values"].items()
                                if value is not None)
        point["measurements"].append(measurement)
    metrics = {mode: keys for mode, keys in METRICS.items() if modes is None or mode in modes}
    if has_wifi or (not metrics and modes and "WiFi" in modes):
        metrics["WiFi"] = ("RSSI", *[key for key in WIFI_METRICS[1:] if key in wifi_metrics])
    refs = [Reference(**ref) for ref in json.loads(dict(background).get("refs", "[]"))]
    axes = Calibration(refs, background["width"], background["height"]).metric_axes() if refs else None
    return {
        "label": label,
        "metricAxes": axes,
        "width": background["width"],
        "height": background["height"],
        "image": "data:image/png;base64," + base64.b64encode(background["image"]).decode("ascii"),
        "plans": [plan.payload() for plan in dict(background).get("plans", ())],
        "metrics": metrics,
        "points": list(points.values()),
    }


def render_html(location, placed, floors=(), *, modes=None, ssids=None):
    selected = None if ssids is None else set(ssids)
    first_floor_name = dict(location).get("floor_name")
    maps = [_map_payload(first_floor_name or tr(DEFAULT_FLOOR_NAME), location, placed, modes, selected)]
    maps.extend(_map_payload(floor["name"], floor, items, modes, selected) for floor, items in floors)
    payload = {
        "version": 2,
        "location": location["name"],
        "operators": OPERATORS,
        "tags": TAGS,
        "language": language(),
        "tagLabels": {tag: EN[tag] for tag in TAGS},
        "defaultFloor": not first_floor_name,
        "showFloor": bool(first_floor_name) or len(maps) > 1,
        "maps": maps,
    }
    if selected:
        payload["ssids"] = sorted(selected)
    replacements = {
        "__MAP_LICENSE__": LICENSE_FILE.read_text(encoding="utf-8"),
        "__MAP_PAYLOAD__": json.dumps(payload, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c"),
        "__MAP_SCRIPT__": "\n".join((ASSETS / name).read_text(encoding="utf-8") for name in ("idw.js", "map.js")),
    }
    template = (ASSETS / "map.html").read_text(encoding="utf-8")
    template = template.replace("__MAP_LANGUAGE__", language())
    return re.sub(r"__MAP_(?:PAYLOAD|SCRIPT|LICENSE)__", lambda match: replacements[match[0]], template)


def save_html(path, location, placed, floors=(), *, modes=None, ssids=None):
    html = render_html(location, placed, floors, modes=modes, ssids=ssids)
    temp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
            temp = Path(file.name)
            file.write(html)
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def project_rows(rows, alignment):
    """Keep stored floor coordinates unchanged when rendering on the main map."""
    if alignment is None:
        return rows
    result = []
    for row in rows:
        if row["point_id"] is not None:
            x, y = alignment.pixel(row["x"], row["y"])
            row = dict(row, x=x, y=y)
        result.append(row)
    return result
