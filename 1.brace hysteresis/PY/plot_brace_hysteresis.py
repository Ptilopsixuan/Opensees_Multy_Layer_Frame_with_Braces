from __future__ import annotations

import csv
import argparse
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


CURRENT_DIR = Path(__file__).resolve().parent.parent
OUTPUT_ROOT = CURRENT_DIR / "output"

DEFAULT_CASE_NAME = "bflp"
CASE_NAME = DEFAULT_CASE_NAME
CASE_LABEL = CASE_NAME.upper()


def load_brace_history(case_name: str, output_root: Path = OUTPUT_ROOT) -> dict[str, list[tuple[float, float]]]:
    csv_path = output_root / case_name / "brace_force_displacement.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Missing result file: {csv_path}")

    histories: dict[str, list[tuple[float, float]]] = defaultdict(list)
    with csv_path.open(newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        required_columns = {"brace_tag", "brace_deformation_mm", "brace_force_N"}
        missing_columns = required_columns - set(reader.fieldnames or [])
        if missing_columns:
            missing = ", ".join(sorted(missing_columns))
            raise ValueError(f"Missing column(s) in {csv_path}: {missing}")

        for row in reader:
            brace_tag = row["brace_tag"].strip()
            deformation_mm = float(row["brace_deformation_mm"])
            force_kn = float(row["brace_force_N"]) / 1000.0
            histories[brace_tag].append((deformation_mm, force_kn))

    if not histories:
        raise ValueError(f"No brace history rows found in {csv_path}")
    return histories


def plot_brace_hysteresis(brace_length: float, case_name: str = CASE_NAME,
                          output_root: Path = OUTPUT_ROOT) -> Path:
    histories = load_brace_history(case_name, output_root)

    fig, ax = plt.subplots(figsize=(7, 5), constrained_layout=True)
    colors = ("#2b6cb0", "#c23b22", "#2f855a", "#efe63a", "#805ad5")

    for index, (brace_tag, history) in enumerate(sorted(histories.items())):
        deformation_strain = [point[0] / brace_length * 100 for point in history]
        force_kn = [point[1] for point in history]
        label = f"{case_name.upper()} brace {brace_tag}"
        ax.plot(
            deformation_strain,
            force_kn,
            color=colors[index % len(colors)],
            linewidth=1.15,
            label=label,
        )

    ax.axhline(0.0, color="#888888", linewidth=0.8)
    ax.axvline(0.0, color="#888888", linewidth=0.8)
    ax.set_xlabel("Brace axial strain (%)")
    ax.set_ylabel("Brace axial force (kN)")
    ax.set_title("Brace hysteresis")
    ax.grid(True, color="#dddddd", linewidth=0.6)
    ax.legend(frameon=False)

    output_path = output_root / case_name / "brace_hysteresis.png"
    fig.savefig(output_path, dpi=180)
    plt.close(fig)
    if case_name == "bflp":
        plot_bflp_branches(output_root / case_name)
    return output_path


def plot_bflp_branches(case_dir: Path) -> None:
    """Show individual axial forces and the summed horizontal brace resistance."""
    individual = case_dir / "brace_individual_response.csv"
    combined = case_dir / "bflp_combined_hysteresis.csv"
    if individual.exists():
        histories = defaultdict(list)
        with individual.open(newline="", encoding="utf-8") as stream:
            for row in csv.DictReader(stream):
                histories[row["brace_tag"]].append((float(row["brace_strain"])*100,
                                                     float(row["brace_force_N"])/1000))
        fig, ax = plt.subplots(figsize=(7, 5), constrained_layout=True)
        for tag, values in histories.items():
            ax.plot([x for x, _ in values], [y for _, y in values], lw=1, label=f"Brace {tag}")
        ax.set(xlabel="Axial strain (%)", ylabel="Axial force (kN)", title="BFLP: individual diagonal responses")
        ax.legend(frameon=False)
        ax.grid(alpha=.25)
        fig.savefig(case_dir / "bflp_axial_hysteresis.png", dpi=180)
        plt.close(fig)
    if combined.exists():
        with combined.open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        fig, ax = plt.subplots(figsize=(7, 5), constrained_layout=True)
        ax.plot([float(row["story_displacement_mm"]) for row in rows],
                [float(row["projected_resistance_N"])/1000 for row in rows], color="teal", lw=1)
        ax.set(xlabel="Story displacement (mm)", ylabel="Sum of brace horizontal forces (kN)",
               title="BFLP: combined horizontal response")
        ax.grid(alpha=.25)
        fig.savefig(case_dir / "bflp_combined_hysteresis.png", dpi=180)
        plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Plot single-story brace hysteresis.")
    parser.add_argument("case_name", nargs="?", default=DEFAULT_CASE_NAME)
    parser.add_argument("--output-root", type=Path, default=OUTPUT_ROOT)
    args = parser.parse_args()
    h = 5490
    w = 9140
    diagonal_length = (h**2 + w**2) ** 0.5
    net_diagonal_length = diagonal_length - 2.0 * 400.0
    saved_path = plot_brace_hysteresis(net_diagonal_length, args.case_name, args.output_root.resolve())
    print(f"Saved brace hysteresis figure to {saved_path}")
