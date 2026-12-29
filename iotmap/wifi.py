from .i18n import tr
import hashlib
import io
import math
import sqlite3
import zipfile
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import PurePosixPath


WIFI_METRICS = ("RSSI", "Noise", "SNR", "DownloadSpeed", "UploadSpeed", "WirelessTransmitRate",
                "IperfTCPDownloadSpeed", "IperfTCPUploadSpeed", "IperfUDPDownloadSpeed",
                "IperfUDPUploadSpeed", "IperfUDPJitter", "IperfUDPDownloadRate", "IperfUDPUploadRate")
ACTIVE_METRICS = WIFI_METRICS[3:]
WIFI_FIELDS = ("SSID", "BSSID", "ChannelPrimary", "ChannelCenter", "ChannelWidth", "PHYModes",
               "SecurityMode", "IBSS", "WiFiBand")
WIFI_BANDS = {0: "2.4", 1: "5"}


def ssid(cell):
    return cell.get("cell", {}).get("SSID") or ""


def wifi_counts(items):
    counts = Counter()
    for item in items:
        if item["mode"] == "WiFi":
            counts.update({ssid(cell) for cell in item["results"]})
    return sorted(counts.items(), key=lambda pair: (-pair[1], pair[0].casefold(), pair[0]))


def _number(value):
    return value if isinstance(value, (int, float)) and math.isfinite(value) else None


def _wifi_field(row, name):
    value = row.get(name)
    return value if isinstance(value, (str, int, float)) else ""


def _active_results(database):
    active = defaultdict(dict)
    if not database.execute("SELECT 1 FROM sqlite_schema WHERE name = 'ActiveScansData' AND type = 'table'").fetchone():
        return active
    for row in database.execute("SELECT * FROM ActiveScansData ORDER BY _id"):
        row = dict(row)
        key = (row["ScanPointId"], row.get("BSSID") or "", row.get("SSID") or "")
        active[key] = {field: _number(row.get(field)) for field in ACTIVE_METRICS}
    return active


def _network_rows(database):
    networks = defaultdict(list)
    active = _active_results(database)
    for row in database.execute("SELECT * FROM WlanNetworks ORDER BY _id"):
        row = dict(row)
        signal = _number(row.get("RSSI"))
        noise = _number(row.get("Noise"))
        fields = {name: _wifi_field(row, name) for name in WIFI_FIELDS}
        key = (row["ScanPointId"], fields["BSSID"], fields["SSID"])
        values = {"RSSI": signal, "Noise": noise,
                  "SNR": signal - noise if signal is not None and noise is not None else None}
        values.update(active.pop(key, {}))
        code = fields["WiFiBand"]
        band = WIFI_BANDS.get(code, f"Kód {code}" if code != "" else "")
        networks[row["ScanPointId"]].append({"oper": "", "rat": "WiFi", "band": band,
                                              "values": values, "cell": fields})
    for (point_id, bssid, ssid), values in active.items():
        networks[point_id].append({"oper": "", "rat": "WiFi", "band": "", "values": values,
                                   "cell": {"SSID": ssid, "BSSID": bssid}})
    return networks


def _read_project(raw, member):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive, closing(sqlite3.connect(":memory:")) as database:
        database.deserialize(archive.read("database.db3"))
        database.execute("PRAGMA trusted_schema = OFF")
        database.execute("PRAGMA query_only = ON")
        database.row_factory = sqlite3.Row
        project = database.execute("SELECT Name FROM SurveyData ORDER BY _id LIMIT 1").fetchone()
        project_name = (project and project["Name"]) or PurePosixPath(member).stem
        maps = {}
        for zone in database.execute("""
            SELECT z._id, z.Name, z.Scale, m.PngName, m.OriginalName
            FROM Zones z JOIN Maps m ON m._id = z.MapId ORDER BY z._id
        """):
            for name in (zone["PngName"], zone["OriginalName"]):
                path = f"Maps/{name}"
                if name and path in archive.namelist():
                    key = f"{member}:{zone['_id']}"
                    maps[zone["_id"]] = (key, f"{project_name} · {zone['Name'] or zone['_id']}",
                                         archive.read(path), zone["Scale"])
                    break
            else:
                raise ValueError(tr("Chybí obrázek zóny {}.").format(zone['Name'] or zone['_id']))

        networks = _network_rows(database)
        measurements = []
        for row in database.execute("""
            SELECT p._id, p.x, p.y, p.Time, p.SnapId, s.Name AS snapshot, s.ZoneId, z.Name AS zone
            FROM ScanPoints p JOIN Snapshots s ON s._id = p.SnapId
            JOIN Zones z ON z._id = s.ZoneId ORDER BY p._id
        """):
            map_key = maps[row["ZoneId"]][0]
            date, _, time = (row["Time"] or "").replace("T", " ", 1).partition(" ")
            measurements.append({
                "mode": "WiFi", "date": date, "time": time, "tester": "", "lat": None, "lon": None,
                "duration": None, "settings": {}, "iccid": "", "ipv4": "",
                "results": networks.get(row["_id"], []),
                "wifi": {"map_key": map_key, "project": project_name, "zone": row["zone"] or "",
                         "snapshot": row["snapshot"] or "", "snapshot_id": row["SnapId"],
                         "sample": row["_id"], "raw_x": _number(row["x"]), "raw_y": _number(row["y"])},
            })
    return measurements, list(maps.values())


def _read_source(raw, path):
    if path.suffix.lower() == ".netspu":
        return _read_project(raw, path.name)
    measurements, maps = [], []
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for entry in archive.infolist():
            if entry.is_dir() or not entry.filename.lower().endswith(".netspu"):
                continue
            project_measurements, project_maps = _read_project(archive.read(entry), entry.filename)
            measurements.extend(project_measurements)
            maps.extend(project_maps)
    if not maps:
        raise ValueError(tr("ZIP neobsahuje projekt NetSpot (.netspu)."))
    return measurements, maps


def scan_wifi(root):
    sources, issues = [], []
    for path in sorted((root / "WiFi").rglob("*")):
        if path.suffix.lower() not in (".zip", ".netspu") or not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        try:
            raw = path.read_bytes()
            measurements, maps = _read_source(raw, path)
        except (OSError, ValueError, KeyError, RuntimeError, sqlite3.Error, zipfile.BadZipFile) as error:
            issues.append(f"{relative} · {error}")
            continue
        sources.append((relative, hashlib.sha256(raw).hexdigest(), measurements, maps))
    return sources, issues
