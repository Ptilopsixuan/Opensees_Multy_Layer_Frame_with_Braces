# Python 文件怎么用

平时打开 `run.py`，修改顶部 `DEFAULTS` 后点击运行。默认 Kobe 波、三档强度、五类支撑，共 15 个算例。

```text
PY/
├── run.py                       # 完整流程入口
├── plot_frame_constraints.py    # 约束检查入口
├── plot_wave_time_history.py    # 地震波绘图入口
├── runner/                      # 运行、调度和进度管理
├── ploter/                      # 六个绘图工具
├── results.py                   # 数据读取与统计
└── run_report.py                # 总报告
```

## 日常入口

| 文件 | 用途 |
| --- | --- |
| `run.py` | 完整计算、绘图及汇总；常用设置集中在顶部 |
| `plot_frame_constraints.py` | 单独检查当前 Tcl 模型的约束，不做地震分析 |
| `plot_wave_time_history.py` | 单独绘制原始地震波加速度时程 |

## 绘图工具

以下六个工具统一放在 `ploter/`，由 `run.py` 自动调用，也保留独立使用的入口。独立运行时使用移动后的文件路径。

| 文件 | 内容 | 独立运行需要提供 |
| --- | --- | --- |
| `ploter/plot_max_drift.py` | 最大层间位移角 | 算例目录 |
| `ploter/plot_res_drift.py` | 残余层间位移角 | 算例目录 |
| `ploter/plot_roof_displacement.py` | 屋顶位移时程 | 算例目录 |
| `ploter/plot_brace_hysteresis.py` | 全部楼层支撑滞回单图和总览，含 BFLP 合成水平响应 | 算例目录；单独运行时可用 `--story` 只画指定层 |
| `ploter/plot_frame_geometry.py` | 框架及节点、单元编号 | 当前结果的 `--numbering` 文件 |
| `ploter/plot_results_comparison.py` | 同强度各类支撑的四类响应对比 | `--input-root` 指定如 `output/110gal` 的目录 |

## 内部模块

这些文件通常不用直接运行。

| 文件 | 职责 |
| --- | --- |
| `results.py` | 地震波、响应读取，位移角和残余值计算 |
| `run_report.py` | 总汇总表、结果索引和三档强度总览图 |
| `runner/config.py` | 默认设置的数据结构、命令行参数和强度分组 |
| `runner/case.py` | 单算例输入、源码快照、已有结果核对及完成校验 |
| `runner/solver.py` | 主线程调度 OpenSees 子进程、进度和原生崩溃重试 |
| `runner/state.py` | 控制台日志、Python 崩溃日志及实时状态保存 |
| `runner/plotting.py` | 调用 `ploter/` 中的工具，组织单算例图片、强度对比及框架图 |
| `runner/render.py` | 在独立 Python 进程中初始化 Agg 后端，串行绘图并完成图文报告 |
| `runner/workflow.py` | 按顺序连接以上步骤，处理失败和中断 |

运行顺序：核对已有结果 → 准备缺失算例 → 并发求解 → 串行统计与数值报告 → 独立进程串行绘图与图文报告。

默认复用输入一致且通过完整性检查的结果。中断后再次运行即可补算；要全部重算，设置 `resume=False` 或传入 `--rerun`。

计算已完成、只需恢复图片和报告时，在项目根目录运行 `python "2.multy-layer model/PY/run.py" --plots-only`。该模式使用选中结果目录中已保存的输入和完整响应，不启动 OpenSees、不覆盖计算输入；即使当前 Tcl 参数已变化，也只补画历史结果。缺失或不完整的算例会报告失败，不会补算。仍可使用 `--gal`、`--braces`、`--waves`、`--output` 选择结果，使用 `--story`、`--x-axis` 改变绘图。

主入口默认生成所有楼层的滞回图。各算例中 `brace_hysteresis_all_stories.png` 为全部楼层总览，`hysteresis/` 保存逐层单图；BFLP 还有各层双撑合成水平响应的总览和单图。`--story` 指定五类支撑对比及原有 `brace_hysteresis.png` 文件的关注层，默认第 1 层，不限制逐层图片范围。单独运行 `ploter/plot_brace_hysteresis.py 算例目录` 也会绘制所有楼层；单独运行时加 `--story 9` 可只画第 9 层。

绘图使用当前 Python 解释器启动独立子进程，先初始化 Matplotlib Agg 后端，再读取响应。`plot_request.json` 保存绘图请求，`plot_result.json` 保存绘图错误，`plot_fault.log` 记录绘图进程的原生崩溃；计算进程的状态和数值报告会保留。

诊断文件在结果根目录：`run.log` 看完整运行记录，`run_state.json` 看当前阶段和错误，`run_status.csv` 看各算例状态。`python_fault.log` 记录能够捕获的 Python 原生崩溃调用栈。

`../tests/` 保存回归测试，正式运行不会调用。修改流程或模型后，可从项目根目录执行 `python -m unittest discover -s "2.multy-layer model/tests"`。
