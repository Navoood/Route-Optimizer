import os
import math
import sqlite3
import requests
from datetime import datetime
from pyroutelib3 import Router

DB_NAME = "routes_cache.db"
OSM_FILE = "bengaluru_map.osm"

# Average speed in Bengaluru traffic (30 km/h in m/s)
AVG_SPEED_M_S = 30.0 / 3.6 

# Bengaluru Bounding Box for OSM extract (Main routing corridor)
BBOX_URL = "http://overpass-api.de/api/map?bbox=77.50,12.80,77.75,13.10"

def init_routing_db():
    """Initializes SQLite cache for calculated route distances and geometries."""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    
    # Cache table for distances and durations between coordinate pairs
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS routing_cache (
            start_lat REAL,
            start_lon REAL,
            end_lat REAL,
            end_lon REAL,
            distance_m REAL,
            duration_s REAL,
            path_coords_json TEXT,
            PRIMARY KEY (start_lat, start_lon, end_lat, end_lon)
        )
    """)
    conn.commit()
    conn.close()

def download_osm_file(streamlit_placeholder=None):
    """Downloads a cropped OSM XML extract of Bengaluru containing only highways if not locally available."""
    if os.path.exists(OSM_FILE) and os.path.getsize(OSM_FILE) > 100000:
        return True

    msg = "Downloading Bengaluru OSM road network map (~30MB) from Overpass API..."
    if streamlit_placeholder:
        streamlit_placeholder.info(msg)
    print(msg)
    
    try:
        # Bounding box covering Lat 12.7 to 13.2, Lon 77.4 to 77.8
        bbox = "12.70,77.40,13.20,77.80"
        query = f"""[out:xml][timeout:180];
(
  way["highway"]({bbox});
  node(w);
);
out;"""
        
        headers = {"User-Agent": "LogisticsRoutingPlatform/1.0 (navod.tavari@desktop)"}
        overpass_url = "https://overpass-api.de/api/interpreter"
        response = requests.post(overpass_url, data={"data": query}, headers=headers, timeout=180)
        response.raise_for_status()
        
        with open(OSM_FILE, "w", encoding="utf-8") as f:
            f.write(response.text)
                    
        msg = "OSM Road network map file downloaded successfully!"
        if streamlit_placeholder:
            streamlit_placeholder.success(msg)
        print(msg)
        return True
    except Exception as e:
        error_msg = f"Failed to download OSM map: {e}. Fallback routing will be used."
        if streamlit_placeholder:
            streamlit_placeholder.warning(error_msg)
        print(error_msg)
        return False

# Global router instance, lazy-loaded
_router_instance = None

def get_router(streamlit_placeholder=None) -> Router | None:
    """Lazy loads and returns the pyroutelib3 Router instance."""
    global _router_instance
    if _router_instance is not None:
        return _router_instance
        
    if download_osm_file(streamlit_placeholder):
        try:
            msg = "Loading OSM map into memory (this runs once and takes 5-10s)..."
            if streamlit_placeholder:
                streamlit_placeholder.info(msg)
            print(msg)
            
            _router_instance = Router("car", OSM_FILE)
            
            msg = "OSM map loaded successfully!"
            if streamlit_placeholder:
                streamlit_placeholder.success(msg)
            print(msg)
            return _router_instance
        except Exception as e:
            print(f"Error initializing pyroutelib3 router: {e}. Deleting corrupted OSM file.")
            if os.path.exists(OSM_FILE):
                try:
                    os.remove(OSM_FILE)
                except Exception:
                    pass
            return None
    return None

def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculates the great-circle distance between two points in meters."""
    R = 6371000.0  # Earth's radius in meters
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    
    a = math.sin(delta_phi / 2.0)**2 + \
        math.cos(phi1) * math.cos(phi2) * \
        math.sin(delta_lambda / 2.0)**2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return R * c

def get_route(lat1: float, lon1: float, lat2: float, lon2: float, streamlit_placeholder=None, force_fallback: bool = False) -> tuple[float, float, list[tuple[float, float]]]:
    """
    Computes routing between two coordinate pairs:
    1. Checks the SQLite routing cache.
    2. Queries the local pyroutelib3 routing graph (skipped if force_fallback is True).
    3. Falls back to Haversine distance * winding factor (1.3) if offline map is missing or nodes are disconnected.
    Returns: (distance in meters, duration in seconds, list of path coordinates [lat, lon])
    """
    init_routing_db()
    
    # 1. Query SQLite Routing Cache
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT distance_m, duration_s, path_coords_json FROM routing_cache WHERE start_lat = ? AND start_lon = ? AND end_lat = ? AND end_lon = ?",
        (lat1, lon1, lat2, lon2)
    )
    cached = cursor.fetchone()
    if cached:
        conn.close()
        import json
        try:
            path_coords = json.loads(cached[2])
            return cached[0], cached[1], path_coords
        except Exception:
            pass

    # 2. Query Offline pyroutelib3 Graph
    distance_m = None
    duration_s = None
    path_coords = []
    
    if not force_fallback:
        router = get_router(streamlit_placeholder)
        if router:
            try:
                node1 = router.findNode(lat1, lon1)
                node2 = router.findNode(lat2, lon2)
                if node1 and node2:
                    status, path = router.doRoute(node1, node2)
                    if status == 'success' and len(path) > 1:
                        distance_m = 0.0
                        path_coords = []
                        
                        for idx, nid in enumerate(path):
                            lat_lon = router.nodeLatLon(nid)
                            path_coords.append([float(lat_lon[0]), float(lat_lon[1])])
                            
                            if idx > 0:
                                prev_lat_lon = router.nodeLatLon(path[idx - 1])
                                distance_m += router.distance(prev_lat_lon, lat_lon)
                                
                        duration_s = distance_m / AVG_SPEED_M_S
            except Exception as e:
                print(f"pyroutelib3 routing error: {e}")

    # 3. Fallback to Haversine (Great Circle) Winding Distance
    if distance_m is None:
        # Apply winding factor of 1.3 to estimate driving road network distance
        distance_m = haversine_distance(lat1, lon1, lat2, lon2) * 1.3
        duration_s = distance_m / AVG_SPEED_M_S
        path_coords = [[float(lat1), float(lon1)], [float(lat2), float(lon2)]]

    # Save to SQLite Cache
    import json
    path_coords_json = json.dumps(path_coords)
    try:
        cursor.execute(
            "INSERT OR REPLACE INTO routing_cache (start_lat, start_lon, end_lat, end_lon, distance_m, duration_s, path_coords_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (lat1, lon1, lat2, lon2, distance_m, duration_s, path_coords_json)
        )
        conn.commit()
    except Exception as e:
        print(f"Failed to cache route: {e}")
    finally:
        conn.close()
        
    return distance_m, duration_s, path_coords
