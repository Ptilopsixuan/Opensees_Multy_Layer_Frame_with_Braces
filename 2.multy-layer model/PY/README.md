# Python 入口与代码结构

日常只使用 **run_kobe.py** 与 **run_waves.py**；常用设置在各文件顶部。

| 文件 / 目录 | 职责 |
| --- | --- |
| `run_kobe.py` | Kobe × 三档 PGA × 五类支撑 |
| `run_waves.py` | 扫描波形目录，统一目标 PGA，批量运行 |
| `runner/suites.py` | 两个入口共享的计划、复用、计算和报告流程 |
| `runner/cache.py` | 核对已停止工况，迁移核验通过的旧结果 |
| `runner/config.py`、`case.py` | 参数解析、算例输入、源码快照与结果完整性检查 |
| `runner/solver.py` | OpenSees 调度、自适应求解进度与原生崩溃重试 |
| `runner/state.py` | 状态、运行日志与崩溃日志 |
| `reporting/render.py`、`figures.py` | 串行生成图像及关键指标；未完成工况单列 |
| `reporting/dashboard.*` | 离线 HTML、筛选、图像放大及结果导航 |
| `results.py` | 波形/响应读取、位移角和残余值计算 |
| `ploter/` | 可单独使用的绘图工具，供新旧入口共用 |
| `run.py`、`runner/workflow.py` | 高级兼容流程及旧输出格式，供专项检查与测试 |
| `run_report.py`、`runner/plotting.py`、`runner/render.py` | 旧流程的统计与绘图兼容实现 |
| `legacy/` | 旧批次脚本，仅用于追溯 |

新流程：核对输入 → 复用结果 → 计算缺失工况 → 独立进程串行绘图 → 离线图形报告。默认每工况只保存九层滞回总览；BFLP 另保存双撑水平合成总览。

所有 raw 数值、CSV、状态和日志进入报告目录下的 `data/`。图像进入 `01_结构响应/`、`02_支撑滞回/`、`03_输入与模型/`。日常操作见上级 README。

PEER 选波与反应谱代码位于项目根目录的 `3.select waves/PY/`，不在此处执行。
