import os
from pathlib import Path
import pytest
from playwright.sync_api import Page, expect

BASE_URL = os.environ.get("TEST_BASE_URL", "http://127.0.0.1:5000")
D8_FILE_URI = Path("d8-site/index.html").resolve().as_uri()


def test_d8_static_site_cluster_preview_and_agreement(page: Page):
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))

    page.goto(D8_FILE_URI)
    expect(page.locator("h1")).to_contain_text("$1.00")

    # Test ROI calculator sliders
    page.locator("#ticketRange").fill("2500")
    page.locator("#ticketRange").dispatch_event("input")
    page.locator("#closeRange").fill("4")
    page.locator("#closeRange").dispatch_event("input")
    expect(page.locator("#revVal")).to_have_text("$10,000")

    # Test live 6-ZIP cluster preview & 5-field form
    page.fill("#companyName", "Test Ridge Tree Care")
    page.fill("#ownerName", "Alex Morgan")
    page.fill("#mobilePhone", "555-867-5309")
    page.fill("#yardAddress", "100 Main St, Shelby, NC")
    page.fill("#primaryZip", "28150")

    expect(page.locator("#zipChips")).to_contain_text("28150")
    page.check("#agreeTerms")
    page.click("#pilotForm button[type='submit']")
    expect(page.locator("#successBanner")).to_be_visible()
    assert not errors, f"Uncaught JS errors on D8: {errors}"


def test_stage1_pricing_api_and_d9_outreach_desk(page: Page):
    # Verify sitewide Stage 1 pricing & Johnny's $0 Due override
    api_resp = page.request.get(f"{BASE_URL}/api/pricing/stage1")
    assert api_resp.ok, f"Expected 200 from /api/pricing/stage1, got {api_resp.status}"
    payload = api_resp.json()
    assert payload["pricing"]["start_hold_usd"] == 1.00
    assert payload["pricing"]["lead_price_usd"] == 8.00
    assert payload["pricing"]["post_trial_cluster_monthly_usd"] == 99.00
    assert payload["pricing"]["founding_partner_override"]["partner"] == "Johnny"
    assert payload["pricing"]["founding_partner_override"]["monthly_due_usd"] == 0.00

    # Open D9 Outreach Desk, rotate hook, inspect complete resulting post, and test Save & Post
    page.goto(f"{BASE_URL}/d9")
    expect(page.locator("h2").first).to_contain_text("Daily D8 Ad & Hook Composer")
    initial_preview = page.locator("#resultingPost").inner_text()
    assert len(initial_preview) > 80

    page.click("#regenerateBtn")
    rotated_preview = page.locator("#resultingPost").inner_text()
    assert rotated_preview != initial_preview

    with page.expect_response(lambda r: "/api/d9/save-and-post" in r.url) as resp_info:
        page.click("#saveAndPostBtn")
    save_resp = resp_info.value
    assert save_resp.status in (200, 429)
    expect(page.locator("#statusMsg")).to_be_visible()


def test_internal_links_health_check(page: Page):
    # Crawls public/reachable links from /d9 and verifies zero 404/500 responses
    page.goto(f"{BASE_URL}/d9")
    hrefs = page.eval_on_selector_all(
        "a[href^='/']",
        "els => [...new Set(els.map(e => e.getAttribute('href')))]"
    )
    for href in hrefs:
        resp = page.request.get(f"{BASE_URL}{href}")
        assert resp.status < 500, f"Server error {resp.status} on {href}"
        assert resp.status != 404, f"Broken link 404 on {href}"
