from .i18n import tr
import json
import sqlite3
from dataclasses import asdict

from . import DEFAULT_FLOOR_NAME
from .geo import Calibration, FloorCalibration, ImageAlignment, Reference, netspot_image_alignment, valid_gps, within_image
from .measurements import DEFAULT_ENVIRONMENT, ENVIRONMENTS, scan
from .wifi import scan_wifi


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS locations (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, origin TEXT NOT NULL,
    image BLOB NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL,
    refs TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS location_floors (
    floor_id INTEGER PRIMARY KEY REFERENCES locations(id) ON DELETE CASCADE,
    location_id INTEGER NOT NULL REFERENCES locations(id) ON DELETE CASCADE,
    CHECK (floor_id != location_id)
);
CREATE INDEX IF NOT EXISTS floors_location ON location_floors(location_id);
CREATE TABLE IF NOT EXISTS floor_alignments (
    floor_id INTEGER PRIMARY KEY REFERENCES location_floors(floor_id) ON DELETE CASCADE,
    pairs TEXT NOT NULL, strength INTEGER NOT NULL CHECK(strength BETWEEN 1 AND 100)
);
CREATE TABLE IF NOT EXISTS first_floor_names (
    location_id INTEGER PRIMARY KEY REFERENCES locations(id) ON DELETE CASCADE,
    name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY, path TEXT NOT NULL, digest TEXT NOT NULL,
    available INTEGER NOT NULL DEFAULT 1, UNIQUE(path, digest)
);
CREATE TABLE IF NOT EXISTS measurements (
    id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES sources(id),
    ordinal INTEGER NOT NULL, payload TEXT NOT NULL, UNIQUE(source_id, ordinal)
);
CREATE TABLE IF NOT EXISTS points (
    id INTEGER PRIMARY KEY, location_id INTEGER NOT NULL REFERENCES locations(id) ON DELETE CASCADE,
    x REAL NOT NULL, y REAL NOT NULL, UNIQUE(id, location_id)
);
CREATE TABLE IF NOT EXISTS assignments (
    location_id INTEGER NOT NULL REFERENCES locations(id) ON DELETE CASCADE,
    measurement_id INTEGER NOT NULL REFERENCES measurements(id), point_id INTEGER,
    position TEXT NOT NULL DEFAULT 'none', reason TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (location_id, measurement_id),
    FOREIGN KEY (point_id, location_id) REFERENCES points(id, location_id)
);
CREATE INDEX IF NOT EXISTS assignments_point ON assignments(point_id);
CREATE TABLE IF NOT EXISTS wifi_maps (
    id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES sources(id),
    map_key TEXT NOT NULL, name TEXT NOT NULL, image BLOB NOT NULL, scale REAL,
    UNIQUE(source_id, map_key)
);
CREATE TABLE IF NOT EXISTS wifi_alignments (
    location_id INTEGER NOT NULL REFERENCES locations(id) ON DELETE CASCADE,
    map_id INTEGER NOT NULL REFERENCES wifi_maps(id), pairs TEXT NOT NULL,
    PRIMARY KEY (location_id, map_id)
);
"""


def normalized_tags(tags):
    # Explicit indoor takes precedence for legacy records with both tags.
    environment = next((name for name in ENVIRONMENTS if name in tags), DEFAULT_ENVIRONMENT)
    return [environment, *dict.fromkeys(tag for tag in tags if tag not in ENVIRONMENTS)]


class Store:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def setting(self, key):
        row = self.db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def set_setting(self, key, value):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, value))

    def refresh_sources(self, root):
        if not (root / "IoT").is_dir() and not (root / "WiFi").is_dir():
            raise ValueError(tr("Složka IoT ani WiFi nebyla nalezena v {}.").format(root))
        sources, issues = scan(root) if (root / "IoT").is_dir() else ([], [])
        wifi, wifi_issues = scan_wifi(root)
        entries = [(path, digest, measurements, []) for path, digest, measurements in sources] + wifi
        with self.db:
            self.db.execute("UPDATE sources SET available = 0")
            for path, digest, measurements, maps in entries:
                row = self.db.execute("""
                    INSERT INTO sources(path, digest) VALUES (?, ?)
                    ON CONFLICT(path, digest) DO UPDATE SET available = 1 RETURNING id
                """, (path, digest)).fetchone()
                self.db.executemany("""
                    INSERT OR IGNORE INTO measurements(source_id, ordinal, payload) VALUES (?, ?, ?)
                """, [(row["id"], index, json.dumps(payload, ensure_ascii=False))
                      for index, payload in enumerate(measurements, 1)])
                self.db.executemany("""
                    INSERT OR IGNORE INTO wifi_maps(source_id, map_key, name, image, scale) VALUES (?, ?, ?, ?, ?)
                """, [(row["id"], key, name, image, scale) for key, name, image, scale in maps])
        return sum(len(measurements) for _, _, measurements, _ in entries), issues + wifi_issues

    def locations(self):
        return self.db.execute("""
            SELECT id, name, origin, refs FROM locations
            WHERE NOT EXISTS (SELECT 1 FROM location_floors WHERE floor_id = locations.id)
            ORDER BY name, id
        """).fetchall()

    def floors(self, location_id):
        return self.db.execute("""
            SELECT l.id, l.name FROM location_floors f JOIN locations l ON l.id = f.floor_id
            WHERE f.location_id = ? ORDER BY f.floor_id
        """, (location_id,)).fetchall()

    def location(self, location_id):
        return self.db.execute("""
            SELECT l.*, f.name AS floor_name FROM locations l
            LEFT JOIN first_floor_names f ON f.location_id = l.id WHERE l.id = ?
        """, (location_id,)).fetchone()

    def first_floor_name(self, location_id):
        row = self.db.execute("SELECT name FROM first_floor_names WHERE location_id = ?", (location_id,)).fetchone()
        return row["name"] if row else DEFAULT_FLOOR_NAME

    def add_location(self, name, origin, image, width, height):
        with self.db:
            return self._insert_map(name, origin, image, width, height)

    def delete_location(self, location_id):
        with self.db:
            self.db.execute("""
                DELETE FROM locations WHERE id IN (
                    SELECT floor_id FROM location_floors WHERE location_id = ?
                )
            """, (location_id,))
            deleted = self.db.execute("""
                DELETE FROM locations WHERE id = ?
                AND NOT EXISTS (SELECT 1 FROM location_floors WHERE floor_id = locations.id)
            """, (location_id,))
            if deleted.rowcount:
                self.db.execute("INSERT OR IGNORE INTO settings VALUES ('skip_initial_location_import', '1')")

    def _insert_map(self, name, origin, image, width, height):
        return self.db.execute("""
            INSERT INTO locations(name, origin, image, width, height) VALUES (?, ?, ?, ?, ?)
        """, (name, origin, image, width, height)).lastrowid

    def _validate_floor_name(self, location_id, name):
        names = [self.first_floor_name(location_id), *(floor["name"] for floor in self.floors(location_id))]
        if sum(existing.casefold() == name.casefold() for existing in names) > 1:
            raise ValueError(tr("Patro „{}“ už v lokalitě existuje.").format(name))

    def rename_location(self, location_id, name):
        with self.db:
            self.db.execute("UPDATE locations SET name = ? WHERE id = ?", (name, location_id))
            parent = self.db.execute("SELECT location_id FROM location_floors WHERE floor_id = ?",
                                     (location_id,)).fetchone()
            if parent:
                self._validate_floor_name(parent["location_id"], name)

    def rename_floor(self, location_id, floor_id, name):
        if floor_id != location_id:
            self.rename_location(floor_id, name)
            return
        with self.db:
            self.db.execute("""
                INSERT INTO first_floor_names(location_id, name) VALUES (?, ?)
                ON CONFLICT(location_id) DO UPDATE SET name = excluded.name
            """, (location_id, name))
            self._validate_floor_name(location_id, name)

    def _link_floor(self, location_id, floor_id, name):
        if self.db.execute("SELECT 1 FROM location_floors WHERE floor_id = ?", (location_id,)).fetchone():
            raise ValueError(tr("Patro lze přidat pouze k lokalitě."))
        self.db.execute("INSERT INTO location_floors(floor_id, location_id) VALUES (?, ?)", (floor_id, location_id))
        self._validate_floor_name(location_id, name)

    def add_floor(self, location_id, source_id, name):
        with self.db:
            row = self.db.execute("""
                INSERT INTO locations(name, origin, image, width, height, refs)
                SELECT ?, origin, image, width, height, refs FROM locations
                WHERE id = ? AND (id = ? OR EXISTS (
                    SELECT 1 FROM location_floors WHERE floor_id = locations.id AND location_id = ?
                ))
                RETURNING id
            """, (name, source_id, location_id, location_id)).fetchone()
            if row is None:
                raise ValueError(tr("Zdrojový podklad musí patřit do vybrané lokality."))
            self._link_floor(location_id, row["id"], name)
            self.db.execute("""INSERT INTO floor_alignments
                SELECT ?, pairs, strength FROM floor_alignments WHERE floor_id = ?""", (row["id"], source_id))
            return row["id"]

    def floor_alignment(self, floor_id):
        row = self.db.execute("""SELECT f.location_id, a.pairs, a.strength
            FROM floor_alignments a JOIN location_floors f USING(floor_id) WHERE floor_id = ?""",
            (floor_id,)).fetchone()
        return (row["location_id"], json.loads(row["pairs"]), row["strength"]) if row else None

    def save_floor_alignment(self, floor_id, pairs, strength):
        parent = self.db.execute("SELECT location_id FROM location_floors WHERE floor_id = ?", (floor_id,)).fetchone()
        if not parent:
            raise ValueError(tr("Vyber další patro."))
        floor, main = self.location(floor_id), self.location(parent[0])
        ImageAlignment(pairs)
        for u, v, x, y in pairs:
            if not (within_image(u, v, floor["width"], floor["height"]) and
                    within_image(x, y, main["width"], main["height"])):
                raise ValueError(tr("Referenční body musí ležet uvnitř obou obrázků."))
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO floor_alignments VALUES (?, ?, ?)",
                            (floor_id, json.dumps(pairs), strength))
            self._refresh_floor_gps(floor_id)

    def _refresh_floor_gps(self, floor_id):
        floor = self.location(floor_id)
        calibration = self._calibration(floor)
        for item in self.measurement_rows(floor_id):
            if item["assigned"] is not None and item["mode"] != "WiFi" and item["position"] != "manual":
                self._place_from_gps(floor, item, calibration)
        self._prune(floor_id)

    def has_floor_positions(self, map_id):
        if self.db.execute("""SELECT 1 FROM floor_alignments JOIN location_floors USING(floor_id)
                WHERE floor_id = ? OR location_id = ?""", (map_id, map_id)).fetchone():
            return True
        return self.db.execute("""
            SELECT EXISTS (SELECT 1 FROM assignments WHERE location_id = ? AND point_id IS NOT NULL)
                OR EXISTS (SELECT 1 FROM wifi_alignments WHERE location_id = ?)
        """, (map_id, map_id)).fetchone()[0]

    def replace_floor_image(self, map_id, origin, image, width, height):
        with self.db:
            previous = self.db.execute("""
                UPDATE locations SET origin = ? WHERE id = ? RETURNING image, width, height
            """, (origin, map_id)).fetchone()
            if (previous["image"], previous["width"], previous["height"]) == (image, width, height):
                return
            self.db.execute("UPDATE locations SET image = ?, width = ?, height = ?, refs = '[]' WHERE id = ?",
                            (image, width, height, map_id))
            self.db.execute("""
                UPDATE assignments SET point_id = NULL, position = 'none', reason = 'Podklad byl změněn'
                WHERE location_id = ?
            """, (map_id,))
            self.db.execute("DELETE FROM floor_alignments WHERE floor_id = ? OR floor_id IN "
                            "(SELECT floor_id FROM location_floors WHERE location_id = ?)", (map_id, map_id))
            self.db.execute("DELETE FROM wifi_alignments WHERE location_id = ?", (map_id,))
            self._prune(map_id)

    def add_wifi_floor(self, location_id, name, wifi_map, image, width, height):
        frame = netspot_image_alignment(wifi_map["scale"])
        targets = [(0, 0), (width / 2, 0), (0, height / 2)]
        pairs = [(*frame.source_point(x, y), x, y) for x, y in targets] if frame else None
        with self.db:
            floor_id = self._insert_map(name, wifi_map["path"], image, width, height)
            self._link_floor(location_id, floor_id, name)
            self._save_wifi_alignment(self.location(floor_id), wifi_map, pairs, add_all=True)
            return floor_id

    def references(self, location):
        return [Reference(**ref) for ref in json.loads(location["refs"])]

    def measurement_rows(self, location_id):
        return [self._measurement(row) for row in self.db.execute("""
            SELECT m.id, m.payload, m.ordinal, s.id AS source_id, s.path, s.available,
                   a.measurement_id AS assigned, a.note, a.tags, a.point_id, a.position, a.reason,
                   p.x, p.y
            FROM measurements m JOIN sources s ON s.id = m.source_id
            LEFT JOIN assignments a ON a.measurement_id = m.id AND a.location_id = ?
            LEFT JOIN points p ON p.id = a.point_id
            WHERE s.available = 1 OR a.measurement_id IS NOT NULL
            ORDER BY s.path, m.ordinal, m.id
        """, (location_id,))]

    @staticmethod
    def _measurement(row):
        result = dict(row)
        result.update(json.loads(result.pop("payload")))
        result["tags"] = normalized_tags(json.loads(result["tags"] or "[]"))
        return result

    def attach(self, location_id, ids):
        location = self.location(location_id)
        calibration = self._calibration(location)
        rows = {item["id"]: item for item in self.measurement_rows(location_id)}
        with self.db:
            for measurement_id in ids:
                item = rows.get(measurement_id)
                if item and item["available"] and item["assigned"] is None:
                    self.db.execute("INSERT INTO assignments(location_id, measurement_id, tags) VALUES (?, ?, ?)",
                                    (location_id, measurement_id, json.dumps([DEFAULT_ENVIRONMENT])))
                    if item["mode"] == "WiFi":
                        self._place_from_wifi(location, item, self._wifi_alignment(location_id, item))
                    else:
                        self._place_from_gps(location, item, calibration)

    def save_calibration(self, location_id, references):
        location = self.location(location_id)
        calibration = Calibration(references, location["width"], location["height"])
        items = [item for item in self.measurement_rows(location_id)
                 if item["assigned"] is not None and item["position"] != "manual" and item["mode"] != "WiFi"]
        with self.db:
            self.db.execute("UPDATE locations SET refs = ? WHERE id = ?",
                            (json.dumps([asdict(ref) for ref in references]), location_id))
            for item in items:
                self._place_from_gps(location, item, calibration)
            self._prune(location_id)
            for floor in self.floors(location_id):
                # Copies of the main raster share its calibration unless independently
                # calibrated in an older version.
                updated = self.db.execute("""UPDATE locations SET refs = (SELECT refs FROM locations WHERE id = ?)
                    WHERE id = ? AND refs = ? AND image = (SELECT image FROM locations WHERE id = ?)""",
                    (location_id, floor["id"], location["refs"], location_id))
                if updated.rowcount or self.floor_alignment(floor["id"]):
                    self._refresh_floor_gps(floor["id"])

    def use_gps(self, location_id, ids):
        wanted = set(ids)
        location = self.location(location_id)
        calibration = self._calibration(location)
        if calibration is None:
            return
        with self.db:
            for item in self.measurement_rows(location_id):
                if item["id"] in wanted and item["assigned"] is not None and valid_gps(item["lat"], item["lon"]):
                    self._place_from_gps(location, item, calibration)
            self._prune(location_id)

    def _calibration(self, location):
        link = self.floor_alignment(location["id"])
        if link:
            main = self._calibration(self.location(link[0]))
            return FloorCalibration(main, ImageAlignment(link[1])) if main else None
        references = self.references(location)
        return Calibration(references, location["width"], location["height"]) if references else None

    def wifi_maps(self, location_id):
        return self.db.execute("""
            SELECT w.id, w.map_key, w.name, w.scale, w.source_id, s.path, a.pairs
            FROM wifi_maps w JOIN sources s ON s.id = w.source_id
            LEFT JOIN wifi_alignments a ON a.map_id = w.id AND a.location_id = ?
            WHERE s.available = 1 ORDER BY s.path, w.name, w.id
        """, (location_id,)).fetchall()

    def wifi_map_image(self, map_id):
        return self.db.execute("SELECT image FROM wifi_maps WHERE id = ?", (map_id,)).fetchone()[0]

    def _wifi_alignment(self, location_id, item):
        row = self.db.execute("""
            SELECT a.pairs FROM wifi_alignments a JOIN wifi_maps w ON w.id = a.map_id
            WHERE a.location_id = ? AND w.source_id = ? AND w.map_key = ?
        """, (location_id, item["source_id"], item["wifi"]["map_key"])).fetchone()
        return ImageAlignment(self.wifi_references(row)[0]) if row else None

    @staticmethod
    def wifi_references(wifi_map):
        saved = json.loads(wifi_map["pairs"]) if wifi_map["pairs"] else []
        return (saved, []) if isinstance(saved, list) else (saved["pairs"], saved.get("source_frame", []))

    @staticmethod
    def overlay_strength(wifi_map):
        saved = json.loads(wifi_map["pairs"] or "[]")
        return saved.get("overlay", 0) if isinstance(saved, dict) else 0

    def save_wifi_alignment(self, location_id, wifi_map, pairs, add_all, source_frame=None, *, overlay=0):
        location = self.location(location_id)
        with self.db:
            self._save_wifi_alignment(location, wifi_map, pairs, add_all, source_frame, overlay)

    def _save_wifi_alignment(self, location, wifi_map, pairs, add_all, source_frame=None, overlay=0):
        alignment = ImageAlignment(pairs) if pairs is not None else None
        if any(not within_image(pair[2], pair[3], location["width"], location["height"]) for pair in pairs or ()):
            raise ValueError(tr("Cílový referenční bod musí ležet v obrázku."))
        location_id = location["id"]
        items = [item for item in self.measurement_rows(location_id)
                 if item["available"] and item["mode"] == "WiFi" and item["source_id"] == wifi_map["source_id"]
                 and item["wifi"]["map_key"] == wifi_map["map_key"]]
        if alignment:
            settings = {"pairs": pairs, "source_frame": source_frame or [], "overlay": overlay}
            self.db.execute("INSERT OR REPLACE INTO wifi_alignments VALUES (?, ?, ?)",
                            (location_id, wifi_map["id"], json.dumps(settings)))
        for item in items:
            if item["assigned"] is None:
                if not add_all:
                    continue
                self.db.execute("INSERT INTO assignments(location_id, measurement_id, tags) VALUES (?, ?, ?)",
                                (location_id, item["id"], json.dumps([DEFAULT_ENVIRONMENT])))
            if item["position"] != "manual":
                self._place_from_wifi(location, item, alignment)
        self._prune(location_id)

    def _place_from_wifi(self, location, item, alignment):
        x, y = item["wifi"]["raw_x"], item["wifi"]["raw_y"]
        point = None
        if x is None or y is None:
            reason = "Chybí poloha NetSpot"
        elif alignment is None:
            reason = "Chybí párování map WiFi"
        else:
            x, y = alignment.pixel(x, y)
            if within_image(x, y, location["width"], location["height"]):
                point = self._automatic_point(location["id"], x, y, "wifi")
                reason = ""
            else:
                reason = "WiFi mimo podklad"
        self._update_position(location["id"], item["id"], point, "wifi" if point else "none", reason)

    def _automatic_point(self, location_id, x, y, position):
        existing = self.db.execute("""
            SELECT p.id FROM points p JOIN assignments a ON a.point_id = p.id
            WHERE p.location_id = ? AND p.x = ? AND p.y = ? AND a.position = ? LIMIT 1
        """, (location_id, x, y, position)).fetchone()
        return existing[0] if existing else self._create_point(location_id, x, y)

    def _place_from_gps(self, location, item, calibration):
        point = None
        if not valid_gps(item["lat"], item["lon"]):
            reason = "Chybí GPS"
        elif not calibration:
            reason = "Chybí kalibrace podkladu"
        else:
            x, y = calibration.pixel(item["lat"], item["lon"])
            if within_image(x, y, location["width"], location["height"]):
                point = self._automatic_point(location["id"], x, y, "gps")
                reason = ""
            else:
                reason = "GPS mimo podklad"
        self._update_position(location["id"], item["id"], point, "gps" if point else "none", reason)

    def _create_point(self, location_id, x, y):
        return self.db.execute("INSERT INTO points(location_id, x, y) VALUES (?, ?, ?)",
                               (location_id, x, y)).lastrowid

    def _update_position(self, location_id, item_id, point_id, position, reason=""):
        self.db.execute("""
            UPDATE assignments SET point_id = ?, position = ?, reason = ?
            WHERE location_id = ? AND measurement_id = ?
        """, (point_id, position, reason, location_id, item_id))

    def _prune(self, location_id):
        self.db.execute("""
            DELETE FROM points WHERE location_id = ?
            AND NOT EXISTS (SELECT 1 FROM assignments WHERE point_id = points.id)
        """, (location_id,))

    def _check_pixel(self, location_id, x, y):
        location = self.location(location_id)
        if not within_image(x, y, location["width"], location["height"]):
            raise ValueError(tr("Bod musí ležet uvnitř obrázku."))

    def place(self, location_id, ids, x, y, point_id=None):
        self._check_pixel(location_id, x, y)
        with self.db:
            point = point_id if point_id is not None else self._create_point(location_id, x, y)
            for item_id in ids:
                self._update_position(location_id, item_id, point, "manual")
            self._prune(location_id)

    def move(self, location_id, point_id, x, y):
        self._check_pixel(location_id, x, y)
        with self.db:
            self.db.execute("UPDATE points SET x = ?, y = ? WHERE id = ? AND location_id = ?",
                            (x, y, point_id, location_id))
            self.db.execute("UPDATE assignments SET position = 'manual' WHERE point_id = ? AND location_id = ?",
                            (point_id, location_id))

    def change_tags(self, location_id, ids, tags, *, remove=False):
        selected = set(ids)
        with self.db:
            updates = []
            for item_id, raw in self.db.execute(
                    "SELECT measurement_id, tags FROM assignments WHERE location_id = ?", (location_id,)):
                if item_id in selected:
                    current = json.loads(raw)
                    if remove:
                        merged = [tag for tag in current if tag in ENVIRONMENTS or tag not in tags]
                    elif any(tag in ENVIRONMENTS for tag in tags):
                        merged = [tag for tag in current if tag not in ENVIRONMENTS] + list(tags)
                    else:
                        merged = [*current, *tags]
                    merged = normalized_tags(merged)
                    if merged != current:
                        updates.append((json.dumps(merged, ensure_ascii=False), location_id, item_id))
            self.db.executemany("UPDATE assignments SET tags = ? WHERE location_id = ? AND measurement_id = ?",
                                updates)

    def annotate(self, location_id, ids, note, tags):
        tags = normalized_tags(tags)
        with self.db:
            self.db.executemany("""
                UPDATE assignments SET note = ?, tags = ? WHERE location_id = ? AND measurement_id = ?
            """, [(note, json.dumps(tags, ensure_ascii=False), location_id, item_id) for item_id in ids])

    def detach(self, location_id, ids):
        with self.db:
            self.db.executemany("DELETE FROM assignments WHERE location_id = ? AND measurement_id = ?",
                                [(location_id, item_id) for item_id in ids])
            self._prune(location_id)
