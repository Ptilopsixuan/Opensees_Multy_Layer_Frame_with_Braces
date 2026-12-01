"""绘制 CSV 指定的 H1 调幅反应谱、算术平均谱及规范设计谱。

直接运行即可；在下面修改路径、周期范围和绘图参数。
设计谱使用 code_spectrum.py 的公式，所有反应谱使用相同阻尼比和周期网格。
"""

from pathlib import Path
import csv

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import code_spectrum as code_spec
from combine_spectrum import make_periods
from spectrum import read_at2_record, response_spectrum
from peer_records import load_suite

ROOT = Path(__file__).resolve().parents[1]

# ================== 参数 ==================
WAVE_DIR = ROOT / "waves" / "UnscaledAccRecord13458"
OUTPUT = Path(__file__).with_name("all_wave_spectra.png")
MAX_PERIOD = 6.0
PERIOD_STEP = 0.01
DAMPING = code_spec.ZAT
LINE_WIDTH = 0.65
LINE_ALPHA = 0.18
FRAME_PERIODS = (
    ("BFLP", 0.968),
    ("LPSC", 1.148),
    ("CSC/TSC", 1.518),
    ("BRB", 1.861),
    # ("BFLP", 1.1363326),
    # ("LPSC", 1.4267763),
    # ("CSC/TSC", 1.9248092),
    # ("BRB", 2.5445989),
)
# ==========================================


def plot_all_spectra(
    wave_dir: str | Path = WAVE_DIR,
    output_path: str | Path = OUTPUT,
    *,
    search_results: str | Path | None = None,
    max_period: float = MAX_PERIOD,
    period_step: float = PERIOD_STEP,
    damping: float = DAMPING,
) -> Path:
    """按最终 Scale Factor 调幅 H1，绘图并导出各谱的数值 CSV。"""
    directory = Path(wave_dir)
    report_path = Path(search_results) if search_results is not None else directory / "_SearchResults.csv"
    _, records = load_suite(report_path, directory)
    periods = make_periods(max_period, period_step, [t for _, t in FRAME_PERIODS])

    # 1. 只读取报告指定的 H1，使用最终 Scale Factor 调幅。
    spectra = []
    for index, record in enumerate(records, 1):
        acceleration, dt = read_at2_record(record["actual_path"])
        factor = record["scale_factor"]
        _, psa = response_spectrum(acceleration * factor, dt, periods, damping)
        spectra.append(psa)
        print(f"{index}/{len(records)}  {record['file']}  SF={factor:g}", flush=True)

    # 2. 相同周期网格可直接取算术平均，无须插值。
    spectra = np.asarray(spectra)
    mean_spectrum = spectra.mean(axis=0)
    design_spectrum = code_spec.design_response_spectrum(
        periods, Tg=code_spec.T_G, zeta=damping, alpha_max=code_spec.ALPHA_MAX,
    )

    # 3. 地震动谱用细透明线，平均谱和设计谱加粗。
    fig, ax = plt.subplots(figsize=(10, 6))
    for index, spectrum in enumerate(spectra):
        ax.plot(
            periods, spectrum, color="#4477aa", linewidth=LINE_WIDTH, alpha=LINE_ALPHA,
            label=f"Individual H1 spectra ({len(records)} records)" if index == 0 else None,
            zorder=1,
        )
    ax.plot(periods, mean_spectrum, color="#c43c39", linewidth=2.3,
            label="Arithmetic mean spectrum", zorder=3)
    ax.plot(periods, design_spectrum, "k-", linewidth=2.5,
            label="Design spectrum", zorder=4)

    # 框架第一阶周期；CSC 和 TSC 的周期相同。
    for index, (name, period) in enumerate(FRAME_PERIODS):
        if 0 < period <= max_period:
            ax.axvline(period, color="#666666", linestyle="--", linewidth=0.9, alpha=0.75)
            ax.annotate(
                f"{name}\nT={period:.3f} s",
                xy=(period, 0.99 if index % 2 == 0 else 0.93),
                xycoords=("data", "axes fraction"), xytext=(3, -5), textcoords="offset points",
                fontsize=9, color="#555555", ha="left", va="top",
            )

    peak = max(float(spectra.max()), float(design_spectrum.max()))
    ax.set(
        xlim=(0, max_period), ylim=(0, max(peak * 1.12, 1e-6)),
        xlabel="Period T (s)", ylabel="PSA (g)",
        title=(f"Scaled H1 Response Spectra, Mean and Design Spectrum\n"
               f"ξ={damping:.1%}, Tg={code_spec.T_G:.2f} s, αmax={code_spec.ALPHA_MAX:g}"),
    )
    ax.grid(axis="y", linestyle="--", linewidth=0.6, alpha=0.35)
    ax.legend(loc="upper right", framealpha=0.95)
    fig.tight_layout()

    destination = Path(output_path).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destination, dpi=300)
    plt.close(fig)
    with destination.with_suffix(".csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["T_s", "target_PSA_g", "arithmetic_mean_PSA_g"]
                        + [f"{record['file']}_scaled_PSA_g" for record in records])
        writer.writerows(np.column_stack((periods, design_spectrum, mean_spectrum, spectra.T)))
    print(f"Saved figure: {destination}")
    return destination


if __name__ == "__main__":
    plot_all_spectra()
