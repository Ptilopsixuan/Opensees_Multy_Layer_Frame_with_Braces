"""日常运行入口：修改下面的常用设置，再点击运行。

默认：Kobe 波 × 三档强度 × 五类支撑，共 15 个算例。
流程：核对已有结果 → 计算缺失算例 → 生成统计、图片和报告。
内部实现放在 runner/；结构与材料参数仍在 TCL/0.parameters.tcl。
"""
from runner.config import ROOT, RunDefaults, parse_arguments
from runner.workflow import execute


# ==================== 平时只需要看这里 ====================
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
