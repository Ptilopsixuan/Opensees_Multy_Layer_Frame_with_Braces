"""功能二：waves 根目录的所有 AT2 统一调幅后，分析五类支撑。"""
from toolkit.runner.config import ROOT
from toolkit.runner.suites import SuiteSettings, main
from toolkit.console import configure_console

# 改 gal 即可更改统一 PGA；添加/删除 waves 根目录中的 AT2 即可更改波组。
# 默认不扫描 110gal/、300gal/、510gal/ 等子目录。
SETTINGS = SuiteSettings(
    mode='waves',
    wave_dir=ROOT / 'waves',  # 可改为其他 AT2 文件夹的绝对路径
    gal=510,                  # 每条波分别调幅到这个 PGA，单位 gal
    recursive=False,          # True 时包含子文件夹
    jobs=3,
    open_report=True,          # 完成后自动打开离线报告
)

if __name__ == '__main__':
    configure_console()
    raise SystemExit(main(SETTINGS))
