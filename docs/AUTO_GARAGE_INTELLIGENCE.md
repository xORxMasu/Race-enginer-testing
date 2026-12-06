# Automatic Garage Intelligence — v0.9.12-beta

Normal users do **not** run a calibration wizard. Race Engineer passively reads the current, applied iRacing `CarSetup` while the garage is visible and stores observed values in the local `garage_observations.json` inside `%LOCALAPPDATA%\\RaceEngineer`. This is read-only observation: no mouse/keyboard automation, no SDK setup writes and no modification of `.sto` files.

## What happens automatically

- The app recognizes Toyota GR86, 2014 Holden VF and 2014 Ford FG; the car, track, iRacing build and available ruleset/context distinguish observation profiles. Changing sessions resets the edit baseline, not the saved observations.
- First visible-garage snapshot records candidate values. Later applied changes are learned without asking the driver to click/restore anything. Multiple changed controls are marked as potentially coupled. After-run measurements and fixed controls cannot create apparent legal steps. The GR86's 50% fixed brake bias remains blocked.
- Comparable values such as 20.0 psi and 137.9 kPa are treated as the same physical pressure when the difference is compatible with display rounding. Recorded raw values are retained.
- The Garage Setup screen shows automatic-learning counts and optionally mentions a previously observed setting beside the corresponding investigation. Such values are **not** guaranteed adjacent clicks.
- `Analyze SQLite` on the Setup Engineer screen opens a saved Race Engineer `.sqlite3` recording, selects actual GR86 samples, and produces a real evidence report in Results. It does not copy, overwrite or link the samples to an unproven setup.

## What automatic observation cannot determine

An observed largest value does **not** prove the garage maximum. An observed change does not prove exactly one click. Unchanged values don't indicate that an attempted click hit a limit; the SDK has no input-attempt channel. The general public `CarSetup` SDK does not publish a complete legal min/max/step catalog or expose a reliable universal Failed Tech result. Tech inspection and dependency checks must rely on verified, car/build/ruleset-specific constraints or explicit authoritative in-game validation.

The safety checker categorizes a proposed value as blocked (known fixed/uneditable or known verified violation), observed-but-needs-validation, unknown, or verified only if separately supplied current trusted legal choices **and** explicit tech pass are available. This first release does not fabricate those authoritative inputs; it intentionally does not turn passive observations into automatically verified numeric targets.

## Saved data and updates

Observations stay local, are separated by car/build/ruleset/track, and are capped in size. Prior values are reference evidence and must be re-verified after a physics or session-rules change. A broken on-disk profile is not overwritten automatically. The legacy calibration module remains in source for existing compatibility tests but has no button on the normal driver screen.

The SQLite report uses real recorded steering, yaw, lateral G, braking, throttle, and shock-velocity readings where available. It labels each 5% lap-distance interval, **not** a named turn, and does not claim that data proves understeer, a particular `.sto` setup, an optimization gain, or legal garage ranges. Null wheel-speed/ride-height channels remain unavailable.

## To improve next

Once two real GR86 `.htm` exports are available, identify observed differences and current field names. Authoritative legal-option and failed-tech integration requires a reliable exposed source; continue validating the physics-specific mapping against real driving data before enabling exact automated prescriptions.

Sources:
- https://sajax.github.io/irsdkdocs/yaml/
- https://support.iracing.com/support/solutions/articles/31000151810-failed-tech
