"""功能二：按 PEER CSV 的 H1 和最终 Scale Factor 分析五类支撑。"""
from toolkit.runner.config import ROOT
from toolkit.runner.suites import SuiteSettings, main
from toolkit.console import configure_console

# peer_csv=None 时恢复指定目录的全部 AT2 统一 PGA 模式，gal 才生效。
SETTINGS = SuiteSettings(
    mode='waves',
    peer_csv=ROOT / 'waves/searchResults13458.csv',
    wave_dir=ROOT / 'waves/UnscaledAccRecord13458',
    gal=510,                  # 仅 peer_csv=None 时生效
    recursive=False,          # True 时包含子文件夹
    jobs=3,
    open_report=True,          # 完成后自动打开离线报告
)

if __name__ == '__main__':
    configure_console()
    raise SystemExit(main(SETTINGS))
