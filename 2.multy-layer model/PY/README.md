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
| `toolkit/runner/config.py` | 共用运行参数、命令行解析和工况计划 |
| `toolkit/runner/case.py` | 算例输入、源码快照、完整与停止结果的复用核对、历史结果迁移 |
| `toolkit/runner/solver.py`、`state.py` | 求解进程、崩溃重试、独立绘图进程、进度与日志 |
| `toolkit/results.py` | 波形/响应读取、位移角与残余值计算、共用 CSV 表格输出 |
| `toolkit/ploter/` | 支撑滞回、结构响应、框架布置、约束和波形的绘图实现 |
| `toolkit/ploter/plot_frame_constraints.py` | 原约束绘图脚本，仍可指定输入后单独运行 |
| `toolkit/ploter/responses.py` | 同一次读取生成峰值位移角、残余位移角和屋顶位移三张图 |
| `toolkit/reporting/render.py` | 日常报告的响应读取、绘图和数值汇总 |
| `toolkit/reporting/statistics.py` | 波组均值、中位数、84%包络和周期统计 |
| `toolkit/reporting/dashboard.py`、`dashboard.html` | 离线报告与进度页；样式和脚本合并在同一个 HTML 模板中 |
| `toolkit/runner/advanced.py` | 专项启动与执行流程：仅建模检查、原倍率、旧结果补图等 |
| `toolkit/runner/report.py` | 专项流程的数值报告、响应与对比绘图，以及独立绘图入口 |

运行、绘图和报告仍按上述三类组织。原先独立的缓存、专项流程、绘图调度和几张单用途图已并入对应模块；修改入口顶部设置的方式沿用原有接口。

已删除 CMD/PowerShell 启动器、旧命令清单 `cmd` 和重复的 `legacy/` 批次/报告脚本。历史结果保留，新流程仍能核验和导入其中可复用的结果。

专项工具的示例（从项目根目录运行）：

```powershell
python "2.multy-layer model/PY/toolkit/runner/advanced.py" --build-only
python "2.multy-layer model/PY/toolkit/ploter/plot_frame_constraints.py" --brace bflp
```

约束图默认在模型目录内建立临时模型，导出后自动清理；几何图的默认查找兼容日常与专项结果，也可用 `--numbering` 指定文件。

计算流程：核对输入 → 复用结果 → 计算缺失工况 → 独立进程串行绘图 → 离线图形报告。默认每工况保存九层滞回总览，BFLP 另保存双撑水平合成总览。

所有 raw 数值、CSV、状态和日志进入报告目录下的 `data/`。图像进入 `01_结构响应/`、`02_支撑滞回/`、`03_输入与模型/`。计算结果的目录结构和日常操作见 [上级 README](../README.md)。地震动反应谱脚本位于项目根目录的 `3.wave spectrum/`，其图片与结果 CSV 默认保存到 `3.wave spectrum/output/`。

当前 run_waves.py 默认输入 searchResults13458.csv 与 UnscaledAccRecord13458/，输出 output/03_PEER/searchResults13458/。peer_csv=None 时 gal 才生效。CSV 和记录读取共用 toolkit/peer.py。

`3.wave spectrum/` 保留四个入口：`code_spectrum.py` 绘制规范谱，`spectrum.py` 绘制单条时程与反应谱，`combine_spectrum.py` 仅比较单条反应谱并导出 CSV，`waves_spectrum.py` 绘制 H1 波组、算术平均谱和框架周期。单条谱的计算、调幅与命令行解析集中在 `spectrum.py`；AT2 与 PEER 读取共用本工具包的 `results.py`、`peer.py`。

`4.peer/` 的记录预览、结构分析和 BFLP 局部重算用法见 [README](../../4.peer/README.md)。
