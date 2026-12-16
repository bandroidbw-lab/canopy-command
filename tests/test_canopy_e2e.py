import os
import json
from pathlib import Path
import pytest
from playwright.sync_api import Page, expect

BASE_URL = os.environ.get("TEST_BASE_URL", "http://127.0.0.1:5000")
D8_URL = os.environ.get("TEST_D8_URL", Path("d8-site/index.html").resolve().as_uri())
TEST_USERNAME = os.environ.get("TEST_USERNAME", "")
TEST_PASSWORD = os.environ.get("TEST_PASSWORD", "")


def _login_to_d2(page: Page):
    page.goto(f"{BASE_URL}/login")
    if "/login" not in page.url:
        return
    if not TEST_USERNAME or not TEST_PASSWORD:
        pytest.skip("Set TEST_USERNAME and TEST_PASSWORD env vars to run authenticated D2 tests.")

    user_input = page.locator("input[name='username'], input#username, input[type='text']").first
    pass_input = page.locator("input[name='password'], input#password, input[type='password']").first
    user_input.fill(TEST_USERNAME)
    pass_input.fill(TEST_PASSWORD)
    page.locator("button[type='submit'], input[type='submit']").first.click()
    page.wait_for_load_state("networkidle")
    assert "/login" not in page.url, "D2 login failed — check TEST_USERNAME and TEST_PASSWORD."


def test_d8_site_cluster_preview_and_supabase_payload(page: Page):
    errors = []
    captured_payloads = []
    page.on("pageerror", lambda err: errors.append(str(err)))

    # Intercept Supabase REST insert so automated tests verify the exact payload without polluting production DB
    def handle_supabase(route):
        body = route.request.post_data_json
        captured_payloads.append(body)
        route.fulfill(status=201, content_type="application/json", body="")

    page.route("**/rest/v1/d8_pilot_leads*", handle_supabase)

    page.goto(D8_URL)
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

    assert len(captured_payloads) == 1, "Expected 1 Supabase insert request from D8 form"
    sent = captured_payloads[0]
    assert sent["company_name"] == "Test Ridge Tree Care"
    assert sent["primary_zip"] == "28150"
    assert sent["agreed_terms"] is True
    assert not errors, f"Uncaught JS errors on D8: {errors}"


def test_stage1_pricing_api_and_d9_outreach_desk(page: Page):
    api_resp = page.request.get(f"{BASE_URL}/api/pricing/stage1")
    assert api_resp.ok, f"Expected 200 from /api/pricing/stage1, got {api_resp.status}"
    payload = api_resp.json()
    assert payload["pricing"]["start_hold_usd"] == 1.00
    assert payload["pricing"]["lead_price_usd"] == 8.00
    assert payload["pricing"]["post_trial_cluster_monthly_usd"] == 99.00
    assert payload["pricing"]["founding_partner_override"]["partner"] == "Johnny"
    assert payload["pricing"]["founding_partner_override"]["monthly_due_usd"] == 0.00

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


def test_authenticated_d2_buy_leads_drawer_zip_counts_and_nav(page: Page):
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))

    _login_to_d2(page)
    page.goto(f"{BASE_URL}/d2")
    page.wait_for_load_state("networkidle")

    ham_open = page.locator("#d2-ham-open, [data-drawer-open], button:has-text('Menu')").first
    if ham_open.count() > 0 and ham_open.is_visible():
        ham_open.click()

    buy_leads_toggle = page.locator("summary:has-text('Buy Leads'), a:has-text('Buy Leads'), button:has-text('Buy Leads')").first
    expect(buy_leads_toggle).to_be_visible()
    buy_leads_toggle.click()

    drawer_text = page.locator("body").inner_text()
    assert any(z in drawer_text for z in ("28150", "28152", "28073", "28086", "28090")), (
        "Expected Shelby cluster ZIP counts (28150/28152/28073/28086/28090) in D2 Buy Leads view."
    )

    nav_hrefs = page.eval_on_selector_all(
        "a[href]",
        "els => [...new Set(els.map(e => e.getAttribute('href')).filter(h => h && h.startsWith('/')))]"
    )
    target_paths = [
        h for h in nav_hrefs
        if any(seg in h.lower() for seg in ("d3", "d5", "d7", "d9", "buy", "lead"))
    ]
    for path in target_paths:
        resp = page.request.get(f"{BASE_URL}{path}")
        assert resp.status < 500, f"Server error {resp.status} on D2 nav link {path}"
        assert resp.status != 404, f"Broken 404 on D2 nav link {path}"

    assert not errors, f"Uncaught JS errors on D2: {errors}"


def test_internal_links_health_check(page: Page):
    page.goto(f"{BASE_URL}/d9")
    hrefs = page.eval_on_selector_all(
        "a[href^='/']",
        "els => [...new Set(els.map(e => e.getAttribute('href')))]"
    )
    for href in hrefs:
        resp = page.request.get(f"{BASE_URL}{href}")
        assert resp.status < 500, f"Server error {resp.status} on {href}"
        assert resp.status != 404, f"Broken link 404 on {href}"
