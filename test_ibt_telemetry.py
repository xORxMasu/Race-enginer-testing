"""Synthetic IBT fixtures; never check in the user's recording metadata."""
import struct
import unittest
from ibt_telemetry import IBTRecording


def fake_ibt(*, laps=3, pit_lap=None, car="v8supercars holden2014"):
    hz, per_lap = 60, 1860
    cols = [
        ("SessionTime", 5, 0), ("Lap", 2, 8),
        ("LapDistPct", 4, 12), ("OnPitRoad", 1, 16),
        ("IsOnTrackCar", 1, 17), ("PlayerTrackSurface", 2, 20),
        ("PlayerCarMyIncidentCount", 2, 24), ("Speed", 4, 28),
        ("LFshockVel", 4, 32),
    ]
    info = (
        "WeekendInfo:\n TrackName: testtrack full\n"
        "DriverInfo:\n DriverCarIdx: 0\n Drivers:\n"
        " - CarIdx: 0\n   CarPath: " + car + "\n"
    ).encode()
    info_off = 144 + 144 * len(cols)
    data_off = info_off + len(info)
    stride = 36
    raw = bytearray(data_off + stride * laps * per_lap)
    struct.pack_into("<10i", raw, 0, 2, 1, hz, 0, len(info),
                     info_off, len(cols), 144, 1, stride)
    struct.pack_into("<i", raw, 52, data_off)
    for k, (name, kind, position) in enumerate(cols):
        off = 144 + k * 144
        struct.pack_into("<4i", raw, off, kind, position, 1, 0)
        raw[off+16:off+16+len(name)] = name.encode()
    raw[info_off:data_off] = info
    for i in range(laps * per_lap):
        lap = i // per_lap + 1
        pct = (i % per_lap) / (per_lap - 1)
        off = data_off + i * stride
        struct.pack_into("<d", raw, off, i / hz)
        struct.pack_into("<i", raw, off+8, lap)
        struct.pack_into("<f", raw, off+12, pct)
        struct.pack_into("<??", raw, off+16,
                         lap == pit_lap and i % per_lap == 100, True)
        struct.pack_into("<i", raw, off+20, 3)
        struct.pack_into("<i", raw, off+24, 0)
        struct.pack_into("<f", raw, off+28, 25.)
        struct.pack_into("<f", raw, off+32, .15)
    return bytes(raw)


class IBTRecordingTests(unittest.TestCase):
    def test_three_complete_laps(self):
        r = IBTRecording(fake_ibt())
        report = r.public_summary()
        self.assertTrue(report["recognized_v8"])
        self.assertEqual(report["full_lap_count"], 3)
        self.assertTrue(report["meets_three_clean_lap_gate"])
        self.assertEqual(report["full_laps"][0]["maximum_speed_kmh"], 90.)
        self.assertEqual(report["full_laps"][0]["lf_shock_velocity_abs_p95_ms"], .15)
        self.assertNotIn("DriverInfo", str(report))

    def test_pit_lap_is_excluded(self):
        r = IBTRecording(fake_ibt(pit_lap=2))
        self.assertEqual([x["lap"] for x in r.full_laps()], [1, 3])
        self.assertFalse(r.public_summary()["meets_three_clean_lap_gate"])

    def test_unrecognized_car_is_not_optimized(self):
        r = IBTRecording(fake_ibt(car="GT3 alternative"))
        self.assertEqual(r.full_laps(), [])
        self.assertFalse(r.public_summary()["recognized_v8"])

    def test_malformed_recording_rejected(self):
        for data in (b"", b"not telemetry", bytes(200)):
            with self.assertRaises(ValueError):
                IBTRecording(data)

    def test_out_of_range_index_rejected(self):
        r = IBTRecording(fake_ibt(laps=1))
        with self.assertRaises(IndexError):
            r.read("Speed", -1)
        with self.assertRaises(IndexError):
            r.read("Speed", r.count)


if __name__ == "__main__":
    unittest.main()
