"""Synthetic IBT protocol tests; no private driver recordings or account data."""
import copy
import struct
import unittest
from iracing_setup_export import parse_export
from recorded_setup_engine import analyze_ibt_file, recommendation_report
from test_iracing_setup_export import SYNTHETIC


def telemetry_ibt(laps=3, bad_lap=None, track='testtrack full', carpath='v8supercars holden2014'):
    hz, per_lap = 60, 1860
    columns = [
        ('SessionTime', 5, 0), ('Lap', 2, 8),
        ('LapDistPct', 4, 12), ('OnPitRoad', 1, 16),
        ('IsOnTrackCar', 1, 17), ('PlayerTrackSurface', 2, 20),
        ('PlayerCarMyIncidentCount', 2, 24), ('Speed', 4, 28),
        ('LFshockVel', 4, 32), ('SteeringWheelAngle', 4, 36),
        ('YawRate', 4, 40), ('LatAccel', 4, 44),
        ('Throttle', 4, 48), ('Brake', 4, 52),
        ('IsOnTrack', 1, 56), ('RFshockVel', 4, 60),
        ('LRshockVel', 4, 64), ('RRshockVel', 4, 68),
    ]
    info = (
        'WeekendInfo:\n TrackName: ' + track + '\n'
        'DriverInfo:\n DriverCarIdx: 0\n Drivers:\n'
        ' - CarIdx: 0\n   CarPath: ' + carpath + '\n'
    ).encode()
    info_off = 144 + 144 * len(columns)
    data_off = info_off + len(info)
    stride = 72
    raw = bytearray(data_off + stride * laps * per_lap)
    struct.pack_into('<10i', raw, 0, 2, 1, hz, 0, len(info),
                     info_off, len(columns), 144, 1, stride)
    struct.pack_into('<i', raw, 52, data_off)
    for k, (name, typ, offset) in enumerate(columns):
        base = 144 + k * 144
        struct.pack_into('<4i', raw, base, typ, offset, 1, 0)
        raw[base+16:base+16+len(name)] = name.encode()
    raw[info_off:data_off] = info
    for i in range(laps * per_lap):
        lap = i // per_lap + 1
        within = i % per_lap
        pct = within / (per_lap - 1)
        in_corner = .20 <= pct < .33
        # Realistic SDK-shaped signals but manufactured values and lap timing.
        steer = (.26 if within % 90 < 4 else .11) if in_corner else 0.02
        p = data_off + stride * i
        struct.pack_into('<d', raw, p, i / hz)
        struct.pack_into('<i', raw, p+8, lap)
        struct.pack_into('<f', raw, p+12, pct)
        struct.pack_into('<??', raw, p+16, lap == bad_lap and within == 100, True)
        struct.pack_into('<i', raw, p+20, 3)
        struct.pack_into('<i', raw, p+24, 0)
        struct.pack_into('<f', raw, p+28, 35.)
        struct.pack_into('<f', raw, p+32, .1)
        struct.pack_into('<f', raw, p+36, steer)
        struct.pack_into('<f', raw, p+40, .1)
        struct.pack_into('<f', raw, p+44, 4.2 if in_corner else .5)
        struct.pack_into('<f', raw, p+48, .7)
        struct.pack_into('<f', raw, p+52, 0.)
        struct.pack_into('<?', raw, p+56, True)
        for off in (60,64,68):
            struct.pack_into('<f', raw, p+off, .1)
    return bytes(raw)


class OfflineIBTReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = parse_export(SYNTHETIC)

    def test_three_synthetic_clean_laps_promote_only_diagnostic(self):
        report = analyze_ibt_file(telemetry_ibt(3), setup_document=self.doc)
        self.assertEqual(len(report['recording_full_laps']), 3)
        self.assertTrue(report['meets_three_lap_gate'])
        self.assertTrue(report['eligible_investigations'])
        self.assertTrue(report['garage_review'])
        self.assertEqual(report['legal_numeric_targets'], [])
        self.assertFalse(report['setup_identity_proven_same_as_recording'])
        self.assertTrue(all(r['target_value'] is None
                            and not r['authorizes_setup_change']
                            for r in report['garage_review']))

    def test_two_laps_are_preliminary_no_change(self):
        report = analyze_ibt_file(telemetry_ibt(2), setup_document=self.doc)
        self.assertEqual(len(report['recording_full_laps']), 2)
        self.assertFalse(report['meets_three_lap_gate'])
        self.assertEqual(report['eligible_investigations'], [])
        self.assertTrue(report['corner_findings'])
        self.assertTrue(all(r['evidence_level'].startswith('preliminary')
                            for r in report['garage_review']))
        self.assertIn('NO EXACT GARAGE CLICK VERIFIED', recommendation_report(report))

    def test_off_track_lap_rejected(self):
        report = analyze_ibt_file(telemetry_ibt(3, bad_lap=2),
                                  setup_document=self.doc)
        self.assertEqual(len(report['recording_full_laps']), 2)
        self.assertFalse(report['meets_three_lap_gate'])

    def test_different_track_rejected_without_guessing(self):
        with self.assertRaisesRegex(ValueError, 'track'):
            analyze_ibt_file(telemetry_ibt(2, track='other track'),
                             setup_document=self.doc)

    def test_cannot_pretend_recording_proves_setup_identity(self):
        report = analyze_ibt_file(telemetry_ibt(3), setup_document=self.doc)
        self.assertTrue(report['matching_car_and_track'])
        self.assertFalse(report['setup_identity_proven_same_as_recording'])
        self.assertIn('exact garage setup', ' '.join(report['warnings']))

    def test_synthetic_without_export_still_is_not_numeric_advisor(self):
        report = analyze_ibt_file(telemetry_ibt(3))
        self.assertFalse(report['matching_car_and_track'])
        self.assertEqual(report['legal_numeric_targets'], [])


if __name__ == '__main__':
    unittest.main()
