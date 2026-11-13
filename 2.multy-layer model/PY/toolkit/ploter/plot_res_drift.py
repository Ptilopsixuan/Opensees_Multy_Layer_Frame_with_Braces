"""Plot the absolute midpoint of free-vibration interstory drift extrema."""
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FormatStrFormatter

from toolkit.results import table


def plot_res_drift(case_dir: Path) -> None:
    rows = table(case_dir, "drift_summary.csv")
    story = [int(row["story"]) for row in rows]
    drift = [100 * abs(float(row["residual_drift"])) for row in rows]
    fig, ax = plt.subplots(figsize=(5, 6))
    ax.plot(drift, story, "o-", color="firebrick")
    ax.axvline(0, color="gray", linewidth=0.8)
    ax.set(xlabel="Absolute residual interstory drift (%)", ylabel="Story", yticks=story,
           title=f"{case_dir.parent.name.upper()} | {case_dir.name}")
    ax.set_xlim(left=0)
    ax.xaxis.set_major_formatter(FormatStrFormatter("%.2f"))
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(case_dir / "residual_drift.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    plot_res_drift(Path(sys.argv[1]).resolve())
