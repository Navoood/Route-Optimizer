import datetime
import pandas as pd
from io import BytesIO
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

def generate_pdf_trip_sheet(optimized_stops: list[dict], route_id: str) -> bytes:
    """
    Generates a mobile-optimized driver trip sheet PDF using ReportLab.
    Includes delivery sequence details and a button linking to Google Maps navigation.
    """
    buffer = BytesIO()
    
    # 20pt margin to maximize printable space
    doc = SimpleDocTemplate(
        buffer, 
        pagesize=letter, 
        rightMargin=20, 
        leftMargin=20, 
        topMargin=20, 
        bottomMargin=20
    )
    story = []
    
    styles = getSampleStyleSheet()
    
    # Define custom styling hierarchy
    title_style = ParagraphStyle(
        'TitleStyle',
        parent=styles['Heading1'],
        fontSize=18,
        leading=22,
        textColor=colors.HexColor('#1E3A8A'),  # Deep Navy Blue
        spaceAfter=4
    )
    
    meta_style = ParagraphStyle(
        'MetaStyle',
        parent=styles['Normal'],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor('#4B5563'),  # Medium Gray
        spaceAfter=12
    )
    
    button_text_style = ParagraphStyle(
        'ButtonText',
        parent=styles['Normal'],
        alignment=1,  # Center alignment
        fontSize=11,
        leading=15,
        textColor=colors.white
    )
    
    table_hdr_style = ParagraphStyle(
        'TableHdr',
        parent=styles['Normal'],
        fontSize=9,
        leading=11,
        textColor=colors.white,
        fontName='Helvetica-Bold'
    )
    
    table_body_style = ParagraphStyle(
        'TableBody',
        parent=styles['Normal'],
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor('#1F2937')  # Dark Gray/Black
    )
    
    # Title & Metadata
    story.append(Paragraph(f"Driver Trip Sheet - Route {route_id}", title_style))
    story.append(Paragraph(
        f"Generated: {datetime.datetime.now().strftime('%d-%b-%Y %I:%M %p')} | "
        f"Total Stops: {len(optimized_stops) - 2} (Loop)", 
        meta_style
    ))
    
    # Build Google Maps Multi-Stop URL
    # Format: https://www.google.com/maps/dir/lat1,lon1/lat2,lon2/...
    url_coords = [f"{stop['latitude']},{stop['longitude']}" for stop in optimized_stops]
    maps_url = "https://www.google.com/maps/dir/" + "/".join(url_coords)
    
    # Embed Link as a Large Button-style Table
    button_html = f'<a href="{maps_url}" color="white"><b>🚀 START GOOGLE MAPS NAVIGATION</b></a>'
    button_data = [[Paragraph(button_html, button_text_style)]]
    
    # Printable width: Letter width (8.5 inches = 612 pt) - margins (40 pt) = 572 pt
    button_table = Table(button_data, colWidths=[572])
    button_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#2563EB')),  # Vibrant Blue
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 10),
        ('TOPPADDING', (0,0), (-1,-1), 10),
        ('BOX', (0,0), (-1,-1), 1.5, colors.HexColor('#1D4ED8')),
    ]))
    
    story.append(button_table)
    story.append(Spacer(1, 15))
    
    # Table Column Headers
    headers = [
        Paragraph("<b>Stop</b>", table_hdr_style),
        Paragraph("<b>Customer Details</b>", table_hdr_style),
        Paragraph("<b>Invoice</b>", table_hdr_style),
        Paragraph("<b>Delivery Address</b>", table_hdr_style),
    ]
    
    table_data = [headers]
    
    # Fill Table Data
    for stop in optimized_stops:
        seq = str(stop["sequence_number"])
        if stop["is_warehouse"]:
            seq = "DEPOT" if stop["sequence_number"] == 0 else "RETURN"
            
        customer_info = f"<b>{stop['customer_name']}</b><br/>Ph: {stop['mobile_number']}"
        address_info = f"{stop['address']}<br/>PIN: {stop['pin_code']}"
        
        table_data.append([
            Paragraph(f"<b>{seq}</b>", table_body_style),
            Paragraph(customer_info, table_body_style),
            Paragraph(stop["invoice_number"], table_body_style),
            Paragraph(address_info, table_body_style),
        ])
        
    # Table Column widths summing up to 572: Stop(50), Customer(150), Invoice(90), Address(282)
    stops_table = Table(table_data, colWidths=[50, 150, 90, 282])
    stops_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1E3A8A')),  # Navy header
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E5E7EB')),
        ('BOTTOMPADDING', (0,0), (-1,-1), 8),
        ('TOPPADDING', (0,0), (-1,-1), 8),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#F9FAFB')]), # Zebra striping
    ]))
    
    story.append(stops_table)
    
    # Build Document
    doc.build(story)
    
    buffer.seek(0)
    return buffer.getvalue()

def generate_excel_manifest(optimized_stops: list[dict]) -> bytes:
    """
    Generates a structured Excel Dispatch Manifest for dispatch managers.
    """
    buffer = BytesIO()
    data = []
    
    for stop in optimized_stops:
        role = "Warehouse" if stop["is_warehouse"] else "Delivery Stop"
        data.append({
            "Sequence": stop["sequence_number"],
            "Role": role,
            "Customer Name": stop["customer_name"],
            "Mobile Number": stop["mobile_number"],
            "Invoice": stop["invoice_number"],
            "Address": stop["address"],
            "Pin Code": stop["pin_code"],
            "Cumulative Distance (km)": stop["cumulative_distance_km"]
        })
        
    df = pd.DataFrame(data)
    
    # Write to openpyxl sheet
    with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name="Dispatch Manifest")
        
    buffer.seek(0)
    return buffer.getvalue()
