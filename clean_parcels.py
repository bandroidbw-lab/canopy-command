import ast, json, re, sys
from collections import Counter
from pathlib import Path
from typing import Any

CITY_FIXES = {
    "kings mountian": "Kings Mountain", "king mountain": "Kings Mountain",
    "kings mountains": "Kings Mountain", "kngs mountain": "Kings Mountain",
    "kings mountain": "Kings Mountain", "grover": "Grover", "kingstown": "Kingstown",
    "kings mtn": "Kings Mountain",
    "kings mtn city": "Kings Mountain",
    "kings moutnain": "Kings Mountain",
    "kigns mountain": "Kings Mountain",
    "king mtn": "Kings Mountain",
    "kings mounatin": "Kings Mountain",
    "kings moutain": "Kings Mountain",
    "lawndale rd": "Lawndale",
    "shlby": "Shelby",
    "helby": "Shelby",
    "shelb": "Shelby",
    "shelbydria": "Shelby",
    "kingston": "Kingstown",
    "connelly spring": "Connelly Springs",


}
OWNER_FLAG_PATTERNS = [
    ("heir_or_estate", re.compile(r"\b(heirs?|estate|est\.?|descendants?)\b", re.I)),
    ("life_estate", re.compile(r"\blife\s*est\b|\blife\s*estate\b", re.I)),
    ("trust_or_llc", re.compile(r"\b(trust|rev(?:ocable)?|living\s*trust|llc|inc\.?|corp\.?)\b", re.I)),
]
MAIL_NOISE_RE = re.compile(r"(?:\s+#|\s+(?:AC|ACR|ACRES?|DRI|TBD))+\s*$", re.I)
WS_RE = re.compile(r"\s+")

def load_records_tolerant(raw_text: str) -> tuple[list[dict[str, Any]], bool]:
    text = raw_text.strip()
    if not text: return [], False
    for loader in (json.loads, ast.literal_eval):
        try:
            data = loader(text)
            if isinstance(data, list): return [r for r in data if isinstance(r, dict)], False
        except Exception: pass
    records, depth, start, in_str, esc = [], 0, None, None, False
    for i, ch in enumerate(text):
        if esc: esc = False; continue
        if in_str:
            if ch == "\\": esc = True
            elif ch == in_str: in_str = None
            continue
        if ch in ("'", '"'): in_str = ch
        elif ch == "{":
            if depth == 0: start = i
            depth += 1
        elif ch == "}":
            if depth > 0:
                depth -= 1
                if depth == 0 and start is not None:
                    block = text[start:i + 1]
                    for loader in (ast.literal_eval, json.loads):
                        try:
                            parsed = loader(block)
                            if isinstance(parsed, dict): records.append(parsed); break
                        except Exception: pass
                    start = None
    return records, True

def clean_mail_address(v: Any) -> str:
    if not isinstance(v, str): return ""
    s = WS_RE.sub(" ", v.strip())
    while (nxt := MAIL_NOISE_RE.sub("", s).strip(" ,;")) != s: s = nxt
    return s

def normalize_city(v: Any) -> str:
    if not isinstance(v, str): return ""
    s = WS_RE.sub(" ", v.strip())
    return CITY_FIXES.get(s.lower(), s.title())

def extract_improvement_value(rec: dict[str, Any]) -> float:
    for k in ("improvval", "improvement_value", "imp_val", "impr_val", "building_value", "structure_value", "assessed_improvement"):
        v = rec.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool): return float(v)
        if isinstance(v, str):
            m = re.sub(r"[^0-9.]", "", v)
            if m:
                try: return float(m)
                except ValueError: pass
    return 0.0

def process_parcels(raw_text: str) -> dict[str, Any]:
    records, truncated = load_records_tolerant(raw_text)
    req = {"tier_label", "hazard_flags", "concern_flags", "investigated", "sell_ready"}
    issues, cities, districts, tiers, flags = Counter(), Counter(), Counter(), Counter(), Counter()
    acres, imp_total, imp_flagged, missing_phone, cleaned = [], 0.0, 0.0, 0, []
    for i, r in enumerate(records):
        if miss := sorted(req - set(r.keys())): issues[f"missing_keys:{','.join(miss)}"] += 1
        owner = str(r.get("homeowner") or r.get("owner") or r.get("owner_name") or "").strip()
        if not owner: issues["missing_owner"] += 1
        if not str(r.get("phone") or "").strip(): missing_phone += 1
        raw_addr = str(r.get("address") or "")
        raw_city = r.get("city") or r.get("address_city") or (raw_addr.split(",")[1].strip() if "," in raw_addr else "")
        city = normalize_city(raw_city)
        if city and city != "1" and city.lower() != "uninc":
            if city.endswith(" Fd"):
                districts[city] += 1
            else:
                cities[city] += 1
        oflags = [lbl for lbl, pat in OWNER_FLAG_PATTERNS if pat.search(owner)]
        for f in oflags: flags[f] += 1
        tiers[str(r.get("tier_label") or "Unknown")] += 1
        if isinstance(r.get("gisacres"), (int, float)) and not isinstance(r.get("gisacres"), bool):
            acres.append(float(r["gisacres"]))
        imp = extract_improvement_value(r)
        imp_total += imp
        if oflags: imp_flagged += imp
        if r.get("sell_ready") is True and not r.get("investigated"):
            issues[f"row_{i}:sell_ready_without_investigated"] += 1
        cleaned.append({**r, "city_normalized": city, "mail_address_clean": clean_mail_address(r.get("mail_address", "")),
                        "owner_flags": oflags, "improvement_value_parsed": imp})
    return {
        "truncated_input_recovered": truncated, "record_count": len(records), "missing_phone_count": missing_phone,
        "tier_counts": dict(tiers), "city_counts": dict(cities), "district_counts": dict(districts), "owner_flag_counts": dict(flags),
        "acres_min": min(acres) if acres else None, "acres_max": max(acres) if acres else None,
        "total_improvement_value": round(imp_total, 2), "flagged_owner_improvement_value": round(imp_flagged, 2),
        "validation_issues": dict(issues), "records": cleaned,
    }

def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python clean_parcels.py <input_export.txt|json> [output_cleaned.json]"); raise SystemExit(1)
    report = process_parcels(Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace"))
    print(json.dumps({k: v for k, v in report.items() if k != "records"}, indent=2))
    if len(sys.argv) >= 3:
        Path(sys.argv[2]).write_text(json.dumps(report["records"], indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
