"""Actual local CarSetup delta history tests. No simulator needed."""
import json
import sqlite3
import unittest
from setup_change_archive import archive_change, create_archive_table

class SetupChangeArchiveTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        create_archive_table(self.db)

    def test_exact_before_after_values_persist(self):
        n = archive_change(
            self.db, car='v8supercars holden2014',
            track='roadatlanta full', session=7, revision=2,
            changes=(('Chassis/Rear/ARBArmSetting', '2', '1'),
                     ('Chassis/Front/BrakePressureBias', '53.9%', '54.3%')),
            clock=1000.0,
        )
        self.assertEqual(n, 2)
        got = self.db.execute(
            'SELECT captured,car,track,session,revision,changes_json '
            'FROM setup_change_history').fetchone()
        self.assertEqual(got[:5], (1000.0,'v8supercars holden2014',
                                   'roadatlanta full','7',2))
        deltas = json.loads(got[5])
        self.assertEqual(deltas[0]['path'],'Chassis/Rear/ARBArmSetting')
        self.assertEqual(deltas[0]['before'],'2')
        self.assertEqual(deltas[0]['after'],'1')
        self.assertEqual(deltas[1]['after'],'54.3%')

    def test_no_database_row_when_no_valid_change(self):
        archive_change(self.db, car='car',track='track',session=7,
                       revision=0,changes=())
        archive_change(self.db, car='car',track='track',session=7,
                       revision=0,changes=(('X','2','2'),))
        self.assertEqual(
            self.db.execute('SELECT COUNT(*) FROM setup_change_history').fetchone()[0],0)

    def test_existing_table_safe_on_restart(self):
        create_archive_table(self.db)
        create_archive_table(self.db)
        self.assertEqual(
            self.db.execute("SELECT name FROM sqlite_master WHERE name='setup_change_history'").fetchone()[0],
            'setup_change_history')

if __name__ == '__main__':
    unittest.main()
