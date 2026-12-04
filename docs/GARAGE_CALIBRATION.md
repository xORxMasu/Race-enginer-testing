# Live iRacing Garage Calibration Wizard (v0.9.9-beta)

Designed for the **2014 Holden VF at Road Atlanta Full** and 2014 Ford FG. No paid AI or API key, no telemetry upload, no remote setup modification.

## Why this is necessary

The iRacing SDK exposes current CarSetup settings but does not expose a documented full legal option list or a general garage-write API. A setup .htm is a snapshot, not a list of valid selectable increments. The user must make actual permitted garage clicks, while Race Engineer independently observes the displayed CarSetup values.

## Getting an actual numerical Current to Test proposal

1. Start iRacing, connect Race Engineer, open the 2014 Holden VF garage at Road Atlanta.
2. In Race Engineer open Setup Engineer → Build Setup → **Calibrate Live Garage**.
3. Choose a control from the dropdown; the program shows the current garage reading and exact SDK value. **Garage pressure display** defaults to **Auto (iRacing)**: it reads the iRacing `DisplayUnits` channel when available (English = PSI, Metric = kPa), otherwise it follows Race Engineer's Settings. You may override the wizard display to **PSI** or **kPa** without changing the saved source readings. Only recognized candidate controls are selectable; readouts are excluded.
4. Press **A. Capture Start**. Make EXACTLY ONE garage click for that control and attest the one-click fact. Wait for the SDK to update, then press **B. Capture Changed Value**. **Do not switch iRacing's own unit system between A, B, and C.** The wizard can display PSI or kPa but must compare the exact source readings to certify an observed one-step change.
5. Restore the original garage value manually. Press **C. Verify Restored**. The program blocks saving until it reads the original value back. Confirm restoration.
6. If you know the mechanical direction, choose its meaning (for example, higher ARB index makes the bar stiffer, or higher brake bias means more front braking). Leave it unknown otherwise. Press **D. Save Calibrated Control**.
7. Repeat with any other control(s) relevant to the symptom. A symmetric front-camber experiment requires both left and right front settings verified. Every control is saved with only the two values actually seen.
8. Choose a **driver-confirmed, specific handling symptom** and use **Generate Verified-Choice Trial Preview**. When a supported hypothesis and all required controls exist, the application displays the exact current and tested value in Garage Setup and Recommendations.
9. Save a baseline before applying the single controlled trial manually in iRacing. Verify dependencies (corner weight, ride height, bump stops) and compare new laps.

**No laps are required to learn the observed legal step.** Additional driving and corroborating tire/suspension data are required to determine whether the test improves actual handling.

## Validity and limitations

The saved local JSON (in the app's LocalAppData RaceEngineer folder) records:
- Full CarSetup path, real previous and next **SDK** values and their original units, iRacing car, track, SessionNum, UTC capture time. Converted PSI/kPa labels are presentation only and never become invented legal garage selections.
- User attestation that one legal adjacent click was made, and verification that the original number reappeared.
- Optional explicitly user-confirmed physical direction. An unknown direction cannot be used by the numerical direction engine.
- Session-specific runtime ID. Every application restart invalidates automatic current-session reuse, even if the same SessionNum recurs.

If **B** reports no changed SDK value, keep the same selected control, wait for iRacing's CarSetup to update, and try B again. If it reports a change of source units during the capture, cancel/restart the capture with iRacing units held fixed; changing only the wizard's pressure display is safe. If it reports other garage controls changed, restore those controls or choose a truly independent control.

The capture does NOT prove the number of physical clicks independently, the full iRacing legal range, wheel-rate response, optimal lap time, or a cause of understeer/oversteer. A symptom can have several mechanical or driving causes. The wizard never controls iRacing, writes .sto files, or changes a setup itself. The provided numerical target is a **conditional, driver-corroborated test**.

## Reproducible tests

Run: python -m unittest test_garage_calibration -v

All fixture choices are SYNTHETIC and never installed as real Holden garage ranges. The Windows CI tests the actual GUI opening and the full project regression.

## Background

- https://github.com/kutu/pyirsdk
- https://support.iracing.com/support/solutions/articles/31000133513-load-custom-setups-onto-your-racecar-
- https://www.iracing.com/commodores-garage-18-implementing-bump-stop/
