"""Run cyclic analyses, hysteresis plots, frame layouts and the BFLP comparison."""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
BRACE_HYSTERESIS_DIR = PROJECT_ROOT / "1.brace hysteresis"
TCL_EXE = PROJECT_ROOT / "OpenSeesChuckv2.exe"
TCL_SCRIPT = BRACE_HYSTERESIS_DIR / "TCL" / "4.analysis.tcl"
BRACES = ("brb", "csc", "tsc", "lpsc", "bflp")
DEFAULT_YIELD_FORCE = 700e3  # N


def run_case(args: argparse.Namespace, case_name: str) -> None:
    case_dir = args.output.resolve() / case_name
    case_dir.mkdir(parents=True, exist_ok=True)
    status_path = case_dir / "status.csv"
    status_path.unlink(missing_ok=True)
    shutil.copytree(BRACE_HYSTERESIS_DIR / "TCL", case_dir / "source_snapshot", dirs_exist_ok=True)
    (case_dir / "input.json").write_text(json.dumps({
        "brace": case_name, "target_yield_force_N": args.yield_force,
        "bflp_formulation": args.bflp_formulation if case_name == "bflp" else None,
    }, indent=2), encoding="utf-8")
    command = [str(args.opensees.resolve()), str(TCL_SCRIPT), case_name,
               str(args.yield_force), str(args.output.resolve()), args.bflp_formulation]
    print(f"Running {case_name} -> {case_dir}", flush=True)
    log_path = case_dir / "opensees.log"
    with log_path.open("w", encoding="utf-8") as log:
        result = subprocess.run(command, cwd=PROJECT_ROOT, stdout=log, stderr=subprocess.STDOUT)
    status = {}
    if status_path.exists():
        with status_path.open(newline="", encoding="utf-8") as stream:
            status = {row["key"]: row["value"] for row in csv.DictReader(stream)}
    # This OpenSees executable can return zero even when a Tcl script aborts.
    if result.returncode != 0 or status.get("status") != "completed":
        raise RuntimeError(f"{case_name} did not complete; see {log_path}")
    if not args.no_plots:
        from plot_brace_hysteresis import plot_brace_hysteresis
        plot_brace_hysteresis(float(status["brace_length_mm"]), case_name, args.output.resolve())
    print(f"{case_name}: completed ({status['accepted_steps']} accepted steps)", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--braces", nargs="+", choices=BRACES, default=BRACES)
    parser.add_argument("--yield-force", type=float, default=DEFAULT_YIELD_FORCE, help="Yield force of each brace, N")
    parser.add_argument("--bflp-formulation", choices=("explicit", "series"), default="explicit")
    parser.add_argument("--output", type=Path, default=BRACE_HYSTERESIS_DIR / "output")
    parser.add_argument("--opensees", type=Path, default=TCL_EXE)
    parser.add_argument("--x-axis", choices=("brace_strain", "story_drift"), default="story_drift")
    parser.add_argument("--no-plots", action="store_true",
                        help="Run only the selected analyses; skip plots and the extra BFLP comparison")
    args = parser.parse_args()
    if not 0 < args.yield_force < float("inf"):
        parser.error("--yield-force must be finite and positive")
    if not args.opensees.is_file():
        parser.error(f"OpenSees executable not found: {args.opensees}")
    for case_name in args.braces:
        run_case(args, case_name)
    if not args.no_plots and len(args.braces) > 1:
        from plot_brace_comparison import plot_brace_comparison
        path = plot_brace_comparison(tuple(args.braces), args.x_axis, args.output.resolve())
        print(f"Saved: {path}")
    if not args.no_plots:
        # Geometry is read from the completed analyses above.
        from plot_frame_geometry import plot_frame_geometry
        single_diagonal = next((brace for brace in args.braces if brace != "bflp"), None)
        if single_diagonal:
            path = plot_frame_geometry(single_diagonal, args.output.resolve())
            print(f"Saved: {path}")
        if "bflp" in args.braces:
            path = plot_frame_geometry("bflp", args.output.resolve())
            print(f"Saved: {path}")
            from compare import compare_methods
            path = compare_methods(args.output.resolve(), args.yield_force, args.opensees.resolve())
            print(f"Saved: {path}")


if __name__ == "__main__":
    main()
