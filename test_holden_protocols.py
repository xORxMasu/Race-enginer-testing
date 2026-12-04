"""Legacy V8 component protocols: never promote observed values to legal clicks."""
import unittest
from iracing_setup_export import parse_export
from test_iracing_setup_export import SYNTHETIC
from holden_protocols import protocol_audit
from test_recorded_setup_engine import telemetry_ibt
from recorded_setup_engine import analyze_ibt_file
from garage_control_catalog import classify_field


class HoldenProtocolTests(unittest.TestCase):
    def test_real_family_names_are_unverified(self):
        doc=parse_export(SYNTHETIC)
        audit=protocol_audit(doc['setup'],car=doc['car'],track=doc['track'])
        self.assertTrue(audit['supported_legacy_v8'])
        self.assertGreater(audit['recognized_control_family_fields'], 0)
        self.assertTrue(all(x['numeric_target_from_export'] is None
                            and not x['garage_options_verified']
                            and not x['current_build_compatibility_verified']
                            for x in audit['reviewable_controls']))
        self.assertTrue(audit['code_runs_offline_no_paid_services'])

    def test_bump_gaps_perches_damper_length_are_coupled(self):
        for path,family in [
            (('Chassis','LeftFront','BumpRubberGap'),'Bump stop gap'),
            (('Chassis','RightFront','SpringPerchOffset'),'Spring perch'),
            (('Chassis','LeftRear','DamperLength'),'Damper length'),
            (('Chassis','Front','RollCenter'),'Roll center'),
        ]:
            with self.subTest(path=path):
                self.assertEqual(classify_field('v8supercars holden2014',path)['family'],family)

    def test_real_recording_replay_carries_source_scoped_provenance(self):
        doc=parse_export(SYNTHETIC)
        record=analyze_ibt_file(telemetry_ibt(2),setup_document=doc)
        self.assertEqual(record['garage_protocol_audit']['car'],doc['car'])
        self.assertFalse(record['legal_numeric_targets'])
        self.assertTrue(record['garage_protocol_audit']['source_urls']['legacy_2016'].startswith('https://www.iracing.com/'))


if __name__ == '__main__':
    unittest.main()
