import os
import sqlite3
import pandas as pd
import streamlit as st
import folium
from streamlit_folium import st_folium
from datetime import datetime

# Import logistics modules
from geocoder import geocode_address, SeleniumGeocoder, DB_NAME, is_inside_bengaluru
from routing import get_router
from optimizer import optimize_route_details, WAREHOUSE_LAT, WAREHOUSE_LON
from reports import generate_pdf_trip_sheet, generate_excel_manifest

# Set Streamlit Page Config
st.set_page_config(
    page_title="Bengaluru Routing & Logistics Platform",
    page_icon="🚚",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom dynamic styling block (Light/Dark Mode toggle)
is_dark_mode = st.sidebar.toggle("🌙 Dark Mode", value=False)

if is_dark_mode:
    st.markdown("""
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;700&display=swap');
            
            html, body, [class*="css"], .stApp {
                font-family: 'Outfit', sans-serif;
                background-color: #0E1117 !important;
                color: #FFFFFF !important;
            }
            
            h1, h2, h3, h4, h5, h6, p, label, .stMarkdown, span, div, li, [data-testid="stHeader"] {
                color: #FFFFFF !important;
            }
            
            [data-testid="stSidebar"] {
                background-color: #161B22 !important;
                border-right: 1px solid #30363D !important;
            }
            
            [data-testid="stSidebar"] * {
                color: #FFFFFF !important;
            }
            
            .metric-card {
                background: #1F2937 !important;
                border-radius: 6px;
                padding: 1.2rem;
                box-shadow: none !important;
                border: none !important;
                text-align: center;
            }
            
            .metric-value {
                font-size: 1.8rem;
                font-weight: 700;
                color: #3B82F6 !important;
            }
            
            .metric-label {
                font-size: 0.8rem;
                color: #9CA3AF !important;
                text-transform: uppercase;
                letter-spacing: 0.05em;
                margin-top: 0.2rem;
            }
            
            .route-text-card {
                color: #FFFFFF !important;
                font-size: 0.95rem;
                padding: 0.75rem 0;
                border-bottom: 1px solid #30363D;
            }
            
            .badge-unprocessed {
                background-color: #3B82F6 !important;
                color: white !important;
                padding: 2px 8px;
                border-radius: 4px;
                font-size: 0.75rem;
                font-weight: 600;
                display: inline-block;
                margin-left: 8px;
            }
            
            .badge-optimized {
                background-color: #10B981 !important;
                color: white !important;
                padding: 2px 8px;
                border-radius: 4px;
                font-size: 0.75rem;
                font-weight: 600;
                display: inline-block;
                margin-left: 8px;
            }
            
            .flag-box-outside {
                background-color: #2D1D1D !important;
                border-left: 4px solid #EF4444 !important;
                color: #F87171 !important;
                padding: 0.5rem 1rem;
                border-radius: 4px;
                margin: 0.25rem 0;
                font-size: 0.85rem;
            }
            
            /* Transparent containers for Streamlit elements to integrate with dark mode */
            [data-testid="stExpander"], [data-testid="stForm"], .element-container {
                background-color: transparent !important;
            }
        </style>
    """, unsafe_allow_html=True)
else:
    st.markdown("""
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;700&display=swap');
            
            html, body, [class*="css"], .stApp {
                font-family: 'Outfit', sans-serif;
                background-color: #FFFFFF !important;
                color: #1F2937 !important;
            }
            
            h1, h2, h3, h4, h5, h6, p, label, .stMarkdown, span, div, li, [data-testid="stHeader"] {
                color: #1F2937 !important;
            }
            
            [data-testid="stSidebar"] {
                background-color: #F3F4F6 !important;
                border-right: 1px solid #E5E7EB !important;
            }
            
            [data-testid="stSidebar"] * {
                color: #1F2937 !important;
            }
            
            .metric-card {
                background: #F9FAFB !important;
                border-radius: 6px;
                padding: 1.2rem;
                box-shadow: none !important;
                border: none !important;
                text-align: center;
            }
            
            .metric-value {
                font-size: 1.8rem;
                font-weight: 700;
                color: #1F2937 !important;
            }
            
            .metric-label {
                font-size: 0.8rem;
                color: #4B5563 !important;
                text-transform: uppercase;
                letter-spacing: 0.05em;
                margin-top: 0.2rem;
            }
            
            .route-text-card {
                color: #1F2937 !important;
                font-size: 0.95rem;
                padding: 0.75rem 0;
                border-bottom: 1px solid #E5E7EB;
            }
            
            .badge-unprocessed {
                background-color: #2563EB !important;
                color: white !important;
                padding: 2px 8px;
                border-radius: 4px;
                font-size: 0.75rem;
                font-weight: 600;
                display: inline-block;
                margin-left: 8px;
            }
            
            .badge-optimized {
                background-color: #10B981 !important;
                color: white !important;
                padding: 2px 8px;
                border-radius: 4px;
                font-size: 0.75rem;
                font-weight: 600;
                display: inline-block;
                margin-left: 8px;
            }
            
            .flag-box-outside {
                background-color: #FEE2E2 !important;
                border-left: 4px solid #EF4444 !important;
                color: #991B1B !important;
                padding: 0.5rem 1rem;
                border-radius: 4px;
                margin: 0.25rem 0;
                font-size: 0.85rem;
            }
        </style>
    """, unsafe_allow_html=True)

# Main Application Title
st.title("🚚 Project Zero-API Logistics")
st.caption("Offline Route Selection Dashboard & Road Snap Logistics Solver")

# Sidebar configurations
with st.sidebar:
    st.markdown("### ⚙️ System Settings")
    
    # Depot configuration (Fixed at Bommasandra)
    st.info(f"**Bommasandra Depot Coordinates:**\nLat: {WAREHOUSE_LAT}, Lon: {WAREHOUSE_LON}")
    
    routing_mode = st.selectbox(
        "Routing Mode",
        ["Haversine Road-Estimate (Fast)", "Offline OSM Road Network (Detailed)"]
    )
    
    st.markdown("---")
    st.markdown("### 🗄️ Cache Management")
    
    # SQLite cache stats
    if os.path.exists(DB_NAME):
        try:
            conn = sqlite3.connect(DB_NAME)
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM geocoding_cache")
            geocoded_count = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM routing_cache")
            routing_count = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM error_log")
            error_count = cursor.fetchone()[0]
            conn.close()
        except Exception:
            geocoded_count = routing_count = error_count = 0
    else:
        geocoded_count = routing_count = error_count = 0
        
    st.write(f"📍 Cached Geolocations: `{geocoded_count}`")
    st.write(f"🗺️ Cached Road Segments: `{routing_count}`")
    st.write(f"⚠️ Logged Errors: `{error_count}`")
    
    # Cache clear action
    if st.button("Delete Cache Data", type="secondary"):
        if os.path.exists(DB_NAME):
            try:
                os.remove(DB_NAME)
                st.session_state.raw_df = None
                st.session_state.geocoded_routes = {}
                st.success("Database cache deleted successfully!")
                st.rerun()
            except Exception as e:
                st.error(f"Failed to delete DB: {e}")
        else:
            st.info("No cache database found.")

# Session state initialization
if "raw_df" not in st.session_state:
    st.session_state.raw_df = None
if "geocoded_routes" not in st.session_state:
    st.session_state.geocoded_routes = {} # Cache of {route_id: (optimized_stops, path_coords)}

# ----------------------------------------------------
# Robust Column Mapping Utility Functions
# ----------------------------------------------------
import re

def find_column_name(df, target_names):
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

def find_header_row_and_clean(df):
    """
    Scans the first 20 rows of the uploaded Excel sheet to locate the actual header row
    and drops the blank/metadata rows above it.
    """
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
                
        # If at least 3 main targets are found, treat this row as the header row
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

# Step 1: Upload manifest file
with st.container():
    st.markdown("### 📂 Ingest Manifest Excel / CSV")
    uploaded_file = st.file_uploader("Upload customer dispatch manifest sheet (CSV, XLSX, XLS)", type=["csv", "xlsx", "xls"])

if uploaded_file is not None:
    try:
        df = None
        
        # 1. Handle CSVs with auto-delimiter detection
        if uploaded_file.name.endswith(".csv"):
            df = pd.read_csv(uploaded_file, sep=None, engine='python')
            df = find_header_row_and_clean(df)
            
        # 2. Handle Excel by scanning ALL sheets like the legacy app
        else:
            xl = pd.ExcelFile(uploaded_file)
            for sheet_name in xl.sheet_names:
                temp_df = xl.parse(sheet_name)
                temp_df = find_header_row_and_clean(temp_df)
                
                # If this sheet has our core columns, lock it in and stop searching
                if find_column_name(temp_df, target_routes) and find_column_name(temp_df, target_names):
                    df = temp_df
                    break
                    
            # Fallback if no perfect match was found
            if df is None:
                df = xl.parse(xl.sheet_names[0])
                df = find_header_row_and_clean(df)

        # 3. Rename columns using regex targets
        rename_dict = {}
        
        col_cx = find_column_name(df, target_names)
        if col_cx: rename_dict[col_cx] = "Customer Name"
            
        col_mob = find_column_name(df, target_mobiles)
        if col_mob: rename_dict[col_mob] = "Mobile Number"
            
        col_addr = find_column_name(df, target_addrs)
        if col_addr: rename_dict[col_addr] = "Address"
            
        col_pin = find_column_name(df, target_pins)
        if col_pin: rename_dict[col_pin] = "Pin Code"
            
        col_route = find_column_name(df, target_routes)
        if col_route: rename_dict[col_route] = "Route ID"
            
        # Keep apartment and invoice mappings if they exist
        col_apt = find_column_name(df, ['apartment_name', 'apartment', 'apt name', 'building', 'apartmentname', 'apartment name'])
        if col_apt: rename_dict[col_apt] = "Apartment Name"
            
        col_inv = find_column_name(df, ['invoice_number', 'invoice', 'invoice no', 'inv no', 'invoicenumber', 'invoice number'])
        if col_inv: rename_dict[col_inv] = "Invoice Number"

        df = df.rename(columns=rename_dict)
        
        required_targets = ['Customer Name', 'Mobile Number', 'Address', 'Pin Code', 'Route ID']
        missing_cols = [col for col in required_targets if col not in df.columns]

        if missing_cols:
            st.error(f"Missing required columns in upload sheet: {', '.join(missing_cols)}")
            
            # THE SAFETY NET: If it fails again, this tells us exactly what the computer is seeing.
            with st.expander("🛠️ Debug: Click here to see what data the app actually read"):
                st.write("Raw columns found by Pandas:", df.columns.tolist())
                st.write("First 3 rows of data:")
                st.dataframe(df.head(3))
        else:
            # Clean dataframe: replace NaNs with None
            df = df.where(pd.notnull(df), None)
            
            # Save raw DataFrame to session state (no eager geocoding)
            if st.session_state.raw_df is None or len(df) != len(st.session_state.raw_df):
                st.session_state.raw_df = df
                st.session_state.geocoded_routes = {} # Reset cached route optimizations on new file
                st.success(f"Successfully parsed {len(df)} deliveries.")
                st.rerun()
    except Exception as e:
        st.error(f"Failed to parse file: {e}")

# Step 2: Display Route Selection Dashboard
if st.session_state.raw_df is not None:
    raw_df = st.session_state.raw_df
    
    # Extract unique values from Route ID
    route_ids = [str(r) for r in raw_df["Route ID"].unique() if r is not None and str(r).strip() != ""]
    route_ids = sorted(route_ids)
    
    with st.container():
        st.markdown("---")
        st.markdown("### 🔀 Route Selection Dashboard")
        
        # Render Route Cards
        cols_per_row = 4
        for idx in range(0, len(route_ids), cols_per_row):
            row_routes = route_ids[idx:idx+cols_per_row]
            cols = st.columns(cols_per_row)
            for c_idx, r_id in enumerate(row_routes):
                stops_count = len(raw_df[raw_df["Route ID"].astype(str) == r_id])
                
                # Badge status
                status_badge = "⏳ Unprocessed"
                if r_id in st.session_state.geocoded_routes:
                    status_badge = "✅ Optimized"
                    
                badge_class = "badge-optimized" if r_id in st.session_state.geocoded_routes else "badge-unprocessed"
                
                with cols[c_idx]:
                    st.markdown(f"""
                        <div class="route-text-card">
                            <span><b>Route: {r_id}</b> | {stops_count} Stops</span>
                            <span class="{badge_class}">{status_badge}</span>
                        </div>
                    """, unsafe_allow_html=True)
                    
        # Select route dropdown
        selected_route_id = st.selectbox("Select Route ID to View and Optimize", route_ids)
    
    # Filter stops for the selected route
    route_df = raw_df[raw_df["Route ID"].astype(str) == selected_route_id].copy()
    is_processed = selected_route_id in st.session_state.geocoded_routes
    
    # Step 3: Targeted Geocoding & Optimization
    if not is_processed:
        st.info(f"Route '{selected_route_id}' has not been geocoded yet. Click the button below to process its {len(route_df)} stops.")
        
        if st.button("⚡ Geocode and Optimize Selected Route", type="primary"):
            with st.status(f"Processing Route '{selected_route_id}'...") as status:
                geocoded_stops = []
                errors_count = 0
                
                # Start Selenium Geocoding loop ONLY for selected route ID
                status.update(label="Starting headless Selenium driver...")
                geocoder = SeleniumGeocoder()
                
                progress_bar = st.progress(0)
                status_text = st.empty()
                
                total_rows = len(route_df)
                
                for idx, (_, row) in enumerate(route_df.iterrows()):
                    name = str(row["Customer Name"]).strip() if row["Customer Name"] else "Unknown Customer"
                    mobile = str(row["Mobile Number"]).strip() if row["Mobile Number"] else "-"
                    address = str(row["Address"]).strip() if row["Address"] else ""
                    pin = str(row["Pin Code"]).strip() if row["Pin Code"] else ""
                    
                    apt_name = None
                    if "Apartment Name" in route_df.columns and row["Apartment Name"]:
                        apt_name = str(row["Apartment Name"]).strip()
                        
                    invoice = f"INV-{idx+1001}"
                    if "Invoice Number" in route_df.columns and row["Invoice Number"]:
                        invoice = str(row["Invoice Number"]).strip()
                        
                    if not address:
                        continue
                        
                    status_text.text(f"Geocoding stop {idx+1}/{total_rows}: {name} ({address[:35]}...)")
                    progress_bar.progress((idx + 1) / total_rows)
                    
                    # Geocode single stop
                    lat, lon, is_beng, err = geocode_address(address, pin, apt_name, geocoder)
                    
                    if err:
                        errors_count += 1
                        
                    geocoded_stops.append({
                        "customer_name": name,
                        "mobile_number": mobile,
                        "address": address,
                        "pin_code": pin,
                        "apartment_name": apt_name,
                        "route_id": selected_route_id,
                        "invoice_number": invoice,
                        "latitude": lat,
                        "longitude": lon,
                        "is_bengaluru": is_beng,
                        "error": err
                    })
                    
                geocoder.close()
                
                # Immediately optimize geocoded stops
                status.update(label="Optimizing delivery stops using OR-Tools...")
                valid_stops = [s for s in geocoded_stops if s["latitude"] is not None and s["longitude"] is not None]
                
                if not valid_stops:
                    status.update(label="Route optimization failed: No valid coordinates geocoded.", state="error")
                    st.error("Could not optimize route: All geocoding attempts returned empty coordinates.")
                else:
                    force_fallback = (routing_mode == "Haversine Road-Estimate (Fast)")
                    
                    optimized_stops, path_coords = optimize_route_details(
                        valid_stops, 
                        progress_placeholder=status,
                        force_fallback=force_fallback
                    )
                    
                    # Save results in session state
                    st.session_state.geocoded_routes[selected_route_id] = (optimized_stops, path_coords)
                    
                    status.update(label="Route optimization complete!", state="complete")
                    st.rerun()

    # Display optimized route visuals and deliverables
    if selected_route_id in st.session_state.geocoded_routes:
        opt_stops, path_coords = st.session_state.geocoded_routes[selected_route_id]
        
        with st.container():
            # 1. Bounding box coordinates validation
            outside_beng = [s for s in opt_stops if not s.get("is_warehouse", False) and not s.get("is_bengaluru", True)]
            if outside_beng:
                st.warning(f"🚨 Found {len(outside_beng)} address coordinates outside the Bengaluru Bounding Box for this route!")
                with st.expander("Show Out-Of-Bounds Addresses"):
                    for row in outside_beng:
                        st.markdown(
                            f'<div class="flag-box-outside"><b>{row["customer_name"]}</b>: {row["address"]} (Lat: {row["latitude"]}, Lon: {row["longitude"]})</div>', 
                            unsafe_allow_html=True
                        )
                        
            # 2. Metric calculation
            total_stops_count = len(opt_stops) - 1
            total_distance = opt_stops[-1]["cumulative_distance_km"]
            
            # 3. Layout: Left = Folium Map, Right = Stats and sequence table
            col1, col2 = st.columns([65, 35])
            
            with col1:
                st.markdown("#### 🗺️ Snapped Road Network Route Loop")
                m = folium.Map(location=[WAREHOUSE_LAT, WAREHOUSE_LON], zoom_start=11.5)
                
                # A. Draw Depot marker
                depot_icon = folium.DivIcon(
                    html="""
                    <div style="
                        background-color: #EF4444;
                        color: white;
                        border: 2px solid white;
                        border-radius: 50%;
                        width: 30px;
                        height: 30px;
                        display: flex;
                        align-items: center;
                        justify-content: center;
                        font-size: 14px;
                        box-shadow: 0 2px 5px rgba(0,0,0,0.3);
                    ">🏠</div>
                    """
                )
                folium.Marker(
                    location=[WAREHOUSE_LAT, WAREHOUSE_LON],
                    icon=depot_icon,
                    popup="Bommasandra Depot (Warehouse Start/End)"
                ).add_to(m)
                
                # B. Draw Numbered Customer Stop Markers (1 to N)
                for stop in opt_stops:
                    if stop["is_warehouse"]:
                        continue
                    
                    seq = stop["sequence_number"]
                    badge_icon = folium.DivIcon(
                        html=f"""
                        <div style="
                            background-color: #2563EB;
                            color: white;
                            border: 2px solid white;
                            border-radius: 50%;
                            width: 24px;
                            height: 24px;
                            display: flex;
                            align-items: center;
                            justify-content: center;
                            font-size: 10px;
                            font-weight: bold;
                            box-shadow: 0 2px 4px rgba(0,0,0,0.3);
                        ">{seq}</div>
                        """
                    )
                    
                    popup_html = f"""
                    <div style="font-family: 'Outfit', sans-serif; font-size: 12px; width: 220px;">
                        <b>Stop #{seq}</b><br/>
                        <b>Customer:</b> {stop['customer_name']}<br/>
                        <b>Invoice:</b> {stop['invoice_number']}<br/>
                        <b>Address:</b> {stop['address']}<br/>
                        <b>Phone:</b> {stop['mobile_number']}
                    </div>
                    """
                    
                    folium.Marker(
                        location=[stop["latitude"], stop["longitude"]],
                        icon=badge_icon,
                        popup=folium.Popup(popup_html, max_width=250)
                    ).add_to(m)
                    
                # C. Draw Snapped Road Route geometry line
                if path_coords:
                    folium.PolyLine(
                        locations=path_coords,
                        color="#2563EB",
                        weight=5,
                        opacity=0.8
                    ).add_to(m)
                else:
                    straight_coords = [[s["latitude"], s["longitude"]] for s in opt_stops]
                    folium.PolyLine(
                        locations=straight_coords,
                        color="#EF4444",
                        weight=3,
                        opacity=0.5,
                        dash_array='5,5'
                    ).add_to(m)
                    
                # Embed Folium map into Streamlit
                st_folium(m, width="100%", height=500, key=f"map_{selected_route_id}", returned_objects=[])
                
            with col2:
                st.markdown("#### 📊 Route Metrics & Export")
                
                m_col1, m_col2 = st.columns(2)
                with m_col1:
                    st.markdown(
                        f'<div class="metric-card"><div class="metric-value">{total_stops_count}</div><div class="metric-label">Stops</div></div>', 
                        unsafe_allow_html=True
                    )
                with m_col2:
                    st.markdown(
                        f'<div class="metric-card"><div class="metric-value">{total_distance} <span style="font-size:0.8rem">km</span></div><div class="metric-label">Distance</div></div>', 
                        unsafe_allow_html=True
                    )
                    
                st.markdown("<br/>", unsafe_allow_html=True)
                
                # Exporters
                pdf_bytes = generate_pdf_trip_sheet(opt_stops, selected_route_id)
                excel_bytes = generate_excel_manifest(opt_stops)
                
                url_coords = [f"{stop['latitude']},{stop['longitude']}" for stop in opt_stops]
                maps_url = "https://www.google.com/maps/dir/" + "/".join(url_coords)
                
                st.markdown("##### 📥 Export Deliverables")
                
                st.download_button(
                    label="📄 Download Mobile Driver Trip Sheet (PDF)",
                    data=pdf_bytes,
                    file_name=f"trip_sheet_route_{selected_route_id}.pdf",
                    mime="application/pdf",
                    use_container_width=True
                )
                
                st.download_button(
                    label="📊 Download Dispatch Manifest (Excel)",
                    data=excel_bytes,
                    file_name=f"manifest_route_{selected_route_id}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True
                )
                
                st.markdown(
                    f'<a href="{maps_url}" target="_blank"><button style="width:100%; border:none; background-color:#10B981; color:white; font-size:14px; font-weight:bold; padding:10px; border-radius:5px; cursor:pointer;">🗺️ OPEN MULTI-STOP NAVIGATION URL</button></a>',
                    unsafe_allow_html=True
                )
                
                # Detailed Stop sequence Table display
                st.markdown("<br/>##### 📋 Sequence Stop Details", unsafe_allow_html=True)
                
                details_list = []
                for s in opt_stops:
                    stop_seq = str(s["sequence_number"])
                    if s["is_warehouse"]:
                        stop_seq = "DEPOT" if s["sequence_number"] == 0 else "RETURN"
                    details_list.append({
                        "Stop": stop_seq,
                        "Customer Name": s["customer_name"],
                        "Invoice": s["invoice_number"],
                        "Cumulative Km": s["cumulative_distance_km"]
                    })
                st.dataframe(pd.DataFrame(details_list), use_container_width=True, hide_index=True)
