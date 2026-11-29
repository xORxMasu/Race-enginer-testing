"""Race Engineer desktop dashboard — modern dark garage layout.

The screen is deliberately visually organized like the approved design.
No placeholder numeric values are presented as actual setup telemetry.
"""
import re
import tkinter as tk
from units import garage_value

BG = "#0d0b12"
SURFACE = "#16121e"
SURFACE_2 = "#211b2b"
PURPLE = "#7425c6"
PURPLE_LIGHT = "#a65aff"
BORDER = "#7636b4"
TEXT = "#f5edf9"
MUTED = "#ada2ba"
GREEN = "#7bf59f"

PLACEHOLDERS = {
    "FRONT": ["Front Anti-Roll Bar", "Toe In", "Cross Weight", "Steering Ratio"],
    "BRAKES": ["Brake Bias", "Brake Pressure", "Brake Duct"],
    "REAR": ["Rear Anti-Roll Bar", "Rear Ride Height"],
    "LEFT FRONT": ["Spring", "Ride Height", "Camber", "Caster"],
    "RIGHT FRONT": ["Spring", "Ride Height", "Camber", "Caster"],
    "LEFT REAR": ["Spring", "Ride Height", "Camber", "Toe In"],
    "RIGHT REAR": ["Spring", "Ride Height", "Camber", "Toe In"],
    "LEFT FRONT TIRE": ["Cold Pressure", "Hot Pressure", "Temperature"],
    "RIGHT FRONT TIRE": ["Cold Pressure", "Hot Pressure", "Temperature"],
    "LEFT REAR TIRE": ["Cold Pressure", "Hot Pressure", "Temperature"],
    "RIGHT REAR TIRE": ["Cold Pressure", "Hot Pressure", "Temperature"],
    "AERO": ["Wing", "Splitter", "Front Ride Height", "Rear Ride Height"],
    "DRIVETRAIN": ["Differential", "Gearing", "Final Drive", "Brake Bias"],
    "ADVANCED": ["Steering Ratio", "Fuel", "Weight Distribution"],
}
VIEWS = {
    "Setup Sheet": ("FRONT", "BRAKES", "LEFT FRONT", "RIGHT FRONT", "LEFT REAR", "RIGHT REAR", "REAR"),
    "Tires": ("LEFT FRONT TIRE", "RIGHT FRONT TIRE", "LEFT REAR TIRE", "RIGHT REAR TIRE"),
    "Aero": ("AERO",),
    "Drivetrain": ("DRIVETRAIN",),
    "Advanced": ("ADVANCED",),
}


def classify_garage_path(path):
    s = " ".join(str(p) for p in path).lower()
    compact = re.sub(r"[^a-z0-9]", "", s)
    tire = any(x in compact for x in ("tire", "tyre", "pressure", "compound"))
    side = None
    if any(x in compact for x in ("leftfront", "frontleft", "lf")):
        side = "LEFT FRONT"
    elif any(x in compact for x in ("rightfront", "frontright", "rf")):
        side = "RIGHT FRONT"
    elif any(x in compact for x in ("leftrear", "rearleft", "lr")):
        side = "LEFT REAR"
    elif any(x in compact for x in ("rightrear", "rearright", "rr")):
        side = "RIGHT REAR"
    if tire:
        return (side + " TIRE") if side else "AERO" if "aero" in compact else "ADVANCED"
    if side:
        return side
    if any(x in compact for x in ("brake", "bias")):
        return "BRAKES"
    if any(x in compact for x in ("diff", "gear", "finaldrive", "clutch")):
        return "DRIVETRAIN"
    if any(x in compact for x in ("wing", "aero", "splitter")):
        return "AERO"
    if any(x in compact for x in ("front", "antiroll", "arb", "crossweight", "steering")):
        return "FRONT"
    if "rear" in compact:
        return "REAR"
    return "ADVANCED"


def group_garage_rows(groups):
    data = {key: [] for key in PLACEHOLDERS}
    for rows in groups.values():
        for row in rows:
            key = classify_garage_path(row.get("path", ()))
            data.setdefault(key, []).append(row)
    return data


def mklabel(parent, text, size=10, fg=TEXT, bg=None, bold=False, **kwargs):
    return tk.Label(
        parent, text=text, fg=fg, bg=bg or parent.cget("bg"),
        font=("Segoe UI", size, "bold" if bold else "normal"), **kwargs,
    )


class Dashboard:
    def __init__(self, root, version):
        self.root = root
        self.mode = "Setup Sheet"
        self.units = tk.StringVar(master=root, value="Metric")
        self.on_units_change = None
        self.on_setup_mode_change = None
        self.setup_approach = tk.StringVar(master=root, value="Build Setup")
        self.setup_data = None
        self.side_buttons = {}
        self.sheet_buttons = {}
        self._build(root, version)
        self.render_sheet({})

    def _build(self, root, version):
        root.configure(bg=BG)
        root.geometry("1550x920")
        root.minsize(1110, 715)
        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True)

        self.sidebar = tk.Frame(body, bg="#0c0912", width=218)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        mklabel(self.sidebar, "RACE ENGINEER", 17, PURPLE_LIGHT, bold=True).pack(
            fill="x", padx=17, pady=(27, 3))
        mklabel(self.sidebar, "RACING TELEMETRY", 8, MUTED).pack(
            fill="x", padx=20, pady=(0, 28))

        self.content = tk.Frame(body, bg=BG)
        self.content.pack(side="left", fill="both", expand=True)

        for text, page, enabled in (
            ("⌂  Dashboard", "Dashboard", True),
            ("◴  Lap Analysis", "Lap Analysis", True),
            ("▥  Driver Analysis", "Driver Analysis", True),
            ("⚒  Setup Engineer", "Setup Engineer", True),
            ("▱  Track Guide", "Track Guide", True),
            ("♙  Team", "Team", False),
            ("⚙  Settings", "Settings", True),
        ):
            fg = TEXT if enabled else "#635b6d"
            item = tk.Label(
                self.sidebar, text=text, anchor="w", bg="#0c0912", fg=fg,
                font=("Segoe UI", 12, "bold" if page == "Setup Engineer" else "normal"),
                padx=19, pady=12, cursor="hand2" if enabled else "arrow",
            )
            item.pack(fill="x", padx=7, pady=3)
            self.side_buttons[page] = item
            if enabled:
                item.bind("<Button-1>", lambda _event, p=page: self.show_page(p))
        mklabel(self.sidebar, "SETUP ENGINEER  •  BETA", 9, MUTED).pack(
            side="bottom", fill="x", padx=16, pady=26)

        topbar = tk.Frame(self.content, bg=BG, height=48)
        topbar.pack(fill="x", padx=20, pady=(10, 8))
        mklabel(topbar, "Race Engineer", 20, TEXT, bold=True).pack(side="left")
        mklabel(topbar, "  " + version, 11, MUTED).pack(side="left", pady=(8, 0))
        self.status = mklabel(topbar, "● Waiting for iRacing", 10, MUTED, anchor="e")
        self.status.pack(side="right")

        session = tk.Frame(self.content, bg="#171020", highlightbackground=BORDER,
                           highlightthickness=1)
        session.pack(fill="x", padx=20, pady=(0, 12))
        session_row = tk.Frame(session, bg="#171020")
        session_row.pack(fill="x", padx=14, pady=12)
        self.car = self._metric(session_row, "CAR", "Waiting for iRacing", 21)
        self.track = self._metric(session_row, "TRACK", "—", 19)
        self.metrics = self._metric(session_row, "LIVE", "—", 17)
        self.controls = self._metric(session_row, "PEDALS", "—", 13)

        self.frames = {}
        for page in ("Dashboard", "Lap Analysis", "Driver Analysis", "Track Guide", "Setup Engineer", "Settings"):
            page_frame = tk.Frame(self.content, bg=BG)
            self.frames[page] = page_frame

        self._build_setup(self.frames["Setup Engineer"])
        self._build_analysis(self.frames["Lap Analysis"])
        self._build_driver_analysis(self.frames["Driver Analysis"])
        self._build_track_guide(self.frames["Track Guide"])
        self._build_home(self.frames["Dashboard"])
        self._build_settings(self.frames["Settings"])

        self.info = mklabel(self.content, "Local telemetry only • No team sync", 9, MUTED)
        self.info.pack(side="bottom", fill="x", padx=22, pady=(0, 6))
        self.bar = tk.Frame(self.content, bg=BG)
        self.bar.pack(side="bottom", fill="x", padx=22, pady=(5, 9))
        self.show_page("Setup Engineer")

    def _metric(self, parent, heading, value, size):
        card = tk.Frame(parent, bg="#171020")
        card.pack(side="left", fill="x", expand=True, padx=(2, 8))
        mklabel(card, heading, 9, MUTED).pack(anchor="w")
        value_label = mklabel(card, value, size, TEXT, bold=True, anchor="w")
        value_label.pack(fill="x", pady=(3, 0))
        return value_label

    def _build_analysis(self, parent):
        mklabel(parent, "CLEAN LAP HISTORY", 19, PURPLE_LIGHT, bold=True).pack(
            fill="x", padx=22, pady=(10, 8))
        self.diagnostic_text = self._text_box(parent)
        mklabel(parent, "SECTOR SPLITS & LAP DELTAS", 16, PURPLE_LIGHT, bold=True).pack(
            fill="x", padx=22, pady=(12, 8))
        self.comparison_text = self._text_box(parent)

    def _build_driver_analysis(self, parent):
        mklabel(parent, "DRIVER ANALYSIS", 19, PURPLE_LIGHT, bold=True).pack(
            fill="x", padx=22, pady=(16, 8))
        mklabel(
            parent,
            "Driving feedback based on actual clean-lap telemetry, repeatable "
            "corner patterns and iRacing sector boundaries where available.",
            11, MUTED, wraplength=850, justify="left"
        ).pack(fill="x", padx=22, pady=(0, 12))
        self.driver_text = tk.Text(
            parent, bg=SURFACE, fg=TEXT, font=("Consolas", 11),
            wrap="word", relief="flat", padx=20, pady=18,
            highlightthickness=1, highlightbackground="#362747",
        )
        self.driver_text.pack(fill="both", expand=True, padx=20, pady=(0, 14))
        self.driver_text.insert(
            "1.0",
            "Waiting for validated lap data. Drive two clean complete laps "
            "with iRacing connected."
        )
        self.driver_text.configure(state="disabled")

    def _build_track_guide(self, parent):
        mklabel(parent, "TRACK GUIDE", 19, PURPLE_LIGHT, bold=True).pack(
            fill="x", padx=22, pady=(15, 5))
        mklabel(
            parent,
            "Track information from iRacing, official sector boundaries, and "
            "observations from your validated clean laps. No guessed braking markers.",
            11, MUTED, wraplength=860, justify="left",
        ).pack(fill="x", padx=22, pady=(0, 9))
        mklabel(parent, "SECTOR LAYOUT • LAP DISTANCE", 12, TEXT, bold=True).pack(
            fill="x", padx=22, pady=(1, 5))
        self.track_guide_canvas = tk.Canvas(
            parent, bg=SURFACE, height=84, bd=0,
            highlightthickness=1, highlightbackground="#362747",
        )
        self.track_guide_canvas.pack(fill="x", padx=20, pady=(0, 12))
        self.track_guide_canvas.bind(
            "<Configure>", lambda _event: self.render_track_guide_chart())
        self.track_guide_data = {}
        self.track_guide_text = tk.Text(
            parent, bg=SURFACE, fg=TEXT, font=("Consolas", 10),
            wrap="word", relief="flat", padx=18, pady=14,
            highlightthickness=1, highlightbackground="#362747",
        )
        self.track_guide_text.pack(fill="both", expand=True, padx=20, pady=(0, 14))
        self.track_guide_text.insert("1.0", "Connect to iRacing to load the track guide.")
        self.track_guide_text.configure(state="disabled")

    def render_track_guide(self, data, report):
        self.track_guide_data = data
        self.track_guide_text.configure(state="normal")
        self.track_guide_text.delete("1.0", "end")
        self.track_guide_text.insert("1.0", report)
        self.track_guide_text.configure(state="disabled")
        self.render_track_guide_chart()

    def render_track_guide_chart(self):
        canvas = self.track_guide_canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 240)
        left, right = 22, width - 22
        top, bottom = 22, 49
        sectors = self.track_guide_data.get("sections", [])
        if not sectors:
            canvas.create_text(
                left, 34, anchor="w", fill=MUTED,
                font=("Segoe UI", 10),
                text="Sector layout unavailable until iRacing provides track definitions",
            )
            return
        colors = ("#522c7d", "#7431a0", "#4f3887", "#8850b0")
        for i, sector in enumerate(sectors):
            x0 = left + (right - left) * sector["start_pct"] / 100
            x1 = left + (right - left) * sector["end_pct"] / 100
            canvas.create_rectangle(
                x0, top, x1, bottom, fill=colors[i % len(colors)],
                outline=BG, width=2)
            if x1 - x0 >= 36:
                canvas.create_text(
                    (x0 + x1) / 2, (top + bottom) / 2,
                    text=str(sector["number"]), fill=TEXT,
                    font=("Segoe UI", 10, "bold"))
        pct = self.track_guide_data.get("live_pct")
        if pct is not None:
            x = left + (right - left) * pct / 100
            canvas.create_line(x, top - 8, x, bottom + 7, fill=GREEN, width=3)
        canvas.create_text(left, bottom + 16, text="START / FINISH",
                           anchor="w", fill=MUTED, font=("Segoe UI", 8))
        canvas.create_text(right, bottom + 16, text="100%",
                           anchor="e", fill=MUTED, font=("Segoe UI", 8))

    def _build_home(self, parent):
        mklabel(parent, "RACE DASHBOARD", 19, PURPLE_LIGHT, bold=True).pack(
            fill="x", padx=22, pady=16)
        mklabel(
            parent, "Live car data above. Lap analysis and setup recommendations "
            "are accessible from the sidebar.", 12, MUTED, wraplength=790,
            justify="left",
        ).pack(fill="x", padx=22)

    def _build_settings(self, parent):
        mklabel(parent, "SETTINGS", 19, PURPLE_LIGHT, bold=True).pack(
            fill="x", padx=22, pady=(18, 16))
        mklabel(parent, "DISPLAY UNITS", 14, TEXT, bold=True).pack(
            fill="x", padx=22, pady=(6, 8))
        mklabel(
            parent,
            "Choose the units shown in telemetry and the garage sheet. "
            "This does not change iRacing's settings or recorded source data.",
            11, MUTED, wraplength=780, justify="left",
        ).pack(fill="x", padx=22, pady=(0, 12))
        for value, title in (
            ("US", "US / Imperial — mph, °F, psi, inches, pounds, US gallons"),
            ("Metric", "Metric — km/h, °C, kPa, millimeters, kilograms, liters"),
        ):
            tk.Radiobutton(
                parent, text=title, variable=self.units, value=value,
                command=self._units_changed,
                bg=SURFACE_2, fg=TEXT, selectcolor=PURPLE,
                activebackground=SURFACE_2, activeforeground=TEXT,
                font=("Segoe UI", 12), anchor="w", padx=15, pady=12,
                highlightthickness=0, indicatoron=True,
            ).pack(fill="x", padx=22, pady=5)
        mklabel(
            parent,
            "Where the iRacing garage reports an unknown unit, "
            "Race Engineer leaves the value unchanged to avoid guessing.",
            10, MUTED, wraplength=780, justify="left",
        ).pack(fill="x", padx=22, pady=18)

    def _units_changed(self):
        if self.on_units_change:
            self.on_units_change(self.units.get())
        self.render_sheet(self.setup_data or {})

    def configure_units(self, selected, on_change):
        self.units.set("US" if selected == "US" else "Metric")
        self.on_units_change = on_change
        self.render_sheet(self.setup_data or {})

    def _text_box(self, parent):
        text = tk.Text(
            parent, bg=SURFACE, fg=TEXT, height=9, font=("Consolas", 10),
            wrap="word", relief="flat", padx=14, pady=12,
        )
        text.pack(fill="both", expand=True, padx=20, pady=(0, 2))
        text.configure(state="disabled")
        return text

    def _build_setup(self, parent):
        tabbar = tk.Frame(parent, bg=BG)
        tabbar.pack(fill="x", padx=18, pady=(5, 11))
        for name in ("Setup Sheet", "Tires", "Aero", "Drivetrain", "Advanced", "Smart Advisor", "Car Dynamics"):
            item = tk.Label(
                tabbar, text=name, font=("Segoe UI", 11, "bold"),
                bg=SURFACE_2, fg=TEXT, padx=14, pady=10, cursor="hand2",
                highlightthickness=1, highlightbackground="#362747",
            )
            item.pack(side="left", padx=(0, 7))
            item.bind("<Button-1>", lambda _event, v=name: self.show_sheet(v))
            self.sheet_buttons[name] = item

        approach = tk.Frame(parent, bg=BG)
        approach.pack(fill="x", padx=22, pady=(0, 8))
        mklabel(approach, "ANALYSIS MODE", 10, MUTED, bold=True).pack(side="left", padx=(0, 12))
        for option in ("Build Setup", "Fine Tuning"):
            tk.Radiobutton(
                approach, text=option, variable=self.setup_approach, value=option,
                command=self._setup_mode_changed,
                bg=BG, fg=TEXT, selectcolor=PURPLE, activebackground=BG,
                activeforeground=TEXT, font=("Segoe UI", 11),
                indicatoron=True, highlightthickness=0,
            ).pack(side="left", padx=(0, 20))
        self.setup_sheet_status = mklabel(
            parent, "Current values are taken from iRacing when available.", 10, MUTED)
        self.setup_sheet_status.pack(fill="x", padx=22, pady=(0, 7))

        workspace = tk.Frame(parent, bg=BG)
        workspace.pack(fill="both", expand=True, padx=18)

        side = tk.Frame(workspace, bg=BG, width=306)
        side.pack(side="right", fill="y", padx=(12, 0))
        side.pack_propagate(False)
        self.side_reco = side

        sheet = tk.Frame(workspace, bg=BG)
        sheet.pack(side="left", fill="both", expand=True)
        self.sheet_container = sheet
        self.sheet_canvas = tk.Canvas(sheet, bg=BG, bd=0, highlightthickness=0)
        scroll = tk.Scrollbar(sheet, orient="vertical", command=self.sheet_canvas.yview,
                              bg=SURFACE_2, troughcolor=BG)
        self.sheet_canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.sheet_canvas.pack(side="left", fill="both", expand=True)
        self.grid_host = tk.Frame(self.sheet_canvas, bg=BG)
        wid = self.sheet_canvas.create_window(0, 0, window=self.grid_host, anchor="nw")
        self.grid_host.bind(
            "<Configure>",
            lambda _e: self.sheet_canvas.configure(
                scrollregion=self.sheet_canvas.bbox("all")))
        self.sheet_canvas.bind(
            "<Configure>",
            lambda e: self.sheet_canvas.itemconfig(wid, width=e.width))
        self.sheet_canvas.bind(
            "<Enter>", lambda _e: self.sheet_canvas.bind_all(
                "<MouseWheel>", lambda event: self.sheet_canvas.yview_scroll(
                    -int(event.delta / 120), "units")))
        self.sheet_canvas.bind(
            "<Leave>", lambda _e: self.sheet_canvas.unbind_all("<MouseWheel>"))

        self._reco_block("SETUP RECOMMENDATION", "Goal")
        self.goal_value = self._reco_value("Awaiting repeatable clean-lap evidence.")
        self._reco_block("KEY CHANGES", None)
        self.changes_value = self._reco_value("No verified adjustment yet.\nDrive 3–5 clean laps.")
        self._reco_block("EXPECTED RESULT", None)
        self.expected_value = self._reco_value(
            "Test one change at a time. No predicted lap-time gain.")
        self.summary_text = None
        self.next_setup_button = tk.Button(
            self.side_reco, text="Next supported suggestion",
            bg=PURPLE, fg=TEXT, activebackground=PURPLE_LIGHT,
            activeforeground=TEXT, font=("Segoe UI", 10, "bold"),
            relief="flat", padx=10, pady=10, cursor="hand2",
            state="disabled",
        )
        self.next_setup_button.pack(fill="x", pady=(18, 0))
        self.plan_status = self._reco_value(
            "One experiment at a time. Complete two clean laps after any change.")

        self.advisor_frame = tk.Frame(workspace, bg=BG)
        self.advisor_text = tk.Text(
            self.advisor_frame, bg=SURFACE, fg=TEXT,
            wrap="word", font=("Segoe UI", 11), padx=15, pady=15,
            relief="flat",
        )
        self.advisor_text.pack(fill="both", expand=True, padx=15, pady=12)
        self.advisor_text.configure(state="disabled")
        self.dynamics_frame = tk.Frame(workspace, bg=BG)
        self.dynamics_text = tk.Text(
            self.dynamics_frame, bg=SURFACE, fg=TEXT, font=("Consolas", 11),
            padx=16, pady=15, wrap="word", relief="flat",
        )
        self.dynamics_text.pack(fill="both", expand=True, padx=10, pady=8)
        self.dynamics_text.insert("1.0", "Collect on-track shock, wheel and G-force telemetry.")
        self.dynamics_text.configure(state="disabled")
        self.setup_text = tk.Text(parent)  # Kept for existing engineer output; hidden.

    def _setup_mode_changed(self):
        if self.on_setup_mode_change:
            accepted = self.on_setup_mode_change(self.setup_approach.get())
            if accepted is False:
                self.setup_approach.set(
                    "Fine Tuning" if self.setup_approach.get() == "Build Setup"
                    else "Build Setup"
                )

    def set_setup_mode_callback(self, callback):
        self.on_setup_mode_change = callback

    def render_dynamics(self, report):
        self.dynamics_text.configure(state="normal")
        self.dynamics_text.delete("1.0", "end")
        self.dynamics_text.insert("1.0", report)
        self.dynamics_text.configure(state="disabled")

    def _reco_block(self, heading, subtitle):
        tk.Label(
            self.side_reco, text=heading, bg="#432061", fg="#f6edff",
            anchor="w", font=("Segoe UI", 11, "bold"), padx=12, pady=9,
        ).pack(fill="x", pady=(0 if heading == "SETUP RECOMMENDATION" else 13, 0))
        if subtitle:
            mklabel(self.side_reco, subtitle, 10, MUTED, bg=SURFACE_2).pack(fill="x")

    def _reco_value(self, content):
        panel = tk.Frame(self.side_reco, bg=SURFACE)
        panel.pack(fill="x", pady=(5, 0))
        value = mklabel(panel, content, 10, TEXT, bg=SURFACE, justify="left",
                        anchor="nw", wraplength=260)
        value.pack(fill="x", padx=12, pady=12)
        return value

    def show_page(self, page):
        for frame in self.frames.values():
            frame.pack_forget()
        self.frames[page].pack(fill="both", expand=True)
        for name, button in self.side_buttons.items():
            button.configure(
                bg=PURPLE if name == page else "#0c0912",
                fg=TEXT if name == page else (MUTED if name in self.frames else "#635b6d"),
            )

    def show_sheet(self, name):
        self.mode = name
        for key, button in self.sheet_buttons.items():
            button.configure(
                bg=PURPLE if key == name else SURFACE_2,
                highlightbackground=PURPLE_LIGHT if key == name else "#362747",
            )
        self.advisor_frame.pack_forget()
        self.dynamics_frame.pack_forget()
        if name in ("Smart Advisor", "Car Dynamics"):
            self.sheet_container.pack_forget()
            self.side_reco.pack_forget()
            target = self.advisor_frame if name == "Smart Advisor" else self.dynamics_frame
            target.pack(fill="both", expand=True)
        else:
            self.sheet_container.pack(side="left", fill="both", expand=True)
            self.side_reco.pack(side="right", fill="y", padx=(12, 0))
            self.render_sheet(self.setup_data or {})

    def render_sheet(self, groups):
        self.setup_data = groups
        if self.mode in ("Smart Advisor", "Car Dynamics"):
            return
        for child in self.grid_host.winfo_children():
            child.destroy()
        card_data = group_garage_rows(groups)
        cards = VIEWS.get(self.mode, VIEWS["Setup Sheet"])
        for n, title in enumerate(cards):
            card = tk.Frame(
                self.grid_host, bg=SURFACE, highlightbackground=BORDER,
                highlightthickness=1,
            )
            card.grid(row=n // 2, column=n % 2, sticky="nsew",
                      padx=7, pady=6)
            tk.Label(
                card, text=title, bg="#48216b", fg=TEXT,
                font=("Segoe UI", 12, "bold"), anchor="w", padx=11, pady=8,
            ).pack(fill="x")
            hdr = tk.Frame(card, bg=SURFACE_2)
            hdr.pack(fill="x", padx=5, pady=(6, 3))
            for text, width in (("Setting", 17), ("Current", 12), ("Suggested", 16)):
                mklabel(
                    hdr, text, 9, "#d8cce5", bg=SURFACE_2,
                    bold=True, width=width, anchor="w",
                ).pack(side="left", padx=3)
            rows = card_data.get(title, [])
            if not rows:
                rows = [
                    {"label": name, "current": "—", "suggested": "—",
                     "reason": "", "path": ()}
                    for name in PLACEHOLDERS[title]
                ]
            for row in rows[:16]:
                self._card_row(card, row)
            if len(rows) > 16:
                mklabel(
                    card, f"+ {len(rows) - 16} more values", 9,
                    MUTED, bg=SURFACE,
                ).pack(fill="x", padx=10, pady=(3, 9))
            tk.Frame(card, bg=SURFACE, height=5).pack(fill="x")
        self.grid_host.columnconfigure(0, weight=1)
        self.grid_host.columnconfigure(1, weight=1)
        self.sheet_canvas.yview_moveto(0)

    def _card_row(self, card, item):
        change = item.get("suggested") != item.get("current")
        bg = "#261b34" if change else SURFACE
        row = tk.Frame(card, bg=bg)
        row.pack(fill="x", padx=5, pady=1)
        name = str(item["label"])
        current = garage_value(item["current"], self.units.get())
        suggested = garage_value(item["suggested"], self.units.get())
        mklabel(row, name, 9, TEXT, bg=bg, width=17,
                anchor="w").pack(side="left", padx=(4, 2))
        mklabel(row, current, 9, "#e6d8f1", bg=bg, width=12,
                anchor="w").pack(side="left", padx=2)
        mklabel(row, suggested, 9, GREEN if change else TEXT,
                bg="#173624" if change else "#26202f", width=16,
                anchor="w", bold=change).pack(side="left", padx=2, pady=2)
        if item.get("reason"):
            mklabel(
                card, "↳ " + str(item["reason"]), 8, MUTED,
                bg=SURFACE, anchor="w", wraplength=340,
            ).pack(fill="x", padx=8)

    def update_recommendation(self, findings, car, track):
        if not findings:
            self.goal_value.configure(text="No new supported setup experiment yet.")
            self.changes_value.configure(
                text="Collect repeatable clean-lap evidence. No change is prescribed.")
        else:
            self.goal_value.configure(
                text="Review repeatable steering corrections detected by telemetry."
            )
            f = findings[0]
            self.changes_value.configure(
                text=f"CURRENT EXPERIMENT\n{f['setting']}\n"
                     f"Near {f['pct']:.1f}% lap ({f['votes']}/{f['laps']} laps)\n"
                     "Try only this experiment, then evaluate fresh laps.")
        self.expected_value.configure(
            text="Possible handling improvement, not guaranteed. "
                 "Save baseline, test one change, then compare clean laps."
        )
