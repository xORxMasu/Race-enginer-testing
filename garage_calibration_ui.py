"""Race Engineer: non-modal live garage calibration wizard.

One visible button launches the wizard. The driver clicks actual iRacing
controls, not a simulated garage. No keyboard/mouse automation and no writes
to iRacing or native .sto files. Save only locally attested observations.
"""
import tkinter as tk
from tkinter import ttk, messagebox

from advanced_setup_diagnosis import ISSUE_TO_EXPERIMENT, verified_numeric_trial_previews
from garage_calibration import (
    DIRECTION_CHOICES, LiveGarageCalibration,
    control_choices, display_for_units, load_runtime_profile, merge_capture, save_profile,
)

FRIENDLY_ISSUES = {
    "front_outer_shoulder_hot": "Front tire: confirmed outer-shoulder loading",
    "front_inner_shoulder_hot": "Front tire: confirmed inner-shoulder excess",
    "rear_outer_shoulder_hot": "Rear tire: confirmed outer-shoulder loading",
    "rear_inner_shoulder_hot": "Rear tire: confirmed inner-shoulder excess",
    "rear_wheel_slowdown_under_braking": "Braking: confirmed rear wheel slowdown/lock concern",
    "confirmed_exit_oversteer_toe_test": "Exit: confirmed oversteer; investigate rear toe",
    "confirmed_midcorner_front_push": "Mid-corner: confirmed persistent front push",
    "confirmed_exit_oversteer_arb_test": "Exit: confirmed oversteer; investigate rear ARB",
    "confirmed_kerb_harshness_compression": "Kerbs: confirmed harshness; investigate HS compression",
    "confirmed_high_speed_rear_instability": "High speed: confirmed rear instability",
    "confirmed_steering_effort_needs_more_caster": "Steering: confirmed caster-related effort concern",
    "confirmed_hot_tire_pressure_above_validated_target": "Tires: confirmed pressure above a validated target",
    "confirmed_spring_frequency_too_high_front": "Front: sourced model confirms excessive ride frequency",
}

class CalibrationWizard:
    """One instance can remain open while the iRacing garage receives clicks."""
    def __init__(self, root, *, snapshot_provider, profile_path, runtime_id,
                 on_trial=None, on_save=None, unit_system_provider=None):
        self.provider = snapshot_provider
        self.unit_system_provider = unit_system_provider
        self.profile_path = profile_path
        self.capture = LiveGarageCalibration(runtime_id=runtime_id)
        self.on_trial = on_trial
        self.on_save = on_save
        self.controls = []
        self.selected = tk.StringVar(master=root)
        self.pressure_units = tk.StringVar(master=root, value="Auto (iRacing)")
        self.mapping = tk.StringVar(master=root, value="")
        self.issue = tk.StringVar(master=root)
        self.one_click = tk.BooleanVar(master=root, value=False)
        self.restored = tk.BooleanVar(master=root, value=False)
        self.confirm_issue = tk.BooleanVar(master=root, value=False)
        self.top = tk.Toplevel(root)
        self.top.title("Race Engineer — Live Garage Calibration")
        self.top.geometry("830x745")
        self.top.minsize(680, 610)
        self.top.configure(bg="#10101c")
        self.top.protocol("WM_DELETE_WINDOW", self.close)
        self._layout()
        self.refresh_controls()

    def _label(self, parent, message, *, size=10, color="#e9e5f4", bold=False):
        return tk.Label(
            parent, text=message, bg="#10101c", fg=color,
            font=("Segoe UI", size, "bold" if bold else "normal"),
            anchor="w", justify="left", wraplength=755,
        )

    def _layout(self):
        shell = tk.Frame(self.top, bg="#10101c")
        shell.pack(fill="both", expand=True, padx=23, pady=15)
        self._label(shell, "CALIBRATE ACTUAL GARAGE CONTROLS",
                    size=16, bold=True).pack(fill="x", pady=(0, 3))
        self._label(
            shell,
            "The wizard observes ONE genuine iRacing click, then verifies "
            "restoration. It NEVER changes your car automatically.",
            color="#c5b2e4",
        ).pack(fill="x", pady=(0, 12))

        self._label(shell, "1 — Select a control visible in the CURRENT LIVE GARAGE",
                    bold=True).pack(fill="x", pady=(0, 5))
        choices = tk.Frame(shell, bg="#10101c")
        choices.pack(fill="x", pady=(0, 7))
        self.control_box = ttk.Combobox(
            choices, textvariable=self.selected, state="readonly"
        )
        self.control_box.pack(side="left", fill="x", expand=True, padx=(0, 7))
        self.control_box.bind("<<ComboboxSelected>>",
                              lambda _event: self._field_selected())
        ttk.Button(choices, text="Refresh", command=self.refresh_controls).pack(side="left")
        self.current_info = self._label(shell, "Connect to iRacing, enter the garage.",
                                        color="#c8cbda")
        self.current_info.pack(fill="x", pady=(0, 5))
        unit_row = tk.Frame(shell, bg="#10101c")
        unit_row.pack(fill="x", pady=(0, 9))
        self._label(unit_row, "Garage pressure display:", size=9,
                    color="#c8cbda").pack(side="left", padx=(0, 9))
        unit_box = ttk.Combobox(
            unit_row, textvariable=self.pressure_units,
            values=("Auto (iRacing)", "PSI", "kPa"),
            state="readonly", width=17,
        )
        unit_box.pack(side="left")
        unit_box.bind("<<ComboboxSelected>>",
                      lambda _event: self.refresh_controls())
        self._label(
            unit_row, "Display only; validation uses exact live SDK values.",
            size=9, color="#b9afce",
        ).pack(side="left", padx=(10, 0))

        self._label(shell, "2 — Capture starting value, then make ONE click in iRacing",
                    bold=True).pack(fill="x", pady=(0, 6))
        actions = tk.Frame(shell, bg="#10101c")
        actions.pack(fill="x", pady=(0, 3))
        ttk.Button(actions, text="A. Capture Start",
                   command=self.start).pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="B. Capture Changed Value",
                   command=self.changed).pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="C. Verify Restored",
                   command=self.restore).pack(side="left")
        tk.Checkbutton(
            shell, text="I made exactly ONE click of the selected iRacing setting",
            variable=self.one_click, bg="#10101c", fg="#e9e5f4",
            selectcolor="#292442", activebackground="#10101c",
            activeforeground="#e9e5f4", anchor="w",
        ).pack(fill="x", pady=(3, 7))
        tk.Checkbutton(
            shell, text="I restored the original garage setting (no test change is left applied)",
            variable=self.restored, bg="#10101c", fg="#e9e5f4",
            selectcolor="#292442", activebackground="#10101c",
            activeforeground="#e9e5f4", anchor="w",
        ).pack(fill="x", pady=(0, 8))

        self._label(shell, "3 — Physical mapping (choose only if verified)",
                    bold=True).pack(fill="x")
        self._label(shell,
                    "Do not assume a larger ARB number is physically stiffer. "
                    "Unknown mapping can be saved but cannot authorize that direction.",
                    size=9, color="#b9afce").pack(fill="x", pady=(2, 5))
        self.mapping_box = ttk.Combobox(
            shell, textvariable=self.mapping, values=("",),
            state="readonly"
        )
        self.mapping_box.pack(fill="x", pady=(0, 6))
        ttk.Button(shell, text="D. Save Calibrated Control",
                   command=self.save).pack(anchor="w", pady=(0, 9))

        sep = ttk.Separator(shell, orient="horizontal")
        sep.pack(fill="x", pady=(1, 12))
        self._label(shell, "4 — Optional: Build a conditional numeric test",
                    bold=True).pack(fill="x")
        self._label(
            shell,
            "Select a symptom only if you or the driver checked the available "
            "sensor data and independently observed it. A symptom is NOT proof of cause.",
            color="#b9afce", size=9,
        ).pack(fill="x", pady=(2, 6))
        self.issue_box = ttk.Combobox(
            shell, state="readonly", textvariable=self.issue,
            values=list(FRIENDLY_ISSUES.values()),
        )
        self.issue_box.pack(fill="x", pady=(0, 4))
        tk.Checkbutton(
            shell, text="The driver independently confirmed this handling symptom",
            variable=self.confirm_issue, bg="#10101c", fg="#e9e5f4",
            selectcolor="#292442", activebackground="#10101c",
            activeforeground="#e9e5f4", anchor="w",
        ).pack(fill="x", pady=(1, 6))
        ttk.Button(shell, text="Generate Verified-Choice Trial Preview",
                   command=self.preview).pack(anchor="w")
        self.result = self._label(
            shell, "No capture yet. Live, user-attested legal choices required.",
            color="#b6d5ff",
        )
        self.result.pack(fill="x", pady=(11, 3))

    def _snapshot(self):
        snapshot = self.provider()
        if not snapshot or not snapshot.get("connected"):
            raise ValueError("Connect to iRacing and enter the actual garage.")
        if snapshot.get("in_garage") is not True:
            raise ValueError("Go to the actual iRacing garage, not the track.")
        return snapshot

    def _display_system(self, snapshot=None):
        choice = self.pressure_units.get()
        if choice == "PSI":
            return "US"
        if choice == "kPa":
            return "Metric"
        if snapshot is None:
            try:
                snapshot = self.provider()
            except (OSError, ValueError, TypeError, KeyError):
                snapshot = {}
        code = snapshot.get("display_units") if isinstance(snapshot, dict) else None
        # iRacing SDK DisplayUnits: 0 = English/PSI, 1 = Metric/kPa.
        if not isinstance(code, bool) and code in (0, 1):
            return "Metric" if code == 1 else "US"
        if callable(self.unit_system_provider):
            return "US" if self.unit_system_provider() == "US" else "Metric"
        return "Metric"

    def _display_value(self, value, snapshot=None):
        return display_for_units(value, self._display_system(snapshot))

    def refresh_controls(self):
        previous = next((x["path"] for x in self.controls
                         if x["label"] == self.selected.get()), None)
        try:
            snapshot = self._snapshot()
            self.controls = control_choices(snapshot["setup"],
                                            car=snapshot["car"], track=snapshot["track"])
            for control in self.controls:
                control["label"] = (
                    " › ".join(control["path"]) + "   [" +
                    self._display_value(control["value"], snapshot) + "]"
                )
        except (ValueError, TypeError, KeyError) as exc:
            self.controls = []
            self.current_info.configure(text=str(exc))
        labels = [x["label"] for x in self.controls]
        selected = next((x["label"] for x in self.controls
                         if x["path"] == previous), labels[0] if labels else "")
        self.control_box.configure(values=labels)
        self.selected.set(selected)
        self._field_selected()

    def _chosen(self):
        value = self.selected.get()
        selected = next((x for x in self.controls if x["label"] == value), None)
        if selected is None:
            raise ValueError("Refresh and select an observed garage field.")
        return selected

    def _field_selected(self):
        try:
            item = self._chosen()
        except ValueError:
            self.mapping_box.configure(values=("",))
            self.mapping.set("")
            return
        self.current_info.configure(
            text="Live garage reading: " + self._display_value(item["value"]) +
            "   |   Family: " + str(item["family"]) +
            "   |   Not yet independently verified editable."
        )
        spec = DIRECTION_CHOICES.get(item["family"])
        self.mapping_box.configure(values=("",) + spec[1] if spec else ("",))
        self.mapping.set("")

    def _handle(self, action):
        try:
            return action()
        except (ValueError, OSError, TypeError, KeyError) as exc:
            self.result.configure(text="Calibration blocked: " + str(exc),
                                  fg="#ffb4b4")
            return None

    def start(self):
        def action():
            snapshot = self._snapshot()
            item = self._chosen()
            report = self.capture.start(snapshot, item["path"])
            self.one_click.set(False)
            self.restored.set(False)
            self.result.configure(
                text=("Started: " + " › ".join(report["path"]) +
                      " = " + self._display_value(report["current"]) +
                      ". Make ONE click in iRacing, then press B."),
                fg="#b6d5ff",
            )
        self._handle(action)

    def changed(self):
        def action():
            report = self.capture.observe_one_click(
                self._snapshot(), user_attests_one_click=self.one_click.get()
            )
            self.result.configure(
                text="Observed " + self._display_value(report["current"]) + " → " +
                     self._display_value(report["observed_one_click"]) +
                     ". RESTORE original in iRacing, then press C.",
                fg="#b6d5ff",
            )
        self._handle(action)

    def restore(self):
        def action():
            report = self.capture.confirm_restored(self._snapshot())
            self.result.configure(
                text="SDK confirms restoration to " + self._display_value(report["restored"]) +
                     ". Confirm restoration and save this witnessed pair of options.",
                fg="#b6d5ff",
            )
        self._handle(action)

    def save(self):
        def action():
            report = self.capture.complete(
                physical_direction=self.mapping.get() or None,
                user_attests_restored=self.restored.get(),
            )
            snapshot = self._snapshot()
            # Reject a new session after restore but before file write.
            actual = (report["identity"][0], report["identity"][1],
                      report["identity"][2])
            from garage_calibration import _identity
            if actual != _identity(snapshot):
                raise ValueError("Session changed before saving; recalibrate.")
            previous = load_runtime_profile(
                self.profile_path, runtime_id=self.capture.runtime_id,
                snapshot=snapshot,
            )
            profile = merge_capture(previous, report)
            save_profile(self.profile_path, profile)
            if self.on_save:
                self.on_save(profile)
            self.result.configure(
                text="Saved " + " › ".join(report["entry"]["path"]) +
                     ": two observed one-click values, original restored. " +
                     str(len(profile["options"])) + " locally captured controls. " +
                     ("Physical mapping still UNKNOWN." if not self.mapping.get()
                      else "Physical direction user-attested; trial remains unproven."),
                fg="#b3f3c6",
            )
            self.refresh_controls()
        self._handle(action)

    def preview(self):
        def action():
            if self.confirm_issue.get() is not True:
                raise ValueError("Driver symptom confirmation is required.")
            issue_code = next(
                (code for code, label in FRIENDLY_ISSUES.items()
                 if label == self.issue.get()), None
            )
            if issue_code not in ISSUE_TO_EXPERIMENT:
                raise ValueError("Choose a specific confirmed handling symptom.")
            snapshot = self._snapshot()
            profile = load_runtime_profile(
                self.profile_path, runtime_id=self.capture.runtime_id,
                snapshot=snapshot,
            )
            if not profile:
                raise ValueError("Calibrate at least one actual current-session control first.")
            report = verified_numeric_trial_previews(
                snapshot["setup"], car=snapshot["car"], track=snapshot["track"],
                profile=profile, current_session_num=snapshot["session_num"],
                in_garage=True,
                issues=[{
                    "code": issue_code, "corroborated": True,
                    "evidence_source": ("Driver manually confirmed '" +
                        FRIENDLY_ISSUES[issue_code] +
                        "' after review of driving observations and available telemetry. "
                        "Cause has NOT been independently established."),
                }],
            )
            if self.on_trial:
                self.on_trial(report)
            if report["numeric_trials"]:
                trial = report["numeric_trials"][0]
                changes = " ; ".join(
                    " › ".join(x["path"]) + " " +
                    x["old"] + " → " + x["test"]
                    for x in trial["garage_changes"]
                )
                self.result.configure(
                    text=("CONDITIONAL TEST ONLY — " + changes +
                          ". Check all related settings and compare new clean laps. "
                          "No predicted gain, no automatic edit."),
                    fg="#b3f3c6",
                )
            else:
                self.result.configure(
                    text=("No numerically supported trial for that symptom. " +
                          "Calibrate the relevant single or paired garage control(s) "
                          "and verify their physical direction."),
                    fg="#ffc8a0",
                )
        self._handle(action)

    def close(self):
        self.capture.cancel()
        self.top.destroy()
