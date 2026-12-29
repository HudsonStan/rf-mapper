import csv
import re
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from .geo import Calibration, valid_gps
from .measurements import CELL_FIELDS, OPERATORS
from .wifi import WIFI_FIELDS, WIFI_METRICS


COMMON = (
    "Lokalita", "Podklad", "Zdroj", "Zdroj_dostupny", "ID_mereni", "Poradi_v_souboru", "ID_bodu",
    "Datum", "Cas", "Poloha", "Duvod", "X_px", "Y_px", "Lat_WGS84", "Lon_WGS84",
    "Puvodni_Lat", "Puvodni_Lon", "Stitky", "Poznamka",
)
IOT = ("TesterID", "Set_Band", "Set_RAT", "Meas_Dur", "Oper", "Operator", "RAT", "BAND", *CELL_FIELDS)
HEADERS = {
    "BASIC": (*COMMON, *IOT, "Set_Oper", "ICCID", "IPv4", "RSRP", "SINR", "ECL", "TA"),
    "OPR": (*COMMON, *IOT, "RSRP", "RSSI", "RSRQ"),
    "WiFi": (*COMMON, "Projekt_NetSpot", "Zona", "Snapshot", "Snapshot_ID", "Vzorek_ID",
             "NetSpot_X", "NetSpot_Y", "Pasmo_GHz", *WIFI_FIELDS, *WIFI_METRICS),
}
POSITIONS = {"gps": "GPS", "manual": "Ruční", "wifi": "Párování WiFi", "none": "Bez polohy"}


def export_name(name):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(". ") or "Lokalita"


def _csv_value(value):
    if isinstance(value, float):
        return str(value).replace(".", ",")
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _common_row(location, item, calibration):
    lat, lon = None, None
    if item["point_id"] is not None:
        if item["position"] == "gps" and valid_gps(item["lat"], item["lon"]):
            lat, lon = item["lat"], item["lon"]
        elif calibration is not None:
            lat, lon = (round(value, 8) for value in calibration.gps(item["x"], item["y"]))
    return {
        "Lokalita": location["name"], "Podklad": location["origin"], "Zdroj": item["path"],
        "Zdroj_dostupny": "Ano" if item["available"] else "Ne",
        "ID_mereni": item["id"], "Poradi_v_souboru": item["ordinal"], "ID_bodu": item["point_id"],
        "Datum": item["date"], "Cas": item["time"], "Poloha": POSITIONS[item["position"]], "Duvod": item["reason"],
        "X_px": item["x"], "Y_px": item["y"], "Lat_WGS84": lat, "Lon_WGS84": lon,
        "Puvodni_Lat": item["lat"], "Puvodni_Lon": item["lon"],
        "Stitky": " | ".join(item["tags"]), "Poznamka": item["note"],
    }


def _iot_row(item, result):
    seconds = item["duration"]
    duration = "" if seconds is None else f"{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"
    fields = {
        "TesterID": item["tester"], "Meas_Dur": duration, **item["settings"],
        "Oper": result.get("oper"), "Operator": OPERATORS.get(result.get("oper"), result.get("oper")),
        "RAT": result.get("rat"), "BAND": result.get("band"), **result.get("cell", {}), **result.get("values", {}),
    }
    if item["mode"] == "BASIC":
        fields.update(ICCID=item["iccid"], IPv4=item["ipv4"])
    return fields


def _wifi_row(item, result):
    wifi = item["wifi"]
    band = result.get("band", "")
    return {
        "Projekt_NetSpot": wifi["project"], "Zona": wifi["zone"], "Snapshot": wifi["snapshot"],
        "Snapshot_ID": wifi["snapshot_id"], "Vzorek_ID": wifi["sample"],
        "NetSpot_X": wifi["raw_x"], "NetSpot_Y": wifi["raw_y"],
        "Pasmo_GHz": float(band) if band in ("2.4", "5", "6", "60") else "",
        **result.get("cell", {}), **result.get("values", {}),
    }


def save_location_csv(parent, location, items, references, floors=(), *, modes=None):
    maps = []
    first_floor_name = dict(location).get("floor_name") or ""
    for floor_name, background, rows, refs in [
        (first_floor_name, location, items, references), *((floor["name"], floor, rows, refs) for floor, rows, refs in floors)
    ]:
        assigned = [item for item in rows if item["assigned"] is not None
                    and (modes is None or item["mode"] in modes)]
        if assigned:
            calibration = Calibration(refs, background["width"], background["height"]) if refs else None
            maps.append((floor_name, background["origin"], assigned, calibration))
    if not maps:
        raise ValueError("Lokalita neobsahuje přiřazená měření.")
    counts = Counter()
    with TemporaryDirectory(prefix=".iot-csv-", dir=parent) as work:
        stage = Path(work) / "export"
        stage.mkdir()
        for mode, headers in HEADERS.items():
            if modes is not None and mode not in modes:
                continue
            headers = (*headers, "Patro")
            with (stage / f"{mode}.csv").open("w", encoding="utf-8-sig", newline="") as file:
                writer = csv.writer(file, delimiter=";")
                writer.writerow(headers)
                for floor_name, origin, items, calibration in maps:
                    for item in items:
                        if item["mode"] != mode:
                            continue
                        common = _common_row(location, item, calibration)
                        common.update(Patro=floor_name, Podklad=origin)
                        for result in item["results"] or [{}]:
                            fields = _wifi_row(item, result) if mode == "WiFi" else _iot_row(item, result)
                            row = {**common, **fields}
                            writer.writerow([_csv_value(row.get(header)) for header in headers])
                            counts[mode] += 1
        name = f"{export_name(location['name'])}-CSV"
        destination = parent / name
        index = 2
        while True:
            if not destination.exists():
                try:
                    stage.rename(destination)
                    break
                except FileExistsError:
                    pass
            destination = parent / f"{name}-{index}"
            index += 1
    return destination, counts
