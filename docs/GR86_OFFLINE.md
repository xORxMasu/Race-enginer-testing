# Toyota GR86: offline development mode

Race Engineer now recognizes the iRacing `toyotagr86` car path. The offline workflow works without iRacing running, using previously saved files or user-provided exports. Nothing is downloaded or submitted automatically.

## Start offline

1. Open **Setup Engineer → Build Setup** and select **Import .htm Setup**. Choose a genuine GR86 Garage Export `.htm`.
2. View the garage fields and engineering preview. The values shown come from the import; no car limits or selectable increments are invented.
3. Optional: choose **Compare .htm Setups**, then a second GR86 export. The **Results** view displays before/after values and distinguishes observed readouts from control candidates. Exports from different tracks are flagged; neither difference proves a handling gain.
4. Optional: choose **Replay .ibt Laps** and select a finished telemetry recording of the **same GR86 and track**. A real `.ibt` is required for real driving observations. Offline replay checks car and track and analyzes actual recorded channels; it cannot prove the exact setup file in use. Three valid clean laps are needed before promotion of repeated handling observations.
5. Select **Export Garage Audit** to save a JSON checklist of all fields, potential controls, readouts and fixed controls. Review it against the live iRacing garage before using it for experiments.
6. **Admin / Data → Scan iRacing Folders** can inventory saved `.ibt`, `.sto` and `.htm`. **Collect Latest Supported Data** attempts matching local offline import. No `.sto` decoding or garage modification occurs.

## GR86: fixed brake bias

The Toyota GR86 brake bias is **50% and non-adjustable**. Imported brake-bias values remain visible verbatim for audit. Brake-bias fields are classified as `fixed_control`, have `editable: false`, have no legal selectable values, cannot be selected for live calibration, and are filtered from generic investigation highlights and numeric trial profiles—even if an untrusted profile claims the values were verified.

Braking stability remains an observable *behavior* that may warrant a check of driver inputs, tires, downshifts and other actual, available controls. The program must **never** suggest changing the GR86's brake bias.

## Provenance and limits

- Official GR86 user manual (historical, not proof of current range): https://s100.iracing.com/wp-content/uploads/2024/09/Toyota_GR86_Manual_V2.pdf
- Official iRacing car-path list (`toyotagr86`): https://iracing.freshdesk.com/support/solutions/articles/31000172625-filepath-for-active-iracing-cars
- iRacing 2026 Season 1 notes (GR86 physics/systems changes): https://support.iracing.com/support/solutions/articles/31000177717-2026-season-1-initial-release-notes-2025-12-08-03-
- Real `.htm` exports provide *observed garage values*, not an editable-controls schema. Historical instructions and public setups are not authority for current legal steps.
- Real `.ibt` contains recorded driving data subject to channel availability. No telemetry or matched before/after outcome has been provided for the GR86 by this feature.
- The application cannot use historical Holden suspension tech bands or Holden-specific protocols to validate GR86 setup legality.
- No guessed stiffness-direction mapping, no guaranteed setup improvement, no generated native `.sto`, and no automatic garage writes.
- Offline report and import logic can be regression-tested with **explicitly synthetic fixtures**; these must never be described as genuine GR86 telemetry.
