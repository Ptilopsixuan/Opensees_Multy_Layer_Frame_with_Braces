"""First-story force-strain loops; save BFLP's combined lateral response separately."""
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from results import brace_lateral_history, history, table


def plot_brace_hysteresis(case_dir: Path) -> None:
    info = table(case_dir, "brace_info.csv")
    indices = [i for i, row in enumerate(info) if int(row["story"]) == 1]
    force = history(case_dir, "brace_force.out")
    deformation = history(case_dir, "brace_deformation.out")
    if force.shape != deformation.shape or not np.allclose(force[:, 0], deformation[:, 0]):
        raise ValueError("Brace force/deformation histories do not align")
    fig, axial = plt.subplots(figsize=(6, 4.5))
    for i in indices:
        tag = info[i]["element"]
        # 伸长率 = 轴向伸长 / 该支撑初始净长；乘以 100 后以百分数显示。
        length = float(info[i]["length_mm"])
        strain_percent = deformation[:, i+1] / length * 100
        axial.plot(strain_percent, force[:, i+1] / 1000, linewidth=0.8, label=f"Brace {tag}")
    axial.set(xlabel="Axial strain (%)", ylabel="Axial force (kN)", title="First-story axial response")
    axial.legend()
    axial.grid(alpha=0.25)
    fig.suptitle(f"{case_dir.parent.name.upper()} | {case_dir.name}")
    fig.tight_layout()
    fig.savefig(case_dir / "brace_hysteresis.png", dpi=180)
    plt.close(fig)
    if len(indices) == 2:
        time, displacement, lateral_force = brace_lateral_history(case_dir)
        fig, combined = plt.subplots(figsize=(6, 4.5))
        combined.plot(displacement, lateral_force / 1000, color="teal", linewidth=0.8)
        combined.set(xlabel="First-story displacement from gravity state (mm)",
                     ylabel="Projected brace resistance (kN)",
                     title=f"{case_dir.parent.name.upper()} pair: sum of horizontal components")
        combined.grid(alpha=0.25)
        fig.suptitle(f"{case_dir.parent.name.upper()} | {case_dir.name}")
        fig.tight_layout()
        fig.savefig(case_dir / "bflp_combined_hysteresis.png", dpi=180)
        plt.close(fig)
        np.savetxt(case_dir / "bflp_combined_hysteresis.csv",
                   np.column_stack((time, displacement, lateral_force)),
                   delimiter=",", header="time_s,story_displacement_mm,projected_resistance_N", comments="")


if __name__ == "__main__":
    plot_brace_hysteresis(Path(sys.argv[1]).resolve())
