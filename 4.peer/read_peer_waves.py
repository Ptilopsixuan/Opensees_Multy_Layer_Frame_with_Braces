"""读取 PEER 的 H1 原始波形与最终系数；直接运行只显示记录信息。"""
from dataclasses import dataclass
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODEL_PY = ROOT / "2.multy-layer model/PY"
sys.path.insert(0, str(MODEL_PY))
from toolkit.peer import load_suite
from toolkit.results import read_motion as read_at2

# ================== 参数 ==================
WAVE_DIR = ROOT / "waves/UnscaledAccRecord13458"
SEARCH_RESULTS = WAVE_DIR / "_SearchResults.csv"
# ==========================================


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


def read_h1_waves(csv_path: str | Path = SEARCH_RESULTS,
                  wave_dir: str | Path = WAVE_DIR) -> list[H1Record]:
    """按 CSV 顺序读取原始 H1，Scale Factor 由调用者施加一次。"""
    _, metadata = load_suite(csv_path, wave_dir)
    records = []
    for row in metadata:
        path = Path(row['actual_path'])
        acceleration, dt = read_at2(path)
        records.append(H1Record(row['rsn'], path, row['scale_factor'], dt, acceleration))
    return records


def main() -> None:
    records = read_h1_waves()
    for record in records:
        pga = np.max(np.abs(record.acceleration_g)) * record.scale_factor
        print(f"RSN{record.rsn}: {record.path.name}  SF={record.scale_factor:g}  "
              f"dt={record.dt:g} s  N={record.acceleration_g.size}  scaled PGA={pga:.6g} g")
    print(f"共 {len(records)} 条 H1 记录。")


if __name__ == "__main__":
    from toolkit import configure_console
    configure_console()
    main()
