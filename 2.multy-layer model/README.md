# 九层框架地震响应分析

本目录用于计算 BRB、CSC、TSC、LPSC、BFLP 五类支撑框架的重力与地震响应，并生成各自结果、五类响应对比、框架布置与约束图、地震波时程图。

## 运行

在 VS Code 中打开 `PY/run.py`，选择安装了 `numpy`、`matplotlib` 的 Python 解释器，点击“运行 Python 文件”即可，不需要输入参数。项目内路径根据脚本位置自动定位；换电脑时保留 `frame` 内部目录结构，并选择本机 Python 解释器。求解器使用项目根目录的 `OpenSeesChuckv2.exe`，需准备其所需的 Tcl 运行环境。

也可从项目根目录运行：

```powershell
python "2.multy-layer model/PY/run.py"
```

默认计算全部五类支撑及 `waves/` 下所有 AT2 地震波。当前为 Kobe 原记录，输入倍率 1.0，地震时长 139.99 s，随后自由振动 30 s。`run.py` 中的 `DEFAULT_ANALYSIS_DT` 为五类统一基础步长，默认 `0.002 s`；不收敛时由 Tcl 自适应缩步。

需要将地震动峰值加速度调幅至 **510 gal** 时，从项目根目录运行：

```powershell
python "2.multy-layer model/PY/run.py" --gal 510
```

`--gal` 以绝对加速度最大值为 PGA，按统一倍率缩放整条记录，保留正负方向、采样间隔与时长。换算为 `倍率 = 目标 PGA(gal) × 10 / (原记录 PGA(g) × 模型 g(mm/s²))`；模型 g 在 Tcl 参数覆盖生效后读取，与实际施加的地震加速度一致。当前 `g=9816 mm/s²`，510 gal 对应约 0.51956 g。若使用 `--duration`，以截取后的记录峰值计算倍率。

使用 `--gal 510` 且未指定 `--output` 时，结果保存至 `output/510gal/`，其内部沿用下述输出结构。其他目标强度各有对应目录；显式 `--output` 则使用指定目录。各算例 `input.json`、`status.csv` 保存原始 PGA、目标 PGA、实际 PGA、倍率及模型 g；`accel_g.txt` 保留未乘倍率的数据，求解器通过 Path 的 factor 施加倍率。地震波图与顶层 `wave_summary.csv` 使用调幅后的实际输入。

各层截面、屈服力、重力、材料、阻尼和自由振动时长等参数集中在 `TCL/0.parameters.tcl`。BFLP 默认采用显式网络，其核心在框架重力平衡后安装；其余四类支撑在重力加载前安装。安装方式由 `bflpInstallAfterGravity` 控制，实际阶段写入各算例状态和对比清单。

运行顺序：计算五类支撑并保存各自响应与统计图；全部完成后自动绘制四类响应对比及本次实际输入的地震波，再根据本次导出的节点、单元与约束绘制两类框架图。无需逐个运行绘图脚本。

全部滞回图默认以层间位移角（%）为横坐标，按“扣除重力平衡状态后的层间水平位移 ÷ 本层实际层高 × 100%”计算。默认展示第 1 层；BFLP 两根支撑的轴力分别展示，合成响应与五类对比使用支撑水平分力之和。

## 框架截面与支撑屈服力

五类支撑模型统一采用下表。参数文件按 **1 层至 9 层** 排列；Fy 为每根支撑的输入屈服轴力，kN 乘以 1000 后以 N 写入 `braceYieldForces`，直接使用表值，不另乘放大系数；BFLP 每层两根支撑各使用该层完整 Fy。

| 楼层 | Fy（kN） | 支撑跨梁 | 支撑跨柱 | 重力跨梁 | 重力跨柱 |
| --- | --- | --- | --- | --- | --- |
| 9 | 192 | HN350×175 | HW350×350 | HN300×150 | HW300×300 |
| 8 | 289 | HN400×150 | HW350×350 | HN350×175 | HW300×300 |
| 7 | 361 | HN400×150 | HW350×350 | HN350×175 | HW300×300 |
| 6 | 418 | HN400×150 | HW400×400 | HN350×175 | HW350×350 |
| 5 | 462 | HN400×150 | HW400×400 | HN350×175 | HW350×350 |
| 4 | 497 | HN400×150 | HW428×407 | HN350×175 | HW414×405 |
| 3 | 522 | HN400×150 | HW428×407 | HN350×175 | HW414×405 |
| 2 | 540 | HN400×200 | HW458×417 | HN350×175 | HW428×407 |
| 1 | 650 | HN400×200 | HW458×417 | HN350×175 | HW428×407 |

截面型号展开为下列尺寸，单位 mm。厚度按[金瑞城钢铁规格表](https://www.tsjzsy.com/product/176.html)和 [JFE 型钢目录](https://www.jfe-steel.co.jp/en/products/shapes/catalog/d1e-101.pdf)核对。表中为通常的 `H×B×tw×tf` 顺序；Tcl 使用 `{H B tf tw}`，即翼缘厚度在腹板厚度之前。

| 型号 | H×B×tw×tf（mm） |
| --- | --- |
| HN300×150 | 300×150×6.5×9 |
| HN350×175 | 350×175×7×11 |
| HN400×150 | 400×150×8×13 |
| HN400×200 | 400×200×8×13 |
| HW300×300 | 300×300×10×15 |
| HW350×350 | 350×350×12×19 |
| HW400×400 | 400×400×13×21 |
| HW414×405 | 414×405×18×28 |
| HW428×407 | 428×407×20×35 |
| HW458×417 | 458×417×30×50 |

重力跨截面仍按现有等效模型分别乘以 `gravityColumnMultiplier=7.0`、`gravityBeamMultiplier=6.5`；上表为单根构件的截面。截面性质沿用当前无圆角 H 形截面计算及纤维离散方式。

## PY 文件夹

| 文件 | 用途 |
| --- | --- |
| `run.py` | 统一入口：计算、保存输入与 Tcl 快照、检查完成状态、统计并组织全部绘图 |
| `results.py` | 读取 AT2／纯数值地震波、响应时程，计算层间位移角、残余位移角及支撑合成水平力 |
| `plot_max_drift.py` | 各层最大绝对层间位移角 |
| `plot_res_drift.py` | 各层残余层间位移角绝对值 |
| `plot_roof_displacement.py` | 屋顶水平位移时程 |
| `plot_brace_hysteresis.py` | 指定层各支撑轴力滞回及 BFLP 合成水平响应 |
| `plot_results_comparison.py` | 五类支撑的最大／残余位移角、屋顶位移、合成水平滞回对比；核对共同地震动、参数与分析设置 |
| `plot_wave_time_history.py` | 地震波加速度时程；由主入口调用时使用本次实际截取和调幅后的输入 |
| `plot_frame_geometry.py` | 从本次 `numbering.csv` 绘制完整框架节点、单元连接及编号 |
| `plot_frame_constraints.py` | 从同一编号清单绘制 fix、equalDOF 与梁端转动弹簧示意 |

## TCL 文件夹

| 文件 | 用途 |
| --- | --- |
| `0.parameters.tcl` | 层数、尺寸、截面、材料、各层支撑屈服力、重力及分析参数 |
| `1.node.tcl` | 节点坐标、质量与节点约束 |
| `2.element.tcl` | 梁柱、刚性段及转动弹簧 |
| `3.brb.tcl`、`3.csc.tcl`、`3.tsc.tcl`、`3.lpsc.tcl`、`3.bflp.tcl` | 各类支撑材料与参数换算 |
| `3.bflp-network.tcl` | BFLP 显式串联网络及支路响应 |
| `4.brace.tcl` | 支撑安装、重力后安装阶段及支撑信息导出 |
| `5.analysis.tcl` | 重力平衡、模态分析、地震时程、记录器及完成状态 |
| `function.tcl` | 编号导出、截面计算、参数检查与自适应求解等公共函数 |

## 输出

当前单条 Kobe 波的默认输出结构如下，顶层有五个支撑结果文件夹、九张共用图片，以及对比汇总和清单：

```text
output/
├── brb/RSN1118_KOBE_TDO000/
├── csc/RSN1118_KOBE_TDO000/
├── tsc/RSN1118_KOBE_TDO000/
├── lpsc/RSN1118_KOBE_TDO000/
├── bflp/RSN1118_KOBE_TDO000/
├── max_drift_comparison.png
├── residual_drift_comparison.png
├── roof_displacement_comparison.png
├── brace_hysteresis_comparison.png
├── frame_geometry_single_diagonal.png
├── frame_geometry_bflp.png
├── frame_constraints_single_diagonal.png
├── frame_constraints_bflp.png
├── RSN1118_KOBE_TDO000_acceleration.png
├── comparison_summary.csv
└── comparison_manifest.json
```

每个“支撑／地震波”算例文件夹保存响应 `.out`、`floors.csv` 层高、`brace_info.csv` 支撑信息、`numbering.csv` 节点／单元／约束、`periods.csv` 重力后一阶及高阶周期，以及最大位移角、残余位移角、屋顶位移和滞回图。另有 `input.json` 输入、`status.csv` 状态、求解日志、参数及 `source_snapshot/` Tcl 快照。BFLP 额外保存合成水平响应 CSV 和图片。

`story_drift.csv`、`drift_summary.csv` 及 `comparison_summary.csv` 中的位移角为无量纲，图片显示为百分数。残余位移角取整个自由振动段内有符号响应最大、最小值的平均，再取绝对值；不是最终时刻的单点值。

多条波时，各支撑目录分别保存每条波；顶层四类对比图及其清单增加波名作为前缀，地震波图按波名保存，两类框架图共用。重复运行会更新同名结果。

## 可选参数

通常直接运行即可。需要指定波、楼层或输出目录时，可在项目根目录运行：

```powershell
python "2.multy-layer model/PY/run.py" --waves "waves/RSN1118_KOBE_TDO000.AT2" --story 2 --output "2.multy-layer model/output_story2"
```

| 参数 | 用途 |
| --- | --- |
| `--braces brb bflp` | 只计算指定支撑，生成相应图示与对比 |
| `--waves 文件路径` | 指定一条或多条地震波；纯数值加速度文件以 g 为单位，另传 `--wave-dt` |
| `--analysis-dt 0.002` | 所选支撑统一使用的基础积分步长，单位 s |
| `--scale 1.0`、`--pga 0.3`、`--gal 510` | 分别指定输入倍率、目标 PGA（g）、目标 PGA（gal），三者互斥 |
| `--story 1` | 各支撑滞回及合成滞回对比所展示的层号 |
| `--x-axis brace_strain` | 将各支撑轴力滞回图切换为轴向形变率；合成水平响应及其对比使用层间位移角 |
| `--duration 2 --free-time 1` | 截取 2 s 地震波并追加 1 s 自由振动，适合检查运行流程 |
| `--parameters 文件路径` | 以 Tcl 文件覆盖 `0.parameters.tcl` 中的指定参数 |
| `--build-only` | 只完成建模、重力与模态检查，并绘制框架图 |
| `--no-plots` | 跳过全部图片、共用对比及框架图，保留主要计算与响应统计 |

`0.numbering.md` 可查阅编号规则；`tests/` 中的 Tcl 文件为独立本构校核脚本，不由主入口调用。

调幅回归检查直接用 OpenSees 短时程验证施加到结构的加速度、g／gal 等价性及覆盖模型 g 后的换算；终点检查另有舍入／截断记录测试：

```powershell
python -m unittest discover -s "2.multy-layer model/tests"
```

本项目求解器的 `getTime` 只返回小数点后六位，自适应步长后的末步可能与目标相差不足一微秒。后处理与结果对比统一使用 `1e-6 s` 的终点容差，同时仍要求求解器报告 `completed`；明显截断的响应会被拒绝。
