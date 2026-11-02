"""Run all selected earthquake analyses, response plots, comparisons and frame diagrams."""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

from results import read_motion

MODEL_DIR = Path(__file__).resolve().parents[1]
ROOT = MODEL_DIR.parent
BRACE_TYPES = ["brb", "csc", "tsc", "lpsc", "bflp"]
DEFAULT_ANALYSIS_DT = 0.002  # s; use the same base step for all brace schemes.


def read_status(case_dir: Path) -> dict[str, str]:
    with (case_dir / "status.csv").open(encoding="utf-8", newline="") as stream:
        return {row["key"]: row["value"] for row in csv.DictReader(stream)}


def run_case(args: argparse.Namespace, brace: str, wave: Path) -> Path:
    acceleration, wave_dt = read_motion(wave, args.wave_dt)
    if args.duration is not None:
        points = int(np.floor(args.duration / wave_dt + 1e-9)) + 1
        acceleration = acceleration[:points]
        if len(acceleration) < 2:
            raise ValueError("--duration must include at least two samples")
    scale = args.scale
    if args.pga is not None:
        peak = float(np.max(np.abs(acceleration)))
        if peak == 0:
            raise ValueError("Cannot normalize a zero record to a target PGA")
        scale = args.pga / peak
    source_peak = float(np.max(np.abs(acceleration)))
    if args.gal is not None and source_peak == 0:
        raise ValueError("Cannot normalize a zero record to a target PGA")
    analysis_dt = args.analysis_dt if args.analysis_dt is not None else -1
    case_dir = args.output.resolve() / brace / wave.stem
    case_dir.mkdir(parents=True, exist_ok=True)
    accel_file = case_dir / "accel_g.txt"
    np.savetxt(accel_file, acceleration, fmt="%.12e")
    manifest = {
        "brace": brace, "source": str(wave.resolve()), "wave_dt_s": wave_dt,
        "analysis_dt_s": args.analysis_dt, "npts": len(acceleration),
        # Gal conversion is resolved by Tcl after applying parameter overrides.
        "scale": scale if args.gal is None else None,
        "source_pga_g": source_peak, "target_pga_gal": args.gal,
        "pga_g": source_peak * scale if args.gal is None else None,
        "record_end_s": (len(acceleration) - 1) * wave_dt,
        "free_time_override_s": args.free_time, "build_only": args.build_only,
        "hysteresis_story": args.story, "hysteresis_x_axis": args.x_axis,
        "parameter_overrides": str(args.parameters.resolve()) if args.parameters else None,
    }
    (case_dir / "input.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    shutil.copyfile(MODEL_DIR / "TCL" / "0.parameters.tcl", case_dir / "parameters_used.tcl")
    shutil.copytree(MODEL_DIR / "TCL", case_dir / "source_snapshot", dirs_exist_ok=True)
    if args.parameters:
        shutil.copyfile(args.parameters, case_dir / "parameter_overrides.tcl")
    command = [
        str(args.opensees.resolve()), str(MODEL_DIR / "TCL" / "5.analysis.tcl"),
        brace, str(accel_file), str(wave_dt), str(scale), str(analysis_dt),
        str(len(acceleration)), str(case_dir), str(int(args.build_only)),
        str(args.free_time if args.free_time is not None else -1),
        str(args.parameters.resolve()) if args.parameters else "",
        str(args.gal if args.gal is not None else -1),
    ]
    # This OpenSees build can return 0 for an early Tcl error. Never accept
    # a previous run's success marker when the new script did not start.
    (case_dir / "status.csv").unlink(missing_ok=True)
    print(f"Running {brace}: {wave.name} -> {case_dir}", flush=True)
    with (case_dir / "opensees.log").open("w", encoding="utf-8") as log:
        result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    status = read_status(case_dir) if (case_dir / "status.csv").exists() else {}
    if "analysis_dt_s" in status:
        manifest["analysis_dt_s"] = float(status["analysis_dt_s"])
        manifest["gravity_acceleration_mm_s2"] = float(status["gravity_acceleration_mm_s2"])
        manifest["scale"] = float(status["ground_motion_scale"])
        for name in ("source_pga_g", "source_pga_gal", "pga_g", "pga_gal"):
            manifest[name] = float(status[name])
        (case_dir / "input.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    expected_status = "built" if args.build_only else "completed"
    if result.returncode != 0 or status.get("status") != expected_status:
        detail = status.get("message", "OpenSees did not report successful completion")
        raise RuntimeError(f"{brace}: {detail}. See {case_dir / 'opensees.log'}")
    if args.gal is not None and not np.isclose(manifest["pga_gal"], args.gal, rtol=1e-10, atol=1e-10):
        raise RuntimeError(f"{brace}: actual PGA {manifest['pga_gal']} gal differs from target {args.gal} gal")
    print(f"{brace}: PGA={manifest['pga_gal']:.8g} gal, scale={manifest['scale']:.10g}", flush=True)
    if not args.build_only:
        from results import summarize
        summarize(case_dir)
        if not args.no_plots:
            from plot_max_drift import plot_max_drift
            from plot_res_drift import plot_res_drift
            from plot_roof_displacement import plot_roof_displacement
            from plot_brace_hysteresis import plot_brace_hysteresis
            plot_max_drift(case_dir)
            plot_res_drift(case_dir)
            plot_roof_displacement(case_dir)
            plot_brace_hysteresis(case_dir, args.story, args.x_axis)
    print(f"{brace}: {expected_status}", flush=True)
    return case_dir


def plot_run_results(args: argparse.Namespace, waves: list[Path], cases: dict) -> None:
    """Plot only this invocation's successful cases after the analyses finish."""
    from plot_frame_geometry import plot_case_geometry

    output = args.output.resolve()
    if not args.build_only:
        from plot_results_comparison import load_case, plot_comparison
        from plot_wave_time_history import plot_wave_time_history

        motion_rows = []
        for wave in waves:
            selected = [cases[brace, wave.stem] for brace in args.braces]
            if len(selected) > 1:
                loaded = [load_case(path, brace, args.story) for brace, path in zip(args.braces, selected)]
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
        for path in plot_case_geometry(cases[brace, waves[0].stem], brace, output):
            print(f"Saved: {path}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--braces", nargs="+", choices=BRACE_TYPES, default=BRACE_TYPES)
    parser.add_argument("--waves", nargs="+", type=Path, help="AT2 or plain files; default: waves/*.AT2")
    parser.add_argument("--wave-dt", type=float, help="Sampling dt for plain files only")
    scaling = parser.add_mutually_exclusive_group()
    scaling.add_argument("--scale", type=float, default=1.0, help="Multiplier of recorded acceleration")
    scaling.add_argument("--pga", type=float, help="Target PGA, in g")
    scaling.add_argument("--gal", type=float, help="Target PGA, in gal (1 gal = 10 mm/s^2); uses actual model g")
    parser.add_argument("--analysis-dt", type=float, default=DEFAULT_ANALYSIS_DT,
                        help="Common integration base step for all selected braces; default: 0.002 s")
    parser.add_argument("--story", type=int, default=1, help="Story shown in hysteresis plots; default: 1")
    parser.add_argument("--x-axis", choices=("story_drift", "brace_strain"), default="story_drift",
                        help="Individual brace hysteresis x-axis; combined horizontal plots use story drift")
    parser.add_argument("--duration", type=float, help="Truncate record for debugging; rounded down to a sample")
    parser.add_argument("--free-time", type=float, help="Override free-vibration time in parameters")
    parser.add_argument("--build-only", action="store_true", help="Build, gravity and eigen checks")
    parser.add_argument("--parameters", type=Path, help="Tcl overrides sourced after 0.parameters.tcl")
    parser.add_argument("--no-plots", action="store_true", help="Skip all plots, comparisons and frame diagrams")
    parser.add_argument("--output", type=Path,
                        help="Default: model output folder; --gal adds a target-intensity subfolder")
    parser.add_argument("--opensees", type=Path, default=ROOT / "OpenSeesChuckv2.exe")
    args = parser.parse_args()
    if args.story < 1:
        parser.error("--story must be positive")
    args.braces = list(dict.fromkeys(args.braces))
    for name in ("scale", "pga", "gal", "analysis_dt", "wave_dt", "duration", "free_time"):
        value = getattr(args, name)
        if value is not None and (not np.isfinite(value) or value < 0 or (name in {"analysis_dt", "wave_dt", "duration"} and value == 0)):
            parser.error(f"--{name.replace('_', '-')} has an invalid value")
    if args.output is None:
        args.output = MODEL_DIR / "output"
        if args.gal is not None:
            args.output /= f"{args.gal:g}gal".replace(".", "p")
    if not args.opensees.is_file():
        parser.error(f"OpenSees executable not found: {args.opensees}")
    if args.parameters and not args.parameters.is_file():
        parser.error(f"Parameter override file not found: {args.parameters}")
    waves = args.waves or sorted(path for path in (ROOT / "waves").iterdir() if path.suffix.lower() == ".at2")
    if not waves:
        parser.error("No earthquake records found")
    if len({wave.stem.lower() for wave in waves}) != len(waves):
        parser.error("Wave filenames must have distinct stems to avoid overwriting results")
    failures = []
    cases = {}
    for brace in args.braces:
        for wave in waves:
            try:
                cases[brace, wave.stem] = run_case(args, brace, wave)
            except (ValueError, OSError, RuntimeError) as exc:
                failures.append(str(exc))
                print(f"FAILED: {exc}", file=sys.stderr, flush=True)
    if failures:
        print(f"{len(failures)} case(s) failed; inspect their status.csv and opensees.log.", file=sys.stderr)
        raise SystemExit(1)
    if not args.no_plots:
        plot_run_results(args, waves, cases)


if __name__ == "__main__":
    main()
