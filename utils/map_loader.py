"""Modul loader peta OpenStreetMap (OSMnx) & pencarian lokasi (Nominatim) dengan cache lokal.

Menyediakan:
- Pencarian lokasi bebas ala Google Maps menggunakan OpenStreetMap Nominatim API.
- Multi-Scale Road Filter (`ox.graph_from_bbox`) otomatis untuk semua skala jarak:
  * Level 1 (`< 5 km`): Lokal (semua jalan kendaraan)
  * Level 2 (`5 - 35 km`): Regional (jalan utama hingga tersier/unclassified)
  * Level 3 (`35 - 150 km`): Antar Kota (tol, arteri, primer, sekunder)
  * Level 4 (`>= 150 km`): Nasional / Lintas Provinsi (tol, arteri, primer)
- Fallback 3 server Overpass (default -> kumi.systems -> lz4.overpass-api.de) dengan timeout 60 detik.
- Ekstraksi koordinat kurva `LineString` pada `get_path_coords` agar rute mengikuti lekukan jalan nyata.
"""

import logging
import math
from pathlib import Path
import re
import sys
import tempfile

import networkx as nx
import osmnx as ox
import requests
from shapely import wkt as shapely_wkt
from shapely.geometry import LineString, Point
from shapely.ops import substring as shapely_substring


logger = logging.getLogger(__name__)

# Optimasi kecepatan & stabilitas OSMnx:
# - Timeout 60 detik agar cukup untuk area antar kota/lintas provinsi
# - Aktifkan cache internal HTTP OSMnx
ox.settings.requests_timeout = 60
ox.settings.use_cache = True

# Urutan server Overpass: default -> kumi.systems -> lz4.overpass-api.de
OVERPASS_FALLBACK_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
]

# Filter hierarki jalan berdasarkan skala jarak & moda kendaraan
# 1) Mobil (mengizinkan jalan tol: motorway, motorway_link)
REGIONAL_ROAD_FILTER = (
    '["highway"~"motorway|trunk|primary|secondary|tertiary|unclassified|'
    'motorway_link|trunk_link|primary_link|secondary_link|tertiary_link"]'
)
INTERCITY_ROAD_FILTER = (
    '["highway"~"motorway|trunk|primary|secondary|'
    'motorway_link|trunk_link|primary_link|secondary_link"]'
)
NATIONAL_ROAD_FILTER = (
    '["highway"~"motorway|trunk|primary|'
    'motorway_link|trunk_link|primary_link"]'
)

# 2) Motor (melarang jalan tol — tanpa motorway & motorway_link)
MOTOR_LOCAL_FILTER = (
    '["highway"~"trunk|primary|secondary|tertiary|unclassified|residential|'
    'living_street|service|trunk_link|primary_link|secondary_link|tertiary_link"]'
)
MOTOR_REGIONAL_FILTER = (
    '["highway"~"trunk|primary|secondary|tertiary|unclassified|'
    'trunk_link|primary_link|secondary_link|tertiary_link"]'
)
MOTOR_INTERCITY_FILTER = (
    '["highway"~"trunk|primary|secondary|'
    'trunk_link|primary_link|secondary_link"]'
)
MOTOR_NATIONAL_FILTER = (
    '["highway"~"trunk|primary|trunk_link|primary_link"]'
)

# 3) Sepeda (jarak >= 10 km: non-tol + jalur sepeda)
BIKE_REGIONAL_FILTER = (
    '["highway"~"trunk|primary|secondary|tertiary|unclassified|cycleway|'
    'trunk_link|primary_link|secondary_link|tertiary_link"]'
)

# 4) Jalan Kaki (jarak >= 8 km: non-tol + pedestrian/footway/path/residential)
WALK_REGIONAL_FILTER = (
    '["highway"~"trunk|primary|secondary|tertiary|unclassified|residential|'
    'living_street|footway|path|pedestrian|'
    'trunk_link|primary_link|secondary_link|tertiary_link"]'
)
WALK_INTERCITY_FILTER = (
    '["highway"~"trunk|primary|secondary|footway|path|pedestrian|'
    'trunk_link|primary_link|secondary_link"]'
)

# Daftar moda kendaraan yang didukung
VEHICLE_MODES = {
    "mobil": "Mobil",
    "motor": "Motor",
    "sepeda": "Sepeda",
    "jalan_kaki": "Jalan Kaki",
}

# Preset wilayah tingkat kecamatan di Indonesia (mode manual/klik peta)
PRESET_PLACES = {
    "Coblong, Bandung": "Coblong, Bandung, West Java, Indonesia",
    "Menteng, Jakarta Pusat": "Menteng, Central Jakarta, Jakarta, Indonesia",
    "Gondokusuman, Yogyakarta": "Gondokusuman, Yogyakarta, Indonesia",
    "Gubeng, Surabaya": "Gubeng, Surabaya, East Java, Indonesia",
}

NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_HEADERS = {
    "User-Agent": "DijkstraRuteTerpendek-UAS-DAA/1.0 (https://openstreetmap.org)"
}
OSM_API_MAP_URL = "https://api.openstreetmap.org/api/0.6/map"
OSM_API_MAX_HALF_DEG = 0.0072  # ~800 m per sisi; jauh di bawah batas 0.25 deg² OSM API v0.6

# Tag highway yang dipertahankan saat menyaring graf hasil OSM API v0.6 per moda kendaraan
_BASE_NON_TOLL_HIGHWAYS = frozenset(
    {
        "trunk",
        "primary",
        "secondary",
        "tertiary",
        "unclassified",
        "residential",
        "living_street",
        "service",
        "trunk_link",
        "primary_link",
        "secondary_link",
        "tertiary_link",
    }
)
_TOLL_HIGHWAYS = frozenset({"motorway", "motorway_link"})
_OSM_XML_ALLOWED_HIGHWAYS = {
    "mobil": _BASE_NON_TOLL_HIGHWAYS | _TOLL_HIGHWAYS,
    "motor": _BASE_NON_TOLL_HIGHWAYS,
    "sepeda": _BASE_NON_TOLL_HIGHWAYS | frozenset({"cycleway", "path"}),
    "jalan_kaki": _BASE_NON_TOLL_HIGHWAYS
    | frozenset({"footway", "path", "pedestrian", "steps"}),
}

# Indeks bounding box di memori: {(path_str, mtime): (min_lat, max_lat, min_lon, max_lon)}
_BBOX_INDEX = {}

# Parameter penambalan (patch) jaringan jalan lokal untuk skala regional/intercity
LOCAL_PATCH_SNAP_THRESHOLD_M = 60.0
LOCAL_PATCH_DEFAULT_DIST_M = 750
LOCAL_PATCH_TIMEOUT_SEC = 10
EDGE_SPLIT_TOLERANCE_M = 3.0


def _to_osmnx_overpass_base(endpoint_url):
    """Mengonversi URL endpoint Overpass menjadi base URL sesuai format `ox.settings.overpass_url`."""
    url = endpoint_url.rstrip("/")
    if url.endswith("/interpreter"):
        url = url[: -len("/interpreter")]
    return url


def _should_retry_on_fallback(exc):
    """Menentukan apakah error layak dicoba ulang pada mirror Overpass berikutnya."""
    if isinstance(
        exc,
        (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
            requests.exceptions.RequestException,
        ),
    ):
        return True

    text = str(exc).lower()
    err_name = type(exc).__name__.lower()
    retry_keywords = (
        "timeout",
        "timed out",
        "connection",
        "429",
        "502",
        "503",
        "504",
        "overpass",
        "busy",
        "servererror",
        "insufficientresponse",
        "memory",
        "runtime error",
    )
    return any(k in text or k in err_name for k in retry_keywords)


def _fetch_with_overpass_fallback(fetch_fn):
    """Menjalankan pengambilan graf OSMnx dengan 3-tier fallback server Overpass.

    Urutan percobaan:
    1. Server default (`ox.settings.overpass_url` saat ini)
    2. `https://overpass.kumi.systems/api/interpreter`
    3. `https://lz4.overpass-api.de/api/interpreter`

    Jika semua mirror gagal, error asli dicatat ke terminal agar mudah didiagnosis.
    """
    original_url = ox.settings.overpass_url

    # Bangun daftar base URL unik mulai dari default aktif lalu mirror cadangan
    candidate_bases = [original_url.rstrip("/")]
    for ep in OVERPASS_FALLBACK_ENDPOINTS:
        base = _to_osmnx_overpass_base(ep)
        if base not in candidate_bases:
            candidate_bases.append(base)

    last_exc = None
    try:
        for idx, base_url in enumerate(candidate_bases):
            ox.settings.overpass_url = base_url
            try:
                return fetch_fn()
            except Exception as exc:
                last_exc = exc
                print(
                    f"[map_loader] Percobaan #{idx + 1} gagal pada server {base_url}: "
                    f"{type(exc).__name__}: {exc}",
                    file=sys.stderr,
                )
                logger.warning(
                    "Percobaan #%d gagal pada %s: %s",
                    idx + 1,
                    base_url,
                    exc,
                )

                # Jika bukan error jaringan/server (misal input tidak valid), jangan retry
                if not _should_retry_on_fallback(exc):
                    raise

        # Semua server gagal
        raise last_exc
    finally:
        ox.settings.overpass_url = original_url


def haversine_distance_m(coord1, coord2):
    """Menghitung jarak garis lurus (meter) antara dua titik `(lat, lon)` memakai rumus Haversine."""
    earth_radius_m = 6371000.0
    lat1, lon1 = math.radians(coord1[0]), math.radians(coord1[1])
    lat2, lon2 = math.radians(coord2[0]), math.radians(coord2[1])

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return earth_radius_m * c


def _normalize_vehicle_mode(vehicle_mode):
    """Menormalisasi nama moda kendaraan ke salah satu kunci resmi `VEHICLE_MODES`."""
    mode = (vehicle_mode or "mobil").strip().lower()
    if mode not in VEHICLE_MODES:
        raise ValueError(
            f"Moda kendaraan '{vehicle_mode}' tidak dikenali. "
            f"Pilihan valid: {', '.join(VEHICLE_MODES.keys())}."
        )
    return mode


def _select_vehicle_road_filter(vehicle_mode, tier, distance_m):
    """Menentukan `(network_type, custom_filter)` OSMnx sesuai moda kendaraan dan jarak."""
    if vehicle_mode == "mobil":
        if tier == "local":
            return "drive", None
        if tier == "regional":
            return "all", REGIONAL_ROAD_FILTER
        if tier == "intercity":
            return "all", INTERCITY_ROAD_FILTER
        return "all", NATIONAL_ROAD_FILTER

    if vehicle_mode == "motor":
        # Motor dilarang masuk jalan tol (tanpa motorway & motorway_link)
        if tier == "local":
            return "all", MOTOR_LOCAL_FILTER
        if tier == "regional":
            return "all", MOTOR_REGIONAL_FILTER
        if tier == "intercity":
            return "all", MOTOR_INTERCITY_FILTER
        return "all", MOTOR_NATIONAL_FILTER

    if vehicle_mode == "sepeda":
        if distance_m < 10000.0:
            return "bike", None
        if tier == "regional":
            return "all", BIKE_REGIONAL_FILTER
        if tier == "intercity":
            return "all", MOTOR_INTERCITY_FILTER
        return "all", MOTOR_NATIONAL_FILTER

    # vehicle_mode == "jalan_kaki"
    if distance_m < 8000.0:
        return "walk", None
    if tier == "regional":
        return "all", WALK_REGIONAL_FILTER
    if tier == "intercity":
        return "all", WALK_INTERCITY_FILTER
    return "all", MOTOR_NATIONAL_FILTER


def get_route_scale_info(start_coords, end_coords, vehicle_mode="mobil"):
    """Menentukan level hierarki jalan, filter moda kendaraan, & margin bounding box otomatis.

    Hierarki Multi-Scale Road Filter:
    - Level 1 (`< 5 km`): `local` ("Lokal"), `margin_deg=0.012`
    - Level 2 (`5 - 35 km`): `regional` ("Regional"), `margin_deg=0.025`
    - Level 3 (`35 - 150 km`): `intercity` ("Antar Kota"), `margin_deg=0.12`
    - Level 4 (`>= 150 km`): `national` ("Nasional"), `margin_deg=0.25`
    """
    mode = _normalize_vehicle_mode(vehicle_mode)
    distance_m = haversine_distance_m(start_coords, end_coords)

    if distance_m < 5000.0:
        tier, label, margin_deg, cache_tol_m = "local", "Lokal", 0.012, 150.0
    elif distance_m < 35000.0:
        tier, label, margin_deg, cache_tol_m = "regional", "Regional", 0.025, 250.0
    elif distance_m < 150000.0:
        tier, label, margin_deg, cache_tol_m = "intercity", "Antar Kota", 0.12, 500.0
    else:
        tier, label, margin_deg, cache_tol_m = "national", "Nasional", 0.25, 1000.0

    network_type, custom_filter = _select_vehicle_road_filter(mode, tier, distance_m)

    return {
        "tier": tier,
        "label": label,
        "vehicle_mode": mode,
        "vehicle_label": VEHICLE_MODES[mode],
        "distance_m": distance_m,
        "margin_deg": margin_deg,
        "network_type": network_type,
        "custom_filter": custom_filter,
        "cache_tol_m": cache_tol_m,
    }


def estimate_duration_minutes(distance_m, vehicle_mode="mobil", tier="local"):
    """Menghitung estimasi waktu tempuh rapi (misal '12 menit' atau '1 jam 15 menit').

    Asumsi kecepatan rata-rata realistis di Indonesia:
    - `mobil`: 35 km/jam (lokal), 45 km/jam (regional), 65 km/jam (antar kota/nasional)
    - `motor`: 30 km/jam (lokal), 40 km/jam (regional), 45 km/jam (antar kota/nasional)
    - `sepeda`: 15 km/jam
    - `jalan_kaki`: 4.8 km/jam
    """
    if distance_m is None or math.isinf(distance_m) or math.isnan(distance_m):
        return "-"
    if distance_m <= 0:
        return "0 menit"

    mode = _normalize_vehicle_mode(vehicle_mode)
    speed_table = {
        "mobil": {
            "local": 35.0,
            "regional": 45.0,
            "intercity": 65.0,
            "national": 65.0,
        },
        "motor": {
            "local": 30.0,
            "regional": 40.0,
            "intercity": 45.0,
            "national": 45.0,
        },
        "sepeda": {
            "local": 15.0,
            "regional": 15.0,
            "intercity": 15.0,
            "national": 15.0,
        },
        "jalan_kaki": {
            "local": 4.8,
            "regional": 4.8,
            "intercity": 4.8,
            "national": 4.8,
        },
    }

    speed_kmh = speed_table[mode].get(tier, speed_table[mode]["local"])
    total_minutes = int(round((distance_m / 1000.0) / speed_kmh * 60.0))

    if total_minutes < 1:
        return "< 1 menit"
    if total_minutes < 60:
        return f"{total_minutes} menit"

    hours = total_minutes // 60
    minutes = total_minutes % 60
    if minutes == 0:
        return f"{hours} jam"
    return f"{hours} jam {minutes} menit"


def search_place(query, limit=5):
    """Mencari daftar lokasi di Indonesia menggunakan OpenStreetMap Nominatim API."""
    if not query or not query.strip():
        return []

    params = {
        "q": query.strip(),
        "format": "json",
        "limit": int(limit),
        "countrycodes": "id",
    }

    try:
        response = requests.get(
            NOMINATIM_SEARCH_URL,
            params=params,
            headers=NOMINATIM_HEADERS,
            timeout=15,
        )
        response.raise_for_status()
        items = response.json()
    except requests.exceptions.Timeout as exc:
        raise ConnectionError(
            "Layanan pencarian lokasi sedang lambat. Silakan coba beberapa saat lagi."
        ) from exc
    except requests.exceptions.RequestException as exc:
        raise ConnectionError(
            "Tidak dapat terhubung ke layanan pencarian lokasi. Periksa koneksi internet Anda."
        ) from exc
    except ValueError as exc:
        raise RuntimeError(
            "Respons layanan pencarian lokasi tidak dapat dibaca. Silakan coba lagi."
        ) from exc

    results = []
    for item in items:
        try:
            results.append(
                {
                    "display_name": str(item.get("display_name", query.strip())),
                    "lat": float(item["lat"]),
                    "lon": float(item["lon"]),
                }
            )
        except (KeyError, TypeError, ValueError):
            continue

    return results


def _make_cache_path(place_query, cache_dir="data", network_type="drive"):
    """Mengubah query nama wilayah menjadi path file cache `.graphml` yang aman."""
    slug = re.sub(r"[^a-z0-9]+", "_", place_query.strip().lower()).strip("_")
    if not slug:
        slug = "peta_osm"

    if network_type != "drive":
        net_slug = re.sub(r"[^a-z0-9]+", "_", network_type.strip().lower()).strip("_")
        filename = f"{slug}_{net_slug}.graphml"
    else:
        filename = f"{slug}.graphml"

    return Path(cache_dir) / filename


def _make_bbox_cache_path(tier, vehicle_mode, west, south, east, north, cache_dir="data"):
    """Membuat path file cache `.graphml` yang aman dari `vehicle_mode`, `tier`, dan bounding box."""
    decimals = 2 if tier in ("intercity", "national") else 3
    fmt = f"{{:.{decimals}f}}"
    w_s = fmt.format(west).replace(".", "_")
    s_s = fmt.format(south).replace(".", "_")
    e_s = fmt.format(east).replace(".", "_")
    n_s = fmt.format(north).replace(".", "_")
    return Path(cache_dir) / f"bbox_{vehicle_mode}_{tier}_{s_s}_{w_s}_{n_s}_{e_s}.graphml"


def _get_graph_bbox(graph):
    """Menghitung bounding box `(min_lat, max_lat, min_lon, max_lon)` dari seluruh node graf."""
    if graph.number_of_nodes() == 0:
        return None

    lats = [float(data["y"]) for _, data in graph.nodes(data=True)]
    lons = [float(data["x"]) for _, data in graph.nodes(data=True)]
    return (min(lats), max(lats), min(lons), max(lons))


def _bbox_covers_points(bbox, points, margin_m=150.0):
    """Memeriksa apakah `bbox` mencakup seluruh titik `(lat, lon)` dengan toleransi `margin_m` meter."""
    if bbox is None:
        return False

    min_lat, max_lat, min_lon, max_lon = bbox
    mid_lat = (min_lat + max_lat) / 2.0

    margin_lat = margin_m / 111320.0
    cos_lat = max(abs(math.cos(math.radians(mid_lat))), 0.1)
    margin_lon = margin_m / (111320.0 * cos_lat)

    for lat, lon in points:
        if not ((min_lat - margin_lat) <= lat <= (max_lat + margin_lat)):
            return False
        if not ((min_lon - margin_lon) <= lon <= (max_lon + margin_lon)):
            return False

    return True


def _make_patch_cache_path(coords, dist_m, vehicle_mode, cache_dir="data"):
    """Membuat path file cache mikro `.graphml` terpisah untuk patch jalan lokal.

    Koordinat dibulatkan ke 3 angka desimal (~110 meter) agar area yang berdekatan
    dapat langsung memakai ulang cache patch yang sama tanpa memanggil Overpass.
    """
    lat_val = round(float(coords[0]), 3)
    lon_val = round(float(coords[1]), 3)
    if lat_val == 0.0:
        lat_val = 0.0
    if lon_val == 0.0:
        lon_val = 0.0
    lat_r = f"{lat_val:.3f}".replace(".", "_")
    lon_r = f"{lon_val:.3f}".replace(".", "_")
    dist_int = int(round(float(dist_m)))
    return Path(cache_dir) / f"patch_{lat_r}_{lon_r}_{dist_int}_{vehicle_mode}.graphml"


def _matches_tier_cache_file(path, tier, vehicle_mode="mobil"):
    """Memeriksa apakah file `.graphml` cocok dengan `vehicle_mode` dan `tier` yang diminta.

    Menjamin cache antar moda kendaraan (misal mobil yang mengizinkan tol vs motor
    yang melarang tol) serta file cache mikro `patch_*` tidak pernah tertukar.
    """
    stem = path.stem.lower()
    if stem.startswith("patch_"):
        return False

    if f"bbox_{vehicle_mode}_{tier}_" in stem:
        return True

    # Kompatibilitas mundur khusus mode `mobil` untuk cache lama berformat `bbox_{tier}_`
    if vehicle_mode == "mobil":
        if f"bbox_{tier}_" in stem:
            return True
        if tier == "local":
            excluded = (
                "bbox_motor_",
                "bbox_sepeda_",
                "bbox_jalan_kaki_",
                "bbox_regional_",
                "bbox_intercity_",
                "bbox_national_",
                "_main",
                "_walk",
                "_bike",
            )
            return not any(tag in stem for tag in excluded)

    return False


def _find_covering_cached_graph(
    start_coords,
    end_coords,
    tier,
    vehicle_mode="mobil",
    cache_dir="data",
    margin_m=150.0,
):
    """Mencari file `.graphml` di `cache_dir` yang sesuai `vehicle_mode` & `tier` dan mencakup kedua titik."""
    cache_folder = Path(cache_dir)
    if not cache_folder.exists():
        return None

    graphml_files = sorted(
        (
            p
            for p in cache_folder.glob("*.graphml")
            if _matches_tier_cache_file(p, tier, vehicle_mode=vehicle_mode)
        ),
        key=lambda p: p.stat().st_size,
    )

    points = [start_coords, end_coords]
    for path in graphml_files:
        try:
            cache_key = (str(path.resolve()), path.stat().st_mtime)
        except OSError:
            continue

        if cache_key in _BBOX_INDEX:
            if _bbox_covers_points(_BBOX_INDEX[cache_key], points, margin_m=margin_m):
                try:
                    return ox.load_graphml(filepath=path)
                except Exception:
                    continue
            continue

        try:
            candidate_graph = ox.load_graphml(filepath=path)
        except Exception:
            continue

        bbox = _get_graph_bbox(candidate_graph)
        _BBOX_INDEX[cache_key] = bbox

        if _bbox_covers_points(bbox, points, margin_m=margin_m):
            return candidate_graph

    return None


def _extract_largest_component(graph):
    """Mengambil komponen terhubung terbesar dari graf OSMnx agar rute mudah ditemukan."""
    largest = ox.truncate.largest_component(graph, strongly=True)
    if largest.number_of_nodes() < 2:
        largest = ox.truncate.largest_component(graph, strongly=False)
    return largest


def _nearest_node_distance_m(graph, coords):
    """Mengembalikan `(node_id, jarak_meter)` dari koordinat `(lat, lon)` ke node terdekat graf."""
    if graph is None or graph.number_of_nodes() == 0:
        return None, float("inf")

    node_id = get_nearest_node(graph, coords[0], coords[1])
    node_data = graph.nodes[node_id]
    node_coords = (float(node_data["y"]), float(node_data["x"]))
    return node_id, haversine_distance_m(coords, node_coords)


def _select_local_patch_filter(vehicle_mode):
    """Menentukan `(network_type, custom_filter)` khusus untuk patch jalan lokal/perumahan."""
    if vehicle_mode == "motor":
        return "all", MOTOR_LOCAL_FILTER
    if vehicle_mode == "mobil":
        return "drive_service", None
    if vehicle_mode == "sepeda":
        return "bike", None
    return "walk", None


def _filter_xml_graph_for_vehicle(graph, vehicle_mode):
    """Menyaring edge graf hasil `ox.graph_from_xml` agar sesuai moda kendaraan."""
    allowed = _OSM_XML_ALLOWED_HIGHWAYS.get(vehicle_mode, _BASE_NON_TOLL_HIGHWAYS)
    forbid_toll = vehicle_mode != "mobil"

    edges_to_remove = []
    for u, v, key, data in graph.edges(keys=True, data=True):
        raw_hw = data.get("highway")
        if raw_hw is None:
            edges_to_remove.append((u, v, key))
            continue

        hw_vals = [
            str(item).strip().lower()
            for item in (raw_hw if isinstance(raw_hw, list) else [raw_hw])
            if item is not None and str(item).strip()
        ]
        if not hw_vals:
            edges_to_remove.append((u, v, key))
            continue

        # Moda non-mobil (khususnya motor) dilarang memakai jalan tol
        if forbid_toll and any(h in _TOLL_HIGHWAYS for h in hw_vals):
            edges_to_remove.append((u, v, key))
            continue

        if not any(h in allowed for h in hw_vals):
            edges_to_remove.append((u, v, key))

    if edges_to_remove:
        graph.remove_edges_from(edges_to_remove)

    isolates = list(nx.isolates(graph))
    if isolates:
        graph.remove_nodes_from(isolates)

    return graph


def _fetch_local_patch_via_osm_api(center_point, dist_m, vehicle_mode):
    """Fallback mengunduh patch jalan lokal kecil via OpenStreetMap API v0.6 (`/api/0.6/map`)."""
    lat, lon = float(center_point[0]), float(center_point[1])
    half_lat = min(float(dist_m) / 111320.0, OSM_API_MAX_HALF_DEG)
    cos_lat = max(abs(math.cos(math.radians(lat))), 0.1)
    half_lon = min(float(dist_m) / (111320.0 * cos_lat), OSM_API_MAX_HALF_DEG / cos_lat)

    south = lat - half_lat
    north = lat + half_lat
    west = lon - half_lon
    east = lon + half_lon

    url = f"{OSM_API_MAP_URL}?bbox={west:.6f},{south:.6f},{east:.6f},{north:.6f}"
    response = requests.get(url, headers=NOMINATIM_HEADERS, timeout=15)
    response.raise_for_status()

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", suffix=".osm", delete=False
        ) as tmp_file:
            tmp_file.write(response.content)
            tmp_path = Path(tmp_file.name)

        bidirectional = vehicle_mode == "jalan_kaki"
        xml_graph = ox.graph_from_xml(
            tmp_path,
            bidirectional=bidirectional,
            simplify=True,
            retain_all=True,
        )
        filtered = _filter_xml_graph_for_vehicle(xml_graph, vehicle_mode)
        if filtered.number_of_nodes() == 0 or filtered.number_of_edges() == 0:
            return None
        return filtered
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


def _fetch_local_patch(coords, dist_m=750, vehicle_mode="mobil", cache_dir="data"):
    """Memuat/mengunduh patch jaringan jalan lokal beradius kecil dengan cache mikro terpisah.

    - Mengecek file cache mikro `data/patch_{lat_r}_{lon_r}_{dist_m}_{vehicle_mode}.graphml`
      lebih dulu (pembulatan 3 desimal ≈ 110 m) sehingga pemuatan ulang berlangsung instan.
    - Jika belum tersedia, mengunduh jaringan jalan lokal radius `dist_m` (default 750 m):
      * `motor`: jalan non-tol lengkap hingga `residential`, `living_street`, `service`
        (tetap melarang `motorway` & `motorway_link`).
      * `mobil`: `drive_service` agar jalan perumahan/gang yang bisa dilalui mobil ikut terbaca.
      * `sepeda`: `bike`.
      * `jalan_kaki`: `walk`.
    - Menggunakan timeout singkat (`requests_timeout=10`, 1 kali coba per mirror) dan
      mengembalikan `None` secara aman jika gagal agar aplikasi tidak hang.
    """
    try:
        mode = _normalize_vehicle_mode(vehicle_mode)
        center_point = (float(coords[0]), float(coords[1]))
        radius_m = int(round(float(dist_m)))
        network_type, custom_filter = _select_local_patch_filter(mode)
        patch_cache_path = _make_patch_cache_path(
            center_point, radius_m, mode, cache_dir=cache_dir
        )
    except Exception as exc:
        logger.warning("Parameter patch lokal tidak valid (%s): %s", coords, exc)
        return None

    # 1. Cek cache mikro lokal terlebih dahulu (0 detik, tanpa Overpass)
    if patch_cache_path.exists():
        try:
            cached_patch = ox.load_graphml(filepath=patch_cache_path)
            if cached_patch is not None and cached_patch.number_of_nodes() > 0:
                return cached_patch
        except Exception as exc:
            logger.warning(
                "Cache patch %s tidak dapat dibaca, mengunduh ulang: %s",
                patch_cache_path,
                exc,
            )

    # 2. Unduh patch lokal dari Overpass (timeout singkat 10 detik, 1 percobaan per mirror)
    def _fail_fast_overpass_hook(response, *args, **kwargs):
        # Cegah OSMnx tidur 55 detik & retry tak terbatas pada 429/502/504 agar fallback mirror langsung jalan
        if response.status_code in (429, 502, 504):
            response.raise_for_status()

    def _fetch_patch():
        original_rate_limit = ox.settings.overpass_rate_limit
        original_timeout = ox.settings.requests_timeout
        original_kwargs = dict(ox.settings.requests_kwargs)
        try:
            ox.settings.overpass_rate_limit = False
            ox.settings.requests_timeout = LOCAL_PATCH_TIMEOUT_SEC
            ox.settings.requests_kwargs = {
                **original_kwargs,
                "hooks": {"response": _fail_fast_overpass_hook},
            }
            if custom_filter is not None:
                return ox.graph_from_point(
                    center_point,
                    dist=radius_m,
                    dist_type="bbox",
                    network_type="all",
                    custom_filter=custom_filter,
                    simplify=True,
                    retain_all=True,
                    truncate_by_edge=True,
                )
            return ox.graph_from_point(
                center_point,
                dist=radius_m,
                dist_type="bbox",
                network_type=network_type,
                simplify=True,
                retain_all=True,
                truncate_by_edge=True,
            )
        finally:
            ox.settings.overpass_rate_limit = original_rate_limit
            ox.settings.requests_timeout = original_timeout
            ox.settings.requests_kwargs = original_kwargs

    patch_graph = None
    try:
        patch_graph = _fetch_with_overpass_fallback(_fetch_patch)
        if patch_graph is not None and patch_graph.number_of_nodes() == 0:
            patch_graph = None
    except Exception as exc:
        print(
            f"[map_loader] Semua mirror Overpass gagal untuk patch lokal di {center_point}: "
            f"{type(exc).__name__}: {exc}. Mencoba fallback OSM API v0.6...",
            file=sys.stderr,
        )
        logger.warning(
            "Overpass gagal untuk patch lokal di %s (%s), beralih ke OSM API v0.6.",
            center_point,
            exc,
        )

    # 2b. Fallback ke OpenStreetMap API v0.6 (/api/0.6/map?bbox=...) saat semua mirror Overpass gagal
    if patch_graph is None:
        try:
            patch_graph = _fetch_local_patch_via_osm_api(center_point, radius_m, mode)
        except Exception as exc:
            print(
                f"[map_loader] Peringatan fallback OSM API v0.6 juga gagal di {center_point}: "
                f"{type(exc).__name__}: {exc}",
                file=sys.stderr,
            )
            logger.warning(
                "Fallback OSM API v0.6 gagal untuk patch lokal di %s: %s",
                center_point,
                exc,
            )
            return None

    if patch_graph is None or patch_graph.number_of_nodes() == 0:
        return None

    # 3. Simpan patch ke cache mikro terpisah di `cache_dir`
    try:
        patch_cache_path.parent.mkdir(parents=True, exist_ok=True)
        ox.save_graphml(patch_graph, filepath=patch_cache_path)
    except Exception as exc:
        print(
            f"[map_loader] Peringatan gagal menyimpan cache patch {patch_cache_path}: {exc}",
            file=sys.stderr,
        )

    return patch_graph


def _extract_component_for_endpoints(graph, start_coords, end_coords):
    """Mengambil komponen terhubung yang memuat kedua node ujung, atau fallback ke komponen terbesar.

    Prioritas:
    1. Strongly connected component yang memuat kedua node ujung (rute bolak-balik terjamin).
    2. Weakly connected component yang memuat kedua node ujung apabila terdapat jalur
       berarah `start_node -> end_node` (menjaga jalan lokal satu arah).
    3. Fallback ke `_extract_largest_component(graph)` jika salah satu node ujung berada
       pada fragmen jalan yang terisolasi.
    """
    if graph is None or graph.number_of_nodes() < 2:
        return graph

    start_node = get_nearest_node(graph, start_coords[0], start_coords[1])
    end_node = get_nearest_node(graph, end_coords[0], end_coords[1])

    # 1. Cek strongly connected component yang memuat kedua node ujung
    for comp in nx.strongly_connected_components(graph):
        if start_node in comp:
            if end_node in comp:
                return graph.subgraph(comp).copy()
            break

    # 2. Jika start dapat mencapai end (misal salah satu ujung di jalan satu arah),
    #    pertahankan weakly connected component yang memuat keduanya
    if nx.has_path(graph, start_node, end_node):
        for comp in nx.weakly_connected_components(graph):
            if start_node in comp and end_node in comp:
                return graph.subgraph(comp).copy()

    # 3. Fallback ke komponen terhubung terbesar agar rute tetap dapat dihitung
    return _extract_largest_component(graph)


def _linestring_length_m(geom):
    """Menghitung panjang kurva `LineString` (lon, lat) dalam meter menggunakan Haversine."""
    coords = list(geom.coords)
    if len(coords) < 2:
        return 0.0
    total = 0.0
    for i in range(len(coords) - 1):
        total += haversine_distance_m(
            (float(coords[i][1]), float(coords[i][0])),
            (float(coords[i + 1][1]), float(coords[i + 1][0])),
        )
    return total


def _get_oriented_edge_linestring(graph, u, v, data):
    """Mengembalikan `LineString` edge `(u, v)` yang terorientasi pasti dari node `u` ke `v`."""
    u_xy = (float(graph.nodes[u]["x"]), float(graph.nodes[u]["y"]))
    v_xy = (float(graph.nodes[v]["x"]), float(graph.nodes[v]["y"]))

    geom = data.get("geometry")
    if isinstance(geom, str):
        try:
            geom = shapely_wkt.loads(geom)
        except Exception:
            geom = None

    if geom is not None and hasattr(geom, "coords"):
        pts = [(float(x), float(y)) for x, y in geom.coords]
        if len(pts) >= 2:
            d_fwd = (
                (pts[0][0] - u_xy[0]) ** 2
                + (pts[0][1] - u_xy[1]) ** 2
                + (pts[-1][0] - v_xy[0]) ** 2
                + (pts[-1][1] - v_xy[1]) ** 2
            )
            d_rev = (
                (pts[0][0] - v_xy[0]) ** 2
                + (pts[0][1] - v_xy[1]) ** 2
                + (pts[-1][0] - u_xy[0]) ** 2
                + (pts[-1][1] - u_xy[1]) ** 2
            )
            if d_rev < d_fwd:
                pts.reverse()
            return LineString(pts)

    return LineString([u_xy, v_xy])


def _build_split_segment_geom(oriented_geom, d_start, d_end, a_coord, b_coord):
    """Memotong `oriented_geom` pada interval `[d_start, d_end]` dengan ujung terkunci di `(a, b)`."""
    a_xy = (float(a_coord[1]), float(a_coord[0]))
    b_xy = (float(b_coord[1]), float(b_coord[0]))

    if d_end - d_start > 1e-12:
        piece = shapely_substring(oriented_geom, d_start, d_end)
        if isinstance(piece, LineString) and len(piece.coords) >= 2:
            pts = [(float(x), float(y)) for x, y in piece.coords]
            pts[0] = a_xy
            pts[-1] = b_xy
            return LineString(pts)

    return LineString([a_xy, b_xy])


def _compose_with_edge_splitting(main_graph, patch_graph, tolerance_m=EDGE_SPLIT_TOLERANCE_M):
    """Menggabungkan `patch_graph` ke `main_graph` dan memecah edge `main_graph` pada node persimpangan patch.

    Karena `main_graph` sudah disederhanakan (`simplify=True`), jalan utama dapat berbentuk
    satu edge panjang yang melewati mulut gang pada `patch_graph` tanpa memiliki node di
    titik tersebut. Fungsi ini mendeteksi secara umum setiap node `patch_graph` yang jatuh
    di atas `geometry` edge `main_graph` (jarak < `tolerance_m`), lalu memecah edge berarah
    tersebut menjadi segmen-segmen baru dengan `geometry`, `length`, dan arah (`oneway`/dua arah)
    yang akurat.
    """
    composed = nx.compose(main_graph, patch_graph)

    patch_only_nodes = set(patch_graph.nodes) - set(main_graph.nodes)
    if not patch_only_nodes:
        return composed

    patch_nodes_xy = [
        (node_id, float(patch_graph.nodes[node_id]["x"]), float(patch_graph.nodes[node_id]["y"]))
        for node_id in patch_only_nodes
    ]
    p_min_x = min(item[1] for item in patch_nodes_xy) - 0.0002
    p_max_x = max(item[1] for item in patch_nodes_xy) + 0.0002
    p_min_y = min(item[2] for item in patch_nodes_xy) - 0.0002
    p_max_y = max(item[2] for item in patch_nodes_xy) + 0.0002

    mid_lat = (p_min_y + p_max_y) / 2.0
    cos_lat = max(abs(math.cos(math.radians(mid_lat))), 0.1)
    pad_lat = max((tolerance_m / 111320.0) * 1.5, 0.00005)
    pad_lon = pad_lat / cos_lat

    splits_to_apply = []
    for u, v, key, data in main_graph.edges(keys=True, data=True):
        if u == v:
            continue

        oriented_geom = _get_oriented_edge_linestring(main_graph, u, v, data)
        ex0, ey0, ex1, ey1 = oriented_geom.bounds
        if ex1 < p_min_x or ex0 > p_max_x or ey1 < p_min_y or ey0 > p_max_y:
            continue

        split_points = []
        for node_id, nx_, ny in patch_nodes_xy:
            if not (ex0 - pad_lon <= nx_ <= ex1 + pad_lon and ey0 - pad_lat <= ny <= ey1 + pad_lat):
                continue

            d_along = oriented_geom.project(Point(nx_, ny))
            proj_pt = oriented_geom.interpolate(d_along)
            dist_m = haversine_distance_m((ny, nx_), (proj_pt.y, proj_pt.x))
            if dist_m < tolerance_m:
                split_points.append((d_along, node_id))

        if not split_points:
            continue

        split_points.sort(key=lambda item: item[0])
        chain = [(0.0, u)]
        seen_nodes = {u, v}
        for d_along, node_id in split_points:
            if node_id in seen_nodes:
                continue
            seen_nodes.add(node_id)
            chain.append((d_along, node_id))
        chain.append((oriented_geom.length, v))

        if len(chain) >= 3:
            splits_to_apply.append((u, v, key, data, oriented_geom, chain))

    for u, v, key, data, oriented_geom, chain in splits_to_apply:
        if composed.has_edge(u, v, key):
            composed.remove_edge(u, v, key)

        for idx in range(len(chain) - 1):
            d_a, node_a = chain[idx]
            d_b, node_b = chain[idx + 1]
            if node_a == node_b:
                continue

            a_coord = (float(composed.nodes[node_a]["y"]), float(composed.nodes[node_a]["x"]))
            b_coord = (float(composed.nodes[node_b]["y"]), float(composed.nodes[node_b]["x"]))
            seg_geom = _build_split_segment_geom(oriented_geom, d_a, d_b, a_coord, b_coord)
            seg_len = max(_linestring_length_m(seg_geom), haversine_distance_m(a_coord, b_coord))

            seg_attrs = dict(data)
            seg_attrs["geometry"] = seg_geom
            seg_attrs["length"] = seg_len
            composed.add_edge(node_a, node_b, **seg_attrs)

    return composed


def _apply_local_patches(
    graph,
    start_coords,
    end_coords,
    tier,
    vehicle_mode="mobil",
    cache_dir="data",
    snap_threshold_m=LOCAL_PATCH_SNAP_THRESHOLD_M,
    dist_m=LOCAL_PATCH_DEFAULT_DIST_M,
):
    """Menambal graf `regional`/`intercity` di memori dengan patch jalan lokal bila ujung > 60 m.

    Patch disimpan terpisah di cache mikro `data/patch_*.graphml` tanpa menimpa cache
    graf utama, lalu digabungkan di memori menggunakan `nx.compose` disertai pemecahan
    (*edge splitting*) edge graf utama yang dilalui node persimpangan patch agar rute
    langsung tersambung tanpa memutar balik.
    """
    if tier not in ("regional", "intercity"):
        return graph, False

    composed = graph
    patched = False

    for label, pt in (("awal", start_coords), ("tujuan", end_coords)):
        _, snap_dist_m = _nearest_node_distance_m(composed, pt)
        if snap_dist_m <= snap_threshold_m:
            continue

        patch_graph = _fetch_local_patch(
            pt,
            dist_m=dist_m,
            vehicle_mode=vehicle_mode,
            cache_dir=cache_dir,
        )
        if patch_graph is not None and patch_graph.number_of_nodes() > 0:
            composed = _compose_with_edge_splitting(composed, patch_graph)
            patched = True
            logger.info(
                "Patch jalan lokal digabungkan di memori untuk titik %s (jarak awal %.1f m).",
                label,
                snap_dist_m,
            )

    if not patched:
        return graph, False

    result = _extract_component_for_endpoints(composed, start_coords, end_coords)
    return result, True


def _format_friendly_network_error(exc):
    """Menyusun pesan error yang ringkas dan ramah pengguna tanpa istilah teknis berlebihan."""
    text = str(exc).lower()

    if (
        isinstance(exc, requests.exceptions.Timeout)
        or "timeout" in text
        or "timed out" in text
        or "504" in text
    ):
        return ConnectionError(
            "Layanan peta sedang sibuk atau waktu muat area terlalu lama. "
            "Silakan coba lagi beberapa saat lagi atau pilih lokasi yang lebih dekat."
        )

    if any(code in text for code in ("429", "502", "503", "too many requests", "busy", "memory")):
        return ConnectionError(
            "Layanan peta sedang padat untuk area seluas ini. Mohon tunggu sebentar lalu coba lagi."
        )

    return ConnectionError(
        "Gagal terhubung ke layanan peta OpenStreetMap. Pastikan koneksi internet Anda aktif lalu coba lagi."
    )


def load_map_between_points(start_coords, end_coords, cache_dir="data", vehicle_mode="mobil"):
    """Memuat graf jalan OpenStreetMap untuk semua skala jarak & moda kendaraan.

    Menggunakan `ox.graph_from_bbox(bbox=(west, south, east, north), ...)` dengan 4 tingkat
    hierarki jalan otomatis (`local`, `regional`, `intercity`, `national`), filter jaringan
    sesuai moda (`mobil`, `motor`, `sepeda`, `jalan_kaki`), cache terpisah per moda, dan
    3-tier fallback server Overpass.

    Parameter:
        start_coords (tuple[float, float]): Koordinat lokasi awal `(lat, lon)`.
        end_coords (tuple[float, float]): Koordinat lokasi tujuan `(lat, lon)`.
        cache_dir (str): Direktori penyimpanan file cache `.graphml` (default: "data").
        vehicle_mode (str): Moda kendaraan (`"mobil"`, `"motor"`, `"sepeda"`, atau `"jalan_kaki"`).

    Return:
        tuple[nx.MultiDiGraph, str]: Pasangan `(graph, source)` dengan `source` bernilai
            `"Cache Lokal"` atau `"OpenStreetMap"`.
    """
    start_pt = (float(start_coords[0]), float(start_coords[1]))
    end_pt = (float(end_coords[0]), float(end_coords[1]))

    scale_info = get_route_scale_info(start_pt, end_pt, vehicle_mode=vehicle_mode)
    mode = scale_info["vehicle_mode"]
    tier = scale_info["tier"]
    margin_deg = scale_info["margin_deg"]
    network_type = scale_info["network_type"]
    custom_filter = scale_info["custom_filter"]
    cache_tol_m = scale_info["cache_tol_m"]

    # Hitung bounding box persegi panjang: OSMnx 2.x memakai urutan (west, south, east, north)
    south = min(start_pt[0], end_pt[0]) - margin_deg
    north = max(start_pt[0], end_pt[0]) + margin_deg
    west = min(start_pt[1], end_pt[1]) - margin_deg
    east = max(start_pt[1], end_pt[1]) + margin_deg
    bbox = (west, south, east, north)

    cache_folder = Path(cache_dir)
    cache_folder.mkdir(parents=True, exist_ok=True)
    cache_path = _make_bbox_cache_path(
        tier, mode, west, south, east, north, cache_dir=cache_dir
    )

    # 1. Cek file cache graf utama yang persis cocok terlebih dahulu
    if cache_path.exists():
        try:
            graph = ox.load_graphml(filepath=cache_path)
            cache_key = (str(cache_path.resolve()), cache_path.stat().st_mtime)
            _BBOX_INDEX[cache_key] = _get_graph_bbox(graph)
            # Gabungkan patch jalan lokal di memori (tanpa menimpa cache graf utama)
            graph, _ = _apply_local_patches(
                graph,
                start_pt,
                end_pt,
                tier=tier,
                vehicle_mode=mode,
                cache_dir=cache_dir,
            )
            return graph, "Cache Lokal"
        except Exception:
            pass

    # 2. Pindai cache lokal graf utama yang sesuai `vehicle_mode` & `tier` dan mencakup kedua titik
    cached_graph = _find_covering_cached_graph(
        start_pt,
        end_pt,
        tier=tier,
        vehicle_mode=mode,
        cache_dir=cache_dir,
        margin_m=cache_tol_m,
    )
    if cached_graph is not None:
        # Gabungkan patch jalan lokal di memori (tanpa menimpa cache graf utama)
        cached_graph, _ = _apply_local_patches(
            cached_graph,
            start_pt,
            end_pt,
            tier=tier,
            vehicle_mode=mode,
            cache_dir=cache_dir,
        )
        return cached_graph, "Cache Lokal"

    # 3. Ambil graf menggunakan ox.graph_from_bbox dengan 3-tier Overpass mirror fallback
    # Untuk skala intercity/national yang sudah difilter hanya jalan tol/raya utama,
    # naikkan sementara max_query_area_size agar OSMnx tidak memecah query menjadi
    # puluhan request kecil yang memicu rate-limit Overpass.
    def _fetch_bbox_graph():
        original_max_area = ox.settings.max_query_area_size
        try:
            if tier == "intercity":
                ox.settings.max_query_area_size = 50_000_000_000  # 50.000 km² (1 query)
            elif tier == "national":
                ox.settings.max_query_area_size = 500_000_000_000  # 500.000 km² (1 query)

            if custom_filter is not None:
                return ox.graph_from_bbox(
                    bbox=bbox,
                    network_type="all",
                    custom_filter=custom_filter,
                    simplify=True,
                )
            return ox.graph_from_bbox(
                bbox=bbox,
                network_type=network_type,
                simplify=True,
            )
        finally:
            ox.settings.max_query_area_size = original_max_area

    try:
        graph = _fetch_with_overpass_fallback(_fetch_bbox_graph)
    except requests.exceptions.RequestException as exc:
        print(f"[map_loader] RequestException final: {exc}", file=sys.stderr)
        raise _format_friendly_network_error(exc) from exc
    except (ValueError, TypeError) as exc:
        print(f"[map_loader] ValueError/TypeError: {exc}", file=sys.stderr)
        raise ValueError(
            "Tidak ditemukan jaringan jalan yang memadai di sekitar kedua lokasi tersebut."
        ) from exc
    except Exception as exc:
        print(f"[map_loader] Error final saat memuat peta ({tier}): {type(exc).__name__}: {exc}", file=sys.stderr)
        err_name = type(exc).__name__
        err_text = str(exc).lower()
        if any(
            k in err_text
            for k in ("timeout", "timed out", "429", "502", "503", "504", "overpass", "busy", "connection", "memory")
        ):
            raise _format_friendly_network_error(exc) from exc
        if "InsufficientResponse" in err_name or "EmptyOverpass" in err_name:
            raise ValueError(
                "Data jaringan jalan belum tersedia atau area terlalu luas untuk dimuat sekaligus."
            ) from exc
        raise RuntimeError(
            "Terjadi kendala saat menyiapkan peta perjalanan. Silakan coba lagi."
        ) from exc

    # 4. Ambil komponen terbesar dan simpan graf utama bersih ke cache (sebelum patch)
    largest = _extract_largest_component(graph)

    try:
        ox.save_graphml(largest, filepath=cache_path)
        cache_key = (str(cache_path.resolve()), cache_path.stat().st_mtime)
        _BBOX_INDEX[cache_key] = _get_graph_bbox(largest)
    except Exception as exc:
        print(f"[map_loader] Peringatan gagal menyimpan cache {cache_path}: {exc}", file=sys.stderr)

    # 5. Gabungkan patch jalan lokal di memori bila perlu (tanpa menimpa cache graf utama)
    largest, _ = _apply_local_patches(
        largest,
        start_pt,
        end_pt,
        tier=tier,
        vehicle_mode=mode,
        cache_dir=cache_dir,
    )

    return largest, "OpenStreetMap"


def load_map(place_query, cache_dir="data", network_type="drive"):
    """Memuat graf jaringan jalan OpenStreetMap berdasarkan nama wilayah (mode manual/preset)."""
    if not place_query or not place_query.strip():
        raise ValueError("Nama wilayah tidak boleh kosong.")

    clean_query = place_query.strip()
    cache_folder = Path(cache_dir)
    cache_folder.mkdir(parents=True, exist_ok=True)
    cache_path = _make_cache_path(clean_query, cache_dir=cache_dir, network_type=network_type)

    # 1. Cek cache lokal terlebih dahulu
    if cache_path.exists():
        try:
            graph = ox.load_graphml(filepath=cache_path)
            cache_key = (str(cache_path.resolve()), cache_path.stat().st_mtime)
            _BBOX_INDEX[cache_key] = _get_graph_bbox(graph)
            return graph, "Cache Lokal"
        except Exception as exc:
            raise RuntimeError(
                "Data peta tersimpan tidak dapat dibaca. Silakan coba muat ulang."
            ) from exc

    # 2. Ambil dari OpenStreetMap dengan 3-tier Overpass mirror fallback
    def _fetch_place():
        return ox.graph_from_place(
            clean_query,
            network_type=network_type,
            simplify=True,
        )

    try:
        graph = _fetch_with_overpass_fallback(_fetch_place)
    except requests.exceptions.RequestException as exc:
        print(f"[map_loader] RequestException load_map: {exc}", file=sys.stderr)
        raise _format_friendly_network_error(exc) from exc
    except (ValueError, TypeError) as exc:
        raise ValueError(
            f"Wilayah '{clean_query}' tidak ditemukan. Coba sertakan nama kota atau provinsi "
            "(contoh: 'Coblong, Bandung, West Java, Indonesia')."
        ) from exc
    except Exception as exc:
        print(f"[map_loader] Error load_map '{clean_query}': {type(exc).__name__}: {exc}", file=sys.stderr)
        err_name = type(exc).__name__
        err_text = str(exc).lower()
        if any(
            k in err_text
            for k in ("timeout", "timed out", "429", "502", "503", "504", "overpass", "busy", "connection", "memory")
        ):
            raise _format_friendly_network_error(exc) from exc
        if "InsufficientResponse" in err_name or "Geocod" in err_name:
            raise ValueError(
                f"Wilayah '{clean_query}' tidak ditemukan. Pastikan ejaan benar dan sertakan nama kota/provinsi."
            ) from exc
        raise RuntimeError(
            f"Gagal menyiapkan peta untuk wilayah '{clean_query}'. Silakan coba lagi."
        ) from exc

    # 3. Ambil komponen terbesar dan simpan ke disk
    largest = _extract_largest_component(graph)

    try:
        ox.save_graphml(largest, filepath=cache_path)
        cache_key = (str(cache_path.resolve()), cache_path.stat().st_mtime)
        _BBOX_INDEX[cache_key] = _get_graph_bbox(largest)
    except Exception:
        pass

    return largest, "OpenStreetMap"


def get_nearest_node(graph, lat, lon):
    """Mencari ID node terdekat pada graf dari koordinat `(lat, lon)`."""
    node_id = ox.distance.nearest_nodes(graph, X=lon, Y=lat)
    return node_id.item() if hasattr(node_id, "item") else node_id


def _sq_dist(p1, p2):
    """Menghitung kuadrat jarak koordinat `(lat, lon)` untuk pengecekan orientasi segmen."""
    return (p1[0] - p2[0]) ** 2 + (p1[1] - p2[1]) ** 2


def get_path_coords(graph, path):
    """Mengonversi `path` menjadi daftar koordinat `(lat, lon)` yang mengikuti lekukan jalan nyata.

    Untuk setiap segmen `(u, v)`:
    - Memilih edge dengan `length` terkecil (konsisten dengan algoritma Dijkstra).
    - Jika edge memiliki atribut `"geometry"` (Shapely `LineString`), mengekstrak seluruh
      titik kurva dengan urutan dibalik menjadi `(lat, lon)` serta memastikan orientasinya
      mengarah dari `u` ke `v`.
    - Jika tidak memiliki `"geometry"`, memakai koordinat langsung node `u` dan `v`.
    - Menghindari duplikasi titik yang berurutan.
    """
    if not path:
        return []

    if len(path) == 1:
        node_data = graph.nodes[path[0]]
        return [(float(node_data["y"]), float(node_data["x"]))]

    coords = []

    for i in range(len(path) - 1):
        u, v = path[i], path[i + 1]
        u_coord = (float(graph.nodes[u]["y"]), float(graph.nodes[u]["x"]))
        v_coord = (float(graph.nodes[v]["y"]), float(graph.nodes[v]["x"]))

        attrs = _select_best_edge_attrs(graph, u, v, weight="length")
        geom = attrs.get("geometry")

        # Tangani kasus geometry masih berupa string WKT
        if isinstance(geom, str):
            try:
                geom = shapely_wkt.loads(geom)
            except Exception:
                geom = None

        seg_points = []
        if geom is not None and hasattr(geom, "coords"):
            # Shapely menyimpan (lon, lat); balik menjadi (lat, lon) untuk Folium
            seg_points = [(float(lat), float(lon)) for lon, lat in geom.coords]

            # Pastikan orientasi segmen mengarah dari node u ke node v
            if len(seg_points) >= 2:
                dist_forward = _sq_dist(seg_points[0], u_coord) + _sq_dist(seg_points[-1], v_coord)
                dist_reverse = _sq_dist(seg_points[0], v_coord) + _sq_dist(seg_points[-1], u_coord)
                if dist_reverse < dist_forward:
                    seg_points.reverse()

        if not seg_points:
            seg_points = [u_coord, v_coord]

        # Tambahkan titik segmen tanpa menduplikasi titik berurutan
        for pt in seg_points:
            if not coords or (
                abs(coords[-1][0] - pt[0]) > 1e-9 or abs(coords[-1][1] - pt[1]) > 1e-9
            ):
                coords.append(pt)

    return coords


def _select_best_edge_attrs(graph, u, v, weight="length"):
    """Mengambil kamus atribut dari edge dengan bobot terkecil antara node u dan v."""
    edge_data = graph.get_edge_data(u, v)
    if edge_data is None:
        return {}

    if graph.is_multigraph():
        best_attrs = None
        best_weight = float("inf")
        for attrs in edge_data.values():
            raw_w = attrs.get(weight, 1.0)
            w = 1.0 if raw_w is None else float(raw_w)
            if w < best_weight:
                best_weight = w
                best_attrs = attrs
        return best_attrs or {}

    return edge_data


def get_route_streets(graph, path):
    """Mengambil urutan nama jalan unik yang dilalui sepanjang `path`."""
    streets = []

    for i in range(len(path) - 1):
        attrs = _select_best_edge_attrs(graph, path[i], path[i + 1], weight="length")
        raw_name = attrs.get("name")

        if raw_name is None:
            continue

        candidates = raw_name if isinstance(raw_name, list) else [raw_name]

        for item in candidates:
            if item is None:
                continue
            if isinstance(item, float) and math.isnan(item):
                continue

            name_str = str(item).strip()
            if not name_str or name_str.lower() == "nan":
                continue

            if not streets or streets[-1] != name_str:
                streets.append(name_str)

    return streets


def get_graph_stats(graph):
    """Menghitung statistik dasar graf jalan: jumlah node (V), edge (E), dan pusat peta."""
    num_nodes = graph.number_of_nodes()
    num_edges = graph.number_of_edges()

    if num_nodes == 0:
        return {
            "nodes": 0,
            "edges": 0,
            "center_lat": -6.9175,
            "center_lon": 107.6191,
        }

    lats = [float(data["y"]) for _, data in graph.nodes(data=True)]
    lons = [float(data["x"]) for _, data in graph.nodes(data=True)]

    return {
        "nodes": num_nodes,
        "edges": num_edges,
        "center_lat": sum(lats) / num_nodes,
        "center_lon": sum(lons) / num_nodes,
    }
