"""Create a readable offline page for the existing PEER selection; no analysis."""
from __future__ import annotations

import argparse
import html
import json
import os
from pathlib import Path

SELECTION = Path(__file__).resolve().parents[1]


def write_view(output):
    selection = json.loads((output / 'selection.json').read_text(encoding='utf-8'))
    records = selection['records']
    asset_root = html.escape(os.path.relpath(output, SELECTION).replace('\\', '/'), quote=True)
    available = sum((output / 'records' / r['file']).is_file() for r in records)
    rows = []
    for r in records:
        local = (output / 'records' / r['file']).is_file()
        rows.append('<tr>' + ''.join(f'<td>{html.escape(str(value))}</td>' for value in (
            r['rsn'], r['event'], r['station'], r['magnitude_mw'], round(r['rrup_km'], 2),
            round(r['vs30_mps'], 1), r['component'], '已导入' if local else '待下载',
            f'{r["duration_s"]:g}' if r.get('duration_s') is not None else '—', r['file'])) + '</tr>')
    css = 'body{font:15px/1.7 "Microsoft YaHei",sans-serif;color:#203847;background:#f2f5f5;margin:0}main{max-width:1400px;margin:auto;padding:38px}h1{font-size:32px}.cards{display:flex;gap:20px}.cards>div,section{background:white;border:1px solid #dce4e5;border-radius:10px;padding:22px;margin:20px 0}.cards>div{flex:1}.cards b{display:block;font-size:30px}img{width:100%;max-height:720px;object-fit:contain}table{border-collapse:collapse;width:100%;font-size:12px;white-space:nowrap}th,td{text-align:left;padding:9px;border-bottom:1px solid #e4eaea}th{background:#edf2f2}a{color:#126d72}.scroll{overflow:auto}.note{border-left:4px solid #b98233;background:#fff5e5;padding:16px}input{padding:10px;width:350px;max-width:90%;border:1px solid #ccd7d9;border-radius:5px}@media(max-width:700px){main{padding:16px}.cards{gap:8px}.cards>div{padding:12px}}'
    content = f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>PEER 选波</title><style>{css}</style><main>
    <p>3.select waves / PEER 选波与反应谱</p><h1>天然地震记录预选</h1>
    <div class="cards"><div><b>{len(records)}</b>预选记录</div><div><b>{available}</b>本地已有波形</div><div><b>{len(records)-available}</b>待补充波形</div></div>
    <p class="note">当前是预选清单。下图使用 5% 阻尼 RotD50 谱预筛；完整波组的 3% 阻尼单分量复核仍需全部波形。该流程不启动结构分析。</p>
    <section><h2>反应谱预筛</h2><a href="{asset_root}/proxy_5pct_rotd50.png" target="_blank"><img src="{asset_root}/proxy_5pct_rotd50.png" alt="PEER 四十条波的预筛反应谱"></a></section>
    <section><h2>现有 5+2 条波的三水准反应谱</h2><a href="output/selected_response_spectra/spectrum_comparison.png" target="_blank"><img src="output/selected_response_spectra/spectrum_comparison.png" alt="三水准反应谱对比"></a></section>
    <section><h2>40 条预选记录</h2><input id="search" placeholder="搜索 RSN、地震、台站或文件名"><div class="scroll"><table><thead><tr>{''.join('<th>'+c+'</th>' for c in ('RSN','地震','台站','Mw','Rrup (km)','Vs30 (m/s)','分量','状态','时长 (s)','文件名'))}</tr></thead><tbody id="records">{''.join(rows)}</tbody></table></div></section>
    <p>详细条件见 <a href="{asset_root}/选波说明.md">选波说明</a>。补充 AT2 后运行 PY/select_peer_rare_suite.py verify；选波与结构分析分别管理。</p>
    <script>document.getElementById('search').oninput=e=>{{const q=e.target.value.toLowerCase();document.querySelectorAll('#records tr').forEach(r=>r.hidden=!r.textContent.toLowerCase().includes(q));}};</script></main></html>'''
    (SELECTION / '查看选波.html').write_text(content, encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=SELECTION / 'output/peer_rare_40_selection')
    write_view(parser.parse_args().output)
