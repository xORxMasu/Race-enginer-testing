# GR86 Engineering — phase evidence, tech inspection, and linked experiments

Introduced in **v0.9.14-beta**. Builds on automatic garage observations and the corrected real GR86 `.htm` import.

## 1. What the program learns without a wizard

- Reads current CarSetup values and recognizes GR86 controls and readouts.
- Watches applied values while the iRacing garage is open. Observations are remembered locally, separated by car, track, build and ruleset; zero forced one-click calibration steps.
- Reads the real iRacing **DriverInfo.DriverSetupPassedTech** field, when present, for official current setup pass/fail. The field may be missing; missing is **unknown**, not assumed passed/failed. The fixed-setup flag under `WeekendInfo.WeekendOptions.IsFixedSetup` blocks numerical trial advice.
- After an official failed tech result, Race Engineer can show ride-height readouts changed since the last observed tech-pass setup in the *same current session*. These are comparisons, **not diagnosed causes** or legal minimums.
- No authorized general garage-write API or complete list of legal increment and endpoints is exposed by the public SDK. The app must never guess an end stop from the highest observed value or assume an attempted click when nothing changes.

Reference: https://github.com/sajax/irsdkdocs/blob/master/docs/yaml/driverinfo.md (DriverSetupPassedTech) and https://sajax.github.io/irsdkdocs/telemetry/ (recording/live sample model).

## 2. Evidence from the existing GR86 SQLite file

**Setup Engineer → Analyze SQLite** (while iRacing is disconnected) performs **read-only** analysis of the user's existing local Race Engineer telemetry database. The phase analyzer:

- Separates on-brake turning, coasting/steady turning, and power-on turning, using real brake, throttle, speed, steering, yaw and lateral acceleration samples. All three are provisional *input/response classifications*, not independently verified names for particular corners.
- Discards invalid speeds, unrealistic sensor spikes, off-track/pit samples, and records with a within-lap incident-count increase. A lap must cover almost the whole lap distance and at least 16 of 20 lap-position bins.
- Preserves provisional evidence from **two complete clean laps**, labeling it preliminary. Stronger repeated observation requires **three or more incident-free complete laps** in the *same track + session + 5%-distance bin + pedal phase* and reasonably stable steering-demand proxy.
- Does **not** equate steering angle divided by lateral acceleration or yaw/steer response with calibrated understeer or tire slip angle. Wheel speeds and ride heights can be null. It does not infer setup causes from lap-time consistency alone.

In the GR86 SQLite recording previously supplied for development, only two sampled laps meet complete coverage and incident-free criteria. Their phases are **preliminary**, even though the file has thousands of GR86 telemetry samples. The track display name stored in SQLite is not proof that the recording used the same exact `oulton islandhistoric` layout in the garage HTML exports.

## 3. Exact numbers without inventing legal increments

**Import .htm Setup** (reference file) → **Compare .htm Setups** (current/modified file) builds a ranked list of isolated **reference-value** experiments. The controls and numbers come from two real exports. The default trial is a one-system reversion to the reference file's witnessed value; symmetrical front/rear left/right spring/damper pairs are grouped when appropriate.

For example, a front spring pair might show `250 lbs/in → 300 lbs/in` for both sides. This is an actual **observed exported alternative**, **not** a claim that 50 lbs/in is one click, that the combination currently passes tech, that increasing front spring rate fixes any particular handling issue, or that it will improve pace.

Suspension experiments explicitly call out ride heights, corner weights, bump rubbers and other coupled readings. ABS/TC dial changes are displayed for ruleset review but not automatically promoted to changes. GR86 brake bias stays fixed at 50%. The live garage must still validate that an observed alternative is currently selectable and passes tech. The tool never writes to iRacing.

If a matching current-track telemetry recording has genuine repeated phase observations, it may help prioritize investigations. If the recording only has a display-name or historical setup association, the program **does not assert a matching layout or setup**.

## 4. Automatic setup-linked live A/B experiments

When iRacing is connected, Race Engineer records the current applied non-readout control values in an immutable **SHA-256 setup fingerprint**, including car, exact track path, build, and ruleset. A separate local SQLite table, `experiment_laps`, stores a lap's exact setup fingerprint, validated time, current SDK tech status, and source settings.

A lap enters the A/B evidence pool only if:

1. It covers nearly the entire lap and enough samples are seen.
2. It has *no incident-count increase*, with actual incident-counter observations.
3. The setup fingerprint never changes during that lap.
4. The lap analyzer returns a valid completed-lap summary.

A strong A/B result requires two or more qualifying laps **for each of two consecutive setup configurations**, **the same** car, exact track, SDK session, build, ruleset, and an official **tech pass reported on all sampled laps**. It also requires that a single independent control changed, or a recognized symmetric left/right pair. Multi-setting edits are marked **confounded** rather than pretending to identify one cause.

The displayed average-lap delta is **measured**, never a predicted or causal handling improvement. Conditions, driving input, temperature, fuel, traffic, wear, weather and track state still matter. Repeating an A/B/A series improves experimental confidence; the program does not claim statistical proof from a small sample.

Old databases lacking setup fingerprints cannot be retroactively linked to a particular `.sto`. The original two `.sto` files and GR86 SQLite database remain unchanged.

## 5. What still needs real-world simulator validation

- End-to-end verification of `DriverSetupPassedTech` update timing and availability with a real live 2026/2027 GR86 session; avoid stale reads when entering/exiting the garage.
- Actual full current legal choice lists, min/max/steps and dependent tech limits are **not published as a universal SDK schema**. This release does not fabricate them or use automation to click through the garage.
- Calibrated car-specific directional force/damping maps, slip-angle estimates, physical stiffness mappings and validated pace response require controlled simulator/race data. This tool offers exact **observed alternative test values** with conditional checks, not guaranteed optimal numerical setup prescriptions.
- Driver/track condition matching, 3+ clean repeated phase observations and more than one independent baseline-change experiment remain useful future validation.

No calibration wizard is required for the normal workflow.
