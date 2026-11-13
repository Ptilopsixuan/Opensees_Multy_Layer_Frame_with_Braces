"""功能三：绘制指定地震动的加速度时程。修改下面的 SETTINGS 后直接运行。"""
from toolkit.ploter.wave_time_history import WavePlotSettings, main
from toolkit.runner.config import MODEL_DIR, ROOT
from toolkit.console import configure_console


SETTINGS = WavePlotSettings(
    waves=(
        'RSN1118_KOBE_TDO000.AT2',  # 文件名相对于 wave_dir；也可填写绝对路径
        # '另一条地震动.AT2',       # 可添加多条，每条波各画一张图
    ),
    wave_dir=ROOT / 'waves',
    gal=None,                     # None：原始波；510：调幅到 510 gal 后绘图
    units='gal',                  # 可选 'gal'、'g'、'm/s2'
    output=MODEL_DIR / 'output' / 'wave_time_histories',
    open_images=True,              # 保存后自动打开图片
)


if __name__ == '__main__':
    configure_console()
    raise SystemExit(main(SETTINGS))
