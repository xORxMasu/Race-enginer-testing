"""Record actual SDK-observed garage setting deltas, locally and without writes to iRacing.

This is an observation of CarSetup state changes. It does not prove the
player clicked a specific UI control, that the change improved handling,
or that any exported .sto was modified.
"""
import json
import time


def create_archive_table(connection):
    connection.execute(
        'CREATE TABLE IF NOT EXISTS setup_change_history '
        '(captured REAL NOT NULL, car TEXT, track TEXT, session TEXT, '
        'revision INTEGER, changes_json TEXT)'
    )


def archive_change(connection, *, car, track, session, revision, changes, clock=None):
    """Persist true before/after values from SetupTracker once per detected edit."""
    if not changes:
        return 0
    items = []
    for change in changes:
        if not isinstance(change, (tuple, list)) or len(change) != 3:
            continue
        path, before, after = change
        if not path or before == after:
            continue
        items.append({
            'path': str(path), 'before': str(before), 'after': str(after),
        })
    if not items:
        return 0
    create_archive_table(connection)
    connection.execute(
        'INSERT INTO setup_change_history '
        '(captured, car, track, session, revision, changes_json) '
        'VALUES (?, ?, ?, ?, ?, ?)',
        (float(time.time() if clock is None else clock),
         str(car), str(track), str(session), int(revision),
         json.dumps(items, ensure_ascii=False)),
    )
    return len(items)
