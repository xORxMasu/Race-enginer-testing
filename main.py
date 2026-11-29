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
import threading
from pathlib import Path
from tkinter import messagebox, ttk

import irsdk
from lap_analysis import LapAnalyzer
from lap_time import format_lap_time
from position_comparison import PositionComparison
from setup_engine import CATEGORIES, recommendation, verified_car, snapshot
from cloud_ai import cloud_ai_explanation

VERSION = "0.5.1-beta.1"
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
label(setup_tab, "GARAGE / SETUP ENGINEER", 16, "#c084fc").pack(fill="x", pady=(6, 2))
label(
    setup_tab,
    "iRacing-style sections. Values and available controls must be verified in the car garage.",
    10,
).pack(fill="x")
symptom = tk.StringVar(value="Understeer on corner entry")
symptom_menu = ttk.Combobox(
    setup_tab, state="readonly", textvariable=symptom, width=42,
    values=[
        "Understeer on corner entry", "Oversteer on corner entry",
        "Understeer mid-corner", "Oversteer mid-corner",
        "Oversteer on corner exit", "Poor straight-line speed",
        "Unstable under braking",
    ],
)
symptom_menu.pack(fill="x", pady=(5, 8))

garage_tabs = ttk.Notebook(setup_tab)
garage_tabs.pack(fill="both", expand=True)
garage_fields = {}
for section, settings in CATEGORIES.items():
    pane = tk.Frame(garage_tabs, bg="#141019")
    garage_tabs.add(pane, text=section)
    label(pane, section.upper() + " GARAGE", 13, "#c084fc").pack(fill="x", pady=(8, 4))
    label(
        pane, "Suggested adjustment area is highlighted below. These are categories, "
        "not confirmed adjustable controls for this car.", 9,
    ).pack(fill="x")
    section_list = tk.Frame(pane, bg="#141019")
    section_list.pack(fill="x", pady=6)
    for setting in settings:
        row = tk.Frame(section_list, bg="#21172b")
        row.pack(fill="x", pady=2)
        name_widget = tk.Label(
            row, text=setting, font=("Segoe UI", 10), bg="#21172b",
            fg="#ede9fe", anchor="w", padx=12, pady=5,
        )
        name_widget.pack(side="left", fill="x", expand=True)
        status_widget = tk.Label(
            row, text="Verify in garage", font=("Segoe UI", 9),
            bg="#21172b", fg="#a9a1b5", padx=10,
        )
        status_widget.pack(side="right")
        garage_fields[(section, setting)] = (name_widget, status_widget)

engineer_pane = tk.Frame(garage_tabs, bg="#141019")
garage_tabs.add(engineer_pane, text="Engineer")
setup_text = tk.Text(
    engineer_pane, height=10, wrap="word", bg="#21172b",
    fg="#ede9fe", insertbackground="white", relief="flat",
    font=("Segoe UI", 10), padx=12, pady=10,
)
setup_text.pack(fill="both", expand=True, pady=(7, 3))

ai_pane = tk.Frame(garage_tabs, bg="#141019")
garage_tabs.add(ai_pane, text="AI Engineer")
label(
    ai_pane,
    "Cloud AI: no extra downloads. API usage may incur charges; only sends data when you click Ask AI.",
    10,
).pack(fill="x", pady=(8, 5))
ai_controls = tk.Frame(ai_pane, bg="#141019")
ai_controls.pack(fill="x")
label(ai_controls, "Model: ", 10).pack(side="left")
ai_model = tk.StringVar(value="gpt-5-mini")
ttk.Entry(ai_controls, textvariable=ai_model, width=21).pack(side="left", padx=5)
api_row = tk.Frame(ai_pane, bg="#141019")
api_row.pack(fill="x", pady=(6, 2))
label(api_row, "OpenAI API key (not saved): ", 10).pack(side="left")
api_key = tk.StringVar(value=os.environ.get("OPENAI_API_KEY", ""))
ttk.Entry(api_row, textvariable=api_key, show="*", width=44).pack(side="left", fill="x", expand=True)

ai_output = tk.Text(
    ai_pane, height=9, wrap="word", bg="#21172b", fg="#ede9fe",
    relief="flat", font=("Segoe UI", 10), padx=12, pady=10,
)
ai_output.pack(fill="both", expand=True, pady=(7, 5))
ai_output.insert(
    "1.0", "AI is optional and uses the OpenAI API. No extra application is needed. "
    "Only sanitized lap summaries and your selected handling feedback are sent when you click Ask AI. "
    "The API key stays in memory and is not written to a file. "
    "AI cannot directly modify iRacing garage settings."
)
ai_output.configure(state="disabled")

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
    chosen = symptom.get()
    name = latest.get("car") if latest else None
    answer = recommendation(chosen)
    displayed = (
        "CAR: " + verified_car(name) + "\n"
        "TRACK: " + str(latest.get("track", "Not connected") if latest else "Not connected") + "\n\n"
        "DRIVER FEEDBACK: " + chosen + "\n"
        "SUGGESTED AREA: " + answer["category"] + " / " + answer["setting"] + "\n\n"
        + answer["advice"] + "\n\n"
        "TEST PLAN\n1. Save the current iRacing setup.\n"
        "2. Confirm the suggested control is adjustable in this car.\n"
        "3. Try only one small change; drive several comparable clean laps.\n"
        "4. Revert if handling or lap consistency worsens.\n\n"
        "This is provisional guidance, NOT a confirmed automatic setup diagnosis.\n\n"
        "TELEMETRY OBSERVATIONS\n" + analyzer.notes() + "\n\n"
        "SECTOR COMPARISON\n" + position_analyzer.report()
    )
    show_text(setup_text, displayed)
    for (category, setting), (widget, badge) in garage_fields.items():
        selected = category == answer["category"] and setting == answer["setting"]
        widget.configure(
            bg="#3e2851" if selected else "#21172b",
            fg="#e9b8ff" if selected else "#ede9fe",
        )
        badge.configure(
            text="Review / verify" if selected else "Verify in garage",
            bg="#3e2851" if selected else "#21172b",
            fg="#e9b8ff" if selected else "#a9a1b5",
        )


def ask_cloud_ai():
    if ai_button.instate(["disabled"]):
        return
    name = latest.get("car") if latest else None
    if verified_car(name) == "Unknown or unverified car":
        messagebox.showinfo(
            "Race Engineer AI",
            "Connect to iRacing with the Holden VF Commodore or Ford FG Falcon before asking AI.",
        )
        return
    context = snapshot(
        name, latest.get("track"), symptom.get(),
        analyzer.summary(), position_analyzer.report(),
    )
    requested_key = api_key.get().strip()
    requested_model = ai_model.get().strip()
    if not requested_key:
        messagebox.showinfo("AI Engineer", "Enter your API key first. It will not be saved.")
        return
    ai_button.configure(state="disabled")
    show_text(ai_output, "Contacting OpenAI API...")

    def worker():
        try:
            result = cloud_ai_explanation(context, requested_key, requested_model)
            text = "AI SETUP SUGGESTION (verify in iRacing):\n\n" + result
        except Exception as exc:
            text = "AI request unavailable: " + str(exc)

        def finish():
            show_text(ai_output, text)
            ai_button.configure(state="normal")
        app.after(0, finish)

    threading.Thread(target=worker, daemon=True).start()


ai_button = ttk.Button(ai_controls, text="Ask AI", command=ask_cloud_ai)
ai_button.pack(side="left", padx=12)
ttk.Button(engineer_pane, text="Refresh recommendation", command=refresh_setup).pack(
    anchor="w", pady=(3, 5),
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
