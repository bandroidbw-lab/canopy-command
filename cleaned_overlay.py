"""Non-destructive overlay helper for *_cleaned.json parcel data."""
import json
from pathlib import Path

_CLEANED_CACHE: dict[str, tuple[float, dict[str, dict]]] = {}


def _load_cleaned_index(cleaned_path: str | Path) -> dict[str, dict]:
    """Load a *_cleaned.json file keyed by parcel_id. Returns {} if missing."""
    p = Path(cleaned_path)
    if not p.exists():
        return {}
    mtime = p.stat().st_mtime
    cached = _CLEANED_CACHE.get(str(p))
    if cached and cached[0] == mtime:
        return cached[1]
    try:
        rows = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(rows, dict):
            rows = rows.get("records", [])
        idx = {
            str(r.get("parcel_id", "")).strip(): r
            for r in rows
            if str(r.get("parcel_id", "")).strip()
        }
        _CLEANED_CACHE[str(p)] = (mtime, idx)
        return idx
    except Exception:
        return {}


def enrich_with_cleaned(records: list[dict], cleaned_path: str | Path) -> list[dict]:
    """Return copies of records enriched with cleaned fields without mutating originals."""
    idx = _load_cleaned_index(cleaned_path)
    if not idx:
        return records
    out = []
    for r in records:
        pid = str(r.get("parcel_id", "")).strip()
        c = idx.get(pid)
        if not c:
            out.append(r)
            continue
        merged = dict(r)
        merged.setdefault("city_normalized", c.get("city_normalized"))
        merged.setdefault("owner_flags", c.get("owner_flags", []))
        merged.setdefault("improvval_cleaned", c.get("improvval"))
        out.append(merged)
    return out
