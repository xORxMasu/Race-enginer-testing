"""Phase-aware, multi-system Holden diagnostic observations from actual IBT.

Important: all values are OBSERVATIONS, never proven causes or setup gains.
A lap time is not used as a proxy for handling quality. No settings are changed.
"""
from collections import defaultdict
from statistics import median
from math import isfinite

from garage_control_catalog import catalog_setup
from ibt_telemetry import IBTRecording
from v8_garage_profiles import car_id

# Physical systems which should be examined for a given *observed* behavior.
# This is a relevance map, not a fixed tuning recipe; some topics have no
# single direction or require calibrated car geometry and driver feedback.
DIAGNOSTIC_FAMILIES = {
    'braking': ('Brake bias', 'Damper compression', 'Damper rebound',
                'Spring rate', 'Toe', 'Camber', 'Tire starting pressure'),
    'exit': ('Differential', 'Toe', 'Camber', 'Spring rate',
             'Damper rebound', 'Damper compression', 'Anti-roll bar',
             'Tire starting pressure'),
    'corner': ('Camber', 'Caster', 'Toe', 'Anti-roll bar', 'Spring rate',
               'Roll center', 'Wing', 'Damper compression', 'Damper rebound'),
    'tire': ('Camber', 'Toe', 'Tire starting pressure', 'Caster'),
    'suspension': ('Damper compression', 'Damper rebound', 'Spring rate',
                   'Bump stop gap', 'Damper length', 'Spring perch',
                   'Anti-roll bar', 'Roll center'),
    'straight': ('Gear selection', 'Wing', 'Tire starting pressure'),
}

# What would actually be needed before acting on any tuning hypothesis.
PROOF_REQUIREMENTS = {
    'Camber': ('loaded O/M/I tire temperatures or verified tread orientation',
               'wear / tire condition', 'matched-speed corner telemetry'),
    'Caster': ('steering geometry / caster response measurement',
               'driver steering feel and returnability confirmation'),
    'Toe': ('verified adjustment sign and tire/wheel geometry',
             'straight-line stability and temperature/wear history'),
    'Tire starting pressure': ('hot-pressure and carcass-temperature trend',
                                'car-specific tire target and legal range'),
    'Anti-roll bar': ('verified bar-arm position to physical stiffness mapping',
                      'driver-confirmed corner balance'),
    'Spring rate': ('verified wheel motion ratio and spring choices',
                     'after-change ride heights, bump stop and crossweight'),
    'Spring perch': ('verified ride height and crossweight coupling',
                      'after-change tech limits'),
    'Damper compression': ('separated compression/rebound shock signals',
                            'verified click-to-damper-force curve'),
    'Damper rebound': ('separated compression/rebound shock signals',
                        'verified click-to-damper-force curve'),
    'Bump stop gap': ('measured dynamic damper travel relative to known stop contact',
                       'perch / damper length and ride height dependency'),
    'Damper length': ('bump stop contact mapping and geometry',
                       'static ride height / spring perch coupling'),
    'Roll center': ('verified choice-to-geometry mapping',
                      'springs and bar load-transfer balance'),
    'Wing': ('matched-speed yaw/steering and ride-height observations',
              'verified angle-to-aero/drag response'),
    'Differential': ('driven rear wheel slip under throttle and drive phase',
                      'verified available diff controls and their mapping'),
    'Gear selection': ('engine redline / shift rpm, gear and speed data',
                        'verified gear-pair options'),
    'Brake bias': ('front/rear brake wheel-speed and slip evidence',
                    'verified brake bias direction and legal increment'),
    'Fuel level': ('race distance / consumption', 'comparable fuel mass'),
}


def _pct(values, p):
    if not values:
        return None
    seq = sorted(values)
    return round(seq[int((len(seq)-1)*p)], 4)


def _valid(value):
    try:
        if isinstance(value, bool):
            return None
        value = float(value)
        return value if isfinite(value) else None
    except (TypeError, ValueError):
        return None


def replay_dynamics(source, *, car=None, track=None, max_laps=8):
    """Read only independently clean, whole IBT laps and record physical signals.

    Steering is steering-wheel angle, not road-wheel angle. Wheel speed vs
    vehicle speed is a slip PROXY; turning radius, tire radius and calibration
    can contaminate it. Surface tire temperatures are NOT O/M/I snapshots,
    and carcass values can remain static. Never infer camber from one signal.
    """
    recording = source if isinstance(source, IBTRecording) else IBTRecording(source)
    if car is not None and car_id(car) != car_id(recording.driver_car()):
        raise ValueError('The IBT car does not match the garage car')
    if track is not None and ''.join(str(track).lower().split()) != ''.join(recording.track().lower().split()):
        raise ValueError('The IBT track does not match the garage track')
    full = recording.full_laps()[-max_laps:]
    good = {int(x['lap']) for x in full}
    available = set(recording.channels)
    speed_channels = {'LFspeed','RFspeed','LRspeed','RRspeed','Speed'}
    shock_channels = {s+'shockVel' for s in ('LF','RF','LR','RR')}
    tire_channels = {s+'temp'+p for s in ('LF','RF','LR','RR') for p in ('L','M','R')}
    main = {'Lap', 'Speed', 'Brake', 'Throttle', 'SteeringWheelAngle', 'YawRate', 'LatAccel'}
    profiles = defaultdict(list)
    shock = defaultdict(list)
    tire = defaultdict(lambda: defaultdict(list))
    tire_surface_sample_variations = defaultdict(set)
    analyzed_laps = set()
    step = max(1, int(round(recording.hz/20)))
    # Work with the full sampled trace, not just laps' final elapsed times.
    if not main.issubset(available):
        return {
            'supported': False, 'missing_channels': sorted(main - available),
            'full_clean_laps': full, 'systems': [],
            'note': 'Necessary driver/vehicle channels are unavailable.',
        }
    for i in range(0, recording.count, step):
        lap = int(recording.read('Lap', i))
        if lap not in good:
            continue
        analyzed_laps.add(lap)
        v = lambda ch: _valid(recording.read(ch, i)) if ch in available else None
        spd, brake, throttle, steer, yaw, lat = (
            v('Speed'), v('Brake'), v('Throttle'), v('SteeringWheelAngle'),
            v('YawRate'), v('LatAccel'),
        )
        if any(x is None for x in (spd, brake, throttle, steer, yaw, lat)):
            continue
        if spd < 10:
            continue
        # Wheel speeds measured in m/s; strict steering filter to reduce
        # path-radius differences when comparing wheels with chassis speed.
        if spd >= 18 and abs(steer) < .22 and speed_channels.issubset(available):
            wheels = [v(s+'speed') for s in ('LF','RF','LR','RR')]
            if all(x is not None and x >= 0 for x in wheels):
                front = (wheels[0]+wheels[1])/2
                rear = (wheels[2]+wheels[3])/2
                if brake >= .4 and throttle < .2:
                    profiles['braking_front_slowdown'].append((spd-front)/spd)
                    profiles['braking_rear_slowdown'].append((spd-rear)/spd)
                if throttle >= .7 and brake < .2:
                    profiles['throttle_rear_speed_excess'].append((rear-front)/spd)
        if spd >= 14 and abs(lat) > 3.5 and abs(steer) > .025 and abs(yaw) > .015:
            if steer * yaw > 0:
                # θsteer / κ = θsteer * v/yaw; this is relative wheel-demand,
                # NOT understeer gradient without rack ratio and calibration.
                ratio = abs(steer) * spd / abs(yaw)
                if 0 < ratio < 10000:
                    if abs(lat) < 5.5:
                        profiles['low_lateral_steering_demand'].append(ratio)
                    elif abs(lat) > 8.0:
                        profiles['high_lateral_steering_demand'].append(ratio)
        for s in ('LF','RF','LR','RR'):
            ch = s+'shockVel'
            val = v(ch)
            if val is not None:
                shock[s].append(abs(val))
            if spd >= 16 and abs(lat) >= 3.5:
                trio = [v(s+'temp'+edge) for edge in ('L','M','R')]
                if all(x is not None and -10 < x < 180 for x in trio):
                    for edge,temp in zip(('L','M','R'),trio):
                        tire[s][edge].append(temp)
                        tire_surface_sample_variations[s+edge].add(round(temp,1))
    signal_metrics = {
        'clean_full_laps': len(full),
        'clean_full_lap_numbers': [x['lap'] for x in full],
        'wheel_speed_signals': {},
        'steering_yaw_load_response': {},
        'shock_velocity_abs_p95_mps': {
            s:_pct(shock[s],.95) for s in ('LF','RF','LR','RR')
        },
        'tire_surface_temperatures_c': {},
        'tire_carcass_freshness': 'uncertain: carcass/wear can be stale until tire service; not used for numeric tuning',
        'cautions': [
            'Wheel speed differences are slip proxies, not independently verified tire slip ratios.',
            'Steering wheel angle is not road-wheel angle; steering ratio and corner geometry are uncalibrated.',
            'Surface temperatures are instantaneous and directional tread orientation is unverified.',
            'No component fault or adjustment direction can be proved from these observations alone.',
            'A valid lap only means no recorded incident/pit conditions, not identical setup, tires or fuel.',
        ],
    }
    signals = []
    n = min(len(profiles['braking_front_slowdown']), len(profiles['braking_rear_slowdown']))
    if n >= 30:
        front = _pct(profiles['braking_front_slowdown'], .95)
        rear = _pct(profiles['braking_rear_slowdown'], .95)
        diff = round(rear-front,4)
        signal_metrics['wheel_speed_signals']['braking'] = {
            'samples':n,'front_speed_deficit_p95_fraction':front,
            'rear_speed_deficit_p95_fraction':rear,
            'rear_minus_front_p95_fraction':diff,
            'driver_confirmation_required':True,
        }
        if diff > .05:
            signals.append({'area':'braking','signal':'rear_wheel_slowdown_during_braking',
                            'supporting_frames':n,
                            'strength':'review_only_wheel_speed_not_lockup_proof'})
    n = len(profiles['throttle_rear_speed_excess'])
    if n >= 30:
        excess = _pct(profiles['throttle_rear_speed_excess'], .95)
        signal_metrics['wheel_speed_signals']['throttle_exit'] = {
            'samples':n,'rear_over_front_speed_p95_fraction':excess,
            'driver_confirmation_required':True,
        }
        if excess > .075:
            signals.append({'area':'exit','signal':'rear_wheel_speed_excess_under_throttle',
                            'supporting_frames':n,
                            'strength':'review_only_not_proven_tire_spin'})
    low = profiles['low_lateral_steering_demand']
    high = profiles['high_lateral_steering_demand']
    if len(low)>=30 and len(high)>=30:
        baseline = median(low)
        loaded = median(high)
        ratio = round(loaded/baseline,3) if baseline else None
        signal_metrics['steering_yaw_load_response'] = {
            'low_g_samples':len(low), 'higher_g_samples':len(high),
            'relative_steering_demand_high_vs_low':ratio,
            'interpretation':'uncalibrated steering/yaw load response, not measured understeer',
        }
        if ratio is not None and ratio>1.5:
            signals.append({'area':'corner','signal':'steering_demand_rises_with_lateral_load',
                            'supporting_frames':len(high),
                            'strength':'review_only_geometry_and_driver_style_confounders'})
    for s in ('LF','RF','LR','RR'):
        measurements={edge:round(median(tire[s][edge]),2) for edge in ('L','M','R')
                      if tire[s][edge]}
        if len(measurements)==3:
            signal_metrics['tire_surface_temperatures_c'][s]={
                'median_L_M_R':measurements,
                'sample_count':len(tire[s]['L']),
                'temperature_updates_seen':{
                    edge:len(tire_surface_sample_variations[s+edge])
                    for edge in ('L','M','R')},
                'inside_outside_orientation':'not_authenticated',
            }
    if any(x['temperature_updates_seen']['L']>3 for x in signal_metrics['tire_surface_temperatures_c'].values()):
        signals.append({'area':'tire','signal':'tread_surface_temperature_distribution_available',
                        'supporting_frames':sum(x['sample_count'] for x in signal_metrics['tire_surface_temperatures_c'].values()),
                        'strength':'observation_only_no_camber_target_without_geometry_and_wear'})
    if any(x is not None for x in signal_metrics['shock_velocity_abs_p95_mps'].values()):
        signals.append({'area':'suspension','signal':'four_corner_shock_velocity_during_clean_laps',
                        'supporting_frames':sum(len(v) for v in shock.values()),
                        'strength':'observation_only_force_curve_and_stroke_needed'})
    if 'Gear' in available and 'RPM' in available:
        signals.append({'area':'straight','signal':'rpm_and_gear_channels_available',
                        'supporting_frames':sum(len(x) for x in shock.values())//4,
                        'strength':'observation_only_needs_actual_rev_limit'})
    return {
        'supported':True,'car':recording.driver_car(),'track':recording.track(),
        'sample_rate_hz':recording.hz,'full_clean_laps':full,
        'recorded_source':'real_ibt_no_simulated_driving',
        'available_channel_count':len(available),
        'raw_signal_metrics':signal_metrics,
        'observed_signals':signals,
        'no_numeric_settings_inferred':True,
    }


def tire_tread_evidence(setup):
    """Preserve O/M/I order from garage multi-value readouts (not flattened).

    The garage HTML parser already preserves lists, but garage_sheet.flatten_setup
    intentionally only enumerates scalars. This diagnostic explicitly reads
    these lists without ever mistaking them for editable settings. These are
    AFTER-RUN snapshots of unknown freshness, not live tread temperatures.
    """
    from re import fullmatch
    found={}
    if not isinstance(setup,dict):
        return found
    tires=setup.get('Tires',{})
    if not isinstance(tires,dict):
        return found
    for corner in ('LeftFront','RightFront','LeftRear','RightRear'):
        row=tires.get(corner,{})
        if not isinstance(row,dict):
            continue
        source='LastTempsOMI' if 'LastTempsOMI' in row else 'LastTempsIMO'
        temps=row.get(source)
        wear=row.get('TreadRemaining')
        if not isinstance(temps,(tuple,list)) or len(temps)!=3:
            continue
        order='OMI' if source.endswith('OMI') else 'IMO'
        values={}
        for edge,raw in zip(order,temps):
            m=fullmatch(r'\s*([+-]?\d+(?:\.\d+)?)\s*([CF])\s*',str(raw))
            if not m:
                values={}; break
            x=float(m.group(1))
            values[edge] = (x-32)*5/9 if m.group(2)=='F' else x
        if len(values)!=3 or any(x<0 or x>170 for x in values.values()):
            continue
        wear_by_edge={}
        if isinstance(wear,(tuple,list)) and len(wear)==3:
            for edge,raw in zip(order,wear):
                m=fullmatch(r'\s*(\d+(?:\.\d+)?)\s*%\s*',str(raw))
                if m:
                    x=float(m.group(1))
                    if 0 <= x <= 100:
                        wear_by_edge[edge]=x
        delta=values['I']-values['O']
        inside_less_remaining=(wear_by_edge.get('O',0)-wear_by_edge.get('I',0)
                               if 'O' in wear_by_edge and 'I' in wear_by_edge else None)
        found[corner]={
            'inside_c':round(values['I'],2),
            'middle_c':round(values['M'],2),
            'outside_c':round(values['O'],2),
            'inside_minus_outside_c':round(delta,2),
            'inside_has_more_wear_by_pct_points':(
                round(inside_less_remaining,2) if inside_less_remaining is not None else None
            ),
            'measured_wear_remaining_pct':wear_by_edge,
            'readout_type':'after_run_garage_tire_snapshot_not_live_tread',
            'independent_legal_optimization_target':False,
            'review_topics':['camber','toe','cold pressure','driving load','track direction bias'],
        }
    return found


def multi_system_review(setup, *, car, track='', telemetry=None, feedback=None):
    """Display more than ARBs: actual observed garage controls and relevance.

    A single signal can have many causes. Return review candidates; never
    claim all controls should change. Numeric output needs a verified legal
    choice profile and independently corroborated mechanical response.
    """
    catalog = catalog_setup(setup, car=car, track=track)
    telemetry = telemetry or {}
    tread = tire_tread_evidence(setup)
    signals = telemetry.get('observed_signals', ())
    evidence = {s['area'] for s in signals}
    by_family = defaultdict(list)
    for field in catalog['fields']:
        if field.get('kind')=='control_candidate':
            by_family[field['family']].append({
                'path':field['path'], 'current':field['value'],
            })
    systems=[]
    for family, fields in by_family.items():
        areas=[area for area,names in DIAGNOSTIC_FAMILIES.items()
               if family in names]
        relevant=[s for s in signals if s['area'] in areas]
        # Wide in scope, but calibrated confidence is not inferred.
        systems.append({
            'system':family,
            'observed_controls':len(fields),
            'control_paths':fields,
            'telemetry_relevance':relevant,
            'needs':list(PROOF_REQUIREMENTS.get(family,('verified current garage options',))),
            'status':('telemetry_review_possible_not_causal' if relevant
                      else 'control_identified_missing_specific_evidence'),
            'calibrated_handling_response':False,
            'exact_legal_target':None,
            'number_of_changes_authorized':0,
        })
    systems.sort(key=lambda item:(-len(item['telemetry_relevance']),item['system']))
    return {
        'car':car, 'track':track, 'garage_fields':catalog['field_count'],
        'recognized_control_fields':catalog['control_candidates'],
        'distinct_approachable_systems':len(systems),
        'systems':systems,
        'live_observation_areas':sorted(evidence),
        'post_run_tread_evidence':tread,
        'drivers_reported_handling_problem':feedback,
        'lap_time_used_as_proof_of_handling':False,
        'numeric_targets_verified':0,
        'warning':('All entries are possible engineering hypotheses, not a demand '
                   'to change all controls. Exact targets require verified legal '
                   'choices, calibration, and phase-specific evidence.'),
    }


def readable_review(review, *, limit=12):
    lines=[
        'ADVANCED MULTI-SYSTEM SETUP ANALYSIS (REVIEW ONLY)',
        str(review['recognized_control_fields'])+' identified control fields in '
        +str(review['distinct_approachable_systems'])+' adjustment systems.',
        'ACTUAL CAR DATA is assessed independently of lap-time consistency.',
        'AFTER-RUN TIRE DATA (alignment clues, not proof of optimal camber):',
    ]
    for corner,snapshot in review.get('post_run_tread_evidence',{}).items():
        lines.append(
            '  '+corner+': inside-outside '+
            f"{snapshot['inside_minus_outside_c']:+.1f} C"+
            ('; inside wear excess '+
             f"{snapshot['inside_has_more_wear_by_pct_points']:.1f} pp"
             if snapshot['inside_has_more_wear_by_pct_points'] is not None else '')
        )
    lines.append('Possible investigations (not adjustments to apply together):')
    for system in review['systems'][:max(0,limit)]:
        names='/'.join(x['path'][-1] for x in system['control_paths'][:2])
        lines.append('  - '+system['system']+' ['+str(system['observed_controls'])+' controls]  '+names)
        areas={x['area'] for x in system['telemetry_relevance']}
        lines.append('    '+(', '.join(sorted(areas)) if areas else 'no matching sensor signal')+'; numeric target: UNVERIFIED')
    lines.extend([
        '', 'Causality and exact legal clicks are not proven by this snapshot.',
        'Confirm a handling symptom and legal garage choices to permit a one-step trial.',
    ])
    return '\n'.join(lines)

# Conditional test hypotheses, not an exhaustive car-specific map. A numeric
# preview requires a separately corroborated diagnostic issue *and* genuine
# adjacent garage selections. Direction labels describe physics, not index order.
ISSUE_TO_EXPERIMENT = {
    'front_outer_shoulder_hot': ('Camber', 'front', -1,
        'A small increase in front negative camber MAY improve loaded tread use. '
        'Check O/M/I orientation, pressure, wear and toe first.'),
    'front_inner_shoulder_hot': ('Camber', 'front', 1,
        'A small reduction in front negative camber MAY reduce inner-edge loading. '
        'Check O/M/I orientation, pressure, wear and toe first.'),
    'rear_outer_shoulder_hot': ('Camber', 'rear', -1,
        'A small increase in rear negative camber MAY improve loaded contact. '
        'Check pressure, wear and longitudinal traction.'),
    'rear_inner_shoulder_hot': ('Camber', 'rear', 1,
        'A small reduction in rear negative camber MAY improve longitudinal use. '
        'Check O/M/I, pressure and tire model.'),
    'rear_wheel_slowdown_under_braking': ('Brake bias', 'any', 1,
        'Moving front brake share forward MAY reduce rear lock tendency, but '
        'can increase front lock and braking distance.'),
    'confirmed_exit_oversteer_toe_test': ('Toe', 'rear', 1,
        'Additional rear toe-in MAY improve stability with a drag/temperature '
        'tradeoff. Check actual toe sign and full alignment.'),
    'confirmed_midcorner_front_push': ('Anti-roll bar', 'front', -1,
        'Reducing front roll resistance MAY aid mechanical front grip, with '
        'platform and transient tradeoffs.'),
    'confirmed_exit_oversteer_arb_test': ('Anti-roll bar', 'rear', -1,
        'Reducing rear roll resistance MAY improve on-throttle grip, but must '
        'account for tire load and differential behavior.'),
    'confirmed_kerb_harshness_compression': ('Damper compression', 'any', -1,
        'A softer VERIFIED high-speed compression trial MAY aid bump compliance. '
        'Do not use low-speed clicks or assume force maps.'),
    'confirmed_high_speed_rear_instability': ('Wing', 'any', 1,
        'More verified rear wing downforce MAY aid high-speed stability at '
        'cost of drag, subject to front/rear aero balance and ride heights.'),
    'confirmed_steering_effort_needs_more_caster': ('Caster', 'front', 1,
        'A verified increase in positive caster can change steering effort, camber gain, '
        'and feedback; never infer an optimum from steering angle alone.'),
    'confirmed_hot_tire_pressure_above_validated_target': ('Tire starting pressure', 'any', -1,
        'A one-step lower cold pressure may bring the tire closer to a known measured '
        'operating target, but avoid universal pressure recommendations.'),
    'confirmed_spring_frequency_too_high_front': ('Spring rate', 'front', -1,
        'Softer paired front springs may change ride compliance and roll balance, '
        'but require full spring-perch/ride-height/bump-stop restoration checks.'),
}


def _axis(path):
    sections = {str(p).lower() for p in path[:-1]}
    if sections & {'front','leftfront','rightfront'}:
        return 'front'
    if sections & {'rear','leftrear','rightrear'}:
        return 'rear'
    return 'other'


def _signed(value):
    # Numeric matching is performed only across exact compatible units.
    import re
    m = re.fullmatch(r'\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*([^\d]*)\s*', str(value))
    if not m:
        return None
    return (float(m.group(1)), ''.join(m.group(2).lower().split()))


def _adjacent(old, choices, direction):
    parsed = [_signed(x) for x in choices]
    current = _signed(old)
    if current is None or any(x is None or x[1] != current[1] for x in parsed):
        return None
    if len(set(x[0] for x in parsed)) != len(parsed):
        return None
    order = sorted(zip(parsed,choices),key=lambda x:x[0][0])
    for i,(value,display) in enumerate(order):
        if value == current:
            j = i + direction
            if 0 <= j < len(order):
                return str(order[j][1])
    return None


def _certified_direction(field_family, item, expected_physical_direction):
    """Never infer index-to-force or brake/toe mapping from a path name."""
    if field_family=='Camber':
        # Only signed degree values, not all numeric field formats.
        return expected_physical_direction
    map_specs = {
        'Caster': ('caster_direction','numeric_increase_positive_caster','numeric_decrease_positive_caster'),
        'Tire starting pressure': ('pressure_direction','numeric_increase_pressure','numeric_decrease_pressure'),
        'Brake bias': ('bias_direction','numeric_increase_front','numeric_increase_rear'),
        'Anti-roll bar': ('stiffness_direction','numeric_increase_stiffens','numeric_increase_softens'),
        'Toe': ('toe_direction','numeric_increase_toe_in','numeric_increase_toe_out'),
        'Damper compression': ('damping_direction','numeric_increase_stiffens','numeric_increase_softens'),
        'Wing': ('downforce_direction','numeric_increase_downforce','numeric_decrease_downforce'),
    }
    if field_family == 'Spring rate':
        return expected_physical_direction
    match = map_specs.get(field_family)
    if match is None:
        return None
    choice = item.get(match[0])
    if choice == match[1]:
        return expected_physical_direction
    if choice == match[2]:
        return -expected_physical_direction
    return None


def verified_numeric_trial_previews(setup, *, car, track, profile=None, issues=(),
                                    current_session_num=None, in_garage=False):
    """Produce one-adjacent-step numerical hypotheses across additional systems.

    A stored profile is only evidence the choices existed in a *prior* garage;
    it can show an OFFLINE preview but cannot authorize an actual click. A live
    user-attested current-session capture needs the same SessionNum and garage
    state. Issue objects require manual/sensor corroboration, not lap-time rank.
    """
    from garage_sheet import flatten_setup
    from v8_garage_profiles import validated_options
    profile = profile if isinstance(profile,dict) else {}
    result = {
        'car':car, 'track':track,
        'numeric_trials':[],
        'user_attested_garage_control_count':0,
        'safe_to_apply_without_rechecking_iracing':False,
        'status':'needs_verified_legal_options_and_correlated_handling_evidence',
        'no_lap_time_consistency_gate':True,
        'notes':[
            'Numeric values are adjacent OPTIONS captured from a real garage, not guessed increments.',
            'The evidence describes competing hypotheses, not proof of mechanical cause.',
            'Review dependencies and apply at most one physical experiment at a time.',
        ],
    }
    if car_id(car) is None or profile.get('car_id') != car_id(car):
        return result
    compact = lambda s: ''.join(ch for ch in str(s).lower() if ch.isalnum())
    if compact(profile.get('track')) != compact(track):
        return result
    if not (profile.get('verified_current_session') is True and profile.get('session_open') is True):
        return result
    legal = validated_options(car,setup,profile.get('options',()),open_setup=True)
    result['user_attested_garage_control_count'] = len(legal)
    matched_live = (in_garage and current_session_num is not None
                    and profile.get('session_num') == current_session_num)
    live_label = 'LIVE_CURRENT_GARAGE_RECHECK_REQUIRED' if matched_live else 'OFFLINE_ONLY_REVERIFY_CURRENT_GARAGE'
    if not legal:
        return result
    option_by_path = {tuple(x['path']):x for x in profile.get('options',())
                      if isinstance(x,dict) and isinstance(x.get('path'),list)}
    current = dict(flatten_setup(setup))
    family_by_path = {
        tuple(x['path']):x.get('family')
        for x in catalog_setup(setup,car=car,track=track)['fields']
    }
    for issue in issues:
        if not isinstance(issue,dict) or issue.get('corroborated') is not True:
            continue
        symptom = issue.get('code')
        if symptom not in ISSUE_TO_EXPERIMENT:
            continue
        family, side, physical_dir, rationale = ISSUE_TO_EXPERIMENT[symptom]
        # This condition cannot be established from steering correction alone.
        if not issue.get('evidence_source'):
            continue
        compatible = []
        for option in legal:
            if family_by_path.get(option.path)!=family:
                continue
            if side!='any' and _axis(option.path)!=side:
                continue
            if symptom=='confirmed_kerb_harshness_compression':
                if not str(option.path[-1]).lower().startswith('hs'):
                    continue
            record=option_by_path[option.path]
            direction=_certified_direction(family,record,physical_dir)
            if direction is None:
                continue
            if family=='Camber' and not all(
                _signed(x) is not None and _signed(x)[1]=='deg'
                for x in option.values
            ):
                continue
            target=_adjacent(current[option.path], option.values, direction)
            if target is None:
                continue
            compatible.append({'path':list(option.path),'old':current[option.path],
                               'test':target})
        if not compatible:
            continue
        # Paired axle controls must be changed symmetrically in this first
        # iteration. Alignment asymmetry is intentionally not automated.
        paired=family in ('Camber','Spring rate','Caster')
        if family=='Damper compression':
            selected_corner=issue.get('observed_corner')
            compatible=[x for x in compatible if selected_corner in x['path']]
            if len(compatible)!=1:
                continue
        if paired:
            if side not in ('front','rear'):
                continue
            if side in ('front','rear'):
                left,right=('left'+side,'right'+side)
                selected=[x for x in compatible
                          if _axis(x['path'])==side
                          and any(str(p).lower()==left for p in x['path'][:-1])]
                selected += [x for x in compatible
                             if _axis(x['path'])==side
                             and any(str(p).lower()==right for p in x['path'][:-1])]
                if len(selected)!=2:
                    continue
            compatible=selected
        else:
            compatible=compatible[:1]
        result['numeric_trials'].append({
            'issue':symptom,
            'family':family,
            'garage_changes':compatible,
            'why':rationale,
            'test_type':'conditional_engineering_hypothesis',
            'proof':issue['evidence_source'],
            'status':live_label,
            'has_current_session_user_attestation':bool(matched_live),
            'calibrated_lap_gain_seconds':None,
            'automatically_applied':False,
        })
    result['status']=('numeric_one_step_trials_available_recheck_before_test'
                      if result['numeric_trials']
                      else 'no_directionally_certified_numeric_trials_for_issues')
    return result
