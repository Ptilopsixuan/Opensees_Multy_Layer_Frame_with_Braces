# 单层框架支撑滞回分析

本目录用于计算 BRB、CSC、TSC、LPSC、BFLP 五种支撑的单层框架往复加载响应，并生成滞回曲线、框架布置图和 BFLP 两种模拟方法的对比图。

## 运行

在 VS Code 中打开 `PY/run.py`，选择安装了 `numpy`、`matplotlib` 的 Python 解释器，点击“运行 Python 文件”即可，不需要输入参数。求解器使用项目根目录中的 `OpenSeesChuckv2.exe`。

也可以在项目根目录的终端运行：

```powershell
python "1.brace hysteresis/PY/run.py"
```

默认单根支撑屈服力为 `700000 N`，可修改 `run.py` 中的 `DEFAULT_YIELD_FORCE`。加载制度为 ±0.5%、±1%、±1.5%、±2%、±2.5%、±3% 层间位移角，每级一次循环；本算例不施加重力。BFLP 的主要计算默认采用显式网络方法。

运行顺序：先完成五种支撑的计算、各自滞回图和总体对比图，再从已完成计算导出的节点与单元数据绘制两张框架布置图，最后重新计算 BFLP 的 Series 与显式网络两种方法并生成对比图。无需另外运行 `compare.py` 或 `plot_frame_geometry.py`。

全部滞回图默认以层间位移角（%）为横坐标，包括各支撑图、五类对比图、BFLP 单根响应、合成响应及方法对比图。层间位移角按每个计算步的层间水平位移除以本次模型实际层高计算，并按步号与支撑力对应。

## PY 文件夹

| 文件 | 用途 |
| --- | --- |
| `run.py` | 统一入口：调用求解器、检查计算状态、保存输入和 Tcl 快照，并组织全部绘图与方法对比 |
| `plot_brace_hysteresis.py` | 生成各支撑结果文件夹中的滞回图；BFLP 还包含单根轴向响应及双撑合成水平响应图 |
| `plot_brace_comparison.py` | 将所选支撑的滞回曲线叠加到一张对比图中 |
| `plot_frame_geometry.py` | 读取已完成计算的实际几何数据，绘制单斜撑和 BFLP 交叉撑布置图，标注节点及单元编号 |
| `compare.py` | 在独立 Tcl 副本中，以相同参数、步长和收敛设置计算 BFLP Series 与显式网络，绘制叠加曲线和力差 |

## TCL 文件夹

| 文件 | 用途 |
| --- | --- |
| `1.frame.tcl` | 框架尺寸、截面、节点、梁柱和边界条件 |
| `2.brb.tcl`、`2.csc.tcl`、`2.tsc.tcl`、`2.lpsc.tcl`、`2.bflp.tcl` | 各类支撑的材料定义与参数 |
| `2.bflp-network.tcl` | BFLP 显式串联网络的内部节点、单元与约束 |
| `3.brace.tcl` | 根据支撑类型，在框架中安装支撑并设置记录器 |
| `4.analysis.tcl` | 往复加载、分析控制、响应数据及完成状态输出 |
| `function.tcl` | 截面计算、收敛重试、支撑响应提取和物理几何导出等函数 |

## 输出

默认运行完成后，`output` 顶层包含 **5 个结果文件夹和 4 张图片**：

```text
output/
├── brb/
├── csc/
├── tsc/
├── lpsc/
├── bflp/
├── brace_hysteresis_comparison.png       # 五种支撑的滞回曲线对比
├── frame_geometry_single_diagonal.png    # BRB、CSC、TSC、LPSC 共用的单斜撑布置
├── frame_geometry_bflp.png               # BFLP 交叉撑布置
└── bflp_formulation_comparison.png       # BFLP Series 与显式网络对比
```

各支撑文件夹保存响应数据、该支撑的滞回图、`status.csv` 完成状态、`input.json` 输入参数、`opensees.log` 日志和 `source_snapshot/` Tcl 快照。`frame_nodes.csv`、`frame_elements.csv` 用于框架绘图，`loading_targets.csv` 记录本次加载目标。

BFLP 两种方法的独立计算数据、日志及实际使用的 Tcl 副本保存在 `bflp/formulation_comparison/series/` 和 `explicit/`，指标和误差保存在同级的 `metrics.csv`、`comparison.json`。力差按各个加载段的相同层间位移插值计算。

## 可选参数

通常直接运行即可；需要改变算例时，可在终端传入参数：

```powershell
python "1.brace hysteresis/PY/run.py" --yield-force 800000 --output "1.brace hysteresis/output_800kN"
```

`--yield-force` 同时用于主要计算和 BFLP 方法对比；`--output` 指定全部结果的根目录。`--braces brb bflp` 仅计算指定类型，并生成适用的图；`--bflp-formulation series` 切换主要 BFLP 计算的方法，方法对比仍计算两种形式；`--x-axis brace_strain` 将各支撑图（含 BFLP 单根响应图）及五类对比图横轴切换为支撑轴向形变率，默认是层间位移角。BFLP 合成水平响应及两种方法对比图使用层间位移角。`--no-plots` 只进行所选支撑的主要计算，跳过全部绘图及额外的 BFLP 方法对比。

重复运行会更新同名结果。
