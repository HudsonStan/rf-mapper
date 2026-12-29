from .i18n import tr
import csv
import hashlib
import io
import re
from collections import defaultdict
from datetime import date, time
from math import isfinite


FILE_NAME = re.compile(r"(BASIC|OPSEARCH)_(\d+)\.csv", re.IGNORECASE)
OPERATORS = {"VFCZ": "Vodafone", "O2CZ": "O2", "TMCZ": "T-Mobile"}
ENVIRONMENTS = ("uvnitř", "venku")
DEFAULT_ENVIRONMENT = "venku"
OPTIONAL_TAGS = ("v autě", "ve skříni", "externí anténa")
TAGS = ENVIRONMENTS + OPTIONAL_TAGS
METRICS = {
    "BASIC": ("RSRP", "SINR", "ECL", "TA", "Meas_Dur"),
    "OPR": ("RSRP", "RSSI", "RSRQ", "Meas_Dur"),
}
CELL_FIELDS = ("CellID", "PCI", "TAC", "EARFCN")


def number(value):
    parsed = float(value)
    if not isfinite(parsed):
        raise ValueError(tr("Nekonečná nebo nečíselná hodnota"))
    return int(parsed) if parsed.is_integer() else parsed


def duration(value):
    hours, minutes, seconds = map(int, value.split(":"))
    if hours < 0 or not (0 <= minutes < 60 and 0 <= seconds < 60):
        raise ValueError(tr("Neplatná doba měření"))
    return hours * 3600 + minutes * 60 + seconds


def parse_file(raw, mode):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if reader.fieldnames:
        reader.fieldnames = [name.strip() for name in reader.fieldnames]
    required = {"Date", "Time", "TesterID", "Lat", "Lon", "Oper", "RAT", "BAND", "RSRP"}
    missing = required.difference(reader.fieldnames or [])
    if missing:
        raise ValueError(tr("Chybí sloupce {}.").format(', '.join(sorted(missing))))

    groups = defaultdict(list)
    warnings = []

    def convert(row, field, parser, line):
        value = row.get(field, "")
        if value:
            try:
                return parser(value)
            except ValueError:
                warnings.append(tr("Řádek {} · neplatná hodnota {}").format(line, field))
        return None

    for row in reader:
        line = reader.line_num
        if None in row or None in row.values():
            raise ValueError(tr("Řádek {} má jiný počet polí než hlavička.").format(line))
        row = {key: value.strip() for key, value in row.items()}
        try:
            local_date = date.fromisoformat(row["Date"]).isoformat()
            local_time = time.fromisoformat(row["Time"])
            if local_time.tzinfo is not None:
                raise ValueError
        except ValueError as error:
            raise ValueError(tr("Řádek {} má neplatné místní datum nebo čas.").format(line)) from error

        lat = convert(row, "Lat", number, line)
        lon = convert(row, "Lon", number, line)
        cell = {
            "oper": row["Oper"], "rat": row["RAT"], "band": row["BAND"],
            "values": {
                key: ("X" if key == "ECL" and row.get(key, "").upper() == "X"
                      else convert(row, key, number, line))
                for key in METRICS[mode] if key != "Meas_Dur"
            },
            "cell": {field: row.get(field, "") for field in CELL_FIELDS},
        }
        base = {
            "mode": mode, "date": local_date, "time": local_time.isoformat(),
            "tester": row["TesterID"], "lat": lat, "lon": lon,
            "duration": convert(row, "Meas_Dur", duration, line),
            "settings": {key: value for key, value in row.items() if key.startswith("Set_")},
            "iccid": row.get("ICCID", ""), "ipv4": row.get("IPv4", ""),
        }
        key = line if mode == "BASIC" else (local_date, local_time, row["TesterID"], lat, lon)
        groups[key].append((base, cell))

    if not groups:
        raise ValueError(tr("CSV neobsahuje žádné měření."))
    measurements = []
    for group in groups.values():
        base = group[0][0]
        base["results"] = [cell for _, cell in group]
        measurements.append(base)
    return measurements, warnings


def scan(root):
    folder = root / "IoT"
    if not folder.is_dir():
        raise ValueError(tr("Složka IoT nebyla nalezena v {}.").format(root))
    sources, issues = [], []
    for path in sorted(folder.rglob("*")):
        match = FILE_NAME.fullmatch(path.name)
        if not match or not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        mode = "BASIC" if match[1].upper() == "BASIC" else "OPR"
        try:
            raw = path.read_bytes()
            measurements, warnings = parse_file(raw, mode)
        except (OSError, ValueError, csv.Error) as error:
            issues.append(f"{relative} · {error}")
            continue
        sources.append((relative, hashlib.sha256(raw).hexdigest(), measurements))
        issues.extend(f"{relative} · {warning}" for warning in warnings)
    return sources, issues
