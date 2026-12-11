#!/usr/bin/env python3
"""Universal 4-gate verified lead validator & CLI pre-release importer."""
import argparse, csv, datetime as dt, json, os, re, sys

EXCLUDE_OWNER_RE = re.compile(
    r"\b(LLC|INC|CORP|LTD|LP|LLP|TRUST|ESTATE|BANK|MORTGAGE|CHURCH|COUNTY|CITY OF|STATE OF|DEPT|AUTHORITY|PROPERTIES|HOLDINGS|INVESTMENTS|ENTERPRISES)\b",
    re.I,
)

def _norm_street(addr: str) -> str:
    s = re.sub(r"[^A-Z0-9 ]", " ", (addr or "").upper()).strip()
    s = re.sub(r"\s+", " ", s)
    return s

def _street_num(addr: str) -> str:
    m = re.match(r"^(\d+)\b", (addr or "").strip())
    return m.group(1) if m else ""

def _parse_date(val: str):
    s = (val or "").strip()[:10]
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y%m%d"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None

def load_rows(path: str):
    if path.lower().endswith(".json"):
        raw = json.load(open(path, encoding="utf-8"))
        return raw if isinstance(raw, list) else (raw.get("leads") or raw.get("imported_leads") or [])
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def validate_row(row: dict, max_age_days: int = 180):
    today = dt.date.today()
    reasons = []

    # Gate 1: Valid Geocoding / Coordinates + Non-zero Situs Address
    zip_code = str(row.get("zip") or row.get("postal_code") or "").strip()[:5]
    addr = str(row.get("address") or row.get("property_address") or "").strip()
    try:
        lat = float(row.get("lat"))
        lon = float(row.get("lon"))
    except (TypeError, ValueError):
        lat, lon = None, None
    snum = _street_num(addr)
    if not zip_code or len(zip_code) != 5 or not zip_code.isdigit():
        reasons.append("invalid_zip")
    if not addr or not snum or snum == "0":
        reasons.append("missing_or_zero_street_number")
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
        reasons.append("missing_coordinates")

    # Gate 2: Homeowner-Occupied + Verified Residential Structure
    owner = str(row.get("homeowner") or row.get("owner") or "").strip()
    mail_addr = str(row.get("mail_address") or row.get("mailadd") or "").strip()
    has_struct = str(row.get("has_structure", "")).strip().lower() in ("true", "1", "y", "yes")
    if not owner or EXCLUDE_OWNER_RE.search(owner):
        reasons.append("non_homeowner_or_entity")
    if not has_struct:
        reasons.append("no_verified_structure")
    if mail_addr:
        if _street_num(mail_addr) != snum:
            reasons.append("absentee_or_non_owner_occupied")

    # Gate 3: Canopy-Over-Structure / Hazard or Concern Flag
    canopy_ok = str(row.get("canopy_reaches_target", "")).strip().lower() in ("true", "1", "y", "yes")
    h_flags = row.get("hazard_flags") or ([row["hazard"]] if row.get("hazard") else [])
    c_flags = row.get("concern_flags") or row.get("tree_of_concerns_flags") or ([row["concern"]] if row.get("concern") else [])
    if isinstance(h_flags, str):
        h_flags = [x.strip() for x in h_flags.split("|") if x.strip()]
    if isinstance(c_flags, str):
        c_flags = [x.strip() for x in c_flags.split("|") if x.strip()]
    if not canopy_ok or (not h_flags and not c_flags):
        reasons.append("no_canopy_reach_or_flag")

    # Gate 4: Scan Freshness
    sdate = _parse_date(str(row.get("scan_date") or row.get("verified_at") or ""))
    if not sdate:
        reasons.append("missing_scan_date")
    else:
        age_days = (today - sdate).days
        if age_days < 0 or age_days > max_age_days:
            reasons.append(f"stale_scan_{age_days}d")

    if reasons:
        return None, reasons

    age_days = (today - sdate).days
    lead_id = str(row.get("id") or row.get("lead_number") or "").strip()
    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    clean = {
        "id": lead_id,
        "lead_number": lead_id,
        "sku": str(row.get("sku") or f"SKU-{lead_id}").strip(),
        "zip": zip_code,
        "postal_code": zip_code,
        "address": addr,
        "property_address": addr,
        "corridor": str(row.get("corridor") or addr).strip(),
        "county": str(row.get("county") or "").strip(),
        "state": str(row.get("state") or "").strip(),
        "parcel_id": str(row.get("parcel_id") or "").strip(),
        "homeowner": owner,
        "lat": round(lat, 6),
        "lon": round(lon, 6),
        "has_structure": True,
        "ghost_structure": False,
        "ghost_holdout_days": 365,
        "canopy_reaches_target": True,
        "hazard": h_flags[0] if h_flags else (c_flags[0] if c_flags else ""),
        "hazard_flags": h_flags,
        "concern_flags": c_flags,
        "tree_of_concerns_flags": c_flags,
        "status": "available",
        "is_valid": True,
        "is_test_sweep": False,
        "released_to_d2": True,
        "age_days": age_days,
        "harvested_at": str(row.get("harvested_at") or now_iso),
        "routed_at": str(row.get("routed_at") or now_iso),
        "verified_at": sdate.isoformat(),
        "scan_date": sdate.isoformat(),
    }
    return clean, []

def main():
    ap = argparse.ArgumentParser(description="Validate & pre-release 4-gate verified property leads.")
    ap.add_argument("input_file", help="Input CSV or JSON parcel/canopy file")
    ap.add_argument("--state-file", default=os.path.join("data", "report_state.json"))
    ap.add_argument("--max-age-days", type=int, default=180)
    ap.add_argument("--replace-existing", action="store_true", help="Replace existing rows for imported ZIPs (and purge test sweeps)")
    ap.add_argument("--min-zip-leads", type=int, default=25, help="Exclude LOW INVENTORY ZIPs below this count")
    ap.add_argument("--apply", action="store_true", help="Write verified leads to report_state.json (default is dry-run)")
    args = ap.parse_args()

    raw_rows = load_rows(args.input_file)
    passed = []
    reject_counts = {}
    seen_addrs = set()
    seq_by_zip = {}

    for r in raw_rows:
        clean, reasons = validate_row(r, max_age_days=args.max_age_days)
        if not clean:
            for rsn in reasons:
                reject_counts[rsn] = reject_counts.get(rsn, 0) + 1
            continue
        dedup_key = f"{clean['zip']}|{_norm_street(clean['address'])}"
        if dedup_key in seen_addrs:
            reject_counts["duplicate_address"] = reject_counts.get("duplicate_address", 0) + 1
            continue
        seen_addrs.add(dedup_key)
        z = clean["zip"]
        seq_by_zip[z] = seq_by_zip.get(z, 0) + 1
        if not clean["id"]:
            clean["id"] = f"VER-{z}-{seq_by_zip[z]:04d}"
            clean["lead_number"] = clean["id"]
            clean["sku"] = f"SKU-{z}-{seq_by_zip[z]:04d}"
        passed.append(clean)

    print(f"=== 4-GATE LEAD VALIDATION SUMMARY ({'APPLY MODE' if args.apply else 'DRY RUN'}) ===")
    print(f"Total input rows scanned: {len(raw_rows)}")
    print(f"Total 4-gate verified:    {len(passed)}")
    if reject_counts:
        print("Rejected breakdown:", ", ".join(f"{k}={v}" for k, v in sorted(reject_counts.items(), key=lambda x: -x[1])))

    by_zip = {}
    for p in passed:
        by_zip.setdefault(p["zip"], []).append(p)
    print("\n--- Per-ZIP Sellable Bank Totals ---")
    for z in sorted(by_zip):
        zr = by_zip[z]
        hz = sum(1 for x in zr if x["hazard_flags"])
        cn = sum(1 for x in zr if not x["hazard_flags"] and x["concern_flags"])
        badge = "STRONG BANK" if len(zr) >= 75 else ("STARTER READY" if len(zr) >= 25 else "LOW INVENTORY")
        print(f"  ZIP {z}: {len(zr):4d} verified ({hz:4d} Hazard, {cn:4d} Concern) -> [{badge}]")

    if not args.apply:
        print("\nDry run complete — zero changes written to data/report_state.json.")
        return

    st = json.load(open(args.state_file, encoding="utf-8")) if os.path.exists(args.state_file) else {}
    existing = st.get("imported_leads") or []
    target_zips = set(by_zip.keys())
    if args.replace_existing:
        kept = [r for r in existing if not r.get("is_test_sweep") and str(r.get("zip") or "") not in target_zips]
    else:
        kept = list(existing)
    st["imported_leads"] = kept + passed
    with open(args.state_file, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=2)
    print(f"\nAPPLIED: Wrote {len(passed)} verified leads to {args.state_file} (total stored rows: {len(st['imported_leads'])}).")

if __name__ == "__main__":
    main()
