"""Compact figures and numeric tables, kept separate from OpenSees raw data."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from toolkit.ploter.plot_brace_hysteresis import _story_grid, plot_brace_hysteresis
from toolkit.ploter.plot_results_comparison import COLORS, comparison_condition, load_case
from toolkit.results import brace_direction_cosines, drift_history, history, table

BRACES = tuple(COLORS)


def save_csv(path, rows):
    if not rows:
        path.unlink(missing_ok=True)
        return
    if rows:
        with path.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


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


def plot_wave_comparisons(responses, wave, pga, brace_dir, response_dir):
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
    fig.savefig(brace_dir / '对比' / f'{wave.stem}_all_stories.png', dpi=170)
    plt.close(fig)
