# D7 Callback Desk Setup Guide

## 1. Access, Multiple D7 Accounts & Single Shared Link
- **Single Shared Link:** All D7 callers use one portal link (`/d7/login` -> `/d7/live`).
- **Multiple D7 Accounts & Lockout:** Under **D2 Account (`/d2/account`)**, use **Add a D7** to create separate D7 username/password accounts and toggle **Active / Locked Out** individually at any time. Johnny can also open or log into D7 anytime to inspect the screen.
- Existing **D2**, **D3**, **D5**, and **D6** workflows remain unchanged.

## 2. Anchor Persistence, Dropdown Windows & Overrides
- **Anchor First:** The active anchor address sits at the top of `/d7/live` and persists across multi-day jobs until changed.
- **Dropdown Windows:** Re-assemble follow-up pools using dropdown selectors defaulting to **2 Weeks**, with **3 Weeks** and **30 Days** options.
- **Per-Case Human Override:** Schedule or recency conflicts require an explicit human override decision per case—never a blanket override.
- **Scope Limits:** Sold-only follow-up cards; no new hazard/concern identification; no lead buying or selling in D7; **Concerns** flip link at the top of a card appears only if tree concerns were already bought on that lead.

## 3. Centered Card, Call History & Hamstack Dispositions
- **Main Body:** Centered lead card with **Back**, **Next**, and **Calling** (`tel:` + copy) controls, optional **Concerns** flip link at the top (when tree concerns were already bought), and a compact **Call History** strip below showing prior attempts (such as yesterday's *No Answer*).
- **Hamstack Drawer:** Houses disposition buttons (**Appointment Set**, **Callback**, **No Answer**) and the **Stop Calling Me** checkbox (no `Dropped`), checking time slots against `d5_state`.

## 4. Reporting to D2 Reports
- All D7 call dispositions roll up into **D2 Reports (`/d2/reports`)**.
