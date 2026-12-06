"""Race Engineer beta: local iRacing telemetry prototype."""
import json
import math
import os
import sqlite3
import threading
import time
import tkinter as tk
import urllib.error
import urllib.request
import uuid
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import irsdk
from lap_analysis import LapAnalyzer
from lap_time import format_lap_time
from position_comparison import PositionComparison
from auto_corner import CornerAnalyzer
from car_dynamics import DynamicsAnalyzer, OPTIONAL_CHANNELS
from driver_analysis import driver_report
from track_guide import guide_data, guide_report
from garage_sheet import suggested_rows, summarize_sheet, flatten_setup
from setup_tracking import SetupTracker
from setup_change_archive import create_archive_table, archive_change
from setup_plan import SetupPlan
from live_setup_coach import live_coaching_status
from offline_setup_builder import current_session_plan, build_from_export, load_legal_profile
from iracing_setup_export import parse_export
from garage_control_catalog import catalog_setup, export_catalog_bundle, compare_export_catalogs
from setup_engineering import what_if_trials, readable_engineering_report
from garage_calibration import load_runtime_profile, normalize as calibration_norm
from garage_calibration_ui import CalibrationWizard
from garage_autolearn import PassiveGarageIntelligence
from garage_click_guidance import click_plan
from garage_control_catalog import classify_field
from garage_reference_store import (
    save_reference_pair, load_reference_pair, observed_live_trials,
)
from garage_tech import GarageTechMonitor, readable_tech
from gr86_handling_knowledge import (
    SYMPTOMS, recommend_manual_backed, readable_handling_result,
)
from pace_benchmarks import PaceBenchmarks, readable_pace
from team_pace_ui import open_team_pace_dialog
from gr86_experiment_engine import build_observed_gr86_trials, trial_plan_report
from experiment_history import (
    create_experiment_tables, LapEvidenceTracker, record_completed_lap,
    linked_results, linked_results_report,
)
from sqlite_telemetry_analysis import analyze_local_sqlite, readable_sqlite_report
from recorded_setup_engine import analyze_ibt_file, recommendation_report, export_replay_report
from admin_data_collection import scan_iracing_data, human_admin_report, public_diagnostics
from v8_garage_profiles import car_id, KNOWN_CARS
from setup_results import results_report
from app_updater import get_update, download_verified, launch_install, require_installed_application, UpdateError, RELEASES_PAGE
from dashboard_ui import Dashboard
from units import speed_from_mps, fuel_from_liters, temperature_from_c, unitized_lap_summary
from setup_engine import CATEGORIES, recommendation, verified_car, snapshot

VERSION = "0.9.17-beta"
RELEASES_URL = "https://github.com/xORxMasu/Race-enginer-testing/releases"
RELEASES_API_URL = "https://api.github.com/repos/xORxMasu/Race-enginer-testing/releases?per_page=10"
ROOT = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "RaceEngineer"
ROOT.mkdir(parents=True, exist_ok=True)
db = sqlite3.connect(ROOT / "telemetry.sqlite3")
db.execute("CREATE TABLE IF NOT EXISTS samples (session TEXT, captured REAL, payload TEXT)")
db.execute("CREATE TABLE IF NOT EXISTS laps (captured REAL, car TEXT, track TEXT, payload TEXT)")
# Local audit trail: an observed garage edit is NOT proof that a specific
# suggestion was applied or that performance improved.
db.execute(
    "CREATE TABLE IF NOT EXISTS setup_reviews "
    "(captured REAL, car TEXT, track TEXT, topic TEXT, state TEXT, mode TEXT)"
)
create_archive_table(db)
create_experiment_tables(db)
db.commit()
ir = irsdk.IRSDK()

app = tk.Tk()
app.title("Race Engineer | " + VERSION + " | Pro UI")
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


# Build the approved dashboard rather than embedding a notebook in the old layout.
ui = Dashboard(app, VERSION)
PREFS_PATH = ROOT / "preferences.json"
status = ui.status
car = ui.car
track = ui.track
metrics = ui.metrics
controls = ui.controls
info = ui.info
bar = ui.bar
diagnostic_text = ui.diagnostic_text
comparison_text = ui.comparison_text
setup_text = ui.setup_text
advisor_text = ui.advisor_text
driver_text = ui.driver_text
track_metadata = {}
track_split_info = None
setup_sheet_status = ui.setup_sheet_status
garage_sheet_identity = None

def load_units():
    try:
        with PREFS_PATH.open("r", encoding="utf-8") as prefs:
            saved = json.load(prefs)
        return "US" if saved.get("units") == "US" else "Metric"
    except (OSError, ValueError, TypeError, AttributeError):
        return "Metric"

unit_system = load_units()

record = False
session = ""
latest = {}
offline_document = None
offline_replay_data = None
offline_sqlite_report = None
offline_comparison_document = None
offline_comparison_text = None
offline_comparison_plan = None
latest_linked_comparison = None
calibration_runtime_id = uuid.uuid4().hex
live_calibrated_trial = None
admin_inventory = None
admin_iracing_folder = None
last_commit = 0
last_try = 0
count = 0
analyzer = LapAnalyzer()
position_analyzer = PositionComparison()
corner_analyzer = CornerAnalyzer()
dynamics_analyzer = DynamicsAnalyzer()
setup_tracker = SetupTracker()
garage_ai = PassiveGarageIntelligence(ROOT / "garage_observations.json")
pace_benchmarks = PaceBenchmarks(ROOT / "team_pace_benchmarks.json")
GR86_REFERENCE_FILE = ROOT / "gr86_observed_reference_pair.json"
saved_gr86_reference = load_reference_pair(GR86_REFERENCE_FILE)
tech_monitor = GarageTechMonitor()
lap_evidence = LapEvidenceTracker()
setup_plan = SetupPlan()
setup_plan.set_mode("Build Setup")
persisted_review_count = 0


def persist_setup_reviews():
    """Store newly recorded local events, without changing setup values."""
    global persisted_review_count
    pending = setup_plan.review_history[persisted_review_count:]
    if not pending:
        return
    db.executemany(
        "INSERT INTO setup_reviews VALUES (?, ?, ?, ?, ?, ?)",
        [
            (
                time.time(), str(event.get("car") or ""),
                str(event.get("track") or ""),
                str(event.get("topic") or ""),
                str(event.get("state") or ""), str(event.get("mode") or ""),
            )
            for event in pending
        ],
    )
    db.commit()
    persisted_review_count += len(pending)
experiment_before = []
experiment_after = []
experiment_changes = ()
keys = [
    "SessionTime", "SessionNum", "Lap", "LapDistPct", "LapLastLapTime",
    "LapBestLapTime", "Speed", "RPM", "Gear", "Throttle", "Brake",
    "SteeringWheelAngle", "YawRate", "LatAccel", "LongAccel",
    "PlayerTrackSurface", "PlayerCarMyIncidentCount", "IsOnTrackCar",
    "FuelLevel", "LFtempCL", "LFtempCM", "LFtempCR",
    "RFtempCL", "RFtempCM", "RFtempCR", "LRtempCL",
    "LRtempCM", "LRtempCR", "RRtempCL", "RRtempCM",
    "RRtempCR", "LFshockDefl", "RFshockDefl",
    "LRshockDefl", "RRshockDefl", "IsOnTrack", "OnPitRoad", "IsGarageVisible",
    *[item for item in OPTIONAL_CHANNELS if item not in (
        "LFshockDefl", "RFshockDefl", "LRshockDefl", "RRshockDefl")],
]


def read(key):
    try:
        return ir[key]
    except (KeyError, TypeError, ValueError):
        return None


def current_units():
    return ui.units.get()


def update_units(selected):
    global unit_system, garage_sheet_identity
    unit_system = "US" if selected == "US" else "Metric"
    try:
        PREFS_PATH.write_text(json.dumps({"units": unit_system}, indent=2), encoding="utf-8")
    except OSError:
        messagebox.showwarning("Display units", "Could not save unit preference. It will reset at next launch.")
    garage_sheet_identity = None
    refresh_diagnostics()
    refresh_garage_sheet(force=True)
    if latest:
        refresh_live_header(latest.get("telemetry") or {})


def refresh_live_header(vals):
    metrics.configure(
        text=f"{speed_from_mps(vals.get('Speed'), current_units())}    |    "
             f"Gear {vals.get('Gear')}    |    {fmt(vals.get('RPM'))} RPM"
    )
    controls.configure(
        text=f"Throttle {fmt(vals.get('Throttle'), 100)}%    "
             f"Brake {fmt(vals.get('Brake'), 100)}%    "
             f"Fuel {fuel_from_liters(vals.get('FuelLevel'), current_units())}    "
             f"Lap {vals.get('Lap')}"
    )


ui.configure_units(unit_system, update_units)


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
    """Only offer in-app patches from a genuine Windows installation."""
    if updater_button.instate(["disabled"]):
        return
    try:
        require_installed_application()
    except UpdateError as exc:
        if messagebox.askyesno(
            "Open the installed Race Engineer",
            str(exc) + "\n\nOpen official GitHub releases to get the Windows installer?",
        ):
            webbrowser.open(RELEASES_PAGE)
        return
    updater_button.configure(state="disabled", text="Checking...")
    info.configure(text="Checking official GitHub releases for updates...")

    def report_error(title, error):
        def display():
            updater_button.configure(state="normal", text="Update Race Engineer")
            info.configure(text="Update unavailable • Existing application unchanged")
            if messagebox.askyesno(
                title,
                str(error) + "\n\nOpen the official GitHub releases page instead?",
            ):
                webbrowser.open(RELEASES_PAGE)
        app.after(0, display)

    def progress(percent):
        app.after(0, lambda n=percent: info.configure(text=f"Downloading verified update: {n}%"))

    def install_after_download(staged):
        def ready():
            try:
                launch_install(staged)
            except Exception as exc:
                report_error("Automatic installation unavailable", exc)
                return
            info.configure(text="Update verified. Closing to install and restart...")
            close()
        app.after(0, ready)

    def download_worker(update):
        try:
            staged = download_verified(update, progress)
        except Exception as exc:
            report_error("Update download failed", exc)
            return
        install_after_download(staged)

    def checked(update):
        if update is None:
            updater_button.configure(state="normal", text="Update Race Engineer")
            info.configure(text="Race Engineer is up to date")
            messagebox.showinfo(
                "Race Engineer updates",
                f"You are already running the newest available release ({VERSION}).",
            )
            return
        updater_button.configure(state="normal", text="Update Race Engineer")
        if not messagebox.askyesno(
            "Install Race Engineer update?",
            f"Found {update['tag']} on the official GitHub release page.\n\n"
            "Download a compatible patch when possible, verify SHA-256 checksums, "
            "close Race Engineer and relaunch the new version?\n\n"
            "Your local telemetry and settings will be preserved.",
        ):
            info.configure(text="Update cancelled. Existing program unchanged.")
            return
        updater_button.configure(state="disabled", text="Downloading...")
        thread = threading.Thread(target=download_worker, args=(update,), daemon=True)
        thread.start()

    def check_worker():
        try:
            update = get_update(VERSION)
        except Exception as exc:
            report_error("Update check failed", exc)
            return
        app.after(0, lambda result=update: checked(result))

    threading.Thread(target=check_worker, daemon=True).start()


def show_install_failure_if_any():
    """Show a previously logged error from the detached installer."""
    error_path = ROOT / "updates" / "RaceEngineer-update-error.txt"
    if not error_path.is_file():
        return
    try:
        error_message = error_path.read_text(encoding="utf-8-sig")
        error_path.unlink(missing_ok=True)
    except OSError:
        return
    if error_message.strip():
        messagebox.showwarning(
            "Previous Race Engineer update failed",
            error_message.strip() + "\\n\\n"
            "Your previous executable should have been restored. "
            "For a manual update, download the newest release from GitHub."
        )


updater_button = ttk.Button(bar, text="Update Race Engineer", command=check_updates)
updater_button.pack(side="left", padx=5)


def show_text(widget, message):
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", message)
    widget.configure(state="disabled")


def refresh_diagnostics():
    """Lap Analysis is for historical pace and sectors, not generic sensor dumps."""
    laps = list(analyzer.recent)
    lines = ["LAP ANALYSIS — VALIDATED CLEAN LAPS", ""]
    if latest:
        lines.extend([
            "Car: " + str(latest.get("car") or "Unknown"),
            "Track: " + str(latest.get("track") or "Unknown"),
            "",
        ])
    if not laps:
        lines.extend([
            "No completed clean laps in this session yet.",
            "Drive two full clean laps to build your comparison.",
            analyzer.last_timing_note or "",
        ])
    else:
        times = [lap["time"] for lap in laps]
        best = min(times)
        mean = sum(times) / len(times)
        lines.extend([
            f"Clean laps: {len(laps)}",
            "Fastest: " + format_lap_time(best),
            "Average: " + format_lap_time(mean),
            "",
            "LAP          TIME             GAP TO BEST",
        ])
        for lap in laps:
            lines.append(
                f"{lap['lap']!s:<12} "
                f"{format_lap_time(lap['time']):<16} "
                f"{lap['time'] - best:+.3f}s"
            )
        lines.extend([
            "", "Review lap-time trends here.",
            "For pedal technique, use Driver Analysis.",
            "For the sector layout and track position, use Track Guide.",
        ])
    show_text(diagnostic_text, "\n".join(lines))
    show_text(comparison_text, position_analyzer.report())


def offline_replay_rows(groups):
    """Highlight real-garage field locations, but NEVER a guessed click.

    Below the three-lap evidence gate the row is explicitly preliminary.
    """
    if not (offline_document and offline_replay_data):
        return groups
    by_path = {
        tuple(row["path"]): row
        for values in groups.values() for row in values
    }
    already = set()
    for observation in offline_replay_data.get("garage_review", ()):
        topic = observation["topic"]
        if topic in already or not observation["garage_field_exists"]:
            continue
        path = tuple(observation["garage_path"])
        row = by_path.get(path)
        if row is None:
            continue
        already.add(topic)
        row["suggested"] = "Inspect only — no verified target"
        row["reason"] = (
            "ACTUAL RECORDED IBT: " + str(observation["votes"]) + "/" +
            str(observation["observed_laps"]) + " clean laps flagged " +
            topic.lower() + ". " + observation["experimental_direction"] +
            ". This is only a possible direction, not a proven problem. "
            "No verified legal increment; do not enter a guessed value."
        )
        row["provisional"] = True
    # Do not discard the native O/M/I and tire wear lists: the scalar garage
    # table alone misses these useful AFTER-RUN alignment observations.
    wide = offline_replay_data.get("multi_system_garage_review") or {}
    for corner, tread in (wide.get("post_run_tread_evidence") or {}).items():
        path = ("Chassis", corner, "Camber")
        row = by_path.get(path)
        if row is None or row.get("reason"):
            continue
        row["suggested"] = "Inspect only — tire data; no verified target"
        wear = tread.get("inside_has_more_wear_by_pct_points")
        row["reason"] = (
            "ACTUAL GARAGE TIRE SNAPSHOT: inside-to-outside temperature " +
            f"{tread['inside_minus_outside_c']:+.1f} C; " +
            ("inside tread remaining is " + str(wear) +
             " percentage points lower than outside. " if wear is not None else "") +
            "Review camber alongside toe, tire pressure, track loading and tire history. "
            "Not proof camber is wrong and not a legal numeric click."
        )
        row["provisional"] = True
    return groups


def _live_reference_trials():
    """Produce real observed alternatives on the LIVE SDK garage, not
    offline-only comparison metadata. No inferred legal click or handling fix.
    """
    if (offline_document is not None or
            not (ir.is_initialized and ir.is_connected) or
            car_id(latest.get("car_path") or latest.get("car")) != "toyota_gr86" or
            not isinstance(latest.get("setup"), dict) or
            latest.get("fixed_session") or
            latest.get("tech", {}).get("status") == "failed"):
        return []
    carname = latest.get("car_path") or latest.get("car")
    trials = observed_live_trials(
        saved_gr86_reference, car=carname, current_setup=latest["setup"],
        track=latest.get("track_path") or latest.get("track"),
        tech_status=latest.get("tech", {}).get("status", "unknown"),
        fixed_session=latest.get("fixed_session", False),
    )
    if trials:
        return trials
    # Also learn prior actual garage values passively, with no wizard.
    alternatives = []
    for path, current in flatten_setup(latest["setup"]):
        if classify_field(carname, path)["kind"] != "control_candidate":
            continue
        previous = garage_ai.previous_observed_value(carname, path, current)
        if not previous:
            continue
        click = click_plan(
            car=carname, path=path, current=current,
            reference=previous, clicks=1,
            tech_status=latest.get("tech", {}).get("status", "unknown"),
        )
        if click["status"] not in (
                "predicted_native_click_counter_unverified",
                "one_selection_unknown_value"):
            continue
        alternatives.append({
            "path": list(path), "current": str(current),
            "alternative": previous, "instruction": click,
            "source": "previous_applied_live_value",
            "origin_name": "prior live garage observation",
            "family": classify_field(carname, path)["family"],
            "paired_path": None,
        })
    alternatives.sort(key=lambda x: (
        x["instruction"]["target"] is None, x["family"], x["path"]))
    return alternatives


def _manual_handling_trial():
    if not latest or not isinstance(latest.get("setup"), dict):
        return None
    text = ui.handling_symptom.get()
    symptom = next((key for key, label in SYMPTOMS.items() if label == text), "none")
    if symptom == "none":
        return None
    result = recommend_manual_backed(
        car=latest.get("car_path") or latest.get("car"),
        setup=latest["setup"], symptom=symptom,
        fixed_session=latest.get("fixed_session", False),
        tech_status=latest.get("tech", {}).get("status", "unknown"),
        session_ruleset=latest.get("sim_ruleset"),
    )
    if not result["candidates"]:
        return None
    chosen = result["candidates"][0]
    return {
        "label": chosen["family"] + " / " + chosen["axle"],
        "source": "official_gr86_manual_2024_driver_report",
        "manual_evidence": chosen,
        "symptom_label": result["symptom_label"],
        "changes": [{
            "path": change["path"], "current": change["current"],
            "alternative": change["expected"],
            "instruction": {
                "target": change["expected"],
                "direction": "UP" if change["action"].startswith("+") else "DOWN",
                "status": change["status"],
                "instruction": (
                    change["action"] + ": " + change["current"] + " → " +
                    (change["expected"] or "next selectable garage value") +
                    ". Confirm the actual option in iRacing; tech and click "
                    "availability are NOT verified."
                ),
            },
        } for change in chosen["changes"]],
    }


def active_gr86_trial():
    """Single source of truth used by Garage Setup + Recommendations.

    The old UI took its rows from an 'inspect only' path that ignored
    offline comparison plans and threw them away on live connection.
    """
    manual = _manual_handling_trial()
    if manual is not None:
        return manual
    if offline_document is not None:
        if isinstance(offline_comparison_plan, dict) and offline_comparison_plan.get("trials"):
            item = offline_comparison_plan["trials"][0]
            return {
                "label": item["system"] + " / " + item["axle"],
                "source": "offline_saved_setup_comparison",
                "changes": [
                    {"path": change["path"], "current": change["current"],
                     "alternative": change["test"],
                     "instruction": change["one_click"]}
                    for change in item["changes"]
                ],
            }
        return None
    trials = _live_reference_trials()
    if not trials:
        return None
    first = trials[0]
    changes = [first]
    if first.get("paired_path"):
        mate = next((x for x in trials
                     if x["path"] == first["paired_path"]), None)
        if mate:
            changes.append(mate)
    return {
        "label": first["family"],
        "source": first["source"],
        "changes": changes,
        "origin_name": first.get("origin_name", "previous observed setup"),
    }


def annotate_actionable_rows(groups, trial):
    """Highlight real changes in the Garage Setup table, not inspect-only."""
    if not trial:
        return groups
    lookup = {tuple(c["path"]): c for c in trial["changes"]}
    for rows in groups.values():
        for row in rows:
            action = lookup.get(tuple(row["path"]))
            if not action:
                # The old sheet highlighted several 'Inspect only' rows
                # even when a concrete one-change experiment was ready.
                # Keep exactly one experiment group visually prominent.
                if str(row.get("suggested", "")).startswith("Inspect only"):
                    row["suggested"] = row["current"]
                    row["reason"] = ""
                continue
            if str(row["current"]) != str(action["current"]):
                # Do not display an instruction from a stale/mismatched setup.
                continue
            click = action["instruction"]
            row["suggested"] = (click["target"] or
                                ("ONE " + str(click.get("direction") or "?") +
                                 " garage selection"))
            row["reason"] = (
                "ACTUAL GR86 TEST: " + click["instruction"] +
                " Saved reference values do not prove the fix or legal step."
            )
            row["provisional"] = True
    return groups


def show_actionable_trial(trial):
    if not trial or not trial.get("changes"):
        return False
    changes = trial["changes"]
    paths = ["  ›  ".join(x["path"]) for x in changes]
    instructions = [x["instruction"]["instruction"] for x in changes]
    manual_rule = trial.get("manual_evidence")
    ui.goal_value.configure(
        text=(("GR86 HANDLING — " + trial["symptom_label"]) if manual_rule
              else ("GR86 SETUP EXPERIMENT — " + trial["label"])))
    ui.changes_value.configure(
        text="TEST ONE GARAGE CHANGE GROUP\n\n" +
        "\n\n".join(instructions))
    if manual_rule:
        explanation = (
            "DOCUMENTED GR86 MANUAL ADJUSTMENT — page " +
            str(manual_rule["source_manual_page"]) + "\n" +
            manual_rule["why"] + "\n\n"
            "WHAT TO TEST: " + manual_rule["test_signal"] +
            "\nSource: " + manual_rule["source"] +
            "\n\nDriver-reported handling issue, not a confirmed telemetry diagnosis. "
            "The manual predates later simulator updates; click availability "
            "and current technical inspection are not verified. "
            "Make one small experiment and compare actual car behavior."
        )
    else:
        explanation = (
            "Exact controls from " + trial["source"].replace("_", " ") +
            ". This is a controlled sensitivity test, NOT a confirmed cure for "
            "understeer/oversteer. Save a copy, use the next real garage option "
            "in the displayed direction, Apply, verify the actual value and "
            "tech result, then compare clean laps."
        )
    ui.expected_value.configure(text=explanation)
    ui.garage_guide_title.configure(
        text="ONE-CLICK TEST — " + trial["label"])
    ui.garage_guide_path.configure(
        text="IRACING GARAGE LOCATION\n" + "\n".join(paths))
    ui.garage_guide_values.configure(
        text="\n".join(x["current"] + " → " +
            (x["instruction"]["target"] or "one garage selection") +
            " (" + str(x["instruction"]["direction"]) + ")"
            for x in changes))
    ui.garage_guide_steps.configure(
        text="1. Save the current setup.\n\n"
        "2. Make the listed one-click test in iRacing.\n\n"
        "3. Apply and confirm the actual selectable value and tech status.\n\n"
        "4. Compare clean laps and car behavior; keep or revert."
    )
    return True


def refresh_garage_sheet(force=False):
    """Present actual iRacing CarSetup values beside cautious proposals."""
    global garage_sheet_identity
    setup = latest.get("setup") if latest else None
    live_findings, _ = corner_analyzer.findings()
    findings = setup_plan.findings(live_findings)
    try:
        digest = json.dumps(
            [setup, findings, setup_plan.mode, setup_plan.garage_active,
             setup_plan.pending_new_laps, setup_plan.note,
             saved_gr86_reference, offline_comparison_plan,
             latest.get("tech", {}).get("status"),
             latest.get("fixed_session")],
            sort_keys=True, default=str, ensure_ascii=False
        )
    except (TypeError, ValueError):
        digest = str(time.time())
    if not force and digest == garage_sheet_identity:
        return
    garage_sheet_identity = digest
    groups = offline_replay_rows(setup_plan.rows(setup, live_findings))
    # Observed endpoints add context but never create a certified legal click.
    if offline_document is None and ir.is_initialized and ir.is_connected:
        for rows in groups.values():
            for row in rows:
                if not row.get("reason"):
                    continue
                previous = garage_ai.previous_observed_value(
                    latest.get("car_path") or latest.get("car"),
                    row["path"], row["current"])
                if previous is not None:
                    row["reason"] += (
                        " Previous applied value: " + previous +
                        " (observed only; NOT a verified legal increment)."
                    )
    trial = current_calibrated_trial()
    if trial:
        for change in trial["garage_changes"]:
            for section in groups.values():
                for row in section:
                    if tuple(row["path"]) == tuple(change["path"]):
                        row["suggested"] = change["test"]
                        row["reason"] = (
                            "LIVE USER-ATTESTED ONE-STEP TEST, not a proven "
                            "handling improvement. " + trial["why"]
                        )
                        row["provisional"] = True
    groups = annotate_actionable_rows(groups, active_gr86_trial())
    ui.render_sheet(groups)
    total, proposed = summarize_sheet(groups)
    if total:
        learning = garage_ai.summary() if offline_document is None else {}
        auto_text = (
            "   •   AUTO LEARNING " + str(learning["controls_seen"]) +
            " controls / " +
            str(learning["controls_with_multiple_values"]) + " changed"
        ) if learning.get("context") else ""
        setup_sheet_status.configure(
            text=f"{total} garage values   •   {proposed} highlighted investigations   •   "
                 f"Setup revision {setup_tracker.revision}" + auto_text +
                 ("   •   TECH " + str(latest.get("tech", {}).get("status", "unknown")).upper()
                  if offline_document is None and ir.is_initialized and ir.is_connected else "")
        )
    else:
        setup_sheet_status.configure(
            text="Current garage values unavailable in this session. "
                 "Missing values are displayed as —, never invented."
        )


def change_setup_mode(mode):
    if not setup_plan.set_mode(mode):
        messagebox.showinfo(
            "Finish current experiment",
            "Complete the garage adjustment and two clean comparison laps "
            "before switching setup modes.",
        )
        return False
    refresh_setup()
    refresh_smart_advisor()
    refresh_dynamics()
    return True


ui.set_setup_mode_callback(change_setup_mode)


def import_offline_setup():
    """Open actual iRacing exported HTML in the existing setup screen."""
    global latest, offline_document, offline_replay_data, garage_sheet_identity
    global offline_comparison_document, offline_comparison_plan, offline_comparison_text
    if ir.is_initialized and ir.is_connected:
        messagebox.showinfo(
            "Live iRacing session",
            "Disconnect from the live session before importing an offline baseline."
        )
        return
    path = filedialog.askopenfilename(
        title="Import iRacing garage setup export",
        filetypes=[("iRacing garage HTML", "*.htm *.html"), ("All files", "*.*")],
    )
    if not path:
        return
    try:
        document = parse_export(Path(path).read_bytes())
    except (OSError, UnicodeError, ValueError) as exc:
        messagebox.showerror("Cannot import garage export", str(exc))
        return
    if car_id(document["car"]) is None:
        messagebox.showwarning(
            "Unsupported car",
            "Supported cars: Toyota GR86 Cup, 2014 Holden VF and 2014 Ford FG."
        )
        return
    if offline_replay_data and (
        car_id(offline_replay_data.get("car")) != car_id(document["car"])
        or str(offline_replay_data.get("track", "")).casefold().replace(" ", "")
        != str(document["track"]).casefold().replace(" ", "")
    ):
        offline_replay_data = None
    offline_document = document
    offline_comparison_document = None
    offline_comparison_plan = None
    offline_comparison_text = None
    latest = {
        "car": document["car"], "car_path": document["car"],
        "track": document["track"], "setup": document["setup"],
        "telemetry": {}, "available_variables": [],
    }
    garage_sheet_identity = None
    setup_plan.reset_identity((document["car"], document["track"], "offline"))
    if setup_plan.mode != "Build Setup":
        setup_plan.set_mode("Build Setup")
        ui.setup_approach.set("Build Setup")
    refresh_setup()
    refresh_smart_advisor()
    ui.show_page("Setup Engineer")
    ui.show_sheet("Garage Setup")
    if car_id(document["car"]) == "toyota_gr86":
        status.configure(text="GR86 Offline Development — imported garage baseline; brake bias fixed at 50%", fg="#86efac")
    else:
        status.configure(text="Offline garage baseline imported", fg="#86efac")


ui.set_import_setup_callback(import_offline_setup)


def import_recorded_ibt():
    """Analyze a saved genuine IBT locally; do not require live iRacing.

    This is intentionally not an AI API call. It uses exact user recorded
    frames and the same CornerAnalyzer and DynamicsAnalyzer as the live app.
    """
    global offline_replay_data, garage_sheet_identity
    if ir.is_initialized and ir.is_connected:
        messagebox.showinfo("Live iRacing", "Disconnect before importing offline replay data.")
        return
    if offline_document is None:
        messagebox.showinfo(
            "Import a garage baseline first",
            "Start with Import .htm Setup, then Replay .ibt Laps. "
            "This keeps the recorded car and track matched to the garage values."
        )
        return
    path = filedialog.askopenfilename(
        title="Replay iRacing recorded telemetry (.ibt)",
        filetypes=[("iRacing recorded telemetry", "*.ibt"), ("All files", "*.*")],
    )
    if not path:
        return
    status.configure(text="Analyzing recorded IBT locally...", fg="#c084fc")
    app.update_idletasks()
    try:
        report = analyze_ibt_file(path, setup_document=offline_document)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        messagebox.showerror("Cannot replay IBT", str(exc))
        status.configure(text="IBT import rejected", fg="#fca5a5")
        return
    offline_replay_data = report
    garage_sheet_identity = None
    refresh_setup()
    refresh_smart_advisor()
    refresh_setup_results()
    ui.show_page("Setup Engineer")
    ui.show_sheet("Recommendations")
    status.configure(
        text=f"REAL IBT: {len(report['recording_full_laps'])} complete laps replayed offline",
        fg="#86efac",
    )


ui.set_ibt_replay_callback(import_recorded_ibt)


def compare_offline_setup():
    """Read-only .htm comparison and exact observed-option experiment preview."""
    global offline_comparison_document, offline_comparison_text, offline_comparison_plan
    global saved_gr86_reference, garage_sheet_identity
    if offline_document is None:
        messagebox.showinfo(
            "Compare garage setups",
            "Import the first .htm setup as your baseline, then select the second .htm."
        )
        return
    path = filedialog.askopenfilename(
        title="Select another iRacing garage .htm to compare",
        filetypes=[("iRacing garage HTML", "*.htm *.html"), ("All files", "*.*")],
    )
    if not path:
        return
    try:
        other = parse_export(Path(path).read_bytes())
        baseline = catalog_setup(
            offline_document["setup"], car=offline_document["car"],
            track=offline_document["track"], setup_name=offline_document["setup_name"],
        )
        candidate = catalog_setup(
            other["setup"], car=other["car"], track=other["track"],
            setup_name=other["setup_name"],
        )
        diff = compare_export_catalogs(baseline, candidate)
    except (OSError, ValueError, TypeError) as exc:
        messagebox.showerror("Setup comparison failed", str(exc))
        return
    fixed = [x for x in baseline["fields"] if x["kind"] == "fixed_control"]
    lines = [
        "OFFLINE GARAGE COMPARISON — OBSERVED VALUES ONLY",
        "Car: " + KNOWN_CARS.get(baseline["car_id"], baseline["car"]),
        "Baseline: " + offline_document["setup_name"],
        "Compared: " + other["setup_name"],
        "Same track: " + ("Yes" if diff["same_track"] else "NO — driving data are not directly comparable"),
        "Differences: " + str(len(diff["changes"])),
        "Possible control/dial differences: " + str(diff["potential_control_changes"]),
        "Readout/dependent differences: " + str(diff["dependent_readout_changes"]),
        "Fixed/non-adjustable fields: " + str(len(fixed)),
        "",
        "No numerical click size or handling improvement is proven by two exports.",
    ]
    if baseline["car_id"] == "toyota_gr86":
        lines.append("GR86 brake bias is fixed at 50%: NOT an adjustment candidate.")
    for warning in diff.get("warnings", ()):
        lines.append("WARNING: " + warning)
    lines.append("")
    lines.append("POTENTIAL ADJUSTMENTS / DIALS — NOT VERIFIED CLICK SIZES:")
    for item in diff["changes"]:
        if item["kind"] != "control_candidate":
            continue
        lines.extend([
            "  " + " / ".join(item["path"]) + " (" +
            str(item.get("family") or "unknown") + ")",
            "    " + str(item["before"]) + "  ->  " + str(item["after"]),
        ])
    lines.append("")
    lines.append("DEPENDENT / POST-RUN READOUT DIFFERENCES:")
    for item in diff["changes"]:
        if item["kind"] != "readout":
            continue
        lines.extend([
            "  " + " / ".join(item["path"]),
            "    " + str(item["before"]) + "  ->  " + str(item["after"]),
        ])
    for item in diff["changes"]:
        if item["kind"] in ("readout", "control_candidate"):
            continue
        lines.extend([
            "  UNVERIFIED / FIXED: " + " / ".join(item["path"]) +
            " [" + item["kind"] + "]",
            "    " + str(item["before"]) + "  ->  " + str(item["after"]),
        ])
    if not diff["changes"]:
        lines.append("\nNo field differences found in these exports.")
    offline_comparison_plan = None
    if baseline["car_id"] == "toyota_gr86" and diff["same_track"]:
        try:
            offline_comparison_plan = build_observed_gr86_trials(
                offline_document, other,
                phase_evidence=(offline_sqlite_report or {}).get("phase_evidence"))
        except (TypeError, ValueError):
            offline_comparison_plan = None
        if offline_comparison_plan is not None:
            lines.extend(["", "", trial_plan_report(offline_comparison_plan)])
            try:
                saved_gr86_reference = save_reference_pair(
                    GR86_REFERENCE_FILE, offline_document, other)
                lines.extend(["", "GR86 reference values saved locally. "
                              "They will be available automatically in later live iRacing sessions."])
            except OSError as exc:
                lines.append("Could not save offline reference for live use: " + str(exc))
            # The compared file is the current setup for the preview. Old
            # code kept displaying baseline values in the Garage Setup table
            # despite describing the compared file as 'current'.
            latest["setup"] = other["setup"]
            latest["track"] = other["track"]
            garage_sheet_identity = None
    offline_comparison_document = other
    offline_comparison_text = "\n".join(lines)
    ui.render_results(offline_comparison_text)
    refresh_setup()
    refresh_smart_advisor()
    ui.show_page("Setup Engineer")
    ui.show_sheet("Results")
    status.configure(text="Offline setup comparison ready", fg="#86efac")


ui.set_compare_setup_callback(compare_offline_setup)


def analyze_sqlite_file():
    """Read Race Engineer's existing local telemetry without importing into live DB."""
    global offline_sqlite_report, offline_comparison_plan, offline_comparison_text
    if ir.is_initialized and ir.is_connected:
        messagebox.showinfo("Live iRacing", "Disconnect before analyzing offline SQLite telemetry.")
        return
    path = filedialog.askopenfilename(
        title="Open Race Engineer telemetry SQLite database",
        filetypes=[("SQLite telemetry", "*.sqlite3 *.sqlite *.db"), ("All files", "*.*")],
    )
    if not path:
        return
    try:
        result = analyze_local_sqlite(path, required_car="toyota_gr86")
    except (ValueError, OSError) as exc:
        messagebox.showerror("SQLite telemetry analysis", str(exc))
        return
    offline_sqlite_report = result
    if offline_document is not None and offline_comparison_document is not None:
        if car_id(offline_document["car"]) == "toyota_gr86":
            try:
                offline_comparison_plan = build_observed_gr86_trials(
                    offline_document, offline_comparison_document,
                    phase_evidence=result.get("phase_evidence"))
                offline_comparison_text = (
                    offline_comparison_text.split(
                        "GR86 EXACT OBSERVED-OPTION TRIALS")[0].rstrip()
                    + "\n\n" + trial_plan_report(offline_comparison_plan)
                ) if offline_comparison_text else trial_plan_report(offline_comparison_plan)
            except ValueError:
                pass
    ui.show_sheet("Results")
    refresh_setup_results()
    status.configure(
        text="GR86 SQLite: " + str(result["matched_samples"]) +
             " real samples analyzed; no setup linkage claimed",
        fg="#86efac",
    )


ui.set_sqlite_import_callback(analyze_sqlite_file)



def export_garage_audit():
    """Export observed fields + an UNVERIFIED legal-options checklist.

    No SDK readout is treated as a legal selectable value.
    """
    document = offline_document
    if document is None and latest and isinstance(latest.get("setup"), dict):
        document = {
            "car": latest.get("car_path") or latest.get("car"),
            "track": latest.get("track", ""),
            "setup_name": "live_garage_snapshot",
            "setup": latest["setup"],
        }
    if document is None:
        messagebox.showinfo(
            "Garage audit",
            "Import an iRacing garage .htm setup or connect to a supported live "
            "garage before exporting its control checklist.",
        )
        return
    if car_id(document.get("car")) is None:
        messagebox.showwarning(
            "Garage audit",
            "Garage audit supports Toyota GR86 Cup, Holden VF and Ford FG.",
        )
        return
    path = filedialog.asksaveasfilename(
        title="Save garage control audit",
        defaultextension=".json",
        initialfile="RaceEngineer-Garage-Audit.json",
        filetypes=[("JSON audit", "*.json")],
    )
    if not path:
        return
    try:
        bundle = export_catalog_bundle(document, path, engineering_preview=build_engineering_preview())
    except (OSError, ValueError) as exc:
        messagebox.showerror("Garage audit export failed", str(exc))
        return
    if offline_replay_data:
        bundle["real_recorded_lap_evidence"] = offline_replay_data
        Path(path).write_text(json.dumps(bundle, indent=2) + "\n", encoding="utf-8")
    summary = bundle["catalog"]
    status.configure(
        text=f"Garage audit saved: {summary['field_count']} observed fields",
        fg="#86efac",
    )
    messagebox.showinfo(
        "Garage audit exported",
        f"Saved {summary['field_count']} garage fields.\\n"
        f"{summary['control_candidates']} possible controls, "
        f"{summary['fixed_controls']} fixed controls, "
        f"{summary['readouts']} readouts, "
        f"{summary['unknown_fields']} unknown.\\n\\n"
        "This is a review checklist, not verified legal ranges. "
        "No numerical setup recommendations have been authorized.",
    )


ui.set_export_control_audit_callback(export_garage_audit)


def refresh_dynamics():
    ui.render_dynamics(dynamics_analyzer.report(setup_plan.mode))


def refresh_setup_results():
    main_result = results_report(
        experiment_before, experiment_after, experiment_changes,
        mode=setup_plan.mode, note=setup_plan.note,
    )
    if offline_replay_data is not None:
        main_result = recommendation_report(offline_replay_data) + "\n\n" + main_result
    if offline_sqlite_report is not None:
        main_result = readable_sqlite_report(offline_sqlite_report) + "\n\n" + main_result
    if offline_comparison_text is not None and offline_document is not None:
        main_result = offline_comparison_text + "\n\n" + main_result
    manual = _manual_handling_trial()
    if manual is not None:
        knowledge = recommend_manual_backed(
            car=latest.get("car_path") or latest.get("car"),
            setup=latest["setup"],
            symptom=next((key for key,val in SYMPTOMS.items()
                          if val == ui.handling_symptom.get()), "none"),
            fixed_session=latest.get("fixed_session", False),
            tech_status=latest.get("tech", {}).get("status", "unknown"))
        main_result = readable_handling_result(knowledge) + "\n\n" + main_result
    if latest_linked_comparison is not None and ir.is_initialized and ir.is_connected:
        main_result = linked_results_report(latest_linked_comparison) + "\n\n" + main_result
    ui.render_results(main_result)


def live_garage_snapshot():
    """Expose only the CURRENT live SDK garage, never an offline .htm value."""
    vals = latest.get("telemetry") or {}
    return {
        "connected": bool(ir.is_initialized and ir.is_connected)
                     and offline_document is None,
        "car": latest.get("car_path") or latest.get("car"),
        "track": latest.get("track"),
        "session_num": vals.get("SessionNum"),
        # Pit road alone is not enough for an editable garage state.
        "in_garage": vals.get("IsOnTrack") is False,
        "setup": latest.get("setup"),
    }


def current_calibrated_trial():
    """Show a numeric trial only in its exact live car/track/session.

    Also validate every old value still matches the current SDK reading. If
    ANY dependency or stale value changes, the test card is withdrawn.
    """
    # A known failed-tech or fixed-setup session cannot authorize a live
    # numeric candidate, regardless of any historic calibration profile.
    if latest.get("fixed_session") or (
        latest.get("tech", {}).get("status") == "failed"
    ):
        return None
    if not isinstance(live_calibrated_trial, dict):
        return None
    live = live_garage_snapshot()
    if not live.get("connected") or not live.get("in_garage"):
        return None
    profile_file = ROOT / "garage_legal_options.json"
    profile = load_runtime_profile(
        profile_file, runtime_id=calibration_runtime_id, snapshot=live
    )
    if not profile:
        return None
    trial = live_calibrated_trial.get("trial")
    if not isinstance(trial, dict) or not trial.get("has_current_session_user_attestation"):
        return None
    if live_calibrated_trial.get("identity") != (
        car_id(live.get("car")), calibration_norm(live.get("track")),
        live.get("session_num"),
    ):
        return None
    fields = dict(flatten_setup(live["setup"]))
    changes = trial.get("garage_changes") or ()
    if not changes:
        return None
    for change in changes:
        path = tuple(change.get("path") or ())
        if fields.get(path) != change.get("old"):
            return None
        if not any(
            tuple(item.get("path") or ()) == path and
            item.get("current_at_capture") == change["old"] and
            change.get("test") in item.get("values", ())
            for item in profile.get("options", ())
        ):
            return None
    return trial


def build_engineering_preview():
    """Offline physics and ranked what-if data, never a claimed fast setup.

    Stored profiles are for OFFLINE exploration only; every proposed value
    must be reverified in the current iRacing garage before being applied.
    No new on-track laps or recorded IBT upload are required for calculations.
    """
    if not latest or not isinstance(latest.get("setup"), dict):
        return None
    profile = {}
    parameters = None
    warning = None
    profile_file = ROOT / "garage_legal_options.json"
    parameter_file = ROOT / "vehicle_parameters.json"
    try:
        if profile_file.is_file():
            profile = load_legal_profile(profile_file)
    except (OSError, ValueError, TypeError) as exc:
        warning = "Garage options profile ignored: " + str(exc)
    try:
        if parameter_file.is_file():
            parameters = load_legal_profile(parameter_file)
    except (OSError, ValueError, TypeError) as exc:
        warning = "Vehicle parameter file ignored: " + str(exc)
    observations, _note = corner_analyzer.findings()
    args = dict(
        car=latest.get("car_path") or latest.get("car"),
        track=latest.get("track") or "",
        profile=profile, goal=ui.engineering_goal.get(),
        handling_topics=(observations if offline_document is None else
                         offline_replay_data.get("corner_findings", ())
                         if offline_replay_data else ()),
    )
    try:
        result = what_if_trials(
            latest["setup"], vehicle_parameters=parameters, **args
        )
    except (ValueError, TypeError) as exc:
        # A malformed local model must not break the garage UI or block a
        # baseline inspection. Report the problem and skip its calculations.
        result = what_if_trials(
            latest["setup"], vehicle_parameters=None, **args
        )
        warning = "Vehicle model rejected: " + str(exc)
    if warning:
        result["parameter_error"] = warning
        result["warnings"].append(warning)
    return result


def build_live_candidate():
    """Build the current legal candidate or baseline without requiring a stint.

    A local garage options profile is opt-in. Without one, the Build Setup
    mode still provides a complete baseline and tells the user what's missing.
    """
    if setup_plan.mode != "Build Setup" or not latest or not isinstance(latest.get("setup"), dict):
        return None
    if offline_document is None and (
        latest.get("fixed_session") or
        latest.get("tech", {}).get("status") == "failed"
    ):
        return None
    if offline_document is not None:
        report = build_from_export(
            offline_document, goal=ui.engineering_goal.get(), session_type="race",
            options=(), open_setup=False,
        )
        if report["car_supported"]:
            report["status"] = "offline_baseline_loaded"
        report["engineering"] = build_engineering_preview()
        return report
    profile_file = ROOT / "garage_legal_options.json"
    profile = load_runtime_profile(
        profile_file, runtime_id=calibration_runtime_id,
        snapshot=live_garage_snapshot()
    )
    telemetry = latest.get("telemetry") or {}
    findings, _ = corner_analyzer.findings()
    result = current_session_plan(
        latest["setup"], car=latest.get("car_path") or latest.get("car"),
        track=latest.get("track"), session_num=telemetry.get("SessionNum"),
        goal=ui.engineering_goal.get(), session_type="race", profile=profile,
        findings=findings,
        in_garage=telemetry.get("IsOnTrack") is not True,
    )
    result["engineering"] = build_engineering_preview()
    return result


def refresh_setup(*_args):
    name = latest.get("car") if latest else None
    current_track = latest.get("track", "Not connected") if latest else "Not connected"
    live_findings, _ = corner_analyzer.findings()
    findings = setup_plan.findings(live_findings)
    groups = offline_replay_rows(
        setup_plan.rows(latest.get("setup") if latest else None, live_findings)
    )
    builder = build_live_candidate()
    if builder and builder.get("changes"):
        for change in builder["changes"]:
            for section in groups.values():
                for row in section:
                    if tuple(row["path"]) == tuple(change["path"]):
                        row["suggested"] = change["proposed"]
                        row["reason"] = (
                            "User-attested adjacent garage option; conditional test only. "
                            + change["reason"] + " Compare real laps before keeping."
                        )
                        row["provisional"] = True
    trial = current_calibrated_trial()
    if trial:
        for change in trial["garage_changes"]:
            for section in groups.values():
                for row in section:
                    if tuple(row["path"]) == tuple(change["path"]):
                        row["suggested"] = change["test"]
                        row["reason"] = (
                            "USER-ATTESTED LIVE GARAGE 1-CLICK TRIAL — " +
                            trial["why"] + " Cause unproven; no automatic application."
                        )
                        row["provisional"] = True
    groups = annotate_actionable_rows(groups, active_gr86_trial())
    ui.update_recommendation(findings, name, current_track, groups)
    if trial:
        paths = [" › ".join(x["path"]) for x in trial["garage_changes"]]
        copies = [
            x["old"] + "  →  " + x["test"]
            for x in trial["garage_changes"]
        ]
        ui.garage_guide_title.configure(
            text="CALIBRATED ONE-STEP EXPERIMENT — " + trial["family"]
        )
        ui.garage_guide_path.configure(
            text="VERIFIED PATH(S) IN IRACING GARAGE\n" + "\n".join(paths)
        )
        ui.garage_guide_values.configure(
            text="USER-ATTESTED CURRENT → TEST\n" + "\n".join(copies)
        )
        ui.garage_guide_steps.configure(
            text="1. Save existing setup.\n\n"
                 "2. Recheck each exact option in the current live garage.\n\n"
                 "3. Apply this conditional trial manually.\n\n"
                 "4. Recheck coupled readouts and compare clean laps.\n\n"
                 "This is not a proven cause or predicted lap-time gain."
        )
    # The primary garage guide must use the first ranked ACTUAL IBT topic,
    # rather than whichever grouped garage section happens to render first.
    if offline_document and offline_replay_data:
        candidate = next((item for item in offline_replay_data.get("garage_review", ())
                          if item.get("garage_field_exists")), None)
        if candidate:
            ui.garage_guide_title.configure(
                text=candidate["topic"] + " — PRELIMINARY IBT REVIEW"
            )
            ui.garage_guide_path.configure(
                text="IRACING GARAGE LOCATION\n" +
                "  ›  ".join(candidate["garage_path"])
            )
            ui.garage_guide_values.configure(
                text="CURRENT   " + str(candidate["current_value"]) +
                "\nSUGGESTED   Inspect only — not a legal click"
            )
            ui.garage_guide_steps.configure(
                text="Observed on " + str(candidate["votes"]) + "/" +
                str(candidate["observed_laps"]) + " clean recorded laps.\n\n" +
                candidate["experimental_direction"] + ".\n\n" +
                "NOT YET A VERIFIED HANDLING CAUSE OR LEGAL NUMERIC SETTING."
            )
    if active_gr86_trial() and not (
            latest.get("tech", {}).get("status") == "failed" or
            latest.get("fixed_session")):
        show_actionable_trial(active_gr86_trial())
    ui.plan_status.configure(text=setup_plan.note)
    ui.next_setup_button.configure(
        state="normal" if (
            not setup_plan.garage_active
            and not setup_plan.pending_new_laps
            and (setup_plan.pinned_findings or setup_plan.available(live_findings))
        ) else "disabled"
    )
    refresh_garage_sheet()
    refresh_setup_results()
    notes = [
        "GARAGE / SETUP ENGINEER",
        "Mode: " + setup_plan.mode,
        "Car: " + verified_car((latest.get("car_path") or name) if latest else name),
        "Track: " + str(current_track),
        "",
        "Save baseline before making setup changes.",
        "Test one proposed change at a time with several clean laps.",
        "iRacing's current values appear only if exposed by the SDK.",
    ]
    show_text(setup_text, "\n".join(notes))


def refresh_driver_analysis():
    findings, _ = corner_analyzer.findings()
    report = driver_report(
        analyzer.recent,
        position_analyzer.laps,
        findings,
        car=latest.get("car") if latest else None,
        track=latest.get("track") if latest else None,
    )
    show_text(driver_text, report)


def refresh_track_guide():
    findings, _ = corner_analyzer.findings()
    pct = latest.get("telemetry", {}).get("LapDistPct") if latest else None
    data = guide_data(
        track_metadata,
        track_split_info,
        position_analyzer.laps,
        findings,
        live_pct=pct,
    )
    ui.render_track_guide(data, guide_report(data))


def next_setup_suggestion():
    live_findings, _ = corner_analyzer.findings()
    if setup_plan.skip_current(live_findings, latest.get("setup") if latest else None):
        persist_setup_reviews()
        refresh_setup()
        refresh_smart_advisor()


ui.next_setup_button.configure(command=next_setup_suggestion)


def refresh_smart_advisor():
    name = latest.get("car") if latest else None
    findings, evidence_note = corner_analyzer.findings()
    selected = setup_plan.findings(findings)
    lines = [
        "SETUP ENGINEER — EXPERIMENT QUEUE",
        "Car: " + verified_car((latest.get("car_path") or name) if latest else name),
        "Track: " + str(latest.get("track", "Not connected") if latest else "Not connected"),
        "",
        "LIVE ANALYSIS",
        live_coaching_status(
            latest.get("car_path") or name if latest else None,
            latest.get("telemetry") if latest else {},
            corner_analyzer, setup_plan
        ),
        "",
        "NEXT ACTION",
        setup_plan.note,
        "Mode: " + setup_plan.mode,
        "",
        "CAR DYNAMICS",
        f"{len(dynamics_analyzer.samples)} on-track samples; open Car Dynamics for suspension, wheel speed and G-force measurements.",
        "",
        "GARAGE CHANGES DETECTED",
        setup_tracker.report(),
        "",
        "CURRENT PRIORITY",
    ]
    if selected:
        item = selected[0]
        if len(selected) > 1:
            lines.append(
                "Other evidence-backed investigations: " +
                ", ".join(str(x.get("setting", "unknown")) for x in selected[1:5])
            )
        lines.extend([
            str(item["setting"]) + " • near " + f"{item['pct']:.1f}%" + " lap",
            str(item.get("signal", "Repeatable observation")),
            str(item.get("action", "Review this adjustment before a trial.")),
            "",
            "Avoid simultaneous changes; compare matched clean laps.",
        ])
    else:
        lines.append(evidence_note or "No new telemetry-supported change available.")
    remaining = setup_plan.available(findings)
    lines.extend([
        "", "QUEUE",
        f"Other unreviewed setup areas: {max(0, len({item.get('setting') for item in remaining}) - (1 if selected else 0))}",
        f"Reviewed this session: {len(setup_plan.reviewed_settings)}",
        f"Local review history: {len(setup_plan.review_history)} event(s) (not proof of pace improvement)",
        "Use Next supported suggestion to skip an experiment, or change",
        "a setting and complete two clean laps to review the next one.",
        "",
        "No automatic garage writes or guaranteed time gains.",
    ])
    show_text(advisor_text, "\n".join(lines))
    # These are the ACTUAL visible widgets on the current dashboard.
    # advisor_text above is a legacy compatibility sink and is hidden.
    live_status = live_coaching_status(
        latest.get("car_path") or name if latest else None,
        latest.get("telemetry") if latest else {},
        corner_analyzer, setup_plan,
    )
    ui.plan_status.configure(text=live_status + "\n" + setup_plan.note)
    if setup_plan.mode == "Build Setup" and latest and isinstance(latest.get("setup"), dict):
        builder = build_live_candidate()
        if builder:
            msg = (
                "OFFLINE BUILD ENGINE — " + builder["status"].replace("_", " ") +
                "\nCurrent baseline preserved: " +
                str(len(list(flatten_setup(builder["baseline"])))) +
                " garage fields; verified editable controls: " +
                str(builder["verified_controls"]) +
                "."
            )
            ui.plan_status.configure(text=live_status + "\n" + msg)
            if builder["changes"]:
                change = builder["changes"][0]
                ui.changes_value.configure(
                    text="LEGAL TEST CANDIDATE — " + " / ".join(change["path"]) +
                    "\nCURRENT " + change["current"] + "  →  PROPOSED " + change["proposed"]
                )
                ui.expected_value.configure(
                    text=change["reason"] + "\nOnly one controlled change; "
                    "test it in iRacing before accepting it as an improvement."
                )
            elif not selected:
                ui.changes_value.configure(
                    text="BASELINE READY — no unverified numerical changes. "
                    "To generate exact candidates, add current-session verified "
                    "garage control options."
                )
    # Recalculate immediately when the offline engineering goal changes.
    # This is a presentation-side change; no garage edits or SDK writes.
    if setup_plan.mode == "Build Setup" and offline_document is not None:
        ui.plan_status.configure(
            text=("GR86 OFFLINE DEVELOPMENT — brake bias fixed at 50%. "
                  if car_id(offline_document.get("car")) == "toyota_gr86" else "OFFLINE BASELINE — ") +
            ui.engineering_goal.get().title() +
            " engineering preview. No new driving required."
        )
    trial = current_calibrated_trial()
    if trial:
        changes = "; ".join(
            " › ".join(x["path"]) + ": " + x["old"] +
            " → " + x["test"] for x in trial["garage_changes"]
        )
        ui.goal_value.configure(
            text="USER-CONFIRMED SYMPTOM — calibration does not prove a fault"
        )
        ui.changes_value.configure(
            text="CONDITIONAL VERIFIED-CHOICE TEST\n" + changes
        )
        ui.expected_value.configure(
            text=trial["why"] +
            "\n\nUSER-ATTESTED LIVE GARAGE click and restore. "
            "One controlled trial only; recheck options, save a backup "
            "and compare matched clean laps. No predicted gain."
        )
    if not selected and not trial:
        ui.goal_value.configure(text=live_status)
        # Show real sensor calculations directly in the visible Setup Engineer
        # card, instead of asking the driver to navigate away while racing.
        measured, _ = dynamics_analyzer.observations()
        shocks = [
            metric for metric in measured
            if metric.get("metric") == "p95 shock velocity"
        ]
        if shocks:
            live_shocks = ", ".join(
                f"{metric['wheel']} {metric['value']:.3f} m/s"
                for metric in shocks[:4]
            )
            ui.expected_value.configure(
                text="LIVE SUSPENSION — p95 absolute shock speed\n" +
                live_shocks +
                "\nThese are measured velocities, not proof a damper "
                "should be stiffened or softened. Setup advice requires "
                "repeatable corner evidence and a verified garage control."
            )
    # The offline setup page shows actual mathematical relationships without
    # a fake simulation, invented legal settings, or any lap upload.
    if setup_plan.mode == "Build Setup" and offline_document is not None:
        report = build_live_candidate()
        engineer = report.get("engineering") if report else None
        if engineer:
            ui.goal_value.configure(
                text="OFFLINE SPRING / CHASSIS ENGINEERING\n"
                "Calculated from imported garage values; no driving required."
            )
            ui.expected_value.configure(
                text=readable_engineering_report(engineer)
            )
            trials = engineer["what_if_trials"]
            if trials:
                first = trials[0]
                changes = ", ".join(
                    " / ".join(item["path"]) + ": " + item["current"] +
                    " -> " + item["proposed"]
                    for item in first["changes"]
                )
                ui.changes_value.configure(
                    text="OFFLINE WHAT-IF ONLY — NOT VERIFIED IN LIVE GARAGE\n"
                    + first["topic"] + ": " + changes
                )
    if setup_plan.mode == "Build Setup" and offline_replay_data is not None:
        recorded = offline_replay_data
        ui.plan_status.configure(
            text="REPLAYING REAL iRacing .ibt — " +
            str(len(recorded["recording_full_laps"])) +
            " quality-gated complete laps from " + recorded["track"] +
            ".\n3-lap handling-evidence gate: " +
            ("SATISFIED" if recorded["meets_three_lap_gate"]
             else "NOT YET SATISFIED — preliminary only") +
            ".\nCar/track matched, but the IBT cannot prove the exact .sto in use."
        )
        times = ", ".join(
            "#" + str(lap["lap"]) + " " +
            f"{int(lap['duration_seconds']//60)}:"
            f"{lap['duration_seconds']%60:06.3f}"
            for lap in recorded["recording_full_laps"]
        )
        ui.goal_value.configure(
            text=("REAL RECORDED " +
                  ("GR86" if car_id(recorded["car"]) == "toyota_gr86" else "V8") +
                  " LAPS\n" + times +
                  "\nThese are recorded timing estimates, not simulated lap times.")
        )
        priorities = recorded.get("garage_review", [])
        if priorities:
            row = priorities[0]
            ui.changes_value.configure(
                text="POSSIBLE SETUP REVIEW — NOT A VERIFIED CHANGE\n" +
                " / ".join(row["garage_path"]) +
                "\nCURRENT: " + str(row["current_value"]) +
                "   SUGGESTED: INSPECT ONLY\n" +
                row["experimental_direction"]
            )
        else:
            ui.changes_value.configure(
                text="NO REPEATED HANDLING SIGNAL DETECTED. "
                "Current garage baseline remains unchanged."
            )
        if engineer:
            wide = recorded.get("multi_system_garage_review") or {}
            systems = wide.get("systems") or []
            tire = wide.get("post_run_tread_evidence") or {}
            extra = ""
            if systems:
                extra = (
                    "\n\nMULTI-SYSTEM CAR DATA: " +
                    str(wide.get("recognized_control_fields", 0)) +
                    " garage control fields across " +
                    str(wide.get("distinct_approachable_systems", 0)) +
                    " systems. Review: " +
                    ", ".join(x["system"] for x in systems[:8]) +
                    ". Open Results for full evidence and missing calibrations."
                )
            if "RightFront" in tire:
                rf = tire["RightFront"]
                extra += (
                    "\nRF after-run tread: inside minus outside " +
                    f"{rf['inside_minus_outside_c']:+.1f} C" +
                    "; inspect camber, toe and pressure, NOT a proven fault."
                )
            ui.expected_value.configure(
                text=readable_engineering_report(engineer) +
                "\nREAL IBT: " + str(len(recorded["corner_findings"])) +
                " measured recurring steering signals; " +
                str(len(recorded["eligible_investigations"])) +
                " promoted investigations. No exact garage values approved." +
                extra
            )


    # Prominent automatic tech evaluation, without inventing the failed
    # component or a minimum ride-height rule.
    if latest and ir.is_initialized and ir.is_connected:
        tech_status = latest.get("tech", {})
        tech_message = readable_tech(tech_status)
        if latest.get("fixed_session"):
            tech_message += (
                "\nFIXED SETUP SESSION: Race Engineer will not prescribe "
                "garage adjustments in this session."
            )
        ui.plan_status.configure(
            text=ui.plan_status.cget("text") + "\n\n" + tech_message)
        if tech_status.get("status") == "failed":
            rollback = tech_status.get("rollback_group") or []
            if rollback:
                restored = [
                    "  ›  ".join(x["path"]) + "\n" +
                    "  CURRENT  " + x["current"] +
                    "  →  RESTORE  " + x["previous_passing"]
                    for x in rollback
                ]
                ui.changes_value.configure(
                    text="FAILED TECH — TRY EXACT PREVIOUS TECH-PASS VALUE\n\n" +
                    "\n\n".join(restored))
                ui.garage_guide_title.configure(text="FAILED TECH — CONTROLLED REVERSION")
                ui.garage_guide_path.configure(
                    text="IRACING GARAGE LOCATION\n" +
                    "\n".join("  ›  ".join(x["path"]) for x in rollback))
                ui.garage_guide_values.configure(
                    text="\n".join(x["current"] + " → " +
                        x["previous_passing"] for x in rollback))
                ui.garage_guide_steps.configure(
                    text="These values were seen when the same-session setup "
                    "previously reported passing tech.\n\n"
                    "1. Save the failed setup first.\n\n"
                    "2. Restore the listed value(s) in iRacing and Apply.\n\n"
                    "3. Confirm that iRacing reports PASSED TECH.\n\n"
                    "This does not prove which setting caused the failure."
                )
            else:
                ui.changes_value.configure(
                    text="SETUP TRIAL BLOCKED — iRacing reports FAILED TECH. "
                    "Restore the most recent known passing saved setup and recheck "
                    "technical inspection before making performance changes.")
    elif (offline_document is not None and
          isinstance(offline_comparison_plan, dict) and
          offline_comparison_plan.get("trials")):
        first = offline_comparison_plan["trials"][0]
        changes = [
            " / ".join(x["path"]) + " : " +
            x["one_click"]["instruction"]
            for x in first["changes"]
        ]
        ui.goal_value.configure(
            text="GR86 GARAGE TRIAL — " + first["system"] + " / " + first["axle"]
        )
        ui.changes_value.configure(
            text="TEST 1 CLICK TOWARD OBSERVED SETUP\n" +
            "\n".join(changes))
        ui.expected_value.configure(
            text=first["hypothesis"] +
            "\n\nThe comparison confirms the two saved values, "
            "not the number of legal steps between them. "
            "Save a copy, change only the proposed control group, "
            "press Apply, and confirm the value and tech status. "
            "Race Engineer will learn the applied values automatically in live sessions."
        )
        ui.garage_guide_title.configure(
            text="ONE-CLICK TEST — " + first["system"])
        ui.garage_guide_path.configure(
            text="IRACING GARAGE LOCATION\n" +
            "\n".join("  ›  ".join(x["path"]) for x in first["changes"]))
        ui.garage_guide_values.configure(
            text="\n".join(x["current"] + " → " +
                (x["one_click"]["target"] or "next value not yet verified")
                + " (" + str(x["one_click"]["direction"] or "unknown") + " 1)"
                for x in first["changes"]))
        ui.garage_guide_steps.configure(
            text="1. This is an experiment, not a confirmed handling fix.\n\n"
            "2. Make only the indicated click in the iRacing garage.\n\n"
            "3. Apply and verify the actual displayed value and technical inspection.\n\n"
            "4. Drive clean comparison laps or revert if behavior worsens."
        )
        ui.plan_status.configure(
            text="GR86 A/B EXPERIMENT — " + str(offline_comparison_plan["trial_count"]) +
            " observed trial groups. The Garage Setup table now shows "
            "the COMPARED .htm values (the current experiment baseline).")

    # Always run the same final rendering path in offline and live sessions.
    # Previously the live branch showed inspect-only guidance, and the
    # offline comparison branch never ran while iRacing was connected.
    active = active_gr86_trial()
    if active and not latest.get("fixed_session") and (
            latest.get("tech", {}).get("status") != "failed"):
        show_actionable_trial(active)
    elif (offline_document is None and ir.is_initialized and ir.is_connected
          and car_id(latest.get("car_path") or latest.get("car")) == "toyota_gr86"
          and not latest.get("fixed_session")
          and latest.get("tech", {}).get("status") != "failed"):
        # Don't advertise 'inspect spring perch' as if it were a complete
        # recommendation when there is no observed alternative at all.
        ui.changes_value.configure(
            text="NO SAVED NUMERIC REFERENCE YET — "
            "Import and compare two GR86 .htm exports once while offline. "
            "Race Engineer will keep those observed options for live sessions.")
        ui.expected_value.configure(
            text="The simulator supplies current garage values, but not "
            "a universal option list. A saved GR86 comparison or a previously "
            "observed live garage value is needed for a grounded click test."
        )

    # Pace is a training reference, NOT a handling/suspension diagnosis.
    if latest and car_id(latest.get("car_path") or latest.get("car")):
        best = min((x["time"] for x in analyzer.recent
                    if isinstance(x, dict) and isinstance(x.get("time"), (int,float))),
                   default=None)
        context = pace_benchmarks.compare(
            car_id=car_id(latest.get("car_path") or latest.get("car")),
            track_id=latest.get("track_path") or latest.get("track") or "",
            driver_best=best,
            sim_build=latest.get("sim_build") or "",
            ruleset=latest.get("sim_ruleset") or "",
        )
        ui.pace_value.configure(text=readable_pace(context))
    else:
        ui.pace_value.configure(
            text="PACE TARGETS — Connect iRacing or import a GR86 setup "
                 "to select a car and exact track layout.")

def admin_scan():
    """Explicit local-only scan; also works with iRacing disconnected."""
    global admin_inventory
    try:
        admin_inventory = scan_iracing_data(
            iracing_root=admin_iracing_folder, local_data_root=ROOT)
    except (OSError, ValueError) as error:
        ui.render_admin_data("Unable to scan the selected data folder: " + str(error))
        return None
    connected = ir.is_initialized and ir.is_connected
    ui.render_admin_data(human_admin_report(admin_inventory, latest, connected))
    return admin_inventory


def admin_choose_folder():
    global admin_iracing_folder
    folder = filedialog.askdirectory(
        title="Choose the iRacing Documents folder containing telemetry and setups")
    if folder:
        admin_iracing_folder = Path(folder)
        admin_scan()


def admin_collect_latest():
    """One-click user-initiated import of matching supported-car data.

    Does not access private cloud accounts, decode .sto, modify garages,
    or open unfinished disk telemetry. Only the user's scanned folder.
    """
    global latest, offline_document, offline_replay_data, garage_sheet_identity
    results = admin_scan()
    if results is None:
        return
    if ir.is_initialized and ir.is_connected:
        ui.render_admin_data(
            human_admin_report(results, latest, True) +
            "\n\nLive SDK connected: setup values are already available. "
            "Exit the car and disconnect before replaying finished IBT files."
        )
        return
    notes = []
    if offline_document is None:
        for entry in results["inventory"]:
            if entry["kind"] != "garage_html" or entry["size_bytes"] > 2_000_000:
                continue
            try:
                document = parse_export(Path(entry["path"]).read_bytes())
            except (OSError, UnicodeError, ValueError):
                continue
            if car_id(document.get("car")) is None:
                continue
            offline_document = document
            latest = {
                "car": document["car"], "car_path": document["car"],
                "track": document["track"], "setup": document["setup"],
                "telemetry": {}, "available_variables": [],
            }
            setup_plan.reset_identity((document["car"], document["track"], "offline"))
            setup_plan.set_mode("Build Setup")
            ui.setup_approach.set("Build Setup")
            garage_sheet_identity = None
            notes.append("Imported " + KNOWN_CARS[car_id(document["car"])] + " garage HTML for " + document["track"] + ".")
            break
    if offline_document is None:
        notes.append(
            "No supported garage .htm found. Use Import .htm Setup "
            "or choose the folder where you saved the export."
        )
    else:
        accepted = False
        for entry in results["inventory"]:
            if (entry["kind"] != "recording" or not entry["ready_for_analysis"]
                    or not 144 <= entry["size_bytes"] <= 300_000_000):
                continue
            try:
                report = analyze_ibt_file(entry["path"], setup_document=offline_document)
            except (OSError, ValueError, TypeError, KeyError):
                continue
            offline_replay_data = report
            garage_sheet_identity = None
            notes.append(
                "Replayed matching finished IBT: " +
                str(len(report.get("recording_full_laps", []))) + " full lap(s)."
            )
            accepted = True
            break
        if not accepted:
            notes.append(
                "No completed matching car/track .ibt found. "
                "Press Alt+L in iRacing, drive a stint, then exit the car."
            )
    refresh_setup()
    refresh_smart_advisor()
    refresh_setup_results()
    if offline_document is not None:
        ui.show_page("Setup Engineer")
        ui.show_sheet("Recommendations" if offline_replay_data else "Garage Setup")
    status.configure(text="Local Admin collection completed", fg="#86efac")
    ui.render_admin_data(
        human_admin_report(results, latest, False) +
        "\n\nCOLLECTION RESULT\n" + "\n".join(notes)
    )


def admin_export_report():
    inventory = admin_inventory or admin_scan()
    if not inventory:
        return
    file = filedialog.asksaveasfilename(
        title="Export redacted diagnostics", initialfile="RaceEngineer-Data-Readiness.json",
        defaultextension=".json", filetypes=[("JSON report", "*.json")]
    )
    if not file:
        return
    try:
        redacted = public_diagnostics(
            inventory, {"latest": latest, "connected": (
                ir.is_initialized and ir.is_connected)}
        )
        Path(file).write_text(json.dumps(redacted, indent=2) + "\n", encoding="utf-8")
    except (OSError, TypeError, ValueError) as error:
        messagebox.showerror("Cannot export diagnostics", str(error))
        return
    messagebox.showinfo(
        "Diagnostic report saved",
        "Saved a redacted, local JSON report. No raw telemetry, "
        "usernames, full file paths or .sto bytes were included."
    )


ui.set_admin_callbacks(
    scan=admin_scan, collect=admin_collect_latest,
    choose_folder=admin_choose_folder, export=admin_export_report,
)


def on_live_calibration_saved(_profile):
    # The SDK remains authoritative; the app never changes the garage.
    global garage_sheet_identity
    garage_sheet_identity = None
    refresh_setup()
    refresh_smart_advisor()


def on_live_calibration_trial(report):
    global live_calibrated_trial, garage_sheet_identity
    selected = (report.get("numeric_trials") or ())
    if selected:
        live = live_garage_snapshot()
        live_calibrated_trial = {
            "identity": (car_id(live.get("car")),
                         calibration_norm(live.get("track")),
                         live.get("session_num")),
            "trial": selected[0],
        }
    else:
        live_calibrated_trial = None
    garage_sheet_identity = None
    refresh_setup()
    refresh_smart_advisor()


def open_live_calibration():
    CalibrationWizard(
        app, snapshot_provider=live_garage_snapshot,
        profile_path=ROOT / "garage_legal_options.json",
        runtime_id=calibration_runtime_id,
        on_save=on_live_calibration_saved,
        on_trial=on_live_calibration_trial,
        display_unit_system=current_units(),
    )


ui.set_garage_calibration_callback(open_live_calibration)


ui.set_engineering_goal_callback(
    lambda _goal: (refresh_setup(), refresh_smart_advisor())
)


def update_handling_symptom():
    """One handling description, no garage calibration task."""
    global garage_sheet_identity
    garage_sheet_identity = None
    refresh_setup()
    refresh_smart_advisor()
    refresh_setup_results()


ui.on_handling_symptom_change = update_handling_symptom


def open_team_pace():
    current = car_id(latest.get("car_path") or latest.get("car")) if latest else None
    exact_track = (latest.get("track_path") or latest.get("track") or "") if latest else ""
    best = min((x["time"] for x in analyzer.recent
                if isinstance(x,dict) and isinstance(x.get("time"),(int,float))),
               default=None)
    open_team_pace_dialog(
        app, pace_benchmarks, car_id=current, track_id=exact_track,
        driver_best=best, ruleset=latest.get("sim_ruleset") or "",
        sim_build=latest.get("sim_build") or "",
        on_change=lambda: (refresh_smart_advisor(), refresh_setup_results())
    )


ui.on_team_pace = open_team_pace

ttk.Button(bar, text="Refresh Analysis", command=lambda: (
    refresh_setup(), refresh_smart_advisor(), refresh_driver_analysis(), refresh_track_guide()
)).pack(side="left", padx=5)
refresh_setup()
refresh_smart_advisor()
refresh_dynamics()
refresh_setup_results()
refresh_driver_analysis()
refresh_track_guide()
refresh_diagnostics()


def tick():
    global latest, last_commit, last_try, count, track_metadata, track_split_info, offline_document, offline_replay_data, offline_sqlite_report, garage_sheet_identity
    global experiment_before, experiment_after, experiment_changes, live_calibrated_trial
    global latest_linked_comparison, offline_comparison_text, offline_comparison_plan, offline_comparison_document
    now = time.monotonic()
    try:
        if not ir.is_initialized or not ir.is_connected:
            if now - last_try > 2:
                last_try = now
                ir.shutdown()
                ir.startup()
        if ir.is_initialized and ir.is_connected:
            if offline_document is not None:
                offline_document = None
                offline_replay_data = None
                offline_comparison_text = None
                offline_comparison_plan = None
                offline_comparison_document = None
                garage_sheet_identity = None
            if offline_sqlite_report is not None:
                offline_sqlite_report = None
            ir.freeze_var_buffer_latest()
            try:
                driver_info = read("DriverInfo") or {}
                weekend_info = read("WeekendInfo") or {}
                split_info = read("SplitTimeInfo")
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
            track_metadata = weekend_info
            track_split_info = split_info
            status.configure(text="Connected to iRacing", fg="#86efac")
            ui.sidebar_session.configure(text=f"{name}\n{location}\nLive session connected")
            car.configure(text="Car: " + name)
            track.configure(text="Track: " + location)
            refresh_live_header(vals)
            dynamics_analyzer.sample(name, location, vals, latest["available_variables"])
            # The SDK's CarPath is the stable vehicle identifier; the display
            # name can differ from the internal 2014 V8 car name.
            setup_car = driver.get("CarPath") or name
            # Use iRacing's actual track/layout path for automatic setup
            # identity. Display name alone may omit the circuit configuration.
            track_path = weekend_info.get("TrackName") or location
            sim_build = (weekend_info.get("BuildVersion") or
                         driver_info.get("DriverCarVersion") or "")
            sim_ruleset = str(weekend_info.get("DCRuleSet") or "default")
            fixed_session = weekend_info.get("WeekendOptions") or {}
            session_fixed = fixed_session.get("IsFixedSetup") in (True, 1)
            identity = (setup_car, location, vals.get("SessionNum"))
            if setup_plan.identity != identity:
                experiment_before, experiment_after, experiment_changes = [], [], ()
                live_calibrated_trial = None
                latest_linked_comparison = None
            setup_plan.reset_identity(identity)
            # Prefer explicit garage visibility; never confuse driving in
            # pit lane with being inside the garage.
            visible = vals.get("IsGarageVisible")
            in_garage = (
                visible is True or
                (visible is None and vals.get("IsOnTrack") is False
                 and vals.get("OnPitRoad") is not True)
            )
            old_tech = tech_monitor.last_status.get("status")
            latest["tech"] = tech_monitor.observe(
                driver_info=driver_info, car=setup_car, track=track_path,
                session=vals.get("SessionNum"), setup=latest["setup"],
                version=sim_build, ruleset=sim_ruleset,
            )
            if latest["tech"]["status"] != old_tech:
                garage_sheet_identity = None
            latest["fixed_session"] = session_fixed
            latest["track_path"] = track_path
            latest["sim_build"] = sim_build
            latest["sim_ruleset"] = sim_ruleset
            if latest["tech"]["status"] == "failed":
                status.configure(
                    text="FAILED TECH — check iRacing garage before driving",
                    fg="#fca5a5",
                )
            try:
                passive = garage_ai.observe(
                    car=setup_car, track=track_path, session=vals.get("SessionNum"),
                    build=sim_build, ruleset=sim_ruleset,
                    setup=latest["setup"], in_garage=in_garage,
                )
                if passive.get("changes"):
                    garage_sheet_identity = None
            except OSError:
                # Disk issues should not interrupt live telemetry.
                pass
            before_findings, _ = corner_analyzer.findings()
            if in_garage:
                setup_plan.enter_garage(before_findings, latest["setup"])
            setup_changed = setup_tracker.sample(
                setup_car, location, vals.get("SessionNum"), latest["setup"]
            )
            if setup_changed:
                # Any real setup edit invalidates the previous test suggestion:
                # the exact pre-trial baseline is no longer current.
                live_calibrated_trial = None
                # Save exact before/after CarSetup readings to the local DB.
                # These are observed SDK values, not proof of a legal garage
                # click or any lap-time improvement.
                archive_change(
                    db, car=setup_car, track=location,
                    session=vals.get("SessionNum"),
                    revision=setup_tracker.revision,
                    changes=setup_tracker.changes,
                )
                db.commit()
                experiment_before = list(analyzer.recent)
                experiment_after = []
                experiment_changes = setup_tracker.changes
                # Display and pin the plan first. Garage changes can occur before
                # the driver has had time to read or apply the suggested settings.
                setup_plan.applied_change(setup_tracker.changes)
                persist_setup_reviews()
                dynamics_analyzer.reset()
                if not in_garage:
                    corner_analyzer.new_setup_baseline()
                    analyzer.reset()
                    analyzer.recent.clear()
                    position_analyzer.reset()
                    position_analyzer.laps.clear()
                refresh_setup()
                refresh_smart_advisor()
            if not in_garage and setup_plan.garage_active:
                if setup_plan.leave_garage():
                    corner_analyzer.new_setup_baseline()
                    analyzer.reset()
                    analyzer.recent.clear()
                    position_analyzer.reset()
                    position_analyzer.laps.clear()
                refresh_setup()
                refresh_smart_advisor()
            elif in_garage and setup_plan.pinned_findings:
                # Keep pinned Current -> Suggested rows visible throughout pit work.
                refresh_garage_sheet()
            # The applied setup must remain identical from start to finish
            # of a completed lap before its summary may join an A/B test.
            lap_evidence.sample(
                car=setup_car, track=track_path, session=vals.get("SessionNum"),
                build=sim_build, ruleset=sim_ruleset,
                setup=latest["setup"], telemetry=vals,
                tech_status=latest["tech"]["status"],
            )
            corner_completed = corner_analyzer.sample(name, location, vals)
            if corner_completed and not in_garage and not setup_plan.pending_new_laps:
                new_findings, _ = corner_analyzer.findings()
                # Automatically pin supported findings during the live stint.
                # One session is enough: the driver never has to export files
                # or repeatedly return to the garage to request analysis.
                setup_plan.capture(new_findings, latest["setup"])
            completed_lap = analyzer.sample(name, location, vals)
            completed_position_lap = position_analyzer.sample(name, location, vals, split_info)
            if corner_completed:
                refresh_setup()
                refresh_smart_advisor()
                refresh_driver_analysis()
                refresh_track_guide()
            if completed_position_lap:
                refresh_setup()
                refresh_smart_advisor()
                refresh_driver_analysis()
                refresh_track_guide()
            if completed_lap:
                evidence = lap_evidence.finalize(completed_lap["lap"])
                if record_completed_lap(db, evidence=evidence, summary=completed_lap):
                    latest_linked_comparison = linked_results(
                        db, car=setup_car, track=track_path,
                        session=vals.get("SessionNum"), build=sim_build,
                        ruleset=sim_ruleset,
                    )
                if experiment_changes:
                    experiment_after.append(completed_lap)
                if setup_plan.pending_new_laps:
                    new_findings, _ = corner_analyzer.findings()
                    setup_plan.refresh_after_laps(
                        new_findings, latest["setup"],
                        setup_plan.clean_laps_since_change + 1,
                    )
                db.execute(
                    "INSERT INTO laps VALUES (?, ?, ?, ?)",
                    (time.time(), name, location, json.dumps(completed_lap)),
                )
                db.commit()
                refresh_setup()
                refresh_smart_advisor()
                refresh_driver_analysis()
                refresh_track_guide()
                refresh_setup_results()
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
            track_metadata = {}
            track_split_info = None
            analyzer.reset()
            position_analyzer.reset()
            corner_analyzer.reset()
            status.configure(
                text=("Actual recorded IBT replay: " +
                      str(len(offline_replay_data["recording_full_laps"])) +
                      " full laps") if offline_replay_data else
                     "Offline garage baseline loaded" if offline_document
                     else "Waiting for iRacing...",
                fg="#86efac" if offline_document else "#c084fc",
            )
            ui.sidebar_session.configure(
                text=("Offline setup\n" + str(latest.get("track", "")))
                if offline_document else "Waiting for iRacing\nTelemetry is local"
            )
            car.configure(text="Car: " + str(latest.get("car", "—"))
                          if offline_document else "Car: —")
            track.configure(text="Track: " + str(latest.get("track", "—"))
                            if offline_document else "Track: —")
            metrics.configure(text="")
            controls.configure(text="")
        info.configure(text=f'Local recording: {"ON" if record else "OFF"} | {count} samples • Team sync disabled')
    except Exception as exc:
        status.configure(text="Connection error: " + str(exc), fg="#fca5a5")
    if not hasattr(tick, "_last_ui") or now - tick._last_ui > 0.5:
        refresh_diagnostics()
        if latest:
            refresh_garage_sheet()
            if ui.frames["Setup Engineer"].winfo_manager():
                # Update live progress while the car is on track, not only at
                # lap boundaries. The current UI structure is unchanged.
                refresh_smart_advisor()
                if setup_plan.pinned_findings:
                    refresh_setup()
        if ui.frames["Car Dynamics"].winfo_manager() or (ui.mode == "Evidence" and ui.frames["Setup Engineer"].winfo_manager()):
            refresh_dynamics()
        if ui.frames["Track Guide"].winfo_manager():
            refresh_track_guide()
        tick._last_ui = now
    # Sample the SDK up to 20 Hz. UI rendering stays throttled to 2 Hz.
    app.after(50, tick)


def close():
    db.commit()
    db.close()
    ir.shutdown()
    app.destroy()


app.protocol("WM_DELETE_WINDOW", close)
if os.environ.get("RACE_ENGINEER_UI_SMOKE") == "1":
    # Exercise the real GUI, its page navigation, and a representative sheet
    # before building the executable on the Windows CI worker.
    def _ui_smoke():
        try:
            ui.show_page("Admin / Data")
            ui.admin_scan_button.invoke()
            assert "LOCAL DATA COLLECTION" in ui.admin_data_text.get("1.0", "end"), (
                "Admin data collection page did not run the local file scanner"
            )
            ui.show_page("Settings")
            ui.units.set("US")
            ui._units_changed()
            ui.units.set("Metric")
            ui._units_changed()
            ui.show_page("Track Guide")
            refresh_track_guide()
            ui.show_page("Driver Analysis")
            refresh_driver_analysis()
            ui.show_page("Lap Analysis")
            ui.show_page("Setup Engineer")
            ui.show_sheet("Evidence")
            refresh_dynamics()
            ui.setup_approach.set("Fine Tuning")
            ui._setup_mode_changed()
            ui.setup_approach.set("Build Setup")
            ui._setup_mode_changed()
            ui.show_sheet("Garage Setup")
            ui.show_sheet("Results")
            refresh_setup_results()
            ui.show_sheet("Recommendations")
            refresh_smart_advisor()
            assert ui.plan_status.cget("text"), "Live setup status is not visible"
            assert ui.goal_value.cget("text"), "Live coaching card is empty"
            refresh_garage_sheet(force=True)
            # Test the real Import .htm button on Windows without opening a
            # native file dialog or depending on the user's local iRacing files.
            import tempfile
            synthetic = (
                '<html><head><meta name="GENERATOR" content="iRacing.com Simulator">'
                '</head><body>'
                '<h2>iRacing.com Motorsport Simulations<br>\n'
                'v8supercars holden2014 setup: smoke<br>\ntrack: roadatlanta full</h2>'
                '<h2><u>LEFT FRONT:</u></h2>Cold pressure:<u>20.5 psi</u><br>'
                '<h2><u>RIGHT FRONT:</u></h2>Cold pressure:<u>20.5 psi</u><br>'
                '<h2><u>FRONT:</u></h2>Brake pressure bias:<u>53.9%</u><br>'
                '<h2><u>LEFT FRONT:</u></h2>Spring rate:<u>743 lbs/in</u><br>'
                '<h2><u>RIGHT FRONT:</u></h2>Spring rate:<u>743 lbs/in</u><br>'
                '<h2><u>REAR:</u></h2>Wing setting:<u>22.5 deg</u><br>'
                '</body></html>'
            )
            with tempfile.TemporaryDirectory() as testdir:
                testfile = Path(testdir) / "test-baseline.htm"
                testfile.write_text(synthetic, encoding="utf-8")
                choose = filedialog.askopenfilename
                filedialog.askopenfilename = lambda **_kwargs: str(testfile)
                try:
                    ui.import_setup_button.invoke()
                finally:
                    filedialog.askopenfilename = choose
                assert offline_document is not None, "Offline import was not activated"
                assert latest.get("setup", {}).get("Chassis", {}).get(
                    "LeftFront", {}
                ).get("SpringRate") == "743 lbs/in", "Imported spring rate missing"
                assert "garage values" in ui.setup_sheet_status.cget("text"), (
                    "Imported garage fields were not shown"
                )
                save = filedialog.asksaveasfilename
                auditfile = Path(testdir) / "garage-audit.json"
                filedialog.asksaveasfilename = lambda **_kwargs: str(auditfile)
                notify = messagebox.showinfo
                messagebox.showinfo = lambda *_args, **_kwargs: None
                try:
                    ui.export_audit_button.invoke()
                finally:
                    filedialog.asksaveasfilename = save
                    messagebox.showinfo = notify
                data = json.loads(auditfile.read_text("utf-8"))
                assert data["review_draft"]["verified_current_session"] is False
                assert data["catalog"]["car_id"] == "holden_vf_2014"
                assert data["catalog"]["field_count"] >= 3
                ui.engineering_goal.set("stable")
                ui._engineering_goal_changed()
                assert "Goal: stable" in ui.expected_value.cget("text"), (
                    "Changing the goal did not refresh the offline engineering engine"
                )
                ui.engineering_goal.set("balanced")
                ui._engineering_goal_changed()
                # Drivers do not have to run the click-and-restore wizard.
                assert hasattr(ui, "sqlite_import_button")
                assert not hasattr(ui, "calibrate_garage_button")
                assert garage_ai.summary()["verified_legal_limits"] == 0
                assert "engineering_preview" in data, "Engineering metrics were not exported"
                assert data["engineering_preview"]["safe_to_apply_without_live_validation"] is False
                assert "OFFLINE V8 ENGINEERING PREVIEW" in ui.expected_value.cget("text"), (
                    "The visible Build Setup UI omitted offline physics calculations"
                )
                # Exercise new GR86-specific import, fixed brake bias and
                # a real comparison UI action with synthetic fixture values.
                gr86 = synthetic.replace("v8supercars holden2014", "toyotagr86")
                gr86 = gr86.replace("53.9%", "50.0%")
                gr86 = gr86.replace(
                    "Spring rate:<u>743 lbs/in</u><br>",
                    "Spring rate:<u>743 lbs/in</u><br>"
                    "Bump stiffness:<u>+5 clicks</u><br>")
                testfile.write_text(gr86, encoding="utf-8")
                nextfile = Path(testdir) / "test-gr86-next.htm"
                nextfile.write_text(gr86.replace("743 lbs/in", "790 lbs/in"), encoding="utf-8")
                filedialog.askopenfilename = lambda **_kwargs: str(testfile)
                try:
                    ui.import_setup_button.invoke()
                finally:
                    filedialog.askopenfilename = choose
                assert car_id(offline_document["car"]) == "toyota_gr86"
                assert "GR86" in ui.goal_value.cget("text") or "GR86" in ui.plan_status.cget("text")
                filedialog.askopenfilename = lambda **_kwargs: str(nextfile)
                try:
                    ui.compare_setup_button.invoke()
                finally:
                    filedialog.askopenfilename = choose
                assert "OFFLINE GARAGE COMPARISON" in ui.results_text.get("1.0", "end")
                assert "GR86 brake bias is fixed at 50%" in ui.results_text.get("1.0", "end")
                assert "NEXT TEST" in ui.results_text.get("1.0", "end"), (
                    "Observed-value click guidance missing in actual Results UI"
                )
                assert "TEST ONE GARAGE CHANGE GROUP" in ui.changes_value.cget("text"), (
                    "Concrete GR86 one-click trial missing on Recommendations screen"
                )
                assert "ONE-CLICK TEST" in ui.garage_guide_title.cget("text"), (
                    "Garage location/value guide did not show the click trial"
                )
                assert latest["setup"]["Chassis"]["LeftFront"]["SpringRate"] == "790 lbs/in", (
                    "Garage Setup was left on the reference file instead of current compared setup"
                )
                assert GR86_REFERENCE_FILE.is_file() and saved_gr86_reference, (
                    "Compared GR86 values were not saved for live sessions"
                )
                assert observed_live_trials(
                    load_reference_pair(GR86_REFERENCE_FILE),
                    car="toyotagr86", current_setup=latest["setup"],
                    tech_status="unknown",
                ), "Saved GR86 reference did not produce live alternatives"
                # Switching UI modes should not revert actionable guidance
                # to generic 'inspect only'. The engine remains one source.
                ui.setup_approach.set("Fine Tuning")
                ui._setup_mode_changed()
                refresh_smart_advisor()
                assert "TEST ONE GARAGE CHANGE GROUP" in ui.changes_value.cget("text"), (
                    "Fine Tuning changed actionable GR86 advice back to inspect-only"
                )
                # A driver only reports the handling issue. The program
                # should select a GR86-specific, manual-backed +1/-1 test,
                # without the calibration wizard or previous setup diffs.
                ui.handling_symptom.set(SYMPTOMS["entry_understeer"])
                update_handling_symptom()
                assert "GR86 HANDLING" in ui.goal_value.cget("text")
                assert "+4 clicks" in ui.changes_value.cget("text"), (
                    "Manual-backed front bump adjustment missing in actual UI"
                )
                assert "DOCUMENTED GR86 MANUAL" in ui.expected_value.cget("text")
                assert "BumpStiffness" in ui.garage_guide_path.cget("text")
                # Team / Pace Target controls should open a real local
                # window with no login or external API required.
                children=set(app.winfo_children())
                ui.team_pace_button.invoke()
                popup=[x for x in app.winfo_children()
                       if x not in children and isinstance(x, tk.Toplevel)]
                assert popup and "Team & Pace Targets" in popup[0].title()
                popup[0].destroy()
                ui.handling_symptom.set(SYMPTOMS["none"])
                update_handling_symptom()
        finally:
            close()
    app.after(700, _ui_smoke)
tick()
if os.environ.get("RACE_ENGINEER_UI_SMOKE") != "1":
    app.after(900, show_install_failure_if_any)
app.mainloop()
