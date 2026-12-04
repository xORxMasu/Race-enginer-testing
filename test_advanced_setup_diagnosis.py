"""Reproducible engineering-data tests. All selectable values are SYNTHETIC."""
import copy
import unittest

from advanced_setup_diagnosis import (
    multi_system_review, replay_dynamics, readable_review,
    verified_numeric_trial_previews,
)
from test_iracing_setup_export import SYNTHETIC
from iracing_setup_export import parse_export

CAR='v8supercars holden2014'
TRACK='roadatlanta full'
SETUP = {
    'Chassis': {
        'Front': {'ARBArmSetting':'1','BrakePressureBias':'53.9%'},
        'Rear': {'ARBArmSetting':'2','WingSetting':'22.5 deg'},
        'LeftFront': {'Camber':'-4.5 deg', 'Caster':'+19.1 deg',
                      'LSCompDamping':'5 clicks','HSCompDamping':'8 clicks',
                      'SpringRate':'743 lbs/in'},
        'RightFront': {'Camber':'-4.5 deg','Caster':'+19.1 deg',
                       'SpringRate':'743 lbs/in'},
        'LeftRear': {'ToeIn':'+0.039 "', 'Camber':'-2.5 deg'},
        'RightRear': {'ToeIn':'+0.039 "', 'Camber':'-2.5 deg'},
    },
    'Tires': {'LeftFront': {'LastHotPressure':'24.0 psi', 'ColdPressure':'20.5 psi'}}
}


def legal(path, values, **mapping):
    return {'path':path, 'values':values,
            'origin':'user_verified_current_open_garage', **mapping}


def profile(options):
    return {'car_id':'holden_vf_2014','track':TRACK,
            'verified_current_session':True,'session_open':True,
            'session_num':42,'options':options}


def claim(code):
    return {'code':code, 'corroborated':True,
            'evidence_source':'SYNTHETIC TEST condition + verified garage options'}


class WideDiagnosisTests(unittest.TestCase):
    def test_catalog_includes_camber_caster_toe_damper_springs_arb_wing(self):
        report = multi_system_review(SETUP,car=CAR,track=TRACK)
        names={x['system'] for x in report['systems']}
        self.assertTrue({'Camber','Caster','Toe','Spring rate',
                         'Damper compression','Anti-roll bar','Wing','Brake bias'} <= names)
        self.assertEqual(report['numeric_targets_verified'],0)
        self.assertFalse(report['lap_time_used_as_proof_of_handling'])
        self.assertIn('Causality',readable_review(report))

    def test_no_profile_no_numeric_target_even_with_issue(self):
        report = verified_numeric_trial_previews(
            SETUP,car=CAR,track=TRACK,
            issues=[claim('front_outer_shoulder_hot')]
        )
        self.assertEqual(report['numeric_trials'],[])
        self.assertEqual(report['user_attested_garage_control_count'],0)
        self.assertFalse(report['safe_to_apply_without_rechecking_iracing'])

    def test_numeric_front_camber_requires_two_exact_verified_legal_choices(self):
        two=[legal(['Chassis',s,'Camber'],['-4.6 deg','-4.5 deg','-4.4 deg'])
             for s in ('LeftFront','RightFront')]
        before=copy.deepcopy(SETUP)
        report=verified_numeric_trial_previews(
            SETUP,car=CAR,track=TRACK,profile=profile(two),
            issues=[claim('front_outer_shoulder_hot')],
            current_session_num=42,in_garage=True,
        )
        self.assertEqual(len(report['numeric_trials']),1)
        trial=report['numeric_trials'][0]
        self.assertEqual([x['test'] for x in trial['garage_changes']],
                         ['-4.6 deg','-4.6 deg'])
        self.assertEqual(len(trial['garage_changes']),2)
        self.assertTrue(trial['has_current_session_user_attestation'])
        self.assertFalse(report['safe_to_apply_without_rechecking_iracing'])
        self.assertIsNone(trial['calibrated_lap_gain_seconds'])
        self.assertEqual(SETUP,before)

    def test_front_camber_both_sides_required_not_only_left(self):
        one=[legal(['Chassis','LeftFront','Camber'],['-4.6 deg','-4.5 deg'])]
        report=verified_numeric_trial_previews(
            SETUP,car=CAR,track=TRACK,profile=profile(one),
            issues=[claim('front_outer_shoulder_hot')]
        )
        self.assertEqual(report['numeric_trials'],[])

    def test_unverified_origin_or_wrong_track_never_authorizes(self):
        rec=legal(['Chassis','LeftFront','Camber'],['-4.6 deg','-4.5 deg'])
        rec['origin']='unverified_export_draft'
        report=verified_numeric_trial_previews(
            SETUP,car=CAR,track=TRACK,profile=profile([rec]),
            issues=[claim('front_outer_shoulder_hot')]
        )
        self.assertEqual(report['numeric_trials'],[])
        wrong=profile([rec]);wrong['track']='elsewhere'
        report=verified_numeric_trial_previews(
            SETUP,car=CAR,track=TRACK,profile=wrong,
            issues=[claim('front_outer_shoulder_hot')]
        )
        self.assertEqual(report['numeric_trials'],[])

    def test_arb_numbering_rejects_unknown_stiffness_mapping(self):
        options=[legal(['Chassis','Rear','ARBArmSetting'],['1','2','3'])]
        result=verified_numeric_trial_previews(
            SETUP,car=CAR,track=TRACK,profile=profile(options),
            issues=[claim('confirmed_exit_oversteer_arb_test')],
        )
        self.assertFalse(result['numeric_trials'])
        options[0]['stiffness_direction']='numeric_increase_stiffens'
        result=verified_numeric_trial_previews(
            SETUP,car=CAR,track=TRACK,profile=profile(options),
            issues=[claim('confirmed_exit_oversteer_arb_test')],
        )
        self.assertEqual(result['numeric_trials'][0]['garage_changes'][0]['test'],'1')
        self.assertEqual(result['numeric_trials'][0]['status'],
                         'OFFLINE_ONLY_REVERIFY_CURRENT_GARAGE')

    def test_brake_bias_one_step_only_with_verified_direction(self):
        options=[legal(['Chassis','Front','BrakePressureBias'],
                       ['53.5%','53.9%','54.3%'],
                       bias_direction='numeric_increase_front')]
        report=verified_numeric_trial_previews(
            SETUP,car=CAR,track=TRACK,profile=profile(options),
            issues=[claim('rear_wheel_slowdown_under_braking')]
        )
        self.assertEqual(report['numeric_trials'][0]['garage_changes'][0]['test'],
                         '54.3%')

    def test_damper_click_only_with_verified_mapping_and_specific_corner(self):
        options=[legal(['Chassis','LeftFront','HSCompDamping'],
                       ['7 clicks','8 clicks','9 clicks'],
                       damping_direction='numeric_increase_stiffens')]
        issue=claim('confirmed_kerb_harshness_compression')
        report=verified_numeric_trial_previews(
            SETUP,car=CAR,track=TRACK,profile=profile(options),issues=[issue]
        )
        self.assertFalse(report['numeric_trials'])
        issue['observed_corner']='LeftFront'
        report=verified_numeric_trial_previews(
            SETUP,car=CAR,track=TRACK,profile=profile(options),issues=[issue]
        )
        self.assertEqual(report['numeric_trials'][0]['garage_changes'][0]['test'],
                         '7 clicks')

    def test_partial_unconfirmed_issue_never_authorizes_click(self):
        options=[legal(['Chassis','Front','BrakePressureBias'],
                       ['53.5%','53.9%','54.3%'],
                       bias_direction='numeric_increase_front')]
        issue=claim('rear_wheel_slowdown_under_braking');issue['corroborated']=False
        report=verified_numeric_trial_previews(
            SETUP,car=CAR,track=TRACK,profile=profile(options),issues=[issue]
        )
        self.assertFalse(report['numeric_trials'])

    def test_native_omi_and_imo_with_tread_wear_are_not_discarded(self):
        from advanced_setup_diagnosis import tire_tread_evidence
        document=parse_export('''<!DOCTYPE HTML><html><head><meta name="GENERATOR" content="iRacing.com Simulator"></head>
        <body><h2>iRacing.com Motorsport Simulations<br>v8supercars holden2014 setup: x<br>
        track: roadatlanta full</h2><h2><u>LEFT FRONT:</u></h2>
        Last temps O M I:<u>172F</u><br><u>181F</u><br><u>190F</u><br>
        Tread remaining:<u>96%</u><br><u>95%</u><br><u>95%</u><br>
        <h2><u>RIGHT FRONT:</u></h2>
        Last temps I M O:<u>163F</u><br><u>150F</u><br><u>136F</u><br>
        Tread remaining:<u>96%</u><br><u>97%</u><br><u>99%</u><br>
        <h2><u>FRONT:</u></h2>Brake pressure bias:<u>53.9%</u><br>
        <h2><u>LEFT FRONT:</u></h2>Spring rate:<u>743 lbs/in</u><br>
        <h2><u>RIGHT FRONT:</u></h2>Spring rate:<u>743 lbs/in</u><br>
        <h2><u>REAR:</u></h2>Wing setting:<u>22.5 deg</u><br>
        </body></html>''')
        tire=tire_tread_evidence(document['setup'])
        self.assertEqual(tire['LeftFront']['inside_minus_outside_c'],10.0)
        self.assertEqual(tire['RightFront']['inside_minus_outside_c'],15.0)
        self.assertEqual(tire['RightFront']['inside_has_more_wear_by_pct_points'],3.0)
        self.assertFalse(tire['RightFront']['independent_legal_optimization_target'])

    def test_real_parser_extracts_multiple_systems(self):
        source=parse_export(SYNTHETIC)
        report=multi_system_review(source['setup'],car=source['car'],track=source['track'])
        self.assertGreater(report['garage_fields'],3)
        self.assertGreater(report['distinct_approachable_systems'],1)


if __name__ == '__main__':
    unittest.main()
