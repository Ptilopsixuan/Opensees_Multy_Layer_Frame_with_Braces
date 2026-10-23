"""Response loading and drift statistics, independent of plotting."""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np


def table(case_dir: Path, filename: str) -> list[dict[str, str]]:
    with (case_dir / filename).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def history(case_dir: Path, filename: str) -> np.ndarray:
    data = np.loadtxt(case_dir / filename, ndmin=2)
    if not np.isfinite(data).all() or len(data) < 2 or np.any(np.diff(data[:, 0]) <= 0):
        raise ValueError(f"{filename}: expected finite, increasing response history")
    return data


def drift_history(case_dir: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    data = history(case_dir, "floor_disp.out")
    heights = np.array([float(row["height_mm"]) for row in table(case_dir, "floors.csv")])
    if data.shape[1] != len(heights) + 1:
        raise ValueError("Floor response columns do not match floors.csv")
    # Earthquake displacement measured from the equilibrated gravity state.
    displacement = data[:, 1:] - data[0, 1:]
    story_displacement = np.diff(displacement, axis=1, prepend=0.0)
    return data[:, 0], story_displacement / heights, heights


def summarize(case_dir: Path) -> None:
    time, drift, heights = drift_history(case_dir)
    status = {row["key"]: row["value"] for row in table(case_dir, "status.csv")}
    if status.get("status") != "completed":
        raise ValueError("Cannot summarize an incomplete analysis")
    if not np.isclose(time[-1], float(status["target_time_s"]), atol=1e-7, rtol=0):
        raise ValueError("Response history does not reach the requested end time")
    record_end = float(status["record_end_s"])
    window = float(status["residual_window_s"])
    residual = np.full(len(heights), np.nan)
    if window > 0 and time[-1] - record_end >= window - 1e-7:
        start = time[-1] - window
        mask = time > start
        tail_time = np.concatenate(([start], time[mask]))
        tail_drift = np.vstack(([np.interp(start, time, drift[:, i]) for i in range(len(heights))], drift[mask]))
        # Time-weighted averaging also handles adaptive substeps.
        residual = np.trapezoid(tail_drift, tail_time, axis=0) / window
    with (case_dir / "drift_summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["story", "max_abs_drift", "residual_mean_drift", "final_drift"])
        for i in range(len(heights)):
            writer.writerow([i + 1, np.max(np.abs(drift[:, i])), residual[i], drift[-1, i]])
    np.savetxt(case_dir / "story_drift.csv", np.column_stack((time, drift)), delimiter=",",
               header="time_s," + ",".join(f"story_{i+1:02d}" for i in range(len(heights))), comments="")
