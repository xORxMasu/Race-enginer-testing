# Race Engineer

Experimental Windows iRacing telemetry and setup-analysis tool for the **Toyota GR86 Cup**, **2014 Holden VF Commodore** and **2014 Ford FG Falcon**.

## Getting started

1. Install the latest beta release from [Releases](https://github.com/xORxMasu/Race-enginer-testing/releases).
2. Open **Setup Engineer → Build Setup**.
3. Click **Import .htm Setup** and select an iRacing Garage Export to load a setup baseline offline.
4. Click **Export Garage Audit** to save a structured JSON list of the observed setup fields, likely control families, readouts and unverified legal-options checklist.
5. Review the results before making garage adjustments. The exported audit **does not** prove any control is editable or establish legal ranges or step sizes.

## v0.9.17-beta: manual-backed GR86 handling guidance + team/pace targets

**One handling description; no per-setting calibration.** On **Setup Engineer**,
choose a real driving symptom such as "Understeer while braking / turning in"
or "Oversteer while accelerating". Race Engineer uses a source-linked
**official Toyota GR86 manual** knowledge pack (2024 manual, pp. 11–15) to
select a **specific control and direction** from the actual imported or live
CarSetup. For native damper click counters it shows **+1/−1 click and the
provisional expected counter**. For ARB indexes it shows the manual's
documented next selection, never claiming the current build makes it legal.
The recommendation appears in **Recommendations**, **Garage Setup** and
**Results**, alongside its page, reason and driving behavior to evaluate.

No driver feedback means **no invented understeer/oversteer detection**: the
system keeps observed baseline experiments and phase telemetry separately.
The handling selector is *driver-reported*, not proof that the measured car
response has one particular cause. No fixed GR86 brake-bias recommendations,
fixed-setup changes or performance tuning while **Failed Tech** is reported.
iRacing's 2024 manual predates later physics changes; verify current garage
choices and test a single change group before treating its direction as proven.

**Team / Pace Targets** opens a local, opt-in practice benchmark collection.
Drivers can save a team name, enter clean teammate laps or explicitly labeled
leaderboard references, and import/export a small CSV. Race Engineer shows
the driver's recorded best lap versus a **median of each teammate's best** for
the exact same car and track-layout identifier (filtering differing known
simulator builds/rulesets). A world-record time is a separately labeled,
**user-supplied, unauthenticated reference**, not a realistic training target
or proof the setup is wrong. Weather, fuel, tire state, draft and race-vs-
qualifying context are flagged; unmatched cars or layouts produce no gap.

**No shared online team/cloud service or automatic world-record fetching is
claimed in this version.** iRacing's `/data/stats/world_records` endpoint
requires separate authorized Data API access from the live telemetry SDK;
iRacing indicated new OAuth client IDs were paused in 2026. A future
authorized connector can feed this exact benchmark engine with official
provenance, while team data stays local until the user explicitly exports it.

Source: [iRacing Toyota GR86 Manual V2](https://s100.iracing.com/wp-content/uploads/2024/09/Toyota_GR86_Manual_V2.pdf),
[iRacing OAuth guidance](https://support.iracing.com/support/solutions/articles/31000177790-oauth-client-credentials).

## v0.9.16-beta: fix "Inspect only" appearing instead of actual GR86 setup tests

Fixed the root cause of live GR86 recommendations staying on generic inspection
text: previous builds generated click instructions **only inside offline .htm
comparisons**, discarded those comparisons when iRacing connected, and
rendered the normal live Garage Setup rows from the old inspect-only path.

When you **Import .htm Setup** (baseline) then **Compare .htm Setups**
(modified), Race Engineer now stores a small control-value reference locally
in `%LOCALAPPDATA%\\RaceEngineer\\gr86_observed_reference_pair.json`. Only
candidate garage setting names/values are retained: no private full HTML,
notes, raw telemetry or .sto files. The reference survives app restarts and
iRacing reconnection. The Garage Setup table now displays the compared
file's actual current values rather than the first imported baseline.

The same concrete **one-click test** now appears in Recommendations and as
a highlighted row in Garage Setup for both offline comparison and a matching
live GR86 setup; previous applied live values can provide a fallback.
Conflicting generic inspect-only highlights are suppressed when an
actionable observed-value experiment exists. A reported Failed Tech or fixed
setup still blocks performance edits and prioritizes recovery.

**For installations upgrading from v0.9.15 or earlier:** Import and compare
your GR86 .htm pair **one more time** to save the reference for future sessions.
Earlier versions did not store it; there is nothing that can be automatically
restored from an earlier in-memory comparison.

**Still not claimed:** The exact next spring rate, absolute min/max,
guaranteed legal increment, best tuning direction, or a proven fix for
understeer/oversteer. All tests are provisional until iRacing shows the
applied value and technical inspection result. Driver applies clicks manually.

## v0.9.15-beta: one-click GR86 tests and exact failed-tech recovery

After **Import .htm Setup** followed by **Compare .htm Setups**, the GR86 **Recommendations** screen now shows an actionable **one-click test direction** rather than generic "inspect a setting." For damper settings that the garage explicitly labels in "clicks" (e.g. +7 clicks), the app displays a provisional expected counter (e.g. `+1 click: +7 → expected +8 clicks`) and checks it against the recorded reference direction. This is a **test hypothesis**, not a certified selectable value, hard end stop, or guaranteed fix.

For spring rates in lbs/in, pressure, toe, camber, ARB and other controls **without an inherent one-click step**, the app instructs the driver to test one garage selection toward a witnessed reference value, and **never fabricates the numerical value of that next click**. Exact one-/two-click numbers require a trustworthy ordered current-session garage option list. No calibration wizard is exposed to normal drivers.

If iRacing reports **FAILED TECH**, the software shows an exact **restore previous reported tech-pass value** suggestion only where a single control or a symmetric pair changed since an observed tech-pass setup. Multi-control changes remain confounded; no failing component or legal ride-height threshold is fabricated. Driver must Apply and reconfirm tech.

The app does not click controls, alter .sto files, or claim a particular observed-value experiment solves understeer/oversteer. It continues to link clean lap tests with setup revisions and reports real measured results.

## v0.9.14-beta: GR86 phase diagnostics, official tech signal and linked A/B tests

**Analyze SQLite** now separates actual GR86 turning samples into on-brake, coast and on-throttle phases, filters implausible telemetry spikes and incident laps, and labels two-lap observations **preliminary** rather than pretending they prove handling faults. Three or more matching clean laps can promote repeated phase evidence. Historical SQLite recordings do **not** prove which setup was loaded.

After importing and comparing two GR86 `.htm` setups, **Results** includes **exact observed reference-value test candidates** (`Current → Reference Test`) isolated by control system, with symmetric spring/damper pairs grouped. Such exported values are NOT legal current-session steps or predicted faster laps, and ABS/TC ruleset-dependent dial changes are held for review.

Live Race Engineer now reads iRacing `DriverInfo.DriverSetupPassedTech` if available: a reported fail blocks live numeric trials and compares observed ride heights to an earlier *tech-pass* snapshot without claiming the lower readout is the cause. Fixed-setup sessions also block live numeric proposals. Incident-free full laps automatically save their *applied setup fingerprint* and tech status for future controlled A/B results; the original SQLite file cannot be retroactively linked.

See [GR86 engineering detail](docs/GR86_ENGINEERING.md). **No simulator automation or guessed legal range is introduced.**

## v0.9.13-beta: real GR86 garage profile improvements

The garage HTML reader now correctly recognizes GR86 **Tire Type**, **In-Car Dials**, and the colonless **Bump Rubber Length** field. The catalog can distinguish front/rear ARB size and setting, damping clicks, ABS/TC dial readouts, springs, perch offsets and tire pressures from measured weights/heights/tire wear. Comparing two exports groups possible control differences separately from dependent readouts and warns that ride-height changes need independent tech verification. No uploaded user's real setup files are committed and no hard limits or legal click sizes are invented.

## Toyota GR86 Offline Development

- Import a GR86 garage `.htm` via **Setup Engineer → Import .htm Setup** while iRacing is disconnected.
- Use **Compare .htm Setups** to see observed differences (including tire readouts), not guessed legal click sizes.
- Replay a matching finished `.ibt` offline via **Replay .ibt Laps**. The car/track must match; the recording still cannot prove the setup file used.
- Export a JSON **Garage Audit** showing fields, control candidates, readouts and **non-adjustable controls**.
- **GR86 brake bias is locked at 50%**, appears as a fixed/read-only field, and is excluded from calibration and recommendation paths, including untrusted imported option profiles.
- Historical Holden-specific 2016 suspension checks are not applied to the GR86.
- No live session, paid AI service or automatic downloads are needed for these offline workflows; no invented current GR86 legal ranges, sample laps, or numeric tuning guarantees.

See [GR86 offline development guide](docs/GR86_OFFLINE.md). The 2026 Season 1 GR86 physics update means older official car manuals explain engineering concepts but cannot certify today's garage range or stiffness mapping.

## v0.9.12-beta: automatic garage intelligence + GR86 SQLite analysis

The normal driver interface **no longer asks for calibration clicks**. While the iRacing garage is visible, applied `CarSetup` control values are learned passively and persisted locally, separated by car, track, build and ruleset. Pressure unit conversions and after-run readouts do not create fake setup changes. Prior observed values are labeled **unverified**; hard limits and tech pass are **never guessed**. GR86 brake bias stays fixed at 50%.

**Analyze SQLite** on the Setup Engineer page now reads existing local Race Engineer telemetry databases in read-only mode, summarizes real GR86 observations in Results and highlights missing channels and absent setup links. The `.sto` files and live iRacing garage are never modified.

See [automatic garage intelligence](docs/AUTO_GARAGE_INTELLIGENCE.md).

## v0.9.10-beta: PSI/kPa garage calibration correction

The live calibration wizard now has an explicit **US / PSI** or
**Metric / kPa** display selector (initialized from the app's unit setting).
The current raw CarSetup value remains visible and remains the only source
for a captured legal click; changing the display does **not** alter setup
data or manufacture legal values. Captures now recognize equivalent physical
pressures when the SDK reports compatible units, and show precise starting/
current values if there is **no physical change**.

**Press Apply in the real iRacing garage** after the first click and again
after restoring the original control. The SDK may show the old applied value
until then. See [calibration guide](docs/GARAGE_CALIBRATION.md).

## Historical: Multi-system analysis + optional legacy calibration module (v0.9.9-beta)

The Holden diagnostic engine now reviews camber, caster, toe, tire temperatures,
dampers, springs, bump stops, roll centers, wings and other systems alongside
ARBs and brake bias. **A repeated lap time is not proof of good handling.**

To obtain an exact **Current → Test** number, join a live Holden/Ford garage,
the original workflow used **Setup Engineer → Calibrate Live Garage** (no longer shown to normal drivers). The legacy wizard
watches one real, user-attested garage click and requires the initial value to
be restored before saving the two witnessed legal choices. An explicitly
confirmed handling symptom can then produce a *conditional numerical trial*
when the exact control and physical direction are supported. Paired front
camber/spring experiments need both corners calibrated.

No iRacing control writes, guessed legal ranges, inferred handling cause,
paid AI service, or unsupported native .sto generation.

See [Live Garage Calibration](docs/GARAGE_CALIBRATION.md).

## New: Admin / Data (v0.9.8-beta)

Open **Admin / Data** in the sidebar and click **Scan iRacing Folders**. Race Engineer indexes saved telemetry (.ibt), setup files (.sto), garage exports (.htm), local lap history, and any connected SDK fields without a paid subscription. **Collect Latest Holden Data** tries to import the newest completed matching Holden/Road Atlanta garage export and telemetry recording. **Export Redacted Report** creates a privacy-safe diagnostic JSON (no raw recordings, names, or full paths).

When iRacing is connected, applied changes to CarSetup are now saved locally with their actual before/after field values, making it possible to compare future laps with specific setup revisions. No automatic garage writes or made-up legal adjustment options are provided.

Documentation: [Admin data collection](docs/ADMIN_LOCAL_COLLECTION.md).

## Current scope

- Live iRacing telemetry and repeatable corner-event observations.
- Garage import and baseline-preserving offline setup planning.
- Offline spring-rate, static chassis-balance and sourced ride-frequency calculations; goal-driven what-if previews remain experimental.
- Source-grounded control catalog for GR86/Holden/Ford, with explicit distinction between observed readings and possible adjustments.
- Controlled comparison of real clean laps after manually making a garage change.

**Not yet implemented:** independently verified full legal control profiles, calibrated setup optimization, automatic application to iRacing, or native `.sto` generation. No guaranteed lap-time gain.

Technical documentation: [Holden garage audit](docs/HOLDEN_GARAGE_CATALOG.md) and [offline engineering model](docs/OFFLINE_ENGINEERING.md).
