# 九层框架地震响应分析

本目录用于计算 BRB、CSC、TSC、LPSC、BFLP 五类支撑框架的重力与地震响应，并生成各自结果、五类响应对比、框架布置与约束图、地震波时程图。

## 运行

在 VS Code 中打开 `PY/run.py`，选择安装了 `numpy`、`matplotlib` 的 Python 解释器，点击“运行 Python 文件”即可，不需要输入参数。项目内路径根据脚本位置自动定位；换电脑时保留 `frame` 内部目录结构，并选择本机 Python 解释器。求解器使用项目根目录的 `OpenSeesChuckv2.exe`，需准备其所需的 Tcl 运行环境。

也可从项目根目录运行：

```powershell
python "2.multy-layer model/PY/run.py"
```

默认计算 **Kobe 波 × 110、300、510 gal × BRB、CSC、TSC、LPSC、BFLP，共 15 个算例**。直接点击运行会先核对已有结果，复用输入和 Tcl 源码完全一致、进程正常退出且时程完整的算例，计算其余算例，再自动生成各算例图片、各强度对比和总汇总。中断后再次点击即可继续完成这批算例；尚未完成的单个算例从零重算，不拼接时程。全部成功后显示 `COMPLETE: 15/15 cases`。

默认波固定为 `waves/RSN1118_KOBE_TDO000.AT2`，向 `waves/` 添加其他波不会改变这 15 个默认算例；需要其他波时使用 `--waves` 指定。每档均使用完整的 139.99 s 地震记录，随后自由振动 30 s。`run.py` 顶部的 `DEFAULTS` 集中设置支撑、波、强度、并发数、重试次数、结果复用及绘图楼层；命令行参数可覆盖这些设置。`TCL/0.parameters.tcl` 中的 `analysisTimeStep` 指定五类统一基础步长，默认 `0.002 s`；不收敛时由 Tcl 自适应缩步。

默认并发数由 `PY/run.py` 顶部的 `DEFAULTS.jobs` 设置，优先启动耗时较长的 BFLP；每 30 s 输出各进程的响应时刻。Python 在主线程准备输入、轮询子进程及后处理；只有独立的 OpenSees 进程并发计算。全部求解结束后先保存数值报告，再启动一个独立 Python 进程，使用 Matplotlib Agg 后端串行绘图并完成图文报告。可用 `--jobs 1` 改为逐个计算。各算例的实际 PGA、完成状态、进程退出码和耗时都会保存。

完整控制台输出追加到 `output/run.log`；`run_status.csv` 在运行期间实时更新，`run_state.json` 记录当前处于求解、后处理、绘图还是报告阶段，以及错误信息。`python_fault.log` 用于在 Python 原生崩溃时尽可能保留调用栈；这不能保证修复解释器或原生库问题。某张图失败时继续处理其他结果，并保留数值汇总，最终返回失败状态。

如果时程已算完、只在绘图阶段失败，可运行以下命令恢复全部图片和报告，不重新计算：

```powershell
python "2.multy-layer model/PY/run.py" --plots-only
```

该模式校验选中目录中保存的正常退出记录和完整响应，使用历史输入及源码快照，不要求与当前 Tcl 参数一致；缺失或不完整的结果会报错，不会补算。`--gal`、`--braces`、`--waves`、`--output` 可选择需要补画的结果。绘图子进程的错误列表保存在 `plot_result.json`，原生崩溃调用栈保存在 `plot_fault.log`；`plot_request.json` 保存本次绘图请求。

需要全部重新计算时，将 `run.py` 中 `resume` 改为 `False`，或运行时传入 `--rerun`。即使算例 `status.csv` 写有 `completed`，缺少正常退出的 `process.json`、输入有变化或响应数据不完整，也会重新计算。

遇到 Windows 原生访问冲突 `0xc0000005`，Python 默认最多重新启动 2 次独立求解进程，使用完全相同的输入从零计算。失败现场保存在算例内的 `failed_attempt_XX/`，进程尝试记录见 `process.json`；不拼接中断时程。普通 Tcl 错误或求解不收敛仍直接报告失败。重跑用尽后同样失败，不保证重启能修复求解器本身的问题。

需要将地震动峰值加速度调幅至 **510 gal** 时，从项目根目录运行：

```powershell
python "2.multy-layer model/PY/run.py" --gal 510
```

显式指定三档为 `--gal 110 300 510`；需要原始记录则使用 `--scale 1`。原始记录约 290.58 gal，其 BFLP 曾在 70.856 s 发生 OpenSees 原生访问冲突，因此三档成功不能推广为原始记录已修复。

`--gal` 以绝对加速度最大值为 PGA，按统一倍率缩放整条记录，保留正负方向、采样间隔与时长。换算为 `倍率 = 目标 PGA(gal) × 10 / (原记录 PGA(g) × 模型 g(mm/s²))`；模型 g 在 Tcl 参数覆盖生效后读取，与实际施加的地震加速度一致。当前 `g=9816 mm/s²`，510 gal 对应约 0.51956 g。若使用 `--duration`，以截取后的记录峰值计算倍率。

默认三档结果分别保存至 `output/110gal/`、`output/300gal/`、`output/510gal/`。指定单档并传入 `--output` 时直接使用该目录；多档则在指定目录内创建各强度子目录。各算例 `input.json`、`status.csv` 保存原始 PGA、目标 PGA、实际 PGA、倍率及模型 g；`accel_g.txt` 保留未乘倍率的数据，求解器通过 Path 的 factor 施加倍率。地震波图与各档 `wave_summary.csv` 使用调幅后的实际输入。

各层截面、屈服力、重力、材料、阻尼和自由振动时长等参数集中在 `TCL/0.parameters.tcl`。五类支撑统一使用 `analysisTimeStep` 作为基础分析步长、`maxIterations` 作为时程收敛迭代上限；`--analysis-dt` 可覆盖基础步长。BFLP 采用原来的 ElasticPPGap、Ratchet、ReinforcingSteel 和碟簧材料串并联装配，每根物理支撑只创建一个 truss，每层两根交叉支撑，共 18 个 truss。多层模型只保留此串并联材料实现，状态记录中的 `bflp_formulation` 固定为 `series`。ElasticPPGap 罚刚度系数和弹性正则化分母恢复为历史原值 `10000`。五类支撑统一由 `braceInstallAfterGravity` 控制安装阶段：默认 `1`，先由框架承担重力，再安装支撑核心；设为 `0` 时，所有支撑均在重力加载前安装。实际阶段写入各算例状态和对比清单。

默认重力后安装流程已通过五类模型的重力平衡和模态检查。重力前安装模式下，BFLP 在当前全部重力荷载下仍存在非正特征值问题，不能视为已验证稳定。

TSC 与单层模型采用相同的旗形与断裂组合：先用 `SelfCentering - ElasticPP` 构造等效预应力机构，仅对该机构施加 `MinMax`，再加回独立摩擦支路。因此断裂前为整体自复位旗形，断裂后保留摩擦承载。内部编号依次为 `M+1 SelfCentering`、`M+2 ElasticPP`、`M+3 Parallel`、`M+4 MinMax`，最终材料号仍为 `M = 支撑单元号 × 100`。

多层模型按各层实际安装净长计算 TSC 参数。当前首层所需的 `beta` 约为 `1.00059`，沿用多层模型已有的 `min(1, requestedBeta)` 处理，取自复位旗形的边界值 1；因此首层加载与卸载分支间距比目标 `2 Ffri` 小约 `0.0594%`，其余楼层无需限幅。`writeTscMaterialInfo` 仅将各层参数、所需及实际 `beta`、分支间距和断裂应变写入 `tsc_material_info.csv`，不参与本构计算；保留该文件用于核对上述差异。编号及材料完整命令同时记录在 `numbering.csv`。

每层支撑跨梁的 `gravityBeamTotalLoad` 平分为三个集中力，位置直接由全跨 `Width` 计算为 `Width/4`、`Width/2`、`3*Width/4`，不再逐层指定坐标。这里的全跨包含两端刚性段；跨中荷载施加于已有节点，左右荷载换算到对应柔性梁单元的相对位置后施加。

BFLP 求解策略直接保存在 `function.tcl`，点击 Run 与命令行均会启用，无需额外参数覆盖文件。首次按 Bisection 线搜索、Secant 线搜索、KrylovNewton（maxDim=8）、Broyden（8）、默认线搜索、Newton 的顺序尝试；后续优先使用上一步成功的算法，再依次尝试其他算法。每种算法最多 500 次全局迭代，所有策略失败后将时间步二分；连续 8 步无警告、无失败则逐级恢复步长。材料警告会缩小下一步，单纯警告缩步下限为基础步长的 1/16，真实不收敛仍受 `minAnalysisDt`、`maxSubdivisions` 控制。位移增量容差保持 `1e-7`，层间位移角终止阈值保持 10%。`adaptive_steps.csv` 记录重试和缩步，`status.csv` 另记录各算法接受步数及材料警告数。

本次运行的结果索引为 `output/README.md`，`peak_response_summary.csv` 保存各算例峰值、残余响应和材料警告数，`run_status.csv` 汇总成功与失败。`--no-plots` 仅跳过图片，仍生成数值汇总与结果索引。仅将求解器报告完成、进程正常退出且覆盖目标终点的响应用于完整结果统计；失败算例保留日志并使入口返回非零退出码。

运行顺序：计算五类支撑并保存各自响应与统计图；全部完成后自动绘制四类响应对比及本次实际输入的地震波，再根据本次导出的节点、单元与约束绘制两类框架图。无需逐个运行绘图脚本。

全部滞回图默认以层间位移角（%）为横坐标，按“扣除重力平衡状态后的层间水平位移 ÷ 本层实际层高 × 100%”计算。默认展示第 1 层；BFLP 两根支撑的轴力分别展示，合成响应与五类对比使用支撑水平分力之和。

## 框架截面与支撑屈服力

五类支撑模型统一采用下表。参数文件按 **1 层至 9 层** 排列；Fy 为每根支撑的输入屈服轴力，kN 乘以 1000 后以 N 写入 `braceYieldForces`，直接使用表值，不另乘放大系数；BFLP 每层两根支撑各使用该层完整 Fy。

本分支采用 BRB、CSC、TSC、LPSC 每层一根单斜撑，BFLP 保留每层两根 X 布置。原始 650、540、522、497、462、418、361、289、192 kN 是倒 V 布置中每根支撑的轴向屈服力；按两根共同抗侧、保持总水平屈服承载力不变，换算为单斜撑目标值：`Fy_single = Fy_V × sqrt(B²+h²) / sqrt((B/2)²+h²)`。跨度 B=9140 mm，首层 h=5490 mm，其余层 h=3960 mm，系数分别为 1.49262239、1.64725389。下表及参数文件使用换算后四舍五入到 1 N 的值，各类每根支撑均使用完整表值，不除以二。

| 楼层 | Fy（kN） | 支撑跨梁 | 支撑跨柱 | 重力跨梁 | 重力跨柱 |
| --- | --- | --- | --- | --- | --- |
| 9 | 316.273 | HN350×175 | HW350×350 | HN300×150 | HW300×300 |
| 8 | 476.056 | HN400×150 | HW350×350 | HN350×175 | HW300×300 |
| 7 | 594.659 | HN400×150 | HW350×350 | HN350×175 | HW300×300 |
| 6 | 688.552 | HN400×150 | HW400×400 | HN350×175 | HW350×350 |
| 5 | 761.031 | HN400×150 | HW400×400 | HN350×175 | HW350×350 |
| 4 | 818.685 | HN400×150 | HW428×407 | HN350×175 | HW414×405 |
| 3 | 859.867 | HN400×150 | HW428×407 | HN350×175 | HW414×405 |
| 2 | 889.517 | HN400×200 | HW458×417 | HN350×175 | HW428×407 |
| 1 | 970.205 | HN400×200 | HW458×417 | HN350×175 | HW428×407 |

截面型号展开为下列尺寸，单位 mm。厚度按[金瑞城钢铁规格表](https://www.tsjzsy.com/product/176.html)和 [JFE 型钢目录](https://www.jfe-steel.co.jp/en/products/shapes/catalog/d1e-101.pdf)核对。表中及 Tcl 均采用通常的 `H×B×tw×tf`／`{H B tw tf}` 顺序。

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

日常入口保留在 `PY/`；运行管理放在 `runner/`，六个绘图工具统一放在 `ploter/`。详细分工见 [Python 文件说明](PY/README.md)。

| 文件 | 用途 |
| --- | --- |
| `run.py` | 统一入口：计算、保存输入与 Tcl 快照、检查完成状态、统计并组织全部绘图 |
| `run_report.py` | 汇总本次各强度的完整结果，生成结果索引及三档位移角对比图 |
| `results.py` | 读取 AT2／纯数值地震波、响应时程，计算层间位移角、残余位移角及支撑合成水平力 |
| `ploter/plot_max_drift.py` | 各层最大绝对层间位移角 |
| `ploter/plot_res_drift.py` | 各层残余层间位移角绝对值 |
| `ploter/plot_roof_displacement.py` | 屋顶水平位移时程 |
| `ploter/plot_brace_hysteresis.py` | 全部楼层支撑轴力滞回、逐层单图与总览，以及 BFLP 合成水平响应 |
| `ploter/plot_results_comparison.py` | 五类支撑的最大／残余位移角、屋顶位移、合成水平滞回对比；核对共同地震动、参数与分析设置 |
| `plot_wave_time_history.py` | 地震波加速度时程；由主入口调用时使用本次实际截取和调幅后的输入 |
| `ploter/plot_frame_geometry.py` | 从本次 `numbering.csv` 绘制完整框架节点、单元连接及编号 |
| `plot_frame_constraints.py` | 从同一编号清单绘制 fix、equalDOF 与梁端转动弹簧示意 |

## TCL 文件夹

| 文件 | 用途 |
| --- | --- |
| `0.parameters.tcl` | 层数、尺寸、截面、材料、各层支撑屈服力、重力及分析参数 |
| `1.node.tcl` | 节点坐标、质量与节点约束 |
| `2.element.tcl` | 梁柱、刚性段及转动弹簧 |
| `3.brb.tcl`、`3.csc.tcl`、`3.tsc.tcl`、`3.lpsc.tcl`、`3.bflp.tcl` | 各类支撑材料与参数换算 |
| `4.brace.tcl` | 支撑安装、重力后安装阶段及支撑信息导出 |
| `5.analysis.tcl` | 重力平衡、模态分析、地震时程、记录器及完成状态 |
| `function.tcl` | 输出初始化与信息导出、截面计算、单元创建、参数检查及自适应求解等公共函数 |

## 输出

当前单条 Kobe 波的默认输出结构如下；三档强度各含五类支撑结果与同强度对比：

```text
output/
├── README.md
├── run_status.csv
├── peak_response_summary.csv
├── run_manifest.json
├── max_drift_all_levels.png
├── residual_drift_all_levels.png
├── 110gal/                     # 同 510gal 内部结构
├── 300gal/                     # 同 510gal 内部结构
└── 510gal/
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
    ├── wave_summary.csv
    ├── comparison_summary.csv
    └── comparison_manifest.json
```

每个“支撑／地震波”算例文件夹保存响应 `.out`、`floors.csv` 层高、`brace_info.csv` 支撑信息、`numbering.csv` 节点／单元／约束、`periods.csv` 重力后一阶及高阶周期，以及最大位移角、残余位移角、屋顶位移和滞回图。另有 `input.json` 输入、`status.csv` 状态、`process.json` 退出码与耗时、求解日志、参数及 `source_snapshot/` Tcl 快照。BFLP 额外保存合成水平响应 CSV 和图片。

各算例默认绘制所有楼层的支撑滞回。当前九层模型的 `brace_hysteresis_all_stories.png` 为 3×3 总览，逐层单图保存在 `hysteresis/brace_hysteresis_story_1.png` 至 `brace_hysteresis_story_9.png`。BFLP 另有 `bflp_combined_hysteresis_all_stories.png` 和 `hysteresis/bflp_combined_hysteresis_story_1.png` 至第 9 层，表示每层两根支撑沿实际安装轴线投影后的合成水平力。总报告提供各算例总览与单图目录链接。

原有 `brace_hysteresis.png`、BFLP 合成响应 PNG/CSV 及五类支撑对比图继续展示 `--story` 选定的关注层（默认第 1 层），所有楼层的单图与总览不受该关注层设置影响。绘制全部楼层时每个算例的原始时程只读取一遍；可使用 `--plots-only` 补画，不重算时程。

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
| `--scale 1.0`、`--pga 0.3`、`--gal 110 300 510` | 分别指定输入倍率、目标 PGA（g）、一档或多档目标 PGA（gal），三者互斥 |
| `--jobs 4` | 同时运行的独立求解进程数；默认为 4，绘图始终串行 |
| `--process-retries 2` | 原生访问冲突后的额外重跑次数；0 表示不重跑，所有尝试均保留证据 |
| `--resume` / `--rerun` | 默认复用经核对的完整结果；`--rerun` 强制重算所有选中算例 |
| `--story 1` | 五类支撑滞回对比及原有单图文件的关注层；逐层图片始终覆盖所有楼层 |
| `--x-axis brace_strain` | 将各支撑轴力滞回图切换为轴向形变率；合成水平响应及其对比使用层间位移角 |
| `--duration 2 --free-time 1` | 截取 2 s 地震波并追加 1 s 自由振动，适合检查运行流程 |
| `--parameters 文件路径` | 以 Tcl 文件覆盖 `0.parameters.tcl` 中的指定参数 |
| `--build-only` | 只完成建模、重力与模态检查，并绘制框架图 |
| `--no-plots` | 跳过全部图片、共用对比及框架图，保留主要计算与响应统计 |
| `--plots-only` | 仅用已完成结果补画和生成报告；不启动求解器，不覆盖计算输入 |

`0.numbering.md` 可查阅编号规则。BFLP 的材料警告和力—变形响应需结合具体记录另外评估；全局时程完成不等于材料内部迭代完全收敛。

调幅回归检查直接用 OpenSees 短时程验证施加到结构的加速度、g／gal 等价性、覆盖模型 g 后的换算、默认三档目录及显式原波倍率；终点检查另有舍入／截断记录测试：

```powershell
python -m unittest discover -s "2.multy-layer model/tests"
```

本项目求解器的 `getTime` 只返回小数点后六位，自适应步长后的末步可能与目标相差不足一微秒。后处理与结果对比统一使用 `1e-6 s` 的终点容差，同时仍要求求解器报告 `completed`；明显截断的响应会被拒绝。
