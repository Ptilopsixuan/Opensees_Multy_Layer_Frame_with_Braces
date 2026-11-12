"""功能一：Kobe 波 × 三档强度 × 五类支撑。修改 SETTINGS 后直接运行。"""
from runner.suites import SuiteSettings, main

SETTINGS = SuiteSettings(mode='kobe', levels=(110, 300, 510), jobs=3)

if __name__ == '__main__':
    raise SystemExit(main(SETTINGS))
