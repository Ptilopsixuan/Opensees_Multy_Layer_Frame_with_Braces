"""Run the Tcl model for each requested brace and ground-motion record."""
from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

MODEL_DIR = Path(__file__).resolve().parents[1]
ROOT = MODEL_DIR.parent
BRACE_TYPES = ["brb", "csc", "tsc", "lpsc", "bflp"]


def read_motion(path: Path, plain_dt: float | None = None) -> tuple[np.ndarray, float]:
    """PEER AT2: read NPTS/DT. Plain files: accelerations in g and explicit dt."""
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if path.suffix.lower() == ".at2":
        header_index = next((i for i, line in enumerate(lines) if "NPTS" in line.upper()), None)
        if header_index is None:
            raise ValueError(f"{path}: missing AT2 NPTS/DT header")
        match = re.search(r"NPTS\s*=\s*(\d+)\s*,?\s*DT\s*=\s*([\d.Ee+\-]+)", lines[header_index], re.I)
        if not match:
            raise ValueError(f"{path}: invalid AT2 header")
        if not any(re.search(r"UNITS\s+OF\s+G\b", line, re.I) for line in lines[:header_index]):
            raise ValueError(f"{path}: expected AT2 acceleration in units of g")
        expected = int(match[1])
        dt = float(match[2])
        values = " ".join(lines[header_index + 1:]).split()
    else:
        if plain_dt is None:
            raise ValueError(f"{path}: plain acceleration files require --wave-dt")
        dt = plain_dt
        values = " ".join(lines).split()
        expected = len(values)
    acceleration = np.array([float(value.replace("D", "E").replace("d", "e")) for value in values])
    if len(acceleration) != expected or len(acceleration) < 2:
        raise ValueError(f"{path}: expected {expected} samples, found {len(acceleration)}")
    if not np.isfinite(acceleration).all() or not np.isfinite(dt) or dt <= 0:
        raise ValueError(f"{path}: samples must be finite and dt positive")
    return acceleration, dt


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
    analysis_dt = args.analysis_dt if args.analysis_dt is not None else -1
    case_dir = args.output.resolve() / brace / wave.stem
    case_dir.mkdir(parents=True, exist_ok=True)
    accel_file = case_dir / "accel_g.txt"
    np.savetxt(accel_file, acceleration, fmt="%.12e")
    manifest = {
        "brace": brace, "source": str(wave.resolve()), "wave_dt_s": wave_dt,
        "analysis_dt_s": args.analysis_dt, "npts": len(acceleration), "scale": scale,
        "pga_g": float(np.max(np.abs(acceleration)) * scale),
        "record_end_s": (len(acceleration) - 1) * wave_dt,
        "free_time_override_s": args.free_time, "build_only": args.build_only,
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
        (case_dir / "input.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    expected_status = "built" if args.build_only else "completed"
    if result.returncode != 0 or status.get("status") != expected_status:
        detail = status.get("message", "OpenSees did not report successful completion")
        raise RuntimeError(f"{brace}: {detail}. See {case_dir / 'opensees.log'}")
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
            plot_brace_hysteresis(case_dir)
    print(f"{brace}: {expected_status}", flush=True)
    return case_dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--braces", nargs="+", choices=BRACE_TYPES, default=BRACE_TYPES)
    parser.add_argument("--waves", nargs="+", type=Path, help="AT2 or plain files; default: waves/*.AT2")
    parser.add_argument("--wave-dt", type=float, help="Sampling dt for plain files only")
    scaling = parser.add_mutually_exclusive_group()
    scaling.add_argument("--scale", type=float, default=1.0, help="Multiplier of recorded acceleration")
    scaling.add_argument("--pga", type=float, help="Target PGA, in g")
    parser.add_argument("--analysis-dt", type=float, help="Integration dt; defaults in 0.parameters.tcl: bflpAnalysisTimeStep for explicit BFLP, tscAnalysisTimeStep for TSC, analysisTimeStep otherwise")
    parser.add_argument("--duration", type=float, help="Truncate record for debugging; rounded down to a sample")
    parser.add_argument("--free-time", type=float, help="Override free-vibration time in parameters")
    parser.add_argument("--build-only", action="store_true", help="Build, gravity and eigen checks")
    parser.add_argument("--parameters", type=Path, help="Tcl overrides sourced after 0.parameters.tcl")
    parser.add_argument("--no-plots", action="store_true")
    parser.add_argument("--output", type=Path, default=MODEL_DIR / "output")
    parser.add_argument("--opensees", type=Path, default=ROOT / "OpenSeesChuckv2.exe")
    args = parser.parse_args()
    for name in ("scale", "pga", "analysis_dt", "wave_dt", "duration", "free_time"):
        value = getattr(args, name)
        if value is not None and (not np.isfinite(value) or value < 0 or (name in {"analysis_dt", "wave_dt", "duration"} and value == 0)):
            parser.error(f"--{name.replace('_', '-')} has an invalid value")
    if not args.opensees.is_file():
        parser.error(f"OpenSees executable not found: {args.opensees}")
    if args.parameters and not args.parameters.is_file():
        parser.error(f"Parameter override file not found: {args.parameters}")
    waves = args.waves or sorted(path for path in (ROOT / "waves").iterdir() if path.suffix.lower() == ".at2")
    if not waves:
        parser.error("No earthquake records found")
    if len({wave.stem for wave in waves}) != len(waves):
        parser.error("Wave filenames must have distinct stems to avoid overwriting results")
    failures = []
    for brace in args.braces:
        for wave in waves:
            try:
                run_case(args, brace, wave)
            except (ValueError, OSError, RuntimeError) as exc:
                failures.append(str(exc))
                print(f"FAILED: {exc}", file=sys.stderr, flush=True)
    if failures:
        print(f"{len(failures)} case(s) failed; inspect their status.csv and opensees.log.", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
