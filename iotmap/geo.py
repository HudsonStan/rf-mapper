from .i18n import tr
import re
from dataclasses import dataclass
from math import hypot, isfinite

from pyproj import CRS, Transformer
from pyproj.enums import TransformDirection


COORDINATE_PAIR = re.compile(
    r"\s*([+-]?\d+(?:[.,]\d+)?)\s*([NS]?)\s*,\s*([+-]?\d+(?:[.,]\d+)?)\s*([EW]?)\s*",
    re.IGNORECASE,
)


def valid_gps(lat, lon):
    return (
        lat is not None and lon is not None
        and -90 <= lat <= 90 and -180 <= lon <= 180
        and (lat != 0 or lon != 0)
    )


def parse_coordinate_pair(text):
    match = COORDINATE_PAIR.fullmatch(text)
    if not match:
        raise ValueError(tr("Použij formát 50.1234567N, 15.7654321E."))
    coordinates = []
    for raw, hemisphere in ((match[1], match[2]), (match[3], match[4])):
        value = float(raw.replace(",", "."))
        if hemisphere:
            negative = hemisphere.upper() in ("S", "W")
            if raw[0] in "+-" and (raw[0] == "-") != negative:
                raise ValueError(tr("Znaménko souřadnice nesouhlasí s polokoulí."))
            value = -abs(value) if negative else abs(value)
        coordinates.append(value)
    lat, lon = coordinates
    if not valid_gps(lat, lon):
        raise ValueError(tr("Zeměpisná šířka nebo délka je mimo platný rozsah, případně má hodnotu 0,0."))
    return lat, lon


def within_image(x, y, width, height):
    return 0 <= x < width and 0 <= y < height


@dataclass(frozen=True)
class Reference:
    x: float
    y: float
    lat: float
    lon: float


def _triangle(points):
    (x, y), (x1, y1), (x2, y2) = points
    u, v, r, s = x1 - x, y1 - y, x2 - x, y2 - y
    determinant = u * s - v * r
    extent = max(hypot(u, v), hypot(r, s), hypot(u - r, v - s))
    if not extent or not isfinite(determinant) or abs(determinant) <= extent**2 * 1e-8:
        raise ValueError(tr("Referenční body musí tvořit trojúhelník s dostatečným odstupem."))
    return x, y, u, v, r, s, determinant


def _map_triangle(x, y, origin, destination):
    origin_x, origin_y, u, v, r, s, determinant = origin
    x -= origin_x
    y -= origin_y
    a = (x * s - y * r) / determinant
    b = (y * u - x * v) / determinant
    x, y, dx1, dy1, dx2, dy2, _ = destination
    return x + a * dx1 + b * dx2, y + a * dy1 + b * dy2


class ImageAlignment:
    def __init__(self, pairs):
        if len(pairs) != 3:
            raise ValueError(tr("Zadej tři dvojice odpovídajících míst."))
        self.source = _triangle([tuple(pair[:2]) for pair in pairs])
        self.target = _triangle([tuple(pair[2:]) for pair in pairs])

    def pixel(self, x, y):
        return _map_triangle(x, y, self.source, self.target)

    def source_point(self, x, y):
        return _map_triangle(x, y, self.target, self.source)


def netspot_image_alignment(zone_scale):
    # ScanPoints are in metres, while Zones.Scale is in image pixels per centimetre.
    if not isinstance(zone_scale, (int, float)) or not isfinite(zone_scale) or zone_scale <= 0:
        return None
    pixels_per_metre = 100 * zone_scale
    try:
        return ImageAlignment([(0, 0, 0, 0), (1, 0, pixels_per_metre, 0), (0, 1, 0, pixels_per_metre)])
    except (OverflowError, ValueError):
        return None


class Calibration:
    def __init__(self, references, width, height):
        if len(references) != 3:
            raise ValueError(tr("Zadej přesně tři referenční body."))
        for ref in references:
            if not within_image(ref.x, ref.y, width, height):
                raise ValueError(tr("Referenční bod musí ležet uvnitř obrázku."))
            if not valid_gps(ref.lat, ref.lon):
                raise ValueError(tr("Referenční bod musí mít platnou šířku a délku WGS 84."))
        self.image = _triangle([(ref.x, ref.y) for ref in references])
        lat_center = sum(ref.lat for ref in references) / 3
        lon_center = sum(ref.lon for ref in references) / 3
        local = CRS.from_proj4(
            f"+proj=aeqd +lat_0={lat_center} +lon_0={lon_center} +datum=WGS84 +units=m +no_defs"
        )
        self.projection = Transformer.from_crs("EPSG:4326", local, always_xy=True)
        self.world = _triangle([self.projection.transform(ref.lon, ref.lat) for ref in references])

    def metric_axes(self):
        """Local metre vectors for the two image axes, without a geographic origin."""
        x, y = self.image[:2]
        east, north = self.world[:2]
        return [(e - east, n - north) for e, n in (
            _map_triangle(x + 1, y, self.image, self.world),
            _map_triangle(x, y + 1, self.image, self.world),
        )]

    def pixel(self, lat, lon):
        easting, northing = self.projection.transform(lon, lat)
        return _map_triangle(easting, northing, self.world, self.image)

    def gps(self, x, y):
        easting, northing = _map_triangle(x, y, self.image, self.world)
        lon, lat = self.projection.transform(easting, northing, direction=TransformDirection.INVERSE)
        return lat, lon


class FloorCalibration:
    """Convert floor pixels through the main map's GPS calibration."""
    def __init__(self, main, alignment):
        self.main = main
        self.alignment = alignment

    def gps(self, x, y):
        return self.main.gps(*self.alignment.pixel(x, y))

    def pixel(self, lat, lon):
        return self.alignment.source_point(*self.main.pixel(lat, lon))
