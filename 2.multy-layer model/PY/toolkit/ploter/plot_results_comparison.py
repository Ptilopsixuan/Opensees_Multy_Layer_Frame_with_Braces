"""Compare four response measures for existing braces under matching conditions.

Run without arguments to scan the model's output folder. No OpenSees run is needed.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import numpy as np

from toolkit.results import (END_TIME_TOLERANCE_S, RESIDUAL_METHOD, brace_lateral_history, drift_history, residual_drift,
                     roof_displacement_history, table)


from toolkit.ploter import MODEL_DIR
BRACES = ("brb", "csc", "tsc", "lpsc", "bflp")
COLORS = dict(zip(BRACES, ("#2b6cb0", "#c23b22", "#2f855a", "#805ad5", "#d69e2e")))


@dataclass
class Case:
    brace: str
    path: Path
    condition: dict
    time: np.ndarray
    drift: np.ndarray
    heights: np.ndarray
    residual: np.ndarray
    roof: np.ndarray
    brace_displacement: np.ndarray
    brace_force: np.ndarray
    gravity_periods: dict[int, float]


def parameter_digest(path: Path) -> str | None:
    if not path.is_file():
        return None
    # Ignore full-line comments and line-ending differences in saved Tcl inputs.
    lines = [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines()
             if line.strip() and not line.lstrip().startswith("#")]
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def comparison_condition(case: Case) -> dict:
    # Installation is recorded separately; the shared parameter file controls
    # whether brace cores are installed after gravity for all brace types.
    return {key: value for key, value in case.condition.items() if key != "brace_installation_stage"}


def load_case(path: Path, brace: str, story: int = 1) -> Case:
    status = {row["key"]: row["value"] for row in table(path, "status.csv")}
    if status.get("status") != "completed":
        raise ValueError(f"analysis status is {status.get('status', 'unknown')}")
    inputs = json.loads((path / "input.json").read_text(encoding="utf-8-sig"))
    if inputs["brace"] != brace:
        raise ValueError("input.json brace does not match its result folder")
    time, drift, heights = drift_history(path)
    record_end = float(status["record_end_s"])
    target = float(status["target_time_s"])
    if (not np.isfinite([record_end, target]).all() or record_end < 0 or target < record_end
            or not np.isclose(time[0], 0, atol=1e-8, rtol=0)
            or not np.isclose(time[-1], target, atol=END_TIME_TOLERANCE_S, rtol=0)):
        raise ValueError("response history does not cover the complete requested analysis")
    if not np.isfinite(heights).all() or np.any(heights <= 0):
        raise ValueError("floor heights must be finite and positive")
    acceleration = np.loadtxt(path / "accel_g.txt", ndmin=1)
    if acceleration.ndim != 1 or len(acceleration) != int(inputs["npts"]) or len(acceleration) < 2:
        raise ValueError("saved acceleration samples do not match input.json")
    wave_dt = float(inputs["wave_dt_s"])
    scale = float(inputs["scale"])
    if (not np.isfinite(acceleration).all() or not np.isfinite([wave_dt, scale]).all()
            or wave_dt <= 0 or scale < 0
            or not np.isclose((len(acceleration) - 1) * wave_dt, record_end, atol=1e-7, rtol=0)):
        raise ValueError("invalid saved ground motion or record duration")
    condition = {
        "motion_sha256": hashlib.sha256(np.asarray(acceleration, dtype="<f8").tobytes()).hexdigest(),
        "wave_dt_s": wave_dt,
        "scale": scale,
        "record_end_s": record_end,
        "free_vibration_time_s": round(target - record_end, 10),
        "story_heights_mm": heights.tolist(),
        "analysis_dt_s": float(status["analysis_dt_s"]),
        "gravity_acceleration_mm_s2": float(status["gravity_acceleration_mm_s2"]),
        "gravity_load_N": float(status["gravity_load_N"]),
        "damping_model": status["damping_model"],
        "modal_damping_ratio": float(status["modal_damping_ratio"]),
        "modal_damping_modes": int(status["modal_damping_modes"]),
        "lateral_base_rotation_fixed": int(status["lateral_base_rotation_fixed"]),
        "gravity_base_rotation_fixed": int(status["gravity_base_rotation_fixed"]),
        "brace_installation_stage": status.get("brace_installation_stage", "before_gravity"),
        "parameters_sha256": parameter_digest(path / "parameters_used.tcl"),
        "parameter_overrides_sha256": parameter_digest(path / "parameter_overrides.tcl")
            if inputs.get("parameter_overrides") else None,
    }
    # Validate finite metadata before it becomes part of a grouping key.
    json.dumps(condition, allow_nan=False)
    _, roof = roof_displacement_history(path)
    _, displacement, force = brace_lateral_history(path, story)
    residual = residual_drift(time, drift, record_end)
    # periods.csv is written after gravity equilibrium; periods_initial.csv is unloaded.
    gravity_periods = {}
    for row in table(path, "periods.csv"):
        mode, period = int(row["mode"]), float(row["period_s"])
        if mode < 1 or mode in gravity_periods or not np.isfinite(period) or period <= 0:
            raise ValueError("periods.csv: expected unique positive modes and finite positive periods")
        gravity_periods[mode] = period
    if 1 not in gravity_periods:
        raise ValueError("periods.csv: missing first-mode period after gravity equilibrium")
    return Case(brace, path, condition, time, drift, heights, residual, roof, displacement, force,
                gravity_periods)


def collect_cases(input_root: Path, braces: list[str], names: list[str] | None, story: int) -> tuple[dict, list[str]]:
    groups: dict[tuple[str, str], list[Case]] = {}
    skipped = []
    for brace in dict.fromkeys(braces):
        brace_dir = input_root / brace
        if not brace_dir.is_dir():
            continue
        for path in sorted(brace_dir.iterdir()):
            if not path.is_dir() or (names and path.name not in names):
                continue
            try:
                case = load_case(path, brace, story)
                key = (path.name, json.dumps(comparison_condition(case), sort_keys=True, allow_nan=False))
                groups.setdefault(key, []).append(case)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                skipped.append(f"{path}: {exc}")
    return groups, skipped


def save_figure(fig, ax, path: Path, title: str, subtitle: str) -> None:
    import matplotlib.pyplot as plt

    ax.set_title(title)
    ax.grid(alpha=0.25)
    ax.legend()
    fig.suptitle(subtitle, fontsize=10)
    fig.savefig(path, dpi=180)
    plt.close(fig)


def plot_comparison(cases: list[Case], output: Path, story: int = 1, prefix: str = "") -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    if not cases:
        raise ValueError("No cases supplied for comparison")
    condition = comparison_condition(cases[0])
    if any(comparison_condition(case) != condition for case in cases[1:]):
        raise ValueError("Comparison cases use different motion, parameters or analysis settings")
    output.mkdir(parents=True, exist_ok=True)
    subtitle = (f"{cases[0].path.name} | scale={condition['scale']:g} | "
                f"free vibration={condition['free_vibration_time_s']:g} s")
    stories = np.arange(1, len(cases[0].heights) + 1)
    for residual in (False, True):
        fig, ax = plt.subplots(figsize=(6, 6), constrained_layout=True)
        for case in cases:
            value = np.abs(case.residual) if residual else np.max(np.abs(case.drift), axis=0)
            ax.plot(value * 100, stories, "o-", color=COLORS[case.brace], label=case.brace.upper(),
                    linewidth=1.2, markersize=4)
        ax.set(xlabel="Absolute residual interstory drift (%)" if residual else "Peak interstory drift (%)",
               ylabel="Story", yticks=stories, xlim=(0, None))
        name = "residual_drift_comparison.png" if residual else "max_drift_comparison.png"
        title = "Residual interstory drift comparison" if residual else "Maximum interstory drift comparison"
        save_figure(fig, ax, output / (prefix + name), title, subtitle)

    fig, ax = plt.subplots(figsize=(10, 4.8), constrained_layout=True)
    for case in cases:
        # Each brace retains its own accepted adaptive time steps.
        ax.plot(case.time, case.roof, color=COLORS[case.brace], linewidth=0.8,
                alpha=0.9, label=case.brace.upper())
    ax.axhline(0, color="gray", linewidth=0.6)
    ax.axvline(condition["record_end_s"], color="gray", linestyle="--", linewidth=0.8,
               label="Ground motion ends")
    ax.set(xlabel="Time (s)", ylabel="Roof displacement (mm)",
           xlim=(cases[0].time[0], cases[0].time[-1]))
    save_figure(fig, ax, output / (prefix + "roof_displacement_comparison.png"), "Roof displacement comparison", subtitle)

    fig, ax = plt.subplots(figsize=(7, 5.6), constrained_layout=True)
    for case in cases:
        # All types use the same physical coordinates; BFLP contributes one summed curve.
        ax.plot(case.brace_displacement / case.heights[story-1] * 100, case.brace_force / 1000, color=COLORS[case.brace],
                linewidth=0.7, alpha=0.85, label=case.brace.upper())
    ax.axhline(0, color="gray", linewidth=0.6)
    ax.axvline(0, color="gray", linewidth=0.6)
    ax.set(xlabel=f"Story {story} drift ratio (%)",
           ylabel="Projected brace resistance (kN)")
    save_figure(fig, ax, output / (prefix + "brace_hysteresis_comparison.png"),
                f"Story {story} combined brace hysteresis comparison", subtitle)

    with (output / (prefix + "comparison_summary.csv")).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        modes = sorted({mode for case in cases for mode in case.gravity_periods})
        writer.writerow(["brace", "story", "max_abs_drift", "residual_drift", "signed_residual_drift", "final_drift"]
                        + [f"gravity_period_{mode}_s" for mode in modes])
        for case in cases:
            for i in range(len(case.heights)):
                writer.writerow([case.brace, i + 1, np.max(np.abs(case.drift[:, i])),
                                 abs(case.residual[i]), case.residual[i], case.drift[-1, i]]
                                + [case.gravity_periods.get(mode, "") for mode in modes])
    manifest = {
        "condition": condition,
        "hysteresis_story": story,
        "hysteresis_coordinates": "story drift ratio (%), sum of projected brace forces (kN)",
        "residual_method": RESIDUAL_METHOD,
        "gravity_periods_source": "periods.csv",
        "cases": {case.brace: str(case.path.resolve()) for case in cases},
        "brace_installation_stages": {case.brace: case.condition["brace_installation_stage"] for case in cases},
    }
    (output / (prefix + "comparison_manifest.json")).write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, default=MODEL_DIR / "output",
                        help="Results root containing brace/case directories")
    parser.add_argument("--output", type=Path, help="Comparison output folder; default: INPUT_ROOT")
    parser.add_argument("--cases", nargs="+", help="Select case/ground-motion directory names")
    parser.add_argument("--braces", nargs="+", choices=BRACES, default=list(BRACES))
    parser.add_argument("--story", type=int, default=1, help="Story for combined brace hysteresis; default: 1")
    args = parser.parse_args()
    if args.story < 1:
        parser.error("--story must be positive")
    input_root = args.input_root.resolve()
    if not input_root.is_dir():
        parser.error(f"Results root does not exist: {input_root}")
    output_root = args.output.resolve() if args.output else input_root
    groups, skipped = collect_cases(input_root, args.braces, args.cases, args.story)
    for message in skipped:
        print(f"SKIPPED: {message}", file=sys.stderr)
    if not groups:
        parser.exit(1, "No complete, valid matching results were found.\n")
    for (name, signature), cases in groups.items():
        same_name_count = sum(key[0] == name for key in groups)
        suffix = "__" + hashlib.sha256(signature.encode("utf-8")).hexdigest()[:8] if same_name_count > 1 else ""
        prefix = name + suffix + "_" if len(groups) > 1 else ""
        plot_comparison(cases, output_root, args.story, prefix)
        print(f"Compared {name}: {', '.join(case.brace.upper() for case in cases)} -> {output_root}")
    print(f"Saved four comparison images per condition ({len(groups)} condition(s)).")


if __name__ == "__main__":
    from toolkit import configure_console
    configure_console()
    main()
