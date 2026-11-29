"""Race Engineer beta: local iRacing telemetry prototype."""
import json
import math
import os
import sqlite3
import time
import tkinter as tk
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk

import irsdk
from lap_analysis import LapAnalyzer
from lap_time import format_lap_time
from position_comparison import PositionComparison

VERSION = "0.4.1-beta.1"
RELEASES_URL = "https://github.com/xORxMasu/Race-enginer-testing/releases"
RELEASES_API_URL = "https://api.github.com/repos/xORxMasu/Race-enginer-testing/releases?per_page=10"
ROOT = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "RaceEngineer"
ROOT.mkdir(parents=True, exist_ok=True)
db = sqlite3.connect(ROOT / "telemetry.sqlite3")
db.execute("CREATE TABLE IF NOT EXISTS samples (session TEXT, captured REAL, payload TEXT)")
db.execute("CREATE TABLE IF NOT EXISTS laps (captured REAL, car TEXT, track TEXT, payload TEXT)")
db.commit()
ir = irsdk.IRSDK()

app = tk.Tk()
app.title("Race Engineer | " + VERSION)
app.geometry("920x620")
app.configure(bg="#141019")
style = ttk.Style()
style.theme_use("clam")
style.configure("TButton", background="#63349a", foreground="white", padding=9)
style.map("TButton", background=[("active", "#8951c4")])


def label(parent, text, size=12, color="#eee7f7"):
    return tk.Label(parent, text=text, font=("Segoe UI", size), bg="#141019", fg=color, anchor="w")


label(app, "RACE ENGINEER", 25, "#c084fc").pack(fill="x", padx=24, pady=(20, 4))
status = label(app, "Waiting for iRacing...")
status.pack(fill="x", padx=24)
car = label(app, "Car: —", 16)
car.pack(fill="x", padx=24, pady=(18, 0))
track = label(app, "Track: —", 14)
track.pack(fill="x", padx=24)
metrics = label(app, "", 18)
metrics.pack(fill="x", padx=24, pady=18)
controls = label(app, "", 13)
controls.pack(fill="x", padx=24)
info = label(app, "Local recording only • Team sync not enabled", 11, "#c084fc")
info.pack(fill="x", padx=24, pady=12)
bar = tk.Frame(app, bg="#141019")
bar.pack(fill="x", padx=24)

# Everything below is shown in-app. Exporting a diagnostics file is optional.
style.configure("TNotebook", background="#141019", borderwidth=0)
style.configure("TNotebook.Tab", background="#30213e", foreground="#f3e8ff", padding=(22, 10))
style.map("TNotebook.Tab", background=[("selected", "#7e3fb4")])
notebook = ttk.Notebook(app)
notebook.pack(fill="both", expand=True, padx=24, pady=(14, 18))
diagnostics_tab = tk.Frame(notebook, bg="#141019")
setup_tab = tk.Frame(notebook, bg="#141019")
notebook.add(diagnostics_tab, text="Diagnostics")
notebook.add(setup_tab, text="Setup Changes")
comparison_tab = tk.Frame(notebook, bg="#141019")
notebook.add(comparison_tab, text="Lap Comparison")
label(comparison_tab, "WHERE AM I LOSING TIME?", 17, "#c084fc").pack(fill="x", pady=(7, 5))
label(comparison_tab, "Uses iRacing track sectors when available; timing is checked before reporting.", 10).pack(fill="x")
comparison_text = tk.Text(comparison_tab, height=15, wrap="word", bg="#21172b", fg="#ede9fe",
                          insertbackground="white", relief="flat", font=("Consolas", 11), padx=12, pady=10)
comparison_text.pack(fill="both", expand=True)
comparison_text.configure(state="disabled")

label(diagnostics_tab, "LIVE DIAGNOSTICS", 17, "#c084fc").pack(fill="x", pady=(7, 5))
diagnostic_text = tk.Text(
    diagnostics_tab, height=12, wrap="word", bg="#21172b",
    fg="#ede9fe", insertbackground="white", relief="flat",
    font=("Consolas", 10), padx=12, pady=10
)
diagnostic_text.pack(fill="both", expand=True)
diagnostic_text.configure(state="disabled")
label(setup_tab, "SETUP ADJUSTMENT ASSISTANT", 17, "#c084fc").pack(fill="x", pady=(7, 5))
label(
    setup_tab,
    "Select what you feel in the car. These are provisional ideas, not automatic telemetry diagnoses.",
    10,
).pack(fill="x", pady=(0, 7))
symptom = tk.StringVar(value="Understeer on corner entry")
symptom_menu = ttk.Combobox(
    setup_tab, state="readonly", textvariable=symptom,
    values=[
        "Understeer on corner entry",
        "Oversteer on corner entry",
        "Understeer mid-corner",
        "Oversteer mid-corner",
        "Oversteer on corner exit",
        "Poor straight-line speed",
        "Unstable under braking",
    ]
)
symptom_menu.pack(fill="x", pady=(0, 10))
setup_text = tk.Text(
    setup_tab, height=10, wrap="word", bg="#21172b",
    fg="#ede9fe", insertbackground="white", relief="flat",
    font=("Segoe UI", 11), padx=12, pady=10
)
setup_text.pack(fill="both", expand=True)
setup_text.configure(state="disabled")

record = False
session = ""
latest = {}
last_commit = 0
last_try = 0
count = 0
analyzer = LapAnalyzer()
position_analyzer = PositionComparison()
keys = [
    "SessionTime", "SessionNum", "Lap", "LapDistPct", "LapLastLapTime",
    "LapBestLapTime", "Speed", "RPM", "Gear", "Throttle", "Brake",
    "SteeringWheelAngle", "YawRate", "LatAccel", "LongAccel",
    "FuelLevel", "LFtempCL", "LFtempCM", "LFtempCR",
    "RFtempCL", "RFtempCM", "RFtempCR", "LRtempCL",
    "LRtempCM", "LRtempCR", "RRtempCL", "RRtempCM",
    "RRtempCR", "LFshockDefl", "RFshockDefl",
    "LRshockDefl", "RRshockDefl", "IsOnTrack", "OnPitRoad",
]


def read(key):
    try:
        return ir[key]
    except (KeyError, TypeError, ValueError):
        return None


def fmt(value, scale=1):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return "—"
    return f"{value * scale:.1f}"


def toggle():
    global record, session, count
    record = not record
    if record:
        session = str(time.time_ns())
        count = 0
    else:
        db.commit()
    rec.configure(text="Stop recording" if record else "Start recording")


rec = ttk.Button(bar, text="Start recording", command=toggle)
rec.pack(side="left", padx=(0, 10))


def export():
    if not latest:
        messagebox.showinfo("Race Engineer", "Connect to iRacing first.")
        return
    destination = ROOT / "diagnostics.json"
    destination.write_text(json.dumps(latest, indent=2, default=str), encoding="utf-8")
    messagebox.showinfo("Diagnostics saved", f"{destination}\nReview before sharing.")


ttk.Button(bar, text="Export diagnostics", command=export).pack(side="left", padx=5)
ttk.Button(bar, text="Open data folder", command=lambda: os.startfile(ROOT)).pack(side="left", padx=5)


def check_updates():
    """Include prereleases, unlike GitHub's /releases/latest API (404 without stable releases)."""
    try:
        request = urllib.request.Request(
            RELEASES_API_URL,
            headers={"User-Agent": "RaceEngineer/" + VERSION,
                     "Accept": "application/vnd.github+json"},
        )
        with urllib.request.urlopen(request, timeout=8) as response:
            releases = json.load(response)
        releases = [r for r in releases if not r.get("draft") and r.get("tag_name")]
        if not releases:
            messagebox.showinfo(
                "Race Engineer updates",
                "No downloadable public release is published yet. "
                "The beta build is still available in the GitHub Actions page."
            )
            return
        release = releases[0]
        newest = release["tag_name"].removeprefix("v")
        if newest == VERSION:
            messagebox.showinfo("Race Engineer updates", "You're on the current published beta (" + VERSION + ").")
            return
        # Compare numeric versions; avoid offering old releases when using a newer dev build.
        import re
        def version_parts(v):
            return tuple(int(n) for n in re.findall(r"\\d+", v))
        if version_parts(newest) <= version_parts(VERSION):
            messagebox.showinfo("Race Engineer updates", "No newer published beta is available.")
            return
        if messagebox.askyesno(
            "Race Engineer update",
            f"Version {newest} is available. Open the verified GitHub Release to download it?\n\n"
            "Close Race Engineer before replacing its executable."
        ):
            webbrowser.open(release.get("html_url") or RELEASES_URL)
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        messagebox.showwarning(
            "Race Engineer updates",
            "Could not contact GitHub for updates. Check your internet connection.\n" + str(exc)
        )


ttk.Button(bar, text="Check updates", command=check_updates).pack(side="left", padx=5)
label(
    app,
    "Setup engineer pending telemetry validation. No garage adjustments in this beta.",
    11,
).pack(fill="x", padx=24, pady=20)


def show_text(widget, message):
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", message)
    widget.configure(state="disabled")


def refresh_diagnostics():
    if not latest:
        show_text(diagnostic_text, "Waiting for live iRacing telemetry.\n\n"
                  "Open a test session to view car, track, sensors and available setup information.\n"
                  "No file export is required.")
        return
    v = latest.get("telemetry") or {}
    lines = [
        "Vehicle: " + str(latest.get("car") or "Unknown"),
        "Track: " + str(latest.get("track") or "Unknown"),
        "Car identifier: " + str(latest.get("car_path") or "Unknown"),
        "",
        "Speed: " + fmt(v.get("Speed"), 3.6) + " km/h",
        "RPM: " + fmt(v.get("RPM")),
        "Gear: " + str(v.get("Gear")),
        "Throttle: " + fmt(v.get("Throttle"), 100) + "%",
        "Brake: " + fmt(v.get("Brake"), 100) + "%",
        "Steering angle: " + fmt(v.get("SteeringWheelAngle")) + " rad",
        "Yaw rate: " + fmt(v.get("YawRate")) + " rad/s",
        "Lateral acceleration: " + fmt(v.get("LatAccel")) + " m/s2",
        "Fuel: " + fmt(v.get("FuelLevel")) + " L",
        "Lap: " + str(v.get("Lap")),
        "Last lap (SDK): " + format_lap_time(v.get("LapLastLapTime")),
        "Best lap (SDK): " + format_lap_time(v.get("LapBestLapTime")),
        "Recorded samples this stint: " + str(count),
        "",
        "AUTOMATIC LAP ANALYSIS",
        analyzer.summary(),
        "",
        "Available telemetry fields: " + str(len(latest.get("available_variables") or [])),
        "Garage setup: " + ("Reported by SDK" if latest.get("setup") is not None else
                             "Not exposed in this session"),
        "",
        "Tire and setup values can be unavailable depending on car/session.",
        "The current beta does not automatically diagnose understeer or oversteer.",
    ]
    for corner in ("LF", "RF", "LR", "RR"):
        temps = [v.get(corner + "tempC" + pos) for pos in ("L", "M", "R")]
        if any(isinstance(t, (int, float)) for t in temps):
            lines.append(corner + " tire temperature L/M/R: " +
                         " / ".join(fmt(t) for t in temps) + " C")
    show_text(diagnostic_text, "\n".join(lines))
    show_text(comparison_text, position_analyzer.report())


def refresh_setup(*_args):
    name = latest.get("car", "Not connected") if latest else "Not connected"
    chosen = symptom.get()
    suggestions = {
        "Understeer on corner entry": (
            "Check brake release and corner-entry speed first. If the car remains tight "
            "under consistent trail braking, try a small rearward brake-bias adjustment "
            "only if braking remains stable."
        ),
        "Oversteer on corner entry": (
            "Check abrupt brake release and downshifts first. If the rear remains "
            "unstable under braking, try a small forward brake-bias adjustment."
        ),
        "Understeer mid-corner": (
            "If the car pushes at a steady throttle, try one softer front anti-roll bar "
            "setting, if available. Recheck turn-in and exit traction."
        ),
        "Oversteer mid-corner": (
            "If the rear slides at steady throttle, try one softer rear anti-roll bar "
            "setting, if available. Confirm the issue isn't excessive entry speed."
        ),
        "Oversteer on corner exit": (
            "Check throttle application first. If rear traction is still limited, "
            "try one softer rear anti-roll bar setting, if available. Differential "
            "adjustments require testing with this car's specific garage options."
        ),
        "Poor straight-line speed": (
            "Compare gearing, draft, fuel load and exit speed before setup changes. "
            "If the garage exposes aero settings, test one small drag reduction "
            "only after checking high-speed stability."
        ),
        "Unstable under braking": (
            "Check lockups, brake pressure and downshifts first. Try a small forward "
            "brake-bias adjustment if rear instability persists."
        ),
    }
    displayed = (
        "CURRENT CAR: " + name + "\n\n"
        "FEEDBACK: " + chosen + "\n\n"
        "STARTING RECOMMENDATION\n" + suggestions.get(chosen, "") + "\n\n"
        "Make one change at a time and compare several clean laps.\n"
        "This is driver-feedback guidance, NOT an automated car-specific diagnosis. "
        "Check which settings actually exist for the VF Commodore or FG Falcon."
    )
    displayed += "\n\nAUTOMATIC TELEMETRY OBSERVATIONS\n" + analyzer.notes()
    displayed += "\n\nTRACK-POSITION COMPARISON\n" + position_analyzer.report()
    show_text(setup_text, displayed)


ttk.Button(setup_tab, text="Show suggested change", command=refresh_setup).pack(
    anchor="w", pady=(8, 0)
)
symptom_menu.bind("<<ComboboxSelected>>", refresh_setup)
refresh_setup()
refresh_diagnostics()


def tick():
    global latest, last_commit, last_try, count
    now = time.monotonic()
    try:
        if not ir.is_initialized or not ir.is_connected:
            if now - last_try > 2:
                last_try = now
                ir.shutdown()
                ir.startup()
        if ir.is_initialized and ir.is_connected:
            ir.freeze_var_buffer_latest()
            try:
                driver_info = read("DriverInfo") or {}
                weekend_info = read("WeekendInfo") or {}
                index = driver_info.get("DriverCarIdx")
                driver = next(
                    (x for x in driver_info.get("Drivers", []) if x.get("CarIdx") == index),
                    {},
                )
                name = driver.get("CarScreenName") or driver.get("CarPath") or "Unknown"
                location = weekend_info.get("TrackDisplayName") or weekend_info.get("TrackName") or "Unknown"
                vals = {key: read(key) for key in keys}
                latest = {
                    "car": name,
                    "track": location,
                    "car_path": driver.get("CarPath"),
                    "telemetry": vals,
                    "setup": read("CarSetup"),
                    "available_variables": list(getattr(ir, "var_headers_names", []) or []),
                }
            finally:
                ir.unfreeze_var_buffer_latest()
            status.configure(text="Connected to iRacing", fg="#86efac")
            car.configure(text="Car: " + name)
            track.configure(text="Track: " + location)
            metrics.configure(text=f"{fmt(vals['Speed'], 3.6)} km/h    |    Gear {vals['Gear']}    |    {fmt(vals['RPM'])} RPM")
            controls.configure(
                text=f"Throttle {fmt(vals['Throttle'], 100)}%    Brake {fmt(vals['Brake'], 100)}%"
                f"    Fuel {fmt(vals['FuelLevel'])} L    Lap {vals['Lap']}"
            )
            completed_lap = analyzer.sample(name, location, vals)
            completed_position_lap = position_analyzer.sample(name, location, vals, read("SplitTimeInfo"))
            if completed_position_lap:
                refresh_setup()
            if completed_lap:
                db.execute(
                    "INSERT INTO laps VALUES (?, ?, ?, ?)",
                    (time.time(), name, location, json.dumps(completed_lap)),
                )
                db.commit()
                refresh_setup()
            if record and vals["IsOnTrack"]:
                db.execute(
                    "INSERT INTO samples VALUES (?, ?, ?)",
                    (session, time.time(), json.dumps({"car": name, "track": location, "telemetry": vals}, default=str)),
                )
                count += 1
            if now - last_commit > 2:
                db.commit()
                last_commit = now
        else:
            analyzer.reset()
            position_analyzer.reset()
            status.configure(text="Waiting for iRacing...", fg="#c084fc")
            car.configure(text="Car: —")
            track.configure(text="Track: —")
            metrics.configure(text="")
            controls.configure(text="")
        info.configure(text=f'Local recording: {"ON" if record else "OFF"} | {count} samples • Team sync disabled')
    except Exception as exc:
        status.configure(text="Connection error: " + str(exc), fg="#fca5a5")
    if not hasattr(tick, "_last_ui") or now - tick._last_ui > 0.5:
        refresh_diagnostics()
        tick._last_ui = now
    app.after(100, tick)


def close():
    db.commit()
    db.close()
    ir.shutdown()
    app.destroy()


app.protocol("WM_DELETE_WINDOW", close)
tick()
app.mainloop()
