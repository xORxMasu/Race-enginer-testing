"""Read iRacing IBT files as driving evidence, not legal garage settings.

Recorded session information may include private driver data. Summaries only
include the driver's car, track, sample/lap metrics and available sensors.
"""
from dataclasses import dataclass
from pathlib import Path
import struct
import yaml

from v8_garage_profiles import car_id

CHANNEL_HEADER_SIZE = 144
TYPE_FORMATS = {1: "?", 2: "i", 3: "I", 4: "f", 5: "d"}
MAX_FILE_BYTES = 1024 * 1024 * 1024


@dataclass(frozen=True)
class Channel:
    name: str
    format: str
    offset: int
    count: int
    unit: str


class IBTRecording:
    """Offline IBT reader with conservative, track-valid lap selection."""

    def __init__(self, source):
        raw = Path(source).read_bytes() if isinstance(source, (str, Path)) else bytes(source)
        if len(raw) < 144 or len(raw) > MAX_FILE_BYTES:
            raise ValueError("Invalid IBT file size")
        (version, _status, self.hz, _update, session_len, session_off,
         var_count, var_off, _buffer_count, self.record_bytes) = struct.unpack_from("<10i", raw, 0)
        self.data_off = struct.unpack_from("<i", raw, 52)[0]
        if (version not in (1, 2) or not 0 < self.hz <= 1000 or
            not 0 < var_count <= 4096 or not 0 < self.record_bytes <= 100000 or
            not 144 <= var_off < len(raw) or
            var_off + CHANNEL_HEADER_SIZE * var_count > len(raw) or
            session_off < var_off + CHANNEL_HEADER_SIZE * var_count or
            session_len < 1 or session_off + session_len > self.data_off or
            self.data_off > len(raw)):
            raise ValueError("Malformed IBT header")
        self._raw = raw
        self.count = (len(raw) - self.data_off) // self.record_bytes
        self.channels = {}
        for k in range(var_count):
            base = var_off + k * CHANNEL_HEADER_SIZE
            typ, offset, count, _ = struct.unpack_from("<4i", raw, base)
            name = raw[base+16:base+48].split(b"\0", 1)[0].decode("ascii", "replace")
            units = raw[base+112:base+144].split(b"\0", 1)[0].decode("ascii", "replace")
            if typ not in TYPE_FORMATS or not name or not 1 <= count <= 128:
                continue
            fmt = "<" + TYPE_FORMATS[typ] * count
            if offset < 0 or offset + struct.calcsize(fmt) > self.record_bytes:
                raise ValueError("IBT channel offset outside record")
            self.channels[name] = Channel(name, fmt, offset, count, units)
        if "SessionTime" not in self.channels or "Lap" not in self.channels:
            raise ValueError("Missing essential IBT channels")
        try:
            self.session = yaml.safe_load(
                raw[session_off:session_off+session_len].decode("utf-8", "replace")
            ) or {}
        except yaml.YAMLError:
            self.session = {}

    def read(self, channel, index):
        """Exact recorded sensor value; no inferred setup adjustment."""
        if not 0 <= index < self.count:
            raise IndexError(index)
        spec = self.channels[channel]
        values = struct.unpack_from(
            spec.format, self._raw,
            self.data_off + index * self.record_bytes + spec.offset,
        )
        return values[0] if spec.count == 1 else values

    def driver_car(self):
        info = self.session.get("DriverInfo") or {}
        driver_index = info.get("DriverCarIdx")
        driver = next(
            (d for d in info.get("Drivers", [])
             if d.get("CarIdx") == driver_index), {}
        )
        return str(driver.get("CarPath") or "")

    def track(self):
        return str((self.session.get("WeekendInfo") or {}).get("TrackName") or "")

    def _lap_quality(self, indices):
        if len(indices) < max(60, 30 * self.hz):
            return False
        first, last = indices[0], indices[-1]
        if ("LapDistPct" not in self.channels or
            float(self.read("LapDistPct", first)) > .025 or
            float(self.read("LapDistPct", last)) < .975):
            return False
        for i in indices:
            if (("OnPitRoad" in self.channels and self.read("OnPitRoad", i)) or
                ("IsOnTrackCar" in self.channels and not self.read("IsOnTrackCar", i)) or
                ("PlayerTrackSurface" in self.channels and
                 self.read("PlayerTrackSurface", i) != 3)):
                return False
        if "PlayerCarMyIncidentCount" in self.channels:
            if self.read("PlayerCarMyIncidentCount", first) != self.read(
                "PlayerCarMyIncidentCount", last
            ):
                return False
        return True

    def full_laps(self):
        """Detect complete lap spans; don't call them clean from flags alone."""
        if not car_id(self.driver_car()):
            return []
        groups = {}
        previous = None
        for i in range(self.count):
            lap = int(self.read("Lap", i))
            if lap <= 0:
                previous = lap
                continue
            if lap != previous:
                groups.setdefault(lap, []).append([])
            groups[lap][-1].append(i)
            previous = lap
        result = []
        for lap, segments in sorted(groups.items()):
            for indexes in segments:
                if not self._lap_quality(indexes):
                    continue
                first, last = indexes[0], indexes[-1]
                duration = float(
                    self.read("SessionTime", last) - self.read("SessionTime", first)
                )
                if not 30 <= duration <= 2000:
                    continue
                item = {
                    "lap": lap, "duration_seconds": round(duration, 3),
                    "samples": len(indexes),
                    "quality": "usable_no_new_incidents_observed",
                }
                if "Speed" in self.channels:
                    item["maximum_speed_kmh"] = round(
                        max(float(self.read("Speed", i)) for i in indexes) * 3.6, 1
                    )
                item["lap_time_source"] = "SessionTime sample boundary (approximate)"
                for corner in ("LF", "RF", "LR", "RR"):
                    channel = corner + "shockVel"
                    if channel in self.channels:
                        readings = sorted(
                            abs(float(self.read(channel, i))) for i in indexes
                        )
                        item[corner.lower()+"_shock_velocity_abs_p95_ms"] = round(
                            readings[int(.95 * (len(readings) - 1))], 3
                        )
                result.append(item)
        return result

    def public_summary(self):
        """No DriverInfo, IDs, account details or individual names."""
        laps = self.full_laps()
        return {
            "car": self.driver_car(), "track": self.track(),
            "recognized_v8": car_id(self.driver_car()) is not None,
            "recording_seconds": round(self.count / self.hz, 3),
            "sample_rate_hz": self.hz, "channel_count": len(self.channels),
            "full_laps": laps, "full_lap_count": len(laps),
            "meets_three_clean_lap_gate": len(laps) >= 3,
            "note": "Sensor evidence only; no legal garage values or handling causality established.",
        }
