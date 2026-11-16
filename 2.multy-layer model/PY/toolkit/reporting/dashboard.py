"""Offline HTML reports: figures and readable response tables, no CSV browsing needed."""
from __future__ import annotations

import csv
import html
import json
import math
import os
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent


def write_dashboard(output: Path, payload: dict):
    title = payload['context']['title']
    template = (HERE / 'dashboard.html').read_text(encoding='utf-8')
    content = template.replace('@@TITLE@@', html.escape(title))
    content = content.replace('@@CSS@@', (HERE / 'dashboard.css').read_text(encoding='utf-8'))
    content = content.replace('@@DATA@@', json.dumps(payload, ensure_ascii=False, allow_nan=False).replace('<', r'\u003c'))
    content = content.replace('@@JS@@', (HERE / 'dashboard.js').read_text(encoding='utf-8'))
    path = output / '查看结果.html'
    temporary = output / '查看结果.tmp.html'
    temporary.write_text(content, encoding='utf-8')
    temporary.replace(path)
    model = HERE.parents[2]
    if output.resolve().is_relative_to(model / 'output'):
        write_catalog(model)


def write_catalog(model: Path):
    """One stable landing page for the two daily workflows and all batch PGAs."""
    cards = []
    for folder in ('01_Kobe三水准', '02_Waves统一调幅', '03_PEER'):
        root = model / 'output' / folder
        for report in sorted(root.rglob('查看结果.html')) if root.exists() else []:
            metadata = report.parent / 'data/logs/report_data.json'
            if not metadata.is_file():
                continue
            payload = json.loads(metadata.read_text(encoding='utf-8'))
            context, rows = payload['context'], payload['rows']
            completed = sum(r['status'] == 'completed' for r in rows)
            level = 'PEER H1 · 最终 Scale Factor' if context['mode'] == 'peer' else ' / '.join(f'{v:g} gal' for v in context['levels'])
            href = html.escape(os.path.relpath(report, model).replace('\\', '/'), quote=True)
            cards.append(f'<a class="card" href="{href}"><span>{html.escape(level)}</span>'
                         f'<h2>{html.escape(context["title"])}</h2><b>{completed} / {len(rows)} 完整完成</b>'
                         f'<p>{len(context["waves"])} 条波 × {len(context["braces"])} 类支撑 · 查看响应、支撑滞回与关键指标 →</p></a>')
    content = f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>九层框架 · 查看结果</title><style>body{{font:16px/1.7 "Microsoft YaHei",sans-serif;background:#f1f5f5;color:#183541;margin:0}}main{{max-width:1080px;margin:auto;padding:56px 24px}}h1{{font-size:36px}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:24px;margin:32px 0}}.card{{display:block;background:white;border:1px solid #d7e3e4;border-top:5px solid #168080;border-radius:12px;padding:28px;color:inherit;text-decoration:none}}.card:hover{{box-shadow:0 8px 28px #17394118}}.card span{{color:#167d7d}}.card h2{{font-size:23px}}.card p,p{{color:#587078}}a{{color:#126e72}}</style>
    <main><p>九层框架 · BRB / CSC / TSC / LPSC / BFLP</p><h1>选择要查看的结果</h1>
    <p>报告包含图形总览、可筛选结果表和可放大的支撑图像。</p><div class="grid">{''.join(cards)}</div>
    <p><a href="../3.select waves/README.md">地震动反应谱绘图说明 →</a></p>
    <p>重新分析：在编辑器中打开 PY/run_kobe.py 或 PY/run_waves.py，修改顶部 SETTINGS 后点击运行。指定地震动绘图使用 PY/plot_wave_time_history.py。</p></main></html>'''
    (model / '查看结果.html').write_text(content, encoding='utf-8')


def _progress_pga(outcome):
    """Return scaled PGA in gal, using the case's saved acceleration units."""
    directory = Path(outcome['case_directory'])
    try:
        inputs = json.loads((directory / 'input.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        inputs = {}
    try:
        with (directory / 'status.csv').open(encoding='utf-8-sig', newline='') as stream:
            status = {row['key']: row['value'] for row in csv.DictReader(stream)}
    except (OSError, ValueError, KeyError):
        status = {}
    pga = status.get('pga_gal', inputs.get('pga_gal'))
    if pga is None:
        gravity = status.get('gravity_acceleration_mm_s2', inputs.get('gravity_acceleration_mm_s2'))
        if gravity is None:
            # Prepared cases have no solver metadata yet. Read their saved numeric g;
            # Tcl expressions are left unresolved until solver metadata is available.
            for name in ('parameters_used.tcl', 'parameter_overrides.tcl'):
                try:
                    parameters = (directory / name).read_text(encoding='utf-8-sig')
                except OSError:
                    continue
                for match in re.finditer(r'^\s*set\s+g\s+(.+)', parameters, re.M):
                    try:
                        gravity = float(match[1].split(';', 1)[0].split('#', 1)[0].strip())
                    except ValueError:
                        gravity = None
        try:
            gravity = float(gravity)
            if not math.isfinite(gravity) or gravity <= 0:
                return '—'
            pga = float(status.get('pga_g', inputs.get('pga_g'))) * gravity / 10.0
        except (TypeError, ValueError):
            return '—'
    try:
        value = float(pga)
        return f'{value:.3f}' if math.isfinite(value) and value >= 0 else '—'
    except (TypeError, ValueError):
        return '—'


def write_progress(output, context, state):
    labels = {'preparing': '核对输入与已有结果', 'solving': '正在计算', 'reporting': '正在整理图形报告',
              'interrupted': '计算已停止', 'failed': '流程停止'}
    active = state.phase not in {'interrupted', 'failed'}
    refresh = '<meta http-equiv="refresh" content="12">' if active else ''
    complete = sum(row['status'] == 'completed' for row in state.outcomes)
    stopped = sum(row['status'] == 'failed' for row in state.outcomes)
    rows = ''.join(f'<tr><td>{format(r["target_pga_gal"], "g") + " gal" if r["target_pga_gal"] is not None else "PEER 系数"}</td><td>{html.escape(r["wave"])}</td><td>{_progress_pga(r)}</td>'
                   f'<td>{r["brace"].upper()}</td><td>{html.escape({"completed":"完成","failed":"停止","queued":"等待","running":"计算中","solved":"待整理","retrying":"重试中","interrupted":"已停止"}.get(r["status"], r["status"]))}</td>'
                   f'<td>{html.escape(r["message"])}</td></tr>' for r in state.outcomes)
    content = f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">{refresh}
    <title>{html.escape(context['title'])}</title><style>{(HERE/'dashboard.css').read_text(encoding='utf-8')}</style>
    <main><div class="eyebrow">九层框架 · 计算进度</div><h1>{html.escape(context['title'])}</h1>
    <p class="subtitle">{labels.get(state.phase, state.phase)}。{('本页每 12 秒刷新，图形报告准备好后会自动显示。' if active else '')}</p>
    <div class="stats"><div><b>{len(state.rows)}</b>计划工况</div><div><b>{complete}</b>完整完成</div><div><b>{stopped}</b>停止 / 缺失</div></div>
    <p>{html.escape(state.error)}</p><section><h2>工况状态</h2><div class="table-wrap"><table><thead><tr><th>强度</th><th>地震波</th><th>PGA（gal）</th><th>支撑</th><th>状态</th><th>说明</th></tr></thead><tbody>{rows}</tbody></table></div></section>
    <p class="muted">模型保留 10% 层间位移角停止限制。输入一致的停止工况默认复用；重新尝试需要 --retry-stopped。</p></main></html>'''
    (output / '查看结果.html').write_text(content, encoding='utf-8')
