"""功能一：Kobe 波 X 三档强度 X 五类支撑。修改 SETTINGS 后直接运行。"""
from toolkit.runner.suites import SuiteSettings, main
from toolkit.console import configure_console

# levels：目标 PGA，单位 gal；jobs：同时计算的进程数。
SETTINGS = SuiteSettings(mode='kobe', levels=(110, 300, 510), jobs=3, open_report=True)

if __name__ == '__main__':
    configure_console()
    raise SystemExit(main(SETTINGS))
