"""读取单条 AT2，计算并绘制加速度时程及 PSA 反应谱。

直接运行使用下方参数，也可通过命令行指定记录、目标 PGA、调幅系数和阻尼比。
response_spectrum 返回 (Sa, PSA)，绘图及设计谱比较使用 PSA，单位与输入一致。
"""
from __future__ import annotations

import argparse
import math
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from numba import njit

import code_spectrum as code_spec

ROOT = Path(__file__).resolve().parents[1]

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
    """读取 PEER/AT2，返回以 g 为单位的加速度及采样间隔 dt (s)。"""
    file_path = _resolve_record_path(path)
    text = file_path.read_text(encoding="utf-8-sig")
    lines = text.splitlines()

    header_idx = None
    for i, line in enumerate(lines):
        if "NPTS" in line.upper():
            header_idx = i
            break

    if header_idx is None:
        raise ValueError(f"{file_path}: 未找到 AT2 头信息，缺少 NPTS/DT。")

    # 例如：NPTS= 2000, DT= 0.01 SEC
    match = re.search(r"NPTS\s*=\s*(\d+)\s*,?\s*DT\s*=\s*([\d.EeDd+\-]+)", lines[header_idx], re.I)
    if not match:
        raise ValueError(f"{file_path}: 头信息格式不正确，无法解析 NPTS/DT。")

    if not any(re.search(r"UNITS\s+OF\s+G", line, re.I) for line in lines[:header_idx + 1]):
        raise ValueError(f"{file_path}: AT2 文件应包含 'UNITS OF G' 头信息。")

    npts = int(match.group(1))
    dt = float(match.group(2).replace("D", "E").replace("d", "e"))
    if npts < 2 or not np.isfinite(dt) or dt <= 0.0:
        raise ValueError(f"{file_path}: NPTS 至少为 2，DT 必须为有限正数。")

    values = []
    for line in lines[header_idx + 1:]:
        values.extend(part for part in line.replace("D", "E").replace("d", "e").split())

    arr = np.array(values, dtype=float)
    if arr.size != npts:
        raise ValueError(
            f"{file_path}: 期待 {npts} 个加速度值，实际读取到 {arr.size} 个。"
        )

    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{file_path}: 加速度数据中存在非有限值。")

    return arr, dt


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


def plot_spectrum(
    file_path: str | Path = RECORD,
    *,
    scale_factor: float = SCALE_FACTOR,
    target_pga_gal: float | None = TARGET_PGA_GAL,
    damping: float = DAMPING,
    max_period: float = MAX_PERIOD,
    period_step: float = PERIOD_STEP,
    output: str | Path | None = None,
) -> Path:
    """绘制调幅记录的时程、PSA 和相同阻尼比的规范谱；目标 PGA 优先。"""
    for name, value in (("调幅系数", scale_factor), ("最大周期", max_period), ("周期步长", period_step)):
        if not np.isfinite(value) or value <= 0:
            raise ValueError(f"{name}必须为有限正数。")
    path = _resolve_record_path(file_path)
    acceleration, dt = read_at2_record(path)
    acceleration, scale_factor = scale_acceleration(
        acceleration, scale_factor=scale_factor, target_pga_gal=target_pga_gal,
    )
    pga_g = float(np.max(np.abs(acceleration)))
    periods = np.r_[np.arange(0, max_period, period_step), max_period]
    _, psa = response_spectrum(acceleration, dt, periods, damping)
    design = code_spec.design_response_spectrum(
        periods, Tg=code_spec.T_G, zeta=damping, alpha_max=code_spec.ALPHA_MAX,
    )
    time = np.arange(acceleration.size) * dt

    fig, axes = plt.subplots(2, 1, figsize=(10, 8))
    axes[0].plot(time, acceleration, "k-", linewidth=0.8)
    axes[0].set(title=f"Ground Motion Time History: {path.name}",
                xlabel="Time (s)", ylabel="Acceleration (g)", xlim=(0, time[-1]))
    axes[0].text(0.98, 0.98,
                 f"SF={scale_factor:.6g}; PGA={pga_g * GRAVITY_GAL:g} gal ({pga_g:.4g} g)",
                 transform=axes[0].transAxes, ha="right", va="top")
    axes[1].plot(periods, psa, color="#4477aa", linewidth=1.2, label="Ground-motion PSA")
    axes[1].plot(periods, design, "k--", linewidth=1.8, label="Design spectrum")
    axes[1].set(title=(f"PSA and Design Spectrum (damping={damping:.1%})\n"
                       f"Tg={code_spec.T_G:.2f} s, alpha_max={code_spec.ALPHA_MAX:g}"),
                xlabel="Period T (s)", ylabel="PSA (g)", xlim=(0, max_period), ylim=(0, None))
    axes[1].legend()
    for ax in axes:
        ax.grid(True, linestyle="--", alpha=0.3)
    fig.tight_layout()

    destination = Path(output).expanduser().resolve() if output is not None else path.with_name(f"{path.stem}_spectrum.png")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destination, dpi=300)
    plt.close(fig)
    print(f"Saved response spectrum: {destination}")
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description="绘制单条 AT2 的时程和 PSA 反应谱")
    parser.add_argument("record", nargs="?", default=RECORD, help="AT2 文件路径")
    scaling = parser.add_mutually_exclusive_group()
    scaling.add_argument("--scale-factor", type=float, help="使用倍率调幅，覆盖参数区的目标 PGA")
    scaling.add_argument("--pga-gal", "--gal", type=float, default=TARGET_PGA_GAL,
                         help="目标 PGA，单位 gal；默认使用参数区设置")
    parser.add_argument("--damping", type=float, default=DAMPING, help="阻尼比，例如 0.05")
    parser.add_argument("--max-period", type=float, default=MAX_PERIOD, help="最大周期 (s)")
    parser.add_argument("--period-step", type=float, default=PERIOD_STEP, help="周期步长 (s)")
    parser.add_argument("--output", type=Path, default=None, help="输出图片路径")
    args = parser.parse_args()
    try:
        plot_spectrum(args.record,
                      scale_factor=SCALE_FACTOR if args.scale_factor is None else args.scale_factor,
                      target_pga_gal=args.pga_gal if args.scale_factor is None else None, damping=args.damping,
                      max_period=args.max_period, period_step=args.period_step, output=args.output)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
