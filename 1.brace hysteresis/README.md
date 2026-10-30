# 单层框架支撑滞回

沿用 `PY/run.py → TCL/4.analysis.tcl → TCL/3.brace.tcl → TCL/2.<支撑>.tcl` 的入口。BFLP 默认采用显式串联网络，原有 `Series` 版本可通过参数切换。

## 文件职责

| 文件 | 职责 |
| --- | --- |
| `TCL/1.frame.tcl` | 原有二维框架、实际支撑端点及端部刚性段 |
| `TCL/2.bflp.tcl` | 棘轮、耗能钢、碟簧及压缩旁路的材料与参数 |
| `TCL/2.bflp-network.tcl` | 每根 BFLP 的内部节点、4 个 truss、约束及编号信息 |
| `TCL/3.brace.tcl` | 在实际支撑端点安装网络，建立两根斜撑的记录器 |
| `TCL/4.analysis.tcl` | 原有 ±0.5%、±1%、±1.5%、±2%、±2.5%、±3% 往复加载 |
| `TCL/function.tcl` | 算法重试、总体响应、单根支撑与内部支路响应 |
| `PY/run.py` | 运行、检查完成状态、保存源文件快照并绘图 |

## 网络与长度

每根支撑为“棘轮—耗能钢—碟簧”3 个主支路串联，另有 1 个压缩旁路 truss 跨接棘轮与耗能钢。内部节点无质量；代理节点的两个平动自由度跟随实际上端点，内部节点的竖向平动跟随实际下端点，水平平动参与整体平衡求解，转动固定。

当前核心净长 `L = sqrt(9140² + 5490²) − 2×400 = 9862.06828 mm`。3 个主支路的计算标距均为 `L`，旁路为 `2L`；旁路材料刚度同时乘 2，以保持原有轴力—变形关系。代理节点放在计算轴线的 `3L` 处；实际框架尺寸及支撑物理端点不变。几何绘图仍显示实际框架。

保留本目录原有 `deltaSC=0.045`、ReinforcingSteel、预压力、齿距，以及限位刚度／软分支系数 `10000`。没有将多层目录的 `100` 系数带入本模型。网络使用小应变 `truss`，总体变形取实际两端位移在初始支撑轴线上的投影。

显式 BFLP 的最大位移增量为 `0.25 mm`，失败后重试算法并减半，最小增量为 `0.0025 mm`；收敛检验为原有 `NormDispIncr 1e-7`，各次算法重试保持此容差。

## 运行

以下命令均从项目根目录运行，需要 Python 的 numpy、matplotlib 和项目自带 `OpenSeesChuckv2.exe`。

仅运行 BFLP，并将结果保存到独立目录：

```powershell
python '1.brace hysteresis/PY/run.py' --braces bflp --output '1.brace hysteresis/output/bflp_explicit'
```

不带参数运行 `PY/run.py`，会依次计算五类支撑并保存到本目录的 `output/<支撑类型>`；同名结果会被更新。`--yield-force` 指定单根支撑屈服力，默认 `700000 N`。`--no-plots` 跳过绘图。

复现旧的嵌套 Series：

```powershell
python '1.brace hysteresis/PY/run.py' --braces bflp --bflp-formulation series --output '1.brace hysteresis/output/bflp_series'
```

也可直接运行 Tcl（参数依次为类型、Fy、输出根目录、BFLP 形式）：

```powershell
& ./OpenSeesChuckv2.exe '1.brace hysteresis/TCL/4.analysis.tcl' bflp 700000 '1.brace hysteresis/output/bflp_explicit' explicit
```

## BFLP 输出

每个结果目录保存 `status.csv`。Python 入口仅在状态为 `completed` 时绘图；达到最小增量仍失败时记录 `failed` 并停止。

| 文件 | 含义 |
| --- | --- |
| `brace_individual_response.csv` | 3002、3005 两根实际支撑各自的总体轴向变形、轴力及应变 |
| `bflp_axial_hysteresis.png` | 两根支撑各自的轴向滞回 |
| `bflp_combined_hysteresis.csv/.png` | 层间位移与两根支撑水平分力之和，不含框架抗力 |
| `bflp_network.csv` | 各计算支路的节点、单元、标距及材料编号 |
| `bflp_branch_response.csv` | 各计算支路的变形、轴力、应力、应变及切线刚度 |
| `brace_axial_force.out` | 第一列为静力分析的伪时间／荷载系数，其后依次为 3002、3005 轴力；不含初始状态行 |
| `source_snapshot/`、`input.json`、`opensees.log` | Python 运行时的 Tcl 源文件、输入及求解器日志 |

为兼容原对比程序，`brace_force_displacement.csv` 与 `brace_hysteresis.png` 仍使用原来的组合量 `F3002 − F3005`，横坐标取 3002 的总体轴向变形。单根支撑请读取 `brace_individual_response.csv`；总体水平抗力请读取 `bflp_combined_hysteresis.csv`。

## 验证

```powershell
python -m unittest discover -s '1.brace hysteresis/tests' -v
```

测试使用项目自带求解器，检查完整正负循环、两根轴力记录、内部节点轴力平衡、总体变形相容，以及人为制造失败后材料和节点状态恢复并继续加载。

新旧 BFLP 同工况比较脚本位于 `tests/compare.py`。它使用正式代码的 `series` 与 `explicit` 模式，在独立副本中统一位移步长、算法及容差，重新计算并生成滞回叠加图、力差图和指标：

```powershell
python '1.brace hysteresis/tests/compare.py'
```

结果保存到 `output/bflp_formulation_comparison/`，重复运行时更新。脚本不依赖项目根目录的历史 `output`，也不在普通 `run.py` 或 unittest 测试中自动执行。

2026-10-29 五类支撑完整运行的验证结果归档在 `output/explicit_validation_20261029/`，包含当时的 Tcl 快照、输入和日志。

当前 `Fy=700 kN` 和原有 `10000` 系数下，显式版本完成 9235 个加载步、11 次缩步，并到达全部目标。支路变形之和与总体变形最大差约 `1.5×10⁻⁶ mm`（支路标量响应输出仅六位小数），内部轴力平衡最大残差约 `547 N`，为 Fy 的 `0.078%`；测试将其限制在 Fy 的 `0.1%` 以内。这是当前位移收敛容差下的数值精度。其余四类支撑及旧 Series 入口也已完整运行。

## TSC 的回零规则

`TCL/2.tsc.tcl` 的断裂前总体响应采用耦合的 `SelfCentering` 旗形本构。原来“可逆双线性预应力支路 + 独立 ElasticPP 摩擦支路”的组合，在零总变形处仍有摩擦残余力，当前算例零力点偏移约 4.3 mm，因而出现第二、第四象限曲线。这是原组合模型的卸载规则，不是绘图误差。

新规则保留初始刚度 `k1`、激活力 `Fy`、激活后刚度 `k2`、原正负激活支路间距 `2 Ffri` 及原预应力筋断裂应变。根据 [OpenSees 3.0 SelfCentering 源码](https://raw.githubusercontent.com/OpenSees/OpenSees/v3.0.0/SRC/material/uniaxial/SelfCenteringMaterial.cpp)，同一应变处的支路间距为 `beta Fy (1-k2/k1)`，因此取 `beta = 2 Ffri / [Fy (1-k2/k1)]`，当前约为 `0.999720817`。需满足 `0 < beta < 1`；参数不满足时明确报错。

为保留断裂后的摩擦承载，先将“总体旗形响应减去摩擦响应”定义为等效预应力机构，`MinMax` 只截断该机构，再与独立摩擦支路并联。断裂前总体响应等于完整旗形，断裂后保留 `ElasticPP` 摩擦响应。这里的等效预应力机构用于总体力学响应，不能直接将其输出解释成真实预应力筋的应力。

TSC 总体轴向变形改用实际两端位移在初始轴线上的投影，与小应变 `truss` 的本构应变一致。最大位移步长为 0.25 mm，最小为 0.0025 mm；正负加载之间增加实际零位移平衡点，以记录尖锐的回零拐点。

此修改采用断裂前理想自复位旗形假定，改变了原组合模型的卸载及回零规则。超过断裂阈值后不再要求自复位，摩擦滞回可能进入第二、第四象限。当前单层全部 ±0.5%～±3% 循环完成，断裂前有效响应点没有力与变形异号，正负峰值轴力与修改前一致。

原始结果、源文件备份及零点放大对比保存在 `output/tsc_origin_validation_20261030/`。`tests/test_tsc_hysteresis.py` 检查全循环回零、正负骨架、卸载支路，以及超过断裂阈值后摩擦承载保留。此修改仅用于本单层目录。
