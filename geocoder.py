import os
import re
import time
import sqlite3
import urllib.parse
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager

# Bounding Box for Bengaluru, India
BENGALURU_LAT_MIN = 12.7
BENGALURU_LAT_MAX = 13.2
BENGALURU_LON_MIN = 77.4
BENGALURU_LON_MAX = 77.8

DB_NAME = "routes_cache.db"

def init_db():
    """Initializes SQLite database tables for caching and error logging."""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    
    # Create Cache Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS geocoding_cache (
            address TEXT,
            pin_code TEXT,
            latitude REAL,
            longitude REAL,
            is_bengaluru INTEGER,
            created_at TEXT,
            PRIMARY KEY (address, pin_code)
        )
    """)
    
    # Create Error Log Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS error_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            address TEXT,
            pin_code TEXT,
            error_reason TEXT,
            timestamp TEXT
        )
    """)
    
    conn.commit()
    conn.close()

class SeleniumGeocoder:
    def __init__(self):
        self.driver = None

    def start_driver(self):
        """Starts a headless Selenium Chrome instance."""
        if self.driver:
            return
        
        chrome_options = Options()
        chrome_options.add_argument("--headless=new")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("window-size=1920,1080")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36")
        
        try:
            # Automatic driver installation under user scope
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            
            # Hide navigator.webdriver
            self.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
                "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
            })
        except Exception as e:
            print(f"Failed to start Selenium Chrome Driver: {e}")
            raise e

    def close(self):
        """Closes the Selenium browser driver."""
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None

    def get_coordinates(self, query: str, timeout: int = 15) -> tuple[float, float] | None:
        """Navigates to Google Maps and extracts latitude and longitude from the redirected URL."""
        self.start_driver()
        encoded_query = urllib.parse.quote_plus(query)
        url = f"https://www.google.com/maps/search/{encoded_query}"
        
        try:
            self.driver.get(url)
            pattern = re.compile(r"@(-?\d+\.\d+),(-?\d+\.\d+)")
            
            start_time = time.time()
            while time.time() - start_time < timeout:
                current_url = self.driver.current_url
                
                # Check for Captchas
                if "sorry/index" in current_url or "captcha" in current_url.lower():
                    raise Exception("Google CAPTCHA / Bot Detection triggered.")
                
                match = pattern.search(current_url)
                if match:
                    lat = float(match.group(1))
                    lon = float(match.group(2))
                    
                    # If it's a search result list, try clicking the first match
                    if "/search/" in current_url:
                        links = self.driver.find_elements(By.CSS_SELECTOR, "a[href*='/maps/place/']")
                        if links:
                            try:
                                links[0].click()
                                time.sleep(2)
                                continue
                            except Exception:
                                pass
                    return lat, lon
                
                time.sleep(0.5)
                
            # Fallback search inside page HTML source
            source = self.driver.page_source
            meta_match = re.search(r"maps\.google\.com/\?q=(-?\d+\.\d+),(-?\d+\.\d+)", source)
            if meta_match:
                return float(meta_match.group(1)), float(meta_match.group(2))
                
            return None
        except Exception as e:
            if "CAPTCHA" in str(e):
                raise e
            print(f"Error scraping query '{query}': {e}")
            return None

def is_inside_bengaluru(lat: float, lon: float) -> bool:
    """Checks if coordinates lie within the Bengaluru bounding box."""
    return (
        BENGALURU_LAT_MIN <= lat <= BENGALURU_LAT_MAX and
        BENGALURU_LON_MIN <= lon <= BENGALURU_LON_MAX
    )

def geocode_address(address: str, pin_code: str, apartment_name: str = None, geocoder: SeleniumGeocoder = None) -> tuple[float | None, float | None, bool, str | None]:
    """
    Geocodes an address:
    1. Normalizes fields and checks SQLite cache first.
    2. Fallbacks to Google Maps via headless Selenium.
    3. Handles CAPTCHAs and logs errors into SQLite error_log.
    """
    init_db()
    
    addr_clean = address.strip()
    pin_clean = pin_code.strip() if pin_code else ""
    
    # Check SQLite Cache
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT latitude, longitude, is_bengaluru FROM geocoding_cache WHERE address = ? AND pin_code = ?",
        (addr_clean, pin_clean)
    )
    cached = cursor.fetchone()
    
    if cached:
        conn.close()
        # Return lat, lon, is_bengaluru, error_message (None)
        return cached[0], cached[1], bool(cached[2]), None

    # Cache Miss: Run Headless Selenium Scraper
    should_close_geocoder = False
    if geocoder is None:
        geocoder = SeleniumGeocoder()
        should_close_geocoder = True
        
    queries = []
    # Search hierarchy:
    # 1. Apartment/Customer Name + Pin Code
    # 2. Full Address + Pin Code
    if apartment_name and apartment_name.strip():
        queries.append(f"{apartment_name.strip()} {pin_clean}".strip())
    queries.append(f"{addr_clean} {pin_clean}".strip())
    
    latitude, longitude = None, None
    error_msg = None
    captcha_hit = False
    
    for q in queries:
        try:
            coords = geocoder.get_coordinates(q)
            if coords:
                latitude, longitude = coords
                break
        except Exception as e:
            if "CAPTCHA" in str(e):
                error_msg = "Google CAPTCHA Blocked"
                captcha_hit = True
                break
            error_msg = str(e)
            
    if should_close_geocoder or captcha_hit:
        geocoder.close()

    if latitude is not None and longitude is not None:
        is_beng = 1 if is_inside_bengaluru(latitude, longitude) else 0
        
        # Write to Cache
        try:
            cursor.execute(
                "INSERT OR REPLACE INTO geocoding_cache (address, pin_code, latitude, longitude, is_bengaluru, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (addr_clean, pin_clean, latitude, longitude, is_beng, datetime.now().isoformat())
            )
            conn.commit()
        except Exception as e:
            print(f"Failed to cache coordinate: {e}")
        finally:
            conn.close()
            
        return latitude, longitude, bool(is_beng), None
    else:
        # Save to error log
        reason = error_msg or "Address not found on Google Maps"
        try:
            cursor.execute(
                "INSERT INTO error_log (address, pin_code, error_reason, timestamp) VALUES (?, ?, ?, ?)",
                (addr_clean, pin_clean, reason, datetime.now().isoformat())
            )
            conn.commit()
        except Exception as e:
            print(f"Failed to save error log: {e}")
        finally:
            conn.close()
            
        return None, None, False, reason
