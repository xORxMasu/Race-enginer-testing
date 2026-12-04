# Offline Holden engineering — what actually works

The existing *Build Setup* screen now computes spring-rate relationships directly from a saved iRacing garage HTML export. No driving session is required for those calculations.

## Reproduce the calculations

With Python installed, run:

```powershell
python setup_engineering.py "baseline.htm" --goal balanced --output "engineering-report.json"
```

With an OPTIONAL saved options profile that was verified while a matching garage was open, run:

```powershell
python setup_engineering.py "baseline.htm" --goal stable --options-profile "garage_legal_options.json" --output "engineering-report.json"
```

This is an **offline hypothesis preview only**. Even a previously verified options list does not establish the legal choices in the current iRacing build/session. Recheck before editing the car. A draft made by **Export Garage Audit** is intentionally *not* a verified profile and produces no numeric previews.

The Setup Engineer view and existing **Export Garage Audit** also show/store the baseline engineering metrics. The existing screen includes a compact **Balanced / Stable / Rotation / Traction** goal selector; it changes the hypothesis order, not actual physics calibration.

### Static chassis data directly from real garage exports

When corner weight and ride-height readouts are present, the engineer also calculates total static corner weight, percent front load from all four corners, LF+RR diagonal percent, left weight percentage and the average rear-minus-front *static ride-height difference*. Those values require no additional measurements. They are not sprung mass, dynamic roll balance or an ideal brake bias. When hot pressures are present, it reports observed left-right differences, not recommended pressures.

The player's original garage exports and recorded telemetry are kept private and are **not** committed to this public repository. Automated tests use deliberately synthetic fixtures.

## Physical equations implemented

- Garage spring rates in pounds-force/inch are converted to newtons/meter using `1 lbf/in = 175.126835 N/m`.
- Front raw spring share uses the average of the *explicit* LF and RF spring rates, divided by front+rear averages. **This is not the same as actual roll stiffness balance**.
- When all the necessary, sourced vehicle parameters are supplied, calculate wheel spring rate as `K_w = K_spring × (spring travel / wheel travel)^2`.
- The simplified sprung ride frequency is `f = sqrt(K_w / m_sprung_corner) / (2π)`. It does not include tire compliance, bump stops, wheel-rate nonlinearities, aero, or crossweight.
- Optional spring-only axle roll stiffness proxy is `K_phi = K_w × track_width^2 / 2` for a symmetric pair of springs. **Does not include anti-roll bars, roll centers, tire compliance or unsprung effects.**
- Optional illustrative 1-g front normal-load fraction under braking is `static_front_sprung_fraction + cg_height / wheelbase`; this is **not** an optimal brake-bias target or a measured tire load.

No source-backed mass, weight distribution, suspension motion ratio, center-of-gravity height, wheelbase, track widths, ARB rate, aero map, damping map, or tire model is available in the garage HTML. The program **leaves these outputs uncalculated** instead of inventing Holden parameters.

For optional user-supplied measurements, create `vehicle_parameters.json` inside the RaceEngineer local data folder (or supply `--vehicle-parameters` on CLI). Every physical parameter set requires a non-empty `source`. For example, with **deliberately synthetic example values only**:

```json
{
  "source": "SYNTHETIC TEST DIMENSIONS — NOT ACTUAL HOLDEN",
  "sprung_mass_kg": 1350,
  "front_sprung_fraction": 0.52,
  "front_motion_ratio": 0.75,
  "rear_motion_ratio": 0.80,
  "front_track_m": 1.60,
  "rear_track_m": 1.60,
  "wheelbase_m": 2.60,
  "cg_height_m": 0.50
}
```

Never substitute these example numbers for verified real data.

## What-if candidate ranking

With a historical user-verified garage-options JSON for this exact car and track, the engineer can enumerate one-adjacent-choice hypotheses for:

- A softer *front* ARB as a front-grip trial — ONLY if increasing its arm number is verified to mean stiffer or softer.
- A softer *rear* ARB as a rear-traction trial, or a stiffer rear ARB as a rotation trial, subject to the same mapping proof.
- A small forward brake bias trial, ONLY if the numeric increase/decrease direction is independently established.
- Front and rear *paired* spring-rate sensitivity scenarios, as **physics explorations**. Adjusting spring rate also calls for manual spring perch, ride-height, bump-stop, crossweight and legality review.

The code orders candidate scenarios by a chosen goal. It does **not** claim to predict lap time, mechanical grip, or the optimum setup. With prior validated telemetry findings, it can prioritize candidate topics, but steering corrections are not proof of a mechanical fault.

No profile = **zero numeric candidates**. No made-up legal limits, no automatic editing of an iRacing garage or generation of native `.sto` files.

## Outstanding work to claim a true 80%-accurate race-car setup engine

1. Real car-specific legal garage ranges/choice mappings with provenance and constraints.
2. Real 2014 Holden parameters (wheel-rate ratios, sprung masses, tire/load behavior, front/rear ARB stiffness, aero platform, bump-stop geometry, damping curves).
3. Objective calibrations comparing controlled before/after laps, fuel load, track state and driver variance.
4. A full vehicle/load-transfer and transient handling model, not just quasi-static spring calculations.
5. End-to-end Windows iRacing proof and native setup export, if safely supported.

Our current program implements the **offline engineering workflow foundation**. It is not 80% validated for actual lap-time optimization.

## Public technical background

- iRacing official Commodore's Garage #5 — Roll Stiffness: https://www.iracing.com/commodores-garage-5-roll-stiffness/
- iRacing official Commodore's Garage #14 — Ride Heights, Perches, and Deflections: https://www.iracing.com/commodores-garage-14-ride-heights-perches-and-deflections/
- iRacing official Commodore's Garage #18 — Bump Stops: https://www.iracing.com/commodores-garage-18-implementing-bump-stop/
- iRacing Setup beginner guide: https://support.iracing.com/support/solutions/articles/31000168572-iracing-setup-a-beginner-s-guide-on-how-to-get-started
