# PEER 逐条系数时程分析

直接运行 `run_peer_model.py`，使用顶部参数计算或复用 45 条 H1 × 五类支撑的结果，
并生成完整报告。默认输出到 `output/UnscaledAccRecord13458/`。

每次报告结束自动在 `01_结构响应/` 补充与 `output/无重力/01_结构响应/` 同类的文件：

- `响应总览_中位数.png`：五类支撑的峰值、残余层间位移角中位数。
- `BRB/CSC/TSC/LPSC/BFLP_层间位移角_所有地震动_中位值_84包络.png`：各支撑所有记录的
  逐层峰值曲线为灰线，中位值为红线，84%分位包络为蓝线，共五张。
- `BRB/CSC/TSC/LPSC/BFLP_残余位移角_所有地震动_中位值_84包络.png`：各支撑所有记录的
  逐层绝对残余位移角曲线，采用相同的灰线、红线和蓝线样式，共五张。
- `五种支撑框架一阶周期.txt`：读取本次已保存工况的 `periods.csv`，采用重力平衡后的
  一阶周期；各记录之间若有差异，会列出均值与范围。

统计先取各记录每层的峰值/绝对残余位移角，再对波组计算；84%分位使用样本线性插值。
只有完整波组参与中位数与包络统计，停止、缺失记录不会作为零值填入。
相关数据保存到 `data/tables/median_overview_profiles.csv`、`record_envelope84_profiles.csv`、
`statistical_profiles.csv`。`periods_by_case.csv`、`periods_summary.csv` 区分初始和重力后周期。
网页“查看结果.html”增加“统计对比”页签及周期、统计表下载链接。

仅补充已有结果的统计图、周期及网页索引，不启动 OpenSees：

```powershell
python "4.peer/run_peer_model.py" --statistics-only
```

该模式直接读取原报告保存的数值，不检查当前 Tcl 参数是否与历史计算相同。
重新整理全部图像并核对当前模型输入可用 `--report-only`；其他批量分析参数同样可以
从命令行传入，例如 `--jobs 4`、`--no-open`、`--output "其他目录"`。

补图实现集中在 `2.multy-layer model/PY/toolkit/reporting/statistics.py`，
主程序通过共用报告流程自动调用，无需另外运行绘图脚本。

`output/有重力/01_结构响应/层间位移角_已完成工况_中位值.png` 另按各支撑已完成的
记录统计，上下分别为峰值、绝对残余层间位移角中位值，图例标明各类样本数。
该图与完整波组统计的样本口径不同；对应数据（含峰值和残余列）保存在
`data/tables/completed_median_drift_profiles.csv`。这张图也由现有统计流程自动生成，
与总览图共用计算和绘图函数。补充有重力结果可运行：

```powershell
python "4.peer/run_peer_model.py" --statistics-only --output "4.peer/output/有重力"
```
