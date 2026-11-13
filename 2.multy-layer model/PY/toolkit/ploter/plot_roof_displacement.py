"""Plot roof displacement from an existing floor_disp.out response history."""
import argparse
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from toolkit.results import roof_displacement_history


def plot_roof_displacement(case_dir: Path) -> None:
    time, displacement = roof_displacement_history(case_dir)
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(time, displacement, color="steelblue", linewidth=0.8)
    ax.axhline(0, color="gray", linewidth=0.6)
    ax.set(xlabel="Time (s)", ylabel="Roof displacement (mm)",
           title=f"{case_dir.parent.name.upper()} | {case_dir.name}",
           xlim=(time[0], time[-1]))
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(case_dir / "roof_displacement.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_dir", type=Path, help="Case directory containing floor_disp.out")
    case_dir = parser.parse_args().case_dir.resolve()
    plot_roof_displacement(case_dir)
    print(f"Saved {case_dir / 'roof_displacement.png'}")
