# Holden garage control catalog — development checklist

This module audits an iRacing exported garage setup without needing a driving session. Historical iRacing documentation describes setup systems, but does not establish which choices are legal in a specific current simulation/car/session.

## In the application

1. Open Setup Engineer → Build Setup → **Import .htm Setup**.
2. Select an iRacing garage HTML export.
3. Click **Export Garage Audit** and choose where to save the JSON review file.
4. The JSON records every scalar value with its complete nested garage path, likely adjustment family, evidence status and post-run readouts. The `review_draft.options` records are **not verified**, and their `values` arrays are intentionally empty.

The audit can be produced entirely offline. Do not infer adjustable ranges, actual garage clicks, or damping physics from the numbers in one or several exported setups.

## How to advance from audit to trusted car controls

A current iRacing garage session must be checked for each candidate field. Record:
- Exact `CarSetup` path for the selected 2014 Holden VF (Ford must have its own evidence).
- Whether the control is actually editable in this setup/session.
- Exact selectable choices, units, and which current value corresponds to which choice.
- Whether settings depend on another control. For an ARB arm, prove whether increasing the index raises or lowers effective stiffness.
- Any session-fixed or otherwise disabled controls and the iRacing build/version.

The review draft cannot authorize changes in the offline builder. The existing `garage_legal_options.json` profile is consumed only when it matches the exact live car, track and session and its current-session verification flags are explicitly established. This is user-supplied attestation, not independent verification by the SDK.

## Current policy

- `control_candidate` means a historically known or plausible control **name**, not legal editability.
- `readout` includes post-run measurements such as temperature and ride height; never ask the user to type a direct adjustment into them.
- `unknown` remains unknown. Do not fill in values based on another car.
- The optional comparison function reports differences between two exports **without** claiming those differences are valid clicks, driver effects or approved tuning steps.
- The catalog returns **zero verified controls** until evidence has actually been collected.

## Next engineering work

After verifying controls, implement coupled constraints and sensitivity models for spring, damping, aerodynamics, roll balance, bump-stop, tire and brake groups. Test these models with offline replay and controlled real sessions before ranking full setups.

## Reference

- iRacing: Commodore's Garage #18 (bump-stop and damper-length context): https://www.iracing.com/commodores-garage-18-implementing-bump-stop/
- iRacing: Commodore's Garage #26 (the garage Export feature creates HTML snapshots): https://www.iracing.com/commodores-garage-26-pre-build-prep-post-season-tests/
- iRacing support: load custom setups: https://support.iracing.com/support/solutions/articles/31000133513-load-custom-setups-onto-your-racecar-
