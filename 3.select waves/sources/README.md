# 官方 PEER 原始数据

此目录存放下载的 NGA-West2 官方工作簿。Excel 和 ZIP 文件体积较大，已加入 `.gitignore`；本地文件保留，Git 只保存获取说明。

1. 从 [PEER 官方数据库发布页](https://peer.berkeley.edu/research/databases/databases) 获取 Updated NGA-West2 Flatfiles 的 Part 1：[官方压缩包](https://apps.peer.berkeley.edu/publications/ngawest2_files/Updated_NGA_West2_flatfiles_part1.zip)。
2. 解压后将 `Updated_NGA_West2_Flatfile_RotD50_d050_public_version.xlsx` 放到本目录。
3. 从项目根目录依次运行 `3.select waves/PY/select_peer_rare_suite.py extract`、`select`、`verify`，即可重新生成选波结果。

程序会核对工作簿 SHA-256：

```text
80726e342a31cff99b66b30946415dd1b9ebbdca4e0d922af0b81eaf4b562b52
```

可用 `--flatfile` 指定其他存放位置。该工作簿用于 PEER 预选，不是 Kobe 和 waves 两个结构分析入口的运行依赖。
