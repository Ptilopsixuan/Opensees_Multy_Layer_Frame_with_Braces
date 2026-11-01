"""Draw physical frame layouts exported by completed cyclic analyses."""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUTPUT_ROOT = Path(__file__).resolve().parents[1] / "output"
BRACES = ("brb", "csc", "tsc", "lpsc", "bflp")


def build_model_geometry(case_dir: Path) -> tuple[dict, list]:
    with (case_dir / "status.csv").open(newline="", encoding="utf-8") as stream:
        status = {row["key"]: row["value"] for row in csv.DictReader(stream)}
    if status.get("status") != "completed":
        raise RuntimeError(f"Run the analysis successfully before plotting geometry: {case_dir}")
    with (case_dir / "frame_nodes.csv").open(newline="", encoding="utf-8") as stream:
        nodes = {int(row["node_tag"]): (float(row["x_mm"]), float(row["y_mm"]))
                 for row in csv.DictReader(stream)}
    with (case_dir / "frame_elements.csv").open(newline="", encoding="utf-8") as stream:
        elements = [(int(row["element_tag"]), int(row["node_i"]), int(row["node_j"]))
                    for row in csv.DictReader(stream)]
    return nodes, elements


def plot_frame_geometry(kind: str = "brb", output_root: Path = OUTPUT_ROOT) -> Path:
    if kind not in BRACES:
        raise ValueError(f"Unknown brace type: {kind}")
    output_root = Path(output_root).resolve()
    nodes, elements = build_model_geometry(output_root / kind)
    fig, ax = plt.subplots(figsize=(9, 5.6), constrained_layout=True)
    end_label_offsets = {
        1001: (-32, 0), 1003: (-32, 0), 1004: (32, 0), 1006: (32, 0),
        2001: (0, 20), 2003: (0, 20),
        3001: (-10, -32), 3003: (10, 42), 3004: (10, -32), 3006: (-10, 42),
    }

    for tag, node_i, node_j in elements:
        xi, yi = nodes[node_i]
        xj, yj = nodes[node_j]
        core = tag in (3002, 3005)
        arm = tag in (3001, 3003, 3004, 3006)
        color = "#c23b22" if core else "#2b6cb0" if arm else "#666666"
        ax.plot([xi, xj], [yi, yj], color=color, linewidth=2.5 if core or arm else 1.8)
        length = math.hypot(xj - xi, yj - yi)
        fraction = 0.6 if core else 0.5
        offset = 12
        dx, dy = -(yj - yi) / length * offset, (xj - xi) / length * offset
        if tag == 1005:
            dx, dy = 16, 0
        # Separate labels around the short rigid segments at the four corners.
        dx, dy = end_label_offsets.get(tag, (dx, dy))
        ax.annotate(str(tag), (xi + fraction * (xj - xi), yi + fraction * (yj - yi)),
                    xytext=(dx, dy), textcoords="offset points", color=color,
                    fontsize=8, ha="center", va="center",
                    bbox=dict(facecolor="white", edgecolor="none", pad=0.3),
                    arrowprops=dict(arrowstyle="-", color=color, linewidth=0.5) if arm else None)
    for tag, (x, y) in nodes.items():
        ax.scatter([x], [y], s=20, color="black", zorder=3)
        if 101 <= tag <= 104:
            offset, align = (-8, -3), "right"
        elif 105 <= tag <= 108:
            offset, align = (8, -3), "left"
        elif tag in (201, 202):
            offset, align = (0, 8), "center"
        elif tag in (302, 304):
            offset, align = (-10, -12 if tag == 302 else 12), "right"
        else:
            offset, align = (10, -10), "left"
        ax.annotate(str(tag), (x, y), xytext=offset, textcoords="offset points",
                    fontsize=8, ha=align)

    crossed = kind == "bflp"
    ax.set_aspect("equal", adjustable="box")
    ax.set(xlabel="x (mm)", ylabel="y (mm)",
           title="BFLP: crossed braces" if crossed else "Single diagonal: BRB / CSC / TSC / LPSC")
    ax.margins(0.12)
    ax.grid(True, color="#dddddd", linewidth=0.6)
    filename = "frame_geometry_bflp.png" if crossed else "frame_geometry_single_diagonal.png"
    path = output_root / filename
    fig.savefig(path, dpi=180)
    plt.close(fig)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--brace", choices=BRACES, default="brb")
    parser.add_argument("--output-root", type=Path, default=OUTPUT_ROOT)
    args = parser.parse_args()
    print(f"Saved: {plot_frame_geometry(args.brace, args.output_root)}")


if __name__ == "__main__":
    main()
