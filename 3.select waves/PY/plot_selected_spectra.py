"""Plot the selected 5+2 records against the Chinese 8-degree (0.30g) spectrum."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from numba import njit
import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "2.multy-layer model/PY"))
from results import read_motion


ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "2.multy-layer model"
SELECTION_DIR = ROOT / "3.select waves"
LEVELS = {110: ("多遇地震", 0.24, 0.40),
          300: ("设防地震", 0.68, 0.40),
          510: ("罕遇地震", 1.20, 0.45)}
SELECTION_BAND = (0.2276, 5.094)
SOURCES = ("https://gf.cabr-fire.com/article-15665.htm",
           "https://gf.cabr-fire.com/article-15596.htm")


def code_spectrum(periods, alpha_max: float, tg: float, damping: float = 0.03):
    """GB/T 50011, 5.1.4-5.1.5: alpha(T) = Sa(T)/g, including damping correction."""
    periods = np.asarray(periods, dtype=float)
    if not np.isfinite(periods).all() or np.any((periods < 0) | (periods > 6)):
        raise ValueError("The code spectrum is defined here only for 0 <= T <= 6 s")
    if not (np.isfinite(alpha_max) and alpha_max > 0 and 0.1 <= tg <= 1.2
            and 0.02 <= damping <= 0.30):
        raise ValueError("Invalid code-spectrum parameters")
    gamma = 0.9 + (0.05-damping)/(0.3+6*damping)
    eta1 = max(0.0, 0.02+(0.05-damping)/(4+32*damping))
    eta2 = max(0.55, 1+(0.05-damping)/(0.08+1.6*damping))
    values = np.empty_like(periods)
    rising = periods < 0.1
    plateau = (periods >= 0.1) & (periods <= tg)
    curved = (periods > tg) & (periods <= 5*tg)
    straight = periods > 5*tg
    values[rising] = alpha_max*(0.45+(eta2-0.45)*periods[rising]/0.1)
    values[plateau] = alpha_max*eta2
    values[curved] = alpha_max*eta2*(tg/periods[curved])**gamma
    values[straight] = alpha_max*(eta2*0.2**gamma-eta1*(periods[straight]-5*tg))
    return values


@njit(cache=True)
def _response_kernel(acceleration, dt, periods, damping, max_step):
    sa = np.empty(len(periods))
    psa = np.empty(len(periods))
    pga = np.max(np.abs(acceleration))
    # Continue the unloaded oscillator to capture peaks after the last sample.
    count = len(acceleration) + int(math.ceil(2*np.max(periods)/dt))
    for j in range(len(periods)):
        period = periods[j]
        if period == 0:
            sa[j] = psa[j] = pga  # rigid-body limit
            continue
        subdivisions = max(1, int(math.ceil(dt/min(max_step, period/40))))
        h = dt/subdivisions
        w = 2*math.pi/period
        wd = w*math.sqrt(1-damping*damping)
        decay = math.exp(-damping*w*h)
        c, s = math.cos(wd*h), math.sin(wd*h)
        p00 = decay*(c+damping*w/wd*s)
        p01 = decay*s/wd
        p10 = -w*w*p01
        p11 = decay*(c-damping*w/wd*s)
        i0u = 2*damping/w*p01-(1-p11)/(w*w)
        i0v = -p01
        q1u = -2*damping/w*i0u/h-(i0v/h+1)/(w*w)
        q1v = i0u/h
        q0u, q0v = i0u-q1u, i0v-q1v
        u = v = maximum_a = maximum_u = 0.0
        for i in range(1, count):
            start = acceleration[i-1] if i-1 < len(acceleration) else 0.0
            end = acceleration[i] if i < len(acceleration) else 0.0
            for k in range(subdivisions):
                a0 = start+(end-start)*k/subdivisions
                a1 = start+(end-start)*(k+1)/subdivisions
                un = p00*u+p01*v+q0u*a0+q1u*a1
                vn = p10*u+p11*v+q0v*a0+q1v*a1
                u, v = un, vn
                maximum_a = max(maximum_a, abs(-w*w*u-2*damping*w*v))
                maximum_u = max(maximum_u, abs(u))
        sa[j], psa[j] = maximum_a, w*w*maximum_u
    return sa, psa


def response_spectrum(acceleration, dt, periods, damping=0.03, max_step=0.005):
    """Exact state transitions for piecewise-linear input; Sa is absolute acceleration.

    Units follow the input acceleration. PSA is returned separately and never
    substituted for the absolute-acceleration spectrum in the comparison plots.
    """
    acceleration = np.asarray(acceleration, dtype=float)
    periods = np.asarray(periods, dtype=float)
    if (acceleration.ndim != 1 or len(acceleration) < 2 or not np.isfinite(acceleration).all()
            or periods.ndim != 1 or len(periods) == 0 or not np.isfinite(periods).all()
            or np.any(periods < 0) or not np.isfinite(dt) or dt <= 0
            or not 0 < damping < 1 or not np.isfinite(max_step) or max_step <= 0):
        raise ValueError("Invalid response-spectrum input")
    return _response_kernel(acceleration, dt, periods, damping, max_step)


def current_periods():
    """Use saved gravity-stage eigenvalues from the actual 105-case batch."""
    groups = {}
    for brace in ("brb", "csc", "tsc", "lpsc", "bflp"):
        candidates = [MODEL/"output/01_Kobe三水准/data/cases/110gal"/brace/"RSN1118_KOBE_TDO000/status.csv",
                      MODEL/"output/_历史结果/selected_7wave_105/110gal"/brace/"RSN1118_KOBE_TDO000/status.csv",
                      MODEL/"output/selected_7wave_105/110gal"/brace/"RSN1118_KOBE_TDO000/status.csv"]
        path = next((p for p in candidates if p.exists()), None)
        if path is None:
            continue
        with path.open(encoding="utf-8-sig", newline="") as stream:
            status = {row["key"]: row["value"] for row in csv.DictReader(stream)}
        period = 2*math.pi/math.sqrt(float(status["eigenvalue_gravity_1"]))
        groups.setdefault(round(period, 8), []).append(brace.upper())
    return [(period, "/".join(names)) for period, names in sorted(groups.items())]


def style_plot(ax, periods, curves, target, mean, level, markers, compact=False):
    ax.plot(periods, curves.T, color="0.68", linewidth=0.75, alpha=0.65, zorder=1)
    ax.plot(periods, target, color="#244b9b", linewidth=2.4, zorder=4)
    ax.plot(periods, mean, color="#ae1d35", linewidth=2.2, zorder=5)
    ceiling = 1.08*max(float(curves.max()), float(target.max()))
    ax.set(xlim=(0, 6), ylim=(0, ceiling), xlabel="$T$ (s)", ylabel="$S_a$ (g)",
           title=f"{LEVELS[level][0]}  |  PGA = {level:g} gal")
    ax.grid(axis="y", alpha=0.12, linewidth=0.6)
    ax.tick_params(direction="in", top=True, right=True)
    for i, (period, label) in enumerate(markers):
        height = 0.56 if i % 2 == 0 else 0.74
        ax.axvline(period, ymin=0, ymax=height-0.015, color="0.2", linewidth=0.9,
                   linestyle=(0, (5, 4)), zorder=2)
        ax.text(period, height, f"{label}\n$T_1$={period:.3f} s", ha="center", va="bottom",
                transform=ax.get_xaxis_transform(), fontsize=7 if compact else 9,
                bbox={"facecolor": "white", "alpha": 0.80, "edgecolor": "none", "pad": 1.5})
    handles = [Line2D([], [], color="0.68", linewidth=0.8),
               Line2D([], [], color="#244b9b", linewidth=2.4),
               Line2D([], [], color="#ae1d35", linewidth=2.2)]
    ax.legend(handles, ["单个地震动反应谱（7条）", "目标设计反应谱", "平均地震动反应谱"],
              loc="upper right", fontsize=7 if compact else 10,
              framealpha=0.95, edgecolor="0.4", fancybox=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=ROOT/"waves/selected_suite.json")
    parser.add_argument("--output", type=Path, default=SELECTION_DIR/"output/selected_response_spectra")
    parser.add_argument("--damping", type=float, default=0.03)
    args = parser.parse_args()
    if not 0.02 <= args.damping <= 0.30:
        parser.error("Code damping correction requires 0.02 <= damping <= 0.30")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    wave_root = args.manifest.resolve().parent
    for relative, digest in manifest["sha256"].items():
        if hashlib.sha256((wave_root/relative).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Selected motion changed: {relative}")
    # Retain the original selection grid as well as a dense full-range grid.
    original = np.geomspace(*SELECTION_BAND, 161)
    periods = np.unique(np.concatenate(([0.0], np.arange(2, 601)/100, original,
                                       [0.1, 0.4, 0.45, 2.0, 2.25, 1.138, 1.429, 1.927, 2.547])))
    periods[periods < 1e-12] = 0
    gravity = 981.6  # gal, identical to the saved batch's g=9816 mm/s^2
    results, raw, input_rows = [], {}, []
    for level in manifest["levels"]:
        pga = float(level["pga_gal"])
        if pga not in LEVELS or len(level["waves"]) != 7:
            raise ValueError("Expected the saved three-level, seven-record suite")
        curves, pseudo = [], []
        for relative in level["waves"]:
            if relative not in raw:
                acceleration, dt = read_motion(wave_root/relative)
                sa, psa = response_spectrum(acceleration, dt, periods, args.damping)
                raw[relative] = sa, psa, float(np.max(np.abs(acceleration))), dt
            sa, psa, peak, dt = raw[relative]
            scale = pga/gravity/peak
            curves.append(sa*scale)
            pseudo.append(psa*scale)
            input_rows.append({"pga_gal": pga, "wave": relative, "source_dt_s": dt,
                               "amplitude_scale": scale, "actual_pga_gal": peak*scale*gravity,
                               "source_sha256": manifest["sha256"][relative]})
        curves, pseudo = np.asarray(curves), np.asarray(pseudo)
        _, alpha_max, tg = LEVELS[pga]
        target = code_spectrum(periods, alpha_max, tg, args.damping)
        mean = np.mean(curves, axis=0)
        band = (periods >= SELECTION_BAND[0]) & (periods <= SELECTION_BAND[1])
        ratio = mean/target
        results.append({"pga_gal": pga, "alpha_max": alpha_max, "tg_s": tg,
                        "curves": curves, "psa": pseudo, "target": target, "mean": mean,
                        "ratio": ratio, "mean_ratio_min": float(ratio[band].min()),
                        "mean_ratio_max": float(ratio[band].max()),
                        "maximum_mean_error": float(np.max(np.abs(ratio[band]-1))),
                        "waves": level["waves"]})
        print(f"Calculated seven-record spectra: {pga:g} gal", flush=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": ["Microsoft YaHei", "DejaVu Sans"],
                         "axes.unicode_minus": False, "font.size": 11,
                         "mathtext.fontset": "stix"})
    markers = current_periods()
    title = f"8度（0.30g） · Ⅱ类场地 · 第二组 · 阻尼比 {100*args.damping:g}%"
    fig, axes = plt.subplots(2, 3, figsize=(18, 9), layout="constrained",
                             gridspec_kw={"height_ratios": [2.3, 1]})
    for column, result in enumerate(results):
        pga = result["pga_gal"]
        arguments = (periods, result["curves"], result["target"], result["mean"], pga, markers)
        style_plot(axes[0, column], *arguments, compact=True)
        ratio_ax = axes[1, column]
        ratio_ax.axhspan(0.8, 1.2, color="#e8edf5")
        ratio_ax.axhline(1, color="#244b9b", linewidth=1)
        ratio_ax.plot(periods[band], result["ratio"][band], color="#ae1d35", linewidth=1.8)
        ratio_ax.set(xlim=SELECTION_BAND, ylim=(0.7, 1.3), xlabel="$T$ (s)",
                     ylabel="平均谱 / 规范谱",
                     title=f"原选波区间内最大偏差 {100*result['maximum_mean_error']:.2f}%")
        ratio_ax.grid(alpha=0.15)
        one, ax = plt.subplots(figsize=(10, 6.5), layout="constrained")
        style_plot(ax, *arguments)
        one.suptitle(title, fontsize=13)
        for extension in ("png", "svg"):
            one.savefig(output/f"{pga:g}gal_response_spectrum.{extension}", dpi=220)
        plt.close(one)
        columns = [periods, result["target"], result["mean"], result["ratio"],
                   *result["curves"], *result["psa"]]
        names = ["period_s", "code_sa_g", "seven_record_mean_sa_g", "mean_over_code",
                 *(Path(w).stem+"_sa_g" for w in result["waves"]),
                 *(Path(w).stem+"_psa_g" for w in result["waves"])]
        np.savetxt(output/f"{pga:g}gal_response_spectra.csv", np.column_stack(columns),
                   delimiter=",", header=",".join(names), comments="", fmt="%.12e")
    fig.suptitle(title+"\n5条天然波 + 2条人工波；灰线为逐条谱，蓝线为规范谱，红线为七条平均谱", fontsize=15)
    for extension in ("png", "svg"):
        fig.savefig(output/f"spectrum_comparison.{extension}", dpi=220)
    plt.close(fig)
    with (output/"scaled_input_manifest.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(input_rows[0]))
        writer.writeheader()
        writer.writerows(input_rows)
    metadata = {"standard": "GB/T 50011-2010 (2024)", "design_acceleration_g": 0.30,
                "site_class": "II", "earthquake_group": 2, "damping_ratio": args.damping,
                "gravity_gal": gravity, "spectrum_type": "absolute acceleration",
                "selection_band_s": SELECTION_BAND, "periods_s": periods.tolist(),
                "gravity_stage_periods_s": markers, "sources": SOURCES,
                "levels": [{k: v for k, v in r.items() if not isinstance(v, np.ndarray)} for r in results]}
    (output/"spectrum_metadata.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = ["# 所选地震动与中国规范反应谱", "", title, "",
             "![三水准总览](spectrum_comparison.png)", "",
             "| 输入PGA (gal) | αmax（阻尼修正前） | Tg (s) | 原选波区间内平均谱/规范谱 | 图片 | 数据 |",
             "| ---: | ---: | ---: | --- | --- | --- |"]
    for r in results:
        pga = r["pga_gal"]
        lines.append(f"| {pga:g} | {r['alpha_max']:.2f} | {r['tg_s']:.2f} | "
                     f"{r['mean_ratio_min']:.4f}～{r['mean_ratio_max']:.4f} | "
                     f"[PNG]({pga:g}gal_response_spectrum.png) · [SVG]({pga:g}gal_response_spectrum.svg) | "
                     f"[CSV]({pga:g}gal_response_spectra.csv) |")
    lines += ["", "灰线：逐条绝对加速度反应谱；蓝线：规范地震影响系数α(T)=Sa/g；红线：七条谱的逐周期算术平均。",
              "采用精确分段线性激励状态转移积分，最大积分步长0.005 s，且每周期不少于40步；记录结束后续算12 s自由振动捕捉峰值。",
              "图中展示0～6 s；偏差统计仅针对原选波核验区间0.2276～5.094 s。伪加速度谱独立存于CSV的psa_g列，未与绝对加速度谱混用。",
              "黑色虚线使用本批实际模型重力平衡后的第一阶周期；CSC与TSC周期相同，合并标注。",
              "300 gal沿用本批调幅设置；按模型g=981.6 gal，严格0.30g为294.48 gal。规范目标谱采用αmax=0.68，未按300/294.48额外放大。",
              "", "规范依据：GB/T 50011-2010（2024年版）5.1.4、5.1.5及3.10.3条；罕遇地震Tg增加0.05 s。",
              *[f"- {source}" for source in SOURCES], ""]
    (output/"README.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Saved: {output/'spectrum_comparison.png'}", flush=True)


if __name__ == "__main__":
    main()
