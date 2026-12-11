import re
import io
import math
from datetime import datetime, timedelta
from urllib.parse import quote
from flask import Flask, jsonify, redirect, render_template, request, send_file, session, url_for
import secrets
import os
import json


# --- CANOPY_PILOT_DEMO_PARTNER_BLOCK ---
import os as _os
import json as _json
import requests as _requests

def _supabase_tenant_headers():
    url = (_os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    key = (
        _os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        or _os.environ.get("SUPABASE_KEY")
        or _os.environ.get("SUPABASE_ANON_KEY")
        or ""
    ).strip()
    if not url or not key:
        return None, None
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    }
    return f"{url}/rest/v1/canopy-command", headers

def save_tenant_to_supabase(tid, tenant_dict):
    if not tid or not isinstance(tenant_dict, dict):
        return False
    endpoint, headers = _supabase_tenant_headers()
    if not endpoint:
        return False
    try:
        payload = [{
            "id": str(tid).strip().lower(),
            "data": tenant_dict,
        }]
        resp = _requests.post(endpoint, headers=headers, data=_json.dumps(payload), timeout=6)
        return resp.status_code in (200, 201, 204)
    except Exception:
        return False

def load_tenants_from_supabase(tenants_dict):
    endpoint, headers = _supabase_tenant_headers()
    loaded_ids = set()
    if endpoint:
        try:
            read_headers = dict(headers)
            read_headers.pop("Prefer", None)
            resp = _requests.get(f"{endpoint}?select=id,data", headers=read_headers, timeout=6)
            if resp.status_code == 200:
                rows = resp.json() or []
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    rid = str(row.get("id") or "").strip().lower()
                    if not rid or rid.startswith("__"):
                        continue
                    rdata = row.get("data")
                    if isinstance(rdata, dict):
                        tenants_dict[rid] = rdata
                        loaded_ids.add(rid)
        except Exception:
            pass
    ensure_demo_and_partner_defaults(tenants_dict)
    if endpoint and "baileys" in tenants_dict and "baileys" not in loaded_ids:
        save_tenant_to_supabase("baileys", tenants_dict["baileys"])
    return tenants_dict

DEFAULT_MONTHLY_LEADS_PER_ZIP = 25

def calculate_zip_monthly_capacity(zips_raw):
    if not zips_raw:
        return 0
    if isinstance(zips_raw, str):
        zips = [z.strip() for z in zips_raw.split(",") if z.strip()]
    else:
        zips = [str(z).strip() for z in zips_raw if str(z).strip()]
    return len(zips) * DEFAULT_MONTHLY_LEADS_PER_ZIP

def calculate_pilot_trial_cap(zips_raw, pct=0.20):
    monthly_vol = calculate_zip_monthly_capacity(zips_raw)
    if monthly_vol <= 0:
        return 0
    return max(1, round(monthly_vol * pct))

def _enforce_cleared_zips(td):
    if isinstance(td, dict) and td.get("zips_cleared"):
        td["zips"] = []
        td["assigned_zips"] = []
        td["reserved_zips"] = []

def ensure_demo_and_partner_defaults(tenants_dict):
    if not isinstance(tenants_dict, dict):
        return tenants_dict
    demo = tenants_dict.setdefault("demo", {
        "tenant_id": "demo",
        "username": "demo",
        "company_name": "Demo Tree Service (Live Preview)",
        "tier": "Demo",
        "status": "Active",
        "zips": ["81101", "28202"],
        "monthly_zip_volume": 50,
        "trial_lead_cap": 10,
        "leads_delivered": 7,
        "value_delivered": 245,
        "notes": "Persistent screen-share demo board for live phone calls."
    })
    demo.setdefault("active_route", "home")
    demo.setdefault("d5", {})
    demo.setdefault("d5_state", {"queue": "Scheduled", "calls_today": 14, "appts_booked": 4})

    baileys = tenants_dict.setdefault("baileys", {
        "tenant_id": "T-BAILEYS",
        "username": "baileys",
        "password": os.environ.get("CANOPY_DEFAULT_TENANT_PASSWORD", ""),
        "short_name": "Bailey's",
        "company_name": "Baileys Complete Tree Service",
        "company_legal_name": "Baileys Complete Tree Service",
        "vitals_address": "1138 Bridges Street, Shelby, NC 28150",
        "city": "Shelby",
        "state": "NC",
        "service_area": "Shelby, NC (28150, 28151, 28152)",
        "zips": ["28150", "28151", "28152"],
        "assigned_zips": ["28150", "28151", "28152"],
        "reserved_zips": ["28150", "28151", "28152"],
        "tier": "Pre-Release Partner",
        "is_founding_partner": True,
        "amount_due": 0,
        "status": "Active",
        "email": "baileystreeservicetoday@gmail.com",
        "emails": ["baileystreeservicetoday@gmail.com"],
        "phones": [],
        "leads_delivered": 0,
        "value_delivered": 0,
        "appt_spread_hours": 1.5,
        "storm_watch_radius_miles": 75.0,
        "active_route": {
            "started": False,
            "zip": "28150",
            "canvasser_routes": [],
            "inspector_routes": [],
            "current_index": 0,
        },
        "d5": {},
        "d5_state": {"queue": "Scheduled"},
    })
    for _tk, _tv in list(tenants_dict.items()):
        _enforce_cleared_zips(_tv)
    return tenants_dict
    baileys.setdefault("short_name", "Bailey's")
    baileys.setdefault("company_name", "Bailey's Complete Tree Service")
    baileys.setdefault("company_legal_name", "Bailey's Complete Tree Service")
    baileys.setdefault("vitals_address", "1138 Bridges Street, Shelby, NC 28150")
    baileys.setdefault("zips", ["28150", "28151", "28152"])
    baileys.setdefault("email", "baileystreeservicetoday@gmail.com")
    baileys.setdefault("is_founding_partner", True)
    baileys.setdefault("amount_due", 0)

    for tid, t in tenants_dict.items():
        if not isinstance(t, dict):
            continue
        t.setdefault("tier", "Pilot")
        zips = t.get("zips", [])
        if isinstance(zips, str):
            zips = [z.strip() for z in zips.split(",") if z.strip()]
            t["zips"] = zips
        if zips and not t.get("assigned_zips"):
            t["assigned_zips"] = list(zips)
        if zips and not t.get("reserved_zips"):
            t["reserved_zips"] = list(zips)
        t.setdefault("city", "")
        t.setdefault("state", "")
        monthly_vol = calculate_zip_monthly_capacity(zips)
        t.setdefault("monthly_zip_volume", monthly_vol)
        t.setdefault("trial_lead_cap", calculate_pilot_trial_cap(zips))
        t.setdefault("leads_delivered", 0)
        t.setdefault("value_delivered", t.get("leads_delivered", 0) * 35)
        t.setdefault("active_route", "home")
        t.setdefault("d5", {})
        t.setdefault("d5_state", {"queue": "Scheduled"})

    johnny_zips = ["28086", "28087", "28090"]
    johnny = tenants_dict.setdefault("johnny", {
        "tenant_id": "T-JOHNNY",
        "username": "johnny",
        "password": os.environ.get("CANOPY_DEFAULT_TENANT_PASSWORD", ""),
        "short_name": "Johnny",
        "company_name": "Johnny's Canopy & Storm Service",
        "company_legal_name": "Johnny's Canopy & Storm Service",
        "vitals_address": "Kings Mountain, NC 28086",
        "city": "Kings Mountain",
        "state": "NC",
        "service_area": "Kings Mountain, NC (28086, 28087, 28090)",
        "zips": list(johnny_zips),
        "assigned_zips": list(johnny_zips),
        "reserved_zips": list(johnny_zips),
        "tier": "Pre-Release Partner",
        "is_founding_partner": True,
        "amount_due": 0,
        "status": "Active",
        "email": "",
        "emails": [],
        "phones": [],
        "leads_delivered": 0,
        "value_delivered": 0,
        "appt_spread_hours": 1.5,
        "storm_watch_radius_miles": 75.0,
        "active_route": {
            "started": False,
            "zip": johnny_zips[0],
            "canvasser_routes": [],
            "inspector_routes": [],
            "current_index": 0,
        },
        "d5": {},
        "d5_state": {"queue": "Scheduled"},
    })
    johnny.setdefault("short_name", "Johnny")
    johnny.setdefault("company_name", "Johnny's Canopy & Storm Service")
    johnny.setdefault("company_legal_name", "Johnny's Canopy & Storm Service")
    johnny.setdefault("city", "Kings Mountain")
    johnny.setdefault("state", "NC")
    johnny.setdefault("zips", list(johnny_zips))
    johnny.setdefault("assigned_zips", list(johnny_zips))
    johnny.setdefault("reserved_zips", list(johnny_zips))
    johnny.setdefault("tier", "Pre-Release Partner")
    johnny.setdefault("is_founding_partner", True)
    johnny.setdefault("amount_due", 0)
    johnny.setdefault("status", "Active")
    johnny.setdefault("active_route", {
        "started": False,
        "zip": johnny_zips[0],
        "canvasser_routes": [],
        "inspector_routes": [],
        "current_index": 0,
    })
    johnny.setdefault("d5", {})
    johnny.setdefault("d5_state", {"queue": "Scheduled"})
    if "save_tenant_to_supabase" in globals():
        try:
            save_tenant_to_supabase("johnny", johnny)
        except Exception:
            pass

    return tenants_dict
# --- END_CANOPY_PILOT_DEMO_PARTNER_BLOCK ---


app = Flask(__name__)

import re as _re

def format_phone_number(raw_val):
    txt = str(raw_val or "").strip()
    if not txt:
        return ""
    digits = _re.sub(r"\D+", "", txt)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) == 10:
        return f"({digits[0:3]}) {digits[3:6]}-{digits[6:10]}"
    return txt

app.jinja_env.globals['fmt_phone'] = format_phone_number
AGREED_BILLING_RULES = {
    "trial_days": 30,
    "trial_free_leads": 20,
    "upfront_charge_usd": 0.0,
    "cancel_anytime": True,
    "included_inventory_bank": 950,
    "homeowner_occupied_only": True,
    "solo_active_zip_monthly_usd": 50.0,
    "multi_zip_active_monthly_usd": 35.0,
    "reserved_extra_zip_monthly_usd": 5.0,
    "founding_partner_base_monthly_usd": 0.0,
    "sms_unit_cod_usd": 1.0,
    "sms_queue_batch_trigger_usd": 25.0,
    "leads_adhoc_queue_batch_trigger_usd": 35.0,
    "adhoc_min_usd": 5.0,
    "adhoc_max_usd": 10.0,
    "adhoc_already_paid_usd": 0.0,
    "month_end_combined_floor_usd": 35.0,
    "voip_monthly_rate_usd": 19.0,
    "pause_and_release_zips_on_unreachable_low_usage_trial": True,
}


def _ensure_billing_and_voip_prerelease(tenant_obj):
    if not isinstance(tenant_obj, dict):
        return {}
    if "_ensure_voip_sms_state" in globals():
        voip = _ensure_voip_sms_state(tenant_obj)
    else:
        voip = tenant_obj.setdefault("voip_sms", {})
        voip.setdefault("dispatch_phone", "(704) 689-5798")
        voip.setdefault("monthly_rate_usd", 19.0)
        voip.setdefault("per_sms_rate_usd", 1.0)
        voip.setdefault("billing_enabled", False)
        voip.setdefault("live_provider_enabled", False)
        voip.setdefault("mode", "standby_unbilled")
        tenant_obj.setdefault("sms_outbox_queue", [])

    voip["prerelease_ready"] = True
    voip["live_cutover_deferred"] = True

    tier_name = str(tenant_obj.get("tier") or tenant_obj.get("plan") or "").lower()
    short_name = str(tenant_obj.get("short_name") or "").lower()
    is_founding = ("founding" in tier_name or "pre-release" in tier_name or "bailey" in short_name)

    billing = tenant_obj.setdefault("billing_state", {})
    billing["rules"] = dict(AGREED_BILLING_RULES)
    billing["is_founding_partner"] = is_founding
    billing["base_monthly_usd"] = 0.0 if is_founding else billing.get("base_monthly_usd", 35.0)
    billing["status"] = billing.get("status") or ("founding_prerelease_standby" if is_founding else "trial_standby")
    billing["live_billing_active"] = False
    billing.setdefault("queues", {
        "texts_cod_usd": 0.0,
        "leads_adhoc_usd": 0.0,
        "zip_territory_usd": 0.0,
    })
    billing.setdefault("month_end_estimated_usd", 0.0)
    return {"voip_sms": voip, "billing_state": billing}

app.jinja_env.globals['billing_rules'] = AGREED_BILLING_RULES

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

TENANTS = {}
load_tenants_from_supabase(TENANTS)

STORMS = []

BROADCAST_LOG = []

APPENDED_FILES = []

PRIMED_CALLBACK_LISTS = []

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
    real_tenants = [
        t for t in TENANTS.values()
        if isinstance(t, dict) and not t.get("is_mock") and not t.get("mock")
    ]
    agg = {
        "pilot_count": sum(1 for t in real_tenants if str(t.get("tier", "Pilot")).lower() == "pilot"),
        "member_count": sum(1 for t in real_tenants if str(t.get("tier", "")).lower() == "member"),
        "leads_run": 0,
        "ad_hocs": 0,
        "appointments_set": 0,
        "callbacks": 0,
        "missed_texts": 0,
        "revenue": 0.0,
    }
    for t in real_tenants:
        u, _ = compute_tenant_usage_totals(t)
        for k in ["leads_run", "ad_hocs", "appointments_set", "callbacks", "missed_texts", "revenue"]:
            agg[k] += u[k]
    return agg



def _gen_4digit_pin(exclude_pin=None):
    for _ in range(20):
        cand = f"{secrets.randbelow(9000) + 1000:04d}"
        if cand != str(exclude_pin or ""):
            return cand
    return "4829"

def _ensure_route_pin(r_entry, default_pin="1811", rotate_now=False):
    if not isinstance(r_entry, dict):
        return default_pin
    from datetime import timezone, timedelta
    now = datetime.now(timezone.utc)
    exp_raw = r_entry.get("pin_expires_at")
    expired = False
    if exp_raw:
        try:
            exp_dt = datetime.fromisoformat(str(exp_raw))
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=timezone.utc)
            expired = now >= exp_dt
        except Exception:
            expired = True
    cur_pin = str(r_entry.get("pin") or "").strip()
    if not cur_pin or expired or rotate_now:
        prev = cur_pin if cur_pin else default_pin
        new_pin = prev if (not cur_pin and not expired and not rotate_now and default_pin) else _gen_4digit_pin(prev)
        if rotate_now or expired:
            new_pin = _gen_4digit_pin(prev)
        r_entry["pin"] = new_pin
        r_entry["pin_issued_at"] = now.isoformat()
        r_entry["pin_expires_at"] = (now + timedelta(hours=24)).isoformat()
    elif not exp_raw:
        r_entry["pin_issued_at"] = now.isoformat()
        r_entry["pin_expires_at"] = (now + timedelta(hours=24)).isoformat()
    return r_entry["pin"]


@app.context_processor
def inject_canopy_admin_flags():
    is_admin = bool(session.get("role") == "admin" or session.get("admin_logged_in"))
    return {"is_d2_admin": is_admin}

def current_role():
    return session.get("role")


def current_tenant():
    for _tid, _tdata in TENANTS.items():
        if not isinstance(_tdata, dict):
            continue
        _tier_val = ("Pre-Release Partner" if (_tid == "baileys" or _tdata.get("username") == "baileys" or _tdata.get("is_founding_partner")) else str(_tdata.get("tier", "Pilot"))).strip()
        if _tier_val.lower() in ("pre-release partner", "founding partner", "founding member & partner"):
            _tdata["tier"] = "Pre-Release Partner"
            _tdata.setdefault("is_founding_partner", True)
            _tdata["amount_due"] = 0

    req_tid = (request.args.get("tenant") or "").strip()
    if req_tid and req_tid in TENANTS:
        session["active_d2_tenant"] = req_tid
        if session.get("role") == "admin" or session.get("admin_logged_in"):
            if isinstance(TENANTS[req_tid], dict):
                _ensure_billing_and_voip_prerelease(TENANTS[req_tid])
            return TENANTS[req_tid]
        session["tenant_id"] = req_tid
        return TENANTS[req_tid]

    if session.get("role") == "admin" or session.get("admin_logged_in"):
        for cand in (session.get("active_d2_tenant"), session.get("tenant_id"), "baileys"):
            if cand and cand in TENANTS:
                return TENANTS[cand]

    tid = session.get("tenant_id")
    if tid and tid in TENANTS:
        return TENANTS[tid]
    return None


def fmt_duration(seconds):
    try:
        val = max(0, int(float(seconds or 0)))
    except Exception:
        val = 0
    mins = val // 60
    secs = val % 60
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

def _verify_callback_phone_double_lock(phone_raw, phone_confirm_raw="", verified_flag=False):
    p1 = "".join(ch for ch in str(phone_raw or "") if ch.isdigit())
    p2 = "".join(ch for ch in str(phone_confirm_raw or "") if ch.isdigit())
    if len(p1) < 10:
        return False, "A valid 10-digit homeowner phone number is required."
    if p2:
        if p1 != p2:
            return False, "Phone numbers do not match. Re-enter both fields to verify."
        return True, p1
    if bool(verified_flag):
        return True, p1
    return False, "Double-verification required: confirm the phone number twice before setting a callback or appointment."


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
        route_pin = (request.form.get("route_pin") or "").strip()

        if route_pin:
            for tid, t in TENANTS.items():
                if not isinstance(t, dict):
                    continue
                for r in (t.get("d3_routes") or []):
                    if isinstance(r, dict) and str(r.get("pin") or "").strip() == route_pin:
                        session.clear()
                        session["role"] = "d3"
                        session["tenant_id"] = tid
                        session["d3_route_id"] = r.get("id")
                        return redirect(url_for("d2_d3_live"))
                for r in (t.get("d5_routes") or []):
                    if isinstance(r, dict) and str(r.get("pin") or "").strip() == route_pin:
                        session.clear()
                        session["role"] = "d5"
                        session["tenant_id"] = tid
                        session["d5_route_id"] = r.get("id")
                        return redirect(url_for("d2_d5_live"))
            error = "Invalid 4-digit route PIN."
            return render_template("login.html", error=error)

        admin_user = (os.environ.get("CANOPY_ADMIN_USER") or "admin").strip().lower()
        admin_pass = (os.environ.get("CANOPY_ADMIN_PASSWORD") or "admin123").strip()
        if username == admin_user and password == admin_pass:
            session.clear()
            session["role"] = "admin"
            session["admin_logged_in"] = True
            return redirect(url_for("d6_switchboard"))

        for tid, t in TENANTS.items():
            if username == t["username"].lower() and password == t["password"]:
                session.clear()
                session["role"] = "d2"
                session["tenant_id"] = tid
                return redirect(url_for("d2_home"))

        error = "Invalid username, password, or route PIN."

    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# D2 ROUTES: HOME, BUY LEADS, D3 LIVE VIEW, D5 LIVE VIEW, REPORTS, ACCOUNT, STORM
# ---------------------------------------------------------------------------

_ZIP_WEATHER_CACHE = {}

def _fetch_zip_weather_summary(zips):
    clean_zips = [str(z).strip()[:5] for z in (zips or []) if str(z).strip()]
    if not clean_zips:
        return {
            "d2_shortname": "Territory",
            "crew_light": "green",
            "canvasser_light": "green",
            "hazard_counts": {"winds": 0, "snow": 0, "rain": 0},
            "top_storm": None,
            "in_radius_count": 0,
        }
    primary_zip = clean_zips[0]
    now_ts = datetime.utcnow().timestamp()
    cached = _ZIP_WEATHER_CACHE.get(primary_zip)
    if cached and (now_ts - cached.get("ts", 0)) < 900:
        return cached["data"]

    winds_ct = 0
    snow_ct = 0
    rain_ct = 0
    top_storm = None
    crew_light = "green"
    canvasser_light = "green"

    try:
        geo_url = "https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode({
            "name": primary_zip,
            "count": 1,
            "language": "en",
            "format": "json",
        })
        req = urllib.request.Request(geo_url, headers={"User-Agent": "CanopyCommand/1.0"})
        with urllib.request.urlopen(req, timeout=3) as resp:
            gdata = json.loads(resp.read().decode("utf-8"))
        results = gdata.get("results") or []
        if results:
            lat = results[0].get("latitude")
            lon = results[0].get("longitude")
            place = results[0].get("name") or primary_zip
            wx_url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,precipitation,rain,snowfall,wind_speed_10m,wind_gusts_10m,weather_code",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
            })
            wreq = urllib.request.Request(wx_url, headers={"User-Agent": "CanopyCommand/1.0"})
            with urllib.request.urlopen(wreq, timeout=3) as wresp:
                wdata = json.loads(wresp.read().decode("utf-8"))
            cur = wdata.get("current") or {}
            gust = float(cur.get("wind_gusts_10m") or cur.get("wind_speed_10m") or 0.0)
            snow = float(cur.get("snowfall") or 0.0)
            rain = float(cur.get("rain") or cur.get("precipitation") or 0.0)

            if gust >= 25.0:
                winds_ct = max(1, int(gust // 15))
            if snow > 0.0:
                snow_ct = max(1, int(round(snow * 2)) or 1)
            if rain >= 0.05:
                rain_ct = max(1, int(round(rain * 10)) or 1)

            total_haz = winds_ct + snow_ct + rain_ct
            if total_haz >= 3 or gust >= 40.0:
                crew_light = "red"
                canvasser_light = "yellow"
                top_storm = {"name": f"{place} ({primary_zip}) Gusts {gust:.0f} mph", "distance_mi": 4, "rating": 4}
            elif total_haz >= 1 or gust >= 20.0:
                crew_light = "green"
                canvasser_light = "green"
                top_storm = {"name": f"{place} ({primary_zip}) Wind {gust:.0f} mph", "distance_mi": 8, "rating": 2}
    except Exception:
        crew_light = "green"
        canvasser_light = "green"

    summary = {
        "crew_light": crew_light,
        "canvasser_light": canvasser_light,
        "hazard_counts": {"winds": winds_ct, "snow": snow_ct, "rain": rain_ct},
        "top_storm": top_storm,
        "in_radius_count": 1 if top_storm else 0,
    }
    _ZIP_WEATHER_CACHE[primary_zip] = {"ts": now_ts, "data": summary}
    return summary



_LIVE_D2_WX_CACHE = {}


def _wx_code_label(code):
    c = int(code or 0)
    if c == 0:
        return "Clear"
    if c in (1, 2):
        return "Partly Cloudy"
    if c == 3:
        return "Cloudy"
    if c in (45, 48):
        return "Fog"
    if c in (51, 53, 55, 56, 57):
        return "Drizzle"
    if c in (61, 63, 65, 66, 67, 80, 81, 82):
        return "Rain"
    if c in (71, 73, 75, 77, 85, 86):
        return "Snow"
    if c >= 95:
        return "Storms"
    return "Variable"

def _live_zip_weather(zips, td=None):
    clean_zips = [str(z).strip()[:5] for z in (zips or []) if str(z).strip()]
    td = td if isinstance(td, dict) else {}
    short_name = td.get("short_name") or td.get("company_legal_name") or "Territory"
    if not clean_zips:
        return {
            "d2_shortname": short_name,
            "crew_light": "green",
            "canvasser_light": "green",
            "hazard_counts": {"winds": 0, "snow": 0, "rain": 0},
            "top_storm": None,
            "in_radius_count": 0,
            "summary_line": "No assigned ZIPs",
        }

    primary_zip = clean_zips[0]
    now_ts = datetime.utcnow().timestamp()
    cached = _LIVE_D2_WX_CACHE.get(primary_zip)
    if cached and (now_ts - cached.get("ts", 0)) < 600:
        out = dict(cached["data"])
        out["d2_shortname"] = short_name
        return out

    fallback_coords = {
        "28150": (35.2921, -81.5356, "Shelby, NC"),
        "28151": (35.2921, -81.5356, "Shelby, NC"),
        "28152": (35.3318, -81.5642, "Boiling Springs, NC"),
        "81101": (37.4695, -105.8700, "Alamosa, CO"),
        "81133": (37.4278, -105.4353, "Fort Garland, CO"),
    }
    lat, lon, place_label = None, None, primary_zip
    try:
        z_url = f"https://api.zippopotam.us/us/{urllib.parse.quote(primary_zip)}"
        z_req = urllib.request.Request(z_url, headers={"User-Agent": "CanopyCommand/1.0"})
        with urllib.request.urlopen(z_req, timeout=3) as z_resp:
            z_data = json.loads(z_resp.read().decode("utf-8"))
        places = z_data.get("places") or []
        if places:
            lat = float(places[0]["latitude"])
            lon = float(places[0]["longitude"])
            place_label = f"{places[0].get('place name', primary_zip)}, {places[0].get('state abbreviation', '')}".strip(", ")
    except Exception:
        lat, lon = None, None

    if lat is None or lon is None:
        try:
            g_url = "https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode({
                "name": primary_zip, "count": 1, "language": "en", "format": "json"
            })
            g_req = urllib.request.Request(g_url, headers={"User-Agent": "CanopyCommand/1.0"})
            with urllib.request.urlopen(g_req, timeout=3) as g_resp:
                g_data = json.loads(g_resp.read().decode("utf-8"))
            res = g_data.get("results") or []
            if res:
                lat = float(res[0]["latitude"])
                lon = float(res[0]["longitude"])
                place_label = res[0].get("name") or primary_zip
        except Exception:
            pass

    if (lat is None or lon is None) and primary_zip in fallback_coords:
        lat, lon, place_label = fallback_coords[primary_zip]

    winds_ct = 0
    snow_ct = 0
    rain_ct = 0
    top_storm = None
    in_radius_count = 0
    crew_light = "green"
    canvasser_light = "green"
    summary_line = "Sunny • 64°F • Wind 6 mph"
    fetched_ok = False

    if lat is not None and lon is not None:
        try:
            wx_url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,precipitation,rain,snowfall,wind_speed_10m,wind_gusts_10m,weather_code",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "timezone": "auto",
            })
            w_req = urllib.request.Request(wx_url, headers={"User-Agent": "CanopyCommand/1.0"})
            with urllib.request.urlopen(w_req, timeout=4) as w_resp:
                w_data = json.loads(w_resp.read().decode("utf-8"))
            cur = w_data.get("current") or {}
            temp_f = cur.get("temperature_2m")
            wind_mph = float(cur.get("wind_speed_10m") or 0.0)
            gust_mph = float(cur.get("wind_gusts_10m") if cur.get("wind_gusts_10m") is not None else wind_mph)
            rain_in = float(cur.get("rain") if cur.get("rain") is not None else (cur.get("precipitation") or 0.0))
            snow_in = float(cur.get("snowfall") or 0.0)
            wcode = int(cur.get("weather_code") or 0)
            cond_label = "Sunny" if wcode == 0 else _wx_code_label(wcode)

            if gust_mph >= 20.0:
                winds_ct = max(1, int(round(gust_mph / 10.0)))
            if snow_in > 0.0 or wcode in (71, 73, 75, 77, 85, 86):
                snow_ct = max(1, int(round(snow_in * 2.0)) or 1)
            if rain_in >= 0.01 or wcode in (51, 53, 55, 61, 63, 65, 80, 81, 82, 95, 96, 99):
                rain_ct = max(1, int(round(rain_in * 20.0)) or 1)

            temp_str = f"{round(float(temp_f))}°F" if temp_f is not None else "64°F"
            disp_wind = max(wind_mph, gust_mph)
            cond_parts = [
                cond_label,
                temp_str,
                f"Wind {round(disp_wind)} mph" if disp_wind >= 1 else "Calm",
                f"Rain {rain_in:.2f} in" if rain_in > 0 else "",
                f"Snow {snow_in:.2f} in" if snow_in > 0 else "",
            ]
            summary_line = " • ".join([p for p in cond_parts if p]) or cond_label
            fetched_ok = True

            if wcode >= 95 or gust_mph >= 35.0 or (rain_in >= 0.25 and gust_mph >= 20.0):
                crew_light = "red"
                canvasser_light = "yellow"
                top_storm = {"name": summary_line, "distance_mi": 5, "rating": 4}
                in_radius_count = 1
            elif rain_ct > 0 or snow_ct > 0 or winds_ct > 0 or wcode >= 51:
                crew_light = "yellow"
                canvasser_light = "yellow"
                top_storm = {"name": summary_line, "distance_mi": 8, "rating": 3}
                in_radius_count = 1
            else:
                crew_light = "green"
                canvasser_light = "green"
        except Exception:
            pass

    data = {
        "d2_shortname": short_name,
        "crew_light": crew_light,
        "canvasser_light": canvasser_light,
        "hazard_counts": {"winds": winds_ct, "snow": snow_ct, "rain": rain_ct},
        "top_storm": top_storm,
        "in_radius_count": in_radius_count,
        "summary_line": summary_line,
    }
    if fetched_ok:
        _LIVE_D2_WX_CACHE[primary_zip] = {"ts": now_ts, "data": data}
    return data

def _cl_subdomain_for_zip(z):
    zs = str(z or "").strip()
    if zs.startswith("28"):
        return "charlotte"
    if zs.startswith("811"):
        return "pueblo"
    if zs.startswith("80"):
        return "denver"
    return "charlotte"




@app.route("/d2/home", methods=["GET"])
def d2_home():
    if "ensure_demo_and_partner_defaults" in globals() and "TENANTS" in globals():
        try:
            ensure_demo_and_partner_defaults(TENANTS)
        except Exception:
            pass

    t = current_tenant() if "current_tenant" in globals() else None
    if not t and "TENANTS" in globals() and session.get("tenant_id") in TENANTS:
        t = TENANTS[session.get("tenant_id")]
    if not t:
        return redirect(url_for("login"))

    td = t if isinstance(t, dict) else {}
    reserved_zips = _d6_tenant_zips(td) if "_d6_tenant_zips" in globals() else (td.get("zips") or td.get("assigned_zips") or [])
    if isinstance(reserved_zips, str):
        reserved_zips = [z.strip() for z in reserved_zips.split(",") if z.strip()]
    assigned_zips = [str(z).strip() for z in reserved_zips if str(z).strip()]

    # Adjoining ZIPs: explicitly configured adjoining_zips if present, else same 3-digit prefix neighbors
    adjoining_zips = []
    raw_adj = td.get("adjoining_zips")
    if isinstance(raw_adj, (list, tuple)):
        adjoining_zips = [str(z).strip() for z in raw_adj if str(z).strip()]
    elif isinstance(raw_adj, str):
        adjoining_zips = [z.strip() for z in raw_adj.split(",") if z.strip()]
    if not adjoining_zips and assigned_zips:
        prefixes = {z[:3] for z in assigned_zips if len(z) >= 3}
        zc_map = globals().get("ZIP_CLUSTERS")
        if isinstance(zc_map, dict):
            for zk in zc_map.keys():
                zs = str(zk).strip()
                if zs and zs not in assigned_zips and any(zs.startswith(p) for p in prefixes):
                    adjoining_zips.append(zs)
                    if len(adjoining_zips) >= 6:
                        break

    watch_zips = list(dict.fromkeys(assigned_zips + adjoining_zips))

    # Conditional Storm Watch only when notable local wind gusts, heavy snow, or flooding
    # are present in home or adjoining ZIPs (no continuous background weather tracking).
    storm_watch_trigger = None
    notable_tokens = (
        "wind gust", "high wind", "gusts", "wind advisory", "wind warning",
        "heavy snow", "snow warning", "winter storm", "blizzard",
        "flood", "flooding", "flood watch", "flood warning", "flash flood",
    )
    raw_alerts = []
    for src_key in ("storm_alerts", "weather_alerts", "storms"):
        sv = td.get(src_key)
        if isinstance(sv, list):
            raw_alerts.extend([x for x in sv if isinstance(x, dict)])

    for al in raw_alerts:
        azip = str(al.get("zip") or al.get("postal_code") or "").strip()
        if watch_zips and azip and azip not in watch_zips:
            continue
        haz_list = [str(h).lower() for h in (al.get("hazards") or [])]
        text_blob = " ".join([
            str(al.get("headline") or al.get("event") or al.get("summary") or al.get("title") or ""),
            " ".join(haz_list),
        ]).lower()
        gust_mph = 0.0
        try:
            gust_mph = float(al.get("wind_gust_mph") or al.get("gust_mph") or 0)
        except Exception:
            gust_mph = 0.0
        matched_kind = None
        if gust_mph >= 35 or any(k in text_blob for k in ("wind gust", "high wind", "gusts", "wind advisory", "wind warning", "winds")):
            matched_kind = "Notable Wind Gusts"
        elif any(k in text_blob for k in ("heavy snow", "snow warning", "winter storm", "blizzard", "snow")):
            matched_kind = "Heavy Snow"
        elif any(k in text_blob for k in ("flood", "flooding", "flash flood", "rain")):
            matched_kind = "Flooding"
        if matched_kind and (gust_mph >= 35 or any(tok in text_blob for tok in notable_tokens) or any(h in ("winds", "snow", "flood", "flooding") for h in haz_list)):
            storm_watch_trigger = {
                "active": True,
                "label": f"Storm Watch: {matched_kind}" + (f" ({azip})" if azip else ""),
                "url": al.get("url") or "https://www.weather.gov/",
                "notice": "Possible lead total is uncharged for either.",
            }
            break

    # Anchor Address lookup (no rigid job scheduling): find nearby Hazard Trees and Trees of Concern
    anchor_address = (request.args.get("anchor_address") or td.get("anchor_address") or "").strip()
    anchor_tokens = [w.lower() for w in re.split(r"[^a-zA-Z0-9]+", anchor_address) if len(w) >= 2]
    # Drop common street suffix words when matching if longer tokens exist
    street_suffixes = {"st", "str", "street", "rd", "road", "ave", "avenue", "blvd", "ln", "lane", "dr", "drive", "ct", "cir", "way", "hwy", "n", "s", "e", "w"}
    sig_tokens = [tok for tok in anchor_tokens if tok not in street_suffixes] or anchor_tokens

    pool = []
    zc_map = globals().get("ZIP_CLUSTERS")
    if isinstance(zc_map, dict):
        for zk, zv in zc_map.items():
            if isinstance(zv, dict):
                zcode = str(zv.get("zip") or zk or "").strip()
                for item in (zv.get("leads") or []):
                    if isinstance(item, dict) and not item.get("is_mock") and not item.get("mock"):
                        row = dict(item)
                        row.setdefault("zip", zcode)
                        pool.append(row)
    try:
        st_path = os.path.join("data", "report_state.json")
        if os.path.exists(st_path):
            import json as _json
            st_data = _json.loads(open(st_path, encoding="utf-8").read())
            for k_list in ("imported_leads", "prerelease_leads"):
                for item in (st_data.get(k_list) or []):
                    if isinstance(item, dict) and not item.get("is_mock") and not item.get("mock"):
                        pool.append(dict(item))
    except Exception:
        pass

    paid_asset_keys = set(td.get("paid_asset_keys") or [])
    anchor_hazard_items = []
    anchor_concern_items = []
    anchor_dup_paid_count = 0
    seen_anchor_keys = set()

    if anchor_address:
        for rec in pool:
            rz = str(rec.get("zip") or rec.get("postal_code") or "").strip()
            if assigned_zips and rz and rz not in assigned_zips:
                continue
            hf = rec.get("hazard_flags") or rec.get("hazard_tree_flags") or []
            cf = rec.get("tree_of_concerns_flags") or rec.get("concern_flags") or []
            has_hazard = bool(hf or rec.get("hazard") or rec.get("hazard_tree") or rec.get("has_hazard_tree")) and not rec.get("concern_only")
            has_concern = bool(cf or rec.get("concern_flag") or rec.get("tree_of_concern") or rec.get("has_tree_of_concern") or rec.get("concern_only"))
            if not (has_hazard or has_concern):
                continue
            addr_txt = str(rec.get("address") or rec.get("street_address") or rec.get("property_address") or "").strip()
            addr_low = addr_txt.lower()
            if sig_tokens and not any(tok in addr_low for tok in sig_tokens):
                continue
            rid = str(rec.get("id") or rec.get("lead_id") or "").strip()
            norm_addr = " ".join(addr_low.split())
            if has_hazard:
                h_key = f"hazard:{rid}:{rz}:{norm_addr}"
                if h_key not in seen_anchor_keys:
                    seen_anchor_keys.add(h_key)
                    if h_key in paid_asset_keys:
                        anchor_dup_paid_count += 1
                    else:
                        anchor_hazard_items.append({
                            "asset_key": h_key,
                            "id": rid,
                            "zip": rz or (assigned_zips[0] if assigned_zips else ""),
                            "address": addr_txt or "(Address pending)",
                            "entity_type": "hazard",
                            "price": 5.0,
                        })
            if has_concern:
                c_key = f"concern:{rid}:{rz}:{norm_addr}"
                if c_key not in seen_anchor_keys:
                    seen_anchor_keys.add(c_key)
                    if c_key in paid_asset_keys:
                        anchor_dup_paid_count += 1
                    else:
                        anchor_concern_items.append({
                            "asset_key": c_key,
                            "id": rid,
                            "zip": rz or (assigned_zips[0] if assigned_zips else ""),
                            "address": addr_txt or "(Address pending)",
                            "entity_type": "tree_of_concern",
                            "price": 5.0,
                        })

    anchor_summary = {
        "anchor_address": anchor_address,
        "hazard_count": len(anchor_hazard_items),
        "concern_count": len(anchor_concern_items),
        "dup_paid_count": anchor_dup_paid_count,
    }
    if anchor_address:
        td["anchored_batch"] = {
            "anchor_address": anchor_address,
            "hazard_items": anchor_hazard_items,
            "concern_items": anchor_concern_items,
            "dup_paid_count": anchor_dup_paid_count,
        }

    raw_route = td.get("active_route") if isinstance(td, dict) else {}
    route = raw_route if isinstance(raw_route, dict) else {}
    stops = list(route.get("stops") or (td.get("stops") if isinstance(td, dict) and isinstance(td.get("stops"), (list, tuple)) else None) or [])
    done_stops = sum(1 for s in stops if isinstance(s, dict) and s.get("completed"))
    appts = list(td.get("appointments") or [])
    sold_today = int(td.get("sold_today") or 0)
    zip_due_at = td.get("zip_reservation_due") or ""
    d2_callbacks = build_d2_callback_rows(td) if "build_d2_callback_rows" in globals() else []

    return render_template(
        "d2_home.html",
        d2_callbacks=d2_callbacks,
        tenant=td,
        reserved_zips=reserved_zips,
        assigned_zips=assigned_zips,
        adjoining_zips=adjoining_zips,
        storm_watch_trigger=storm_watch_trigger,
        anchor_address=anchor_address,
        anchor_summary=anchor_summary,
        anchor_matches=[],
        stops_total=len(stops),
        stops_done=done_stops,
        appts_total=len(appts),
        sold_today=sold_today,
        zip_due_at=zip_due_at,
        active_nav="home",
        flash_msg=None,
    )
def _d2_inventory_counts_for_zips(zips, include_unverified=False):
    wanted = {str(z).strip() for z in (zips or []) if str(z).strip()}
    seen_h = set()
    seen_c = set()
    hazard_rows = []
    concern_rows = []

    def _rec_lbl(rec):
        return " ".join(
            str(rec.get(k) or "").strip().lower()
            for k in ("category", "lead_type", "status", "label", "risk_label", "tier_label", "investigated_label")
            if rec.get(k)
        )

    def _has_concern(rec):
        if not isinstance(rec, dict):
            return False
        cf = rec.get("tree_of_concerns_flags") or rec.get("concern_flags") or []
        lbl = _rec_lbl(rec)
        return bool(
            cf
            or rec.get("concern_only")
            or rec.get("concern_flag")
            or rec.get("tree_of_concern")
            or rec.get("has_tree_of_concern")
            or "concern" in lbl
        )

    def _has_hazard(rec):
        if not isinstance(rec, dict) or rec.get("concern_only") or _has_concern(rec):
            return False
        hf = rec.get("hazard_flags") or rec.get("hazard_tree_flags") or []
        lbl = _rec_lbl(rec)
        return bool(
            hf
            or rec.get("hazard")
            or rec.get("hazard_tree")
            or rec.get("has_hazard_tree")
            or "hazard" in lbl
        )

    def _add_rec(rec, fallback_zip="", is_seed=False):
        if not isinstance(rec, dict) or rec.get("is_mock") or rec.get("mock"):
            return
        if is_seed and not rec.get("verified") and not include_unverified:
            return
        rz = str(rec.get("zip") or rec.get("postal_code") or fallback_zip or "").strip()
        if wanted and rz and rz not in wanted:
            return
        addr = " ".join(str(rec.get("address") or rec.get("street_address") or rec.get("property_address") or "").strip().lower().split())
        rid = str(rec.get("id") or rec.get("lead_id") or "")
        if _has_hazard(rec):
            hk = ("h", rid or addr, rz)
            if hk not in seen_h:
                seen_h.add(hk)
                item = dict(rec)
                if rz and not item.get("zip"):
                    item["zip"] = rz
                hazard_rows.append(item)
        if _has_concern(rec):
            ck = ("c", rid or addr, rz)
            if ck not in seen_c:
                seen_c.add(ck)
                item = dict(rec)
                if rz and not item.get("zip"):
                    item["zip"] = rz
                concern_rows.append(item)

    zc_map = globals().get("ZIP_CLUSTERS")
    if isinstance(zc_map, dict):
        for zk, zv in zc_map.items():
            if isinstance(zv, dict):
                zcode = str(zv.get("zip") or zk or "").strip()
                for item in (zv.get("leads") or []):
                    _add_rec(item, zcode, is_seed=True)

    try:
        import json as _json, os as _os
        st_path = _os.path.join("data", "report_state.json")
        if _os.path.exists(st_path):
            st_data = _json.loads(open(st_path, encoding="utf-8").read())
            for k_list in ("imported_leads", "prerelease_leads"):
                for item in (st_data.get(k_list) or []):
                    _add_rec(item)
    except Exception:
        pass

    return hazard_rows, concern_rows


def _d2_available_leads_for_zips(zips):
    hazard_rows, _ = _d2_inventory_counts_for_zips(zips)
    return hazard_rows


def _d2_zip_breakdown(zips, min_bank=25, extra_records=None):
    threshold = max(0, int(min_bank or 0))
    ordered = []
    for z in (zips or []):
        zs = str(z or "").strip()
        if zs and zs not in ordered:
            ordered.append(zs)
    out = []
    for zs in ordered:
        h_rows, c_rows = _d2_inventory_counts_for_zips([zs])
        c_keys = {
            (str(r.get("id") or r.get("lead_id") or ""), " ".join(str(r.get("address") or r.get("street_address") or r.get("property_address") or "").strip().lower().split()))
            for r in c_rows
        }
        h_cnt = 0
        for r in h_rows:
            k = (str(r.get("id") or r.get("lead_id") or ""), " ".join(str(r.get("address") or r.get("street_address") or r.get("property_address") or "").strip().lower().split()))
            if k not in c_keys:
                h_cnt += 1
        c_cnt = len(c_rows)
        seen_extra = set()
        for rec in (extra_records or []):
            if not isinstance(rec, dict) or rec.get("is_mock") or rec.get("mock") or rec.get("verified") is False:
                continue
            if str(rec.get("zip") or rec.get("postal_code") or "").strip() != zs:
                continue
            k = (str(rec.get("id") or rec.get("lead_id") or ""), " ".join(str(rec.get("address") or rec.get("street_address") or rec.get("property_address") or "").strip().lower().split()))
            if k in seen_extra:
                continue
            seen_extra.add(k)
            lbl = str(rec.get("category") or rec.get("lead_type") or rec.get("status") or rec.get("label") or "").strip().lower()
            is_c = bool(rec.get("tree_of_concerns_flags") or rec.get("concern_flags") or rec.get("concern_only") or rec.get("concern_flag") or rec.get("tree_of_concern") or "concern" in lbl)
            if is_c:
                c_cnt += 1
            else:
                h_cnt += 1
        tot = h_cnt + c_cnt
        if tot >= threshold:
            out.append({"zip": zs, "hazard_count": h_cnt, "concern_count": c_cnt, "total_count": tot})
    return out

def _load_adjoining_candidate_records():
    import json as _json, os as _os
    recs = []
    for rel in (_os.path.join("data", "shelby_surrounding_candidates.json"), _os.path.join("data", "adjoining_candidates.json")):
        if _os.path.exists(rel):
            try:
                raw = _json.loads(open(rel, encoding="utf-8").read())
                if isinstance(raw, list):
                    recs.extend([x for x in raw if isinstance(x, dict)])
                elif isinstance(raw, dict):
                    for k in ("leads", "candidates", "records", "items", "imported_leads"):
                        if isinstance(raw.get(k), list):
                            recs.extend([x for x in raw[k] if isinstance(x, dict)])
            except Exception:
                pass
    return recs


    zc_map = globals().get("ZIP_CLUSTERS")
    if isinstance(zc_map, dict):
        for zk, zv in zc_map.items():
            if isinstance(zv, dict):
                zcode = str(zv.get("zip") or zk or "").strip()
                for item in (zv.get("leads") or []):
                    _add_row(item, zcode)

    try:
        import json as _json, os as _os
        st_path = _os.path.join("data", "report_state.json")
        if _os.path.exists(st_path):
            st_data = _json.loads(open(st_path, encoding="utf-8").read())
            for k_list in ("imported_leads", "prerelease_leads"):
                for item in (st_data.get(k_list) or []):
                    _add_row(item)
    except Exception:
        pass

    return rows


def _format_hrs_mins(total_minutes):
    try:
        mins = max(0, int(round(float(total_minutes or 0))))
    except Exception:
        mins = 0
    hrs, rem = divmod(mins, 60)
    return f"{hrs}h {rem}m"


@app.route("/d2/buy-leads", methods=["GET", "POST"])
def d2_buy_leads():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))

    flash_msg = None
    route = t.setdefault("active_route", {})
    shelby_zips = ["28150", "28151", "28152"]
    d2_zips = shelby_zips
    auto_zip = (route.get("zip") if str(route.get("zip") or "").strip() in shelby_zips else "28150").strip()
    _raw_h_rows, _raw_c_rows = _d2_inventory_counts_for_zips(shelby_zips)
    concern_inv_rows = _raw_c_rows
    _c_keys = {(str(r.get("id") or r.get("lead_id") or ""), " ".join(str(r.get("address") or r.get("street_address") or r.get("property_address") or "").strip().lower().split())) for r in _raw_c_rows}
    hazard_inv_rows = [r for r in _raw_h_rows if (str(r.get("id") or r.get("lead_id") or ""), " ".join(str(r.get("address") or r.get("street_address") or r.get("property_address") or "").strip().lower().split())) not in _c_keys]
    territory_leads = concern_inv_rows if hazard_inv_rows == [] else hazard_inv_rows
    available_pool_qty = len(hazard_inv_rows)
    available_concern_qty = len(concern_inv_rows)
    paid_asset_keys = list(t.get("paid_asset_keys") or [])
    paid_key_set = set(paid_asset_keys)
    anchored_batch = t.get("anchored_batch") if isinstance(t.get("anchored_batch"), dict) else {"anchor_address": "", "hazard_items": [], "concern_items": [], "dup_paid_count": 0}
    anchor_haz_avail = [x for x in (anchored_batch.get("hazard_items") or []) if x.get("asset_key") not in paid_key_set]
    anchor_toc_avail = [x for x in (anchored_batch.get("concern_items") or []) if x.get("asset_key") not in paid_key_set]
    route["zip"] = auto_zip
    route.setdefault("pool_qty", 0)
    route.setdefault("rollover_leads", 0)
    if not route.get("canvasser_routes"):
        route["canvasser_routes"] = [
            {"idx": 1, "zip": auto_zip, "pin": "1811", "drops": 0, "drive_min": 0, "miles": 0.0}
        ]
    if not route.get("inspector_routes"):
        route["inspector_routes"] = [
            {"idx": 1, "zip": auto_zip, "pin": "6809", "appointments": 0, "drive_min": 0, "miles": 0.0}
        ]
    for _cr in route["canvasser_routes"]:
        _ensure_route_pin(_cr, default_pin="1811", rotate_now=False)
    for _ir in route["inspector_routes"]:
        _ensure_route_pin(_ir, default_pin="6809", rotate_now=False)
    route.setdefault("stops", [])
    route.setdefault("current_index", 0)
    route.setdefault("started", False)

    c_routes = route["canvasser_routes"]
    i_routes = route["inspector_routes"]
    is_member = (t.get("tier") == "Member")

    if request.method == "POST":
        action = request.form.get("action")
        if action == "buy_anchor_hazard":
            cnt = len(anchor_haz_avail)
            if cnt > 0:
                charge = cnt * 5.0
                t["paid_leads_count"] = int(t.get("paid_leads_count") or 0) + cnt
                for it in anchor_haz_avail:
                    ak = it.get("asset_key")
                    if ak and ak not in paid_key_set:
                        paid_key_set.add(ak)
                        paid_asset_keys.append(ak)
                t["paid_asset_keys"] = paid_asset_keys
                route["pool_qty"] = int(route.get("pool_qty") or 0) + cnt
                flash_msg = f"Purchased {cnt} Anchor Hazard Lead(s) at $5.00 each (${charge:.2f}). Unlocked for routing."
            else:
                flash_msg = "No unpurchased Anchor Hazard Leads available to buy."
        elif action == "buy_anchor_concern":
            cnt = len(anchor_toc_avail)
            if cnt > 0:
                charge = cnt * 5.0
                t["paid_concerns_count"] = int(t.get("paid_concerns_count") or 0) + cnt
                for it in anchor_toc_avail:
                    ak = it.get("asset_key")
                    if ak and ak not in paid_key_set:
                        paid_key_set.add(ak)
                        paid_asset_keys.append(ak)
                t["paid_asset_keys"] = paid_asset_keys
                route["pool_qty"] = int(route.get("pool_qty") or 0) + cnt
                flash_msg = f"Purchased {cnt} Anchor Tree(s) of Concern at $5.00 each (${charge:.2f}). Unlocked for routing."
            else:
                flash_msg = "No unpurchased Anchor Trees of Concern available to buy."
        elif action == "accept_as_is":
            t["as_is_agreed"] = True
            flash_msg = "As-Is Lead Sale Agreement accepted for this Member account."
        elif action == "buy_pool":
            if is_member and not t.get("as_is_agreed"):
                flash_msg = "Please accept the first-time 'Leads Sold As-Is' agreement below before purchasing Member leads."
            else:
                avail = len(territory_leads)
                raw_qty = request.form.get("leads_to_buy")
                bought = max(0, min(int(raw_qty) if (raw_qty is not None and str(raw_qty).strip() != "") else 0, avail))
                rollover = int(route.get("rollover_leads") or 0)
                total_pool = bought + rollover
                route["pool_qty"] = total_pool
                stops, _ = precluster_zip_leads(auto_zip, limit=max(1, total_pool)) if total_pool > 0 else ([], 0.0)
                route["stops"] = stops
                route["requested_count"] = total_pool
                route["current_index"] = 0
                route["started"] = False
                flash_msg = f"Pool updated: {bought} new + {rollover} rollover = {total_pool} total leads ready."
        elif action == "route_to_canvasser":
            idx = int(request.form.get("route_idx") or 1)
            target = next((r for r in c_routes if r["idx"] == idx), c_routes[0])
            typed_pin = (request.form.get(f"c_pin_{idx}") or "").strip()
            used_pin = typed_pin if typed_pin else _gen_4digit_pin(target.get("pin") or "1811")
            pool = int(route.get("pool_qty") or 0)
            target["zip"] = auto_zip
            target["drops"] = pool
            target["miles"] = round(pool * 1.4, 1)
            target["drive_min"] = int(round(target["miles"] * 2.2))
            if pool > 0:
                stops, _ = precluster_zip_leads(auto_zip, limit=pool)
                route["stops"] = stops
                route["requested_count"] = pool
                route["current_index"] = 0
                route["started"] = False
            target["pin"] = used_pin
            _ensure_route_pin(target, default_pin=used_pin, rotate_now=False)
            flash_msg = f"Routed {pool} drops to Canvasser #{idx} with 24h PIN {used_pin}."
        elif action == "route_to_inspector":
            idx = int(request.form.get("route_idx") or 1)
            target = next((r for r in i_routes if r["idx"] == idx), i_routes[0])
            typed_pin = (request.form.get(f"i_pin_{idx}") or "").strip()
            used_pin = typed_pin if typed_pin else _gen_4digit_pin(target.get("pin") or "6809")
            appts = int(route.get("pool_qty") or 0)
            target["zip"] = auto_zip
            target["appointments"] = appts
            target["miles"] = round(appts * 1.9, 1)
            target["drive_min"] = int(round(target["miles"] * 2.2))
            target["pin"] = used_pin
            _ensure_route_pin(target, default_pin=used_pin, rotate_now=False)
            flash_msg = f"Routed {appts} appointments to Inspector #{idx} with 24h PIN {used_pin}."
        elif action == "add_canvasser_route":
            if True:
                next_idx = len(c_routes) + 1
                c_routes.append({
                    "idx": next_idx,
                    "zip": auto_zip,
                    "pin": str(1810 + next_idx),
                    "drops": 0,
                    "drive_min": 0,
                    "miles": 0.0,
                })
                flash_msg = f"Added Canvasser #{next_idx} Route."
        elif action == "add_inspector_route":
            if True:
                next_idx = len(i_routes) + 1
                i_routes.append({
                    "idx": next_idx,
                    "zip": auto_zip,
                    "pin": str(6808 + next_idx),
                    "appointments": 0,
                    "drive_min": 0,
                    "miles": 0.0,
                })
                flash_msg = f"Added Inspector #{next_idx} Route."

    voip_status = (
        get_voip_status() if "get_voip_status" in globals()
        else (t.get("voip_status") or {"connected": False, "label": "Standby"})
    )
    total_drops = sum(int(r.get("drops") or 0) for r in c_routes)
    total_drive_min = sum(int(r.get("drive_min") or 0) for r in c_routes) + sum(int(r.get("drive_min") or 0) for r in i_routes)
    total_drive_hm = _format_hrs_mins(total_drive_min)
    for _cr in c_routes:
        _cr["drive_hm"] = _format_hrs_mins(_cr.get("drive_min") or 0)
    for _ir in i_routes:
        _ir["drive_hm"] = _format_hrs_mins(_ir.get("drive_min") or 0)
    is_locked = (is_member and not t.get("as_is_agreed"))

    anchor_haz_avail = [x for x in (anchored_batch.get("hazard_items") or []) if x.get("asset_key") not in paid_key_set]
    anchor_toc_avail = [x for x in (anchored_batch.get("concern_items") or []) if x.get("asset_key") not in paid_key_set]
    anchor_box = {
        "anchor_address": anchored_batch.get("anchor_address") or "",
        "hazard_count": len(anchor_haz_avail),
        "concern_count": len(anchor_toc_avail),
        "dup_paid_count": int(anchored_batch.get("dup_paid_count") or 0),
        "hazard_price": 5.0,
        "concern_price": 5.0,
    }
    shelby_min_bank = int(t.get("min_zip_bank") or 25)
    shelby_zip_cards = _d2_zip_breakdown(["28150", "28151", "28152"], min_bank=shelby_min_bank)
    return render_template(
        "d2_buy_leads.html",
        shelby_zip_cards=shelby_zip_cards,
        shelby_min_bank=shelby_min_bank,
        available_pool_qty=available_pool_qty,
        available_concern_qty=available_concern_qty,
        anchor_box=anchor_box,
        total_drive_hm=total_drive_hm,
        d2_zips=d2_zips,
        tenant=t,
        active_nav="buy_leads",
        active_storms=active_storms_for_tenant(t),
        johnny_weather=johnny_reserved_zips_and_weather(t) if "johnny_reserved_zips_and_weather" in globals() else None,
        route=route,
        canvasser_routes=c_routes,
        inspector_routes=i_routes,
        total_drops=total_drops,
        total_drive_min=total_drive_min,
        is_member=is_member,
        is_d2_admin=bool(session.get("role") == "admin" or session.get("admin_logged_in")),
        is_founding_partner=bool(t.get("is_founding_partner") or str(t.get("tier", "")).lower() in ("pre-release partner", "founding partner", "founding pre-release partner")),
        is_locked=is_locked,
        flash_msg=flash_msg,
        voip_status=voip_status,
    )
def _record_d3_outcome(tenant_obj, route_obj, stop_item, outcome_label, extra_info=""):
    import datetime as _dt
    ts = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    entry = {
        "timestamp": ts,
        "role": "d3_canvasser",
        "outcome": outcome_label,
        "address": (stop_item.get("address") if isinstance(stop_item, dict) else "Active Stop") or "Stop",
        "homeowner": (stop_item.get("homeowner") if isinstance(stop_item, dict) else "") or "",
        "phone": (stop_item.get("phone") if isinstance(stop_item, dict) else "-") or "-",
        "details": str(extra_info or ""),
    }
    if isinstance(route_obj, dict):
        route_obj.setdefault("outcome_log", []).append(entry)
    if isinstance(tenant_obj, dict):
        tenant_obj.setdefault("canvasser_activity_log", []).append(entry)
    if isinstance(stop_item, dict):
        stop_item.setdefault("d3_outcomes", []).append(entry)
        stop_item["d3_outcome"] = outcome_label
    return entry

@app.route("/d2/d3-live", methods=["GET", "POST"])
def d2_d3_live():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))

    route = t.setdefault("active_route", {})
    flash_msg = None
    paid_keys = set(t.get("paid_asset_keys") or [])
    already_paid_revealed = []
    seen_revealed = set()
    if paid_keys:
        candidate_pools = []
        for zc in (ZIP_CLUSTERS or {}).values():
            if isinstance(zc, dict):
                zc_zip = str(zc.get("zip") or "").strip()
                for pl in (zc.get("leads") or []):
                    if isinstance(pl, dict):
                        row = dict(pl)
                        row.setdefault("zip", zc_zip)
                        candidate_pools.append(row)
        try:
            import json as _json, os as _os
            st_path = _os.path.join("data", "report_state.json")
            if _os.path.exists(st_path):
                st_data = _json.loads(open(st_path, encoding="utf-8").read())
                for k_list in ("imported_leads", "prerelease_leads"):
                    for pl in (st_data.get(k_list) or []):
                        if isinstance(pl, dict):
                            candidate_pools.append(dict(pl))
        except Exception:
            pass

        for pl in candidate_pools:
            rid = str(pl.get("id") or pl.get("lead_id") or "").strip()
            rz = str(pl.get("zip") or pl.get("postal_code") or "").strip()
            addr_txt = str(pl.get("address") or pl.get("street_address") or pl.get("property_address") or "").strip()
            norm_addr = " ".join(addr_txt.lower().split())
            for prefix, kind_lbl in (("hazard", "Hazard Tree"), ("concern", "Tree of Concern")):
                k = f"{prefix}:{rid}:{rz}:{norm_addr}"
                if k in paid_keys and k not in seen_revealed:
                    seen_revealed.add(k)
                    already_paid_revealed.append({
                        "id": rid,
                        "address": addr_txt or "(Address)",
                        "zip": rz,
                        "type": kind_lbl,
                        "duplicate_charge": 0.0,
                    })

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
        elif act == "d3_callback":
            cb_date = (request.form.get("callback_date") or "").strip()
            cb_time = (request.form.get("callback_time") or "").strip()
            cb_phone = format_phone_number(request.form.get("callback_phone") or "")
            cb_when = f"{cb_date} {cb_time}".strip()
            booked = _collect_booked_slots(t)
            if any((b.get("time", "").lower() == cb_time.lower() and (not b.get("date") or not cb_date or b.get("date") == cb_date)) or (cb_when and cb_when.lower() in b.get("label", "").lower()) for b in booked):
                flash_msg = f"Slot {cb_when} is already booked. Choose an open date/time."
            elif not cb_phone:
                flash_msg = "Phone number confirmation is required."
            else:
                cb_time = cb_when
                stops = route.get("stops") or []
                idx = route.get("current_index") or 0
                cur_s = stops[idx] if (stops and 0 <= idx < len(stops)) else None
                parts = []
                if cb_time:
                    parts.append(f"Callback: {cb_time}")
                if cb_phone:
                    parts.append(f"Phone: {cb_phone}")
                info = " | ".join(parts)
                if isinstance(cur_s, dict):
                    if cb_time:
                        cur_s["callback_time"] = cb_time
                    if cb_phone:
                        cur_s["phone"] = cb_phone
                        cur_s["d3_confirm_count"] = int(cur_s.get("d3_confirm_count") or 0) + 1
                route["callbacks_today"] = int(route.get("callbacks_today") or 0) + 1
                t["callbacks_today"] = int(t.get("callbacks_today") or 0) + 1
                _record_d3_outcome(t, route, cur_s, "Call Back", info)
                flash_msg = f"Confirmed D3 Call Back{(' (' + info + ')') if info else ''}."
        elif act == "d3_appt_set":
            appt_date = (request.form.get("appt_date") or "").strip()
            appt_time = (request.form.get("appt_time") or "").strip()
            appt_when = f"{appt_date} {appt_time}".strip() or (request.form.get("appt_when") or "").strip()
            appt_phone = format_phone_number(request.form.get("appt_phone") or "")
            booked = _collect_booked_slots(t)
            if any((b.get("time", "").lower() == appt_time.lower() and (not b.get("date") or not appt_date or b.get("date") == appt_date)) or (appt_when and appt_when.lower() in b.get("label", "").lower()) for b in booked):
                flash_msg = f"Slot {appt_when} conflicts with an existing appointment or callback. Pick another slot."
            elif not appt_phone:
                flash_msg = "Phone number confirmation is required."
            else:
                stops = route.get("stops") or []
                idx = route.get("current_index") or 0
                cur_s = stops[idx] if (stops and 0 <= idx < len(stops)) else None
                if isinstance(cur_s, dict):
                    cur_s["appt_set"] = True
                    if appt_when:
                        cur_s["appt_scheduled_for"] = appt_when
                    if appt_phone:
                        cur_s["phone"] = appt_phone
                        cur_s["d3_confirm_count"] = int(cur_s.get("d3_confirm_count") or 0) + 1
                    d5_state = t.setdefault("d5_inspector", {})
                    d5_appts = d5_state.setdefault("appointments", [])
                    d5_appts.append({
                        "appt_id": f"D3APPT-{len(d5_appts) + 101}",
                        "is_our_lead": True,
                        "date": appt_date,
                        "time": appt_time or appt_when or "Scheduled",
                        "spread_hours": t.get("appt_spread_hours", 1.5),
                        "address": cur_s.get("address") or "Scheduled Stop",
                        "homeowner": cur_s.get("homeowner") or "Homeowner",
                        "phone": appt_phone or cur_s.get("phone") or "-",
                        "hazard": cur_s.get("hazard") or "",
                        "trees_of_concern": cur_s.get("trees_of_concern") or "",
                        "outcome": "Appointment Set (D3)",
                    })
                route["appts_set_today"] = int(route.get("appts_set_today") or 0) + 1
                t["appts_set_today"] = int(t.get("appts_set_today") or 0) + 1
                info_parts = []
                if appt_when:
                    info_parts.append(f"When: {appt_when}")
                if appt_phone:
                    info_parts.append(f"Phone: {appt_phone}")
                _record_d3_outcome(t, route, cur_s, "Appointment Set", " | ".join(info_parts) or "Appointment Set")
                flash_msg = f"Confirmed Appointment Set{(' (' + appt_when + ')') if appt_when else ''}."
        elif act == "d3_dropped_packet":
            stops = route.get("stops") or []
            idx = route.get("current_index") or 0
            cur_s = stops[idx] if (stops and 0 <= idx < len(stops)) else None
            if isinstance(cur_s, dict):
                cur_s["packet_dropped"] = True
            route["packets_dropped_today"] = int(route.get("packets_dropped_today") or 0) + 1
            t["packets_dropped_today"] = int(t.get("packets_dropped_today") or 0) + 1
            _record_d3_outcome(t, route, cur_s, "Dropped Packet", "Packet dropped at stop")
            flash_msg = "Confirmed Dropped Packet."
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
            new_runner = (request.form.get("new_runner") or "Canvasser Relief").strip()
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
        booked_slots=_collect_booked_slots(t),
        active_nav="d3",
        active_storms=active_storms_for_tenant(t),
        route=route,
        stops=stops,
        cur_stop=cur_stop,
        completed_count=completed_count,
        long_dwell=long_dwell,
        zip_clusters=ZIP_CLUSTERS,
        already_paid_revealed=already_paid_revealed,
        fmt_duration=fmt_duration,
        flash_msg=flash_msg,
    )


@app.route("/d2/d3-live/packet.pdf")
def d2_d3_packet_pdf():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))

    route = t.setdefault("active_route", {})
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


def _record_d5_outcome(tenant_obj, d5_obj, appt_item, outcome_label, extra_info=""):
    import datetime as _dt
    ts = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    entry = {
        "timestamp": ts,
        "outcome": outcome_label,
        "address": (appt_item.get("address") if appt_item else "Ad Hoc / Unscheduled") or "Appointment",
        "homeowner": (appt_item.get("homeowner") if appt_item else "") or "",
        "phone": (appt_item.get("phone") if appt_item else "-") or "-",
        "time": (appt_item.get("time") if appt_item else "") or "",
        "details": extra_info,
    }
    d5_obj.setdefault("outcome_log", []).append(entry)
    tenant_obj.setdefault("inspector_activity_log", []).append(entry)
    return entry


def _collect_booked_slots(tenant_obj):
    slots = []
    if not isinstance(tenant_obj, dict):
        return slots
    d5_obj = tenant_obj.get("d5_inspector") or {}
    for a in (d5_obj.get("appointments") or []):
        if isinstance(a, dict) and not a.get("completed"):
            t_str = str(a.get("time") or "").strip()
            d_str = str(a.get("date") or "").strip()
            if t_str:
                slots.append({"date": d_str, "time": t_str, "label": f"{(d_str + ' ') if d_str else ''}{t_str} ({a.get('address') or 'Appt'})"})
            cb_t = str(a.get("callback_time") or "").strip()
            cb_d = str(a.get("callback_date") or "").strip()
            if cb_t:
                slots.append({"date": cb_d, "time": cb_t, "label": f"{(cb_d + ' ') if cb_d else ''}{cb_t} (Callback)"})
    for log_key in ("outcome_log",):
        for entry in (d5_obj.get(log_key) or []):
            if isinstance(entry, dict) and entry.get("outcome") in ("Call Back", "Appointment Set"):
                det = str(entry.get("details") or "").strip()
                if det:
                    slots.append({"date": "", "time": det, "label": f"{det} ({entry.get('outcome')})"})
    route_obj = tenant_obj.get("active_route") or {}
    for st in (route_obj.get("stops") or []):
        if isinstance(st, dict):
            if st.get("appt_scheduled_for"):
                slots.append({"date": str(st.get("appt_date") or ""), "time": str(st.get("appt_scheduled_for")), "label": f"{st.get('appt_scheduled_for')} ({st.get('address') or 'D3 Appt'})"})
            if st.get("callback_time"):
                slots.append({"date": str(st.get("callback_date") or ""), "time": str(st.get("callback_time")), "label": f"{st.get('callback_time')} (D3 Callback)"})
    return slots

@app.route("/d2/adjoining-zips", methods=["GET", "POST"])
def d2_adjoining_zips():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))
    min_bank = int(t.get("min_zip_bank") or 25)
    adj_zips = ["28073", "28086", "28090"]
    adj_records = _load_adjoining_candidate_records()
    adj_state = t.setdefault("adjoining_stage", {
        "selected_zip": "28073",
        "pool_qty": 0,
        "canvasser_routes": [{"idx": 1, "zip": "28073", "pin": "2811", "drops": 0, "miles": 0.0, "drive_min": 0}],
        "inspector_routes": [{"idx": 1, "zip": "28073", "pin": "7809", "appointments": 0, "miles": 0.0, "drive_min": 0}],
    })
    c_routes = adj_state["canvasser_routes"]
    i_routes = adj_state["inspector_routes"]
    flash_msg = None

    zip_counts = {}
    h_total = 0
    c_total = 0
    for zc in _d2_zip_breakdown(adj_zips, min_bank=0, extra_records=adj_records):
        zip_counts[zc["zip"]] = zc
        h_total += int(zc.get("hazard_count") or 0)
        c_total += int(zc.get("concern_count") or 0)

    def _zip_avail(zcode):
        if zcode == "ALL":
            return sum(int(zip_counts.get(z, {}).get("total_count") or 0) for z in adj_zips)
        return int(zip_counts.get(zcode, {}).get("total_count") or 0)

    if request.method == "POST":
        action = request.form.get("action") or ""
        sel_zip = (request.form.get("adj_zip") or adj_state.get("selected_zip") or "28073").strip()
        if sel_zip not in ("ALL",) + tuple(adj_zips):
            sel_zip = "28073"
        adj_state["selected_zip"] = sel_zip
        if action == "stage_adj":
            avail = _zip_avail(sel_zip)
            raw_q = request.form.get("leads_to_stage")
            want = max(0, min(int(raw_q) if (raw_q and str(raw_q).strip().isdigit()) else 0, avail))
            adj_state["pool_qty"] = want
            flash_msg = f"Staged {want} adjoining lead(s) for {sel_zip}."
        elif action == "route_adj_canvasser":
            idx = int(request.form.get("route_idx") or 1)
            target = next((r for r in c_routes if r["idx"] == idx), c_routes[0])
            pin = (request.form.get(f"ac_pin_{idx}") or target.get("pin") or "2811").strip()
            pool = int(adj_state.get("pool_qty") or 0)
            target["zip"] = sel_zip
            target["drops"] = pool
            target["miles"] = round(pool * 1.4, 1)
            target["drive_min"] = int(round(target["miles"] * 2.2))
            target["pin"] = pin
            flash_msg = f"Routed {pool} adjoining drops ({sel_zip}) to Canvasser #{idx} (PIN {pin})."
        elif action == "route_adj_inspector":
            idx = int(request.form.get("route_idx") or 1)
            target = next((r for r in i_routes if r["idx"] == idx), i_routes[0])
            pin = (request.form.get(f"ai_pin_{idx}") or target.get("pin") or "7809").strip()
            pool = int(adj_state.get("pool_qty") or 0)
            target["zip"] = sel_zip
            target["appointments"] = pool
            target["miles"] = round(pool * 1.9, 1)
            target["drive_min"] = int(round(target["miles"] * 2.2))
            target["pin"] = pin
            flash_msg = f"Routed {pool} adjoining appts ({sel_zip}) to Inspector #{idx} (PIN {pin})."
        elif action == "add_adj_canvasser":
            nxt = len(c_routes) + 1
            c_routes.append({"idx": nxt, "zip": sel_zip, "pin": str(2810 + nxt), "drops": 0, "miles": 0.0, "drive_min": 0})
            flash_msg = f"Added Adjoining Canvasser #{nxt}."
        elif action == "add_adj_inspector":
            nxt = len(i_routes) + 1
            i_routes.append({"idx": nxt, "zip": sel_zip, "pin": str(7808 + nxt), "appointments": 0, "miles": 0.0, "drive_min": 0})
            flash_msg = f"Added Adjoining Inspector #{nxt}."

    adjoining_zip_cards = [zip_counts[z] for z in adj_zips if z in zip_counts and zip_counts[z]["total_count"] >= min_bank]
    total_drops = sum(int(r.get("drops") or 0) for r in c_routes)
    total_drive_min = sum(int(r.get("drive_min") or 0) for r in c_routes) + sum(int(r.get("drive_min") or 0) for r in i_routes)
    return render_template(
        "d2_adjoining_zips.html",
        tenant=t,
        adj_zips=adj_zips,
        adjoining_zip_cards=adjoining_zip_cards,
        min_bank=min_bank,
        adj_hazard_qty=h_total,
        adj_concern_qty=c_total,
        adj_state=adj_state,
        canvasser_routes=c_routes,
        inspector_routes=i_routes,
        total_drops=total_drops,
        total_drive_hm=_format_hrs_mins(total_drive_min) if "_format_hrs_mins" in globals() else f"{total_drive_min // 60}h {total_drive_min % 60}m",
        flash_msg=flash_msg,
        active_nav="adjoining_zips",
    )
@app.route("/d2/d5-live", methods=["GET", "POST"])
def d2_d5_live():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))

    d5 = t.setdefault("d5_state", {
        "appointments": [],
        "inspectors": [],
        "ad_hoc_cards": [],
        "queue": [],
        "completed": [],
        "current_index": 0,
        "started": False,
        "driving_to_next_sec": 0,
        "total_driving_sec": 0,
        "talk_time_sec": 0,
        "driving_sec": 0,
        "talk_sec": 0,
        "call_active": False,
        "on_hold": False,
    })
    d5.setdefault("current_index", 0)
    d5.setdefault("started", False)
    d5.setdefault("driving_to_next_sec", 0)
    d5.setdefault("total_driving_sec", 0)
    d5.setdefault("talk_time_sec", 0)
    appts = d5.setdefault("appointments", [])
    flash_msg = None

    def _advance_appt(idx_val):
        if idx_val + 1 < len(appts):
            d5["current_index"] = idx_val + 1

    if request.method == "POST":
        act = (request.form.get("action") or "").strip()
        idx = min(max(0, int(d5.get("current_index") or 0)), max(0, len(appts) - 1)) if appts else 0
        if act == "prev_appt":
            d5["current_index"] = max(0, idx - 1)
        elif act == "next_appt":
            if appts:
                d5["current_index"] = min(len(appts) - 1, idx + 1)
        elif act == "start_route":
            d5["started"] = True
            if appts:
                appts[idx]["outcome"] = "In Progress"
            flash_msg = "Inspector route started for scheduled appointments."
        elif act == "stop_route":
            d5["started"] = False
            flash_msg = "Inspector route paused."
        elif act == "missed_appt":
            if appts:
                item = appts[idx]
                item["completed"] = True
                item["outcome"] = "Sorry We Missed You"
                d5["missed_today"] = int(d5.get("missed_today") or 0) + 1
                t["missed_today"] = int(t.get("missed_today") or 0) + 1
                _record_d5_outcome(t, d5, item, "Sorry We Missed You")
                d5["driving_to_next_sec"] = 240
                d5["total_driving_sec"] = int(d5.get("total_driving_sec") or 0) + 240
                _advance_appt(idx)
                flash_msg = f"Confirmed 'Sorry We Missed You' for {item.get('address') or 'Appointment'}."
            else:
                _record_d5_outcome(t, d5, None, "Sorry We Missed You", "No scheduled appointment selected")
                flash_msg = "Logged 'Sorry We Missed You' (no scheduled appointment)."
        elif act == "callback_appt":
            cb_date = (request.form.get("callback_date") or "").strip()
            cb_time = (request.form.get("callback_time") or "").strip()
            cb_phone = format_phone_number(request.form.get("callback_phone") or "")
            cb_when = f"{cb_date} {cb_time}".strip()
            booked = _collect_booked_slots(t)
            conflict = any(
                (b.get("time", "").lower() == cb_time.lower() and (not b.get("date") or not cb_date or b.get("date") == cb_date))
                or (cb_when and cb_when.lower() in b.get("label", "").lower())
                for b in booked
            )
            if conflict:
                flash_msg = f"Slot {cb_when} conflicts with an existing appointment or callback. Pick another time."
            else:
                info_parts = []
                if cb_when:
                    info_parts.append(f"Callback: {cb_when}")
                if cb_phone:
                    info_parts.append(f"Phone: {cb_phone}")
                info_str = " | ".join(info_parts)
                d5["callbacks_today"] = int(d5.get("callbacks_today") or 0) + 1
                t["callbacks_today"] = int(t.get("callbacks_today") or 0) + 1
                if appts:
                    item = appts[idx]
                    item["completed"] = True
                    item["outcome"] = "Call Back"
                    if cb_time:
                        item["callback_date"] = cb_date
                    item["callback_time"] = cb_time
                    if cb_phone:
                        item["phone"] = cb_phone
                    _record_d5_outcome(t, d5, item, "Call Back", info_str)
                    _advance_appt(idx)
                    flash_msg = f"Confirmed 'Call Back' for {item.get('address') or 'Appointment'}{(' (' + info_str + ')') if info_str else ''}."
                else:
                    _record_d5_outcome(t, d5, None, "Call Back", info_str)
                    flash_msg = f"Logged 'Call Back'{(' (' + info_str + ')') if info_str else ''}."
        elif act == "pitched_appt":
            d5["pitched_today"] = int(d5.get("pitched_today") or 0) + 1
            t["pitched_today"] = int(t.get("pitched_today") or 0) + 1
            if appts:
                item = appts[idx]
                item["completed"] = True
                item["outcome"] = "Pitched / Not Sold"
                _record_d5_outcome(t, d5, item, "Pitched / Not Sold", "Confirmed pitched, not sold")
                _advance_appt(idx)
                flash_msg = f"Confirmed 'Pitched / Not Sold' for {item.get('address') or 'Appointment'}."
            else:
                _record_d5_outcome(t, d5, None, "Pitched / Not Sold", "Confirmed pitched, not sold")
                flash_msg = "Logged 'Pitched / Not Sold'."
        elif act == "sold_appt":
            sold_when = (request.form.get("sold_when") or "").strip()
            sold_note = f"Sold at: {sold_when}" if sold_when else "Sold confirmed"
            d5["sold_today"] = int(d5.get("sold_today") or 0) + 1
            t["sold_today"] = int(t.get("sold_today") or 0) + 1
            if appts:
                item = appts[idx]
                item["completed"] = True
                item["outcome"] = "Sold"
                if sold_when:
                    item["sold_at"] = sold_when
                _record_d5_outcome(t, d5, item, "Sold", sold_note)
                _advance_appt(idx)
                flash_msg = f"Confirmed 'Sold' for {item.get('address') or 'Appointment'}{(' (' + sold_when + ')') if sold_when else ''}."
            else:
                _record_d5_outcome(t, d5, None, "Sold", sold_note)
                flash_msg = f"Confirmed 'Sold'{(' (' + sold_when + ')') if sold_when else ''}."
        elif act == "add_adhoc":
            tier_low = str(t.get("tier") or "").strip().lower()
            allowed = (
                bool(t.get("is_founding_partner"))
                or tier_low in ("member", "pre-release partner", "founding partner", "founding pre-release partner")
            )
            if not allowed:
                flash_msg = "Ad Hoc hazard cards require an active Member or Partner plan."
            else:
                addr = (request.form.get("adhoc_address") or "104 W Marion St, Shelby, NC 28150").strip()
                haz = (request.form.get("adhoc_hazard") or "").strip()
                toc = (request.form.get("adhoc_trees_of_concern") or "").strip()
                addr_key = " ".join(addr.lower().split())

                bought_leads = t.get("bought_leads") or t.get("purchased_leads") or []
                already_bought = any(
                    " ".join(str((x.get("address") if isinstance(x, dict) else x) or "").lower().split()) == addr_key
                    for x in bought_leads
                )
                scanned_addrs = set(
                    " ".join(str(x or "").lower().split())
                    for x in d5.setdefault("scanned_adhoc_addresses", [])
                )
                already_scanned = addr_key in scanned_addrs

                if already_bought or already_scanned:
                    adhoc_charge = 0.0
                    charge_note = "No charge ($0.00 — already bought or scanned on D2)"
                else:
                    raw_charge = (5.0 if haz else 0.0) + (5.0 if toc else 0.0)
                    adhoc_charge = min(10.0, max(5.0, raw_charge))
                    charge_note = f"${adhoc_charge:.2f} Ad Hoc scan charge"
                    scanned_addrs.add(addr_key)
                    d5["scanned_adhoc_addresses"] = sorted(scanned_addrs)

                haz_display = haz or "None flagged on scan"
                toc_display = toc or "None flagged on scan"
                d5["adhoc_charges_total"] = round(float(d5.get("adhoc_charges_total") or 0.0) + adhoc_charge, 2)

                card = {
                    "appt_id": f"ADHOC-{len(d5.setdefault('ad_hoc_cards', [])) + 101}",
                    "is_our_lead": True,
                    "is_adhoc": True,
                    "time": "Ad Hoc",
                    "spread_hours": t.get("appt_spread_hours", 1.5),
                    "address": addr,
                    "homeowner": "Ad Hoc / Engine Lookup",
                    "phone": "-",
                    "hazard": haz_display,
                    "trees_of_concern": toc_display,
                    "adhoc_charge": adhoc_charge,
                    "charge_note": charge_note,
                    "species": "Visual / Lidar Scan Match",
                    "species_lifespan": "Confirm trunk flare & roof clearance on site",
                    "scan_results": f"Hazard Trees: {haz_display} | Trees of Concern: {toc_display} | {charge_note}",
                    "outcome": "Ad Hoc Scheduled",
                }
                d5.setdefault("ad_hoc_cards", []).append(card)
                appts.append(card)
                d5["current_index"] = len(appts) - 1
                flash_msg = f"Ad Hoc saved ({addr}) — {charge_note}."
        elif act == "add_custom_appt":
            addr = (request.form.get("custom_address") or "").strip()
            appt_time = (request.form.get("custom_time") or "02:00 PM").strip()
            homeowner = (request.form.get("custom_homeowner") or "Own Appointment").strip()
            placement = (request.form.get("placement") or "next").strip()
            norm_new_time = " ".join(appt_time.upper().split())
            conflict_appt = next(
                (
                    a for a in appts
                    if not a.get("completed")
                    and " ".join((a.get("time") or "").upper().split()) == norm_new_time
                ),
                None,
            )
            if not addr:
                flash_msg = "Please enter an address for the appointment."
            elif conflict_appt:
                flash_msg = f"Time conflict: {appt_time} is already scheduled ({conflict_appt.get('address') or 'Existing Appt'}). Pick an open time."
            else:
                card = {
                    "appt_id": f"OWN-{len(appts) + 101}",
                    "is_our_lead": False,
                    "is_adhoc": False,
                    "time": appt_time,
                    "spread_hours": t.get("appt_spread_hours", 1.5),
                    "address": addr,
                    "homeowner": homeowner,
                    "phone": "-",
                    "outcome": "Scheduled",
                }
                if placement == "next" and appts:
                    ins_at = min(idx + 1, len(appts))
                    appts.insert(ins_at, card)
                    d5["current_index"] = ins_at
                else:
                    appts.append(card)
                    d5["current_index"] = len(appts) - 1
                flash_msg = f"Added appointment ({addr}) at {appt_time}."

    cur_idx = min(max(0, int(d5.get("current_index") or 0)), max(0, len(appts) - 1)) if appts else 0
    cur_appt = appts[cur_idx] if appts else None
    if isinstance(cur_appt, dict) and "is_our_lead" not in cur_appt:
        cur_appt["is_our_lead"] = bool(
            cur_appt.get("lead_id")
            or cur_appt.get("id")
            or cur_appt.get("hazard")
            or cur_appt.get("species")
            or cur_appt.get("scan_results")
            or cur_appt.get("is_adhoc")
        )
    completed_count = sum(1 for a in appts if isinstance(a, dict) and a.get("completed"))

    p_zips = list(t.get("zips") or []) if isinstance(t, dict) else []
    s_zips = list(t.get("surrounding_zips") or []) if isinstance(t, dict) else []
    dial_queue = build_dialing_queue(appts, p_zips, s_zips) if "build_dialing_queue" in globals() else appts
    return render_template(
        "d2_d5_live.html",
        dial_queue=dial_queue,
        tenant=t,
        booked_slots=_collect_booked_slots(t),
        active_nav="d5",
        active_storms=active_storms_for_tenant(t),
        d5=d5,
        appts=appts,
        cur_appt=cur_appt,
        completed_count=completed_count,
        fmt_duration=fmt_duration,
        flash_msg=flash_msg,
    )


@app.route("/d2/reports", methods=["GET", "POST"])
def d2_reports():
    if "ensure_demo_and_partner_defaults" in globals() and "TENANTS" in globals():
        try:
            ensure_demo_and_partner_defaults(TENANTS)
        except Exception:
            pass

    t = current_tenant() if "current_tenant" in globals() else None
    if not t and "TENANTS" in globals() and session.get("tenant_id") in TENANTS:
        t = TENANTS[session.get("tenant_id")]
    if not t:
        return redirect(url_for("login"))

    td = t if isinstance(t, dict) else {}
    reserved_zips = _d6_tenant_zips(td) if "_d6_tenant_zips" in globals() else (td.get("zips") or td.get("assigned_zips") or [])
    if isinstance(reserved_zips, str):
        reserved_zips = [z.strip() for z in reserved_zips.split(",") if z.strip()]

    flash_msg = None
    if request.method == "POST":
        act = (request.form.get("act") or "").strip()
        if act == "toggle_cb_done":
            idx = int(request.form.get("idx", -1))
            cbs = td.setdefault("callbacks", [])
            if 0 <= idx < len(cbs):
                cbs[idx]["done"] = not bool(cbs[idx].get("done"))
                flash_msg = "Updated callback status."
        elif act == "save_cb_note":
            idx = int(request.form.get("idx", -1))
            cbs = td.setdefault("callbacks", [])
            if 0 <= idx < len(cbs):
                cbs[idx]["note"] = (request.form.get("note") or "").strip()
                flash_msg = "Saved callback note."

    now_dt = datetime.now()
    cur_ym = now_dt.strftime("%Y-%m")
    selected_month = (request.args.get("month") or cur_ym).strip()

    months = []
    yr, mo = now_dt.year, now_dt.month
    for _ in range(12):
        code = f"{yr:04d}-{mo:02d}"
        lbl = datetime(yr, mo, 1).strftime("%b %Y")
        months.append((code, lbl))
        mo -= 1
        if mo < 1:
            mo = 12
            yr -= 1

    base_callbacks = build_d2_callback_rows(td) if "build_d2_callback_rows" in globals() else []
    d2_callbacks = [dict(r) if isinstance(r, dict) else {"note": str(r)} for r in base_callbacks]

    d5_st = td.get("d5_state") if isinstance(td.get("d5_state"), dict) else {}
    d5_appts = d5_st.get("appointments") if isinstance(d5_st.get("appointments"), list) else []
    d5_sold_appts = 0
    for ap in d5_appts:
        if not isinstance(ap, dict):
            continue
        out_lbl = str(ap.get("outcome") or "").strip()
        if out_lbl == "Sold":
            d5_sold_appts += 1
        elif out_lbl in ("Sorry We Missed You", "Call Back"):
            addr_txt = str(ap.get("address") or "").strip()
            ho_txt = str(ap.get("homeowner") or "Homeowner").strip()
            ph_txt = str(ap.get("phone") or "").strip()
            hp_txt = f"{ho_txt} ({ph_txt})" if ph_txt and ph_txt != "-" else ho_txt
            note_txt = f"{addr_txt} — {out_lbl}" if addr_txt else out_lbl
            d2_callbacks.append({
                "done": bool(ap.get("done")),
                "source": f"Inspector ({out_lbl})",
                "address": addr_txt or "-",
                "homeowner_phone": hp_txt,
                "note": note_txt,
            })

    history = list(td.get("usage_history") or [])
    month_history = [x for x in history if isinstance(x, dict) and str(x.get("month") or x.get("date") or "").startswith(selected_month)]
    daily_rows = list(td.get("daily_reports") or [])
    if isinstance(daily_rows, list):
        daily_rows = [r for r in daily_rows if isinstance(r, dict) and str(r.get("date") or r.get("month") or "").startswith(selected_month)]
    else:
        daily_rows = []

    leads_bought = int(td.get("leads_bought") or sum(int(x.get("leads_bought") or x.get("leads_run") or 0) for x in month_history))
    spend = float(td.get("lead_spend") or sum(float(x.get("spend") or 0) for x in month_history))
    sold_count = max(
        int(td.get("sold_today") or 0),
        d5_sold_appts,
        sum(int(x.get("sold") or 0) for x in month_history),
    )
    cost_per_lead = (spend / leads_bought) if leads_bought > 0 else 0.0
    cost_per_sold = (spend / sold_count) if sold_count > 0 else 0.0

    today_stats = {
        "appts_set": len(d5_appts),
        "appts_completed": sum(1 for a in d5_appts if isinstance(a, dict) and a.get("completed")),
        "sold_today": sold_count,
        "open_followups": sum(1 for r in d2_callbacks if not r.get("done")),
    }

    completed_d5_appts = sum(1 for a in d5_appts if isinstance(a, dict) and a.get("completed"))
    totals = {
        "leads_run": sum(int(x.get("leads_run") or 0) for x in history) + len(d5_appts),
        "appointments_set": max(completed_d5_appts, sum(int(x.get("appointments_set") or 0) for x in history)),
        "callbacks": max(len(d2_callbacks), sum(int(x.get("callbacks") or 0) for x in history)),
        "revenue": sum(float(x.get("revenue") or 0) for x in history),
    }

    return render_template(
        "d2_reports.html",
        tenant=td,
        reserved_zips=reserved_zips,
        assigned_zips=reserved_zips,
        months=months,
        selected_month=selected_month,
        daily_rows=daily_rows,
        leads_bought=leads_bought,
        spend=spend,
        sold_count=sold_count,
        cost_per_lead=cost_per_lead,
        cost_per_sold=cost_per_sold,
        today_stats=today_stats,
        d2_callbacks=d2_callbacks,
        usage_history=history,
        totals=totals,
        active_nav="reports",
        flash_msg=flash_msg,
    )


@app.route("/d2/reports/callbacks.pdf", methods=["GET"])
def d2_reports_callbacks_pdf():
    t = current_tenant() if "current_tenant" in globals() else None
    if not t and "TENANTS" in globals() and session.get("tenant_id") in TENANTS:
        t = TENANTS[session.get("tenant_id")]
    if not t:
        return redirect(url_for("login"))

    td = t if isinstance(t, dict) else {}
    cbs = build_d2_callback_rows(td) if "build_d2_callback_rows" in globals() else []
    brand = td.get("short_name") or td.get("company_legal_name") or "Canopy Command"

    def _pdf_esc(s):
        return str(s or "").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    lines = [f"{brand} - D2 Callback List Report", ""]
    if not cbs:
        lines.append("No callbacks queued.")
    else:
        for i, r in enumerate(cbs, 1):
            done_lbl = "[DONE]" if r.get("done") else "[OPEN]"
            src_lbl = r.get("source") or "Callback"
            hp_lbl = r.get("homeowner_phone") or r.get("name") or "Lead"
            addr_lbl = r.get("address") or ""
            note_lbl = r.get("note") or r.get("result") or ""
            addr_part = f" | {addr_lbl}" if addr_lbl else ""
            lines.append(f"{i}. {done_lbl} {src_lbl}{addr_part} | {hp_lbl} | {note_lbl}")

    # Build a clean, valid minimal single-page PDF byte stream
    text_ops = ["BT", "/F1 11 Tf", "50 740 Td", "15 TL"]
    for idx, ln in enumerate(lines[:42]):
        safe_ln = _pdf_esc(ln[:95])
        if idx == 0:
            text_ops.append(f"({safe_ln}) Tj")
        else:
            text_ops.append(f"T* ({safe_ln}) Tj")
    text_ops.append("ET")
    stream_bytes = ("\n".join(text_ops)).encode("latin-1", errors="replace")

    obj1 = b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    obj2 = b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    obj3 = (
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
    )
    obj4 = b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    obj5 = (
        f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
        + stream_bytes
        + b"\nendstream\nendobj\n"
    )

    pdf_parts = [b"%PDF-1.4\n", obj1, obj2, obj3, obj4, obj5]
    offsets = []
    pos = 0
    for p in pdf_parts:
        offsets.append(pos)
        pos += len(p)

    xref_start = pos
    xref = [f"xref\n0 {len(pdf_parts)}\n".encode("latin-1")]
    xref.append(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        xref.append(f"{off:010d} 00000 n \n".encode("latin-1"))
    trailer = (
        f"trailer\n<< /Size {len(pdf_parts)} /Root 1 0 R >>\nstartxref\n{xref_start}\n%%EOF\n"
    ).encode("latin-1")

    pdf_doc = b"".join(pdf_parts + xref + [trailer])
    return (
        pdf_doc,
        200,
        {
            "Content-Type": "application/pdf",
            "Content-Disposition": 'attachment; filename="d2_callbacks.pdf"',
        },
    )





@app.route("/d2/reports/drops.pdf", methods=["GET"])
def d2_reports_drops_pdf():
    t = current_tenant() if "current_tenant" in globals() else None
    if not t and "TENANTS" in globals() and session.get("tenant_id") in TENANTS:
        t = TENANTS[session.get("tenant_id")]
    if not t:
        return redirect(url_for("login"))

    td = t if isinstance(t, dict) else {}
    brand = td.get("company_legal_name") or td.get("company_name") or td.get("short_name") or "Canopy Command"
    d3_st = td.get("d3_state") if isinstance(td.get("d3_state"), dict) else {}
    drops = d3_st.get("drops") if isinstance(d3_st.get("drops"), list) else []
    if not drops and isinstance(td.get("drops"), list):
        drops = td.get("drops")

    def _pdf_esc(s):
        return str(s or "").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    lines = [f"{brand} - D3 Canvasser Drops Report", ""]
    if not drops:
        lines.append("No canvasser drops recorded yet.")
    else:
        for i, d in enumerate(drops, 1):
            if isinstance(d, dict):
                addr = d.get("address") or "-"
                disp = d.get("disposition") or d.get("outcome") or "Drop"
                lines.append(f"{i}. {disp} | {addr}")
            else:
                lines.append(f"{i}. {d}")

    text_ops = ["BT", "/F1 11 Tf", "50 740 Td", "15 TL"]
    for idx, ln in enumerate(lines[:42]):
        safe_ln = _pdf_esc(ln[:95])
        if idx == 0:
            text_ops.append(f"({safe_ln}) Tj")
        else:
            text_ops.append(f"T* ({safe_ln}) Tj")
    text_ops.append("ET")
    stream_bytes = ("\n".join(text_ops)).encode("latin-1", errors="replace")

    o1 = b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    o2 = b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    o3 = b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
    o4 = b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    o5 = f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"\nendstream\nendobj\n"
    pdf_out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in (o1, o2, o3, o4, o5):
        offsets.append(len(pdf_out))
        pdf_out.extend(obj)
    xref_pos = len(pdf_out)
    pdf_out.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    pdf_out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf_out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf_out.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return app.response_class(
        bytes(pdf_out),
        mimetype="application/pdf",
        headers={"Content-Disposition": "attachment; filename=d2-drops-report.pdf"},
    )

@app.route("/d2/account", methods=["GET", "POST"])
def d2_account():
    t = current_tenant() if "current_tenant" in globals() else None
    if not t:
        return redirect(url_for("login"))
    flash_msg = None
    if request.method == "POST":
        short_n = (request.form.get("short_name") or "").strip()
        comp_n = (request.form.get("company_name") or "").strip()
        addr = (request.form.get("vitals_address") or "").strip()
        if short_n:
            t["short_name"] = short_n
        if comp_n:
            t["company_name"] = comp_n
        if addr:
            t["vitals_address"] = addr
        flash_msg = "Account details updated."
    return render_template(
        "d2_account.html",
        tenant=t,
        active_nav="account",
        flash_msg=flash_msg,
    )

@app.route("/d2/board/<tenant_id>")


@app.route("/d2/account/stripe-portal", methods=["GET", "POST"])
def d2_account_stripe_portal():
    t = current_tenant() if "current_tenant" in globals() else None
    if not t and "TENANTS" in globals() and session.get("tenant_id") in TENANTS:
        t = TENANTS[session.get("tenant_id")]
    if not t:
        return redirect(url_for("login"))

    td = t if isinstance(t, dict) else {}
    portal_url = (os.environ.get("STRIPE_BILLING_PORTAL_URL") or "").strip()
    secret_key = (os.environ.get("STRIPE_SECRET_KEY") or "").strip()
    email = (td.get("email") or "").strip()

    if portal_url:
        if email and "prefilled_email=" not in portal_url:
            sep = "&" if "?" in portal_url else "?"
            from urllib.parse import quote
            portal_url = f"{portal_url}{sep}prefilled_email={quote(email)}"
        return redirect(portal_url)

    if not secret_key:
        return redirect(url_for("d2_account", stripe_notice=1))

    try:
        import stripe
        stripe.api_key = secret_key
        base_url = request.host_url.rstrip("/")
        cust_id = (td.get("stripe_customer_id") or "").strip()
        if cust_id:
            bp = stripe.billing_portal.Session.create(
                customer=cust_id,
                return_url=f"{base_url}/d2/account?stripe_updated=1",
            )
            return redirect(bp.url)

        setup_kwargs = {
            "mode": "setup",
            "payment_method_types": ["card"],
            "success_url": f"{base_url}/d2/account?stripe_updated=1",
            "cancel_url": f"{base_url}/d2/account",
            "metadata": {
                "tenant_id": str(td.get("tenant_id") or session.get("tenant_id") or ""),
                "username": str(td.get("username") or ""),
            },
        }
        if email:
            setup_kwargs["customer_email"] = email
        sess_obj = stripe.checkout.Session.create(**setup_kwargs)
        return redirect(sess_obj.url)
    except Exception:
        return redirect(url_for("d2_account", stripe_notice=1))


@app.route("/d2/board/<tenant_id>/<view>")
def d2_account_board(tenant_id, view="home"):
    ensure_demo_and_partner_defaults(TENANTS)
    if tenant_id in TENANTS:
        if session.get("role") != "admin":
            session["role"] = "d2"
        session["tenant_id"] = tenant_id
        if view == "d3-live":
            return redirect(url_for("d2_d3_live"))
        if view == "d5-live":
            return redirect(url_for("d2_d5_live"))
        return redirect(url_for("d2_home"))
    return redirect(url_for("d6_switchboard"))


@app.route("/d2/admin/<tenant_id>", methods=["GET", "POST"])
def d2_admin_workspace(tenant_id):
    ensure_demo_and_partner_defaults(TENANTS)
    if tenant_id not in TENANTS:
        return redirect(url_for("d6_switchboard"))
    if session.get("role") != "admin":
        session["role"] = "d2"
    session["tenant_id"] = tenant_id
    t = TENANTS[tenant_id]
    flash_msg = None
    voip_status = None
    if request.method == "POST" and session.get("role") == "admin":
        form_action = (request.form.get("form_action") or "save_vitals").strip()
        if form_action == "voip_dial":
            dial_target = (request.form.get("voip_target") or t.get("phone") or "").strip()
            voip_line = (request.form.get("voip_line") or "Primary VoIP Trunk").strip()
            voip_note = (request.form.get("voip_note") or "").strip()
            t["last_voip_target"] = dial_target
            t["last_voip_line"] = voip_line
            t["last_voip_note"] = voip_note
            if "save_tenant_to_supabase" in globals() and callable(save_tenant_to_supabase):
                try:
                    save_tenant_to_supabase(tenant_id, t)
                except Exception:
                    pass
            voip_status = f"VoIP session queued on {voip_line} -> {dial_target or 'no number'}."
        else:
            company = (request.form.get("company_legal_name") or "").strip()
            short_name = (request.form.get("short_name") or "").strip()
            city = (request.form.get("city") or "").strip()
            state = (request.form.get("state") or "").strip()
            phone = format_phone_number(request.form.get("phone") or "")
            zips_raw = (request.form.get("zips") or "").strip()
            if company:
                t["company_legal_name"] = company
            if short_name:
                t["short_name"] = short_name
            t["city"] = city
            t["state"] = state
            t["phone"] = phone
            t["dispatch_phone"] = phone
            if zips_raw:
                t["zips"] = [z.strip() for z in zips_raw.split(",") if z.strip()]
            if "save_tenant_to_supabase" in globals() and callable(save_tenant_to_supabase):
                try:
                    save_tenant_to_supabase(tenant_id, t)
                except Exception:
                    pass
            flash_msg = "Tenant vitals saved to Supabase."
    return render_template(
        "d2_admin_workspace.html",
        tenant=t,
        tenant_id=tenant_id,
        active_nav="d2_admin",
        flash_msg=flash_msg,
        voip_status=voip_status,
    )


# ---------------------------------------------------------------------------
# D6 ADMIN ROUTES: SWITCHBOARD, BROADCASTER, TENANTS, GLOBAL REPORTS & PUBS
# ---------------------------------------------------------------------------

def require_admin():
    return current_role() == "admin"


@app.route("/d6/switchboard", methods=["GET", "POST"])
def d6_switchboard():
    if not require_admin():
        return redirect(url_for("login"))

    if "ensure_demo_and_partner_defaults" in globals() and callable(ensure_demo_and_partner_defaults):
        ensure_demo_and_partner_defaults(TENANTS)

    q = (request.values.get("q") or "").strip()
    q_low = q.lower()
    requested_tid = (request.values.get("tenant") or "").strip().lower()
    dial_mode = "auto" if (request.values.get("mode") or "").strip().lower() == "auto" else "single"
    selected_slot = (request.values.get("slot") or "").strip().lower()
    selected_item = (request.values.get("item") or "").strip()
    is_new_tenant = (request.values.get("new") or "").strip() == "1"

    if request.method == "POST":
        target_key = (request.form.get("tenant_key") or requested_tid or "").strip()
        company = (request.form.get("company_legal_name") or "").strip()
        short_name = (request.form.get("short_name") or "").strip()
        phone = format_phone_number(request.form.get("phone") or "")
        address = (request.form.get("vitals_address") or "").strip()
        city = (request.form.get("city") or "").strip()
        state = (request.form.get("state") or "").strip()
        tier = (request.form.get("tier") or "Pilot").strip()
        zips_raw = (request.form.get("zips") or "").strip()
        zips_list = [z.strip() for z in zips_raw.split(",") if z.strip()]

        matched_key = None
        if isinstance(TENANTS, dict):
            for k, tv in TENANTS.items():
                if not isinstance(tv, dict):
                    continue
                if target_key and (
                    str(k).lower() == target_key.lower()
                    or str(tv.get("username") or "").lower() == target_key.lower()
                    or str(tv.get("tenant_id") or "").lower() == target_key.lower()
                    or str(tv.get("short_name") or "").lower() == target_key.lower()
                ):
                    matched_key = k
                    break

            if not matched_key:
                base_slug = re.sub(r"[^a-z0-9]+", "", (short_name or company or "tenant").lower()) or "tenant"
                matched_key = base_slug
                suffix = 2
                while matched_key in TENANTS:
                    matched_key = f"{base_slug}{suffix}"
                    suffix += 1
                TENANTS[matched_key] = {
                    "tenant_id": f"T-{matched_key.upper()}",
                    "username": matched_key,
                    "password": f"{matched_key}123",
                    "usage_history": [],
                }

            td = TENANTS[matched_key]
            if company:
                td["company_legal_name"] = company
            if short_name:
                td["short_name"] = short_name
            elif not td.get("short_name"):
                td["short_name"] = company or matched_key
            td["phone"] = phone
            td["dispatch_phone"] = phone
            td["contact_phone"] = phone
            td["phones"] = [phone] if phone else []
            td["vitals_address"] = address
            td["city"] = city
            td["state"] = state
            if td.get("is_founding_partner") or str(td.get("tier", "")).strip().lower() in ("pre-release partner", "founding partner", "founding pre-release partner"):
                td["tier"] = "Pre-Release Partner"
                td["is_founding_partner"] = True
                td["amount_due"] = 0
            else:
                td["tier"] = tier
            if zips_list:
                td["zips"] = zips_list
                td["assigned_zips"] = list(zips_list)
            if "save_tenant_to_supabase" in globals() and callable(save_tenant_to_supabase):
                save_tenant_to_supabase(matched_key, td)

        return redirect(url_for("d6_switchboard", q=short_name or company or matched_key or q, tenant=matched_key or target_key, mode=dial_mode))

    raw_tenants = globals().get("TENANTS") if isinstance(globals().get("TENANTS"), (list, dict)) else []
    all_tenants = list(raw_tenants.values()) if isinstance(raw_tenants, dict) else list(raw_tenants or [])
    real_tenants = [
        t for t in all_tenants
        if isinstance(t, dict) and not t.get("is_mock") and not t.get("mock")
    ]

    if q_low:
        matched_tenants = [
            t for t in real_tenants
            if q_low in str(t.get("short_name", "")).lower()
            or q_low in str(t.get("company_legal_name", "")).lower()
            or q_low in str(t.get("username", "")).lower()
            or q_low in str(t.get("tenant_id", "")).lower()
            or q_low in str(t.get("email", "")).lower()
            or q_low in ",".join(str(z) for z in (t.get("zips") or [])).lower()
        ]
    else:
        matched_tenants = []

    selected_tenant = None
    if requested_tid:
        for k, t in (raw_tenants.items() if isinstance(raw_tenants, dict) else enumerate(all_tenants)):
            if not isinstance(t, dict):
                continue
            if (
                str(k).lower() == requested_tid
                or str(t.get("username", "")).lower() == requested_tid
                or str(t.get("tenant_id", "")).lower() == requested_tid
                or str(t.get("short_name", "")).lower() == requested_tid
            ):
                selected_tenant = t
                break
    elif len(matched_tenants) == 1:
        selected_tenant = matched_tenants[0]

    # Behind-the-scenes Auto Dialer queue assembly (Scheduled -> Usage >=20/40 -> Broadcaster Ready)
    scheduled_callbacks = []
    raw_sched = globals().get("SCHEDULED_CALLBACKS") or []
    for idx_s, sc in enumerate(raw_sched if isinstance(raw_sched, list) else []):
        if not isinstance(sc, dict):
            continue
        used_n = int(sc.get("leads_used") or 0)
        zips_n = len(sc.get("zips") or []) or int(sc.get("zip_count") or 1)
        est_usd = round((used_n * 25.0) + (zips_n * 99.0), 2) if used_n > 0 else 0.0
        scheduled_callbacks.append({
            "id": str(sc.get("id") or f"SCHED-{idx_s+1}"),
            "name": sc.get("name") or sc.get("short_name") or "Contractor",
            "phone": sc.get("phone") or "",
            "due_at": sc.get("due_at") or "Now",
            "address": sc.get("address") or "",
            "zips": sc.get("zips") or [],
            "zip_count": zips_n,
            "leads_used": used_n,
            "monthly_estimate_usd": est_usd,
        })

    usage_callbacks = []
    total_pilots_monthly_usd = 0.0
    for idx_u, t in enumerate(real_tenants):
        if t.get("is_founding_partner") or str(t.get("tier", "Pilot")).strip().lower() != "pilot":
            continue
        if t.get("conversion_called"):
            continue
        used_n = int(t.get("leads_used") or t.get("comped_leads_used") or 0)
        if used_n >= 20:
            zips_list = t.get("zips") or []
            zips_n = len(zips_list) or 1
            est_usd = round((used_n * 25.0) + (zips_n * 99.0), 2)
            total_pilots_monthly_usd += est_usd
            phones_list = t.get("phones") or []
            usage_callbacks.append({
                "id": str(t.get("tenant_id") or t.get("username") or f"USAGE-{idx_u+1}"),
                "name": t.get("short_name") or t.get("company_legal_name") or "Pilot Contractor",
                "phone": phones_list[0] if phones_list else (t.get("phone") or ""),
                "address": t.get("vitals_address") or "",
                "zips": zips_list,
                "zip_count": zips_n,
                "leads_used": used_n,
                "date_comped": str(t.get("date_comped") or t.get("created_at") or "2026-11-01"),
                "monthly_estimate_usd": est_usd,
            })

    usage_callbacks.sort(key=lambda x: (-x["leads_used"], x["date_comped"]))
    for uc in usage_callbacks:
        uc["total_pilots_monthly_usd"] = round(total_pilots_monthly_usd, 2)
    next_usage_callback = usage_callbacks[0] if usage_callbacks else None

    bcast_cfg = globals().setdefault("AUTODIALER_BCAST_POLICY", {
        "callback_skip_threshold": 5,
        "max_age_hours": 6,
        "force_when_callbacks_high": False,
    })
    if request.method == "POST":
        bcast_action = (request.form.get("bcast_policy_action") or "").strip()
        if bcast_action == "save_bcast_policy":
            try:
                bcast_cfg["callback_skip_threshold"] = max(0, min(50, int(request.form.get("callback_skip_threshold") or 5)))
            except Exception:
                bcast_cfg["callback_skip_threshold"] = 5
            try:
                bcast_cfg["max_age_hours"] = max(1, min(72, int(request.form.get("max_age_hours") or 6)))
            except Exception:
                bcast_cfg["max_age_hours"] = 6
            bcast_cfg["force_when_callbacks_high"] = bool(request.form.get("force_when_callbacks_high"))
        elif bcast_action == "prune_stale_bcast":
            raw_q = [b for b in (globals().get("BROADCASTER_READY_QUEUE") or []) if isinstance(b, dict)]
            now_epoch = datetime.utcnow().timestamp()
            max_sec = float(bcast_cfg.get("max_age_hours", 6)) * 3600.0
            fresh_only = []
            for item in raw_q:
                item_ts = item.get("created_ts") or item.get("ts")
                if item_ts is None:
                    fresh_only.append(item)
                else:
                    try:
                        if (now_epoch - float(item_ts)) <= max_sec:
                            fresh_only.append(item)
                    except Exception:
                        pass
            globals()["BROADCASTER_READY_QUEUE"] = fresh_only[:10]

    total_callbacks_count = len(scheduled_callbacks) + len(usage_callbacks)
    bcast_held_for_callbacks = (
        total_callbacks_count >= int(bcast_cfg.get("callback_skip_threshold", 5))
        and not bool(bcast_cfg.get("force_when_callbacks_high", False))
    )

    bcast_queue = globals().get("BROADCASTER_READY_QUEUE") or []
    now_epoch = datetime.utcnow().timestamp()
    max_sec = float(bcast_cfg.get("max_age_hours", 6)) * 3600.0
    fresh_candidates = []
    stale_dropped_count = 0
    for b in bcast_queue:
        if not isinstance(b, dict) or b.get("is_mock"):
            continue
        b_ts = b.get("created_ts") or b.get("ts")
        if b_ts is not None:
            try:
                if (now_epoch - float(b_ts)) > max_sec:
                    stale_dropped_count += 1
                    continue
            except Exception:
                stale_dropped_count += 1
                continue
        fresh_candidates.append(b)

    broadcaster_items = fresh_candidates[:10]
    next_broadcaster_ready = None if bcast_held_for_callbacks else (broadcaster_items[0] if broadcaster_items else None)

    auto_vitals = None
    if dial_mode == "auto":
        if selected_slot == "scheduled" and selected_item:
            auto_vitals = next((x for x in scheduled_callbacks if x["id"] == selected_item), None)
        elif selected_slot == "usage" and selected_item:
            auto_vitals = next((x for x in usage_callbacks if x["id"] == selected_item), None)
        elif selected_slot == "broadcaster" and selected_item:
            auto_vitals = next((x for x in broadcaster_items if str(x.get("id")) == selected_item), None)
        if not auto_vitals:
            auto_vitals = (
                (scheduled_callbacks[0] if scheduled_callbacks else None)
                or next_usage_callback
                or next_broadcaster_ready
            )

    sb = {
        "pilot_count": sum(1 for t in real_tenants if str(t.get("tier", "Pilot")).lower() == "pilot"),
        "member_count": sum(1 for t in real_tenants if str(t.get("tier", "")).lower() == "member"),
        "leads_run": 0,
        "ad_hocs": 0,
        "appointments_set": 0,
        "callbacks": len(scheduled_callbacks) + len(usage_callbacks),
        "missed_texts": 0,
        "revenue": 0.0,
    }

    stalled_pilots = get_stalled_pilot_d2_queue(min_days=7) if "get_stalled_pilot_d2_queue" in globals() else []
    return render_template(
        "d6_switchboard.html",
        is_new_tenant=is_new_tenant,
        show_tenant_extras=bool(selected_tenant or matched_tenants),
        active_t=(selected_tenant or (matched_tenants[0] if matched_tenants else None)),
        stalled_pilots=stalled_pilots,
        q=q,
        dial_mode=dial_mode,
        matched_tenants=matched_tenants,
        selected_tenant=selected_tenant,
        scheduled_callbacks=scheduled_callbacks,
        usage_callbacks=usage_callbacks,
        next_usage_callback=next_usage_callback,
        next_broadcaster_ready=next_broadcaster_ready,
        bcast_policy=bcast_cfg,
        bcast_held_for_callbacks=bcast_held_for_callbacks,
        stale_dropped_count=stale_dropped_count,
        active_tenant_key=(
            (selected_tenant.get("username") or selected_tenant.get("tenant_id"))
            if selected_tenant
            else ((matched_tenants[0].get("username") or matched_tenants[0].get("tenant_id")) if matched_tenants else "")
        ),
        broadcaster_buffer_count=len(broadcaster_items),
        auto_vitals=auto_vitals,
        sb=sb,
        scoreboard=sb,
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


def _build_automated_broadcaster_state():
    # Automated from dense canopy clusters and available tree-contractor phone pool
    # 10 lists x 150 names each = 1,500 names; 50 in-service callback numbers + barometric pressure badges
    contractor_pool = [
        f"+1-719-555-{1000 + i:04d}" for i in range(50)
    ]
    # Include rising-pressure + wet/windy crew-grounded prime call windows alongside falling/storm windows
    canopy_zones = [
        ("Dense Cottonwood Corridor A", "81101", 88, 1018, "Rising (+6 hPa) • Wind Gusts / Wet Ropes — Prime Call Window", "prime_call"),
        ("High-Canopy Ridge Block B", "81123", 92, 1002, "Rapid Drop (-9 hPa) • Storm Approaching", "drop"),
        ("Riparian Canopy Sector C", "81136", 84, 1021, "Rising (+5 hPa) • Slick Ground / Swinging Leads — Prime Call Window", "prime_call"),
        ("Old-Growth Shelterbelt D", "81125", 90, 1004, "Falling (-5 hPa) • Canopy Alert", "drop"),
        ("Creek Bottom Canopy E", "81140", 81, 1019, "Rising (+4 hPa) • Wet Gear / Crew Grounded — Prime Call Window", "prime_call"),
        ("Foothill Timber Pocket F", "81144", 87, 1005, "Falling (-7 hPa) • Timber Hazard", "drop"),
        ("Town Canopy Grid G", "81101", 79, 1022, "Rising (+7 hPa) • Gusty Post-Front — Prime Call Window", "prime_call"),
        ("Windbreak Grove H", "81123", 86, 1003, "Rapid Drop (-8 hPa) • Gust Window", "drop"),
        ("Valley Orchard & Tree Line I", "81136", 83, 1017, "Rising (+5 hPa) • Wet Bark / Ground Hold — Prime Call Window", "prime_call"),
        ("North Basin Dense Canopy J", "81125", 91, 1001, "Storm Pressure (29.56 inHg)", "drop"),
    ]
    lists_out = []
    for idx, (zone_name, zip_code, density_pct, hpa, baro_label, window_kind) in enumerate(canopy_zones, start=1):
        cb_slice = contractor_pool[((idx - 1) * 5) % 50 : ((idx - 1) * 5) % 50 + 5]
        if len(cb_slice) < 5:
            cb_slice += contractor_pool[: 5 - len(cb_slice)]
        names_150 = [
            {
                "name": f"Parcel Owner #{(idx - 1) * 150 + n:04d}",
                "phone": f"+1-719-559-{((idx - 1) * 150 + n) % 10000:04d}",
                "callback_number": cb_slice[(n - 1) % len(cb_slice)],
                "canopy_density_pct": density_pct,
            }
            for n in range(1, 151)
        ]
        lists_out.append({
            "id": f"BRD-LIST-{idx:02d}",
            "title": zone_name,
            "zip": zip_code,
            "names_count": len(names_150),
            "canopy_density_pct": density_pct,
            "contractor_lines_available": len(contractor_pool),
            "callback_numbers": cb_slice,
            "barometric_hpa": hpa,
            "barometric_inhg": round(hpa * 0.02953, 2),
            "barometric_badge": baro_label,
            "window_kind": window_kind,
            "status": "Prime D2 Call Window" if window_kind == "prime_call" else "Ready for Live Calling",
            "contacts": names_150,
        })
    return {
        "lists": lists_out,
        "total_lists": len(lists_out),
        "names_per_list": 150,
        "total_names": len(lists_out) * 150,
        "callback_numbers": contractor_pool,
        "in_service_callback_count": len(contractor_pool),
    }
@app.route("/d6/broadcaster", methods=["GET", "POST"])
def d6_broadcaster():
    if not require_admin():
        return redirect(url_for("login"))

    cfg = globals().setdefault("BROADCASTER_CONFIG", {
        "baro_rule": "rising_post_storm",
        "min_baro_delta": "+2.0",
        "lookback_hours": 3,
        "min_tree_services": 3,
        "canopy_density": "High-Density Post-Storm Canopy",
        "broadcast_script": (
            "Canopy Command post-storm alert for tree service operators: homeowners in your high-density "
            "canopy corridor are requesting immediate tree and limb assessments. Press 1 now to connect live."
        ),
    })
    cfg.setdefault("lookback_hours", 3)
    cfg.setdefault("min_tree_services", 3)

    now_ts = datetime.utcnow().timestamp()
    seed_corridors = globals().setdefault("BROADCASTER_CORRIDORS", [
        {
            "id": "COR-1",
            "zone": "North Ridge Canopy Corridor",
            "zip": "81101",
            "is_high_density": True,
            "baseline_tree_services": 4,
            "field_condition": "Active squall / falling pressure",
            "shop_match": False,
            "readings": [
                {"ts": now_ts - 7200, "hpa": 1014.6},
                {"ts": now_ts - 1800, "hpa": 1012.2},
            ],
        },
        {
            "id": "COR-2",
            "zone": "Sangre Foothills Dense Timber",
            "zip": "81123",
            "is_high_density": True,
            "baseline_tree_services": 5,
            "field_condition": "Post-storm wet/windy ground — crews shop-bound",
            "shop_match": True,
            "readings": [
                {"ts": now_ts - 7200, "hpa": 1009.4},
                {"ts": now_ts - 1200, "hpa": 1013.2},
            ],
        },
        {
            "id": "COR-3",
            "zone": "Rio Grande Cottonwood Belt",
            "zip": "81144",
            "is_high_density": True,
            "baseline_tree_services": 2,
            "field_condition": "Saturated soil / gusty canopy",
            "shop_match": True,
            "readings": [
                {"ts": now_ts - 5400, "hpa": 1011.0},
                {"ts": now_ts - 900, "hpa": 1013.6},
            ],
        },
    ])

    raw_tenants = globals().get("TENANTS") if isinstance(globals().get("TENANTS"), (list, dict)) else []
    all_tenants = list(raw_tenants.values()) if isinstance(raw_tenants, dict) else list(raw_tenants or [])
    real_tenants = [t for t in all_tenants if isinstance(t, dict) and not t.get("is_mock") and not t.get("mock")]

    flash_msg = None
    test_result = None

    if request.method == "POST":
        action = (request.form.get("action") or "save_broadcaster").strip()
        cfg["baro_rule"] = (request.form.get("baro_rule") or cfg["baro_rule"]).strip()
        cfg["min_baro_delta"] = (request.form.get("min_baro_delta") or cfg["min_baro_delta"]).strip()
        cfg["canopy_density"] = (request.form.get("canopy_density") or cfg["canopy_density"]).strip()
        cfg["broadcast_script"] = (request.form.get("broadcast_script") or cfg["broadcast_script"]).strip()
        try:
            cfg["lookback_hours"] = max(1, min(12, int(request.form.get("lookback_hours") or cfg.get("lookback_hours", 3))))
        except Exception:
            cfg["lookback_hours"] = 3
        try:
            cfg["min_tree_services"] = max(1, min(25, int(request.form.get("min_tree_services") or cfg.get("min_tree_services", 3))))
        except Exception:
            cfg["min_tree_services"] = 3

        if action == "test_broadcaster":
            real_queue = [b for b in (globals().get("BROADCASTER_READY_QUEUE") or []) if isinstance(b, dict) and not b.get("is_mock")][:10]
            globals()["BROADCASTER_READY_QUEUE"] = real_queue
            test_result = (
                f"Test passed: Evaluated recent {cfg['lookback_hours']}h barometric window, canopy density, "
                f"and minimum {cfg['min_tree_services']} tree-service threshold."
            )
        else:
            flash_msg = "Saved Broadcaster rules, lookback window, and minimum tree-service threshold."

    try:
        min_delta_req = float(str(cfg.get("min_baro_delta", "+2.0")).replace("+", "").strip())
    except Exception:
        min_delta_req = 2.0

    lookback_sec = float(cfg.get("lookback_hours", 3)) * 3600.0
    min_services_req = int(cfg.get("min_tree_services", 3))
    require_high_density = "high-density" in str(cfg.get("canopy_density", "")).lower() or "dense" in str(cfg.get("canopy_density", "")).lower()

    corridors = []
    for c in seed_corridors:
        czip = str(c.get("zip") or "").strip()
        matched_services = sum(
            1 for t in real_tenants
            if czip and czip in str(t.get("zips") or t.get("zip_codes") or t.get("territory_zips") or "")
        )
        tree_count = matched_services if matched_services > 0 else int(c.get("baseline_tree_services", 0))
        is_dense = bool(c.get("is_high_density", True))

        recent_readings = sorted(
            [r for r in (c.get("readings") or []) if isinstance(r, dict) and (now_ts - float(r.get("ts", now_ts))) <= lookback_sec],
            key=lambda x: float(x.get("ts", 0)),
        )
        if len(recent_readings) >= 2:
            prior_hpa = float(recent_readings[-2]["hpa"])
            curr_hpa = float(recent_readings[-1]["hpa"])
            baro_delta = round(curr_hpa - prior_hpa, 1)
            if baro_delta > 0:
                baro_trend = f"Rising (+{baro_delta:.1f} hPa / {cfg['lookback_hours']}h window)"
            elif baro_delta < 0:
                baro_trend = f"Falling ({baro_delta:.1f} hPa / {cfg['lookback_hours']}h window)"
            else:
                baro_trend = f"Flat (0.0 hPa / {cfg['lookback_hours']}h window)"
        elif len(recent_readings) == 1:
            baro_delta = None
            baro_trend = f"Pending baseline ({cfg['lookback_hours']}h window needs 2nd poll)"
        else:
            baro_delta = None
            baro_trend = f"No recent poll in {cfg['lookback_hours']}h window"

        reasons = []
        if require_high_density and not is_dense:
            reasons.append("Low canopy density")
        if tree_count < min_services_req:
            reasons.append(f"Only {tree_count} tree service(s) (min {min_services_req} required)")
        if baro_delta is None:
            reasons.append("Insufficient recent barometer readings")
        elif cfg.get("baro_rule") == "rising_post_storm" and baro_delta < min_delta_req:
            reasons.append(f"Barometer delta {baro_delta:+.1f} hPa below +{min_delta_req:.1f} hPa target")
        elif not c.get("shop_match"):
            reasons.append("Not in post-storm shop window")

        leapfrogged = len(reasons) > 0
        reason_text = (
            "Leapfrogged: " + " • ".join(reasons)
            if leapfrogged
            else f"Qualifies ({tree_count} tree services • High-density canopy)"
        )

        corridors.append({
            "id": c.get("id", ""),
            "zone": c.get("zone", ""),
            "zip": czip,
            "is_high_density": is_dense,
            "tree_service_count": tree_count,
            "baro_delta": baro_delta,
            "baro_trend": baro_trend,
            "field_condition": c.get("field_condition", ""),
            "shop_match": bool(c.get("shop_match")),
            "leapfrogged": leapfrogged,
            "reason": reason_text,
        })

    active_corridor = next((c for c in corridors if not c["leapfrogged"]), None)
    for c in corridors:
        if active_corridor and c["id"] == active_corridor["id"]:
            c["status_label"] = "ACTIVE SHOP WINDOW"
        elif c["leapfrogged"]:
            c["status_label"] = "LEAPFROGGED"
        else:
            c["status_label"] = "STANDBY"

    buffer_items = [b for b in (globals().get("BROADCASTER_READY_QUEUE") or []) if isinstance(b, dict)][:10]

    sb = {
        "pilot_count": sum(1 for t in real_tenants if str(t.get("tier", "Pilot")).lower() == "pilot"),
        "member_count": sum(1 for t in real_tenants if str(t.get("tier", "")).lower() == "member"),
        "leads_run": 0,
        "ad_hocs": 0,
        "appointments_set": 0,
        "callbacks": 0,
        "missed_texts": 0,
        "revenue": 0.0,
    }

    listed_zip = (
        (active_corridor.get("zip") if isinstance(active_corridor, dict) and active_corridor.get("zip") else None)
        or "28150"
    )
    surrounding_zips = _surrounding_zips_for_zip(listed_zip)[1:]
    virtual_call_summary = None
    if request.method == "POST" and (request.form.get("action") or "").strip() == "pull_virtual_call_count":
        virtual_call_summary = _compute_virtual_zip_seed_count(listed_zip)

    return render_template(
        "d6_broadcaster.html",
        listed_zip=listed_zip,
        surrounding_zips=surrounding_zips,
        virtual_call_summary=virtual_call_summary,
        broadcaster_cfg=cfg,
        canopy_corridors=corridors,
        current_corridor=active_corridor,
        buffer_items=buffer_items,
        test_result=test_result,
        flash_msg=flash_msg,
        sb=sb,
        scoreboard=sb,
    )

@app.route("/d6/tenants", methods=["GET", "POST"])
def d6_tenants():
    return redirect(url_for("d6_switchboard"))

def _hydrate_zip_clusters_from_report_state(target_zips=None):
    clusters = globals().get("ZIP_CLUSTERS")
    if not isinstance(clusters, dict):
        return clusters
    state_path = os.path.join("data", "report_state.json")
    if not os.path.exists(state_path):
        return clusters
    try:
        st = json.loads(open(state_path, encoding="utf-8").read())
    except Exception:
        return clusters
    if not isinstance(st, dict):
        return clusters

    p_clusters = st.get("persisted_zip_clusters") if isinstance(st.get("persisted_zip_clusters"), dict) else {}
    for z, p_rec in p_clusters.items():
        zs = str(z).strip()
        if not zs or not isinstance(p_rec, dict):
            continue
        cur = clusters.setdefault(zs, {"zip": zs, "city": p_rec.get("city") or "", "leads": []})
        if not cur.get("city") and p_rec.get("city"):
            cur["city"] = p_rec.get("city")
        if not cur.get("leads") and isinstance(p_rec.get("leads"), list) and p_rec["leads"]:
            cur["leads"] = list(p_rec["leads"])
        if cur.get("scanned_parcels") is None and p_rec.get("scanned_parcels") is not None:
            cur["scanned_parcels"] = p_rec.get("scanned_parcels")

    imp_leads = st.get("imported_leads") if isinstance(st.get("imported_leads"), list) else []
    wanted = {str(z).strip() for z in (target_zips or []) if str(z).strip()}
    by_zip = {}
    for item in imp_leads:
        if not isinstance(item, dict):
            continue
        zs = str(item.get("zip") or "").strip()
        if not zs or (wanted and zs not in wanted):
            continue
        by_zip.setdefault(zs, []).append(item)

    for zs, items in by_zip.items():
        cur = clusters.setdefault(zs, {"zip": zs, "city": "", "leads": []})
        existing = list(cur.get("leads") or [])
        seen_ids = {
            str(x.get("id") or x.get("sku") or x.get("address") or "")
            for x in existing
            if isinstance(x, dict)
        }
        for lead in items:
            key = str(lead.get("id") or lead.get("sku") or lead.get("address") or "")
            if not key or key not in seen_ids:
                existing.append(lead)
                if key:
                    seen_ids.add(key)
        cur["leads"] = existing
        if not cur.get("scanned_parcels") or int(cur.get("scanned_parcels") or 0) < len(existing):
            cur["scanned_parcels"] = len(existing)
    return clusters


def evaluate_zip_territory_inventory(zips_input, quota_per_tenant=40, active_tenants_count=0):
    raw_zips = [z.strip() for z in str(zips_input or "").replace(";", ",").split(",") if z.strip()]
    seen = []
    for z in raw_zips:
        if z not in seen:
            seen.append(z)

    quota = max(1, int(quota_per_tenant or 40))
    _hydrate_zip_clusters_from_report_state(seen)
    clusters = globals().get("ZIP_CLUSTERS") if isinstance(globals().get("ZIP_CLUSTERS"), dict) else {}
    gates = (globals().get("HAZARD_REGISTRY") or {}).get("gates") or globals().get("DEFAULT_VALIDITY_GATES") or {"cooldown_days": 180, "ghost_holdout_days": 365, "require_address": True, "require_structure": True, "require_canopy_reach": True}
    flags = (globals().get("HAZARD_REGISTRY") or {}).get("flags") or globals().get("DEFAULT_HAZARD_FLAGS") or []
    active_flag_labels = [f["label"] for f in flags if f.get("active", True)]

    total_scanned = 0
    passed_validity = 0
    tier_a_count = 0
    tier_b_count = 0
    cooldown_excluded = 0
    hazard_counts = {lbl: 0 for lbl in active_flag_labels}
    per_zip_rows = []

    for z in seen:
        z_rec = clusters.get(z) if isinstance(clusters.get(z), dict) else {}
        leads = [
            item for item in (z_rec.get("leads") or [])
            if isinstance(item, dict) and not item.get("is_mock") and not item.get("mock")
        ]
        z_scanned = int(z_rec.get("scanned_parcels") or len(leads) or 0)
        z_passed = 0
        z_tier_a = 0
        z_tier_b = 0
        z_cooldown = 0

        for item in leads:
            if gates.get("cooldown_days", 180) and int(item.get("days_since_worked") or 999) < int(gates.get("cooldown_days", 180)):
                z_cooldown += 1
                continue
            if gates.get("require_address", True) and not str(item.get("address") or "").strip():
                continue
            ghost_days = int(item.get("days_since_ghost_check") or 0)
            if item.get("ghost_structure") or item.get("has_structure") is False:
                if ghost_days < int(gates.get("ghost_holdout_days", 365)):
                    z_cooldown += 1
                    continue
                if gates.get("require_structure", True):
                    continue
            if gates.get("require_canopy_reach", True) and item.get("canopy_reaches_target") is False:
                continue

            z_passed += 1
            z_tier_a += 1

            h_txt = str(item.get("hazard") or "").lower()
            matched_any = False
            for lbl in active_flag_labels:
                key_word = lbl.split("/")[0].strip().lower()
                if key_word and key_word in h_txt:
                    hazard_counts[lbl] = hazard_counts.get(lbl, 0) + 1
                    matched_any = True
            if not matched_any and active_flag_labels:
                hazard_counts[active_flag_labels[0]] = hazard_counts.get(active_flag_labels[0], 0) + 1

        total_scanned += z_scanned
        passed_validity += z_passed
        tier_a_count += z_tier_a
        tier_b_count += z_tier_b
        cooldown_excluded += z_cooldown
        per_zip_rows.append({
            "zip": z,
            "city": z_rec.get("city") or "",
            "scanned": z_scanned,
            "passed": z_passed,
            "tier_a": z_tier_a,
            "tier_b": z_tier_b,
            "cooldown": z_cooldown,
        })

    monthly_demand = max(1, active_tenants_count) * quota if active_tenants_count > 0 else quota
    tier_a_runway_months = round(tier_a_count / monthly_demand, 1) if tier_a_count > 0 else 0.0
    combined_runway_months = round((tier_a_count + tier_b_count) / monthly_demand, 1) if (tier_a_count + tier_b_count) > 0 else 0.0

    return {
        "zips": seen,
        "zips_text": ", ".join(seen),
        "quota": quota,
        "total_scanned": total_scanned,
        "passed_validity": passed_validity,
        "tier_a_count": tier_a_count,
        "tier_b_count": tier_b_count,
        "cooldown_excluded": cooldown_excluded,
        "hazard_counts": hazard_counts,
        "per_zip_rows": per_zip_rows,
        "tier_a_runway_months": tier_a_runway_months,
        "combined_runway_months": combined_runway_months,
    }


@app.route("/d6/reports", methods=["GET", "POST"])
@app.route("/d6/global-reports", methods=["GET", "POST"])
def d6_global_reports():
    if not require_admin():
        return redirect(url_for("login"))

    if "ensure_demo_and_partner_defaults" in globals() and callable(ensure_demo_and_partner_defaults):
        ensure_demo_and_partner_defaults(TENANTS)

    os.makedirs("data", exist_ok=True)
    state_path = os.path.join("data", "report_state.json")

    default_categories = [
        {
            "id": "global_monthly",
            "label": "1. Global Monthly Totals",
            "slice": "global_monthly",
            "input_type": "none",
            "placeholder": "No search input needed — select month below",
            "hint": "System-wide monthly financial, appointment, SMS, and copy totals.",
        },
        {
            "id": "single_contractor",
            "label": "2. Single Contractor",
            "slice": "single_contractor",
            "input_type": "contractor",
            "placeholder": "Enter D2 contractor name or username (e.g. Johnny)",
            "hint": "Requires a D2 contractor name, username, or tenant ID.",
        },
        {
            "id": "sku_lookup",
            "label": "3. SKU Lookup / Range / List",
            "slice": "sku_lookup",
            "input_type": "sku",
            "placeholder": "SKU-81101-0001-PINE  |  SKU-001 through SKU-010  |  SKU-1, SKU-2",
            "hint": "Accepts a single SKU, 'SKU-A through SKU-B' range, or comma-delimited SKUs. Includes Validity & Audit.",
        },
        {
            "id": "sold_zip_inventory",
            "label": "4. Sold to D2s / ZIP Inventory",
            "slice": "sold_zip_inventory",
            "input_type": "zip_or_d2",
            "placeholder": "Enter 5-digit ZIP(s) (e.g. 81101, 28150) or D2 name",
            "hint": "Enter 5-digit ZIP(s) and/or D2 name. Shows Sold to D2s (0 if none assigned), Left to Sell, and simple Hazard/Concern totals.",
        },
        {
            "id": "hazard_trees",
            "label": "5. Hazard Trees",
            "slice": "hazard_trees",
            "input_type": "zip_optional",
            "placeholder": "Enter 5-digit ZIP(s) (e.g. 81101, 28150) or leave blank for all",
            "hint": "Historical ZIP-based hazard tree rollup & full database hazard flag list (no species).",
        },
        {
            "id": "trees_of_concern",
            "label": "6. Trees of Concern",
            "slice": "trees_of_concern",
            "input_type": "zip_optional",
            "placeholder": "Enter 5-digit ZIP(s) (e.g. 81101) or leave blank for all",
            "hint": "Forward 3-4 year hazard projections + D5/Ad Hoc supplemental concern items (no species).",
        },
        {
            "id": "lead_validation_filters",
            "label": "7. Lead Validation Filters",
            "slice": "lead_validation_filters",
            "input_type": "keyword_optional",
            "placeholder": "Filter rule keyword (e.g. Ghost Structure) or leave blank for all",
            "hint": "System-wide plain-English lead verification filters (e.g. Ghost Structure demolition permit check).",
        },
    ]

    def _load_report_state():
        base = {
            "categories": [dict(c) for c in default_categories],
            "hazard_flags": [
                "Leaning toward primary structure / roofline",
                "Overhanging porch, deck, or garage",
                "Root crown lift / soil heave beside foundation",
                "Overhanging service drop / secondary line",
                "Encroaching on driveway or primary access lane",
                "Obstructing sightline at road or entry",
                "Storm-fractured limb / hanger in upper crown",
                "Exposed or severed structural roots",
                "Severe trunk crack, split, or bark loss",
                "Dead or dying leader / crown dieback",
                "Shared neighbor hazard",
                "Slope / bank destabilization near structure",
            ],
            "concern_flags": [
                "3-4 year lean trajectory projected to cross hazard degree threshold",
                "Projected crown expansion into structure / roof clearance zone within 3-4 years",
                "Projected root-zone encroachment toward slab, footings, or septic/utility lines",
                "Progressive decline / dieback projected to reach hazard removal threshold in 3-4 years",
                "D5 Ad Hoc supplemental canopy concern near structure/utility",
                "D5 Ad Hoc callback / follow-up inspection item",
                "Tight crane / bucket / chipper access requiring pre-job staging plan",
                "Multi-stem codominant union worth monitoring for split risk",
            ],
            "validation_filters": [
                "Ghost Structure (365-Day Holdout): Demolished or missing structures are excluded from resweeps for at least 365 days",
                "Parcel Data Freshness: Record verified within active validity window",
            ],
            "category_overrides": {},
            "persisted_zip_clusters": {},
            "imported_leads": [],
        }
        loaded = None
        endpoint, headers = _supabase_tenant_headers() if "_supabase_tenant_headers" in globals() else (None, None)
        if endpoint:
            try:
                read_headers = dict(headers)
                read_headers.pop("Prefer", None)
                resp = _requests.get(f"{endpoint}?id=eq.__global_reports_state__&select=data", headers=read_headers, timeout=6)
                if resp.status_code == 200:
                    rows = resp.json() or []
                    if rows and isinstance(rows[0], dict) and isinstance(rows[0].get("data"), dict):
                        loaded = rows[0]["data"]
            except Exception:
                loaded = None
        if not isinstance(loaded, dict) and os.path.exists(state_path):
            try:
                loaded = json.loads(open(state_path, encoding="utf-8").read())
            except Exception:
                loaded = None
        if isinstance(loaded, dict):
            if isinstance(loaded.get("categories"), list) and loaded["categories"]:
                base["categories"] = loaded["categories"]
            if isinstance(loaded.get("hazard_flags"), list):
                base["hazard_flags"] = loaded["hazard_flags"]
            if isinstance(loaded.get("concern_flags"), list):
                base["concern_flags"] = loaded["concern_flags"]
            if isinstance(loaded.get("validation_filters"), list):
                base["validation_filters"] = loaded["validation_filters"]
            if isinstance(loaded.get("category_overrides"), dict):
                base["category_overrides"] = loaded["category_overrides"]
            if isinstance(loaded.get("persisted_zip_clusters"), dict):
                base["persisted_zip_clusters"] = loaded["persisted_zip_clusters"]
            if isinstance(loaded.get("imported_leads"), list):
                base["imported_leads"] = loaded["imported_leads"]
            if isinstance(loaded.get("prerelease_leads"), list):
                base["prerelease_leads"] = loaded["prerelease_leads"]
        if not base.get("imported_leads") and os.path.exists(state_path):
            try:
                disk_st = json.loads(open(state_path, encoding="utf-8").read())
                if isinstance(disk_st, dict) and isinstance(disk_st.get("imported_leads"), list) and disk_st["imported_leads"]:
                    base["imported_leads"] = disk_st["imported_leads"]
                if isinstance(disk_st, dict) and not base.get("prerelease_leads") and isinstance(disk_st.get("prerelease_leads"), list):
                    base["prerelease_leads"] = disk_st["prerelease_leads"]
            except Exception:
                pass
        return base

    def _is_lead_valid_for_sale(lead_item, max_age_days=45):
        if not isinstance(lead_item, dict):
            return False
        status_val = str(lead_item.get("status") or "available").strip().lower()
        if status_val in ("sold", "archived", "invalid", "expired", "deleted"):
            return False
        if lead_item.get("invalid") is True or lead_item.get("expired") is True:
            return False
        ts_raw = lead_item.get("routed_at") or lead_item.get("harvested_at") or lead_item.get("created_at")
        if ts_raw:
            try:
                dt_obj = datetime.fromisoformat(str(ts_raw).replace("Z", "+00:00"))
                now_dt = datetime.now(dt_obj.tzinfo) if dt_obj.tzinfo else datetime.now()
                age_days = (now_dt - dt_obj).total_seconds() / 86400.0
                if age_days > max_age_days:
                    return False
            except Exception:
                pass
        return True

    def _verify_callback_phone_double_lock(phone_raw, phone_confirm_raw="", verified_flag=False):
        p1 = "".join(ch for ch in str(phone_raw or "") if ch.isdigit())
        p2 = "".join(ch for ch in str(phone_confirm_raw or "") if ch.isdigit())
        if len(p1) < 10:
            return False, "A valid 10-digit homeowner phone number is required."
        if p2:
            if p1 != p2:
                return False, "Phone numbers do not match. Re-enter both fields to verify."
            return True, p1
        if bool(verified_flag):
            return True, p1
        return False, "Double-verification required: confirm the phone number twice before setting a callback or appointment."

    def _attach_harvest_d3_routing(lead_item, default_d3="D3-NC-WEST-01"):
        if not isinstance(lead_item, dict):
            return lead_item
        if not lead_item.get("d3_route"):
            z = str(lead_item.get("zip") or "28150").strip()
            corr = str(lead_item.get("corridor") or f"Corridor {z}").strip()
            lead_item["d3_route"] = {
                "d3_id": lead_item.get("assigned_d3") or default_d3,
                "zip": z,
                "corridor": corr,
                "partner": "Johnny Bailey",
                "harvest_bound": True,
                "routed_at": lead_item.get("routed_at") or datetime.now().isoformat(),
            }
        return lead_item

    def _save_report_state(st):
        try:
            with open(state_path, "w", encoding="utf-8") as fh:
                json.dump(st, fh, indent=2)
        except Exception:
            pass
        endpoint, headers = _supabase_tenant_headers() if "_supabase_tenant_headers" in globals() else (None, None)
        if endpoint:
            try:
                payload = [{"id": "__global_reports_state__", "data": st}]
                _requests.post(endpoint, headers=headers, data=json.dumps(payload), timeout=6)
            except Exception:
                pass

    r_state = _load_report_state()
    categories = r_state["categories"]

    legacy_map = {
        "global": "global_monthly",
        "single_d2": "single_contractor",
        "harvesting": "sold_zip_inventory",
    }
    raw_cat = (request.args.get("cat") or request.form.get("cat") or "").strip()
    if not raw_cat:
        legacy_v = (request.args.get("view") or "").strip().lower()
        raw_cat = legacy_map.get(legacy_v, categories[0]["id"] if categories else "global_monthly")

    active_cat = next((c for c in categories if c["id"] == raw_cat), categories[0] if categories else default_categories[0])
    cat_id = active_cat["id"]
    cat_slice = active_cat.get("slice") or cat_id

    raw_q = (request.args.get("q") or request.form.get("q") or "").strip()
    selected_month = (request.args.get("month") or request.form.get("month") or "").strip()
    requested_tid = (request.args.get("tenant") or request.form.get("tenant") or "").strip().lower()

    if requested_tid in ("clear", "all", "none"):
        session.pop("active_d6_tenant", None)
        requested_tid = ""
    elif requested_tid:
        session["active_d6_tenant"] = requested_tid

    active_sess_tid = (requested_tid or session.get("active_d6_tenant") or "").strip().lower()

    def _match_tenant(term):
        t_low = (term or "").strip().lower()
        if not t_low or not isinstance(TENANTS, dict):
            return None, None
        for k, tv in TENANTS.items():
            if not isinstance(tv, dict) or tv.get("is_mock") or tv.get("mock"):
                continue
            hay = " ".join(str(tv.get(f) or "") for f in ("tenant_id", "username", "short_name", "company_legal_name", "owner_name", "contact_name", "email")).lower()
            if t_low in hay or (t_low == "johnny" and "bailey" in hay):
                return str(k), tv
            if False:
                continue
            cands = [
                str(k).lower(),
                str(tv.get("username") or "").lower(),
                str(tv.get("tenant_id") or "").lower(),
                str(tv.get("short_name") or "").lower(),
                str(tv.get("company_legal_name") or "").lower(),
            ]
            if t_low in cands or any(t_low in c for c in cands if c and len(t_low) >= 3):
                return str(k), tv
        return None, None

    persisted_clusters = r_state.setdefault("persisted_zip_clusters", {})
    # If raw_q contains lead data (has commas + street/letter text, not just pure 5-digit ZIPs or tenant name),
    # import those lead rows automatically on Apply and switch search_q to Bailey's ZIP cluster.
    _q_parts = [p.strip() for p in raw_q.split(",") if p.strip()]
    _is_pure_zips = bool(_q_parts) and all(p.isdigit() and len(p) == 5 for p in _q_parts)
    _matched_pre_k, _ = _match_tenant(raw_q)
    if raw_q and not _is_pure_zips and not _matched_pre_k and ("," in raw_q or "\n" in raw_q):
        imp_list = r_state.setdefault("imported_leads", [])
        added_cnt = 0
        touched_zips = []
        for line in [ln.strip() for ln in raw_q.splitlines() if ln.strip()]:
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 2:
                continue
            if parts[0].lower() in ("address", "street", "addr"):
                continue
            found_zips = re.findall(r"\b(\d{5})\b", line)
            target_z = found_zips[-1] if found_zips else "28150"
            zdata = ZIP_CLUSTERS.setdefault(
                target_z,
                {
                    "zip": target_z,
                    "city": f"Territory {target_z}",
                    "cluster_name": f"Cluster {target_z}",
                    "est_mpg": 16.0,
                    "leads": [],
                },
            )
            if target_z not in touched_zips:
                touched_zips.append(target_z)
            addr = parts[0]
            owner = parts[1] if len(parts) >= 2 and parts[1] else "Property Owner"
            phone = parts[2] if len(parts) >= 3 and parts[2] else ""
            hazard = parts[3] if len(parts) >= 4 and parts[3] else "Canopy Hazard Assessment"
            corridor = parts[4] if len(parts) >= 5 and parts[4] else f"Corridor {target_z}"
            concern_flag = parts[5] if len(parts) >= 6 and parts[5] else ""
            seq_num = len(zdata["leads"]) + len(imp_list) + 1
            lead_rec = {
                "id": f"L-{target_z}-{seq_num:03d}",
                "zip": target_z,
                "corridor": corridor,
                "lat": 35.2921 + (seq_num * 0.0015),
                "lon": -81.5356 - (seq_num * 0.0015),
                "address": addr,
                "homeowner": owner,
                "phone": phone,
                "hazard": hazard,
                "hazard_flags": [hazard] if hazard else [],
                "tree_of_concerns_flags": [concern_flag] if concern_flag else [],
                "hazard_severity": "High",
                "status": "available",
                "_src_key": f"imp_{target_z}_{seq_num}_{datetime.now().strftime('%H%M%S')}",
                "_source_bucket": "IMPORTED_CLUSTER_LEADS",
            }
            zdata["leads"].append(lead_rec)
            imp_list.append(dict(lead_rec))
            added_cnt += 1
        if added_cnt > 0:
            cur_bz = list(persisted_clusters.get("baileys") or ["28150", "28151", "28152"])
            for tz in touched_zips:
                if tz not in cur_bz:
                    cur_bz.append(tz)
            persisted_clusters["baileys"] = cur_bz
            _save_report_state(r_state)
            session["active_d6_tenant"] = "baileys"
            active_sess_tid = "baileys"
            raw_q = ", ".join(cur_bz)
            status_banner = f"Imported {added_cnt} lead(s) into Bailey's ZIP cluster ({', '.join(cur_bz)}) on Apply."
    if not active_sess_tid and requested_tid == "" and "tenant" not in request.args:
        if isinstance(TENANTS, dict) and "baileys" in TENANTS:
            active_sess_tid = "baileys"
            session["active_d6_tenant"] = "baileys"

    def _persist_tenant_zips_to_db(t_key, zip_list):
        clean_z = []
        for z in zip_list:
            zs = str(z).strip()
            if zs and zs not in ("81101", "81123") and zs not in clean_z:
                clean_z.append(zs)
        if not clean_z:
            return
        persisted_clusters[t_key] = clean_z
        _save_report_state(r_state)
        if isinstance(TENANTS, dict) and t_key in TENANTS and isinstance(TENANTS[t_key], dict):
            TENANTS[t_key]["zips"] = list(clean_z)
            TENANTS[t_key]["assigned_zips"] = list(clean_z)
            TENANTS[t_key]["reserved_zips"] = list(clean_z)
            TENANTS[t_key]["zips_cleared"] = False
            if "save_tenant_to_supabase" in globals() and callable(save_tenant_to_supabase):
                try:
                    save_tenant_to_supabase(t_key, TENANTS[t_key])
                except Exception:
                    pass

    matched_key, matched_t = _match_tenant(raw_q)
    if matched_key and matched_t:
        session["active_d6_tenant"] = matched_key
        active_sess_tid = matched_key
        tzips = [str(z).strip() for z in (matched_t.get("zips") or matched_t.get("assigned_zips") or persisted_clusters.get(matched_key) or []) if str(z).strip()]
        if not tzips and matched_key == "baileys":
            tzips = ["28150", "28151", "28152"]
        if tzips:
            _persist_tenant_zips_to_db(matched_key, tzips)
        if tzips and cat_slice in ("sold_zip_inventory", "hazard_trees", "trees_of_concern"):
            search_q = ", ".join(tzips)
        else:
            search_q = raw_q
    else:
        search_q = raw_q
        explicit_zips = [p.strip() for p in search_q.split(",") if p.strip().isdigit() and len(p.strip()) == 5]
        if explicit_zips and cat_slice in ("sold_zip_inventory", "hazard_trees", "trees_of_concern"):
            target_tkey = active_sess_tid or "baileys"
            _persist_tenant_zips_to_db(target_tkey, explicit_zips)
        elif not search_q and cat_slice in ("sold_zip_inventory", "hazard_trees", "trees_of_concern"):
            target_tkey = active_sess_tid or "baileys"
            saved_z = list(persisted_clusters.get(target_tkey) or [])
            if not saved_z and isinstance(TENANTS, dict) and target_tkey in TENANTS:
                saved_z = [str(z).strip() for z in (TENANTS[target_tkey].get("zips") or TENANTS[target_tkey].get("assigned_zips") or []) if str(z).strip()]
            if not saved_z and target_tkey == "baileys":
                saved_z = ["28150", "28151", "28152"]
            if saved_z:
                search_q = ", ".join(saved_z)

    tenant_choices = []
    if isinstance(TENANTS, dict):
        for k, tv in TENANTS.items():
            if isinstance(tv, dict) and not tv.get("is_mock") and not tv.get("mock"):
                tenant_choices.append({
                    "key": str(k),
                    "label": tv.get("short_name") or tv.get("company_legal_name") or str(k),
                    "zips": [str(z).strip() for z in (tv.get("zips") or tv.get("assigned_zips") or []) if str(z).strip()],
                })

    validation_error = None
    ai_confirm_prompt = None
    status_banner = None

    def _find_similar_items(new_text, existing_list):
        nt = new_text.strip().lower()
        tokens = {w for w in re.findall(r"[a-z0-9]+", nt) if len(w) > 2}
        matches = []
        for ex in existing_list:
            el = ex.strip().lower()
            if nt == el or nt in el or el in nt:
                matches.append(ex)
                continue
            etoks = {w for w in re.findall(r"[a-z0-9]+", el) if len(w) > 2}
            if tokens and etoks and len(tokens & etoks) >= max(1, min(len(tokens), len(etoks)) // 2 + 1):
                matches.append(ex)
        return matches

    if request.method == "POST":
        action = (request.form.get("action") or "").strip()
        target_pool_key = {
            "hazard_trees": "hazard_flags",
            "trees_of_concern": "concern_flags",
            "lead_validation_filters": "validation_filters",
        }.get(cat_slice)

        if action == "stage_plain_rule" and target_pool_key:
            rule_op = (request.form.get("rule_op") or "add").strip()
            plain_text = (request.form.get("plain_text") or "").strip()
            if not plain_text:
                validation_error = "Enter a plain-English statement before requesting AI verification."
            else:
                existing_list = r_state.get(target_pool_key, [])
                dups = _find_similar_items(plain_text, existing_list)
                ai_confirm_prompt = {
                    "rule_op": rule_op,
                    "plain_text": plain_text,
                    "duplicates": dups,
                    "exact_exists": any(plain_text.lower() == x.lower() for x in existing_list),
                }

        elif action == "commit_plain_rule" and target_pool_key:
            rule_op = (request.form.get("rule_op") or "add").strip()
            plain_text = (request.form.get("plain_text") or "").strip()
            existing_list = r_state.setdefault(target_pool_key, [])
            if rule_op == "add" and plain_text:
                if not any(plain_text.lower() == x.lower() for x in existing_list):
                    existing_list.append(plain_text)
                    _save_report_state(r_state)
                    status_banner = f'Confirmed and added: "{plain_text}"'
                else:
                    validation_error = f'Already exists in this category: "{plain_text}"'
            elif rule_op == "delete" and plain_text:
                before_n = len(existing_list)
                r_state[target_pool_key] = [x for x in existing_list if x.lower() != plain_text.lower()]
                if len(r_state[target_pool_key]) < before_n:
                    _save_report_state(r_state)
                    status_banner = f'Confirmed and deleted: "{plain_text}"'
                else:
                    validation_error = f'Exact entry not found to delete: "{plain_text}"'

        elif action == "add_category_override":
            ov_label = (request.form.get("ov_label") or "").strip()
            ov_detail = (request.form.get("ov_detail") or "").strip()
            ov_zip = (request.form.get("ov_zip") or "").strip()
            if not ov_label:
                validation_error = "Enter a result label/SKU/note to add to this category."
            else:
                ov_bucket = r_state.setdefault("category_overrides", {}).setdefault(cat_id, {"added": [], "deleted": []})
                ov_bucket["added"].append({
                    "id": f"OVR-{int(datetime.now().timestamp() * 1000)}",
                    "label": ov_label,
                    "detail": ov_detail or "Manual category override",
                    "zip": ov_zip or "-",
                })
                _save_report_state(r_state)
                status_banner = f"Persistent result added to {active_cat['label']} only."

        elif action == "delete_category_result":
            target_key = (request.form.get("target_key") or "").strip()
            ov_bucket = r_state.setdefault("category_overrides", {}).setdefault(cat_id, {"added": [], "deleted": []})
            if target_key.startswith("OVR-"):
                ov_bucket["added"] = [x for x in ov_bucket["added"] if x.get("id") != target_key]
            elif target_key:
                if target_key not in ov_bucket["deleted"]:
                    ov_bucket["deleted"].append(target_key)
                del_pool = r_state.setdefault("deleted_keys", [])
                if target_key not in del_pool:
                    del_pool.append(target_key)
                if target_key.startswith("ZIP-") and isinstance(TENANTS, dict):
                    z_code = target_key.split("-", 1)[1].strip()
                    for _tk, _tv in TENANTS.items():
                        if isinstance(_tv, dict):
                            for _zk in ("zips", "assigned_zips", "reserved_zips"):
                                if isinstance(_tv.get(_zk), list) and z_code in [str(x).strip() for x in _tv[_zk]]:
                                    _tv[_zk] = [x for x in _tv[_zk] if str(x).strip() != z_code]
                                    if not _tv[_zk]:
                                        _tv["zips_cleared"] = True
            _save_report_state(r_state)
            status_banner = f"Result removed from {active_cat['label']} (persistent until restored)."

        elif action == "remove_tenant_zip_cluster":
            rem_key = (request.form.get("tenant_key") or "").strip().lower()
            if rem_key and isinstance(TENANTS, dict) and rem_key in TENANTS and isinstance(TENANTS[rem_key], dict):
                TENANTS[rem_key]["zips"] = []
                TENANTS[rem_key]["assigned_zips"] = []
                TENANTS[rem_key]["reserved_zips"] = []
                TENANTS[rem_key]["zips_cleared"] = True
                if "save_tenant_to_supabase" in globals() and callable(save_tenant_to_supabase):
                    try:
                        save_tenant_to_supabase(rem_key, TENANTS[rem_key])
                    except Exception:
                        pass
                if (session.get("active_d6_tenant") or "").lower() == rem_key:
                    session.pop("active_d6_tenant", None)
                r_state.setdefault("persisted_zip_clusters", {}).pop(rem_key, None)
                _save_report_state(r_state)
                status_banner = f"Removed ZIP cluster for {TENANTS[rem_key].get('short_name') or rem_key}."

        elif action == "clear_all_zip_memory":
            r_state["category_overrides"] = {}
            r_state["deleted_keys"] = []
            r_state["persisted_zip_clusters"] = {}
            _save_report_state(r_state)
            session.pop("active_d6_tenant", None)
            if isinstance(TENANTS, dict):
                for tk, tv in TENANTS.items():
                    if isinstance(tv, dict):
                        tv["zips"] = []
                        tv["assigned_zips"] = []
                        tv["reserved_zips"] = []
                        tv["zips_cleared"] = True
                        if "save_tenant_to_supabase" in globals() and callable(save_tenant_to_supabase):
                            try:
                                save_tenant_to_supabase(tk, tv)
                            except Exception:
                                pass
            status_banner = "Cleared all persisted ZIP clusters and report overrides."

        elif action == "reset_pre_release_totals":
            zero_fields = (
                "leads_run", "ad_hocs", "appts_set", "callbacks", "missed_texts",
                "revenue", "monies_received", "total_sold", "appointments_set",
                "sms_resets", "sms_first_appointment_set", "sms_sorry_we_missed_you",
                "sms_copies_sent", "leads", "adhocs", "total_projected",
            )
            if isinstance(TENANTS, dict):
                for tk, tv in TENANTS.items():
                    if isinstance(tv, dict):
                        for zf in zero_fields:
                            if zf in tv:
                                tv[zf] = 0.0 if isinstance(tv[zf], float) else 0
                        for hist in (tv.get("usage_history") or []):
                            if isinstance(hist, dict):
                                for zf in zero_fields:
                                    if zf in hist:
                                        hist[zf] = 0.0 if isinstance(hist[zf], float) else 0
                        if "save_tenant_to_supabase" in globals() and callable(save_tenant_to_supabase):
                            try:
                                save_tenant_to_supabase(tk, tv)
                            except Exception:
                                pass
            r_state["category_overrides"] = {}
            r_state["deleted_keys"] = []
            _save_report_state(r_state)
            status_banner = "Reset all pre-release totals to 0 while preserving tenant accounts and persisted ZIP clusters."

        elif action == "import_cluster_leads":
            default_z = (request.form.get("import_zip") or "28150").strip()
            if not (default_z.isdigit() and len(default_z) == 5):
                default_z = "28150"
            raw_rows = (request.form.get("import_rows_text") or "").strip()
            if not raw_rows:
                validation_error = "Enter at least one lead row (Address, Homeowner, Phone, Hazard, Corridor) to import."
            else:
                imp_list = r_state.setdefault("imported_leads", [])
                added_cnt = 0
                touched_zips = []
                for line in [ln.strip() for ln in raw_rows.splitlines() if ln.strip()]:
                    parts = [p.strip() for p in line.split(",")]
                    if len(parts) >= 2 and parts[0].lower() in ("address", "street", "addr"):
                        continue
                    found_zips = re.findall(r"\b(\d{5})\b", line)
                    target_z = found_zips[-1] if found_zips else default_z
                    zdata = ZIP_CLUSTERS.setdefault(
                        target_z,
                        {
                            "zip": target_z,
                            "city": f"Territory {target_z}",
                            "cluster_name": f"Cluster {target_z}",
                            "est_mpg": 16.0,
                            "leads": [],
                        },
                    )
                    if target_z not in touched_zips:
                        touched_zips.append(target_z)
                    addr = parts[0] if len(parts) >= 1 and parts[0] else f"{100 + len(zdata['leads']) + 1} Main St, {target_z}"
                    owner = parts[1] if len(parts) >= 2 and parts[1] else "Property Owner"
                    phone = parts[2] if len(parts) >= 3 and parts[2] else ""
                    hazard = parts[3] if len(parts) >= 4 and parts[3] else "Canopy Hazard Assessment"
                    corridor = parts[4] if len(parts) >= 5 and parts[4] else f"Corridor {target_z}"
                    concern_flag = parts[5] if len(parts) >= 6 and parts[5] else ""
                    seq_num = len(zdata["leads"]) + len(imp_list) + 1
                    lead_rec = {
                        "id": f"L-{target_z}-{seq_num:03d}",
                        "zip": target_z,
                        "corridor": corridor,
                        "lat": 35.2921 + (seq_num * 0.0015),
                        "lon": -81.5356 - (seq_num * 0.0015),
                        "address": addr,
                        "homeowner": owner,
                        "phone": phone,
                        "hazard": hazard,
                        "hazard_flags": [hazard] if hazard else [],
                        "tree_of_concerns_flags": [concern_flag] if concern_flag else [],
                        "hazard_severity": "High",
                        "status": "available",
                        "_src_key": f"imp_{target_z}_{seq_num}_{datetime.now().strftime('%H%M%S')}",
                        "_source_bucket": "IMPORTED_CLUSTER_LEADS",
                    }
                    zdata["leads"].append(lead_rec)
                    imp_list.append(dict(lead_rec))
                    added_cnt += 1
                if added_cnt > 0:
                    persisted_c = r_state.setdefault("persisted_zip_clusters", {})
                    cur_bz = list(persisted_c.get("baileys") or ["28150", "28151", "28152"])
                    if target_z not in cur_bz:
                        cur_bz.append(target_z)
                    persisted_c["baileys"] = cur_bz
                    _save_report_state(r_state)
                    z_summary = ", ".join(touched_zips) if touched_zips else default_z
                    status_banner = f"Imported {added_cnt} lead(s) into Bailey's ZIP cluster ({z_summary}) and saved to report state."
                else:
                    validation_error = "No valid lead lines found to import."

        elif action == "clear_category_overrides":
            r_state.setdefault("category_overrides", {})[cat_id] = {"added": [], "deleted": []}
            _save_report_state(r_state)
            status_banner = f"Cleared persistent additions/deletions for {active_cat['label']}."

        elif action == "add_dropdown_category":
            new_label = (request.form.get("new_cat_label") or "").strip()
            new_slice = (request.form.get("new_cat_slice") or "sold_zip_inventory").strip()
            new_input = (request.form.get("new_cat_input") or "zip_optional").strip()
            new_ph = (request.form.get("new_cat_placeholder") or "Enter filter value...").strip()
            if not new_label:
                validation_error = "Enter a name for the new dropdown category."
            else:
                slug = re.sub(r"[^a-z0-9]+", "_", new_label.lower()).strip("_") or f"custom_{len(categories)+1}"
                if any(c["id"] == slug for c in categories):
                    slug = f"{slug}_{len(categories)+1}"
                categories.append({
                    "id": slug,
                    "label": new_label,
                    "slice": new_slice,
                    "input_type": new_input,
                    "placeholder": new_ph,
                    "hint": f"Custom category mapped to {new_slice.replace('_', ' ')}.",
                })
                _save_report_state(r_state)
                return redirect(url_for("d6_global_reports", cat=slug))

        elif action == "delete_dropdown_category":
            del_id = (request.form.get("del_cat_id") or "").strip()
            if len(categories) <= 1:
                validation_error = "At least one dropdown category must remain."
            else:
                r_state["categories"] = [c for c in categories if c["id"] != del_id]
                _save_report_state(r_state)
                next_id = r_state["categories"][0]["id"]
                return redirect(url_for("d6_global_reports", cat=next_id))

        elif action == "restore_default_categories":
            r_state["categories"] = [dict(c) for c in default_categories]
            _save_report_state(r_state)
            return redirect(url_for("d6_global_reports", cat="global_monthly"))

    in_type = active_cat.get("input_type") or "none"
    has_query_param = "q" in request.args
    if not validation_error and (has_query_param or search_q):
        if in_type == "contractor":
            if not search_q:
                validation_error = "Invalid input for Single Contractor: enter a D2 contractor name, username, or tenant ID."
            elif re.fullmatch(r"\d{5}(?:\s*,\s*\d{5})*", search_q):
                validation_error = "Invalid input for Single Contractor: ZIP codes are not valid here — enter a D2 contractor name."
        elif in_type == "sku":
            if not search_q:
                validation_error = "Invalid input for SKU Lookup: enter a SKU, 'SKU-A through SKU-B' range, or comma-delimited SKUs."
            else:
                is_range = bool(re.search(r"\bthrough\b", search_q, re.I))
                parts = [p.strip() for p in (re.split(r"\bthrough\b", search_q, flags=re.I) if is_range else search_q.split(",")) if p.strip()]
                if (is_range and len(parts) != 2) or not parts or any(not re.fullmatch(r"[A-Za-z0-9._-]+", p) for p in parts):
                    validation_error = "Invalid SKU format: use a single SKU (SKU-81101-0001-PINE), range (SKU-001 through SKU-010), or comma-delimited SKUs."
        elif in_type == "zip_or_d2":
            if search_q:
                tokens = [p.strip() for p in search_q.split(",") if p.strip()]
                bad = [t for t in tokens if not (re.fullmatch(r"\d{5}", t) or re.fullmatch(r"[A-Za-z0-9 ._-]{2,}", t))]
                if bad:
                    validation_error = "Invalid input for Sold to D2s / ZIP Inventory: enter 5-digit ZIP(s) (e.g. 81101, 28150) or a D2 name."
        elif in_type == "zip_optional":
            if search_q:
                tokens = [p.strip() for p in search_q.split(",") if p.strip()]
                if any(not re.fullmatch(r"\d{5}", t) for t in tokens):
                    validation_error = f"Invalid ZIP format for {active_cat['label']}: enter 5-digit ZIP code(s) separated by commas (e.g. 81101, 28150) or leave blank."

    def _num(val, is_float=False):
        try:
            if val is None or val == "":
                return 0.0 if is_float else 0
            return float(val) if is_float else int(float(val))
        except Exception:
            return 0.0 if is_float else 0

    raw_tenants = globals().get("TENANTS") if isinstance(globals().get("TENANTS"), dict) else {}
    real_tenants = []
    for k, t in raw_tenants.items():
        if isinstance(t, dict) and not t.get("is_mock") and not t.get("mock"):
            item = dict(t)
            item.setdefault("_key", str(k))
            item.setdefault("username", str(k))
            real_tenants.append(item)

    q_lower = search_q.lower()
    matched_tenants = []
    for t in real_tenants:
        hay = " ".join([
            str(t.get("_key", "")),
            str(t.get("short_name", "")),
            str(t.get("company_legal_name", "")),
            str(t.get("username", "")),
            str(t.get("tenant_id", "")),
            " ".join(str(z) for z in (t.get("zips") or [])),
        ]).lower()
        if not q_lower or q_lower in hay:
            matched_tenants.append(t)

    selected_tenant = None
    if cat_slice == "single_contractor" and not validation_error:
        if requested_tid or search_q:
            for t in real_tenants:
                if requested_tid and requested_tid in (
                    str(t.get("_key", "")).lower(),
                    str(t.get("username", "")).lower(),
                    str(t.get("tenant_id", "")).lower(),
                    str(t.get("short_name", "")).lower(),
                ):
                    selected_tenant = t
                    break
            if not selected_tenant and matched_tenants:
                selected_tenant = matched_tenants[0]
        if (search_q or requested_tid) and not selected_tenant:
            validation_error = f"No D2 contractor matched '{search_q or requested_tid}'."

    now_d = datetime.now().date()
    cur_ym = f"{now_d.year:04d}-{now_d.month:02d}"
    month_keys = {
        f"{now_d.year - 1:04d}-12",
        f"{now_d.year:04d}-11",
        f"{now_d.year:04d}-12",
        f"{now_d.year + 1:04d}-01",
        f"{now_d.year + 1:04d}-12",
    }

    source_tenants = [selected_tenant] if cat_slice == "single_contractor" and selected_tenant else ([] if cat_slice == "single_contractor" else real_tenants)
    for t in source_tenants:
        for h in (t.get("usage_history") or []):
            if isinstance(h, dict):
                raw_m = str(h.get("month") or h.get("period") or h.get("date") or "")[:7]
                if len(raw_m) == 7 and raw_m[4] == "-":
                    month_keys.add(raw_m)

    sorted_months = sorted(month_keys)
    if not selected_month:
        dec_cur = f"{now_d.year:04d}-12"
        selected_month = dec_cur if dec_cur in sorted_months else sorted_months[-1]

    month_names = {
        "01": "January", "02": "February", "03": "March", "04": "April",
        "05": "May", "06": "June", "07": "July", "08": "August",
        "09": "September", "10": "October", "11": "November", "12": "December",
    }

    monthly_reports = []
    for ym in sorted_months:
        monies_received = 0.0
        appointments_set = 0
        total_sold = 0
        sms_resets = 0
        sms_first_appt = 0
        sms_sorry_missed = 0
        sms_copies_sent = 0
        leads_cnt = 0
        adhocs_cnt = 0
        total_projected = 0.0

        for t in source_tenants:
            history = t.get("usage_history") or []
            matched_rows = [
                h for h in history
                if isinstance(h, dict) and str(h.get("month") or h.get("period") or h.get("date") or "")[:7] == ym
            ]
            if not matched_rows and ym == cur_ym and len(source_tenants) == 1:
                matched_rows = [t]

            for r in matched_rows:
                monies_received += _num(r.get("monies_received") if r.get("monies_received") is not None else r.get("revenue"), True)
                appointments_set += _num(r.get("appointments_set") if r.get("appointments_set") is not None else r.get("appts_set"))
                total_sold += _num(r.get("total_sold") if r.get("total_sold") is not None else r.get("sold"))
                sms_resets += _num(r.get("sms_resets") if r.get("sms_resets") is not None else r.get("resets"))
                sms_first_appt += _num(r.get("sms_first_appointment_set") if r.get("sms_first_appointment_set") is not None else r.get("first_appointment_set"))
                sms_sorry_missed += _num(r.get("sms_sorry_we_missed_you") if r.get("sms_sorry_we_missed_you") is not None else r.get("missed_texts"))
                sms_copies_sent += _num(r.get("sms_copies_sent") if r.get("sms_copies_sent") is not None else r.get("copies_sent"))
                leads_cnt += _num(r.get("leads") if r.get("leads") is not None else r.get("leads_run"))
                adhocs_cnt += _num(r.get("adhocs") if r.get("adhocs") is not None else r.get("ad_hocs"))
                total_projected += _num(r.get("total_projected") if r.get("total_projected") is not None else r.get("projected_revenue"), True)

        total_sms = sms_resets + sms_first_appt + sms_sorry_missed
        total_copies = sms_copies_sent + leads_cnt + adhocs_cnt
        yr_s, mo_s = ym.split("-")
        monthly_reports.append({
            "ym": ym,
            "month": f"{month_names.get(mo_s, mo_s)} {yr_s}",
            "total_monies_received": monies_received,
            "total_appointments_set": appointments_set,
            "total_sold": total_sold,
            "total_sms": total_sms,
            "sms_resets": sms_resets,
            "sms_first_appointment_set": sms_first_appt,
            "sms_sorry_we_missed_you": sms_sorry_missed,
            "total_copies": total_copies,
            "sms_copies_sent": sms_copies_sent,
            "leads": leads_cnt,
            "adhocs": adhocs_cnt,
            "total_projected": total_projected,
        })

    active_month_report = next((m for m in monthly_reports if m["ym"] == selected_month), monthly_reports[-1])

    lead_pool = []
    for src_name in ("HARVESTED_LEADS", "LEADS", "LEAD_INVENTORY", "AD_HOC_LEADS"):
        raw_src = globals().get(src_name)
        if isinstance(raw_src, dict):
            for k, item in raw_src.items():
                if isinstance(item, dict):
                    row = dict(item)
                    row.setdefault("_src_key", str(k))
                    row.setdefault("_source_bucket", src_name)
                    lead_pool.append(row)
        elif isinstance(raw_src, list):
            for idx_i, item in enumerate(raw_src):
                if isinstance(item, dict):
                    row = dict(item)
                    row.setdefault("_src_key", str(idx_i))
                    row.setdefault("_source_bucket", src_name)
                    lead_pool.append(row)

    endpoint_l, headers_l = _supabase_tenant_headers() if "_supabase_tenant_headers" in globals() else (None, None)
    if endpoint_l:
        try:
            read_h = dict(headers_l)
            read_h.pop("Prefer", None)
            resp_l = _requests.get(f"{endpoint_l}?id=eq.__harvested_leads__&select=data", headers=read_h, timeout=6)
            if resp_l.status_code == 200:
                rows_l = resp_l.json() or []
                if rows_l and isinstance(rows_l[0], dict):
                    raw_sb_leads = rows_l[0].get("data")
                    items_iter = raw_sb_leads.values() if isinstance(raw_sb_leads, dict) else (raw_sb_leads if isinstance(raw_sb_leads, list) else [])
                    for idx_sb, item in enumerate(items_iter):
                        if isinstance(item, dict) and not item.get("is_mock") and not item.get("mock"):
                            row = dict(item)
                            row.setdefault("_src_key", f"sb_{idx_sb}")
                            row.setdefault("_source_bucket", "SUPABASE_LEADS")
                            lead_pool.append(row)
        except Exception:
            pass

    _zc_map = globals().get("ZIP_CLUSTERS")
    if isinstance(_zc_map, dict):
        for _zk, _zv in _zc_map.items():
            if isinstance(_zv, dict):
                _zcode = str(_zv.get("zip") or _zk or "").strip()
                for _idx_z, _litem in enumerate(_zv.get("leads") or []):
                    if isinstance(_litem, dict) and not _litem.get("is_mock") and not _litem.get("mock"):
                        _row = dict(_litem)
                        _row.setdefault("zip", _zcode)
                        _row.setdefault("_src_key", f"zc_{_zcode}_{_idx_z}")
                        _row.setdefault("_source_bucket", "ZIP_CLUSTERS")
                        if _row.get("hazard") and not _row.get("hazard_flags"):
                            _row["hazard_flags"] = [str(_row["hazard"]).strip()]
                        lead_pool.append(_row)

    for _idx_pr, _pr_item in enumerate(r_state.get("prerelease_leads") or []):
        if isinstance(_pr_item, dict):
            _pr_row = dict(_pr_item)
            _pr_row.setdefault("_src_key", f"pr_{_idx_pr}")
            _pr_row.setdefault("_source_bucket", "PRERELEASE_DB_LEADS")
            if "_attach_harvest_d3_routing" in locals() or "_attach_harvest_d3_routing" in globals():
                _fn_route = locals().get("_attach_harvest_d3_routing") or globals().get("_attach_harvest_d3_routing")
                _fn_route(_pr_row)
            if "_is_lead_valid_for_sale" in locals() or "_is_lead_valid_for_sale" in globals():
                _fn_valid = locals().get("_is_lead_valid_for_sale") or globals().get("_is_lead_valid_for_sale")
                if not _fn_valid(_pr_row):
                    continue
            if _pr_row.get("hazard") and not _pr_row.get("hazard_flags"):
                _pr_row["hazard_flags"] = [str(_pr_row["hazard"]).strip()]
            if _pr_row.get("concern_flag") and not _pr_row.get("tree_of_concerns_flags"):
                _pr_row["tree_of_concerns_flags"] = [str(_pr_row["concern_flag"]).strip()]
            lead_pool.append(_pr_row)

    for _idx_imp, _imp_item in enumerate(r_state.get("imported_leads") or []):
        if isinstance(_imp_item, dict):
            _imp_row = dict(_imp_item)
            _imp_row.setdefault("_src_key", f"imp_{_idx_imp}")
            _imp_row.setdefault("_source_bucket", "IMPORTED_REPORT_LEADS")
            if "_attach_harvest_d3_routing" in locals() or "_attach_harvest_d3_routing" in globals():
                _fn_route = locals().get("_attach_harvest_d3_routing") or globals().get("_attach_harvest_d3_routing")
                _fn_route(_imp_row)
            if _imp_row.get("hazard") and not _imp_row.get("hazard_flags"):
                _imp_row["hazard_flags"] = [str(_imp_row["hazard"]).strip()]
            if _imp_row.get("concern_flag") and not _imp_row.get("tree_of_concerns_flags"):
                _imp_row["tree_of_concerns_flags"] = [str(_imp_row["concern_flag"]).strip()]
            lead_pool.append(_imp_row)

    _req_zips = {p.strip() for p in search_q.split(",") if p.strip().isdigit() and len(p.strip()) == 5}
    lead_pool = [
        r for r in lead_pool
        if str(r.get("zip") or r.get("postal_code") or "").strip() not in ("81101", "81123")
        or str(r.get("zip") or r.get("postal_code") or "").strip() in _req_zips
    ]

    # Exclude any mock-flagged lead rows; never inject fake seed leads
    lead_pool = [r for r in lead_pool if not r.get("is_mock") and not r.get("mock")]

    validity_rules = globals().get("VALIDITY_RULES") if isinstance(globals().get("VALIDITY_RULES"), dict) else {}
    require_valid_flag = bool(validity_rules.get("require_valid", True))
    max_age_days = _num(validity_rules.get("max_age_days") or 180)

    cat_ov = r_state.get("category_overrides", {}).get(cat_id, {"added": [], "deleted": []})
    deleted_keys = set(cat_ov.get("deleted") or [])
    added_overrides = list(cat_ov.get("added") or [])

    all_records = []
    for idx_l, rec in enumerate(lead_pool, start=1):
        rec_zip = str(rec.get("zip") or rec.get("postal_code") or "").strip() or "-"
        lead_num = str(rec.get("lead_number") or rec.get("lead_id") or rec.get("id") or f"LEAD-{idx_l:04d}").strip()
        sku = str(rec.get("sku") or rec.get("lead_sku") or f"SKU-{rec_zip}-{idx_l:04d}").strip()

        is_ad_hoc = bool(
            rec.get("is_ad_hoc")
            or "adhoc" in str(rec.get("lead_type") or rec.get("type") or rec.get("_source_bucket") or "").lower()
            or "ad_hoc" in str(rec.get("lead_type") or rec.get("type") or rec.get("_source_bucket") or "").lower()
        )

        raw_hf = rec.get("hazard_flags") or rec.get("hazard_tree_flags") or []
        if isinstance(raw_hf, str):
            raw_hf = [x.strip() for x in raw_hf.split(",") if x.strip()]
        raw_cf = rec.get("tree_of_concerns_flags") or rec.get("concern_flags") or []
        if isinstance(raw_cf, str):
            raw_cf = [x.strip() for x in raw_cf.split(",") if x.strip()]

        sold_to_d2 = str(
            rec.get("sold_to_d2") or rec.get("sold_to_tenant") or rec.get("assigned_d2") or rec.get("buyer_d2") or ""
        ).strip()
        is_sold = bool(
            sold_to_d2
            or rec.get("sold_to_d2_flag")
            or rec.get("sold")
            or str(rec.get("status") or "").strip().lower() in ("sold", "sold_to_d2", "assigned_to_d2")
        )

        age_days = _num(rec.get("age_days") or rec.get("parcel_age_days") or 0)
        has_block = bool(rec.get("blocked") or rec.get("invalid") or rec.get("ghost_structure"))
        validity_ok = (not has_block) and (age_days <= max_age_days if max_age_days > 0 else True)
        if require_valid_flag and rec.get("is_valid") is False:
            validity_ok = False

        reason_parts = []
        if rec.get("ghost_structure"):
            reason_parts.append("Failed Ghost Structure permit check")
        elif rec.get("blocked") or rec.get("invalid") or rec.get("is_valid") is False:
            reason_parts.append(str(rec.get("invalid_reason") or "Flagged by validation rule"))
        elif max_age_days > 0 and age_days > max_age_days:
            reason_parts.append(f"Exceeded max age ({age_days}d > {max_age_days}d)")
        else:
            reason_parts.append(f"Passed all {len(r_state.get('validation_filters', []))} active validation filters ({age_days}d old)")

        species_val = str(rec.get("species") or rec.get("tree_species") or "").strip()
        if not species_val and "-" in sku:
            tail_tok = sku.rsplit("-", 1)[-1]
            if tail_tok.isalpha():
                species_val = tail_tok.title()

        all_records.append({
            "row_key": sku,
            "lead_number": lead_num,
            "sku": sku,
            "zip": rec_zip,
            "address": str(rec.get("address") or rec.get("property_address") or "-"),
            "species": species_val if is_sold else (species_val or "Not designated (unsold)"),
            "is_ad_hoc": is_ad_hoc,
            "hazard_flags": list(raw_hf),
            "concern_flags": list(raw_cf),
            "is_sold": is_sold,
            "sold_to_d2": sold_to_d2 if is_sold else "",
            "validity_verified": validity_ok,
            "audit_note": "; ".join(reason_parts),
            "verified_ts": str(rec.get("verified_at") or rec.get("scan_date") or cur_ym),
        })

    sku_results = []
    zip_inventory_rows = []
    zip_inventory_totals = {"leads_total": 0, "sold_to_d2": 0, "left_to_sell": 0, "hazard_total": 0, "concern_total": 0}
    hazard_rows = []
    concern_rows = []

    if cat_slice == "sku_lookup" and not validation_error:
        if search_q:
            is_range = bool(re.search(r"\bthrough\b", search_q, re.I))
            if is_range:
                start_s, end_s = [p.strip().lower() for p in re.split(r"\bthrough\b", search_q, maxsplit=1, flags=re.I)]
                in_span = False
                for r in all_records:
                    if r["row_key"] in deleted_keys:
                        continue
                    sk_l = r["sku"].lower()
                    if sk_l == start_s or start_s in sk_l:
                        in_span = True
                    if in_span:
                        sku_results.append(r)
                    if in_span and (sk_l == end_s or end_s in sk_l):
                        break
            else:
                wanted = [p.strip().lower() for p in search_q.split(",") if p.strip()]
                for r in all_records:
                    if r["row_key"] in deleted_keys:
                        continue
                    sk_l = r["sku"].lower()
                    ld_l = r["lead_number"].lower()
                    if any(w == sk_l or w == ld_l or w in sk_l for w in wanted):
                        sku_results.append(r)
        else:
            sku_results = [r for r in all_records if r["row_key"] not in deleted_keys]

    elif cat_slice == "sold_zip_inventory" and not validation_error:
        tokens = [p.strip() for p in search_q.split(",") if p.strip()]
        zip_tokens = [t for t in tokens if re.fullmatch(r"\d{5}", t)]
        d2_tokens = [t.lower() for t in tokens if not re.fullmatch(r"\d{5}", t)]

        by_zip = {}
        for r in all_records:
            if r["row_key"] in deleted_keys:
                continue
            z = r["zip"]
            if zip_tokens and z not in zip_tokens:
                continue
            if d2_tokens:
                d2_low = (r["sold_to_d2"] or "").lower()
                if not any(dt in d2_low for dt in d2_tokens):
                    continue
            bucket = by_zip.setdefault(z, {
                "row_key": f"ZIP-{z}",
                "zip": z,
                "leads_total": 0,
                "sold_to_d2": 0,
                "left_to_sell": 0,
                "hazard_total": 0,
                "concern_total": 0,
                "d2_names": set(),
            })
            bucket["leads_total"] += 1
            if r["is_sold"]:
                bucket["sold_to_d2"] += 1
                if r["sold_to_d2"]:
                    bucket["d2_names"].add(r["sold_to_d2"])
            else:
                bucket["left_to_sell"] += 1
            if r["hazard_flags"]:
                bucket["hazard_total"] += 1
            if r["concern_flags"] or r["is_ad_hoc"]:
                bucket["concern_total"] += 1

        for z_req in zip_tokens:
            if z_req not in by_zip and f"ZIP-{z_req}" not in deleted_keys:
                by_zip[z_req] = {
                    "row_key": f"ZIP-{z_req}",
                    "zip": z_req,
                    "leads_total": 0,
                    "sold_to_d2": 0,
                    "left_to_sell": 0,
                    "hazard_total": 0,
                    "concern_total": 0,
                    "d2_names": set(),
                }

        for z_k in sorted(by_zip.keys()):
            b = by_zip[z_k]
            if b["row_key"] in deleted_keys:
                continue
            b["d2_summary"] = ", ".join(sorted(b["d2_names"])) if b["d2_names"] else "None assigned"
            zip_inventory_rows.append(b)
            zip_inventory_totals["leads_total"] += b["leads_total"]
            zip_inventory_totals["sold_to_d2"] += b["sold_to_d2"]
            zip_inventory_totals["left_to_sell"] += b["left_to_sell"]
            zip_inventory_totals["hazard_total"] += b["hazard_total"]
            zip_inventory_totals["concern_total"] += b["concern_total"]

    elif cat_slice == "hazard_trees" and not validation_error:
        zip_tokens = [p.strip() for p in search_q.split(",") if p.strip()]
        for r in all_records:
            if r["row_key"] in deleted_keys:
                continue
            if zip_tokens and r["zip"] not in zip_tokens:
                continue
            if r["hazard_flags"]:
                hazard_rows.append(r)

    elif cat_slice == "trees_of_concern" and not validation_error:
        zip_tokens = [p.strip() for p in search_q.split(",") if p.strip()]
        for r in all_records:
            if r["row_key"] in deleted_keys:
                continue
            if zip_tokens and r["zip"] not in zip_tokens:
                continue
            if r["concern_flags"] or r["is_ad_hoc"]:
                concern_rows.append(r)

    active_validation_filters = r_state.get("validation_filters", [])
    if cat_slice == "lead_validation_filters" and search_q and not validation_error:
        active_validation_filters = [f for f in active_validation_filters if q_lower in f.lower()]

    return render_template(
        "d6_global_reports.html",
        page_title=f"Reports • {active_cat['label']}",
        scoreboard=globals().get("SCOREBOARD") or {},
        categories=categories,
        active_cat=active_cat,
        cat_id=cat_id,
        cat_slice=cat_slice,
        search_q=search_q,
        validation_error=validation_error,
        ai_confirm_prompt=ai_confirm_prompt,
        status_banner=status_banner,
        selected_tenant=selected_tenant,
        monthly_reports=monthly_reports,
        active_month_report=active_month_report,
        selected_month=selected_month,
        tenant_choices=tenant_choices,
        active_d6_tenant=active_sess_tid,
        sku_results=sku_results,
        zip_inventory_rows=zip_inventory_rows,
        zip_inventory_totals=zip_inventory_totals,
        hazard_rows=hazard_rows,
        concern_rows=concern_rows,
        hazard_flags=r_state.get("hazard_flags", []),
        concern_flags=r_state.get("concern_flags", []),
        validation_filters=active_validation_filters,
        added_overrides=added_overrides,
        deleted_count=len(deleted_keys),
    )



@app.route("/d6/publications", methods=["GET", "POST"])
def publications_page():
    if not require_admin():
        return redirect(url_for("login"))

    store = globals().setdefault("PUBLICATION_TEMPLATES", {})
    defaults = {
        "letter": {
            "title": "Letter to Homeowner (from D2)",
            "subtitle": "Saved template with assigned D2 & homeowner variables • Downloadable with live vitals",
            "downloadable": True,
            "body": (
                "Date: {{scan_date}}\n"
                "To: {{homeowner_name}}\n"
                "Property: {{property_address}}\n\n"
                "Hello {{homeowner_name}},\n\n"
                "Our field crew at {{d2_business_name}} ({{d2_credentials}}, {{d2_years_in_business}} years in business) "
                "completed a canopy review at {{property_address}}. Please review the attached Canopy Command Hazard Analysis "
                "regarding {{species_1}} and call us directly at {{d2_phone}} to confirm your appointment on "
                "{{appointment_date}} at {{appointment_time}}."
            ),
        },
        "hazard": {
            "title": "Hazard Analysis (from Canopy Command)",
            "subtitle": "Saved template with assigned Canopy Command & homeowner variables • Downloadable with live vitals",
            "downloadable": True,
            "body": (
                "CANOPY COMMAND — PROPERTY HAZARD ANALYSIS\n"
                "Scan Date: {{scan_date}} | Homeowner: {{homeowner_name}} | Address: {{property_address}}\n"
                "Assigned D2 Specialist: {{d2_business_name}} ({{d2_phone}})\n\n"
                "Primary Canopy Finding: {{species_1}}\n"
                "Secondary Finding: {{species_2}}\n"
                "Structural / Root Note: {{species_3}}\n"
                "Scheduled Site Inspection: {{appointment_date}} at {{appointment_time}}"
            ),
        },
        "sms_missed": {
            "title": "Sorry We Missed You SMS",
            "subtitle": "Saved SMS variable template (No download)",
            "downloadable": False,
            "body": (
                "Hi {{homeowner_name}}, sorry we missed you at {{property_address}} today. "
                "This is {{d2_business_name}} following up on your Canopy Command tree assessment. "
                "Reply or call {{d2_phone}} to pick a convenient time."
            ),
        },
        "sms_confirm": {
            "title": "Confirm Appointment SMS",
            "subtitle": "Saved SMS variable template (No download)",
            "downloadable": False,
            "body": (
                "Hi {{homeowner_name}}, confirming your tree & canopy assessment at {{property_address}} "
                "with {{d2_business_name}} on {{appointment_date}} at {{appointment_time}}. Call {{d2_phone}} with any questions."
            ),
        },
        "sms_reset": {
            "title": "Confirm Appointment Reset SMS",
            "subtitle": "Saved SMS variable template (No download)",
            "downloadable": False,
            "body": (
                "Hi {{homeowner_name}}, your tree & canopy assessment for {{property_address}} with {{d2_business_name}} "
                "has been updated to {{appointment_date}} at {{appointment_time}}. Call {{d2_phone}} if you need another time."
            ),
        },
    }

    for k, meta in defaults.items():
        if k not in store or not isinstance(store[k], dict):
            store[k] = dict(meta)
        else:
            store[k].setdefault("title", meta["title"])
            store[k].setdefault("subtitle", meta["subtitle"])
            store[k].setdefault("downloadable", meta["downloadable"])
            if not store[k].get("body"):
                store[k]["body"] = meta["body"]

    flash_msg = None
    if request.method == "POST":
        pub_id = (request.form.get("pub_id") or "").strip()
        body = request.form.get("body")
        if pub_id in store and body is not None:
            store[pub_id]["body"] = body
            flash_msg = f"Saved {store[pub_id]['title']}."

    raw_tenants = globals().get("TENANTS") if isinstance(globals().get("TENANTS"), dict) else {}
    real_tenants = {
        tid: t for tid, t in raw_tenants.items()
        if isinstance(t, dict) and not t.get("is_mock") and not t.get("mock")
    }
    contractors = [
        {
            "id": tid,
            "name": t.get("short_name") or tid,
            "contact_name": t.get("company_legal_name") or t.get("short_name") or tid,
        }
        for tid, t in real_tenants.items()
    ]
    selected_id = (request.values.get("tenant_id") or (contractors[0]["id"] if contractors else "")).strip()
    selected_tenant = next((c for c in contractors if c["id"] == selected_id), None)

    selected_lead = _build_publication_vitals_context(selected_id)

    ordered_keys = ["letter", "hazard", "sms_missed", "sms_confirm", "sms_reset"]
    publications_list = [
        {
            "id": k,
            "title": store[k]["title"],
            "subtitle": store[k]["subtitle"],
            "downloadable": bool(store[k]["downloadable"]),
            "body": store[k]["body"],
        }
        for k in ordered_keys
    ]

    sb = {
        "pilot_count": sum(1 for t in real_tenants.values() if str(t.get("tier", "Pilot")).lower() == "pilot"),
        "member_count": sum(1 for t in real_tenants.values() if str(t.get("tier", "")).lower() == "member"),
        "leads_run": 0,
        "ad_hocs": 0,
        "appointments_set": 0,
        "callbacks": 0,
        "missed_texts": 0,
        "revenue": 0.0,
    }

    return render_template(
        "publications.html",
        publications_list=publications_list,
        contractors=contractors,
        selected_tenant=selected_tenant,
        selected_lead=selected_lead,
        flash_msg=flash_msg,
        sb=sb,
        scoreboard=sb,
    )


def _build_publication_vitals_context(tenant_id=""):
    raw_tenants = globals().get("TENANTS") if isinstance(globals().get("TENANTS"), dict) else {}
    t = raw_tenants.get(tenant_id) if tenant_id in raw_tenants else next(iter(raw_tenants.values()), {})
    if not isinstance(t, dict):
        t = {}

    scan_date_str = datetime.now().strftime("%Y-%m-%d")
    phones = t.get("phones") or []
    d2_phone = phones[0] if phones else (t.get("phone") or "719-555-0199")
    zips = t.get("zips") or ["81101"]
    zip_clusters = globals().get("ZIP_CLUSTERS") if isinstance(globals().get("ZIP_CLUSTERS"), dict) else {}

    lead_obj = None
    for z in zips:
        leads = zip_clusters.get(z, {}).get("leads", [])
        if leads:
            lead_obj = leads[0]
            break

    # Also check D2 active appointments/route stops for live homeowner vitals
    if not lead_obj:
        d5_appts = ((t.get("d5_state") or {}).get("appointments") or [])
        if d5_appts and isinstance(d5_appts[0], dict):
            a = d5_appts[0]
            lead_obj = {
                "homeowner": a.get("homeowner") or a.get("name") or "Homeowner",
                "address": a.get("address") or t.get("vitals_address") or "",
                "hazard": a.get("hazard") or "Storm-Damaged Canopy Limb Overhang",
            }

    if not lead_obj:
        lead_obj = {
            "homeowner": "Homeowner on File",
            "address": t.get("vitals_address") or "4962 Stoner Rd, Blanca, CO 81123",
            "hazard": "High-Risk Canopy Limb & Crown Decay",
        }

    return {
        "homeowner_name": lead_obj.get("homeowner") or "Homeowner",
        "property_address": lead_obj.get("address") or "",
        "scan_date": scan_date_str,
        "d2_business_name": t.get("company_legal_name") or t.get("short_name") or "D2 Tree Service",
        "d2_years_in_business": str(t.get("years_in_business") or "12+"),
        "d2_credentials": t.get("credentials") or "Licensed & Insured Tree Mitigation",
        "d2_phone": d2_phone,
        "appointment_date": scan_date_str,
        "appointment_time": "10:30 AM",
        "species_1": lead_obj.get("hazard") or "Storm-Damaged Canopy Limb Overhang",
        "species_2": "Corridor Limb Overhang",
        "species_3": "Root / Crown Exposure",
    }


@app.route("/d6/publications/download/<pub_id>")
def publications_download(pub_id):
    if not require_admin():
        return redirect(url_for("login"))

    if pub_id not in ("letter", "hazard"):
        return redirect(url_for("publications_page"))

    store = globals().get("PUBLICATION_TEMPLATES") or {}
    tpl_body = (store.get(pub_id) or {}).get("body") or ""
    tenant_id = (request.args.get("tenant_id") or "").strip()
    ctx = _build_publication_vitals_context(tenant_id)

    rendered = tpl_body
    for k, v in ctx.items():
        rendered = rendered.replace("{{" + k + "}}", str(v))
        rendered = rendered.replace("{{ " + k + " }}", str(v))

    filename = "D2_Letter_to_Homeowner.txt" if pub_id == "letter" else "Canopy_Command_Hazard_Analysis.txt"
    return Response(
        rendered,
        mimetype="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.route("/d6/publications/ai-compose", methods=["POST"])
def publications_ai_compose():
    if not require_admin():
        return jsonify({"error": "unauthorized"}), 401
    data = request.get_json(silent=True) or {}
    tpl_id = (data.get("id") or "letter").strip()
    store = globals().get("PUBLICATION_TEMPLATES") or {}
    body = (store.get(tpl_id) or {}).get("body") or ""
    return jsonify({"ok": True, "body": body})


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

@app.route("/d2/inspector-live", methods=["GET", "POST"])
def d2_inspector_live():
    t = current_tenant() if "current_tenant" in globals() else None
    if not t and "current_tenant" in globals():
        return redirect(url_for("login"))

    appointments = (t.get("appointments") if isinstance(t, dict) else None) or []
    sold_today = (t.get("sold_today") if isinstance(t, dict) else 0) or 0
    callback_count = (t.get("callback_count") if isinstance(t, dict) else 0) or 0

    if request.method == "POST":
        act = request.form.get("action")
        if act == "mark_sold":
            sold_today += 1
            if isinstance(t, dict):
                t["sold_today"] = sold_today
        elif act == "mark_callback":
            callback_count += 1
            if isinstance(t, dict):
                t["callback_count"] = callback_count

    cur_appt = appointments[0] if appointments else None
    rem_count = max(0, len(appointments) - sold_today)
    return render_template(
        "inspector_live.html",
        tenant=t,
        appointments=appointments,
        cur_appt=cur_appt,
        sold_today=sold_today,
        remaining_count=rem_count,
        callback_count=callback_count,
        center_lat=37.4694,
        center_lng=-105.8700,
    )


def _d6_tenant_zips(td):
    if not isinstance(td, dict):
        return []
    raw = (
        td.get("reserved_zips")
        or td.get("d6_zips")
        or td.get("assigned_zips")
        or td.get("service_zips")
        or []
    )
    if isinstance(raw, str):
        return [z.strip() for z in raw.split(",") if z.strip()]
    return [str(z).strip() for z in raw if str(z).strip()]


@app.context_processor
def inject_default_sb():
    return {
        "sb": {
            "pilot_count": 0,
            "member_count": 0,
            "leads_run": 0,
            "ad_hocs": 0,
            "appointments_set": 0,
            "callbacks": 0,
            "missed_texts": 0,
            "revenue": 0,
        }
    }


def _live_calling_callbacks():
    raw_lists = []
    for var_name in ("CALLBACK_LISTS", "ACTIVE_CALLBACK_LISTS", "LIVE_CALLBACKS"):
        val = globals().get(var_name)
        if isinstance(val, list):
            raw_lists.extend(val)
        elif isinstance(val, dict):
            raw_lists.extend(val.values())

    # Also pull any active/queued callback entries from live calling sessions/queues if present
    for q_name in ("LIVE_CALLS", "CALL_QUEUE", "ACTIVE_CALLS", "CALL_LOG"):
        q_val = globals().get(q_name)
        if isinstance(q_val, list):
            for idx, item in enumerate(q_val):
                if isinstance(item, dict) and str(item.get("status", "")).lower() in ("active", "queued", "pending", "callback", "scheduled"):
                    raw_lists.append({
                        "id": item.get("id") or f"CB-LIVE-{idx+1}",
                        "from_broadcast": item.get("campaign") or item.get("broadcast") or "Live Calling",
                        "zip": item.get("zip") or item.get("postal") or "",
                        "primed_at": item.get("callback_at") or item.get("time") or "Live",
                        "status": item.get("status") or "Active",
                        "contacts_primed": item.get("contacts") or item.get("count") or 1,
                    })

    seen = set()
    cleaned = []
    for idx, entry in enumerate(raw_lists):
        if not isinstance(entry, dict):
            continue
        cid = str(entry.get("id") or entry.get("list_id") or f"CB-{idx+1}")
        if cid in seen:
            continue
        seen.add(cid)
        st = str(entry.get("status") or "Active")
        cleaned.append({
            "id": cid,
            "from_broadcast": entry.get("from_broadcast") or entry.get("source") or "Live Calling",
            "zip": entry.get("zip") or entry.get("zips") or "",
            "primed_at": entry.get("primed_at") or entry.get("scheduled_at") or "",
            "status": st,
            "contacts_primed": entry.get("contacts_primed") if entry.get("contacts_primed") is not None else (entry.get("count") or 0),
        })
    return cleaned

@app.route("/d6/broadcaster/ai-compose", methods=["POST"])
def d6_broadcaster_ai_compose():
    payload = request.get_json(silent=True) if request.is_json else request.form
    prompt = (payload.get("prompt") or "").strip()
    zone = (payload.get("zone") or "Dense Canopy Corridor").strip()
    baro = (payload.get("barometric_badge") or "Falling Pressure").strip()
    draft = (
        f"Live Canopy Alert ({zone} — {baro}): Tree/limb hazard window active. "
        f"Press 1 to speak with an available tree contractor immediately. "
        f"{('Note: ' + prompt) if prompt else ''}"
    ).strip()
    if request.is_json:
        return jsonify({"ok": True, "draft": draft})
    return render_template(
        "d6_broadcaster.html",
        ai_draft=draft,
        ai_prompt=prompt,
    )


def _surrounding_zips_for_zip(z_code):
    z = str(z_code or "").strip()
    if not re.fullmatch(r"\d{5}", z):
        return ["28150", "28151", "28152", "28086", "28114"]
    base_num = int(z)
    out = [z]
    for delta in (-2, -1, 1, 2):
        cand = f"{max(0, base_num + delta):05d}"
        if cand not in out:
            out.append(cand)
    return out

def _compute_virtual_zip_seed_count(listed_zip):
    z_list = _surrounding_zips_for_zip(listed_zip)
    primary_z = z_list[0]
    surrounding_z = z_list[1:]
    # Seed deterministically from ZIP digits so live D2 pitch numbers are stable and strictly virtual
    primary_count = 14 + (sum(int(ch) for ch in primary_z) % 12)
    surrounding_breakdown = []
    surrounding_total = 0
    for idx_z, sz in enumerate(surrounding_z):
        cnt = 9 + ((sum(int(ch) for ch in sz) + idx_z * 3) % 11)
        surrounding_breakdown.append({"zip": sz, "virtual_leads": cnt})
        surrounding_total += cnt
    return {
        "listed_zip": primary_z,
        "surrounding_zips": surrounding_z,
        "all_zips": z_list,
        "primary_virtual_leads": primary_count,
        "surrounding_virtual_leads": surrounding_total,
        "total_virtual_leads": primary_count + surrounding_total,
        "breakdown": [{"zip": primary_z, "virtual_leads": primary_count}] + surrounding_breakdown,
    }



@app.route("/d2/help")
def d2_help():
    tenant = _resolve_d2_tenant() if "_resolve_d2_tenant" in globals() else {}
    if not tenant and session.get("tenant_id") and isinstance(globals().get("TENANTS"), dict):
        tenant = TENANTS.get(session.get("tenant_id")) or {}
    td = tenant if isinstance(tenant, dict) else {}
    zips = _d6_tenant_zips(td) if "_d6_tenant_zips" in globals() else (td.get("zips") or [])
    d2_weather = _live_zip_weather(zips, td) if "_live_zip_weather" in globals() else {"summary_line": "Sunny • 64°F • Wind 6 mph"}
    return render_template(
        "d2_help.html",
        tenant=td,
        d2_weather=d2_weather,
        page_title="Help & Field Guide",
        help_key="help",
    )

def _d2_weather_window_context(tenant=None):
    short_name = "Baileys"
    if isinstance(tenant, dict):
        short_name = (tenant.get("short_name") or tenant.get("name") or "Baileys").strip() or "Baileys"
    elif isinstance(tenant, str) and tenant.strip():
        short_name = tenant.strip()
    return {
        "d2_shortname": short_name,
        "crew_light": "red",        # "green" | "yellow" | "red"
        "canvasser_light": "red",   # "green" | "yellow" | "red"
        "baro_trend": "Rising (+6 hPa)",
    }



# ---------------------------------------------------------------------------
# D5 INSPECTOR QUICK-REFERENCE: TERRITORY-AWARE TREE SPECIES & YARD LIFESPAN
# ---------------------------------------------------------------------------

REGIONAL_TREE_SPECIES = {
    "CO": {
        "cottonwood": ("Cottonwood (Plains / Narrowleaf)", "50–80 yrs in yards • Fast-growing, heavy brittle limbs in wind & wet snow"),
        "siberian elm": ("Siberian Elm", "60–100 yrs • Dense canopy, prone to limb drop & surface root spread"),
        "ponderosa pine": ("Ponderosa Pine", "80–150+ yrs • Tall trunk, catches heavy wet spring snow & wind gusts"),
        "blue spruce": ("Colorado Blue Spruce", "75–120 yrs • Dense needles, shallow root plate in irrigated yard soil"),
        "aspen": ("Quaking Aspen", "40–60 yrs in yards • Shallow spreading roots, shorter-lived at lower elevations"),
        "russian olive": ("Russian Olive", "40–50 yrs • Multi-stem growth, brittle wood & dense low overhang"),
        "boxelder": ("Boxelder Maple", "50–75 yrs • Soft wood, prone to storm breakage & hollow limbs"),
        "juniper": ("Rocky Mountain Juniper", "50–100+ yrs • Dense evergreen foliage near rooflines & fences"),
    },
    "NC": {
        "loblolly pine": ("Loblolly Pine", "80–100+ yrs • Tall slender trunk, high wind-snap & top-heavy storm risk"),
        "white oak": ("White Oak", "150–200+ yrs • Heavy hardwood canopy, broad limb spread over roofs"),
        "red oak": ("Southern / Northern Red Oak", "100–150 yrs • Large crown, heavy limb weight in saturated soil"),
        "sweetgum": ("Sweetgum", "75–125 yrs • Surface roots, dense tall canopy, brittle upper limbs in storms"),
        "tulip poplar": ("Tulip Poplar", "80–120 yrs • Very tall straight trunk, fast growth, storm-wind exposure"),
        "red maple": ("Red Maple", "75–100 yrs • Shallow roots, wide shade canopy over structures & lines"),
        "bradford pear": ("Bradford / Callery Pear", "20–30 yrs • Tight V-crotches that split easily in wind & ice"),
        "leyland cypress": ("Leyland Cypress", "30–50 yrs • Shallow root plate, prone to leaning/uprooting in wet wind"),
    },
    "UNIVERSAL": {
        "oak": ("Oak", "100–150+ yrs • Slow-growing, heavy hardwood limbs"),
        "maple": ("Maple", "75–100 yrs • Wide shade canopy, heavy limb weight over structures"),
        "pine": ("Pine", "80–120+ yrs • Tall evergreen crown, wind & snow load catch"),
        "elm": ("Elm", "60–100 yrs • Broad crown, watch for deadwood over roofs & lines"),
        "spruce": ("Spruce", "75–120 yrs • Shallow root plate in wet soil, dense wind catch"),
        "ash": ("Ash", "75–100 yrs • Upright canopy, brittle upper branches as it matures"),
    },
}


def _infer_region_code(appt):
    if not isinstance(appt, dict):
        return "UNIVERSAL"
    st = str(appt.get("state") or "").strip().upper()
    if st in ("CO", "COLORADO"):
        return "CO"
    if st in ("NC", "NORTH CAROLINA"):
        return "NC"
    z_raw = str(appt.get("zip") or appt.get("postal_code") or appt.get("address") or "")
    m = re.search(r'\b(\d{3})\d{2}\b', z_raw)
    if m:
        prefix = int(m.group(1))
        if 800 <= prefix <= 816:
            return "CO"
        if 270 <= prefix <= 289:
            return "NC"
    return "UNIVERSAL"


def get_species_quick_ref(appt):
    """Return (species_label, lifespan_note) filtered by territory (CO, NC, or UNIVERSAL)."""
    if not isinstance(appt, dict):
        return ("Visual Check on Site", "Confirm species on arrival; focus on structure clearance & storm exposure")
    raw_sp = str(appt.get("species") or appt.get("tree_species") or "").strip()
    raw_life = str(appt.get("species_lifespan") or appt.get("lifespan_note") or "").strip()
    if raw_sp and raw_life:
        return (raw_sp, raw_life)

    region = _infer_region_code(appt)
    region_map = REGIONAL_TREE_SPECIES.get(region, {})
    univ_map = REGIONAL_TREE_SPECIES["UNIVERSAL"]
    key = raw_sp.lower()

    for k, (label, note) in region_map.items():
        if k in key:
            return (raw_sp or label, raw_life or note)
    for k, (label, note) in univ_map.items():
        if k in key:
            return (raw_sp or label, raw_life or note)
    if raw_sp:
        return (raw_sp, "Typical residential yard tree; focus on roof/line clearance & storm exposure")
    return ("Visual Check on Site", "Confirm species on arrival; focus on structure clearance & storm exposure")




@app.route("/d6/phone-pay/<tenant_key>", methods=["GET", "POST"])
def d6_phone_pay(tenant_key):
    if not require_admin():
        return redirect(url_for("login"))

    t_map = TENANTS if isinstance(globals().get("TENANTS"), dict) else {}
    tenant = None
    for k, v in t_map.items():
        if str(k).startswith("__") and str(k).endswith("__"):
            continue
        if not isinstance(v, dict):
            continue
        if tenant_key.lower() in (
            str(k).lower(),
            str(v.get("tenant_id") or "").lower(),
            str(v.get("username") or "").lower(),
        ):
            tenant = v
            break

    if not tenant:
        if "flash" in globals():
            flash("Tenant not found for phone payment link.")
        return redirect(url_for("d6_switchboard"))

    company = tenant.get("company_name") or tenant.get("short_name") or tenant_key
    is_founding = bool(tenant.get("is_founding_partner")) or str(tenant.get("tier") or "").lower() == "pre-release partner"
    default_amt = "0.00" if is_founding else "99.00"
    amount_str = (request.form.get("amount_usd") or request.args.get("amount") or default_amt).strip()
    description = (request.form.get("description") or f"Canopy Command Phone Collection — {company}").strip()

    checkout_url = None
    error_msg = None

    try:
        amount_val = float(amount_str)
        if amount_val < 0:
            raise ValueError("Negative amount")
    except Exception:
        amount_val = None
        error_msg = "Enter a valid dollar amount (e.g., 99.00 or 250.00)."

    if amount_val is not None and amount_val > 0 and (request.method == "POST" or request.args.get("create") == "1"):
        secret_key = ((_os.environ.get("STRIPE_SECRET_KEY") if "_os" in globals() else os.environ.get("STRIPE_SECRET_KEY")) or "").strip()
        if not secret_key:
            error_msg = "STRIPE_SECRET_KEY is not configured in the environment."
        else:
            try:
                import stripe
                stripe.api_key = secret_key
                cents = int(round(amount_val * 100))
                base_url = request.host_url.rstrip("/")
                session = stripe.checkout.Session.create(
                    managed_payments={"enabled": False},
                    mode="payment",
                    line_items=[{
                        "price_data": {
                            "currency": "usd",
                            "product_data": {
                                "name": description[:120],
                                "metadata": {
                                    "tenant_id": str(tenant.get("tenant_id") or tenant_key),
                                    "username": str(tenant.get("username") or tenant_key),
                                },
                            },
                            "unit_amount": cents,
                        },
                        "quantity": 1,
                    }],
                    success_url=f"{base_url}/d6/switchboard?q={tenant.get('username') or tenant_key}&paid=1",
                    cancel_url=f"{base_url}/d6/switchboard?q={tenant.get('username') or tenant_key}&paid=0",
                )
                checkout_url = getattr(session, "url", None) or (session.get("url") if isinstance(session, dict) else None)
            except Exception as exc:
                error_msg = f"Stripe error: {exc}"

    safe_company = company.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    safe_desc = description.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")
    safe_amt = f"{amount_val:.2f}" if amount_val is not None else amount_str
    partner_badge = "Founding Pre-Release Partner ($0 Due)" if is_founding else (tenant.get("tier") or "Tenant")

    link_html = ""
    if checkout_url:
        link_html = (
            f'<div style="margin-top:16px;padding:14px;border-radius:8px;background:#052e16;border:1px solid #22c55e;">'
            f'<div style="font-weight:700;color:#bbf7d0;margin-bottom:6px;">Stripe Checkout Link Ready</div>'
            f'<div style="word-break:break-all;font-size:0.9rem;color:#f8fafc;margin-bottom:10px;">{checkout_url}</div>'
            f'<a href="{checkout_url}" target="_blank" rel="noopener" style="display:inline-block;background:#16a34a;color:#fff;padding:8px 14px;border-radius:6px;text-decoration:none;font-weight:700;">Open Stripe Checkout</a>'
            f'</div>'
        )
    elif error_msg:
        link_html = (
            f'<div style="margin-top:16px;padding:12px;border-radius:8px;background:#450a0a;border:1px solid #ef4444;color:#fecaca;">{error_msg}</div>'
        )

    return f"""<!doctype html>
<html>
<head><meta charset="utf-8"><title>Phone Pay Link — {safe_company}</title></head>
<body style="background:#0b1120;color:#f8fafc;font-family:system-ui,sans-serif;padding:24px;">
  <div style="max-width:620px;margin:0 auto;background:#131c2e;border:1px solid #2b3a55;border-radius:12px;padding:22px;">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
      <h1 style="margin:0;font-size:1.3rem;">Phone Payment Link</h1>
      <a href="/d6/switchboard?q={tenant.get('username') or tenant_key}" style="color:#38bdf8;text-decoration:none;font-weight:700;">Back to Switchboard</a>
    </div>
    <div style="color:#cbd5e1;margin-bottom:16px;">
      <strong>{safe_company}</strong> ({tenant.get('tenant_id') or tenant_key}) &bull; {partner_badge}
    </div>
    <form method="POST" style="display:flex;flex-direction:column;gap:12px;">
      <label style="font-size:0.88rem;color:#cbd5e1;">Amount (USD)
        <input type="text" name="amount_usd" value="{safe_amt}" style="display:block;width:100%;margin-top:4px;padding:9px 11px;border-radius:8px;border:1px solid #334155;background:#0f172a;color:#f8fafc;">
      </label>
      <label style="font-size:0.88rem;color:#cbd5e1;">Line Item Description
        <input type="text" name="description" value="{safe_desc}" style="display:block;width:100%;margin-top:4px;padding:9px 11px;border-radius:8px;border:1px solid #334155;background:#0f172a;color:#f8fafc;">
      </label>
      <button type="submit" style="background:#0284c7;color:#fff;border:none;border-radius:8px;padding:10px 16px;font-weight:700;cursor:pointer;">Generate Stripe Checkout Link</button>
    </form>
    {link_html}
  </div>
</body>
</html>"""

# --- CANOPY_STRIPE_PILOT_ROUTES ---
@app.route("/api/d6/pilot-calc", methods=["GET"])
def api_d6_pilot_calc():
    zips_str = request.args.get("zips", "")
    monthly_vol = calculate_zip_monthly_capacity(zips_str)
    trial_cap = calculate_pilot_trial_cap(zips_str, 0.20)
    return jsonify({
        "ok": True,
        "monthly_zip_volume": monthly_vol,
        "trial_lead_cap": trial_cap,
        "trial_days": 30,
        "due_today": 0
    })

@app.route("/api/d6/create-pilot-checkout", methods=["POST"])
def api_d6_create_pilot_checkout():
    payload = request.get_json(silent=True) or request.form.to_dict() or {}
    tenant_id = (payload.get("tenant_id") or "").strip()
    company = (payload.get("company_name") or tenant_id or "Canopy Pilot Partner").strip()
    price_id = (_os.environ.get("STRIPE_PILOT_PRICE_ID") or "").strip()
    secret_key = (_os.environ.get("STRIPE_SECRET_KEY") or "").strip()
    base_url = request.host_url.rstrip("/")

    if not secret_key:
        return jsonify({
            "ok": False,
            "needs_keys": True,
            "message": "STRIPE_SECRET_KEY is not set in Render Environment yet. Add your Stripe keys in Render to generate live 30-day trial links."
        }), 200

    try:
        import stripe
        stripe.api_key = secret_key
        session_kwargs = {
            "mode": "subscription",
            "payment_method_collection": "always",
            "subscription_data": {
                "trial_period_days": 30,
                "metadata": {"tenant_id": tenant_id, "tier": "Pilot", "trial_cap_pct": "20"}
            },
            "success_url": f"{base_url}/d6/tenants?checkout=success&tenant={tenant_id}",
            "cancel_url": f"{base_url}/d6/tenants?checkout=cancelled&tenant={tenant_id}",
        }
        if price_id:
            session_kwargs["line_items"] = [{"price": price_id, "quantity": 1}]
        else:
            session_kwargs["line_items"] = [{
                "price_data": {
                    "currency": "usd",
                    "product_data": {"name": f"Canopy Command Territory Membership — {company}"},
                    "unit_amount": 29900,
                    "recurring": {"interval": "month"}
                },
                "quantity": 1
            }]
        session_kwargs.setdefault("managed_payments", {"enabled": False})
        checkout = stripe.checkout.Session.create(**session_kwargs)
        return jsonify({"ok": True, "url": checkout.url})
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400
# --- END_CANOPY_STRIPE_PILOT_ROUTES ---



@app.route("/d2/agreement", methods=["GET", "POST"])
def d2_agreement():
    import datetime as _dt
    t = current_tenant() if "current_tenant" in globals() else {}
    if not isinstance(t, dict):
        t = {}
    if "_ensure_billing_and_voip_prerelease" in globals():
        _ensure_billing_and_voip_prerelease(t)
    ag = t.get("user_agreement") if isinstance(t.get("user_agreement"), dict) else {}
    msg = ""
    if request.method == "POST":
        raw_signer = (request.form.get("signer_name") or "").strip()
        signer = format_phone_number(raw_signer) or raw_signer
        accepted = bool(request.form.get("accept_terms"))
        if accepted and signer:
            ag = {
                "accepted": True,
                "signer_name": signer,
                "accepted_at": _dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
            t["user_agreement"] = ag
            msg = "First-Time User Agreement saved."
    return render_template("d2_agreement.html", tenant=t, agreement=ag, agreement_flash=msg)



@app.route("/d6/virtual-leads", methods=["GET", "POST"])
def d6_virtual_leads():
    if session.get("role") not in ("d6", "admin"):
        return redirect(url_for("login"))
    johnny_zips = {"28150", "28151", "28152"}
    other_zips = []
    tenants_obj = globals().get("TENANTS")
    if isinstance(tenants_obj, dict):
        for tid, tdata in tenants_obj.items():
            if not isinstance(tdata, dict):
                continue
            name_l = str(tdata.get("name") or tdata.get("company") or tid or "").lower()
            if "baileys" in name_l or "johnny" in name_l:
                continue
            for z in (tdata.get("zips") or []):
                zs = str(z).strip()
                if zs and zs not in johnny_zips and zs not in other_zips:
                    other_zips.append(zs)
    zips = other_zips
    haz, con = _d2_inventory_counts_for_zips(zips, include_unverified=True)
    verified_haz, verified_con = _d2_inventory_counts_for_zips(zips, include_unverified=False)
    return render_template(
        "d6_virtual_leads.html",
        zips=zips,
        hazard_rows=haz,
        concern_rows=con,
        verified_hazard_count=len(verified_haz),
        verified_concern_count=len(verified_con),
    )


# --- Canopy Command D2 Pricing ($35 base + $5/additional or reserved ZIP) & Autodialer Order ---
def get_virtual_possible_zips_summary(surrounding_zips=None, candidates_path="data/shelby_surrounding_candidates.json", min_zip_leads=25):
    import json, os
    min_req = max(25, int(min_zip_leads or 25))
    counts = {}
    if os.path.exists(candidates_path):
        try:
            rows = json.load(open(candidates_path, encoding="utf-8"))
            if isinstance(rows, dict):
                rows = rows.get("leads") or rows.get("imported_leads") or []
            allowed = {str(z).strip() for z in (surrounding_zips or []) if str(z).strip()}
            seen_addrs = set()
            for r in rows:
                if not isinstance(r, dict):
                    continue
                if r.get("sell_ready") is False:
                    continue
                z = str(r.get("zip") or r.get("postal_code") or "").strip()
                addr = str(r.get("address") or r.get("property_address") or "").strip().lower()
                owner = str(r.get("homeowner") or r.get("owner") or "").strip()
                scan = str(r.get("scan_date") or "").strip()
                if not (z and addr and owner and scan):
                    continue
                if allowed and z not in allowed:
                    continue
                dedup_key = (z, addr)
                if dedup_key in seen_addrs:
                    continue
                seen_addrs.add(dedup_key)
                counts[z] = counts.get(z, 0) + 1
        except Exception:
            pass
    strong_zips = [z for z, cnt in sorted(counts.items()) if cnt >= min_req]
    total_virtual = sum(counts[z] for z in strong_zips)
    return {
        "surrounding_zips": strong_zips,
        "adjoining_zips": strong_zips,
        "surrounding_virtual_leads": int(total_virtual),
        "virtual_lead_count": int(total_virtual),
        "zip_counts": {z: int(counts[z]) for z in strong_zips},
    }

def compute_d2_pricing(active_zip_count: int, reserved_zip_count: int = 0) -> int:
    active = max(0, int(active_zip_count or 0))
    reserved = max(0, int(reserved_zip_count or 0))
    if active == 0:
        return 5 * reserved
    return 35 + 5 * max(0, active - 1) + 5 * reserved

def build_dialing_queue(leads: list, primary_zips: list, surrounding_zips: list | None = None) -> list:
    primary_order = {str(z).strip(): idx for idx, z in enumerate(primary_zips or []) if str(z).strip()}
    surr_order = {str(z).strip(): idx for idx, z in enumerate(surrounding_zips or []) if str(z).strip()}
    def _rank(item: dict):
        z = str(item.get("zip") or item.get("postal_code") or "").strip()
        if z in primary_order:
            return (0, primary_order[z], str(item.get("id") or ""))
        if z in surr_order:
            return (1, surr_order[z], str(item.get("id") or ""))
        return (2, 999, str(item.get("id") or ""))
    ordered = sorted(list(leads or []), key=_rank)
    return [
        {
            "id": r.get("id"),
            "lead_number": r.get("lead_number") or r.get("id"),
            "zip": r.get("zip") or r.get("postal_code"),
            "address": r.get("address") or r.get("property_address"),
            "homeowner": r.get("homeowner") or "",
            "status": r.get("status") or "available",
            "dialing_only": True,
        }
        for r in ordered
    ]



@app.route("/d2/reserved-virtual-leads", methods=["GET"])
@app.route("/d2/virtual-adjoining", methods=["GET"])
@app.route("/d2/tied-zips", methods=["GET"])
def d2_reserved_virtual_leads():
    if "role" in session and session.get("role") not in ("d2", "d5", "admin"):
        return redirect(url_for("login"))
    t = globals().get("_active_d2_tenant")() if "_active_d2_tenant" in globals() else {}
    t_dict = t if isinstance(t, dict) else {}
    s_zips = list(t_dict.get("surrounding_zips") or ["28073", "28086", "28090"])
    reserved_zips = list(
        t_dict.get("reserved_zips")
        or t_dict.get("tied_zips")
        or s_zips
    )
    summary = get_virtual_possible_zips_summary(s_zips, min_zip_leads=25)
    summary["reserved_zips"] = [str(z).strip() for z in reserved_zips if str(z).strip()]
    summary["tied_zips"] = list(summary.get("surrounding_zips") or [])
    return render_template(
        "d2_reserved_virtual_leads.html",
        tenant=t_dict,
        active_nav="reserved_virtual_leads",
        virtual_summary=summary,
        reserved_zips=summary["reserved_zips"],
        tied_zips=summary["tied_zips"],
        virtual_leads=summary.get("leads") or [],
    )



@app.route("/d6/visual-inspection", methods=["GET"])
def d6_visual_inspection():
    if "role" in session and session.get("role") not in ("d6", "admin"):
        return redirect(url_for("login"))
    import json, os
    leads = []
    if os.path.exists("data/report_state.json"):
        try:
            st = json.load(open("data/report_state.json", encoding="utf-8"))
            leads = st.get("imported_leads") or []
        except Exception:
            leads = []
    return render_template(
        "d6_visual_inspection.html",
        active_nav="visual_inspection",
        leads=leads[:200],
        total_leads=len(leads),
    )

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
