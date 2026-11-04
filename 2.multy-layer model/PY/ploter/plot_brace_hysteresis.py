"""Plot brace hysteresis against story drift by default."""
import argparse
from pathlib import Path
import sys

# 支持直接按文件路径运行，同时允许作为 ploter 模块导入。
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from results import brace_lateral_history, drift_history, history, table


X_AXIS_LABELS = {"story_drift": "Story drift ratio (%)", "brace_strain": "Axial strain (%)"}


def plot_brace_hysteresis(case_dir: Path, story: int = 1, x_axis: str = "story_drift") -> None:
    if x_axis not in X_AXIS_LABELS:
        raise ValueError(f"Unknown x-axis: {x_axis}")
    time, drift, heights = drift_history(case_dir)
    if not 1 <= story <= len(heights):
        raise ValueError(f"Story {story} is outside the model's floor range")
    info = table(case_dir, "brace_info.csv")
    indices = [i for i, row in enumerate(info) if int(row["story"]) == story]
    if not indices:
        raise ValueError(f"No braces recorded for story {story}")
    force = history(case_dir, "brace_force.out")
    deformation = history(case_dir, "brace_deformation.out")
    if force.shape != deformation.shape or not np.allclose(force[:, 0], deformation[:, 0]):
        raise ValueError("Brace force/deformation histories do not align")
    if len(force) != len(time) or not np.allclose(force[:, 0], time, atol=1e-8, rtol=0):
        raise ValueError("Floor and brace histories do not align")
    fig, axial = plt.subplots(figsize=(6, 4.5))
    for i in indices:
        tag = info[i]["element"]
        length = float(info[i]["length_mm"])
        x_percent = drift[:, story-1] * 100 if x_axis == "story_drift" else deformation[:, i+1] / length * 100
        axial.plot(x_percent, force[:, i+1] / 1000, linewidth=0.8, label=f"Brace {tag}")
    axial.set(xlabel=X_AXIS_LABELS[x_axis], ylabel="Axial force (kN)", title=f"Story {story} axial response")
    axial.legend()
    axial.grid(alpha=0.25)
    fig.suptitle(f"{case_dir.parent.name.upper()} | {case_dir.name}")
    fig.tight_layout()
    fig.savefig(case_dir / "brace_hysteresis.png", dpi=180)
    plt.close(fig)
    if len(indices) == 2:
        time, displacement, lateral_force = brace_lateral_history(case_dir, story)
        fig, combined = plt.subplots(figsize=(6, 4.5))
        combined.plot(displacement / heights[story-1] * 100, lateral_force / 1000, color="teal", linewidth=0.8)
        combined.set(xlabel=X_AXIS_LABELS["story_drift"],
                     ylabel="Projected brace resistance (kN)",
                     title=f"{case_dir.parent.name.upper()} story {story}: sum of horizontal components")
        combined.grid(alpha=0.25)
        fig.suptitle(f"{case_dir.parent.name.upper()} | {case_dir.name}")
        fig.tight_layout()
        fig.savefig(case_dir / "bflp_combined_hysteresis.png", dpi=180)
        plt.close(fig)
        np.savetxt(case_dir / "bflp_combined_hysteresis.csv",
                   np.column_stack((time, displacement, lateral_force)),
                   delimiter=",", header="time_s,story_displacement_mm,projected_resistance_N", comments="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_dir", type=Path)
    parser.add_argument("--story", type=int, default=1)
    parser.add_argument("--x-axis", choices=tuple(X_AXIS_LABELS), default="story_drift")
    args = parser.parse_args()
    plot_brace_hysteresis(args.case_dir.resolve(), args.story, args.x_axis)
