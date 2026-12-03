# 单层框架支撑滞回分析

计算 BRB、CSC、TSC、LPSC、BFLP 五种支撑在单层框架中的往复加载响应，生成滞回曲线和框架布置图。BRB、CSC、TSC、LPSC 采用单斜撑；BFLP 采用两根交叉撑，每根使用一个 Truss 单元和 Series／Parallel 材料组合。本算例不施加重力。

## 运行与变参

在 VS Code 中打开 [PY/run.py](PY/run.py)，选择安装了 `numpy`、`matplotlib` 的 Python 解释器，修改顶部设置后点击“运行 Python 文件”。需要 Windows 和项目根目录中的 `OpenSeesChuckv2.exe`，求解器须支持当前材料，包括 `Ratchet`、`LPSCED`。

`run.py` 的默认设置如下，所有路径均按脚本位置定位：

```python
TCL_EXE = PROJECT_ROOT / "OpenSeesChuckv2.exe"
OUTPUT_ROOT = BRACE_HYSTERESIS_DIR / "output"
BRACES = ("brb", "csc", "tsc", "lpsc", "bflp")
YIELD_FORCE = 700e3  # 每根支撑的屈服力，N
MAKE_PLOTS = True
```

| 设置 | 用途 |
| --- | --- |
| `BRACES` | 本次计算的支撑类型；只计算 BFLP 时写成 `("bflp",)` |
| `YIELD_FORCE` | 每根支撑的输入屈服力，单位 N；BFLP 两根支撑各使用完整值 |
| `OUTPUT_ROOT` | 结果根目录；例如改为 `BRACE_HYSTERESIS_DIR / "output_800kN"` 保存另一组结果 |
| `MAKE_PLOTS` | `True` 计算并绘图；`False` 只计算和保存数值、状态及日志 |
| `TCL_EXE` | OpenSees 求解器路径 |

运行入口不解析命令行参数。由 `run.py` 生成的滞回图统一以层间位移角（%）为横坐标，包括 BFLP 的单根响应和合成水平响应。单独绘图脚本仍保留各自的参数接口。

也可以从项目根目录启动，不附加参数：

```powershell
python "1.brace hysteresis/PY/run.py"
```

程序先完成全部所选支撑的计算，再绘制单独滞回图、对比图和对应的框架布置图。只有选择多种支撑时才生成对比图。重复运行会重算所选支撑并更新同名结果；同目录中其他支撑的旧结果和图片保留。需要区分不同参数的计算时，设置不同的 `OUTPUT_ROOT`。

## 模型与加载参数

| 修改位置 | 参数 |
| --- | --- |
| [TCL/1.frame.tcl](TCL/1.frame.tcl) | 框架高、宽、刚域长度、梁柱截面和边界条件 |
| `TCL/2.<支撑类型>.tcl` | 对应支撑的材料与构造参数 |
| [TCL/4.analysis.tcl](TCL/4.analysis.tcl) | `driftLevels`、`cyclesPerLevel`、`maxStepMm`、`minStepMm`、`testTolerance`、`maxIterations` |

默认框架高 `5490 mm`、宽 `9140 mm`。H 形截面尺寸统一按 `H、B、tw、tf` 排列：`tw` 为腹板厚度，`tf` 为翼缘厚度；柱截面为 `386 × 399 × 21.1 × 33.3 mm`，梁截面为 `406 × 178 × 7.7 × 12.8 mm`。

五种支撑使用相同的加载目标：层间位移角依次为 ±0.5%、±1%、±1.5%、±2%、±2.5%、±3%，每级一次循环，路径为 `0 → 正峰值 → 负峰值 → 0`。采用位移控制，控制节点的单位水平参考荷载由求解器调节倍率，以达到目标位移。

最大位移步长为 `maxStepMm = 1.0 mm`；单步不收敛时逐次减半，缩步下限为 `minStepMm = 0.02 mm`。基础收敛容差为 `testTolerance = 1e-7`，基础迭代上限为 `maxIterations = 200`；重试策略见 [TCL/function.tcl](TCL/function.tcl)。BFLP 优先采用 `NewtonLineSearch -type Bisection`。

LPSC、BFLP 各自的预压力比例默认为 `lambdaF = 0.05`，按每根支撑计算 `Fpre = lambdaF × YIELD_FORCE`、`FuSpr = 2 × Fpre`。默认屈服力 `700000 N` 对应预压力 `35000 N`、碟簧最大力 `70000 N`；修改屈服力或对应材料文件的 `lambdaF` 后自动联动。

## 结果与图像

默认完整运行生成 5 个支撑结果文件夹和 15 张图片，其中顶层 8 张、各支撑文件夹内共 7 张：

```text
output/
├── brb/、csc/、tsc/、lpsc/               # 各含 brace_hysteresis.png 和计算数据
├── bflp/
│   ├── brace_hysteresis.png             # 两根支撑轴力差的滞回图
│   ├── bflp_axial_hysteresis.png         # 两根支撑各自的轴力响应
│   ├── bflp_combined_hysteresis.png      # 两根支撑水平投影力之和
│   └── ...                             # 计算数据、日志和模型快照
├── brb.png、csc.png、tsc.png、lpsc.png、bflp.png
├── brace_hysteresis_comparison.png      # 所选支撑的滞回对比
├── frame_geometry_single_diagonal.png   # 单斜撑框架
└── frame_geometry_bflp.png              # BFLP 交叉撑框架
```

各支撑的 `brace_hysteresis.png` 与顶层对应的 `<支撑>.png` 为相同图片。单独滞回图及 BFLP 附加图按输出目录中已有支撑响应的最大力统一纵轴范围和刻度；对比图单独自动缩放。图中力的单位为 kN，层间位移角按本次导出的实际层高计算。

BFLP 的主滞回图及五类对比图使用 `F3002 − F3005`；`bflp_axial_hysteresis.png` 分别展示两根支撑轴力，`bflp_combined_hysteresis.png` 展示按初始轴线方向投影后的水平力之和。两种合成量分别保存在下表对应文件中。

| 每个支撑文件夹内的文件 | 内容 |
| --- | --- |
| `global_force_displacement.csv` | 控制节点水平位移（mm）及由支座反力求得的总水平力（N） |
| `brace_force_displacement.csv` | 支撑轴向变形（mm）、轴力（N）及无量纲形变率；BFLP 的力列为两根支撑轴力差 |
| `brace_individual_response.csv` | BFLP 两根支撑各自的轴向响应 |
| `bflp_combined_hysteresis.csv` | BFLP 层间水平位移（mm）与两根支撑水平投影力之和（N） |
| `control_node_disp.out`、`support_reactions.out`、`brace_axial_force.out`、`brace_local_force.out` | OpenSees 记录器输出 |
| `frame_nodes.csv`、`frame_elements.csv` | 本次模型的实际节点坐标和单元连接关系，用于框架绘图 |
| `loading_targets.csv` | 本次往复加载的目标位移，单位 mm |
| `status.csv` | 计算状态、支撑类型、屈服力、步长限制、完成步数等 |
| `input.json` | 支撑类型、输入屈服力及 BFLP 材料实现标记 |
| `opensees.log` | 求解器输出和错误信息 |
| `source_snapshot/` | 本次计算前复制的 Tcl 源码 |

计算成功时，`status.csv` 最后一条状态为 `completed`。Python 同时检查进程返回值与完成状态；失败时停止后续流程，并提示对应的 `opensees.log` 路径。

## 代码分类

| 文件 | 职责 |
| --- | --- |
| `PY/run.py` | 统一启动入口、参数设置、调用求解器、核对状态、组织绘图 |
| `PY/plot_brace_hysteresis.py` | 单独滞回图、统一纵轴和 BFLP 附加图 |
| `PY/plot_brace_comparison.py` | 所选支撑的滞回曲线对比 |
| `PY/plot_frame_geometry.py` | 读取已完成结果，绘制框架并标注节点和单元编号 |
| `TCL/1.frame.tcl` | 框架参数、节点、梁柱、刚段和边界条件 |
| `TCL/2.brb.tcl`、`2.csc.tcl`、`2.tsc.tcl`、`2.lpsc.tcl`、`2.bflp.tcl` | 各类支撑的材料定义与参数 |
| `TCL/3.brace.tcl` | 安装支撑并设置记录器 |
| `TCL/4.analysis.tcl` | 组织加载目标、位移控制分析和响应输出 |
| `TCL/function.tcl` | 截面计算、加载目标生成、收敛重试、响应提取及几何导出 |
