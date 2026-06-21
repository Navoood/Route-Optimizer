import pandas as pd
from fastapi import FastAPI, UploadFile, File, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Dict, Any
import requests

from config import LOCAL_OSRM_URL, FALLBACK_OSRM_URL
from database import init_db, get_db, ErrorLog, GeocodingCache
from geocoder import GoogleMapsGeocoder, geocode_address
from optimizer import optimize_route

# Initialize FastAPI app
app = FastAPI(title="Vehicle Routing & Logistics Backend")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # For local development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize SQLite database on startup
@app.on_event("startup")
def startup_event():
    init_db()

@app.get("/")
def read_root():
    return {"status": "running", "service": "Logistics Route Optimization Platform"}

@app.post("/upload")
async def upload_file(file: UploadFile = File(...), db: Session = Depends(get_db)):
    filename = file.filename
    try:
        if filename.endswith(".csv"):
            df = pd.read_csv(file.file)
        elif filename.endswith((".xls", ".xlsx")):
            df = pd.read_excel(file.file)
        else:
            raise HTTPException(status_code=400, detail="Invalid file type. Please upload Excel or CSV.")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse file: {str(e)}")

    # Standardize column headers
    df.columns = [str(c).strip() for c in df.columns]
    
    # Required columns mapping (fuzzy match)
    required_cols = {
        "customer_name": ["customer name", "name", "customer_name", "customername"],
        "mobile_number": ["mobile number", "mobile", "phone", "phone number", "mobile_number", "mobilenumber"],
        "address": ["address", "full address", "cust_address", "location"],
        "pin_code": ["pin code", "pincode", "pin", "zip", "pin_code"],
        "route_id": ["route id", "routeid", "route", "route_id", "route_no"]
    }
    
    # Optional columns
    optional_cols = {
        "apartment_name": ["apartment name", "apartment", "apt name", "building", "apartment_name", "apartmentname"],
        "invoice_number": ["invoice number", "invoice", "invoice no", "inv no", "invoice_number", "invoicenumber"]
    }
    
    col_mapping = {}
    for standard_name, possible_names in required_cols.items():
        found = False
        for col in df.columns:
            if col.lower() in possible_names:
                col_mapping[standard_name] = col
                found = True
                break
        if not found:
            raise HTTPException(
                status_code=400, 
                detail=f"Missing required column: '{standard_name.replace('_', ' ').title()}'. "
                       f"Please ensure it matches one of: {possible_names}"
            )
            
    for standard_name, possible_names in optional_cols.items():
        for col in df.columns:
            if col.lower() in possible_names:
                col_mapping[standard_name] = col
                break

    stops = []
    errors_logged = []
    
    # Use one geocoder instance across the upload to speed up processing
    geocoder = GoogleMapsGeocoder()
    
    try:
        # Convert all NaN values to None for python compatibility
        df = df.where(pd.notnull(df), None)
        
        for idx, row in df.iterrows():
            name = str(row[col_mapping["customer_name"]]).strip() if row[col_mapping["customer_name"]] else "Unknown Customer"
            mobile = str(row[col_mapping["mobile_number"]]).strip() if row[col_mapping["mobile_number"]] else "-"
            address = str(row[col_mapping["address"]]).strip() if row[col_mapping["address"]] else ""
            pin = str(row[col_mapping["pin_code"]]).strip() if row[col_mapping["pin_code"]] else ""
            route_id = str(row[col_mapping["route_id"]]).strip() if row[col_mapping["route_id"]] else "Unassigned"
            
            # Formatting floats from excel (e.g. 560099.0 to 560099)
            if pin.endswith(".0"):
                pin = pin[:-2]
            if route_id.endswith(".0"):
                route_id = route_id[:-2]
            
            apt_name = None
            if "apartment_name" in col_mapping and row[col_mapping["apartment_name"]]:
                apt_name = str(row[col_mapping["apartment_name"]]).strip()
                
            inv_number = f"INV-{idx+1001}"
            if "invoice_number" in col_mapping and row[col_mapping["invoice_number"]]:
                inv_number = str(row[col_mapping["invoice_number"]]).strip()

            if not address:
                continue

            # Execute Geocoder
            lat, lon, is_bengaluru, error_msg = geocode_address(
                db=db,
                address=address,
                pin_code=pin,
                apartment_name=apt_name,
                geocoder_instance=geocoder
            )
            
            stop_info = {
                "id": idx,
                "customer_name": name,
                "mobile_number": mobile,
                "address": address,
                "pin_code": pin,
                "apartment_name": apt_name,
                "route_id": route_id,
                "invoice_number": inv_number,
                "latitude": lat,
                "longitude": lon,
                "is_bengaluru": is_bengaluru,
                "geocoding_error": error_msg
            }
            
            if error_msg:
                errors_logged.append({
                    "address": address,
                    "pin_code": pin,
                    "reason": error_msg
                })
                
            stops.append(stop_info)
    finally:
        geocoder.close()

    return {
        "stops": stops,
        "errors_logged": errors_logged,
        "unique_routes": sorted(list(set([s["route_id"] for s in stops])))
    }

class OptimizeRequest(BaseModel):
    stops: List[Dict[str, Any]]
    service_time_mins: int = 10

@app.post("/optimize/{route_id}")
async def optimize_route_endpoint(route_id: str, payload: OptimizeRequest):
    stops = payload.stops
    # Filter stops that have valid coordinates
    valid_stops = [s for s in stops if s.get("latitude") is not None and s.get("longitude") is not None]
    
    if not valid_stops:
        raise HTTPException(
            status_code=400, 
            detail=f"Route '{route_id}' has no stops with valid coordinates. Ensure geocoding succeeds first."
        )
        
    try:
        optimized_stops = optimize_route(valid_stops, payload.service_time_mins)
        return {
            "route_id": route_id,
            "stops": optimized_stops
        }
    except Exception as e:
        raise HTTPException(
            status_code=500, 
            detail=f"Optimization failed: {str(e)}"
        )

@app.get("/route-geometry")
async def get_route_geometry(coords: str):
    """
    Proxies coordinate routing requests to OSRM to prevent CORS/SSL issues in the frontend
    and handle OSRM local-to-public fallback.
    coords is a semicolon separated list of: lon,lat
    """
    path = f"/route/v1/driving/{coords}?overview=full&geometries=geojson"
    try:
        # Try local OSRM
        response = requests.get(f"{LOCAL_OSRM_URL}{path}", timeout=5)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"Local routing failed: {e}. Falling back to public OSRM...")
        try:
            # Try public fallback
            response = requests.get(f"{FALLBACK_OSRM_URL}{path}", timeout=15)
            response.raise_for_status()
            return response.json()
        except Exception as fallback_err:
            raise HTTPException(
                status_code=500, 
                detail=f"Failed to fetch route geometry from OSRM: {str(fallback_err)}"
            )

@app.get("/errors")
async def get_errors(db: Session = Depends(get_db)):
    errors = db.query(ErrorLog).order_by(ErrorLog.timestamp.desc()).limit(100).all()
    return errors

@app.get("/cache")
async def get_cache(db: Session = Depends(get_db)):
    cache_entries = db.query(GeocodingCache).all()
    return cache_entries

@app.post("/cache/clear")
async def clear_cache(db: Session = Depends(get_db)):
    db.query(GeocodingCache).delete()
    db.commit()
    return {"message": "Cache cleared successfully"}
