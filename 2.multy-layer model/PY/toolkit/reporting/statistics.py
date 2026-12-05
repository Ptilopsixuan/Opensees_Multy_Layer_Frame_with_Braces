"""Story statistics and modal-period exports shared by fresh and saved reports."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from toolkit.ploter.plot_results_comparison import COLORS
from toolkit.results import RESIDUAL_METHOD, save_csv, table


STATISTICS_NOTE = (
    '先取每条波每层的最大绝对位移角、绝对残余位移角，再逐层对完整波组统计；'
    '中位值为50%分位，84%包络为逐层样本的84%分位数（线性插值）。'
    '完整波组统计排除含停止、缺失记录的整组；'
    '已完成工况图另按各类已完成样本统计，数量见图例。'
)


def story_statistics(context, profiles, rows, *, require_full_group=True):
    """Validate complete profiles, optionally using each brace's completed subset."""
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
            completed = {r['wave'] for r in cases}
            if require_full_group and (len(cases) != len(expected) or completed != expected):
                omitted[level].append(f'{brace.upper()} {len(cases)}/{len(expected)}')
                continue
            if len(completed) != len(cases) or not completed <= expected:
                raise ValueError(f'{brace}: 已完成工况存在重复或未知波名')
            if not completed:
                omitted[level].append(f'{brace.upper()} {len(cases)}/{len(expected)}')
                continue
            selected = [p for p in profiles if matches(p) and p['status'] == 'completed']
            by_wave = {wave: {} for wave in completed}
            for p in selected:
                wave, story = p['wave'], int(p['story'])
                if wave not in completed or story < 1 or story in by_wave[wave]:
                    raise ValueError(f'{brace}: 重复或无效的逐层统计记录 {wave} / {story}')
                values = [float(p['peak_drift_percent']), float(p['residual_drift_percent'])]
                if not np.isfinite(values).all() or min(values) < 0:
                    raise ValueError(f'{brace} / {wave} / {story}: 位移角必须为非负有限数')
                by_wave[wave][story] = values
            stories = sorted(next(iter(by_wave.values()))) if by_wave else []
            if not stories or stories != list(range(1, len(stories) + 1)) or any(
                    sorted(profile) != stories for profile in by_wave.values()):
                raise ValueError(f'{brace}: 已完成工况的楼层数据缺失或不一致')
            for story in stories:
                values = np.array([by_wave[wave][story] for wave in sorted(completed)])
                record = dict(pga_gal=level, brace=brace, story=story,
                              complete_records=len(cases), required_records=len(expected))
                for i, metric in enumerate(('peak_drift_percent', 'residual_drift_percent')):
                    median, p84 = np.percentile(values[:, i], [50, 84], method='linear')
                    record.update({f'mean_{metric}': float(values[:, i].mean()),
                                   f'median_{metric}': float(median), f'p84_{metric}': float(p84)})
                statistics.append(record)
    return statistics, omitted


def plot_record_envelopes(output, context, profiles, statistics, *, metrics=('peak', 'residual')):
    """Plot individual records and story-wise median/84th-percentile envelopes."""
    directory = output / '01_结构响应'
    directory.mkdir(parents=True, exist_ok=True)
    assets = []
    labels = {'peak': ('层间位移角', '位移角响应'),
              'residual': ('残余位移角', '残余位移角响应')}
    with plt.rc_context({'font.sans-serif': ['Microsoft YaHei', 'SimHei', 'DejaVu Sans'],
                         'axes.unicode_minus': False, 'font.size': 11}):
        for brace in context['braces']:
            for metric in metrics:
                label, title = labels[metric]
                fig, axes = plt.subplots(1, len(context['levels']), squeeze=False,
                                         figsize=(11 * len(context['levels']), 8), layout='constrained')
                for ax, level in zip(axes[0], context['levels']):
                    profile = sorted((p for p in statistics if p['pga_gal'] == level and p['brace'] == brace),
                                     key=lambda p: p['story'])
                    stories = [p['story'] for p in profile]
                    if profile:
                        selected = [p for p in profiles if p['brace'] == brace and p['status'] == 'completed'
                                    and (context['mode'] == 'peer' or np.isclose(float(p['pga_gal']), level))]
                        by_wave = {}
                        for p in selected:
                            by_wave.setdefault(p['wave'], {})[int(p['story'])] = float(p[f'{metric}_drift_percent'])
                        for wave in sorted(by_wave):
                            ax.plot([by_wave[wave][s] for s in stories], stories,
                                    color='#888888', alpha=0.6, linewidth=0.65)
                        ax.plot([p[f'median_{metric}_drift_percent'] for p in profile], stories,
                                color='red', linewidth=2.8, label='中位值')
                        ax.plot([p[f'p84_{metric}_drift_percent'] for p in profile], stories,
                                color='blue', linewidth=2.8, label='84%包络值')
                        ax.legend(loc='upper right', fontsize=12)
                        note = f"已完成地震动：{profile[0]['complete_records']} 条"
                    else:
                        note = '完整波组不足，未计算统计曲线'
                    ax.text(.99, .02, note, ha='right', va='bottom', transform=ax.transAxes, color='#555555')
                    ax.set_title(brace.upper() + ' ' + title + ('' if context['mode'] == 'peer' else f' | {level:g} gal'))
                    ax.set(xlabel=label + ' (%)', ylabel='楼层', xlim=(0, None))
                    if stories:
                        ax.set(yticks=stories, ylim=(0.6, max(stories) + 0.4))
                    ax.grid(alpha=0.22)
                path = directory / f'{brace.upper()}_{label}_所有地震动_中位值_84包络.png'
                fig.savefig(path, dpi=180)
                plt.close(fig)
                asset_title = brace.upper() + (' · 残余位移角' if metric == 'residual' else '')
                assets.append(dict(src=path.relative_to(output).as_posix(), kind='统计对比',
                                   title=asset_title + ' · 所有地震动、中位值与84%包络',
                                   level=None, wave='', brace=brace, stopped=False))
    return assets


def plot_statistics(output, context, profiles, statistics, omitted, *, completed_only=False):
    """Render median overviews and per-brace peak/residual record envelopes."""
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
                        label_text = brace.upper()
                        if completed_only:
                            label_text += f"（完成 {profile[0]['complete_records']}/{profile[0]['required_records']}）"
                        ax.plot([p[f'median_{metric}_drift_percent'] for p in profile],
                                [p['story'] for p in profile], 'o-', color=COLORS[brace],
                                label=label_text, linewidth=1.5, markersize=5)
                title = label + '中位值' + ('' if context['mode'] == 'peer' else f' | {level:g} gal')
                if omitted[level]:
                    title += ('\n无已完成工况，已排除：' if completed_only else '\n完整波组不足，已排除：') + ', '.join(omitted[level])
                ax.set_title(title)
                decorate(ax, label + ' (%)', stories)
                if ax.lines:
                    ax.legend(fontsize=9)
        if completed_only:
            fig.suptitle(f"{len(context['braces'])}类支撑 | 已完成工况的中位值\n各类样本数见图例", fontsize=15)
            save(fig, directory / '层间位移角_已完成工况_中位值.png', '已完成工况 · 峰值与残余中位值')
            return assets
        fig.suptitle(f"{len(context['braces'])}类支撑 | {len(context['waves'])} 条完整工况的中位值", fontsize=15)
        save(fig, directory / '响应总览_中位数.png', '层间响应总览 · 中位数')

    assets += plot_record_envelopes(output, context, profiles, statistics)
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
    if context['mode'] == 'peer':
        completed_statistics, completed_omitted = story_statistics(context, profiles, rows, require_full_group=False)
        save_csv(directory / 'completed_median_drift_profiles.csv', [dict(
            brace=p['brace'], story=p['story'],
            median_peak_drift_percent=p['median_peak_drift_percent'],
            median_residual_drift_percent=p['median_residual_drift_percent'],
            completed_records=p['complete_records'], total_records=p['required_records']) for p in completed_statistics])
        assets += plot_statistics(output, context, profiles, completed_statistics, completed_omitted, completed_only=True)
    periods = export_periods(output, context, rows)
    tables = [dict(src=f'data/tables/{name}', title=title) for name, title in (
        ('statistical_profiles.csv', '逐层均值、中位值与84%分位数据'),
        ('completed_median_drift_profiles.csv', '各支撑已完成工况的峰值与残余中位值'),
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
