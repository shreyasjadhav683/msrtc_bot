"""
MSRTC Bus Availability Checker Bot
Checks buses from multiple Mumbai routes to Dapoli
Uses Playwright for browser automation
"""

import asyncio
import json
import re
import sys
import io
import os
from datetime import datetime, timedelta
from pathlib import Path

# Global flag to control the continuous loop
bot_active = False

# Global state to track email dispatches for the frontend
last_email_time = None
last_email_status = None

# Fix Windows console encoding for special characters
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

try:
    from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout
except ImportError:
    print("Playwright not found. Installing...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "playwright"])
    subprocess.check_call([sys.executable, "-m", "playwright", "install", "chromium"])
    from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout

try:
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors
except ImportError:
    print("ReportLab not found. Installing...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "reportlab"])
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors

import time
import base64
try:
    import requests
except ImportError:
    print("requests not found. Installing...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "requests"])
    import requests

# ─────────────────────────── CONFIG ─────────────────────────────────────────
CONFIG = {
    "url": "https://npublic.msrtcors.com/reservation-home",
    "login_url": "https://npublic.msrtcors.com/reservation-home",
    
    # MSRTC Credentials
    "email": os.environ.get("MSRTC_EMAIL", ""),
    "password": os.environ.get("MSRTC_PASSWORD", ""),

    # Source stops - use short code for autocomplete search
    "from_stops": [
        {"code": "MCT",   "label": "MUMBAI CENTRAL", "match": "MUMBAI CENTRAL"},
        {"code": "BVINC", "label": "BORIVALI NANCY COLONY", "match": "BORIVALI"},
        {"code": "KNN",   "label": "KURLA NEHRU NAGAR", "match": "KURLA"},
        {"code": "PRL",   "label": "PAREL", "match": "PAREL"},
    ],

    # Destination stop — use the short code shown in the dropdown
    "to_code": "DPL",
    "to_label": "DAPOLI",
    "to_match": "",

    # How many days ahead to check (0 = today)
    "days_ahead": 0,

    # Output directory
    "output_dir": "reports",
    
    # Scheduling
    "run_interval_minutes": 30,
    
    # Email Configuration (Brevo REST API)
    "brevo_api_key": os.environ.get("BREVO_API_KEY", ""),
    "sender_email": "shreyasjadhav683@gmail.com", # Must be a verified sender in Brevo
    "receiver_email": "shreyasjadhav684@gmail.com",
}
# ─────────────────────────────────────────────────────────────────────────────


def ensure_output_dir():
    Path(CONFIG["output_dir"]).mkdir(exist_ok=True)


def generate_html_table(all_results, report_date):
    html = f"""
    <html>
    <head>
    <style>
        body {{ font-family: Arial, sans-serif; color: #333; }}
        h2 {{ color: #2563eb; }}
        table {{ border-collapse: collapse; width: 100%; margin-bottom: 30px; font-size: 13px; text-align: left; }}
        th {{ background-color: #f1f5f9; padding: 10px; border-bottom: 2px solid #cbd5e1; }}
        td {{ padding: 8px 10px; border-bottom: 1px solid #e2e8f0; }}
        tr:nth-child(even) {{ background-color: #f8fafc; }}
        .avail-high {{ color: #16a34a; font-weight: bold; }}
        .avail-low {{ color: #dc2626; font-weight: bold; }}
    </style>
    </head>
    <body>
    <h2>MSRTC Bus Availability - {report_date}</h2>
    """
    for res in all_results:
        html += f"<h3>{res['from']} ➔ {res['to']}</h3>"
        buses = res.get('buses', [])
        if not buses:
            html += "<p>No buses found for this route.</p>"
            continue
        html += """
        <table>
            <thead>
                <tr>
                    <th>Service</th><th>Type</th><th>Dep.</th><th>Arr.</th>
                    <th>Duration</th><th>Fare</th><th>Avail</th><th>Booked</th>
                </tr>
            </thead>
            <tbody>
        """
        for b in buses:
            avail = b.get('available_seats', 0)
            avail_class = "avail-high" if (isinstance(avail, int) and avail >= 10) else "avail-low"
            html += f"""
                <tr>
                    <td><strong>{b.get('service_id', '')}</strong></td>
                    <td>{b.get('type', '')}</td>
                    <td>{b.get('departure', '')}</td>
                    <td>{b.get('arrival', '')}</td>
                    <td>{str(b.get('duration', '')).replace(' HRS', '')}</td>
                    <td>{str(b.get('fare', '')).replace('Rs.', '₹')}</td>
                    <td class="{avail_class}">{avail}</td>
                    <td>{b.get('booked_seats', '')}</td>
                </tr>
            """
        html += "</tbody></table>"
    html += "</body></html>"
    return html


def generate_pdf_report(all_results, report_date, pdf_path):
    """Generates a nicely formatted tabular PDF report using reportlab platypus."""
    doc = SimpleDocTemplate(pdf_path, pagesize=letter)
    elements = []
    styles = getSampleStyleSheet()
    
    elements.append(Paragraph(f"MSRTC Bus Availability Report", styles['Heading1']))
    elements.append(Paragraph(f"Target Date: {report_date}", styles['Normal']))
    elements.append(Spacer(1, 20))
    
    for res in all_results:
        route_title = f"{res['from']} ➔ {res['to']}"
        elements.append(Paragraph(route_title, styles['Heading2']))
        
        buses = res.get('buses', [])
        if not buses:
            elements.append(Paragraph("No buses found.", styles['Normal']))
            elements.append(Spacer(1, 15))
            continue
            
        data = [['Service ID', 'Type', 'Dep', 'Arr', 'Duration', 'Fare', 'Avail', 'Booked']]
        for b in buses:
            data.append([
                b.get('service_id', ''),
                b.get('type', ''),
                b.get('departure', ''),
                b.get('arrival', ''),
                str(b.get('duration', '')).replace(' HRS', ''),
                str(b.get('fare', '')).replace('Rs.', 'Rs '),
                str(b.get('available_seats', '')),
                str(b.get('booked_seats', ''))
            ])
            
        t = Table(data, repeatRows=1)
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f8fafc')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('ALIGN', (6, 1), (6, -1), 'CENTER'),
        ]))
        
        elements.append(t)
        elements.append(Spacer(1, 20))
        
    doc.build(elements)


def send_email_with_pdf(pdf_path: str, report_date: str, html_body: str):
    """Sends the PDF as an email attachment using the Brevo REST API."""
    api_key = CONFIG.get("brevo_api_key")
    if not api_key or api_key.startswith("YOUR_"):
        print("   ⚠ Brevo API key not configured. Skipping email dispatch.")
        return
        
    print("   Sending email via Brevo REST API...")
    
    with open(pdf_path, 'rb') as f:
        pdf_data = f.read()
    
    b64_pdf = base64.b64encode(pdf_data).decode('utf-8')
    
    url = "https://api.brevo.com/v3/smtp/email"
    headers = {
        "accept": "application/json",
        "api-key": api_key,
        "content-type": "application/json"
    }
    
    payload = {
        "sender": {"email": CONFIG["sender_email"]},
        "to": [{"email": CONFIG["receiver_email"]}],
        "subject": f"MSRTC Bus Availability Report - {report_date}",
        "htmlContent": html_body,
        "attachment": [{"content": b64_pdf, "name": f"msrtc_report_{report_date.replace('/', '-')}.pdf"}]
    }
    
    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()
        print("   ✓ Email sent successfully via API!")
        
        # Update global state for the frontend
        globals()['last_email_time'] = datetime.now().strftime('%I:%M %p')
        globals()['last_email_status'] = 'success'
        
    except requests.exceptions.RequestException as e:
        print(f"   ✗ Failed to send email via API: {e}")
        globals()['last_email_time'] = datetime.now().strftime('%I:%M %p')
        globals()['last_email_status'] = 'failed'
        if hasattr(e, 'response') and e.response is not None:
            print(f"   Response: {e.response.text}")
    except Exception as e:
        print(f"   ❌ Exception while sending email: {e}")


async def fill_autocomplete(page, field_id: str, search_code: str, label: str,
                            exact_match: str = ""):
    """
    Fill an autocomplete input and select the matching suggestion.
    exact_match: if set, prefer the item whose text contains this string.
    Falls back to clicking the FIRST dropdown item if no match found.
    """
    inp = page.locator(f'input[id="{field_id}"]')
    await inp.wait_for(state="visible", timeout=8000)

    # Click to focus, select all existing text, then delete it
    await inp.click()
    await page.wait_for_timeout(200)
    await page.keyboard.press("Control+a")
    await page.keyboard.press("Delete")
    await page.wait_for_timeout(300)

    # Type using page.keyboard.type() — fires events at the page/document level
    # which is what PrimeFaces autocomplete listens to
    await page.keyboard.type(search_code, delay=200)
    await page.wait_for_timeout(4000)  # wait for PrimeFaces AJAX response

    # Use :visible to avoid matching the hidden FROM dropdown items
    panel = page.locator(".ui-autocomplete-panel:visible li")
    try:
        await panel.first.wait_for(state="visible", timeout=10000)
        items = await panel.all()
        print(f"     [dropdown has {len(items)} item(s)]")

        # If exact_match given (e.g. "RATNAGIRI"), prefer that item
        if exact_match:
            for item in items:
                txt = (await item.text_content() or "").upper()
                if exact_match.upper() in txt:
                    await item.click()
                    print(f"     ✓ Selected (exact match '{exact_match}'): {txt.strip()[:80]}")
                    await page.wait_for_timeout(700)
                    return

        # Otherwise always click the FIRST item in the dropdown
        first_txt = (await items[0].text_content() or "").strip()
        await items[0].click()
        print(f"     ✓ Selected (first item): {first_txt[:80]}")

    except PlaywrightTimeout:
        # Dropdown never appeared — press ArrowDown+Enter to pick first suggestion
        print(f"     ⚠ Dropdown timeout for '{search_code}', trying ArrowDown+Enter")
        await inp.press("ArrowDown")
        await page.wait_for_timeout(500)
        await inp.press("Enter")

    await page.wait_for_timeout(700)



async def search_route(page, from_code: str, from_label: str, from_match: str,
                       to_code: str, to_label: str, to_match: str, date_str: str) -> dict:
    """Search one route and return structured result."""
    print(f"\n   Searching: {from_label} -> {to_label}  [{date_str}]")

    # ── Always start the search from the homepage as requested ──────────────
    print(f"   Navigating to reservation-home for search...")
    await page.goto("https://npublic.msrtcors.com/reservation-home", wait_until="domcontentloaded")
    await page.wait_for_timeout(1000)

    # ── Check if the search form is present ────────
    from_inp = page.locator('input[id="search:fromStopPojo_input"]')
    try:
        await from_inp.wait_for(state="visible", timeout=10000)
    except PlaywrightTimeout:
        print("   Search form not visible on reservation-home.")
        raise Exception("Search form not found on reservation-home")

    # ── Fill FROM ──────────────────────────────────────────────────────
    print(f"   Filling FROM: {from_code}")
    await fill_autocomplete(page, "search:fromStopPojo_input", from_code, from_label,
                            exact_match=from_match)

    # Wait for any AJAX update triggered by FROM selection before touching TO
    await page.wait_for_timeout(2500)

    # ── Fill TO ─────────────────────────────────────────────────────────
    print(f"   Filling TO: {to_code}")
    await fill_autocomplete(page, "search:toStopPojo_input", to_code, to_label,
                            exact_match=to_match)

    # ── Fill DATE ─────────────────────────────────────────────────────────
    # PrimeFaces datepicker: click to focus, clear, type, then fire change
    print(f"   Filling DATE: {date_str}")
    date_inp = page.locator('input[id="search:popup2_input"]')
    await date_inp.wait_for(state="visible", timeout=8000)
    await date_inp.click()
    await page.wait_for_timeout(300)
    # Close the calendar popup by pressing Escape
    await date_inp.press("Escape")
    await page.wait_for_timeout(300)
    # Select all and type the date
    await date_inp.press("Control+a")
    await date_inp.type(date_str, delay=80)
    await page.wait_for_timeout(400)
    # Press Tab to commit
    await date_inp.press("Tab")
    await page.wait_for_timeout(600)

    # Verify date was set correctly
    actual_date = await date_inp.input_value()
    print(f"   Date field shows: '{actual_date}'")
    if not actual_date:
        # Fallback: use JS injection
        await page.evaluate(
            """(dateStr) => {
                const inp = document.getElementById('search:popup2_input');
                if (inp) {
                    inp.value = dateStr;
                    inp.dispatchEvent(new Event('input', {bubbles: true}));
                    inp.dispatchEvent(new Event('change', {bubbles: true}));
                    inp.dispatchEvent(new Event('blur', {bubbles: true}));
                }
            }""",
            date_str
        )
        await page.wait_for_timeout(400)
        actual_date = await date_inp.input_value()
        print(f"   Date field after JS injection: '{actual_date}'")

    # ── Click SEARCH ──────────────────────────────────────────────────────
    search_btn = page.locator('#search\\:j_idt173')
    await search_btn.wait_for(state="visible", timeout=8000)
    await search_btn.click()
    print("   Waiting for results...")
    
    # After clicking search on homepage, MSRTC navigates to reservation.xhtml
    try:
        await page.wait_for_url("**/reservation.xhtml*", timeout=15000)
    except PlaywrightTimeout:
        print("   ⚠ Timed out waiting for URL to change, continuing anyway...")
        
    await page.wait_for_load_state("networkidle", timeout=15000)
    await page.wait_for_timeout(3000)

    # Screenshots disabled to save disk space
    # ensure_output_dir()
    # ts = datetime.now().strftime("%H%M%S")
    # shot_path = f"{CONFIG['output_dir']}/result_{from_code}_{ts}.png"
    # await page.screenshot(path=shot_path, full_page=True)

    # Parse
    summary = await get_summary(page)
    buses = await parse_buses(page)

    print(f"   → Summary: {summary or 'N/A'}")
    print(f"   → Buses parsed: {len(buses)}")

    return {
        "from": from_label,
        "to": to_label,
        "date": date_str,
        "summary": summary,
        "buses": buses,
        "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


async def get_summary(page) -> str:
    """Get the '4 Bus Found; 55 Seats Available' summary line."""
    try:
        text = await page.evaluate("() => document.body.innerText")
        m = re.search(r"(\d+\s*Bus[es]*\s*Found[^\n]*)", text, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    except Exception:
        pass
    return ""


async def parse_buses(page) -> list:
    """Parse all bus cards from the results page."""
    buses = []
    try:
        text = await page.evaluate("() => document.body.innerText")
    except Exception:
        return buses

    # Split on service number boundaries. Support EV-L, EXT, M, L, U prefixes
    parts = re.split(r"\n([A-Z0-9-]+\d+/\d+)\n", text)

    i = 1
    while i < len(parts) - 1:
        svc_id = parts[i].strip()
        block = parts[i + 1] if (i + 1) < len(parts) else ""

        bus = {"service_id": svc_id}

        # Bus type (added ELECTRIC BUS and SHIVAI)
        tm = re.search(r"(SLEEPER SEATER ORDINARY|ORDINARY|SEMI LUXURY|LUXURY|SHIVNERI|HIRKANI|ELECTRIC BUS(?:\s+\d+)?|SHIVAI)", block)
        if tm:
            bus["type"] = tm.group(1)

        # Route name
        rm = re.search(r"([A-Z][A-Z ]+\bTO\b[A-Z ]+(?:VIA [A-Z ]+)?)", block)
        if rm:
            bus["route"] = rm.group(1).strip()

        # Timing
        timem = re.search(r"(\d{2}:\d{2})\s*[-–]\s*(\d{2}:\d{2})", block)
        if timem:
            bus["departure"] = timem.group(1)
            bus["arrival"] = timem.group(2)

        # Duration
        durm = re.search(r"(\d{2}:\d{2})\s*HRS", block)
        if durm:
            bus["duration"] = durm.group(1) + " HRS"

        # Fare
        farem = re.search(r"[₹Rs\.]+\s*([\d,]+\.?\d*)", block)
        if farem:
            bus["fare"] = f"Rs.{farem.group(1)}"
        else:
            # Try numeric fare
            farem2 = re.search(r"\b(\d{3,4})\.\d\b", block)
            if farem2:
                bus["fare"] = f"Rs.{farem2.group(1)}"

        # Booked seats
        bkm = re.search(r"(\d+)\s*Seats?\s*\n?Booked", block, re.IGNORECASE)
        if bkm:
            bus["booked_seats"] = int(bkm.group(1))

        # Available seats
        avm = re.search(r"(\d+)\s*Seats?\s*\n?(?:Available|Avl\.?)", block, re.IGNORECASE)
        if avm:
            bus["available_seats"] = int(avm.group(1))
        else:
            # Try alternative: "9 Seats" near Available
            avm2 = re.findall(r"(\d+)\s*Seats?", block, re.IGNORECASE)
            if len(avm2) >= 2:
                # Typically: first = booked, last = available
                if "booked_seats" not in bus:
                    bus["booked_seats"] = int(avm2[0])
                bus["available_seats"] = int(avm2[-1])
            elif len(avm2) == 1:
                bus["available_seats"] = int(avm2[0])

        buses.append(bus)
        i += 2

    return buses


def format_avail(val):
    """Format available seats with color indicator."""
    if not isinstance(val, int):
        return str(val)
    if val > 10:
        return f"{val} (GOOD)"
    if val > 3:
        return f"{val} (LOW)"
    if val > 0:
        return f"{val} (VERY LOW)"
    return "0 (NONE)"


def generate_report(results: list, errors: list) -> str:
    """Generate human-readable console report."""
    sep = "=" * 72
    thin = "-" * 72
    lines = [
        sep,
        "  MSRTC BUS AVAILABILITY REPORT",
        f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        sep,
    ]

    grand_buses = 0
    grand_seats = 0

    for r in results:
        route_str = f"  {r.get('from','?')} -> {r.get('to','?')}  [{r.get('date','?')}]"
        lines.append(f"\n{route_str}")
        lines.append(thin)

        if r.get("error"):
            lines.append(f"  ERROR: {r['error']}")
            continue

        summ = r.get("summary", "")
        if summ:
            lines.append(f"  {summ}")

        buses = r.get("buses", [])
        if not buses:
            lines.append("  No buses found (or could not parse results).")
            continue

        grand_buses += len(buses)
        lines.append(f"  {len(buses)} bus(es) found:\n")

        for idx, b in enumerate(buses, 1):
            svc = b.get("service_id", f"Bus#{idx}")
            btype = b.get("type", "")
            route = b.get("route", "")
            dep = b.get("departure", "?")
            arr = b.get("arrival", "?")
            dur = b.get("duration", "")
            fare = b.get("fare", "N/A")
            avail = b.get("available_seats", "?")
            booked = b.get("booked_seats", "?")

            if isinstance(avail, int):
                grand_seats += avail

            lines.append(f"  [{idx}] {svc}  |  {btype}")
            if route:
                lines.append(f"       Route   : {route}")
            lines.append(f"       Timing  : {dep} -> {arr}   Duration: {dur}")
            lines.append(f"       Fare    : {fare}")
            lines.append(f"       Booked  : {booked} seats")
            lines.append(f"       Avail.  : {format_avail(avail)}")
            lines.append("")

    lines.append(thin)
    lines.append(f"  GRAND TOTAL: {grand_buses} buses, ~{grand_seats} available seats")
    lines.append(sep)

    if errors:
        lines.append(f"\n  ERRORS ({len(errors)}):")
        for e in errors:
            lines.append(f"    - {e}")

    return "\n".join(lines)
async def main():
    # Determine target date
    days = CONFIG["days_ahead"]
    # Read dynamic configuration from config.json
    try:
        with open("config.json", "r") as f:
            dynamic_config = json.load(f)
    except FileNotFoundError:
        dynamic_config = {}

    # Override defaults with dynamic config
    date_str = dynamic_config.get("target_date")
    if not date_str:
        target_date = datetime.now() + timedelta(days=days)
        date_str = target_date.strftime("%d/%m/%Y")
        
    if dynamic_config.get("receiver_email"):
        CONFIG["receiver_email"] = dynamic_config["receiver_email"]
        
    swap_locations = dynamic_config.get("swap_locations", False)

    print(f"\n{'='*60}")
    print(f"  MSRTC Bus Availability Checker")
    print(f"  Target Date : {date_str}")
    if swap_locations:
        print(f"  Routes      : {CONFIG['to_label']} -> {len(CONFIG['from_stops'])} Destinations")
    else:
        print(f"  Routes      : {len(CONFIG['from_stops'])} -> {CONFIG['to_label']}")
    print(f"{'='*60}")

    all_results = []
    errors = []
    ensure_output_dir()

    async with async_playwright() as pw:
        # Check if we are running in a cloud environment (like Render)
        is_cloud = os.environ.get('RENDER') is not None
        
        browser = await pw.chromium.launch(
            headless=is_cloud or True, # Default to headless for stability
            slow_mo=60,
            args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
        )
        ctx = await browser.new_context(
            viewport={"width": 1400, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
        )
        page = await ctx.new_page()

        try:
            # ── LOGIN ──
            print("\n[LOGIN] Navigating to MSRTC home page...")
            # The login URL redirects to home; must click Login button first
            await page.goto("https://npublic.msrtcors.com/reservation-home", wait_until="domcontentloaded", timeout=40000)
            await page.wait_for_load_state("networkidle", timeout=20000)
            await page.wait_for_timeout(1500)

            # Click the Login header button
            print("[LOGIN] Clicking Login button on header...")
            # Use text-based selector as fallback since the ID suffix can vary
            try:
                login_header_btn = page.locator('button').filter(has_text=re.compile(r'Login', re.IGNORECASE)).first
                await login_header_btn.wait_for(state="visible", timeout=8000)
                await login_header_btn.click()
            except PlaywrightTimeout:
                # Try the known IDs as a fallback
                for btn_id in ['#frmHdr\\:j_idt163', '#frmHdr\\:j_idt165', '#frmHdr\\:j_idt167']:
                    try:
                        await page.locator(btn_id).click(timeout=3000)
                        break
                    except Exception:
                        continue
            await page.wait_for_load_state("networkidle", timeout=20000)
            await page.wait_for_timeout(1500)

            print("[LOGIN] Entering credentials...")
            
            # Fetch credentials securely
            login_email = CONFIG.get("msrtc_email") or CONFIG.get("email")
            login_pass = CONFIG.get("msrtc_password") or CONFIG.get("password")
            
            # Decrypt if Base64 encoded (security by obfuscation)
            try:
                if login_pass and login_pass.endswith('='):
                    login_pass = base64.b64decode(login_pass).decode('utf-8')
            except Exception:
                pass
            
            # Username field — use partial ID match since the prefix number can change
            user_inp = page.locator('input[id$=":user-input"]')
            await user_inp.wait_for(state="visible", timeout=10000)
            await user_inp.click()
            await user_inp.fill(login_email)
            await page.wait_for_timeout(400)

            # Password field
            pw_inp = page.locator('input[id$=":otp"]')
            await pw_inp.wait_for(state="visible", timeout=8000)
            await pw_inp.click()
            await pw_inp.fill(login_pass)
            await page.wait_for_timeout(400)

            # Login submit button
            submit_btn = page.locator('button[id$=":login"], input[id$=":login"]')
            await submit_btn.wait_for(state="visible", timeout=8000)
            await submit_btn.click()

            # Wait for redirect after login
            await page.wait_for_load_state("networkidle", timeout=20000)
            await page.wait_for_timeout(2000)

            # If not redirected to reservation.xhtml, navigate there explicitly
            if "reservation.xhtml" not in page.url:
                print(f"[LOGIN] Not on reservation.xhtml (at {page.url}), navigating...")
                await page.goto(
                    "https://npublic.msrtcors.com/view/secure/reservation.xhtml",
                    wait_until="domcontentloaded", timeout=35000
                )
                await page.wait_for_load_state("networkidle", timeout=20000)
                await page.wait_for_timeout(2000)

            print("[LOGIN] Logged in successfully!")
            ensure_output_dir()
            # await page.screenshot(path=f"{CONFIG['output_dir']}/login_success.png")

            # Wait for the reservation search form to be ready
            print("[LOGIN] Waiting for reservation form to be ready...")
            await page.wait_for_selector(
                'input[id="frmModSearch:txtfromStopPojo_input"]',
                state="visible", timeout=20000
            )
            print("[LOGIN] Reservation form is ready.")

            # ── SEARCH ROUTES ──
            to_code = CONFIG["to_code"]
            to_label = CONFIG["to_label"]
            to_match = CONFIG.get("to_match", "")

            for stop in CONFIG["from_stops"]:
                # Check if we should abort early
                if not globals().get('bot_active', True):
                    print("Bot stopped mid-search by user.")
                    break

                # If swapped, the TO stop is FROM and the FROM stops are TO
                if swap_locations:
                    search_from_code = to_code
                    search_from_label = to_label
                    search_from_match = to_match
                    search_to_code = stop["code"]
                    search_to_label = stop["label"]
                    search_to_match = stop.get("match", stop["label"].split()[0])
                else:
                    search_from_code = stop["code"]
                    search_from_label = stop["label"]
                    search_from_match = stop.get("match", stop["label"].split()[0])
                    search_to_code = to_code
                    search_to_label = to_label
                    search_to_match = to_match
                    
                key = f"{search_from_label} -> {search_to_label}"
                try:
                    result = await search_route(
                        page,
                        search_from_code, search_from_label, search_from_match,
                        search_to_code, search_to_label, search_to_match,
                        date_str
                    )
                    all_results.append(result)
                except Exception as ex:
                    err = f"{key}: {ex}"
                    print(f"   ERROR: {err}")
                    errors.append(err)
                    all_results.append({"from": search_from_label, "to": search_to_label, "date": date_str, "error": str(ex), "buses": []})

        except Exception as ex:
            print(f"\nFATAL: {ex}")
            errors.append(f"Fatal: {ex}")
            # await page.screenshot(path=f"{CONFIG['output_dir']}/fatal_error.png")
        finally:
            try:
                await ctx.close()
            except Exception:
                pass
            try:
                await browser.close()
            except Exception:
                pass

    # ── REPORT ──
    report = generate_report(all_results, errors)
    print("\n" + report)

    # Save files
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    ensure_output_dir()

    json_file = f"{CONFIG['output_dir']}/msrtc_{ts}.json"
    pdf_file = f"{CONFIG['output_dir']}/msrtc_{ts}.pdf"
    txt_file = f"{CONFIG['output_dir']}/msrtc_{ts}.txt"

    with open(json_file, "w", encoding="utf-8") as f:
        json.dump(
            {"generated_at": datetime.now().isoformat(), "date": date_str, "results": all_results, "errors": errors},
            f, ensure_ascii=False, indent=2
        )

    with open(txt_file, 'w', encoding='utf-8') as f:
        f.write(report)

    # Generate tabular PDF and HTML
    generate_pdf_report(all_results, date_str, pdf_file)
    html_body = generate_html_table(all_results, date_str)

    print(f"\n  Saved JSON   : {json_file}")
    print(f"  Saved Text   : {txt_file}")
    print(f"  Saved PDF    : {pdf_file}")

    # Send Email
    send_email_with_pdf(pdf_file, date_str, html_body)


def run_continuously():
    """Runs the main bot logic in an infinite loop based on the interval."""
    global bot_active
    bot_active = True
    
    interval_mins = CONFIG.get("run_interval_minutes", 30)
    
    while bot_active:
        # Reload the latest config from disk so UI updates take effect immediately
        try:
            with open("config.json", "r") as f:
                latest_config = json.load(f)
            CONFIG.update(latest_config)
        except Exception as e:
            print(f"Failed to reload config: {e}")
        
        interval_mins = CONFIG.get("run_interval_minutes", 30)
        
        print(f"\n{'='*60}\n  Scheduled Run Starting: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n{'='*60}")
        
        try:
            asyncio.run(main())
        except Exception as e:
            print(f"\nUncaught error during run: {e}")
            
        if not bot_active:
            break
            
        print(f"\n[SLEEP] Waiting {interval_mins} minutes until next run...")
        
        # Sleep in 1-second increments so we can interrupt it instantly
        sleep_seconds = interval_mins * 60
        for _ in range(sleep_seconds):
            if not bot_active:
                break
            time.sleep(1)
            
    print("\nBot stopped by user.")

if __name__ == "__main__":
    run_continuously()
