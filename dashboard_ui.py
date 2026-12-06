"""Race Engineer desktop dashboard — modern dark garage layout.

The screen is deliberately visually organized like the approved design.
No placeholder numeric values are presented as actual setup telemetry.
"""
import re
import tkinter as tk
from tkinter import ttk
from gr86_handling_knowledge import SYMPTOMS
from units import garage_value

# Modern midnight graphite palette. Purple is reserved for interactive accents.
BG = "#090911"
SURFACE = "#141421"
SURFACE_2 = "#1d1b2b"
PURPLE = "#8128db"
PURPLE_LIGHT = "#d0a0ff"
BORDER = "#39304e"
TEXT = "#f5f2fa"
MUTED = "#a9a3b8"
GREEN = "#39eb88"
RED = "#ff6d78"
SIDEBAR = "#0b0b15"
ACCENT_BG = "#38205d"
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
        self.on_import_setup = None
        self.on_export_control_audit = None
        self.on_ibt_replay = None
        self.on_compare_setup = None
        self.on_engineering_goal_change = None
        self.on_garage_calibration = None
        self.on_sqlite_import = None
        self.on_handling_symptom_change = None
        self.on_team_pace = None
        self.on_admin_scan = None
        self.on_admin_collect_latest = None
        self.on_admin_choose_folder = None
        self.on_admin_export = None
        self.engineering_goal = tk.StringVar(master=root, value="balanced")
        self.handling_symptom = tk.StringVar(master=root, value=SYMPTOMS["none"])
        self.setup_approach = tk.StringVar(master=root, value="Build Setup")
        self.setup_data = None
        self.side_buttons = {}
        self.sheet_buttons = {}
        self._build(root, version)
        self.render_sheet({})

    def _build(self, root, version):
        root.configure(bg=BG)
        root.geometry("1640x930")
        root.minsize(1160, 720)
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
            ("▤", "Admin / Data", True),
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
                     "Track Guide", "Setup Engineer", "Car Dynamics", "Admin / Data", "Settings"):
            self.frames[page] = tk.Frame(self.content, bg=BG)

        self._build_setup(self.frames["Setup Engineer"])
        self._build_analysis(self.frames["Lap Analysis"])
        self._build_driver_analysis(self.frames["Driver Analysis"])
        self._build_track_guide(self.frames["Track Guide"])
        self._build_home(self.frames["Dashboard"])
        self._build_car_dynamics(self.frames["Car Dynamics"])
        self._build_settings(self.frames["Settings"])
        self._build_admin_data(self.frames["Admin / Data"])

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
        intro = panel(parent, "CLEAN LAP HISTORY",
                      "Fastest lap · Session trend · Best / last comparison")
        intro.pack(fill="x", padx=22, pady=(11, 11))
        area = panel(parent, "LAP TIMES & CONSISTENCY",
                     "Actual validated complete laps; unavailable data is never filled in")
        area.pack(fill="both", expand=True, padx=22, pady=(0, 11))
        self.diagnostic_text = self._text_box(area)
        bottom = panel(parent, "SECTOR SPLITS & DELTAS",
                       "Last lap against your recorded reference")
        bottom.pack(fill="both", expand=True, padx=22, pady=(0, 13))
        self.comparison_text = self._text_box(bottom)

    def _build_driver_analysis(self, parent):
        intro = panel(parent, "DRIVER COACH",
                      "Actionable feedback from real lap and corner observations")
        intro.pack(fill="x", padx=22, pady=(11, 12))
        mklabel(
            intro,
            "Brake  /  Throttle  /  Steering  /  Consistency  — "
            "repeatable signals only, not guessed driving faults.",
            11, MUTED, bg=SURFACE, justify="left",
        ).pack(fill="x", padx=18, pady=(12, 16))
        card = panel(parent, "COACHING INSIGHTS",
                     "Measured differences · Priority behaviors · Clean lap evidence")
        card.pack(fill="both", expand=True, padx=22, pady=(0, 14))
        self.driver_text = self._text_box(card)
        self.driver_text.configure(state="normal")
        self.driver_text.insert(
            "1.0", "Waiting for validated lap data. Drive two complete clean laps "
            "with iRacing connected.")
        self.driver_text.configure(state="disabled")

    def _build_track_guide(self, parent):
        intro = panel(parent, "TRACK GUIDE",
                      "Live track data · Sector timeline · Verified corner observations")
        intro.pack(fill="x", padx=22, pady=(11, 12))
        mklabel(
            intro, "The sector timeline below comes from iRacing's track data. "
            "A full corner-by-corner map requires validated corner segmentation.",
            10, MUTED, bg=SURFACE, justify="left", wraplength=1040
        ).pack(fill="x", padx=19, pady=(12, 14))
        strip = panel(parent, "LIVE SECTOR POSITION",
                      "Purple sectors · Green marker = your current lap position")
        strip.pack(fill="x", padx=22, pady=(0, 12))
        self.track_guide_canvas = tk.Canvas(
            strip, bg=SURFACE, height=90, bd=0,
            highlightthickness=0,
        )
        self.track_guide_canvas.pack(fill="x", padx=18, pady=(9, 14))
        self.track_guide_canvas.bind(
            "<Configure>", lambda _event: self.render_track_guide_chart())
        self.track_guide_data = {}
        detail = panel(parent, "TRACK & LAP BREAKDOWN",
                       "Current layout, official sectors and repeatable observations")
        detail.pack(fill="both", expand=True, padx=22, pady=(0, 14))
        self.track_guide_text = self._text_box(detail)
        self.track_guide_text.configure(state="normal")
        self.track_guide_text.insert(
            "1.0", "Connect to iRacing to load track metadata and sector boundaries.")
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
        hero = panel(parent, accent=True)
        hero.pack(fill="x", padx=22, pady=(14, 13))
        mklabel(hero, "RACE ENGINEER", 23, TEXT, bg=SURFACE,
                bold=True).pack(anchor="w", padx=25, pady=(22, 7))
        mklabel(hero, "Live session command center",
                13, PURPLE_LIGHT, bg=SURFACE).pack(
            anchor="w", padx=25, pady=(0, 8))
        mklabel(hero,
                "Monitor the active iRacing session, then move directly "
                "to driving analysis or setup work. All readings use the live SDK.",
                11, MUTED, bg=SURFACE, wraplength=900, justify="left"
        ).pack(anchor="w", padx=25, pady=(0, 24))
        sections = tk.Frame(parent, bg=BG)
        sections.pack(fill="x", padx=22)
        for index, (symbol, title, subtitle, target) in enumerate((
            ("◷", "Lap Analysis", "Clean lap history and sector differences", "Lap Analysis"),
            ("◎", "Driver Coach", "Braking, throttle and consistency", "Driver Analysis"),
            ("◇", "Track Guide", "Track position and corner observations", "Track Guide"),
            ("⚒", "Setup Engineer", "Find, test and measure setup changes", "Setup Engineer"),
        )):
            card = panel(sections, accent=index == 3)
            card.grid(row=index // 2, column=index % 2, sticky="nsew",
                      padx=(0, 10) if index % 2 == 0 else (0, 0),
                      pady=(0, 10))
            mklabel(card, symbol, 21, PURPLE_LIGHT, bg=SURFACE).pack(
                anchor="w", padx=18, pady=(16, 2))
            mklabel(card, title, 13, TEXT, bg=SURFACE,
                    bold=True).pack(anchor="w", padx=18)
            mklabel(card, subtitle, 10, MUTED, bg=SURFACE).pack(
                anchor="w", padx=18, pady=(5, 12))
            action_button(
                card, "Open  →", compact=True,
                command=lambda page=target: self.show_page(page)
            ).pack(anchor="w", padx=18, pady=(0, 16))
        sections.columnconfigure(0, weight=1)
        sections.columnconfigure(1, weight=1)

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

    def _build_admin_data(self, parent):
        """Local-only data collector. No upload or hidden file modification."""
        heading = panel(
            parent, "ADMIN / DATA COLLECTION",
            "Local iRacing files • Free • Read-only inventory • No cloud connection"
        )
        heading.pack(fill="x", padx=22, pady=(13, 12))
        mklabel(
            heading,
            "Find saved .ibt recordings, .sto setup files, garage HTML exports, "
            "local lap history and connected SDK channels. The iRacing SDK "
            "does not publish legal garage clicks or ARB stiffness mapping.",
            10, TEXT, bg=SURFACE, wraplength=920, justify="left",
        ).pack(fill="x", padx=18, pady=(12, 14))
        commands = tk.Frame(parent, bg=BG)
        commands.pack(fill="x", padx=22, pady=(0, 12))
        self.admin_scan_button = action_button(
            commands, "Scan iRacing Folders", primary=True,
            command=lambda: self.on_admin_scan() if self.on_admin_scan else None,
            compact=True)
        self.admin_scan_button.pack(side="left", padx=(0, 9))
        self.admin_collect_button = action_button(
            commands, "Collect Latest Supported Data",
            command=lambda: self.on_admin_collect_latest()
            if self.on_admin_collect_latest else None, compact=True)
        self.admin_collect_button.pack(side="left", padx=(0, 9))
        self.admin_folder_button = action_button(
            commands, "Choose Data Folder",
            command=lambda: self.on_admin_choose_folder()
            if self.on_admin_choose_folder else None, compact=True)
        self.admin_folder_button.pack(side="left", padx=(0, 9))
        self.admin_export_button = action_button(
            commands, "Export Redacted Report",
            command=lambda: self.on_admin_export()
            if self.on_admin_export else None, compact=True)
        self.admin_export_button.pack(side="left")
        card = panel(
            parent, "DATA READINESS",
            "Available files, SDK fields and precisely what the setup optimizer still needs"
        )
        card.pack(fill="both", expand=True, padx=22, pady=(0, 14))
        self.admin_data_text = self._text_box(card)
        self.render_admin_data(
            "Click Scan iRacing Folders to find saved telemetry and setups.\n"
            "Nothing is uploaded, changed or monitored without your action.\n"
            "Legal garage option ranges must still be verified in iRacing."
        )

    def render_admin_data(self, report):
        self.admin_data_text.configure(state="normal")
        self.admin_data_text.delete("1.0", "end")
        self.admin_data_text.insert("1.0", str(report))
        self.admin_data_text.configure(state="disabled")

    def set_admin_callbacks(self, *, scan, collect, choose_folder, export):
        self.on_admin_scan = scan
        self.on_admin_collect_latest = collect
        self.on_admin_choose_folder = choose_folder
        self.on_admin_export = export

    def _build_settings(self, parent):
        hero = panel(parent, "PREFERENCES",
                     "Personalize your Race Engineer display without altering iRacing")
        hero.pack(fill="x", padx=22, pady=(13, 14))
        units = panel(parent, "DISPLAY UNITS",
                      "Changes only how data is shown in Race Engineer")
        units.pack(fill="x", padx=22, pady=(0, 13))
        for value, title in (
            ("US", "US / Imperial  ·  mph, °F, psi, inches, pounds"),
            ("Metric", "Metric  ·  km/h, °C, kPa, mm, kg"),
        ):
            tk.Radiobutton(
                units, text=title, variable=self.units, value=value,
                command=self._units_changed,
                bg=SURFACE_2, fg=TEXT, selectcolor=PURPLE,
                activebackground=SURFACE_2, activeforeground=TEXT,
                font=(FONT, 12), anchor="w", padx=17, pady=12,
                highlightthickness=0, indicatoron=True, relief="flat"
            ).pack(fill="x", padx=17, pady=(12, 2))
        mklabel(units,
                "Unknown garage units are preserved exactly as supplied by iRacing.",
                10, MUTED, bg=SURFACE, wraplength=850, justify="left"
        ).pack(fill="x", padx=19, pady=(13, 18))
        appinfo = panel(parent, "LOCAL DATA & APPLICATION",
                        "Privacy and update behavior")
        appinfo.pack(fill="x", padx=22)
        mklabel(appinfo,
                "Telemetry is stored on this PC. Setup recommendations are "
                "experimental and never write directly to the iRacing garage. "
                "Use the update button in the application to install verified releases.",
                11, TEXT, bg=SURFACE, wraplength=890, justify="left",
        ).pack(fill="x", padx=19, pady=(16, 19))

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
        # Three high-contrast primary pages; every advanced metric remains one click away.
        hero = tk.Frame(parent, bg=BG)
        hero.pack(fill="x", padx=24, pady=(12, 10))
        heading = tk.Frame(hero, bg=BG)
        heading.pack(side="left")
        mklabel(heading, "Setup Engineer", 18, TEXT,
                bold=True).pack(anchor="w")
        mklabel(heading, "Garage-style layout  ·  Copy each suggested value into the matching iRacing control",
                10, MUTED).pack(anchor="w", pady=(3, 0))
        modes = tk.Frame(hero, bg=SURFACE, highlightthickness=1,
                         highlightbackground=BORDER)
        modes.pack(side="right")
        self.import_setup_button = action_button(
            hero, "Import .htm Setup",
            command=lambda: self.on_import_setup() if self.on_import_setup else None,
            compact=True,
        )
        self.import_setup_button.pack(side="right", padx=(0, 12), pady=5)
        self.export_audit_button = action_button(
            hero, "Export Garage Audit",
            command=lambda: (
                self.on_export_control_audit()
                if self.on_export_control_audit else None
            ),
            compact=True,
        )
        self.export_audit_button.pack(side="right", padx=(0, 9), pady=5)
        mklabel(modes, "MODE", 9, MUTED, bg=SURFACE,
                bold=True).pack(side="left", padx=(13, 8))
        self.mode_buttons = {}
        for option in ("Build Setup", "Fine Tuning"):
            button = tk.Radiobutton(
                modes, text=option, variable=self.setup_approach, value=option,
                command=self._setup_mode_changed, indicatoron=False,
                font=(FONT, 10, "bold"), bg=SURFACE_2, fg=TEXT,
                selectcolor=PURPLE, activebackground=PURPLE,
                activeforeground=TEXT, borderwidth=0, relief="flat",
                padx=16, pady=11, highlightthickness=0)
            button.pack(side="left", padx=(0, 5), pady=5)
            self.mode_buttons[option] = button

        # A compact engineering-goal selector on the existing screen; it
        # changes the what-if ranking, never simulates real car performance.
        goal_row = tk.Frame(parent, bg=BG)
        goal_row.pack(fill="x", padx=24, pady=(0, 7))
        mklabel(goal_row, "OFFLINE ENGINEERING GOAL", 9, MUTED,
                bold=True).pack(side="left", padx=(0, 13))
        self.engineering_goal_buttons = {}
        for option in ("balanced", "stable", "rotation", "traction"):
            control = tk.Radiobutton(
                goal_row, text=option.replace("_", " ").title(),
                variable=self.engineering_goal, value=option,
                command=self._engineering_goal_changed, indicatoron=False,
                font=(FONT, 9, "bold"), bg=SURFACE_2, fg=TEXT,
                selectcolor=PURPLE, activebackground=PURPLE,
                activeforeground=TEXT, borderwidth=0, relief="flat",
                padx=11, pady=6, highlightthickness=0,
            )
            control.pack(side="left", padx=(0, 5))
            self.engineering_goal_buttons[option] = control
        self.import_ibt_button = action_button(
            goal_row, "Replay .ibt Laps",
            command=lambda: self.on_ibt_replay() if self.on_ibt_replay else None,
            compact=True,
        )
        self.import_ibt_button.pack(side="right", padx=(12, 2))
        self.compare_setup_button = action_button(
            goal_row, "Compare .htm Setups",
            command=lambda: self.on_compare_setup() if self.on_compare_setup else None,
            compact=True,
        )
        self.compare_setup_button.pack(side="right", padx=(9, 2))
        # Learning happens passively during ordinary garage use; do not make
        # drivers go through the legacy click-and-restore calibration wizard.
        self.sqlite_import_button = action_button(
            goal_row, "Analyze SQLite",
            command=lambda: self.on_sqlite_import() if self.on_sqlite_import else None,
            compact=True,
        )
        self.sqlite_import_button.pack(side="right", padx=(9, 4))
        # One handling description from the DRIVER; unlike the former
        # calibration wizard, no user needs to teach individual click effects.
        handling_row = tk.Frame(parent, bg=BG)
        handling_row.pack(fill="x", padx=24, pady=(0, 7))
        mklabel(handling_row, "GR86 HANDLING ISSUE", 9, MUTED,
                bold=True).pack(side="left", padx=(0, 12))
        self.handling_dropdown = ttk.Combobox(
            handling_row, textvariable=self.handling_symptom, state="readonly",
            width=49, values=list(SYMPTOMS.values()),
            font=(FONT, 10))
        self.handling_dropdown.pack(side="left", pady=2)
        self.handling_dropdown.bind(
            "<<ComboboxSelected>>",
            lambda _e: self.on_handling_symptom_change()
            if self.on_handling_symptom_change else None)
        self.team_pace_button = action_button(
            handling_row, "Team / Pace Targets",
            command=lambda: self.on_team_pace() if self.on_team_pace else None,
            compact=True)
        self.team_pace_button.pack(side="right", padx=(9, 4))

        tabs = tk.Frame(parent, bg=BG)
        tabs.pack(fill="x", padx=24, pady=(0, 11))
        for index, name in enumerate(("Garage Setup", "Recommendations", "Results")):
            tab = tk.Frame(tabs, bg=SURFACE_2,
                           highlightthickness=1, highlightbackground=BORDER,
                           cursor="hand2")
            tab.pack(side="left", fill="x", expand=True,
                     padx=(0 if index == 0 else 5, 5 if index < 2 else 0))
            marker = tk.Frame(tab, bg=SURFACE_2, height=3)
            marker.pack(side="bottom", fill="x")
            caption = mklabel(tab, ("0" + str(index + 1) + "   ") + name,
                              12, MUTED, bg=SURFACE_2, bold=True)
            caption.pack(pady=13)
            for child in (tab, caption, marker):
                child.bind("<Button-1>", lambda _e, page=name: self.show_sheet(page))
            self.sheet_buttons[name] = (tab, caption, marker)

        self.setup_sheet_status = mklabel(
            parent, "Connect to iRacing to read actual garage values.",
            10, MUTED)
        self.setup_sheet_status.pack(fill="x", padx=26, pady=(0, 7))

        workspace = tk.Frame(parent, bg=BG)
        workspace.pack(fill="both", expand=True, padx=20, pady=(0, 4))

        # GARAGE SETUP — mirrors source hierarchy, not a fabricated universal garage.
        self.sheet_container = tk.Frame(workspace, bg=BG)
        # The scrollable garage sheet and the instruction card are side by side.
        # Recommendations are rendered from the actual SDK CarSetup paths.
        garage_left = tk.Frame(self.sheet_container, bg=BG)
        garage_left.pack(side="left", fill="both", expand=True)
        self.garage_guide = tk.Frame(self.sheet_container, bg=BG, width=322)
        self.garage_guide.pack(side="right", fill="y", padx=(12, 0))
        self.garage_guide.pack_propagate(False)
        guide_card = panel(self.garage_guide, "PRIMARY INVESTIGATION",
                           "Follow the exact field path in your iRacing garage",
                           accent=True)
        guide_card.pack(fill="x", pady=(3, 12))
        self.garage_guide_title = mklabel(
            guide_card, "Waiting for a supported recommendation",
            12, PURPLE_LIGHT, bg=SURFACE, bold=True,
            justify="left", anchor="w", wraplength=265)
        self.garage_guide_title.pack(fill="x", padx=13, pady=(14, 9))
        self.garage_guide_path = mklabel(
            guide_card, "Connect to iRacing to read this car's actual garage location.",
            10, TEXT, bg=SURFACE, justify="left",
            anchor="w", wraplength=265)
        self.garage_guide_path.pack(fill="x", padx=13, pady=(0, 12))
        self.garage_guide_values = mklabel(
            guide_card, "CURRENT  —\nSUGGESTED  —",
            12, GREEN, bg=SURFACE, bold=True, justify="left",
            anchor="w", wraplength=265)
        self.garage_guide_values.pack(fill="x", padx=13, pady=(0, 15))
        guide_steps = panel(
            self.garage_guide, "COPY INTO IRACING",
            "Use the real garage field labels for your selected car")
        guide_steps.pack(fill="x")
        self.garage_guide_steps = mklabel(
            guide_steps,
            "1. Open the garage in iRacing.\n\n"
            "2. Locate the highlighted setting.\n\n"
            "3. Enter the suggested value only after checking legal steps.\n\n"
            "4. Run clean laps to compare the result.",
            10, TEXT, bg=SURFACE, anchor="nw",
            justify="left", wraplength=265)
        self.garage_guide_steps.pack(fill="x", padx=13, pady=(13, 17))
        self.sheet_canvas = tk.Canvas(
            garage_left, bg=BG, bd=0, highlightthickness=0)
        scroll = tk.Scrollbar(
            garage_left, orient="vertical",
            command=self.sheet_canvas.yview, bg=SURFACE_2,
            troughcolor=BG)
        self.sheet_canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.sheet_canvas.pack(side="left", fill="both", expand=True)
        self.grid_host = tk.Frame(self.sheet_canvas, bg=BG)
        wid = self.sheet_canvas.create_window(
            0, 0, window=self.grid_host, anchor="nw")
        self.grid_host.bind(
            "<Configure>", lambda _e: self.sheet_canvas.configure(
                scrollregion=self.sheet_canvas.bbox("all")))
        self.sheet_canvas.bind(
            "<Configure>", lambda event: self.sheet_canvas.itemconfig(
                wid, width=event.width))
        self.sheet_canvas.bind(
            "<Enter>", lambda _e: self.sheet_canvas.bind_all(
                "<MouseWheel>", lambda e: self.sheet_canvas.yview_scroll(
                    -int(e.delta / 120), "units")))
        self.sheet_canvas.bind(
            "<Leave>", lambda _e: self.sheet_canvas.unbind_all("<MouseWheel>"))

        # RECOMMENDATIONS — one large actionable card; no giant wall of text.
        self.advisor_frame = tk.Frame(workspace, bg=BG)
        spotlight = panel(self.advisor_frame, accent=True)
        spotlight.pack(fill="x", padx=5, pady=(4, 13))
        badge = tk.Frame(spotlight, bg=ACCENT_BG)
        badge.pack(fill="x")
        mklabel(badge, "✦  RECOMMENDED NEXT EXPERIMENT", 11,
                PURPLE_LIGHT, bg=ACCENT_BG, bold=True).pack(
            anchor="w", padx=19, pady=(12, 12))
        self.goal_value = mklabel(
            spotlight, "Waiting for repeatable telemetry evidence...",
            13, TEXT, bg=SURFACE, anchor="w", justify="left",
            wraplength=860)
        self.goal_value.pack(fill="x", padx=19, pady=(19, 15))
        tk.Frame(spotlight, bg=BORDER, height=1).pack(fill="x", padx=19)
        mklabel(spotlight, "FIND THIS SETTING IN THE IRACING GARAGE",
                9, MUTED, bg=SURFACE, bold=True).pack(
            anchor="w", padx=19, pady=(16, 4))
        self.changes_value = mklabel(
            spotlight, "No supported garage adjustment found yet.",
            17, TEXT, bg=SURFACE, anchor="w", justify="left",
            wraplength=840, bold=True)
        self.changes_value.pack(fill="x", padx=19, pady=(0, 20))

        explainer = panel(self.advisor_frame, "WHY THIS CHANGE?",
                         "Telemetry signal · Proposed experiment · Verification steps")
        explainer.pack(fill="x", padx=5, pady=(0, 12))
        self.expected_value = mklabel(
            explainer, "Drive clean laps to collect evidence.",
            11, TEXT, bg=SURFACE, justify="left",
            anchor="w", wraplength=870)
        self.expected_value.pack(fill="x", padx=19, pady=(15, 18))

        self.plan_status_card = panel(self.advisor_frame, "TEST WORKFLOW",
                                      "1. Save baseline    2. Change one item    3. Compare clean laps")
        self.plan_status_card.pack(fill="x", padx=5, pady=(0, 13))
        self.plan_status = mklabel(
            self.plan_status_card,
            "Collect repeatable evidence, then run an A/B test.",
            11, MUTED, bg=SURFACE, justify="left", wraplength=850)
        self.plan_status.pack(fill="x", padx=19, pady=(13, 16))
        self.pace_value = mklabel(
            self.plan_status_card,
            "Pace targets — no matched team / leaderboard benchmarks yet.",
            10, GREEN, bg=SURFACE, justify="left", anchor="w",
            wraplength=850)
        self.pace_value.pack(fill="x", padx=19, pady=(0, 13))

        controls = tk.Frame(self.advisor_frame, bg=BG)
        controls.pack(fill="x", padx=5, pady=(5, 3))
        self.next_setup_button = action_button(
            controls, "Next supported suggestion", primary=True)
        self.next_setup_button.configure(state="disabled")
        self.next_setup_button.pack(side="left", padx=(0, 12))
        self.evidence_button = action_button(
            controls, "View telemetry evidence  →",
            command=lambda: self.show_sheet("Evidence"))
        self.evidence_button.pack(side="left")

        # RESULTS — measured lap data, not an invented predicted gain.
        self.results_frame = tk.Frame(workspace, bg=BG)
        result_head = panel(
            self.results_frame, "BEFORE & AFTER",
            "Automatic comparison after a detected iRacing garage change")
        result_head.pack(fill="x", padx=5, pady=(4, 12))
        mklabel(result_head,
                "Drive at least two validated clean laps before and after "
                "one adjustment. Compare pace and conditions.",
                11, TEXT, bg=SURFACE, wraplength=950,
                justify="left").pack(fill="x", padx=19, pady=(12, 17))
        result_content = panel(self.results_frame, "EXPERIMENT RESULTS")
        result_content.pack(fill="both", expand=True, padx=5, pady=(0, 9))
        self.results_text = tk.Text(
            result_content, bg=SURFACE, fg=TEXT, font=("Consolas", 12),
            wrap="word", padx=18, pady=16, relief="flat",
            borderwidth=0, insertbackground=PURPLE_LIGHT)
        self.results_text.pack(fill="both", expand=True, padx=8, pady=(7, 9))
        self.results_text.configure(state="disabled")

        # EVIDENCE — advanced data deliberately hidden by default.
        self.dynamics_frame = tk.Frame(workspace, bg=BG)
        evidence_top = tk.Frame(self.dynamics_frame, bg=BG)
        evidence_top.pack(fill="x", pady=(4, 10))
        action_button(
            evidence_top, "←  Back to recommendation",
            command=lambda: self.show_sheet("Recommendations")
        ).pack(side="left", padx=5)
        detail = panel(self.dynamics_frame, "TELEMETRY EVIDENCE",
                       "Shock movement · Chassis height · Wheel speeds · G-forces")
        detail.pack(fill="both", expand=True, padx=5)
        self.dynamics_text = tk.Text(
            detail, bg=SURFACE, fg=TEXT, font=("Consolas", 11),
            padx=19, pady=17, wrap="word", borderwidth=0,
            relief="flat")
        self.dynamics_text.pack(fill="both", expand=True, padx=10, pady=10)
        self.dynamics_text.insert(
            "1.0", "Collect on-track data for a measured evidence report.")
        self.dynamics_text.configure(state="disabled")

        self.side_reco = self.advisor_frame
        # Legacy data sinks remain for main.py while the new UI displays cards.
        self.advisor_text = tk.Text(parent)
        self.setup_text = tk.Text(parent)
        self.summary_text = None
        self.show_sheet("Garage Setup")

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

    def set_import_setup_callback(self, callback):
        self.on_import_setup = callback

    def set_ibt_replay_callback(self, callback):
        self.on_ibt_replay = callback

    def set_compare_setup_callback(self, callback):
        self.on_compare_setup = callback

    def set_export_control_audit_callback(self, callback):
        self.on_export_control_audit = callback

    def _engineering_goal_changed(self):
        if self.on_engineering_goal_change:
            self.on_engineering_goal_change(self.engineering_goal.get())

    def set_engineering_goal_callback(self, callback):
        self.on_engineering_goal_change = callback

    def set_garage_calibration_callback(self, callback):
        # Maintained for optional diagnostics; no wizard on the main screen.
        self.on_garage_calibration = callback

    def set_sqlite_import_callback(self, callback):
        self.on_sqlite_import = callback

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
            "Admin / Data": "Inspect iRacing files  •  Import saved evidence  •  Report missing data",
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
        if name not in ("Recommendations", "Garage Setup", "Results", "Evidence"):
            name = "Recommendations"
        self.mode = name
        for key, (tab, caption, marker) in self.sheet_buttons.items():
            active = key == name or (name == "Evidence" and key == "Recommendations")
            color = ACCENT_BG if active else SURFACE_2
            tab.configure(bg=color,
                          highlightbackground=PURPLE if active else BORDER)
            caption.configure(bg=color, fg=TEXT if active else MUTED)
            marker.configure(bg=PURPLE if active else color)
        for frame in (self.sheet_container, self.advisor_frame,
                      self.results_frame, self.dynamics_frame):
            frame.pack_forget()
        chosen = {"Recommendations": self.advisor_frame,
                  "Garage Setup": self.sheet_container,
                  "Results": self.results_frame,
                  "Evidence": self.dynamics_frame}[name]
        chosen.pack(fill="both", expand=True)
        if name == "Garage Setup":
            self.render_sheet(self.setup_data or {})

    def render_sheet(self, groups):
        """Show real iRacing CarSetup hierarchy in a compact garage layout.

        Sections and field names are taken from SDK data, never from a generic
        mockup that may place controls in the wrong tab for a given car.
        """
        self.setup_data = groups
        if self.mode != "Garage Setup":
            return
        for child in self.grid_host.winfo_children():
            child.destroy()
        sections = garage_sections(groups)
        top = panel(
            self.grid_host, "IRACING GARAGE • CURRENT CAR",
            "The sections and setting names below follow the connected car's CarSetup data")
        top.pack(fill="x", padx=4, pady=(3, 10))
        mklabel(
            top,
            "CURRENT = actual garage value    •    SUGGESTED = verified target or inspection    "
            "•    Purple rows = areas to review, not necessarily changes",
            10, MUTED, bg=SURFACE, wraplength=950, justify="left"
        ).pack(fill="x", padx=13, pady=(11, 12))
        if not sections:
            empty = panel(
                self.grid_host, "WAITING FOR GARAGE DATA",
                "The current car has not provided readable setup fields yet.")
            empty.pack(fill="x", padx=4)
            mklabel(
                empty, "Open an iRacing session to read the actual setup. "
                "No demonstration values are presented as live settings.",
                11, MUTED, bg=SURFACE, wraplength=800, justify="left"
            ).pack(fill="x", padx=14, pady=(12, 16))
            return

        # Arrange real iRacing sections in two equal columns. Within each
        # section, retain the exact source row ordering and nested path.
        columns = tk.Frame(self.grid_host, bg=BG)
        columns.pack(fill="x", padx=4, pady=(0, 10))
        columns.grid_columnconfigure(0, weight=1, uniform="garage")
        columns.grid_columnconfigure(1, weight=1, uniform="garage")
        for section_index, (section, rows) in enumerate(sections.items()):
            count = sum(bool(row.get("reason")) for row in rows)
            card = panel(
                columns, section.upper(),
                f"{len(rows)} iRacing settings"
                + (f"  •  {count} highlighted review(s)" if count else ""),
                accent=bool(count))
            card.grid(
                row=section_index // 2, column=section_index % 2,
                sticky="nsew", padx=(0, 8) if section_index % 2 == 0 else (8, 0),
                pady=(0, 12))
            header = tk.Frame(card, bg=SURFACE_2)
            header.pack(fill="x", padx=9, pady=(10, 2))
            header.grid_columnconfigure(0, weight=1)
            for col, (title, width) in enumerate((
                ("GARAGE SETTING", 21), ("CURRENT", 12), ("SUGGESTED", 13)
            )):
                mklabel(header, title, 8, MUTED, bg=SURFACE_2,
                        bold=True, anchor="w", width=width).grid(
                    row=0, column=col, sticky="w", padx=4, pady=7)
            for index, row in enumerate(rows):
                changed = bool(row.get("reason"))
                bg = ACCENT_BG if changed else (
                    SURFACE if index % 2 == 0 else "#191725")
                line = tk.Frame(card, bg=bg,
                                highlightthickness=1 if changed else 0,
                                highlightbackground=PURPLE)
                line.pack(fill="x", padx=9, pady=1)
                line.grid_columnconfigure(0, weight=1)
                path = row.get("path") or ()
                # Keep all intermediate garage labels: controls with identical
                # leaf names can belong to different corners or sub-panels.
                location = " › ".join(str(p) for p in path[1:])
                if not location:
                    location = str(row.get("label", ""))
                mklabel(
                    line, location, 9, TEXT, bg=bg, anchor="w",
                    justify="left", wraplength=270).grid(
                    row=0, column=0, sticky="ew", padx=4, pady=7)
                mklabel(
                    line, garage_value(row.get("current", "—"), self.units.get()),
                    9, TEXT, bg=bg, anchor="w", width=12).grid(
                    row=0, column=1, sticky="w", padx=4)
                proposed = (
                    garage_value(row.get("suggested", "—"), self.units.get())
                    if changed else "—")
                mklabel(
                    line, proposed, 9, GREEN if changed else MUTED,
                    bg=bg, anchor="w", bold=changed, width=13).grid(
                    row=0, column=2, sticky="w", padx=4)
                if changed:
                    mklabel(
                        card, "↳ " + str(row["reason"]), 9,
                        PURPLE_LIGHT, bg=SURFACE, justify="left",
                        wraplength=445).pack(
                        fill="x", padx=12, pady=(3, 9))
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
        # The garage-side copy guide mirrors existing recommendation data;
        # it does not compute, apply, or change setup recommendations.
        proposed_for_guide = [
            row for rows in (garage_rows or {}).values()
            for row in rows if row.get("reason")
        ]
        if proposed_for_guide:
            guide_row = proposed_for_guide[0]
            path = guide_row.get("path") or ()
            self.garage_guide_title.configure(
                text=str(guide_row.get("label") or (path[-1] if path else "Suggested change")))
            self.garage_guide_path.configure(
                text="IRACING GARAGE LOCATION\n" + "  ›  ".join(map(str, path)))
            self.garage_guide_values.configure(
                text="CURRENT   " + str(guide_row.get("current", "—"))
                     + "\nSUGGESTED   " + str(guide_row.get("suggested", "—")))
            inspect_only = str(guide_row.get("suggested", "")).startswith("Inspect only")
            if inspect_only:
                instructions = (
                    "1. Review this telemetry-supported investigation.\n\n"
                    "2. Find the displayed field in the iRacing garage.\n\n"
                    "3. No validated numerical change is available yet.\n\n"
                    "4. Do not guess values or edit locked controls."
                )
            else:
                instructions = (
                    "1. Confirm this option is editable in the current session.\n\n"
                    "2. Verify the displayed selectable value.\n\n"
                    "3. Apply one legal change manually.\n\n"
                    "4. Compare new clean laps against the baseline."
                )
            self.garage_guide_steps.configure(text=instructions)
        else:
            self.garage_guide_title.configure(text="No supported adjustment yet")
            self.garage_guide_path.configure(
                text="No matching adjustable field has been identified.")
            self.garage_guide_values.configure(text="CURRENT  —\nSUGGESTED  —")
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
                text="FIND IN IRACING CARSETUP:\n" + place
                     + "\n\nCURRENT: " + str(row["current"])
                     + "     TEST: " + str(row["suggested"]))
            self.expected_value.configure(
                text=str(row["reason"])
                     + "\n\nConfirm the exact location, legal range and step in "
                       "the iRacing garage. Try one change and compare clean laps.")
        else:
            self.changes_value.configure(
                text=str(finding.get("setting", "Suggested investigation"))
                     + "\nNo matching adjustable iRacing CarSetup field is available.")
            self.expected_value.configure(
                text="No numeric target. Verify the adjustment exists on this car. "
                     "Review the telemetry evidence before making a change.")
