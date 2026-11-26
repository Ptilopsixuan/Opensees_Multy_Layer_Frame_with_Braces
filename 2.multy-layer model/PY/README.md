# 三个直接运行的 Python 文件

在编辑器中打开以下文件，修改顶部 `SETTINGS` 后点击“运行 Python 文件”即可，无需命令行参数，也不调用 CMD 或 PowerShell。解释器需安装 NumPy、Matplotlib；项目路径自动按脚本位置定位。资源管理器中双击 `.py` 需要本机已将 `.py` 关联到这个 Python 解释器。

| 文件 | 用途 | 常改设置 |
| --- | --- | --- |
| `run_kobe.py` | Kobe × 自选 PGA 强度 × 五类支撑 | `levels`、`jobs` |
| `run_waves.py` | 按 PEER CSV 的 H1 和最终系数批量计算；也支持统一 PGA | `peer_csv`、`wave_dir`、`jobs` |
| `plot_wave_time_history.py` | 绘制指定地震动的加速度时程，无需运行结构计算 | `waves`、`wave_dir`、`gal`、`units`、`output` |

绘图的 `waves` 可填写一个或多个文件名（相对于 `wave_dir`），也可填绝对路径。`gal=None` 绘制原始波；例如 `gal=510` 时，每条波分别调幅到 510 gal 后绘图。图像和 `wave_summary.csv` 默认保存在 `../output/wave_time_histories/`，保存后自动打开图片。两个计算入口完成后自动打开离线报告；可在顶部关闭 `open_report` / `open_images`。

`run_kobe.py` 的 `levels=(620,)` 表示单独计算 620 gal，`levels=(110, 300, 510, 620)` 表示计算四档。单档写法中的逗号不能省略。也可用命令行 `--gal 620` 或 `--gal 110 300 510 620` 临时覆盖顶部设置。

## 工具包

所有辅助代码统一放在 `toolkit/`，日常无需逐个运行：

| 文件 / 目录 | 职责 |
| --- | --- |
| `toolkit/runner/suites.py` | 两个计算入口共享的计划、复用、求解和报告流程 |
| `toolkit/runner/cache.py` | 核对已停止工况，迁移核验通过的旧结果 |
| `toolkit/runner/config.py`、`case.py` | 参数解析、算例输入、源码快照与结果完整性检查 |
| `toolkit/runner/solver.py`、`state.py` | OpenSees 调度、自适应求解进度、状态与日志 |
| `toolkit/results.py` | 原 `results.py`：波形/响应读取、位移角与残余值计算 |
| `toolkit/ploter/` | 支撑滞回、结构响应、框架布置、约束和波形的绘图实现 |
| `toolkit/ploter/plot_frame_constraints.py` | 原约束绘图脚本，仍可指定输入后单独运行 |
| `toolkit/reporting/` | 整理图像、关键指标和离线 HTML 报告 |
| `toolkit/runner/advanced.py` | 原 `run.py` 中的专项功能：仅建模检查、原倍率、旧结果补图等 |
| `toolkit/runner/report.py` | 原 `run_report.py`，供专项流程统计和绘图调用 |
| `toolkit/runner/workflow.py`、`plotting.py`、`render.py` | 专项流程及旧输出格式的实现 |

已删除 CMD/PowerShell 启动器、旧命令清单 `cmd` 和重复的 `legacy/` 批次/报告脚本。历史结果保留，新流程仍能核验和导入其中可复用的结果。

专项工具的示例（从项目根目录运行）：

```powershell
python "2.multy-layer model/PY/toolkit/runner/advanced.py" --build-only
python "2.multy-layer model/PY/toolkit/ploter/plot_frame_constraints.py" --brace bflp
```

计算流程：核对输入 → 复用结果 → 计算缺失工况 → 独立进程串行绘图 → 离线图形报告。默认每工况保存九层滞回总览，BFLP 另保存双撑水平合成总览。

所有 raw 数值、CSV、状态和日志进入报告目录下的 `data/`。图像进入 `01_结构响应/`、`02_支撑滞回/`、`03_输入与模型/`。计算结果的目录结构和日常操作见 [上级 README](../README.md)。地震动反应谱位于项目根目录的 `3.select waves/PY/`。

当前 run_waves.py 默认输入 searchResults13458.csv 与 UnscaledAccRecord13458/，输出 output/03_PEER/searchResults13458/。peer_csv=None 时 gal 才生效。CSV 和记录读取共用 toolkit/peer.py。
