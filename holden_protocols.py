"""Free, auditable legacy V8 engineering rulebook: no paid API and no blind edits.

Physical directions here are not iRacing garage click mappings. A 2016 car
article does not establish current build rules, technical legality, or tire
model sensitivity. Always keep those limitations attached to advice.
"""
from garage_control_catalog import catalog_setup
from v8_garage_profiles import car_id

SOURCES = {
    'legacy_2016': 'https://www.iracing.com/2016-season-3-release-notes/',
    'bump_stop': 'https://www.iracing.com/commodores-garage-18-implementing-bump-stop/',
    'iracing_guide': 'https://support.iracing.com/support/solutions/articles/31000168572',
    'irsdk': 'https://github.com/kutu/pyirsdk',
}

# A car-specific *system* and review checklist, not a car-specific calibration.
FAMILY_GUIDANCE = {
    'Tire starting pressure': {
        'why': 'Initial inflation affects the subsequent tire state; interpret hot readings alongside run duration, track temperature, wheel load and driver inputs.',
        'dependencies': ('After-run tire pressures', 'tread/temperature history', 'fuel', 'track temperature'),
        'not_proven_by': 'A single left/right hot pressure difference',
    },
    'Spring rate': {
        'why': 'Wheel stiffness depends on motion ratio and nonlinear bump rubber engagement; an isolated spring change alters chassis loading and available ride travel.',
        'dependencies': ('Other axle spring', 'spring perch', 'ride heights', 'corner weights', 'bump rubber gap', 'damper length'),
        'not_proven_by': 'Raw spring-rate front percentage or a lap time',
    },
    'Spring perch': {
        'why': '2014 V8 suspension uses coupled spring-perch, damper-length and bump-gap adjustments.',
        'dependencies': ('Damper length', 'shock deflection', 'ride height', 'bump rubber gap', 'crossweight'),
        'not_proven_by': 'A single corner ride-height observation',
    },
    'Damper length': {
        'why': 'The 2014 V8 damper length and spring perch interact with bump-rubber engagement; preserve and recheck static heights.',
        'dependencies': ('Spring perch', 'bump rubber gap', 'shock deflection', 'static ride heights'),
        'not_proven_by': 'Shock velocity p95 alone',
    },
    'Bump stop gap': {
        'why': 'Bump rubber onset can change effective suspension stiffness sharply; the 2014 V8 garage couples gap with damper length/perch.',
        'dependencies': ('Spring perch', 'damper length', 'shock deflection', 'ride height'),
        'not_proven_by': 'Static gap alone or shock-deflection range alone',
    },
    'Damper compression': {
        'why': 'Compression damping affects motion during bump/compression events, but the correct click sign and force curves are unverified.',
        'dependencies': ('Shock speed distribution', 'ride-height history', 'bump rubber coupling', 'actual force-versus-velocity mapping'),
        'not_proven_by': 'High p95 shock speed by itself',
    },
    'Damper rebound': {
        'why': 'Rebound damping influences extension; high/low-speed adjusters can interact and actual force maps must be verified.',
        'dependencies': ('Shock speed distribution', 'jacking/down event context', 'damper force curves'),
        'not_proven_by': 'High p95 rebound speed by itself',
    },
    'Anti-roll bar': {
        'why': 'Front/rear lateral load-transfer distribution can influence handling balance, but the arm setting index is not a verified stiffness value.',
        'dependencies': ('Front and rear effective bar rates', 'preload', 'springs', 'tire behavior', 'corner phase'),
        'not_proven_by': 'Steering-angle corrections without driver/vehicle-state corroboration',
    },
    'Toe': {
        'why': 'Toe can affect steering response, tire scrub and tire temperatures; the correct units/sign and car-specific window must be verified.',
        'dependencies': ('Camber', 'tire temperatures', 'straight-line stability', 'actual click units'),
        'not_proven_by': 'One lap, one hot temperature snapshot or one steering correction',
    },
    'Camber': {
        'why': 'Camber affects tire contact and thermal distribution under lateral load; off/on-run temperature gradients are not a full tire model.',
        'dependencies': ('Toe', 'temperature across tread', 'wear', 'lateral load', 'track characteristics'),
        'not_proven_by': 'Only one post-run O/M/I temperature snapshot',
    },
    'Caster': {
        'why': 'Caster affects steering geometry and camber with lock; driver feel and legal adjustment range are car-dependent.',
        'dependencies': ('Camber', 'toe', 'steering torque', 'geometry'),
        'not_proven_by': 'Steering wheel angle alone',
    },
    'Brake bias': {
        'why': 'Brake torque distribution must be checked against tire load, lock tendency, ABS if present, and driving technique.',
        'dependencies': ('Actual front/rear lock evidence', 'fuel', 'brake pressure curve', 'driver trail braking'),
        'not_proven_by': 'Static front corner-weight percentage',
    },
    'Wing': {
        'why': 'Wing angle can affect downforce and drag, with setup- and speed-dependent aerodynamic balance.',
        'dependencies': ('Ride heights', 'pitch', 'speed zones', 'drag/downforce sensitivity'),
        'not_proven_by': 'One recorded maximum speed',
    },
    'Roll center': {
        'why': 'Roll-center selection affects load-transfer geometry; mapping between menu choices and actual geometry is not in the export.',
        'dependencies': ('Spring/bar balance', 'ride height', 'dynamic roll behavior'),
        'not_proven_by': 'A single categorical menu label such as Mid/High',
    },
    'Fuel level': {
        'why': 'Fuel load changes mass and balance; comparisons require matching fuel and tire history.',
        'dependencies': ('Race length', 'consumption', 'driver pace', 'setup reference fuel'),
        'not_proven_by': 'An uncalibrated one-lap change',
    },
    'Gear selection': {
        'why': 'Drop/final drive ratio selection requires RPM/gear/speed and verified compatible ratios.',
        'dependencies': ('Gear ratios', 'RPM limit', 'straight speeds', 'engine map'),
        'not_proven_by': 'Maximum speed alone',
    },
}

# Existing catalog has historical/readout rules. Add missing names there
# rather than infer if an unknown field can be edited.

def protocol_audit(setup, *, car, track):
    catalog = catalog_setup(setup, car=car, track=track)
    rows=[]
    for field in catalog['fields']:
        family=field.get('family')
        if family not in FAMILY_GUIDANCE:
            continue
        guide=FAMILY_GUIDANCE[family]
        rows.append({
            'path': field['path'], 'current_value': field['value'],
            'family': family, 'field_kind': field['kind'],
            'engineering_role': guide['why'],
            'dependencies_to_review': list(guide['dependencies']),
            'insufficient_evidence_example': guide['not_proven_by'],
            'numeric_target_from_export': None,
            'garage_options_verified': False,
            'current_build_compatibility_verified': False,
            'authority': 'engineering_review_only',
        })
    return {
        'supported_legacy_v8': car_id(car) is not None,
        'car': car, 'track': track,
        'source_urls': SOURCES,
        'total_observed_garage_fields': catalog['field_count'],
        'recognized_control_family_fields': len(rows),
        'reviewable_controls': rows,
        'code_runs_offline_no_paid_services': True,
        'strict_limits': [
            'Official historical setup articles describe dynamics, not current legal clicks.',
            'IBT does not prove which setup was in use.',
            'Only actual current iRacing garage can verify selectable values.',
            'No cloud AI, payment, or access to proprietary car physics is required for these reviews.',
        ],
    }
