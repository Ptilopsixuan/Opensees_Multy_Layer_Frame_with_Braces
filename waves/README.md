# 地震波输入

- 根目录：五条天然AT2，保持原始数值、步长和完整时长。
- 110gal/、300gal/、510gal/：各两条对应水准人工AT2。
- selected_suite.json：每个水准明确的七条输入，以及SHA-256校验值。

全部记录以 g 为单位，保留原始数值、步长、完整时长及文件字节。它们作为计算输入随代码保存，输出图像和求解结果由 Git 忽略。`.gitattributes` 禁止转换 AT2 换行，保证波组清单的 SHA-256 校验可复现。

日常入口：

- `2.multy-layer model/PY/run_kobe.py`：仅 Kobe 波 × 三水准 × 五类支撑，共 15 工况。
- `2.multy-layer model/PY/run_waves.py`：默认只读取本目录顶层的 5 条天然波，统一调幅到指定 PGA 后分析五类支撑。

子目录中的人工波与 `selected_suite.json` 用于现有 5+2 波的三水准反应谱和旧 105 工况复现；不得将全部 11 条波与三档强度交叉组合。300 gal 沿用现有程序近似值。旧批次入口移至 `2.multy-layer model/PY/legacy/run_selected_waves.py`，日常不需要运行。
