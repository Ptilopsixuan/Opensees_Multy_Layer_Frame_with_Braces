"""Plot signed mean residual interstory drift after free vibration."""
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from results import table


def plot_res_drift(case_dir: Path) -> None:
    rows = table(case_dir, "drift_summary.csv")
    story = [int(row["story"]) for row in rows]
    drift = [100 * float(row["residual_mean_drift"]) for row in rows]
    fig, ax = plt.subplots(figsize=(5, 6))
    ax.plot(drift, story, "o-", color="firebrick")
    ax.axvline(0, color="gray", linewidth=0.8)
    ax.set(xlabel="Mean residual interstory drift (%)", ylabel="Story", yticks=story,
           title=f"{case_dir.parent.name.upper()} | {case_dir.name}")
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(case_dir / "residual_drift.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    plot_res_drift(Path(sys.argv[1]).resolve())
