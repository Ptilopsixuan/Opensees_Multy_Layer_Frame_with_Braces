from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib.pyplot as plt

sys.dont_write_bytecode = True

from plot_brace_hysteresis import DEFAULT_X_AXIS, OUTPUT_ROOT, X_AXIS_LABELS, load_brace_history


DEFAULT_CASE_NAMES = ("brb", "csc", "tsc", "lpsc", "bflp")
OUTPUT_PATH = OUTPUT_ROOT / "brace_hysteresis_comparison.png"
X_AXIS = DEFAULT_X_AXIS


def only_history(case_name: str, output_root: Path = OUTPUT_ROOT,
                 x_axis: str = X_AXIS) -> list[tuple[float, float]]:
    histories = load_brace_history(case_name, output_root, x_axis)
    if len(histories) != 1:
        tags = ", ".join(sorted(histories))
        raise ValueError(f"{case_name} has multiple brace histories: {tags}")
    return next(iter(histories.values()))


def plot_brace_comparison(case_names: tuple[str, ...], x_axis: str = X_AXIS,
                          output_root: Path = OUTPUT_ROOT) -> Path:
    if x_axis not in X_AXIS_LABELS:
        raise ValueError(f"Unknown x-axis {x_axis!r}; choose from {tuple(X_AXIS_LABELS)}")

    fig, ax = plt.subplots(figsize=(7.5, 5.2), constrained_layout=True)
    colors = ("#2b6cb0", "#c23b22", "#2f855a", "#805ad5", "#d69e2e")

    for index, case_name in enumerate(case_names):
        history = only_history(case_name, output_root, x_axis)
        x_percent = [x_percent for x_percent, _ in history]
        force_kn = [force_kn for _, force_kn in history]
        # # draw initial stiffness
        # if case_name == "bflp" or case_name == "tsc":
        #     ax.plot(
        #         x_percent[:50],
        #         force_kn[:50],
        #         color=colors[index % len(colors)],
        #         linewidth=0.5,
        #         label=case_name.upper(),
        #     )
        # else:
        #     ax.plot(
        #         x_percent[:20],
        #         force_kn[:20],
        #         color=colors[index % len(colors)],
        #         linewidth=0.5,
        #         label=case_name.upper(),
        #     )

        # draw complete hysteresis loop
        ax.plot(
            x_percent[:],
            force_kn[:],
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
