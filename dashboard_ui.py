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
        mklabel(heading, "Setup workspace", 18, TEXT,
                bold=True).pack(anchor="w")
        mklabel(heading, "One adjustment at a time · Follow the real iRacing garage hierarchy",
                10, MUTED).pack(anchor="w", pady=(3, 0))
        modes = tk.Frame(hero, bg=SURFACE, highlightthickness=1,
                         highlightbackground=BORDER)
        modes.pack(side="right")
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

        tabs = tk.Frame(parent, bg=BG)
        tabs.pack(fill="x", padx=24, pady=(0, 11))
        for index, name in enumerate(("Recommendations", "Garage Setup", "Results")):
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
        self.sheet_canvas = tk.Canvas(
            self.sheet_container, bg=BG, bd=0, highlightthickness=0)
        scroll = tk.Scrollbar(
            self.sheet_container, orient="vertical",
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
        self.setup_data = groups
        if self.mode != "Garage Setup":
            return
        for child in self.grid_host.winfo_children():
            child.destroy()
        sections = garage_sections(groups)
        top = panel(self.grid_host, "IRACING GARAGE SETUP",
                    "Field names and nesting come from the connected car's CarSetup data")
        top.pack(fill="x", padx=5, pady=(3, 13))
        mklabel(
            top,
            "Purple highlighted fields are proposed experiments. "
            "Confirm the actual iRacing screen and legal increment before changing.",
            10, MUTED, bg=SURFACE, wraplength=950, justify="left"
        ).pack(fill="x", padx=18, pady=(12, 15))
        if not sections:
            empty = panel(
                self.grid_host, "WAITING FOR GARAGE DATA",
                "The current car has not provided readable setup fields yet.")
            empty.pack(fill="x", padx=5)
            mklabel(
                empty,
                "Open an iRacing session and inspect the car's garage. "
                "Race Engineer will not invent missing setup values.",
                12, MUTED, bg=SURFACE, wraplength=850,
                justify="left"
            ).pack(fill="x", padx=19, pady=(16, 20))
            return
        for section, rows in sections.items():
            count = sum(bool(row.get("reason")) for row in rows)
            card = panel(
                self.grid_host, section.upper(),
                f"{len(rows)} reported fields"
                + (f"  ·  {count} highlighted test" if count else ""))
            card.pack(fill="x", padx=5, pady=(0, 13))
            header = tk.Frame(card, bg=SURFACE_2)
            header.pack(fill="x", padx=14, pady=(12, 4))
            for title, width in (("LOCATION IN CARSETUP", 50),
                                 ("CURRENT", 21),
                                 ("PROPOSED TEST", 22)):
                mklabel(header, title, 9, MUTED, bg=SURFACE_2, bold=True,
                        width=width, anchor="w").pack(
                    side="left", padx=6, pady=9)
            for index, row in enumerate(rows):
                is_target = bool(row.get("reason"))
                bg = ACCENT_BG if is_target else (
                    SURFACE if index % 2 == 0 else "#161f30")
                line = tk.Frame(card, bg=bg)
                line.pack(fill="x", padx=14)
                path = row.get("path") or ()
                location = "  ›  ".join(str(x) for x in path[1:])
                mklabel(line, location or str(row.get("label", "")),
                        10, TEXT, bg=bg, width=50, anchor="w").pack(
                    side="left", padx=6, pady=10)
                mklabel(line, garage_value(row["current"], self.units.get()),
                        10, TEXT, bg=bg, width=20, anchor="w").pack(
                    side="left", padx=6)
                mklabel(
                    line,
                    garage_value(row["suggested"], self.units.get())
                    if is_target else "—",
                    10, GREEN if is_target else MUTED, bg=bg,
                    width=22, anchor="w", bold=is_target
                ).pack(side="left", padx=6)
                if is_target:
                    mklabel(card, "↳  " + str(row["reason"]), 10,
                            PURPLE_LIGHT, bg=SURFACE,
                            wraplength=930, justify="left").pack(
                        fill="x", padx=23, pady=(5, 10))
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
                text="FIND IN IRACING CARSETUP:\n" + place
                     + "\n\nCURRENT: " + str(row["current"])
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
