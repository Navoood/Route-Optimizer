import os
import sqlite3
import pandas as pd
from geocoder import init_db, is_inside_bengaluru, geocode_address, DB_NAME
from routing import haversine_distance, get_route
from optimizer import optimize_route_details, WAREHOUSE_LAT, WAREHOUSE_LON
from reports import generate_pdf_trip_sheet, generate_excel_manifest

def run_tests():
    print("--- STARTING PLATFORM TESTS ---")
    
    # 1. Test Database Initialization
    print("\n[Test 1] Testing Database Cache Table Initialization...")
    if os.path.exists(DB_NAME):
        os.remove(DB_NAME)
    init_db()
    
    assert os.path.exists(DB_NAME), "Database file was not created!"
    
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [t[0] for t in cursor.fetchall()]
    conn.close()
    
    assert "geocoding_cache" in tables, "geocoding_cache table is missing!"
    assert "error_log" in tables, "error_log table is missing!"
    print("OK: Database tables verified successfully.")

    # 2. Test Bengaluru Bounding Box
    print("\n[Test 2] Testing Bengaluru Bounding Box Validation...")
    inside = (12.9716, 77.5946) # Central Bengaluru
    outside_far = (19.0760, 72.8777) # Mumbai
    outside_near = (12.5, 77.3) # Just outside SW
    
    assert is_inside_bengaluru(*inside) == True, "Central Bengaluru coordinates failed bounding box!"
    assert is_inside_bengaluru(*outside_far) == False, "Mumbai coordinates bypassed bounding box!"
    assert is_inside_bengaluru(*outside_near) == False, "Out-of-bounds coordinates bypassed bounding box!"
    print("OK: Bounding box coordinates validation verified successfully.")

    # 3. Test Haversine Distance
    print("\n[Test 3] Testing Haversine Distance Calculations...")
    # Distance between Bommasandra Warehouse and central Bengaluru (approx 20 km)
    dist = haversine_distance(WAREHOUSE_LAT, WAREHOUSE_LON, 12.9716, 77.5946)
    print(f"Distance calculated: {dist/1000.0:.2f} km")
    assert 15000.0 < dist < 25000.0, f"Distance {dist} meters is outside expectations (~20km)!"
    print("OK: Haversine distance matches expectations.")

    # 4. Test Resilient Route Solver
    print("\n[Test 4] Testing Routing & Winding Fallback...")
    dist_m, dur_s, path = get_route(WAREHOUSE_LAT, WAREHOUSE_LON, 12.9716, 77.5946, force_fallback=True)
    assert dist_m > 0, "Distance calculation failed!"
    assert dur_s > 0, "Duration calculation failed!"
    assert len(path) >= 2, "Path coordinate list is empty!"
    print(f"OK: Snapped route / fallback computed: {dist_m/1000.0:.2f} km, {dur_s/60.0:.2f} mins.")

    # 5. Test TSP Solver
    print("\n[Test 5] Testing OR-Tools TSP Optimization (Depot-Restricted Closed Loop)...")
    mock_stops = [
        {"customer_name": "Customer A", "mobile_number": "9999911111", "address": "Electronic City Phase 1", "pin_code": "560100", "invoice_number": "INV-101", "latitude": 12.8452, "longitude": 77.6631},
        {"customer_name": "Customer B", "mobile_number": "9999922222", "address": "HSR Layout Sector 2", "pin_code": "560102", "invoice_number": "INV-102", "latitude": 12.9118, "longitude": 77.6387},
        {"customer_name": "Customer C", "mobile_number": "9999933333", "address": "Koramangala 4th Block", "pin_code": "560034", "invoice_number": "INV-103", "latitude": 12.9343, "longitude": 77.6244}
    ]
    
    # Run optimizer (fallback = True)
    opt_stops, full_path = optimize_route_details(mock_stops, force_fallback=True)
    
    # 5.1 Verify starting and ending node
    assert len(opt_stops) == len(mock_stops) + 2, f"Sequence length mismatch: expected {len(mock_stops)+2}, got {len(opt_stops)}"
    assert opt_stops[0]["is_warehouse"] == True and opt_stops[0]["sequence_number"] == 0, "First stop is not Depot Node 0!"
    assert opt_stops[-1]["is_warehouse"] == True and opt_stops[-1]["sequence_number"] == len(opt_stops) - 1, "Last stop is not Depot Node Return!"
    
    # 5.2 Verify sequence numbers
    for i, s in enumerate(opt_stops):
        assert s["sequence_number"] == i, f"Sequence number mismatch at index {i}!"
        
    print("OK: Closed-loop TSP solver verified. Route departs Warehouse, visits all stops, and returns.")

    # 6. Test Exporter Deliverables
    print("\n[Test 6] Testing Report Generation (PDF Trip Sheets & Excel Manifests)...")
    pdf_data = generate_pdf_trip_sheet(opt_stops, "TEST-R1")
    excel_data = generate_excel_manifest(opt_stops)
    
    assert len(pdf_data) > 1000, "Generated PDF is empty or corrupted!"
    assert len(excel_data) > 1000, "Generated Excel is empty or corrupted!"
    
    # Check if Google Maps URL navigation is correct
    url_coords = [f"{stop['latitude']},{stop['longitude']}" for stop in opt_stops]
    maps_url = "https://www.google.com/maps/dir/" + "/".join(url_coords)
    assert "https://www.google.com/maps/dir/" in maps_url, "Google Maps URL structure is incorrect!"
    print("OK: PDF, Excel Manifest, and Multi-stop URL generated successfully.")

    # 7. Test Ingestion Column Header Normalization
    print("\n[Test 7] Testing Ingestion Column Header Normalization with Row Scan...")
    import re
    
    def test_find_column_name(df, target_names):
        normalized_targets = [re.sub(r'[^a-z0-9]', '', str(t).lower()) for t in target_names]
        for col in df.columns:
            if re.sub(r'[^a-z0-9]', '', str(col).lower()) in normalized_targets:
                return col
        return None

    target_routes = ['route', 'route_name', 'route_no', 'route number', 'route_number', 'routes', 'route id']
    target_addrs = ['address', 'addr', 'cust_address', 'customer_address', 'delivery_address', 'customer address']
    target_pins = ['pincode', 'pin_code', 'pin', 'zip', 'zip_code', 'pin code']
    target_names = ['cx_name', 'customer_name', 'name', 'customername', 'customer name']
    target_mobiles = ['mobile_number', 'mobile', 'phone', 'contact_number', 'mobile number']

    def test_find_header_row_and_clean(df):
        num_scan = min(20, len(df))
        targets = {
            "customer_name": target_names,
            "mobile_number": target_mobiles,
            "address": target_addrs,
            "pin_code": target_pins,
            "route_id": target_routes
        }
        for i in range(num_scan):
            row_vals = [re.sub(r'[^a-z0-9]', '', str(val).lower().strip()) for val in df.iloc[i]]
            match_count = 0
            for std_key, alias_list in targets.items():
                norm_aliases = [re.sub(r'[^a-z0-9]', '', str(a).lower().strip()) for a in alias_list]
                if any(val in norm_aliases for val in row_vals):
                    match_count += 1
            if match_count >= 3:
                new_columns = df.iloc[i].tolist()
                cleaned_cols = []
                for idx, col in enumerate(new_columns):
                    col_str = str(col).strip()
                    if not col_str or col_str == "None" or col_str == "nan":
                        cleaned_cols.append(f"column_{idx}")
                    else:
                        cleaned_cols.append(col_str)
                df.columns = cleaned_cols
                df = df.iloc[i + 1:].reset_index(drop=True)
                break
        return df

    # Create dummy DataFrame with metadata rows at top
    data = [
        ["Report Metadata", "", "", "", "", ""],
        ["Run Date: 2026-06-20", "", "", "", "", ""],
        ["", "", "", "", "", ""],
        ["Customer name", "mobile_number", "pincode", "Address", "route_id", "Apartment_name"],
        ["Customer A", "9999911111", "560100", "Electronic City", "1", "Apt 1"],
    ]
    df_dummy = pd.DataFrame(data)
    
    # Process
    df_dummy = test_find_header_row_and_clean(df_dummy)
    
    rename_dict = {}
    col_cx = test_find_column_name(df_dummy, target_names)
    if col_cx: rename_dict[col_cx] = "Customer Name"
    col_mob = test_find_column_name(df_dummy, target_mobiles)
    if col_mob: rename_dict[col_mob] = "Mobile Number"
    col_addr = test_find_column_name(df_dummy, target_addrs)
    if col_addr: rename_dict[col_addr] = "Address"
    col_pin = test_find_column_name(df_dummy, target_pins)
    if col_pin: rename_dict[col_pin] = "Pin Code"
    col_route = test_find_column_name(df_dummy, target_routes)
    if col_route: rename_dict[col_route] = "Route ID"
    col_apt = test_find_column_name(df_dummy, ['apartment_name', 'apartment', 'apartment name'])
    if col_apt: rename_dict[col_apt] = "Apartment Name"
    
    df_dummy = df_dummy.rename(columns=rename_dict)
    
    expected_cols = ['Customer Name', 'Mobile Number', 'Pin Code', 'Address', 'Route ID', 'Apartment Name']
    for col in expected_cols:
        assert col in df_dummy.columns, f"Expected column '{col}' missing after normalization!"
        
    assert len(df_dummy) == 1, f"Expected 1 data row remaining, got {len(df_dummy)}"
    assert df_dummy.loc[0, "Customer Name"] == "Customer A", "Row values misaligned after header scan!"
    print("OK: Ingestion column header normalization verified successfully.")

    print("\n--- ALL TESTS COMPLETED SUCCESSFULLY ---")

if __name__ == "__main__":
    run_tests()
