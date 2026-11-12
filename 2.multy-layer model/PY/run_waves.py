"""功能二：waves 根目录的所有 AT2 统一调幅后，分析五类支撑。"""
from runner.suites import SuiteSettings, main

# 改 gal 即可更改统一 PGA；添加/删除 waves 根目录中的 AT2 即可更改波组。
# 默认不扫描 110gal/、300gal/、510gal/ 等子目录。
SETTINGS = SuiteSettings(mode='waves', gal=510, jobs=3)

if __name__ == '__main__':
    raise SystemExit(main(SETTINGS))
