import os

# SQLite database configuration
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./routes_cache.db")

# OSRM endpoints
LOCAL_OSRM_URL = os.getenv("LOCAL_OSRM_URL", "http://localhost:5000")
FALLBACK_OSRM_URL = os.getenv("FALLBACK_OSRM_URL", "https://router.project-osrm.org")

# Warehouse details (Bommasandra Warehouse)
WAREHOUSE_LAT = 12.808481
WAREHOUSE_LON = 77.686739
WAREHOUSE_NAME = "Bommasandra Warehouse"

# Bengaluru bounding box constraints
BENGALURU_LAT_MIN = 12.7
BENGALURU_LAT_MAX = 13.2
BENGALURU_LON_MIN = 77.4
BENGALURU_LON_MAX = 77.8

# Selenium settings
SELENIUM_HEADLESS = True
SELENIUM_TIMEOUT = 15  # seconds
