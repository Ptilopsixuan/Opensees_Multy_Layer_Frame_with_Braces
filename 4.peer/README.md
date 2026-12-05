# PEER 波形读取与结构分析

修改各入口顶部参数后直接运行，也可用命令行覆盖；默认输出到 `output/UnscaledAccRecord13458/`。

| 文件 | 用途 |
| --- | --- |
| `read_peer_waves.py` | 读取 CSV 指定的 H1，预览最终系数、dt、点数与调幅后 PGA；保留原始加速度数组 |
| `run_peer_model.py` | 计算或复用 H1 × 所选支撑，生成图形报告；支持只整理结果或补统计 |
| `rerun_failed_bflp.py` | 用已保存的 Tcl/输入快照重算指定 BFLP 工况，校验后归档并替换旧结果，再更新报告 |

PEER 元数据与 AT2 读取共用 `2.multy-layer model/PY/toolkit/peer.py`、`results.py`，最终 Scale Factor 只施加一次。

从项目根目录运行：

```powershell
python "4.peer/read_peer_waves.py"
python "4.peer/run_peer_model.py"
python "4.peer/run_peer_model.py" --report-only
python "4.peer/run_peer_model.py" --statistics-only --output "4.peer/output/有重力"
```

主入口的支撑、并行数、积分步长、自由振动时间、参数覆盖及输出目录均在顶部设置。
`--jobs 4`、`--no-open`、`--output "其他目录"` 等参数传给共用模型入口。
`--report-only` 核对当前输入并重新整理已有结果；`--statistics-only` 直接读取原报告数值，
仅补统计图、周期和网页索引，不启动求解器，也不要求当前 Tcl 与历史计算相同。

报告保留每条波的响应及滞回图、波组均值统计，以及 `01_结构响应/` 中的：

- `响应总览_中位数.png`：各类支撑峰值、绝对残余层间位移角中位数。
- 各支撑的 `层间位移角_所有地震动_中位值_84包络.png` 与 `残余位移角_所有地震动_中位值_84包络.png`。
- `五种支撑框架一阶周期.txt`：重力平衡后的一阶周期；工况有差异时列出均值与范围。
- `层间位移角_已完成工况_中位值.png`：按各支撑已完成记录分别统计，并注明样本数。

完整波组的均值、中位数和 84% 分位不纳入停止或缺失记录，也不以零值补齐；分位数采用样本线性插值。
按已完成记录绘制的中位数图采用独立样本口径。统计数据及初始/重力后周期明细保存在 `data/tables/`，网页提供下载链接。

BFLP 局部重算使用顶部 `WAVES`、`ANALYSIS_DT`、`JOBS`、`OUTPUT`，支持任意数量的指定工况：

```powershell
python "4.peer/rerun_failed_bflp.py" --check-only
python "4.peer/rerun_failed_bflp.py" --waves RSN6798_NIIGATA_TKY007NS --analysis-dt 0.0005 --jobs 1
python "4.peer/rerun_failed_bflp.py" --report-only
```

重算沿用原自定义求解器及材料快照，只改变基础积分步长；保留崩溃尝试、异常校验与旧结果归档。
新状态日志为 `data/logs/bflp_rerun_state.json`，仅更新报告时也能读取旧的 `bflp_six_rerun_state.json`。
若仍有停止或未能替换的工况，保留报告和诊断信息，并返回非零退出码。
