"""单个算例的输入快照、结果复用核对和完成校验；由主线程调用。"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime
from dataclasses import dataclass
import io
import json
from pathlib import Path
import shutil

import numpy as np

from toolkit.results import read_motion
from .config import MODEL_DIR


@dataclass(eq=False)
class PreparedCase:
    args: argparse.Namespace
    brace: str
    wave: Path
    acceleration: np.ndarray
    manifest: dict
    command: list[str]

    @property
    def directory(self) -> Path:
        return self.args.output.resolve() / self.brace / self.wave.stem

    @property
    def label(self) -> str:
        intensity = f"{self.args.gal:g} gal" if self.args.gal is not None else "scaled record"
        return f"[{intensity} {self.brace.upper()}]"


def read_status(case_dir: Path) -> dict[str, str]:
    with (case_dir / "status.csv").open(encoding="utf-8", newline="") as stream:
        return {row["key"]: row["value"] for row in csv.DictReader(stream)}


def make_case(args: argparse.Namespace, brace: str, wave: Path) -> PreparedCase:
    acceleration, wave_dt = read_motion(wave, args.wave_dt)
    if args.duration is not None:
        points = int(np.floor(args.duration / wave_dt + 1e-9)) + 1
        acceleration = acceleration[:points]
        if len(acceleration) < 2:
            raise ValueError("--duration must include at least two samples")
    peer = getattr(args, 'peer_records', {}).get(str(wave.resolve()))
    if getattr(args, 'peer_records', None) and peer is None:
        raise ValueError(f'PEER 清单没有此记录：{wave}')
    scale = peer['scale_factor'] if peer else args.scale
    if args.pga is not None:
        peak = float(np.max(np.abs(acceleration)))
        if peak == 0:
            raise ValueError("Cannot normalize a zero record to a target PGA")
        scale = args.pga / peak
    source_peak = float(np.max(np.abs(acceleration)))
    if args.gal is not None and source_peak == 0:
        raise ValueError("Cannot normalize a zero record to a target PGA")
    analysis_dt = args.analysis_dt if args.analysis_dt is not None else -1
    case_dir = args.output.resolve() / brace / wave.stem
    accel_file = case_dir / "accel_g.txt"
    manifest = {
        "brace": brace, "source": str(wave.resolve()), "wave_dt_s": wave_dt,
        "analysis_dt_s": args.analysis_dt, "npts": len(acceleration),
        # Gal conversion is resolved by Tcl after applying parameter overrides.
        "scale": scale if args.gal is None else None,
        "source_pga_g": source_peak, "target_pga_gal": args.gal,
        "pga_g": source_peak * scale if args.gal is None else None,
        "record_end_s": (len(acceleration) - 1) * wave_dt,
        "free_time_override_s": args.free_time, "build_only": args.build_only,
        "hysteresis_story": args.story, "hysteresis_x_axis": args.x_axis,
        "parameter_overrides": str(args.parameters.resolve()) if args.parameters else None,
    }
    if peer:
        manifest['peer_record'] = peer
    command = [
        str(args.opensees.resolve()), str(MODEL_DIR / "TCL" / "5.analysis.tcl"),
        brace, str(accel_file), str(wave_dt), str(scale), str(analysis_dt),
        str(len(acceleration)), str(case_dir), str(int(args.build_only)),
        str(args.free_time if args.free_time is not None else -1),
        str(args.parameters.resolve()) if args.parameters else "",
        str(args.gal if args.gal is not None else -1),
    ]
    return PreparedCase(args, brace, wave, acceleration, manifest, command)


def write_case_inputs(case: PreparedCase) -> None:
    args, case_dir, manifest = case.args, case.directory, case.manifest
    case_dir.mkdir(parents=True, exist_ok=True)
    np.savetxt(case_dir / "accel_g.txt", case.acceleration, fmt="%.12e")
    (case_dir / "input.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    shutil.copyfile(MODEL_DIR / "TCL" / "0.parameters.tcl", case_dir / "parameters_used.tcl")
    snapshot = case_dir / "source_snapshot"
    snapshot.mkdir(exist_ok=True)
    sources = list((MODEL_DIR / "TCL").glob("*.tcl"))
    for previous in snapshot.glob("*.tcl"):
        if previous.name not in {path.name for path in sources}:
            previous.unlink()
    for source in sources:
        shutil.copyfile(source, snapshot / source.name)
    if args.parameters:
        shutil.copyfile(args.parameters, case_dir / "parameter_overrides.tcl")
    else:
        (case_dir / "parameter_overrides.tcl").unlink(missing_ok=True)
    (case_dir / "status.csv").unlink(missing_ok=True)
    (case_dir / "process.json").unlink(missing_ok=True)


def can_reuse(case: PreparedCase, *, stopped: bool = False) -> bool:
    """核对同一套输入；停止工况仅复用诊断证据，不作为完整响应。"""
    directory, args = case.directory, case.args
    try:
        process = json.loads((directory / 'process.json').read_text(encoding='utf-8'))
        status = read_status(directory)
        expected = 'failed' if stopped else 'built' if args.build_only else 'completed'
        if process['command'] != case.command or status.get('status') != expected:
            return False
        if stopped:
            if process['return_code'] == 0:
                return False
            if args.gal is not None and not np.isclose(float(status['pga_gal']), args.gal, rtol=1e-10):
                return False
            if args.gal is None and not np.isclose(float(status['ground_motion_scale']), case.manifest['scale'], rtol=1e-12, atol=0):
                return False
        elif process['return_code'] != 0:
            return False
        sources = list((MODEL_DIR / 'TCL').glob('*.tcl'))
        snapshot = directory / 'source_snapshot'
        if {path.name for path in snapshot.glob('*.tcl')} != {path.name for path in sources}:
            return False
        if any((snapshot / path.name).read_bytes() != path.read_bytes() for path in sources):
            return False
        if (directory / 'parameters_used.tcl').read_bytes() != (MODEL_DIR / 'TCL/0.parameters.tcl').read_bytes():
            return False
        if args.parameters and (directory / 'parameter_overrides.tcl').read_bytes() != args.parameters.read_bytes():
            return False
        motion = io.StringIO()
        np.savetxt(motion, case.acceleration, fmt='%.12e')
        if (directory / 'accel_g.txt').read_text(encoding='utf-8') != motion.getvalue():
            return False
        if not stopped:
            inputs = json.loads((directory / 'input.json').read_text(encoding='utf-8'))
            if inputs.get('brace') != case.brace or inputs.get('target_pga_gal') != args.gal:
                return False
            if args.gal is None and not np.isclose(inputs['scale'], case.manifest['scale'], rtol=1e-12, atol=0):
                return False
            if args.gal is not None and not np.isclose(inputs['pga_gal'], args.gal, rtol=1e-10, atol=1e-10):
                return False
            if not args.build_only:
                from toolkit.ploter.plot_results_comparison import load_case
                load_case(directory, case.brace, args.story)
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def validate_plot_source(case: PreparedCase) -> None:
    """Use saved simulation inputs for replotting, even if current Tcl changed."""
    from toolkit.ploter.plot_results_comparison import load_case

    directory = case.directory
    process = json.loads((directory / "process.json").read_text(encoding="utf-8"))
    if process["return_code"] != 0:
        raise ValueError("--plots-only requires a normally completed solver process")
    load_case(directory, case.brace, case.args.story)
    inputs = json.loads((directory / "input.json").read_text(encoding="utf-8"))
    if case.args.gal is not None and not np.isclose(inputs["pga_gal"], case.args.gal, rtol=1e-10, atol=1e-10):
        raise ValueError("--plots-only: saved PGA differs from the selected result group")


def save_case_metadata(case: PreparedCase) -> dict[str, str]:
    """子进程退出后立即保存实际输入，便于 Python 意外中断后的复用。"""
    case_dir, manifest = case.directory, case.manifest
    status = read_status(case_dir) if (case_dir / "status.csv").exists() else {}
    if "analysis_dt_s" in status:
        manifest["analysis_dt_s"] = float(status["analysis_dt_s"])
        manifest["gravity_acceleration_mm_s2"] = float(status["gravity_acceleration_mm_s2"])
        manifest["scale"] = float(status["ground_motion_scale"])
        for name in ("source_pga_g", "source_pga_gal", "pga_g", "pga_gal"):
            manifest[name] = float(status[name])
        (case_dir / "input.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return status


def finish_case(case: PreparedCase, process_info: dict) -> Path:
    args, brace, case_dir, manifest = case.args, case.brace, case.directory, case.manifest
    returncode, elapsed, label = process_info["return_code"], process_info["elapsed_seconds"], case.label
    status = save_case_metadata(case)
    expected_status = "built" if args.build_only else "completed"
    if returncode != 0 or status.get("status") != expected_status:
        detail = status.get("message", process_info.get("message", "OpenSees did not report successful completion"))
        if returncode != 0:
            detail += f" (process exit {process_info['return_code_hex']})"
        if status.get("status") != "failed":
            with (case_dir / "status.csv").open("a", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                if not status:
                    writer.writerow(["key", "value"])
                writer.writerow(["status", "failed"])
                writer.writerow(["message", detail])
        raise RuntimeError(f"{brace}: {detail}. See {case_dir / 'opensees.log'}")
    if args.gal is not None and not np.isclose(manifest["pga_gal"], args.gal, rtol=1e-10, atol=1e-10):
        raise RuntimeError(f"{brace}: actual PGA {manifest['pga_gal']} gal differs from target {args.gal} gal")
    peer = getattr(args, 'peer_records', {}).get(str(case.wave.resolve()))
    if peer and not np.isclose(manifest['scale'], peer['scale_factor'], rtol=1e-12, atol=0):
        raise RuntimeError(f"{brace}: actual scale {manifest['scale']} differs from PEER Scale Factor {peer['scale_factor']}")
    print(f"{label} PGA={manifest['pga_gal']:.8g} gal, scale={manifest['scale']:.10g}", flush=True)
    if not args.build_only:
        from toolkit.results import summarize
        summarize(case_dir)
    print(f"{label} {expected_status}; elapsed {elapsed:.1f} s", flush=True)
    return case_dir


def import_verified(source, target, stopped=False):
    """Keep original process evidence while relocating only raw data and sources."""
    target.directory.mkdir(parents=True)
    for path in source.directory.iterdir():
        if path.is_file() and path.suffix.lower() not in {'.png', '.svg', '.pdf', '.html'}:
            if path.name != 'bflp_combined_hysteresis.csv':
                shutil.copy2(path, target.directory / path.name)
        elif path.is_dir() and (path.name == 'source_snapshot' or path.name.startswith('failed_attempt_')):
            shutil.copytree(path, target.directory / path.name)
    process_path = target.directory / 'process.json'
    process = json.loads(process_path.read_text(encoding='utf-8'))
    origin = {'source_directory': str(source.directory), 'original_process': process,
              'verified_at': datetime.now().astimezone().isoformat(),
              'status': 'stopped' if stopped else 'completed',
              'checks': ['exact command, motion and Tcl sources', 'actual PGA',
                         'stopped evidence' if stopped else 'normal exit and full response duration']}
    (target.directory / 'reuse_origin.json').write_text(json.dumps(origin, indent=2), encoding='utf-8')
    process['command'], process['relocated_from'] = target.command, str(source.directory)
    process_path.write_text(json.dumps(process, indent=2), encoding='utf-8')
    if not can_reuse(target, stopped=stopped):
        raise ValueError(f'Imported case failed verification: {target.directory}')
