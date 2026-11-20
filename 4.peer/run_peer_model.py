"""调用现有多层框架模型，按 PEER CSV 的 H1 和最终系数进行时程分析。

使用前先检查下面的参数。只有直接运行本文件才会启动模型。
原始 AT2 和 Scale Factor 分别传给模型，系数由模型施加一次。
分析结束自动生成中位数总览、五类支撑的所有记录/中位值/84%包络图和周期文件。
只给已有结果补这六张图及周期文件：python run_peer_model.py --statistics-only。
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from read_peer_waves import ROOT, SEARCH_RESULTS, WAVE_DIR, read_h1_waves

# ================== 参数 ==================
MODEL_PY = ROOT / "2.multy-layer model" / "PY"
OPENSEES = ROOT / "OpenSeesChuckv2.exe"
OUTPUT = Path(__file__).resolve().parent / "output" / "UnscaledAccRecord13458"
BRACES = ("brb", "csc", "tsc", "lpsc", "bflp")
JOBS = 15
ANALYSIS_DT = 0.002  # 基础积分步长，秒。
FREE_TIME = 30.0    # 记录结束后的自由振动时间，秒。
PARAMETERS: Path | None = None  # None：采用模型现有的 TCL/0.parameters.tcl。
OPEN_REPORT = False
# ==========================================


def main(argv=None) -> int:
    if not (MODEL_PY / "toolkit" / "runner" / "suites.py").is_file():
        raise FileNotFoundError(f"找不到多层框架模型入口：{MODEL_PY}")
    sys.path.insert(0, str(MODEL_PY))
    from toolkit.console import configure_console                       # type: ignore
    from toolkit.runner.suites import SuiteSettings, main as run_suite  # type: ignore

    configure_console()
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--statistics-only', action='store_true')
    parser.add_argument('--output', type=Path, default=OUTPUT)
    options, remaining = parser.parse_known_args(argv)
    if options.statistics_only:
        if remaining:
            parser.error('--statistics-only 只接受 --output，不启动结构分析')
        from toolkit.reporting.statistics import refresh_statistics
        return refresh_statistics(options.output)
    # 先由第一个文件读取并核对 H1、采样信息和最终放大系数。
    records = read_h1_waves(SEARCH_RESULTS, WAVE_DIR)
    print(f"已核对 {len(records)} 条 H1；计划 {len(records) * len(BRACES)} 个结构工况。")

    # 复用模型的 PEER 接口，保持输入快照、结果复用及报告流程。
    # 模型读取同一份原始 AT2 和 CSV；不传入提前调幅后的数组，也不按固定 PGA 再归一化。
    settings = SuiteSettings(mode="waves", peer_csv=SEARCH_RESULTS, wave_dir=WAVE_DIR,
                             jobs=JOBS, open_report=OPEN_REPORT)
    arguments = [
        "--braces", *BRACES,
        "--analysis-dt", str(ANALYSIS_DT),
        "--free-time", str(FREE_TIME),
        "--opensees", str(OPENSEES),
        "--output", str(options.output),
    ]
    if PARAMETERS is not None:
        arguments += ["--parameters", str(PARAMETERS)]
    arguments += remaining
    return run_suite(settings, arguments)


if __name__ == "__main__":
    raise SystemExit(main())
