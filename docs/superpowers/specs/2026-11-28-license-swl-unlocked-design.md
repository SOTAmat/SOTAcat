# License setting: SWL and Unlocked

Date: 2026-11-28. Size: small change (web UI only). Origin: PR #168 (Randy KE6X) and the Slack thread that followed.

## Intent

The privilege table in `bandprivileges.js` is the US band plan. Operators under another country's rules need a way to tell SOTAcat to stop second-guessing them ("let the operator decide"). At the same time the unset default should be honestly safe, which today it is not: it gates some transmit controls and leaves others open.

## Goals

- Two non-class entries in the license selector, with clear meanings:
  - **SWL (receive only)**: the default. No transmit control in the web UI works.
  - **Unlocked (no band-plan checks)**: nothing is disabled and nothing warns.
- With a US class set, every web-UI transmit control obeys the same privilege rule. Today only some do.
- One rule, in one place, used by Run and Chase.

## Non-goals

- More band plans, per-country classes, CEPT. All of that stays on #107.
- Firmware enforcement. rigctld, Ham2K and the SOTAmat app keep working exactly as now.

## Anti-goals

- An SWL who cannot listen. Receive-side controls (frequency, band, mode, volume) must stay usable in SWL.
- A transmit that cannot be stopped. A control that ends a transmission is never disabled.
- Locking out transverter users or FT8 timing paths (both are firmware or capability concerns this change does not touch).

## Approaches

- **A. One gate for every web-UI transmit control (chosen by Q).** SWL blocks all of them, a set class blocks them outside its privileges, Unlocked blocks none. Firmware untouched. Unlocked is the single escape hatch.
- **B. Stricter SWL only.** Smaller, but leaves the inconsistency PR #168 pointed out: with a class set, Xmit, CW macros, free-text CW and ATU ignore privileges.
- **C. Enforce in firmware too.** Declined. It would break Ham2K and transverter users and puts checks near the FT8 timing path.

## Design

### Stored value

| Selector entry | Stored `license` | Notes |
|---|---|---|
| SWL (receive only) | `""` | unchanged value, so existing unset devices become SWL |
| Novice, Tech, General, Advanced, Extra | `N T G A E` | unchanged; grouped under a "US (FCC)" heading if the grouped select renders acceptably on a phone (verify in Playwright, else flat list) |
| Unlocked (no band-plan checks) | `X` | new; firmware already stores any string up to 3 chars |

### The rule

A single function in `bandprivileges.js`, beside `checkPrivileges`, shared by `run.js` and `chase.js`:

```
txPermitted(status, license):
    license == "X"  -> true
    license == ""   -> false
    otherwise       -> status.inBand && status.userCanTransmit
```

`checkPrivileges(..., "X")` reports "Outside your privileges", so callers branch on Unlocked before reading `status.warning`.

### Behaviour per state

| Element | SWL | US class set | Unlocked |
|---|---|---|---|
| Msg buttons, Xmit toggle, CW macro buttons, free-text CW send, ATU tune (Run) | disabled | disabled when `txPermitted` is false for the current mode | enabled |
| Call button (Chase) | disabled, title "SWL: receive only" | as today, via `txPermitted` | enabled |
| Mode buttons (Run) | enabled (my call: listening needs them) | as today: disabled where the class cannot use that mode | enabled |
| VFO warning colour | amber when in band with the mode not allowed, else red (as today) | as today | none |
| Warning text | band-plan warning if any, else "SWL: receive only" | as today | none |
| Band chart rows | T/G/E rows, as today | as today | same rows as Extra |
| Chart tick | red | red when out of privileges | never red |
| Class badges | as today | as today, own class marked | shown as information, none marked (my call) |
| Spotting buttons: SOTAmat, SMS spot, SMS QRT (Run) | disabled (Q's decision: an SWL has nothing to spot) | unchanged: their existing enable rules apply, no privilege check (my call) | unchanged |
| "Tell Ham2K" button (Run) | unchanged in every state: it only hands the VFO to the Ham2K logger, and an SWL can log what they hear (Q's decision) | | |

Spotting buttons detail: the SWL disable is layered over their existing rules (for example SMS needs a valid reference), so leaving SWL restores whatever those rules say.

Xmit toggle detail: the disabled state only blocks turning transmit on. While transmitting it stays enabled so it can always be turned off.

### Upgrade effect

Every device that never set a class becomes receive-only in the web UI after upgrade, including non-US operators. The warning text "SWL: receive only" names the cause on the Run page. The release notes and `Troubleshooting.md` say: pick your class, or Unlocked, in Settings.

### PR #168

My call: do not cherry-pick. Nearly every hunk's meaning reverses (its unset value means "no checks"), and landing it first would put a commit on main whose default is the opposite of the final one. Implement fresh, credit Randy in the commit body, and close the PR with a comment pointing at the commits. Alternative if Q prefers preserved authorship: cherry-pick, then rework on top; note that his commit carries a Claude co-author footer.

### Tests

- Unit, in `test_bandprivileges.js` (it already loads the real file): `txPermitted` for the three states.
- UI (mock + Playwright), at LSB 7.002 MHz: SWL (transmit and spotting controls disabled, mode buttons and "Tell Ham2K" enabled, "SWL: receive only" absent because the band-plan warning wins; then at a legal frequency the SWL text shows), General (as today plus Xmit/CW/ATU disabled), Unlocked (nothing disabled, no warning, chart rows present).
- Update `test_license_class_options` for the new entries.
- Then the full retest gate: unit, integration, UI, hardware via OTA.

### Docs

`openapi-v1.yaml` (`LicenseSettings` enum gains `X`, descriptions reworded) and its rendered Redoc page; `UI-Tour.md`; `Web-UI.md`; `Troubleshooting.md`; `TESTING.md`; the value comment in `settings.h`.

## Left to the builder

- Exact element ids for the Run-page transmit controls and where each gets its disabled state.
- Whether the grouped select survives the styled `.select-control` on a phone.
- Commit split (suggest: rule + Run/Chase gating; settings labels; tests; docs).
