"""Ground-motion parsing, response loading and drift statistics."""
from __future__ import annotations

import csv
import re
from pathlib import Path

import numpy as np


RESIDUAL_METHOD = "free_vibration_extrema_midpoint"
# The bundled solver's getTime returns six decimal places. Its final remainder
# step can therefore end a fraction of a microsecond away from the target,
# while response recorders retain more digits.
END_TIME_TOLERANCE_S = 1e-6


def read_motion(path: str | Path, plain_dt: float | None = None) -> tuple[np.ndarray, float]:
    """PEER AT2: read NPTS/DT. Plain files: accelerations in g and explicit dt."""
    path = Path(path)
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if path.suffix.lower() == ".at2" or (plain_dt is None and any("NPTS" in line.upper() for line in lines)):
        header_index = next((i for i, line in enumerate(lines) if "NPTS" in line.upper()), None)
        if header_index is None:
            raise ValueError(f"{path}: missing AT2 NPTS/DT header")
        match = re.search(r"NPTS\s*=\s*(\d+)\s*,?\s*DT\s*=\s*([\d.EeDd+\-]+)", lines[header_index], re.I)
        if not match:
            raise ValueError(f"{path}: invalid AT2 header")
        if not any(re.search(r"UNITS\s+OF\s+G\b", line, re.I) for line in lines[:header_index + 1]):
            raise ValueError(f"{path}: expected AT2 acceleration in units of g")
        expected = int(match[1])
        dt = float(match[2].replace("D", "E").replace("d", "e"))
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



def table(case_dir: Path, filename: str) -> list[dict[str, str]]:
    with (case_dir / filename).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def history(case_dir: Path, filename: str) -> np.ndarray:
    data = np.loadtxt(case_dir / filename, ndmin=2)
    if not np.isfinite(data).all() or len(data) < 2 or np.any(np.diff(data[:, 0]) <= 0):
        raise ValueError(f"{filename}: expected finite, increasing response history")
    return data


def roof_displacement_history(case_dir: Path) -> tuple[np.ndarray, np.ndarray]:
    data = history(case_dir, "floor_disp.out")
    if data.shape[1] < 2:
        raise ValueError("floor_disp.out: expected a time column and floor displacements")
    # The last response column is the roof; remove the equilibrated gravity offset.
    return data[:, 0], data[:, -1] - data[0, -1]


def drift_history(case_dir: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    data = history(case_dir, "floor_disp.out")
    heights = np.array([float(row["height_mm"]) for row in table(case_dir, "floors.csv")])
    if data.shape[1] != len(heights) + 1:
        raise ValueError("Floor response columns do not match floors.csv")
    if not np.isfinite(heights).all() or np.any(heights <= 0):
        raise ValueError("Floor heights must be finite and positive")
    # Earthquake displacement measured from the equilibrated gravity state.
    displacement = data[:, 1:] - data[0, 1:]
    story_displacement = np.diff(displacement, axis=1, prepend=0.0)
    return data[:, 0], story_displacement / heights, heights


def residual_drift(time: np.ndarray, drift: np.ndarray, record_end: float) -> np.ndarray:
    """Signed midpoint of each story's extrema over the entire free vibration."""
    if not np.isfinite(record_end) or record_end < time[0] or record_end > time[-1] + END_TIME_TOLERANCE_S:
        raise ValueError("Ground-motion end is outside the response history")
    start = min(record_end, time[-1])
    # An adaptive step can straddle the start; include its interpolated boundary value.
    boundary = np.array([np.interp(start, time, drift[:, i]) for i in range(drift.shape[1])])
    free_drift = np.vstack((boundary, drift[time > start]))
    return (np.max(free_drift, axis=0) + np.min(free_drift, axis=0)) / 2


def brace_direction_cosines(case_dir: Path, info: list[dict[str, str]]) -> np.ndarray:
    """Read the installed brace axes, with coordinate fallback for old results."""
    nodes = {row["tag"]: row for row in table(case_dir, "numbering.csv") if row["category"] == "node"}

    def x_of(tag: str) -> float:
        coordinates = dict(item.split("=", 1) for item in nodes[tag]["details"].split())
        return float(coordinates["x"])

    cosines = []
    for row in info:
        length = float(row["length_mm"])
        if not np.isfinite(length) or length <= 0:
            raise ValueError(f"Brace {row['element']} has an invalid initial length")
        # Staged trusses use the gravity-deformed installation direction.
        # Older result files retain the original coordinate-based projection.
        cosine = (float(row["cos_x"]) if row.get("cos_x")
                  else (x_of(row["node_j"]) - x_of(row["node_i"])) / length)
        if not np.isfinite(cosine) or abs(cosine) > 1 + 1e-8:
            raise ValueError(f"Brace {row['element']} has invalid node coordinates")
        cosines.append(cosine)
    return np.asarray(cosines)


def brace_lateral_history(case_dir: Path, story: int = 1) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return story displacement (mm) and the sum of brace horizontal forces (N)."""
    time, drift, heights = drift_history(case_dir)
    if not 1 <= story <= len(heights):
        raise ValueError(f"Story {story} is outside the model's floor range")
    info = table(case_dir, "brace_info.csv")
    indices = [i for i, row in enumerate(info) if int(row["story"]) == story]
    if not indices:
        raise ValueError(f"No braces recorded for story {story}")
    force = history(case_dir, "brace_force.out")
    if force.shape[1] != len(info) + 1:
        raise ValueError("Brace force columns do not match brace_info.csv")
    if len(time) != len(force) or not np.allclose(time, force[:, 0], atol=1e-8, rtol=0):
        raise ValueError("Floor and brace histories do not align")
    cosines = brace_direction_cosines(case_dir, info)
    lateral_force = np.zeros(len(time))
    for i in indices:
        lateral_force += force[:, i + 1] * cosines[i]
    return time, drift[:, story - 1] * heights[story - 1], lateral_force


def summarize(case_dir: Path) -> None:
    time, drift, heights = drift_history(case_dir)
    status = {row["key"]: row["value"] for row in table(case_dir, "status.csv")}
    if status.get("status") != "completed":
        raise ValueError("Cannot summarize an incomplete analysis")
    if not np.isclose(time[-1], float(status["target_time_s"]), atol=END_TIME_TOLERANCE_S, rtol=0):
        raise ValueError("Response history does not reach the requested end time")
    # 先取整个自由振动段的最大值与最小值的平均，再取绝对值绘图。
    signed_residual = residual_drift(time, drift, float(status["record_end_s"]))
    with (case_dir / "drift_summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["story", "max_abs_drift", "residual_drift", "signed_residual_drift", "final_drift"])
        for i in range(len(heights)):
            writer.writerow([i + 1, np.max(np.abs(drift[:, i])), abs(signed_residual[i]),
                             signed_residual[i], drift[-1, i]])
    np.savetxt(case_dir / "story_drift.csv", np.column_stack((time, drift)), delimiter=",",
               header="time_s," + ",".join(f"story_{i+1:02d}" for i in range(len(heights))), comments="")


def save_csv(path, rows):
    if not rows:
        path.unlink(missing_ok=True)
        return
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
