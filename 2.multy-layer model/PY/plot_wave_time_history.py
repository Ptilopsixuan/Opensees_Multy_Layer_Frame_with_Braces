"""Plot the acceleration histories of existing waves without running OpenSees."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from results import read_motion


MODEL_DIR = Path(__file__).resolve().parents[1]
ROOT = MODEL_DIR.parent


def model_gravity() -> float:
    parameters = MODEL_DIR / "TCL" / "0.parameters.tcl"
    match = re.search(r"^set g\s+([\d.Ee+\-]+)", parameters.read_text(encoding="utf-8-sig"), re.M)
    if not match:
        raise ValueError("Cannot read model gravity; specify --gravity in mm/s^2")
    return float(match[1])


def plot_wave_time_history(wave: Path, output: Path, units: str = "gal",
                           gravity: float | None = None, wave_dt: float | None = None,
                           scale: float = 1.0, wave_name: str | None = None) -> dict:
    acceleration_g, dt = read_motion(wave, wave_dt)
    if not np.isfinite(scale) or scale < 0:
        raise ValueError("Ground-motion scale must be finite and nonnegative")
    acceleration_g = acceleration_g * scale
    name = wave_name or wave.stem
    gravity = model_gravity() if gravity is None else gravity
    if not np.isfinite(gravity) or gravity <= 0:
        raise ValueError("Gravity must be finite and positive")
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wave-dir", type=Path, default=ROOT / "waves", help="Default: project waves folder")
    parser.add_argument("--waves", nargs="+", type=Path, help="Plot selected files instead of scanning the folder")
    parser.add_argument("--output", type=Path, default=MODEL_DIR / "output" / "wave_time_histories")
    parser.add_argument("--units", choices=("gal", "g", "m/s2"), default="gal")
    parser.add_argument("--gravity", type=float, help="g conversion in mm/s^2; default: model parameter g")
    parser.add_argument("--wave-dt", type=float, help="Sampling dt for plain acceleration files in g")
    args = parser.parse_args()
    try:
        gravity = model_gravity() if args.gravity is None else args.gravity
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if not np.isfinite(gravity) or gravity <= 0:
        parser.error("--gravity must be finite and positive")
    if args.wave_dt is not None and (not np.isfinite(args.wave_dt) or args.wave_dt <= 0):
        parser.error("--wave-dt must be finite and positive")
    if args.waves:
        waves = args.waves
    else:
        if not args.wave_dir.is_dir():
            parser.error(f"Wave folder does not exist: {args.wave_dir}")
        waves = sorted(path for path in args.wave_dir.iterdir() if path.is_file() and path.suffix.lower() == ".at2")
    if not waves:
        parser.error("No AT2 files found")
    if len({path.stem.lower() for path in waves}) != len(waves):
        parser.error("Wave filenames must have distinct stems to avoid overwriting figures")
    output = args.output.resolve()
    rows, failed = [], []
    for wave in waves:
        try:
            row = plot_wave_time_history(wave, output, args.units, gravity, args.wave_dt)
            rows.append(row)
            print(f"Saved {row['image']} (PGA={row['pga_gal']:.6g} gal)")
        except (OSError, ValueError) as exc:
            failed.append(str(exc))
            print(f"FAILED: {wave}: {exc}", file=sys.stderr)
    if rows:
        with (output / "wave_summary.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
