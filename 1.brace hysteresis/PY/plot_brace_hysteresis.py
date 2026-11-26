from __future__ import annotations

import csv
import argparse
import shutil
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator


CURRENT_DIR = Path(__file__).resolve().parent.parent
OUTPUT_ROOT = CURRENT_DIR / "output"

DEFAULT_CASE_NAME = "bflp"
CASE_NAME = DEFAULT_CASE_NAME
CASE_LABEL = CASE_NAME.upper()
DEFAULT_X_AXIS = "story_drift"
X_AXIS_LABELS = {
    "brace_strain": "Brace axial strain (%)",
    "story_drift": "Story drift ratio (%)",
}


def shared_force_ticks(output_root: Path = OUTPUT_ROOT) -> tuple[float, ...]:
    """Use one symmetric force scale for every individual hysteresis figure."""
    peak_force_kn = 0.0
    for filename, force_column in (
        ("brace_force_displacement.csv", "brace_force_N"),
        ("brace_individual_response.csv", "brace_force_N"),
        ("bflp_combined_hysteresis.csv", "projected_resistance_N"),
    ):
        for csv_path in output_root.glob(f"*/{filename}"):
            with csv_path.open(newline="", encoding="utf-8") as stream:
                for row in csv.DictReader(stream):
                    peak_force_kn = max(peak_force_kn, abs(float(row[force_column])) / 1000)
    # Round the peak force outwards to readable, equally spaced tick marks.
    extent = max(peak_force_kn, 1.0)
    locator = MaxNLocator(nbins=10, symmetric=True, steps=[1, 2, 2.5, 5, 10])
    return tuple(float(tick) for tick in locator.tick_values(-extent, extent))


def frame_height_mm(case_dir: Path) -> float:
    with (case_dir / "frame_nodes.csv").open(newline="", encoding="utf-8") as stream:
        elevations = [float(row["y_mm"]) for row in csv.DictReader(stream)]
    height = max(elevations) - min(elevations)
    if not 0 < height < float("inf"):
        raise ValueError(f"Invalid frame height in {case_dir / 'frame_nodes.csv'}")
    return height


def story_drift_by_step(case_dir: Path) -> dict[str, float]:
    height = frame_height_mm(case_dir)
    with (case_dir / "global_force_displacement.csv").open(newline="", encoding="utf-8") as stream:
        return {row["step"].strip(): float(row["control_disp_mm"]) / height * 100
                for row in csv.DictReader(stream)}


def load_brace_history(case_name: str, output_root: Path = OUTPUT_ROOT,
                       x_axis: str | None = None) -> dict[str, list[tuple[float, float]]]:
    """Load force histories with raw axial displacement or the selected percentage axis."""
    if x_axis is not None and x_axis not in X_AXIS_LABELS:
        raise ValueError(f"Unknown x-axis: {x_axis}")
    drift = story_drift_by_step(output_root / case_name) if x_axis == "story_drift" else {}
    csv_path = output_root / case_name / "brace_force_displacement.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Missing result file: {csv_path}")

    histories: dict[str, list[tuple[float, float]]] = defaultdict(list)
    with csv_path.open(newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        required_columns = {"brace_tag", "brace_deformation_mm", "brace_force_N"}
        if x_axis == "story_drift":
            required_columns.add("step")
        elif x_axis == "brace_strain":
            required_columns.add("brace_strain")
        missing_columns = required_columns - set(reader.fieldnames or [])
        if missing_columns:
            missing = ", ".join(sorted(missing_columns))
            raise ValueError(f"Missing column(s) in {csv_path}: {missing}")

        for row in reader:
            brace_tag = row["brace_tag"].strip()
            if x_axis == "story_drift":
                step = row["step"].strip()
                if step not in drift:
                    raise ValueError(f"Missing analysis step {step} in {csv_path.parent / 'global_force_displacement.csv'}")
                x_value = drift[step]
            elif x_axis == "brace_strain":
                x_value = float(row["brace_strain"]) * 100
            else:
                x_value = float(row["brace_deformation_mm"])
            force_kn = float(row["brace_force_N"]) / 1000.0
            histories[brace_tag].append((x_value, force_kn))

    if not histories:
        raise ValueError(f"No brace history rows found in {csv_path}")
    return histories


def plot_brace_hysteresis(case_name: str = CASE_NAME, output_root: Path = OUTPUT_ROOT,
                          x_axis: str = DEFAULT_X_AXIS, *,
                          y_ticks: tuple[float, ...] | None = None) -> Path:
    histories = load_brace_history(case_name, output_root, x_axis)
    if y_ticks is None:
        y_ticks = shared_force_ticks(output_root)

    fig, ax = plt.subplots(figsize=(7, 5), constrained_layout=True)
    colors = ("#2b6cb0", "#c23b22", "#2f855a", "#efe63a", "#805ad5")

    for index, (brace_tag, history) in enumerate(sorted(histories.items())):
        x_percent = [point[0] for point in history]
        force_kn = [point[1] for point in history]
        label = f"{case_name.upper()} brace {brace_tag}"
        ax.plot(
            x_percent,
            force_kn,
            color=colors[index % len(colors)],
            linewidth=1.15,
            label=label,
        )

    ax.axhline(0.0, color="#888888", linewidth=0.8)
    ax.axvline(0.0, color="#888888", linewidth=0.8)
    ax.set_xlabel(X_AXIS_LABELS[x_axis])
    ax.set_ylabel("Brace axial force (kN)")
    ax.set_yticks(y_ticks)
    ax.set_ylim(y_ticks[0], y_ticks[-1])
    ax.set_title("Brace hysteresis")
    ax.grid(True, color="#dddddd", linewidth=0.6)
    ax.legend(frameon=False)

    output_path = output_root / case_name / "brace_hysteresis.png"
    fig.savefig(output_path, dpi=180)
    plt.close(fig)
    # Keep the familiar top-level image identical to the per-case figure.
    shutil.copyfile(output_path, output_root / f"{case_name}.png")
    if case_name == "bflp":
        plot_bflp_branches(output_root / case_name, x_axis, y_ticks=y_ticks)
    return output_path


def plot_bflp_branches(case_dir: Path, x_axis: str = DEFAULT_X_AXIS, *,
                       y_ticks: tuple[float, ...] | None = None) -> None:
    """Show individual axial forces and the summed horizontal brace resistance."""
    if y_ticks is None:
        y_ticks = shared_force_ticks(case_dir.parent)
    individual = case_dir / "brace_individual_response.csv"
    combined = case_dir / "bflp_combined_hysteresis.csv"
    if individual.exists():
        drift = story_drift_by_step(case_dir) if x_axis == "story_drift" else {}
        histories = defaultdict(list)
        with individual.open(newline="", encoding="utf-8") as stream:
            for row in csv.DictReader(stream):
                x_value = drift[row["step"].strip()] if x_axis == "story_drift" else float(row["brace_strain"])*100
                histories[row["brace_tag"]].append((x_value, float(row["brace_force_N"])/1000))
        fig, ax = plt.subplots(figsize=(7, 5), constrained_layout=True)
        for tag, values in histories.items():
            ax.plot([x for x, _ in values], [y for _, y in values], lw=1, label=f"Brace {tag}")
        ax.set(xlabel=X_AXIS_LABELS[x_axis], ylabel="Axial force (kN)", title="BFLP: individual diagonal responses")
        ax.set_yticks(y_ticks)
        ax.set_ylim(y_ticks[0], y_ticks[-1])
        ax.legend(frameon=False)
        ax.grid(alpha=.25)
        fig.savefig(case_dir / "bflp_axial_hysteresis.png", dpi=180)
        plt.close(fig)
    if combined.exists():
        with combined.open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        height = frame_height_mm(case_dir)
        fig, ax = plt.subplots(figsize=(7, 5), constrained_layout=True)
        ax.plot([float(row["story_displacement_mm"])/height*100 for row in rows],
                [float(row["projected_resistance_N"])/1000 for row in rows], color="teal", lw=1)
        ax.set(xlabel=X_AXIS_LABELS["story_drift"], ylabel="Sum of brace horizontal forces (kN)",
               title="BFLP: combined horizontal response")
        ax.set_yticks(y_ticks)
        ax.set_ylim(y_ticks[0], y_ticks[-1])
        ax.grid(alpha=.25)
        fig.savefig(case_dir / "bflp_combined_hysteresis.png", dpi=180)
        plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Plot single-story brace hysteresis.")
    parser.add_argument("case_name", nargs="?", default=DEFAULT_CASE_NAME)
    parser.add_argument("--output-root", type=Path, default=OUTPUT_ROOT)
    parser.add_argument("--x-axis", choices=tuple(X_AXIS_LABELS), default=DEFAULT_X_AXIS)
    args = parser.parse_args()
    saved_path = plot_brace_hysteresis(args.case_name, args.output_root.resolve(), args.x_axis)
    print(f"Saved brace hysteresis figure to {saved_path}")
