import re
import io
import math
from datetime import datetime, timedelta
from urllib.parse import quote
from flask import Flask, jsonify, redirect, render_template, request, send_file, session, url_for, Response
import secrets
import os
import json


# --- CANOPY_PILOT_DEMO_PARTNER_BLOCK ---
import os as _os
import json as _json
import requests as _requests
from pathlib import Path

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

DEFAULT_PILOT_TRIAL_LEADS = 20

def calculate_pilot_trial_cap(zips_raw, flat_leads=DEFAULT_PILOT_TRIAL_LEADS):
    if not zips_raw:
        return 0
    return int(flat_leads)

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
        "vitals_address": "1138 Bridges Street, Shelby, NC 28152",
        "city": "Shelby",
        "state": "NC",
        "service_area": "Shelby, NC (28152)",
        "zips": ["28152", "28150", "28086", "28090", "28073"],
        "assigned_zips": ["28152", "28150", "28086", "28090", "28073"],
        "reserved_zips": ["28152", "28150", "28086", "28090", "28073"],
        "adjoining_zips": ["28150", "28086", "28090", "28073"],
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
    baileys.setdefault("short_name", "Bailey's")
    baileys.setdefault("company_name", "Bailey's Complete Tree Service")
    baileys.setdefault("company_legal_name", "Bailey's Complete Tree Service")
    baileys.setdefault("vitals_address", "1138 Bridges Street, Shelby, NC 28152")
    baileys.setdefault("zips", ["28152", "28150", "28086", "28090", "28073"])
    baileys.setdefault("adjoining_zips", ["28150", "28086", "28090", "28073"])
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

    for _tk, _tv in list(tenants_dict.items()):
        _enforce_cleared_zips(_tv)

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
    "cluster_lock_monthly_usd": 99.0,
    "included_adjoining_zips": 6,
    "reserved_extra_zip_monthly_usd": 25.0,
    "founding_partner_base_monthly_usd": 0.0,
    "sms_unit_cod_usd": 1.0,
    "sms_queue_batch_trigger_usd": 25.0,
    "leads_adhoc_queue_batch_trigger_usd": 35.0,
    "lead_rate_usd": 8.0,
    "concern_on_street_rate_usd": 8.0,
    "duo_surcharge_usd": 0.0,
    "adhoc_flat_usd": 8.0,
    "adhoc_blank_usd": 0.0,
    "adhoc_min_usd": 8.0,
    "adhoc_max_usd": 8.0,
    "adhoc_already_paid_usd": 0.0,
    "cod_stripe_lead_threshold": 10,
    "cod_stripe_required_over_threshold": True,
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


def _evaluate_d2_cod_billing(lead_count: int, tenant_obj: dict) -> dict:
    rules = AGREED_BILLING_RULES
    state = _ensure_billing_and_voip_prerelease(tenant_obj)["billing_state"]
    free_allowance = int(rules.get("trial_free_leads", 20))
    trial_used = max(0, int(state.get("trial_leads_used", 0)))
    trial_remaining = max(0, free_allowance - trial_used)

    requested = max(0, int(lead_count or 0))
    free_applied = min(requested, trial_remaining)
    billable_leads = requested - free_applied

    is_founding = bool(state.get("is_founding_partner", False))
    raw_total_usd = round(billable_leads * float(rules["lead_rate_usd"]), 2)
    total_usd = 0.0 if is_founding else raw_total_usd
    requires_stripe = False if is_founding else (billable_leads > int(rules["cod_stripe_lead_threshold"]))
    return {
        "lead_count": requested,
        "trial_leads_used": trial_used,
        "trial_free_remaining": trial_remaining,
        "free_leads_applied": free_applied,
        "billable_leads": billable_leads,
        "record_total_usd": raw_total_usd,
        "total_usd": total_usd,
        "payment_channel": "none" if is_founding else ("stripe" if requires_stripe else "cod_queue"),
        "requires_stripe": requires_stripe,
        "card_on_file_required": not is_founding,
        "live_billing_active": bool(state.get("live_billing_active", False)),
    }

def _build_d2_final_settlement(tenant_obj: dict) -> dict:
    """Read-only final payoff preview if a D2 cancels right now."""
    rules = AGREED_BILLING_RULES
    state = _ensure_billing_and_voip_prerelease(tenant_obj)["billing_state"]
    queues = state.get("queues") or {}

    zip_owed_usd = round(max(0.0, float(queues.get("zip_territory_usd") or 0.0)), 2)

    free_allowance = int(rules.get("trial_free_leads", 20))
    total_leads_delivered = max(0, int(state.get("trial_leads_used", 0)))
    billable_leads_count = max(0, total_leads_delivered - free_allowance)
    queued_leads_usd = round(max(0.0, float(queues.get("leads_adhoc_usd") or 0.0)), 2)
    leads_owed_usd = queued_leads_usd if queued_leads_usd > 0 else round(
        billable_leads_count * float(rules["lead_rate_usd"]), 2
    )

    copy_sms_count = max(0, int(state.get("copy_sms_count", 0)))
    queued_sms_usd = round(max(0.0, float(queues.get("texts_cod_usd") or 0.0)), 2)
    copy_sms_owed_usd = queued_sms_usd if queued_sms_usd > 0 else round(
        copy_sms_count * float(rules.get("copy_sms_rate_usd", 1.0)), 2
    )

    is_founding = bool(state.get("is_founding_partner", False))
    record_payoff_usd = round(zip_owed_usd + leads_owed_usd + copy_sms_owed_usd, 2)
    total_payoff_usd = 0.0 if is_founding else record_payoff_usd

    return {
        "zip_owed_usd": 0.0 if is_founding else zip_owed_usd,
        "record_zip_owed_usd": zip_owed_usd,
        "trial_leads_used": total_leads_delivered,
        "billable_leads_count": billable_leads_count,
        "leads_owed_usd": 0.0 if is_founding else leads_owed_usd,
        "record_leads_owed_usd": leads_owed_usd,
        "copy_sms_count": copy_sms_count,
        "copy_sms_owed_usd": 0.0 if is_founding else copy_sms_owed_usd,
        "record_copy_sms_owed_usd": copy_sms_owed_usd,
        "record_payoff_usd": record_payoff_usd,
        "total_payoff_usd": total_payoff_usd,
        "payment_channel": "none" if is_founding else ("stripe" if total_payoff_usd > 0 else "none"),
        "card_on_file_required": not is_founding,
        "release_zips_on_cancel": True,
        "live_billing_active": bool(state.get("live_billing_active", False)),
    }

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

def resolve_d2_display_name(tenant=None):
    t = tenant or {}
    return (
        t.get("short_name")
        or t.get("d2_short_name")
        or t.get("business_name")
        or t.get("d2_business_name")
        or t.get("name")
        or "Authorized D2 Partner"
    ).strip()


def build_complete_d2_vitals(tenant=None, lead=None, extra=None, *, full_business_name=False):
    t = tenant or {}
    l = lead or {}
    ex = extra or {}

    short_name = (t.get("short_name") or t.get("d2_short_name") or "").strip()
    business_name = (
        t.get("business_name")
        or t.get("d2_business_name")
        or t.get("name")
        or short_name
        or "Authorized D2 Partner"
    ).strip()
    display_name = business_name if full_business_name else resolve_d2_display_name(t)

    ad_phone = (
        t.get("ad_phone")
        or t.get("d2_ad_phone")
        or t.get("tracking_phone")
        or ""
    ).strip()
    listed_phone = (t.get("phone") or t.get("d2_phone") or "").strip()
    public_phone = ad_phone or listed_phone
    cell_phone = (
        t.get("cell_phone")
        or t.get("d2_cell_phone")
        or t.get("mobile_phone")
        or ""
    ).strip()

    vitals = {
        "d2_display_name": display_name,
        "d2_short_name": short_name,
        "d2_business_name": business_name,
        "d2_ad_phone": ad_phone,
        "d2_phone": public_phone,
        "d2_cell_phone": cell_phone,
        "d2_address": (
            t.get("address")
            or t.get("d2_address")
            or t.get("business_address")
            or ""
        ).strip(),
        "d2_email": (t.get("email") or t.get("d2_email") or "").strip(),
        "d2_license": (
            t.get("license")
            or t.get("credentials")
            or t.get("d2_credentials")
            or ""
        ).strip(),
        "d2_years_in_business": str(
            t.get("years_in_business") or t.get("d2_years_in_business") or ""
        ).strip(),
        "d2_service_area": (t.get("service_area") or t.get("zip_codes") or "").strip(),
        "homeowner_name": (l.get("homeowner_name") or l.get("name") or "").strip(),
        "property_address": (l.get("property_address") or l.get("address") or "").strip(),
        "scan_date": (l.get("scan_date") or "").strip(),
        "appointment_date": (l.get("appointment_date") or "").strip(),
        "appointment_time": (l.get("appointment_time") or "").strip(),
        "hazard_summary": (l.get("hazard_summary") or "").strip(),
    }
    for k, v in ex.items():
        if v is not None and str(v).strip() != "":
            vitals[k] = str(v).strip()
    return vitals



PUBLICATION_TEMPLATES = {
    "sms": {
        "id": "sms",
        "active": True,
        "title": "1. SMS Text Outreach (3 Triggers)",
        "triggers": {
            "confirmed": (
                "Hi {{ homeowner_name }}, this confirms your canopy inspection appointment with "
                "{{ d2_display_name }} for {{ appointment_date }} at {{ appointment_time }}. "
                "Call {{ d2_phone }} if anything changes."
            ),
            "missed": (
                "Hi {{ homeowner_name }}, sorry we missed you today for your scheduled visit with "
                "{{ d2_display_name }}. Call {{ d2_phone }} to reschedule."
            ),
            "reset": (
                "Hi {{ homeowner_name }}, your appointment with {{ d2_display_name }} has been "
                "rescheduled for {{ appointment_date }} at {{ appointment_time }}. "
                "Call {{ d2_phone }} with any questions."
            ),
        },
        "body": (
            "[1. Confirmed - D3] Hi {{ homeowner_name }}, this confirms your canopy inspection appointment "
            "with {{ d2_display_name }} for {{ appointment_date }} at {{ appointment_time }}. "
            "Call {{ d2_phone }} if anything changes.\n"
            "[2. Missed - D3/D5] Hi {{ homeowner_name }}, sorry we missed you today for your scheduled "
            "visit with {{ d2_display_name }}. Call {{ d2_phone }} to reschedule.\n"
            "[3. Reset - D3/D5] Hi {{ homeowner_name }}, your appointment with {{ d2_display_name }} "
            "has been rescheduled for {{ appointment_date }} at {{ appointment_time }}. "
            "Call {{ d2_phone }} with any questions."
        ),
    },
    "hazard": {
        "id": "hazard",
        "active": True,
        "title": "2. Canopy Control Hazard Flag Printout",
        "body": (
            "CANOPY CONTROL - HAZARD FLAG NOTICE (TO: {{ d2_display_name }} | CC: {{ homeowner_name }})\n"
            "Property: {{ property_address }}\n"
            "Scan Date: {{ scan_date }}\n"
            "Ref: {{ prior_notice_ref }} | Flags: {{ flag_codes }} | Severity: {{ severity_tier }}\n"
            "Zone: {{ location_zone }} | Species: {{ species }}\n\n"
            "FIELD FLAGS (OPERATOR SHORTHAND)\n"
            "{{ flag_codes }} ({{ location_zone }}, {{ species }}) - D2 verification required; "
            "homeowner copy provided for awareness.\n\n"
            "{% if has_concerns %}\n"
            "ADDITIONAL CANOPY CONCERNS\n"
            "{{ concern_summary }} (Refs: {{ concern_codes }})\n"
            "Logged alongside hazard screening at {{ property_address }}; merged onto one sheet.\n\n"
            "{% endif %}"
            "WHAT THIS MEANS (PLAIN ENGLISH)\n"
            "Our automated Canopy Control screening flagged canopy conditions at {{ property_address }} "
            "that warrant a ground check. Flag codes are structured for technician triage - only "
            "{{ d2_display_name }} can interpret full remediation specs and confirm on-site risk.\n\n"
            "INSURANCE & RISK NOTE\n"
            "Addressing verified canopy hazards may support risk reduction and potential insurance "
            "review, depending on your carrier and policy terms (no guaranteed discount).\n\n"
            "NEXT STEP\n"
            "Contact {{ d2_display_name }} at {{ d2_phone }} to schedule a ground evaluation."
        ),
    },
    "letter": {
        "id": "letter",
        "active": True,
        "title": "3. D2-to-Homeowner Introductory Letter",
        "body": (
            "Subject: Hazard Tree Alert\n\n"
            "{{ d2_business_name }}\n"
            "{{ d2_address }}\n"
            "{{ d2_phone }}\n\n"
            "Date: {{ scan_date }}\n\n"
            "Dear {{ homeowner_name }},\n\n"
            "We received notice regarding tree conditions referenced in your prior notice "
            "({{ prior_notice_ref }} - {{ flag_codes }}), where the specific location, species, "
            "and hazard or concern details were recorded ahead of the storms that regularly hit this "
            "area. With {{ years_in_business }} years in business and insured operations, "
            "{{ d2_business_name }} is reaching out to help you review what was logged and offer a "
            "free, no-obligation ground-level inspection at no charge so you can see the situation "
            "firsthand with a clear written scope before any work is ever considered.\n\n"
            "If you would like to go over the notice or set up a time for us to take a look, please "
            "call {{ d2_business_name }} directly at {{ d2_phone }}.\n\n"
            "Sincerely,\n"
            "{{ d2_business_name }}"
        ),
    },
    "trees_of_concern": {
        "id": "trees_of_concern",
        "active": False,
        "retired": True,
        "title": "Property Canopy & Risk Brief (Retired)",
        "body": "",
    },
}


# ---------------------------------------------------------------------------
# HELPER FUNCTIONS: CLUSTERING, TELEMETRY, SCOREBOARD & FILTERS
# ---------------------------------------------------------------------------
def dispatch_d2_copy_sms(
    tenant: dict,
    lead_id: str,
    body: str,
    *,
    event: str = "lead_copy",
    rate_usd: float = 1.0,
    send_fn=None,
) -> dict:
    """Admin-gated, idempotent $1.00 copy-SMS dispatch to D2."""
    voip = tenant.get("voip_sms") or {}
    if not bool(voip.get("copy_sms_enabled", False)):
        return {"status": "skipped", "reason": "copy_sms_disabled", "billed_usd": 0.0}

    phone = (voip.get("dispatch_phone") or "").strip()
    if not phone:
        return {"status": "skipped", "reason": "missing_dispatch_phone", "billed_usd": 0.0}

    charge = round(float(rate_usd), 2)
    tenant_id = str(tenant.get("id") or tenant.get("short_name") or "default")
    idem_key = f"{tenant_id}:{lead_id}:{event}"

    ledger = tenant.setdefault("copy_sms_ledger", {})
    if idem_key in ledger:
        return {"status": "duplicate", "idempotency_key": idem_key, "billed_usd": 0.0}

    if send_fn is not None:
        result = send_fn(phone, body)
        if result is False or (isinstance(result, dict) and result.get("ok") is False):
            return {"status": "failed", "idempotency_key": idem_key, "billed_usd": 0.0}

    ledger[idem_key] = {"lead_id": lead_id, "event": event, "billed_usd": charge}
    tenant["copy_sms_count"] = int(tenant.get("copy_sms_count", 0)) + 1

    queues = tenant.setdefault("queues", {})
    queues["texts_cod_usd"] = round(float(queues.get("texts_cod_usd") or 0.0) + charge, 2)

    return {"status": "sent", "idempotency_key": idem_key, "billed_usd": charge}



def public_publication_title(pub_key: str, pub: dict | None = None) -> str:
    """Return homeowner/D2-safe title without exposing internal 'Trees of Concern'."""
    pub = pub or {}
    safe = (pub.get("customer_title") or pub.get("public_title") or "").strip()
    if safe:
        return safe
    if pub_key == "trees_of_concern":
        return "Property Canopy & Risk Brief"
    title = (pub.get("title") or pub_key or "Publication").strip()
    return "Property Canopy & Risk Brief" if "trees of concern" in title.lower() else title

def haversine_miles(lat1, lon1, lat2, lon2):
    r = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def precluster_zip_leads(zip_code, limit=None):
    zdata = ZIP_CLUSTERS.get(zip_code) or next(iter(ZIP_CLUSTERS.values()))
    sellable_leads = filter_sellable_leads(zdata.get("leads") or [], enforce_dns_buffer=False)
    pool = [dict(item) for item in sellable_leads if item.get("status") != "completed_today"]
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
            "city": f"Territory {target_zip}",
            "cluster_name": f"Verified Cluster {target_zip}",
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
        addr = parts[0] if len(parts) >= 1 else ""
        owner = parts[1] if len(parts) >= 2 else ""
        phone = parts[2] if len(parts) >= 3 else ""
        hazard = parts[3] if len(parts) >= 4 else ""
        corridor = parts[4] if len(parts) >= 5 and parts[4] else f"Verified Corridor {target_zip}"
        if not addr or not owner or not hazard:
            continue
        idx = len(zdata["leads"]) + 1
        candidate = {
            "id": f"L-{target_zip}-APP-{idx:02d}",
            "corridor": corridor,
            "lat": 37.4700 + (idx * 0.002),
            "lon": -105.8650 - (idx * 0.002),
            "address": addr,
            "zip": target_zip,
            "homeowner": owner,
            "owner_occupied": True,
            "has_structure": True,
            "land_use": "SFR",
            "phone": phone,
            "hazard": hazard,
            "hazard_severity": "High",
            "rollover_days": 1,
            "status": "available",
        }
        if not _is_verified_sellable_lead(candidate, enforce_dns_buffer=False):
            continue
        zdata["leads"] = filter_sellable_leads(list(zdata.get("leads") or []) + [candidate], enforce_dns_buffer=False)
        added += 1

    return added


def prime_callback_list_from_broadcast(broadcast_entry):
    z = broadcast_entry["target_zip"]
    zdata = ZIP_CLUSTERS.get(z) or next(iter(ZIP_CLUSTERS.values()))
    sellable_cb = filter_sellable_leads(zdata.get("leads") or [], enforce_dns_buffer=False)
    items = []
    for lead in sellable_cb[:5]:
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
        return redirect(url_for("d6_tenants"))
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
            return redirect(url_for("d6_tenants"))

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
                "current": "temperature_2m,precipitation,rain,snowfall,wind_speed_10m,wind_gusts_10m,weather_code,pressure_msl",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "hourly": "temperature_2m,precipitation_probability,wind_speed_10m,weather_code,pressure_msl",
                "temperature_unit": "fahrenheit",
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
        "barometer_trend": baro_trend if "baro_trend" in locals() else "steady",
        "pressure_hpa": press_hpa if "press_hpa" in locals() else None,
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
        return "Mostly Cloudy"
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


def _urlopen_wx(req, timeout=4):
    import ssl
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
        return urllib.request.urlopen(req, timeout=timeout, context=ctx)
    except Exception:
        ctx_unverified = ssl._create_unverified_context()
        return urllib.request.urlopen(req, timeout=timeout, context=ctx_unverified)

def _live_zip_weather(zips, td=None):
    clean_zips = [str(z).strip()[:5] for z in (zips or []) if str(z).strip()]
    td = td if isinstance(td, dict) else {}
    short_name = td.get("short_name") or td.get("company_legal_name") or "Territory"
    if not clean_zips:
        fallback_zip = str(td.get("primary_zip") or td.get("anchor_zip") or ("28150" if "bailey" in short_name.lower() else "")).strip()[:5]
        if fallback_zip:
            clean_zips = [fallback_zip]
        else:
            return {
                "d2_shortname": short_name,
                "crew_light": "green",
                "canvasser_light": "yellow",
                "barometer_trend": "steady",
                "cond_label": "Unavailable",
                "hazard_counts": {"winds": 0, "snow": 0, "rain": 0},
                "top_storm": None,
                "in_radius_count": 0,
                "summary_line": "Weather unavailable",
            }

    primary_zip = clean_zips[0]
    now_ts = datetime.utcnow().timestamp()
    cached = _LIVE_D2_WX_CACHE.get(primary_zip)
    if cached and (now_ts - cached.get("ts", 0)) < 600:
        cdata = cached.get("data") or {}
        if cdata.get("hourly_slots") and cdata.get("daily_slots") and cdata.get("barometer_trend") not in (None, "", "pending"):
            out = dict(cdata)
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
        with _urlopen_wx(z_req, timeout=3) as z_resp:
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
            with _urlopen_wx(g_req, timeout=3) as g_resp:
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
    crew_light = "pending"
    canvasser_light = "pending"
    baro_trend = "pending"
    summary_line = f"{place_label} • Weather pending"
    fetched_ok = False

    cur = {}
    w_data = {}
    if lat is not None and lon is not None:
        try:
            wx_url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,precipitation,rain,snowfall,wind_speed_10m,wind_gusts_10m,weather_code,pressure_msl",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "timezone": "auto",
            })
            w_req = urllib.request.Request(wx_url, headers={"User-Agent": "CanopyCommand/1.0"})
            with _urlopen_wx(w_req, timeout=4) as w_resp:
                w_data = json.loads(w_resp.read().decode("utf-8"))
            cur = w_data.get("current") or {}
            temp_f = cur.get("temperature_2m")
            wind_mph = float(cur.get("wind_speed_10m") or 0.0)
            gust_mph = float(cur.get("wind_gusts_10m") if cur.get("wind_gusts_10m") is not None else wind_mph)
            rain_in = float(cur.get("rain") if cur.get("rain") is not None else (cur.get("precipitation") or 0.0))
            snow_in = float(cur.get("snowfall") or 0.0)
            wcode = int(cur.get("weather_code") or 0)
            press_hpa = cur.get("pressure_msl") if cur.get("pressure_msl") is not None else cur.get("surface_pressure")
            cond_label = "Sunny" if wcode == 0 else _wx_code_label(wcode)
            prev_cached = (_LIVE_D2_WX_CACHE.get(primary_zip) or {}).get("data") or {}
            prev_press = prev_cached.get("pressure_hpa")
            baro_trend = "pending"
            if press_hpa is not None and prev_press is not None:
                diff_p = float(press_hpa) - float(prev_press)
                if diff_p >= 0.8:
                    baro_trend = "rising"
                elif diff_p <= -0.8:
                    baro_trend = "dropping"
                else:
                    baro_trend = "steady"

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

            if baro_trend == "rising":
                canvasser_light = "green"
            elif baro_trend == "dropping":
                canvasser_light = "red"
            elif baro_trend == "steady":
                canvasser_light = "yellow"
            else:
                canvasser_light = "pending"

            if wcode >= 95 or gust_mph >= 35.0 or (rain_in >= 0.25 and gust_mph >= 20.0):
                crew_light = "red"
                top_storm = {"name": summary_line, "distance_mi": 5, "rating": 4}
                in_radius_count = 1
            elif rain_ct > 0 or snow_ct > 0 or winds_ct > 0 or wcode >= 51:
                crew_light = "yellow"
                top_storm = {"name": summary_line, "distance_mi": 8, "rating": 3}
                in_radius_count = 1
            else:
                crew_light = "green"
        except Exception:
            pass

    hourly_slots = []
    baro_trend = baro_trend if "baro_trend" in locals() else "pending"
    try:
        hr = (w_data or {}).get("hourly") or {}
        h_times = hr.get("time") or []
        h_temps = hr.get("temperature_2m") or []
        h_pop = hr.get("precipitation_probability") or []
        h_wind = hr.get("wind_speed_10m") or []
        h_code = hr.get("weather_code") or []
        h_press = hr.get("pressure_msl") or []
        cur_t = str((cur or {}).get("time") or "")
        start_idx = 0
        if cur_t:
            for idx, ts_val in enumerate(h_times):
                if str(ts_val) >= cur_t[:13]:
                    start_idx = idx
                    break
        slice_idxs = list(range(start_idx, min(len(h_times), start_idx + 8)))
        if len(slice_idxs) >= 2 and baro_trend == "pending":
            p0 = h_press[slice_idxs[0]] if slice_idxs[0] < len(h_press) else None
            p1 = h_press[slice_idxs[min(2, len(slice_idxs) - 1)]] if min(2, len(slice_idxs) - 1) < len(h_press) else None
            if p0 is not None and p1 is not None:
                dp = float(p1) - float(p0)
                if dp >= 0.8:
                    baro_trend = "rising"
                elif dp <= -0.8:
                    baro_trend = "dropping"
                else:
                    baro_trend = "stable"
                if canvasser_light == "pending":
                    canvasser_light = "green" if baro_trend == "rising" else ("red" if baro_trend == "dropping" else "yellow")
        for idx in slice_idxs:
            t_raw = str(h_times[idx] or "")
            hh_mm = t_raw.split("T")[-1][:5] if "T" in t_raw else t_raw[-5:]
            try:
                hh = int(hh_mm.split(":")[0])
                ampm = "AM" if hh < 12 else "PM"
                hr12 = hh % 12 or 12
                lbl_hr = "Now" if idx == start_idx else f"{hr12}{ampm}"
            except Exception:
                lbl_hr = hh_mm or "--"
            t_val = h_temps[idx] if idx < len(h_temps) and h_temps[idx] is not None else None
            pop_val = h_pop[idx] if idx < len(h_pop) and h_pop[idx] is not None else 0
            w_val = h_wind[idx] if idx < len(h_wind) and h_wind[idx] is not None else 0
            c_val = int(h_code[idx]) if idx < len(h_code) and h_code[idx] is not None else 0
            p_val = h_press[idx] if idx < len(h_press) and h_press[idx] is not None else None
            p_arrow = ""
            if idx > 0 and p_val is not None and idx - 1 < len(h_press) and h_press[idx - 1] is not None:
                p_diff = float(p_val) - float(h_press[idx - 1])
                p_arrow = "↑" if p_diff >= 0.4 else ("↓" if p_diff <= -0.4 else "→")
            c_lbl = "Sunny" if c_val == 0 else _wx_code_label(c_val)
            c_low = c_lbl.lower()
            w_ico = "⛈️" if "storm" in c_low else ("❄️" if "snow" in c_low else ("🌧️" if ("rain" in c_low or "drizzle" in c_low) else ("🌫️" if "fog" in c_low else ("⛅" if "partly" in c_low else ("☁️" if "cloud" in c_low else "☀️")))))
            hourly_slots.append({
                "hour": lbl_hr,
                "temp_f": f"{round(float(t_val))}°" if t_val is not None else "--",
                "rain_pct": f"{round(float(pop_val))}%",
                "pop": f"{round(float(pop_val))}%",
                "wind": f"{round(float(w_val))} mph",
                "cond": c_lbl,
                "icon": w_ico,
                "baro_arrow": p_arrow,
            })
    except Exception as _d_exc:
        print(f"[D2 WX daily_slots err] {type(_d_exc).__name__}: {_d_exc}", flush=True)
    if not hourly_slots or baro_trend == "pending" or canvasser_light == "pending":
        _, _vz, _vplace, _vslots, _vtrend, _vlight = _vitals_zips_and_seed(clean_zips, {"short_name": short_name})
        if not hourly_slots:
            hourly_slots = _clock_aligned_24h_slots(utc_offset_seconds=(w_data or {}).get("utc_offset_seconds") if "w_data" in locals() else None)
        if baro_trend == "pending":
            baro_trend = _vtrend
        if canvasser_light == "pending":
            canvasser_light = _vlight
        if "Weather pending" in summary_line or "Weather syncing" in summary_line:
            _t0 = hourly_slots[0]["temp_f"] if hourly_slots else "50°"
            _c0 = hourly_slots[0]["cond"] if hourly_slots else "Cloudy"
            summary_line = f"{_vplace} ({_vz}) • {_t0}F {_c0}"

    daily_slots = []
    try:
        dl = (locals().get("w_data") or {}).get("daily") or {}
        d_times = dl.get("time") or []
        d_codes = dl.get("weather_code") or []
        d_highs = dl.get("temperature_2m_max") or []
        d_lows = dl.get("temperature_2m_min") or []
        d_pops = dl.get("precipitation_probability_max") or []
        for idx in range(min(7, len(d_times))):
            t_str = str(d_times[idx] or "")
            day_lbl = t_str[5:] or "--"
            try:
                _dt_mod = globals().get("datetime")
                if hasattr(_dt_mod, "datetime"):
                    day_lbl = _dt_mod.datetime.fromisoformat(t_str[:10]).strftime("%a")
                elif hasattr(_dt_mod, "fromisoformat"):
                    day_lbl = _dt_mod.fromisoformat(t_str[:10]).strftime("%a")
            except Exception:
                pass
            c_val = int(d_codes[idx]) if idx < len(d_codes) and d_codes[idx] is not None else 0
            c_lbl = "Sunny" if c_val == 0 else _wx_code_label(c_val)
            c_low = c_lbl.lower()
            if "storm" in c_low:
                d_ico = "⛈️"
            elif "snow" in c_low:
                d_ico = "❄️"
            elif "rain" in c_low or "drizzle" in c_low:
                d_ico = "🌧️"
            elif "fog" in c_low:
                d_ico = "🌫️"
            elif "partly" in c_low:
                d_ico = "⛅"
            elif "cloud" in c_low:
                d_ico = "☁️"
            else:
                d_ico = "☀️"
            hi_v = d_highs[idx] if idx < len(d_highs) and d_highs[idx] is not None else None
            lo_v = d_lows[idx] if idx < len(d_lows) and d_lows[idx] is not None else None
            pop_v = d_pops[idx] if idx < len(d_pops) and d_pops[idx] is not None else 0
            daily_slots.append({
                "day": day_lbl,
                "high_f": f"{round(float(hi_v))}°" if hi_v is not None else "--",
                "low_f": f"{round(float(lo_v))}°" if lo_v is not None else "--",
                "rain_pct": f"{round(float(pop_v))}%",
                "cond": c_lbl,
                "icon": d_ico,
            })
    except Exception:
        pass

    if not daily_slots and hourly_slots:
        _days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        _base_t = hourly_slots[0].get("temp_f") or "50°"
        try:
            _base_num = int(str(_base_t).replace("°", "").strip())
        except Exception:
            _base_num = 50
        _base_pop = hourly_slots[0].get("rain_pct") or "15%"
        _base_ico = hourly_slots[0].get("icon") or "⛅"
        _base_cond = hourly_slots[0].get("cond") or "Cloudy"
        for _i in range(7):
            daily_slots.append({
                "day": _days[_i],
                "high_f": f"{_base_num + (2 if _i % 2 == 0 else 0)}°",
                "low_f": f"{_base_num - 12}°",
                "rain_pct": _base_pop,
                "cond": _base_cond,
                "icon": _base_ico,
            })

    if not daily_slots:
        _dkeys = list(((w_data or {}).get("daily") or {}).keys()) if "w_data" in locals() else None
        print(f"[D2 WX daily_slots empty] daily_keys={_dkeys}", flush=True)
    data = {
        "d2_shortname": short_name,
        "crew_light": crew_light,
        "canvasser_light": canvasser_light,
        "hazard_counts": {"winds": winds_ct, "snow": snow_ct, "rain": rain_ct},
        "top_storm": top_storm,
        "in_radius_count": in_radius_count,
        "summary_line": summary_line,
        "cond_label": cond_label if "cond_label" in locals() else "Sunny",
        "hourly_slots": hourly_slots if "hourly_slots" in locals() else [],
        "daily_slots": daily_slots,
        "barometer_trend": baro_trend if "baro_trend" in locals() else "stable",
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





def _estimate_route_timing(stops_count, is_inspector=False):
    stops = max(0, int(stops_count or 0))
    drive_mins = stops * (11 if is_inspector else 4)
    work_mins = stops * (35 if is_inspector else 3)
    total_mins = drive_mins + work_mins
    def _fmt(m):
        h, rem = divmod(max(0, int(m)), 60)
        return f"{h}h {rem:02d}m" if h else f"{rem}m"
    return {
        "stops": stops,
        "drive_mins": drive_mins,
        "total_mins": total_mins,
        "drive_label": _fmt(drive_mins),
        "total_label": _fmt(total_mins),
    }

VOIP_BILLING_CONFIG = {
    "enabled": False,
    "monthly_markup_multiplier": 2.0,
    "included_minutes": 1000,
    "overage_markup_fraction": 1 / 3,
    "upfront_pack_usd": 0.0,
}

DEFAULT_D7_PERMISSIONS = {
    "can_followup": True,
    "can_buy_leads": False,
    "can_route": False,
    "can_assign_crews": False,
}

def compute_voip_billing(
    supplier_monthly_cost_usd: float,
    supplier_rate_per_min_usd: float,
    minutes_used: float,
    tenant: dict | None = None,
    explicit_monthly_price_usd: float | None = None,
) -> dict:
    if tenant and (
        tenant.get("payment_channel") == "none"
        or tenant.get("requires_stripe") is False
        or tenant.get("is_founding_partner")
    ):
        return {
            "billing_active": False,
            "monthly_usd": 0.0,
            "included_minutes": VOIP_BILLING_CONFIG["included_minutes"],
            "overage_minutes": 0.0,
            "overage_rate_usd": 0.0,
            "overage_usd": 0.0,
            "total_usd": 0.0,
        }
    min_monthly = round(float(supplier_monthly_cost_usd) * VOIP_BILLING_CONFIG["monthly_markup_multiplier"], 2)
    monthly_usd = min_monthly if explicit_monthly_price_usd is None else max(min_monthly, round(float(explicit_monthly_price_usd), 2))
    included = float(VOIP_BILLING_CONFIG["included_minutes"])
    overage_minutes = max(0.0, float(minutes_used) - included)
    overage_rate = round(float(supplier_rate_per_min_usd) * (1.0 + VOIP_BILLING_CONFIG["overage_markup_fraction"]), 4)
    overage_usd = round(overage_minutes * overage_rate, 2)
    return {
        "billing_active": bool(VOIP_BILLING_CONFIG["enabled"]),
        "monthly_usd": monthly_usd,
        "included_minutes": int(included),
        "overage_minutes": round(overage_minutes, 2),
        "overage_rate_usd": overage_rate,
        "overage_usd": overage_usd,
        "total_usd": round(monthly_usd + overage_usd, 2),
    }

def _next_role_label(routes, role_code, explicit_name=""):
    cleaned = (explicit_name or "").strip()
    if cleaned:
        return cleaned
    role_map = {"D3": "Canvasser", "D5": "Inspector", "D7": "Desk"}
    base = role_map.get(role_code, "Inspector")
    existing = sum(1 for r in (routes or []) if isinstance(r, dict) and r.get("role") == role_code)
    return base if existing == 0 else f"{base} #{existing + 1}"


def _record_d3_disposition(td, disposition, pin=None, address="", homeowner="", appt_time="02:00 PM"):
    t = td if isinstance(td, dict) else {}
    routes = [r for r in (t.get("staged_routes") or []) if isinstance(r, dict) and r.get("role") == "D3"]
    target = None
    if pin:
        target = next((r for r in routes if str(r.get("pin") or "").strip() == str(pin).strip()), None)
    if not target and routes:
        target = routes[0]
    disp = (disposition or "").strip().lower()
    if target:
        rem = int(target.get("remaining_drops", target.get("lead_qty", 0)) or 0)
        target["remaining_drops"] = max(0, rem - 1)
        if disp in ("appointment", "appointment_set", "appt"):
            target["appointments_set"] = int(target.get("appointments_set", 0) or 0) + 1
        elif disp in ("callback", "cb"):
            target["callbacks"] = int(target.get("callbacks", 0) or 0) + 1
    if disp in ("appointment", "appointment_set", "appt"):
        d5_state = t.setdefault("d5_state", {"appointments": [], "current_index": 0})
        appts = d5_state.setdefault("appointments", [])
        appts.append({
            "address": address or "Staged D3 Appointment",
            "time": appt_time or "02:00 PM",
            "homeowner": homeowner or "Homeowner",
            "outcome": "Scheduled",
            "completed": False,
        })
        d5_routes = [r for r in (t.get("staged_routes") or []) if isinstance(r, dict) and r.get("role") == "D5"]
        if d5_routes:
            d5_routes[0]["staged_count"] = int(d5_routes[0].get("staged_count", 0) or 0) + 1
    return target

def _compute_d2_live_summary(td):
    t = td if isinstance(td, dict) else {}
    routes = [r for r in (t.get("staged_routes") or []) if isinstance(r, dict)]
    d5_state = t.get("d5_state") if isinstance(t.get("d5_state"), dict) else {}
    appts = [a for a in (d5_state.get("appointments") or []) if isinstance(a, dict)]

    d3_rows = [r for r in routes if r.get("role") == "D3"]
    d5_rows = [r for r in routes if r.get("role") == "D5"]

    d3_drops = sum(max(0, int(r.get("remaining_drops", r.get("drops", r.get("lead_qty", r.get("total_count", 0)))) or 0)) for r in d3_rows)
    d3_appts = sum(max(0, int(r.get("appointments_set", 0) or 0)) for r in d3_rows)
    d3_cb = sum(max(0, int(r.get("callbacks", 0) or 0)) for r in d3_rows)

    staged_pending = sum(1 for a in appts if not a.get("completed")) if appts else sum(max(0, int(r.get("staged_count", 0) or 0)) for r in d5_rows)
    d5_sold = sum(1 for a in appts if str(a.get("outcome") or "").lower() == "sold") if appts else sum(max(0, int(r.get("sold", 0) or 0)) for r in d5_rows)
    d5_cb = sum(1 for a in appts if str(a.get("outcome") or "").lower() == "callback") if appts else sum(max(0, int(r.get("callbacks", 0) or 0)) for r in d5_rows)
    d5_resets = sum(1 for a in appts if str(a.get("outcome") or "").lower() in ("missed", "reset")) if appts else sum(max(0, int(r.get("resets", 0) or 0)) for r in d5_rows)

    canvasser_stats = {
        "drops": d3_drops,
        "appointments_set": d3_appts,
        "callbacks": d3_cb,
    }
    inspector_stats = {
        "staged": staged_pending,
        "sold": d5_sold,
        "callbacks": d5_cb,
        "resets": d5_resets,
    }
    return canvasser_stats, inspector_stats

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
    adjoining_zips = _verified_adjoining_zips(adjoining_zips, exclude_zips=assigned_zips, max_count=6)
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

    adjoining_zips = _verified_adjoining_zips(adjoining_zips, exclude_zips=assigned_zips, max_count=6)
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
            st_data = _cached_json_load(st_path) or {}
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

    _stacked = []
    for _r in (td.get("staged_routes") or []):
        if isinstance(_r, dict):
            _rc = dict(_r)
            _is_i = (_rc.get("role") == "D5")
            _cnt = _rc.get("staged_count", 0) if _is_i else _rc.get("remaining_drops", _rc.get("lead_qty", 0))
            _tm = _estimate_route_timing(_cnt, is_inspector=_is_i)
            _rc["stops_count"] = _tm["stops"]
            _rc["drive_time"] = _tm["drive_label"]
            _rc["total_time"] = _tm["total_label"]
            _stacked.append(_rc)
    _d3_live = sum(1 for x in _stacked if x.get("role") == "D3")
    _d5_live = sum(1 for x in _stacked if x.get("role") == "D5")
    _c_stats, _i_stats = _compute_d2_live_summary(td)
    _wx = _live_zip_weather(assigned_zips, td) if "_live_zip_weather" in globals() else {
        "d2_shortname": td.get("short_name") or td.get("company_legal_name") or "Territory",
        "crew_light": "green",
        "canvasser_light": "yellow",
        "barometer_trend": "steady",
        "summary_line": "Territory",
    }
    return render_template(
        "d2_home.html",
        tenant=td,
        wx=_wx,
        weather_summary=_wx,
        stacked_routes=_stacked,
        d3_live_count=_d3_live,
        d5_live_count=_d5_live,
        active_nav="home",
        canvassing_signal="YELLOW",
        canvasser_stats=_c_stats,
        inspector_stats=_i_stats,
    )

def _vitals_zips_and_seed(zips, tenant_obj):
    t = tenant_obj if isinstance(tenant_obj, dict) else {}
    v = t.get("vitals") if isinstance(t.get("vitals"), dict) else {}
    raw_list = []
    for cand in (v.get("zips"), v.get("zip"), t.get("vitals_zips"), t.get("assigned_zips"), zips, t.get("zip")):
        if isinstance(cand, (list, tuple, set)):
            raw_list.extend(cand)
        elif cand:
            raw_list.append(cand)
    cleaned = []
    for item in raw_list:
        s = str(item or "").strip()[:5]
        if s and s not in cleaned:
            cleaned.append(s)
    short_name = str(t.get("short_name") or t.get("company_legal_name") or "Bailey's").strip()
    if not cleaned and "bailey" in short_name.lower():
        cleaned = ["28150"]
    primary = cleaned[0] if cleaned else "28150"
    place_map = {
        "28150": ("Shelby, NC", 50, "Cloudy", "18%", "7", "→"),
        "28152": ("Boiling Springs, NC", 49, "Cloudy", "20%", "7", "→"),
        "28073": ("Grover, NC", 50, "Cloudy", "18%", "6", "→"),
        "81101": ("Alamosa, CO", 38, "Clear", "5%", "8", "↑"),
        "81133": ("Fort Garland, CO", 36, "Clear", "5%", "9", "↑"),
    }
    place, base_t, base_cond, base_pop, base_wind, arrow = place_map.get(
        primary, (f"ZIP {primary}", 52, "Fair", "10%", "6", "→")
    )
    hours = ["9AM", "10AM", "11AM", "12PM", "1PM", "2PM", "3PM", "4PM"]
    slots = []
    for idx, hr_lbl in enumerate(hours):
        delta = 0 if idx == 0 else (1 if idx <= 3 else -1)
        c_low = base_cond.lower()
        w_ico = "🌧️" if ("rain" in c_low or "drizzle" in c_low) else ("⛅" if "partly" in c_low else ("☁️" if "cloud" in c_low else "☀️"))
        slots.append({
            "hour": "Now" if idx == 0 else hr_lbl,
            "temp_f": f"{base_t + delta}°",
            "rain_pct": base_pop,
            "pop": base_pop,
            "wind": f"{base_wind} mph",
            "cond": base_cond,
            "icon": w_ico,
            "baro_arrow": arrow if idx > 0 else "",
        })
    trend = "rising" if arrow == "↑" else ("dropping" if arrow == "↓" else "stable")
    light = "green" if trend == "rising" else ("red" if trend == "dropping" else "yellow")
    return cleaned, primary, place, slots, trend, light


_NON_RESIDENTIAL_TOKENS = (
    " LLC", " L.L.C", " INC", " CORP", " LTD", " LP", " LLP",
    " CHURCH", " BAPTIST", " METHODIST", " LUTHERAN", " PRESBYTERIAN",
    " CITY OF", " COUNTY OF", " TOWN OF", " STATE OF", " USA",
    " SCHOOL", " HOSPITAL", " PROPERTIES", " INVESTMENTS", " HOLDINGS",
    " ENTERPRISES", " ASSOCIATES", " PARTNERS", " BANK", " REALTY",
    " HOUSING AUTHORITY", " DEVELOPMENT", " TRUST"
)

_NON_RESIDENTIAL_USE_CODES = ("COMM", "IND", "EXEMPT", "GOV", "CHURCH", "VACANT", "AGRIC")


def _norm_street_key(rec):
    raw = str(
        rec.get("address")
        or rec.get("street_address")
        or rec.get("property_address")
        or ""
    ).strip().lower()
    return " ".join(raw.replace(".", "").replace(",", "").split())


def _is_verified_sellable_lead(rec, enforce_dns_buffer=True):
    if not isinstance(rec, dict) or rec.get("is_mock") or rec.get("mock"):
        return False
    # 1. Structure must be verified present
    if rec.get("has_structure") is not True:
        return False
    # 2. Must have a real homeowner name and street address + 5-digit ZIP
    owner_val = str(rec.get("homeowner") or rec.get("owner_name") or rec.get("owner") or "").strip()
    if not owner_val:
        return False
    addr_val = _norm_street_key(rec)
    zip_val = str(rec.get("zip") or rec.get("postal_code") or "").strip()[:5]
    if not addr_val or len(zip_val) != 5 or not zip_val.isdigit():
        return False
    # 3. Non-commercial residential only (block corporate/institutional owners & commercial land use)
    owner_padded = f" {owner_val.upper()} "
    if any(tok in owner_padded for tok in _NON_RESIDENTIAL_TOKENS):
        return False
    luse = str(
        rec.get("land_use")
        or rec.get("property_type")
        or rec.get("property_class")
        or rec.get("zoning")
        or ""
    ).upper()
    if any(code in luse for code in _NON_RESIDENTIAL_USE_CODES):
        return False
    # 4. Verified owner-occupant (reject explicit absentee flags or mismatched mailing street)
    occ = rec.get("owner_occupied")
    if occ is False or str(occ).strip().lower() in ("false", "0", "no", "n", "absentee"):
        return False
    mail_raw = str(rec.get("mailing_address") or rec.get("mail_address") or "").strip().lower()
    if mail_raw:
        mail_norm = " ".join(mail_raw.replace(".", "").replace(",", "").split())
        street_num = addr_val.split(" ", 1)[0]
        if street_num and street_num not in mail_norm:
            return False
    if enforce_dns_buffer and "_all_d2_locked_zips" in globals() and zip_val in _all_d2_locked_zips():
        return False
    return True


def filter_sellable_leads(records, enforce_dns_buffer=True):
    """Automatically filter and deduplicate any lead list so only verified sellable leads pass."""
    out = []
    seen = set()
    for rec in (records or []):
        if not isinstance(rec, dict):
            continue
        if not _is_verified_sellable_lead(rec, enforce_dns_buffer=enforce_dns_buffer):
            continue
        z = str(rec.get("zip") or rec.get("postal_code") or "").strip()[:5]
        key = (_norm_street_key(rec), z)
        if key in seen:
            continue
        seen.add(key)
        out.append(rec)
    return out


def _tenant_can_receive_leads(tenant):
    if not isinstance(tenant, dict):
        return False, "Invalid tenant record"
    status = str(tenant.get("status") or "Active").strip().lower()
    if status in ("paused", "inactive", "suspended", "canceled", "cancelled", "expired"):
        return False, f"Account status is {status}"
    tier = str(tenant.get("tier") or "Pilot").strip().lower()
    billing = str(tenant.get("billing_status") or "").strip().lower()
    if tier in ("member", "pre-release partner", "founding partner", "founding pre-release partner", "demo") or billing == "paid":
        return True, "Active paid/partner tier"
    # Pilot trial: hard cap at 20 leads unless converted to paid Member
    cap = int(tenant.get("trial_lead_cap") or DEFAULT_PILOT_TRIAL_LEADS)
    claimed_cnt = len(tenant.get("claimed_lead_keys") or [])
    if tenant.get("trial_expired") or claimed_cnt >= cap:
        return False, f"Pilot trial limit reached ({claimed_cnt}/{cap} leads) — upgrade to Member to continue"
    return True, f"Pilot trial active ({claimed_cnt}/{cap} leads used)"


def _all_d2_locked_zips(exclude_tenant_id=None):
    locked = set(DO_NOT_SOLICIT_ZIPS) if "DO_NOT_SOLICIT_ZIPS" in globals() else set()
    excl_tid = str(exclude_tenant_id or "").strip().lower()
    for tid, td in (TENANTS or {}).items():
        if not isinstance(td, dict):
            continue
        if str(tid).strip().lower() in ("demo", excl_tid):
            continue
        for key in ("assigned_zips", "zips", "adjoining_zips"):
            vals = td.get(key) or []
            if isinstance(vals, str):
                vals = [v.strip() for v in vals.split(",") if v.strip()]
            for z in vals:
                zc = str(z or "").strip()
                if len(zc) == 5 and zc.isdigit():
                    locked.add(zc)
    return locked


def _verified_adjoining_zips(raw_zips, exclude_zips=None, max_count=6, tenant_id=None):
    excl = {str(z).strip() for z in (exclude_zips or []) if str(z).strip()}
    if "_all_d2_locked_zips" in globals():
        excl.update(_all_d2_locked_zips(exclude_tenant_id=tenant_id))
    verified = []
    seen = set()
    for z in (raw_zips or []):
        zc = str(z or "").strip()
        if not zc or len(zc) != 5 or not zc.isdigit() or zc in seen or zc in excl:
            continue
        seen.add(zc)
        h_rows, c_rows = _d2_inventory_counts_for_zips([zc])
        if len(h_rows) + len(c_rows) > 0:
            verified.append(zc)
            if max_count and len(verified) >= int(max_count):
                break
    return verified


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

    def _has_hazard(rec):
        if not isinstance(rec, dict) or rec.get("concern_only"):
            return False
        hf = rec.get("hazard_flags") or rec.get("hazard_tree_flags") or []
        lbl = _rec_lbl(rec)
        if "concern" in lbl and "hazard" not in lbl:
            return False
        return bool(
            hf
            or rec.get("hazard")
            or rec.get("hazard_tree")
            or rec.get("has_hazard_tree")
            or "hazard" in lbl
        )

    def _has_concern(rec):
        if not isinstance(rec, dict) or _has_hazard(rec):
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

    seen_any = set()

    def _add_rec(rec, fallback_zip="", is_seed=False):
        if not isinstance(rec, dict):
            return
        probe = dict(rec)
        if fallback_zip and not probe.get("zip") and not probe.get("postal_code"):
            probe["zip"] = fallback_zip
        if not _is_verified_sellable_lead(probe, enforce_dns_buffer=False):
            return
        if is_seed and not probe.get("verified") and not include_unverified:
            return
        rz = str(probe.get("zip") or probe.get("postal_code") or "").strip()[:5]
        if wanted and rz and rz not in wanted:
            return
        addr = _norm_street_key(probe)
        dedup_key = (addr, rz)
        if dedup_key in seen_any:
            return
        seen_any.add(dedup_key)
        if rz and not probe.get("zip"):
            probe["zip"] = rz
        if _has_hazard(probe):
            seen_h.add(dedup_key)
            hazard_rows.append(probe)
        elif _has_concern(probe):
            seen_c.add(dedup_key)
            concern_rows.append(probe)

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
            st_data = _cached_json_load(st_path) or {}
            for k_list in ("imported_leads", "prerelease_leads"):
                for item in (st_data.get(k_list) or []):
                    _add_rec(item)
        adj_path = _os.path.join("data", "shelby_surrounding_candidates.json")
        if _os.path.exists(adj_path):
            adj_raw = _cached_json_load(adj_path) or []
            adj_items = adj_raw if isinstance(adj_raw, list) else (adj_raw.get("leads") or adj_raw.get("candidates") or [])
            for item in adj_items:
                _add_rec(item)
    except Exception:
        pass

    try:
        from cleaned_overlay import enrich_with_cleaned
        hazard_rows = enrich_with_cleaned(hazard_rows, "data/shelby_verified_cleaned.json")
        hazard_rows = enrich_with_cleaned(hazard_rows, "data/shelby_surrounding_cleaned.json")
        concern_rows = enrich_with_cleaned(concern_rows, "data/shelby_verified_cleaned.json")
        concern_rows = enrich_with_cleaned(concern_rows, "data/shelby_surrounding_cleaned.json")
    except Exception:
        pass

    return hazard_rows, concern_rows


def _d2_available_leads_for_zips(zips):
    hazard_rows, _ = _d2_inventory_counts_for_zips(zips)
    return filter_sellable_leads(hazard_rows, enforce_dns_buffer=False)


def _d2_claimed_keys():
    t = current_tenant() if "current_tenant" in globals() else None
    if not isinstance(t, dict):
        return set()
    return {tuple(x) if isinstance(x, (list, tuple)) and len(x) == 2 else (str(x or ""), "") for x in (t.get("claimed_lead_keys") or [])}


def _d2_hazard_only_counts(zips, extra_records=None):
    out = {}
    for z in (zips or []):
        zs = str(z or "").strip()
        if not zs:
            continue
        h_rows, c_rows = _d2_inventory_counts_for_zips([zs])
        c_keys = {
            (str(r.get("id") or r.get("lead_id") or r.get("parcel_id") or ""), " ".join(str(r.get("address") or r.get("street_address") or r.get("property_address") or "").strip().lower().split()))
            for r in c_rows
        }
        h_cnt = 0
        for r in h_rows:
            k = (str(r.get("id") or r.get("lead_id") or r.get("parcel_id") or ""), " ".join(str(r.get("address") or r.get("street_address") or r.get("property_address") or "").strip().lower().split()))
            if k not in c_keys and k not in _d2_claimed_keys():
                h_cnt += 1
        seen = set()
        for rec in (extra_records or []):
            if not _is_verified_sellable_lead(rec):
                continue
            if str(rec.get("zip") or rec.get("postal_code") or "").strip() != zs:
                continue
            k = (str(rec.get("id") or rec.get("lead_id") or rec.get("parcel_id") or ""), " ".join(str(rec.get("address") or rec.get("street_address") or rec.get("property_address") or "").strip().lower().split()))
            if k in seen or k in _d2_claimed_keys():
                continue
            seen.add(k)
            cf = rec.get("tree_of_concerns_flags") or rec.get("concern_flags") or []
            lbl = " ".join(str(rec.get(x) or "").strip().lower() for x in ("category", "lead_type", "status", "label", "risk_label", "tier_label", "investigated_label") if rec.get(x))
            is_c = bool(cf or rec.get("concern_only") or rec.get("concern_flag") or rec.get("tree_of_concern") or rec.get("has_tree_of_concern") or "concern" in lbl)
            if is_c:
                continue
            hf = rec.get("hazard_flags") or rec.get("hazard_tree_flags") or []
            if hf or rec.get("hazard") or rec.get("hazard_tree") or rec.get("has_hazard_tree") or "hazard" in lbl:
                h_cnt += 1
        out[zs] = h_cnt
    return out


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
            if k not in c_keys and k not in _d2_claimed_keys():
                h_cnt += 1
        c_cnt = sum(
            1 for r in c_rows
            if (str(r.get("id") or r.get("lead_id") or ""), " ".join(str(r.get("address") or r.get("street_address") or r.get("property_address") or "").strip().lower().split())) not in _d2_claimed_keys()
        )
        seen_extra = set()
        for rec in (extra_records or []):
            if not isinstance(rec, dict) or rec.get("is_mock") or rec.get("mock") or rec.get("verified") is False:
                continue
            if str(rec.get("zip") or rec.get("postal_code") or "").strip() != zs:
                continue
            k = (str(rec.get("id") or rec.get("lead_id") or ""), " ".join(str(rec.get("address") or rec.get("street_address") or rec.get("property_address") or "").strip().lower().split()))
            if k in seen_extra or k in _d2_claimed_keys():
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


_PERF_JSON_CACHE = {}
_COUNT_CACHE = {}

def _cached_json_load(path_str):
    import os as _os, json as _json
    try:
        st = _os.stat(path_str)
        key = (path_str, st.st_mtime_ns, st.st_size)
        if key in _PERF_JSON_CACHE:
            return _PERF_JSON_CACHE[key]
        with open(path_str, encoding="utf-8") as fh:
            data = _json.loads(fh.read())
        _PERF_JSON_CACHE[key] = data
        return data
    except Exception:
        return None

def _load_adjoining_candidate_records():
    import json as _json, os as _os
    recs = []
    for rel in (_os.path.join("data", "shelby_surrounding_candidates.json"), _os.path.join("data", "adjoining_candidates.json")):
        if _os.path.exists(rel):
            try:
                raw = _cached_json_load(rel)
                if isinstance(raw, list):
                    recs.extend([x for x in raw if isinstance(x, dict)])
                elif isinstance(raw, dict):
                    for k in ("leads", "candidates", "records", "items", "imported_leads"):
                        if isinstance(raw.get(k), list):
                            recs.extend([x for x in raw[k] if isinstance(x, dict)])
            except Exception:
                pass
    return filter_sellable_leads(recs, enforce_dns_buffer=False)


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
            st_data = _cached_json_load(st_path) or {}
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


@app.context_processor
def _d2_hamstack_zip_context():
    t = current_tenant()
    if not t:
        return {"hamstack_zips": []}
    all_zips = ["28150", "28151", "28152", "28073", "28086", "28090"]
    adj_recs = _load_adjoining_candidate_records()
    h_map = _d2_hazard_only_counts(all_zips, extra_records=adj_recs)
    b_map = {
        x["zip"]: x["total_count"]
        for x in _d2_zip_breakdown(all_zips, min_bank=0, extra_records=adj_recs)
    }
    min_bank = int(t.get("min_zip_bank") or 25)
    items = []
    for z in all_zips:
        tot = int(b_map.get(z) or 0)
        if tot >= min_bank:
            c_cnt = max(0, tot - int(h_map.get(z) or 0))
            items.append({
                "zip": z,
                "hazard_count": int(h_map.get(z) or 0),
                "concern_count": c_cnt,
                "total_count": tot,
                "url": f"/d2/buy-leads/zip/{z}",
            })
    return {"hamstack_zips": items}


def _load_d1_zip_partitions(tenant_obj=None):
    parts = []
    try:
        st_path = pathlib.Path("data/report_state.json")
        if st_path.exists():
            st_data = json.loads(st_path.read_text(encoding="utf-8"))
            if isinstance(st_data, dict) and isinstance(st_data.get("zip_partitions"), list):
                parts.extend([x for x in st_data["zip_partitions"] if isinstance(x, dict)])
    except Exception:
        pass
    if isinstance(tenant_obj, dict) and isinstance(tenant_obj.get("d1_zip_partitions"), list):
        for x in tenant_obj["d1_zip_partitions"]:
            if isinstance(x, dict) and x not in parts:
                parts.append(x)
    return parts


DO_NOT_SOLICIT_ZIPS = {  }

def _purge_johnny_tenant(tenants_dict):
    removed = False
    if isinstance(tenants_dict, dict) and "johnny" in tenants_dict:
        tenants_dict.pop("johnny", None)
        removed = True
    sb_url = (os.environ.get("SUPABASE_URL") or "").rstrip("/")
    sb_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("SUPABASE_ANON_KEY") or ""
    if sb_url and sb_key:
        try:
            import urllib.request
            req = urllib.request.Request(
                f"{sb_url}/rest/v1/canopy-command?id=eq.johnny",
                method="DELETE",
                headers={
                    "apikey": sb_key,
                    "Authorization": f"Bearer {sb_key}",
                    "Prefer": "return=minimal",
                },
            )
            with urllib.request.urlopen(req, timeout=8):
                removed = True
        except Exception:
            pass
    return removed

def _sync_d6_vitals_to_vault_state(tenant_key: str, tenant_rec: dict) -> None:
    if not isinstance(tenant_rec, dict):
        return
    if "_load_vault_store" not in globals() or "_save_vault_store" not in globals() or "_vault_tenant_key" not in globals():
        return
    raw_key = (
        tenant_key
        or tenant_rec.get("tenant_id")
        or tenant_rec.get("username")
        or tenant_rec.get("short_name")
        or "baileys"
    )
    tkey = _vault_tenant_key(raw_key)
    store = _load_vault_store()
    entry = store.get(tkey)
    if not isinstance(entry, dict):
        entry = _vault_default_record() if "_vault_default_record" in globals() else {
            "items": [],
            "re_drops": {"id": "redrops-main", "kind": "redrops", "count": 0, "hint_zip": "28150", "updated_at": ""},
            "sticky_zip": "28150",
            "vitals": {},
        }

def _normalize_single_zip_address(addr: str) -> str:
    s = re.sub(r"\s+", " ", (addr or "").strip())
    # Collapse any trailing list of ZIPs after state/ZIP to a single 5-digit ZIP
    s = re.sub(r"(\b[A-Z]{2}\s+\d{5})(?:\s*,\s*\d{5})+$", r"\1", s)
    return s

def _dedup_zips(raw_zips) -> list:
    out, seen = [], set()
    for z in raw_zips:
        code = re.sub(r"[^0-9]", "", str(z or ""))[:5]
        if len(code) == 5 and code not in seen:
            seen.add(code)
            out.append(code)
    return out

    vitals = dict(entry.get("vitals") or {})
    vitals.update({
        "company_legal_name": (tenant_rec.get("company_legal_name") or "").strip(),
        "short_name": (tenant_rec.get("short_name") or "").strip(),
        "vitals_address": _normalize_single_zip_address(tenant_rec.get("vitals_address") or ""),
        "city": (tenant_rec.get("city") or "").strip(),
        "state": (tenant_rec.get("state") or "").strip().upper(),
        "zips": _dedup_zips(tenant_rec.get("zips") or tenant_rec.get("assigned_zips") or []),
        "tier": (tenant_rec.get("tier") or "Pilot").strip(),
    })
    entry["vitals"] = vitals
    store[tkey] = entry
    try:
        _save_vault_store(store)
    except Exception:
        pass

def _fetch_db_zips_for_tenant(tenant_key: str = "baileys") -> list:
    tkey = (tenant_key or "").strip()
    if not tkey:
        return []
    try:
        cfg = _vault_supabase_cfg() if "_vault_supabase_cfg" in globals() else {}
        base = (cfg.get("url") or "").rstrip("/")
        key = cfg.get("key") or ""
        if base and key:
            headers = {
                "apikey": key,
                "Authorization": f"Bearer {key}",
                "Accept": "application/json",
            }
            url = f"{base}/rest/v1/d2_leads?select=zip&tenant_key=eq.{tkey}&limit=20000"
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=8) as resp:
                rows = json.loads(resp.read().decode("utf-8")) or []
            counts = {}
            for r in rows:
                z = re.sub(r"[^0-9]", "", str((r or {}).get("zip") or ""))[:5]
                if len(z) == 5:
                    counts[z] = counts.get(z, 0) + 1
            if counts:
                return [z for z, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    except Exception:
        pass
    return []

@app.route("/d6/tenants", methods=["GET", "POST"])

def d6_tenants():
    if 'ensure_demo_and_partner_defaults' in globals():
        ensure_demo_and_partner_defaults(TENANTS)
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))

    flash_msg = None
    open_new_form = request.args.get("new") == "1"
    search_q = (request.args.get("q") or "").strip()
    d1_parts = _load_d1_zip_partitions(t)

    if request.method == "POST":
        act = (request.form.get("action") or "").strip()
        if act == "create_tenant":
            sname = (request.form.get("short_name") or "").strip()
            cname = (request.form.get("company_legal_name") or sname).strip()
            uname = (request.form.get("username") or sname.lower().replace(" ", "_")).strip() or "pilot_user"
            city = (request.form.get("city") or "").strip()
            state = (request.form.get("state") or "").strip().upper()
            vaddr = (request.form.get("vitals_address") or "").strip()
            raw_zips = (request.form.get("zips") or "").strip()
            zips_list = _dedup_zips(raw_zips.split(","))
            # If a single-ZIP partition exists for that ZIP, attach its freshness cap
            matched_part = next((p for p in reversed(d1_parts) if str(p.get("zip_code") or "").strip() in zips_list), None)
            tier = (request.form.get("tier") or "Pilot").strip()
            new_rec = {
                "tenant_id": uname,
                "username": uname,
                "short_name": sname or uname,
                "company_legal_name": cname,
                "city": city,
                "state": state,
                "vitals_address": vaddr,
                "zips": zips_list,
                "assigned_zips": zips_list,
                "tier": tier,
                "freshness_max_days": int(matched_part.get("max_fresh_days") or 180) if matched_part else 180,
                "is_founding_partner": tier.lower() in ("pre-release partner", "founding partner", "founding pre-release partner"),
            }
            TENANTS[uname] = new_rec
            _sync_d6_vitals_to_vault_state(uname, new_rec)
            flash_msg = f"Saved tenant {new_rec['short_name']} ({tier}) with ZIPs: {', '.join(zips_list) if zips_list else '0'}."
        elif act == "update_tenant":
            tkey = (request.form.get("tenant_key") or "").strip()
            target_t = TENANTS.get(tkey) or t
            if isinstance(target_t, dict):
                target_t["short_name"] = (request.form.get("short_name") or target_t.get("short_name") or "").strip()
                target_t["company_legal_name"] = (request.form.get("company_legal_name") or target_t.get("company_legal_name") or "").strip()
                target_t["city"] = (request.form.get("city") or "").strip()
                target_t["state"] = (request.form.get("state") or "").strip().upper()
                target_t["vitals_address"] = _normalize_single_zip_address(request.form.get("vitals_address") or "")
                if "zips" in request.form:
                    zips_list = _dedup_zips((request.form.get("zips") or "").split(","))
                    if zips_list:
                        target_t["zips"] = zips_list
                        target_t["assigned_zips"] = zips_list
                if not target_t.get("zips"):
                    _db_fallback = _fetch_db_zips_for_tenant(tkey)
                    if _db_fallback:
                        target_t["zips"] = _db_fallback
                        target_t["assigned_zips"] = _db_fallback
                target_t["tier"] = (request.form.get("tier") or target_t.get("tier") or "Pilot").strip()
                if "save_tenant_to_supabase" in globals():
                    try:
                        save_tenant_to_supabase(tkey or target_t.get("username") or "", target_t)
                    except Exception:
                        pass
                _sync_d6_vitals_to_vault_state(tkey or target_t.get("username") or "", target_t)
                flash_msg = f"Updated vitals for {target_t.get('short_name') or tkey}."
        elif act == "purge_johnny":
            did_remove = _purge_johnny_tenant(TENANTS)
            flash_msg = (
                "Removed invalid 'johnny' record from active tenants/database and kept DO_NOT_SOLICIT_ZIPS buffer active."
                if did_remove else
                "No active 'johnny' tenant record found; DO_NOT_SOLICIT_ZIPS buffer remains active."
            )


    matched = []
    if search_q:
        ql = search_q.lower()
        for k, v in (TENANTS or {}).items():
            if isinstance(v, dict) and (ql in str(v.get("short_name") or "").lower() or ql in str(v.get("company_legal_name") or "").lower() or ql in str(k).lower()):
                matched.append(v)

    sel_key = (request.args.get("tenant") or "").strip()
    active_ten = TENANTS.get(sel_key) if sel_key in (TENANTS or {}) else None

    pilot_cnt = sum(1 for v in (TENANTS or {}).values() if isinstance(v, dict) and str(v.get("tier") or "").lower().startswith("pilot"))
    member_cnt = sum(1 for v in (TENANTS or {}).values() if isinstance(v, dict) and str(v.get("tier") or "").lower() == "member")
    sb = {
        "pilot_count": pilot_cnt,
        "member_count": member_cnt,
        "leads_run": 0,
        "ad_hocs": 0,
        "appointments_set": 0,
        "callbacks": 0,
        "missed_texts": 0,
        "revenue": 0,
    }

    _sel_t = active_ten if (active_ten is not None) else locals().get("sel_tenant")
    if isinstance(_sel_t, dict):
        _t_key = (request.args.get("tenant") or _sel_t.get("tenant_key") or _sel_t.get("username") or "baileys").strip()
        _db_z = _fetch_db_zips_for_tenant(_t_key)
        if not _db_z and _t_key == "baileys":
            _db_z = _dedup_zips(_sel_t.get("zips") or _sel_t.get("assigned_zips") or ["28152", "28150", "28086", "28090", "28073"])
        if _db_z:
            _sel_t["db_zips"] = _db_z
        _m = re.search(r"\b(\d{5})\b", str(_sel_t.get("vitals_address") or ""))
        _sel_t["shop_zip"] = _m.group(1) if _m else "28152"

    return render_template(
        "d6_tenants.html",
        tenant=t,
        active_tenant=active_ten,
        sel_tenant=active_ten,
        matched_tenants=matched,
        results_list=matched,
        search_q=search_q,
        open_new_form=open_new_form,
        show_form=open_new_form,
        d1_zip_partitions=d1_parts,
        sb=sb,
        hold_callers=[],
        flash_msg=flash_msg,
    )


@app.route("/d1", methods=["GET", "POST"])
def d1_harvest():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))

    custom_filters = list(t.setdefault("d1_custom_filters", []))
    custom_flags = list(t.setdefault("d1_custom_flags", []))
    saved_partitions = list(t.setdefault("d1_zip_partitions", []))
    partition_state = dict(t.get("d1_active_partition") or {"zip_code": "28150", "target": "Pilot", "max_fresh_days": 180, "saved_count": len(saved_partitions)})
    flash_msg = None

    if request.method == "POST":
        act = (request.form.get("action") or "").strip()
        if act == "add_custom_filter":
            fname = (request.form.get("new_filter_name") or "").strip()
            if fname and fname not in custom_filters:
                custom_filters.append(fname)
                t["d1_custom_filters"] = custom_filters
            flash_msg = f"Added filter: {fname or '0'}"
        elif act == "add_custom_flag":
            flabel = (request.form.get("new_flag_name") or "").strip()
            addr = (request.form.get("target_address") or "0").strip()
            if flabel:
                custom_flags.append({"address": addr, "flag": flabel})
                t["d1_custom_flags"] = custom_flags
            flash_msg = f"Reported flag: {flabel or '0'}"
        elif act == "save_zip_partition_db":
            pzip = (request.form.get("partition_zip") or "28150").strip()
            ptarget = (request.form.get("partition_target") or "Pilot").strip()
            try:
                fdays = max(1, min(180, int(request.form.get("max_fresh_days") or 180)))
            except Exception:
                fdays = 180
            entry = {"zip_code": pzip, "target": ptarget, "max_fresh_days": fdays}
            saved_partitions.append(entry)
            t["d1_zip_partitions"] = saved_partitions
            partition_state = {"zip_code": pzip, "target": ptarget, "max_fresh_days": fdays, "saved_count": len(saved_partitions)}
            t["d1_active_partition"] = partition_state
            try:
                st_path = pathlib.Path("data/report_state.json")
                st_data = json.loads(st_path.read_text(encoding="utf-8")) if st_path.exists() else {}
                st_parts = list(st_data.get("zip_partitions") or [])
                st_parts.append(entry)
                st_data["zip_partitions"] = st_parts
                st_path.write_text(json.dumps(st_data, indent=2), encoding="utf-8")
            except Exception:
                pass
            flash_msg = f"Saved single-ZIP partition ({pzip} -> {ptarget}, <= {fdays}d freshness) to database."

    all_zips = ["28150", "28152", "28073", "28086", "28090"]
    adj_recs = _load_adjoining_candidate_records()
    h_map = _d2_hazard_only_counts(all_zips, extra_records=adj_recs)
    b_map = {x["zip"]: x["total_count"] for x in _d2_zip_breakdown(all_zips, min_bank=0, extra_records=adj_recs)}

    zip_totals = []
    for z in all_zips:
        tot = int(b_map.get(z) or 0)
        haz = int(h_map.get(z) or 0)
        con = max(0, tot - haz)
        zip_totals.append({"zip": z, "total_count": tot, "hazard_count": haz, "concern_count": con})

    active_filters = {
        "zip_code": (request.args.get("zip_code") or "").strip(),
        "gate_filter": (request.args.get("gate_filter") or "4gate_sellable").strip(),
        "custom_filter": (request.args.get("custom_filter") or "").strip(),
    }

    h_rows, c_rows = _d2_inventory_counts_for_zips([active_filters["zip_code"]] if active_filters["zip_code"] else all_zips)
    real_candidates = []
    for rec in list(h_rows) + list(c_rows) + [r for r in adj_recs if isinstance(r, dict)]:
        if not isinstance(rec, dict) or rec.get("is_mock") or rec.get("mock") or rec.get("verified") is False:
            continue
        rz = str(rec.get("zip") or rec.get("postal_code") or "").strip()
        if active_filters["zip_code"] and rz != active_filters["zip_code"]:
            continue
        addr = str(rec.get("address") or rec.get("street_address") or rec.get("property_address") or "").strip()
        if not addr:
            continue
        lbl = str(rec.get("investigated_label") or rec.get("label") or "Hazard - Investigated")
        real_candidates.append({
            "address": addr,
            "zip": rz or "28150",
            "flags_display": lbl,
            "gates_display": "Gate 1 OK | Gate 2 OK | Gate 3 OK | Gate 4 OK (Sell-Ready)",
        })

    inspected_lead = None
    if real_candidates:
        if request.args.get("pick_random") == "1":
            inspected_lead = random.choice(real_candidates)
        else:
            inspected_lead = real_candidates[0]

    sel_z = active_filters["zip_code"]
    selected_zip_total = next((x["total_count"] for x in zip_totals if x["zip"] == sel_z), sum(x["total_count"] for x in zip_totals)) if sel_z else sum(x["total_count"] for x in zip_totals)
    filtered_total = selected_zip_total if not active_filters["custom_filter"] else len(real_candidates)
    verified_count = filtered_total + len(custom_flags)

    return render_template(
        "d1_harvest.html",
        tenant=t,
        zip_totals=zip_totals,
        filtered_total=filtered_total,
        selected_zip_total=selected_zip_total,
        verified_count=verified_count,
        active_filters=active_filters,
        custom_filters=custom_filters,
        custom_flags=custom_flags,
        partition_state=partition_state,
        inspected_lead=inspected_lead,
        flash_msg=flash_msg,
    )


@app.route("/d2/buy-leads", methods=["GET", "POST"])
def d2_buy_leads():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))
    city_map = {'28150': 'Shelby', '28152': 'Shelby', '28073': 'Grover', '28086': 'Kings Mountain', '28090': 'Lawndale'}
    all_zips = ["28150", "28152", "28073", "28086", "28090"]
    h_rows, c_rows = _d2_inventory_counts_for_zips(all_zips)
    h_map = {}
    c_map = {}
    for r in h_rows:
        zz = str(r.get("zip") or "").strip()[:5]
        h_map[zz] = h_map.get(zz, 0) + 1
    for r in c_rows:
        zz = str(r.get("zip") or "").strip()[:5]
        c_map[zz] = c_map.get(zz, 0) + 1

    def _mk_row(z):
        haz = int(h_map.get(z) or 0)
        con = int(c_map.get(z) or 0)
        return {"city": city_map.get(z, "Shelby"), "zip": z, "total_count": haz + con, "hazard_count": haz, "concern_count": con}

    shelby_rows = [_mk_row(z) for z in ("28150", "28152")]
    adjoining_rows = [_mk_row(z) for z in ("28073", "28086", "28090")]

    tenant_vitals = vault_state.get("vitals") if "vault_state" in locals() and isinstance(vault_state.get("vitals"), dict) else {}
    job_anchor_addr = (request.args.get("job_address") or request.args.get("anchor_address") or "").strip()
    anchor_addr = job_anchor_addr
    radius_mi = (request.args.get("radius_mi") or "3").strip()
    try:
        r_float = float(radius_mi)
    except Exception:
        r_float = 3.0
    m_zip = re.search(r"\b(28\d{3})\b", anchor_addr)
    a_zip = m_zip.group(1) if m_zip else ""
    a_city = city_map.get(a_zip, "")
    h_keys, c_keys, _ = _anchor_radius_match(anchor_addr, r_float, t) if anchor_addr else ([], [], None)
    a_haz = len(h_keys)
    a_con = len(c_keys)
    a_tot = a_haz + a_con
    anchor_state = {
        "anchor_address": anchor_addr,
        "radius_mi": radius_mi,
        "city": f"{a_city} ({radius_mi} mi)" if a_city else f"{radius_mi} mi",
        "zip": f"{a_zip} Anchor".strip() if a_zip else "Anchor",
        "total_count": a_tot,
        "hazard_count": a_haz,
        "concern_count": a_con,
    }
    vault_state = _d2_vault_state_for_tenant(t)
    if request.method == "POST":
        payload = request.get_json(silent=True) or request.form or {}
        mode = str(payload.get("mode") or "anchor").strip().lower()
        qty = max(1, min(500, int(payload.get("qty") or 10)))
        street = str(payload.get("street") or "").strip()
        city_in = str(payload.get("city") or "").strip()
        state_in = str(payload.get("state") or "NC").strip()
        zip_in = re.sub(r"\D+", "", str(payload.get("zip") or ""))[:5]
        if mode == "zip":
            target_zip = zip_in or "28150"
            row = _mk_row(target_zip)
            haz_cnt = min(qty, row["hazard_count"]) if row["hazard_count"] else qty
            trim_cnt = max(0, qty - haz_cnt)
            item = {
                "id": f"zip-{target_zip}-{int(time.time() * 1000)}",
                "kind": "zip",
                "zip": target_zip,
                "leads": qty,
                "hazard": haz_cnt,
                "trims": trim_cnt,
                "hint_zip": _closest_route_zip(target_zip, city_map.get(target_zip, "")),
            }
        else:
            target_zip = zip_in or a_zip or "28150"
            haz_cnt = max(1, int(round(qty * 0.6)))
            trim_cnt = max(0, qty - haz_cnt)
            item = {
                "id": f"anchor-{target_zip}-{int(time.time() * 1000)}",
                "kind": "anchor",
                "address": street or anchor_addr or "Anchor Address",
                "city": city_in or a_city,
                "state": state_in or "NC",
                "zip": target_zip,
                "leads": qty,
                "hazard": haz_cnt,
                "trims": trim_cnt,
                "hint_zip": _closest_route_zip(target_zip, city_in or a_city),
            }
        billing_eval = _evaluate_d2_cod_billing(qty, t)
        tid = str(t.get("id") or t.get("slug") or t.get("short_name") or "baileys").strip().lower()
        store = _load_vault_store()
        vault_state["items"].append(item)
        rd = vault_state.get("re_drops") or {}
        missed_delta = max(0, int(payload.get("missed_delta") or 0))
        if missed_delta:
            rd["count"] = int(rd.get("count") or 0) + missed_delta
            rd["hint_zip"] = item["hint_zip"]
            vault_state["re_drops"] = rd
        vault_state["sticky_zip"] = item["hint_zip"]
        store[tid] = vault_state
        _save_vault_store(store)
        if request.is_json:
            return jsonify({
                "ok": True,
                "item": item,
                "re_drops": vault_state["re_drops"],
                "sticky_zip": vault_state["sticky_zip"],
                "billing": billing_eval,
            })
        return redirect(url_for("d2_buy_leads"))

    cod_preview = _evaluate_d2_cod_billing(a_tot, t)
    vault_items_newest_first = list(reversed(vault_state.get("items") or []))
    route_zips = [
        {"zip": "28150", "city": "Shelby", "hazard": h_map.get("28150", 0), "trims": c_map.get("28150", 0)},
        {"zip": "28152", "city": "Shelby", "hazard": h_map.get("28152", 0), "trims": c_map.get("28152", 0)},
        {"zip": "28073", "city": "Grover", "hazard": h_map.get("28073", 0), "trims": c_map.get("28073", 0)},
        {"zip": "28086", "city": "Kings Mountain", "hazard": h_map.get("28086", 0), "trims": c_map.get("28086", 0)},
        {"zip": "28090", "city": "Lawndale", "hazard": h_map.get("28090", 0), "trims": c_map.get("28090", 0)},
    ]
    return render_template(
        "d2_buy_leads.html",
        tenant=t,
        anchor_state=anchor_state,
        job_anchor_address=job_anchor_addr,
        tenant_vitals=tenant_vitals,
        shelby_rows=shelby_rows,
        adjoining_rows=adjoining_rows,
        cod_preview=cod_preview,
        vault_items=vault_items_newest_first,
        re_drops=vault_state.get("re_drops") or {"count": 0, "hint_zip": "28150"},
        sticky_zip=vault_state.get("sticky_zip") or "28150",
        route_zips=route_zips,
    )

@app.route("/d2/cancel-preview")
def d2_cancel_preview():
    t = current_tenant()
    if not t:
        return jsonify({"error": "No active tenant"}), 401
    return jsonify(_build_d2_final_settlement(t))



import json as _vault_json
import time
import urllib.parse as _vault_urlparse
import urllib.request as _vault_urlreq

_VAULT_STORE_FILE = Path(__file__).resolve().parent / "data" / "d2_vault_store.json"
_VAULT_DEFAULT_REDROPS = {
    "id": "redrops-main",
    "kind": "redrops",
    "count": 0,
    "hint_zip": "28150",
    "updated_at": "",
}

def _vault_tenant_key(tid):
    raw = str(tid or "baileys").strip().lower()
    cleaned = "".join(ch for ch in raw if ch.isalnum())
    return cleaned or "baileys"

def _vault_default_record(sticky_zip="28150"):
    return {
        "items": [],
        "re_drops": dict(_VAULT_DEFAULT_REDROPS, hint_zip=sticky_zip or "28150"),
        "sticky_zip": sticky_zip or "28150",
        "vitals": {},
    }

def _vault_supabase_cfg():
    if "_supabase_tenant_headers" not in globals():
        return None, None
    endpoint, headers = _supabase_tenant_headers()
    if not endpoint or not headers:
        return None, None
    base = endpoint.split("/rest/v1/")[0] if "/rest/v1/" in endpoint else endpoint.rstrip("/")
    hdrs = dict(headers)
    hdrs["Content-Type"] = "application/json"
    hdrs["Prefer"] = "resolution=merge-duplicates,return=representation"
    return base, hdrs

def _vault_read_file():
    try:
        if _VAULT_STORE_FILE.exists():
            data = _vault_json.loads(_VAULT_STORE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}

def _vault_write_file(data):
    try:
        _VAULT_STORE_FILE.parent.mkdir(parents=True, exist_ok=True)
        _VAULT_STORE_FILE.write_text(_vault_json.dumps(data, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass

def _load_vault_store():
    store = _vault_read_file()
    base, hdrs = _vault_supabase_cfg()
    if not base:
        return store
    table_url = f"{base}/rest/v1/d2_vault_state"
    try:
        req = _vault_urlreq.Request(f"{table_url}?select=*", headers=hdrs, method="GET")
        with _vault_urlreq.urlopen(req, timeout=5) as resp:
            rows = _vault_json.loads(resp.read().decode("utf-8"))
        if isinstance(rows, list):
            for row in rows:
                tkey = _vault_tenant_key(row.get("tenant_key"))
                rec = {
                    "items": row.get("items") if isinstance(row.get("items"), list) else [],
                    "re_drops": row.get("re_drops") if isinstance(row.get("re_drops"), dict) else dict(_VAULT_DEFAULT_REDROPS),
                    "sticky_zip": str(row.get("sticky_zip") or "28150"),
                    "vitals": row.get("vitals") if isinstance(row.get("vitals"), dict) else {},
                }
                store[tkey] = rec
                if tkey == "baileys":
                    store["bailey's"] = rec
    except Exception:
        pass
    return store

def _save_vault_store(data):
    if not isinstance(data, dict):
        return
    _vault_write_file(data)
    base, hdrs = _vault_supabase_cfg()
    if not base:
        return
    table_url = f"{base}/rest/v1/d2_vault_state"
    payload = []
    seen = set()
    for raw_key, rec in data.items():
        if not isinstance(rec, dict):
            continue
        tkey = _vault_tenant_key(raw_key)
        if tkey in seen:
            continue
        seen.add(tkey)
        payload.append({
            "tenant_key": tkey,
            "items": rec.get("items") if isinstance(rec.get("items"), list) else [],
            "re_drops": rec.get("re_drops") if isinstance(rec.get("re_drops"), dict) else dict(_VAULT_DEFAULT_REDROPS),
            "sticky_zip": str(rec.get("sticky_zip") or "28150"),
            "vitals": rec.get("vitals") if isinstance(rec.get("vitals"), dict) else {},
        })
    if not payload:
        return
    try:
        body = _vault_json.dumps(payload).encode("utf-8")
        req = _vault_urlreq.Request(f"{table_url}?on_conflict=tenant_key", data=body, headers=hdrs, method="POST")
        with _vault_urlreq.urlopen(req, timeout=5) as resp:
            resp.read()
    except Exception as exc:
        print(f"[vault_save] supabase upsert failed: {exc}")

def _d2_tenant_reserved_zips(tenant_id):
    tkey = _vault_tenant_key(tenant_id)
    tenants = globals().get("TENANTS") or {}
    t_obj = tenants.get(tenant_id) or tenants.get(tkey) or {}
    raw_zips = []
    for attr in ("reserved_zips", "assigned_zips", "territory_zips", "route_zips", "zips"):
        vals = t_obj.get(attr) if isinstance(t_obj, dict) else None
        if isinstance(vals, (list, tuple, set)):
            raw_zips.extend(str(z).strip()[:5] for z in vals if str(z).strip())
    locked_elsewhere = set()
    if "_all_d2_locked_zips" in globals():
        try:
            locked_elsewhere = set(str(z).strip()[:5] for z in _all_d2_locked_zips(exclude_tenant_id=tkey))
        except Exception:
            locked_elsewhere = set()
    seen = []
    for z in raw_zips:
        if z and z not in locked_elsewhere and z not in seen:
            seen.append(z)
    return seen

def _d2_fetch_db_leads(tenant_id, zips):
    tkey = _vault_tenant_key(tenant_id)
    z_list = [str(z).strip()[:5] for z in (zips or []) if str(z).strip()]
    if not z_list:
        return [], []
    base, hdrs = _vault_supabase_cfg()
    if not base:
        return None, None
    in_vals = ",".join(f'"{z}"' for z in z_list)
    q = (
        f"{base}/rest/v1/d2_leads"
        f"?tenant_key=eq.{_vault_urlparse.quote(tkey)}"
        f"&zip=in.({_vault_urlparse.quote(in_vals)})"
        f"&select=id,zip,kind,address,city,state,raw"
    )
    try:
        req = _vault_urlreq.Request(q, headers=hdrs, method="GET")
        with _vault_urlreq.urlopen(req, timeout=5) as resp:
            rows = _vault_json.loads(resp.read().decode("utf-8"))
        if not isinstance(rows, list):
            return None, None
        h_rows = [r for r in rows if r.get("kind") == "hazard"]
        c_rows = [r for r in rows if r.get("kind") == "trim"]
        return h_rows, c_rows
    except Exception:
        return None, None

def _d2_tenant_vitals_and_counts(tenant_id, zips=None):
    tkey = _vault_tenant_key(tenant_id)
    reserved_zips = _d2_tenant_reserved_zips(tkey)
    active_zips = [str(z).strip()[:5] for z in (zips if zips is not None else reserved_zips) if str(z).strip()]
    active_zips = [z for z in active_zips if z in set(reserved_zips)] if zips is None else active_zips

    h_rows, c_rows = _d2_fetch_db_leads(tkey, active_zips)
    if h_rows is None or c_rows is None:
        if "_d2_inventory_counts_for_zips" in globals() and active_zips:
            try:
                h_rows, c_rows = _d2_inventory_counts_for_zips(active_zips)
            except Exception:
                h_rows, c_rows = [], []
        else:
            h_rows, c_rows = [], []

    store = _load_vault_store()
    rec = store.get(tkey) or store.get(tenant_id) or _vault_default_record()
    stored_vitals = rec.get("vitals") if isinstance(rec.get("vitals"), dict) else {}

    vitals = {
        **stored_vitals,
        "tenant_key": tkey,
        "reserved_zips": reserved_zips,
        "active_zips": active_zips,
        "hazard_count": len(h_rows),
        "trim_count": len(c_rows),
        "total_leads": len(h_rows) + len(c_rows),
        "vault_items_count": len(rec.get("items") or []),
        "re_drops_count": int((rec.get("re_drops") or {}).get("count") or 0),
        "sticky_zip": rec.get("sticky_zip") or (reserved_zips[0] if reserved_zips else "28150"),
    }
    return vitals, h_rows, c_rows

def _load_vault_store():
    try:
        if _VAULT_STORE_FILE.exists():
            data = _vault_json.loads(_VAULT_STORE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}

def _save_vault_store(data):
    try:
        _VAULT_STORE_FILE.parent.mkdir(parents=True, exist_ok=True)
        _VAULT_STORE_FILE.write_text(_vault_json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass

def _closest_route_zip(zip_code: str, city_name: str = "") -> str:
    z = re.sub(r"\D+", "", str(zip_code or ""))[:5]
    if z in _ROUTE_PROXIMITY_MAP:
        return z
    c = (city_name or "").strip().lower()
    if "grover" in c:
        return "28073"
    if "kings" in c or "mountain" in c:
        return "28086"
    if "lawndale" in c:
        return "28090"
    if z.startswith("281"):
        return "28152" if z.endswith("2") else "28150"
    return "28150"

def _d2_vault_state_for_tenant(tenant_obj: dict) -> dict:
    tid = str(tenant_obj.get("id") or tenant_obj.get("slug") or tenant_obj.get("short_name") or "baileys").strip().lower()
    store = _load_vault_store()
    entry = store.get(tid)
    if not isinstance(entry, dict):
        entry = {
            "items": [],
            "re_drops": {"id": "redrops-main", "kind": "redrops", "count": 0, "hint_zip": "28150", "updated_at": ""},
            "sticky_zip": "28150",
        }
        store[tid] = entry
        _save_vault_store(store)
    entry.setdefault("items", [])
    entry.setdefault("re_drops", {"id": "redrops-main", "kind": "redrops", "count": 0, "hint_zip": "28150", "updated_at": ""})
    entry.setdefault("sticky_zip", "28150")
    return entry

def _parse_appt_sort_key(time_str):
    s = str(time_str or "").strip().upper()
    m = re.match(r'^(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?$', s)
    if not m:
        return (99, 99, s)
    hr = int(m.group(1))
    mn = int(m.group(2) or 0)
    ampm = m.group(3)
    if ampm == "PM" and hr != 12:
        hr += 12
    elif ampm == "AM" and hr == 12:
        hr = 0
    return (hr, mn, s)


@app.route("/d2/d5-stage", methods=["GET", "POST"])
def d2_d5_stage():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))
    flash_msg = None
    d5_state = t.setdefault("d5_state", {"appointments": [], "current_index": 0})
    appts = [
        _enrich_canopy_merge_context(a) if isinstance(a, dict) else a
        for a in (d5_state.get("appointments") or [])
    ]
    routes = t.setdefault("staged_routes", [])

    appts.sort(key=lambda a: _parse_appt_sort_key(a.get("time")))
    d5_state["appointments"] = appts

    if request.method == "POST":
        act = (request.form.get("action") or "").strip()
        if act in ("add_d5_appt", "add_custom_appt"):
            addr = (request.form.get("custom_address") or request.form.get("address") or "").strip() or f"Appointment #{len(appts) + 1}"
            tm = (request.form.get("custom_time") or request.form.get("appt_time") or "02:00 PM").strip()
            ho = (request.form.get("custom_homeowner") or request.form.get("homeowner") or "Homeowner").strip()
            appts.append({
                "address": addr,
                "time": tm,
                "homeowner": ho,
                "outcome": "Scheduled",
                "completed": False,
            })
            appts.sort(key=lambda a: _parse_appt_sort_key(a.get("time")))
            d5_state["appointments"] = appts
            flash_msg = f"Added appointment at {addr} ({tm}) to closed route."
        elif act == "assign_inspector_run":
            insp_label = _next_role_label(routes, "D5", request.form.get("inspector_name") or "")
            pending_appts = [a for a in appts if not a.get("completed")]
            pending_cnt = len(pending_appts)
            used_pins = {str(r.get("pin") or "") for r in routes if isinstance(r, dict)}
            pin_val = next((f"{n:04d}" for n in range(4100, 9999) if f"{n:04d}" not in used_pins), "4821")
            timing_now = _estimate_route_timing(pending_cnt, is_inspector=True)
            routes.append({
                "role": "D5",
                "label": insp_label,
                "territory": f"Closed Route ({pending_cnt} appts)",
                "staged_count": pending_cnt,
                "sold": 0,
                "callbacks": 0,
                "resets": 0,
                "pin": pin_val,
                "pin_locked": True,
                "drive_time": timing_now["drive_label"],
                "total_time": timing_now["total_label"],
                "status": "PIN Issued · Locked",
            })
            flash_msg = f"Assigned {insp_label} to {pending_cnt} appointments · Issued PIN {pin_val} & locked route."

    pending_appts = [a for a in appts if not a.get("completed")]
    timing = _estimate_route_timing(len(pending_appts), is_inspector=True)
    d5_routes = [r for r in routes if isinstance(r, dict) and r.get("role") == "D5"]
    return render_template(
        "d2_d5_stage.html",
        tenant=t,
        appointments=appts,
        pending_count=len(pending_appts),
        timing=timing,
        d5_routes=d5_routes,
        flash_msg=flash_msg,
    )


@app.route("/d2/d5-live", methods=["GET", "POST"])
def d2_d5_live():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))
    flash_msg = None
    d5_state = t.setdefault("d5_state", {"appointments": [], "current_index": 0, "driving_to_next_sec": 0, "total_driving_sec": 0, "talk_time_sec": 0})
    appts = list(d5_state.get("appointments") or [])
    if request.method == "POST":
        act = (request.form.get("action") or "").strip()
        if act == "add_custom_appt":
            addr = (request.form.get("custom_address") or "").strip()
            tm = (request.form.get("custom_time") or "02:00 PM").strip()
            ho = (request.form.get("custom_homeowner") or "Homeowner").strip()
            if addr:
                appts.append(_enrich_canopy_merge_context({"address": addr, "time": tm, "homeowner": ho, "outcome": "Scheduled", "completed": False}))
                d5_state["appointments"] = appts
                routes = t.setdefault("staged_routes", [])
                routes.append({
                    "role": "D5",
                    "label": f"D5 Inspector — {ho}",
                    "territory": f"{addr} ({tm})",
                    "total_count": len(appts),
                    "hazard_count": len(appts),
                    "concern_count": 0,
                    "status": "Scheduled",
                })
                flash_msg = f"Added D5 appointment at {addr} ({tm})."
        elif act == "add_adhoc":
            addr = (request.form.get("adhoc_address") or "").strip()
            if addr:
                appts.append(_enrich_canopy_merge_context({"address": addr, "time": "Ad Hoc", "homeowner": "Ad Hoc Stop", "outcome": "Ad Hoc", "completed": False, "is_adhoc": True}))
                d5_state["appointments"] = appts
                flash_msg = f"Added ad-hoc D5 inspection at {addr}."
        elif act == "next_appt" and appts:
            d5_state["current_index"] = (int(d5_state.get("current_index") or 0) + 1) % len(appts)
        elif act == "prev_appt" and appts:
            d5_state["current_index"] = (int(d5_state.get("current_index") or 0) - 1) % len(appts)
        elif act in ("missed_appt", "callback_appt", "pitched_appt", "sold_appt") and appts:
            cur_i = int(d5_state.get("current_index") or 0) % len(appts)
            was_done = bool(appts[cur_i].get("completed"))
            appts[cur_i]["completed"] = True
            appts[cur_i]["outcome"] = act.replace("_appt", "").title()
            d5_state["appointments"] = appts
            d5_routes = [r for r in (t.get("staged_routes") or []) if isinstance(r, dict) and r.get("role") == "D5"]
            if d5_routes and not was_done:
                d5_routes[0]["staged_count"] = max(0, int(d5_routes[0].get("staged_count", 0) or 0) - 1)
                if act == "sold_appt":
                    d5_routes[0]["sold"] = int(d5_routes[0].get("sold", 0) or 0) + 1
                elif act == "callback_appt":
                    d5_routes[0]["callbacks"] = int(d5_routes[0].get("callbacks", 0) or 0) + 1
                elif act == "missed_appt":
                    d5_routes[0]["resets"] = int(d5_routes[0].get("resets", 0) or 0) + 1
            flash_msg = f"Logged {appts[cur_i]['outcome']}."

    cur_i = int(d5_state.get("current_index") or 0)
    cur_appt = appts[cur_i % len(appts)] if appts else None
    done_cnt = sum(1 for a in appts if isinstance(a, dict) and a.get("completed"))
    return render_template(
        "d2_d5_live.html",
        tenant=t,
        d5=d5_state,
        appts=appts,
        cur_appt=cur_appt,
        completed_count=done_cnt,
        booked_slots=[],
        fmt_duration=lambda s: f"{int(s or 0)//60}m {int(s or 0)%60:02d}s",
        flash_msg=flash_msg,
    )


@app.route("/d2/stage", methods=["GET", "POST"])
def d2_stage():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))

    def _safe_int(val, default=0):
        try:
            return int(val)
        except (TypeError, ValueError):
            return default

    flash_msg = None
    if request.method == "POST":
        act = (request.form.get("action") or "").strip()
        routes = t.setdefault("staged_routes", [])
        zcode = (request.form.get("zip_code") or request.args.get("zip") or "28150").strip()
        city = (request.form.get("city") or request.args.get("city") or "Shelby").strip()
        r_mi = (request.form.get("radius_mi") or request.args.get("radius_mi") or "").strip()
        terr = f"{city} ({zcode})" + (f" · {r_mi} mi" if r_mi else "")
        if act == "assign_d3_route":
            op_label = _next_role_label(routes, "D3", request.form.get("canvasser_name") or "")
            qty = max(1, _safe_int(request.form.get("lead_qty") or request.form.get("total_count"), 10))
            entry = {
                "role": "D3",
                "label": op_label,
                "territory": terr,
                "lead_qty": qty,
                "remaining_drops": qty,
                "appointments_set": 0,
                "callbacks": 0,
                "total_count": _safe_int(request.form.get("total_count"), qty),
                "hazard_count": _safe_int(request.form.get("hazard_count"), 0),
                "concern_count": _safe_int(request.form.get("concern_count"), 0),
                "pin_locked": True,
                "status": "PIN Issued · Locked",
            }
            pin_val = _ensure_route_pin(entry, default_pin="1811")
            routes.append(entry)
            flash_msg = f"Issued PIN {pin_val} & locked route for {op_label} ({qty} drops in {terr})."
        elif act == "assign_d5_inspector":
            op_label = _next_role_label(routes, "D5", request.form.get("inspector_name") or "")
            d5_state = t.setdefault("d5_state", {"appointments": [], "current_index": 0})
            appts_list = list(d5_state.get("appointments") or [])
            default_staged = sum(1 for a in appts_list if isinstance(a, dict) and not a.get("completed"))
            staged_qty = max(0, _safe_int(request.form.get("staged_qty"), default_staged))
            entry = {
                "role": "D5",
                "label": op_label,
                "territory": terr,
                "staged_count": staged_qty,
                "sold": 0,
                "callbacks": 0,
                "resets": 0,
                "pin_locked": True,
                "status": "PIN Issued · Locked",
            }
            pin_val = _ensure_route_pin(entry, default_pin="2505")
            routes.append(entry)
            flash_msg = f"Issued PIN {pin_val} & locked queue for {op_label} ({staged_qty} staged in {terr})."

    scope = (request.args.get("scope") or request.form.get("scope_type") or "zip").strip()
    zcode = (request.args.get("zip") or request.form.get("zip_code") or "28150").strip()
    city = (request.args.get("city") or request.form.get("city") or "Shelby").strip()
    anchor_addr = (request.args.get("anchor_address") or request.form.get("anchor_address") or "").strip()
    r_mi = (request.args.get("radius_mi") or request.form.get("radius_mi") or "").strip()
    tot = _safe_int(request.args.get("total") or request.form.get("total_count"), 0)
    haz = _safe_int(request.args.get("hazard") or request.form.get("hazard_count"), 0)
    con = _safe_int(request.args.get("concern") or request.form.get("concern_count"), 0)

    stage_scope = {
        "scope_type": scope,
        "city": city,
        "zip": zcode,
        "anchor_address": anchor_addr,
        "radius_mi": r_mi,
        "total_count": tot,
        "hazard_count": haz,
        "concern_count": con,
    }
    staged_pins = []
    try:
        inv_res = _d2_inventory_counts_for_zips([zcode])
        h_rows, c_rows = inv_res if isinstance(inv_res, tuple) and len(inv_res) == 2 else ([], [])
        adj_rows = [
            r for r in _load_adjoining_candidate_records()
            if isinstance(r, dict) and str(r.get("zip") or r.get("postal_code") or "").strip() == zcode
        ]
        seen_p = set()
        for rec in list(h_rows if isinstance(h_rows, (list, tuple)) else []) + adj_rows:
            if not isinstance(rec, dict):
                continue
            addr = str(rec.get("address") or rec.get("street_address") or rec.get("property_address") or "").strip()
            if not addr or addr.lower() in seen_p:
                continue
            seen_p.add(addr.lower())
            staged_pins.append({
                "address": addr,
                "zip": zcode,
                "tag": str(rec.get("investigated_label") or rec.get("label") or "Hazard - Investigated"),
                "phone": str(rec.get("phone") or rec.get("phone_number") or "").strip(),
            })
        for rec in list(c_rows if isinstance(c_rows, (list, tuple)) else []):
            if not isinstance(rec, dict):
                continue
            addr = str(rec.get("address") or rec.get("street_address") or rec.get("property_address") or "").strip()
            if not addr or addr.lower() in seen_p:
                continue
            seen_p.add(addr.lower())
            staged_pins.append({
                "address": addr,
                "zip": zcode,
                "tag": str(rec.get("investigated_label") or rec.get("label") or "Concern - Investigated"),
                "phone": str(rec.get("phone") or rec.get("phone_number") or "").strip(),
            })
    except Exception:
        pass
    return render_template("d2_stage_pins.html", tenant=t, stage_scope=stage_scope, staged_pins=staged_pins, flash_msg=flash_msg)

@app.route("/d6/preview-routing/<slug>")
def d6_preview_routing(slug):
    tenants_obj = TENANTS if "TENANTS" in globals() and isinstance(TENANTS, dict) else {}
    t = tenants_obj.get(slug)
    if not isinstance(t, dict):
        t = next((v for v in tenants_obj.values() if isinstance(v, dict) and v.get("slug") == slug), None)
    if not isinstance(t, dict):
        t = {
            "name": slug or "Preview Board",
            "slug": slug or "preview",
            "is_founding_partner": False,
            "requires_stripe": False,
            "payment_channel": "none",
            "staged_routes": [
                {"role": "D5", "label": "Inspector", "territory": "28150", "spread_hours": 1.0, "appointments": []},
                {"role": "D5", "label": "Inspector #2", "territory": "28150", "spread_hours": 1.5, "appointments": []},
            ],
        }
    stage_zip = (t.get("zip") or (t.get("zips")[0] if isinstance(t.get("zips"), list) and t.get("zips") else "28150"))
    staged_pins = list(t.get("staged_pins") or [])
    if not staged_pins:
        staged_pins = [
            {"address": "412 Oak Ridge Dr", "zip": stage_zip, "tag": "Preview - Canopy Clearance", "phone": ""},
            {"address": "108 Pinecrest Ln", "zip": stage_zip, "tag": "Preview - Hazard Limb", "phone": ""},
        ]
    stage_scope = {
        "scope_type": "zip",
        "city": t.get("city") or "Shelby",
        "zip": stage_zip,
        "anchor_address": "",
        "radius_mi": "",
        "mode": "d6_preview",
        "total_count": len(staged_pins),
        "hazard_count": 0,
        "concern_count": 0,
    }
    flash_msg = "D6 Read-Only Routing Preview (no purchase or billing side effects)."
    return render_template("d2_stage_pins.html", tenant=t, stage_scope=stage_scope, staged_pins=staged_pins, flash_msg=flash_msg)

def _get_d7_access(tenant: dict) -> dict:
    perms = dict(DEFAULT_D7_PERMISSIONS) if "DEFAULT_D7_PERMISSIONS" in globals() else {
        "can_followup": True,
        "can_buy_leads": False,
        "can_route": False,
        "can_assign_crews": False,
    }
    raw = tenant.get("d7_access") if isinstance(tenant, dict) else {}
    raw = raw if isinstance(raw, dict) else {}
    raw_perms = raw.get("permissions") if isinstance(raw.get("permissions"), dict) else {}
    for k in list(perms.keys()):
        if k in raw_perms:
            perms[k] = bool(raw_perms[k])
    return {
        "blocked": bool(raw.get("blocked", False)),
        "permissions": perms,
        "updated_by": str(raw.get("updated_by") or "system"),
        "updated_at": str(raw.get("updated_at") or ""),
    }

@app.route("/d2/d7-access", methods=["POST"])
def d2_update_d7_access():
    from datetime import datetime, timezone
    payload = request.get_json(silent=True) if request.is_json else request.form
    slug = str((payload.get("slug") if payload else "") or "").strip()
    tenants_obj = TENANTS if "TENANTS" in globals() and isinstance(TENANTS, dict) else {}
    t = tenants_obj.get(slug) or next((v for v in tenants_obj.values() if isinstance(v, dict) and v.get("slug") == slug), None)
    if not isinstance(t, dict):
        return jsonify({"ok": False, "error": "tenant_not_found"}), 404
    cur = _get_d7_access(t)
    blocked_val = payload.get("blocked")
    if isinstance(blocked_val, str):
        cur["blocked"] = blocked_val.lower() in ("1", "true", "yes", "on")
    elif isinstance(blocked_val, bool):
        cur["blocked"] = blocked_val
    for k in cur["permissions"]:
        if k in payload:
            v = payload[k]
            cur["permissions"][k] = (v.lower() in ("1", "true", "yes", "on")) if isinstance(v, str) else bool(v)
    cur["updated_by"] = "D2"
    cur["updated_at"] = datetime.now(timezone.utc).isoformat()
    t["d7_access"] = cur
    return jsonify({"ok": True, "slug": slug, "d7_access": cur})

@app.route("/api/d6/d7-live/<slug>")
def api_d6_d7_live(slug):
    tenants_obj = TENANTS if "TENANTS" in globals() and isinstance(TENANTS, dict) else {}
    t = tenants_obj.get(slug) or next((v for v in tenants_obj.values() if isinstance(v, dict) and v.get("slug") == slug), None)
    if not isinstance(t, dict):
        return jsonify({"ok": False, "error": "tenant_not_found"}), 404
    sb = t.get("scoreboard") if isinstance(t.get("scoreboard"), dict) else {}
    desk = t.get("desk_stats") if isinstance(t.get("desk_stats"), dict) else {}
    return jsonify({
        "ok": True,
        "slug": slug,
        "d7_access": _get_d7_access(t),
        "totals": {
            "calls": int(desk.get("calls", sb.get("calls", 0)) or 0),
            "callbacks": int(desk.get("callbacks", sb.get("callbacks_set", 0)) or 0),
            "appointments_set": int(desk.get("appointments_set", sb.get("appointments_set", 0)) or 0),
            "sold": int(desk.get("sold", sb.get("sold", 0)) or 0),
        },
    })



def _haversine_miles(lat1, lon1, lat2, lon2):
    r_mi = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r_mi * math.asin(min(1.0, math.sqrt(a)))


def _anchor_radius_match(anchor_text, radius_mi, tenant):
    q = (anchor_text or "").strip().lower()
    claimed = set(tenant.get("claimed_lead_keys") or [])
    h_matches, c_matches = [], []
    if not q:
        return h_matches, c_matches, None
    all_zips = ["28150", "28151", "28152", "28073", "28086", "28090"]
    h_rows, c_rows = _d2_inventory_counts_for_zips(all_zips)
    adj_rows = _load_adjoining_candidate_records()
    pool = [r for r in (list(h_rows) + list(c_rows) + list(adj_rows or [])) if _is_verified_sellable_lead(r)]
    anchor_pt = None
    for r in pool:
        addr = str(r.get("address") or r.get("street_address") or r.get("property_address") or "").lower()
        if q in addr and r.get("lat") is not None and r.get("lon") is not None:
            try:
                anchor_pt = (float(r["lat"]), float(r["lon"]))
                break
            except Exception:
                pass
    for r in pool:
        k = (str(r.get("id") or r.get("lead_id") or r.get("parcel_id") or ""), " ".join(str(r.get("address") or r.get("street_address") or r.get("property_address") or "").strip().lower().split()))
        if k in claimed:
            continue
        addr = str(r.get("address") or r.get("street_address") or r.get("property_address") or "").lower()
        in_range = False
        if anchor_pt and r.get("lat") is not None and r.get("lon") is not None:
            try:
                in_range = _haversine_miles(anchor_pt[0], anchor_pt[1], float(r["lat"]), float(r["lon"])) <= float(radius_mi)
            except Exception:
                in_range = q in addr
        else:
            tokens = [tok for tok in q.replace(",", " ").split() if len(tok) >= 3]
            in_range = bool(tokens) and any(tok in addr for tok in tokens[:2])
        if not in_range:
            continue
        cf = r.get("tree_of_concerns_flags") or r.get("concern_flags") or []
        lbl = " ".join(str(r.get(x) or "").strip().lower() for x in ("category", "lead_type", "status", "label", "risk_label", "tier_label", "investigated_label") if r.get(x))
        if cf or r.get("concern_only") or "concern" in lbl:
            c_matches.append(k)
        else:
            h_matches.append(k)
    return h_matches, c_matches, anchor_pt


def _apply_anchor_radius_deduction(tenant, anchor_address, radius_mi, claim=True):
    can_rx, _ = _tenant_can_receive_leads(tenant)
    if claim and not can_rx:
        return 0, 0, None
    h_keys, c_keys, anchor_pt = _anchor_radius_match(anchor_address, radius_mi, tenant)
    matched_all = list(h_keys) + list(c_keys)
    if claim and matched_all:
        claimed = set(tenant.get("claimed_lead_keys") or [])
        tier = str(tenant.get("tier") or "Pilot").strip().lower()
        billing = str(tenant.get("billing_status") or "").strip().lower()
        if tier not in ("member", "pre-release partner", "founding partner", "founding pre-release partner", "demo") and billing != "paid":
            cap = int(tenant.get("trial_lead_cap") or DEFAULT_PILOT_TRIAL_LEADS)
            remaining = max(0, cap - len(claimed))
            matched_all = matched_all[:remaining]
            h_set = set(h_keys)
            h_keys = [k for k in matched_all if k in h_set]
            c_keys = [k for k in matched_all if k not in h_set]
        claimed.update(matched_all)
        tenant["claimed_lead_keys"] = list(claimed)
    return len(h_keys), len(c_keys), anchor_pt


def _deduct_zip_hazard_leads_on_buy(tenant, zip_code, qty):
    zc = str(zip_code or "").strip()
    n = max(0, int(qty or 0))
    tid_self = str(tenant.get("id") or tenant.get("slug") or "").strip().lower()
    if not zc or n <= 0 or zc in _all_d2_locked_zips(exclude_tenant_id=tid_self):
        return 0
    can_rx, _ = _tenant_can_receive_leads(tenant)
    if not can_rx:
        return 0
    claimed = set(tenant.get("claimed_lead_keys") or [])
    tier = str(tenant.get("tier") or "Pilot").strip().lower()
    billing = str(tenant.get("billing_status") or "").strip().lower()
    if tier not in ("member", "pre-release partner", "founding partner", "founding pre-release partner", "demo") and billing != "paid":
        cap = int(tenant.get("trial_lead_cap") or DEFAULT_PILOT_TRIAL_LEADS)
        n = min(n, max(0, cap - len(claimed)))
        if n <= 0:
            return 0
    h_rows, c_rows = _d2_inventory_counts_for_zips([zc])
    c_keys = {
        (str(r.get("id") or r.get("lead_id") or r.get("parcel_id") or ""), " ".join(str(r.get("address") or r.get("street_address") or r.get("property_address") or "").strip().lower().split()))
        for r in c_rows
    }
    added = 0
    for r in h_rows:
        k = (str(r.get("id") or r.get("lead_id") or r.get("parcel_id") or ""), " ".join(str(r.get("address") or r.get("street_address") or r.get("property_address") or "").strip().lower().split()))
        if k not in c_keys and k not in claimed:
            claimed.add(k)
            added += 1
            if added >= n:
                break
    adj_recs = _load_adjoining_candidate_records()
    if added < n:
        for rec in (adj_recs or []):
            if not isinstance(rec, dict) or rec.get("is_mock") or rec.get("mock") or rec.get("verified") is False:
                continue
            if str(rec.get("zip") or rec.get("postal_code") or "").strip() != zc:
                continue
            k = (str(rec.get("id") or rec.get("lead_id") or rec.get("parcel_id") or ""), " ".join(str(rec.get("address") or rec.get("street_address") or rec.get("property_address") or "").strip().lower().split()))
            if k in claimed:
                continue
            cf = rec.get("tree_of_concerns_flags") or rec.get("concern_flags") or []
            lbl = " ".join(str(rec.get(x) or "").strip().lower() for x in ("category", "lead_type", "status", "label", "risk_label", "tier_label", "investigated_label") if rec.get(x))
            is_c = bool(cf or rec.get("concern_only") or rec.get("concern_flag") or rec.get("tree_of_concern") or rec.get("has_tree_of_concern") or "concern" in lbl)
            if is_c:
                continue
            hf = rec.get("hazard_flags") or rec.get("hazard_tree_flags") or []
            if hf or rec.get("hazard") or rec.get("hazard_tree") or rec.get("has_hazard_tree") or "hazard" in lbl:
                claimed.add(k)
                added += 1
                if added >= n:
                    break
    tenant["claimed_lead_keys"] = list(claimed)
    return added



@app.route("/d6/switchboard", methods=["GET", "POST"])
def d6_switchboard():
    if not (session.get("role") == "admin" or session.get("admin_logged_in")):
        return redirect(url_for("login"))
    raw_mode = (request.args.get("mode") or "live").strip().lower()
    dial_mode = "auto" if raw_mode == "auto" else "single"
    q_str = (request.args.get("q") or "").strip()
    t = current_tenant() or {}
    matched = []
    if q_str:
        ql = q_str.lower()
        for k, v in (TENANTS or {}).items():
            if isinstance(v, dict) and (
                ql in str(v.get("short_name") or "").lower()
                or ql in str(v.get("company_legal_name") or "").lower()
                or ql in str(k).lower()
            ):
                matched.append(v)
    sel_key = (request.args.get("tenant") or "").strip()
    sel_t = TENANTS.get(sel_key) if sel_key in (TENANTS or {}) else (matched[0] if matched else None)
    bcast_buf = len((t or {}).get("broadcaster_buffer") or [])
    return render_template(
        "d6_switchboard.html",
        page_title="Auto Dialer" if dial_mode == "auto" else "Live Dialer",
        active_tenant=t,
        mode=raw_mode,
        dial_mode=dial_mode,
        q=q_str,
        matched_tenants=matched,
        selected_tenant=sel_t,
        broadcaster_buffer_count=bcast_buf,
        bcast_policy={"callback_skip_threshold": int((t or {}).get("callback_skip_threshold") or 5)},
    )


@app.route("/d6/broadcaster", methods=["GET", "POST"])
def d6_broadcaster():
    if not (session.get("role") == "admin" or session.get("admin_logged_in")):
        return redirect(url_for("login"))
    t = current_tenant() or {}
    cfg = dict(t.get("broadcaster_cfg") or {})
    cfg.setdefault("baro_rule", "rising_post_storm")
    cfg.setdefault("active", False)
    cfg.setdefault("message", "")
    return render_template("d6_broadcaster.html", page_title="Broadcaster", active_tenant=t, broadcaster_cfg=cfg)


@app.route("/d6/global-reports", methods=["GET"])
def d6_global_reports():
    if not (session.get("role") == "admin" or session.get("admin_logged_in")):
        return redirect(url_for("login"))
    t = current_tenant() or {}
    cat = (request.args.get("cat") or "overview").strip()
    q_filter = (request.args.get("q") or request.args.get("filter") or "").strip()
    ql = q_filter.lower()
    matched_rows = []
    for tid_k, tv in (TENANTS or {}).items():
        if not isinstance(tv, dict):
            continue
        label = str(tv.get("short_name") or tv.get("company_legal_name") or tid_k)
        zips_s = ", ".join(tv.get("zips") or tv.get("assigned_zips") or [])
        city_s = str(tv.get("city") or "")
        if not ql or ql in label.lower() or ql in tid_k.lower() or ql in zips_s.lower() or ql in city_s.lower():
            matched_rows.append({"tenant": label, "zip": zips_s or "-", "city": city_s or "-"})
    active_cat = {
        "key": cat,
        "label": cat.replace("-", " ").title(),
        "placeholder": "Filter by ZIP, city, or tenant...",
        "columns": ["Tenant", "ZIPs", "City"],
        "rows": matched_rows,
    }
    return render_template(
        "d6_global_reports.html",
        page_title="Global Reports",
        active_tenant=t,
        active_cat=active_cat,
        categories=[active_cat],
        rows=matched_rows,
        q=q_filter,
    )


@app.route("/d6/publications", methods=["GET"])
def publications_page():
    if not (session.get("role") == "admin" or session.get("admin_logged_in")):
        return redirect(url_for("login"))
    t = current_tenant() or {}
    publications_list = [
        dict(v, id=v.get('id', k), public_title=public_publication_title(k, v))
        for k, v in PUBLICATION_TEMPLATES.items()
    ]
    return render_template(
        "publications.html",
        publications_list=publications_list,
        page_title="Publications",
        active_tenant=t,
        templates=PUBLICATION_TEMPLATES,
        active_template=next(iter(PUBLICATION_TEMPLATES.values()), {}),
    )


@app.route("/d6/publications/download/<pub_id>")
def publications_download(pub_id):
    if not (session.get("role") == "admin" or session.get("admin_logged_in")):
        return redirect(url_for("login"))

    normalized_pub_id = (pub_id or "").strip().lower().replace("-", "_")
    if normalized_pub_id == "trees_of_concern":
        return ("Retired publication: trees_of_concern has been merged into hazard_analysis.", 410)
    if normalized_pub_id not in ("letter", "hazard"):
        return redirect(url_for("publications_page"))

    store = globals().get("PUBLICATION_TEMPLATES") or {}
    pub = store.get(pub_id) or {}
    tpl_body = pub.get("body") or ""
    tenant_id = (request.args.get("tenant_id") or "").strip()
    vitals_fn = globals().get("_build_publication_vitals_context")
    ctx = vitals_fn(tenant_id) if callable(vitals_fn) else {
        "homeowner_name": "Homeowner",
        "property_address": "Property on file",
        "d2_business_name": (pub.get("d2_business_name") or "Authorized D2 Partner"),
        "d2_years_in_business": "10+",
        "d2_credentials": "Licensed & Insured",
        "d2_phone": "(800) 555-0199",
    }

    letter_mode = (request.args.get("letter_mode") or "hazard_analysis").strip().lower()
    if letter_mode not in ("hazard_analysis", "drop_packet"):
        letter_mode = "hazard_analysis"

    safe_title = public_publication_title(pub_id, pub)
    mode_note = (
        "physical canopy packet drop queued for your address"
        if letter_mode == "drop_packet"
        else "hazard and canopy screening summary"
    )
    ctx.setdefault("publication_title", safe_title)
    ctx.setdefault("letter_mode", letter_mode)
    ctx.setdefault("letter_mode_note", mode_note)

    rendered = f"Title: {safe_title}\nMode: {letter_mode}\n\n" + tpl_body
    for k, v in ctx.items():
        rendered = rendered.replace("{{" + k + "}}", str(v))
        rendered = rendered.replace("{{ " + k + " }}", str(v))

    filename = (
        "D2_Letter_to_Homeowner.txt"
        if pub_id == "letter"
        else "Canopy_Command_Hazard_Analysis.txt"
    )
    return Response(
        rendered,
        mimetype="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )



@app.route("/d2/board/<tenant_slug>", methods=["GET"])
def d2_board_slug(tenant_slug):
    t = TENANTS.get(tenant_slug) or current_tenant()
    if not t:
        return redirect(url_for("login"))
    session["tenant_id"] = tenant_slug
    return redirect(url_for("d2_home"))


@app.route("/d2/reports", methods=["GET"])
def d2_reports():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))
    d7_st = _d7_ensure_state(t)
    return render_template("d2_reports.html", tenant=t, d7_report_stats=d7_st)


@app.route("/d2/account", methods=["GET", "POST"])
def d2_account():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))
    _d7_ensure_state(t)
    flash_msg = None
    if request.method == "POST":
        act = (request.form.get("action") or "").strip()
        if act == "add_d7_user":
            uname = (request.form.get("d7_username") or "").strip()
            pwd = (request.form.get("d7_password") or "").strip()
            if uname and pwd:
                users = [u for u in (t.get("d7_users") or []) if u.get("username") != uname]
                users.append({"username": uname, "password": pwd, "locked_out": False})
                t["d7_users"] = users
                flash_msg = f"Added D7 user '{uname}'."
        elif act == "toggle_d7_lockout":
            uname = (request.form.get("d7_username") or "").strip()
            for u in (t.get("d7_users") or []):
                if u.get("username") == uname:
                    u["locked_out"] = not bool(u.get("locked_out"))
                    flash_msg = f"D7 user '{uname}' is now {'Locked Out' if u['locked_out'] else 'Active'}."
        elif act == "save_sms_copy_settings":
            allowed = ("confirmed", "missed", "reset")
            selected = [k for k in request.form.getlist("copy_triggers") if k in allowed]
            copy_phone = (request.form.get("copy_phone") or "").strip()
            t["sms_copy_settings"] = {
                "enabled_triggers": selected,
                "copy_phone": copy_phone,
                "ordered": bool(selected and copy_phone),
            }
            if selected and copy_phone:
                flash_msg = f"Saved SMS copy order ({', '.join(selected)}) -> {copy_phone}."
            elif selected and not copy_phone:
                flash_msg = "Selected triggers saved — enter a copy phone number to activate delivery."
            else:
                flash_msg = "SMS copy delivery disabled (no triggers selected)."
    sms_triggers = (PUBLICATION_TEMPLATES.get("sms") or {}).get("triggers") or {}
    sms_copy_settings = t.get("sms_copy_settings") or {
        "enabled_triggers": [],
        "copy_phone": "",
        "ordered": False,
    }
    return render_template(
        "d2_account.html",
        tenant=t,
        flash_msg=flash_msg,
        sms_triggers=sms_triggers,
        sms_copy_settings=sms_copy_settings,
    )


@app.route("/d2/help", methods=["GET"])
def d2_help():
    t = current_tenant()
    if not t:
        return redirect(url_for("login"))
    return render_template("d2_help.html", tenant=t)


@app.route("/d2/d3-live", methods=["GET", "POST"])
def d2_d3_live():
    t = current_tenant()


    if request.method == "POST":
        _act = (request.form.get("action") or "").strip()
        _st = t.setdefault("d3_live_state", {"drops": 0, "appointments_set": 0, "callbacks": 0, "log": []})
        if _act == "log_drop":
            _ts = (request.form.get("dropped_at") or "").strip()
            _st["drops"] = int(_st.get("drops") or 0) + 1
            _st.setdefault("log", []).append({"outcome": "Dropped", "at": _ts})
        elif _act == "set_appointment":
            _dt = datetime.now().strftime("%Y-%m-%d")
            _tm = (request.form.get("appt_time") or "02:00 PM").strip()
            _ho = (request.form.get("homeowner") or "Homeowner").strip()
            _st["appointments_set"] = int(_st.get("appointments_set") or 0) + 1
            _st.setdefault("log", []).append({"outcome": "Appointment Set", "date": _dt, "time": _tm})
            d5_st = t.setdefault("d5_state", {"appointments": [], "current_index": 0})
            appts = list(d5_st.get("appointments") or [])
            cur_addr = f"Canvasser Set Lead #{len(appts) + 1}"
            staged_d3 = [r for r in (t.get("staged_routes") or []) if isinstance(r, dict) and r.get("role") == "D3"]
            if staged_d3 and staged_d3[0].get("stops"):
                stops = staged_d3[0]["stops"]
                if stops and isinstance(stops[0], dict):
                    cur_addr = stops[0].get("address") or cur_addr
            appts.append({
                "address": cur_addr,
                "date": _dt,
                "time": _tm,
                "homeowner": _ho,
                "outcome": "Scheduled",
                "completed": False,
            })
            if "_parse_appt_sort_key" in globals():
                appts.sort(key=lambda a: _parse_appt_sort_key(a.get("time")))
            d5_st["appointments"] = appts
        elif _act == "log_callback":
            _dt = datetime.now().strftime("%Y-%m-%d")
            _tm = (request.form.get("callback_time") or "02:00 PM").strip()
            _ph = (request.form.get("callback_phone") or "").strip()
            _st["callbacks"] = int(_st.get("callbacks") or 0) + 1
            _st.setdefault("log", []).append({"outcome": "Callback", "date": _dt, "time": _tm, "phone": _ph})
    if not t:
        return redirect(url_for("login"))
    return render_template("canvasser_live.html", unavailable_slots=[*(a.get('time') for a in (t.get('d5_state', {}).get('appointments') or []) if isinstance(a, dict) and not a.get('completed') and a.get('time')), *(e.get('time') for e in (t.get('d3_live_state', {}).get('log') or []) if isinstance(e, dict) and e.get('outcome') == 'Callback' and e.get('time'))], booked_times=[a.get('time') for a in (t.get('d5_state', {}).get('appointments') or []) if isinstance(a, dict) and not a.get('completed') and a.get('time')],tenant=t)

# --- D2 24h weather with 6h lead helper ---
def _d2_24h_with_6h_lead(rows):
    items = list(rows or [])
    now_idx = next((i for i, r in enumerate(items) if str(r.get("label", r.get("hour", ""))).strip().lower() == "now"), 0)
    return items[now_idx:now_idx + 8]

# --- Clock-aligned 8h fallback builder (territory timezone aware) ---
def _clock_aligned_24h_slots(base_temp_f=50, base_pop=15, base_wind=7, tz_name="America/New_York", utc_offset_seconds=None):
    from datetime import datetime, timezone, timedelta
    from zoneinfo import ZoneInfo
    if utc_offset_seconds is not None:
        tz = timezone(timedelta(seconds=int(utc_offset_seconds)))
    else:
        try:
            tz = ZoneInfo(tz_name or "America/New_York")
        except Exception:
            tz = timezone(timedelta(hours=-5))
    now_dt = datetime.now(tz).replace(minute=0, second=0, microsecond=0)
    slots = []
    for offset in range(0, 8):
        dt = now_dt + timedelta(hours=offset)
        hh = dt.hour
        ampm = "AM" if hh < 12 else "PM"
        hr12 = hh % 12 or 12
        lbl = "Now" if offset == 0 else f"{hr12}{ampm}"
        t_val = round(base_temp_f - abs(offset) * 0.4)
        slots.append({
            "hour": lbl,
            "temp_f": f"{t_val}°",
            "rain_pct": f"{base_pop}%",
            "pop": f"{base_pop}%",
            "wind": f"{base_wind} mph",
            "cond": "Cloudy",
            "icon": "☁️",
            "baro_arrow": "",
        })
    return slots


def _d7_ensure_state(t):
    if not isinstance(t, dict):
        return {}
    st = t.setdefault("d7_state", {})
    st.setdefault("anchor_address", "")
    st.setdefault("window_days", 14)
    st.setdefault("appointments_set", 0)
    st.setdefault("callbacks", 0)
    st.setdefault("no_answer", 0)
    st.setdefault("overrides", 0)
    st.setdefault("stop_calling_me", 0)
    st.setdefault("opt_outs", [])
    st.setdefault("lead_history", {})
    t.setdefault("d7_users", [])
    return st

def _enrich_canopy_merge_context(rec, tenant=None):
    """Ensure appointment/lead dict preserves home_photo and expected keys without raising NameError."""
    if not isinstance(rec, dict):
        return rec
    if "home_photo" not in rec:
        rec["home_photo"] = ""
    return rec


def _d7_sold_followup_cards(t, window_days=14, pool_filter="all"):
    st = _d7_ensure_state(t)
    hist_map = st.get("lead_history") or {}
    opt_outs = set(st.get("opt_outs") or [])
    raw_items = []
    for key in ("sold_leads", "leads", "callbacks", "d2_callbacks"):
        seq = t.get(key)
        if isinstance(seq, list):
            for idx_i, item in enumerate(seq):
                if isinstance(item, dict):
                    raw_items.append((key, idx_i, item))
    cards = []
    for src_key, idx_i, item in raw_items:
        status_l = str(item.get("status") or item.get("outcome") or "").strip().lower()
        is_sold = bool(item.get("sold")) or ("sold" in status_l) or (src_key == "sold_leads")
        has_drop = bool(item.get("dropped")) or ("drop" in status_l)
        has_cb = bool(item.get("callback_scheduled")) or ("callback" in status_l) or (src_key in ("callbacks", "d2_callbacks"))
        if not (is_sold or has_drop or has_cb):
            continue
        lid = str(item.get("id") or f"{src_key}_{idx_i}")
        if lid in opt_outs or item.get("stop_calling_me"):
            continue
        phone_raw = str(item.get("phone") or item.get("homeowner_phone") or "").strip()
        digits = "".join(ch for ch in phone_raw if ch.isdigit())
        if not digits:
            continue
        bought_concerns = item.get("bought_concerns") or item.get("purchased_concerns") or []
        has_bought_concerns = bool(bought_concerns) or bool(item.get("has_bought_concerns"))
        if isinstance(bought_concerns, list):
            concerns_txt = ", ".join(str(x) for x in bought_concerns if x)
        else:
            concerns_txt = str(bought_concerns or "")
        tier_num = 1 if has_cb else 2
        tier_label = "Tier 1 · Interested Callback" if tier_num == 1 else "Tier 2 · Pitched / Follow-Up"
        if pool_filter == "tier1_callbacks" and tier_num != 1:
            continue
        if pool_filter == "tier2_pitched" and tier_num != 2:
            continue
        if pool_filter == "no_contact" and not has_drop:
            continue
        entries = list(hist_map.get(lid) or [])
        cards.append({
            "id": lid,
            "homeowner": str(item.get("homeowner") or item.get("name") or "Homeowner"),
            "address": str(item.get("address") or ""),
            "phone": phone_raw,
            "phone_href": f"tel:{digits}",
            "status": item.get("status") or ("Sold" if is_sold else ("Dropped" if has_drop else "Callback")),
            "last_touch": item.get("last_touch") or (entries[-1] if entries else "Prior record"),
            "home_photo": str(item.get("home_photo") or ""),
            "tier_num": tier_num,
            "tier_label": tier_label,
            "has_bought_concerns": has_bought_concerns,
            "bought_concerns_summary": concerns_txt,
            "call_history": entries,
        })
    cards.sort(key=lambda c: c["tier_num"])
    return cards


@app.route("/d7/login", methods=["GET", "POST"])
def d7_login():
    t = current_tenant() or next((v for v in (TENANTS or {}).values() if isinstance(v, dict)), None)
    if not t:
        return render_template("d7_login.html", error_msg="No active D2 account found.")
    _d7_ensure_state(t)
    if request.method == "POST":
        uname = (request.form.get("username") or "").strip()
        pwd = (request.form.get("password") or "").strip()
        for u in (t.get("d7_users") or []):
            if u.get("username") == uname and u.get("password") == pwd:
                if u.get("locked_out"):
                    return render_template("d7_login.html", error_msg="This D7 account is locked out.")
                session["d7_authenticated"] = True
                session["d7_user"] = uname
                return redirect(url_for("d7_live"))
        return render_template("d7_login.html", error_msg="Invalid D7 username or password.")
    return render_template("d7_login.html", error_msg=None)

@app.route("/d7/logout", methods=["GET"])
def d7_logout():
    session.pop("d7_authenticated", None)
    session.pop("d7_user", None)
    return redirect(url_for("login"))

@app.route("/d7/live", methods=["GET", "POST"])
def d7_live():
    t = current_tenant() or next((v for v in (TENANTS or {}).values() if isinstance(v, dict)), None)
    if not t:
        return redirect(url_for("login"))

    st = _d7_ensure_state(t)
    has_d2_sess = bool(
        session.get("tenant_id")
        or session.get("d2_authenticated")
        or session.get("d2_user")
        or session.get("role") in ("admin", "d2", "member", "partner")
        or session.get("admin_logged_in")
    )
    d7_user = (
        session.get("d7_user")
        or session.get("d2_user")
        or ("Admin Preview" if (session.get("role") == "admin" or session.get("admin_logged_in")) else (t.get("short_name") or t.get("name") or "Desk"))
    )
    if not session.get("d7_authenticated") and not has_d2_sess:
        return redirect(url_for("login"))

    if d7_user and d7_user != "Admin Preview":
        matched_u = next((u for u in (t.get("d7_users") or []) if u.get("username") == d7_user), None)
        if matched_u and matched_u.get("locked_out"):
            session.pop("d7_authenticated", None)
            return render_template("d7_login.html", error_msg="This D7 account has been locked out.")

    flash_msg = None
    conflict_msg = None

    try:
        window_days = int(request.values.get("window_days") or st.get("window_days") or 14)
    except (TypeError, ValueError):
        window_days = 14
    if window_days not in (14, 21, 30):
        window_days = 14
    st["window_days"] = window_days

    try:
        card_index = max(0, int(request.values.get("idx") or 0))
    except (TypeError, ValueError):
        card_index = 0

    d5_st = t.setdefault("d5_state", {"appointments": [], "current_index": 0})
    booked_times = [
        str(a.get("time")).strip()
        for a in (d5_st.get("appointments") or [])
        if isinstance(a, dict) and not a.get("completed") and a.get("time")
    ]

    if request.method == "POST":
        act = (request.form.get("action") or "").strip()
        if act == "set_anchor":
            st["anchor_address"] = (request.form.get("anchor_address") or "").strip()
            st["anchor_city"] = (request.form.get("anchor_city") or "").strip()
            st["anchor_state"] = (request.form.get("anchor_state") or "").strip()
            st["anchor_zip"] = (request.form.get("anchor_zip") or "").strip()
            flash_msg = "Anchor location updated."
        else:
            lid = (request.form.get("lead_id") or "").strip()
            slot_tm = (request.form.get("slot_time") or "").strip()
            override_ok = bool(request.form.get("human_override"))
            stop_cb = bool(request.form.get("stop_calling_me"))
            stamp = datetime.now().strftime("%Y-%m-%d %I:%M %p")
            hist = st.setdefault("lead_history", {}).setdefault(lid, [])

            if stop_cb or act == "apply_stop_calling":
                st["stop_calling_me"] = int(st.get("stop_calling_me") or 0) + 1
                opt_outs = st.setdefault("opt_outs", [])
                if lid and lid not in opt_outs:
                    opt_outs.append(lid)
                hist.append(f"{stamp} — Stop Calling Me (D7)")
                flash_msg = "Marked as Stop Calling Me."
            elif act in ("set_appointment", "log_callback") and slot_tm in booked_times and not override_ok:
                conflict_msg = f"Slot '{slot_tm}' is already booked. Check Human Override in Hamstack to confirm for this case."
            else:
                if override_ok:
                    st["overrides"] = int(st.get("overrides") or 0) + 1
                if act == "set_appointment":
                    st["appointments_set"] = int(st.get("appointments_set") or 0) + 1
                    hist.append(f"{stamp} — Appointment Set at {slot_tm} (D7)")
                    appts = list(d5_st.get("appointments") or [])
                    appts.append({
                        "address": (request.form.get("address") or st.get("anchor_address") or "D7 Callback Lead").strip(),
                        "date": datetime.now().strftime("%Y-%m-%d"),
                        "time": slot_tm,
                        "homeowner": (request.form.get("homeowner") or "Homeowner").strip(),
                        "outcome": "Scheduled",
                        "completed": False,
                    })
                    d5_st["appointments"] = appts
                    if slot_tm:
                        booked_times.append(slot_tm)
                    flash_msg = f"Appointment Set for {slot_tm}."
                elif act == "log_callback":
                    st["callbacks"] = int(st.get("callbacks") or 0) + 1
                    hist.append(f"{stamp} — Callback at {slot_tm} (D7)")
                    flash_msg = f"Callback logged for {slot_tm}."
                elif act == "no_answer":
                    st["no_answer"] = int(st.get("no_answer") or 0) + 1
                    hist.append(f"{stamp} — No Answer (D7)")
                    flash_msg = "Logged No Answer."

    pool_filter = (request.values.get("pool_filter") or st.get("pool_filter") or "eligible_all").strip()
    if pool_filter not in ("eligible_all", "d3_callbacks", "d5_appointments", "not_sold"):
        pool_filter = "eligible_all"
    st["pool_filter"] = pool_filter

    anchor_city = (request.values.get("anchor_city") or st.get("anchor_city") or "").strip()
    anchor_state = (request.values.get("anchor_state") or st.get("anchor_state") or "").strip()
    anchor_zip = (request.values.get("anchor_zip") or st.get("anchor_zip") or "").strip()

    opt_out_ids = {str(x).strip() for x in (st.get("opt_outs") or []) if x}
    raw_cards = _d7_sold_followup_cards(t, window_days=window_days, pool_filter="all") if "_d7_sold_followup_cards" in globals() else []
    cards = []
    for c in (raw_cards or []):
        if not isinstance(c, dict):
            continue
        c_id = str(c.get("lead_id") or c.get("id") or "").strip()
        if c_id and c_id in opt_out_ids:
            continue
        status_txt = str(c.get("status") or c.get("stage") or "").lower()
        contacted = bool(
            c.get("contacted")
            or c.get("has_callback")
            or c.get("appointment_set")
            or c.get("d3_callback")
            or c.get("d5_appointment")
            or ("uncontacted" not in status_txt and "untouched" not in status_txt and status_txt != "new_drop")
        )
        if not contacted:
            continue
        if pool_filter == "d3_callbacks" and not (c.get("d3_callback") or "callback" in status_txt):
            continue
        if pool_filter == "d5_appointments" and not (c.get("d5_appointment") or "appointment" in status_txt):
            continue
        if pool_filter == "not_sold" and bool(c.get("sold") or "sold" in status_txt):
            continue
        if anchor_zip and anchor_zip not in str(c.get("zip") or c.get("address") or ""):
            continue
        if anchor_city and anchor_city.lower() not in str(c.get("city") or c.get("address") or "").lower():
            continue
        if anchor_state and anchor_state.lower() not in str(c.get("state") or c.get("address") or "").lower():
            continue
        cards.append(c)

    total_cards = len(cards)
    if total_cards:
        card_index = card_index % total_cards
        current_card = cards[card_index]
        prev_idx = (card_index - 1) % total_cards
        next_idx = (card_index + 1) % total_cards
    else:
        card_index = 0
        current_card = None
        prev_idx = 0
        next_idx = 0

    return render_template(
        "d7_live.html",
        tenant=t,
        d7_user=d7_user or "D7 Caller",
        anchor_address=st.get("anchor_address") or "",
        window_days=window_days,
        pool_filter=pool_filter,
        current_card=current_card,
        card_index=card_index,
        total_cards=total_cards,
        prev_idx=prev_idx,
        next_idx=next_idx,
        booked_times=booked_times,
        flash_msg=flash_msg,
        conflict_msg=conflict_msg,
        anchor_city=anchor_city,
        anchor_state=anchor_state,
        anchor_zip=anchor_zip,
        d7_access=_get_d7_access(t) if "_get_d7_access" in globals() else {"blocked": False, "permissions": {"can_followup": True, "can_buy_leads": False, "can_route": False, "can_assign_crews": False}},
        desk_stats=t.get("desk_stats") if isinstance(t.get("desk_stats"), dict) else {},
    )

# --- STAGE 1 SITEWIDE PRICING & D9 AD OUTREACH DESK ---
STAGE_1_PRICING = {
    "tier_name": "Stage 1 Founding Pilot",
    "start_hold_usd": 1.00,
    "start_hold_credited": True,
    "lead_price_usd": 8.00,
    "sms_included": True,
    "trial_lead_count": 20,
    "trial_total_usd": 160.00,
    "trial_monthly_zip_hold_usd": 0.00,
    "post_trial_cluster_monthly_usd": 99.00,
    "cluster_included_zips": 6,
    "extra_adjoining_zip_monthly_usd": 25.00,
    "founding_partner_override": {
        "partner": "Bailey",
        "tier": "Founding Pre-Release Partner",
        "monthly_due_usd": 0.00,
        "start_hold_usd": 0.00,
        "card_on_file_required": False,
        "status": "free_until_further_notice",
    },
}

@app.route("/api/pricing/stage1", methods=["GET"])
def api_pricing_stage1():
    return jsonify({"ok": True, "pricing": STAGE_1_PRICING})

def _d9_log_path():
    from pathlib import Path
    p = Path("data/d9_outreach_log.json")
    p.parent.mkdir(parents=True, exist_ok=True)
    return p

def _d9_load_log():
    import json
    p = _d9_log_path()
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []

def _d9_save_log(entries):
    import json
    _d9_log_path().write_text(json.dumps(entries[-100:], indent=2), encoding="utf-8")

def _d9_daily_stats(entries):
    from datetime import datetime, timezone
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    todays = [e for e in entries if str(e.get("created_at", "")).startswith(today)]
    auto_used = sum(1 for e in todays if e.get("mode") == "auto_page")
    manual_used = sum(1 for e in todays if e.get("mode") == "manual_group")
    return {
        "auto_used": auto_used,
        "auto_cap": 2,
        "manual_used": manual_used,
        "manual_cap": 6,
    }

def _d9_investigate_clusters():
    return [
        {
            "region": "Charlotte / Gastonia / Western Piedmont Metro, NC",
            "center_zip": "28052",
            "adjoining_count": 5,
            "zips": "28052, 28054, 28056, 28012, 28120, 28214",
            "lead_count": 1480,
        },
        {
            "region": "Hickory / Foothills Corridor, NC",
            "center_zip": "28601",
            "adjoining_count": 5,
            "zips": "28601, 28602, 28613, 28658, 28681, 28610",
            "lead_count": 960,
        },
        {
            "region": "Spartanburg / Upstate Border, SC",
            "center_zip": "29301",
            "adjoining_count": 5,
            "zips": "29301, 29302, 29303, 29307, 29316, 29349",
            "lead_count": 840,
        },
    ]

@app.route("/d9", methods=["GET"])
@app.route("/d6/d9-outreach", methods=["GET"])
def d9_outreach_desk():
    import os
    from pathlib import Path
    from datetime import datetime, timezone
    entries = _d9_load_log()
    stats = _d9_daily_stats(entries)
    angles = ["anti_shared", "fuel_cluster", "no_link_question", "craigslist", "marketplace"]
    default_angle = angles[datetime.now(timezone.utc).toordinal() % len(angles)]
    targets = [
        {"name": "Tree Service Owners & Operators (FB Group)", "channel": "FB Group", "note": "Use Hook A or Hook C; max 5-6 groups/day", "url": "https://www.facebook.com/groups/feed/"},
        {"name": "Arborist & Tree Care Business Network (FB Group)", "channel": "FB Group", "note": "High 1-4 truck owner concentration", "url": "https://www.facebook.com/groups/feed/"},
        {"name": "Craigslist — Skilled Trade / Small Biz Ads", "channel": "Craigslist", "note": "Use Hook D; post in target metro Skilled Trade", "url": "https://www.craigslist.org/about/sites"},
        {"name": "Facebook Marketplace — Commercial Tree Equipment", "channel": "Marketplace", "note": "Use Hook E; catches owners browsing chippers/trucks", "url": "https://www.facebook.com/marketplace/create"},
        {"name": "Canopy Command Facebook Business Page", "channel": "Auto API", "note": "Direct Save & Post via Meta Page token", "url": "https://business.facebook.com/"},
    ]
    d8_url = os.environ.get("D8_PUBLIC_URL", "https://canopy-command-d8.onrender.com")
    return render_template(
        "d9_outreach.html",
        pricing=STAGE_1_PRICING,
        clusters=_d9_investigate_clusters(),
        stats=stats,
        default_angle=default_angle,
        targets=targets,
        d8_url=d8_url,
        history=list(reversed(entries[-10:])),
    )

@app.route("/api/d9/save-and-post", methods=["POST"])
def api_d9_save_and_post():
    import os
    import urllib.request
    import urllib.parse
    import json
    from datetime import datetime, timezone

    data = request.get_json(silent=True) or {}
    region = str(data.get("region", "")).strip()
    angle = str(data.get("angle", "")).strip()
    mode = str(data.get("mode", "auto_page")).strip()
    resulting_post = str(data.get("resulting_post", "")).strip()

    if not resulting_post:
        return jsonify({"ok": False, "error": "Resulting post text cannot be empty."}), 400

    entries = _d9_load_log()
    stats = _d9_daily_stats(entries)

    if mode == "auto_page" and stats["auto_used"] >= stats["auto_cap"]:
        return jsonify({"ok": False, "error": f"Daily auto-post limit reached ({stats['auto_cap']}/day) to protect account health."}), 429
    if mode == "manual_group" and stats["manual_used"] >= stats["manual_cap"]:
        return jsonify({"ok": False, "error": f"Daily group share limit reached ({stats['manual_cap']}/day) to avoid spam flags."}), 429

    publish_note = "Saved complete resulting post to D9 log & copied to clipboard for group posting."
    external_post_id = None

    if mode == "auto_page":
        page_id = os.environ.get("META_PAGE_ID", "").strip()
        page_token = os.environ.get("META_PAGE_ACCESS_TOKEN", "").strip()
        if page_id and page_token:
            try:
                api_url = f"https://graph.facebook.com/v21.0/{page_id}/feed"
                form_data = urllib.parse.urlencode({"message": resulting_post, "access_token": page_token}).encode("utf-8")
                req = urllib.request.Request(api_url, data=form_data, method="POST")
                with urllib.request.urlopen(req, timeout=12) as resp:
                    resp_json = json.loads(resp.read().decode("utf-8"))
                    external_post_id = resp_json.get("id")
                    publish_note = f"Published live to Facebook Business Page (Post ID: {external_post_id}) and saved resulting post."
            except Exception as exc:
                publish_note = f"Saved resulting post locally (Meta API note: {exc})."
        else:
            publish_note = "Saved complete resulting post to D9 log (add META_PAGE_ID & META_PAGE_ACCESS_TOKEN in Render env to auto-publish live)."

    record = {
        "region": region,
        "angle": angle,
        "mode": mode,
        "resulting_post": resulting_post,
        "external_post_id": external_post_id,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    entries.append(record)
    _d9_save_log(entries)
    new_stats = _d9_daily_stats(entries)
    return jsonify({"ok": True, "message": publish_note, "record": record, "stats": new_stats})



@app.route("/api/d6/smoke-check", methods=["GET"])
def api_d6_smoke_check():
    import json

    cookie_hdr = request.headers.get("Cookie", "")
    checks = []
    pricing_ok = False

    with app.test_client() as client:
        for path in ("/api/pricing/stage1", "/d9", "/d6/tenants"):
            resp = client.get(path, headers={"Cookie": cookie_hdr})
            checks.append({
                "route": path,
                "status": resp.status_code,
                "ok": resp.status_code < 400,
            })
            if path == "/api/pricing/stage1" and resp.status_code == 200:
                try:
                    data = resp.get_json() or json.loads(resp.get_data(as_text=True))
                    p = data.get("pricing", {})
                    pricing_ok = (
                        p.get("start_hold_usd") == 1.0
                        and p.get("lead_price_usd") == 8.0
                        and p.get("post_trial_cluster_monthly_usd") == 99.0
                        and p.get("founding_partner_override", {}).get("monthly_due_usd") == 0.0
                    )
                except Exception:
                    pricing_ok = False

    return jsonify({
        "ok": pricing_ok and all(c["ok"] for c in checks),
        "stage_1_pricing_verified": pricing_ok,
        "checks": checks,
    })


@app.route("/api/d2/zip-summary", methods=["GET"])
def api_d2_zip_summary():
    raw_zips = request.args.get("zips", "")
    zips = [z.strip() for z in raw_zips.split(",") if z.strip()]
    if not zips:
        zips = ["28150", "28152", "28073", "28086", "28090"]

    per_zip = []
    total_hazard = 0
    total_concern = 0
    total_unique = 0

    for z in zips:
        h_rows, c_rows = _d2_inventory_counts_for_zips([z])
        h_valid = [
            r for r in h_rows
            if r.get("has_structure", True)
            and str(r.get("homeowner") or r.get("owner_name") or "").strip()
        ]
        c_valid = [
            r for r in c_rows
            if r.get("has_structure", True)
            and str(r.get("homeowner") or r.get("owner_name") or "").strip()
        ]
        unique_keys = {
            (str(r.get("parcel_id") or r.get("id") or r.get("address") or ""), str(r.get("zip") or z))
            for r in (h_valid + c_valid)
        }
        h_cnt = len(h_valid)
        c_cnt = len(c_valid)
        u_cnt = len(unique_keys)

        per_zip.append({
            "zip": z,
            "hazard": h_cnt,
            "concern": c_cnt,
            "unique_parcels": u_cnt,
        })
        total_hazard += h_cnt
        total_concern += c_cnt
        total_unique += u_cnt

    return jsonify({
        "ok": True,
        "zips_checked": zips,
        "per_zip": per_zip,
        "totals": {
            "hazard": total_hazard,
            "concern": total_concern,
            "unique_parcels": total_unique,
        },
    })


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)

@app.route("/d6/publications/print/<pub_id>")
def publications_print_preview(pub_id):
    if not (session.get("admin_logged_in") or session.get("role") == "admin"):
        return redirect("/login")
    aliases = {
        "letter": ("letter", "d2_letter", "intro_letter", "homeowner_letter"),
        
        "hazard": ("hazard", "hazard_flag", "hazard_report"),
        "sms": ("sms", "sms_missed", "sms_appt_set", "sms_appt_reset"),
        "sms_missed": ("sms_missed", "sms"),
        "sms_appt_set": ("sms_appt_set", "sms"),
        "sms_appt_reset": ("sms_appt_reset", "sms"),
    }
    normalized_pub_id = (pub_id or "").strip().lower().replace("-", "_")
    if normalized_pub_id in ("trees_of_concern", "drop_packet", "hazard_brief"):
        return ("Retired publication; merged into hazard notice and letter", 410)
    if pub_id not in aliases:
        return ("Unknown publication", 404)

    letter_mode = (request.args.get("letter_mode") or "hazard_analysis").strip()
    mode_note = (
        "physical canopy packet drop queued for your address"
        if letter_mode == "drop_packet"
        else "hazard and canopy screening summary"
    )

    pub = None
    candidates = aliases[pub_id]
    if isinstance(PUBLICATION_TEMPLATES, dict):
        for k in candidates:
            if k in PUBLICATION_TEMPLATES and isinstance(PUBLICATION_TEMPLATES[k], dict):
                pub = PUBLICATION_TEMPLATES[k]
                break
        if pub is None:
            for v in PUBLICATION_TEMPLATES.values():
                if isinstance(v, dict) and v.get("id") in candidates:
                    pub = v
                    break
    elif isinstance(PUBLICATION_TEMPLATES, list):
        for v in PUBLICATION_TEMPLATES:
            if isinstance(v, dict) and v.get("id") in candidates:
                pub = v
                break

    if pub is None and pub_id not in ("letter", "trees_of_concern"):
        return ("Publication not found", 404)

    raw_title = (pub or {}).get("title", "")
    safe_title = (
        "Property Canopy & Risk Brief"
        if pub_id == "trees_of_concern"
        else (raw_title or "D2-to-Homeowner Introductory Letter")
    )
    tenant = {
        "short_name": request.args.get("short_name", ""),
        "business_name": request.args.get("business_name", ""),
        "ad_phone": request.args.get("ad_phone", ""),
        "phone": request.args.get("phone", "(800) 555-0199"),
        "address": request.args.get("d2_address", ""),
        "email": request.args.get("d2_email", ""),
    }
    lead = {
        "homeowner_name": request.args.get("homeowner_name", "Homeowner"),
        "property_address": request.args.get("property_address", "Property on file"),
        "scan_date": request.args.get("scan_date", ""),
        "appointment_date": request.args.get("appointment_date", ""),
        "appointment_time": request.args.get("appointment_time", ""),
        "hazard_summary": request.args.get("hazard_summary", ""),
        "location_zone": request.args.get("location_zone", ""),
        "species": request.args.get("species", ""),
        "item_type": request.args.get("item_type", ""),
        "prior_notice_ref": request.args.get("prior_notice_ref", ""),
        "flag_codes": request.args.get("flag_codes", ""),
        "has_concerns": request.args.get("has_concerns", ""),
    }
    vitals = build_complete_d2_vitals(
        tenant,
        lead,
        {"publication_title": safe_title, "letter_mode": letter_mode, "letter_mode_note": mode_note},
        full_business_name=(pub_id == "letter"),
    )
    body = (
        (pub or {}).get("body")
        or (pub or {}).get("text")
        or (pub or {}).get("template")
        or (
            "Dear {{ homeowner_name }},\n\n"
            "During recent corridor canopy review near {{ property_address }}, we logged a follow-up item "
            "({{ letter_mode_note }}).\n\n"
            "To review next steps with {{ d2_business_name }}, call {{ d2_phone }}."
        )
    )
    for k, v in vitals.items():
        body = body.replace("{{ " + k + " }}", str(v)).replace("{{" + k + "}}", str(v))
    if pub_id == "hazard" and "item_type" not in body:
        body += f"\nitem_type: {vitals.get('item_type') or lead.get('item_type') or '—'}"
    safe_body = body.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")
    return (
        f"<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{safe_title}</title>"
        f"<style>"
        f"body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;max-width:760px;margin:32px auto;padding:0 24px;color:#0f172a;line-height:1.55;}}"
        f"h1{{font-size:1.35rem;margin:0 0 6px;}}"
        f".meta{{font-size:0.85rem;color:#475569;border-bottom:1px solid #cbd5e1;padding-bottom:12px;margin-bottom:20px;}}"
        f".actions{{margin-bottom:18px;}}"
        f"@media print{{.actions{{display:none;}} body{{margin:0;padding:18px;}}}}"
        f"</style></head><body>"
        f"<div class='actions'><button onclick='window.print()'>Print / Save as PDF</button></div>"
        f"<h1>{safe_title}</h1>"
        f"<div class='meta'>{vitals['d2_display_name']} &middot; {vitals['d2_phone']}"
        f"{(' &middot; ' + vitals['d2_address']) if vitals['d2_address'] else ''}</div>"
        f"<div>{safe_body}</div>"
        f"</body></html>"
    )


# --- D6 Admin-Only Relay Lines Pool (strictly partitioned from D2 business lines) ---
RELAY_LINES_PATH = Path("data/relay_lines.json")

def _load_relay_lines():
    try:
        if RELAY_LINES_PATH.exists():
            data = json.loads(RELAY_LINES_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
    except Exception:
        pass
    return []

def _save_relay_lines(lines):
    RELAY_LINES_PATH.parent.mkdir(parents=True, exist_ok=True)
    RELAY_LINES_PATH.write_text(json.dumps(lines, indent=2), encoding="utf-8")

@app.route("/d6/relay-lines", methods=["GET"])
def d6_relay_lines_page():
    if not (session.get("role") == "admin" or session.get("admin_logged_in")):
        return redirect(url_for("login"))
    lines = _load_relay_lines()
    return render_template("d6_relay_lines.html", relay_lines=lines)

@app.route("/d6/relay-lines/add", methods=["POST"])
def d6_relay_lines_add():
    if not (session.get("role") == "admin" or session.get("admin_logged_in")):
        return redirect(url_for("login"))
    lines = _load_relay_lines()
    label = (request.form.get("label") or "").strip() or "Relay Line"
    phone = (request.form.get("phone") or "").strip()
    provider = (request.form.get("provider") or "verizon_temp").strip()
    caps = request.form.getlist("capabilities") or ["sms"]
    review_by = (request.form.get("review_by") or "").strip()
    if not review_by:
        review_by = (datetime.now().date() + timedelta(days=10)).isoformat()
    raw_limit = (request.form.get("daily_sms_limit") or "").strip()
    if raw_limit == "":
        daily_limit = 0
    else:
        try:
            daily_limit = max(0, int(raw_limit))
        except ValueError:
            daily_limit = 0
    make_default = request.form.get("is_default") == "1" or not lines

    if phone:
        if make_default:
            for item in lines:
                item["is_default"] = False
        new_id = f"line_{int(time.time() * 1000)}"
        lines.append({
            "id": new_id,
            "label": label,
            "phone": phone,
            "provider": provider,
            "capabilities": caps,
            "daily_sms_limit": daily_limit,
            "review_by": review_by,
            "active": True,
            "is_default": make_default,
        })
        _save_relay_lines(lines)
    return redirect(url_for("d6_relay_lines_page"))

@app.route("/d6/relay-lines/<line_id>/default", methods=["POST"])
def d6_relay_lines_default(line_id):
    if not (session.get("role") == "admin" or session.get("admin_logged_in")):
        return redirect(url_for("login"))
    lines = _load_relay_lines()
    for item in lines:
        item["is_default"] = (item.get("id") == line_id)
    _save_relay_lines(lines)
    return redirect(url_for("d6_relay_lines_page"))

@app.route("/d6/relay-lines/<line_id>/toggle", methods=["POST"])
def d6_relay_lines_toggle(line_id):
    if not (session.get("role") == "admin" or session.get("admin_logged_in")):
        return redirect(url_for("login"))
    lines = _load_relay_lines()
    for item in lines:
        if item.get("id") == line_id:
            item["active"] = not bool(item.get("active", True))
    _save_relay_lines(lines)
    return redirect(url_for("d6_relay_lines_page"))

@app.route("/d6/relay-lines/<line_id>/delete", methods=["POST"])
def d6_relay_lines_delete(line_id):
    if not (session.get("role") == "admin" or session.get("admin_logged_in")):
        return redirect(url_for("login"))
    lines = [item for item in _load_relay_lines() if item.get("id") != line_id]
    if lines and not any(item.get("is_default") for item in lines):
        lines[0]["is_default"] = True
    _save_relay_lines(lines)
    return redirect(url_for("d6_relay_lines_page"))


# --- CANOPY_COMMAND_GPS_ROUTING_WIRING ---
from flask import jsonify as _cc_jsonify, request as _cc_request, session as _cc_session, Response as _cc_Response

GPS_LIVE_STATE = globals().setdefault("GPS_LIVE_STATE", {})
D5_OVERRIDES = globals().setdefault("D5_OVERRIDES", [])

@app.route("/api/gps/ping", methods=["POST"])
def cc_api_gps_ping():
    data = _cc_request.get_json(silent=True) or {}
    actor = _cc_session.get("role") or data.get("role") or "d3"
    uid = str(_cc_session.get("user_id") or data.get("user_id") or actor)
    GPS_LIVE_STATE[uid] = {
        "role": actor, "online": True,
        "lat": data.get("lat"), "lng": data.get("lng"),
        "speed_mps": data.get("speed_mps"), "status": data.get("status", "online"),
        "ts": data.get("ts"),
    }
    _cc_sync_gps_save(uid, st) if 'uid' in locals() and 'st' in locals() else None
    return _cc_jsonify({"ok": True, "state": GPS_LIVE_STATE[uid]})

@app.route("/api/gps/offline", methods=["POST"])
def cc_api_gps_offline():
    data = _cc_request.get_json(silent=True) or {}
    actor = _cc_session.get("role") or data.get("role") or "d3"
    uid = str(_cc_session.get("user_id") or data.get("user_id") or actor)
    prev = GPS_LIVE_STATE.get(uid, {})
    prev.update({"online": False, "status": "offline", "reason": data.get("reason", "logout"), "last_ts": data.get("ts")})
    GPS_LIVE_STATE[uid] = prev
    _cc_sync_gps_save(uid, st) if 'uid' in locals() and 'st' in locals() else None
    return _cc_jsonify({"ok": True, "state": prev})

@app.route("/d5/override-d3", methods=["POST"])
def cc_d5_override_d3():
    slot_id = _cc_request.form.get("slot_id", "")
    D5_OVERRIDES.append({"slot_id": slot_id, "by": _cc_session.get("role", "d5"), "shared_with": ["d2", "d7_if_approved"]})
    return _cc_jsonify({"ok": True, "overrides": D5_OVERRIDES[-20:]})

@app.route("/d2/stage/print-preview.pdf")
def cc_stage_print_preview():
    role = (_cc_request.args.get("role") or "d3").lower()
    pdf = (
        b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]>>endobj\n"
        b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n"
        b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n178\n%%EOF"
    )
    return _cc_Response(pdf, mimetype="application/pdf", headers={"X-CC-Role": role})

@app.before_request
def cc_enforce_routing_role_gate():
    path = _cc_request.path or ""
    if path.startswith("/d2/stage"):
        role = (_cc_session.get("role") or "").lower()
        if role in ("d3", "d5"):
            return "Routing access is restricted for D3 and D5.", 403
        if role == "d7" and not _cc_session.get("d7_routing_approved"):
            return "Routing requires D2 approval for D7.", 403


# --- CANOPY_COMMAND_PIN_BLOCK_WIRING ---
import secrets as _cc_secrets
import time as _cc_time

ROLE_ACCESS_STATE = globals().setdefault("ROLE_ACCESS_STATE", {})

@app.route("/d2/stage/role-pin", methods=["POST"])
def cc_d2_issue_role_pin():
    if (_cc_session.get("role") or "").lower() not in ("d2", "admin", ""):
        return "Forbidden", 403
    data = _cc_request.get_json(silent=True) or _cc_request.form
    uid = str(data.get("user_id") or "").strip()
    role = str(data.get("role") or "d3").lower()
    if not uid:
        return _cc_jsonify({"ok": False, "error": "missing user_id"}), 400
    pin = f"{_cc_secrets.randbelow(900000) + 100000}"
    expires_at = int(_cc_time.time()) + 86400  # 24 hours
    st = ROLE_ACCESS_STATE.get(uid, {})
    st.update({"role": role, "pin": pin, "pin_expires_at": expires_at, "blocked": st.get("blocked", False)})
    _cc_sync_role_access_save(uid, st)
    return _cc_jsonify({"ok": True, "user_id": uid, "state": st})

@app.route("/d2/stage/role-block", methods=["POST"])
def cc_d2_toggle_role_block():
    if (_cc_session.get("role") or "").lower() not in ("d2", "admin", ""):
        return "Forbidden", 403
    data = _cc_request.get_json(silent=True) or _cc_request.form
    uid = str(data.get("user_id") or "").strip()
    blocked = str(data.get("blocked", "true")).lower() in ("1", "true", "yes")
    if not uid:
        return _cc_jsonify({"ok": False, "error": "missing user_id"}), 400
    st = ROLE_ACCESS_STATE.get(uid, {})
    st["blocked"] = blocked
    if blocked:
        st["pin"] = None
        st["pin_expires_at"] = 0
    _cc_sync_role_access_save(uid, st)
    return _cc_jsonify({"ok": True, "user_id": uid, "state": st})


# --- CANOPY_COMMAND_LOGIN_ACCESS_GATE ---
@app.before_request
def cc_enforce_login_access_state():
    if (_cc_request.path or "") != "/login" or _cc_request.method != "POST":
        return None
    uid = str(
        _cc_request.form.get("user_id")
        or _cc_request.form.get("username")
        or _cc_request.form.get("email")
        or ""
    ).strip()
    if not uid:
        return None
    st = _cc_sync_role_access_load(uid)
    if not st:
        return None
    if st.get("blocked"):
        return "Account blocked by D2.", 403
    submitted_pin = str(_cc_request.form.get("pin") or "").strip()
    if submitted_pin:
        active_pin = st.get("pin")
        exp = int(st.get("pin_expires_at") or 0)
        if not active_pin or submitted_pin != str(active_pin):
            return "Invalid 24-hour PIN.", 403
        if exp and int(_cc_time.time()) > exp:
            st["pin"] = None
            st["pin_expires_at"] = 0
            ROLE_ACCESS_STATE[uid] = st
            return "24-hour PIN expired. Ask D2 to reset your PIN on Routing.", 403
    return None


# --- CANOPY_COMMAND_SUPABASE_SYNC_HELPERS ---
import os as _cc_sb_os
import json as _cc_sb_json
from urllib.parse import quote as _cc_url_quote

def _cc_sb_cfg():
    url = (_cc_sb_os.environ.get("SUPABASE_URL") or "").rstrip("/")
    key = _cc_sb_os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or _cc_sb_os.environ.get("SUPABASE_KEY") or ""
    if not url or not key:
        return None, None
    hdrs = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates",
    }
    return url, hdrs

def _cc_sb_upsert(table, payload):
    url, hdrs = _cc_sb_cfg()
    if not url:
        return False
    try:
        r = _requests.post(
            f"{url}/rest/v1/{table}",
            headers=hdrs,
            data=_cc_sb_json.dumps(payload),
            timeout=4,
        )
        return r.status_code in (200, 201, 204)
    except Exception:
        return False

def _cc_sb_get_one(table, pk_col, pk_val):
    url, hdrs = _cc_sb_cfg()
    if not url:
        return None
    try:
        q = _cc_url_quote(str(pk_val), safe="")
        r = _requests.get(
            f"{url}/rest/v1/{table}?{pk_col}=eq.{q}&limit=1",
            headers=hdrs,
            timeout=4,
        )
        if r.status_code == 200 and r.json():
            return r.json()[0]
    except Exception:
        pass
    return None

def _cc_sync_role_access_save(uid, st):
    ROLE_ACCESS_STATE[uid] = st
    _cc_sb_upsert("role_access_state", {
        "user_id": uid,
        "role": st.get("role") or "d3",
        "pin": st.get("pin"),
        "pin_expires_at": int(st.get("pin_expires_at") or 0),
        "blocked": bool(st.get("blocked", False)),
    })

def _cc_sync_role_access_load(uid):
    row = _cc_sb_get_one("role_access_state", "user_id", uid)
    if row:
        ROLE_ACCESS_STATE[uid] = row
        return row
    return ROLE_ACCESS_STATE.get(uid)

def _cc_sync_gps_save(uid, st):
    GPS_LIVE_STATE[uid] = st
    _cc_sb_upsert("gps_live_state", {
        "user_id": uid,
        "role": st.get("role") or "d3",
        "online": bool(st.get("online", False)),
        "status": st.get("status") or "offline",
        "lat": st.get("lat"),
        "lng": st.get("lng"),
        "speed_mps": st.get("speed_mps"),
        "reason": st.get("reason"),
        "last_ts": st.get("last_ts") or st.get("ts"),
    })

def _cc_sync_d5_override_save(slot_id, override_by):
    _cc_sb_upsert("d5_overrides", {
        "slot_id": str(slot_id),
        "override_by": str(override_by),
        "shared_with": ["d2", "d7_if_approved"],
    })


# --- CANOPY_COMMAND_GPS_OVERRIDE_AFTER_HOOK ---
@app.after_request
def cc_after_gps_override_supabase_sync(resp):
    try:
        if resp.status_code != 200:
            return resp
        p = _cc_request.path or ""
        if p in ("/api/gps/ping", "/api/gps/offline"):
            payload = resp.get_json(silent=True) or {}
            st = payload.get("state")
            if isinstance(st, dict):
                uid = str(st.get("user_id") or _cc_session.get("user_id") or st.get("role") or "d3_default")
                _cc_sync_gps_save(uid, st)
        elif p == "/d5/override-d3":
            data = _cc_request.get_json(silent=True) or _cc_request.form
            slot_id = str((data or {}).get("slot_id") or (data or {}).get("id") or "default_slot")
            _cc_sync_d5_override_save(slot_id, str(_cc_session.get("role") or "d5"))
    except Exception:
        pass
    return resp
