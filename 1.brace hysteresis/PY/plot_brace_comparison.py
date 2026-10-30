from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import matplotlib.pyplot as plt

sys.dont_write_bytecode = True

from plot_brace_hysteresis import OUTPUT_ROOT, load_brace_history


DEFAULT_CASE_NAMES = ("brb", "csc", "tsc", "lpsc", "bflp")
OUTPUT_PATH = OUTPUT_ROOT / "brace_hysteresis_comparison.png"
X_AXIS = "story_drift"  # "brace_strain": 支撑形变率；"story_drift": 层间位移角（均为 %）
X_AXIS_LABELS = {
    "brace_strain": "Brace axial strain (%)",
    "story_drift": "Story drift ratio (%)",
}
FRAME_HEIGHT_MM = 5490.0
FRAME_WIDTH_MM = 9140.0
RIGID_LENGTH_MM = 400.0


def net_diagonal_length() -> float:
    diagonal_length = (FRAME_HEIGHT_MM**2 + FRAME_WIDTH_MM**2) ** 0.5
    return diagonal_length - 2.0 * RIGID_LENGTH_MM


def only_history(case_name: str, output_root: Path = OUTPUT_ROOT) -> list[tuple[float, float]]:
    histories = load_brace_history(case_name, output_root)
    if len(histories) != 1:
        tags = ", ".join(sorted(histories))
        raise ValueError(f"{case_name} has multiple brace histories: {tags}")
    return next(iter(histories.values()))


def story_drift_percent(case_name: str, output_root: Path = OUTPUT_ROOT) -> list[float]:
    case_dir = output_root / case_name
    global_path = case_dir / "global_force_displacement.csv"
    with global_path.open(newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        required_columns = {"step", "control_disp_mm"}
        missing_columns = required_columns - set(reader.fieldnames or [])
        if missing_columns:
            missing = ", ".join(sorted(missing_columns))
            raise ValueError(f"Missing column(s) in {global_path}: {missing}")
        drift_by_step = {
            row["step"].strip(): float(row["control_disp_mm"]) / FRAME_HEIGHT_MM * 100.0
            for row in reader
        }

    # Match analysis steps so each drift value corresponds to its brace force.
    brace_path = case_dir / "brace_force_displacement.csv"
    with brace_path.open(newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        if "step" not in (reader.fieldnames or []):
            raise ValueError(f"Missing column(s) in {brace_path}: step")
        drift_percent = []
        for row in reader:
            step = row["step"].strip()
            if step not in drift_by_step:
                raise ValueError(f"Missing analysis step {step} in {global_path}")
            drift_percent.append(drift_by_step[step])
    return drift_percent


def plot_brace_comparison(case_names: tuple[str, ...], x_axis: str = X_AXIS,
                          output_root: Path = OUTPUT_ROOT) -> Path:
    if x_axis not in X_AXIS_LABELS:
        raise ValueError(f"Unknown x-axis {x_axis!r}; choose from {tuple(X_AXIS_LABELS)}")
    brace_length = net_diagonal_length()

    fig, ax = plt.subplots(figsize=(7.5, 5.2), constrained_layout=True)
    colors = ("#2b6cb0", "#c23b22", "#2f855a", "#805ad5", "#d69e2e")

    for index, case_name in enumerate(case_names):
        history = only_history(case_name, output_root)
        if x_axis == "brace_strain":
            x_percent = [deformation_mm / brace_length * 100.0 for deformation_mm, _ in history]
        else:
            x_percent = story_drift_percent(case_name, output_root)
        force_kn = [force_kn for _, force_kn in history]
        ax.plot(
            x_percent[:],#20],
            force_kn[:],#20],
            color=colors[index % len(colors)],
            linewidth=0.5,
            label=case_name.upper(),
        )

    ax.axhline(0.0, color="#888888", linewidth=0.8)
    ax.axvline(0.0, color="#888888", linewidth=0.8)
    ax.set_xlabel(X_AXIS_LABELS[x_axis])
    ax.set_ylabel("Brace axial force (kN)")
    ax.set_title("Brace hysteresis comparison")
    ax.grid(True, color="#dddddd", linewidth=0.6)
    ax.legend(frameon=False)

    output_path = output_root / OUTPUT_PATH.name
    fig.savefig(output_path, dpi=180)
    plt.close(fig)
    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compare brace hysteresis with a selectable x-axis.")
    parser.add_argument("case_names", nargs="*", help="Brace types to plot (default: all five).")
    parser.add_argument("--x-axis", choices=tuple(X_AXIS_LABELS), default=X_AXIS)
    parser.add_argument("--output-root", type=Path, default=OUTPUT_ROOT)
    args = parser.parse_args()
    case_names = tuple(args.case_names) or DEFAULT_CASE_NAMES
    saved_path = plot_brace_comparison(case_names, args.x_axis, args.output_root.resolve())
    print(f"Saved brace hysteresis comparison figure to {saved_path}")
