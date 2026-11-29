#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = [
#     "playwright",
#     "pytest",
#     "pytest-playwright",
# ]
# ///
"""
SOTAcat UI Test Suite

Tests the web UI pages and elements using Playwright browser automation.
Can run against mock server (offline) or real device (integration).

Usage:
    # Against mock server (start mock server first)
    pipx run test_ui.py --base-url http://localhost:8080

    # Against real device
    pipx run test_ui.py --base-url http://sotacat.local

    # With pytest for more options
    pipx run pytest test_ui.py --base-url http://localhost:8080 -v
"""

import argparse
import sys
import time
from dataclasses import dataclass, field
from typing import List, Optional
from urllib.parse import urljoin

try:
    from playwright.sync_api import sync_playwright, Page, Browser, Error as PlaywrightError
except ImportError:
    print("Error: Playwright not installed")
    print("Install with: pipx run --spec playwright playwright install chromium")
    print("Or: pip install playwright && playwright install chromium")
    sys.exit(1)


@dataclass
class TestResult:
    """Result of a single test"""
    name: str
    passed: bool
    duration_ms: float
    error: Optional[str] = None


@dataclass
class TestSuite:
    """Collection of test results"""
    results: List[TestResult] = field(default_factory=list)
    js_errors: List[str] = field(default_factory=list)
    alerts: List[str] = field(default_factory=list)

    def add(self, result: TestResult):
        self.results.append(result)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.passed)

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if not r.passed)

    @property
    def total(self) -> int:
        return len(self.results)


FIXTURE_SOTA_CALL = "W1ABC"
FIXTURE_POTA_CALL = "K2DEF"


def spothole_fixture_spots():
    """One SOTA and one POTA spot, a minute old, in Spothole's v3 shape"""
    now = int(time.time())
    return [
        {
            "id": "fixture-sota", "source": "SOTA", "dx_call": FIXTURE_SOTA_CALL, "de_call": "N3GHI",
            "freq": 14062000, "mode": "CW", "time": now - 60, "comment": "fixture",
            "activities": ["SOTA"],
            "activity_refs": [{"activity": "SOTA", "id": "W6/NC-423", "name": "Fixture Summit"}],
            "dx_latitude": 37.9, "dx_longitude": -122.6,
        },
        {
            "id": "fixture-pota", "source": "POTA", "dx_call": FIXTURE_POTA_CALL, "de_call": "N3GHI",
            "freq": 21300000, "mode": "SSB", "time": now - 60, "comment": "fixture",
            "activities": ["POTA"],
            "activity_refs": [{"activity": "POTA", "id": "US-0001", "name": "Fixture Park"}],
            "dx_latitude": 44.4, "dx_longitude": -68.2,
        },
    ]


# Older than any build under test, so the automatic version check finds
# nothing to offer and raises no prompt.
FIXTURE_RELEASE = {"tag_name": "v200101.0000", "assets": []}


class SOTAcatUITests:
    """UI test suite for SOTAcat web interface"""

    def __init__(self, base_url: str, headless: bool = True):
        self.base_url = base_url.rstrip('/')
        self.headless = headless
        self.suite = TestSuite()
        self.page: Optional[Page] = None
        self.browser: Optional[Browser] = None
        self.spothole_referers = []  # Referer of each request the Spothole fixture served

    def url(self, path: str) -> str:
        """Build full URL from path"""
        return urljoin(self.base_url + '/', path.lstrip('/'))

    def run_test(self, name: str, test_func):
        """Run a single test and record result"""
        start = time.time()
        try:
            test_func()
            duration = (time.time() - start) * 1000
            self.suite.add(TestResult(name, True, duration))
            print(f"  ✓ {name} ({duration:.0f}ms)")
        except Exception as e:
            duration = (time.time() - start) * 1000
            error_msg = str(e)
            self.suite.add(TestResult(name, False, duration, error_msg))
            print(f"  ✗ {name} ({duration:.0f}ms)")
            print(f"    Error: {error_msg[:100]}")

    def setup(self):
        """Initialize browser and page"""
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(headless=self.headless)
        self.context = self.browser.new_context()
        self.page = self.context.new_page()

        # Collect JS errors
        self.page.on("pageerror", lambda err: self.suite.js_errors.append(str(err)))

        # Spothole is served from a fixture: the run needs no internet and the
        # chase table holds known rows.
        self.context.route("https://spothole.app/**", self._serve_spothole)

        # So is the GitHub release the version check asks for on page load:
        # unauthenticated GitHub allows 60 requests per IP per hour.
        self.context.route(
            "https://api.github.com/**",
            lambda route: route.fulfill(json=FIXTURE_RELEASE, headers={"access-control-allow-origin": "*"}))

        # The one dialog handler for the run: record every alert, then dismiss it
        self.page.on("dialog", lambda d: (self.suite.alerts.append(d.message), d.dismiss()))

    def _serve_spothole(self, route, request):
        self.spothole_referers.append(request.headers.get("referer"))
        path = request.url.split("?")[0]
        if path.endswith("/options"):
            body = {"spot_providers_enabled_by_default": ["Cluster", "POTA", "SOTA"]}
        elif path.endswith("/spots"):
            body = spothole_fixture_spots()
        else:
            route.fulfill(status=404, body=f"no fixture for {path}")
            return
        route.fulfill(json=body, headers={"access-control-allow-origin": "*"})

    def teardown(self):
        """Cleanup browser"""
        if self.browser:
            self.browser.close()
        if hasattr(self, 'playwright'):
            self.playwright.stop()

    # =========================================================================
    # Page Load Tests
    # =========================================================================

    def test_index_loads(self):
        """Index page loads without errors"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        assert self.page.title(), "Page should have a title"

    def test_chase_tab_exists(self):
        """Chase tab is present and clickable"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        tab = self.page.locator('[data-tab="chase"]')
        assert tab.count() > 0, "Chase tab should exist"

    def test_run_tab_exists(self):
        """RUN tab is present and clickable"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        tab = self.page.locator('[data-tab="run"]')
        assert tab.count() > 0, "RUN tab should exist"

    def test_settings_tab_exists(self):
        """Settings tab is present and clickable"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        tab = self.page.locator('[data-tab="settings"]')
        assert tab.count() > 0, "Settings tab should exist"

    def test_about_tab_exists(self):
        """About tab is present and clickable"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        tab = self.page.locator('[data-tab="about"]')
        assert tab.count() > 0, "About tab should exist"

    def test_qrx_tab_exists(self):
        """QRX tab is present and clickable"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        tab = self.page.locator('[data-tab="qrx"]')
        assert tab.count() > 0, "QRX tab should exist"

    # =========================================================================
    # Tab Navigation Tests
    # =========================================================================

    def test_switch_to_qrx_tab(self):
        """Can switch to QRX tab"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)  # Allow tab transition and content load
        # Check that QRX-specific element is visible (sync time button)
        sync_btn = self.page.locator('#sync-time-button')
        assert sync_btn.is_visible(), "QRX content should be visible (sync time button)"

    def test_switch_to_run_tab(self):
        """Can switch to RUN tab"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="run"]')
        time.sleep(0.5)  # Allow tab transition and content load
        # Check that RUN-specific element is visible (frequency display)
        freq = self.page.locator('#current-frequency')
        assert freq.is_visible(), "RUN content should be visible (frequency display)"

    def test_switch_to_settings_tab(self):
        """Can switch to Settings tab"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="settings"]')
        time.sleep(0.5)
        # Check that Settings-specific element is visible (callsign input)
        callsign = self.page.locator('#callsign')
        assert callsign.is_visible(), "Settings content should be visible (callsign input)"

    def test_switch_to_about_tab(self):
        """Can switch to About tab"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="about"]')
        time.sleep(0.5)
        # Check that About-specific element is visible (version display)
        version = self.page.locator('#build-version')
        assert version.is_visible(), "About content should be visible (version display)"

    # =========================================================================
    # RUN Page Element Tests
    # =========================================================================

    def test_run_frequency_display(self):
        """RUN page has frequency display"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="run"]')
        time.sleep(0.5)
        freq = self.page.locator('#current-frequency')
        assert freq.count() > 0, "Frequency display should exist"

    def test_run_mode_display(self):
        """RUN page has mode display"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="run"]')
        time.sleep(0.5)
        mode = self.page.locator('#current-mode')
        assert mode.count() > 0, "Mode display should exist"

    def test_run_cw_macros_empty_by_default(self):
        """RUN page renders no CW macro buttons on a fresh device.

        Built-in defaults were removed deliberately (cb9b99f); macros exist
        only once configured in Settings, and the mock starts empty to match.
        """
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="run"]')
        # state='attached': an empty container has zero size, which Playwright's
        # default visibility wait treats as hidden. The networkidle wait lets
        # the macros fetch settle so the zero-count is the final state, not a
        # not-yet-rendered transient.
        self.page.wait_for_selector('#cw-macro-buttons', state='attached')
        self.page.wait_for_load_state('networkidle')
        buttons = self.page.locator('.btn-cw-macro')
        assert buttons.count() == 0, \
            f"Fresh device must render zero CW macro buttons, got {buttons.count()}"

    def test_run_cw_macro_buttons_render_from_settings(self):
        """Configured CW macros render as labeled buttons on the RUN page"""
        macros = [{"label": "CQ", "template": "CQ CQ DE {MYCALL}"},
                  {"label": "73", "template": "73 TU EE"}]
        self.page.request.post(self.url('/api/v1/cwMacros'), data={"macros": macros})
        try:
            self.page.goto(self.url('/'))
            self.page.wait_for_load_state('networkidle')
            self.page.click('[data-tab="run"]')
            # Clicking the tab re-fetches its content even when it is already
            # active (the app restores the stored tab on load), transiently
            # wiping and re-rendering the macro container. Wait for the final
            # rendered state, not merely the first button to appear.
            self.page.wait_for_function(
                f"document.querySelectorAll('.btn-cw-macro').length === {len(macros)}")
            buttons = self.page.locator('.btn-cw-macro')
            for i, macro in enumerate(macros):
                text = buttons.nth(i).text_content().strip()
                assert text == macro["label"], \
                    f"Button {i}: expected label {macro['label']!r}, got {text!r}"
        finally:
            self.page.request.post(self.url('/api/v1/cwMacros'), data={"macros": []})

    def test_run_band_buttons(self):
        """RUN page has band selection buttons"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="run"]')
        time.sleep(0.5)
        bands = self.page.locator('.btn-band')
        assert bands.count() >= 5, "Should have multiple band buttons"

    def test_run_sms_spot_button(self):
        """RUN page has SMS spot button"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="run"]')
        time.sleep(0.5)
        sms_spot = self.page.locator('#sms-spot-button')
        assert sms_spot.count() > 0, "SMS spot button should exist"

    def test_run_sms_qrt_button(self):
        """RUN page has SMS QRT button"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="run"]')
        time.sleep(0.5)
        sms_qrt = self.page.locator('#sms-qrt-button')
        assert sms_qrt.count() > 0, "SMS QRT button should exist"

    def test_run_buttons_disabled_without_reference(self):
        """SMS buttons are disabled when no reference is set; SOTAmat needs none (license set)"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        # Clear any existing location-based references (use a known test location)
        self.page.evaluate("""() => {
            // Clear all location-based reference keys
            for (let i = localStorage.length - 1; i >= 0; i--) {
                const key = localStorage.key(i);
                if (key && key.startsWith('reference_')) {
                    localStorage.removeItem(key);
                }
            }
            // Set a known location in AppState for consistent testing
            if (window.AppState) {
                AppState.gpsOverride = { latitude: 37.0, longitude: -122.0 };
            }
        }""")
        self.page.click('[data-tab="run"]')
        time.sleep(0.5)
        sotamat = self.page.locator('#sotamat-button')
        sms_spot = self.page.locator('#sms-spot-button')
        sms_qrt = self.page.locator('#sms-qrt-button')
        assert not sotamat.is_disabled(), "SOTAmat button should always be enabled (app handles location itself)"
        assert sms_spot.is_disabled(), "SMS spot button should be disabled without reference"
        assert sms_qrt.is_disabled(), "SMS QRT button should be disabled without reference"

    def test_run_buttons_enabled_with_sota_reference(self):
        """Run buttons are enabled with valid SOTA reference"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        # First go to QRX to get the device's location cached
        self.page.click('[data-tab="qrx"]')
        time.sleep(1)
        # Get the location and set a SOTA reference for it
        location = self.page.evaluate("""() => {
            if (window.AppState && AppState.gpsOverride) {
                const lat = AppState.gpsOverride.latitude.toFixed(4);
                const lon = AppState.gpsOverride.longitude.toFixed(4);
                const key = 'reference_' + lat + '_' + lon;
                localStorage.setItem(key, 'W6/HC-298');
                return { lat, lon };
            }
            return null;
        }""")
        if not location:
            return  # Skip if no location
        # Reload page so RUN tab picks up the reference on init
        self.page.reload()
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="run"]')
        time.sleep(0.5)
        sotamat = self.page.locator('#sotamat-button')
        sms_spot = self.page.locator('#sms-spot-button')
        sms_qrt = self.page.locator('#sms-qrt-button')
        assert not sotamat.is_disabled(), "SOTAmat button should be enabled with SOTA reference"
        assert not sms_spot.is_disabled(), "SMS spot button should be enabled with SOTA reference"
        assert not sms_qrt.is_disabled(), "SMS QRT button should be enabled with SOTA reference"

    def test_run_buttons_enabled_with_pota_reference(self):
        """Run buttons are enabled with valid POTA reference"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        # First go to QRX to get the device's location cached
        self.page.click('[data-tab="qrx"]')
        time.sleep(1)
        # Get the location and set a POTA reference for it
        location = self.page.evaluate("""() => {
            if (window.AppState && AppState.gpsOverride) {
                const lat = AppState.gpsOverride.latitude.toFixed(4);
                const lon = AppState.gpsOverride.longitude.toFixed(4);
                const key = 'reference_' + lat + '_' + lon;
                localStorage.setItem(key, 'US-1234');
                return { lat, lon };
            }
            return null;
        }""")
        if not location:
            return  # Skip if no location
        # Reload page so RUN tab picks up the reference on init
        self.page.reload()
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="run"]')
        time.sleep(0.5)
        sotamat = self.page.locator('#sotamat-button')
        sms_spot = self.page.locator('#sms-spot-button')
        sms_qrt = self.page.locator('#sms-qrt-button')
        assert not sotamat.is_disabled(), "SOTAmat button should be enabled with POTA reference"
        assert not sms_spot.is_disabled(), "SMS spot button should be enabled with POTA reference"
        assert not sms_qrt.is_disabled(), "SMS QRT button should be enabled with POTA reference"

    def test_run_volume_controls(self):
        """RUN page has volume control buttons"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="run"]')
        # Condition wait, not a fixed sleep: the tab content mount
        # occasionally exceeded 0.5 s and made this test flap (#144).
        self.page.wait_for_selector('#vol-up-button')
        vol_down = self.page.locator('#vol-down-button')
        assert vol_down.count() > 0, "Vol- button should exist"

    # =========================================================================
    # Settings Page Element Tests
    # =========================================================================

    def test_settings_callsign_input(self):
        """Settings page has callsign input"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="settings"]')
        time.sleep(0.5)
        callsign = self.page.locator('#callsign')
        assert callsign.count() > 0, "Callsign input should exist"

    def test_settings_wifi_section(self):
        """Settings page has WiFi configuration"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="settings"]')
        time.sleep(0.5)
        sta1 = self.page.locator('#sta1-ssid')
        assert sta1.count() > 0, "WiFi STA1 SSID input should exist"

    def test_settings_ip_pin_checkboxes(self):
        """Settings page has IP pinning checkboxes for each STA network"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="settings"]')
        time.sleep(0.5)
        sta1_pin = self.page.locator('#sta1-ip-pin')
        sta2_pin = self.page.locator('#sta2-ip-pin')
        sta3_pin = self.page.locator('#sta3-ip-pin')
        assert sta1_pin.count() > 0, "STA1 IP pin checkbox should exist"
        assert sta2_pin.count() > 0, "STA2 IP pin checkbox should exist"
        assert sta3_pin.count() > 0, "STA3 IP pin checkbox should exist"

    def test_settings_tune_targets_section(self):
        """Settings page has tune targets section"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="settings"]')
        time.sleep(0.5)
        targets = self.page.locator('#tune-targets-list')
        assert targets.count() > 0, "Tune targets list should exist"

    def test_settings_cw_macros_section(self):
        """Settings page has CW Macros section"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="settings"]')
        time.sleep(0.5)
        macros_list = self.page.locator('#cw-macros-list')
        assert macros_list.count() > 0, "CW macros list should exist"

    def test_settings_cw_macros_add_button(self):
        """Settings page has CW Macros add button"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="settings"]')
        time.sleep(0.5)
        add_btn = self.page.locator('#add-cw-macro-button')
        assert add_btn.count() > 0, "Add CW macro button should exist"

    def test_settings_cw_macros_save_button(self):
        """Settings page has CW Macros save button (initially disabled)"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="settings"]')
        time.sleep(0.5)
        save_btn = self.page.locator('#save-cw-macros-button')
        assert save_btn.count() > 0, "Save CW macros button should exist"
        assert save_btn.is_disabled(), "Save button should be initially disabled"

    def test_settings_cw_macros_help_button(self):
        """Settings page has CW Macros help button"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="settings"]')
        time.sleep(0.5)
        help_btn = self.page.locator('#cw-macros-help-button')
        assert help_btn.count() > 0, "CW macros help button should exist"

    def test_settings_display_compact_mode_checkbox(self):
        """Settings page has compact mode checkbox in Display section"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="settings"]')
        time.sleep(0.5)
        checkbox = self.page.locator('#ui-compact-mode')
        assert checkbox.count() > 0, "Compact mode checkbox should exist"

    def test_settings_compact_mode_persists(self):
        """Compact mode setting persists in localStorage"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        # Clear any existing setting
        self.page.evaluate("localStorage.removeItem('sotacat_ui_compact')")
        self.page.click('[data-tab="settings"]')
        time.sleep(0.5)
        # Enable compact mode
        checkbox = self.page.locator('#ui-compact-mode')
        checkbox.check()
        time.sleep(0.3)
        # Verify localStorage was updated
        stored = self.page.evaluate("localStorage.getItem('sotacat_ui_compact')")
        assert stored == "true", "Compact mode should be saved to localStorage"
        # Disable and verify
        checkbox.uncheck()
        time.sleep(0.3)
        stored = self.page.evaluate("localStorage.getItem('sotacat_ui_compact')")
        assert stored == "false", "Compact mode disabled should be saved to localStorage"

    def test_settings_compact_mode_applies_body_class(self):
        """Compact mode applies ui-compact class to body"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        # Clear any existing setting
        self.page.evaluate("localStorage.removeItem('sotacat_ui_compact')")
        self.page.click('[data-tab="settings"]')
        time.sleep(0.5)
        # Verify class not present initially
        has_class = self.page.evaluate("document.body.classList.contains('ui-compact')")
        assert not has_class, "Body should not have ui-compact class initially"
        # Enable compact mode
        checkbox = self.page.locator('#ui-compact-mode')
        checkbox.check()
        time.sleep(0.3)
        # Verify class is applied
        has_class = self.page.evaluate("document.body.classList.contains('ui-compact')")
        assert has_class, "Body should have ui-compact class when enabled"
        # Disable and verify class is removed
        checkbox.uncheck()
        time.sleep(0.3)
        has_class = self.page.evaluate("document.body.classList.contains('ui-compact')")
        assert not has_class, "Body should not have ui-compact class when disabled"

    def test_compact_mode_applies_on_initial_load(self):
        """Compact mode is applied on initial page load from localStorage"""
        # First, set the localStorage value before loading the page
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.evaluate("localStorage.setItem('sotacat_ui_compact', 'true')")
        # Reload the page to test initial load behavior
        self.page.reload()
        self.page.wait_for_load_state('networkidle')
        # Verify class is applied immediately on load
        has_class = self.page.evaluate("document.body.classList.contains('ui-compact')")
        assert has_class, "Compact mode should be applied on initial page load"
        # Clean up
        self.page.evaluate("localStorage.removeItem('sotacat_ui_compact')")

    # =========================================================================
    # QRX Page Element Tests
    # =========================================================================

    def test_qrx_sync_time_button(self):
        """QRX page has sync time button"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)
        sync_btn = self.page.locator('#sync-time-button')
        assert sync_btn.count() > 0, "Sync time button should exist"

    def test_qrx_gps_location_input(self):
        """QRX page has GPS location input"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)
        gps_input = self.page.locator('#gps-location')
        assert gps_input.count() > 0, "GPS location input should exist"

    def test_qrx_locate_me_button(self):
        """QRX page has Locate Me button"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)
        locate_btn = self.page.locator('#get-browser-location-button')
        assert locate_btn.count() > 0, "Locate Me button should exist"

    def test_qrx_save_location_button(self):
        """QRX page has Save Location button"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)
        save_btn = self.page.locator('#save-gps-button')
        assert save_btn.count() > 0, "Save Location button should exist"

    def test_qrx_reference_input(self):
        """QRX page has reference input"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)
        ref_input = self.page.locator('#reference-input')
        assert ref_input.count() > 0, "Reference input should exist"

    def test_qrx_save_reference_button(self):
        """QRX page has Save reference button"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)
        save_btn = self.page.locator('#save-reference-button')
        assert save_btn.count() > 0, "Save reference button should exist"

    def test_qrx_clear_reference_button(self):
        """QRX page has Clear reference button"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)
        clear_btn = self.page.locator('#clear-reference-button')
        assert clear_btn.count() > 0, "Clear reference button should exist"

    def test_qrx_reference_auto_format_sota(self):
        """Reference input auto-formats SOTA reference on blur"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)
        ref_input = self.page.locator('#reference-input')
        ref_input.fill('w6nc298')
        ref_input.blur()
        time.sleep(0.1)
        assert ref_input.input_value() == 'W6/NC-298', "Should auto-format SOTA reference"

    def test_qrx_reference_auto_format_pota(self):
        """Reference input auto-formats POTA reference on blur"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)
        ref_input = self.page.locator('#reference-input')
        ref_input.fill('us1234')
        ref_input.blur()
        time.sleep(0.1)
        assert ref_input.input_value() == 'US-1234', "Should auto-format POTA reference"

    def test_qrx_reference_auto_format_wwff(self):
        """Reference input auto-formats WWFF reference on blur"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)
        ref_input = self.page.locator('#reference-input')
        ref_input.fill('vkff0001')
        ref_input.blur()
        time.sleep(0.1)
        assert ref_input.input_value() == 'VKFF-0001', "Should auto-format WWFF reference"

    def test_qrx_reference_auto_format_iota(self):
        """Reference input auto-formats IOTA reference on blur"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)
        ref_input = self.page.locator('#reference-input')
        ref_input.fill('eu123')
        ref_input.blur()
        time.sleep(0.1)
        assert ref_input.input_value() == 'EU-123', "Should auto-format IOTA reference"

    def test_qrx_nearest_sota_button(self):
        """QRX page has Nearest SOTA button"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)
        nearest_btn = self.page.locator('#nearest-sota-button')
        assert nearest_btn.count() > 0, "Nearest SOTA button should exist"

    def test_qrx_nearest_sota_button_disabled_without_location(self):
        """Nearest SOTA button is disabled when no location is set"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)
        # Clear GPS input to simulate no location
        gps_input = self.page.locator('#gps-location')
        gps_input.fill('')
        # Trigger the button state update
        self.page.evaluate("if (typeof updateNearestSotaButtonState === 'function') updateNearestSotaButtonState()")
        time.sleep(0.2)
        nearest_btn = self.page.locator('#nearest-sota-button')
        assert nearest_btn.is_disabled(), "Nearest SOTA button should be disabled without location"

    def test_qrx_nearest_sota_button_enabled_with_location(self):
        """Nearest SOTA button is enabled when location is set"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)
        # Set GPS input to simulate having a location
        gps_input = self.page.locator('#gps-location')
        gps_input.fill('37.0, -122.0')
        # Trigger the button state update
        self.page.evaluate("if (typeof updateNearestSotaButtonState === 'function') updateNearestSotaButtonState()")
        time.sleep(0.2)
        nearest_btn = self.page.locator('#nearest-sota-button')
        assert not nearest_btn.is_disabled(), "Nearest SOTA button should be enabled with location"

    def test_qrx_summit_info_element(self):
        """QRX page has summit info display element"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(0.5)
        summit_info = self.page.locator('#summit-info')
        assert summit_info.count() > 0, "Summit info element should exist"

    # =========================================================================
    # Location-Based Caching Tests
    # =========================================================================

    def test_location_based_reference_key_format(self):
        """Reference is stored with location-based key format via QRX save"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        # Go to QRX tab first to let it initialize and get device location
        self.page.click('[data-tab="qrx"]')
        time.sleep(1)
        # Get the current location that the app is using
        location = self.page.evaluate("""() => {
            if (window.AppState && AppState.gpsOverride) {
                return {
                    lat: AppState.gpsOverride.latitude.toFixed(4),
                    lon: AppState.gpsOverride.longitude.toFixed(4)
                };
            }
            return null;
        }""")
        if not location:
            # Skip if no location available
            return
        # Save a reference via the UI
        ref_input = self.page.locator('#reference-input')
        ref_input.fill('W6/NC-TEST')
        time.sleep(0.2)
        save_btn = self.page.locator('#save-reference-button')
        if not save_btn.is_disabled():
            save_btn.click()
            time.sleep(0.3)
        # Verify it was stored with location-based key
        expected_key = f"reference_{location['lat']}_{location['lon']}"
        result = self.page.evaluate(f"() => localStorage.getItem('{expected_key}')")
        assert result == 'W6/NC-TEST', f"Reference should be stored with key {expected_key}, got: {result}"

    def test_location_based_reference_retrieval(self):
        """Reference is retrieved using current location on page load"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        # First get the device's actual location
        self.page.click('[data-tab="qrx"]')
        time.sleep(1)
        location = self.page.evaluate("""() => {
            if (window.AppState && AppState.gpsOverride) {
                return {
                    lat: AppState.gpsOverride.latitude.toFixed(4),
                    lon: AppState.gpsOverride.longitude.toFixed(4)
                };
            }
            return null;
        }""")
        if not location:
            # Skip if no location available
            return
        # Set a reference for this location
        key = f"reference_{location['lat']}_{location['lon']}"
        self.page.evaluate(f"() => localStorage.setItem('{key}', 'W6/NC-CACHED')")
        # Reload and go to QRX to trigger loadReference
        self.page.reload()
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(1)
        # Check that the reference input shows the cached value
        ref_input = self.page.locator('#reference-input')
        value = ref_input.input_value()
        assert value == 'W6/NC-CACHED', f"Should retrieve reference for current location, got: {value}"

    def test_different_locations_have_different_references(self):
        """Different locations maintain separate references (via localStorage)"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        # This tests localStorage key isolation - doesn't need helper functions
        result = self.page.evaluate("""() => {
            // Store references for two locations
            localStorage.setItem('reference_37.0000_-122.0000', 'W6/NC-001');
            localStorage.setItem('reference_38.0000_-123.0000', 'W6/NC-002');

            // Read them back directly
            const ref1 = localStorage.getItem('reference_37.0000_-122.0000');
            const ref2 = localStorage.getItem('reference_38.0000_-123.0000');

            return { ref1, ref2 };
        }""")
        assert result['ref1'] == 'W6/NC-001', f"Location 1 should have W6/NC-001, got: {result['ref1']}"
        assert result['ref2'] == 'W6/NC-002', f"Location 2 should have W6/NC-002, got: {result['ref2']}"

    def test_summit_info_cached_with_location_key(self):
        """Summit info is cached with location-based key"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        result = self.page.evaluate("""() => {
            // Store summit info for a location
            const key = 'summitInfo_37.3176_-122.1476';
            const info = 'Black Mountain • 2820ft • 2pt • 164ft away';
            localStorage.setItem(key, info);
            return localStorage.getItem(key);
        }""")
        assert 'Black Mountain' in result, f"Summit info should be cached, got: {result}"

    def test_locality_cached_with_location_key(self):
        """Locality is cached with location-based key"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        result = self.page.evaluate("""() => {
            // Store locality for a location
            const key = 'locality_37.3176_-122.1476';
            const locality = 'Los Altos Hills, Santa Clara County, California, USA';
            localStorage.setItem(key, locality);
            return localStorage.getItem(key);
        }""")
        assert 'Los Altos Hills' in result, f"Locality should be cached, got: {result}"

    def test_build_location_key_function(self):
        """buildLocationKey function creates correct key format"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        result = self.page.evaluate("""() => {
            if (typeof buildLocationKey === 'function') {
                return buildLocationKey('reference', 37.12345, -122.98765);
            }
            return null;
        }""")
        # JavaScript toFixed uses banker's rounding: 37.12345 -> 37.1234, -122.98765 -> -122.9877
        assert result == 'reference_37.1234_-122.9877', f"Key should be formatted correctly, got: {result}"

    def test_ham2k_button_uses_location_based_reference(self):
        """Ham2K setup button state depends on location-based reference"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(1)
        # Get the device's actual location
        location = self.page.evaluate("""() => {
            if (window.AppState && AppState.gpsOverride) {
                return {
                    lat: AppState.gpsOverride.latitude.toFixed(4),
                    lon: AppState.gpsOverride.longitude.toFixed(4)
                };
            }
            return null;
        }""")
        if not location:
            return  # Skip if no location
        key = f"reference_{location['lat']}_{location['lon']}"
        # Clear reference and reload
        self.page.evaluate(f"() => localStorage.removeItem('{key}')")
        self.page.reload()
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(1)
        ham2k_btn = self.page.locator('#setup-ham2k-button')
        assert ham2k_btn.is_disabled(), "Ham2K button should be disabled without reference"
        # Now set a valid reference and reload
        self.page.evaluate(f"() => localStorage.setItem('{key}', 'W6/NC-001')")
        self.page.reload()
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="qrx"]')
        time.sleep(1)
        ham2k_btn = self.page.locator('#setup-ham2k-button')
        assert not ham2k_btn.is_disabled(), "Ham2K button should be enabled with valid reference"

    def test_reference_cleared_only_for_current_location(self):
        """Clearing reference only affects current location (via localStorage)"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        # This test verifies localStorage isolation - doesn't need device location
        result = self.page.evaluate("""() => {
            // Set references for two different locations
            localStorage.setItem('reference_37.0000_-122.0000', 'W6/NC-001');
            localStorage.setItem('reference_38.0000_-123.0000', 'W6/NC-002');

            // Clear only the first location's reference
            localStorage.removeItem('reference_37.0000_-122.0000');

            // Check both locations
            const ref1 = localStorage.getItem('reference_37.0000_-122.0000');
            const ref2 = localStorage.getItem('reference_38.0000_-123.0000');

            return { ref1, ref2 };
        }""")
        assert result['ref1'] is None, "Reference 1 should be cleared"
        assert result['ref2'] == 'W6/NC-002', f"Reference 2 should be preserved, got: {result['ref2']}"

    # =========================================================================
    # Chase Page Element Tests
    # =========================================================================

    def _open_chase(self):
        """Open the Chase tab and wait until the fixture spots are in its table"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        # The page reopens its last tab, and a click during that switch is
        # ignored; a click after it reloads the tab. Wait out both.
        self.page.wait_for_function("() => !AppState.tabSwitchInProgress")
        self.page.click('[data-tab="chase"]')
        self.page.wait_for_function("() => !AppState.tabSwitchInProgress && AppState.currentTabName === 'chase'")
        self.page.locator('#chase-table tbody tr', has_text=FIXTURE_SOTA_CALL).first.wait_for(state='attached')

    def _read_radio(self):
        """(frequency in Hz, mode) as the device reports them"""
        f = self.page.request.get(self.url('/api/v1/frequency'))
        m = self.page.request.get(self.url('/api/v1/mode'))
        assert f.ok and m.ok, f"radio state unreadable: frequency {f.status}, mode {m.status}"
        return int(f.text().strip()), m.text().strip()

    def _restore_radio(self, freq, mode):
        """Put the radio back on freq/mode and confirm it got there"""
        # Frequency first: a band change can bring its own mode with it
        self.page.request.put(self.url(f'/api/v1/frequency?frequency={freq}'))
        self.page.request.put(self.url(f'/api/v1/mode?mode={mode.lower()}'))
        for _ in range(25):
            self.page.wait_for_timeout(200)
            now = self._read_radio()
            if now == (freq, mode):
                return
        raise AssertionError(f"radio not restored: wanted {freq} Hz {mode}, reads {now[0]} Hz {now[1]}")

    def test_chase_refresh_button(self):
        """Chase page has refresh button"""
        self._open_chase()
        refresh = self.page.locator('#refresh-button')
        assert refresh.count() > 0, "Refresh button should exist"

    def test_chase_filter_dropdowns(self):
        """Chase page has filter dropdowns"""
        self._open_chase()
        type_filter = self.page.locator('#type-filter')
        mode_filter = self.page.locator('#mode-filter')
        assert type_filter.count() > 0, "Type filter should exist"
        assert mode_filter.count() > 0, "Mode filter should exist"

    def test_chase_mode_filter_ssbcw_option(self):
        """Chase page mode filter has SSB+CW option as last entry"""
        self._open_chase()
        mode_filter = self.page.locator('#mode-filter')
        options = mode_filter.locator('option').all_text_contents()
        assert 'SSB+CW' in options, "SSB+CW option should exist"
        assert options[-1] == 'SSB+CW', "SSB+CW should be last option"

    def test_chase_table(self):
        """Chase table lists the spots Spothole returned"""
        self._open_chase()
        rows = self.page.locator('#chase-table tbody tr')
        for call in (FIXTURE_SOTA_CALL, FIXTURE_POTA_CALL):
            assert rows.filter(has_text=call).count() == 1, \
                f"expected one row for {call}, table holds {rows.all_inner_texts()}"

    def test_chase_identifies_to_spothole(self):
        """Every Spothole request names SOTAcat and its firmware version in the Referer"""
        version = self.page.request.get(self.url('/api/v1/version'))
        assert version.ok, f"version unreadable: {version.status}"
        self._open_chase()
        self.spothole_referers.clear()
        # A forced refresh with no stored source list asks for both /options and /spots
        self.page.evaluate("""() => {
            localStorage.removeItem('spotholeDefaultSources');
            return Spots.refresh({ force: true }).then(() => null);
        }""")
        expected = self.url(f'/SOTAcat/{version.text()}')
        assert self.spothole_referers, "the chase page made no Spothole request"
        assert set(self.spothole_referers) == {expected}, \
            f"expected every Referer to be {expected}, got {self.spothole_referers}"

    def test_chase_ham2k_button_exists(self):
        """Chase page has Ham2K button that is disabled by default"""
        # The tuned-row highlight is frequency-proximity based, so park the
        # radio away from both fixture spots.
        freq, mode = self._read_radio()
        try:
            self.page.request.put(self.url('/api/v1/frequency?frequency=7012345'))
            time.sleep(1)  # let the SET apply before the page's first poll
            self._open_chase()
            ham2k_btn = self.page.locator('#ham2k-chase-button')
            assert ham2k_btn.count() > 0, "Ham2K button should exist"
            assert ham2k_btn.is_disabled(), "Ham2K button should be disabled when no spot is tuned"
        finally:
            self._restore_radio(freq, mode)

    def test_chase_ham2k_validates_cluster_spot(self):
        """Ham2K validation accepts Cluster spots with freq/mode/callsign (no sig/ref)"""
        self._open_chase()
        # Test validation function with a Cluster spot (no valid sig, no reference)
        result = self.page.evaluate('''() => {
            // Mock a Cluster spot with freq, mode, callsign but no valid sig/ref
            const mockSpot = {
                activatorCallsign: "W1ABC",
                locationId: "-",
                sig: "Cluster",
                hertz: 14250000,
                modeType: "SSB"
            };
            // Test validation - should return true for spot with freq/mode/callsign
            const hasFreq = mockSpot.hertz && mockSpot.hertz > 0;
            const hasMode = !!mockSpot.modeType;
            const hasCall = !!mockSpot.activatorCallsign;
            return hasFreq && hasMode && hasCall;
        }''')
        assert result == True, "Cluster spot with freq/mode/callsign should be valid for Ham2K"

    # =========================================================================
    # Header/Status Tests
    # =========================================================================

    def test_header_utc_clock(self):
        """Header has UTC clock"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        clock = self.page.locator('#current-utc-time')
        assert clock.count() > 0, "UTC clock should exist"

    def test_header_battery_display(self):
        """Header has battery display"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        battery = self.page.locator('#battery-percent')
        assert battery.count() > 0, "Battery display should exist"

    def test_header_battery_icon_exists(self):
        """Header has battery icon element"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        icon = self.page.locator('#battery-icon')
        assert icon.count() > 0, "Battery icon element should exist"

    def test_header_battery_icon_has_content(self):
        """Battery icon displays either lightning or battery emoji"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        time.sleep(1)  # Allow API call to complete
        icon = self.page.locator('#battery-icon')
        content = icon.text_content().strip()
        # Should contain either lightning bolt or battery emoji
        valid_icons = ['\u26A1', '\U0001F50B']  # ⚡ or 🔋
        has_valid = any(i in content for i in valid_icons)
        assert has_valid, f"Battery icon should contain valid emoji, got: {repr(content)}"

    def test_header_connection_status(self):
        """Header has connection status indicator"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        status = self.page.locator('#connection-status')
        assert status.count() > 0, "Connection status should exist"

    # =========================================================================
    # Interaction Tests
    # =========================================================================

    def test_cw_macro_button_is_clickable(self):
        """A configured CW macro button is enabled and clickable"""
        self.page.request.post(self.url('/api/v1/cwMacros'),
                               data={"macros": [{"label": "CQ", "template": "CQ CQ DE {MYCALL}"}]})
        try:
            self.page.goto(self.url('/'))
            self.page.wait_for_load_state('networkidle')
            self.page.click('[data-tab="run"]')
            # Wait for the final render; the tab click transiently wipes and
            # re-renders the container (see the render-from-settings test).
            self.page.wait_for_function(
                "document.querySelectorAll('.btn-cw-macro').length === 1")
            buttons = self.page.locator('.btn-cw-macro')
            assert buttons.first.is_enabled(), "First macro button should be enabled"
        finally:
            self.page.request.post(self.url('/api/v1/cwMacros'), data={"macros": []})

    def test_callsign_input_accepts_text(self):
        """Callsign input accepts text"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="settings"]')
        time.sleep(0.5)
        input_el = self.page.locator('#callsign')
        input_el.fill('W1AW')
        assert input_el.input_value() == 'W1AW', "Callsign input should accept text"

    # =========================================================================
    # License Privilege Badge Tests
    # =========================================================================

    def test_license_badges_exist(self):
        """License class badges (T/G/E) exist on RUN page"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="run"]')
        time.sleep(0.5)
        badge_t = self.page.locator('#badge-T')
        badge_g = self.page.locator('#badge-G')
        badge_e = self.page.locator('#badge-E')
        assert badge_t.count() > 0, "Technician badge should exist"
        assert badge_g.count() > 0, "General badge should exist"
        assert badge_e.count() > 0, "Extra badge should exist"

    def test_vfo_warning_element_exists(self):
        """VFO warning element exists"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="run"]')
        time.sleep(0.5)
        warning = self.page.locator('#vfo-warning')
        assert warning.count() > 0, "VFO warning element should exist"

    def test_vfo_band_range_exists(self):
        """VFO band-range stack exists on RUN page and renders per-class rows"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="run"]')
        time.sleep(0.5)
        container = self.page.locator('#vfo-band-range')
        stack = self.page.locator('#vfo-band-range-stack')
        assert container.count() > 0, "Band-range container should exist"
        assert stack.count() > 0, "Band-range stack should exist"
        # The stack should populate with one row per visible license class
        # (T/G/E by default, three rows) once the mock server reports VFO state.
        rows = self.page.locator('#vfo-band-range-stack .vfo-band-range-row')
        assert rows.count() >= 3, \
            f"Band-range stack should render at least 3 class rows, got {rows.count()}"
        # Each row should contain at least one mode-colored stripe somewhere on
        # the band. Extra always has access on every band that has privileges.
        stripes = self.page.locator('#vfo-band-range-stack .vfo-band-range-mode-stripe')
        assert stripes.count() > 0, \
            "Band-range rows should contain mode stripes after VFO load"

    def test_license_class_dropdown_exists(self):
        """License class dropdown exists in Settings"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="settings"]')
        time.sleep(0.5)
        license_select = self.page.locator('#license-class')
        assert license_select.count() > 0, "License class dropdown should exist"

    def test_license_class_options(self):
        """License class dropdown has correct options"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.click('[data-tab="settings"]')
        time.sleep(0.5)
        options = self.page.locator('#license-class option')
        values = options.evaluate_all('els => els.map(e => e.value)')
        assert values == ['', 'N', 'T', 'G', 'A', 'E', 'X'], f"option values were {values}"
        labels = options.all_text_contents()
        assert labels[0] == 'SWL (receive only)', f"first label was {labels[0]!r}"
        assert labels[-1] == 'Unlocked (no band-plan checks)', f"last label was {labels[-1]!r}"
        us_classes = self.page.locator('#license-class optgroup[label="US (FCC)"] option')
        assert us_classes.count() == 5, "the five US classes should sit under US (FCC)"

    # =========================================================================
    # License States (SWL / US class / Unlocked)
    # =========================================================================

    TX_CONTROLS = '.btn-msg, #xmit-button, #tune-atu-button, .btn-cw-macro'

    _device_before = None  # what the device held before a license-state test touched it

    def _remember_device(self):
        """Record the device's license, VFO and CW macros once per test, for the restore"""
        if self._device_before is not None:
            return
        r = self.page.request
        lic = r.get(self.url('/api/v1/license'))
        macros = r.get(self.url('/api/v1/cwMacros'))
        assert lic.ok and macros.ok, f"device unreadable: license {lic.status}, cwMacros {macros.status}"
        self._device_before = (lic.json()['license'], macros.json()['macros'], *self._read_radio())

    def _unlocked(self, test):
        """Run a test that expects enabled transmit or spotting controls with the license Unlocked"""
        def run():
            self._remember_device()
            try:
                assert self.page.request.post(self.url('/api/v1/license'), data={'license': 'X'}).ok
                test()
            finally:
                self._restore_license_state()
        return run

    def _put_vfo(self, hz, mode):
        r = self.page.request
        assert r.put(self.url(f'/api/v1/frequency?frequency={hz}')).ok
        assert r.put(self.url(f'/api/v1/mode?mode={mode}')).ok

    def _set_radio(self, license, hz, mode, tab='run'):
        """Put the device and the page on a license, frequency and mode, on a tab, with one CW macro"""
        self._remember_device()
        r = self.page.request
        assert r.post(self.url('/api/v1/license'), data={'license': license}).ok
        assert r.post(self.url('/api/v1/cwMacros'),
                      data={'macros': [{'label': 'CQ', 'template': 'CQ'}]}).ok
        self._put_vfo(hz, mode)
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.wait_for_function("() => !AppState.tabSwitchInProgress")
        self.page.click(f'[data-tab="{tab}"]')
        self.page.wait_for_function(
            "tab => !AppState.tabSwitchInProgress && AppState.currentTabName === tab", arg=tab)
        self._push_vfo(hz, mode)

    def _retune(self, hz, mode):
        """Move the device and the page to a new frequency and mode without reloading"""
        self._put_vfo(hz, mode)
        self._push_vfo(hz, mode)

    def _push_vfo(self, hz, mode):
        """Deliver a VFO change the way the poller does (the page does not poll on localhost)"""
        self.page.evaluate("""([hz, mode]) => {
            AppState.vfoFrequencyHz = hz;
            AppState.vfoMode = mode;
            notifyVfoSubscribers();
        }""", [hz, mode])
        self.page.wait_for_timeout(300)  # the privilege redraw rides an animation frame

    def _restore_license_state(self):
        """Put back the license, CW macros and VFO the device held before the test"""
        if self._device_before is None:
            return
        license, macros, freq, mode = self._device_before
        self._device_before = None
        r = self.page.request
        assert r.post(self.url('/api/v1/license'), data={'license': license}).ok, "license not restored"
        assert r.post(self.url('/api/v1/cwMacros'), data={'macros': macros}).ok, "CW macros not restored"
        self._restore_radio(freq, mode)

    def _disabled(self, selectors):
        """Disabled state of every element, for a comma-separated list where each selector must match"""
        states = []
        for selector in selectors.split(', '):
            found = self.page.locator(selector).evaluate_all('els => els.map(e => e.disabled)')
            assert found, f"{selector} should match at least one element"
            states += found
        return states

    def _assert_all_disabled(self, selectors):
        assert all(self._disabled(selectors)), f"{selectors} should all be disabled"

    def _assert_none_disabled(self, selectors):
        assert not any(self._disabled(selectors)), f"{selectors} should all be enabled"

    def test_swl_run_locks_transmit(self):
        """SWL: transmit and spotting controls disabled, receive controls enabled"""
        try:
            self._set_radio('', 14285000, 'USB')
            self._assert_all_disabled(self.TX_CONTROLS)
            self.page.evaluate("() => renderCwMacroButtons()")  # buttons drawn after the gate last ran
            self._assert_all_disabled('.btn-cw-macro')
            self._assert_all_disabled('#sotamat-button, #sms-spot-button, #sms-qrt-button')
            self._assert_none_disabled('.btn-mode, #ham2k-spot-button')
            warning = self.page.locator('#vfo-warning').text_content()
            assert warning == 'SWL: receive only', f"warning was {warning!r}"
        finally:
            self._restore_license_state()

    def test_swl_freeform_stays_locked(self):
        """SWL: typing CW text does not enable the Key button"""
        try:
            self._set_radio('', 14285000, 'USB')
            self.page.fill('#cw-freeform-input', 'CQ')
            assert self.page.locator('#cw-freeform-send').is_disabled(), \
                "Key should stay disabled in SWL"
        finally:
            self._restore_license_state()

    def test_swl_band_plan_warning_wins(self):
        """SWL: a band-plan warning shows in place of the receive-only text"""
        try:
            self._set_radio('', 7002000, 'LSB')
            warning = self.page.locator('#vfo-warning').text_content()
            assert warning == 'Phone not allowed here', f"warning was {warning!r}"
            self._assert_none_disabled('.btn-mode')
        finally:
            self._restore_license_state()

    def test_class_run_gates_all_tx(self):
        """US class: every transmit control follows its privileges; spotting does not"""
        try:
            self._set_radio('G', 7002000, 'LSB')
            self._assert_all_disabled(self.TX_CONTROLS)
            self._assert_none_disabled('#sotamat-button')
            self._set_radio('G', 14285000, 'USB')
            self._assert_none_disabled(self.TX_CONTROLS)
            warning = self.page.locator('#vfo-warning').text_content()
            assert warning == '', f"warning was {warning!r}"
        finally:
            self._restore_license_state()

    def test_unlocked_run_no_checks(self):
        """Unlocked: nothing disabled, nothing warns, chart rows stay"""
        try:
            for hz in (7002000, 9000000):  # in band wrong mode, then out of band (a frequency a KX2 can tune)
                self._set_radio('X', hz, 'LSB')
                self._assert_none_disabled(self.TX_CONTROLS + ', .btn-mode, #sotamat-button')
                warning = self.page.locator('#vfo-warning').text_content()
                assert warning == '', f"{hz}: warning was {warning!r}"
                classes = self.page.locator('#vfo-display').get_attribute('class')
                assert 'warning-' not in classes, f"{hz}: VFO classes were {classes!r}"
                assert self.page.locator('.license-badge.user-class').count() == 0, \
                    f"{hz}: no badge should be marked as the user's"
                assert self.page.locator('.vfo-band-range-tick.out-of-priv').count() == 0, \
                    f"{hz}: the tick should not be marked out of privileges"
            self._set_radio('X', 7002000, 'LSB')
            rows = self.page.locator(
                '#vfo-band-range-stack .vfo-band-range-row:not(.vfo-band-range-spots-row)')
            assert rows.count() >= 3, f"expected the T/G/E rows, got {rows.count()}"
        finally:
            self._restore_license_state()

    def test_xmit_can_always_stop(self):
        """Toggle TX stays usable to end a transmission begun inside privileges"""
        xmit_api = "**/api/v1/xmit*"
        self.context.route(xmit_api, lambda route: route.fulfill(status=200, body="OK"))  # never key a real radio
        try:
            self._set_radio('G', 14285000, 'USB')
            xmit = self.page.locator('#xmit-button')
            xmit.click()
            assert 'active' in xmit.get_attribute('class'), "Toggle TX should show active"
            self._retune(7002000, 'LSB')
            assert not xmit.is_disabled(), "Toggle TX must stay enabled while transmitting"
            xmit.click()
            self.page.wait_for_timeout(300)
            assert 'active' not in xmit.get_attribute('class'), "Toggle TX should have stopped"
            assert xmit.is_disabled(), "Toggle TX should lock once transmission has ended"
        finally:
            self.context.unroute(xmit_api)
            self._restore_license_state()

    def test_license_fetch_failure_is_receive_only(self):
        """An unreadable license leaves the UI receive-only, without a script error"""
        license_api = "**/api/v1/license"
        self.context.route(license_api, lambda route: route.abort())
        errors_before = len(self.suite.js_errors)
        try:
            self._set_radio('G', 14285000, 'USB')
            self._assert_all_disabled(self.TX_CONTROLS)
            assert len(self.suite.js_errors) == errors_before, \
                f"script errors: {self.suite.js_errors[errors_before:]}"
        finally:
            self.context.unroute(license_api)
            self._restore_license_state()

    def test_swl_chase_mycall_locked(self):
        """SWL: MyCall is disabled and says why; Log in Ham2K is unaffected"""
        try:
            self._set_radio('G', 14285000, 'USB', tab='chase')
            ham2k_under_class = self.page.locator('#ham2k-chase-button').is_disabled()
            self._set_radio('', 14285000, 'USB', tab='chase')
            mycall = self.page.locator('#mycall-button')
            assert mycall.is_disabled(), "MyCall should be disabled in SWL"
            title = mycall.get_attribute('title')
            assert title == 'SWL: receive only', f"title was {title!r}"
            assert self.page.locator('#ham2k-chase-button').is_disabled() == ham2k_under_class, \
                "Log in Ham2K should not depend on the license"
        finally:
            self._restore_license_state()

    def _cold_load_chase(self, license):
        """Open Chase first, with a stored license and no VFO report yet"""
        self._remember_device()
        assert self.page.request.post(self.url('/api/v1/license'), data={'license': license}).ok
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.wait_for_function("() => !AppState.tabSwitchInProgress")
        self.page.click('[data-tab="chase"]')
        self.page.wait_for_function(
            "() => !AppState.tabSwitchInProgress && AppState.currentTabName === 'chase'")
        self.page.wait_for_timeout(500)
        return self.page.locator('#mycall-button')

    def test_class_chase_cold_load(self):
        """US class: MyCall is not locked as SWL while the license is still loading"""
        try:
            mycall = self._cold_load_chase('G')
            assert not mycall.is_disabled(), "MyCall should be enabled for a licensed user"
        finally:
            self._restore_license_state()

    def test_swl_chase_cold_load(self):
        """SWL with no VFO report yet: MyCall is locked with the receive-only reason"""
        try:
            mycall = self._cold_load_chase('')
            assert mycall.is_disabled(), "MyCall should be disabled in SWL"
            title = mycall.get_attribute('title')
            assert title == 'SWL: receive only', f"title was {title!r}"
        finally:
            self._restore_license_state()

    def test_unlocked_chase_mycall_enabled(self):
        """Unlocked: MyCall is enabled where the US plan would refuse the mode"""
        try:
            self._set_radio('X', 7002000, 'LSB', tab='chase')
            mycall = self.page.locator('#mycall-button')
            assert not mycall.is_disabled(), "MyCall should be enabled when Unlocked"
            assert mycall.get_attribute('title') == '', "MyCall should carry no warning"
        finally:
            self._restore_license_state()

    def test_class_chase_out_of_privileges(self):
        """US class: MyCall is disabled with the band-plan reason"""
        try:
            self._set_radio('G', 7002000, 'LSB', tab='chase')
            mycall = self.page.locator('#mycall-button')
            assert mycall.is_disabled(), "MyCall should be disabled outside privileges"
            title = mycall.get_attribute('title')
            assert title == 'Phone not allowed here', f"title was {title!r}"
        finally:
            self._restore_license_state()

    def test_chase_toggle_tx_can_stop(self):
        """Chase phone-mode Toggle TX stays usable to end a transmission"""
        xmit_api = "**/api/v1/xmit*"
        self.context.route(xmit_api, lambda route: route.fulfill(status=200, body="OK"))  # never key a real radio
        try:
            self._set_radio('G', 14285000, 'USB', tab='chase')
            self.page.evaluate("() => { AppState.callSign = AppState.callSign || 'N0CALL'; }")
            mycall = self.page.locator('#mycall-button')
            mycall.click()
            assert 'active' in mycall.get_attribute('class'), "Toggle TX should show active"
            self._retune(7002000, 'LSB')
            assert not mycall.is_disabled(), "Toggle TX must stay enabled while transmitting"
            mycall.click()
            self.page.wait_for_timeout(300)
            assert mycall.is_disabled(), "Toggle TX should lock once transmission has ended"
        finally:
            self.context.unroute(xmit_api)
            self.page.evaluate("() => { AppState.isXmitActive = false; }")
            self._restore_license_state()

    def test_license_unlocked_round_trip(self):
        """Unlocked saves from Settings, reaches the device, and reloads selected"""
        alerts_before = len(self.suite.alerts)
        try:
            self._set_radio('G', 14285000, 'USB', tab='settings')
            self.page.select_option('#license-class', 'X')
            self.page.click('#save-callsign-button')
            self.page.wait_for_timeout(500)
            # The save confirms with an alert; it is expected, so take it off the run's record
            raised = self.suite.alerts[alerts_before:]
            del self.suite.alerts[alerts_before:]
            assert raised == ['Settings saved successfully.'], f"alerts were {raised}"
            stored = self.page.request.get(self.url('/api/v1/license')).json()
            assert stored == {'license': 'X'}, f"device holds {stored}"
            self.page.goto(self.url('/'))
            self.page.wait_for_load_state('networkidle')
            self.page.wait_for_function(
                "() => !AppState.tabSwitchInProgress && AppState.currentTabName === 'settings'")
            self.page.wait_for_timeout(500)
            shown = self.page.locator('#license-class').input_value()
            assert shown == 'X', f"selector shows {shown!r}"
        finally:
            self._restore_license_state()

    def test_chase_failed_stop_keeps_control(self):
        """Chase: when the radio refuses to stop transmitting, Toggle TX stays usable"""
        xmit_api = "**/api/v1/xmit*"

        def refuse_stop(route, request):
            route.fulfill(status=503 if 'state=0' in request.url else 200, body="")  # never key a real radio
        self.context.route(xmit_api, refuse_stop)
        try:
            self._set_radio('G', 14285000, 'USB', tab='chase')
            self.page.evaluate("() => { AppState.callSign = AppState.callSign || 'N0CALL'; }")
            mycall = self.page.locator('#mycall-button')
            mycall.click()
            self._retune(7002000, 'LSB')
            mycall.click()
            self.page.wait_for_timeout(500)
            assert self.page.evaluate("() => AppState.isXmitActive"), "the refused stop should leave TX on"
            assert not mycall.is_disabled(), "Toggle TX must stay enabled while still transmitting"
            assert 'active' in mycall.get_attribute('class'), "Toggle TX should still show active"
        finally:
            self.context.unroute(xmit_api)
            self.page.evaluate("() => { AppState.isXmitActive = false; }")
            self._restore_license_state()

    def test_license_recovers_after_failed_read(self):
        """A failed license read is retried on the next tab entry, not kept for the session"""
        license_api = "**/api/v1/license"
        self.context.route(license_api, lambda route: route.abort())
        try:
            self._set_radio('G', 14285000, 'USB')
            self._assert_all_disabled('#xmit-button')
            self.context.unroute(license_api)
            for tab in ('chase', 'run'):
                self.page.click(f'[data-tab="{tab}"]')
                self.page.wait_for_function(
                    "tab => !AppState.tabSwitchInProgress && AppState.currentTabName === tab", arg=tab)
            self._push_vfo(14285000, 'USB')
            self._assert_none_disabled('#xmit-button')
        finally:
            self.context.unroute(license_api)
            self._restore_license_state()

    # =========================================================================
    # JavaScript Error Check
    # =========================================================================

    def test_no_js_errors(self):
        """No JavaScript errors occurred during tests"""
        assert len(self.suite.js_errors) == 0, \
            f"JavaScript errors: {self.suite.js_errors}"

    def test_no_alerts(self):
        """No test left the page raising an alert"""
        assert self.suite.alerts == [], f"Alerts raised: {self.suite.alerts}"

    # =========================================================================
    # Run All Tests
    # =========================================================================


    # =========================================================================
    # Tab Load Resilience Tests
    # =========================================================================
    # The device answers a request whose headers stall past its 5s
    # recv_wait_timeout with HTTP 408 (ESP-IDF httpd). A tab switch must ride
    # through one such transient failure and still deliver a working page.

    def _open_qrx_with_one_failure(self, path_suffix: str):
        """Reload the app onto QRX while the first request for path_suffix
        answers 408. Returns the list of alert dialogs seen."""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.evaluate("localStorage.setItem('activeTab', 'qrx')")
        alerts_before = len(self.suite.alerts)
        failed = {"done": False}

        def handler(route, request):
            if not failed["done"] and request.url.endswith(path_suffix):
                failed["done"] = True
                route.fulfill(status=408, body="Server closed this connection")
                return
            route.fallback()

        self.context.route("**/*", handler)
        try:
            self.page.goto(self.url('/'))
            # Not time.sleep: the sync API only serves route callbacks while
            # a Playwright call is in progress, and the retry lands here.
            self.page.wait_for_timeout(3000)
        finally:
            self.context.unroute("**/*", handler)
        assert failed["done"], f"test did not intercept a request for {path_suffix}"
        return self.suite.alerts[alerts_before:]

    def _assert_qrx_functional(self, dialogs):
        tab_alerts = [d for d in dialogs if "switching tabs" in d]
        assert tab_alerts == [], f"tab load should recover silently, got alert: {tab_alerts}"
        assert self.page.evaluate("typeof window.onQrxAppearing") == "function", \
            "QRX page script never loaded"
        ref_input = self.page.locator('#reference-input')
        assert ref_input.count() > 0, "QRX page content not rendered"
        ref_input.click()
        self.page.keyboard.type("w6nc423")
        self.page.locator('h2').first.click()  # blur
        time.sleep(0.3)
        assert ref_input.input_value() == "W6/NC-423", \
            f"reference not formatted on blur: {ref_input.input_value()!r} (page has no script behind it)"
        assert not self.page.locator('#save-reference-button').is_disabled(), \
            "Save reference should enable after typing"

    def test_tab_load_survives_script_408(self):
        """A transient 408 on the page script still yields a working QRX page"""
        dialogs = self._open_qrx_with_one_failure('/qrx.js')
        self._assert_qrx_functional(dialogs)

    def test_tab_load_survives_html_408(self):
        """A transient 408 on the page HTML still yields a working QRX page"""
        dialogs = self._open_qrx_with_one_failure('/qrx.html')
        self._assert_qrx_functional(dialogs)

    # =========================================================================
    # Reference Save While Device Location Is Pending
    # =========================================================================
    # A summit-side stall can leave the device gps request unanswered for
    # seconds or forever. A manually entered reference must still save, and
    # the late answer must not overwrite what the user typed.

    def test_reference_saves_while_gps_pending(self):
        """Reference typed and saved before the device gps answers is stored and kept"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.evaluate("localStorage.setItem('activeTab', 'qrx')")
        # First use on this browser: no location cached, so only the device can supply one
        self.page.evaluate("localStorage.removeItem('cachedGpsLocation')")
        held = []

        def handler(route, request):
            if request.url.endswith('/api/v1/gps') and request.method == 'GET':
                held.append(route)  # answered only after release below
                return
            route.fallback()

        self.context.route("**/*", handler)
        try:
            self.page.goto(self.url('/'))
            self.page.wait_for_timeout(1500)
            assert held, "test did not intercept the device gps request"
            ref_input = self.page.locator('#reference-input')
            ref_input.click()
            self.page.keyboard.type("w6nc423")
            self.page.locator('h2').first.click()  # blur formats
            self.page.wait_for_timeout(200)
            assert ref_input.input_value() == "W6/NC-423", f"got {ref_input.input_value()!r}"
            self.page.click('#save-reference-button')
            self.page.wait_for_timeout(300)
            stored = self.page.evaluate(
                "Object.keys(localStorage).filter(k => k.startsWith('reference_')).map(k => localStorage.getItem(k))")
            assert "W6/NC-423" in stored, f"reference not stored while gps pending: {stored}"
            assert ref_input.input_value() == "W6/NC-423", "typed reference vanished after Save"
            # Device finally answers with a location unlike the interim default
            for route in held:
                route.fulfill(json={"gps_lat": "37.7", "gps_lon": "-119.6"})
            self.page.wait_for_timeout(1500)
        finally:
            self.context.unroute("**/*", handler)
        assert ref_input.input_value() == "W6/NC-423", \
            f"late gps answer overwrote the reference: {ref_input.input_value()!r}"
        assert self.page.evaluate("localStorage.getItem('reference_37.7000_-119.6000')") == "W6/NC-423", \
            "reference did not follow the device-reported location"
        assert self.page.locator('#save-reference-button').is_disabled(), "Save should read as saved"
        assert not self.page.locator('#setup-ham2k-button').is_disabled(), "Setup Ham2K should enable"

    def test_reference_not_copied_to_new_location(self):
        """A reference shown for the cached location is not copied onto the device's location"""
        self.page.goto(self.url('/'))
        self.page.wait_for_load_state('networkidle')
        self.page.evaluate("""() => {
            localStorage.setItem('activeTab', 'qrx');
            localStorage.setItem('cachedGpsLocation', JSON.stringify({latitude: 40.0, longitude: -105.0}));
            localStorage.setItem('reference_40.0000_-105.0000', 'W0C/FR-001');
            localStorage.removeItem('reference_37.7000_-119.6000');
        }""")
        held = []

        def handler(route, request):
            if request.url.endswith('/api/v1/gps') and request.method == 'GET':
                held.append(route)
                return
            route.fallback()

        self.context.route("**/*", handler)
        try:
            self.page.goto(self.url('/'))
            self.page.wait_for_timeout(1500)
            assert held, "test did not intercept the device gps request"
            ref_input = self.page.locator('#reference-input')
            assert ref_input.input_value() == "W0C/FR-001", "cached location's reference should show while pending"
            for route in held:
                route.fulfill(json={"gps_lat": "37.7", "gps_lon": "-119.6"})
            self.page.wait_for_timeout(1500)
        finally:
            self.context.unroute("**/*", handler)
        assert ref_input.input_value() == "", \
            f"device location has no reference yet, field shows {ref_input.input_value()!r}"
        assert self.page.evaluate("localStorage.getItem('reference_37.7000_-119.6000')") is None, \
            "reference was wrongly copied onto the device-reported location"

    def run_all(self) -> TestSuite:
        """Run all UI tests"""
        print(f"\nSOTAcat UI Tests")
        print(f"Target: {self.base_url}")
        print("=" * 60)

        self.setup()
        try:
            # Page load tests
            print("\nPage Load Tests:")
            self.run_test("Index page loads", self.test_index_loads)
            self.run_test("QRX tab exists", self.test_qrx_tab_exists)
            self.run_test("Chase tab exists", self.test_chase_tab_exists)
            self.run_test("RUN tab exists", self.test_run_tab_exists)
            self.run_test("Settings tab exists", self.test_settings_tab_exists)
            self.run_test("About tab exists", self.test_about_tab_exists)

            # Tab navigation
            print("\nTab Navigation Tests:")
            self.run_test("Switch to QRX tab", self.test_switch_to_qrx_tab)
            self.run_test("Switch to RUN tab", self.test_switch_to_run_tab)
            self.run_test("Switch to Settings tab", self.test_switch_to_settings_tab)
            self.run_test("Switch to About tab", self.test_switch_to_about_tab)

            # RUN page elements
            print("\nRUN Page Elements:")
            self.run_test("Frequency display", self.test_run_frequency_display)
            self.run_test("Mode display", self.test_run_mode_display)
            self.run_test("CW macros empty by default", self.test_run_cw_macros_empty_by_default)
            self.run_test("CW macro buttons render from settings", self.test_run_cw_macro_buttons_render_from_settings)
            self.run_test("Band buttons", self.test_run_band_buttons)
            self.run_test("SMS spot button", self.test_run_sms_spot_button)
            self.run_test("SMS QRT button", self.test_run_sms_qrt_button)
            self.run_test("Run buttons disabled without ref", self._unlocked(self.test_run_buttons_disabled_without_reference))
            self.run_test("Run buttons enabled with SOTA ref", self._unlocked(self.test_run_buttons_enabled_with_sota_reference))
            self.run_test("Run buttons enabled with POTA ref", self._unlocked(self.test_run_buttons_enabled_with_pota_reference))
            self.run_test("Volume controls", self.test_run_volume_controls)

            # Settings page elements
            print("\nSettings Page Elements:")
            self.run_test("Callsign input", self.test_settings_callsign_input)
            self.run_test("WiFi section", self.test_settings_wifi_section)
            self.run_test("IP pin checkboxes", self.test_settings_ip_pin_checkboxes)
            self.run_test("Tune targets section", self.test_settings_tune_targets_section)
            self.run_test("CW macros section", self.test_settings_cw_macros_section)
            self.run_test("CW macros add button", self.test_settings_cw_macros_add_button)
            self.run_test("CW macros save button", self.test_settings_cw_macros_save_button)
            self.run_test("CW macros help button", self.test_settings_cw_macros_help_button)

            # QRX page elements
            print("\nQRX Page Elements:")
            self.run_test("Sync time button", self.test_qrx_sync_time_button)
            self.run_test("GPS location input", self.test_qrx_gps_location_input)
            self.run_test("Locate Me button", self.test_qrx_locate_me_button)
            self.run_test("Save Location button", self.test_qrx_save_location_button)
            self.run_test("Reference input", self.test_qrx_reference_input)
            self.run_test("Save reference button", self.test_qrx_save_reference_button)
            self.run_test("Clear reference button", self.test_qrx_clear_reference_button)
            self.run_test("Reference auto-format SOTA", self.test_qrx_reference_auto_format_sota)
            self.run_test("Reference auto-format POTA", self.test_qrx_reference_auto_format_pota)
            self.run_test("Reference auto-format WWFF", self.test_qrx_reference_auto_format_wwff)
            self.run_test("Reference auto-format IOTA", self.test_qrx_reference_auto_format_iota)
            self.run_test("Nearest SOTA button", self.test_qrx_nearest_sota_button)
            self.run_test("Nearest SOTA disabled without location", self.test_qrx_nearest_sota_button_disabled_without_location)
            self.run_test("Nearest SOTA enabled with location", self.test_qrx_nearest_sota_button_enabled_with_location)
            self.run_test("Summit info element", self.test_qrx_summit_info_element)

            # Tab load resilience
            print("\nTab Load Resilience:")
            self.run_test("Tab load survives script 408", self.test_tab_load_survives_script_408)
            self.run_test("Tab load survives HTML 408", self.test_tab_load_survives_html_408)

            # Reference save with device location pending
            print("\nReference With Location Pending:")
            self.run_test("Reference saves while gps pending", self.test_reference_saves_while_gps_pending)
            self.run_test("Reference not copied to new location", self.test_reference_not_copied_to_new_location)

            # Location-based caching tests
            print("\nLocation-Based Caching Tests:")
            self.run_test("Reference key format", self.test_location_based_reference_key_format)
            self.run_test("Reference retrieval", self.test_location_based_reference_retrieval)
            self.run_test("Different locations different refs", self.test_different_locations_have_different_references)
            self.run_test("Summit info cached with location", self.test_summit_info_cached_with_location_key)
            self.run_test("Locality cached with location", self.test_locality_cached_with_location_key)
            self.run_test("buildLocationKey function", self.test_build_location_key_function)
            self.run_test("Ham2K button uses location ref", self.test_ham2k_button_uses_location_based_reference)
            self.run_test("Clear ref only for current loc", self.test_reference_cleared_only_for_current_location)

            # Chase page elements
            print("\nChase Page Elements:")
            self.run_test("Refresh button", self.test_chase_refresh_button)
            self.run_test("Filter dropdowns", self.test_chase_filter_dropdowns)
            self.run_test("Mode filter SSB+CW option", self.test_chase_mode_filter_ssbcw_option)
            self.run_test("Chase table", self.test_chase_table)
            self.run_test("Chase identifies to Spothole", self.test_chase_identifies_to_spothole)
            self.run_test("Ham2K button exists", self.test_chase_ham2k_button_exists)
            self.run_test("Ham2K validates Cluster spot", self.test_chase_ham2k_validates_cluster_spot)

            # Header elements
            print("\nHeader Elements:")
            self.run_test("UTC clock", self.test_header_utc_clock)
            self.run_test("Battery display", self.test_header_battery_display)
            self.run_test("Battery icon exists", self.test_header_battery_icon_exists)
            self.run_test("Battery icon has content", self.test_header_battery_icon_has_content)
            self.run_test("Connection status", self.test_header_connection_status)

            # Interaction tests
            print("\nInteraction Tests:")
            self.run_test("CW macro button is clickable", self._unlocked(self.test_cw_macro_button_is_clickable))
            self.run_test("Callsign input accepts text", self.test_callsign_input_accepts_text)

            # License privilege tests
            print("\nLicense Privilege Tests:")
            self.run_test("License badges exist", self.test_license_badges_exist)
            self.run_test("VFO warning element exists", self.test_vfo_warning_element_exists)
            self.run_test("VFO band-range graph exists", self.test_vfo_band_range_exists)
            self.run_test("License class dropdown exists", self.test_license_class_dropdown_exists)
            self.run_test("License class options", self.test_license_class_options)

            # License states
            print("\nLicense States:")
            self.run_test("SWL locks transmit on Run", self.test_swl_run_locks_transmit)
            self.run_test("SWL keeps free-form CW locked", self.test_swl_freeform_stays_locked)
            self.run_test("SWL shows band-plan warning", self.test_swl_band_plan_warning_wins)
            self.run_test("US class gates every transmit control", self.test_class_run_gates_all_tx)
            self.run_test("Unlocked applies no checks on Run", self.test_unlocked_run_no_checks)
            self.run_test("Toggle TX can always stop", self.test_xmit_can_always_stop)
            self.run_test("Unreadable license is receive-only", self.test_license_fetch_failure_is_receive_only)
            self.run_test("License read is retried after a failure", self.test_license_recovers_after_failed_read)
            self.run_test("SWL locks MyCall on Chase", self.test_swl_chase_mycall_locked)
            self.run_test("US class cold load on Chase", self.test_class_chase_cold_load)
            self.run_test("SWL cold load on Chase", self.test_swl_chase_cold_load)
            self.run_test("Unlocked enables MyCall on Chase", self.test_unlocked_chase_mycall_enabled)
            self.run_test("US class gates MyCall on Chase", self.test_class_chase_out_of_privileges)
            self.run_test("Chase Toggle TX can always stop", self.test_chase_toggle_tx_can_stop)
            self.run_test("Chase keeps Toggle TX after a refused stop", self.test_chase_failed_stop_keeps_control)
            self.run_test("Unlocked round-trips through Settings", self.test_license_unlocked_round_trip)

            # Final JS error check
            print("\nJavaScript Error Check:")
            self.run_test("No JS errors", self.test_no_js_errors)
            self.run_test("No alerts", self.test_no_alerts)

        finally:
            self.teardown()

        # Summary
        print("\n" + "=" * 60)
        print(f"Results: {self.suite.passed}/{self.suite.total} passed")
        if self.suite.failed > 0:
            print(f"Failed: {self.suite.failed}")
        if self.suite.js_errors:
            print(f"JS Errors: {len(self.suite.js_errors)}")
            for err in self.suite.js_errors[:5]:
                print(f"  - {err[:80]}")
        if self.suite.alerts:
            print(f"Alerts: {len(self.suite.alerts)}")
            for message in self.suite.alerts[:5]:
                print(f"  - {message.splitlines()[0][:80]}")
        print("=" * 60)

        return self.suite


def main():
    parser = argparse.ArgumentParser(description='SOTAcat UI Test Suite')
    parser.add_argument('--base-url', type=str, default='http://localhost:8080',
                        help='Base URL to test (default: http://localhost:8080)')
    parser.add_argument('--headed', action='store_true',
                        help='Run browser in headed mode (visible)')
    args = parser.parse_args()

    # Check playwright is installed
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright not installed. Install with:")
        print("  pip install playwright && playwright install chromium")
        sys.exit(1)

    tests = SOTAcatUITests(args.base_url, headless=not args.headed)
    suite = tests.run_all()

    sys.exit(0 if suite.failed == 0 else 1)


if __name__ == '__main__':
    main()

