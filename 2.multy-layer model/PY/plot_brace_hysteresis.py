"""First-story force-strain loops; BFLP also includes a combined lateral response."""
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from results import drift_history, history, table


def plot_brace_hysteresis(case_dir: Path) -> None:
    info = table(case_dir, "brace_info.csv")
    indices = [i for i, row in enumerate(info) if int(row["story"]) == 1]
    force = history(case_dir, "brace_force.out")
    deformation = history(case_dir, "brace_deformation.out")
    if force.shape != deformation.shape or not np.allclose(force[:, 0], deformation[:, 0]):
        raise ValueError("Brace force/deformation histories do not align")
    count = 2 if len(indices) == 2 else 1
    fig, axes = plt.subplots(1, count, figsize=(6 * count, 4.5), squeeze=False)
    axial = axes[0, 0]
    for i in indices:
        tag = info[i]["element"]
        # 伸长率 = 轴向伸长 / 该支撑初始净长；乘以 100 后以百分数显示。
        length = float(info[i]["length_mm"])
        strain_percent = deformation[:, i+1] / length * 100
        axial.plot(strain_percent, force[:, i+1] / 1000, linewidth=0.8, label=f"Brace {tag}")
    axial.set(xlabel="Axial strain (%)", ylabel="Axial force (kN)", title="First-story axial response")
    axial.legend()
    axial.grid(alpha=0.25)
    if count == 2:
        time, drift, heights = drift_history(case_dir)
        if len(time) != len(force) or not np.allclose(time, force[:, 0]):
            raise ValueError("Floor and brace histories do not align")
        nodes = {row["tag"]: row for row in table(case_dir, "numbering.csv") if row["category"] == "node"}
        lateral_force = np.zeros(len(time))
        for i in indices:
            row = info[i]
            def x_of(tag: str) -> float:
                return float(nodes[tag]["details"].split()[0].split("=")[1])
            cosine = (x_of(row["node_j"]) - x_of(row["node_i"])) / float(row["length_mm"])
            lateral_force += force[:, i+1] * cosine
        combined = axes[0, 1]
        combined.plot(drift[:, 0] * heights[0], lateral_force / 1000, color="teal", linewidth=0.8)
        combined.set(xlabel="First-story displacement from gravity state (mm)",
                     ylabel="Projected brace resistance (kN)",
                     title=f"{case_dir.parent.name.upper()} pair: sum of horizontal components")
        combined.grid(alpha=0.25)
        np.savetxt(case_dir / "bflp_combined_hysteresis.csv",
                   np.column_stack((time, drift[:, 0] * heights[0], lateral_force)),
                   delimiter=",", header="time_s,story_displacement_mm,projected_resistance_N", comments="")
    fig.suptitle(f"{case_dir.parent.name.upper()} | {case_dir.name}")
    fig.tight_layout()
    fig.savefig(case_dir / "brace_hysteresis.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    plot_brace_hysteresis(Path(sys.argv[1]).resolve())
