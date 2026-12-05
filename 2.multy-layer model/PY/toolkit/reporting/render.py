"""日常图形报告：响应读取、绘图、统计组织和独立进程入口。"""
from __future__ import annotations

import argparse
from collections import defaultdict
import faulthandler
import json
from pathlib import Path
import textwrap

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from .statistics import write_statistics
from toolkit.ploter.plot_brace_hysteresis import _story_grid, plot_brace_hysteresis
from toolkit.ploter.plot_frame_geometry import plot_case_geometry
from toolkit.ploter.plot_results_comparison import COLORS, comparison_condition, load_case
from toolkit.ploter.wave_time_history import plot_wave_time_history
from toolkit.results import brace_direction_cosines, drift_history, history, save_csv, table

def read_response(outcome):
    if outcome.get('reportable') is False:
        raise ValueError(outcome['message'] or '已有结果与本次输入不一致，未用于报告')
    path = Path(outcome['case_directory'])
    status = {row['key']: row['value'] for row in table(path, 'status.csv')}
    inputs = json.loads((path / 'input.json').read_text(encoding='utf-8'))
    # 旧的停止工况可能只有分析前的 input.json；实际输入以求解器记录为准。
    runtime_fields = {name: name for name in ('analysis_dt_s', 'gravity_acceleration_mm_s2',
                                             'source_pga_g', 'source_pga_gal', 'pga_g', 'pga_gal')}
    runtime_fields['scale'] = 'ground_motion_scale'
    for name, status_name in runtime_fields.items():
        if inputs.get(name) is None and status_name in status:
            inputs[name] = float(status[status_name])
    complete = outcome['status'] == 'completed'
    if complete:
        case = load_case(path, outcome['brace'])
        time, drift, heights, roof = case.time, case.drift, case.heights, case.roof
        residual = np.abs(case.residual)*100
        condition = comparison_condition(case)
    else:
        time, drift, heights = drift_history(path)
        displacement = history(path, 'floor_disp.out')
        roof = displacement[:, -1] - displacement[0, -1]
        residual, condition = None, None
    force = history(path, 'brace_force.out')
    info = table(path, 'brace_info.csv')
    if force.shape != (len(time), len(info)+1) or not np.allclose(force[:, 0], time, atol=1e-8, rtol=0):
        raise ValueError(f'Brace force and displacement histories do not align: {path}')
    cosines = brace_direction_cosines(path, info)
    lateral = np.column_stack([
        sum((force[:, i+1]*cosines[i] for i, row in enumerate(info) if int(row['story']) == s),
            start=np.zeros(len(time))) for s in range(1, len(heights)+1)]) / 1000
    return dict(outcome=outcome, path=path, status=status, inputs=inputs, complete=complete,
                time=time, drift=drift*100, heights=heights, roof=roof, residual=residual,
                lateral=lateral, condition=condition)


def plot_wave_comparisons(responses, wave, pga, comparison_dir, response_dir):
    comparison_dir.mkdir(parents=True, exist_ok=True)
    response_dir.mkdir(parents=True, exist_ok=True)
    conditions = [r['condition'] for r in responses if r['complete']]
    if any(c != conditions[0] for c in conditions[1:]):
        raise ValueError(f'Cannot compare mismatched cases: {wave.stem}')
    fig = plt.figure(figsize=(15, 9), layout='constrained')
    grid = fig.add_gridspec(2, 2)
    peak_ax, res_ax, roof_ax = fig.add_subplot(grid[0, 0]), fig.add_subplot(grid[0, 1]), fig.add_subplot(grid[1, :])
    for r in responses:
        brace = r['outcome']['brace']
        label = brace.upper() + ('' if r['complete'] else ' (INCOMPLETE)')
        style = dict(color=COLORS[brace], label=label, linestyle='-' if r['complete'] else '--')
        stories = np.arange(1, len(r['heights'])+1)
        peak_ax.plot(np.max(np.abs(r['drift']), axis=0), stories, 'o', **style, markersize=4)
        if r['complete']:
            res_ax.plot(r['residual'], stories, 'o', **style, markersize=4)
        roof_ax.plot(r['time'], r['roof'], **style, linewidth=0.7)
    for ax, label in [(peak_ax, 'Peak interstory drift (%)'), (res_ax, 'Residual interstory drift (%)')]:
        ax.set(xlabel=label, ylabel='Story', yticks=stories, xlim=(0, None))
        ax.grid(alpha=0.2)
        ax.legend(fontsize=8)
    record_end = float(responses[0]['status']['record_end_s'])
    roof_ax.axvline(record_end, color='#555555', linestyle=':', label='Ground motion ends')
    roof_ax.set(xlabel='Time (s)', ylabel='Roof displacement (mm)', xlim=(0, None))
    roof_ax.grid(alpha=0.2)
    roof_ax.legend(fontsize=8, ncols=3)
    note = '\nDashed: response before stop; residual drift excludes stopped cases' if any(not r['complete'] for r in responses) else ''
    fig.suptitle(f'{wave.stem} | {pga:g} gal | {float(responses[0]["status"]["modal_damping_ratio"])*100:g}% damping{note}', fontsize=12)
    fig.savefig(response_dir / f'{wave.stem}_response.png', dpi=170)
    plt.close(fig)

    fig, axes = _story_grid(list(range(1, len(stories)+1)))
    for r in responses:
        brace = r['outcome']['brace']
        label = brace.upper() + ('' if r['complete'] else ' (INCOMPLETE)')
        for s, ax in axes.items():
            ax.plot(r['drift'][:, s-1], r['lateral'][:, s-1], color=COLORS[brace],
                    linestyle='-' if r['complete'] else '--', linewidth=0.65, alpha=0.85, label=label)
            ax.set(title=f'Story {s}', xlabel='Story drift ratio (%)', ylabel='Horizontal resistance (kN)')
            ax.grid(alpha=0.2)
            ax.tick_params(labelsize=8)
            ax.xaxis.label.set_size(9)
            ax.yaxis.label.set_size(9)
    handles, labels = axes[1].get_legend_handles_labels()
    fig.legend(handles, labels, loc='outside lower center', ncols=5, fontsize=9)
    fig.suptitle(f'{wave.stem} | {pga:g} gal | Projected brace forces summed at each story{note}', fontsize=12)
    fig.savefig(comparison_dir / f'{wave.stem}_all_stories.png', dpi=170)
    plt.close(fig)


def numeric_row(r, output):
    peak = np.max(np.abs(r['drift']), axis=0)
    status, inputs, path = r['status'], r['inputs'], r['path']
    period = next(float(row['period_s']) for row in table(path, 'periods.csv') if int(row['mode']) == 1)
    return dict(pga_gal=float(inputs['pga_gal']), scale_factor=float(inputs['scale']),
                brace=r['outcome']['brace'], wave=r['outcome']['wave'],
                status='completed' if r['complete'] else 'stopped',
                response_end_s=float(r['time'][-1]), target_end_s=float(status['target_time_s']),
                peak_drift_percent=float(peak.max()), critical_story=int(peak.argmax()+1),
                residual_drift_percent=float(r['residual'].max()) if r['complete'] else None,
                roof_peak_mm=float(np.abs(r['roof']).max()), period_1_s=period,
                material_warnings=int(status['adaptive_material_warning_count']),
                minimum_dt_s=float(status['adaptive_min_dt_s']),
                stop_reason='' if r['complete'] else status.get('message', r['outcome']['message']),
                data_directory=path.relative_to(output).as_posix())


def plot_profiles(output, context, profiles, rows):
    levels = context['levels']
    peer = context['mode'] == 'peer'
    wave_count = len(context['waves'])
    fig, axes = plt.subplots(2, len(levels), figsize=(5.2*len(levels), 9), squeeze=False, layout='constrained')
    averages = []
    for column, level in enumerate(levels):
        omitted = []
        for brace in context['braces']:
            items = [r for r in rows if (peer or np.isclose(r['pga_gal'], level)) and r['brace'] == brace and r['status'] == 'completed']
            if len(items) != wave_count:
                omitted.append(f'{brace.upper()} {len(items)}/{wave_count}')
                continue
            selected = [p for p in profiles if (peer or np.isclose(p['pga_gal'], level)) and p['brace'] == brace and p['status'] == 'completed']
            for s in sorted({p['story'] for p in selected}):
                floor = [p for p in selected if p['story'] == s]
                averages.append(dict(pga_gal=level, brace=brace, story=s,
                                     mean_peak_drift_percent=float(np.mean([p['peak_drift_percent'] for p in floor])),
                                     mean_residual_drift_percent=float(np.mean([p['residual_drift_percent'] for p in floor])),
                                     complete_records=len(items), required_records=wave_count))
            profile = [p for p in averages if p['pga_gal'] == level and p['brace'] == brace]
            for ax, key in zip(axes[:, column], ('mean_peak_drift_percent', 'mean_residual_drift_percent')):
                ax.plot([p[key] for p in profile], [p['story'] for p in profile], 'o-', color=COLORS[brace], label=brace.upper(), markersize=4)
        for index, label in enumerate(('Peak interstory drift (%)', 'Residual interstory drift (%)')):
            ax = axes[index, column]
            title = 'PEER final scale factors' if peer else f'{level:g} gal'
            if omitted:
                title += '\nExcluded incomplete groups:\n' + textwrap.fill(', '.join(omitted), width=36)
            ax.set(title=title, xlabel=label, ylabel='Story', xlim=(0, None))
            ax.grid(alpha=0.2)
            if ax.lines:
                ax.legend(fontsize=8)
            else:
                ax.text(.5, .5, 'No complete record groups', transform=ax.transAxes, ha='center')
    fig.suptitle('Kobe | Three intensity levels' if context['mode'] == 'kobe' else
                 f'Mean of {wave_count} complete records | ' + ('PEER final scale factors' if peer else f'{levels[0]:g} gal'))
    path = output / '01_结构响应/响应总览.png'
    fig.savefig(path, dpi=165)
    plt.close(fig)
    return averages, path


def write_report(output, context, outcomes):
    rows, profiles, assets = [], [], []
    tables = output / 'data/tables'
    for directory in ('01_结构响应', '02_支撑滞回/对比', '03_输入与模型', 'data/tables'):
        (output / directory).mkdir(parents=True, exist_ok=True)

    def asset(path, kind, title, level=None, wave='', brace='all', stopped=False):
        assets.append(dict(src=path.relative_to(output).as_posix(), kind=kind, title=title,
                           level=level, wave=wave, brace=brace, stopped=stopped))

    groups = defaultdict(list)
    for item in outcomes:
        groups[item['target_pga_gal'], item['wave']].append(item)
    for (level, name), items in groups.items():
        label = 'PEER' if level is None else f'{level:g}gal'
        print(f'整理图像：{label} / {name}', flush=True)
        responses = []
        for item in items:
            try:
                r = read_response(item)
                row = numeric_row(r, output)
            except (OSError, ValueError, KeyError) as exc:
                rows.append(dict(pga_gal=level, scale_factor=None, brace=item['brace'], wave=name, status='unavailable',
                                 response_end_s=None, target_end_s=None, peak_drift_percent=None,
                                 critical_story=None, residual_drift_percent=None, roof_peak_mm=None,
                                 period_1_s=None, material_warnings=None, minimum_dt_s=None,
                                 stop_reason=item['message'] or str(exc), data_directory=''))
                continue
            responses.append(r)
            actual_pga = row['pga_gal']
            rows.append(row)
            for index in range(len(r['heights'])):
                profiles.append(dict(pga_gal=level, brace=item['brace'], wave=name, status=row['status'], story=index+1,
                                     peak_drift_percent=float(np.max(np.abs(r['drift'][:, index]))),
                                     residual_drift_percent=float(r['residual'][index]) if r['complete'] else None))
            brace_output = output / '02_支撑滞回' / item['brace'].upper() / label
            plot_brace_hysteresis(r['path'], output=brace_output, overview_only=True)
            asset(brace_output / f'{name}_brace_hysteresis_all_stories.png', '支撑滞回',
                  f'{item["brace"].upper()} · {actual_pga:g} gal · 九层轴力滞回', level, name, item['brace'], not r['complete'])
            combined = brace_output / f'{name}_bflp_combined_hysteresis_all_stories.png'
            if combined.is_file():
                asset(combined, '支撑滞回', f'BFLP · {actual_pga:g} gal · 九层水平合成滞回', level, name, item['brace'], not r['complete'])
        if not responses:
            continue
        response_dir = output / '01_结构响应' / label
        comparison_dir = output / '02_支撑滞回/对比' / label
        wave_pga = float(responses[0]['inputs']['pga_gal'])
        plot_wave_comparisons(responses, Path(name + '.AT2'), wave_pga, comparison_dir, response_dir)
        target_comparison = comparison_dir / f'{name}_all_stories.png'
        incomplete = any(not r['complete'] for r in responses)
        asset(response_dir / f'{name}_response.png', '结构响应', f'{wave_pga:g} gal · 位移角与屋顶位移', level, name, stopped=incomplete)
        asset(target_comparison, '支撑对比', f'{wave_pga:g} gal · 五类支撑九层对比', level, name, stopped=incomplete)
        representative = responses[0]
        motion_dir = output / '03_输入与模型' / label
        inputs = representative['inputs']
        motion = plot_wave_time_history(representative['path'] / 'accel_g.txt', motion_dir,
                                       gravity=float(inputs['gravity_acceleration_mm_s2']),
                                       wave_dt=inputs['wave_dt_s'], scale=inputs['scale'], wave_name=name)
        asset(Path(motion['image']), '输入与模型', f'{name} · 实际输入 {wave_pga:g} gal', level, name)
    averages, overview = plot_profiles(output, context, profiles, rows)
    asset(overview, '总览', '层间响应总览')
    for brace in ('brb', 'bflp'):
        representative = next((r for r in rows if r['brace'] == brace and r['status'] == 'completed'), None)
        if representative:
            for path in plot_case_geometry(output / representative['data_directory'], brace, output / '03_输入与模型'):
                asset(path, '输入与模型', ('BFLP 双斜撑' if brace == 'bflp' else '单斜撑') + (' · 约束图' if 'constraints' in path.name else ' · 节点单元图'), brace=brace)
    save_csv(tables / 'case_summary.csv', rows)
    save_csv(tables / 'story_profiles.csv', profiles)
    save_csv(tables / 'mean_profiles.csv', averages)
    save_csv(tables / 'stopped_cases.csv', [r for r in rows if r['status'] != 'completed'])
    from .dashboard import write_dashboard
    payload = {'context': context, 'rows': rows, 'assets': assets, 'averages': averages}
    additions, statistical_assets = write_statistics(output, context, profiles, rows)
    payload.update(additions)
    assets.extend(statistical_assets)
    (output / 'data/logs/report_data.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    write_dashboard(output, payload)
    print(f'图形报告已生成：{len(rows)} 工况，{len(assets)} 张图。', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('request', type=Path)
    request = parser.parse_args().request
    payload = json.loads(request.read_text(encoding='utf-8'))
    output = Path(payload['output'])
    with (output / 'data/logs/plot_fault.log').open('a', encoding='utf-8') as fault:
        faulthandler.enable(file=fault)
        write_report(output, payload['context'], payload['outcomes'])


if __name__ == '__main__':
    from toolkit import configure_console
    configure_console()
    main()
