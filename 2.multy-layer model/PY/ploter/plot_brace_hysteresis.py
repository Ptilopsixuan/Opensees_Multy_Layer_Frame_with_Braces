"""Plot all stories' brace hysteresis, individual figures and a panel overview."""
import argparse
import math
from pathlib import Path
import shutil
import sys

# 支持直接按文件路径运行，同时允许作为 ploter 模块导入。
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from results import brace_direction_cosines, drift_history, history, table


X_AXIS_LABELS = {"story_drift": "Story drift ratio (%)", "brace_strain": "Axial strain (%)"}


def _story_grid(stories: list[int]):
    columns = min(3, len(stories))
    rows = math.ceil(len(stories) / columns)
    fig, axes = plt.subplots(rows, columns, figsize=(4.5*columns, 3.6*rows),
                             squeeze=False, layout="constrained")
    for unused in axes.flat[len(stories):]:
        unused.set_visible(False)
    return fig, dict(zip(stories, axes.flat))


def plot_brace_hysteresis(case_dir: Path, story: int | None = None, x_axis: str = "story_drift",
                          *, reference_story: int = 1) -> None:
    """Load histories once. None plots all stories; reference_story owns legacy names."""
    if x_axis not in X_AXIS_LABELS:
        raise ValueError(f"Unknown x-axis: {x_axis}")
    time, drift, heights = drift_history(case_dir)
    focus = reference_story if story is None else story
    if not 1 <= focus <= len(heights):
        raise ValueError(f"Story {focus} is outside the model's floor range")
    stories = list(range(1, len(heights)+1)) if story is None else [story]
    info = table(case_dir, "brace_info.csv")
    indices_by_story = {s: [i for i, row in enumerate(info) if int(row["story"]) == s] for s in stories}
    for s, indices in indices_by_story.items():
        if not indices:
            raise ValueError(f"No braces recorded for story {s}")
    force = history(case_dir, "brace_force.out")
    deformation = history(case_dir, "brace_deformation.out")
    if force.shape[1] != len(info)+1:
        raise ValueError("Brace force columns do not match brace_info.csv")
    if force.shape != deformation.shape or not np.allclose(force[:, 0], deformation[:, 0]):
        raise ValueError("Brace force/deformation histories do not align")
    if len(force) != len(time) or not np.allclose(force[:, 0], time, atol=1e-8, rtol=0):
        raise ValueError("Floor and brace histories do not align")
    cosines = brace_direction_cosines(case_dir, info)
    destination = case_dir / "hysteresis"
    destination.mkdir(exist_ok=True)
    title = f"{case_dir.parent.name.upper()} | {case_dir.name}"

    def style(ax, s, combined=False):
        ax.set(xlabel=X_AXIS_LABELS["story_drift" if combined else x_axis],
               ylabel="Projected resistance (kN)" if combined else "Axial force (kN)",
               title=f"Story {s}" + (": horizontal sum" if combined else ": axial response"))
        ax.grid(alpha=0.25)
        ax.tick_params(labelsize=8)
        ax.xaxis.label.set_size(9)
        ax.yaxis.label.set_size(9)
        ax.title.set_size(10)

    def draw_axial(ax, s):
        for i in indices_by_story[s]:
            length = float(info[i]["length_mm"])
            x = drift[:, s-1]*100 if x_axis == "story_drift" else deformation[:, i+1]/length*100
            ax.plot(x, force[:, i+1]/1000, linewidth=0.8, label=f"Brace {info[i]['element']}")
        style(ax, s)
        ax.legend(fontsize=7)

    overview, axial_axes = _story_grid(stories) if story is None else (None, {})
    paired = [s for s in stories if len(indices_by_story[s]) == 2]
    combined_overview, combined_axes = _story_grid(paired) if story is None and paired else (None, {})
    for s in stories:
        fig, ax = plt.subplots(figsize=(6, 4.5), layout="constrained")
        draw_axial(ax, s)
        fig.suptitle(title)
        path = destination / f"brace_hysteresis_story_{s}.png"
        fig.savefig(path, dpi=180)
        plt.close(fig)
        if s == focus:
            shutil.copyfile(path, case_dir / "brace_hysteresis.png")
        if overview is not None:
            draw_axial(axial_axes[s], s)
        if s in paired:
            lateral_force = sum((force[:, i+1]*cosines[i] for i in indices_by_story[s]),
                                start=np.zeros(len(time)))
            fig, ax = plt.subplots(figsize=(6, 4.5), layout="constrained")
            ax.plot(drift[:, s-1]*100, lateral_force/1000, color="teal", linewidth=0.8)
            style(ax, s, combined=True)
            fig.suptitle(title)
            path = destination / f"bflp_combined_hysteresis_story_{s}.png"
            fig.savefig(path, dpi=180)
            plt.close(fig)
            if s == focus:
                shutil.copyfile(path, case_dir / "bflp_combined_hysteresis.png")
                np.savetxt(case_dir / "bflp_combined_hysteresis.csv",
                           np.column_stack((time, drift[:, s-1]*heights[s-1], lateral_force)),
                           delimiter=",", header="time_s,story_displacement_mm,projected_resistance_N", comments="")
            if combined_overview is not None:
                combined_axes[s].plot(drift[:, s-1]*100, lateral_force/1000, color="teal", linewidth=0.8)
                style(combined_axes[s], s, combined=True)
    for fig, name in [(overview, "brace_hysteresis_all_stories.png"),
                      (combined_overview, "bflp_combined_hysteresis_all_stories.png")]:
        if fig is not None:
            fig.suptitle(title, fontsize=12)
            fig.savefig(case_dir / name, dpi=180)
            plt.close(fig)
    print(f"Saved hysteresis stories {', '.join(map(str, stories))}: {destination}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_dir", type=Path)
    parser.add_argument("--story", type=int, help="Plot one story; omit to plot all stories")
    parser.add_argument("--x-axis", choices=tuple(X_AXIS_LABELS), default="story_drift")
    args = parser.parse_args()
    plot_brace_hysteresis(args.case_dir.resolve(), args.story, args.x_axis)
