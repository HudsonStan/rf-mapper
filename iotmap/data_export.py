"""Portable snapshot of all persisted editor data."""

import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from . import __version__, DEFAULT_FLOOR_NAME
from .i18n import language
from .store import SCHEMA


TABLES = {
    "settings": (),
    "locations": ("refs",),
    "first_floor_names": (),
    "location_floors": (),
    "floor_alignments": ("pairs",),
    "sources": (),
    "measurements": ("payload",),
    "points": (),
    "assignments": ("tags",),
    "wifi_maps": (),
    "wifi_alignments": ("pairs",),
}

GUIDE_EN = f"""# RF-mapper data format 1

manifest.json lists the application version, UTC export time and row counts.
Each file in data/ is a UTF-8 JSON array of records. Missing values are null.
schema.sql describes the SQLite columns, keys and relationships. The fields
refs, pairs, payload and tags contain decoded JSON. Each image path is relative
to the ZIP root and points to an exact copy of the stored image. Other paths
describe provenance. settings contains editor settings. The archive may contain
sensitive data including GPS, ICCID and BSSID.

## Reconstructing a map

1. locations contains main maps and floors. A main map has no matching
   location_floors.floor_id. The parent is location_floors.location_id.
   The main floor's custom name is in first_floor_names. The default display
   name is Main map (“{DEFAULT_FLOOR_NAME}”). Other floors use locations.name.
2. Select assignments by location_id. Join measurement_id to measurements.id
   and point_id to points.id on the same map. Multiple measurements can share
   a point. A null point_id means unplaced. position describes how the sample
   was placed and reason describes any failure. Notes and tags belong to the
   assignment. Original Czech tag values are retained. “uvnitř” means indoors,
   “venku” outdoors, “v autě” in a vehicle, “ve skříni” in a cabinet and
   “externí anténa” external antenna. For legacy data, indoors takes precedence.
   Unassigned readings remain in measurements.
3. Plot points.x and points.y in pixels on locations.image at width × height.
   The origin is at the top left. X increases rightwards and Y downwards.

## Measurements

measurements.source_id and wifi_maps.source_id reference sources.id.
available = 0 means the source was unavailable at the last refresh.
ordinal starts at 1 per source. payload contains mode (BASIC, OPR or WiFi),
source date and time, duration in seconds and original lat and lon in WGS 84
degrees. For every entry in results, read oper (operator), rat (technology),
band, cell (network or cell details) and values (metrics). RSRP, RSSI and Noise
use dBm. RSRQ, SINR and SNR use dB. Join payload.wifi.map_key and source_id
to wifi_maps.map_key and source_id. NetSpot raw_x and raw_y are in metres.

## Calibration

Three pairs [u,v,x,y] define an affine transform from (u,v) to (x,y).
floor_alignments.pairs maps floor pixels to main map pixels. wifi_alignments.map_id
references wifi_maps.id. Its pairs object contains pairs mapping NetSpot metres
to target map pixels (location_id). Older records may store this array directly.
source_frame maps metres to WiFi image pixels. Otherwise use 100 × scale pixels
per metre when scale is positive. strength and overlay are percentages.
locations.refs contains three (x,y,lat,lon) points or an empty array. Transform
pixels to metres in a WGS 84 azimuthal equidistant projection centred on the
mean reference latitude and longitude, then apply the inverse projection.
For aligned floors, convert to main map pixels first.
"""

GUIDE = f"""# RF-mapper – datový formát 1

manifest.json uvádí verzi, čas exportu UTC a počty řádků. Každá tabulka
v data/ je pole objektů JSON v UTF-8. null značí chybějící hodnotu.
schema.sql popisuje původní sloupce, klíče a vazby v SQLite. Pole refs,
pairs, payload a tags jsou v exportu přímo hodnoty JSON místo textu.
image je cesta od kořene ZIP k přesné kopii uloženého obrázku.
Ostatní cesty jsou pouze informace o původu. settings obsahuje nastavení
editoru. Archiv může obsahovat citlivé údaje včetně GPS, ICCID a BSSID.

## Jak sestavit mapu

1. locations obsahuje hlavní mapy i patra. Pro hlavní mapu není záznam
   v location_floors s floor_id rovným jejímu id. location_floors.location_id
   odkazuje na hlavní mapu. Její název patra je ve first_floor_names,
   výchozí je „{DEFAULT_FLOOR_NAME}“. Další patra mají vlastní locations.name.
2. Vyber assignments s location_id rovným id požadované mapy nebo patra.
   measurement_id odkazuje na measurements.id, point_id na points.id stejné
   mapy. Více měření může sdílet bod. Při point_id = null není měření
   umístěné. position udává způsob umístění, reason důvod neúspěchu.
   note a tags patří přiřazení. U starších štítků má „uvnitř“ přednost,
   jinak platí „venku“. Měření bez přiřazení zůstávají v measurements.
3. Vykresli points.x, y v pixelech obrázku locations.image o velikosti
   width × height. Počátek je vlevo nahoře, x roste doprava a y dolů.

## Měření

measurements.source_id a wifi_maps.source_id odkazují na sources.id.
available = 0 označuje zdroj nedostupný při poslední aktualizaci.
ordinal je pořadí měření od 1 ve zdroji. payload obsahuje mode (BASIC,
OPR nebo WiFi), date a time podle zdroje, duration v sekundách a původní
lat, lon ve stupních WGS 84. Projdi celé pole results. Každá položka
obsahuje oper (operátor), rat (technologie), band (pásmo), cell (údaje
buňky nebo sítě) a values (metriky). RSRP, RSSI a Noise jsou v dBm,
RSRQ, SINR a SNR v dB. U WiFi spoj payload.wifi.map_key a source_id
s wifi_maps.map_key a source_id. raw_x a raw_y jsou metry v NetSpotu.

## Kalibrace

Tři dvojice [u,v,x,y] určují afinní převod z (u,v) na (x,y).
floor_alignments.pairs převádí pixely patra na pixely hlavní mapy.
wifi_alignments.map_id odkazuje na wifi_maps.id. Sloupec pairs je objekt
s polem pairs (metry NetSpot → pixely cílové mapy location_id) nebo
u starších dat přímo toto pole. source_frame převádí metry na pixely
obrázku WiFi, jinak použij 100 × scale pixelů na metr při kladném scale.
strength a overlay udávají intenzitu překrytí v procentech.
locations.refs obsahuje tři body (x,y,lat,lon) nebo prázdné pole.
Pro převod do GPS použij afinní transformaci pixelů na metry v azimutální
ekvidistantní projekci WGS 84 se středem v aritmetickém průměru lat a lon
referencí a poté inverzní projekci. Spárované patro nejprve převeď
na hlavní mapu a použij její kalibraci.
"""


def _image_suffix(data):
    for signature, suffix in ((b"\x89PNG", "png"), (b"\xff\xd8", "jpg"), (b"GIF8", "gif"),
                              (b"BM", "bmp"), (b"II*\0", "tif"), (b"MM\0*", "tif")):
        if data.startswith(signature):
            return suffix
    return "webp" if data[8:12] == b"WEBP" else "bin"


def _json(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")


def _write_table(db, archive, table, fields):
    rows = db.execute(f"SELECT * FROM {table} ORDER BY rowid")
    filename = f"data/{table}.json"
    if table in ("locations", "wifi_maps"):
        # ZIP permits only one open writer. Keep just the metadata in memory.
        metadata = []
        for row in rows:
            record = dict(row)
            data = record.pop("image")
            name = f"images/{table}/{row['id']}.{_image_suffix(data)}"
            archive.writestr(name, data, ZIP_STORED)
            record["image"] = name
            metadata.append(record)
        rows = metadata
    count = 0
    with archive.open(filename, "w", force_zip64=True) as output:
        output.write(b"[\n")
        for row in rows:
            record = dict(row)
            for key in fields:
                record[key] = json.loads(record[key])
            if count:
                output.write(b",\n")
            output.write(_json(record))
            count += 1
        output.write(b"\n]\n")
    return count


def save_data_export(path, store):
    path = Path(path)
    db = store.db
    counts = {}
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        staging = Path(temp.name)
    try:
        db.execute("SAVEPOINT data_export")
        try:
            with ZipFile(staging, "w", ZIP_DEFLATED) as archive:
                manifest = dict(format_version=1, app_version=__version__, rows=counts,
                                created_utc=datetime.now(timezone.utc).isoformat())
                archive.writestr("README.md", GUIDE_EN if language() == "en" else GUIDE)
                archive.writestr("schema.sql", SCHEMA)
                for table, fields in TABLES.items():
                    counts[table] = _write_table(db, archive, table, fields)
                archive.writestr("manifest.json", _json(manifest))
        finally:
            db.execute("RELEASE data_export")
        staging.replace(path)
    finally:
        staging.unlink(missing_ok=True)
    return counts
