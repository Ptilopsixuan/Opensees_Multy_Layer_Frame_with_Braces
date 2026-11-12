# PEER 选波与反应谱

**双击 `查看选波.html` 查看预选谱图和可搜索记录表。** 本目录与 `1.brace hysteresis`、`2.multy-layer model` 平行，单独管理选波工作。

当前保存 40 条天然波的预选清单，本地已有 9 条，仍有 31 条待补充。5% RotD50 预筛结果与完整波组的 3% 单分量复核分开显示；尚不能视为完整 40 条已通过。现有 5 条天然波 + 2 条人工波的三水准谱图也保留在本目录。

| 路径 | 内容 |
| --- | --- |
| `PY/select_peer_rare_suite.py` | 官方工作簿提取、40 条预选、下载后波形复核 |
| `PY/plot_selected_spectra.py` | 现有 5+2 波的三水准反应谱与目标谱对比 |
| `PY/view_selection.py` | 利用已有选波数据更新离线图形页面 |
| `sources/` | 官方 NGA-West2 Flatfile 原始工作簿 |
| `output/peer_rare_40_selection/` | 预选数据、谱图、已导入 records/、下载清单及详细条件 |
| `output/selected_response_spectra/` | 现有 5+2 波的谱图与数据 |
| `tests/` | 反应谱算法验证 |

官方 Excel/ZIP、生成的选波输出和查看页面不提交到 Git，本地文件保留。新检出代码时先按 [sources/README.md](sources/README.md) 准备官方工作簿，再依次运行 `extract`、`select`、`verify` 生成选波数据与页面。

从项目根目录运行，Python 需包含 NumPy、Matplotlib、SciPy、Numba、OpenPyXL（当前 Miniconda 环境已具备）：

```powershell
# 下载 AT2 后补入并复核所选分量，更新查看页面
python "3.select waves/PY/select_peer_rare_suite.py" verify --motion-dir "D:/PEER下载目录"

# 仅更新查看页面，不进行谱计算
python "3.select waves/PY/view_selection.py"

# 重绘现有 5+2 条波的三水准谱图
python "3.select waves/PY/plot_selected_spectra.py"
```

重新预选时依次运行 `select_peer_rare_suite.py extract`、`select_peer_rare_suite.py select`、`select_peer_rare_suite.py verify`；这些步骤会更新本目录选波结果，均不启动 OpenSees。筛选条件和原始校核证据见 `output/peer_rare_40_selection/选波说明.md`。

选波程序复用 `2.multy-layer model/PY/results.py` 读取 AT2，结构响应计算仍由多层模型两个入口负责。需要用已复核的全部记录分析时，指定 `run_waves.py --wave-dir "3.select waves/output/peer_rare_40_selection/records" --gal 510`。

```powershell
python -m unittest discover -s "3.select waves/tests"
```
