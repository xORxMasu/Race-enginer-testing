# Race Engineer — Developer notes

## Phase 1 beta
- Black/purple Tkinter user interface.
- iRacing SDK connection and car/track identification, once tested.
- Local recording to %LOCALAPPDATA%/RaceEngineer.
- Not yet implemented: setup recommendations, team sync, unattended auto-updates, installer, signed binaries.
- Update check opens the official GitHub Releases page for manual download; this is intentionally safer than silently executing downloaded software.
- No telemetry is uploaded.
- Diagnostics may contain sensitive player/session/setup information: review before sharing.

## Build and release
The GitHub Actions workflow builds a portable Windows EXE on every push to main. Download it from Actions > latest successful Windows Beta Build > Artifacts. GitHub may require sign-in for workflow artifacts.

To publish an easily shareable download: create a version tag such as v0.1.0-beta.1 and push it. The workflow publishes a prerelease in GitHub Releases after a successful build. Never publish without reviewing test results.

## Known limits
The legacy V8 Supercars have not been tested with the software. Tire and garage values depend on available telemetry. The prototype captures ~10 Hz, not the maximum SDK sample rate. A friend should test on Windows 10/11 with iRacing running. Windows SmartScreen can warn on an unsigned beta executable.
