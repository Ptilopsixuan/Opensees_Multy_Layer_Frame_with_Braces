# 九层框架：三个 Python 日常入口

**看已有结果：双击本文件夹的 `查看结果.html`。** 进入报告后可以按强度、地震波、支撑、状态筛选，点击表头排序，点击图像放大。所有报告离线可用。

## 1. Kobe 三水准案例

在编辑器中打开 **PY/run_kobe.py**，直接点击“运行 Python 文件”。常用设置位于顶部 `SETTINGS`，无需传入命令行参数。

固定使用 `waves/RSN1118_KOBE_TDO000.AT2`，按 `SETTINGS.levels` 中的目标 PGA 计算五类支撑。`levels=(620,)` 只计算 620 gal；`levels=(110, 300, 510, 620)` 计算四档、共 20 工况。单档元组末尾的逗号需要保留。新增其他波不会改变这个案例。

结果在 `output/01_Kobe三水准/查看结果.html`。当前 Kobe 记录全长 139.99 s，随后自由振动 30 s。

命令行也可用 `python "2.multy-layer model/PY/run_kobe.py" --gal 620` 临时覆盖强度，或用 `--gal 110 300 510 620` 选择多档。各档数值结果保存在 `data/cases/<强度>gal/`；报告展示本次所选工况。旧版 OpenSees 的中文路径兼容由 Tcl 入口处理，允许结果目录保留中文名称。

## 2. 按 PEER 最终系数批量分析

打开 **PY/run_waves.py**，直接运行。默认使用 `waves/searchResults13458.csv` 和 `waves/UnscaledAccRecord13458/`，严格按 CSV 的 H1 文件名与 **Scale Factor** 运行 **45 条 × 五类支撑 = 225 工况**。不采用 Initial-search Scale Factor，不重新按 MSE 筛选，也不再归一化到 510 gal。

正式计算使用完整记录、0.002 s 基础步长和 30 s 自由振动。结构参数和 3% 阻尼沿用当前 Tcl 模型；CSV 中 5% 阻尼只用于反应谱绘图。地震动以 g 输入，实际 PGA 按模型的 g=9816 mm/s² 换算并记录。

结果在 `output/03_PEER/searchResults13458/查看结果.html`。采用英文原始数据目录以兼容当前旧版 OpenSees 的文件读取。报告中 PGA 是每条波调幅后的实际值，平均层间响应按完整的 45 条波求算术平均。停止工况单独标记，不用于残余值及完整波组平均。

顶部 `peer_csv` 和 `wave_dir` 可更换输入，`jobs` 控制并发。每工况 `input.json` 保存最终系数、H1 文件及 CSV 哈希；`data/logs/batch_inputs.json` 保存整批输入。重启入口时自动核验并复用匹配结果。

如需旧的统一 PGA 模式，将 `peer_csv=None`，再设置 `wave_dir`、`gal` 和 `recursive`；结果仍在 `output/02_Waves统一调幅/`。命令行显式传入 `--gal` 可切换到该模式，不能与显式 `--peer-csv` 混用。

## 3. 绘制指定的地震动

打开 **PY/plot_wave_time_history.py**，在顶部 `SETTINGS.waves` 填写要绘制的一个或多个波名，然后点击运行。文件名相对于 `wave_dir`，也可填写完整绝对路径。

- `gal=None`：绘制原始地震动；`gal=510`：每条波分别调幅至 510 gal 后绘图。
- `units`：纵轴单位，可选 `gal`、`g`、`m/s2`。
- `output`：图像目录，默认为 `output/wave_time_histories/`。

每条波生成一张加速度时程图并标出 PGA，同时保存 `wave_summary.csv`，完成后自动打开图片。该入口不启动 OpenSees。

三个 `.py` 均可从任意工作目录运行；在编辑器中选择已安装 NumPy、Matplotlib 的解释器即可。资源管理器双击 `.py` 需要系统已关联到这个解释器。两个计算入口完成后自动打开报告；若不需要，可在顶部设置 `open_report=False`，绘图入口对应 `open_images=False`。已移除 `.cmd` 和 `.ps1` 启动器。

## 看图与保存图片

每套结果使用相同结构：

```text
查看结果.html           图形总览、关键指标、筛选与诊断
01_结构响应/             位移角、屋顶位移和整体对比
02_支撑滞回/             五类支撑的全部图像
  BRB/、CSC/、…          每工况一张九层总览；BFLP 另有双撑合成图
  对比/                  五类支撑在同一地震波下的九层叠加图
03_输入与模型/           实际调幅波形、框架布置和约束图
data/                    原始数值、模型快照、统计数据及日志
```

每个算例的原始文件位于 `data/cases/<强度>/<支撑>/<波名>/`：响应 `.out`、`floors.csv` 层高、`brace_info.csv` 支撑信息、`numbering.csv` 节点/单元/约束、`periods.csv` 重力后周期、`input.json` 输入、`status.csv` 状态、`process.json` 退出信息，以及参数和 `source_snapshot/` Tcl 快照。`story_drift.csv`、`drift_summary.csv` 中位移角为无量纲，图片显示为百分数。

运行日志与实时状态位于 `data/logs/`：`run.log` 保存完整控制台输出，`run_status.csv`、`run_state.json` 保存各工况及当前阶段，`python_fault.log`、`plot_fault.log` 用于定位 Python 或绘图进程异常。原生访问冲突 `0xc0000005` 默认额外重试两次，失败现场保存在各算例的 `failed_attempt_XX/`，从零重算且不拼接中断时程；普通 Tcl 错误或求解不收敛直接记录失败。

每种支撑颜色固定。停止工况在网页和图像中标记“停止前 / INCOMPLETE”，不提供残余值，也不参与完整波组平均。材料警告另行显示，不能仅凭程序完成就视为没有数值问题。

## 重复运行与停止

基础积分步长默认 0.002 s，使用原始波形全时长，随后自由振动 30 s；保留原来的 **10% 层间位移角停止限制**。残余位移角为自由振动段带符号极值的平均值再取绝对值。

重复运行会严格核对波形、目标 PGA、参数、Tcl 快照、进程及响应完整性，复用一致的结果。已因位移角限制等原因停止且输入一致的工况也默认复用，避免每次反复尝试。Ctrl+C 可停止当前计算，已有结果保留。

以下命令从项目根目录运行，`python` 使用已安装 NumPy/Matplotlib 的解释器：

```powershell
# 只整理已有结果，不启动 OpenSees
python "2.multy-layer model/PY/run_kobe.py" --report-only
python "2.multy-layer model/PY/run_waves.py" --gal 510 --report-only

# 指定波形目录和统一强度
python "2.multy-layer model/PY/run_waves.py" --wave-dir "D:/motions" --gal 420

# 降低并发；明确要求时才重新尝试已停止工况
python "2.multy-layer model/PY/run_waves.py" --gal 510 --jobs 1 --retry-stopped

# 绘制指定原始波，或绘制目录内所有波的 510 gal 调幅图
python "2.multy-layer model/PY/plot_wave_time_history.py" --waves RSN1118_KOBE_TDO000.AT2 --original
python "2.multy-layer model/PY/plot_wave_time_history.py" --wave-dir "D:/motions" --all --gal 510
```

`--rerun` 重算全部所选工况；旧算例先移到本套结果的 `data/history/`。`--recursive` 明确包含波形子目录；`--braces` 选择支撑；`--output` 指定一套结果的输出目录。`--duration` 仅用于截短调试，正式运行不设置。

原先 105 工况、天然波旧报告及零散波形图保留在 `output/_历史结果/`。新入口可以核对并导入这些旧结果。地震动反应谱已独立放到平行的 `3.select waves/`。

## 模型参数与实现

参数统一在 `TCL/0.parameters.tcl` 中设置，采用 N、mm、s、tonne 单位。模型共九层，跨度 9140 mm，首层高 5490 mm，其余层高 3960 mm；代码中的各层列表按第 1 层到屋面排列。

调幅以绝对加速度最大值为 PGA，保留正负方向、采样间隔与时长：`倍率 = 目标 PGA(gal) × 10 / (原记录 PGA(g) × 模型 g(mm/s²))`。模型 g 在 Tcl 参数覆盖生效后读取；当前 `g=9816 mm/s²`，510 gal 约为 0.51956 g。使用 `--duration` 时按截取后的记录峰值调幅。算例中的 `accel_g.txt` 保留未乘倍率的数据，求解器通过 Path 的 factor 施加倍率，报告绘制实际调幅后的输入。

### 框架截面、支撑屈服力与截面尺寸

五类支撑模型统一采用下表。参数文件按 **1 层至 9 层** 排列；Fy 为每根支撑的输入屈服轴力，kN 乘以 1000 后以 N 写入 `braceYieldForces`，直接使用表值，不另乘放大系数；BFLP 每层两根支撑各使用该层完整 Fy。

本分支采用 BRB、CSC、TSC、LPSC 每层一根单斜撑，BFLP 保留每层两根 X 布置。原始 650、540、522、497、462、418、361、289、192 kN 是倒 V 布置中每根支撑的轴向屈服力；按两根共同抗侧、保持总水平屈服承载力不变，单斜撑的几何换算关系为：`Fy_single = Fy_V × sqrt(B²+h²) / sqrt((B/2)²+h²)`。跨度 B=9140 mm，首层 h=5490 mm，其余层 h=3960 mm，系数分别为 1.49262239、1.64725389。当前 `braceYieldForces` 采用原设置 `{975 890 860 819 761 689 595 476 316} kN` 的 1.5 倍，以参数文件中的显式值为准，不在计算时再次放大。下表按当前参数文件列出，各类每根支撑均使用完整表值，不除以二。

| 楼层 | Fy（kN） | 支撑跨梁 | 支撑跨柱 | 重力跨梁 | 重力跨柱 |
| --- | --- | --- | --- | --- | --- |
| 9 | 474 | HN350×175 | HW350×350 | HN300×150 | HW300×300 |
| 8 | 714 | HN400×150 | HW350×350 | HN350×175 | HW300×300 |
| 7 | 892.5 | HN400×150 | HW350×350 | HN350×175 | HW300×300 |
| 6 | 1033.5 | HN400×150 | HW400×400 | HN350×175 | HW350×350 |
| 5 | 1141.5 | HN400×150 | HW400×400 | HN350×175 | HW350×350 |
| 4 | 1228.5 | HN400×150 | HW428×407 | HN350×175 | HW414×405 |
| 3 | 1290 | HN400×150 | HW428×407 | HN350×175 | HW414×405 |
| 2 | 1335 | HN400×200 | HW458×417 | HN350×175 | HW428×407 |
| 1 | 1462.5 | HN400×200 | HW458×417 | HN350×175 | HW428×407 |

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

### 支撑构造、安装阶段与求解策略

五类支撑的材料参数、换算公式和串并联组合对应 `1.brace hysteresis/TCL/2.*.tcl`。多层模型按每层的屈服力、层高、支撑净长和倾角计算，并为每根支撑独立创建材料，分别保存加载历史。

| 支撑 | 与单层模型对应的实现 |
| --- | --- |
| BRB | `Steel02` 外包 `Fatigue`；核心长度比例 `0.60`，弹性模量按该比例折算，疲劳参数为 `E0=0.191×0.60`、`m=-0.4` |
| CSC | 等效面积为 `1` 的 `SelfCentering`，使用相同的预压力、滑移应变和激活后刚度公式 |
| TSC | `SelfCentering` 与摩擦 `ElasticPP` 构造旗形；仅对等效预应力机构施加 `MinMax`，断裂后保留摩擦支路；多层保留下述 `beta≤1` 限幅 |
| LPSC | 预应力钢材与碟簧串联，再加入补偿支路；耗能支路由棘轮与钢材串联，最后通过 `LPSCED` 组合，有效面积为推导得到的 `AS` |
| BFLP | 棘轮、耗能钢材、压缩旁路和碟簧套筒采用相同的串并联材料组合；每层两根交叉撑，各自使用该层完整屈服力 |

LPSC、BFLP 的碟簧最大力统一按每根支撑计算：`Fpre = preRatio × Fy`、`FuSpr = 2 × Fpre`。`FuSpr` 是派生值，不再在参数数组中单独设置固定力值；修改各层屈服力或 `preRatio` 后，碟簧刚度与材料应力点自动同步。单层滞回模型采用相同规则。当前首层 `Fy = 2177000 N`、`preRatio = 0.05`，对应 `Fpre = 108850 N`、`FuSpr = 217700 N`。

BFLP 采用原来的 ElasticPPGap、Ratchet、ReinforcingSteel 和碟簧材料串并联装配，每根物理支撑只创建一个 truss，每层两根交叉支撑，共 18 个 truss。多层模型只保留此串并联材料实现，状态记录中的 `bflp_formulation` 固定为 `series`。BFLP 的 ElasticPPGap 刚度和强度固定乘 `10000.0`，辅助弹性刚度固定为 `E/10000.0`；LPSC 的两处辅助弹性刚度和 ElasticBilin 第二段刚度分别固定为 `E/10000.0`、`EPT/10000.0`，均参照单层模型直接写在材料过程中。BFLP 数值系数不再作为参数数组配置项，状态文件仅记录其固定值。五类支撑统一由 `braceInstallAfterGravity` 控制安装阶段：当前值 `1`，先由框架承担重力，再安装支撑核心；设为 `0` 时，所有支撑均在重力加载前安装。实际阶段写入各算例状态和对比清单。

本次 `FuSpr` 联动更新通过了 36 项回归检查，包括 OpenSees 建模、重力、模态、短时程，以及九层各根支撑的碟簧材料应力点核对。重力后安装测试显式设置 `braceInstallAfterGravity=1`；重力前安装开关的回归测试采用默认重力的 1%。单层 LPSC、BFLP 的完整往复加载也已通过。整批 PEER 完整时程尚未重算，需重新运行计算入口更新正式结果。

TSC 与单层模型采用相同的旗形与断裂组合：先用 `SelfCentering - ElasticPP` 构造等效预应力机构，仅对该机构施加 `MinMax`，再加回独立摩擦支路。因此断裂前为整体自复位旗形，断裂后保留摩擦承载。内部编号依次为 `M+1 SelfCentering`、`M+2 ElasticPP`、`M+3 Parallel`、`M+4 MinMax`，最终材料号仍为 `M = 支撑单元号 × 100`。

多层模型按各层实际安装净长计算 TSC 参数，保留 `beta = min(1, requestedBeta)`。这是维持当前无滑移自复位旗形的建模约束：OpenSees 将原点附近的弹性区半宽定义为 `(1−beta)×Fy/k1`，因此采用 `0<beta≤1`，其中 `beta=1` 为边界情形；程序的材料输入解析本身并未强制这个上限，见 [SelfCentering 3.0.0 源码](https://github.com/OpenSees/OpenSees/blob/v3.0.0/SRC/material/uniaxial/SelfCenteringMaterial.cpp)。单层模型对不满足严格范围的参数报错，多层模型允许取边界值，这是保留的处理差异。

首层当前名义净长约为 `9762.068 mm`，对应所需 `beta≈1.000588`；限幅后，等应变处的分支间距比目标 `2 Ffri` 小约 `0.0588%`。重力后安装会使净长略有变化，实际数值以本次生成的 `tsc_material_info.csv` 为准。`writeTscMaterialInfo` 仅导出各层所需及实际 `beta`、分支间距和断裂应变，不修改材料；原始摩擦力 `Ffri` 保留其公式值。编号及材料完整命令记录在 `numbering.csv`。

当前模型恢复参考文件原始的质量与重力布置：九层含屋面的抗侧框架左右梁柱节点在 UX、UZ 方向各放置 `m=130 t`，每层每个上述方向合计 260 t，重力框架节点不赋质量。左右抗侧梁柱节点各承受 `gravitySideLoad=266000 N`，重力框架梁柱节点承受 `gravityColumnLoad=2789000 N`；抗侧梁的 `gravityBeamTotalLoad=90000 N` 平分为三个 30000 N 集中力，位置为全跨 `Width/4`、`Width/2`、`3*Width/4`。跨中用节点力，另两点换算到柔性梁单元内部施加。每层总重力 3411000 N，九层每个上述方向的总质量为 2340 t，总重力为 30699000 N；质量与各处荷载独立设置，不自动按质量换算重力。参数覆盖文件中的 `m` 表示每侧节点质量，整层质量为 `2*m`，详见 [质量与重力加载布置](load-layout-comparison.md)。

BFLP 求解策略直接保存在 `function.tcl`，点击 Run 与命令行均会启用，无需额外参数覆盖文件。首次按 Bisection 线搜索、Secant 线搜索、KrylovNewton（maxDim=8）、Broyden（8）、默认线搜索、Newton 的顺序尝试；后续优先使用上一步成功的算法，再依次尝试其他算法。每种算法最多 500 次全局迭代，所有策略失败后将时间步二分；连续 8 步无警告、无失败则逐级恢复步长。材料警告会缩小下一步，单纯警告缩步下限为基础步长的 1/16，真实不收敛仍受 `minAnalysisDt`、`maxSubdivisions` 控制。位移增量容差保持 `1e-7`，层间位移角终止阈值保持 10%。`adaptive_steps.csv` 记录重试和缩步，`status.csv` 另记录各算法接受步数及材料警告数。

原始 Kobe 波约 290.58 gal，其 BFLP 历史计算曾在 70.856 s 发生原生访问冲突；三档调幅工况成功不代表原始幅值的完整时程已通过。

全部滞回图的层间位移角均按“扣除重力平衡状态后的层间水平位移 ÷ 本层实际层高 × 100%”计算。BFLP 两根支撑的轴力分别展示，合成响应与五类对比使用沿各自实际安装轴线投影后的水平分力之和。

本项目求解器的 `getTime` 只返回小数点后六位，后处理统一使用 `1e-6 s` 的终点容差，仍要求求解器报告 `completed`；明显截断的响应会被拒绝。

### Tcl 文件职责

| 文件 | 用途 |
| --- | --- |
| `0.parameters.tcl` | 层数、尺寸、截面、材料、各层支撑屈服力、重力及分析参数 |
| `1.node.tcl` | 节点坐标、质量与节点约束 |
| `2.element.tcl` | 梁柱、刚性段及转动弹簧 |
| `3.brb.tcl`、`3.csc.tcl`、`3.tsc.tcl`、`3.lpsc.tcl`、`3.bflp.tcl` | 各类支撑材料与参数换算 |
| `4.brace.tcl` | 支撑安装、重力后安装阶段及支撑信息导出 |
| `5.analysis.tcl` | 重力平衡、模态分析、地震时程、记录器及完成状态 |
| `function.tcl` | 按 CSV 与日志、参数校验、截面与单元、支撑安装、信息导出、自适应时程六部分组织的公共函数 |

## 专项工具

`PY/toolkit/runner/advanced.py` 保留建模检查、原始倍率分析和旧结果补图功能。它沿用旧输出格式，建议用 `--output` 指定独立目录。以下命令从项目根目录执行：

```powershell
# 仅建模、重力和模态检查，并绘制框架布置与约束图
python "2.multy-layer model/PY/toolkit/runner/advanced.py" --build-only --braces brb bflp --output "2.multy-layer model/output/_专项检查/建模"

# 使用原始地震动倍率，示例只选 BRB
python "2.multy-layer model/PY/toolkit/runner/advanced.py" --scale 1 --braces brb --output "2.multy-layer model/output/_专项检查/原波"

# 用同一目录已完成的结果补画，不启动求解器
python "2.multy-layer model/PY/toolkit/runner/advanced.py" --scale 1 --braces brb --output "2.multy-layer model/output/_专项检查/原波" --plots-only
```

专项工具的 `--plots-only` 使用保存的输入和 Tcl 快照，允许当前 Tcl 已变化，但仍校验正常退出记录和完整响应；缺失或不完整时会报错，不会补算。绘图请求、错误清单分别保存在指定输出目录的 `plot_request.json`、`plot_result.json`，异常调用栈见 `plot_fault.log`。日常入口的 `--report-only` 按当前所选输入核验已有结果，两者对应各自的输出格式。

## 专项工具参数与旧输出文件

| 参数 | 用途 |
| --- | --- |
| `--braces brb bflp` | 只计算指定支撑，生成相应图示与对比 |
| `--waves 文件路径` | 指定一条或多条地震波；纯数值加速度文件以 g 为单位，另传 `--wave-dt` |
| `--analysis-dt 0.002` | 所选支撑统一使用的基础积分步长，单位 s |
| `--scale 1.0`、`--pga 0.3`、`--gal 110 300 510` | 分别指定输入倍率、目标 PGA（g）、一档或多档目标 PGA（gal），三者互斥 |
| `--jobs 4` | 同时运行的独立求解进程数；本工具默认为 3，绘图始终串行 |
| `--process-retries 2` | 原生访问冲突后的额外重跑次数；0 表示不重跑，所有尝试均保留证据 |
| `--resume` / `--rerun` | 默认复用经核对的完整结果；`--rerun` 强制重算所有选中算例 |
| `--story 1` | 五类支撑滞回对比及原有单图文件的关注层；逐层图片始终覆盖所有楼层 |
| `--x-axis brace_strain` | 将各支撑轴力滞回图切换为轴向形变率；合成水平响应及其对比使用层间位移角 |
| `--duration 2 --free-time 1` | 截取 2 s 地震波并追加 1 s 自由振动，适合检查运行流程 |
| `--parameters 文件路径` | 以 Tcl 文件覆盖 `0.parameters.tcl` 中的指定参数 |
| `--build-only` | 只完成建模、重力与模态检查，并绘制框架图 |
| `--no-plots` | 跳过全部图片、共用对比及框架图，保留主要计算与响应统计 |
| `--plots-only` | 仅用已完成结果补画和生成报告；不启动求解器，不覆盖计算输入 |

专项工具未指定 `--output` 时按 `output/110gal/`、`output/300gal/`、`output/510gal/` 保存默认三档；指定单档时直接使用给定输出目录，多档则创建强度子目录。各强度下按 `<支撑>/<波名>/` 保存算例，报告和统计图位于该强度目录，总汇总为 `peak_response_summary.csv`、`run_manifest.json` 和 `README.md`。多条波的对比图使用波名作为文件名前缀。

专项工具默认保存九层滞回总览及 `hysteresis/` 中的逐层单图；BFLP 另保存合成水平响应。`--story` 选择旧单图与五类支撑对比的关注层，不影响全部楼层的输出。日常计算入口将总览图集中在 `02_支撑滞回/`，默认不额外生成逐层单图。

`--no-plots` 仍保留数值统计与结果索引。仅将求解器完成、进程正常退出且覆盖目标终点的响应纳入完整结果，失败工况保留诊断信息并返回非零退出码。

## 修改代码

[PY/README.md](PY/README.md) 列出各模块职责；辅助实现集中在 `PY/toolkit/`。编号规则见 [0.numbering.md](0.numbering.md)。

修改计算或后处理代码后，可运行回归检查：

```powershell
python -m unittest discover -s "2.multy-layer model/tests"
```

`tests/` 仅保留两类检查；日常运行模型不需要执行：

| 文件 | 检查内容 |
| --- | --- |
| `test_calculations.py` | g/gal 调幅、质量与重力、五类支撑安装与受激响应、碟簧预压力、九层位移角与水平力、残余值、PEER H1 与最终系数、周期和统计 |
| `test_workflow.py` | Kobe/批量/PEER 入口、报告生成、结果复用、停止工况元数据、仅整理已有结果、崩溃重试与中断清理 |

涉及求解器的检查使用根目录的 `OpenSeesChuckv2.exe` 和短时程；未找到求解器时跳过这些检查。输出写入本模型目录内自动创建的临时文件夹，检查结束后自动清理。
