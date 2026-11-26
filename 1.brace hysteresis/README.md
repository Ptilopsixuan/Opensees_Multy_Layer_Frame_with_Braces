# 单层框架支撑滞回分析

本目录用于计算 BRB、CSC、TSC、LPSC、BFLP 五种支撑的单层框架往复加载响应，并生成滞回曲线和框架布置图。当前 BFLP 固定使用 Series／Parallel 材料组合，每根物理支撑对应一个 Truss。

## 运行

在 VS Code 中打开 `PY/run.py`，选择安装了 `numpy`、`matplotlib` 的 Python 解释器，点击“运行 Python 文件”即可，不需要输入参数。求解器使用项目根目录中的 `OpenSeesChuckv2.exe`。

也可以在项目根目录的终端运行：

```powershell
python "1.brace hysteresis/PY/run.py"
```

默认单根支撑屈服力为 `700000 N`，可修改 `run.py` 中的 `DEFAULT_YIELD_FORCE`。加载制度为 ±0.5%、±1%、±1.5%、±2%、±2.5%、±3% 层间位移角，每级一次循环；本算例不施加重力。

五种支撑统一使用 `4.analysis.tcl` 中的位移步长设置：最大步长 `maxStepMm = 1.0 mm`，不收敛时逐次减半，缩步下限 `minStepMm = 0.02 mm`。TSC 在正负位移之间额外设置零位移目标以记录复位折点，因此相同步长下实际步数仍可能略有差别。两项步长限制均写入各算例的 `status.csv`。

BFLP Series 计算优先采用 `NewtonLineSearch -type Bisection`，在棘轮和套筒刚度切换时进行二分线搜索，收敛容差为 `1e-7`。预压力比例 `lambdaF = 0.05` 对应默认屈服力下的 `Fpre = 35000 N`。

LPSC、BFLP 与多层模型统一采用 `FuSpr = 2 × Fpre`，由每根支撑的预压力自动计算碟簧最大力，不再单独设置固定力值。默认屈服力 `700000 N` 时，两者均为 `FuSpr = 70000 N`；修改屈服力或预压力比例后同步更新，碟簧刚度和材料应力点使用该计算值。

运行顺序：先完成五种支撑的计算、各自滞回图和总体对比图，再从已完成计算导出的节点与单元数据绘制两张框架布置图。

各支撑的单独滞回图（含 BFLP 单根轴向响应和合成水平响应）使用相同的纵轴范围与刻度。程序在全部所选支撑计算完成后，将输出目录中各类支撑力的最大绝对值向上取整至合适刻度，生成关于零对称的统一纵轴，再绘制各图；单独运行绘图脚本也使用同一规则。

全部滞回图默认以层间位移角（%）为横坐标，包括各支撑图、五类对比图、BFLP 单根响应及合成响应。层间位移角按每个计算步的层间水平位移除以本次模型实际层高计算，并按步号与支撑力对应。

## PY 文件夹

| 文件 | 用途 |
| --- | --- |
| `run.py` | 统一入口：调用求解器、检查计算状态、保存输入和 Tcl 快照，并组织全部绘图 |
| `plot_brace_hysteresis.py` | 生成各支撑结果文件夹中的滞回图；BFLP 还包含单根轴向响应及双撑合成水平响应图 |
| `plot_brace_comparison.py` | 将所选支撑的滞回曲线叠加到一张对比图中 |
| `plot_frame_geometry.py` | 读取已完成计算的实际几何数据，绘制单斜撑和 BFLP 交叉撑布置图，标注节点及单元编号 |

## TCL 文件夹

| 文件 | 用途 |
| --- | --- |
| `1.frame.tcl` | 框架尺寸、截面、节点、梁柱和边界条件 |
| `2.brb.tcl`、`2.csc.tcl`、`2.tsc.tcl`、`2.lpsc.tcl`、`2.bflp.tcl` | 各类支撑的材料定义与参数 |
| `3.brace.tcl` | 根据支撑类型，在框架中安装支撑并设置记录器 |
| `4.analysis.tcl` | 往复加载、分析控制、响应数据及完成状态输出 |
| `function.tcl` | 截面计算、收敛重试、支撑响应提取和物理几何导出等函数 |

## 输出

默认运行完成后，`output` 顶层包含 **5 个结果文件夹和 8 张图片**：

```text
output/
├── brb/
├── csc/
├── tsc/
├── lpsc/
├── bflp/
├── brb.png                              # 与 brb/brace_hysteresis.png 同步的副本
├── csc.png
├── tsc.png
├── lpsc.png
├── bflp.png
├── brace_hysteresis_comparison.png       # 五种支撑的滞回曲线对比
├── frame_geometry_single_diagonal.png    # BRB、CSC、TSC、LPSC 共用的单斜撑布置
└── frame_geometry_bflp.png               # BFLP 交叉撑布置
```

各支撑文件夹保存响应数据、该支撑的滞回图、`status.csv` 完成状态、`input.json` 输入参数、`opensees.log` 日志和 `source_snapshot/` Tcl 快照。`frame_nodes.csv`、`frame_elements.csv` 用于框架绘图，`loading_targets.csv` 记录本次加载目标。

每次生成单独滞回图时，同时更新顶层对应的 `<支撑>.png`，两处图片内容完全相同。单图与对比图共用同一 CSV 读取函数及横轴设置，避免顶层遗留旧图造成误比较。

BFLP 显式网络、两种方法的对比程序及归档前的结果已移到 [archive/bflp_explicit](archive/bflp_explicit/README.md)，可以从归档目录独立运行。当前入口不再执行方法对比。

## 可选参数

通常直接运行即可；需要改变算例时，可在终端传入参数：

```powershell
python "1.brace hysteresis/PY/run.py" --yield-force 800000 --output "1.brace hysteresis/output_800kN"
```

`--yield-force` 设置各支撑的屈服力；`--output` 指定全部结果的根目录。`--braces brb bflp` 仅计算指定类型，并生成适用的图；`--x-axis brace_strain` 将各支撑图（含 BFLP 单根响应图）及五类对比图横轴切换为支撑轴向形变率，默认是层间位移角。BFLP 合成水平响应使用层间位移角。`--no-plots` 只进行所选支撑的计算，跳过全部绘图。

重复运行会更新同名结果。
