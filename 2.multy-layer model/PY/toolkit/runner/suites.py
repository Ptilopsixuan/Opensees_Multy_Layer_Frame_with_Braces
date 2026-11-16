"""The two daily workflows share preparation, reuse, solving and visual reporting."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback
import webbrowser

import numpy as np

from .cache import import_verified, matching_stopped
from .case import can_reuse, finish_case, make_case, save_case_metadata, write_case_inputs
from .config import BRACE_TYPES, MODEL_DIR, ROOT, RunDefaults, parse_arguments
from .solver import run_solvers
from .state import RunState, run_logging
from toolkit.peer import load_suite


@dataclass(frozen=True)
class SuiteSettings:
    mode: str
    levels: tuple[float, ...] = (110, 300, 510)
    gal: float = 510
    jobs: int = 3
    wave_dir: Path = ROOT / 'waves'
    recursive: bool = False
    open_report: bool = False
    peer_csv: Path | None = None


def discover_waves(directory: Path, recursive=False) -> list[Path]:
    if not directory.is_dir():
        raise ValueError(f'找不到地震波文件夹：{directory}')
    return sorted(p.resolve() for p in (directory.rglob('*') if recursive else directory.iterdir())
                  if p.is_file() and p.suffix.lower() == '.at2')


def build_plan(settings: SuiteSettings, argv=None):
    parser = argparse.ArgumentParser(description='地震动批量分析：PEER 逐条系数或统一 PGA')
    if settings.mode == 'kobe':
        parser.add_argument('--gal', type=float, nargs='+', default=settings.levels)
        default_waves = [ROOT / 'waves/RSN1118_KOBE_TDO000.AT2']
    else:
        parser.add_argument('--gal', type=float, default=settings.gal)
        default_waves = None
    parser.add_argument('--wave-dir', type=Path, default=settings.wave_dir)
    parser.add_argument('--peer-csv', type=Path, default=settings.peer_csv,
                        help='按 PEER CSV 的 H1 文件名和最终 Scale Factor 计算')
    parser.add_argument('--waves', nargs='+', type=Path, default=default_waves)
    parser.add_argument('--recursive', action='store_true', default=settings.recursive,
                        help='包含波形子目录')
    parser.add_argument('--braces', nargs='+', choices=BRACE_TYPES, default=BRACE_TYPES)
    parser.add_argument('--jobs', type=int, default=settings.jobs)
    parser.add_argument('--analysis-dt', type=float, default=0.002)
    parser.add_argument('--free-time', type=float, default=30)
    parser.add_argument('--duration', type=float, help='仅用于短记录调试；正式运行不设置')
    parser.add_argument('--wave-dt', type=float)
    parser.add_argument('--parameters', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--opensees', type=Path, default=ROOT / 'OpenSeesChuckv2.exe')
    parser.add_argument('--report-only', '--plots-only', action='store_true', help='只整理已有结果，不启动求解器')
    parser.add_argument('--rerun', action='store_true', help='重新计算所有选中工况')
    parser.add_argument('--retry-stopped', action='store_true', help='重新尝试输入一致的停止工况')
    opening = parser.add_mutually_exclusive_group()
    opening.add_argument('--open', dest='open', action='store_true', help='在浏览器打开图形报告')
    opening.add_argument('--no-open', dest='open', action='store_false', help='不自动打开图形报告')
    parser.set_defaults(open=settings.open_report)
    options = parser.parse_args(argv)
    supplied = sys.argv[1:] if argv is None else argv
    explicit_gal = any(a == '--gal' or a.startswith('--gal=') for a in supplied)
    explicit_peer = any(a == '--peer-csv' or a.startswith('--peer-csv=') for a in supplied)
    if explicit_gal and not explicit_peer:
        options.peer_csv = None
    peer = options.peer_csv is not None
    if peer and (settings.mode == 'kobe' or options.waves or explicit_gal):
        parser.error('PEER 系数不能与 Kobe、--waves 或 --gal 混用')
    if options.report_only and (options.rerun or options.retry_stopped):
        parser.error('--report-only 不能与重新计算选项一起使用')
    try:
        if peer:
            options.peer_report, options.peer_records = load_suite(options.peer_csv, options.wave_dir)
            waves = [Path(r['actual_path']) for r in options.peer_records]
        else:
            waves = [w.resolve() for w in options.waves] if options.waves else discover_waves(options.wave_dir, options.recursive)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if not waves:
        parser.error('没有找到 AT2 地震波')
    levels = list(options.gal) if settings.mode == 'kobe' else [options.gal]
    if any(not np.isfinite(g) or g <= 0 for g in levels):
        parser.error('PGA 必须为正数，单位 gal')
    name = (f'03_PEER/{options.peer_csv.stem}' if peer else
            '01_Kobe三水准' if settings.mode == 'kobe' else f'02_Waves统一调幅/{levels[0]:g}gal')
    output = (options.output or MODEL_DIR / 'output' / name).resolve()
    data = output / 'data/cases'
    arguments = [*(['--scale', '1'] if peer else ['--gal', *map(str, levels)]), '--waves', *map(str, waves), '--braces', *options.braces,
                 '--jobs', str(options.jobs), '--analysis-dt', str(options.analysis_dt),
                 '--free-time', str(options.free_time), '--output', str(data), '--opensees', str(options.opensees), '--no-plots']
    for name in ('duration', 'wave_dt', 'parameters'):
        value = getattr(options, name)
        if value is not None:
            arguments += ['--' + name.replace('_', '-'), str(value)]
    plan = parse_arguments(RunDefaults(), arguments)
    for group in plan.groups:
        group.output = data / ('PEER' if peer else f'{group.gal:g}gal')
        if peer:
            group.peer_records = {r['actual_path']: r for r in options.peer_records}
    plan.output = output / 'data/logs'
    return options, plan, output


def legacy_roots(level):
    for base in (MODEL_DIR / 'output', MODEL_DIR / 'output/_历史结果'):
        yield base / 'selected_7wave_105' / f'{level:g}gal'
        yield base / f'natural_5wave_{level:g}gal/03_data'
        yield base / f'{level:g}gal'


def import_history(case):
    if case.args.gal is None:
        return False
    for root in legacy_roots(case.args.gal):
        if not (root / case.brace / case.wave.stem).is_dir():
            continue
        args = argparse.Namespace(**{**vars(case.args), 'output': root})
        source = make_case(args, case.brace, case.wave)
        archive = MODEL_DIR / 'output/_历史结果'
        if source.directory.is_relative_to(archive):
            # Historical process records retain the exact paths used at run time.
            original = MODEL_DIR / 'output' / source.directory.relative_to(archive)
            source.command = [str(original / 'accel_g.txt') if value == str(source.directory / 'accel_g.txt')
                              else str(original) if value == str(source.directory) else value
                              for value in source.command]
        complete = can_reuse(source)
        if complete or matching_stopped(source):
            import_verified(source, case, stopped=not complete)
            return True
    return False


def archive_case(case, output):
    source = case.directory.resolve()
    if not source.exists():
        return
    level = 'PEER' if case.args.gal is None else f'{case.args.gal:g}gal'
    target = output / 'data/history' / datetime.now().strftime('%Y%m%d_%H%M%S_%f') / level / case.brace / case.wave.stem
    if not source.is_relative_to(output / 'data/cases') or not target.resolve().is_relative_to(output / 'data/history'):
        raise ValueError('历史记录路径超出本批结果目录')
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(target))


def render_report(output, context, outcomes):
    logs = output / 'data/logs'
    request = logs / 'report_request.json'
    request.write_text(json.dumps({'output': str(output), 'context': context, 'outcomes': outcomes}, ensure_ascii=False, indent=2), encoding='utf-8')
    command = [sys.executable, '-u', '-m', 'toolkit.reporting.render', str(request)]
    environment = dict(os.environ, PYTHONIOENCODING='utf-8', MPLBACKEND='Agg')
    with subprocess.Popen(command, cwd=MODEL_DIR / 'PY', env=environment,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding='utf-8', errors='replace') as process:
        try:
            for line in process.stdout:
                print(line, end='', flush=True)
            code = process.wait()
        except BaseException:
            process.terminate()
            process.wait()
            raise
    if code:
        raise RuntimeError('图形报告生成失败，查看 data/logs/run.log；可用 --report-only 恢复')


def main(settings: SuiteSettings, argv=None):
    options, plan, output = build_plan(settings, argv)
    output.mkdir(parents=True, exist_ok=True)
    context = {'mode': settings.mode, 'title': 'Kobe 三水准案例' if settings.mode == 'kobe' else '地震波统一调幅批量分析',
               'levels': [g.gal for g in plan.groups], 'braces': plan.args.braces,
               'waves': [str(w) for w in plan.waves], 'analysis_dt_s': options.analysis_dt,
               'free_time_s': options.free_time, 'duration_s': options.duration,
               'source_sha256': {str(w): hashlib.sha256(w.read_bytes()).hexdigest() for w in plan.waves}}
    if options.peer_csv:
        context.update(mode='peer', title=f'PEER 逐条系数分析 · {options.peer_csv.stem}',
                       scale_source=str(options.peer_csv.resolve()),
                       scale_source_sha256=hashlib.sha256(options.peer_csv.read_bytes()).hexdigest(),
                       records=options.peer_records, spectrum_damping=float(options.peer_report.criteria['dampingratio']))
    from toolkit.reporting.dashboard import write_progress
    with run_logging(plan.output):
        (plan.output / 'batch_inputs.json').write_text(json.dumps(context, ensure_ascii=False, indent=2), encoding='utf-8')
        state = RunState(plan)
        for row in state.outcomes:
            row['reportable'] = False
        try:
            write_progress(output, context, state)
            pending = []
            for group in plan.groups:
                for brace in plan.args.braces:
                    for wave in plan.waves:
                        case = make_case(group, brace, wave)
                        try:
                            if not case.directory.exists() and not options.rerun:
                                import_history(case)
                            if not options.rerun and can_reuse(case):
                                state.rows[str(case.directory)]['reportable'] = True
                                state.update(case, 'completed', reused=True)
                            elif not options.rerun and not options.retry_stopped and matching_stopped(case):
                                status = save_case_metadata(case)
                                state.rows[str(case.directory)]['reportable'] = True
                                state.update(case, 'failed', status.get('message', 'Analysis stopped'), reused=True)
                            elif options.report_only:
                                state.update(case, 'failed', '没有可核对的已有结果；本次只整理报告，没有启动求解器')
                            else:
                                archive_case(case, output)
                                write_case_inputs(case)
                                state.rows[str(case.directory)]['reportable'] = True
                                pending.append(case)
                        except (OSError, ValueError, KeyError) as exc:
                            state.update(case, 'failed', str(exc))
            print(f'计划 {len(state.rows)} 工况；复用 {sum(r["reused"] for r in state.outcomes)}；需计算 {len(pending)}。', flush=True)
            write_progress(output, context, state)

            def on_change(case, status, message):
                if status == 'solved':
                    save_case_metadata(case)
                state.update(case, status, message)
                write_progress(output, context, state)

            if pending:
                state.set_phase('solving')
                pending.sort(key=lambda c: c.brace != 'bflp')
                for case, result in run_solvers(pending, options.jobs, on_change).items():
                    try:
                        finish_case(case, result)
                        state.update(case, 'completed')
                    except (OSError, RuntimeError, ValueError) as exc:
                        state.update(case, 'failed', str(exc))
            state.set_phase('reporting')
            write_progress(output, context, state)
            render_report(output, context, state.outcomes)
            (plan.output / 'batch_inputs.json').write_text(json.dumps(context, ensure_ascii=False, indent=2), encoding='utf-8')
            stopped = sum(r['status'] == 'failed' for r in state.outcomes)
            state.set_phase('completed_with_stopped_cases' if stopped else 'completed')
            print(f'图形报告：{output / "查看结果.html"}', flush=True)
            if options.open:
                webbrowser.open((output / '查看结果.html').as_uri())
            return int(bool(stopped))
        except KeyboardInterrupt:
            for row in state.outcomes:
                if row['status'] in {'running', 'queued', 'retrying'}:
                    row.update(status='interrupted', message='用户停止计算')
            state.set_phase('interrupted', '用户停止计算；已有结果保留')
            write_progress(output, context, state)
            return 130
        except Exception as exc:
            traceback.print_exc()
            state.set_phase('failed', str(exc))
            write_progress(output, context, state)
            return 1
