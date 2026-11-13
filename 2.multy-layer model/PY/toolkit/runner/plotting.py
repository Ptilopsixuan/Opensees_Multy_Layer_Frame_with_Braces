"""串行生成本次成功算例的响应图、对比图和框架图。"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .case import read_status


def plot_case_results(args: argparse.Namespace, case_dir: Path) -> None:
    from toolkit.ploter.plot_max_drift import plot_max_drift
    from toolkit.ploter.plot_res_drift import plot_res_drift
    from toolkit.ploter.plot_roof_displacement import plot_roof_displacement
    from toolkit.ploter.plot_brace_hysteresis import plot_brace_hysteresis
    plot_max_drift(case_dir)
    plot_res_drift(case_dir)
    plot_roof_displacement(case_dir)
    plot_brace_hysteresis(case_dir, x_axis=args.x_axis, reference_story=args.story)


def plot_stopped_hysteresis(outcomes: list[dict], story: int = 1,
                            x_axis: str = "story_drift") -> list[str]:
    """Keep stopped histories visible, without treating them as complete analyses."""
    from toolkit.ploter.plot_brace_hysteresis import plot_brace_hysteresis

    errors = []
    required = ("status.csv", "floor_disp.out", "floors.csv", "brace_info.csv",
                "numbering.csv", "brace_force.out", "brace_deformation.out")
    for outcome in outcomes:
        if outcome["status"] != "failed":
            continue
        directory = Path(outcome["case_directory"])
        if not all((directory / name).is_file() for name in required):
            continue
        if read_status(directory).get("status") != "failed":
            continue
        try:
            print(f"Plotting stopped response (INCOMPLETE): {directory}", flush=True)
            plot_brace_hysteresis(directory, x_axis=x_axis, reference_story=story)
        except (OSError, ValueError) as exc:
            errors.append(f"Stopped hysteresis {directory}: {exc}")
    return errors


def plot_run_results(args: argparse.Namespace, waves: list[Path], cases: dict) -> None:
    """Plot only this invocation's successful cases after the analyses finish."""
    from toolkit.ploter.plot_frame_geometry import plot_case_geometry

    output = args.output.resolve()
    if not args.build_only:
        from toolkit.ploter.plot_results_comparison import load_case, plot_comparison
        from toolkit.ploter.wave_time_history import plot_wave_time_history

        motion_rows = []
        for wave in waves:
            braces = [brace for brace in args.braces if (brace, wave.stem) in cases]
            selected = [cases[brace, wave.stem] for brace in braces]
            if not selected:
                continue
            if len(selected) > 1:
                loaded = [load_case(path, brace, args.story) for brace, path in zip(braces, selected)]
                prefix = wave.stem + "_" if len(waves) > 1 else ""
                plot_comparison(loaded, output, args.story, prefix)
                print(f"Saved response comparisons: {wave.stem}", flush=True)
            # Plot the exact saved acceleration used in the analyses, including
            # truncation and amplitude scaling, with the model's actual g.
            inputs = json.loads((selected[0] / "input.json").read_text(encoding="utf-8"))
            status = read_status(selected[0])
            motion = plot_wave_time_history(selected[0] / "accel_g.txt", output,
                                            gravity=float(status["gravity_acceleration_mm_s2"]),
                                            wave_dt=inputs["wave_dt_s"], scale=inputs["scale"],
                                            wave_name=wave.stem)
            motion_rows.append(motion)
            print(f"Saved: {motion['image']}", flush=True)
        with (output / "wave_summary.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(motion_rows[0]))
            writer.writeheader()
            writer.writerows(motion_rows)

    # Both diagrams use this completed run's geometry and constraints.
    single = next((brace for brace in args.braces if brace != "bflp"), None)
    representatives = ([single] if single else []) + (["bflp"] if "bflp" in args.braces else [])
    for brace in representatives:
        case_dir = next((cases[brace, wave.stem] for wave in waves if (brace, wave.stem) in cases), None)
        if case_dir is None:
            continue
        for path in plot_case_geometry(case_dir, brace, output):
            print(f"Saved: {path}", flush=True)


