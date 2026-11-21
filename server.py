import io
import math
from datetime import datetime, timedelta
from urllib.parse import quote
from flask import Flask, jsonify, redirect, render_template, request, send_file, session, url_for

app = Flask(__name__)
app.secret_key = "canopy-command-local-dev-key-change-in-prod"
app.config["SESSION_COOKIE_NAME"] = "canopy_command_session"

OPS_EMAIL = "canopycontrol.ops@gmail.com"

# ---------------------------------------------------------------------------
# SEED DATA: TENANTS, PRE-CLUSTERED ZIP CODES, STORMS, BROADCASTS & CALLBACKS
# ---------------------------------------------------------------------------

ZIP_CLUSTERS = {
    "81101": {
        "zip": "81101",
        "city": "Alamosa, CO",
        "cluster_name": "North River & Main Corridor Cluster",
        "est_mpg": 16.5,
        "leads": [
            {"id": "L-81101-01", "corridor": "North River Rd", "lat": 37.4821, "lon": -105.8700, "address": "412 North River Rd, Alamosa, CO 81101", "homeowner": "M. Delgado", "phone": "719-555-0114", "hazard": "Mature Cottonwood Over Roof / Dead Limb", "hazard_severity": "High", "home_photo": "https://images.unsplash.com/photo-1568605114967-8130f3a36994?auto=format&fit=crop&w=640&q=70", "rollover_days": 3, "status": "available"},
            {"id": "L-81101-02", "corridor": "North River Rd", "lat": 37.4854, "lon": -105.8712, "address": "618 North River Rd, Alamosa, CO 81101", "homeowner": "R. Trujillo", "phone": "719-555-0129", "hazard": "Split Elm Near Driveway & Service Drop", "hazard_severity": "Medium", "home_photo": "https://images.unsplash.com/photo-1570129477492-45c003edd2be?auto=format&fit=crop&w=640&q=70", "rollover_days": 2, "status": "available"},
            {"id": "L-81101-03", "corridor": "4th St Loop", "lat": 37.4730, "lon": -105.8680, "address": "905 4th St, Alamosa, CO 81101", "homeowner": "C. Henderson", "phone": "719-555-0142", "hazard": "Leaning Aspen Over Detached Garage", "hazard_severity": "High", "home_photo": "https://images.unsplash.com/photo-1512917774080-9991f1c4c750?auto=format&fit=crop&w=640&q=70", "rollover_days": 4, "status": "available"},
            {"id": "L-81101-04", "corridor": "4th St Loop", "lat": 37.4712, "lon": -105.8641, "address": "1120 4th St, Alamosa, CO 81101", "homeowner": "D. Chavez", "phone": "719-555-0158", "hazard": "Storm-Damaged Spruce Crown Over Porch", "hazard_severity": "High", "home_photo": "https://images.unsplash.com/photo-1600585154340-be6161a56a0c?auto=format&fit=crop&w=640&q=70", "rollover_days": 1, "status": "available"},
            {"id": "L-81101-05", "corridor": "Craft Dr Sector", "lat": 37.4625, "lon": -105.8590, "address": "204 Craft Dr, Alamosa, CO 81101", "homeowner": "P. Morales", "phone": "719-555-0173", "hazard": "Twin Poplar Fork Above Fence & Patio", "hazard_severity": "Medium", "home_photo": "https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?auto=format&fit=crop&w=640&q=70", "rollover_days": 5, "status": "available"},
            {"id": "L-81101-06", "corridor": "Craft Dr Sector", "lat": 37.4601, "lon": -105.8562, "address": "339 Craft Dr, Alamosa, CO 81101", "homeowner": "S. Kowalski", "phone": "719-555-0188", "hazard": "Heavy Snow-Load Pine Over Back Deck", "hazard_severity": "High", "home_photo": "https://images.unsplash.com/photo-1600566753376-12c8ab7fb75b?auto=format&fit=crop&w=640&q=70", "rollover_days": 2, "status": "available"},
        ],
    },
    "81123": {
        "zip": "81123",
        "city": "Blanca / Fort Garland, CO",
        "cluster_name": "US-160 & Stoner Ridge Cluster",
        "est_mpg": 15.0,
        "leads": [
            {"id": "L-81123-01", "corridor": "Stoner Rd", "lat": 37.4390, "lon": -105.5140, "address": "4962 Stoner Rd, Blanca, CO 81123", "homeowner": "B. Witten", "phone": "719-555-0201", "hazard": "Wind-Sheared Cottonwood Over Outbuilding", "hazard_severity": "High", "home_photo": "https://images.unsplash.com/photo-1580587771525-78b9dba3b914?auto=format&fit=crop&w=640&q=70", "rollover_days": 3, "status": "available"},
            {"id": "L-81123-02", "corridor": "Stoner Rd", "lat": 37.4418, "lon": -105.5095, "address": "5110 Stoner Rd, Blanca, CO 81123", "homeowner": "G. Montoya", "phone": "719-555-0219", "hazard": "Dead Cedar Leaning Toward Wellhouse", "hazard_severity": "Medium", "home_photo": "https://images.unsplash.com/photo-1564013799919-ab600027ffc6?auto=format&fit=crop&w=640&q=70", "rollover_days": 4, "status": "available"},
            {"id": "L-81123-03", "corridor": "Highway 160 Frontage", "lat": 37.4285, "lon": -105.4370, "address": "18420 US-160, Fort Garland, CO 81133", "homeowner": "L. Archuleta", "phone": "719-555-0234", "hazard": "Creek-Bank Willow & Cottonwood Root Heave", "hazard_severity": "High", "home_photo": "https://images.unsplash.com/photo-1576941089067-2de3c901e126?auto=format&fit=crop&w=640&q=70", "rollover_days": 2, "status": "available"},
            {"id": "L-81123-04", "corridor": "Highway 160 Frontage", "lat": 37.4260, "lon": -105.4315, "address": "18690 US-160, Fort Garland, CO 81133", "homeowner": "T. Becker", "phone": "719-555-0247", "hazard": "Broken Boughs Hanging Over Roofline", "hazard_severity": "High", "home_photo": "https://images.unsplash.com/photo-1600047509807-ba8f99d2cdde?auto=format&fit=crop&w=640&q=70", "rollover_days": 1, "status": "available"},
        ],
    },
}

DEFAULT_STORMS = [
    {
        "id": "STM-2026-1121",
        "title": "Sangre de Cristo High-Wind & Heavy Wet Snow Cell",
        "rating": 7.8,
        "phase": "During Storm",
        "distance_miles": 28.4,
        "eta_window": "Today 2:30 PM - 6:00 PM MST",
        "trend": "Increasing / Intensifying",
        "corridor_expanding": True,
        "heading": "Moving ENE toward Fort Garland & La Veta Pass (Drive time to heading: 42 min)",
        "drive_time_to_storm": "34 min",
        "drive_time_to_heading": "42 min",
        "hazards": ["High Wind (65 mph gusts)", "Heavy Wet Snow (8-14 in)", "Localized Creek Flooding"],
        "trees_over_structures_est": 47,
        "post_storm_rating": None,
        "actual_results": "Live gusts reaching 65 mph; heavy wet snow loading cottonwoods and pines along river and creek corridors.",
        "dismissed": False,
    },
    {
        "id": "STM-2026-1115",
        "title": "San Luis Valley Pre-Winter Squall Line",
        "rating": 6.4,
        "phase": "Post-Storm",
        "distance_miles": 14.0,
        "eta_window": "Passed Nov 15, 2026",
        "trend": "Slowing Down / Dissipating",
        "corridor_expanding": False,
        "heading": "Cleared east past Mosca Pass",
        "drive_time_to_storm": "18 min",
        "drive_time_to_heading": "31 min",
        "hazards": ["High Wind (52 mph)", "Brief Flash Runoff"],
        "trees_over_structures_est": 19,
        "post_storm_rating": 6.9,
        "actual_results": "Verified 19 residential parcels with limbs or trees over roofs/fences; 11 immediate hazard flags logged.",
        "dismissed": False,
    },
]

TENANTS = {
    "baileys": {
        "tenant_id": "T-BAILEYS",
        "username": "baileys",
        "password": "d2pass",
        "short_name": "Bailey's",
        "company_legal_name": "Bailey's Complete Off Grid & Tree Ops",
        "vitals_address": "4962 Stoner Rd, Blanca, CO 81123",
        "zips": ["81101", "81123"],
        "tier": "Member",
        "as_is_agreed": False,
        "white_glove_accounting": True,
        "white_glove_balance": 1250.00,
        "white_glove_ledger": [
            {"date": "2026-11-01", "desc": "Initial White-Glove Pre-Pay Deposit", "amount": 1500.00},
            {"date": "2026-11-10", "desc": "White-Glove Dispatch & Conversion Package", "amount": -250.00},
        ],
        "emails": ["bailey@example.com", OPS_EMAIL],
        "phones": ["719-555-0199"],
        "stripe_card_last4": "4242",
        "appt_spread_hours": 1.5,
        "storm_watch_radius_miles": 75.0,
        "liability_agreed": False,
        "active_route": {
            "started": False,
            "zip": "81101",
            "requested_count": 4,
            "stops": [],
            "current_index": 0,
            "runner_name": "D3 Runner #1",
            "runner_pin": "4821",
            "handoff_log": [],
            "driving_to_next_sec": 420,
            "total_driving_sec": 1680,
            "talk_time_sec": 540,
            "baseline_talk_sec": 180,
            "safety_alarm": None,
        },
        "d5_state": {
            "current_index": 0,
            "appointments": [
                {
                    "appt_id": "APT-501",
                    "time": "10:00 AM",
                    "spread_hours": 1.5,
                    "address": "412 North River Rd, Alamosa, CO 81101",
                    "homeowner": "M. Delgado",
                    "phone": "719-555-0114",
                    "hazard": "Mature Cottonwood Over Roof / Dead Limb",
                    "photo": "https://images.unsplash.com/photo-1568605114967-8130f3a36994?auto=format&fit=crop&w=640&q=70",
                    "outcome": "Scheduled",
                    "callback_note": "",
                },
                {
                    "appt_id": "APT-502",
                    "time": "11:30 AM",
                    "spread_hours": 1.5,
                    "address": "905 4th St, Alamosa, CO 81101",
                    "homeowner": "C. Henderson",
                    "phone": "719-555-0142",
                    "hazard": "Leaning Aspen Over Detached Garage",
                    "photo": "https://images.unsplash.com/photo-1512917774080-9991f1c4c750?auto=format&fit=crop&w=640&q=70",
                    "outcome": "Scheduled",
                    "callback_note": "",
                },
            ],
            "ad_hoc_cards": [],
            "driving_to_next_sec": 360,
            "total_driving_sec": 1260,
            "talk_time_sec": 480,
            "baseline_talk_sec": 240,
        },
        "usage_history": [
            {"date": "2026-11-19", "leads_run": 14, "ad_hocs": 2, "appointments_set": 5, "callbacks": 3, "missed_texts": 7, "revenue": 1450.0},
            {"date": "2026-11-20", "leads_run": 18, "ad_hocs": 3, "appointments_set": 7, "callbacks": 4, "missed_texts": 9, "revenue": 2100.0},
            {"date": "2026-11-21", "leads_run": 12, "ad_hocs": 1, "appointments_set": 4, "callbacks": 2, "missed_texts": 5, "revenue": 950.0},
        ],
    },
    "valley_canopy": {
        "tenant_id": "T-VALLEY",
        "username": "valley",
        "password": "d2pass",
        "short_name": "Valley Canopy",
        "company_legal_name": "Valley Canopy & Storm Response LLC",
        "vitals_address": "110 San Juan Ave, Alamosa, CO 81101",
        "zips": ["81101"],
        "tier": "Pilot",
        "as_is_agreed": False,
        "white_glove_accounting": False,
        "white_glove_balance": 0.0,
        "white_glove_ledger": [],
        "emails": ["ops@valleycanopy.example"],
        "phones": ["719-555-0310"],
        "stripe_card_last4": "8819",
        "appt_spread_hours": 1.5,
        "storm_watch_radius_miles": 60.0,
        "liability_agreed": False,
        "active_route": {
            "started": False,
            "zip": "81101",
            "requested_count": 3,
            "stops": [],
            "current_index": 0,
            "runner_name": "D3 Pilot Runner",
            "runner_pin": "9012",
            "handoff_log": [],
            "driving_to_next_sec": 240,
            "total_driving_sec": 720,
            "talk_time_sec": 210,
            "baseline_talk_sec": 180,
            "safety_alarm": None,
        },
        "d5_state": {
            "current_index": 0,
            "appointments": [
                {
                    "appt_id": "APT-601",
                    "time": "01:00 PM",
                    "spread_hours": 1.5,
                    "address": "1120 4th St, Alamosa, CO 81101",
                    "homeowner": "D. Chavez",
                    "phone": "719-555-0158",
                    "hazard": "Storm-Damaged Spruce Crown Over Porch",
                    "photo": "https://images.unsplash.com/photo-1600585154340-be6161a56a0c?auto=format&fit=crop&w=640&q=70",
                    "outcome": "Scheduled",
                    "callback_note": "",
                }
            ],
            "ad_hoc_cards": [],
            "driving_to_next_sec": 180,
            "total_driving_sec": 540,
            "talk_time_sec": 150,
            "baseline_talk_sec": 180,
        },
        "usage_history": [
            {"date": "2026-11-18", "leads_run": 8, "ad_hocs": 0, "appointments_set": 2, "callbacks": 1, "missed_texts": 4, "revenue": 0.0},
            {"date": "2026-11-21", "leads_run": 10, "ad_hocs": 1, "appointments_set": 3, "callbacks": 2, "missed_texts": 6, "revenue": 0.0},
        ],
    },
}

STORMS = [dict(s) for s in DEFAULT_STORMS]

BROADCAST_LOG = [
    {
        "id": "BRD-101",
        "created_at": "2026-11-21 09:15",
"created_at": "2026-11-21 09:15",
        "target_zip": "81101",
        "channel": "SMS + Voice Alert",
        "message": "High-wind & snow-load limb check available today along North River Rd & 4th St in 81101.",
        "recipients_est": 6,
        "callbacks_primed": True,
    }
]

APPENDED_FILES = [
    {
        "id": "APP-01",
        "uploaded_at": "2026-11-21 08:40",
        "filename": "alamosa_81101_storm_parcels_append.csv",
        "target_zip": "81101",
        "rows_added": 2,
        "notes": "Seeded overflow storm parcels for corridor clustering",
    }
]

PRIMED_CALLBACK_LISTS = [
    {
        "list_id": "CB-LIST-101",
        "source_broadcast": "BRD-101",
        "target_zip": "81101",
        "primed_at": "2026-11-21 09:20",
        "status": "Primed & Ready",
        "items": [
            {"homeowner": "M. Delgado", "phone": "719-555-0114", "address": "412 North River Rd, Alamosa, CO 81101", "priority": "High"},
            {"homeowner": "R. Trujillo", "phone": "719-555-0129", "address": "618 North River Rd, Alamosa, CO 81101", "priority": "Medium"},
            {"homeowner": "C. Henderson", "phone": "719-555-0142", "address": "905 4th St, Alamosa, CO 81101", "priority": "High"},
        ],
    }
]

PUBLICATION_TEMPLATES = {
    "sms": {
        "id": "sms",
        "title": "1. SMS Text Outreach (3 Triggers)",
        "category": "SMS Trigger Copy",
        "allowed_vars": ["{{ homeowner_name }}", "{{ d2_business_name }}", "{{ appointment_date }}", "{{ appointment_time }}", "{{ d2_phone }}"],
        "body": (
            "Hi {{ homeowner_name }}, {{ d2_business_name }} is in your neighborhood checking storm-flagged limbs. "
            "Your free ground check is scheduled for {{ appointment_date }} at {{ appointment_time }}. "
            "Reply or call {{ d2_phone }} with questions."
        ),
    },
    "hazard": {
        "id": "hazard",
        "title": "2. Canopy Control Hazard Flag Printout",
        "category": "Hazard Sheet",
        "allowed_vars": ["{{ homeowner_name }}", "{{ property_address }}", "{{ scan_date }}", "{{ species_1 }}", "{{ species_2 }}", "{{ species_3 }}"],
        "body": (
            "CANOPY CONTROL HAZARD FLAG REPORT\n"
            "Homeowner: {{ homeowner_name }}\n"
            "Property: {{ property_address }}\n"
            "Scan Date: {{ scan_date }}\n\n"
            "Methodology: High-resolution corridor canopy screening identifying structural overhang, deadwood, and wind/snow load exposure.\n"
            "Flagged Species: {{ species_1 }}, {{ species_2 }}, {{ species_3 }}\n"
            "Next Step: On-site ground check recommended to verify limb clearance and structural safety."
        ),
    },
    "letter": {
        "id": "letter",
        "title": "3. D2-to-Homeowner Introductory Letter",
        "category": "Introductory Letter",
        "allowed_vars": ["{{ homeowner_name }}", "{{ property_address }}", "{{ d2_business_name }}", "{{ d2_years_in_business }}", "{{ d2_credentials }}", "{{ d2_phone }}"],
        "body": (
            "Dear {{ homeowner_name }},\n\n"
            "During recent corridor canopy screening near {{ property_address }}, our system identified storm-flagged potentially hazardous trees "
            "overhanging structures or accessways.\n\n"
            "Canopy Control partners with {{ d2_business_name }} ({{ d2_years_in_business }} years in business; {{ d2_credentials }}) "
            "to provide a no-obligation ground safety inspection while crews are working on your street. "
            "To confirm a convenient time, call {{ d2_phone }}."
        ),
    },
}


# ---------------------------------------------------------------------------
# HELPER FUNCTIONS: CLUSTERING, TELEMETRY, SCOREBOARD & FILTERS
# ---------------------------------------------------------------------------

def haversine_miles(lat1, lon1, lat2, lon2):
    r = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def precluster_zip_leads(zip_code, limit=None):
    zdata = ZIP_CLUSTERS.get(zip_code) or next(iter(ZIP_CLUSTERS.values()))
    pool = [dict(item) for item in zdata["leads"] if item.get("status") != "completed_today"]
    if not pool:
        pool = [dict(item) for item in zdata["leads"]]

    ordered = []
    remaining = pool[:]
    current = remaining.pop(0)
    ordered.append(current)
    while remaining:
        same_corridor = [x for x in remaining if x["corridor"] == current["corridor"]]
        candidates = same_corridor if same_corridor else remaining
        nxt = min(candidates, key=lambda x: haversine_miles(current["lat"], current["lon"], x["lat"], x["lon"]))
        remaining.remove(nxt)
        ordered.append(nxt)
        current = nxt

    if limit is not None:
        ordered = ordered[: max(1, min(int(limit), len(ordered)))]

    sequenced = []
    for idx, lead in enumerate(ordered, start=1):
        entry = dict(lead)
        entry["stop_number"] = idx
        entry["completed"] = False
        entry["dwell_sec"] = 95 + (idx * 35)
        entry["drive_leg_sec"] = 180 + (idx * 45)
        entry["runner_assigned"] = None
        sequenced.append(entry)
    return sequenced, zdata


def compute_tenant_usage_totals(tenant, start_date=None, end_date=None):
    rows = tenant.get("usage_history", [])
    filtered = []
    for r in rows:
        d = r["date"]
        if start_date and d < start_date:
            continue
        if end_date and d > end_date:
            continue
        filtered.append(r)

    live_ad_hocs = len(tenant.get("d5_state", {}).get("ad_hoc_cards", []))
    totals = {
        "leads_run": sum(x["leads_run"] for x in filtered),
        "ad_hocs": sum(x["ad_hocs"] for x in filtered) + live_ad_hocs,
        "appointments_set": sum(x["appointments_set"] for x in filtered),
        "callbacks": sum(x["callbacks"] for x in filtered),
        "missed_texts": sum(x["missed_texts"] for x in filtered),
        "revenue": sum(x["revenue"] for x in filtered),
    }
    return totals, filtered


def get_pinned_scoreboard():
    agg = {
        "pilot_count": sum(1 for t in TENANTS.values() if t["tier"] == "Pilot"),
        "member_count": sum(1 for t in TENANTS.values() if t["tier"] == "Member"),
        "leads_run": 0,
        "ad_hocs": 0,
        "appointments_set": 0,
        "callbacks": 0,
        "missed_texts": 0,
        "revenue": 0.0,
    }
    for t in TENANTS.values():
        u, _ = compute_tenant_usage_totals(t)
        for k in ["leads_run", "ad_hocs", "appointments_set", "callbacks", "missed_texts", "revenue"]:
            agg[k] += u[k]
    return agg


def current_role():
    return session.get("role")


def current_tenant():
    tid = session.get("tenant_id")
    if tid and tid in TENANTS:
        return TENANTS[tid]
    return None


def fmt_duration(seconds):
    mins = int(seconds) // 60
    secs = int(seconds) % 60
    return f"{mins}m {secs:02d}s"


def active_storms_for_tenant(tenant):
    radius = float(tenant.get("storm_watch_radius_miles", 75.0))
    return [
        s for s in STORMS
        if not s.get("dismissed") and float(s.get("rating", 0)) > 5.0 and float(s.get("distance_miles", 9999)) <= radius
    ]


def parse_appended_rows(raw_text, target_zip, filename):
    zdata = ZIP_CLUSTERS.setdefault(
        target_zip,
        {
            "zip": target_zip,
            "city": f"Territory {target_zip}, CO",
            "cluster_name": f"Appended Cluster {target_zip}",
            "est_mpg": 16.0,
            "leads": [],
        },
    )
    added = 0
    lines = [ln.strip() for ln in (raw_text or "").splitlines() if ln.strip()]
    for line in lines:
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 2 and parts[0].lower() in ("address", "street", "addr"):
            continue
        addr = parts[0] if len(parts) >= 1 and parts[0] else f"{100 + len(zdata['leads'])} Appended Way, {target_zip}"
        owner = parts[1] if len(parts) >= 2 and parts[1] else "Appended Homeowner"
        phone = parts[2] if len(parts) >= 3 and parts[2] else "719-555-0499"
        hazard = parts[3] if len(parts) >= 4 and parts[3] else f"Appended Hazard ({filename})"
        corridor = parts[4] if len(parts) >= 5 and parts[4] else f"Appended Corridor {target_zip}"
        idx = len(zdata["leads"]) + 1
        zdata["leads"].append({
            "id": f"L-{target_zip}-APP-{idx:02d}",
            "corridor": corridor,
            "lat": 37.4700 + (idx * 0.002),
            "lon": -105.8650 - (idx * 0.002),
            "address": addr,
            "homeowner": owner,
            "phone": phone,
            "hazard": hazard,
            "hazard_severity": "High",
            "home_photo": "https://images.unsplash.com/photo-1568605114967-8130f3a36994?auto=format&fit=crop&w=640&q=70",
            "rollover_days": 1,
            "status": "available",
        })
        added += 1

    if added == 0:
        idx = len(zdata["leads"]) + 1
        zdata["leads"].append({
            "id": f"L-{target_zip}-APP-{idx:02d}",
            "corridor": f"Appended Corridor {target_zip}",
            "lat": 37.4700 + (idx * 0.002),
            "lon": -105.8650 - (idx * 0.002),
            "address": f"{250 + idx} Appended Ave, {target_zip}",
            "homeowner": "Appended Contact",
            "phone": "719-555-0400",
            "hazard": f"Imported from {filename}",
            "hazard_severity": "Medium",
            "home_photo": "https://images.unsplash.com/photo-1570129477492-45c003edd2be?auto=format&fit=crop&w=640&q=70",
            "rollover_days": 1,
            "status": "available",
        })
        added = 1

    return added


def prime_callback_list_from_broadcast(broadcast_entry):
    z = broadcast_entry["target_zip"]
    zdata = ZIP_CLUSTERS.get(z) or next(iter(ZIP_CLUSTERS.values()))
    items = []
    for lead in zdata["leads"][:5]:
        items.append({
            "homeowner": lead["homeowner"],
            "phone": lead["phone"],
            "address": lead["address"],
            "priority": lead.get("hazard_severity", "High"),
        })
    cb_id = f"CB-LIST-{len(PRIMED_CALLBACK_LISTS) + 101}"
    cb_list = {
        "list_id": cb_id,
        "source_broadcast": broadcast_entry["id"],
        "target_zip": z,
        "primed_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "status": "Primed & Ready",
        "items": items,
    }
    PRIMED_CALLBACK_LISTS.insert(0, cb_list)
    broadcast_entry["callbacks_primed"] = True
    for t in TENANTS.values():
        if z in t.get("zips", []):
            t["usage_history"][-1]["callbacks"] += len(items)
    return cb_list


def render_publication_vars(template_text, context):
    rendered = template_text
    for key, val in context.items():
        rendered = rendered.replace("{{ " + key + " }}", str(val))
    return rendered


# ---------------------------------------------------------------------------
# AUTH & ROLE ROUTING
# ---------------------------------------------------------------------------

@app.route("/", methods=["GET"])
def root():
    if current_role() == "admin":
        return redirect(url_for("d6_switchboard"))
    if current_role() == "d2" and current_tenant():
        return redirect(url_for("d2_home"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = (request.form.get("username") or "").strip().lower()
        password = (request.form.get("password") or "").strip()

        if username == "admin" and password == "admin123":
            session.clear()
            session["role"] = "admin"
            return redirect(url_for("d6_switchboard"))

        for tid, t in TENANTS.items():
            if username == t["username"].lower() and password == t["password"]:
                session.clear()
                session["role"] = "d2"
                session["tenant_id"] = tid
                return redirect(url_for("d2_home"))

        error = "Invalid username or password for D2 or Admin role."

    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# D2 ROUTES: HOME, BUY LEADS, D3 LIVE VIEW, D5 LIVE VIEW, REPORTS, ACCOUNT, STORM
# ---------------------------------------------------------------------------

@app.route("/d2/home")
def d2_home():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))

    route = t["active_route"]
    completed_count = sum(1 for s in route.get("stops", []) if s.get("completed"))
    total_stops = len(route.get("stops", []))
    if route.get("started"):
        status_label = "Active (Live)"
    elif total_stops > 0:
        status_label = "Standby (Staged)"
    else:
        status_label = "Idle"

    return render_template(
        "d2_home.html",
        tenant=t,
        active_nav="home",
        active_storms=active_storms_for_tenant(t),
        status_label=status_label,
        completed_count=completed_count,
        total_stops=total_stops,
        flash_msg=None,
    )


@app.route("/d2/buy-leads", methods=["GET", "POST"])
def d2_buy_leads():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))

    flash_msg = None
    if request.method == "POST":
        action = request.form.get("action")
        if action == "accept_as_is":
            t["as_is_agreed"] = True
            flash_msg = "As-Is Lead Sale Agreement accepted for this Member account."
        elif action == "stage_batch":
            if t["tier"] == "Member" and not t.get("as_is_agreed"):
                flash_msg = "Please accept the first-time 'Leads Sold As-Is' agreement below before purchasing/staging Member leads."
            else:
                z = request.form.get("zip_code") or t["zips"][0]
                zdata = ZIP_CLUSTERS.get(z) or next(iter(ZIP_CLUSTERS.values()))
                avail = len(zdata["leads"])
                qty = int(request.form.get("qty") or avail)
                qty = max(1, min(qty, avail))
                stops, _ = precluster_zip_leads(z, limit=qty)
                t["active_route"]["zip"] = z
                t["active_route"]["requested_count"] = qty
                t["active_route"]["stops"] = stops
                t["active_route"]["current_index"] = 0
                t["active_route"]["started"] = False
                flash_msg = f"Staged {qty} pre-clustered fuel-saving leads in {z} ({zdata['cluster_name']}). Route is in Standby until started in D3 Live View."

    zip_summaries = [
        {
            "zip": zc,
            "city": zinfo["city"],
            "cluster_name": zinfo["cluster_name"],
            "count": len(zinfo["leads"]),
            "est_mpg": zinfo["est_mpg"],
        }
        for zc, zinfo in ZIP_CLUSTERS.items()
    ]

    return render_template(
        "d2_buy_leads.html",
        tenant=t,
        active_nav="buy_leads",
        active_storms=active_storms_for_tenant(t),
        zip_summaries=zip_summaries,
        flash_msg=flash_msg,
    )


@app.route("/d2/d3-live", methods=["GET", "POST"])
def d2_d3_live():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))

    route = t["active_route"]
    flash_msg = None

    if request.method == "POST":
        act = request.form.get("action")
        if act == "pick_count":
            z = request.form.get("zip_code") or route.get("zip") or "81101"
            zdata = ZIP_CLUSTERS.get(z) or next(iter(ZIP_CLUSTERS.values()))
            cnt = int(request.form.get("lead_count") or len(zdata["leads"]))
            cnt = max(1, min(cnt, len(zdata["leads"])))
            stops, _ = precluster_zip_leads(z, limit=cnt)
            route["zip"] = z
            route["requested_count"] = cnt
            route["stops"] = stops
            route["current_index"] = 0
            route["started"] = False
            flash_msg = f"Selected {cnt} leads in {z} (Standby). Click Start Route when D3 is ready."
        elif act == "start_route":
            if not route.get("stops"):
                stops, _ = precluster_zip_leads(route.get("zip", "81101"), limit=route.get("requested_count", 4))
                route["stops"] = stops
                route["current_index"] = 0
            route["started"] = True
            for s in route["stops"]:
                if not s.get("runner_assigned"):
                    s["runner_assigned"] = route["runner_name"]
            flash_msg = "D3 Live View started! Active stop highlighted in RED."
        elif act == "nav_back":
            if route.get("stops"):
                route["current_index"] = max(0, route["current_index"] - 1)
        elif act == "nav_next":
            if route.get("stops"):
                route["current_index"] = min(len(route["stops"]) - 1, route["current_index"] + 1)
        elif act == "complete_stop":
            stops = route.get("stops", [])
            idx = route.get("current_index", 0)
            if stops and 0 <= idx < len(stops):
                stops[idx]["completed"] = True
                stops[idx]["runner_assigned"] = route["runner_name"]
                lead_id = stops[idx]["id"]
                for zc in ZIP_CLUSTERS.values():
                    for pool_lead in zc["leads"]:
                        if pool_lead["id"] == lead_id:
                            pool_lead["status"] = "completed_today"
                route["driving_to_next_sec"] = 210
                route["total_driving_sec"] += 210
                if idx + 1 < len(stops):
                    route["current_index"] = idx + 1
                flash_msg = f"Stop #{stops[idx]['stop_number']} marked Complete."
        elif act == "simulate_talk_dwell":
            stops = route.get("stops", [])
            idx = route.get("current_index", 0)
            if stops and 0 <= idx < len(stops):
                stops[idx]["dwell_sec"] += 150
                route["talk_time_sec"] += 150
                flash_msg = f"Extended stop dwell logged on Stop #{stops[idx]['stop_number']} (inferred talk time updated)."
        elif act == "safety_alarm":
            stops = route.get("stops", [])
            idx = route.get("current_index", 0)
            active_stop = stops[idx] if stops else {"stop_number": 1, "address": t["vitals_address"], "homeowner": "Unknown", "dwell_sec": 0}
            route["safety_alarm"] = {
                "triggered_at": datetime.now().strftime("%H:%M:%S"),
                "stop_number": active_stop["stop_number"],
                "address": active_stop["address"],
                "homeowner": active_stop["homeowner"],
                "dwell_time": fmt_duration(active_stop.get("dwell_sec", 0)),
                "runner": route["runner_name"],
                "acknowledged": False,
            }
            flash_msg = f"SAFETY ALARM TRIGGERED at Stop #{active_stop['stop_number']} ({active_stop['address']})!"
        elif act == "ack_alarm":
            if route.get("safety_alarm"):
                route["safety_alarm"]["acknowledged"] = True
                flash_msg = "Safety Alarm acknowledged by D2."
        elif act == "handoff_runner":
            new_runner = (request.form.get("new_runner") or "D3 Relief Runner").strip()
            new_pin = (request.form.get("new_pin") or "7394").strip()
            prev_runner = route["runner_name"]
            cur_stop = route["current_index"] + 1
            route["runner_name"] = new_runner
            route["runner_pin"] = new_pin
            route["handoff_log"].append({
                "from_runner": prev_runner,
                "to_runner": new_runner,
                "at_stop": cur_stop,
                "new_pin": new_pin,
            })
            flash_msg = f"Route handed off from {prev_runner} to {new_runner} starting at Stop #{cur_stop} (PIN {new_pin})."

    stops = route.get("stops", [])
    cur_idx = min(route.get("current_index", 0), max(0, len(stops) - 1))
    cur_stop = stops[cur_idx] if stops else None
    completed_count = sum(1 for s in stops if s.get("completed"))
    long_dwell = bool(cur_stop and cur_stop.get("dwell_sec", 0) > route.get("baseline_talk_sec", 180) + 120)

    return render_template(
        "d2_d3_live.html",
        tenant=t,
        active_nav="d3",
        active_storms=active_storms_for_tenant(t),
        route=route,
        stops=stops,
        cur_stop=cur_stop,
        completed_count=completed_count,
        long_dwell=long_dwell,
        zip_clusters=ZIP_CLUSTERS,
        fmt_duration=fmt_duration,
        flash_msg=flash_msg,
    )


@app.route("/d2/d3-live/packet.pdf")
def d2_d3_packet_pdf():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))

    route = t["active_route"]
    stops = route.get("stops") or precluster_zip_leads(route.get("zip", "81101"), limit=route.get("requested_count", 4))[0]

    lines_per_page = []
    for s in stops:
        lines_per_page.append([
            f"STOP #{s['stop_number']} OF {len(stops)} - {t['short_name']} DROP PACKET",
            f"Address: {s['address']} ({s['corridor']})",
            f"Part 1: Introductory Letter to Homeowner ({s['homeowner']})",
            f"Part 2: Canopy Control Hazard Flag Printout - {s['hazard']}",
            f"Ops Contact: {OPS_EMAIL} (SMS excluded from drop packet)",
        ])

    objects = [
        "1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
    ]
    page_obj_nums = []
    content_obj_nums = []
    next_id = 3
    for _ in lines_per_page:
        page_obj_nums.append(next_id)
        content_obj_nums.append(next_id + 1)
        next_id += 2
    font_obj_num = next_id

    kids_str = " ".join(f"{n} 0 R" for n in page_obj_nums)
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_nums)} >>\nendobj\n")

    for p_num, c_num, p_lines in zip(page_obj_nums, content_obj_nums, lines_per_page):
        objects.append(
            f"{p_num} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_obj_num} 0 R >> >> /Contents {c_num} 0 R >>\nendobj\n"
        )
        stream_parts = ["BT", "/F1 13 Tf", "54 720 Td", "18 TL"]
        for line in p_lines:
            safe = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            stream_parts.append(f"({safe}) Tj T*")
        stream_parts.append("ET")
        stream_data = "\n".join(stream_parts)
        objects.append(
            f"{c_num} 0 obj\n<< /Length {len(stream_data.encode('latin-1'))} >>\nstream\n{stream_data}\nendstream\nendobj\n"
        )

    objects.append(f"{font_obj_num} 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")

    pdf_buf = io.BytesIO()
    pdf_buf.write(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(pdf_buf.tell())
        pdf_buf.write(obj.encode("latin-1"))
    xref_pos = pdf_buf.tell()
    pdf_buf.write(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    pdf_buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf_buf.write(f"{off:010d} 00000 n \n".encode("latin-1"))
    pdf_buf.write(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    pdf_buf.seek(0)
    filename = f"{t['short_name'].lower().replace(' ', '_')}_route_packet_stop1_to_{len(stops)}.pdf"
    return send_file(pdf_buf, mimetype="application/pdf", as_attachment=True, download_name=filename)


@app.route("/d2/d5-live", methods=["GET", "POST"])
def d2_d5_live():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))

    d5 = t["d5_state"]
    appts = d5["appointments"]
    flash_msg = None

    if request.method == "POST":
        act = request.form.get("action")
        if act == "prev_appt":
            d5["current_index"] = max(0, d5["current_index"] - 1)
        elif act == "next_appt":
            d5["current_index"] = min(max(0, len(appts) - 1), d5["current_index"] + 1)
        elif act == "set_callback":
            if appts:
                idx = min(d5["current_index"], len(appts) - 1)
                appts[idx]["outcome"] = "Callback Requested"
                appts[idx]["callback_note"] = (request.form.get("callback_note") or "Follow up call").strip()
                t["usage_history"][-1]["callbacks"] += 1
                flash_msg = f"Callback set for {appts[idx]['homeowner']}."
        elif act == "reset_appt":
            if appts:
                idx = min(d5["current_index"], len(appts) - 1)
                new_time = (request.form.get("new_time") or "02:30 PM").strip()
                appts[idx]["time"] = new_time
                appts[idx]["outcome"] = "Rescheduled"
                flash_msg = f"Appointment reset to {new_time} (spread: {t['appt_spread_hours']} hrs)."
        elif act == "add_adhoc":
            if t["tier"] != "Member":
                flash_msg = "Engine search & ad hoc hazard cards are available for paid Members (similar to D3 Pilot lookup)."
            else:
                addr = (request.form.get("adhoc_address") or "742 San Juan Ave, Alamosa, CO 81101").strip()
                haz = (request.form.get("adhoc_hazard") or "Overhanging Pine Limb Over Structure").strip()
                card = {
                    "appt_id": f"ADHOC-{len(d5['ad_hoc_cards']) + 101}",
                    "time": "Ad Hoc",
                    "spread_hours": t["appt_spread_hours"],
                    "address": addr,
                    "homeowner": "Engine Lookup / Ad Hoc",
                    "phone": "-",
                    "hazard": haz,
                    "photo": "https://images.unsplash.com/photo-1570129477492-45c003edd2be?auto=format&fit=crop&w=640&q=70",
                    "outcome": "Ad Hoc Scheduled",
                    "callback_note": "",
                }
                d5["ad_hoc_cards"].append(card)
                appts.append(card)
                d5["current_index"] = len(appts) - 1
                flash_msg = f"Ad hoc hazard card added ({addr}) - counted toward lead usage reporting."

    cur_idx = min(d5["current_index"], max(0, len(appts) - 1))
    cur_appt = appts[cur_idx] if appts else None

    return render_template(
        "d2_d5_live.html",
        tenant=t,
        active_nav="d5",
        active_storms=active_storms_for_tenant(t),
        d5=d5,
        appts=appts,
        cur_appt=cur_appt,
        fmt_duration=fmt_duration,
        flash_msg=flash_msg,
    )


@app.route("/d2/reports")
def d2_reports():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))

    _, rows = compute_tenant_usage_totals(t)
    return render_template(
        "d2_reports.html",
        tenant=t,
        active_nav="reports",
        active_storms=active_storms_for_tenant(t),
        rows=rows,
        flash_msg=None,
    )


@app.route("/d2/reports/download")
def d2_report_csv():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))
    stream = (request.args.get("stream") or "d3").lower()
    day = request.args.get("day") or datetime.now().strftime("%Y-%m-%d")
    match = next((x for x in t.get("usage_history", []) if x["date"] == day), {"date": day, "leads_run": 0, "ad_hocs": 0, "appointments_set": 0, "callbacks": 0, "missed_texts": 0})
    csv_text = (
        "tenant,stream,date,leads_run,ad_hocs,appointments_set,callbacks,missed_texts\n"
        f"{t['short_name']},{stream.upper()},{match['date']},{match['leads_run']},{match['ad_hocs']},{match['appointments_set']},{match['callbacks']},{match['missed_texts']}\n"
    )
    buf = io.BytesIO(csv_text.encode("utf-8"))
    return send_file(buf, mimetype="text/csv", as_attachment=True, download_name=f"{t['username']}_{stream}_{day}.csv")


@app.route("/d2/account", methods=["GET", "POST"])
def d2_account():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))

    flash_msg = None
    if request.method == "POST":
        act = request.form.get("action")
        if act == "save_contacts_prefs":
            new_email = (request.form.get("new_email") or "").strip()
            new_phone = (request.form.get("new_phone") or "").strip()
            card4 = (request.form.get("stripe_last4") or "").strip()
            pw = (request.form.get("new_password") or "").strip()
            spread = float(request.form.get("appt_spread_hours") or t["appt_spread_hours"])
            radius = float(request.form.get("storm_watch_radius_miles") or t["storm_watch_radius_miles"])

            if new_email and new_email not in t["emails"]:
                t["emails"].append(new_email)
            if new_phone and new_phone not in t["phones"]:
                t["phones"].append(new_phone)
            if len(card4) == 4 and card4.isdigit():
                t["stripe_card_last4"] = card4
            if pw:
                t["password"] = pw
            t["appt_spread_hours"] = max(0.5, min(spread, 6.0))
            t["storm_watch_radius_miles"] = max(5.0, min(radius, 500.0))
            flash_msg = "Account preferences, contacts, appointment spread, and Storm Watch Radius saved."
        elif act == "white_glove_prepay":
            amt = float(request.form.get("prepay_amount") or 0)
            if amt > 0 and t.get("white_glove_accounting"):
                t["white_glove_balance"] = round(t["white_glove_balance"] + amt, 2)
                t["white_glove_ledger"].append({
                    "date": datetime.now().strftime("%Y-%m-%d"),
                    "desc": "D2 Pre-Pay Top-Up",
                    "amount": amt,
                })
                flash_msg = f"Added ${amt:.2f} to White-Glove pre-pay balance."

    return render_template(
        "d2_account.html",
        tenant=t,
        active_nav="account",
        active_storms=active_storms_for_tenant(t),
        flash_msg=flash_msg,
    )


@app.route("/d2/stormwatcher", methods=["GET", "POST"])
def d2_stormwatcher():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))

    flash_msg = None
    if request.method == "POST":
        act = request.form.get("action")
        if act == "agree_liability":
            if request.form.get("accept_box") == "yes":
                t["liability_agreed"] = True
                flash_msg = "Liability acknowledgment recorded. Storm tracking metrics are now displayed."
            else:
                flash_msg = "Please check the agreement box first."
        elif act == "remove_storm":
            sid = request.form.get("storm_id")
            if request.form.get("confirm_are_you_sure") == "yes":
                for s in STORMS:
                    if s["id"] == sid:
                        s["dismissed"] = True
                flash_msg = f"Storm notice {sid} removed after confirmation."
            else:
                flash_msg = "Please confirm 'Are you sure?' before removing a watched or during-storm notice."

    return render_template(
        "d2_stormwatcher.html",
        tenant=t,
        active_nav="stormwatcher",
        active_storms=active_storms_for_tenant(t),
        visible_storms=active_storms_for_tenant(t),
        flash_msg=flash_msg,
    )


@app.route("/d2/board/<tenant_id>")
def d2_account_board(tenant_id):
    if tenant_id in TENANTS:
        session["role"] = "d2"
        session["tenant_id"] = tenant_id
        return redirect(url_for("d2_home"))
    return redirect(url_for("d6_tenants"))


# ---------------------------------------------------------------------------
# D6 ADMIN ROUTES: SWITCHBOARD, BROADCASTER, TENANTS, GLOBAL REPORTS & PUBS
# ---------------------------------------------------------------------------

def require_admin():
    return current_role() == "admin"


@app.route("/d6/switchboard", methods=["GET", "POST"])
def d6_switchboard():
    if not require_admin():
        return redirect(url_for("login"))

    flash_msg = None
    if request.method == "POST":
        act = request.form.get("action")
        if act == "append_file":
            fname = (request.form.get("append_filename") or "territory_append.csv").strip()
            target_zip = (request.form.get("append_zip") or "81101").strip()
            raw_rows = request.form.get("append_rows_text") or ""
            upload_obj = request.files.get("append_file_upload")
            if upload_obj and upload_obj.filename:
                fname = upload_obj.filename
                try:
                    raw_rows = upload_obj.read().decode("utf-8", errors="ignore")
                except Exception:
                    raw_rows = ""
            added = parse_appended_rows(raw_rows, target_zip, fname)
            APPENDED_FILES.insert(0, {
                "id": f"APP-{len(APPENDED_FILES) + 1:02d}",
                "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "filename": fname,
                "target_zip": target_zip,
                "rows_added": added,
                "notes": f"Appended to Zip {target_zip}",
            })
            flash_msg = f"Appended '{fname}' ({added} lead(s)) into Zip {target_zip}."

        elif act == "prime_callbacks":
            brd_id = request.form.get("broadcast_id")
            target_brd = next((b for b in BROADCAST_LOG if b["id"] == brd_id), None)
            if not target_brd and BROADCAST_LOG:
                target_brd = BROADCAST_LOG[0]
            if target_brd:
                cb = prime_callback_list_from_broadcast(target_brd)
                flash_msg = f"Primed callback list {cb['list_id']} from broadcast {target_brd['id']} ({len(cb['items'])} contacts saved on Switchboard)."

        elif act == "remove_callback_list":
            cb_id = request.form.get("list_id")
            before = len(PRIMED_CALLBACK_LISTS)
            PRIMED_CALLBACK_LISTS[:] = [c for c in PRIMED_CALLBACK_LISTS if c["list_id"] != cb_id]
            if len(PRIMED_CALLBACK_LISTS) < before:
                flash_msg = f"Removed callback list {cb_id} from Switchboard."

    q = (request.args.get("q") or "").strip().lower()
    filtered_tenants = {}
    for tid, t in TENANTS.items():
        hay = f"{t['short_name']} {t['company_legal_name']} {t['username']} {t['vitals_address']} {' '.join(t['zips'])}".lower()
        if not q or q in hay:
            filtered_tenants[tid] = t

    return render_template(
        "d6_switchboard.html",
        sb=get_pinned_scoreboard(),
        active_nav="switchboard",
        tenants=filtered_tenants,
        all_tenants_count=len(TENANTS),
        search_q=q,
        zip_clusters=ZIP_CLUSTERS,
        appended_files=APPENDED_FILES,
        broadcast_log=BROADCAST_LOG,
        primed_callback_lists=PRIMED_CALLBACK_LISTS,
        flash_msg=flash_msg,
    )


@app.route("/d6/switchboard/callbacks/<list_id>.csv")
def d6_callback_list_csv(list_id):
    if not require_admin():
        return redirect(url_for("login"))

    cb = next((c for c in PRIMED_CALLBACK_LISTS if c["list_id"] == list_id), None)
    if not cb:
        return redirect(url_for("d6_switchboard"))

    lines = ["list_id,source_broadcast,target_zip,homeowner,phone,address,priority"]
    for item in cb.get("items", []):
        addr_safe = item["address"].replace('"', '""')
        lines.append(
            f"{cb['list_id']},{cb['source_broadcast']},{cb['target_zip']},{item['homeowner']},{item['phone']},\"{addr_safe}\",{item['priority']}"
        )
    buf = io.BytesIO(("\n".join(lines) + "\n").encode("utf-8"))
    return send_file(buf, mimetype="text/csv", as_attachment=True, download_name=f"{list_id.lower()}_{cb['target_zip']}.csv")


@app.route("/d6/broadcaster", methods=["GET", "POST"])
def d6_broadcaster():
    if not require_admin():
        return redirect(url_for("login"))

    flash_msg = None
    if request.method == "POST":
        act = request.form.get("action")
        if act == "send_broadcast":
            t_zip = (request.form.get("broadcast_zip") or "81101").strip()
            channel = (request.form.get("broadcast_channel") or "SMS + Voice Alert").strip()
            msg = (request.form.get("broadcast_message") or "Corridor tree & storm response check-in.").strip()
            zpool = ZIP_CLUSTERS.get(t_zip, {}).get("leads", [])
            brd = {
                "id": f"BRD-{len(BROADCAST_LOG) + 101}",
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "target_zip": t_zip,
                "channel": channel,
                "message": msg,
                "recipients_est": max(1, len(zpool)),
                "callbacks_primed": False,
            }
            BROADCAST_LOG.insert(0, brd)
            if request.form.get("auto_prime_callbacks") == "yes":
                cb = prime_callback_list_from_broadcast(brd)
                flash_msg = f"Broadcast {brd['id']} sent to {t_zip} and saved primed callback list {cb['list_id']} on Switchboard."
            else:
                flash_msg = f"Broadcast {brd['id']} dispatched to Zip {t_zip}."

    return render_template(
        "d6_broadcaster.html",
        sb=get_pinned_scoreboard(),
        active_nav="broadcaster",
        zip_clusters=ZIP_CLUSTERS,
        broadcast_log=BROADCAST_LOG,
        primed_callback_lists=PRIMED_CALLBACK_LISTS,
        flash_msg=flash_msg,
    )


@app.route("/d6/tenants", methods=["GET", "POST"])
def d6_tenants():
    if not require_admin():
        return redirect(url_for("login"))

    flash_msg = None
    if request.method == "POST":
        act = request.form.get("action") or "update_tenant"
        if act == "create_tenant":
            short_name = (request.form.get("short_name") or "").strip()
            legal_name = (request.form.get("company_legal_name") or short_name).strip()
            vitals_addr = (request.form.get("vitals_address") or "4962 Stoner Rd, Blanca, CO 81123").strip()
            zips_raw = (request.form.get("zips") or "81101").strip()
            zips_list = [z.strip() for z in zips_raw.split(",") if z.strip()] or ["81101"]
            tier = request.form.get("tier") or "Pilot"
            username = (request.form.get("username") or short_name.lower().replace(" ", "_") or "new_d2").strip().lower()
            password = (request.form.get("password") or "d2pass").strip()
            wg_checked = request.form.get("white_glove_accounting") == "yes"
            wg_bal = float(request.form.get("wg_initial_balance") or 0.0)

            base_key = "".join(ch for ch in username if ch.isalnum() or ch == "_") or f"tenant_{len(TENANTS) + 1}"
            tid = base_key
            suffix = 2
            while tid in TENANTS:
                tid = f"{base_key}_{suffix}"
                suffix += 1

            TENANTS[tid] = {
                "tenant_id": f"T-{tid.upper()}",
                "username": tid,
                "password": password,
                "short_name": short_name or tid.title(),
                "company_legal_name": legal_name or (short_name or tid.title()),
                "vitals_address": vitals_addr,
                "zips": zips_list,
                "tier": tier,
                "as_is_agreed": False,
                "white_glove_accounting": wg_checked,
                "white_glove_balance": round(wg_bal, 2),
                "white_glove_ledger": (
                    [{"date": datetime.now().strftime("%Y-%m-%d"), "desc": "Initial White-Glove Deposit", "amount": round(wg_bal, 2)}]
                    if wg_checked and wg_bal > 0
                    else []
                ),
                "emails": [OPS_EMAIL],
                "phones": ["719-555-0199"],
                "stripe_card_last4": "4242",
                "appt_spread_hours": 1.5,
                "storm_watch_radius_miles": 75.0,
                "liability_agreed": False,
                "active_route": {
                    "started": False,
                    "zip": zips_list[0],
                    "requested_count": 4,
                    "stops": [],
                    "current_index": 0,
                    "runner_name": f"{short_name or tid.title()} Runner",
                    "runner_pin": "5510",
                    "handoff_log": [],
                    "driving_to_next_sec": 0,
                    "total_driving_sec": 0,
                    "talk_time_sec": 0,
                    "baseline_talk_sec": 180,
                    "safety_alarm": None,
                },
                "d5_state": {
                    "current_index": 0,
                    "appointments": [],
                    "ad_hoc_cards": [],
                    "driving_to_next_sec": 0,
                    "total_driving_sec": 0,
                    "talk_time_sec": 0,
                    "baseline_talk_sec": 180,
                },
                "usage_history": [
                    {"date": datetime.now().strftime("%Y-%m-%d"), "leads_run": 0, "ad_hocs": 0, "appointments_set": 0, "callbacks": 0, "missed_texts": 0, "revenue": 0.0}
                ],
            }
            flash_msg = f"Created new D2 tenant '{TENANTS[tid]['short_name']}' (login: {tid} / {password})."

        elif act == "update_tenant":
            tid = request.form.get("tenant_id")
            if tid in TENANTS:
                t = TENANTS[tid]
                t["tier"] = request.form.get("tier") or t["tier"]
                t["white_glove_accounting"] = request.form.get("white_glove_accounting") == "yes"
                deposit = float(request.form.get("wg_deposit") or 0.0)
                if deposit != 0:
                    t["white_glove_balance"] = round(t["white_glove_balance"] + deposit, 2)
                    t["white_glove_ledger"].append({
                        "date": datetime.now().strftime("%Y-%m-%d"),
                        "desc": "Admin White-Glove Credit Adjustment",
                        "amount": round(deposit, 2),
                    })
                flash_msg = f"Updated settings for {t['short_name']}."

    q = (request.args.get("q") or "").strip().lower()
    focus_tid = (request.args.get("focus") or "").strip()
    filtered_tenants = {}
    for tid, t in TENANTS.items():
        hay = f"{t['short_name']} {t['company_legal_name']} {t['username']} {t['vitals_address']} {' '.join(t['zips'])}".lower()
        if not q or q in hay:
            filtered_tenants[tid] = t

    return render_template(
        "d6_tenants.html",
        sb=get_pinned_scoreboard(),
        active_nav="tenants",
        tenants=filtered_tenants,
        search_q=q,
        focus_tid=focus_tid,
        flash_msg=flash_msg,
    )


@app.route("/d6/global-reports")
def d6_global_reports():
    if not require_admin():
        return redirect(url_for("login"))

    preset = (request.args.get("preset") or "").strip()
    search_q = (request.args.get("q") or "").strip()
    start_dt = (request.args.get("start_date") or "").strip()
    end_dt = (request.args.get("end_date") or "").strip()

    today = datetime.now().date()
    days_map = {"last_week": 7, "30d": 30, "60d": 60, "90d": 90}
    if preset in days_map and not start_dt:
        start_dt = (today - timedelta(days=days_map[preset])).strftime("%Y-%m-%d")
        end_dt = today.strftime("%Y-%m-%d")

    q_lower = search_q.lower()
    matched_tenants = []
    agg = {"leads_run": 0, "ad_hocs": 0, "appointments_set": 0, "callbacks": 0, "missed_texts": 0, "revenue": 0.0}

    for t in TENANTS.values():
        hay = f"{t['short_name']} {t['company_legal_name']} {t['username']} {' '.join(t['zips'])}".lower()
        if q_lower and q_lower not in hay:
            continue
        totals, _ = compute_tenant_usage_totals(t, start_date=start_dt or None, end_date=end_dt or None)
        matched_tenants.append({"tenant": t, "totals": totals})
        for k in agg:
            agg[k] += totals[k]

    return render_template(
        "d6_global_reports.html",
        sb=get_pinned_scoreboard(),
        active_nav="global_reports",
        preset=preset,
        search_q=search_q,
        start_dt=start_dt,
        end_dt=end_dt,
        agg=agg,
        matched_tenants=matched_tenants,
        flash_msg=None,
    )


@app.route("/d6/publications")
def publications_page():
    if not require_admin():
        return redirect(url_for("login"))

    contractors = [
        {"id": tid, "name": t["short_name"], "contact_name": t["company_legal_name"]}
        for tid, t in TENANTS.items()
    ]
    selected_id = request.args.get("tenant_id") or (contractors[0]["id"] if contractors else None)
    selected_tenant = next((c for c in contractors if c["id"] == selected_id), None)

    lead_packets = []
    if selected_id and selected_id in TENANTS:
        t = TENANTS[selected_id]
        scan_date_str = datetime.now().strftime("%Y-%m-%d")
        d2_phone = t["phones"][0] if t.get("phones") else "719-555-0199"
        for z in t.get("zips", []):
            for lead in ZIP_CLUSTERS.get(z, {}).get("leads", []):
                ctx = {
                    "homeowner_name": lead["homeowner"],
                    "property_address": lead["address"],
                    "scan_date": scan_date_str,
                    "d2_business_name": t["company_legal_name"],
                    "d2_years_in_business": "12+",
                    "d2_credentials": "Licensed & Insured Tree Mitigation",
                    "d2_phone": d2_phone,
                    "appointment_date": scan_date_str,
                    "appointment_time": "10:30 AM",
                    "species_1": lead["hazard"],
                    "species_2": "Corridor Limb Overhang",
                    "species_3": "Root / Crown Exposure",
                }
                sms_proof = render_publication_vars(PUBLICATION_TEMPLATES["sms"]["body"], ctx)
                hazard_proof = render_publication_vars(PUBLICATION_TEMPLATES["hazard"]["body"], ctx)
                letter_proof = render_publication_vars(PUBLICATION_TEMPLATES["letter"]["body"], ctx)

                subject = f"Canopy Control Hazard Packet - {lead['homeowner']} ({lead['address']})"
                gmail_body = f"{letter_proof}\n\n---\n{hazard_proof}"
                gmail_url = f"https://mail.google.com/mail/?view=cm&fs=1&su={quote(subject)}&body={quote(gmail_body)}"

                lead_packets.append({
                    "lead": {
                        "homeowner_name": lead["homeowner"],
                        "property_address": lead["address"],
                        "scan_date": scan_date_str,
                    },
                    "sms_proof": sms_proof,
                    "hazard_proof": hazard_proof,
                    "letter_proof": letter_proof,
                    "gmail_url": gmail_url,
                })

    return render_template(
        "publications.html",
        sb=get_pinned_scoreboard(),
        active_nav="publications",
        canopy_gmail=OPS_EMAIL,
        contractors=contractors,
        selected_tenant=selected_tenant,
        lead_packets=lead_packets,
        templates=PUBLICATION_TEMPLATES,
        flash_msg=None,
    )


@app.route("/d6/publications/ai-compose", methods=["POST"])
def publications_ai_compose():
    if not require_admin():
        return jsonify({"error": "unauthorized"}), 401
    data = request.get_json(silent=True) or {}
    target = data.get("target") or "letter"
    instruction = (data.get("instruction") or "").strip()
    draft = (data.get("current_draft") or PUBLICATION_TEMPLATES.get(target, {}).get("body", "")).strip()
    if instruction:
        draft = f"{draft}\n\n[Refined note: {instruction}]"
    return jsonify({"draft": draft, "engine": "Canopy Local Composer"})


@app.route("/d6/publications/update", methods=["POST"])
def publications_update():
    if not require_admin():
        return jsonify({"error": "unauthorized"}), 401
    data = request.get_json(silent=True) or {}
    tpl_id = data.get("id")
    body = data.get("body")
    if tpl_id in PUBLICATION_TEMPLATES and body is not None:
        PUBLICATION_TEMPLATES[tpl_id]["body"] = body
        return jsonify({"ok": True})
    return jsonify({"error": "invalid template id"}), 400


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
