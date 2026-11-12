# 支撑框架分析

日常计算与看结果进入 **[2.multy-layer model](2.multy-layer%20model/README.md)**，直接打开其中的 **查看结果.html**。

| 文件夹 | 用途 |
| --- | --- |
| `1.brace hysteresis/` | 五类支撑单元的滞回验证 |
| `2.multy-layer model/` | 九层框架：Kobe 三水准案例、地震波统一调幅批量分析 |
| `3.select waves/` | PEER 选波、波形复核和反应谱；独立于结构计算 |
| `waves/` | 结构分析输入的 AT2 地震波 |

多层模型只需选择两个入口：

- **1_Kobe三水准.cmd**：Kobe × 110、300、510 gal × 五类支撑，共 15 个工况。
- **2_地震波批量.cmd**：输入统一 PGA（回车为 510 gal），计算 waves 顶层所有 AT2 × 五类支撑。

完成后自动打开离线图形报告。支撑图像集中保存，数值与日志放入 data/；日常看网页即可。层间位移角停止限制保留为 10%。

运行需要 Windows、带 NumPy/Matplotlib 的 Python 和根目录的 OpenSeesChuckv2.exe（含 LPSCED 材料）；Tcl 运行环境沿用现有配置。启动器会寻找本机 Miniconda、现有工作环境或 PATH 内的 Python。

模型参数仍在 `2.multy-layer model/TCL/0.parameters.tcl`。基本文献：[周颖等，体系及设计方法](https://doi.org/10.14006/j.jzjgxb.2019.0070)、[CSC/TSC](https://doi.org/10.1002/eqe.3463)、[LPSC](https://doi.org/10.1002/eqe.3704)。

旧版长说明保存在 `docs/旧版项目说明.md`，其中旧入口和旧路径以各文件夹的新 README 为准。
