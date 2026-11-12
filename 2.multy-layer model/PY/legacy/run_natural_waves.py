"""Five natural AT2 records at 510 gal, with a compact, categorized result folder.

Only AT2 files directly inside waves/ are used. Verified complete results can be
imported from the previous batch; stopped cases are rerun unless --report-only.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import io
import json
from pathlib import Path
import shutil

import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run import DEFAULTS
from runner.case import (can_reuse, finish_case, make_case, read_status,
                         save_case_metadata, write_case_inputs)
from runner.config import BRACE_TYPES, MODEL_DIR, ROOT, parse_arguments
from runner.solver import run_solvers
from runner.state import RunState, run_logging


def matching_stopped(case) -> bool:
    """Allow reporting a failed history only when its solver inputs still match."""
    try:
        path = case.directory
        process = json.loads((path / 'process.json').read_text(encoding='utf-8'))
        if process['return_code'] == 0 or process['command'] != case.command:
            return False
        status = read_status(path)
        if status.get('status') != 'failed' or not np.isclose(float(status['pga_gal']), case.args.gal):
            return False
        sources = list((MODEL_DIR / 'TCL').glob('*.tcl'))
        snapshot = path / 'source_snapshot'
        if {p.name for p in snapshot.glob('*.tcl')} != {p.name for p in sources}:
            return False
        if any((snapshot / p.name).read_bytes() != p.read_bytes() for p in sources):
            return False
        if (path / 'parameters_used.tcl').read_bytes() != (MODEL_DIR / 'TCL/0.parameters.tcl').read_bytes():
            return False
        motion = io.StringIO()
        np.savetxt(motion, case.acceleration, fmt='%.12e')
        return (path / 'accel_g.txt').read_text(encoding='utf-8') == motion.getvalue()
    except (OSError, KeyError, ValueError):
        return False


def import_verified(source, target) -> None:
    """Copy solver data without old plots. Preserve the actual original command."""
    target.directory.mkdir(parents=True)
    for path in source.directory.iterdir():
        if path.is_file() and path.suffix.lower() not in {'.png', '.svg', '.pdf'}:
            if path.name != 'bflp_combined_hysteresis.csv':
                shutil.copy2(path, target.directory / path.name)
        elif path.is_dir() and (path.name == 'source_snapshot' or path.name.startswith('failed_attempt_')):
            shutil.copytree(path, target.directory / path.name)
    process_path = target.directory / 'process.json'
    process = json.loads(process_path.read_text(encoding='utf-8'))
    provenance = {'source_directory': str(source.directory),
                  'original_process': process, 'verified_at': datetime.now().astimezone().isoformat(),
                  'checks': ['solver normal exit', 'full response end time', 'exact Tcl sources',
                             'exact saved acceleration', 'exact analysis command', 'actual PGA']}
    (target.directory / 'reuse_origin.json').write_text(json.dumps(provenance, indent=2), encoding='utf-8')
    process['command'] = target.command
    process['relocated_from'] = str(source.directory)
    process_path.write_text(json.dumps(process, indent=2), encoding='utf-8')
    if not can_reuse(target):
        raise ValueError(f'Imported case failed verification: {target.directory}')


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gal', type=float, default=510)
    parser.add_argument('--jobs', type=int, default=3)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--reuse-root', type=Path,
                        help='Previous intensity folder; verified complete cases only')
    parser.add_argument('--report-only', action='store_true', help='Never start a solver; include saved stopped histories')
    options = parser.parse_args(argv)
    if not np.isfinite(options.gal) or options.gal <= 0:
        parser.error('--gal must be positive')
    waves = sorted(path for path in (ROOT / 'waves').iterdir()
                   if path.is_file() and path.suffix.lower() == '.at2')
    if len(waves) != 5:
        parser.error(f'Expected five natural AT2 records directly in waves/, found {len(waves)}')
    output = (options.output or MODEL_DIR / 'output' / f'natural_5wave_{options.gal:g}gal').resolve()
    data, logs = output / '03_data', output / '06_logs'
    logs.mkdir(parents=True, exist_ok=True)
    arguments = ['--gal', str(options.gal), '--waves', *map(str, waves),
                 '--braces', *BRACE_TYPES, '--analysis-dt', '0.002', '--free-time', '30',
                 '--jobs', str(options.jobs), '--output', str(data), '--no-plots']
    plan = parse_arguments(DEFAULTS, arguments)
    # The existing state manager writes only into the log folder; case paths use data/.
    plan.output = logs
    reuse_root = options.reuse_root or MODEL_DIR / 'output/selected_7wave_105' / f'{options.gal:g}gal'
    reuse_plan = parse_arguments(DEFAULTS, [*arguments, '--output', str(reuse_root)])
    with run_logging(logs):
        state = RunState(plan)
        pending = []
        for brace in BRACE_TYPES:
            for wave in waves:
                case = make_case(plan.groups[0], brace, wave)
                if not case.directory.exists():
                    source = make_case(reuse_plan.groups[0], brace, wave)
                    if can_reuse(source):
                        print(f'Import verified: {brace} / {wave.stem}', flush=True)
                        import_verified(source, case)
                if can_reuse(case):
                    from results import summarize
                    summarize(case.directory)
                    state.update(case, 'completed', reused=True)
                elif options.report_only:
                    if not matching_stopped(case):
                        raise ValueError(f'Missing or mismatched saved result: {case.directory}')
                    state.update(case, 'failed', read_status(case.directory).get('message', 'Analysis stopped'))
                else:
                    write_case_inputs(case)
                    pending.append(case)
        state.set_phase('solving' if pending else 'reporting')

        def on_change(case, status, message):
            if status == 'solved':
                save_case_metadata(case)
            state.update(case, status, message)

        for case, result in run_solvers(pending, options.jobs, on_change).items():
            try:
                finish_case(case, result)
                state.update(case, 'completed')
            except (OSError, ValueError, RuntimeError) as exc:
                state.update(case, 'failed', str(exc))
        state.set_phase('reporting')
        from compact_report import write_compact_report
        write_compact_report(output, waves, state.outcomes, options.gal)
        # Capture exact input identity for this 25-case subset.
        manifest = {'pga_gal': options.gal, 'analysis_dt_s': 0.002, 'free_time_s': 30,
                    'drift_stop_limit': 0.10,
                    'braces': BRACE_TYPES,
                    'waves': {w.name: hashlib.sha256(w.read_bytes()).hexdigest() for w in waves}}
        (logs / 'batch_inputs.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        failed = sum(row['status'] == 'failed' for row in state.outcomes)
        state.set_phase('completed_with_stopped_cases' if failed else 'completed')
        print(f'Report ready: {25-failed}/25 complete; {failed} stopped. {output}', flush=True)
    return int(bool(failed))


if __name__ == '__main__':
    raise SystemExit(main())
