"""Render both workflows in an isolated, serial Agg process."""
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

from .figures import BRACES, COLORS, plot_wave_comparisons, read_response, save_csv
from .statistics import write_statistics
from toolkit.ploter.plot_brace_hysteresis import plot_brace_hysteresis
from toolkit.ploter.plot_frame_geometry import plot_case_geometry
from toolkit.ploter.wave_time_history import plot_wave_time_history
from toolkit.results import table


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
        brace_dir = output / '02_支撑滞回'
        # The shared plotting helper writes into its comparison subfolder.
        comparison_dir = brace_dir / '对比'
        per_level = brace_dir / label
        (per_level / '对比').mkdir(parents=True, exist_ok=True)
        response_dir.mkdir(parents=True, exist_ok=True)
        wave_pga = float(responses[0]['inputs']['pga_gal'])
        plot_wave_comparisons(responses, Path(name + '.AT2'), wave_pga, per_level, response_dir)
        source_comparison = per_level / '对比' / f'{name}_all_stories.png'
        target_comparison = comparison_dir / label / source_comparison.name
        target_comparison.parent.mkdir(parents=True, exist_ok=True)
        source_comparison.replace(target_comparison)
        if not any((per_level / '对比').iterdir()):
            (per_level / '对比').rmdir()
        if not any(per_level.iterdir()):
            per_level.rmdir()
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
    main()
