# 九层框架地震响应

`PY/run.py` 使用本目录的九层结构、各层截面与支撑屈服力，依次运行 BRB、CSC、TSC、LPSC、BFLP。当前默认波形为项目 `waves/RSN1118_KOBE_TDO000.AT2`，按原记录输入，地震时长 139.99 s；当前参数另加 30 s 自由振动。

## BFLP 显式网络

`TCL/0.parameters.tcl` 默认 `bflpFormulation explicit`。`TCL/3.bflp-network.tcl` 为每根支撑建立棘轮、耗能钢、碟簧的三个串联 truss，以及一个压缩旁路 truss。内部节点无质量，代理节点平动跟随实际端点；输出总体变形由实际两端位移投影得到。

这里采用与单层目录相同的显式网络方法，但保留多层模型自己的物理参数：各层 Fy 为 `5100/4600/4400/4100/3700/3200/2700/2000/1300 kN`（每根支撑），`bflp(deltaSC)=0.025`，限位／软分支系数为 `100`。BFLP 每层仍为两根相向斜撑。

`bflpInstallAfterGravity` 当前默认 `1`：框架先承受已定义重力，再以已变形的支撑端点为参考安装新 BFLP 核心，保留框架重力位移、内力及材料历史，同时保留 BFLP 的内部预压参数。这样避免重力提前跨过 BFLP 的套筒开缝阈值。设回 `0` 可恢复支撑共同承担重力的模式；它们代表不同的安装阶段假定。

当前九层模型的初始化敏感性检查中，屋顶施加 0.1 mm 水平增量时，刚度从共同承重模式的约 1.38 kN/mm 提高到重力后安装的约 21.98 kN/mm；重力后的第一阶周期从 4.308 s 变为 1.146 s。正负向小位移检查和 2 s Kobe 加 1 s 自由振动检查已完成；这不是完整地震时程验证。比较数据、诊断脚本及参数放大对照见 [检查记录](output/bflp_gravity_stiffness_20261030/REPORT.md)。

## TSC 耦合自复位

`TCL/3.tsc.tcl` 沿用单层改进后的方法：断裂前总体响应为 `SelfCentering` 旗形；“总体旗形减去摩擦响应”作为等效预应力机构，仅由 `MinMax` 截断该机构，独立 `ElasticPP` 摩擦支路在断裂后继续承载。断裂后不再要求完全自复位。

各层保留原 `k1`、`k2`、`Fy` 和预应力筋断裂应变，按 `beta = 2 Ffri/[Fy(1-k2/k1)]` 匹配原支路间距。由于首层核心净长为 9762.06828 mm，其换算值约为 `1.000588193`，略超出理想自复位旗形允许范围，实际取上限 `1.0`：首层断裂前支路间距减少 `0.0587847%`，其他各层间距不变；断裂后的摩擦承载仍采用原 `Ffri`。

每个 TSC 算例输出 `tsc_material_info.csv`，逐层记录请求值、实际 beta、支路间距变化及断裂应变；`status.csv` 记录采用的方法及受上限影响的支撑数。这是总体等效本构，内部等效预应力机构的输出不直接代表真实预应力筋应力。

## 同工况运行五类支撑

从项目根目录运行：

```powershell
python '2.multy-layer model/PY/run.py' --braces brb csc tsc lpsc bflp --waves 'waves/RSN1118_KOBE_TDO000.AT2' --analysis-dt 0.002 --output '2.multy-layer model/output/five_braces_kobe_20261030'
```

显式 BFLP、TSC 的默认基础步长均为 0.002 s，其他支撑仍为 `analysisTimeStep`；上述命令将五类统一到 0.002 s 以便对比。求解失败时仍使用既有算法重试与自适应缩步，记录实际接受的时间步。输入缩放默认为 1.0，当前 Kobe 的 PGA 为 0.2960222 g。

各算例保存输入、实际参数、完整 Tcl 源码快照、求解日志、位移时程、滞回及位移角统计。重复运行相同输出路径会更新该算例。

完成后生成四类叠加对比图（最大／残余位移角、屋顶位移、第一层支撑合成水平滞回）：

```powershell
python '2.multy-layer model/PY/plot_results_comparison.py' --input-root '2.multy-layer model/output/five_braces_kobe_20261030' --braces brb csc tsc lpsc bflp --story 1
```

`drift_summary.csv` 的位移角无量纲；残余位移角为整个 30 s 自由振动段内有符号响应最大、最小值的平均之绝对值，不是最终时刻单点值。

## 本构校核

```powershell
& ./OpenSeesChuckv2.exe '2.multy-layer model/tests/bflp_network.tcl'
& ./OpenSeesChuckv2.exe '2.multy-layer model/tests/tsc_flag.tcl'
```

前者检查显式网络平衡、总变形相容及失败回退；后者使用实际九层参数检查 TSC 正负激活、卸载支路、回零，以及预应力筋断裂后的摩擦承载。测试输出保存到本目录 `output/tests/`。
