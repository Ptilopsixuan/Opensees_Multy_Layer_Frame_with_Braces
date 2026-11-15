"""Strict reuse and migration of complete or stopped historical cases."""
from __future__ import annotations

import io
import json
from pathlib import Path
import shutil
from datetime import datetime

import numpy as np

from .case import can_reuse, read_status
from .config import MODEL_DIR


def matching_stopped(case) -> bool:
    """A stopped result is reusable evidence, never a completed time history."""
    try:
        path = case.directory
        process = json.loads((path / 'process.json').read_text(encoding='utf-8'))
        status = read_status(path)
        if process['return_code'] == 0 or process['command'] != case.command or status.get('status') != 'failed':
            return False
        if case.args.gal is not None and not np.isclose(float(status['pga_gal']), case.args.gal, rtol=1e-10):
            return False
        if case.args.gal is None and not np.isclose(float(status['ground_motion_scale']), case.manifest['scale'], rtol=1e-12, atol=0):
            return False
        sources = list((MODEL_DIR / 'TCL').glob('*.tcl'))
        snapshot = path / 'source_snapshot'
        if {p.name for p in snapshot.glob('*.tcl')} != {p.name for p in sources}:
            return False
        if any((snapshot / p.name).read_bytes() != p.read_bytes() for p in sources):
            return False
        if (path / 'parameters_used.tcl').read_bytes() != (MODEL_DIR / 'TCL/0.parameters.tcl').read_bytes():
            return False
        if case.args.parameters and (path / 'parameter_overrides.tcl').read_bytes() != case.args.parameters.read_bytes():
            return False
        motion = io.StringIO()
        np.savetxt(motion, case.acceleration, fmt='%.12e')
        return (path / 'accel_g.txt').read_text(encoding='utf-8') == motion.getvalue()
    except (OSError, KeyError, ValueError, TypeError):
        return False


def import_verified(source, target, stopped=False):
    """Keep original process evidence while relocating only raw data and sources."""
    target.directory.mkdir(parents=True)
    for path in source.directory.iterdir():
        if path.is_file() and path.suffix.lower() not in {'.png', '.svg', '.pdf', '.html'}:
            if path.name != 'bflp_combined_hysteresis.csv':
                shutil.copy2(path, target.directory / path.name)
        elif path.is_dir() and (path.name == 'source_snapshot' or path.name.startswith('failed_attempt_')):
            shutil.copytree(path, target.directory / path.name)
    process_path = target.directory / 'process.json'
    process = json.loads(process_path.read_text(encoding='utf-8'))
    origin = {'source_directory': str(source.directory), 'original_process': process,
              'verified_at': datetime.now().astimezone().isoformat(),
              'status': 'stopped' if stopped else 'completed',
              'checks': ['exact command, motion and Tcl sources', 'actual PGA',
                         'stopped evidence' if stopped else 'normal exit and full response duration']}
    (target.directory / 'reuse_origin.json').write_text(json.dumps(origin, indent=2), encoding='utf-8')
    process['command'], process['relocated_from'] = target.command, str(source.directory)
    process_path.write_text(json.dumps(process, indent=2), encoding='utf-8')
    if not (matching_stopped(target) if stopped else can_reuse(target)):
        raise ValueError(f'Imported case failed verification: {target.directory}')
