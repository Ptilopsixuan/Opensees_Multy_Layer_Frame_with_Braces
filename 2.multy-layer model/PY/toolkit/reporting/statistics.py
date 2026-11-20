"""Story statistics and modal-period exports shared by fresh and saved reports."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from .figures import COLORS, save_csv
from toolkit.results import RESIDUAL_METHOD, table


STATISTICS_NOTE = (
    '先取每条波每层的最大绝对位移角、绝对残余位移角，再逐层对完整波组统计；'
    '中位值为50%分位，84%包络为逐层样本的84%分位数（线性插值）。'
    '含停止、缺失记录的整组不参与统计。'
)


def story_statistics(context, profiles, rows):
    """Require one finite, complete profile for every requested wave in a group."""
    expected = {Path(w).stem for w in context['waves']}
    if len(expected) != len(context['waves']):
        raise ValueError('统计波组中存在重复波名')
    statistics, omitted = [], {}
    peer = context['mode'] == 'peer'
    for level in context['levels']:
        omitted[level] = []
        for brace in context['braces']:
            def matches(row):
                return row['brace'] == brace and (peer or np.isclose(float(row['pga_gal']), level))

            cases = [r for r in rows if matches(r) and r['status'] == 'completed']
            if len(cases) != len(expected) or {r['wave'] for r in cases} != expected:
                omitted[level].append(f'{brace.upper()} {len(cases)}/{len(expected)}')
                continue
            selected = [p for p in profiles if matches(p) and p['status'] == 'completed']
            by_wave = {wave: {} for wave in expected}
            for p in selected:
                wave, story = p['wave'], int(p['story'])
                if wave not in expected or story < 1 or story in by_wave[wave]:
                    raise ValueError(f'{brace}: 重复或无效的逐层统计记录 {wave} / {story}')
                values = [float(p['peak_drift_percent']), float(p['residual_drift_percent'])]
                if not np.isfinite(values).all() or min(values) < 0:
                    raise ValueError(f'{brace} / {wave} / {story}: 位移角必须为非负有限数')
                by_wave[wave][story] = values
            stories = sorted(next(iter(by_wave.values()))) if by_wave else []
            if not stories or stories != list(range(1, len(stories) + 1)) or any(
                    sorted(profile) != stories for profile in by_wave.values()):
                raise ValueError(f'{brace}: 完整波组的楼层数据缺失或不一致')
            for story in stories:
                values = np.array([by_wave[wave][story] for wave in sorted(expected)])
                record = dict(pga_gal=level, brace=brace, story=story,
                              complete_records=len(cases), required_records=len(expected))
                for i, metric in enumerate(('peak_drift_percent', 'residual_drift_percent')):
                    median, p84 = np.percentile(values[:, i], [50, 84], method='linear')
                    record.update({f'mean_{metric}': float(values[:, i].mean()),
                                   f'median_{metric}': float(median), f'p84_{metric}': float(p84)})
                statistics.append(record)
    return statistics, omitted


def plot_statistics(output, context, profiles, statistics, omitted):
    """Match the median overview and five record-envelope figures in 无重力."""
    directory = output / '01_结构响应'
    directory.mkdir(parents=True, exist_ok=True)
    assets = []

    def save(fig, path, title, brace='all'):
        fig.savefig(path, dpi=180)
        plt.close(fig)
        assets.append(dict(src=path.relative_to(output).as_posix(), kind='统计对比', title=title,
                           level=None, wave='', brace=brace, stopped=False))

    def decorate(ax, xlabel, stories):
        ax.set(xlabel=xlabel, ylabel='楼层', xlim=(0, None))
        if stories:
            ax.set(yticks=stories, ylim=(0.6, max(stories) + 0.4))
        ax.grid(alpha=0.22)

    with plt.rc_context({'font.sans-serif': ['Microsoft YaHei', 'SimHei', 'DejaVu Sans'],
                         'axes.unicode_minus': False, 'font.size': 11}):
        fig, axes = plt.subplots(2, len(context['levels']), squeeze=False,
                                 figsize=(8 * len(context['levels']), 10), layout='constrained')
        for column, level in enumerate(context['levels']):
            stories = sorted({p['story'] for p in statistics if p['pga_gal'] == level})
            for index, (metric, label) in enumerate((('peak', '峰值层间位移角'), ('residual', '残余位移角'))):
                ax = axes[index, column]
                for brace in context['braces']:
                    profile = [p for p in statistics if p['pga_gal'] == level and p['brace'] == brace]
                    if profile:
                        ax.plot([p[f'median_{metric}_drift_percent'] for p in profile],
                                [p['story'] for p in profile], 'o-', color=COLORS[brace],
                                label=brace.upper(), linewidth=1.5, markersize=5)
                title = label + '中位值' + ('' if context['mode'] == 'peer' else f' | {level:g} gal')
                if omitted[level]:
                    title += '\n完整波组不足，已排除：' + ', '.join(omitted[level])
                ax.set_title(title)
                decorate(ax, label + ' (%)', stories)
                if ax.lines:
                    ax.legend(fontsize=9)
        fig.suptitle(f"{len(context['braces'])}类支撑 | {len(context['waves'])} 条完整工况的中位值", fontsize=15)
        save(fig, directory / '响应总览_中位数.png', '层间响应总览 · 中位数')

        for brace in context['braces']:
            fig, axes = plt.subplots(1, len(context['levels']), squeeze=False,
                                     figsize=(11 * len(context['levels']), 8), layout='constrained')
            for ax, level in zip(axes[0], context['levels']):
                profile = [p for p in statistics if p['pga_gal'] == level and p['brace'] == brace]
                stories = [p['story'] for p in profile]
                if profile:
                    selected = [p for p in profiles if p['brace'] == brace and p['status'] == 'completed'
                                and (context['mode'] == 'peer' or np.isclose(float(p['pga_gal']), level))]
                    by_wave = {}
                    for p in selected:
                        by_wave.setdefault(p['wave'], {})[int(p['story'])] = float(p['peak_drift_percent'])
                    for wave in sorted(by_wave):
                        ax.plot([by_wave[wave][s] for s in stories], stories,
                                color='#888888', alpha=0.6, linewidth=0.65)
                    ax.plot([p['median_peak_drift_percent'] for p in profile], stories,
                            color='red', linewidth=2.8, label='中位值')
                    ax.plot([p['p84_peak_drift_percent'] for p in profile], stories,
                            color='blue', linewidth=2.8, label='84%包络值')
                    ax.legend(loc='upper right', fontsize=12)
                    note = f"已完成地震动：{profile[0]['complete_records']} 条"
                else:
                    note = '完整波组不足，未计算统计曲线'
                ax.text(.99, .02, note, ha='right', va='bottom', transform=ax.transAxes, color='#555555')
                ax.set_title(brace.upper() + ' 位移角响应' + ('' if context['mode'] == 'peer' else f' | {level:g} gal'))
                decorate(ax, '层间位移角 (%)', stories)
            save(fig, directory / f'{brace.upper()}_层间位移角_所有地震动_中位值_84包络.png',
                 f'{brace.upper()} · 所有地震动、中位值与84%包络', brace)
    return assets


def export_periods(output, context, rows):
    """Export both modal states; retain record identity and ranges in the summary."""
    details, grouped = [], {}
    for row in rows:
        if row['status'] not in ('completed', 'stopped') or not row['data_directory']:
            continue
        directory = output / row['data_directory']
        for stage, filename in (('initial', 'periods_initial.csv'), ('after_gravity', 'periods.csv')):
            if stage == 'initial' and not (directory / filename).is_file():
                continue  # Some historical cases have only the gravity-loaded modes.
            seen = set()
            for mode_row in table(directory, filename):
                mode, period = int(mode_row['mode']), float(mode_row['period_s'])
                if mode < 1 or mode in seen or not np.isfinite(period) or period <= 0:
                    raise ValueError(f'{directory / filename}: 无效或重复的模态周期')
                seen.add(mode)
                level = None if context['mode'] == 'peer' else row['pga_gal']
                item = dict(pga_gal=level, brace=row['brace'], wave=row['wave'], status=row['status'],
                            stage=stage, mode=mode, period_s=period, frequency_hz=1.0 / period,
                            source_file=(directory / filename).relative_to(output).as_posix())
                details.append(item)
                grouped.setdefault((level, row['brace'], stage, mode), []).append(item)
            if 1 not in seen:
                raise ValueError(f'{directory / filename}: 缺少一阶周期')
    summary = []
    for (level, brace, stage, mode), group in grouped.items():
        values = [p['period_s'] for p in group]
        summary.append(dict(pga_gal=level, brace=brace, stage=stage, mode=mode,
                            mean_period_s=float(np.mean(values)), min_period_s=min(values),
                            max_period_s=max(values), records=len(group),
                            complete_records=sum(p['status'] == 'completed' for p in group),
                            required_records=len(context['waves'])))
    directory = output / 'data/tables'
    save_csv(directory / 'periods_by_case.csv', details)
    save_csv(directory / 'periods_summary.csv', summary)
    lines = []
    for level in context['levels']:
        if context['mode'] != 'peer':
            lines.append(f'{level:g} gal')
        for brace in context['braces']:
            mode = next((p for p in summary if p['pga_gal'] == level and p['brace'] == brace
                         and p['stage'] == 'after_gravity' and p['mode'] == 1), None)
            if mode is None:
                lines.append(f'{brace.upper()}  T1 = 无可用周期')
                continue
            line = f"{brace.upper()}  T1 = {mode['mean_period_s']:.10f} s"
            if not np.isclose(mode['min_period_s'], mode['max_period_s'], rtol=1e-8, atol=1e-10):
                line += f" (工况均值；范围 {mode['min_period_s']:.10f} ~ {mode['max_period_s']:.10f} s)"
            lines.append(line)
    (output / '01_结构响应/五种支撑框架一阶周期.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return summary


def write_statistics(output, context, profiles, rows):
    statistics, omitted = story_statistics(context, profiles, rows)
    directory = output / 'data/tables'
    directory.mkdir(parents=True, exist_ok=True)
    save_csv(directory / 'statistical_profiles.csv', statistics)
    save_csv(directory / 'median_overview_profiles.csv', [dict(
        brace=p['brace'], story=p['story'], pga_gal=p['pga_gal'],
        median_peak_drift_percent=p['median_peak_drift_percent'],
        median_residual_drift_percent=p['median_residual_drift_percent'],
        completed_records=p['complete_records']) for p in statistics])
    save_csv(directory / 'record_envelope84_profiles.csv', [dict(
        brace=p['brace'], story=p['story'], pga_gal=p['pga_gal'],
        median_percent=p['median_peak_drift_percent'], p84_percent=p['p84_peak_drift_percent'],
        completed_records=p['complete_records']) for p in statistics])
    assets = plot_statistics(output, context, profiles, statistics, omitted)
    periods = export_periods(output, context, rows)
    tables = [dict(src=f'data/tables/{name}', title=title) for name, title in (
        ('statistical_profiles.csv', '逐层均值、中位值与84%分位数据'),
        ('periods_summary.csv', '各支撑各阶周期汇总（初始 / 重力后）'),
        ('periods_by_case.csv', '各工况周期明细')) if (directory / name).is_file()]
    tables.insert(0, dict(src='01_结构响应/五种支撑框架一阶周期.txt', title='五种支撑框架一阶周期'))
    return dict(statistics=statistics, statistics_note=STATISTICS_NOTE,
                residual_method=RESIDUAL_METHOD, period_summary=periods, tables=tables), assets


def refresh_statistics(output: Path):
    """Supplement an existing saved report without rerunning or rereading histories."""
    output = output.resolve()
    metadata = output / 'data/logs/report_data.json'
    payload = json.loads(metadata.read_text(encoding='utf-8'))
    with (output / 'data/tables/story_profiles.csv').open(encoding='utf-8-sig', newline='') as stream:
        profiles = list(csv.DictReader(stream))
    additions, assets = write_statistics(output, payload['context'], profiles, payload['rows'])
    payload.update(additions)
    payload['assets'] = [a for a in payload['assets'] if a['kind'] != '统计对比'] + assets
    metadata.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    from .dashboard import write_dashboard
    write_dashboard(output, payload)
    print(f'已补充 {len(assets)} 张统计图及周期文件：{output}', flush=True)
    return 0
