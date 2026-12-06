"""Small opt-in LOCAL team / pace-target editor.

No cloud account, sharing server or iRacing OAuth required. Driver chooses
whether to import or export CSV. Source labels distinguish unverified manual
leaderboard references from official API results.
"""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from pace_benchmarks import readable_pace, time_text


def open_team_pace_dialog(root, store, *, car_id, track_id,
                          driver_best=None, ruleset="", sim_build="",
                          on_change=None):
    win=tk.Toplevel(root)
    win.title("Race Engineer | Team & Pace Targets (local)")
    win.geometry("750x640")
    win.minsize(650,540)
    win.configure(bg="#17121e")
    win.transient(root)

    def label(parent, msg, **kw):
        options={"bg":"#17121e","fg":"#e9e1f0","font":("Segoe UI",10)}
        options.update(kw)
        return tk.Label(parent,text=msg,**options)

    banner=label(win,"TEAM / PACE TARGETS",font=("Segoe UI",14,"bold"))
    banner.pack(anchor="w",padx=22,pady=(18,4))
    label(win,"Stored on this PC only. Add clean team laps or reference leaderboard times; no live API login.").pack(anchor="w",padx=22)
    label(win,"Car: "+str(car_id or "not selected")+
          "    Exact track: "+str(track_id or "not selected"),wraplength=700,justify="left").pack(anchor="w",padx=22,pady=(7,10))

    info=tk.StringVar(value="")
    team=tk.StringVar(value=store.data.get("team","My team"))
    team_row=tk.Frame(win,bg="#17121e")
    team_row.pack(fill="x",padx=22,pady=5)
    label(team_row,"Team",width=12,anchor="w").pack(side="left")
    tk.Entry(team_row,textvariable=team,width=36).pack(side="left",padx=(4,10))
    def rename_team():
        try:
            store.set_team(team.get())
            render()
            if on_change:on_change()
        except ValueError as ex:
            messagebox.showerror("Team name",str(ex),parent=win)
    tk.Button(team_row,text="Save team name",command=rename_team).pack(side="left")

    entries=tk.Frame(win,bg="#17121e")
    entries.pack(fill="x",padx=22,pady=8)
    driver=tk.StringVar(value="")
    lap=tk.StringVar(value="")
    kind=tk.StringVar(value="team")
    session=tk.StringVar(value="practice")
    def field(text,var,width):
        line=tk.Frame(entries,bg="#17121e")
        line.pack(fill="x",pady=3)
        label(line,text,width=14,anchor="w").pack(side="left")
        tk.Entry(line,textvariable=var,width=width).pack(side="left")
        return line
    field("Driver / label",driver,38)
    field("Clean lap time",lap,38)
    label(entries,"M:SS.mmm or seconds (e.g. 1:29.500).").pack(anchor="w",padx=130)
    sources=tk.Frame(entries,bg="#17121e")
    sources.pack(fill="x",pady=4)
    label(sources,"Reference type",width=14,anchor="w").pack(side="left")
    ttk.Combobox(sources,textvariable=kind,state="readonly",width=23,
                 values=["team","leaderboard_reference","personal_reference"]).pack(side="left")
    label(sources,"Session").pack(side="left",padx=(13,5))
    ttk.Combobox(sources,textvariable=session,state="readonly",width=14,
                 values=["practice","qualifying","race","time_trial","unknown"]).pack(side="left")

    def add():
        try:
            store.add(driver=driver.get(),lap_time=lap.get(),
                      car_id=car_id,track_id=track_id,source=kind.get(),
                      session_type=session.get(),ruleset=ruleset,
                      sim_build=sim_build)
        except (ValueError,OSError) as ex:
            messagebox.showerror("Pace entry",str(ex),parent=win)
            return
        driver.set("");lap.set("")
        render()
        if on_change:on_change()

    tools=tk.Frame(win,bg="#17121e")
    tools.pack(fill="x",padx=22,pady=10)
    tk.Button(tools,text="Add clean lap",command=add).pack(side="left",padx=(0,10))
    def import_file():
        path=filedialog.askopenfilename(parent=win,title="Import team / benchmark CSV",
              filetypes=[("Team CSV","*.csv"),("All files","*.*")])
        if not path:return
        try:
            count=store.import_csv(path,expected_car=car_id,expected_track=track_id)
            render()
            if on_change:on_change()
            messagebox.showinfo("Pace import",str(count)+" lap references imported.",parent=win)
        except (OSError,ValueError,UnicodeError) as ex:
            messagebox.showerror("Import failed",str(ex),parent=win)
    tk.Button(tools,text="Import CSV",command=import_file).pack(side="left",padx=6)
    def export_file():
        path=filedialog.asksaveasfilename(parent=win,title="Export team pace CSV",
              defaultextension=".csv",filetypes=[("Team CSV","*.csv")])
        if path:
            try:store.export_csv(path)
            except OSError as ex:messagebox.showerror("Export failed",str(ex),parent=win)
    tk.Button(tools,text="Export CSV",command=export_file).pack(side="left",padx=6)

    target=tk.Label(win,textvariable=info,bg="#17121e",fg="#a7f3d0",
                    font=("Segoe UI",10),justify="left",anchor="w",
                    wraplength=685)
    target.pack(fill="x",padx=22,pady=(4,6))
    listbox=tk.Listbox(win,bg="#221b2b",fg="#eee5f8",
                       selectbackground="#563c76",
                       font=("Consolas",10))
    listbox.pack(fill="both",expand=True,padx=22,pady=(0,12))

    def render():
        report=store.compare(car_id=car_id,track_id=track_id,
                             driver_best=driver_best,ruleset=ruleset,
                             sim_build=sim_build)
        info.set(readable_pace(report))
        listbox.delete(0,tk.END)
        for row in store.data.get("entries",())[-300:]:
            if row.get("car_id")==car_id and row.get("track_id")==track_id:
                labeltext=("TEAM" if row["source"]=="team" else
                           "REFERENCE" if row["source"]=="leaderboard_reference" else "PERSONAL")
                listbox.insert(tk.END,
                    f'{labeltext:<10} {row["driver"][:24]:<24} {time_text(row["lap_seconds"]):>10} {row["session_type"]}')
        if not listbox.size():
            listbox.insert(tk.END,"No exact car/track benchmarks recorded yet.")

    label(win,"Leaderboard references entered here are NOT authenticated iRacing records. "
          "For fair targets match setup rules, build, weather and track conditions.",
          wraplength=700,justify="left").pack(anchor="w",padx=22,pady=(0,12))
    render()
    return win
