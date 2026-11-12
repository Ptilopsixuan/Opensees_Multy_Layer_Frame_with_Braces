# 九层框架：两个日常入口

**看已有结果：双击本文件夹的 `查看结果.html`。** 进入报告后可以按强度、地震波、支撑、状态筛选，点击表头排序，点击图像放大。所有报告离线可用。

## 1. Kobe 三水准案例

双击 **1_Kobe三水准.cmd**，或在编辑器中运行 **PY/run_kobe.py**。

固定使用 `waves/RSN1118_KOBE_TDO000.AT2`，计算 **110、300、510 gal × BRB、CSC、TSC、LPSC、BFLP = 15 工况**。新增其他波不会改变这个案例。

结果在 `output/01_Kobe三水准/查看结果.html`。

## 2. 地震波统一调幅批量分析

双击 **2_地震波批量.cmd**，输入目标 PGA（单位 gal，回车为 510）。也可编辑 **PY/run_waves.py** 顶部的 `gal=510` 后运行。

自动读取项目根目录 **waves 顶层的全部 AT2**，每条波按自身加速度峰值分别调幅到同一个 PGA，再运行五类支撑。波的数量不固定；目前顶层是 5 条天然波，510 gal 对应 25 工况。默认不扫描子文件夹中的人工波。

结果按强度分开，例如 `output/02_Waves统一调幅/510gal/查看结果.html`。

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
```

`--rerun` 重算全部所选工况；旧算例先移到本套结果的 `data/history/`。`--recursive` 明确包含波形子目录；`--braces` 选择支撑；`--output` 指定一套结果的输出目录。`--duration` 仅用于截短调试，正式运行不设置。

原先 105 工况、天然波旧报告及零散波形图保留在 `output/_历史结果/`。新入口可以核对并导入这些旧结果。PEER 选波与反应谱已独立放到平行的 `3.select waves/`。

## 修改代码

[PY/README.md](PY/README.md) 列出各模块职责。`PY/run.py` 保留为高级兼容入口，支持建模检查、原倍率和旧版逐层输出；它使用旧输出格式。高级说明保存在 [docs/高级运行与模型说明.md](docs/高级运行与模型说明.md)，其中旧入口路径不作为日常使用方式。

修改后可运行：

```powershell
python -m unittest discover -s "2.multy-layer model/tests"
```
