#!/usr/bin/env python3
"""Verify local and live Canopy Command sellable-lead inventory counts and invariants."""
import json
import os
import sys
import time
import urllib.error
import urllib.request

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import server

TERRITORY_ZIPS = ["28150", "28151", "28152", "28073", "28086", "28090"]
EXPECTED_PER_ZIP = {
    "28150": (1971, 2330, 4301),
    "28151": (0, 0, 0),
    "28152": (1438, 2025, 3463),
    "28073": (400, 262, 662),
    "28086": (1718, 1904, 3622),
    "28090": (931, 237, 1168),
}
LIVE_BASE_URL = os.environ.get(
    "CANOPY_LIVE_URL", "https://canopy-command-d2-member.onrender.com"
).rstrip("/")


def validate_payload(payload, label):
    assert isinstance(payload, dict) and payload.get("ok") is True, f"{label}: invalid response {payload}"
    seen_zips = set()
    for row in payload.get("per_zip") or []:
        z = str(row.get("zip") or "").strip()
        h = int(row.get("hazard") or 0)
        c = int(row.get("concern") or 0)
        u = int(row.get("unique_parcels") or 0)
        assert h >= 0 and c >= 0 and u >= 0, f"{label}: negative count on {z}: {(h, c, u)}"
        assert h + c == u, f"{label}: math mismatch on {z}: {h} + {c} != {u}"
        if z in EXPECTED_PER_ZIP:
            assert (h, c, u) == EXPECTED_PER_ZIP[z], (
                f"{label}: drift on {z}: got {(h, c, u)}, expected {EXPECTED_PER_ZIP[z]}"
            )
        seen_zips.add(z)
    assert seen_zips == set(TERRITORY_ZIPS), f"{label}: missing ZIPs {set(TERRITORY_ZIPS) - seen_zips}"

    totals = payload.get("totals") or {}
    th = int(totals.get("hazard") or 0)
    tc = int(totals.get("concern") or 0)
    tu = int(totals.get("unique_parcels") or 0)
    assert th + tc == tu, f"{label}: total math mismatch {th} + {tc} != {tu}"
    assert (th, tc, tu) == (6458, 6758, 13216), f"{label}: unexpected totals {(th, tc, tu)}"


def fetch_live(url):
    with urllib.request.urlopen(url, timeout=25) as live_resp:
        assert live_resp.status == 200, f"Live HTTP {live_resp.status}"
        return json.loads(live_resp.read().decode("utf-8"))


def main():
    args = sys.argv[1:]
    local_only = "--local-only" in args
    wait_mode = "--wait" in args

    max_wait_sec = 240
    poll_interval_sec = 8
    for i, arg in enumerate(args):
        if arg == "--timeout" and i + 1 < len(args):
            max_wait_sec = max(10, int(args[i + 1]))
        elif arg.startswith("--timeout="):
            max_wait_sec = max(10, int(arg.split("=", 1)[1]))
        elif arg == "--interval" and i + 1 < len(args):
            poll_interval_sec = max(2, int(args[i + 1]))
        elif arg.startswith("--interval="):
            poll_interval_sec = max(2, int(arg.split("=", 1)[1]))

    query = "/api/d2/zip-summary?zips=" + ",".join(TERRITORY_ZIPS)

    client = server.app.test_client()
    resp = client.get(query)
    assert resp.status_code == 200, f"Local HTTP {resp.status_code}"
    local_data = resp.get_json()
    validate_payload(local_data, "LOCAL")

    locked_all = sorted(server._all_d2_locked_zips())
    assert locked_all == sorted(TERRITORY_ZIPS), f"Territory lock drift: {locked_all}"
    assert sorted(server._all_d2_locked_zips(exclude_tenant_id="baileys")) == [], "Bailey self-lock drift"

    if not local_only:
        deadline = time.monotonic() + (max_wait_sec if wait_mode else 0)
        attempt = 0
        last_err = None
        while True:
            attempt += 1
            try:
                live_data = fetch_live(LIVE_BASE_URL + query)
                validate_payload(live_data, "LIVE")
                assert live_data["totals"] == local_data["totals"], (
                    f"Live vs local mismatch: {live_data['totals']} vs {local_data['totals']}"
                )
                break
            except Exception as exc:
                last_err = exc
                if not wait_mode or time.monotonic() >= deadline:
                    raise
                print(
                    f"[--wait] Attempt {attempt} not ready yet ({exc}); retrying in {poll_interval_sec}s..."
                )
                time.sleep(poll_interval_sec)

    mode = "LOCAL ONLY" if local_only else ("LOCAL + LIVE (--wait)" if wait_mode else "LOCAL + LIVE")
    print(f"ALL VALIDATION CHECKS PASSED ({mode}): {json.dumps(local_data['totals'])}")


if __name__ == "__main__":
    main()
