import re
import time
import urllib.parse
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager
from sqlalchemy.orm import Session
from database import GeocodingCache, ErrorLog
from config import (
    BENGALURU_LAT_MIN, BENGALURU_LAT_MAX, 
    BENGALURU_LON_MIN, BENGALURU_LON_MAX,
    SELENIUM_HEADLESS, SELENIUM_TIMEOUT
)

class GoogleMapsGeocoder:
    def __init__(self):
        self.driver = None

    def start_driver(self):
        if self.driver:
            return
        chrome_options = Options()
        if SELENIUM_HEADLESS:
            chrome_options.add_argument("--headless=new")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("window-size=1920,1080")
        
        # Hide Selenium footprint
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36")
        
        try:
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            
            # Remove navigator.webdriver property
            self.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
                "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
            })
        except Exception as e:
            print(f"Failed to start Selenium driver: {e}")
            raise e

    def close(self):
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None

    def search_address(self, query: str) -> tuple[float, float] | None:
        self.start_driver()
        encoded_query = urllib.parse.quote_plus(query)
        url = f"https://www.google.com/maps/search/{encoded_query}"
        
        try:
            self.driver.get(url)
            
            # Wait for coordinates in the URL
            pattern = re.compile(r"@(-?\d+\.\d+),(-?\d+\.\d+)")
            
            start_time = time.time()
            while time.time() - start_time < SELENIUM_TIMEOUT:
                current_url = self.driver.current_url
                
                # Check for Captcha / IP blocks
                if "sorry/index" in current_url or "captcha" in current_url.lower():
                    raise Exception("Google blocked request with CAPTCHA")
                
                # If we get coordinates from URL
                match = pattern.search(current_url)
                if match:
                    lat = float(match.group(1))
                    lon = float(match.group(2))
                    
                    # If we are on search results (list), click the first item
                    if "/search/" in current_url:
                        # Attempt to click first result link to get precise coordinate redirection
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
                
            # Fallback search of page source
            source = self.driver.page_source
            meta_match = re.search(r"maps\.google\.com/\?q=(-?\d+\.\d+),(-?\d+\.\d+)", source)
            if meta_match:
                return float(meta_match.group(1)), float(meta_match.group(2))
                
            return None
        except Exception as e:
            if "CAPTCHA" in str(e):
                raise e
            print(f"Error geocoding query '{query}': {e}")
            return None

def geocode_address(db: Session, address: str, pin_code: str, apartment_name: str = None, geocoder_instance: GoogleMapsGeocoder = None) -> tuple[float, float, bool, str | None]:
    """
    Geocodes an address. First queries the database cache.
    If it misses, it triggers a Selenium search.
    Returns: (latitude, longitude, is_bengaluru, error_message)
    """
    addr_clean = address.strip()
    pin_clean = pin_code.strip() if pin_code else ""
    
    # 1. Check SQLite Cache
    cached = db.query(GeocodingCache).filter(
        GeocodingCache.address == addr_clean,
        GeocodingCache.pin_code == pin_clean
    ).first()
    
    if cached:
        return cached.latitude, cached.longitude, cached.is_bengaluru, None

    # 2. Cache Miss: Run Headless Selenium
    should_close_geocoder = False
    if not geocoder_instance:
        geocoder_instance = GoogleMapsGeocoder()
        should_close_geocoder = True
        
    # Search hierarchy:
    # Option A: Apartment/Customer Name + Pin Code
    # Option B: Full Address + Pin Code
    queries = []
    if apartment_name and apartment_name.strip():
        queries.append(f"{apartment_name.strip()} {pin_clean}".strip())
    queries.append(f"{addr_clean} {pin_clean}".strip())
    
    latitude, longitude = None, None
    error_msg = None
    captcha_hit = False
    
    for q in queries:
        try:
            coords = geocoder_instance.search_address(q)
            if coords:
                latitude, longitude = coords
                break
        except Exception as e:
            if "CAPTCHA" in str(e):
                error_msg = "Google CAPTCHA or IP Blocked"
                captcha_hit = True
                break
            error_msg = str(e)
            
    if should_close_geocoder or captcha_hit:
        geocoder_instance.close()

    if latitude is not None and longitude is not None:
        # Check Bengaluru bounds
        is_bengaluru = (
            BENGALURU_LAT_MIN <= latitude <= BENGALURU_LAT_MAX and
            BENGALURU_LON_MIN <= longitude <= BENGALURU_LON_MAX
        )
        
        # Save to SQLite cache
        try:
            new_cache = GeocodingCache(
                address=addr_clean,
                pin_code=pin_clean,
                latitude=latitude,
                longitude=longitude,
                is_bengaluru=is_bengaluru
            )
            db.add(new_cache)
            db.commit()
        except Exception as cache_err:
            db.rollback()
            print(f"Error saving to cache: {cache_err}")
            
        return latitude, longitude, is_bengaluru, None
    else:
        # Save to error log
        reason = error_msg or "Address not found"
        try:
            new_error = ErrorLog(
                address=addr_clean,
                pin_code=pin_clean,
                error_reason=reason
            )
            db.add(new_error)
            db.commit()
        except Exception as log_err:
            db.rollback()
            print(f"Error saving error log: {log_err}")
            
        return None, None, False, reason
