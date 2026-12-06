"""Local, opt-in team benchmarks and sourced external lap-time references.

No iRacing credentials or team data are scraped, uploaded or synchronized.
World-record data require a separately authorized iRacing Data API client.
A manually entered leaderboard time is *user-supplied*, not verified official.
"""
import csv
import io
import json
import math
import os
from pathlib import Path
import re
from statistics import median
from datetime import datetime, timezone

SCHEMA = 1
MAX_ROWS = 3000
MAX_FILE_BYTES = 2_000_000
SOURCES = ("team", "leaderboard_reference", "personal_reference")
FORMATS = {"race","qualifying","time_trial","practice","unknown"}
DEFAULT_TEAM = "My team"


def _clean(value, limit=160):
    value = str(value or "").strip()
    if len(value) > limit:
        value = value[:limit]
    return value


def parse_lap_seconds(value):
    """Accept 01:29.450, 1:29.450 or numeric seconds; reject fake 0 laps."""
    if isinstance(value, bool):
        raise ValueError("Time must be a positive lap time.")
    if isinstance(value, (int, float)):
        seconds = float(value)
    else:
        val = _clean(value, 50)
        if ":" in val:
            parts = val.split(":")
            if len(parts) not in (2,3):
                raise ValueError("Use M:SS.mmm or numeric seconds.")
            try:
                total=0.0
                for i,p in enumerate(parts):
                    n=float(p)
                    if i and not 0 <= n < 60:
                        raise ValueError("Seconds must be below 60.")
                    if n < 0:
                        raise ValueError("Time cannot be negative.")
                    total=total*60+n
                seconds=total
            except (ValueError, TypeError) as ex:
                raise ValueError("Invalid lap-time format.") from ex
        else:
            try:
                seconds=float(val)
            except (ValueError,TypeError) as ex:
                raise ValueError("Use M:SS.mmm or numeric seconds.") from ex
    if not math.isfinite(seconds) or not 25 <= seconds <= 1800:
        raise ValueError("Lap must be between 25 and 1800 seconds.")
    return round(seconds,3)


def time_text(seconds):
    if seconds is None:
        return "—"
    seconds = float(seconds)
    minute=int(seconds//60)
    return f"{minute}:{seconds%60:06.3f}"


def normalized_track(value):
    # No layout aliases. Same track *display* name alone may hide a different
    # configuration; exact normalized path/identifier required.
    return _clean(value).casefold().strip()


def new_store(team=DEFAULT_TEAM):
    return {"schema":SCHEMA,"team":_clean(team,100),"entries":[]}


class PaceBenchmarks:
    def __init__(self, path):
        self.path=Path(path)
        self.data=new_store()
        self._load()

    def _load(self):
        try:
            if not self.path.exists() or self.path.stat().st_size>MAX_FILE_BYTES:
                return
            value=json.loads(self.path.read_text("utf-8"))
            if (isinstance(value,dict) and value.get("schema")==SCHEMA
                    and isinstance(value.get("entries"),list)
                    and len(value["entries"])<=MAX_ROWS):
                self.data=value
        except (ValueError,OSError,UnicodeError):
            return

    def _save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix(self.path.suffix+".tmp")
        tmp.write_text(json.dumps(self.data,indent=2,ensure_ascii=False)+"\n","utf-8")
        os.replace(tmp,self.path)

    def set_team(self, name):
        if not _clean(name,100):
            raise ValueError("Team name is required.")
        self.data["team"]=_clean(name,100)
        self._save()

    def add(self, *, driver, lap_time, car_id, track_id,
            source="team", session_type="practice", sim_build="",
            ruleset="", conditions="", reference_url="", verified=False):
        if source not in SOURCES:
            raise ValueError("Invalid benchmark source.")
        if session_type not in FORMATS:
            raise ValueError("Invalid session type.")
        # No claim that manually imported data is authenticated official.
        if verified:
            raise ValueError("Manual or imported entries cannot self-verify as official records.")
        if not _clean(driver) or not _clean(track_id) or not _clean(car_id):
            raise ValueError("Driver, exact car and track layout are required.")
        if len(self.data["entries"]) >= MAX_ROWS:
            raise ValueError("Benchmark collection is full.")
        row={
            "driver":_clean(driver,100), "lap_seconds":parse_lap_seconds(lap_time),
            "car_id":_clean(car_id,80), "track_id":_clean(track_id,200),
            "source":source, "session_type":session_type,
            "sim_build":_clean(sim_build,60), "ruleset":_clean(ruleset,100),
            "conditions":_clean(conditions,250),
            "reference_url":_clean(reference_url,300), "verified_official":False,
            "added_utc":datetime.now(timezone.utc).isoformat(),
        }
        self.data["entries"].append(row)
        self._save()
        return row

    def import_csv(self, filename, *, expected_car=None, expected_track=None):
        path=Path(filename)
        if not path.is_file() or path.stat().st_size>MAX_FILE_BYTES:
            raise ValueError("Select a CSV file smaller than 2 MB.")
        data=path.read_text("utf-8-sig")
        records=list(csv.DictReader(io.StringIO(data)))
        if not records or len(records)>MAX_ROWS:
            raise ValueError("CSV must contain 1 to 3000 data rows.")
        entries=[]
        for row in records:
            # Explicit columns preserve source transparency. Never silently
            # assign records to the live car/track if missing.
            driver=row.get("driver") or row.get("name")
            car=row.get("car_id")
            track=row.get("track_id")
            if (not driver or not car or not track or
                    not (row.get("lap_time") or row.get("lap_seconds"))):
                raise ValueError("CSV requires driver, car_id, track_id, lap_time.")
            if expected_car and _clean(car)!=_clean(expected_car):
                raise ValueError("CSV contains another car; no mixed car import.")
            if expected_track and normalized_track(track)!=normalized_track(expected_track):
                raise ValueError("CSV contains another track layout.")
            source=row.get("source","team")
            session_type=row.get("session_type","practice")
            if source not in SOURCES or session_type not in FORMATS:
                raise ValueError("CSV has an unrecognized source or session type.")
            entries.append({
                "driver":_clean(driver,100),
                "lap_seconds":parse_lap_seconds(row.get("lap_time") or row.get("lap_seconds")),
                "car_id":_clean(car,80),"track_id":_clean(track,200),
                "source":source,"session_type":session_type,
                "sim_build":_clean(row.get("sim_build",""),60),
                "ruleset":_clean(row.get("ruleset",""),100),
                "conditions":_clean(row.get("conditions",""),250),
                "reference_url":_clean(row.get("reference_url",""),300),
                "verified_official":False,
                "added_utc":datetime.now(timezone.utc).isoformat(),
            })
        if len(self.data["entries"])+len(entries)>MAX_ROWS:
            raise ValueError("Maximum benchmark count exceeded.")
        # Atomic transaction: invalid CSV never partially imports.
        self.data["entries"].extend(entries)
        self._save()
        return len(entries)

    def export_csv(self, filename):
        columns=["driver","lap_time","car_id","track_id","source","session_type",
                 "sim_build","ruleset","conditions","reference_url"]
        target=Path(filename)
        with target.open("w",encoding="utf-8",newline="") as output:
            writer=csv.DictWriter(output,fieldnames=columns)
            writer.writeheader()
            for x in self.data["entries"]:
                writer.writerow({k: (time_text(x["lap_seconds"]) if k == "lap_time" else x.get(k, ""))
                                 for k in columns})
        return len(self.data["entries"])

    def compare(self, *, car_id, track_id, driver_best=None,
                ruleset="",sim_build="",session_type="",
                only_exact_session_type=False):
        """Choose a PRACTICAL target from team members, not a world record.

        Distinct driver bests prevent a single driver with 100 uploaded laps
        from dominating team target. Mismatched known ruleset/build filtered.
        Unknown conditions are labeled; never assert they matched.
        """
        matched=[]
        for row in self.data["entries"]:
            if (_clean(row.get("car_id"))!=_clean(car_id) or
                    normalized_track(row.get("track_id"))!=normalized_track(track_id)):
                continue
            if ruleset and row.get("ruleset") and row["ruleset"]!=ruleset:
                continue
            if sim_build and row.get("sim_build") and row["sim_build"]!=sim_build:
                continue
            if only_exact_session_type and session_type and row["session_type"] != session_type:
                continue
            matched.append(row)
        team={}
        records=[]
        for x in matched:
            if x["source"]=="team":
                key=x["driver"].casefold()
                team[key]=min(team.get(key,float("inf")),x["lap_seconds"])
            elif x["source"]=="leaderboard_reference":
                records.append(x)
        goal=median(team.values()) if team else None
        best_record=min(records,key=lambda x:x["lap_seconds"]) if records else None
        best=None
        if driver_best is not None:
            try:
                best=parse_lap_seconds(driver_best)
            except (ValueError,TypeError):
                pass
        warning=[]
        if matched and any(not x["sim_build"] or not x["ruleset"] for x in matched):
            warning.append("Some benchmarks omit simulator build or session ruleset.")
        if matched and any(not x["conditions"] for x in matched):
            warning.append("Weather, fuel, tire or track conditions are not fully matched.")
        if session_type and any(x["session_type"]!=session_type for x in matched):
            warning.append("Comparison includes different session types; use as guidance only.")
        return {
            "team":self.data.get("team",DEFAULT_TEAM),
            "car_id":_clean(car_id),"track_id":_clean(track_id),
            "driver_best_seconds":best,
            "team_target_seconds":round(goal,3) if goal is not None else None,
            "team_members":len(team),
            "gap_to_team_seconds":round(best-goal,3) if best is not None and goal is not None else None,
            "leaderboard_reference_seconds":best_record["lap_seconds"] if best_record else None,
            "leaderboard_reference_driver":best_record["driver"] if best_record else None,
            "leaderboard_authenticated":False,
            "gap_to_leaderboard_seconds":round(best-best_record["lap_seconds"],3)
                if best is not None and best_record else None,
            "matching_entries":len(matched),"quality_warnings":warning,
            "world_record_is_training_goal":False,
        }


def readable_pace(result):
    if not result or not result.get("matching_entries"):
        return ("PACE TARGETS — No matching car + exact track-layout benchmarks. "
                "Use Team / Pace Targets to add team laps or sourced leaderboard references.")
    lines=["PACE TARGETS — "+result["team"]+
           " / "+str(result["team_members"])+" matching team drivers"]
    if result["team_target_seconds"] is not None:
        lines.append("Practical team reference (median personal best): "+
                     time_text(result["team_target_seconds"]))
        gap=result["gap_to_team_seconds"]
        if gap is not None:
            lines.append("Your best "+time_text(result["driver_best_seconds"])+
                         " | gap to team: "+f"{gap:+.3f}"+"s")
    if result["leaderboard_reference_seconds"] is not None:
        lines.append("USER-SUPPLIED leaderboard reference: "+
                     time_text(result["leaderboard_reference_seconds"])+
                     " ("+result["leaderboard_reference_driver"]+")"+
                     " — not authenticated or a fair universal target")
    lines.extend(result["quality_warnings"])
    return "\n".join(lines)
