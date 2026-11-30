"""Race Engineer desktop dashboard — modern dark garage layout.

The screen is deliberately visually organized like the approved design.
No placeholder numeric values are presented as actual setup telemetry.
"""
import re
import tkinter as tk
from units import garage_value

# Modern midnight graphite palette. Purple is reserved for interactive accents.
BG = "#090d17"
SURFACE = "#121a2a"
SURFACE_2 = "#1b2538"
PURPLE = "#7438e7"
PURPLE_LIGHT = "#b79aff"
BORDER = "#303b51"
TEXT = "#eef3ff"
MUTED = "#95a5bb"
GREEN = "#35dc93"
RED = "#ff6d78"
SIDEBAR = "#0c1220"
ACCENT_BG = "#262044"
FONT = "Segoe UI"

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


def garage_sections(groups):
    """Preserve exact CarSetup source hierarchy and order; no guessed car-wide tabs."""
    sections = {}
    for rows in groups.values():
        for item in rows:
            path = item.get("path") or ()
            if path:
                sections.setdefault(str(path[0]), []).append(item)
    return sections


def mklabel(parent, text, size=10, fg=TEXT, bg=None, bold=False, **kwargs):
    return tk.Label(
        parent, text=text, fg=fg, bg=bg or parent.cget("bg"),
        font=("Segoe UI", size, "bold" if bold else "normal"), **kwargs,
    )


def panel(parent, title=None, subtitle=None, *, bg=SURFACE, accent=False):
    """Reusable spacious dark card, used consistently on all screens."""
    outer = tk.Frame(parent, bg=bg, highlightthickness=1,
                     highlightbackground=PURPLE if accent else BORDER)
    if title:
        h = tk.Frame(outer, bg=bg)
        h.pack(fill="x", padx=18, pady=(15, 9))
        mklabel(h, title, 13, TEXT, bg=bg, bold=True).pack(anchor="w")
        if subtitle:
            mklabel(h, subtitle, 9, MUTED, bg=bg).pack(anchor="w", pady=(4, 0))
        tk.Frame(outer, height=1, bg=BORDER).pack(fill="x", padx=16)
    return outer


def action_button(parent, text, command=None, *, primary=False, compact=False):
    return tk.Button(
        parent, text=text, command=command, bg=PURPLE if primary else SURFACE_2,
        fg=TEXT, activebackground="#8856ef" if primary else "#303b53",
        activeforeground=TEXT, bd=0, relief="flat", cursor="hand2",
        font=(FONT, 10, "bold"), padx=21 if not compact else 12,
        pady=11 if not compact else 7, highlightthickness=0,
    )


class Dashboard:
    def __init__(self, root, version):
        self.root = root
        self.mode = "Garage Setup"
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
        root.geometry("1540x900")
        root.minsize(1160, 720)
        root.option_add("*Font", "Segoe UI 10")
        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True)

        self.sidebar = tk.Frame(body, bg=SIDEBAR, width=244)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        brand = tk.Frame(self.sidebar, bg=SIDEBAR)
        brand.pack(fill="x", padx=19, pady=(26, 16))
        mklabel(brand, "◢", 30, PURPLE_LIGHT, bg=SIDEBAR,
                bold=True).pack(side="left", padx=(0, 10))
        name = tk.Frame(brand, bg=SIDEBAR)
        name.pack(side="left", fill="x")
        mklabel(name, "Race Engineer", 17, TEXT, bg=SIDEBAR,
                bold=True).pack(anchor="w")
        mklabel(name, version + "  •  BETA", 9, MUTED,
                bg=SIDEBAR).pack(anchor="w", pady=(3, 0))
        tk.Frame(self.sidebar, bg=BORDER, height=1).pack(
            fill="x", padx=18, pady=(4, 18))
        mklabel(self.sidebar, "WORKSPACE", 9, MUTED, bg=SIDEBAR,
                bold=True).pack(anchor="w", padx=23, pady=(0, 10))
        navigation = (
            ("▦", "Dashboard", True),
            ("◷", "Lap Analysis", True),
            ("◎", "Driver Analysis", True),
            ("◇", "Track Guide", True),
            ("⚒", "Setup Engineer", True),
            ("〽", "Car Dynamics", True),
            ("⚙", "Settings", True),
        )
        for symbol, page, enabled in navigation:
            row = tk.Frame(self.sidebar, bg=SIDEBAR, cursor="hand2")
            row.pack(fill="x", padx=10, pady=3)
            marker = tk.Frame(row, bg=SIDEBAR, width=4)
            marker.pack(side="left", fill="y")
            glyph = mklabel(row, symbol, 16, MUTED, bg=SIDEBAR, width=3)
            glyph.pack(side="left", padx=(11, 0), pady=10)
            item = mklabel(row, page, 11, MUTED, bg=SIDEBAR,
                           bold=False, anchor="w")
            item.pack(side="left", fill="x", expand=True, padx=(2, 8))
            self.side_buttons[page] = (row, marker, glyph, item)
            if enabled:
                for child in (row, marker, glyph, item):
                    child.bind("<Button-1>", lambda _e, p=page: self.show_page(p))
        tk.Frame(self.sidebar, bg=BORDER, height=1).pack(
            side="bottom", fill="x", padx=15, pady=(0, 12))
        self.sidebar_connection = panel(self.sidebar)
        self.sidebar_connection.pack(side="bottom", fill="x",
                                     padx=13, pady=(0, 14))
        mklabel(self.sidebar_connection, "●  LIVE CONNECTION",
                10, GREEN, bg=SURFACE, bold=True).pack(
            anchor="w", padx=14, pady=(14, 6))
        self.sidebar_session = mklabel(
            self.sidebar_connection, "Waiting for iRacing\nTelemetry is local",
            9, MUTED, bg=SURFACE, justify="left", wraplength=178)
        self.sidebar_session.pack(anchor="w", padx=14, pady=(0, 14))

        self.content = tk.Frame(body, bg=BG)
        self.content.pack(side="left", fill="both", expand=True)

        # Global session bar is persistent and shared by all pages.
        topbar = tk.Frame(self.content, bg=BG)
        topbar.pack(fill="x", padx=24, pady=(17, 13))
        titles = tk.Frame(topbar, bg=BG)
        titles.pack(side="left")
        self.page_title = mklabel(titles, "Setup Engineer", 20, TEXT,
                                  bold=True)
        self.page_title.pack(anchor="w")
        self.page_subtitle = mklabel(
            titles, "Analyze  •  Adjust  •  Validate", 10, MUTED)
        self.page_subtitle.pack(anchor="w", pady=(3, 0))
        self.status = mklabel(topbar, "●  Waiting for iRacing",
                              11, MUTED, anchor="e")
        self.status.pack(side="right", padx=8)
        tk.Frame(self.content, bg=BORDER, height=1).pack(fill="x")

        session = tk.Frame(self.content, bg=BG)
        session.pack(fill="x", padx=24, pady=(14, 13))
        session_row = tk.Frame(session, bg=BG)
        session_row.pack(fill="x")
        self.car = self._metric(session_row, "CAR", "Waiting for iRacing", 15)
        self.track = self._metric(session_row, "TRACK", "—", 15)
        self.metrics = self._metric(session_row, "LIVE TELEMETRY", "—", 12)
        self.controls = self._metric(session_row, "PEDALS / FUEL", "—", 11)

        self.frames = {}
        for page in ("Dashboard", "Lap Analysis", "Driver Analysis",
                     "Track Guide", "Setup Engineer", "Car Dynamics", "Settings"):
            self.frames[page] = tk.Frame(self.content, bg=BG)

        self._build_setup(self.frames["Setup Engineer"])
        self._build_analysis(self.frames["Lap Analysis"])
        self._build_driver_analysis(self.frames["Driver Analysis"])
        self._build_track_guide(self.frames["Track Guide"])
        self._build_home(self.frames["Dashboard"])
        self._build_car_dynamics(self.frames["Car Dynamics"])
        self._build_settings(self.frames["Settings"])

        self.info = mklabel(self.content,
                            "iRacing SDK data  •  Local recording  •  No setup auto-writes",
                            9, MUTED)
        self.info.pack(side="bottom", fill="x", padx=27, pady=(1, 10))
        self.bar = tk.Frame(self.content, bg=BG)
        self.bar.pack(side="bottom", fill="x", padx=26, pady=(3, 7))
        self.show_page("Setup Engineer")

    def _metric(self, parent, heading, value, size):
        card = panel(parent)
        card.pack(side="left", fill="both", expand=True, padx=(0, 10))
        mklabel(card, heading, 9, MUTED, bg=SURFACE, bold=True).pack(
            anchor="w", padx=15, pady=(12, 2))
        value_label = mklabel(card, value, size, TEXT, bg=SURFACE,
                              bold=True, anchor="w")
        value_label.pack(fill="x", padx=15, pady=(0, 13))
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

    def _build_car_dynamics(self, parent):
        header = panel(parent, "CAR DYNAMICS",
                       "Measured shock motion, ride height, wheel-speed differences and G-forces")
        header.pack(fill="x", padx=22, pady=(13, 12))
        mklabel(header, "Data is gathered from iRacing while you drive. "
                "Missing channels are marked unavailable, never guessed.",
                10, MUTED, bg=SURFACE).pack(
                    fill="x", padx=18, pady=(13, 15))
        self.car_dynamics_text = self._text_box(parent)
        self.car_dynamics_text.configure(font=(FONT, 11))
        self.car_dynamics_text.configure(state="normal")
        self.car_dynamics_text.insert("1.0",
                                      "Connect to iRacing to collect car dynamics.")
        self.car_dynamics_text.configure(state="disabled")

    def render_car_dynamics(self, report):
        self.car_dynamics_text.configure(state="normal")
        self.car_dynamics_text.delete("1.0", "end")
        self.car_dynamics_text.insert("1.0", report)
        self.car_dynamics_text.configure(state="disabled")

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
        for name in ("Garage Setup", "Recommendations", "Results"):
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
        self.results_frame = tk.Frame(workspace, bg=BG)
        mklabel(self.results_frame, "RESULTS — BEFORE & AFTER", 17,
                PURPLE_LIGHT, bold=True).pack(fill="x", padx=14, pady=(12, 8))
        self.results_text = tk.Text(
            self.results_frame, bg=SURFACE, fg=TEXT,
            font=("Consolas", 12), wrap="word", padx=20, pady=18,
            relief="flat", highlightthickness=1,
            highlightbackground="#39264f")
        self.results_text.pack(fill="both", expand=True, padx=13, pady=9)
        self.results_text.configure(state="disabled")
        self.dynamics_frame = tk.Frame(workspace, bg=BG)
        self.dynamics_text = tk.Text(
            self.dynamics_frame, bg=SURFACE, fg=TEXT, font=("Consolas", 11),
            padx=16, pady=15, wrap="word", relief="flat",
        )
        self.dynamics_text.pack(fill="both", expand=True, padx=10, pady=8)
        self.dynamics_text.insert("1.0", "Collect on-track shock, wheel and G-force telemetry.")
        self.dynamics_text.configure(state="disabled")
        self.setup_text = tk.Text(parent)  # Kept for existing engineer output; hidden.
        self.evidence_button = tk.Button(
            self.advisor_frame, text="View Evidence  →",
            command=lambda: self.show_sheet("Evidence"),
            font=("Segoe UI", 11, "bold"), bg=PURPLE, fg=TEXT,
            activebackground=PURPLE_LIGHT, activeforeground=TEXT,
            relief="flat", padx=20, pady=11)
        self.evidence_button.pack(anchor="w", padx=15, pady=(0, 12))
        self.back_button = tk.Button(
            self.dynamics_frame, text="←  Back to Recommendations",
            command=lambda: self.show_sheet("Recommendations"),
            font=("Segoe UI", 10, "bold"), bg=SURFACE_2, fg=TEXT,
            relief="flat", padx=15, pady=8)
        self.back_button.pack(before=self.dynamics_text, anchor="w", padx=10, pady=(4, 0))
        self.show_sheet("Recommendations")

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
        self.render_car_dynamics(report)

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
        self.page_title.configure(text=page)
        subtitles = {
            "Dashboard": "Live session overview  •  Race telemetry",
            "Lap Analysis": "Lap times  •  Sector comparisons  •  Consistency",
            "Driver Analysis": "Measured driving habits  •  Coaching insights",
            "Track Guide": "Track sectors  •  Corner observations",
            "Setup Engineer": "Find it in the garage  •  Test it  •  Measure the result",
            "Car Dynamics": "Suspension  •  Wheel speed  •  G-forces",
            "Settings": "Display preferences  •  Local data",
        }
        self.page_subtitle.configure(text=subtitles.get(page, "Race Engineer"))
        for name, (row, marker, glyph, item) in self.side_buttons.items():
            active = name == page
            bg = ACCENT_BG if active else SIDEBAR
            marker.configure(bg=PURPLE if active else SIDEBAR)
            for widget in (row, glyph, item):
                widget.configure(bg=bg)
            glyph.configure(fg=PURPLE_LIGHT if active else MUTED)
            item.configure(fg=TEXT if active else MUTED)

    def show_sheet(self, name):
        if name not in ("Garage Setup", "Recommendations", "Results", "Evidence"):
            name = "Garage Setup"
        self.mode = name
        for key, button in self.sheet_buttons.items():
            button.configure(
                bg=PURPLE if key == name else SURFACE_2,
                highlightbackground=PURPLE_LIGHT if key == name else "#362747",
            )
        self.sheet_container.pack_forget()
        self.side_reco.pack_forget()
        self.advisor_frame.pack_forget()
        self.dynamics_frame.pack_forget()
        self.results_frame.pack_forget()
        if name == "Garage Setup":
            self.sheet_container.pack(fill="both", expand=True)
            self.render_sheet(self.setup_data or {})
        elif name == "Recommendations":
            self.advisor_frame.pack(side="left", fill="both", expand=True)
            self.side_reco.pack(side="right", fill="y", padx=(12, 0))
        elif name == "Results":
            self.results_frame.pack(fill="both", expand=True)
        else:
            self.dynamics_frame.pack(fill="both", expand=True)

    def render_sheet(self, groups):
        self.setup_data = groups
        if self.mode != "Garage Setup":
            return
        for child in self.grid_host.winfo_children():
            child.destroy()
        sections = garage_sections(groups)
        if not sections:
            mklabel(self.grid_host,
                    "No garage settings available. Connect to iRacing and open "
                    "the current car's garage; missing fields will not be invented.",
                    12, MUTED, wraplength=850, justify="left").pack(
                fill="x", padx=15, pady=18)
            return
        mklabel(self.grid_host,
                "SECTIONS AND FIELD NAMES FROM IRACING CARSETUP DATA. "
                "THE ACTUAL GARAGE SCREEN/TAB LOCATION IS NOT GUARANTEED.",
                10, MUTED, wraplength=920, justify="left").pack(
            fill="x", padx=10, pady=(8, 13))
        for section, rows in sections.items():
            card = tk.Frame(self.grid_host, bg=SURFACE,
                            highlightthickness=1, highlightbackground="#392749")
            card.pack(fill="x", padx=8, pady=(0, 12))
            mklabel(card, section.upper(), 13, PURPLE_LIGHT,
                    bg=SURFACE, bold=True).pack(fill="x", padx=15, pady=(12, 8))
            for row in rows:
                path = row.get("path") or ()
                location = "  →  ".join(str(x) for x in path[1:])
                is_target = bool(row.get("reason"))
                bg = "#362348" if is_target else SURFACE
                line = tk.Frame(card, bg=bg)
                line.pack(fill="x", padx=8, pady=2)
                mklabel(line, location or row["label"], 10, TEXT,
                        bg=bg, width=53, anchor="w").pack(
                    side="left", padx=8, pady=6)
                mklabel(line, "Current: " + garage_value(row["current"], self.units.get()),
                        10, TEXT, bg=bg, width=23, anchor="w").pack(side="left")
                if is_target:
                    mklabel(line, "TEST: " + garage_value(row["suggested"], self.units.get()),
                            10, GREEN, bg=bg, bold=True).pack(side="left")
                    mklabel(card, "WHY: " + str(row["reason"]),
                            9, PURPLE_LIGHT, bg=SURFACE,
                            wraplength=920, justify="left").pack(
                        fill="x", padx=16, pady=(0, 6))
        self.sheet_canvas.yview_moveto(0)

    def render_results(self, content):
        self.results_text.configure(state="normal")
        self.results_text.delete("1.0", "end")
        self.results_text.insert("1.0", content)
        self.results_text.configure(state="disabled")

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

    def update_recommendation(self, findings, car, track, garage_rows=None):
        if not findings:
            self.goal_value.configure(text="No supported experiment yet. Collect clean laps.")
            self.changes_value.configure(
                text="No matching garage adjustment found. Nothing to change yet.")
            self.expected_value.configure(
                text="The application will not invent an adjustment. View Evidence "
                     "to see the telemetry currently available.")
            return
        finding = findings[0]
        self.goal_value.configure(
            text=str(finding.get("signal", "Repeatable steering behavior"))
                 + " near " + f"{finding.get('pct', 0):.1f}%" + " of the lap.")
        proposed = [r for rows in (garage_rows or {}).values()
                    for r in rows if r.get("reason")]
        if proposed:
            row = proposed[0]
            place = " → ".join(str(x) for x in row.get("path", ()))
            self.changes_value.configure(
                text="FIND IN IRACING CARSETUP:\\n" + place
                     + "\\n\\nCURRENT: " + str(row["current"])
                     + "     TEST: " + str(row["suggested"]))
            self.expected_value.configure(
                text=str(row["reason"])
                     + "\\n\\nConfirm the exact location, legal range and step in "
                       "the iRacing garage. Try one change and compare clean laps.")
        else:
            self.changes_value.configure(
                text=str(finding.get("setting", "Suggested investigation"))
                     + "\\nNo matching adjustable iRacing CarSetup field is available.")
            self.expected_value.configure(
                text="No numeric target. Verify the adjustment exists on this car. "
                     "Review the telemetry evidence before making a change.")
