"""仅重算指定的 BFLP 停止工况，使用原始输入快照并刷新报告。

修改顶部参数后运行，或用 --waves、--analysis-dt、--jobs、--output 覆盖。
只改变基础积分步长；校验新结果后归档旧工况，保留崩溃现场和各次尝试。
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MODEL_PY = ROOT / '2.multy-layer model/PY'
OUTPUT = HERE / 'output/UnscaledAccRecord13458'
WAVES = (
    'RSN6798_NIIGATA_TKY007NS',
)
ANALYSIS_DT = .0005
JOBS = 1
EXECUTABLE_SHA256 = '5d8b14469fd70cb3f5b92cccfc1303b67df3e7eaff387038d4de5ebf83b038d8'
sys.path.insert(0, str(MODEL_PY))

import numpy as np
from toolkit import configure_console
from toolkit.results import history, summarize, table, save_csv
from toolkit.runner.solver import archive_failed_attempt


def dump_json(path: Path, value) -> None:
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    temporary.replace(path)


def append_failure(directory: Path, message: str) -> None:
    with (directory / 'status.csv').open('a', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['status', 'failed'])
        writer.writerow(['message', message])


def preflight(output: Path, waves=WAVES) -> str:
    exe = ROOT / 'OpenSeesChuckv2.exe'
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    if digest != EXECUTABLE_SHA256:
        raise ValueError('The customized executable differs from the one used for the saved analyses')
    if not waves or len(set(waves)) != len(waves):
        raise ValueError('地震波列表不能为空或重复')
    for wave in waves:
        if Path(wave).name != wave or wave in ('.', '..'):
            raise ValueError(f'无效的工况名：{wave}')
        old = output / 'data/cases/PEER/bflp' / wave
        if not old.is_dir():
            raise FileNotFoundError(old)
        command = json.loads((old / 'process.json').read_text(encoding='utf-8'))['command']
        if Path(command[0]).resolve() != exe.resolve() or command[2] != 'bflp':
            raise ValueError(f'Unexpected executable/brace: {wave}')
        for name in ('accel_g.txt', 'input.json', 'parameters_used.tcl', 'source_snapshot/5.analysis.tcl'):
            if not (old / name).is_file():
                raise FileNotFoundError(old / name)
        if 'BFLPSeries' in (old / 'source_snapshot/3.bflp.tcl').read_text(encoding='utf-8-sig'):
            raise ValueError('This rerun requires the original material snapshot, without a DLL extension')
    return digest


def prepare(output: Path, run: Path, wave: str, dt: float) -> tuple[Path, list[str]]:
    old = output / 'data/cases/PEER/bflp' / wave
    stage = run / 'staging/PEER/bflp' / wave
    stage.mkdir(parents=True)
    for name in ('accel_g.txt', 'input.json', 'parameters_used.tcl', 'parameter_overrides.tcl'):
        if (old / name).is_file():
            shutil.copy2(old / name, stage / name)
    shutil.copytree(old / 'source_snapshot', stage / 'source_snapshot')
    inputs = json.loads((stage / 'input.json').read_text(encoding='utf-8'))
    inputs['analysis_dt_s'] = dt
    inputs['rerun_base_step_s'] = dt
    dump_json(stage / 'input.json', inputs)
    command = json.loads((old / 'process.json').read_text(encoding='utf-8'))['command']
    command[0] = str(ROOT / 'OpenSeesChuckv2.exe')
    command[1] = str(stage / 'source_snapshot/5.analysis.tcl')
    command[3] = str(stage / 'accel_g.txt')
    command[6] = str(dt)
    command[8] = str(stage)
    if len(command) > 11 and command[11]:
        if not (stage / 'parameter_overrides.tcl').is_file():
            raise FileNotFoundError('Saved parameter override is missing')
        command[11] = str(stage / 'parameter_overrides.tcl')
    return stage, command


def solve(stage: Path, command: list[str]) -> dict:
    started = time.monotonic()
    attempts = []
    for attempt in range(3):
        attempt_started = time.monotonic()
        with (stage / 'opensees.log').open('w', encoding='utf-8') as log:
            result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        code = result.returncode
        attempts.append(dict(attempt=attempt+1, return_code=code,
                             return_code_hex=f'0x{code & 0xffffffff:08x}',
                             elapsed_seconds=time.monotonic()-attempt_started))
        if code & 0xffffffff != 0xc0000005 or attempt == 2:
            break
        archive_failed_attempt(stage)
    process = dict(attempts[-1], command=command, attempts=attempts,
                   elapsed_seconds=time.monotonic()-started)
    dump_json(stage / 'process.json', process)
    return process


def validate_and_promote(output: Path, run: Path, wave: str, stage: Path,
                         process: dict, executable_hash: str) -> dict:

    status = {row['key']: row['value'] for row in table(stage, 'status.csv')}
    inputs = json.loads((stage / 'input.json').read_text(encoding='utf-8'))
    for field, status_name in dict(analysis_dt_s='analysis_dt_s', scale='ground_motion_scale',
            gravity_acceleration_mm_s2='gravity_acceleration_mm_s2', source_pga_g='source_pga_g',
            source_pga_gal='source_pga_gal', pga_g='pga_g', pga_gal='pga_gal').items():
        if status_name in status:
            inputs[field] = float(status[status_name])
    dump_json(stage / 'input.json', inputs)
    # Validate finished recorder files before replacing any saved record.
    floor = history(stage, 'floor_disp.out')
    force = history(stage, 'brace_force.out')
    ratchet = history(stage, 'bflp_ratchet_stress_strain.out')
    if not (len(floor) == len(force) == len(ratchet)) or not (
            np.allclose(floor[:, 0], force[:, 0], atol=1e-8, rtol=0) and
            np.allclose(floor[:, 0], ratchet[:, 0], atol=1e-8, rtol=0)):
        raise ValueError(f'Recorder time axes do not align: {wave}')
    capacities = np.array([float(r['yield_force_N']) for r in table(stage, 'brace_info.csv')])
    anomaly = (np.any(np.abs(force[:, 1:]) > 100*capacities) or
               np.any(np.abs(ratchet[:, 1::2]) > 4380) or
               np.any(np.abs(ratchet[:, 2::2]) > .5))
    if anomaly:
        append_failure(stage, 'Numerical anomaly in brace force or ratchet history; marked incomplete')
    elif process['return_code'] != 0 and status.get('status') != 'failed':
        append_failure(stage, f"OpenSees exited with {process['return_code_hex']}")
    status = {row['key']: row['value'] for row in table(stage, 'status.csv')}
    if status.get('status') == 'completed' and process['return_code'] == 0:
        summarize(stage)
    elif status.get('status') != 'failed':
        raise ValueError(f'Unrecognized final solver status: {wave}')
    destination = output / 'data/cases/PEER/bflp' / wave
    archive = output / 'data/history' / run.name / 'PEER/bflp' / wave
    if destination.parent != output / 'data/cases/PEER/bflp' or Path(wave).name != wave or wave in ('.', '..'):
        raise ValueError('Unexpected replacement target')
    archive.parent.mkdir(parents=True, exist_ok=True)
    destination.rename(archive)
    try:
        stage.rename(destination)
    except BaseException:
        archive.rename(destination)
        raise
    process['original_command'] = list(process['command'])
    process['command'] = [arg.replace(str(stage), str(destination)) for arg in process['command']]
    process['relocated_from'] = str(stage)
    dump_json(destination / 'process.json', process)
    dump_json(destination / 'rerun_origin.json', dict(previous_case_directory=str(archive),
              analysis_dt_s=inputs['analysis_dt_s'], executable_sha256=executable_hash,
              changed_setting='base integration step only'))
    return dict(wave=wave, promoted=True, status=status['status'], message=status.get('message', ''),
                response_end_s=float(floor[-1, 0]), target_time_s=float(status['target_time_s']),
                peak_force_kN=float(np.abs(force[:, 1:]).max()/1000),
                case_directory=str(destination), archive_directory=str(archive))


def refresh_report(output: Path, results: list[dict], dt: float) -> None:
    from toolkit.reporting.dashboard import write_dashboard
    from toolkit.reporting.render import read_response, plot_wave_comparisons, numeric_row, plot_profiles
    from toolkit.reporting.statistics import write_statistics
    from toolkit.ploter.plot_brace_hysteresis import plot_brace_hysteresis

    logs = output / 'data/logs'
    request = json.loads((logs / 'report_request.json').read_text(encoding='utf-8'))
    payload = json.loads((logs / 'report_data.json').read_text(encoding='utf-8'))
    promoted = {r['wave']: r for r in results if r.get('promoted')}
    for outcome in request['outcomes']:
        if outcome['brace'] == 'bflp' and outcome['wave'] in promoted:
            result = promoted[outcome['wave']]
            outcome.update(status=result['status'], message=result['message'], reportable=True, reused=False)
    profiles = [r for r in table(output / 'data/tables', 'story_profiles.csv')
                if not (r['brace'] == 'bflp' and r['wave'] in promoted)]
    for profile in profiles:
        profile['story'] = int(profile['story'])
        for field in ('pga_gal', 'peak_drift_percent', 'residual_drift_percent'):
            profile[field] = float(profile[field]) if profile[field] not in ('', None) else None
    rows_by_case = {(r['brace'], r['wave']): r for r in payload['rows']}
    for wave in promoted:
        outcomes = [r for r in request['outcomes'] if r['wave'] == wave]
        responses = []
        for outcome in outcomes:
            response = read_response(outcome)
            responses.append(response)
            if outcome['brace'] != 'bflp':
                continue
            rows_by_case['bflp', wave] = numeric_row(response, output)
            for i in range(len(response['heights'])):
                profiles.append(dict(pga_gal=None, brace='bflp', wave=wave,
                    status='completed' if response['complete'] else 'stopped', story=i+1,
                    peak_drift_percent=float(np.abs(response['drift'][:, i]).max()),
                    residual_drift_percent=float(response['residual'][i]) if response['complete'] else None))
            plot_brace_hysteresis(response['path'], output=output/'02_支撑滞回/BFLP/PEER', overview_only=True)
        # 重算允许积分步长不同，其他物理与输入条件仍须一致。
        for response in responses:
            if response['condition']:
                response['condition'].pop('analysis_dt_s', None)
        figure_dir = output / '01_结构响应/PEER'
        comparison_dir = output / '02_支撑滞回/对比/PEER'
        plot_wave_comparisons(responses, Path(wave+'.AT2'), float(responses[0]['inputs']['pga_gal']),
                              comparison_dir, figure_dir)
        incomplete = any(not r['complete'] for r in responses)
        for asset in payload['assets']:
            if asset.get('wave') != wave:
                continue
            if asset.get('brace') == 'bflp':
                asset['stopped'] = promoted[wave]['status'] != 'completed'
            elif asset['kind'] in {'结构响应', '支撑对比'}:
                asset['stopped'] = incomplete
    rows = [rows_by_case[r['brace'], r['wave']] for r in payload['rows']]
    averages, _ = plot_profiles(output, payload['context'], profiles, rows)
    for name, data in [('case_summary.csv', rows), ('story_profiles.csv', profiles),
                       ('mean_profiles.csv', averages),
                       ('stopped_cases.csv', [r for r in rows if r['status'] != 'completed'])]:
        save_csv(output/'data/tables'/name, data)
    additions, assets = write_statistics(output, payload['context'], profiles, rows)
    payload.update(additions, rows=rows, averages=averages)
    payload['assets'] = [a for a in payload['assets'] if a['kind'] != '统计对比'] + assets
    notice = dict(analysis_dt_s=dt, waves=[r['wave'] for r in results], results=results,
                  finished_at=datetime.now().astimezone().isoformat())
    payload['context']['bflp_rerun'] = notice
    request['context'] = payload['context']
    dump_json(logs/'report_data.json', payload)
    dump_json(logs/'report_request.json', request)
    write_dashboard(output, payload)
    html = output/'查看结果.html'
    content = html.read_text(encoding='utf-8')
    text = f'本次仅重算 BFLP 的 {len(results)} 条记录，基础积分步长 {dt:g} s。完成状态见结果表。'
    failures = [r['wave'].split('_')[0] for r in results if not r.get('promoted')]
    if failures:
        text += ' 未替换的记录：'+', '.join(failures)+'；详情见 data/logs/bflp_rerun_state.json。'
    content = content.replace('<nav>', f'<div class="notice">{text}</div><nav>', 1)
    temporary = html.with_suffix('.tmp.html')
    temporary.write_text(content, encoding='utf-8')
    temporary.replace(html)
    state_path = logs/'run_state.json'
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding='utf-8'))
        for row in state['cases']:
            if row['brace'] == 'bflp' and row['wave'] in promoted:
                result = promoted[row['wave']]
                row.update(status=result['status'], message=result['message'], reused=False)
        state['completed'] = sum(r['status'] in {'completed', 'built'} for r in state['cases'])
        state['failed'] = sum(r['status'] == 'failed' for r in state['cases'])
        state['phase'] = 'completed_with_stopped_cases' if state['failed'] else 'completed'
        state['updated_at'] = datetime.now().astimezone().isoformat()
        dump_json(state_path, state)
        save_csv(logs/'run_status.csv', state['cases'])


def main(argv=None) -> int:
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--waves', nargs='+', default=WAVES, help='工况名，不带 .AT2 后缀')
    parser.add_argument('--analysis-dt', type=float, default=ANALYSIS_DT)
    parser.add_argument('--jobs', type=int, default=JOBS)
    parser.add_argument('--check-only', action='store_true')
    parser.add_argument('--report-only', action='store_true')
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    if not 0 < args.analysis_dt < .002 or args.jobs < 1:
        parser.error('Use a positive base step smaller than 0.002 s and positive jobs')
    output = args.output.resolve()
    digest = preflight(output, args.waves)
    if args.check_only:
        print(json.dumps(dict(executable_sha256=digest, analysis_dt_s=args.analysis_dt,
                              waves=args.waves, jobs=min(args.jobs, len(args.waves))), indent=2))
        return 0
    state_path = output/'data/logs/bflp_rerun_state.json'
    if args.report_only:
        saved_state = state_path if state_path.exists() else output/'data/logs/bflp_six_rerun_state.json'
        state = json.loads(saved_state.read_text(encoding='utf-8'))
        refresh_report(output, state['results'], state['analysis_dt_s'])
        incomplete = any(not r['promoted'] or r['status'] != 'completed' for r in state['results'])
        state.update(phase='completed_with_stopped_cases' if incomplete else 'completed',
                     report=str(output/'查看结果.html'))
        dump_json(state_path, state)
        return int(incomplete)
    lock = output/'data/logs/bflp_rerun.lock'
    if (output/'data/logs/bflp_six_rerun.lock').exists():
        raise FileExistsError('已有旧版 BFLP 重算任务持锁')
    with lock.open('x', encoding='utf-8') as f:
        f.write(str(os.getpid()))
    stamp = datetime.now().strftime('bflp_rerun_%Y%m%d_%H%M%S_%f')
    run = output/'data/reruns'/stamp
    run.mkdir(parents=True)
    state = dict(phase='preparing', pid=os.getpid(), analysis_dt_s=args.analysis_dt,
                 executable_sha256=digest, run_directory=str(run), waves=list(args.waves), results=[])
    dump_json(state_path, state)
    try:
        cases = {wave: prepare(output, run, wave, args.analysis_dt) for wave in args.waves}
        state['phase'] = 'solving'
        dump_json(state_path, state)
        with ThreadPoolExecutor(max_workers=min(args.jobs, len(args.waves))) as pool:
            tasks = {pool.submit(solve, *case): wave for wave, case in cases.items()}
            for task in as_completed(tasks):
                wave = tasks[task]
                try:
                    process = task.result()
                    result = validate_and_promote(output, run, wave, cases[wave][0], process, digest)
                except Exception as exc:
                    traceback.print_exc()
                    result = dict(wave=wave, promoted=False, status='failed', message=str(exc))
                state['results'].append(result)
                dump_json(state_path, state)
                print(json.dumps(result, ensure_ascii=False), flush=True)
        state['phase'] = 'reporting'
        dump_json(state_path, state)
        refresh_report(output, state['results'], args.analysis_dt)
        incomplete = any(not r['promoted'] or r['status'] != 'completed' for r in state['results'])
        state.update(phase='completed_with_stopped_cases' if incomplete else 'completed',
                     report=str(output/'查看结果.html'),
                     finished_at=datetime.now().astimezone().isoformat())
        dump_json(state_path, state)
        print('Completed rerun and HTML refresh', flush=True)
        return int(incomplete)
    except BaseException as exc:
        state.update(phase='failed', error=str(exc))
        dump_json(state_path, state)
        raise
    finally:
        lock.unlink(missing_ok=True)


if __name__ == '__main__':
    raise SystemExit(main())
