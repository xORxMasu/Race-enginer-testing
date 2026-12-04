# Race Engineer

Experimental Windows iRacing telemetry and setup-analysis tool for the legacy **2014 Holden VF Commodore** and **2014 Ford FG Falcon**.

## Getting started

1. Install the latest beta release from [Releases](https://github.com/xORxMasu/Race-enginer-testing/releases).
2. Open **Setup Engineer → Build Setup**.
3. Click **Import .htm Setup** and select an iRacing Garage Export to load a setup baseline offline.
4. Click **Export Garage Audit** to save a structured JSON list of the observed setup fields, likely control families, readouts and unverified legal-options checklist.
5. Review the results before making garage adjustments. The exported audit **does not** prove any control is editable or establish legal ranges or step sizes.

## Current scope

- Live iRacing telemetry and repeatable corner-event observations.
- Garage import and baseline-preserving offline setup planning.
- Offline spring-rate, static chassis-balance and sourced ride-frequency calculations; goal-driven what-if previews remain experimental.
- Source-grounded control catalog for Holden/Ford, with explicit distinction between observed readings and possible adjustments.
- Controlled comparison of real clean laps after manually making a garage change.

**Not yet implemented:** independently verified full legal control profiles, calibrated setup optimization, automatic application to iRacing, or native `.sto` generation. No guaranteed lap-time gain.

Technical documentation: [Holden garage audit](docs/HOLDEN_GARAGE_CATALOG.md) and [offline engineering model](docs/OFFLINE_ENGINEERING.md).
