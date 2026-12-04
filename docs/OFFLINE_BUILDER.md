# Offline V8 setup builder — experimental developer guide

This is a constrained setup **candidate generator**, not a simulated iRacing vehicle, automatic garage editor or proven fast setup optimizer. No driving session is required to construct the baseline.

## Current workflow

1. Start iRacing and select the legacy 2014 Holden VF Commodore (or Ford FG Falcon).
2. The existing **Build Setup** screen reads the current iRacing `CarSetup` as a **complete unchanged baseline**. It must never invent missing numbers.
3. To run the builder against a previously saved iRacing garage Export file instead, run:
   ```powershell
   python offline_setup_builder.py "baseline.htm" --goal balanced --session race --output "candidate.json"
   ```
4. The JSON report preserves every original garage field. In normal usage, it will contain **no numerical changes** until legal/current-session controls and a supported handling concern are verified.
5. Any candidate is ONE small legal manual trial (not a complete automatically generated iRacing `.sto`). A real race stint is needed to verify whether it helped.

## Current garage option evidence

The iRacing SDK and HTML export show values but don't advertise all legal clickable options. Never infer choices from one displayed number.

In the installed app, the optional file `%LOCALAPPDATA%\RaceEngineer\garage_legal_options.json` may supply explicitly **user-verified current garage** evidence. The car, track and iRacing session number must match exactly; the user must be in the garage. For security and correctness, do not download or accept unsigned crowd-sourced "verified" profiles as truth.

**SYNTHETIC EXAMPLE ONLY — DO NOT COPY THESE NUMBERS INTO YOUR CAR OR TREAT THEM AS VERIFIED:**
```json
{
  "car_id": "holden_vf_2014",
  "track": "roadatlanta full",
  "session_num": 7,
  "session_open": true,
  "verified_current_session": true,
  "options": [
    {
      "path": ["Chassis", "Front", "BrakePressureBias"],
      "origin": "user_verified_current_open_garage",
      "values": ["53.5%", "53.9%", "54.3%"]
    }
  ]
}
```
The actual selected values must be captured from iRacing by the user. The `session_num` is the live SDK SessionNum, not an arbitrarily selected ID. The app does not claim any arbitrary file can establish legal choices without the underlying user verification.

The command-line builder can also load this profile with `--legal-profile`. In the command-line case the profile is bound to the export's exact car and track; its lack of a live-session check means it must be treated as a review-only offline report.

## What is implemented

- Deep copy of current garage baseline.
- Per-car and per-track support and local evidence scoping.
- Only legal explicitly verified choices; adjacent numeric step; unit preservation.
- Reject readout-only fields, unsupported cars, non-open setups and unknown adjustment direction.
- Prioritize one supported handling observation at a time.
- Deterministic JSON output and synthetic regression tests.
- Existing desktop Build Setup view shows its actual baseline/verification readiness.

## What is still missing

- Current selectable garage values for all controls of each supported car.
- Independently verified steering, brake and suspension influence model for the 2014 V8.
- Track setup scoring calibrated to data from comparable real runs.
- Generation of native `.sto` files; do not write or modify undocumented binary formats.
- UI to capture legal choices automatically; SDK doesn't offer a verified legal-options schema.
- End-to-end live optimization validation.

Do not market this as a finished setup generator or guarantee a lap-time gain.
