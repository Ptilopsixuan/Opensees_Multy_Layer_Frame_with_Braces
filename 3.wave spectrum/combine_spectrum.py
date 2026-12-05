"""单条地震动 PSA 与规范谱对比入口；默认在 output/ 保存图片和同名 CSV。"""
from pathlib import Path

import code_spectrum as code_spec
from spectrum import (RECORD, SCALE_FACTOR, TARGET_PGA_GAL, make_periods,
                      plot_spectrum, main as spectrum_main)

# ================== 参数 ==================
OUTPUT = code_spec.OUTPUT_DIR / "combined_spectrum.png"
MAX_PERIOD = 6.0
PERIOD_STEP = 0.01
DAMPING = code_spec.ZAT
# ==========================================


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
    return plot_spectrum(record, output=output, scale_factor=scale_factor,
                         target_pga_gal=target_pga_gal, damping=damping,
                         max_period=max_period, period_step=period_step, time_history=False)


def main(argv=None) -> int:
    return spectrum_main(argv, time_history=False, output=OUTPUT, damping=DAMPING,
                         max_period=MAX_PERIOD, period_step=PERIOD_STEP)


if __name__ == "__main__":
    raise SystemExit(main())
