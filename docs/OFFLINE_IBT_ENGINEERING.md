# Legacy Holden VF / Ford FG — free offline telemetry engineering

## Where the data comes from

- **Real baseline:** Import the car's genuine iRacing garage Export `.htm`, which contains actual displayed `CarSetup` values, static ride heights, tire readouts, damping click positions, corner weights and so on. This file is a snapshot, **not** a list of all legal selectable values.
- **Real recorded laps:** Use **Replay .ibt Laps** while disconnected from iRacing. The `.ibt` is decoded locally with the existing `IBTRecording` reader and streamed into the **same `detect_corners` and `DynamicsAnalyzer` algorithms** used by the live application.
- **No cloud, no subscription:** The app uses Python, Tkinter, `pyirsdk`, and local math/rules. No paid LLM, API key, remote calls or proprietary model weights are needed. The Windows installer is already generated with the repo's Actions workflow.
- **Optional user-verified controls:** A previous `garage_legal_options.json` can supply actual observed selections **for offline what-if exploration only**. Recorded selections must be reverified in the current iRacing garage; screenshots and exports alone never establish valid click ranges or current build legality.

## Usage without new laps

1. Open **Setup Engineer → Build Setup → Import .htm Setup** and choose a real 2014 Holden/Ford garage Export.
2. Press **Replay .ibt Laps** and select a recording from the exact same *car and track*. The decoder rejects different cars/tracks and invalid/corrupt recordings.
3. The Recommendations panel displays the real lap IDs, approximate times derived from the timestamps, current setup field, a **directional engineering review** and its evidence status.
4. The Garage Setup table highlights the actual field and displays `Inspect only — no verified target` rather than inventing settings.
5. The Results panel shows the recorded corner signals, lap time comparison and why the software is or isn't allowing further diagnosis.
6. **Export Garage Audit** produces local JSON containing the existing field catalog, baseline physics calculations and the recorded evidence (if imported). It never writes `.sto`.

### What is computed

- Count and identify full, near-complete track laps; reject pit/off-track/incident-changing runs.
- Replay driver steering, brake/throttle, lateral acceleration and car speed through production corner event detection. A repeated steering correction is **not proof** of a setup fault.
- Group recurring corner observations by recorded lap distance. The **three-clean-lap gate** is unchanged; with two laps, findings are preliminary and not mechanically actionable.
- Calculate shock velocity p95 and other **measured** chassis statistics where IBT variables exist. Large shock-speed variance alone is not evidence for damper click changes.
- Interpolate approximate split times across ten equal-distance slices of real lap distance; these are not named turns or precise official iRacing sectors. Differences are observational, not setup causality.
- Extract actual garage control candidates by family and connect them to the source of the engineering relationship and dependent setup settings.
- Retain the baseline as-is and prohibit guessed click changes, `.sto` file writing or misleading lap-time predictions.

## Specific older V8 Supercar setup constraints

iRacing's **2016 Season 3 release notes** specifically describe the 2014 Holden VF and Ford FG V8 Supercars, including expanded rear damping and a coupling among **spring perch offset, damper length and bump rubber engagement**. The notes caution that spring-perch choices producing less than about 40–50 mm of static shock deflection were not recommended *at that time*. It is historical context, **not** an enforced modern legality threshold. We calculate displayed deflection units for reference and refuse to treat shock-deflection travel as free bump travel.

The official Commodore's Garage bump-stop guide explains how damper length, perch and bump rubber gap interact and why changing them separately can be misleading. These physical dependencies are encoded in the offline rulebook, but an exact legal combination still requires the active garage.

## Why no automatic native `.sto` changes?

The iRacing SDK documents **readable live telemetry**, session `CarSetup` data and broadcast categories for camera/replay/chat/pit/telemetry control. It does **not** provide a documented garage suspension-setting write API. Third-party writing to the proprietary native `.sto` format is not an official supported route. We cannot generate a trustworthy complete `.sto` by inventing bytes, nor pretend a free hosted ChatGPT API exists. Offline deterministic engineering rules provide meaningful analysis with **zero fee** but are not an iRacing physics engine.

## What is not proven by a replay

Even if the IBT and HTML files match car and track, the IBT cannot prove the precise setup file used. Thus a lap-to-lap delta cannot prove the hardware change helped. Driver technique, weather, tires, fuel and track state may differ.

We need additional independent inputs to deliver a truly track-calibrated, optimal numeric setup: the legacy car's selectable control list for the current build (ideally known real setup exports), motion ratios, aero / tire maps, suspension geometry and controlled paired before/after laps. For now this is a **working free offline engineering/diagnostics tool with explicit confidence**, not a validated 80%-accurate optimized setup generator.

## Reproduce with saved files

```
python -m unittest discover -v
python -c "from recorded_setup_engine import analyze_ibt_file, recommendation_report; from iracing_setup_export import parse_export; from pathlib import Path; d=parse_export(Path('baseline.htm').read_bytes()); print(recommendation_report(analyze_ibt_file('recording.ibt', setup_document=d)))"
```

The user's original IBTs and HTML are **not** included in the GitHub repository or unit tests. The synthetic generator `test_recorded_setup_engine.py` verifies three clean laps, rejected pit laps, mismatch prevention and no fake numeric recommendation.

## Sources

- iRacing 2016 legacy-V8 release notes: https://www.iracing.com/2016-season-3-release-notes/
- iRacing Commodore's Garage #18: https://www.iracing.com/commodores-garage-18-implementing-bump-stop/
- iRacing official Setup Guide: https://support.iracing.com/support/solutions/articles/31000168572
- MIT-licensed Python iRacing SDK: https://github.com/kutu/pyirsdk
- iRacing SDK variable reference (community-maintained): https://sajax.github.io/irsdkdocs/telemetry/
