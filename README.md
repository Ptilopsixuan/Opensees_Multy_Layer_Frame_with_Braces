# 支撑框架分析

四个目录分别负责单层滞回、多层时程、反应谱和 PEER 专项分析。打开对应 Python 入口，修改顶部设置后运行；路径均按脚本位置定位。

| 目录 | 功能与入口 | 结果位置 |
| --- | --- | --- |
| [1.brace hysteresis](1.brace%20hysteresis/README.md) | `PY/run.py`：BRB、CSC、TSC、LPSC、BFLP 单层框架往复加载 | `1.brace hysteresis/output/` |
| [2.multy-layer model](2.multy-layer%20model/README.md) | `PY/run_kobe.py`、`run_waves.py`：九层框架时程；`plot_wave_time_history.py`：波形绘图 | `2.multy-layer model/output/` |
| `3.wave spectrum/` | `code_spectrum.py`：规范谱；`spectrum.py`：单条时程与谱；`combine_spectrum.py`：单条谱对比；`waves_spectrum.py`：H1 波组及平均谱 | `3.wave spectrum/output/` |
| [4.peer](4.peer/README.md) | `read_peer_waves.py`：记录预览；`run_peer_model.py`：PEER 时程与报告；`rerun_failed_bflp.py`：BFLP 局部重算 | `4.peer/output/` |
| `waves/` | 原始 AT2 地震动与 PEER 搜索 CSV，供上述入口读取 | 输入目录 |

## 运行与变参

需要 Windows、项目根目录的自定义 `OpenSeesChuckv2.exe`，以及安装了 NumPy、Matplotlib 的 Python；反应谱计算另需 Numba。求解器需支持 Ratchet、LPSCED 等当前模型使用的材料。

- 单层：在 `1.brace hysteresis/PY/run.py` 修改 `BRACES`、`YIELD_FORCE`、`OUTPUT_ROOT`、`MAKE_PLOTS`；该入口不解析命令行参数。
- 多层：在 `2.multy-layer model/PY/` 三个入口修改 `SETTINGS`；结构和分析参数在 `TCL/0.parameters.tcl`，也可通过参数覆盖文件变参。
- 反应谱：场地与规范参数在 `code_spectrum.py`；单条记录、PGA、阻尼和周期网格在 `spectrum.py`，波组路径与框架周期在 `waves_spectrum.py`。
- PEER：在 `4.peer/` 各入口顶部修改路径、支撑、并行数等；局部重算使用原结果快照，只调整基础积分步长。

Kobe 入口当前为 `levels=(620,)`，可改成 `(110, 300, 510)` 等任意所需强度；单档元组保留逗号。PEER 入口按 CSV 的 H1 和最终 **Scale Factor** 计算，原始加速度只调幅一次。统一 PGA 模式通过 `peer_csv=None` 或显式 `--gal` 选择。

从项目根目录启动的示例：

```powershell
python "1.brace hysteresis/PY/run.py"
python "2.multy-layer model/PY/run_kobe.py"
python "3.wave spectrum/spectrum.py"
python "4.peer/read_peer_waves.py"
```

日常查看各套结果中的 `查看结果.html`。多层入口将图片集中保存，原始响应、Tcl 快照、统计与日志进入 `data/`；输入一致的完整或已停止工况可复用。`--report-only` 整理已有结果，`--statistics-only` 仅补统计的用法见各目录说明。层间位移角停止限制为 10%。

## 维护与检查

多层求解、波形读取和后处理共用 `2.multy-layer model/PY/toolkit/`，模块职责见 [Python 说明](2.multy-layer%20model/PY/README.md)。单层和多层分别保留 2D、3D 建模实现；历史结果及归档保留在各自输出目录。

修改计算或后处理代码后，从项目根目录运行：

```powershell
python -m unittest discover -s "2.multy-layer model/tests"
```

相关文献：[体系及设计方法](https://doi.org/10.14006/j.jzjgxb.2019.0070)、[CSC/TSC](https://doi.org/10.1002/eqe.3463)、[LPSC](https://doi.org/10.1002/eqe.3704)。
