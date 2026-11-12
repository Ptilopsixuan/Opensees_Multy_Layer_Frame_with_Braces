"""Preselect 40 PEER records, then verify any available original AT2 files.

The official 5%-damped RotD50 flatfile is a screening proxy. It cannot certify
the eventual 3%-damped, single-component suite. No structural analyses run here.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "2.multy-layer model/PY"))

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / "3.select waves/output/peer_rare_40_selection"
DEFAULT_FLATFILE = ROOT / "3.select waves/sources/Updated_NGA_West2_Flatfile_RotD50_d050_public_version.xlsx"
SOURCE_URL = "https://peer.berkeley.edu/research/databases/databases"
SOURCE_SHA256 = "80726e342a31cff99b66b30946415dd1b9ebbdca4e0d922af0b81eaf4b562b52"
PGA_GAL, G_GAL = 510.0, 981.6
BAND = (0.2276, 5.094)
MIN_DURATION = 5 * 2.547
# Keep the original five components to permit comparison with the 105-case run.
RETAINED = {3994: "H2", 5780: "H2", 1762: "H2", 6961: "H2", 1118: "H1"}
FILTERS = dict(magnitude_mw=[6.0, 8.0], rrup_km=[10.0, 100.0],
               vs30_proxy_mps=[250.0, 500.0], rotd50_pga_scale_proxy=[0.5, 5.0],
               max_luf_hz=1 / BAND[1], spectrum_quality_flag=0,
               record_count=40, max_records_per_event_or_sequence=2)


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2,
                               allow_nan=False), encoding="utf-8")


def event_family(name):
    # Avoid treating many records from the same aftershock sequence as diversity.
    if name.startswith("Chi-Chi"):
        return "Chi-Chi sequence"
    if name.startswith("Wenchuan"):
        return "Wenchuan sequence"
    return name.strip()


def filename(rsn, name):
    return f"RSN{rsn}_" + re.sub(r"[\\/]+", "_", name)


def extract(flatfile, output):
    """Read the official workbook without changing or exporting it."""
    import openpyxl

    digest = hashlib.sha256(flatfile.read_bytes()).hexdigest()
    if digest != SOURCE_SHA256:
        raise ValueError("Flatfile differs from the locally verified official source")
    book = openpyxl.load_workbook(flatfile, read_only=True, data_only=True)
    sheet = book.worksheets[0]
    headers = next(sheet.iter_rows(max_row=1, values_only=True))
    spectral_columns = [(i, float(re.fullmatch(r"T([\d.]+)S", h)[1]))
                        for i, h in enumerate(headers)
                        if isinstance(h, str) and re.fullmatch(r"T([\d.]+)S", h)
                        and float(re.fullmatch(r"T([\d.]+)S", h)[1]) <= 6]
    records, scanned = [], 0
    for row_number, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), 2):
        scanned += 1
        try:
            rsn = int(row[0])
            component = RETAINED.get(rsn, "H1")
            luf = float(row[128 if component == "H1" else 129])
            average_luf = float(row[130])
            pga = float(row[131])
            scale = PGA_GAL / G_GAL / pga
            if not (row[10] == "Mw" and 6 <= float(row[9]) <= 8
                    and 250 <= float(row[80]) <= 500
                    and 10 <= float(row[52]) <= 100
                    and 0.5 <= scale <= 5
                    and 0 < luf <= 1 / BAND[1]
                    and 0 < average_luf <= 1 / BAND[1]
                    and row[262] == 5 and row[263] == 50 and row[268] == 0):
                continue
            spectra = [float(row[i]) for i, _ in spectral_columns]
            if not all(x > 0 for x in spectra):
                continue
            selected_name = row[112 if component == "H1" else 113]
            if not isinstance(selected_name, str) or not selected_name.endswith(".AT2"):
                continue
        except (TypeError, ValueError, ZeroDivisionError):
            continue
        records.append(dict(
            rsn=rsn, eqid=row[1], event=row[2].strip(), family=event_family(row[2]),
            year=int(row[3]), station=row[6].strip(), station_sequence=row[7],
            magnitude_mw=row[9], vs30_mps=row[80], vs30_method=row[82],
            rrup_km=row[52], rjb_km=row[49], component=component,
            component_rule="retain_previous_five" if rsn in RETAINED else "fixed_H1",
            file=filename(rsn, selected_name),
            horizontal_1=filename(rsn, row[112]), horizontal_2=filename(rsn, row[113]),
            component_azimuth_deg=row[115 if component == "H1" else 116],
            lowest_usable_hz=luf, average_lowest_usable_hz=average_luf,
            longest_usable_s=1 / luf, hp_hz=row[123 if component == "H1" else 124],
            pga_rotd50_g=pga, scale_rotd50_proxy=scale,
            spectra_5pct_rotd50=spectra, damping_percent=5, rotd_percentile=50,
            spectra_quality_flag=row[268], source_row=row_number,
            source_sheet=sheet.title))
    book.close()
    assert len({r["rsn"] for r in records}) == len(records)
    missing = set(RETAINED) - {r["rsn"] for r in records}
    if missing:
        raise ValueError(f"Previously selected records fail candidate filters: {missing}")
    data = dict(source_sha256=digest, source_url=SOURCE_URL, scanned_rows=scanned,
                filters=FILTERS, periods=[t for _, t in spectral_columns], records=records)
    dump(output / "candidate_metadata.json", data)
    print(f"Read {scanned} official rows; {len(records)} candidates")


def select(output):
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp
    from plot_selected_spectra import code_spectrum, current_periods

    data = json.loads((output / "candidate_metadata.json").read_text(encoding="utf-8"))
    if data["filters"] != FILTERS or data["source_sha256"] != SOURCE_SHA256:
        raise ValueError("Re-extract the candidate metadata with the current filters")
    rows = data["records"]
    markers = current_periods()
    periods = np.unique(np.r_[np.geomspace(*BAND, 161), [t for t, _ in markers]])
    target = code_spectrum(periods, 1.20, 0.45, damping=0.05)
    curves = np.array([
        np.exp(np.interp(np.log(periods), np.log(data["periods"]),
                         np.log(r["spectra_5pct_rotd50"]))) * r["scale_rotd50_proxy"]
        for r in rows])
    ratios = curves / target
    errors = np.mean(np.log(ratios) ** 2, axis=1)
    families = sorted({r["family"] for r in rows})
    pairs = sorted({(str(r["eqid"]), str(r["station_sequence"])) for r in rows})
    family_matrix = [[float(r["family"] == f) for r in rows] for f in families]
    pair_matrix = [[float((str(r["eqid"]), str(r["station_sequence"])) == p)
                    for r in rows] for p in pairs]
    matrix = np.vstack([np.ones(len(rows)), family_matrix, pair_matrix, ratios.T])
    lower = np.r_[40, np.zeros(len(families) + len(pairs)), np.full(len(periods), 32)]
    upper = np.r_[40, np.full(len(families), 2), np.ones(len(pairs)),
                  np.full(len(periods), 48)]
    lb = np.array([float(r["rsn"] in RETAINED) for r in rows])
    result = milp(errors, integrality=np.ones(len(rows)), bounds=Bounds(lb, 1),
                  constraints=LinearConstraint(matrix, lower, upper),
                  options={"time_limit": 60, "mip_rel_gap": 0.005})
    if result.x is None:
        raise RuntimeError(f"No feasible selection: {result.message}")
    indices = np.flatnonzero(result.x > 0.5)
    selected = [dict(rows[i], proxy_log_mse=float(errors[i])) for i in indices]
    assert len(selected) == len({r["rsn"] for r in selected}) == 40
    assert set(RETAINED) <= {r["rsn"] for r in selected}
    assert max(Counter(r["family"] for r in selected).values()) <= 2
    assert len({(r["eqid"], r["station_sequence"]) for r in selected}) == 40
    # Check interpolation on a denser grid, without claiming a waveform test.
    dense_t = np.unique(np.r_[np.geomspace(*BAND, 2001), periods])
    dense_target = code_spectrum(dense_t, 1.20, 0.45, damping=0.05)
    dense_curves = np.array([
        np.exp(np.interp(np.log(dense_t), np.log(data["periods"]),
                         np.log(r["spectra_5pct_rotd50"]))) * r["scale_rotd50_proxy"]
        for r in selected])
    mean_ratio = dense_curves.mean(axis=0) / dense_target
    # If interpolation exceeds the nominal screen bounds, report it explicitly.
    checks = dict(record_count=40, event_count=len({r["event"] for r in selected}),
                  event_family_count=len({r["family"] for r in selected}),
                  max_per_event_family=max(Counter(r["family"] for r in selected).values()),
                  proxy_mean_ratio_min=float(mean_ratio.min()),
                  proxy_mean_ratio_max=float(mean_ratio.max()),
                  proxy_dense_grid_within_20pct=bool(np.all((mean_ratio >= .8) & (mean_ratio <= 1.2))),
                  proxy_individual_log_mse_mean=float(np.mean(errors[indices])),
                  solver_message=result.message, solver_relative_gap=float(result.mip_gap))
    payload = dict(status="preselected_pending_all_waveform_checks", pga_gal=PGA_GAL,
                   g_gal=G_GAL, eventual_single_component_damping=0.03,
                   target=dict(intensity="8 degree (0.30g)", site_class="II proxy",
                               design_group=2, alpha_max=1.20, tg_s=0.45),
                   selection_band_s=list(BAND), min_effective_10pct_s=MIN_DURATION,
                   filters=FILTERS, source_sha256=SOURCE_SHA256, source_url=SOURCE_URL,
                   proxy_note="5% RotD50 spectra and RotD50 PGA only; not the final 3% component suite",
                   component_note="Keep the previous five components; all other records use fixed H1",
                   checks=checks, records=selected)
    dump(output / "selection.json", payload)
    (output / "peer_rsn_40.txt").write_text(
        ",".join(str(r["rsn"]) for r in selected) + "\n", encoding="utf-8")
    (output / "component_filenames_40.txt").write_text(
        "\n".join(r["file"] for r in selected) + "\n", encoding="utf-8")
    write_proxy_plot(output, dense_t, dense_curves, dense_target)
    print(json.dumps(checks, ensure_ascii=False))


def write_proxy_plot(output, periods, curves, target):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.lines import Line2D

    plt.rcParams.update({"font.family": "Microsoft YaHei", "axes.unicode_minus": False})
    fig, ax = plt.subplots(figsize=(9, 5.6))
    ax.plot(periods, curves.T, color="0.72", lw=.65, alpha=.7)
    ax.plot(periods, target, color="#244b9b", lw=2.4)
    ax.plot(periods, np.mean(curves, axis=0), color="#ae1d35", lw=2.3)
    ax.set(xlim=(0, 5.2), ylim=(0, 1.04 * curves.max()), xlabel="$T$ (s)", ylabel="$S_a$ (g)",
           title="40条罕遇地震动预选 · 5% RotD50 谱筛查")
    ax.grid(alpha=.15)
    ax.tick_params(direction="in", top=True, right=True)
    ax.legend([Line2D([], [], color="0.72", lw=.8), Line2D([], [], color="#244b9b", lw=2.4),
               Line2D([], [], color="#ae1d35", lw=2.3)],
              ["单条 PEER 5% RotD50 谱（40条）", "八度(0.30g)罕遇目标谱（5%）", "40条算术平均谱"],
              fontsize=9, loc="upper right", fancybox=False, framealpha=.95)
    fig.text(.12, .025, "仅供预筛：按 RotD50 PGA 缩放至510 gal；正式分析需按所选分量实际PGA调幅，并复核3%阻尼谱和持时。", fontsize=8)
    fig.subplots_adjust(bottom=.15)
    for suffix in ("png", "svg"):
        fig.savefig(output / f"proxy_5pct_rotd50.{suffix}", dpi=220)
    plt.close(fig)
    with (output / "proxy_spectra_5pct.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["T_s", "target_5pct_g", "mean_5pct_rotd50_g", "mean_ratio"])
        writer.writerows(zip(periods, target, curves.mean(axis=0), curves.mean(axis=0) / target))


def verify_available(output, motion_dirs):
    import numpy as np
    from plot_selected_spectra import code_spectrum, response_spectrum, current_periods
    from results import read_motion

    selection = json.loads((output / "selection.json").read_text(encoding="utf-8"))
    periods = np.unique(np.r_[np.geomspace(*BAND, 161), [t for t, _ in current_periods()]])
    target = code_spectrum(periods, 1.20, .45, .03)
    files = defaultdict(list)
    for folder in motion_dirs + [output / "records"]:
        if folder.is_dir():
            for p in folder.rglob("*"):
                if p.is_file() and p.suffix.lower() == ".at2":
                    files[p.name.upper()].append(p)
    destination = output / "records"
    destination.mkdir(exist_ok=True)
    verified = []
    for r in selection["records"]:
        # Selection identity stays fixed; no replacement on failed checks.
        matches = files.get(r["file"].upper(), [])
        for k in ("sha256", "npts", "dt_s", "duration_s", "pga_component_g",
                  "scale_component_510gal", "effective_10pct_s", "d5_95_s",
                  "single_component_3pct_sa_scaled_g", "waveform_issues"):
            r.pop(k, None)
        if not matches:
            r["waveform_status"] = "pending_download"
            continue
        digests = {hashlib.sha256(p.read_bytes()).hexdigest() for p in matches}
        if len(digests) != 1:
            raise ValueError(f"Different AT2 versions share a filename: {r['file']}")
        source = matches[0]
        acc, dt = read_motion(source)
        peak = float(np.max(np.abs(acc)))
        if peak <= 0:
            raise ValueError(f"Zero PGA: {source}")
        hit = np.flatnonzero(np.abs(acc) >= .1 * peak)
        effective = float((hit[-1] - hit[0]) * dt)
        energy = np.r_[0, np.cumsum((acc[:-1] ** 2 + acc[1:] ** 2) * dt / 2)]
        t5, t95 = np.interp([.05 * energy[-1], .95 * energy[-1]], energy,
                            np.arange(len(acc)) * dt)
        scale = PGA_GAL / G_GAL / peak
        sa, _ = response_spectrum(acc, dt, periods, damping=.03)
        scaled = sa * scale
        issues = []
        if effective < MIN_DURATION:
            issues.append("effective_10pct_duration_below_5Tmax")
        if not .5 <= scale <= 5:
            issues.append("actual_component_scale_outside_0.5_to_5")
        r.update(sha256=next(iter(digests)), npts=len(acc), dt_s=dt,
                 duration_s=float((len(acc) - 1) * dt), pga_component_g=peak,
                 scale_component_510gal=scale, effective_10pct_s=effective,
                 d5_95_s=float(t95 - t5), single_component_3pct_sa_scaled_g=scaled.tolist(),
                 waveform_status="review_required" if issues else "available_basic_checks_passed",
                 waveform_issues=issues)
        if source.resolve() != (destination / r["file"]).resolve():
            shutil.copy2(source, destination / r["file"])
        assert abs(float(np.max(np.abs(acc * scale))) * G_GAL - PGA_GAL) < 1e-8
        verified.append(r)
    counts = Counter(r["waveform_status"] for r in selection["records"])
    selection["waveform_checks"] = dict(counts)
    selection["waveform_spectrum_periods_s"] = periods.tolist()
    selection["available_subset_note"] = "A subset mean cannot stand for the 40-record mean"
    if counts.get("available_basic_checks_passed", 0) == 40:
        ratio = np.mean([r["single_component_3pct_sa_scaled_g"] for r in verified], axis=0) / target
        selection["full_suite_3pct_mean_ratio_min"] = float(ratio.min())
        selection["full_suite_3pct_mean_ratio_max"] = float(ratio.max())
        selection["status"] = "all_waveforms_available_pending_final_suite_acceptance"
    else:
        selection["status"] = "preselected_pending_all_waveform_checks"
    dump(output / "selection.json", selection)
    (output / "peer_rsn_pending.txt").write_text(
        ",".join(str(r["rsn"]) for r in selection["records"]
                 if r["waveform_status"] == "pending_download") + "\n", encoding="utf-8")
    write_tables_and_readme(output, selection)
    print("Waveforms:", dict(counts))


def write_tables_and_readme(output, selection):
    rows = selection["records"]
    fields = {"rsn": "RSN", "event": "地震", "year": "年份", "station": "台站", "magnitude_mw": "Mw",
              "vs30_mps": "Vs30(m/s)", "rrup_km": "Rrup(km)", "component": "选用分量", "file": "AT2文件",
              "lowest_usable_hz": "最低可用频率(Hz)", "longest_usable_s": "最大可用周期(s)",
              "pga_rotd50_g": "RotD50_PGA(g)_仅预筛", "scale_rotd50_proxy": "RotD50调幅倍数_仅预筛",
              "proxy_log_mse": "5%RotD50对数MSE_仅预筛", "waveform_status": "波形复核状态",
              "pga_component_g": "实际分量PGA(g)", "scale_component_510gal": "实际分量510gal调幅倍数",
              "duration_s": "完整记录时长(s)", "effective_10pct_s": "10%PGA有效持时(s)",
              "d5_95_s": "D5-95(s)", "source_row": "官方表行号"}
    with (output / "selected_40.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(fields.values())
        labels = {"pending_download": "待下载", "review_required": "已有波形（需复核）",
                  "available_basic_checks_passed": "已有波形（基础检查通过）"}
        writer.writerows([labels.get(r.get(k), r.get(k)) if k == "waveform_status"
                          else r.get(k) for k in fields] for r in rows)
    c = selection["checks"]
    w = selection["waveform_checks"]
    table = "\n".join(f"| {r['rsn']} | {r['event']} | {r['station']} | {r['magnitude_mw']:.2f} | {r['vs30_mps']:.1f} | {r['rrup_km']:.2f} | {r['component']} | {'已有' if r['waveform_status'] != 'pending_download' else '待下载'} |" for r in rows)
    notes = f"""# PEER罕遇地震动预选40条

已从官方21540条记录中预选40个不同RSN，来自{c['event_count']}次地震、{c['event_family_count']}个事件/序列组。每个事件/序列最多2条，每个事件-台站最多1条；不是40次独立地震。它们均为天然记录，不另加人工波。

## 本次采用的研究条件

- 沿用项目八度(0.30g)、Ⅱ类场地代理、第二组、3%结构阻尼；罕遇工况PGA=510 gal，alpha_max=1.20、Tg=0.45 s，g=981.6 gal。
- Mw 6.0–8.0，Rrup 10–100 km，250≤Vs30≤500 m/s。Vs30范围是场地代理，不能据此证明中国规范Ⅱ类场地；未提供场址危险性反演/解聚结果，本次不是针对具体场址的危险性一致选波。
- 所选分量及RotD50平均分量的最低可用频率≤1/5.094 Hz，覆盖0.2276–5.094 s。表中频带来自官方处理版本，下载文件若为其他版本需重新核对。
- 原五条天然波及其分量全部保留：3994、5780、1762、6961、1118。其余35条固定选H1，避免按分量谱拟合结果择优；不把同一RSN的两个水平分量当成两条独立记录。
- RotD50原PGA对应的510 gal缩放倍数限制0.5–5.0，是本次预筛研究条件，不是规范硬性限值。实际所选分量PGA不同，正式调幅必须按分量峰值重新计算。

## 反应谱预筛与当前状态

官方Flatfile提供的是**5%阻尼RotD50谱**。本次只用它与同为5%阻尼的中国规范目标谱做预筛，最小化40条个体对数MSE之和，并约束预筛平均谱在目标谱0.8–1.2倍内。161个对数周期加现有四个不同T1点参与约束，2001点加密插值检查平均谱比值为{c['proxy_mean_ratio_min']:.4f}–{c['proxy_mean_ratio_max']:.4f}。该结果不能当作3%阻尼单分量波组已通过检查。

![5%RotD50预筛图](proxy_5pct_rotd50.png)

本地已有并复核{40-w.get('pending_download', 0)}条所选AT2，待下载{w.get('pending_download', 0)}条；已有记录的数值、步长和全时长保持原样，文件复制到records/。已有记录的3%绝对加速度谱、实际PGA、510 gal缩放倍数、10%PGA有效持时及D5–95写入selection.json/selected_40.csv。缺失值保留为空，没有补成0。

**当前为预选清单，尚未得到完整40条的3%单分量平均谱。** 波形齐全后需复核实际调幅倍数、有效持时≥{MIN_DURATION:.3f} s、3%单分量平均谱；不合格记录需替换并重新检查整组。还需根据研究目的检查脉冲、基线/速度位移漂移及结构弹性基底剪力。本次未启动40×5=200个结构工况。

## 下载与复核

1. PEER登录后，进入NGA-West2检索，将peer_rsn_pending.txt中的逗号分隔RSN输入RSN(s)，只下载当前缺失的{w.get('pending_download', 0)}个RSN；peer_rsn_40.txt保留完整40条清单。PEER下载的是未调幅、未旋转记录，网站的缩放系数不写入AT2。
2. 一个RSN通常包含H1/H2/竖向分量，仅采用component_filenames_40.txt列出的40个水平文件；其他分量不额外计入40条。
3. 下载解压后，在项目根目录运行 `python "3.select waves/PY/select_peer_rare_suite.py" verify --motion-dir "解压目录"`。该步骤只补入/复核波形，不改变已选RSN，不启动OpenSees。
4. 全部复核后再创建510 gal的200工况批次；九层支撑滞回绘图沿用当前程序。

2026-11-10访问PEER选波入口时，网页显示“Sign In is currently closed”，登录仅在太平洋时间工作日8:00–20:00开放。新波形未下载，不能把本清单表述为40条波形已经就绪。

## 清单

| RSN | 地震 | 台站 | Mw | Vs30(m/s) | Rrup(km) | 分量 | AT2 |
|---:|---|---|---:|---:|---:|---|---|
{table}

## 来源与复现

- [PEER官方Flatfile发布页]({SOURCE_URL})；[Part1原始压缩包](https://apps.peer.berkeley.edu/publications/ngawest2_files/Updated_NGA_West2_flatfiles_part1.zip)。工作表ROTD50_d050，表中保留原行号。
- 官方工作簿SHA-256：`{SOURCE_SHA256}`，与此前官方ZIP成员字节数/CRC32核验记录一致。
- [PEER下载/检索帮助](https://ngawest2.berkeley.edu/site/help)；[登录入口](https://ngawest2.berkeley.edu/members/sign_in)。
- [中国规范5.1.4–5.1.5](https://gf.cabr-fire.com/article-15665.htm)，目标谱计算复用plot_selected_spectra.py。
- 筛选代码：3.select waves/PY/select_peer_rare_suite.py。extract阶段只读官方工作簿，select阶段用SciPy/HiGHS整数优化（相对gap={c['solver_relative_gap']:.4%}），verify阶段逐条读取原AT2计算3%谱。
"""
    (output / "选波说明.md").write_text(notes, encoding="utf-8")
    from view_selection import write_view
    write_view(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("extract", "select", "verify"))
    parser.add_argument("--flatfile", type=Path, default=DEFAULT_FLATFILE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--motion-dir", type=Path, action="append", default=[])
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.stage == "extract":
        extract(args.flatfile, args.output)
    elif args.stage == "select":
        select(args.output)
    else:
        verify_available(args.output, [ROOT / "waves", *args.motion_dir])


if __name__ == "__main__":
    main()
