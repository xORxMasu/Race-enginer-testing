"""Offline supported-car engineering: replay actual .ibt samples into analyzers.

No cloud calls, fabricated lap data, car physics simulation, guessed setup clicks,
.STO writes, or automatic garage manipulation. Car and track must match the
selected garage HTML snapshot. Data never leaves the user's computer.
"""
from pathlib import Path
from collections import Counter
from math import isfinite
import json

from ibt_telemetry import IBTRecording
from auto_corner import CornerAnalyzer, detect_corners
from car_dynamics import DynamicsAnalyzer, OPTIONAL_CHANNELS
from setup_assessment import rank_investigations
from setup_engineering import engineering_metrics
from v8_garage_profiles import car_id, fixed_control
from garage_sheet import flatten_setup
from holden_protocols import protocol_audit
from advanced_setup_diagnosis import replay_dynamics, multi_system_review, readable_review

# SDK variable names actually consumed by our production corner detector.
REPLAY_CHANNELS = (
    'SessionNum', 'Lap', 'LapDistPct', 'SessionTime', 'Speed',
    'SteeringWheelAngle', 'YawRate', 'LatAccel', 'LongAccel',
    'Throttle', 'Brake', 'IsOnTrack', 'IsOnTrackCar', 'OnPitRoad',
    'PlayerTrackSurface', 'PlayerCarMyIncidentCount',
) + OPTIONAL_CHANNELS

HISTORIC_SOURCES = {
    'holden_2016': 'https://www.iracing.com/2016-season-3-release-notes/',
    'bump_stop': 'https://www.iracing.com/commodores-garage-18-implementing-bump-stop/',
    'sdk': 'https://github.com/kutu/pyirsdk',
}

TOPIC_REVIEW = {
    'Rear traction': {
        'family': 'Rear anti-roll bar',
        'possible_field': ('Chassis', 'Rear', 'ARBArmSetting'),
        'direction': 'Explore LESS rear roll resistance if the symptom is confirmed',
        'why': 'Recurring on-throttle steering corrections can warrant examining rear traction, '
               'but driving style and tire conditions must be ruled out.',
    },
    'Front grip': {
        'family': 'Front anti-roll bar',
        'possible_field': ('Chassis', 'Front', 'ARBArmSetting'),
        'direction': 'Explore LESS front roll resistance if real mid-corner understeer is confirmed',
        'why': 'Steering corrections are observations, not direct measurements of tire grip.',
    },
    'Braking stability': {
        'family': 'Brake pressure bias',
        'possible_field': ('Chassis', 'Front', 'BrakePressureBias'),
        'direction': 'Consider a FORWARD brake-bias trial only if rear lockup is confirmed',
        'why': 'Steering changes under braking can originate from trail braking, '
               'downshifts or the line rather than brake bias.',
    },
}


def _norm(value):
    return ''.join(x for x in str(value or '').casefold() if x.isalnum())


def _finite_float(value):
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        return None
    value = float(value)
    return value if isfinite(value) else None


def _field(recording, name, index):
    if name not in recording.channels:
        return None
    value = recording.read(name, index)
    return _finite_float(value) if not isinstance(value, bool) else value


def _corner_samples(recording, indices):
    """Accept a *quality-gated* lap, using recorded values and no synthetic flags.

    Use true timestamps and scan at 20 Hz to keep parity with the live program.
    """
    step = max(1, int(round(recording.hz / 20)))
    picked = indices[::step]
    if indices and picked[-1] != indices[-1]:
        picked.append(indices[-1])
    samples = []
    for i in picked:
        get = lambda k: _field(recording, k, i)
        surface = get('PlayerTrackSurface')
        pit = (get('OnPitRoad') is True or
               get('IsOnTrackCar') is False or
               (surface is not None and int(surface) != 3))
        samples.append({
            'pct': get('LapDistPct'), 't': get('SessionTime'),
            'speed': get('Speed'), 'steer': get('SteeringWheelAngle'),
            'yaw': get('YawRate'), 'lat': get('LatAccel'),
            'throttle': get('Throttle'), 'brake': get('Brake'),
            'pit': pit,
            'incidents': get('PlayerCarMyIncidentCount'),
        })
    return samples


def _recording_lap_indexes(recording, good_laps):
    """The IBT quality gate determines membership; don't accept partial laps."""
    candidates = {int(item['lap']) for item in good_laps}
    lookup = {lap: [] for lap in candidates}
    for i in range(recording.count):
        lap = int(recording.read('Lap', i))
        if lap in lookup:
            lookup[lap].append(i)
    return lookup


def _ten_pct_split_times(recording, raw_indices):
    """Interpolate raw sample timestamps against recorded lap-distance percentages.

    Ten equal-distance bins are anonymous track-distance intervals, not
    corners, named sectors or simulated driving performance.
    """
    if len(raw_indices) < 120:
        return None
    observed = []
    for i in raw_indices:
        p = _finite_float(recording.read('LapDistPct', i))
        t = _finite_float(recording.read('SessionTime', i))
        if p is not None and t is not None and 0 <= p <= 1:
            if observed and p < observed[-1][0]:
                return None
            if not observed or p != observed[-1][0]:
                observed.append((p, t))
    if len(observed) < 120 or observed[0][0] > .025 or observed[-1][0] < .975:
        return None
    start_time = observed[0][1]
    end_time = observed[-1][1]
    boundaries = []
    j = 1
    for step in range(11):
        target = step / 10
        if target <= observed[0][0]:
            timestamp = start_time
        elif target >= observed[-1][0]:
            timestamp = end_time
        else:
            while j < len(observed) and observed[j][0] < target:
                j += 1
            low, high = observed[j-1], observed[j]
            alpha = (target - low[0]) / (high[0] - low[0])
            timestamp = low[1] + alpha * (high[1] - low[1])
        boundaries.append(timestamp)
    return [round(boundaries[k+1] - boundaries[k], 3)
            for k in range(10)]


def _diagnostic_rows(findings, setup, eligible_names, *, car=None):
    """Actionable garage *locations*, never unverified legal target numbers."""
    current = dict(flatten_setup(setup)) if isinstance(setup, dict) else {}
    rows = []
    for f in findings:
        info = TOPIC_REVIEW.get(f['setting'])
        if not info:
            continue
        path = info['possible_field']
        if car is not None and fixed_control(car, path):
            continue
        path_available = path in current
        rows.append({
            'topic': f['setting'], 'track_pct': f['pct'],
            'observed_laps': f['laps'], 'votes': f['votes'],
            'garage_path': list(path),
            'garage_field_exists': path_available,
            'current_value': current.get(path),
            'experimental_direction': info['direction'],
            'reason': info['why'],
            'evidence_level': (
                'repeatable_three_plus_laps_driver_confirmation_still_needed'
                if f['setting'] in eligible_names else
                'preliminary_two_lap_observation_no_adjustment_authorized'
            ),
            'target_value': None,
            'legal_option_verified': False,
            'authorizes_setup_change': False,
        })
    return rows


def _historical_checks(setup):
    """Context from official 2016 legacy-Holden notes, NOT live tech limits."""
    fields = dict(flatten_setup(setup))
    rows = []
    for corner in ('LeftFront', 'RightFront', 'LeftRear', 'RightRear'):
        path = ('Chassis', corner, 'ShockDeflection')
        raw = str(fields.get(path, ''))
        if not raw.endswith(' in'):
            continue
        try:
            mm = float(raw[:-3]) * 25.4
        except ValueError:
            continue
        if mm <= 0 or not isfinite(mm):
            continue
        rows.append({
            'setting': ' / '.join(path), 'observed_mm': round(mm, 1),
            'historical_review_band_mm': [40, 50],
            'outside_historical_review_band': mm < 40,
            'interpretation': (
                'Review perch and damper-length relationship; legacy 2016 notes '
                'warned against less than about 40–50 mm in the garage.'
                if mm < 40 else
                'Above the historical 40–50 mm caution band, NOT proof of dynamic safety.'
            ),
            'reference': HISTORIC_SOURCES['holden_2016'],
            'source_scope': 'historical_2016_notes_not_verified_current_tech_limit',
        })
    return rows


def analyze_ibt_file(source, *, setup_document=None, max_clean_laps=8):
    """Run production corner / dynamics analyzers against actual recorded data.

    This is deterministic, offline and privacy-preserving. Any supplied garage
    baseline is checked against the exact car and track from the recording.
    Never claim the .ibt contains the active .sto/baseline identity.
    """
    recording = IBTRecording(source)
    car = recording.driver_car()
    track = recording.track()
    if car_id(car) is None:
        raise ValueError('Unsupported car in recorded IBT: ' + car)
    if setup_document:
        if car_id(setup_document.get('car')) != car_id(car):
            raise ValueError('IBT car does not match imported garage export')
        if _norm(setup_document.get('track')) != _norm(track):
            raise ValueError('IBT track does not match imported garage export')
    good = recording.full_laps()
    good = good[-max_clean_laps:]
    indexes = _recording_lap_indexes(recording, good)
    corners = CornerAnalyzer()
    dynamics = DynamicsAnalyzer(max_samples=30000)
    dynamics_available = set(recording.channels)
    actual_lap_traces = []
    track_distance_splits = {}
    for lap in good:
        raw_indices = indexes[lap['lap']]
        split = _ten_pct_split_times(recording, raw_indices)
        if split is not None:
            track_distance_splits[lap['lap']] = split
        samples = _corner_samples(recording, raw_indices)
        if len(samples) < 120 or samples[0]['pct'] > 0.025 or samples[-1]['pct'] < 0.96:
            continue
        if any(item['pit'] for item in samples):
            continue
        incidents = [item['incidents'] for item in samples if item['incidents'] is not None]
        if incidents and max(incidents) != min(incidents):
            continue
        events = detect_corners(samples)
        if not events:
            continue
        corners.recent.append({'lap': lap['lap'], 'corners': events})
        actual_lap_traces.append(lap['lap'])
        # Feed real samples into same dynamics analyzer as live run.
        step = max(1, int(round(recording.hz / 20)))
        for idx in raw_indices[::step]:
            v = {k: _field(recording, k, idx) for k in REPLAY_CHANNELS if k in recording.channels}
            v['SessionNum'] = v.get('SessionNum', 0)
            dynamics.sample(car, track, v, available=dynamics_available)
    findings, note = corners.findings()
    eligible = rank_investigations(findings, car=car)
    eligible_names = {x['setting'] for x in eligible}
    setup = setup_document['setup'] if setup_document else {}
    observations, dyn_note = dynamics.observations()
    comparisons = []
    for previous, current in zip(good, good[1:]):
        a = track_distance_splits.get(previous['lap'])
        b = track_distance_splits.get(current['lap'])
        if a and b:
            comparisons.append({
                'previous_lap': previous['lap'], 'later_lap': current['lap'],
                'previous_approx_time_seconds': previous['duration_seconds'],
                'later_approx_time_seconds': current['duration_seconds'],
                'later_minus_previous_s': round(
                    current['duration_seconds'] - previous['duration_seconds'], 3
                ),
                'approx_per_10pct_track_distance_s': [
                    {'start_pct': 10*i, 'end_pct': 10*(i+1),
                     'previous_s': a[i], 'later_s': b[i],
                     'later_minus_previous_s': round(b[i]-a[i],3)}
                    for i in range(10)
                ],
                'limitation': 'Distance bins are approximated from sample times; '
                              'neither setup changes nor causality are established.',
            })
    wide_sensor_report = replay_dynamics(recording, car=car, track=track,
                                         max_laps=max_clean_laps)
    wide_setup_report = multi_system_review(
        setup, car=car, track=track, telemetry=wide_sensor_report
    ) if setup else None
    summary = {
        'kind': 'actual_recorded_iRacing_IBT_offline_replay',
        'car': car, 'track': track,
        'sample_rate_hz': recording.hz, 'recorded_frames': recording.count,
        'recording_full_laps': good,
        'ten_pct_distance_split_s': track_distance_splits,
        'lap_comparisons': comparisons,
        'clean_corner_trace_laps': actual_lap_traces,
        'minimum_laps_for_setup_investigations': 3,
        'meets_three_lap_gate': len(corners.recent) >= 3,
        'corner_findings': findings,
        'eligible_investigations': eligible,
        'corner_note': note,
        'dynamics_observations': observations,
        'dynamics_note': dyn_note,
        'matching_car_and_track': bool(setup_document),
        'setup_identity_proven_same_as_recording': False,
        'garage_review': _diagnostic_rows(findings, setup, eligible_names, car=car),
        'historical_2016_legacy_checks': (
            _historical_checks(setup) if car_id(car) == 'holden_vf_2014' else []
        ),
        'engineering_calculations': engineering_metrics(setup) if setup else None,
        'multi_system_sensor_report': wide_sensor_report,
        'multi_system_garage_review': wide_setup_report,
        'legal_numeric_targets': [],
        'garage_protocol_audit': (
            protocol_audit(setup, car=car, track=track)
            if setup and car_id(car) in ('holden_vf_2014', 'ford_fg_2014') else None
        ),
        'locally_generated_no_fees': True,
        'warnings': [
            'These are real recorded sensor samples; the car was not physically simulated.',
            'The IBT recording does not prove which exact garage setup file was loaded.',
            'Recurring steering corrections do NOT prove understeer, oversteer, or hardware fault.',
            'No legal garage ranges or adjustment steps can be inferred from an IBT or .htm export.',
            'Mechanical response and lap-time improvement require paired comparable runs.',
            'No automatic .sto files or garage edits.',
        ],
    }
    return summary


def recommendation_report(report):
    """Human-readable concrete observations, with never-fabricated target values."""
    good = report['recording_full_laps']
    lines = [
        'OFFLINE REPLAY — ACTUAL RECORDED TELEMETRY',
        'Car: ' + report['car'],
        'Track: ' + report['track'],
        str(len(good)) + ' complete quality-gated laps; ' +
        str(len(report['clean_corner_trace_laps'])) + ' corner traces.',
    ]
    for lap in good:
        seconds = lap['duration_seconds']
        lines.append('Recorded lap ' + str(lap['lap']) + ': ' +
                     f'{int(seconds//60)}:{seconds%60:06.3f}' +
                     ' (timing estimate, real IBT)')
    for comparison in report.get('lap_comparisons', ()):
        lines.append(
            'Lap ' + str(comparison['later_lap']) + ' vs lap ' +
            str(comparison['previous_lap']) + ': ' +
            f"{comparison['later_minus_previous_s']:+.3f}s" +
            ' overall, from real track-distance samples. Not a setup gain.'
        )
    lines.append('SETUP GATE: ' +
                 ('3+ valid laps; review repeated signals' if report['meets_three_lap_gate']
                  else 'Need 3 distinct clean laps before mechanical investigation is promoted'))
    for item in report['garage_review'][:3]:
        lines.extend([
            '', item['topic'] + f" — steering signal at {item['track_pct']:.1f}% of lap",
            f"Observed {item['votes']} of {item['observed_laps']} recorded clean laps",
            'Garage: ' + ' / '.join(item['garage_path']) +
            (' | current ' + str(item['current_value']) if item['garage_field_exists'] else ' | not in export'),
            'DIRECTIONAL REVIEW ONLY: ' + item['experimental_direction'],
            'NO LEGAL NUMERIC TARGET — ' + item['evidence_level'],
        ])
    multi = report.get('multi_system_garage_review')
    if multi:
        lines.extend(['', readable_review(multi, limit=16)])
    lines.append('NO EXACT GARAGE CLICK VERIFIED. No setup changed.')
    return '\n'.join(lines)


def export_replay_report(report, path):
    # Keep the user's raw IBT bytes, driver IDs, teams and session YAML local.
    Path(path).write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
