# Admin / Data — local iRacing collection

Open the new **Admin / Data** page in Race Engineer.

**Scan iRacing Folders** inventories the usual `Documents/iRacing` directories (including OneDrive-redirected Documents) and the application's own data folder. It reads filenames and sizes of completed `.ibt` recordings, saved `.sto` setups and garage `.htm` exports. It also counts previously stored Race Engineer laps and SDK field names.

**Collect Latest Holden Data** is user-initiated and can import the latest matching **Holden VF / Road Atlanta** garage HTML and replay the newest finished matching recording. It skips recordings that appear to be actively written, and enforces the same offline evidence checks as **Replay .ibt Laps**.

**Choose Data Folder** points it at another iRacing folder if Documents is redirected or the HTML export was saved elsewhere.

**Export Redacted Report** writes an anonymized JSON summary with counts, sizes and which capabilities are still missing. File paths, local filenames, driver identifiers, raw recordings and setup binaries are not exported.

## Important limitations

- The public SDK provides current `CarSetup` readings, not an authoritative list of editable control values, legal click increments or ARB stiffness directions.
- Scanning `.sto` only inventories native setup files; it does not decode, modify or create them.
- Two or three repeated steering corrections do not prove which spring or ARB should change. Continue to use controlled before/after laps and verified garage selections.
- This panel sends nothing over the internet. **No paid AI key, plugin or subscription is required.**

## Sources

- [iRacing: Load custom setups](https://support.iracing.com/support/solutions/articles/31000133513-load-custom-setups-onto-your-racecar-)
- [iRacing: Alt+L toggles telemetry recording](https://support.iracing.com/support/solutions/articles/31000133517-customizing-sim-hot-key-combinations)
- [pyirsdk: telemetry, session data and broadcasts](https://github.com/kutu/pyirsdk)
