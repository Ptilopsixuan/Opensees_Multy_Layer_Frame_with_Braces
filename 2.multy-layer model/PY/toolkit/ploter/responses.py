"""绘制单个算例的峰值位移角、残余位移角和屋顶位移。"""
from pathlib import Path
import argparse
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FormatStrFormatter

from toolkit.results import roof_displacement_history, table


def plot_case_responses(case_dir: Path) -> None:
    rows = table(case_dir, 'drift_summary.csv')
    stories = [int(row['story']) for row in rows]
    title = f'{case_dir.parent.name.upper()} | {case_dir.name}'
    for residual, column, color, xlabel, filename in (
        (False, 'max_abs_drift', 'teal', 'Peak interstory drift (%)', 'max_drift.png'),
        (True, 'residual_drift', 'firebrick', 'Absolute residual interstory drift (%)', 'residual_drift.png'),
    ):
        values = [100 * (abs(float(row[column])) if residual else float(row[column])) for row in rows]
        fig, ax = plt.subplots(figsize=(5, 6))
        ax.plot(values, stories, 'o-', color=color)
        if residual:
            ax.axvline(0, color='gray', linewidth=0.8)
            ax.xaxis.set_major_formatter(FormatStrFormatter('%.2f'))
        ax.set(xlabel=xlabel, ylabel='Story', yticks=stories, title=title, xlim=(0, None))
        ax.grid(alpha=0.25)
        fig.tight_layout()
        fig.savefig(case_dir / filename, dpi=180)
        plt.close(fig)

    time, displacement = roof_displacement_history(case_dir)
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(time, displacement, color='steelblue', linewidth=0.8)
    ax.axhline(0, color='gray', linewidth=0.6)
    ax.set(xlabel='Time (s)', ylabel='Roof displacement (mm)', title=title, xlim=(time[0], time[-1]))
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(case_dir / 'roof_displacement.png', dpi=180)
    plt.close(fig)


if __name__ == '__main__':
    from toolkit import configure_console
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case_dir', type=Path)
    plot_case_responses(parser.parse_args().case_dir.resolve())
