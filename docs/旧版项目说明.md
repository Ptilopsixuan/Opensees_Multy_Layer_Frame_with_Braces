# README

- This project uses Opensees to analyze the hysteresis behavior of different kinds of braces (including brb, csc, tsc, lpsc, and bflp) in a frame structural system.

- parameters reference: [周颖, 肖意, 顾安琪. 自复位支撑-摇摆框架结构体系及其基于位移抗震设计方法](https://doi.org/10.14006/j.jzjgxb.2019.0070)
- csc & tsc reference: [Xiao, Eberhard, Zhou. Proportioning of self-centering energy dissipative braces](https://doi.org/10.1002/eqe.3463)
- lpsc reference: [Xiao, Eberhard, Zhou. Low-prestressing, self-centering energy dissipative brace](https://doi.org/10.1002/eqe.3704)

## 1.brace hysteresis

- This folder is for making sure that the hysteresis behavior of different kinds of braces is typical. Just need to run the run.py in the PY folder.

- The cmd file contains the command for running the TCL script one time, just ignore this file.

### TCL

- The TCL folder contains the TCL scripts for building the frame model, making the different braces and running the analysis.

### PY

- Only run.py need to be run. It will run the TCL script and then run the Python scripts for plotting the hysteresis curves of different braces and comparing them.

- The PY folder contains the Python scripts for plotting the hysteresis curves of different braces and comparing them.

- Specially, plot_frame_geometry.py is for plotting the frame geometry, because of bflp brace is a little different from the other braces, which have to be set crossed.

## OpenSeesChuckv2

- This .exe is specialized for running the lpsc brace for its 'LPSCED' material. If don't use this version, lpsc brace won't work. (This is also the reason why I don't continue to use the OpenSeesPy, because it doesn't support this material.)

## 多层模型的自适应时程步长

`2.multy-layer model/PY/run.py` 默认启用自适应积分，五类支撑的基础步长统一由 `TCL/0.parameters.tcl` 的 `analysisTimeStep` 指定，可用 `--analysis-dt` 覆盖。时程收敛迭代上限统一由 `maxIterations` 指定。

- 不收敛时依次重试求解算法，BFLP 优先使用线搜索并优先重用上一步成功的算法；都失败后，将当前步长减半，从上一个已提交状态重试。成功后继续使用缩小的步长。
- 每次试算后读取新的求解器日志，检测负 R、`SetMP()` 不收敛和异常应力／切线／试算应变。若该步已经收敛并提交，则从下一步减半，不重放已经提交的材料历史。
- 连续 `stepRecoverySteps` 个步没有警告且无需失败重试后，将步长加倍恢复，最大为基础步长；默认等待 8 步。
- 警告单独触发的缩步最多为 `warningMaxSubdivisions` 次二分，默认 4，即基础步长的 1/16。持续警告仍保留在日志中；不收敛可以继续缩步，受原有 `minAnalysisDt` 和 `maxSubdivisions` 限制。

每个算例新增 `solver_messages.log`（原始求解器信息）和 `adaptive_steps.csv`（缩步、恢复、算法重试及警告事件）；`status.csv` 记录最小已接受步长和警告、重试统计。响应文件中的时间列包含实际接受的自适应子步，后处理按该时间列读取。

自适应控制的回归测试可从项目根目录运行：

```powershell
& ./OpenSeesChuckv2.exe '2.multy-layer model/tests/adaptive_step.tcl'
```

多层模型默认在地震动结束后追加 10 秒自由振动，残余层间位移角取整个自由振动段内带符号响应的最大值与最小值的算术平均，即 `(max + min) / 2`。自适应步长跨越地震结束时刻时，线性插值得到自由振动起点的响应后一起统计。`drift_summary.csv` 中的 `residual_drift` 为该平均值的绝对值，`signed_residual_drift` 保留其正负方向，`final_drift` 仍记录最终时刻值；残余位移角图显示绝对值。自由振动时长仍可通过 `--free-time` 覆盖。

## 多层模型的顶层位移时程

`2.multy-layer model/PY/run.py` 在分析完成后自动绘制 `roof_displacement.png`。横轴为实际记录时间（秒），纵轴为顶层相对重力平衡后初始位置的水平位移（毫米），包含地震动及后续自由振动全过程。指定 `--no-plots` 时跳过绘图。

普通支撑每个算例输出最大层间位移角、残余层间位移角、顶层位移时程、支撑滞回共四张图；BFLP 的轴向滞回和合成水平滞回分别保存，共五张图。

也可直接读取已有结果绘图，无需重新计算。以下命令从项目根目录运行：

```powershell
python '2.multy-layer model/PY/ploter/plot_roof_displacement.py' '2.multy-layer model/output/110gal/brb/RSN1118_KOBE_TDO000'
```

## 多层模型的已有结果对比

单独运行 `2.multy-layer model/PY/ploter/plot_results_comparison.py` 时，用 `--input-root` 指定某档强度目录，读取其中已有的完整结果，生成四张叠加对比图，无需重新运行 OpenSees。例如对比 110 gal：

```powershell
python '2.multy-layer model/PY/ploter/plot_results_comparison.py' --input-root '2.multy-layer model/output/110gal'
```

上述命令默认输出到 `2.multy-layer model/output/110gal/`：

- `max_drift_comparison.png`：各层最大绝对层间位移角。
- `residual_drift_comparison.png`：各层在整个自由振动段内的最大值与最小值之平均的绝对值。
- `roof_displacement_comparison.png`：顶层相对重力平衡状态的位移时程，保留各支撑实际接受的自适应时间步。
- `brace_hysteresis_comparison.png`：默认第一层的总体支撑滞回，统一采用层间位移（mm）与支撑水平分力之和（kN）。BFLP 两根支撑按各自方向投影后求和，只绘制一条总体曲线。

同一支撑在四张图中保持相同颜色。另存 `comparison_summary.csv`（位移角为无量纲数值，`signed_residual_drift` 记录带符号残余值，`final_drift` 记录最终时刻值）及 `comparison_manifest.json`（实际工况和来源目录）。程序只在对比输出目录写入文件，不修改原算例结果。

`comparison_summary.csv` 还包含各支撑模型施加重力并达到平衡后的各阶周期（秒），列名为 `gravity_period_1_s`、`gravity_period_2_s`、`gravity_period_3_s` 等，按实际保存的模态阶次扩展。周期读取各算例的 `periods.csv`；同一支撑模型在各楼层行重复记录相同的周期。

同工况要求算例名、保存的地震动数据、输入缩放、记录时长、自由振动时长、层高、阻尼、边界条件、基础积分步长和保存的参数设置一致。同名算例的工况有差异时，会分别输出到带工况摘要后缀的目录。仅比较已有且完成的支撑，未完成或数据缺失的算例会跳过并打印原因。

可选参数：`--input-root` 指定结果根目录，`--output` 指定对比输出目录，`--cases` 选择地震动／算例名，`--braces` 选择支撑类型，`--story` 选择滞回对比楼层。例如：

```powershell
python '2.multy-layer model/PY/ploter/plot_results_comparison.py' --input-root '2.multy-layer model/output/110gal' --cases RSN1118_KOBE_TDO000 --braces brb csc tsc lpsc bflp --story 1
```

对比程序的验证可从项目根目录运行：

```powershell
python -m unittest discover -s '2.multy-layer model/tests'
```

## 地震动加速度时程

多层模型支持按目标 PGA（gal）调幅，例如完整运行五类支撑的 510 gal Kobe 地震动：

```powershell
python '2.multy-layer model/PY/run.py' --gal 510
```

默认保存到 `2.multy-layer model/output/510gal/`。`--gal`、`--pga`（g）和 `--scale`（倍率）互斥，按模型实际 g 换算；输入清单与状态文件记录原始／实际 PGA 和倍率，图片显示调幅后的输入。详见 [多层模型说明](2.multy-layer%20model/README.md)。

单独运行 `2.multy-layer model/PY/plot_wave_time_history.py`，自动读取项目 `waves` 文件夹中的全部 AT2 文件，每条波分别绘制一张加速度时程图并标出 PGA，无需运行结构分析：

```powershell
python '2.multy-layer model/PY/plot_wave_time_history.py'
```

默认输出到 `2.multy-layer model/output/wave_time_histories/`，文件名为 `<波名>_acceleration.png`，并保存 `wave_summary.csv`（采样间隔、点数、峰值及峰值时刻等）。横轴使用 AT2 的采样间隔生成时间，默认纵轴为 gal；g 的换算采用 `TCL/0.parameters.tcl` 中当前的 `g`，与结构分析一致。

支持 `--units g` 或 `--units m/s2` 切换单位，`--gravity` 指定 g 换算值（mm/s²），`--wave-dir` 更换波形目录，`--waves` 选择具体波形文件，`--output` 指定图片保存目录。

## 五类支撑统一在重力平衡后安装

`2.multy-layer model/TCL/0.parameters.tcl` 的 `braceInstallAfterGravity` 对 BRB、CSC、TSC、LPSC、BFLP 五类支撑统一生效。默认设为 `1`：先由不含支撑核心 truss 的框架承担全部已定义重力，保持梁柱和支撑端部刚性段的重力变形、内力及材料历史，再安装全新的支撑核心单元。此后执行零荷载增量平衡，检查支撑外部轴力与轴向变形接近零，最后计算已安装模型的周期并施加地震。设为 `0` 时，五类支撑均在重力加载前安装，与框架共同承担重力。

该选项表示实际的“框架先承重、支撑后安装”施工假定；既有重力不会重新分配给新装支撑，后续荷载增量仍由完整结构承担。BFLP 的内部碟簧预压参数不变；零外部轴力不表示取消内部预压。当前所有已定义重力均在安装前施加，未另行划分安装后的活荷载阶段。

统一为重力后安装时，五类模型均通过当前全部重力荷载下的平衡及模态检查。切回 `braceInstallAfterGravity=0` 时，BFLP 在当前全部重力荷载下仍出现非正特征值；该单阶段模式的稳定性问题尚未解决。回归测试使用较小的非零重力荷载验证开关的重力前安装路径。

OpenSees 的 `truss` 在创建时记录已提交的端点相对位移，将其作为零应变参考，见 [OpenSees 3.0 源码](https://github.com/OpenSees/OpenSees/blob/v3.0.0/SRC/element/truss/Truss.cpp)。支撑本构的长度参数和水平分力投影同步使用实际安装长度与方向；框架节点位移不清零。

`brace_info.csv` 新增 `installation_stage`、`nominal_length_mm`、`cos_x`；`length_mm` 为安装参考长度。`installation_brace_state.csv` 保存新装支撑的力、变形和材料状态，`status.csv` 记录安装阶段及最大安装轴力、变形。`periods_initial.csv` 在分阶段模式下对应未安装支撑、未加载重力的框架；`periods.csv` 对应重力平衡并装好支撑后的结构。结果对比会按支撑安装阶段分组。

可用 `--build-only --output <独立目录>` 检查当前流程；安装回归检查验证五类支撑的统一施工阶段、新装支撑无初始外部轴力、重力平衡及安装后的模态状态：

```powershell
python -m unittest discover -s '2.multy-layer model/tests' -p 'test_brace_installation.py'
```

## 九层真实空间框架

新增独立目录 [3.real 3D frame](3.real%203D%20frame/README.md)：5×5 跨、九层、梁端铰接、柱连续、柱脚 `1 1 1 0 0 0`，弹性板与框架共节点，无 `equalDOF`。五种类型（含 BFLP）均为 72 根相向单斜撑；采用 G+0.5Q=5.5 kPa。目录中包含可旋转、点选编号的模型检查器、节点／单元／荷载图，以及同一条 Kobe 地震动的逐类结果；历史 BFLP 时程采用旧交叉布置。梁采用静力凝聚实现双端铰接，适用范围及实际计算状态详见该目录说明和各算例 `status.csv`。

```powershell
python '3.real 3D frame/PY/run.py' --jobs 5
```

## 多层 BFLP 的串并联材料

多层目录采用 BFLP 串并联材料与耦合自复位 TSC；九层参数适配、首层 TSC 旗形参数上限处理，以及五类支撑同工况运行命令见 [多层模型说明](2.multy-layer%20model/README.md)。

单层滞回目录从 `1.brace hysteresis/PY/run.py` 入口运行五种支撑，BFLP 固定使用 Series／Parallel 材料组合，每根物理支撑对应一个 Truss。显式网络及两种方法的对比程序已移到 [归档目录](1.brace%20hysteresis/archive/bflp_explicit/README.md)，可独立运行。单层模型保留其原有碟簧行程及 `10000` 刚度系数，运行方式与单根／组合响应见 [单层滞回说明](1.brace%20hysteresis/README.md)。

多层 BFLP 固定使用 ElasticPPGap、Ratchet、ReinforcingSteel 和碟簧的 Series/Parallel 材料装配，每根物理支撑对应单个 truss；状态记录中的 `bflp_formulation` 为 `series`。罚刚度系数与弹性正则化分母分别由 `bflp(penaltyFactor)`、`bflp(regularizationFactor)` 控制，当前均为 `10000`。

五类支撑共用基础步长 `analysisTimeStep=0.002 s` 和时程迭代上限 `maxIterations=500`。BFLP 保留线搜索优先、重用上一步成功算法和自适应缩步的求解策略，位移容差为 `1e-7`。`--analysis-dt` 可覆盖基础步长。

已有对比程序要求基础积分步长一致；要将五类支撑放入同一工况对比，可统一指定 `--analysis-dt 0.002`。

支撑主编号对应单个 truss 的总体轴力；`brace_deformation.out` 记录其总体轴向变形。编号、标距和约束见 [编号说明](2.multy-layer%20model/0.numbering.md)。

从仓库根目录运行，建议单独保存新结果：

```powershell
python '2.multy-layer model/PY/run.py' --braces bflp --output 'output/bflp_explicit'
```

物理回归试验检查正负 140 mm 循环中的内部轴力平衡、总变形相容，以及人为制造失败后的材料状态恢复：

```powershell
& ./OpenSeesChuckv2.exe '2.multy-layer model/tests/bflp_network.tcl'
```

当前参数下，Kobe 全部 139.99 秒地震加 30 秒自由振动已用 0.002 秒基础步长完成，材料内部警告为零；0.001 秒的对照也完成。不过两者屋顶位移峰值仍相差约 9%，因此完整算完不等于已经完成步长收敛验证，定量使用前应继续检查步长敏感性。
