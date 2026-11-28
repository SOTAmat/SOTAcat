// ============================================================================
// Chase Page Logic
// ============================================================================
// Unified page for tracking SOTA, POTA, and other xOTA spots via Spothole API

// Configuration constants - adjust these to change behavior
const REFRESH_TIMER_UPDATE_INTERVAL_MS = 1000; // Update refresh timer every second
const AUTO_SUGGEST_PROMPT_MS = 3000; // Show "Auto-refresh?" prompt for 3 seconds after each manual refresh
const VFO_FREQUENCY_TOLERANCE_HZ = 100; // +/- 100 Hz for matching radio to spots

// Track which row the user explicitly clicked (for smart Ham2K row selection)
let clickedTunedRow = null;

// Chase page state encapsulated in a single object
const ChaseState = {
    // Filter state
    typeFilter: null,
    modeFilter: null,

    // Timing state
    lastRefreshTime: 0,
    lastRefreshCompleteTime: 0,
    refreshTimerInterval: null,

    // Auto-refresh suggestion state
    suggestingAutoRefresh: false,
    suggestionRevertTimeoutId: null,

    // Sort state
    sortField: "timestamp",
    lastSortField: "timestamp",
    descending: true,

    // UI state
    chaseEventListenersAttached: false,

    // Scan state
    scanActive: false,
    scanTimeoutId: null,
    scanCurrentIndex: -1,
    scanKeyboardListenerAdded: false,
};

// ============================================================================
// State Management Functions
// ============================================================================

// Load saved sort preferences from localStorage and update ChaseState
function loadSortState() {
    const savedSortField = localStorage.getItem("chaseSortField");
    const savedSortDescending = localStorage.getItem("chaseSortDescending");

    if (savedSortField !== null) {
        // The distance sort key was renamed when spots switched to canonical
        // kilometers; migrate persisted state so sorting keeps working.
        const sortField = savedSortField === "distance" ? "distanceKm" : savedSortField;
        ChaseState.sortField = sortField;
        ChaseState.lastSortField = sortField;
    } else {
        ChaseState.sortField = "timestamp";
        ChaseState.lastSortField = "timestamp";
    }

    if (savedSortDescending !== null) {
        ChaseState.descending = savedSortDescending === "true";
    } else {
        ChaseState.descending = true;
    }
}

// Save current sort preferences from ChaseState to localStorage
function saveSortState() {
    localStorage.setItem("chaseSortField", ChaseState.sortField);
    localStorage.setItem("chaseSortDescending", ChaseState.descending);
}

// Load saved type filter from localStorage (returns 'xOTA', 'Cluster', 'All', etc.)
function loadTypeFilter() {
    const savedType = localStorage.getItem("chaseTypeFilter");
    ChaseState.typeFilter = savedType !== null ? savedType : "xOTA"; // Default to xOTA only (not DX cluster)
    return ChaseState.typeFilter;
}

// Save type filter selection to localStorage and update ChaseState
function saveTypeFilter(type) {
    ChaseState.typeFilter = type;
    localStorage.setItem("chaseTypeFilter", type);
}

// Handle type filter dropdown change event (saves and applies new filter)
function onTypeFilterChange(type) {
    saveTypeFilter(type);
    applyTableFilters();
}

// Load saved mode filter from localStorage (returns 'All', 'CW', 'SSB', 'DATA', etc.)
function loadGlobalModeFilter() {
    const savedMode = localStorage.getItem("chaseModeFilter");
    ChaseState.modeFilter = savedMode !== null ? savedMode : "SSB+CW";
    return ChaseState.modeFilter;
}

// Save mode filter selection to localStorage and update ChaseState
function saveGlobalModeFilter(mode) {
    ChaseState.modeFilter = mode;
    localStorage.setItem("chaseModeFilter", mode);
}

// Apply saved mode filter to UI dropdown and table rows
function applyGlobalModeFilter() {
    // Get the mode selector element
    const modeSelector = document.getElementById("mode-filter");
    if (modeSelector && ChaseState.modeFilter !== null) {
        modeSelector.value = ChaseState.modeFilter;
    }

    // Apply the filter to the current table
    applyTableFilters();
}

// Handle mode filter dropdown change event (saves and applies new filter)
function onModeFilterChange(mode) {
    saveGlobalModeFilter(mode);
    applyGlobalModeFilter();
}

// ============================================================================
// Utility Functions
// ============================================================================

// Update the "Refreshed X ago" display or countdown for auto-refresh
function updateRefreshTimer() {
    const timerElement = document.getElementById("last-refresh-time");
    if (!timerElement) return;

    const now = Date.now();

    // Auto-refresh mode: show countdown
    if (Spots.isAutoRefreshEnabled() && Spots.getNextAutoRefreshTime() > 0) {
        const remainingMs = Spots.getNextAutoRefreshTime() - now;

        if (remainingMs <= 0) {
            timerElement.textContent = "Auto-refreshing now...";
            return;
        }

        const remainingSeconds = Math.ceil(remainingMs / 1000);
        const minutes = Math.floor(remainingSeconds / 60);
        const seconds = remainingSeconds % 60;

        if (minutes > 0) {
            timerElement.textContent = `Auto-refresh in ${minutes}:${seconds.toString().padStart(2, "0")}`;
        } else {
            timerElement.textContent = `Auto-refresh in ${seconds} sec`;
        }
        return;
    }

    // Manual mode: show time since last refresh
    if (ChaseState.lastRefreshCompleteTime === 0) {
        timerElement.textContent = "Refreshed 0:00 ago";
        return;
    }

    const elapsedSeconds = Math.floor((now - ChaseState.lastRefreshCompleteTime) / 1000);
    const minutes = Math.floor(elapsedSeconds / 60);
    const seconds = elapsedSeconds % 60;

    timerElement.textContent = `Refreshed ${minutes}:${seconds.toString().padStart(2, "0")} ago`;
}

// Start the refresh timer interval
function startRefreshTimer() {
    // Clear any existing interval
    if (ChaseState.refreshTimerInterval) {
        clearInterval(ChaseState.refreshTimerInterval);
    }

    // Update immediately
    updateRefreshTimer();

    // Update every second
    ChaseState.refreshTimerInterval = setInterval(updateRefreshTimer, REFRESH_TIMER_UPDATE_INTERVAL_MS);
}

// Stop the refresh timer interval
function stopRefreshTimer() {
    if (ChaseState.refreshTimerInterval) {
        clearInterval(ChaseState.refreshTimerInterval);
        ChaseState.refreshTimerInterval = null;
    }
}

// Start auto-refresh mode
function startAutoRefresh() {
    Spots.startAutoRefresh();

    // Clear suggestion state since user accepted
    ChaseState.suggestingAutoRefresh = false;
    if (ChaseState.suggestionRevertTimeoutId) {
        clearTimeout(ChaseState.suggestionRevertTimeoutId);
        ChaseState.suggestionRevertTimeoutId = null;
    }

    updateRefreshButtonLabel();
    updateRefreshTimer();
}

// Stop auto-refresh mode
function stopAutoRefresh() {
    Spots.stopAutoRefresh();

    // Clear suggestion state
    ChaseState.suggestingAutoRefresh = false;
    if (ChaseState.suggestionRevertTimeoutId) {
        clearTimeout(ChaseState.suggestionRevertTimeoutId);
        ChaseState.suggestionRevertTimeoutId = null;
    }

    updateRefreshButtonLabel();
    updateRefreshTimer();
}

// getBandFromFrequency() is now defined in main.js

// Update refresh button label based on current state
function updateRefreshButtonLabel() {
    const refreshButton = document.getElementById("refresh-button");
    if (!refreshButton) return;

    if (Spots.isAutoRefreshEnabled()) {
        // Auto-refresh is enabled
        Log.debug("Chase")("Button state: Disable Auto-Refresh");
        refreshButton.textContent = "Disable Auto-Refresh";
        refreshButton.classList.add("btn-auto-refresh-active");
    } else if (ChaseState.suggestingAutoRefresh) {
        // Suggest enabling auto-refresh
        Log.debug("Chase")("Button state: Auto-refresh?");
        refreshButton.textContent = "Auto-refresh?";
        refreshButton.classList.remove("btn-auto-refresh-active");
    } else {
        // Normal manual refresh
        Log.debug("Chase")("Button state: Refresh Now");
        refreshButton.textContent = "Refresh Now";
        refreshButton.classList.remove("btn-auto-refresh-active");
    }
}

// Hook called by the shared tuneRadioHz() in main.js after a tune completes.
// Updates chase-only UI (row highlight + Ham2K button enable state).
function onTuneRadioComplete() {
    updateTunedRowHighlight();
    updateMyCallButton();
}

// ============================================================================
// VFO Row Highlighting Functions
// ============================================================================

// Collapse a radio mode into its family for comparison with spot modeType.
// (Deliberately not named normalizeRadioMode: main.js owns that name for
// the firmware-mode mapper, and tab scripts share one global scope.)
function normalizeModeFamily(mode) {
    if (!mode) return null;
    const m = mode.toUpperCase();
    if (m === "USB" || m === "LSB") return "SSB";
    return m;
}

// Check if radio mode is compatible with spot modeType
function modesCompatible(radioMode, spotModeType) {
    if (!radioMode || !spotModeType) return false;

    // Direct match (all data modes are now classified as "DATA")
    return radioMode === spotModeType;
}

// Update row highlighting based on current VFO frequency/mode
function updateTunedRowHighlight() {
    const vfoHz = AppState.vfoFrequencyHz;
    const vfoMode = AppState.vfoMode;

    // Clear all highlights if VFO state unknown
    if (!vfoHz || !vfoMode) {
        document.querySelectorAll("#chase-table tbody tr.tuned-row").forEach((row) => {
            row.classList.remove("tuned-row");
        });
        return;
    }

    const normalizedVfoMode = normalizeModeFamily(vfoMode);

    document.querySelectorAll("#chase-table tbody tr").forEach((row) => {
        const rowHz = parseInt(row.dataset.hertz, 10);
        const rowModeType = row.dataset.modeType;

        if (!rowHz || !rowModeType) {
            row.classList.remove("tuned-row");
            return;
        }

        const freqMatch = Math.abs(rowHz - vfoHz) <= VFO_FREQUENCY_TOLERANCE_HZ;
        const modeMatch = modesCompatible(normalizedVfoMode, rowModeType);

        if (freqMatch && modeMatch) {
            row.classList.add("tuned-row");
        } else {
            row.classList.remove("tuned-row");
        }
    });

    // Clear clicked row if it no longer has the tuned-row class
    if (clickedTunedRow && !clickedTunedRow.classList.contains("tuned-row")) {
        clickedTunedRow = null;
    }

    // Update Ham2K button state based on whether a spot is tuned
    updateHam2kButtonState();
}

// ============================================================================
// Scan Functions
// ============================================================================

// Get visible (non-filtered) rows from the chase table
function getVisibleRows() {
    const tbody = document.querySelector("#chase-table tbody");
    if (!tbody) return [];
    return Array.from(tbody.querySelectorAll("tr:not(.hidden)"));
}

// Start scanning through visible spots.
// Resume order (mirrors navigateRow's convention): clickedTunedRow first, then
// the first .tuned-row in the visible list. advanceScan increments before
// tuning, so we land on the row AFTER the cursor.
function startScan() {
    const visibleRows = getVisibleRows();
    if (visibleRows.length === 0) return;

    let startIndex = -1;
    if (clickedTunedRow) {
        const idx = visibleRows.indexOf(clickedTunedRow);
        if (idx !== -1) startIndex = idx;
    }
    if (startIndex === -1) {
        const tunedRow = visibleRows.find(r => r.classList.contains("tuned-row"));
        if (tunedRow) startIndex = visibleRows.indexOf(tunedRow);
    }

    ChaseState.scanActive = true;
    ChaseState.scanCurrentIndex = startIndex;
    updateScanButtonLabel();
    advanceScan();
}

// Stop scanning
function stopScan() {
    if (!ChaseState.scanActive && !ChaseState.scanTimeoutId) return;
    ChaseState.scanActive = false;
    if (ChaseState.scanTimeoutId) {
        clearTimeout(ChaseState.scanTimeoutId);
        ChaseState.scanTimeoutId = null;
    }
    ChaseState.scanCurrentIndex = -1;
    updateScanButtonLabel();
}

// Toggle scanning on/off
function toggleScan() {
    if (ChaseState.scanActive) {
        stopScan();
    } else {
        startScan();
    }
}

// Advance to the next spot in the scan
function advanceScan() {
    if (!ChaseState.scanActive) return;

    const visibleRows = getVisibleRows();
    if (visibleRows.length === 0) {
        stopScan();
        return;
    }

    ChaseState.scanCurrentIndex = (ChaseState.scanCurrentIndex + 1) % visibleRows.length;
    const row = visibleRows[ChaseState.scanCurrentIndex];

    const hertz = parseInt(row.dataset.hertz, 10);
    const modeType = row.dataset.modeType;
    if (hertz && hertz > 0 && modeType) {
        tuneRadioHz(hertz, modeType);
        clickedTunedRow = row;
    }

    row.scrollIntoView({ behavior: "smooth", block: "center" });

    ChaseState.scanTimeoutId = setTimeout(advanceScan, AppState.scanDwellTimeMs);
}

// Update scan button text and visual state
function updateScanButtonLabel() {
    const btn = document.getElementById("scan-button");
    if (!btn) return;
    if (ChaseState.scanActive) {
        btn.textContent = "Stop";
        btn.classList.add("active");
    } else {
        btn.textContent = "Scan";
        btn.classList.remove("active");
    }
}

// Navigate to an adjacent visible row by offset (-1 = up, +1 = down)
function navigateRow(offset) {
    stopScan();

    const visibleRows = getVisibleRows();
    if (visibleRows.length === 0) return;

    // Find current position from clickedTunedRow or first tuned-row
    let currentIndex = -1;
    if (clickedTunedRow) {
        currentIndex = visibleRows.indexOf(clickedTunedRow);
    }
    if (currentIndex === -1) {
        const tunedRow = visibleRows.find(r => r.classList.contains("tuned-row"));
        if (tunedRow) currentIndex = visibleRows.indexOf(tunedRow);
    }

    // Compute target: if no current row, up goes to last, down goes to first
    let targetIndex;
    if (currentIndex === -1) {
        targetIndex = offset > 0 ? 0 : visibleRows.length - 1;
    } else {
        targetIndex = (currentIndex + offset + visibleRows.length) % visibleRows.length;
    }

    const row = visibleRows[targetIndex];
    const hertz = parseInt(row.dataset.hertz, 10);
    const modeType = row.dataset.modeType;
    if (hertz && hertz > 0 && modeType) {
        tuneRadioHz(hertz, modeType);
        clickedTunedRow = row;
    }

    row.scrollIntoView({ behavior: "smooth", block: "center" });
}

// Keyboard handler for spacebar scan toggle and arrow navigation
function onChaseKeydown(event) {
    if (["INPUT", "SELECT", "TEXTAREA"].includes(event.target.tagName)) return;

    if (event.code === "Space") {
        event.preventDefault();
        toggleScan();
    } else if (event.key === "k") {
        navigateRow(-1);
    } else if (event.key === "j") {
        navigateRow(1);
    }
}

// ============================================================================
// MyCall Button Functions
// ============================================================================

function updateMyCallButton() {
    const btn = document.getElementById("mycall-button");
    if (!btn) return;

    const callSign = AppState.callSign;
    const vfoMode = AppState.vfoMode;
    const vfoFreq = AppState.vfoFrequencyHz;
    const modeCategory = vfoMode ? getModeCategory(vfoMode) : null;

    // Button label: "Toggle TX" in phone mode, "MyCall" otherwise
    if (modeCategory === "PHONE") {
        btn.textContent = "Toggle TX";
    } else {
        btn.textContent = "MyCall";
    }

    // Mode-based coloring (same classes as Run page Msg buttons)
    const modeClasses = ["msg-mode-cw", "msg-mode-voice", "msg-mode-data"];
    modeClasses.forEach((cls) => btn.classList.remove(cls));
    if (modeCategory === "CW") {
        btn.classList.add("msg-mode-cw");
    } else if (modeCategory === "DATA") {
        btn.classList.add("msg-mode-data");
    } else {
        btn.classList.add("msg-mode-voice");
    }

    // Remove any leftover xmit active state
    btn.classList.remove("active");

    // Determine disabled state
    let shouldDisable = false;
    let title = "";

    if (modeCategory === "PHONE") {
        // Phone mode: acts as Toggle TX; only disable if privileges don't allow
        const userLicense = getUserLicenseClass();
        if (vfoFreq && userLicense) {
            // License class "Not set": no band-plan limits
            const status = checkPrivileges(vfoFreq, vfoMode, userLicense);
            if (!status.inBand) {
                shouldDisable = true;
                title = "Out of band";
            } else if (!status.modeAllowed) {
                shouldDisable = true;
                title = "Mode not allowed here";
            } else if (!status.userCanTransmit) {
                shouldDisable = true;
                title = "Outside your privileges";
            }
        }
        // If Phone and enabled, show xmit active state if applicable
        if (!shouldDisable && AppState.isXmitActive) {
            btn.classList.add("active");
        }
    } else if (modeCategory === "DATA") {
        // DATA mode: no keyer action available
        shouldDisable = true;
        title = "Not available in DATA mode";
    } else {
        // CW mode: sends callsign; disable only if no privilege
        const userLicense = getUserLicenseClass();
        if (vfoFreq && userLicense) {
            // License class "Not set": no band-plan limits
            const status = checkPrivileges(vfoFreq, vfoMode, userLicense);
            if (!status.inBand) {
                shouldDisable = true;
                title = "Out of band";
            } else if (!status.modeAllowed) {
                shouldDisable = true;
                title = "Mode not allowed here";
            } else if (!status.userCanTransmit) {
                shouldDisable = true;
                title = "Outside your privileges";
            }
        }
    }

    btn.disabled = shouldDisable;
    btn.title = title;
}

function onMyCallClick() {
    stopScan();
    const callSign = AppState.callSign;

    // No callsign set: alert and navigate to Settings
    if (!callSign) {
        alert("Set callsign in Settings");
        openTab("Settings").then(() => {
            const input = document.getElementById("callsign");
            if (input) input.focus();
        });
        return;
    }

    const modeCategory = getModeCategory(AppState.vfoMode);

    if (modeCategory === "PHONE") {
        // Phone mode: toggle TX (same as old behavior)
        toggleXmit();
        updateMyCallButton();
        return;
    }

    // Non-phone: send callsign via keyer
    sendKeys(callSign);
}

// ============================================================================
// Ham2K Deep Link Integration
// ============================================================================
// Note: buildXotaDeepLink() and mapModeForHam2k() are defined in main.js

// Valid Ham2K sig types (lowercase)
// Note: PoLo does not yet support "iota" as a recognized activity type
const VALID_HAM2K_SIGS = ["sota", "pota", "wwff", "gma", "wca", "zlota"];

// Check if a sig type is valid for Ham2K
function isValidHam2kSig(sig) {
    if (!sig) return false;
    return VALID_HAM2K_SIGS.includes(sig.toLowerCase());
}

// Get data from the currently tuned row (if any)
// Prefers the user-clicked row if still highlighted, otherwise falls back to first tuned row.
function getTunedSpotData() {
    const tunedRow = (clickedTunedRow && clickedTunedRow.classList.contains("tuned-row"))
        ? clickedTunedRow
        : document.querySelector("#chase-table tbody tr.tuned-row");
    if (!tunedRow) {
        Log.debug("Chase")("No tuned row found");
        return null;
    }

    const data = {
        activatorCallsign: tunedRow.dataset.activatorCallsign || "",
        locationId: tunedRow.dataset.locationId || "",
        sig: tunedRow.dataset.sig || "",
        hertz: parseInt(tunedRow.dataset.hertz, 10) || 0,
        modeType: tunedRow.dataset.modeType || "",
    };
    Log.debug("Chase")("Tuned spot data:", JSON.stringify(data));
    return data;
}

// Check if tuned spot is valid for Ham2K logging (has freq, mode, callsign)
function isTunedSpotValidForHam2k() {
    const tunedSpot = getTunedSpotData();
    if (!tunedSpot) return false;

    // Must have frequency, mode, and callsign
    if (!tunedSpot.hertz || tunedSpot.hertz <= 0) return false;
    if (!tunedSpot.modeType) return false;
    if (!tunedSpot.activatorCallsign) return false;

    return true;
}

// Update Ham2K button enabled state based on whether a valid xOTA spot is tuned
function updateHam2kButtonState() {
    const ham2kBtn = document.getElementById("ham2k-chase-button");
    if (!ham2kBtn) return;

    ham2kBtn.disabled = !isTunedSpotValidForHam2k();
}

// Build Ham2K deep link for Chase page (their activation); Ham2K presents the
// QSO in whatever operation is currently open, so S2S needs no our.refs.
function buildHam2kChaseLink() {
    const tunedSpot = getTunedSpotData();
    if (!tunedSpot) {
        Log.debug("Chase")("buildHam2kChaseLink: no tuned spot");
        return null;
    }

    // Collect all callsigns from tuned rows with the same reference as the primary row
    const primaryCall = tunedSpot.activatorCallsign;
    const primaryRef = tunedSpot.locationId;
    const callsigns = [primaryCall];
    if (primaryRef && primaryRef !== "-") {
        document.querySelectorAll("#chase-table tbody tr.tuned-row").forEach((row) => {
            const rowCall = row.dataset.activatorCallsign;
            if (rowCall && row.dataset.locationId === primaryRef && !callsigns.includes(rowCall)) {
                callsigns.push(rowCall);
            }
        });
    }
    const theirCall = callsigns.join(",");
    const freq = tunedSpot.hertz;
    const mode = mapModeForHam2k(tunedSpot.modeType);

    // Reference and sig are optional (only for x-OTA spots)
    const theirRef = tunedSpot.locationId && tunedSpot.locationId !== "-" ? tunedSpot.locationId : null;
    const theirSig = isValidHam2kSig(tunedSpot.sig) ? tunedSpot.sig.toLowerCase() : null;

    const params = {
        baseUrl: HAM2K_DEEP_LINK_QSO_BASE,
        theirCall: theirCall,
        theirRef: theirRef,
        theirSig: theirSig,
        freq: freq,
        mode: mode,
    };

    Log.info("Chase")("Ham2K params:", JSON.stringify(params));
    return buildXotaDeepLink(params);
}

// Launch Ham2K logger app for logging chase QSO
function launchHam2kChase() {
    stopScan();
    const url = buildHam2kChaseLink();
    if (url) {
        Log.info("Chase")("Launching Ham2K for chase:", url);
        // Use location.href for mobile deep link compatibility
        window.location.href = url;
    } else {
        Log.warn("Chase")("Cannot launch Ham2K - no valid xOTA spot tuned");
        alert("Cannot launch Ham2K logger - tune to a SOTA/POTA spot first");
    }
}

// ============================================================================
// Table Rendering
// ============================================================================

// Sort chase data in place by current sort field and direction
function sortChaseData(data) {
    data.sort((a, b) => {
        if (a[ChaseState.sortField] < b[ChaseState.sortField]) return ChaseState.descending ? 1 : -1;
        if (a[ChaseState.sortField] > b[ChaseState.sortField]) return ChaseState.descending ? -1 : 1;
        return 0;
    });
}

// Partition spots into user's own spots and others for pinning at top
// Handles prefixes (S5/KC6X) and suffixes (KC6X/P, KC6X/M)
function partitionMySpots(data, userCall) {
    if (!userCall) {
        return { mySpots: [], otherSpots: data };
    }

    const mySpots = [];
    const otherSpots = [];

    data.forEach((spot) => {
        const callParts = spot.activatorCallsign ? spot.activatorCallsign.toUpperCase().split("/") : [];
        if (callParts.includes(userCall)) {
            mySpots.push(spot);
        } else {
            otherSpots.push(spot);
        }
    });

    return { mySpots, otherSpots };
}

// Build reference link element based on spot type (SOTA, POTA, WWFF, ZLOTA)
function buildReferenceLink(spot) {
    if (spot.locationID === "-") {
        return document.createTextNode(spot.locationID);
    }

    const refLink = document.createElement("a");
    refLink.target = "_blank";
    refLink.textContent = spot.locationID;

    if (spot.sig === "SOTA") {
        refLink.href = `https://sotl.as/summits/${spot.locationID}`;
    } else if (spot.sig === "POTA") {
        refLink.href = `https://pota.app/#/park/${spot.locationID}`;
    } else if (spot.sig === "WWFF") {
        refLink.href = `https://wwff.co/directory/?showRef=${spot.locationID}`;
    } else if (spot.sig === "ZLOTA") {
        // Convert slash format (ZLP/WK-0503) to underscore format (ZLP_WK-0503) for URL
        const urlRef = spot.locationID.replace("/", "_");
        refLink.href = `https://ontheair.nz/assets/${urlRef}`;
    } else {
        // Cluster or other types without reference - just show text
        return document.createTextNode(spot.locationID);
    }

    return refLink;
}

// Build a single chase table row element
function buildChaseRow(spot, isMySpot) {
    const row = document.createElement("tr");
    const modeType = spot.modeType;

    // Add data attributes for VFO matching and Ham2K deep linking
    row.dataset.hertz = spot.hertz || 0;
    row.dataset.modeType = modeType;
    row.dataset.activatorCallsign = spot.activatorCallsign || "";
    row.dataset.locationId = spot.locationID || "";
    row.dataset.sig = spot.sig || "";

    // Add classes for filtering
    row.classList.add(`row-mode-${modeType}`);
    row.classList.add(`row-type-${spot.sig}`);

    // Add band class for band filtering
    const band = getBandFromFrequency(spot.hertz);
    if (band) {
        row.classList.add(`row-band-${band}`);
    }

    // Mark user's own spots with special class for frozen styling
    if (isMySpot) {
        row.classList.add("my-spot-row");
    }

    // Make entire row clickable to tune radio (except for links)
    row.classList.add("cursor-pointer");
    row.onclick = function (event) {
        if (event.target.tagName === "A" || event.target.closest("a")) {
            return; // Let the link handle it
        }
        stopScan();
        if (spot.hertz && spot.hertz > 0) {
            tuneRadioHz(spot.hertz, spot.modeType);
            clickedTunedRow = row;
        }
    };

    // 1. UTC time (ensure Date object; cache round-trip deserializes as string)
    const ts = spot.timestamp instanceof Date ? spot.timestamp : new Date(spot.timestamp);
    const formattedTime = `${ts.getUTCHours().toString().padStart(2, "0")}:${ts.getUTCMinutes().toString().padStart(2, "0")}`;
    const utcCell = row.insertCell();
    utcCell.textContent = formattedTime;

    // Age-based coloring: fresh spots are neutral, older spots turn warm/red
    const ageMinutes = (Date.now() - ts.getTime()) / 60000;
    if (ageMinutes > 5) {
        const t = Math.min((ageMinutes - 5) / 55, 1); // 0..1 over 5–60 min range
        const lightness = 97 - t * 22; // 97% → 75%
        utcCell.style.backgroundColor = `hsl(0, 80%, ${lightness}%)`;
    }

    // 2. Callsign
    const callsignCell = row.insertCell();
    const callsignLink = document.createElement("a");
    callsignLink.href = `https://qrz.com/db/${spot.baseCallsign}`;
    callsignLink.target = "_blank";
    callsignLink.textContent = spot.activatorCallsign;
    callsignCell.appendChild(callsignLink);

    // 3. MHz Frequency (styled digits)
    const frequencyCell = row.insertCell();
    if (spot.hertz && typeof spot.hertz === "number") {
        const freqMHz = spot.hertz / 1000000;
        const [wholePart, fracPart] = freqMHz.toFixed(3).split(".");

        const wholeSpan = document.createElement("span");
        wholeSpan.className = "freq-whole";
        wholeSpan.textContent = wholePart;

        const fracSpan = document.createElement("span");
        fracSpan.className = "freq-frac";
        fracSpan.textContent = `.${fracPart}`;

        frequencyCell.appendChild(wholeSpan);
        frequencyCell.appendChild(fracSpan);

        // Add band coloring
        const freqBand = getBandFromFrequency(spot.hertz);
        if (freqBand) {
            frequencyCell.classList.add("band-cell", `band-${freqBand}`);
        }
    }

    // 4. Mode
    const modeCell = row.insertCell();
    modeCell.textContent = spot.mode.toUpperCase().trim();
    modeCell.classList.add("mode-cell");
    modeCell.classList.add(`mode-cell-${modeType}`);

    // 5. Type (xOTA program badge: SOTA/POTA/etc.)
    const typeCell = row.insertCell();
    const typeBadge = document.createElement("span");
    typeBadge.className = `type-badge type-badge-${spot.sig}`;
    typeBadge.textContent = spot.sig;
    typeCell.appendChild(typeBadge);

    // 6. Reference (with appropriate link based on type)
    const refCell = row.insertCell();
    refCell.appendChild(buildReferenceLink(spot));

    // 7. Distance (canonical kilometers, formatted for the selected unit;
    // the column header names the unit)
    row.insertCell().textContent = formatChaseDistance(spot.distanceKm);

    // 8. Details
    row.insertCell().textContent = spot.details;

    // 9. Comments
    row.insertCell().textContent = spot.comments;

    return row;
}

// Update chase table display with sorted spots from Spots module
function updateChaseTable() {
    const distanceHeading = document.getElementById("chase-distance-heading");
    if (distanceHeading) {
        distanceHeading.textContent = getDistanceUnitsLabel();
    }

    const data = Spots.getAll();
    if (data === null) {
        Log.info("Chase")("Json is null");
        return;
    }

    sortChaseData(data);

    const userCall = AppState.callSign ? AppState.callSign.toUpperCase() : "";
    const { mySpots, otherSpots } = partitionMySpots(data, userCall);
    const orderedData = [...mySpots, ...otherSpots];

    const tbody = document.querySelector("#chase-table tbody");
    const newTbody = document.createElement("tbody");

    orderedData.forEach((spot, index) => {
        const isMySpot = index < mySpots.length;
        const row = buildChaseRow(spot, isMySpot);
        newTbody.appendChild(row);
    });

    tbody.parentNode.replaceChild(newTbody, tbody);

    // The old tbody is detached now; a stale clickedTunedRow would keep its
    // tuned-row class forever (the highlight updater only reaches attached
    // rows) and feed old spot data to navigation and Ham2K links. Remap it
    // to the rebuilt row for the same spot, or drop it.
    if (clickedTunedRow) {
        const d = clickedTunedRow.dataset;
        clickedTunedRow = Array.from(newTbody.rows).find(
            (row) =>
                row.dataset.activatorCallsign === d.activatorCallsign &&
                row.dataset.hertz === d.hertz &&
                row.dataset.modeType === d.modeType
        ) || null;
    }

    Log.info("Chase")("table updated");

    setTimeout(applyTableFilters, 0);

    // Highlight row matching current VFO frequency/mode
    updateTunedRowHighlight();
}

// ============================================================================
// Filtering
// ============================================================================

// Apply mode and type filters to table rows, showing/hiding as needed
function applyTableFilters() {
    const tableBody = document.querySelector("#chase-table tbody");
    if (!tableBody) {
        Log.warn("Chase")("Table body not found, cannot apply filters");
        return;
    }

    const allRows = tableBody.querySelectorAll("tr");
    if (allRows.length === 0) {
        Log.warn("Chase")("No rows in table, skipping filter application");
        return;
    }

    // Get current filter settings
    const selectedMode = ChaseState.modeFilter || "All";
    const selectedType = ChaseState.typeFilter || "All";

    // Get band filter state - only filter if enabled AND we have a valid radio type
    let allowedBands = null;
    if (AppState.filterBandsEnabled && AppState.radioType) {
        allowedBands = getRadioBands(AppState.radioType);
    }

    Log.debug("Chase")(`Applying filters - Mode: ${selectedMode}, Type: ${selectedType}, BandFilter: ${allowedBands ? "active" : "off"}, Rows: ${allRows.length}`);

    let visibleRows = 0;
    let hiddenRows = 0;

    allRows.forEach((row) => {
        // Check filters
        let modeMatch = false;
        let typeMatch = false;

        // Mode filter
        if (selectedMode === "All") {
            modeMatch = true;
        } else if (selectedMode === "SSB+CW") {
            modeMatch = row.classList.contains("row-mode-SSB") || row.classList.contains("row-mode-CW");
        } else {
            modeMatch = row.classList.contains(`row-mode-${selectedMode}`);
        }

        // Type filter
        if (selectedType === "All") {
            typeMatch = true;
        } else if (selectedType === "xOTA") {
            // Show all xOTA spots (SOTA, POTA, WWFF, GMA, IOTA, WCA, etc.) but NOT Cluster
            typeMatch = !row.classList.contains("row-type-Cluster");
        } else if (selectedType === "Cluster") {
            // Show only DX cluster spots (non-xOTA)
            typeMatch = row.classList.contains("row-type-Cluster");
        } else {
            // Specific type (SOTA, POTA, WWFF, GMA, IOTA, WCA)
            typeMatch = row.classList.contains(`row-type-${selectedType}`);
        }

        // Band filter - check if spot's band is in the allowed bands list
        let bandMatch = true;
        if (allowedBands !== null) {
            // Find the band class on this row
            const bandClass = Array.from(row.classList).find(c => c.startsWith('row-band-'));
            if (bandClass) {
                const band = bandClass.replace('row-band-', '');
                bandMatch = allowedBands.includes(band);
            }
            // If no band class found, show the row (graceful degradation for unknown frequencies)
        }

        // Show row only if ALL filters match
        if (modeMatch && typeMatch && bandMatch) {
            row.classList.remove("hidden");
            // Apply alternating row background based on visible row index
            row.classList.toggle("even-row", visibleRows % 2 === 1);
            visibleRows++;
        } else {
            row.classList.add("hidden");
            row.classList.remove("even-row");
            hiddenRows++;
        }
    });

    Log.debug("Chase")(`Filter applied: ${visibleRows} visible, ${hiddenRows} hidden`);
}

// ============================================================================
// Sorting
// ============================================================================

// Update visual sort indicators on table headers (shows ascending/descending arrows)
function updateSortIndicators(headers, sortField, descending) {
    headers.forEach((header) => {
        const span = header.querySelector("span[data-sort-field]");
        if (span && span.getAttribute("data-sort-field") === sortField) {
            span.setAttribute("data-sort-dir", descending ? "desc" : "asc");
        } else if (span) {
            span.removeAttribute("data-sort-dir");
        }
    });
}

// ============================================================================
// Data Fetching
// ============================================================================

// Fetch latest spot data from Spothole API with rate limiting (force=true bypasses rate limit)
async function refreshChaseJson(force, userInitiated = false) {
    const refreshButton = document.getElementById("refresh-button");

    try {
        if (refreshButton) {
            refreshButton.textContent = "Refreshing...";
            refreshButton.disabled = true;
        }

        await Spots.refresh({ force });
        // updateChaseTable runs via the Spots subscriber installed in
        // attachChaseEventListeners(); explicitly calling it here would
        // double-render.
        ChaseState.lastRefreshCompleteTime = Spots.getLastFetchCompleteTime();
        startRefreshTimer();

        // After a manual refresh, show "Auto-refresh?" prompt for 3 seconds
        if (userInitiated && !Spots.isAutoRefreshEnabled()) {
            if (ChaseState.suggestionRevertTimeoutId) {
                clearTimeout(ChaseState.suggestionRevertTimeoutId);
            }
            ChaseState.suggestingAutoRefresh = true;
            ChaseState.suggestionRevertTimeoutId = setTimeout(() => {
                ChaseState.suggestingAutoRefresh = false;
                ChaseState.suggestionRevertTimeoutId = null;
                updateRefreshButtonLabel();
            }, AUTO_SUGGEST_PROMPT_MS);
        }
    } catch (error) {
        Log.error("Chase")("Refresh error:", error);
        if (force) {
            alert("Failed to fetch spots from Spothole API. Please check your internet connection and try again.");
        }
    } finally {
        if (refreshButton) {
            updateRefreshButtonLabel();
            refreshButton.disabled = false;
        }
    }
}

// ============================================================================
// Event Handler Attachment
// ============================================================================

// Subscriber callback for Spots updates. Re-renders the chase table when
// spots cache changes. Defined at module scope (not inline) so onChaseLeaving
// can pass the same reference to Spots.unsubscribe() and avoid leaking
// subscribers across tab switches.
function onChaseSpotsChanged() {
    if (typeof updateChaseTable === "function") {
        updateChaseTable();
    }
}

// Attach all Chase page event listeners
function attachChaseEventListeners() {
    // Only attach once to prevent memory leaks
    if (ChaseState.chaseEventListenersAttached) {
        return;
    }
    ChaseState.chaseEventListenersAttached = true;

    const refreshButton = document.getElementById("refresh-button");
    if (refreshButton) {
        refreshButton.addEventListener("click", () => {
            stopScan();
            if (Spots.isAutoRefreshEnabled()) {
                // Currently in auto-refresh mode - turn it off
                stopAutoRefresh();
            } else if (ChaseState.suggestingAutoRefresh) {
                // Data is already fresh from the refresh that triggered this prompt
                startAutoRefresh();
            } else {
                // Normal manual refresh
                refreshChaseJson(true, true);
            }
        });
    }

    // Update button label to reflect current state
    updateRefreshButtonLabel();

    // MyCall button (replaces Toggle TX)
    const myCallBtn = document.getElementById("mycall-button");
    if (myCallBtn) {
        myCallBtn.addEventListener("click", onMyCallClick);
    }

    // Ham2K chase button
    const ham2kChaseBtn = document.getElementById("ham2k-chase-button");
    if (ham2kChaseBtn) {
        ham2kChaseBtn.addEventListener("click", launchHam2kChase);
    }

    // Scan button
    const scanBtn = document.getElementById("scan-button");
    if (scanBtn) {
        scanBtn.addEventListener("click", toggleScan);
    }

    // Spacebar to toggle scan (on document, guarded by flag to prevent duplicates)
    if (!ChaseState.scanKeyboardListenerAdded) {
        document.addEventListener("keydown", onChaseKeydown);
        ChaseState.scanKeyboardListenerAdded = true;
    }

    // Load all saved settings
    loadSortState();

    // Load and apply filters
    loadGlobalModeFilter();
    loadTypeFilter();

    const modeSelector = document.getElementById("mode-filter");
    if (modeSelector) {
        modeSelector.onchange = function () {
            stopScan();
            onModeFilterChange(this.value);
        };
    }

    const typeSelector = document.getElementById("type-filter");
    if (typeSelector) {
        typeSelector.onchange = function () {
            stopScan();
            onTypeFilterChange(this.value);
        };
    }

    // Set up column sorting
    const headers = document.querySelectorAll("#chase-table th");
    headers.forEach((header) => {
        const sortSpan = header.querySelector("span[data-sort-field]");
        if (sortSpan) {
            header.replaceWith(header.cloneNode(true));
            const newHeader = document
                .querySelector(
                    `#chase-table th span[data-sort-field='${sortSpan.getAttribute("data-sort-field")}']`
                )
                .closest("th");

            newHeader.addEventListener("click", function () {
                stopScan();
                const clickedSortField = sortSpan.getAttribute("data-sort-field");
                if (clickedSortField === ChaseState.lastSortField) {
                    ChaseState.descending = !ChaseState.descending;
                } else {
                    ChaseState.lastSortField = clickedSortField;
                    ChaseState.descending = true;
                }
                ChaseState.sortField = clickedSortField;
                saveSortState();
                updateSortIndicators(
                    document.querySelectorAll("#chase-table th"),
                    ChaseState.sortField,
                    ChaseState.descending
                );
                updateChaseTable();
            });
        }
    });

    // Re-render table whenever spots change (manual refresh, auto-refresh,
    // or cache restore on page load).
    Spots.subscribe(onChaseSpotsChanged);
}

// ============================================================================
// Page Lifecycle
// ============================================================================

// Called when Chase tab becomes visible
async function onChaseAppearing() {
    Log.info("Chase")("tab appearing");

    // Load callsign for spot pinning and MyCall button (non-blocking)
    ensureCallSignLoaded().then(() => updateMyCallButton());

    // Load radio type and filter settings for band filtering
    await loadRadioType();
    loadFilterBandsSetting();
    loadScanDwellTime();
    loadUnitsSetting();
    ensureLicenseClassLoaded();

    // Subscribe to VFO changes and start polling for row highlighting
    subscribeToVfo(updateTunedRowHighlight);
    subscribeToVfo(updateMyCallButton);
    startGlobalVfoPolling();

    // Start the refresh timer
    startRefreshTimer();

    // Attach event listeners for all controls
    attachChaseEventListeners();

    // Update MyCall button state
    updateMyCallButton();

    // Set filter dropdown values (do this every time for state consistency)
    const modeSelector = document.getElementById("mode-filter");
    if (modeSelector) {
        modeSelector.value = ChaseState.modeFilter;
    }

    const typeSelector = document.getElementById("type-filter");
    if (typeSelector) {
        typeSelector.value = ChaseState.typeFilter;
    }

    // If memory is empty, try the localStorage cache. Then render whatever
    // we have. On true cold-start (no memory, no cache) fall through to a
    // fresh fetch.
    if (Spots.getAll() === null) {
        Spots._restoreCache();
    }

    if (Spots.loadAutoRefreshPref()) {
        startAutoRefresh(); // chase-level wrapper: also updates the button label
    }

    if (Spots.getAll() !== null) {
        Log.debug("Chase")("tab appearing: rendering existing spots");
        // The "Refreshed N ago" timer reflects when these spots were actually
        // fetched, which for a cache restore predates this render.
        ChaseState.lastRefreshCompleteTime = Spots.getLastFetchCompleteTime();
        updateChaseTable();
    } else {
        Log.debug("Chase")("tab appearing: fetching new data");
        refreshChaseJson(true);
    }

    updateSortIndicators(document.querySelectorAll("#chase-table th"), ChaseState.sortField, ChaseState.descending);
}

// Called when Chase tab is hidden
function onChaseLeaving() {
    Log.info("Chase")("tab leaving");

    // Unsubscribe from VFO changes (this also stops polling if no other subscribers)
    unsubscribeFromVfo(updateTunedRowHighlight);
    unsubscribeFromVfo(updateMyCallButton);

    // Stop the refresh timer display
    stopRefreshTimer();

    // Note: auto-refresh state is managed by Spots module; it continues
    // to run independently of tab visibility.

    // Clear suggestion state
    ChaseState.suggestingAutoRefresh = false;
    if (ChaseState.suggestionRevertTimeoutId) {
        clearTimeout(ChaseState.suggestionRevertTimeoutId);
        ChaseState.suggestionRevertTimeoutId = null;
    }

    // Stop scanning
    stopScan();
    if (ChaseState.scanKeyboardListenerAdded) {
        document.removeEventListener("keydown", onChaseKeydown);
        ChaseState.scanKeyboardListenerAdded = false;
    }

    // Save all settings
    saveSortState();

    // Unsubscribe from Spots updates to prevent leaking subscribers across tab switches
    Spots.unsubscribe(onChaseSpotsChanged);

    // Reset event listener flag so they can be reattached when returning to this tab
    // (necessary because DOM is recreated on each tab switch)
    ChaseState.chaseEventListenersAttached = false;
}
