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
from auto_corner import CornerAnalyzer
from garage_sheet import TABS, suggested_rows, summarize_sheet
from setup_engine import CATEGORIES, recommendation, verified_car, snapshot

VERSION = "0.7.0-beta"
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
app.geometry("1440x860")
app.minsize(1050, 680)
app.configure(bg="#141019")
style = ttk.Style()
style.theme_use("clam")
style.configure("TButton", background="#63349a", foreground="white", padding=9)
style.configure("TNotebook", background="#100d16", borderwidth=0)
style.configure("TNotebook.Tab", background="#30213e", foreground="#f3e8ff", padding=(16, 9))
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
label(setup_tab, "GARAGE / SETUP ENGINEER", 16, "#c084fc").pack(fill="x", pady=(6, 2))
label(
    setup_tab,
    "Live iRacing garage values beside proposed adjustments (where supported).",
    10,
).pack(fill="x")
setup_sheet_status = label(
    setup_tab,
    "Current = iRacing SDK setup values. Suggested = proposed trial value when supported.",
    10, "#c084fc",
)
setup_sheet_status.pack(fill="x", pady=(4, 8))

garage_workspace = tk.Frame(setup_tab, bg="#141019")
garage_workspace.pack(fill="both", expand=True)
garage_tabs = ttk.Notebook(garage_workspace)
garage_tabs.pack(side="left", fill="both", expand=True)
recommendation_panel = tk.Frame(
    garage_workspace, bg="#21172b", width=305, highlightbackground="#813cc4",
    highlightthickness=1,
)
recommendation_panel.pack(side="right", fill="y", padx=(12, 0))
recommendation_panel.pack_propagate(False)
tk.Label(
    recommendation_panel, text="SETUP RECOMMENDATION",
    bg="#482062", fg="white", anchor="w",
    font=("Segoe UI", 11, "bold"), padx=12, pady=12,
).pack(fill="x")
summary_text = tk.Text(
    recommendation_panel, wrap="word", bg="#21172b", fg="#e9e0f4",
    insertbackground="white", font=("Segoe UI", 10), padx=12,
    pady=12, relief="flat", width=30,
)
summary_text.pack(fill="both", expand=True)
summary_text.configure(state="disabled")


# Garage-style sheet with section bars and side-by-side actual/proposed values.
garage_pages = {}
for tab_title in TABS:
    panel = tk.Frame(garage_tabs, bg="#141019")
    garage_tabs.add(panel, text=tab_title.title() if tab_title != "TIRES / AERO" else "Tires / Aero")
    top_bar = tk.Frame(panel, bg="#842b43", height=5)
    top_bar.pack(fill="x", pady=(3, 6))
    top_bar.pack_propagate(False)
    headers = tk.Frame(panel, bg="#141019")
    headers.pack(fill="x", padx=6)
    for heading, fraction in (("SETTING / CORNER", 3), ("CURRENT", 2), ("SUGGESTED", 2)):
        header = tk.Label(
            headers, text=heading, font=("Segoe UI", 9, "bold"),
            fg="#d7cfe0", bg="#141019", anchor="w",
        )
        header.pack(side="left", fill="x", expand=True, padx=(4, 0))
    outer = tk.Frame(panel, bg="#141019")
    outer.pack(fill="both", expand=True, padx=6)
    canvas = tk.Canvas(outer, bg="#141019", highlightthickness=0, bd=0)
    scrollbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
    inner = tk.Frame(canvas, bg="#141019")
    canvas_window = canvas.create_window((0, 0), window=inner, anchor="nw")
    inner.bind("<Configure>", lambda e, c=canvas: c.configure(scrollregion=c.bbox("all")))
    canvas.bind("<Configure>", lambda e, c=canvas, w=canvas_window: c.itemconfigure(w, width=e.width))
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")
    garage_pages[tab_title] = inner
garage_sheet_identity = None


engineer_pane = tk.Frame(garage_tabs, bg="#141019")
garage_tabs.add(engineer_pane, text="Engineer")
setup_text = tk.Text(
    engineer_pane, height=10, wrap="word", bg="#21172b",
    fg="#ede9fe", insertbackground="white", relief="flat",
    font=("Segoe UI", 10), padx=12, pady=10,
)
setup_text.pack(fill="both", expand=True, pady=(7, 3))

advice_pane = tk.Frame(garage_tabs, bg="#141019")
garage_tabs.add(advice_pane, text="Smart Advisor")
label(
    advice_pane,
    "Automatic corner analysis and setup testing plan. No feedback, downloads or internet needed.",
    10,
).pack(fill="x", pady=(7, 4))
advisor_text = tk.Text(
    advice_pane, height=10, wrap="word", bg="#21172b", fg="#ede9fe",
    relief="flat", font=("Segoe UI", 10), padx=12, pady=10,
)
advisor_text.pack(fill="both", expand=True, pady=(6, 6))

record = False
session = ""
latest = {}
last_commit = 0
last_try = 0
count = 0
analyzer = LapAnalyzer()
position_analyzer = PositionComparison()
corner_analyzer = CornerAnalyzer()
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
    "Automatic corner observations are provisional. No automatic garage adjustments.",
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
        corner_analyzer.report(),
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


def refresh_garage_sheet(force=False):
    """Reflect actual garage values from SDK, not guesses or placeholder numbers."""
    global garage_sheet_identity
    setup = latest.get("setup") if latest else None
    findings, _ = corner_analyzer.findings()
    # CarSetup can update separately from telemetry samples. Avoid redrawing
    # dozens of Tk widgets 10x/second.
    try:
        digest = json.dumps(
            [setup, findings], sort_keys=True, default=str, ensure_ascii=False
        )
    except (TypeError, ValueError):
        digest = str(time.time())
    if not force and digest == garage_sheet_identity:
        return
    garage_sheet_identity = digest
    groups = suggested_rows(setup, findings)
    for tab_title, parent in garage_pages.items():
        for child in parent.winfo_children():
            child.destroy()
        items = groups[tab_title]
        if not items:
            text_value = (
                "Waiting for CarSetup values from iRacing.\n"
                "Open the Garage for this car, then check here again.\n"
                "If iRacing doesn't expose this section, no numerical values "
                "can be read safely."
            ) if not isinstance(setup, dict) else (
                "No adjustable values were exposed for this section in the current car."
            )
            tk.Label(
                parent, text=text_value, justify="left", anchor="w",
                wraplength=640, bg="#141019", fg="#bdb1c9",
                font=("Segoe UI", 10), pady=12,
            ).pack(fill="x", padx=10)
            continue
        previous_section = None
        for item in items:
            if item["section"] != previous_section:
                previous_section = item["section"]
                tk.Label(
                    parent, text=previous_section.upper(),
                    bg="#38333d", fg="#ffffff", anchor="w",
                    font=("Segoe UI", 9, "bold"), padx=10, pady=4,
                ).pack(fill="x", pady=(8, 3))
            proposed = item["suggested"] != item["current"]
            line = tk.Frame(parent, bg="#281f2e" if proposed else "#1e1924")
            line.pack(fill="x", pady=1)
            widths = (27, 17, 22)
            values = (item["label"], item["current"], item["suggested"])
            for j, value in enumerate(values):
                tk.Label(
                    line, text=value,
                    font=("Segoe UI", 10, "bold" if j == 2 and proposed else "normal"),
                    bg="#281f2e" if proposed else "#1e1924",
                    fg=("#86efac" if proposed and j == 2 else "#e8dff0"),
                    anchor="w", justify="left", width=widths[j],
                    wraplength=(240 if j == 0 else 200), padx=7, pady=4,
                ).pack(side="left", fill="x", expand=(j == 0))
            if item["reason"]:
                tk.Label(
                    parent, text="  ↳ " + item["reason"],
                    bg="#281f2e", fg="#d6b2ec",
                    anchor="w", justify="left",
                    font=("Segoe UI", 9), padx=8, pady=3,
                ).pack(fill="x")
    total, proposed = summarize_sheet(groups)
    if total == 0:
        setup_sheet_status.configure(
            text="No current setup values exposed by iRacing. Numbers will appear when available."
        )
    else:
        setup_sheet_status.configure(
            text=f"{total} current garage fields read from iRacing | "
                 f"{proposed} provisional changes displayed"
        )


def refresh_setup(*_args):
    name = latest.get("car") if latest else None
    current_track = latest.get("track", "Not connected") if latest else "Not connected"
    findings, _ = corner_analyzer.findings()
    lines = [
        "CAR: " + verified_car(name) + "   |   TRACK: " + str(current_track),
        "",
        "SETUP CHANGES TO TEST",
    ]
    if findings:
        for i, finding in enumerate(findings[:5], 1):
            lines.append(
                f"{i}. {finding['area']} > {finding['setting']}  "
                f"(near {finding['pct']}% lap; {finding['votes']}/{finding['laps']} laps)"
            )
    else:
        lines.append("No supported adjustment yet. Drive repeated clean laps.")
    lines.extend([
        "", "Read CURRENT and SUGGESTED values in the garage tabs.",
        "Save baseline setup, test ONE highlighted change at a time, "
        "run 3-5 comparable laps, and compare sector times.",
        "Not all garage adjustments have a known legal numerical increment.",
    ])
    show_text(setup_text, "\n".join(lines))
    summary = [
        "LATEST ANALYSIS", "",
        f"Car: {verified_car(name)}",
        f"Track: {current_track}", "",
        "KEY CHANGES", "",
    ]
    if findings:
        for finding in findings[:4]:
            summary.append(
                f"• {finding['setting']}\n"
                f"  Near {finding['pct']:.1f}% lap; seen {finding['votes']}/{finding['laps']} laps\n"
            )
    else:
        summary.append("No verified changes yet.\nDrive at least two full clean laps.")
    summary.extend([
        "", "NEXT STEP", "",
        "Check the Current → Suggested values on the left.",
        "", "Test one proposed change at a time and compare clean laps.",
        "", "The app never edits the iRacing garage automatically.",
    ])
    show_text(summary_text, "\n".join(summary))
    refresh_garage_sheet()




def refresh_smart_advisor():
    name = latest.get("car") if latest else None
    message = (
        "AUTOMATIC TELEMETRY ADVISOR — FREE / OFFLINE\n\n"
        "CAR: " + verified_car(name) + "\n"
        "TRACK: " + str(latest.get("track", "Not connected") if latest else "Not connected") + "\n\n"
        + corner_analyzer.report() + "\n\n"
        + corner_analyzer.plan() + "\n\n"
        "SECTOR COMPARISON\n" + position_analyzer.report() + "\n\n"
        "LAP CONSISTENCY\n" + analyzer.summary() + "\n\n"
        "LIMITATION\nA corner can show different symptoms on different laps. "
        "The analyzer reports repeatable observed steering activity, not an "
        "unverified claim of mechanical oversteer or understeer. "
        "Consider multiple changes as a testing queue, not as one setup to apply."
    )
    show_text(advisor_text, message)


ttk.Button(advice_pane, text="Refresh automatic analysis", command=refresh_smart_advisor).pack(
    anchor="w", pady=(0, 6)
)
ttk.Button(engineer_pane, text="Refresh setup plan", command=refresh_setup).pack(
    anchor="w", pady=(3, 5),
)
refresh_setup()
refresh_smart_advisor()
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
            corner_completed = corner_analyzer.sample(name, location, vals)
            completed_lap = analyzer.sample(name, location, vals)
            completed_position_lap = position_analyzer.sample(name, location, vals, read("SplitTimeInfo"))
            if corner_completed:
                refresh_setup()
                refresh_smart_advisor()
            if completed_position_lap:
                refresh_setup()
                refresh_smart_advisor()
            if completed_lap:
                db.execute(
                    "INSERT INTO laps VALUES (?, ?, ?, ?)",
                    (time.time(), name, location, json.dumps(completed_lap)),
                )
                db.commit()
                refresh_setup()
                refresh_smart_advisor()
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
            corner_analyzer.reset()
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
        if latest:
            refresh_garage_sheet()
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
