# Multi-system Holden setup diagnosis — experimental, free, local

## Why lap time alone is not a handling diagnosis

A consistent lap can still be driven with understeer, excess steering
correction, wheel-speed divergence, unstable brake loading or poor tire
contact. The new module separates four things:

1. **What is actually measured:** steering, yaw rate, brake/throttle,
   four wheel speeds, shock velocities, instantaneous tread temperatures,
   and post-run garage tread temperature/wear readouts.
2. **Possible affected systems:** camber, caster, toe, tire pressure, springs,
   dampers, ARB, bump-rubber gap, ride height dependencies, roll center,
   wing, gearing, differential (when actually present), brake bias.
3. **Missing mechanical evidence:** exact rack/road-wheel steering geometry,
   tire model, high/low-speed damper force curves, aero map, actual contact
   patch, current legal garage option list.
4. **A numerical garage trial:** only possible from verified current-session
   garage values, known direction, and corroborated handling issue.
   
## Using the development version

Run Race Engineer -> Setup Engineer -> Build Setup -> Import .htm Setup,
then Replay .ibt Laps or use Admin / Data -> Collect Latest Holden Data.
The Recommendations page summarizes additional tire and system evidence.
The Garage Setup view highlights camber observations *without* proposing an
unverified numeric target. Open Results for a full family-by-family review.

Your original native garage export stores `LastTempsOMI` and
`LastTempsIMO` as three-element arrays, plus tire wear arrays. These were
preserved by the HTML parser but omitted by the scalar `flatten_setup`
helper. The new analyzer reads the arrays in the correct direction; it does
not treat them as adjustable controls.

A two-lap recording can produce tire and suspension **measurements**.
It cannot prove any one mechanical cause; the existing 3-clean-corner-lap
gate still controls recurring steering investigations. The engine does not
need stable lap times before reporting sensor measurements.

### Source-check example (not a recommendation)

In one provided Holden baseline the **right front** shows inside 163 F,
middle 150 F and outside 136 F, with 96% inside and 99% outside tread remaining.
Inside is 15 C warmer and 3 percentage points more worn. This suggests reviewing
tread contact and alignment alongside toe, pressure, track direction and loading.
**It does not prove the currently loaded car needs different camber**.
iRacing's historical Commodore tire discussion describes approximate
10-15 C inside/outside gradients as possible starting points, not universal
numeric camber targets.

## Numerical test preview contract

`verified_numeric_trial_previews()` supports independently verified,
adjacent-choice tests for signed front/rear camber, brake bias, toe, ARB,
high-speed compression with a specifically confirmed corner, wing, caster,
and paired spring-rate changes.

Example with **SYNTHETIC TEST OPTIONS ONLY**:
- Current LF camber: -4.5 deg
- User-verified selectable choices in the test: -4.6, -4.5, -4.4 deg
- Physically corroborated outer-shoulder-overheat issue in the test
- Proposed *one legal adjacent* trial: -4.6 deg on both front corners
- Never call -4.6 a legal 2014 Holden setting from this test fixture

A historical profile is OFFLINE PREVIEW ONLY. A live garage profile must
match the actual car, track, SessionNum and open garage; all profiles are
user-attested, not independently extracted from the SDK.

The model never writes native `.sto` or modifies iRacing settings.
No test predicts a lap-time gain, exact damper-force change or optimal grip.

## Evidence needed to finish numeric setup building

- One-time **garage mapping session** to record legal options and physical
  increasing/decreasing directions for real editable controls. Ideally the
  app observes a single verified click, then restoration of the original.
  CarSetup snapshots alone do not provide menu range or provenance.
- Optional exact driver feedback (entry/mid/exit understeer, oversteer,
  harsh kerbs, braking) to corroborate phase-specific sensor events.
- Longitudinal A/B setup experiments matched by fuel, tire history and
  track conditions, to calibrate causal mechanical sensitivity.
- Paired changes and dependency checks for springs, perches, bump stop gap,
  ride heights and crossweight. Never blindly optimize every knob at once.

## Official reference material

- https://www.iracing.com/commodores-garage-12-tire-data/
- https://www.iracing.com/commodores-garage-22-shocks/
- https://www.iracing.com/commodores-garage-16-adjusting-the-spring-package/
- https://www.iracing.com/commodores-garage-24-minor-settings/
- https://github.com/kutu/pyirsdk/blob/master/vars.txt

## Testing

Run `python -m unittest discover -v` to test the synthetic constraints.
The private user recordings are *not* uploaded to GitHub or CI.

**Development state:** The multi-system observations are wired into offline replay
and the visible Setup Engineer. The broader numeric generator is a tested
Python API, not yet a finished Admin control-capture wizard or a released
one-click garage optimizer. The installed v0.9.8-beta remains unchanged.
