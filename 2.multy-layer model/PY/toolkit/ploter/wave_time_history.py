"""Plot the acceleration histories of existing waves without running OpenSees."""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path
import re
import sys
import webbrowser

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from toolkit.results import read_motion
from toolkit.runner.config import MODEL_DIR, ROOT


@dataclass(frozen=True)
class WavePlotSettings:
    waves: tuple[str | Path, ...] = ('RSN1118_KOBE_TDO000.AT2',)
    wave_dir: Path = ROOT / 'waves'
    output: Path = MODEL_DIR / 'output' / 'wave_time_histories'
    gal: float | None = None
    units: str = 'gal'
    wave_dt: float | None = None
    open_images: bool = False


def model_gravity() -> float:
    parameters = MODEL_DIR / "TCL" / "0.parameters.tcl"
    match = re.search(r"^set g\s+([\d.Ee+\-]+)", parameters.read_text(encoding="utf-8-sig"), re.M)
    if not match:
        raise ValueError("Cannot read model gravity; specify --gravity in mm/s^2")
    return float(match[1])


def plot_wave_time_history(wave: Path, output: Path, units: str = "gal",
                           gravity: float | None = None, wave_dt: float | None = None,
                           scale: float = 1.0, wave_name: str | None = None,
                           target_gal: float | None = None) -> dict:
    acceleration_g, dt = read_motion(wave, wave_dt)
    if not np.isfinite(scale) or scale < 0:
        raise ValueError("Ground-motion scale must be finite and nonnegative")
    name = wave_name or wave.stem
    gravity = model_gravity() if gravity is None else gravity
    if not np.isfinite(gravity) or gravity <= 0:
        raise ValueError("Gravity must be finite and positive")
    if target_gal is not None:
        if not np.isfinite(target_gal) or target_gal <= 0:
            raise ValueError('Target PGA must be finite and positive, in gal')
        source_peak = float(np.max(np.abs(acceleration_g)))
        if source_peak == 0:
            raise ValueError('Cannot normalize a zero record to a target PGA')
        scale = target_gal * 10 / (gravity * source_peak)
    acceleration_g = acceleration_g * scale
    factor = {"g": 1.0, "gal": gravity / 10, "m/s2": gravity / 1000}[units]
    acceleration = acceleration_g * factor
    time = np.arange(len(acceleration)) * dt
    peak_index = int(np.argmax(np.abs(acceleration)))
    peak = float(abs(acceleration[peak_index]))
    unit_label = "m/s²" if units == "m/s2" else units
    fig, ax = plt.subplots(figsize=(10, 4.5), constrained_layout=True)
    ax.plot(time, acceleration, color="steelblue", linewidth=0.7)
    ax.axhline(0, color="gray", linewidth=0.6)
    ax.scatter(time[peak_index], acceleration[peak_index], color="firebrick", s=18,
               label=f"PGA = {peak:.4g} {unit_label}", zorder=3)
    ax.set(xlabel="Time (s)", ylabel=f"Acceleration ({unit_label})", title=name,
           xlim=(time[0], time[-1]))
    ax.grid(alpha=0.25)
    ax.legend(loc="upper right")
    output.mkdir(parents=True, exist_ok=True)
    image_path = output / f"{name}_acceleration.png"
    fig.savefig(image_path, dpi=180)
    plt.close(fig)
    return {
        "wave": wave.name, "source": str(wave.resolve()), "npts": len(time), "dt_s": dt,
        "last_sample_time_s": float(time[-1]), "pga_g": float(np.max(np.abs(acceleration_g))),
        "pga_gal": float(np.max(np.abs(acceleration_g)) * gravity / 10),
        "pga_time_s": float(time[peak_index]), "gravity_mm_s2": gravity,
        "plot_units": units, "image": str(image_path.resolve()),
    }


def main(settings: WavePlotSettings, argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wave-dir", type=Path, default=settings.wave_dir, help="Folder containing the selected files")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--waves", nargs="+", type=Path, help="Selected filenames or absolute paths")
    selection.add_argument('--all', action='store_true', help='Plot all AT2 files directly in --wave-dir')
    parser.add_argument("--output", type=Path, default=settings.output)
    parser.add_argument("--units", choices=("gal", "g", "m/s2"), default=settings.units)
    parser.add_argument('--gal', type=float, default=settings.gal, help='Target PGA in gal; default: SETTINGS.gal')
    parser.add_argument('--original', action='store_true', help='Plot original amplitudes, overriding SETTINGS.gal')
    parser.add_argument("--gravity", type=float, help="g conversion in mm/s^2; default: model parameter g")
    parser.add_argument("--wave-dt", type=float, default=settings.wave_dt, help="Sampling dt for plain acceleration files in g")
    opening = parser.add_mutually_exclusive_group()
    opening.add_argument('--open', dest='open_images', action='store_true', help='Open saved images')
    opening.add_argument('--no-open', dest='open_images', action='store_false', help='Only save images')
    parser.set_defaults(open_images=settings.open_images)
    args = parser.parse_args(argv)
    if args.original:
        args.gal = None
    if args.gal is not None and (not np.isfinite(args.gal) or args.gal <= 0):
        parser.error('--gal must be finite and positive')
    try:
        gravity = model_gravity() if args.gravity is None else args.gravity
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if not np.isfinite(gravity) or gravity <= 0:
        parser.error("--gravity must be finite and positive")
    if args.wave_dt is not None and (not np.isfinite(args.wave_dt) or args.wave_dt <= 0):
        parser.error("--wave-dt must be finite and positive")
    wave_dir = args.wave_dir.expanduser()
    if not wave_dir.is_absolute():
        wave_dir = ROOT / wave_dir
    if args.all:
        if not wave_dir.is_dir():
            parser.error(f"Wave folder does not exist: {wave_dir}")
        waves = sorted(path for path in wave_dir.iterdir() if path.is_file() and path.suffix.lower() == ".at2")
    else:
        selected = args.waves if args.waves is not None else settings.waves
        waves = [Path(wave).expanduser() for wave in selected]
        waves = [wave if wave.is_absolute() else wave_dir / wave for wave in waves]
    if not waves:
        parser.error("No waves selected; set SETTINGS.waves, --waves or --all")
    if len({path.stem.lower() for path in waves}) != len(waves):
        parser.error("Wave filenames must have distinct stems to avoid overwriting figures")
    output = args.output.resolve()
    rows, failed = [], []
    for wave in waves:
        try:
            row = plot_wave_time_history(wave, output, args.units, gravity, args.wave_dt,
                                         target_gal=args.gal)
            rows.append(row)
            print(f"Saved {row['image']} (PGA={row['pga_gal']:.6g} gal)")
            if args.open_images:
                webbrowser.open(Path(row['image']).as_uri())
        except (OSError, ValueError) as exc:
            failed.append(str(exc))
            print(f"FAILED: {wave}: {exc}", file=sys.stderr)
    if rows:
        with (output / "wave_summary.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    return int(bool(failed))
