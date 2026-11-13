"""命令行参数、默认设置和强度分组，不执行计算。"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MODEL_DIR = Path(__file__).resolve().parents[3]
ROOT = MODEL_DIR.parent
BRACE_TYPES = ("brb", "csc", "tsc", "lpsc", "bflp")


@dataclass(frozen=True)
class RunDefaults:
    braces: tuple[str, ...] = BRACE_TYPES
    waves: tuple[Path, ...] = (ROOT / "waves" / "RSN1118_KOBE_TDO000.AT2",)
    pga_gal: tuple[float, ...] = (110.0, 300.0, 510.0)
    jobs: int = 4
    process_retries: int = 2
    resume: bool = True
    story: int = 1


@dataclass
class RunPlan:
    args: argparse.Namespace
    groups: list[argparse.Namespace]
    waves: list[Path]
    output: Path


def parse_arguments(defaults: RunDefaults, argv: list[str] | None = None) -> RunPlan:
    parser = argparse.ArgumentParser(description="Run earthquake analyses, plots and summaries.")
    parser.add_argument("--braces", nargs="+", choices=BRACE_TYPES, default=defaults.braces)
    parser.add_argument("--waves", nargs="+", type=Path, default=list(defaults.waves))
    parser.add_argument("--wave-dt", type=float, help="Sampling dt for plain files only")
    scaling = parser.add_mutually_exclusive_group()
    scaling.add_argument("--scale", type=float, help="Recorded acceleration multiplier; 1 uses the original record")
    scaling.add_argument("--pga", type=float, help="Target PGA in g")
    scaling.add_argument("--gal", type=float, nargs="+", help="Target PGAs in gal; default: RunDefaults settings")
    parser.add_argument("--analysis-dt", type=float, help="Base step; default: current Tcl parameters")
    parser.add_argument("--story", type=int, default=defaults.story,
                        help="Comparison/legacy plot story; individual hysteresis plots cover all stories")
    parser.add_argument("--x-axis", choices=("story_drift", "brace_strain"), default="story_drift")
    parser.add_argument("--duration", type=float, help="Truncate earthquake for debugging")
    parser.add_argument("--free-time", type=float, help="Override free vibration time")
    parser.add_argument("--build-only", action="store_true", help="Build, gravity and eigen checks only")
    parser.add_argument("--parameters", type=Path, help="Tcl parameter override file")
    parser.add_argument("--no-plots", action="store_true", help="Skip images; keep numeric summaries")
    parser.add_argument("--jobs", type=int, default=defaults.jobs, help="Concurrent OpenSees processes")
    parser.add_argument("--process-retries", type=int, default=defaults.process_retries)
    reuse = parser.add_mutually_exclusive_group()
    reuse.add_argument("--resume", dest="resume", action="store_true", help="Reuse verified matching completed cases")
    reuse.add_argument("--rerun", dest="resume", action="store_false", help="Recalculate every selected case")
    reuse.add_argument("--plots-only", action="store_true",
                       help="Regenerate plots/reports from completed saved results; never run OpenSees")
    parser.set_defaults(resume=defaults.resume)
    parser.add_argument("--output", type=Path, help="Result root; multiple PGAs use subfolders")
    parser.add_argument("--opensees", type=Path, default=ROOT / "OpenSeesChuckv2.exe")
    args = parser.parse_args(argv)
    if args.plots_only and (args.no_plots or args.build_only):
        parser.error("--plots-only cannot be combined with --no-plots or --build-only")
    if args.story < 1 or args.jobs < 1 or args.process_retries < 0:
        parser.error("--story and --jobs must be positive; --process-retries must be non-negative")
    args.braces = list(dict.fromkeys(args.braces))
    for name in ("scale", "pga", "analysis_dt", "wave_dt", "duration", "free_time"):
        value = getattr(args, name)
        if value is not None and (not np.isfinite(value) or value < 0 or
                                 (name in {"analysis_dt", "wave_dt", "duration"} and value == 0)):
            parser.error(f"--{name.replace('_', '-')} has an invalid value")
    if args.gal is not None and any(not np.isfinite(value) or value < 0 for value in args.gal):
        parser.error("--gal has an invalid value")
    if args.gal is None and args.scale is None and args.pga is None and not args.build_only:
        args.gal = list(defaults.pga_gal)
    levels = list(dict.fromkeys(args.gal)) if args.gal is not None else [None]
    if not levels:
        parser.error("At least one PGA level is required")
    args.scale = 1.0 if args.scale is None else args.scale
    output = args.output.resolve() if args.output else MODEL_DIR / "output"
    groups = []
    for level in levels:
        group = argparse.Namespace(**vars(args))
        group.gal, group.output = level, output
        if level is not None and (len(levels) > 1 or args.output is None):
            group.output /= f"{level:g}gal".replace(".", "p")
        groups.append(group)
    if not args.opensees.is_file():
        parser.error(f"OpenSees executable not found: {args.opensees}")
    if args.parameters and not args.parameters.is_file():
        parser.error(f"Parameter override file not found: {args.parameters}")
    waves = args.waves
    if not waves:
        parser.error("At least one earthquake record is required")
    for wave in waves:
        if not wave.is_file():
            parser.error(f"Earthquake record not found: {wave}")
    if len({wave.stem.lower() for wave in waves}) != len(waves):
        parser.error("Wave filenames must have distinct stems to avoid overwriting results")
    return RunPlan(args, groups, waves, output)
