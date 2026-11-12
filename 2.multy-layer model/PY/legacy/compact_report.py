"""Compact figures and numeric tables, kept separate from OpenSees raw data."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from ploter.plot_brace_hysteresis import _story_grid, plot_brace_hysteresis
from ploter.plot_results_comparison import COLORS, comparison_condition, load_case
from results import brace_direction_cosines, drift_history, history, table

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
    path = Path(outcome['case_directory'])
    status = {row['key']: row['value'] for row in table(path, 'status.csv')}
    inputs = json.loads((path / 'input.json').read_text(encoding='utf-8'))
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
    fig.suptitle(f'{wave.stem} | {pga:g} gal | 3% damping | 30 s free vibration{note}', fontsize=12)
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
    fig.savefig(brace_dir / 'comparisons' / f'{wave.stem}_all_stories.png', dpi=170)
    plt.close(fig)


def write_compact_report(output: Path, waves: list[Path], outcomes: list[dict], pga: float):
    brace_dir, response_dir = output / '01_brace_figures', output / '02_response_figures'
    input_dir, tables = output / '04_input_and_model', output / '05_tables'
    for directory in (brace_dir / 'comparisons', response_dir, input_dir, tables):
        directory.mkdir(parents=True, exist_ok=True)
    for outcome in outcomes:
        path = Path(outcome['case_directory'])
        print(f'All-story brace overview: {outcome["brace"]} / {outcome["wave"]}', flush=True)
        plot_brace_hysteresis(path, output=brace_dir / outcome['brace'], overview_only=True)
    rows, stories, motion_rows = [], [], []
    from plot_wave_time_history import plot_wave_time_history
    for wave in waves:
        selected = [read_response(row) for row in outcomes if row['wave'] == wave.stem]
        print(f'Comparisons and tables: {wave.stem}', flush=True)
        plot_wave_comparisons(selected, wave, pga, brace_dir, response_dir)
        representative = selected[0]
        inputs, status = representative['inputs'], representative['status']
        motion = plot_wave_time_history(
            representative['path'] / 'accel_g.txt', input_dir,
            gravity=float(status['gravity_acceleration_mm_s2']), wave_dt=inputs['wave_dt_s'],
            scale=inputs['scale'], wave_name=wave.stem)
        motion.update(wave=wave.name, source=str(wave.resolve()))
        motion_rows.append(motion)
        for r in selected:
            maximum = np.max(np.abs(r['drift']), axis=0)
            status, inputs = r['status'], r['inputs']
            periods = table(r['path'], 'periods.csv')
            period = next(float(row['period_s']) for row in periods if int(row['mode']) == 1)
            row = dict(brace=r['outcome']['brace'], wave=wave.stem,
                       status='completed' if r['complete'] else 'stopped',
                       actual_pga_gal=inputs['pga_gal'], scale=inputs['scale'],
                       record_end_s=float(status['record_end_s']), target_end_s=float(status['target_time_s']),
                       response_end_s=float(r['time'][-1]),
                       peak_story_drift_percent=float(maximum.max()) if r['complete'] else '',
                       observed_peak_drift_percent=float(maximum.max()),
                       observed_peak_story=int(maximum.argmax()+1),
                       residual_drift_percent=float(r['residual'].max()) if r['complete'] else '',
                       observed_peak_roof_mm=float(np.abs(r['roof']).max()), gravity_period_1_s=period,
                       minimum_dt_s=float(status['adaptive_min_dt_s']),
                       failed_solver_attempts=int(status['adaptive_failed_attempts']),
                       material_warning_count=int(status['adaptive_material_warning_count']),
                       imported_verified_result=(r['path'] / 'reuse_origin.json').is_file(),
                       stop_reason='' if r['complete'] else status.get('message', r['outcome']['message']),
                       data_directory=r['path'].relative_to(output).as_posix())
            rows.append(row)
            for i, peak in enumerate(maximum):
                stories.append(dict(brace=row['brace'], wave=wave.stem, status=row['status'], story=i+1,
                                    observed_peak_drift_percent=float(peak),
                                    residual_drift_percent=float(r['residual'][i]) if r['complete'] else ''))
    means = []
    for brace in BRACES:
        complete = [r for r in rows if r['brace'] == brace and r['status'] == 'completed']
        valid = len(complete) == len(waves)
        for s in range(1, 10):
            records = [r for r in stories if r['brace'] == brace and r['story'] == s and r['status'] == 'completed']
            means.append(dict(brace=brace, story=s, complete_records=len(complete), required_records=len(waves),
                              mean_peak_drift_percent=float(np.mean([r['observed_peak_drift_percent'] for r in records])) if valid else '',
                              mean_residual_drift_percent=float(np.mean([r['residual_drift_percent'] for r in records])) if valid else ''))
    save_csv(tables / 'case_summary.csv', rows)
    save_csv(tables / 'story_profiles.csv', stories)
    save_csv(tables / 'five_wave_mean_profiles.csv', means)
    save_csv(tables / 'ground_motions.csv', motion_rows)
    save_csv(tables / 'stopped_cases.csv', [r for r in rows if r['status'] == 'stopped'])
    save_csv(tables / 'solver_diagnostics.csv', [r for r in rows if r['material_warning_count'] > 0])
    # One profile overview, with five-record means only when every record completed.
    fig, axes = plt.subplots(1, 2, figsize=(11, 6), layout='constrained')
    excluded = []
    for brace in BRACES:
        profile = [r for r in means if r['brace'] == brace]
        if profile[0]['complete_records'] != len(waves):
            excluded.append(f'{brace.upper()}: {profile[0]["complete_records"]}/{len(waves)}')
            continue
        for ax, key in zip(axes, ('mean_peak_drift_percent', 'mean_residual_drift_percent')):
            ax.plot([r[key] for r in profile], [r['story'] for r in profile], 'o-', color=COLORS[brace], label=brace.upper())
    for ax, label in zip(axes, ('Mean peak interstory drift (%)', 'Mean residual interstory drift (%)')):
        ax.set(xlabel=label, ylabel='Story', yticks=range(1, 10), xlim=(0, None))
        ax.grid(alpha=0.2)
        ax.legend()
    fig.suptitle(f'{pga:g} gal | Mean of five complete natural records' + ('\nExcluded incomplete group: ' + ', '.join(excluded) if excluded else ''))
    fig.savefig(response_dir / 'five_wave_mean_profiles.png', dpi=170)
    plt.close(fig)
    from ploter.plot_frame_geometry import plot_case_geometry
    for brace in ('brb', 'bflp'):
        representative = next(r for r in rows if r['brace'] == brace and r['status'] == 'completed')
        plot_case_geometry(output / representative['data_directory'], brace, input_dir)
    write_index(output, rows, means, pga)


def write_index(output, rows, means, pga):
    brace_dir = output / '01_brace_figures'
    completed = sum(r['status'] == 'completed' for r in rows)
    lines = ['# 五条天然波 × 五类支撑', '',
             f'目标 PGA：{pga:g} gal；共 25 个工况，完整完成 {completed} 个，提前停止 {25-completed} 个。', '',
             '完整原始记录 + 30 s 自由振动；基础步长 0.002 s；阻尼比 3%；层间位移角停止阈值为 10%。', '',
             '## 从哪里看', '',
             '- [支撑图像](01_brace_figures/)：五类支撑分别归档；每条波一张九层轴力滞回总览；BFLP 另有九层合成水平响应；comparisons/ 含五条波的九层支撑对比。',
             '- [结构响应](02_response_figures/)：每条波的最大位移角、残余位移角、屋顶位移合为一张图；另有五波平均层间响应。',
             '- [原始数据](03_data/)：按支撑/波名保存输入、时程、模型快照及求解日志。',
             '- [输入与模型](04_input_and_model/)：实际 510 gal 输入时程、框架几何与约束图。',
             '- [数值汇总](05_tables/case_summary.csv)：25 工况状态、响应、周期、步长、警告；同目录有逐层值、五波平均和停止原因。',
             '- [运行记录](06_logs/)：进度、批次清单和输入哈希。', '',
             '## 完成情况与五波平均', '',
             '| 支撑 | 完整条数 | 五波平均最大层间位移角 (%) | 所在层 | 材料警告数 |',
             '| --- | ---: | ---: | ---: | ---: |']
    for brace in BRACES:
        profile = [r for r in means if r['brace'] == brace]
        valid = int(profile[0]['complete_records']) == int(profile[0]['required_records'])
        peak = max(profile, key=lambda r: r['mean_peak_drift_percent']) if valid else None
        value = f'{peak["mean_peak_drift_percent"]:.4f}' if valid else '未计算（有停止工况）'
        warnings = sum(int(r['material_warning_count']) for r in rows if r['brace'] == brace)
        lines.append(f'| {brace.upper()} | {profile[0]["complete_records"]}/5 | {value} | {peak["story"] if valid else "—"} | {warnings} |')
    lines += ['', '五波平均先逐层平均各条记录的峰值，再取最大楼层。停止工况只显示停止前响应；不计算残余值，不纳入完整五波平均。', '',
              '残余位移角取整个自由振动段带符号响应的 (max + min) / 2，再取绝对值。', '']
    for row in rows:
        if row['status'] == 'stopped':
            lines.append(f'- **{row["brace"].upper()} / {row["wave"]}**：{row["stop_reason"]}；'
                         f'记录至 {row["response_end_s"]:.6f} s，停止前最大位移角 {row["observed_peak_drift_percent"]:.4f}%。')
    lines += ['', '已恢复 10% 层间位移角停止阈值。触发该条件是程序的停止判断，不能单独认定真实结构倒塌。', '',
              f'{sum(r["imported_verified_result"] for r in rows)} 个工况从已有批次核对后复用；'
              '复用来源和原始命令见各工况 reuse_origin.json。原有批次保留。', '',
              '所有图中 INCOMPLETE 和虚线表示停止前记录。材料警告数见汇总表，完整算完不等于完成步长敏感性验证。', '']
    warning_cases = [r for r in rows if int(r['material_warning_count']) > 0]
    if warning_cases:
        lines += [f'{len(warning_cases)} 个算例有材料内部警告（合计 '
                  f'{sum(int(r["material_warning_count"]) for r in warning_cases)} 条），'
                  '其中 BFLP 警告较多；以上保留原始数值计算结果，材料响应仍需进一步校核。'
                  '[逐项诊断](05_tables/solver_diagnostics.csv)，原始 solver_messages.log 和 adaptive_steps.csv 位于各算例目录。', '']
    (output / 'README.md').write_text('\n'.join(lines), encoding='utf-8')
    (brace_dir / 'README.md').write_text(
        '# 支撑图像\n\n每个支撑文件夹包含五条天然波的九层轴力滞回总览；BFLP 另含合成水平力总览。'
        '\n\ncomparisons/ 中按同一条波叠加五种支撑，统一采用层间位移角与水平力之和；'
        'BFLP 的两根支撑按安装方向投影后相加。INCOMPLETE 及虚线为停止前记录。\n', encoding='utf-8')
