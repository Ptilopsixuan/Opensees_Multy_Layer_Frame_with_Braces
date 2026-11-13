"""Plot peak absolute interstory drift."""
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from toolkit.results import table


def plot_max_drift(case_dir: Path) -> None:
    rows = table(case_dir, "drift_summary.csv")
    story = [int(row["story"]) for row in rows]
    drift = [100 * float(row["max_abs_drift"]) for row in rows]
    fig, ax = plt.subplots(figsize=(5, 6))
    ax.plot(drift, story, "o-", color="teal")
    ax.set(xlabel="Peak interstory drift (%)", ylabel="Story", yticks=story,
           title=f"{case_dir.parent.name.upper()} | {case_dir.name}")
    ax.set_xlim(left=0)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(case_dir / "max_drift.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    plot_max_drift(Path(sys.argv[1]).resolve())
