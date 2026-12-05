"""读取单条 AT2，计算并绘制加速度时程及 PSA 反应谱。

直接运行使用下方参数，图片默认保存到本目录的 output/。
也可通过命令行指定记录、目标 PGA、调幅系数、阻尼比和输出图片路径。
response_spectrum 返回 (Sa, PSA)，绘图及设计谱比较使用 PSA，单位与输入一致。
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from numba import njit

import code_spectrum as code_spec

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "2.multy-layer model/PY"))
from toolkit.results import read_motion

# ================== 参数 ==================
RECORD = "waves/RSN1118_KOBE_TDO000.AT2"
SCALE_FACTOR = 1.0
TARGET_PGA_GAL = 620.0  # 目标 PGA（gal）；None 表示使用 SCALE_FACTOR。
GRAVITY_GAL = 981.6     # 1 g = 981.6 gal，与多层模型 g=9816 mm/s² 一致。
DAMPING = code_spec.ZAT
MAX_PERIOD = 6.0
PERIOD_STEP = 0.01
# ==========================================


def _resolve_record_path(path: str | Path) -> Path:
    """优先使用当前目录中的路径，其次按项目根目录解析。"""
    file_path = Path(path).expanduser()
    if not file_path.is_absolute() and not file_path.exists():
        file_path = ROOT / file_path
    return file_path.resolve()


def read_at2_record(path: str | Path) -> tuple[np.ndarray, float]:
    """读取原始 AT2 的加速度 (g) 与采样间隔 (s)，共用模型的数据校验。"""
    return read_motion(_resolve_record_path(path))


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


def response_spectrum(acceleration, dt, periods, damping=DAMPING, max_step=0.005):
    """返回 (Sa, PSA)，单位与输入加速度一致；dt、periods 的单位为秒。

    Sa 为最大绝对加速度，PSA = (2*pi/T)**2 * max(abs(u))；T=0 时均取 PGA。
    对输入作分段线性处理，使用时间子步并计入记录结束后的自由振动。
    与设计谱比较时取第二个返回值 PSA，并显式传入相同阻尼比。
    """
    acceleration = np.asarray(acceleration, dtype=float)
    periods = np.asarray(periods, dtype=float)
    if (acceleration.ndim != 1 or len(acceleration) < 2 or not np.isfinite(acceleration).all()
            or periods.ndim != 1 or len(periods) == 0 or not np.isfinite(periods).all()
            or np.any(periods < 0) or not np.isfinite(dt) or dt <= 0
            or not 0 < damping < 1 or not np.isfinite(max_step) or max_step <= 0):
        raise ValueError("Invalid response-spectrum input")
    return _response_kernel(acceleration, dt, periods, damping, max_step)


def scale_acceleration(
    acceleration,
    *,
    scale_factor: float = SCALE_FACTOR,
    target_pga_gal: float | None = TARGET_PGA_GAL,
) -> tuple[np.ndarray, float]:
    """目标 PGA 优先；为 None 时使用倍率。返回以 g 为单位的记录和实际倍率。"""
    acceleration = np.asarray(acceleration, dtype=float)
    if not np.isfinite(scale_factor) or scale_factor <= 0:
        raise ValueError("调幅系数必须为有限正数。")
    if target_pga_gal is not None:
        if not np.isfinite(target_pga_gal) or target_pga_gal <= 0:
            raise ValueError("目标 PGA 必须为有限正数，单位 gal。")
        peak = float(np.max(np.abs(acceleration)))
        if peak == 0:
            raise ValueError("零加速度记录不能调幅到指定 PGA。")
        scale_factor = target_pga_gal / (peak * GRAVITY_GAL)
    return acceleration * scale_factor, scale_factor


def make_periods(max_period=MAX_PERIOD, period_step=PERIOD_STEP, extra_periods=()):
    """比较谱共用的周期网格，包含规范谱分段点及指定的框架周期。"""
    if not np.isfinite(max_period) or not 0 < max_period <= 6:
        raise ValueError("最大周期必须在 (0, 6] s 内。")
    if not np.isfinite(period_step) or period_step <= 0:
        raise ValueError("周期步长必须为有限正数。")
    periods = np.r_[np.arange(0, max_period, period_step), max_period,
                    0.1, code_spec.T_G, 5 * code_spec.T_G, extra_periods]
    return np.unique(periods[(periods >= 0) & (periods <= max_period)])


def plot_spectrum(
    file_path: str | Path = RECORD,
    *,
    scale_factor: float = SCALE_FACTOR,
    target_pga_gal: float | None = TARGET_PGA_GAL,
    damping: float = DAMPING,
    max_period: float = MAX_PERIOD,
    period_step: float = PERIOD_STEP,
    output: str | Path | None = None,
    time_history: bool = True,
) -> Path:
    """绘制单条记录；time_history=False 时仅比较谱，并导出同名 CSV。"""
    for name, value in (("调幅系数", scale_factor), ("最大周期", max_period), ("周期步长", period_step)):
        if not np.isfinite(value) or value <= 0:
            raise ValueError(f"{name}必须为有限正数。")
    path = _resolve_record_path(file_path)
    acceleration, dt = read_at2_record(path)
    acceleration, scale_factor = scale_acceleration(
        acceleration, scale_factor=scale_factor, target_pga_gal=target_pga_gal)
    pga_g = float(np.max(np.abs(acceleration)))
    periods = (np.r_[np.arange(0, max_period, period_step), max_period] if time_history
               else make_periods(max_period, period_step))
    _, psa = response_spectrum(acceleration, dt, periods, damping)
    design = code_spec.design_response_spectrum(
        periods, Tg=code_spec.T_G, zeta=damping, alpha_max=code_spec.ALPHA_MAX)

    if time_history:
        fig, (motion_ax, ax) = plt.subplots(2, 1, figsize=(10, 8))
        time = np.arange(acceleration.size) * dt
        motion_ax.plot(time, acceleration, "k-", linewidth=0.8)
        motion_ax.set(title=f"Ground Motion Time History: {path.name}",
                      xlabel="Time (s)", ylabel="Acceleration (g)", xlim=(0, time[-1]))
        motion_ax.text(0.98, 0.98,
                       f"SF={scale_factor:.6g}; PGA={pga_g * GRAVITY_GAL:g} gal ({pga_g:.4g} g)",
                       transform=motion_ax.transAxes, ha="right", va="top")
        motion_ax.grid(True, linestyle="--", alpha=0.3)
        title = (f"PSA and Design Spectrum (damping={damping:.1%})\n"
                 f"Tg={code_spec.T_G:.2f} s, alpha_max={code_spec.ALPHA_MAX:g}")
    else:
        fig, ax = plt.subplots(figsize=(10, 6))
        title = (f"Response Spectrum Comparison: {Path(file_path).name}\n"
                 f"PGA={pga_g * GRAVITY_GAL:g} gal, SF={scale_factor:.6g}, ξ={damping:.1%}, Tg={code_spec.T_G:.2f} s")
    ax.plot(periods, psa, color="#4477aa", linewidth=1.2, label="Ground-motion PSA")
    ax.plot(periods, design, "k--" if time_history else "k-",
            linewidth=1.8 if time_history else 2.2, label="Design spectrum")
    ax.set(title=title, xlabel="Period T (s)", ylabel="PSA (g)", xlim=(0, max_period), ylim=(0, None))
    ax.grid(True, linestyle="--", alpha=0.3 if time_history else 0.4)
    ax.legend()
    fig.tight_layout()

    filename = f"{path.stem}_spectrum.png" if time_history else "combined_spectrum.png"
    destination = Path(output).expanduser().resolve() if output is not None else code_spec.OUTPUT_DIR / filename
    destination.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destination, dpi=300)
    plt.close(fig)
    if not time_history:
        np.savetxt(destination.with_suffix(".csv"), np.column_stack((periods, psa, design)),
                   delimiter=",", header="T_s,record_PSA_g,design_PSA_g", comments="", encoding="utf-8-sig")
    print(f"Saved response spectrum: {destination}")
    return destination


def main(argv=None, *, time_history=True, output=None, damping=DAMPING,
         max_period=MAX_PERIOD, period_step=PERIOD_STEP) -> int:
    parser = argparse.ArgumentParser(description="绘制单条 AT2 的时程及 PSA，或仅比较 PSA 与规范谱")
    parser.add_argument("record", nargs="?", default=RECORD, help="AT2 文件路径")
    scaling = parser.add_mutually_exclusive_group()
    scaling.add_argument("--scale-factor", type=float, help="使用倍率调幅，覆盖参数区的目标 PGA")
    scaling.add_argument("--pga-gal", "--gal", type=float, default=TARGET_PGA_GAL, help="目标 PGA，单位 gal")
    parser.add_argument("--damping", type=float, default=damping, help="阻尼比，例如 0.05")
    parser.add_argument("--max-period", type=float, default=max_period, help="最大周期 (s)")
    parser.add_argument("--period-step", type=float, default=period_step, help="周期步长 (s)")
    parser.add_argument("--output", type=Path, default=output, help="输出图片路径，默认保存到脚本目录的 output/")
    args = parser.parse_args(argv)
    try:
        plot_spectrum(args.record,
                      scale_factor=SCALE_FACTOR if args.scale_factor is None else args.scale_factor,
                      target_pga_gal=args.pga_gal if args.scale_factor is None else None, damping=args.damping,
                      max_period=args.max_period, period_step=args.period_step,
                      output=args.output, time_history=time_history)
    except (OSError, ValueError) as exc:
        if time_history:
            parser.error(str(exc))
        print(f"处理失败：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
