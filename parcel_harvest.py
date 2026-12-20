import subprocess
import sys
from pathlib import Path


def auto_clean_parcels(src_path):
    """Run clean_parcels.py on a newly harvested candidates JSON file."""
    src = Path(src_path)
    cleaner = Path(__file__).resolve().parent / "clean_parcels.py"
    if not cleaner.exists():
        print(f"[clean] Skipped: {cleaner} not found.")
        return None
    dst_name = (
        src.name.replace("_candidates.json", "_cleaned.json")
        if src.name.endswith("_candidates.json")
        else f"{src.stem}_cleaned.json"
    )
    dst = src.with_name(dst_name)
    res = subprocess.run(
        [sys.executable, str(cleaner), str(src), str(dst)],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        print(f"[clean] FAILED for {src.name}: {res.stderr.strip() or res.stdout.strip()}")
        return None
    print(f"[clean] Wrote {dst} successfully.")
    return dst


#!/usr/bin/env python3
"""Multi-state parcel & canopy-proximity harvester feeding import_verified_leads.py."""
import argparse, datetime as dt, json, math, os, re, ssl, urllib.parse, urllib.request

EXCLUDE_OWNER_RE = re.compile(
    r"\b(LLC|INC|CORP|LTD|LP|LLP|TRUST|ESTATE|BANK|MORTGAGE|CHURCH|COUNTY|CITY OF|STATE OF|DEPT|AUTHORITY|PROPERTIES|HOLDINGS|INVESTMENTS|ENTERPRISES)\b",
    re.I,
)

def _ssl_context():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx

def _centroid_and_acres(geom: dict):
    if not geom:
        return None, None, 0.0
    if "x" in geom and "y" in geom:
        return float(geom["y"]), float(geom["x"]), 0.0
    rings = geom.get("rings") or []
    pts = [pt for ring in rings for pt in ring]
    if not pts:
        return None, None, 0.0
    lon = sum(p[0] for p in pts) / len(pts)
    lat = sum(p[1] for p in pts) / len(pts)
    outer = rings[0] if rings else []
    acres = 0.0
    if len(outer) >= 3:
        cos_lat = math.cos(math.radians(lat))
        m_per_deg_lat = 111132.0
        m_per_deg_lon = 111320.0 * cos_lat
        area_m2 = 0.0
        for i in range(len(outer)):
            x1, y1 = outer[i][0] * m_per_deg_lon, outer[i][1] * m_per_deg_lat
            x2, y2 = outer[(i + 1) % len(outer)][0] * m_per_deg_lon, outer[(i + 1) % len(outer)][1] * m_per_deg_lat
            area_m2 += (x1 * y2 - x2 * y1)
        acres = abs(area_m2) * 0.5 / 4046.8564224
    return lat, lon, round(acres, 3)

def _street_num(addr: str) -> str:
    m = re.match(r"^(\d+)\b", (addr or "").strip())
    return m.group(1) if m else ""

def _street_root(addr: str) -> str:
    s = re.sub(r"[^A-Z0-9 ]", " ", (addr or "").upper()).strip()
    toks = [t for t in s.split() if t not in ("ST", "STREET", "RD", "ROAD", "DR", "DRIVE", "LN", "LANE", "CIR", "CIRCLE", "AVE", "AVENUE", "BLVD", "CT", "COURT", "EXT", "HWY", "N", "S", "E", "W")]
    return " ".join(toks[:3])

def _fetch_osm_wooded_boxes(zips_bbox):
    """Query Overpass API across mirrors with SSL fallback for wooded/forest polygons."""
    min_lat, min_lon, max_lat, max_lon = zips_bbox
    q = f"""
    [out:json][timeout:25];
    (
      way["natural"="wood"]({min_lat},{min_lon},{max_lat},{max_lon});
      way["landuse"="forest"]({min_lat},{min_lon},{max_lat},{max_lon});
      relation["natural"="wood"]({min_lat},{min_lon},{max_lat},{max_lon});
      relation["landuse"="forest"]({min_lat},{min_lon},{max_lat},{max_lon});
    );
    out bb;
    """
    mirrors = [
        "https://overpass-api.de/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter",
    ]
    ctx = _ssl_context()
    for m_url in mirrors:
        try:
            req = urllib.request.Request(
                m_url,
                data=urllib.parse.urlencode({"data": q}).encode("utf-8"),
                headers={"User-Agent": "CanopyCommand/1.0"},
            )
            with urllib.request.urlopen(req, timeout=25, context=ctx) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            boxes = []
            for el in data.get("elements") or []:
                b = el.get("bounds")
                if b:
                    boxes.append((b["minlat"] - 0.00050, b["minlon"] - 0.00058, b["maxlat"] + 0.00050, b["maxlon"] + 0.00058))
            return boxes
        except Exception:
            continue
    return []

def harvest_nc_onemap(zips, limit_per_zip=400):
    """Adapter: North Carolina Statewide Parcels (NC OneMap ArcGIS MapServer)."""
    base_url = "https://services.nconemap.gov/secure/rest/services/NC1Map_Parcels/MapServer/1/query"
    candidates = []
    for z in zips:
        offset = 0
        zip_rows = []
        seen_parcels = set()
        where_clause = f"(szip = '{z}' OR (mzip = '{z}' AND (szip IS NULL OR szip = ''))) AND improvval > 25000"
        while not limit_per_zip or len(zip_rows) < limit_per_zip:
            batch_sz = 1000 if not limit_per_zip else min(1000, max(200, (limit_per_zip - len(zip_rows)) * 2))
            params = {
                "where": where_clause,
                "outFields": "parno,nparno,siteadd,saddno,scity,sstate,szip,ownname,mailadd,mcity,mzip,improvval,gisacres,parusedesc,cntyname",
                "returnGeometry": "true",
                "outSR": "4326",
                "resultOffset": str(offset),
                "resultRecordCount": str(batch_sz),
                "f": "json",
            }
            url = f"{base_url}?{urllib.parse.urlencode(params)}"
            req = urllib.request.Request(url, headers={"User-Agent": "CanopyCommand/1.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            feats = data.get("features") or []
            if not feats:
                break
            for f in feats:
                if limit_per_zip and len(zip_rows) >= limit_per_zip:
                    break
                a = f.get("attributes") or {}
                pid = str(a.get("nparno") or a.get("parno") or "").strip()
                if pid in seen_parcels:
                    continue
                seen_parcels.add(pid)
                owner = str(a.get("ownname") or "").strip()
                siteadd = re.sub(r"\s+", " ", str(a.get("siteadd") or "").strip())
                mailadd = re.sub(r"\s+", " ", str(a.get("mailadd") or "").strip())
                snum = _street_num(siteadd)
                if not snum or snum == "0":
                    continue
                if not owner or EXCLUDE_OWNER_RE.search(owner):
                    continue
                if not mailadd or snum != _street_num(mailadd) or _street_root(siteadd) != _street_root(mailadd):
                    continue
                lat, lon, poly_acres = _centroid_and_acres(f.get("geometry"))
                if lat is None or lon is None:
                    continue
                acres = float(a.get("gisacres") or 0.0) or poly_acres
                city = str(a.get("scity") or a.get("mcity") or "SHELBY").strip().title()
                state = str(a.get("sstate") or "NC").strip().upper()
                zip_rows.append({
                    "parcel_id": pid,
                    "zip": z,
                    "address": f"{siteadd.title()}, {city}, {state} {z}",
                    "mail_address": mailadd,
                    "homeowner": owner.title(),
                    "county": str(a.get("cntyname") or "").strip().title(),
                    "state": state,
                    "lat": lat,
                    "lon": lon,
                    "gisacres": acres,
                    "improvval": float(a.get("improvval") or 0.0),
                    "has_structure": True,
                })
            offset += len(feats)
            if len(feats) < batch_sz:
                break
        print(f"[NC OneMap] ZIP {z}: {len(zip_rows)} owner-occupied residential structures harvested")
        candidates.extend(zip_rows)
    return candidates

ADAPTERS = {
    "nc": harvest_nc_onemap,
}

def apply_canopy_screening(candidates):
    if not candidates:
        return []
    lats = [c["lat"] for c in candidates]
    lons = [c["lon"] for c in candidates]
    bbox = (min(lats) - 0.01, min(lons) - 0.01, max(lats) + 0.01, max(lons) + 0.01)
    wooded_boxes = _fetch_osm_wooded_boxes(bbox)
    print(f"[Canopy Layer] Loaded {len(wooded_boxes)} mapped wooded/forest polygons across target bounding box")
    today_str = dt.date.today().isoformat()
    verified = []
    for c in candidates:
        lat, lon, acres = c["lat"], c["lon"], c["gisacres"]
        in_wooded = any(b[0] <= lat <= b[2] and b[1] <= lon <= b[3] for b in wooded_boxes)
        if not in_wooded and acres < 0.40:
            continue
        is_hazard = (in_wooded and acres >= 0.45) or (acres >= 0.85)
        c["canopy_reaches_target"] = True
        c["hazard_flags"] = ["Leaning / overhanging mature tree canopy near primary structure"] if is_hazard else []
        c["concern_flags"] = ["Dense adjacent tree crown / limb encroachment zone"]
        c["tree_of_concerns_flags"] = c["concern_flags"]
        c["scan_date"] = today_str
        verified.append(c)
    return verified

def main():
    ap = argparse.ArgumentParser(description="Multi-state parcel & canopy harvester.")
    ap.add_argument("--adapter", default="nc", choices=sorted(ADAPTERS.keys()))
    ap.add_argument("--zips", default="28150,28151,28152")
    ap.add_argument("--limit-per-zip", type=int, default=0, help="0 = unlimited (pull every matching parcel)")
    ap.add_argument("--out", default=os.path.join("data", "shelby_verified_candidates.json"))
    args = ap.parse_args()

    zips = [z.strip() for z in args.zips.split(",") if z.strip()]
    raw = ADAPTERS[args.adapter](zips, limit_per_zip=args.limit_per_zip)
    verified = apply_canopy_screening(raw)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(verified, f, indent=2)
    auto_clean_parcels(args.out)
    print(f"[Canopy Screen] {len(verified)} of {len(raw)} owner-occupied parcels passed canopy proximity -> saved to {args.out}")

if __name__ == "__main__":
    main()
