"""读取 PEER 报告指定的 H1 原始地震动及最终 Scale Factor。

直接运行只显示记录信息；导入本文件不会读取数据或启动结构分析。
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
import re

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
WAVE_DIR = ROOT / "waves" / "UnscaledAccRecord13458"
SEARCH_RESULTS = WAVE_DIR / "_SearchResults.csv"


@dataclass(frozen=True)
class H1Record:
    rsn: int
    path: Path
    scale_factor: float
    dt: float
    acceleration_g: np.ndarray  # 原始加速度，单位 g，尚未乘放大系数。

    @property
    def scaled_acceleration_g(self) -> np.ndarray:
        """调幅后的加速度，单位 g；原始数组不变。"""
        return self.acceleration_g * self.scale_factor


def read_at2(path: str | Path) -> tuple[np.ndarray, float]:
    """读取 AT2 的加速度 (g) 与采样间隔 (s)，核对单位和样本数。"""
    path = Path(path)
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    index = next((i for i, line in enumerate(lines) if "NPTS" in line.upper()), None)
    if index is None:
        raise ValueError(f"{path.name}: 缺少 NPTS/DT。")
    match = re.search(r"NPTS\s*=\s*(\d+)\s*,?\s*DT\s*=\s*([\d.EeDd+\-]+)", lines[index], re.I)
    if match is None:
        raise ValueError(f"{path.name}: 无法解析 NPTS/DT。")
    if not any(re.search(r"UNITS\s+OF\s+G\b", line, re.I) for line in lines[:index + 1]):
        raise ValueError(f"{path.name}: 加速度单位必须为 g。")
    npts = int(match[1])
    dt = float(match[2].replace("D", "E").replace("d", "e"))
    values = " ".join(lines[index + 1:]).replace("D", "E").replace("d", "e").split()
    acceleration = np.asarray(values, dtype=float)
    if npts < 2 or len(acceleration) != npts or not np.isfinite(acceleration).all():
        raise ValueError(f"{path.name}: 样本数或加速度数据无效，NPTS={npts}，实际 {len(acceleration)} 点。")
    if not np.isfinite(dt) or dt <= 0:
        raise ValueError(f"{path.name}: DT 必须为有限正数。")
    return acceleration, dt


def read_h1_waves(
    csv_path: str | Path = SEARCH_RESULTS,
    wave_dir: str | Path = WAVE_DIR,
) -> list[H1Record]:
    """按 CSV 顺序读取 H1；系数取 Scale Factor，保留原始波形。"""
    csv_path, wave_dir = Path(csv_path), Path(wave_dir)
    paths = {p.name.casefold(): p.resolve() for p in wave_dir.iterdir()
             if p.is_file() and p.suffix.lower() == ".at2"}
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        rows = [[cell.strip() for cell in row] for row in csv.reader(stream, skipinitialspace=True)]
    required = {"Result ID", "Spectral Ordinate", "Record Sequence Number",
                "Scale Factor", "Horizontal-1 Acc. Filename"}
    start = next((i for i, row in enumerate(rows) if required <= set(row)), None)
    if start is None:
        raise ValueError(f"{csv_path.name}: 缺少完整 H1 元数据表头。")
    columns = {name: rows[start].index(name) for name in required}
    records, seen = [], set()
    for line, row in enumerate(rows[start + 1:], start + 2):
        if not row or not row[0]:
            break
        if not row[0].isdigit():
            raise ValueError(f"{csv_path.name} 第 {line} 行: Result ID 无效。")
        if len(row) <= max(columns.values()):
            raise ValueError(f"{csv_path.name} 第 {line} 行: 元数据不完整。")
        if row[columns["Spectral Ordinate"]].upper() != "H1":
            raise ValueError(f"{csv_path.name} 第 {line} 行: 需要 H1 记录。")
        rsn = int(row[columns["Record Sequence Number"]])
        factor = float(row[columns["Scale Factor"]])
        filename = row[columns["Horizontal-1 Acc. Filename"]]
        if rsn <= 0 or rsn in seen:
            raise ValueError(f"{csv_path.name}: RSN 无效或重复：{rsn}。")
        if not np.isfinite(factor) or factor <= 0:
            raise ValueError(f"RSN{rsn}: Scale Factor 必须为有限正数。")
        if not re.match(rf"RSN0*{rsn}_", filename, re.I):
            raise ValueError(f"RSN{rsn}: H1 文件名与 RSN 不符：{filename}。")
        path = paths.get(filename.casefold())
        if path is None:
            raise FileNotFoundError(f"缺少 CSV 指定的 H1 文件：{filename}")
        acceleration, dt = read_at2(path)
        records.append(H1Record(rsn, path, factor, dt, acceleration))
        seen.add(rsn)
    if not records:
        raise ValueError(f"{csv_path.name}: 没有可读取的 H1 记录。")
    return records


def main() -> None:
    records = read_h1_waves()
    for record in records:
        pga = np.max(np.abs(record.acceleration_g)) * record.scale_factor
        print(f"RSN{record.rsn}: {record.path.name}  SF={record.scale_factor:g}  "
              f"dt={record.dt:g} s  N={record.acceleration_g.size}  scaled PGA={pga:.6g} g")
    print(f"共 {len(records)} 条 H1 记录。")


if __name__ == "__main__":
    main()
