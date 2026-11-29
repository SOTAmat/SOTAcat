# UI Tour

**Who this is for:** Users who want to understand the interface
**Prereqs:** [Getting Started](Getting-Started.md)

SOTAcat has five tabs at the bottom of the screen.

## QRX — Setup & Preparation

Prepare for your activation before operating.

- **Clock Sync** — Sync radio clock to your phone

<img src="../images/qrx-clock-sync.png" alt="Clock sync" width="300">

- **Location** — Set GPS coordinates (manual or "Locate Me")
- **Activation Reference** — Enter your summit/park ID

<img src="../images/qrx-location-reference.png" alt="Location and reference fields" width="300">

- **Nearest SOTA** — Find closest summits to your location
- **Setup Ham2K** — Open your activation reference as a new operation in the [Ham2K](https://ham2k.com/) logger, either PoLo or Logger (Next). If both are installed, Android asks once which to use.

<img src="../images/qrx-setup-ham2k.png" alt="QRX setup" width="300">

## CHASE — Click-to-Pounce

Hunt activators from the spot list.

- Tap any spot → radio tunes automatically
- Filter by mode (CW, SSB, DATA) or type (SOTA, POTA, WWFF)
- Distance shown based on your saved location, in miles or kilometers (SETTINGS → Display → Units)
- Opens WebSDR/KiwiSDR if tune targets configured

<img src="../images/chase-spots.png" alt="CHASE page with spots" width="300">

**Scan** — Press the Scan button to automatically cycle through visible spots. The radio tunes to each spot in turn and the row scrolls into view. The button changes to "Stop" while scanning. Any other interaction (refresh, filter change, column sort, row click, MyCall, or Log in Ham2K) stops the scan.

Scan resumes from where you left off: if you've stopped a scan, clicked a row, used arrow keys, or the radio is already tuned to a spot in the list, pressing Scan continues from the row *after* that one. If nothing is selected or tuned, scan begins at the top.

**Keyboard shortcuts (desktop):**
- **Space** — start/stop scan
- **j** / **k** — move down/up through spots (stops any active scan)

Scan dwell time is configurable in Settings → Display (default 7 seconds).

> **Note:** CHASE requires internet. When offline, this page will be empty.

## RUN — Operate

Control your radio during activation.

**Tune section:**
- VFO display with frequency/mode
  - **Spots row** sits above the band-range graph: a thin horizontal track of mode-colored ticks marking every spot currently visible on the CHASE page that falls within the current band (blue = CW, green = PHONE, amber = DATA). Ticks refresh live as spots come in.
    - **Tap a tick to tune the radio** to that spot's frequency and mode.
    - Distinct from the VFO tick below: that one drags; spot ticks just tap.
  - **Band-range graph** at the top is a stack of thin horizontal rows, one per visible license class (top = Extra, bottom = Technician; Novice/Advanced rows appear only when your configured license is one of those legacy classes). Each row's filled segments show where that class has FCC privileges across the current band; empty stretches mean the class has no access there.
    - **Coloring is operator-centric.** A **solid** segment is colored by your current radio mode (blue = CW, yellow = DATA, green = PHONE) and means you can operate there in that mode. A **striped** segment means your current mode is forbidden but the segment is open to one or more other modes; the stripes show which modes would let you operate there if you switched.
    - **Colors rotate when you change modes.** Switch from SSB to CW and the SSB-permitted greens become CW-permitted blues; areas that allowed only DATA+CW go from striped blue+yellow to solid blue.
    - **VFO tick.** A single white tick spans the whole stack at the dial frequency, with a faint band around it showing the mode's occupied bandwidth. The tick turns red when the app will not let you transmit there: always in SWL, outside your privileges with a US class set, never when Unlocked.
    - **Hover** a segment to see the class, exact frequency range, and full FCC mode list.
    - **Retune from the chart.** On desktop, click anywhere to jump the dial there, or drag the VFO tick to retune live. On touch, tap to jump (no live drag; the rows are too small for finger drags and would fight page scrolling).
    - **Snap steps.** Either way the dial snaps to a sensible step for your current mode (100 Hz on CW, 500 Hz on DATA, 1 kHz on SSB/AM, 5 kHz on FM) and stays clamped to the current band's edges.
  - License-class badges on the left light up to show who is permitted to operate at the current frequency/mode.
  - **Your license setting decides what can transmit.** The band plan in the app is the US (FCC) plan.
    - **SWL (receive only)**, the default: Msg, Toggle TX, the CW macro buttons, the free-text Key button, Tune ATU, SOTAmāt and both SMS buttons are disabled. The VFO shows `SWL: receive only`, or the band-plan warning for the current frequency. Tuning, mode buttons, volume and Tell Ham2K all work.
    - **A US class**: Msg, Toggle TX, the CW macro buttons, the free-text Key button and Tune ATU are disabled wherever that class may not transmit in the current mode, and the VFO says why. The spotting buttons are not affected. Toggle TX stays usable to stop a transmission that is already under way.
    - **Unlocked (no band-plan checks)**: nothing is disabled and nothing warns. The chart still draws the US rows for reference. Use this when you operate under another country's rules.
    - This applies to the buttons in this web UI only. Other apps that control the radio through SOTAcat are not restricted by it.
  - Mode indicator on the right.
- Band buttons (40m, 20m, 17m, 15m, 12m, 10m)
- Mode buttons (CW, SSB, DATA, AM, FM)
- Power and ATU controls

<img src="../images/run-tune.png" alt="Tune controls" width="300">

**Spot section:**
- SOTAmāt button (FT8 self-spot, works offline with gateway coverage)
- Spot SMS / QRT SMS (requires cell service)
- **Tell Ham2K** — hand off the current frequency and mode to the Ham2K logger via a deep-link, so its log follows the radio. Useful after self-spotting: tap to switch to the logger with the frequency and mode already set.

<img src="../images/run-spot.png" alt="Spot controls" width="300">

**Transmit section:**
- TX toggle
- Configurable CW macro buttons with placeholder support (`{MYCALL}`, `{MYREF}`, etc.). `{MYREF}` is keyed without the hyphen per CW convention (W6/NC-298 → W6/NC298; the SOTA slash is kept).
- Configure macros in Settings → CW Macros
- Macros are keyed in the radio's current mode: CW in CW/CW-R, RTTY in DATA + FSK-D, PSK31 in DATA + PSK-D. In SSB/FM/AM the radio is switched to CW temporarily and restored when done.

<img src="../images/run-transmit.png" alt="Transmit controls" width="300">

**Tip:** After self-spotting, use split-screen mode with your Ham2K logger (or your preferred logging app) on top and SOTAcat's Transmit section on the bottom. This gives you one-tap access to TX, CW macro buttons, and your log, ideal for working a pileup right after spotting yourself.

<img src="../images/splitscreen-ham2k-sotacat-run.png" alt="Split-screen with Ham2K logging and SOTAcat Transmit" width="300">

## Settings — Configuration

One-time setup and preferences.

- Callsign and license class: SWL (receive only), a US class, or Unlocked (no band-plan checks). See the RUN section for what each allows.
- WiFi networks (home, phone hotspot, AP mode)

<img src="../images/settings-wifi.png" alt="WiFi settings" width="300">

- Tune targets (WebSDR/KiwiSDR URLs)

<img src="../images/settings-tune-targets.png" alt="Tune targets settings" width="300">

- CW/Data macros (configurable keyer buttons with placeholders; sent as CW in CW/CW-R, as RTTY in DATA + FSK-D, as PSK31 in DATA + PSK-D)
- Display settings (compact mode, imperial/metric units, scan dwell time)
- "Show only bands my radio can access" — when enabled (default), the CHASE list hides spots outside your radio's native band coverage. Turn it off if you operate with a transverter so VHF/UHF spots stay visible.

<img src="../images/settings-display-and-chase-filters.png" alt="Display and chase filter settings" width="300">

- Firmware updates

<img src="../images/settings-firmware.png" alt="Firmware settings" width="300">

## About — Info

Firmware version, attribution, and licenses.

---

[← Getting Started](Getting-Started.md) · [Networking →](Networking.md)

