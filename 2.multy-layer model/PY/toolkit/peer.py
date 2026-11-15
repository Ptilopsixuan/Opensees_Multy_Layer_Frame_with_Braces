"""Read complete PEER _SearchResults.csv reports, including search criteria."""
import csv
import hashlib
from dataclasses import dataclass
import io
import math
from pathlib import Path
import re


def normalized(value):
    return re.sub(r"[^a-z0-9]", "", value.lower())


def numbers(value):
    return [float(x) for x in re.findall(r"[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?", value)]


@dataclass
class Report:
    path: Path
    criteria: dict
    records: list


def read_report(path):
    path = Path(path)
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252", "gb18030"):
        try:
            content = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError(f"不能识别 CSV 编码：{path}")
    rows = list(csv.reader(io.StringIO(content), skipinitialspace=True))
    criteria, header, records = {}, None, []
    required = {"recordsequencenumber", "meansquarederror", "scalefactor",
                "horizontal1accfilename"}
    for row in rows:
        cells = [cell.strip().strip('"').strip() for cell in row]
        keys = [normalized(cell) for cell in cells]
        if required <= set(keys):
            header = {key: i for i, key in enumerate(keys)}
            break
        if len(cells) >= 2 and cells[0].endswith(":"):
            criteria[normalized(cells[0])] = ",".join(cells[1:]).strip(", ")
    if header is None:
        raise ValueError(f"{path}: 缺少完整 PEER 元数据表头；请保留原始 _SearchResults.csv")
    header_index = next(i for i, row in enumerate(rows)
                        if required <= {normalized(c.strip()) for c in row})
    for line, row in enumerate(rows[header_index + 1:], header_index + 2):
        def get(key):
            index = header.get(key, len(row))
            return row[index].strip().strip('"').strip() if index < len(row) else ""
        serial = get("recordsequencenumber")
        if not re.fullmatch(r"\d+(?:\.0+)?", serial):
            if records:
                break  # The following report sections are not metadata rows.
            continue
        try:
            rsn = int(float(serial))
            scale, mse = float(get("scalefactor")), float(get("meansquarederror"))
            file = get("horizontal1accfilename")
            if (rsn <= 0 or not math.isfinite(scale) or scale <= 0
                    or not math.isfinite(mse) or mse < 0
                    or not file.lower().endswith(".at2")
                    or "/" in file or "\\" in file
                    or not re.match(rf"RSN0*{rsn}_", file, re.I)):
                raise ValueError("RSN、MSE、Scale Factor 或 H1 文件名无效")
            ordinate = get("spectralordinate") or criteria.get("component", "")
            if normalized(ordinate) != "h1":
                raise ValueError(f"需要 H1，实际为 {ordinate!r}")
            records.append(dict(rsn=rsn, file=file, scale_factor=scale, mse=mse,
                                event=get("earthquakename"), station=get("stationname"),
                                magnitude=get("magnitude"), rrup_km=get("rrupkm"),
                                vs30_mps=get("vs30msec"), source_csv=str(path.resolve())))
        except ValueError as exc:
            raise ValueError(f"{path.name} 第 {line} 行：{exc}") from exc
    if not records or len({r["rsn"] for r in records}) != len(records):
        raise ValueError(f"{path}: 元数据为空或含重复 RSN")
    return Report(path, criteria, records)


def load_suite(csv_path, wave_dir):
    """Resolve only the exported H1 records, preserving every final Scale Factor."""
    report = read_report(csv_path)
    for key, expected in {'component': 'h1', 'suiteaverage': 'arithmetic',
                          'scalingmethod': 'minimizemse'}.items():
        if normalized(report.criteria.get(key, '')) != expected:
            raise ValueError(f'{report.path}: {key} 应为 {expected}')
    damping = float(report.criteria.get('dampingratio', 'nan'))
    if not math.isfinite(damping) or not 0 < damping < 1:
        raise ValueError('CSV 缺少有效阻尼比')
    directory = Path(wave_dir)
    if not directory.is_dir():
        raise ValueError(f'找不到地震波文件夹：{directory}')
    paths = {}
    for path in directory.rglob('*'):
        if path.is_file() and path.suffix.lower() == '.at2':
            paths.setdefault(path.name.casefold(), []).append(path.resolve())
    digest = hashlib.sha256(report.path.read_bytes()).hexdigest()
    records, missing = [], []
    for row in report.records:
        matches = paths.get(row['file'].casefold(), [])
        if not matches:
            missing.append(row['file'])
            continue
        hashes = {hashlib.sha256(p.read_bytes()).hexdigest() for p in matches}
        if len(hashes) != 1:
            raise ValueError(f'同名 AT2 内容不同：{row["file"]}')
        records.append({**row, 'actual_path': str(matches[0]), 'sha256': hashes.pop(),
                        'source_csv_sha256': digest})
    if missing:
        raise ValueError('缺少 CSV 指定的 H1：' + ', '.join(missing))
    return report, records


def read_exported_spectra(csv_path):
    """Read the actual uploaded target and already-scaled PEER spectra."""
    import numpy as np
    rows = list(csv.reader(Path(csv_path).read_text(encoding='utf-8-sig').splitlines(),
                           skipinitialspace=True))
    start = next((i for i, row in enumerate(rows) if row and normalized(row[0]) == 'periodsec'
                  and len(row) > 2 and normalized(row[1]) == 'targetpsag'), None)
    if start is None:
        raise ValueError('CSV 中缺少 Scaled Spectra / Target pSa 表')
    header, values = rows[start], []
    for row in rows[start+1:]:
        if not row or not row[0].strip():
            break
        values.append([float(v) for v in row])
    data = np.asarray(values)
    if (data.ndim != 2 or data.shape[1] != len(header) or len(data) < 2
            or not np.isfinite(data).all() or np.any(np.diff(data[:, 0]) <= 0)
            or np.any(data[:, 0] < 0) or np.any(data[:, 1:] < 0)):
        raise ValueError('CSV 中的反应谱数值无效')
    return header, data
