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

VERSION = "0.1.0-beta.1"
RELEASES_URL = "https://github.com/xORxMasu/Race-enginer-testing/releases"
LATEST_RELEASE_URL = "https://api.github.com/repos/xORxMasu/Race-enginer-testing/releases/latest"
ROOT = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "RaceEngineer"
ROOT.mkdir(parents=True, exist_ok=True)
db = sqlite3.connect(ROOT / "telemetry.sqlite3")
db.execute("CREATE TABLE IF NOT EXISTS samples (session TEXT, captured REAL, payload TEXT)")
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

record = False
session = ""
latest = {}
last_commit = 0
last_try = 0
count = 0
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
    # Read-only check. Never fetch or run executable content automatically.
    try:
        request = urllib.request.Request(
            LATEST_RELEASE_URL,
            headers={"User-Agent": "RaceEngineer/" + VERSION, "Accept": "application/vnd.github+json"},
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            release = json.load(response)
        newest = release.get("tag_name", "")
        if newest and newest.lstrip("v") != VERSION:
            if messagebox.askyesno("Race Engineer update", f"Release {newest} is available. Open official downloads page?"):
                webbrowser.open(RELEASES_URL)
        else:
            messagebox.showinfo("Race Engineer", "No newer stable release was detected. Check Releases for betas.")
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        messagebox.showwarning("Update check", f"Could not check for updates: {exc}")


ttk.Button(bar, text="Check updates", command=check_updates).pack(side="left", padx=5)
label(
    app,
    "Setup engineer pending telemetry validation. No garage adjustments in this beta.",
    11,
).pack(fill="x", padx=24, pady=20)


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
            status.configure(text="Waiting for iRacing...", fg="#c084fc")
            car.configure(text="Car: —")
            track.configure(text="Track: —")
            metrics.configure(text="")
            controls.configure(text="")
        info.configure(text=f'Local recording: {"ON" if record else "OFF"} | {count} samples • Team sync disabled')
    except Exception as exc:
        status.configure(text="Connection error: " + str(exc), fg="#fca5a5")
    app.after(100, tick)


def close():
    db.commit()
    db.close()
    ir.shutdown()
    app.destroy()


app.protocol("WM_DELETE_WINDOW", close)
tick()
app.mainloop()
