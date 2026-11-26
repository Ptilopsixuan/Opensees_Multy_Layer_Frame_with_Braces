#!/usr/bin/env python3
"""比较单条 AT2 地震动的伪加速度反应谱（PSA）与规范设计谱。

两条曲线使用相同阻尼比，纵轴均为 g；地震动可按目标 PGA 或指定系数调幅。
直接运行使用 spectrum.py 中的 RECORD、TARGET_PGA_GAL、SCALE_FACTOR，输出图片及数值 CSV。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import code_spectrum as code_spec
from spectrum import (GRAVITY_GAL, RECORD, SCALE_FACTOR, TARGET_PGA_GAL,
                      read_at2_record, response_spectrum, scale_acceleration)


OUTPUT = Path(__file__).with_name("combined_spectrum.png")
MAX_PERIOD = 6.0
PERIOD_STEP = 0.01
DAMPING = code_spec.ZAT


def make_periods(max_period=MAX_PERIOD, period_step=PERIOD_STEP, extra_periods=()):
    """生成统一周期网格，并包含设计谱分段点和额外指定的周期。"""
    if not np.isfinite(max_period) or not 0 < max_period <= 6:
        raise ValueError("最大周期必须在 (0, 6] s 内。")
    if not np.isfinite(period_step) or period_step <= 0:
        raise ValueError("周期步长必须为有限正数。")
    periods = np.r_[np.arange(0, max_period, period_step), max_period,
                    0.1, code_spec.T_G, 5 * code_spec.T_G, extra_periods]
    return np.unique(periods[(periods >= 0) & (periods <= max_period)])


def plot_combined_spectrum(
    record: str | Path = RECORD,
    output: str | Path = OUTPUT,
    *,
    scale_factor: float = SCALE_FACTOR,
    target_pga_gal: float | None = TARGET_PGA_GAL,
    damping: float = DAMPING,
    max_period: float = MAX_PERIOD,
    period_step: float = PERIOD_STEP,
) -> Path:
    """绘制单条地震动 PSA 与相同阻尼比的规范设计谱。"""
    if not np.isfinite(scale_factor) or scale_factor <= 0:
        raise ValueError("放大系数必须为有限正数。")
    periods = make_periods(max_period, period_step)
    acceleration, dt = read_at2_record(record)
    acceleration, scale_factor = scale_acceleration(
        acceleration, scale_factor=scale_factor, target_pga_gal=target_pga_gal,
    )
    pga_gal = float(np.max(np.abs(acceleration))) * GRAVITY_GAL
    _, psa = response_spectrum(acceleration, dt, periods, damping)
    design = code_spec.design_response_spectrum(
        periods, Tg=code_spec.T_G, zeta=damping, alpha_max=code_spec.ALPHA_MAX,
    )

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(periods, psa, color="#4477aa", linewidth=1.2, label="Ground-motion PSA")
    ax.plot(periods, design, "k-", linewidth=2.2, label="Design spectrum")
    ax.set(
        title=(f"Response Spectrum Comparison: {Path(record).name}\n"
                f"PGA={pga_gal:g} gal, SF={scale_factor:.6g}, ξ={damping:.1%}, Tg={code_spec.T_G:.2f} s"),
        xlabel="Period T (s)", ylabel="PSA (g)", xlim=(0, max_period), ylim=(0, None),
    )
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.legend()

    output_path = Path(output).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(output_path, dpi=300)
    plt.close(fig)
    np.savetxt(
        output_path.with_suffix(".csv"), np.column_stack((periods, psa, design)),
        delimiter=",", header="T_s,record_PSA_g,design_PSA_g", comments="", encoding="utf-8-sig",
    )

    print(f"已保存组合图：{output_path}")
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="比较单条地震动 PSA 与规范设计谱")
    parser.add_argument("record", nargs="?", default=str(RECORD), help="AT2 地震记录路径，默认使用 spectrum.py 中的 RECORD")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="输出图片路径，同时保存数值 CSV")
    scaling = parser.add_mutually_exclusive_group()
    scaling.add_argument("--scale-factor", type=float, help="使用倍率调幅，覆盖参数区的目标 PGA")
    scaling.add_argument("--pga-gal", "--gal", type=float, default=TARGET_PGA_GAL,
                         help="目标 PGA，单位 gal；默认使用 spectrum.py 中的 TARGET_PGA_GAL")
    parser.add_argument("--damping", type=float, default=DAMPING, help="两条曲线共用的阻尼比")
    parser.add_argument("--max-period", type=float, default=MAX_PERIOD, help="最大周期 (s)")
    parser.add_argument("--period-step", type=float, default=PERIOD_STEP, help="周期步长 (s)")
    args = parser.parse_args()

    try:
        plot_combined_spectrum(
            args.record, args.output,
            scale_factor=SCALE_FACTOR if args.scale_factor is None else args.scale_factor,
            target_pga_gal=args.pga_gal if args.scale_factor is None else None, damping=args.damping,
            max_period=args.max_period, period_step=args.period_step,
        )
    except (OSError, ValueError) as exc:
        print(f"处理失败：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
