"""专项工具：支持建模检查、原倍率及逐层导图等旧接口。

日常使用 run_kobe.py 或 run_waves.py，生成整理后的可视化报告。
此入口保留旧输出格式，供专项检查与回归测试使用。
"""
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from toolkit.runner.config import ROOT, RunDefaults, parse_arguments
from toolkit.runner.workflow import execute


# 专项工具的兼容默认值；日常设置位于 PY 下的三个入口中。
DEFAULTS = RunDefaults(
    braces=("brb", "csc", "tsc", "lpsc", "bflp"),
    waves=(ROOT / "waves" / "RSN1118_KOBE_TDO000.AT2",),
    pga_gal=(110.0, 300.0, 510.0),  # 地震动强度，单位 gal
    jobs=3,                       # 同时运行的 OpenSees 进程数
    process_retries=2,            # exe 访问冲突后，最多从零重试两次
    resume=True,                  # 输入一致且完整的结果直接复用；False 全部重算
    story=1,                      # 对比与兼容图片的关注层；逐层滞回图默认绘制所有楼层
)


def main(argv=None) -> int:
    plan = parse_arguments(DEFAULTS, argv)
    return execute(plan)


if __name__ == "__main__":
    raise SystemExit(main())
