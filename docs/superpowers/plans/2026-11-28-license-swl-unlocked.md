# License Setting: SWL and Unlocked Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the unset license mean "SWL (receive only)", add an "Unlocked" value with no band-plan checks, and route every web-UI transmit control through one rule.

**Architecture:** Three small functions in `src/web/bandprivileges.js` decide whether transmit is permitted and what warning to show. `run.js`, `chase.js` and `main.js` call them and hold no license logic of their own. Firmware is untouched apart from one comment.

**Tech Stack:** Plain browser JS (no bundler), Node `vm` unit tests in `test/unit/`, Playwright UI tests in `test/integration/test_ui.py` against `test/mock_server/server.py`.

**Spec:** `docs/superpowers/specs/2026-11-28-license-swl-unlocked-design.md`

## Global Constraints

- Stored `license` values: `""` = SWL, `N T G A E` = US classes, `X` = Unlocked. No other value is written by the UI.
- Exact copy: selector entries `SWL (receive only)` and `Unlocked (no band-plan checks)`; group heading `US (FCC)`; Run/Chase text `SWL: receive only`.
- No firmware behaviour change. rigctld, Ham2K and SOTAmat-app paths are not gated.
- Receive-side controls (frequency, band, mode in SWL and Unlocked, volume, power) are never disabled by this change.
- A control that ends a transmission is never disabled.
- "Tell Ham2K" (Run) and "Log in Ham2K" (Chase) are unchanged in every state.
- Comments describe the present contract only, terse and value-adjacent. No history, no PR references.
- No em-dash clause splices in prose or comments.
- One test at a time: write it, run it, watch it fail, implement, watch it pass.
- Commits need Q's approval each time. Titles 48 chars or less, no line counts, no Claude attribution, files added individually.
- UI tests run with `make -C test/integration test-ui-mock` (port 8097). Never bind 8080.
- Mock server default license is `G`. Any test that changes license, frequency or mode restores `G`, 14285000, `USB` in a `finally`.

## Review Focus

1. **Cold load on Chase with a class set.** `AppState.licenseClass` is `null` until `/license` is fetched, and Chase does not fetch it today. MyCall must not be locked as SWL just because the license has not loaded. Pinned in Task 3.
2. **Leaving privileges while transmitting.** Toggle TX (Run) and MyCall in phone mode (Chase) must stay usable to stop the transmission, then lock. Pinned in Tasks 2 and 3.
3. **CW macro buttons rendered after gating ran.** Macros load asynchronously and are re-rendered after edits in Settings. Buttons created late must come out disabled in SWL. Pinned in Task 2.
4. **`/license` fetch fails.** `ensureLicenseClassLoaded()` falls back to `""`, so the UI becomes receive-only. That is the safe direction and is expected; there must be no JS error. Pinned in Task 2.
5. **Unexpected stored value.** A value such as `Q` written through the REST API is treated as a class with no privileges (transmit blocked, "Outside your privileges"), and lowercase `x` behaves as Unlocked because `main.js` uppercases on load. Pinned in Task 1.

---

### Task 1: The rule (`bandprivileges.js`)

**Files:**
- Modify: `src/web/bandprivileges.js` (add after `getUserLicenseClass`, near line 420)
- Test: `test/unit/test_bandprivileges.js` (new `describe` blocks before the Summary section; add the new names to the sandbox destructuring near line 120)

**Interfaces:**
- Consumes: existing `checkPrivileges(frequencyHz, radioMode, license)` and `getUserLicenseClass()` (returns `null` for SWL, else the stored letter).
- Produces (all global functions, `license` is the value from `getUserLicenseClass()`):
  - `const LICENSE_UNLOCKED = "X"`
  - `txPermitted(status, license) -> boolean`: `X` true; falsy license false; otherwise `status.inBand && status.userCanTransmit`.
  - `privilegeWarning(status, license) -> string`: `X` gives `""`; falsy license gives `status.warning || "SWL: receive only"`; otherwise `status.warning || status.edgeWarning || ""`.
  - `currentTxPermitted() -> boolean`: applies `txPermitted` to `AppState.vfoFrequencyHz` and `AppState.vfoMode` with the user's license. `X` true and SWL false regardless of frequency. With a class set and no frequency known yet, true (nothing to check).

- [ ] **Step 1: Failing test for `txPermitted`**

```js
describe('txPermitted', () => {
    const ok = checkPrivileges(14285000, 'USB', 'G');
    const wrongMode = checkPrivileges(7002000, 'LSB', 'G');
    const outOfBand = checkPrivileges(1000000, 'USB', 'E');
    it('Unlocked permits everything', () => {
        for (const s of [ok, wrongMode, outOfBand]) assertTrue(txPermitted(s, 'X'));
    });
    it('SWL permits nothing', () => {
        for (const s of [ok, wrongMode, outOfBand]) assertFalse(txPermitted(s, null));
        assertFalse(txPermitted(ok, ''));
    });
    it('class set: in band and within privileges only', () => {
        assertTrue(txPermitted(ok, 'G'));
        assertFalse(txPermitted(wrongMode, 'G'));
        assertFalse(txPermitted(outOfBand, 'E'));
        assertFalse(txPermitted(checkPrivileges(14285000, 'USB', 'T'), 'T'));
    });
    it('unknown stored value has no privileges', () => {
        assertFalse(txPermitted(checkPrivileges(14285000, 'USB', 'Q'), 'Q'));
    });
});
```

- [ ] **Step 2:** Run `node test/unit/test_bandprivileges.js`. Expected: fails, `txPermitted` undefined.
- [ ] **Step 3:** Implement `LICENSE_UNLOCKED` and `txPermitted`.
- [ ] **Step 4:** Run again. Expected: the four new tests pass, 0 failed.

- [ ] **Step 5: Failing test for `privilegeWarning`**

```js
describe('privilegeWarning', () => {
    it('Unlocked never warns', () => {
        assertEqual(privilegeWarning(checkPrivileges(1000000, 'USB', 'X'), 'X'), '');
        assertEqual(privilegeWarning(checkPrivileges(7002000, 'LSB', 'X'), 'X'), '');
    });
    it('SWL: band-plan warning wins, else receive only', () => {
        assertEqual(privilegeWarning(checkPrivileges(14285000, 'USB', null), null), 'SWL: receive only');
        assertEqual(privilegeWarning(checkPrivileges(7002000, 'LSB', null), null), 'Phone not allowed here');
        assertEqual(privilegeWarning(checkPrivileges(1000000, 'USB', null), null), 'Out of band');
    });
    it('class set: same text checkPrivileges reports', () => {
        assertEqual(privilegeWarning(checkPrivileges(14285000, 'USB', 'G'), 'G'), '');
        assertEqual(privilegeWarning(checkPrivileges(14285000, 'USB', 'T'), 'T'), 'Outside your privileges');
    });
});
```

- [ ] **Step 6:** Run, expect failure; implement `privilegeWarning`; run, expect pass.

- [ ] **Step 7: Failing test for `currentTxPermitted`**

```js
describe('currentTxPermitted', () => {
    const set = (lic, hz, mode) => Object.assign(mockAppState, { licenseClass: lic, vfoFrequencyHz: hz, vfoMode: mode });
    it('SWL false, Unlocked true, even with no frequency', () => {
        set('', null, null); assertFalse(currentTxPermitted());
        set('X', null, null); assertTrue(currentTxPermitted());
        set('X', 1000000, 'USB'); assertTrue(currentTxPermitted());
    });
    it('class set follows the VFO', () => {
        set('G', 14285000, 'USB'); assertTrue(currentTxPermitted());
        set('G', 7002000, 'LSB'); assertFalse(currentTxPermitted());
        set('G', null, null); assertTrue(currentTxPermitted());
    });
});
```

- [ ] **Step 8:** Run, expect failure; implement `currentTxPermitted`; run the whole file, expect 0 failed.
- [ ] **Step 9:** Run `make test-unit`. Expected: every file reports 0 failed.
- [ ] **Step 10:** Commit with Q's approval: `src/web/bandprivileges.js`, `test/unit/test_bandprivileges.js`. Title: `web: one transmit-permission rule`. Body credits Randy KE6X for the single-rule idea (PR #168).

---

### Task 2: Run page

**Files:**
- Modify: `src/web/run.js` (`updatePrivilegeDisplay` ~201-280, band-range tick ~505-510, `updateButtonPrivileges` ~736-770, `renderCwMacroButtons` ~1069, `updateSpotButtonStates` ~1236, free-form listener ~1470, xmit listener ~1464)
- Modify: `src/web/main.js` (`syncXmitButtonState` ~869)
- Test: `test/integration/test_ui.py` (new section "License States: Run", registered in the run list near line 1491)

**Interfaces:**
- Consumes: `txPermitted`, `privilegeWarning`, `currentTxPermitted`, `LICENSE_UNLOCKED` from Task 1.
- Produces: `syncXmitButtonState()` in `main.js` now also sets `#xmit-button.disabled = !AppState.isXmitActive && !currentTxPermitted()`. It must skip the disabled logic when no `#xmit-button` exists (Chase has none). `updateButtonPrivileges()` remains the single entry point that refreshes all Run-page transmit controls.

**Behaviour to implement** (spec table is the authority):

| Control | Rule |
|---|---|
| `.btn-msg`, `.btn-cw-macro`, `#tune-atu-button` | `disabled = !currentTxPermitted()` |
| `#cw-freeform-send` | `disabled = !currentTxPermitted() \|\| input is blank`; the input listener and `updateButtonPrivileges` share one helper |
| `#xmit-button` | via `syncXmitButtonState()`, called from `updateButtonPrivileges` too |
| Mode buttons | SWL and Unlocked: all enabled. Class set: as today |
| `#sotamat-button` | `disabled = SWL` |
| `#sms-spot-button`, `#sms-qrt-button` | `disabled = SWL \|\| !isValid` |
| `#ham2k-spot-button` | unchanged |
| `#vfo-warning` text | `privilegeWarning(status, license)` |
| `#vfo-display` warning classes | Unlocked: none. SWL: `warning-mode` when in band with mode not allowed, else `warning-privilege`. Class: as today |
| Band-range tick `out-of-priv` | `!txPermitted(status, license)` |
| Badge `user-class` | never applied in Unlocked (falls out: no badge is `X`) |

`renderCwMacroButtons()` ends by calling `updateButtonPrivileges()`. `updateSpotButtonStates()` must run again once `ensureLicenseClassLoaded()` has resolved on tab entry.

**Test helper** (add once, used by Tasks 2 to 4):

```python
def _set_radio(self, license=None, hz=None, mode=None):
    """Set mock state through the REST API, then reload the app."""
    r = self.page.request
    if license is not None:
        assert r.post(self.url('/api/v1/license'), data={'license': license}).ok
    if hz is not None:
        assert r.put(self.url(f'/api/v1/frequency?frequency={hz}')).ok
    if mode is not None:
        assert r.put(self.url(f'/api/v1/mode?mode={mode}')).ok
    self.page.goto(self.url('/'))
    self.page.wait_for_load_state('networkidle')
```

Confirm first that the mock's `POST /api/v1/license` accepts `X` and `""` (`test/mock_server/server.py:820`); if it validates, widen it to the stored values above.

Each test below is its own red/green cycle: write it, run `make -C test/integration test-ui-mock`, see it fail for the stated reason, implement the matching row, run again.

- [ ] **Step 1: `test_swl_run_locks_transmit`** with `_set_radio('', 14285000, 'USB')`, Run tab. Assert disabled: both `.btn-msg`, `#xmit-button`, `#tune-atu-button`, every `.btn-cw-macro` (assert count > 0 first), `#sotamat-button`, `#sms-spot-button`, `#sms-qrt-button`. Assert enabled: `#btn-cw`, `#btn-ssb`, `#btn-data`, `#btn-am`, `#btn-fm`, `#ham2k-spot-button`. Assert `#vfo-warning` text equals `SWL: receive only`. Expected first failure: `#xmit-button` enabled.
- [ ] **Step 2: `test_swl_freeform_stays_locked`**: same state, fill `#cw-freeform-input` with `CQ`, assert `#cw-freeform-send` disabled.
- [ ] **Step 3: `test_swl_band_plan_warning_wins`**: `_set_radio('', 7002000, 'LSB')`, assert `#vfo-warning` text equals `Phone not allowed here` and the mode buttons are still enabled.
- [ ] **Step 4: `test_class_run_gates_all_tx`**: `_set_radio('G', 7002000, 'LSB')`. Assert disabled: `.btn-msg`, `#xmit-button`, `#tune-atu-button`, `.btn-cw-macro`. Assert enabled: `#sotamat-button`. Then `_set_radio('G', 14285000, 'USB')` and assert those four enabled and `#vfo-warning` empty.
- [ ] **Step 5: `test_unlocked_run_no_checks`**: `_set_radio('X', 7002000, 'LSB')`, then again at `1000000`. Each time assert: no button in `.btn-msg, #xmit-button, #tune-atu-button, .btn-cw-macro, .btn-mode, #sotamat-button` is disabled; `#vfo-warning` empty; `#vfo-display` has neither `warning-mode` nor `warning-privilege`; no `.license-badge.user-class`; no `.vfo-band-range-tick.out-of-priv`. At 7002000 also assert at least 3 `.vfo-band-range-row` elements besides the spots row.
- [ ] **Step 6: `test_xmit_can_always_stop`**: `_set_radio('G', 14285000, 'USB')`, click `#xmit-button`, assert it has class `active`. PUT frequency 7002000 and mode LSB through `self.page.request`, wait with `self.page.wait_for_timeout` until `#vfo-warning` shows `Phone not allowed here`. Assert `#xmit-button` still enabled. Click it, assert not `active` and now disabled. Use `page.wait_for_timeout`, never `time.sleep`, while waiting on polling.
- [ ] **Step 7: `test_license_fetch_failure_is_receive_only`**: route `**/api/v1/license` to abort, load the app, Run tab. Assert `#xmit-button` disabled and no JS errors recorded. Unroute in `finally`.
- [ ] **Step 8:** Restore mock state (`G`, 14285000, `USB`) in each test's `finally`. Run `make -C test/integration test-ui-mock` and `make test-unit`. Expected: all pass. The existing `test_run.js` case named "hides N and A for unlicensed user" still passes; rename it to say "SWL".
- [ ] **Step 9:** Commit with Q's approval: `src/web/run.js`, `src/web/main.js`, `test/integration/test_ui.py`, `test/unit/test_run.js`. Title: `run: gate every transmit control by license`.

---

### Task 3: Chase page

**Files:**
- Modify: `src/web/chase.js` (`updateMyCallButton` ~469-548, tab-entry code ~1208)
- Test: `test/integration/test_ui.py` (section "License States: Chase")

**Interfaces:**
- Consumes: `currentTxPermitted`, `privilegeWarning`, `checkPrivileges`, `getUserLicenseClass`, `ensureLicenseClassLoaded`.
- Produces: nothing new.

**Behaviour:** In `updateMyCallButton`, the phone and CW branches share one check. Blocked when `!currentTxPermitted()`; `title = privilegeWarning(status, license)`. In phone mode the button is not disabled while `AppState.isXmitActive` (it is the stop control). DATA mode keeps its existing "Not available in DATA mode". Chase tab entry awaits `ensureLicenseClassLoaded()` alongside `ensureCallSignLoaded()` before `updateMyCallButton()`.

- [ ] **Step 1: `test_swl_chase_mycall_locked`**: `_set_radio('', 14285000, 'USB')`, Chase tab. Assert `#mycall-button` disabled with `title` equal to `SWL: receive only`, and `#ham2k-chase-button` state is the same as it is under license `G` at the same frequency (read it under `G` first, compare).
- [ ] **Step 2: `test_unlocked_chase_mycall_enabled`**: `_set_radio('X', 7002000, 'LSB')`, Chase tab, assert `#mycall-button` enabled with empty title.
- [ ] **Step 3: `test_class_chase_cold_load`**: `_set_radio('G', 14285000, 'USB')`, then `goto` the app and click the Chase tab as the first action (do not visit Run or Settings). Assert `#mycall-button` enabled. Expected failure before the tab-entry fix: disabled as SWL.
- [ ] **Step 4: `test_class_chase_out_of_privileges`**: `_set_radio('G', 7002000, 'LSB')`, Chase tab, assert `#mycall-button` disabled with title `Phone not allowed here`.
- [ ] **Step 5:** Run `make -C test/integration test-ui-mock`. Expected: all pass.
- [ ] **Step 6:** Commit with Q's approval: `src/web/chase.js`, `test/integration/test_ui.py`. Title: `chase: MyCall follows the license rule`.

---

### Task 4: Settings selector

**Files:**
- Modify: `src/web/settings.html:18-25`
- Modify: `include/settings.h:44` (comment lists the stored values; add `"X"`)
- Test: `test/integration/test_ui.py` (`test_license_class_options` ~1204, rewritten)

**Interfaces:** none.

**Markup:** first option `value=""` text `SWL (receive only)`, selected; `<optgroup label="US (FCC)">` holding `N T G A E` with their current labels; last option `value="X"` text `Unlocked (no band-plan checks)`.

- [ ] **Step 1:** Rewrite `test_license_class_options` to assert the option values in order are exactly `["", "N", "T", "G", "A", "E", "X"]`, the first label is `SWL (receive only)`, the last is `Unlocked (no band-plan checks)`, and one `optgroup[label="US (FCC)"]` contains five options. Run, expect failure on the labels.
- [ ] **Step 2:** Edit `settings.html` and the `settings.h` comment. Run, expect pass.
- [ ] **Step 3: `test_license_unlocked_round_trip`**: on Settings, select `X`, save with the existing save control, reload, assert the select shows `X` and `GET /api/v1/license` returns `{"license": "X"}`. Restore `G` in `finally`.
- [ ] **Step 4:** Run `make -C test/integration test-ui-mock` and `make -C test/integration test-api-contract-mock`. Expected: all pass.
- [ ] **Step 5:** Commit with Q's approval: `src/web/settings.html`, `include/settings.h`, `test/integration/test_ui.py`. Title: `settings: SWL and Unlocked license entries`.

The grouped list's look in a phone's native picker cannot be checked in headless Chromium. It is checked on a real phone in Task 6; if it reads poorly, drop the `optgroup`, keep the order, and adjust the Step 1 assertion.

---

### Task 5: Docs

**Files:**
- Modify: `docs/dev/openapi-v1.yaml` (`/license` description ~1153, `LicenseSettings` ~1626-1634)
- Modify: `docs/user/UI-Tour.md` (~58, ~65, ~96), `docs/user/Troubleshooting.md` (~52), `docs/dev/Web-UI.md` (~181-184), `TESTING.md` (rows for `test_bandprivileges.js` and `test_run.js`)

- [ ] **Step 1:** `openapi-v1.yaml`: enum becomes `["", N, T, G, A, E, X]`. Descriptions: empty means SWL (web UI is receive only); `X` means Unlocked (web UI applies no band-plan checks); the firmware stores the value and does not enforce it.
- [ ] **Step 2:** Run `.venv/bin/openapi-spec-validator docs/dev/openapi-v1.yaml`. Expected: `OK`. Then follow `docs/dev/REST-API.md` to render the Redoc page locally and read the `/license` section.
- [ ] **Step 3:** `UI-Tour.md`: describe the three states on Run (what is disabled, what the warning says) and the Settings entries. `Troubleshooting.md`: add "Transmit buttons greyed out and the VFO says `SWL: receive only`? Set your license class, or Unlocked, in Settings." `Web-UI.md`: name the three rule functions and state that license logic lives only in `bandprivileges.js`. `TESTING.md`: add the three functions to the `test_bandprivileges.js` row.
- [ ] **Step 4:** State only what Tasks 1 to 4 tested. Anything not yet checked on hardware is not claimed.
- [ ] **Step 5:** Commit with Q's approval, files added individually. Title: `docs: SWL and Unlocked license states`.

---

### Task 6: Retest gate and PR close

- [ ] **Step 1:** `make test-unit`. Expected: 0 failed in every file.
- [ ] **Step 2:** `make -C test/integration test-ui-mock`, `test-api-contract-mock`, `test-contract-mock`, `test-rigctld-mock`. Expected: all pass.
- [ ] **Step 3:** Build and OTA to the device (`make ota`). On the radio, from a phone, for each of SWL, General and Unlocked: confirm the Run and Chase tables in the spec by hand, including that Toggle TX can stop a transmission begun before leaving privileges. Open the license selector on the phone and judge the grouped list.
- [ ] **Step 4:** Hardware suites from cube per the usual gate (check Syncthing freshness first).
- [ ] **Step 5:** Report to Q exactly what was run and what was seen. Draft, for Q's approval before posting: the closing comment on PR #168 (what was taken from it, what changed, the commit hashes) and a release-note line: "Devices with no license class set are now receive-only in the web UI. Choose your class, or Unlocked, in Settings."
