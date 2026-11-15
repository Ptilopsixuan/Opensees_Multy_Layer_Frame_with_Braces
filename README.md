# 支撑框架分析

日常计算与看结果进入 **[2.multy-layer model](2.multy-layer%20model/README.md)**，直接打开其中的 **查看结果.html**。

| 文件夹 | 用途 |
| --- | --- |
| `1.brace hysteresis/` | 五类支撑单元的滞回验证 |
| `2.multy-layer model/` | 九层框架：Kobe 案例、PEER 逐条系数和统一 PGA 批量分析 |
| `3.select waves/` | 读取已下载记录与 CSV，绘制单条反应谱、平均谱和目标谱 |
| `waves/` | 结构分析输入的 AT2 地震波 |

多层模型在 `2.multy-layer model/PY/` 中提供三个直接运行的 Python 文件，修改顶部 `SETTINGS` 后点击运行：

- **run_kobe.py**：Kobe × 110、300、510 gal × 五类支撑，共 15 个工况。
- **run_waves.py**：默认读取 searchResults13458.csv 的 45 条 H1 和最终系数，计算五类支撑；peer_csv=None 可使用统一 PGA 模式。
- **plot_wave_time_history.py**：指定波名，绘制原始或调幅后的地震动时程图。

两个计算入口完成后自动打开离线图形报告。支撑图像集中保存，数值与日志放入 data/；日常看网页即可。层间位移角停止限制保留为 10%。

运行需要 Windows、带 NumPy/Matplotlib 的 Python 和根目录的 OpenSeesChuckv2.exe（含 LPSCED 材料）；Tcl 运行环境沿用现有配置。在编辑器中选择已安装依赖的 Python 解释器即可；无需 CMD 或 PowerShell 启动器。辅助代码集中在 `PY/toolkit/`。

模型参数仍在 `2.multy-layer model/TCL/0.parameters.tcl`。基本文献：[周颖等，体系及设计方法](https://doi.org/10.14006/j.jzjgxb.2019.0070)、[CSC/TSC](https://doi.org/10.1002/eqe.3463)、[LPSC](https://doi.org/10.1002/eqe.3704)。

日常运行、专项检查和模型参数统一见 [多层模型 README](2.multy-layer%20model/README.md)。
