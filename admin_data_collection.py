"""Explicit local-only iRacing setup/telemetry inventory for Admin / Data.

Read-only: no internet, garage edits, .sto parsing, account access or uploads.
Only the default Documents/iRacing tree or a folder chosen by the user is scanned.
"""
from collections import Counter
from pathlib import Path
import os
import sqlite3
import time
from garage_sheet import flatten_setup
from v8_garage_profiles import car_id

KINDS = {'.ibt': 'recording', '.sto': 'native_setup',
         '.htm': 'garage_html', '.html': 'garage_html'}
MAX_ITEMS = 3000


def candidate_iracing_roots(home=None, environ=None):
    environ = os.environ if environ is None else environ
    home = Path(home) if home is not None else Path.home()
    folders = [home / 'Documents' / 'iRacing']
    for key in ('OneDrive', 'OneDriveConsumer', 'OneDriveCommercial'):
        value = environ.get(key)
        if value:
            folders.append(Path(value) / 'Documents' / 'iRacing')
    folders.extend((home / 'OneDrive' / 'Documents' / 'iRacing',
                    home / 'OneDrive - Personal' / 'Documents' / 'iRacing'))
    seen, result = set(), []
    for folder in folders:
        normal = os.path.normcase(str(folder.expanduser()))
        if normal not in seen:
            seen.add(normal)
            result.append(folder.expanduser())
    return result


def find_iracing_root(explicit=None, home=None, environ=None):
    if explicit is not None:
        folder = Path(explicit).expanduser()
        return folder if folder.is_dir() else None
    candidates = candidate_iracing_roots(home, environ)
    for folder in candidates:
        if folder.is_dir() and ((folder / 'telemetry').exists() or
                                (folder / 'setups').exists()):
            return folder
    return next((folder for folder in candidates if folder.is_dir()), None)


def _files_in(folder, suffixes, *, recursive=True, limit=MAX_ITEMS):
    if not folder.is_dir():
        return []
    found, scanned = [], 0
    for parent, dirs, files in os.walk(folder, followlinks=False):
        depth = len(Path(parent).relative_to(folder).parts)
        dirs[:] = [x for x in dirs if not x.startswith('.')]
        if depth >= 4 or not recursive:
            dirs.clear()
        for name in files:
            scanned += 1
            if scanned > limit:
                return found
            path = Path(parent) / name
            if path.suffix.lower() not in suffixes or path.is_symlink():
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            if path.is_file():
                found.append({
                    'path': str(path), 'name': path.name,
                    'kind': KINDS[path.suffix.lower()],
                    'extension': path.suffix.lower(),
                    'size_bytes': stat.st_size,
                    'modified_unix': round(stat.st_mtime, 1),
                })
    return found


def _db_counts(file):
    file = Path(file)
    if not file.is_file():
        return {'found': False}
    out = {'found': True, 'tables': {}}
    try:
        connection = sqlite3.connect(file.as_uri() + '?mode=ro', uri=True, timeout=2.0)
        try:
            for name in ('laps', 'samples', 'setup_reviews', 'setup_change_history'):
                try:
                    row = connection.execute(
                        'SELECT COUNT(*) FROM "' + name + '"'
                    ).fetchone()
                    out['tables'][name] = int(row[0])
                except sqlite3.DatabaseError:
                    continue
        finally:
            connection.close()
    except (sqlite3.DatabaseError, OSError) as error:
        out['warning'] = type(error).__name__ + ': local database temporarily unavailable'
    return out


def safe_live_summary(latest=None, sdk_connected=False):
    latest = latest if isinstance(latest, dict) else {}
    setup = latest.get('setup') or {}
    fields = [list(path) for path, _ in flatten_setup(setup)] if isinstance(setup, dict) else []
    available = latest.get('available_variables') or []
    interesting = ('Speed', 'Brake', 'Throttle', 'SteeringWheelAngle',
                   'YawRate', 'LatAccel', 'Lap', 'LapDistPct', 'SessionTime',
                   'LapLastLapTime', 'LFshockVel', 'RFshockVel',
                   'LRshockVel', 'RRshockVel')
    declared = set(available)
    return {
        'sdk_connected': bool(sdk_connected),
        'supported_car': car_id(latest.get('car_path') or latest.get('car')),
        'telemetry_channels_available': [x for x in interesting if x in declared],
        'telemetry_channels_missing': [x for x in interesting if x not in declared],
        'total_sdk_variable_names': len(available),
        'garage_values_read_from_sdk': len(fields),
        'garage_field_paths': fields[:150],
        'editable_controls_from_sdk': 'not_exposed',
        'legal_options_from_sdk': 'not_exposed',
    }


def scan_iracing_data(iracing_root=None, local_data_root=None, *,
                      home=None, environ=None, now=None):
    root = find_iracing_root(iracing_root, home, environ)
    clock = time.time() if now is None else float(now)
    files = []
    if root is not None:
        files.extend(_files_in(root / 'telemetry', {'.ibt'}))
        files.extend(_files_in(root / 'setups', {'.sto', '.htm', '.html'}))
        files.extend(_files_in(root, {'.htm', '.html'}, recursive=False))
    if local_data_root is not None:
        local = Path(local_data_root)
        if local.is_dir():
            files.extend(_files_in(local, {'.htm', '.html', '.ibt'}, recursive=False))
    unique = {str(Path(x['path']).resolve()): x for x in files}
    items = sorted(unique.values(), key=lambda x: x['modified_unix'], reverse=True)
    for entry in items:
        entry['ready_for_analysis'] = (
            entry['kind'] == 'recording' and entry['size_bytes'] >= 144
            and clock - entry['modified_unix'] >= 30.0
        )
    counts = dict(Counter(x['kind'] for x in items))
    for kind in ('recording', 'native_setup', 'garage_html'):
        counts.setdefault(kind, 0)
    database = (_db_counts(Path(local_data_root) / 'telemetry.sqlite3')
                if local_data_root is not None else {'found': False})
    missing = []
    if root is None:
        missing.append('iRacing Documents folder not found. Choose it manually.')
    if not counts['recording']:
        missing.append('No .ibt recordings. Press Alt+L in iRacing, then exit the car to finalize recording.')
    if not counts['garage_html']:
        missing.append('No Garage Export .htm in the scanned folders. Use Garage > Export or import the .htm manually.')
    if not counts['native_setup']:
        missing.append('No saved .sto setups in the scanned folder (not required for telemetry analysis).')
    missing.append('Garage legal choices and physical ARB stiffness directions are not exposed by the iRacing SDK; verify them in the garage.')
    return {
        'iracing_folder_found': root is not None,
        'iracing_root': str(root) if root else None,
        'local_data_folder_found': bool(local_data_root and Path(local_data_root).is_dir()),
        'counts': counts, 'inventory': items,
        'local_database': database, 'missing_or_manual_steps': missing,
        'files_modified': False, 'external_upload_performed': False,
        'paid_service_required': False,
        'note': 'Metadata inventory only; no setup legal choice extraction.',
    }


def public_diagnostics(inventory, live=None):
    inventory = inventory if isinstance(inventory, dict) else {}
    recent = [{
        'kind': item.get('kind'), 'extension': item.get('extension'),
        'size_bytes': item.get('size_bytes'),
        'ready_for_analysis': bool(item.get('ready_for_analysis')),
    } for item in inventory.get('inventory', [])[:30]]
    live = live if isinstance(live, dict) else {}
    return {
        'schema': 1, 'privacy': 'redacted_local_summary_only',
        'folder_detected': bool(inventory.get('iracing_folder_found')),
        'counts': inventory.get('counts', {}),
        'local_database': inventory.get('local_database', {'found': False}),
        'recent_file_types': recent,
        'live_sdk': safe_live_summary(live.get('latest'), live.get('connected', False)),
        'missing_or_manual_steps': inventory.get('missing_or_manual_steps', []),
        'paid_service_required': False, 'raw_telemetry_included': False,
        'native_setup_bytes_included': False,
    }


def human_admin_report(inventory, latest=None, connected=False):
    counts = inventory['counts']
    sdk = safe_live_summary(latest, connected)
    lines = [
        'LOCAL DATA COLLECTION — NO SUBSCRIPTION / NO CLOUD UPLOAD',
        '', 'iRacing directory: ' + (inventory['iracing_root'] or 'Not found'),
        'Saved telemetry .ibt: ' + str(counts['recording']),
        'Saved car setup .sto: ' + str(counts['native_setup']) +
        ' (binary: metadata only)',
        'Garage HTML exports: ' + str(counts['garage_html']), '',
        'Race Engineer local database: ' + (
            'FOUND' if inventory['local_database']['found'] else 'Not found'),
    ]
    for name, count in sorted(inventory['local_database'].get('tables', {}).items()):
        lines.append('  ' + name + ': ' + str(count) + ' rows')
    lines.extend([
        '', 'CURRENT IRACING SDK',
        'Connected: ' + ('YES' if connected else 'No — works offline'),
        'Recognized car: ' + str(sdk['supported_car'] or 'not identified'),
        'SDK variable names: ' + str(sdk['total_sdk_variable_names']),
        'SDK garage values: ' + str(sdk['garage_values_read_from_sdk']),
        'Garage legal range/click mapping: NOT EXPOSED',
        '', 'MOST RECENT FILES (ONLY ON YOUR COMPUTER)',
    ])
    for item in inventory['inventory'][:8]:
        lines.append('  ' + item['kind'] + ' | ' + item['name'] + ' | ' +
                     str(round(item['size_bytes'] / 1048576, 1)) + ' MB' +
                     (' | recently modified, not ready for replay'
                      if item['kind'] == 'recording' and not item['ready_for_analysis'] else ''))
    lines.extend(['', 'STILL NEEDED / NEXT ACTION'])
    lines.extend('  • ' + step for step in inventory['missing_or_manual_steps'])
    lines.extend([
        '', 'Scan refreshes the file inventory.',
        'Collect Latest imports a matching Holden Garage Export and finished IBT if available.',
        'Export Redacted Report saves counts and missing capabilities only.',
        'No files are edited or uploaded, and garage settings are never changed automatically.',
    ])
    return '\n'.join(lines)
