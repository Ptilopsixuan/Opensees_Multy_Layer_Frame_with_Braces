"""Edit the settings below, then run brace analyses and plots directly."""
from __future__ import annotations

import csv
import json
import shutil
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BRACE_HYSTERESIS_DIR = PROJECT_ROOT / "1.brace hysteresis"
TCL_EXE = PROJECT_ROOT / "OpenSeesChuckv2.exe"
TCL_SCRIPT = BRACE_HYSTERESIS_DIR / "TCL" / "4.analysis.tcl"
OUTPUT_ROOT = BRACE_HYSTERESIS_DIR / "output"
BRACES = ("brb", "csc", "tsc", "lpsc", "bflp")

# ===================================================================================
# ================================= Parameter =======================================
# ===================================================================================
YIELD_FORCE = 700e3  # 每根支撑的屈服力，N
MAKE_PLOTS = True  # False 时只计算，不绘图
# ===================================================================================

def run_case(case_name: str, output_root: Path) -> None:
    case_dir = output_root / case_name
    case_dir.mkdir(parents=True, exist_ok=True)
    status_path = case_dir / "status.csv"
    status_path.unlink(missing_ok=True)
    shutil.copytree(BRACE_HYSTERESIS_DIR / "TCL", case_dir / "source_snapshot", dirs_exist_ok=True)
    (case_dir / "input.json").write_text(json.dumps({
        "brace": case_name, "target_yield_force_N": YIELD_FORCE,
        "bflp_formulation": "series" if case_name == "bflp" else None,
    }, indent=2), encoding="utf-8")
    command = [str(TCL_EXE.resolve()), str(TCL_SCRIPT), case_name,
               str(YIELD_FORCE), str(output_root)]
    print(f"Running {case_name} -> {case_dir}", flush=True)
    log_path = case_dir / "opensees.log"
    with log_path.open("w", encoding="utf-8") as log:
        result = subprocess.run(command, cwd=PROJECT_ROOT, stdout=log, stderr=subprocess.STDOUT)
    status = {}
    if status_path.exists():
        with status_path.open(newline="", encoding="utf-8") as stream:
            status = {row["key"]: row["value"] for row in csv.DictReader(stream)}
    # This OpenSees executable can return zero even when a Tcl script aborts.
    if result.returncode != 0 or status.get("status") != "completed":
        raise RuntimeError(f"{case_name} did not complete; see {log_path}")
    print(f"{case_name}: completed ({status['accepted_steps']} accepted steps)", flush=True)


def main() -> None:
    if not BRACES or any(brace not in {"brb", "csc", "tsc", "lpsc", "bflp"} for brace in BRACES):
        raise ValueError("BRACES must select from brb, csc, tsc, lpsc and bflp")
    if not 0 < YIELD_FORCE < float("inf"):
        raise ValueError("YIELD_FORCE must be finite and positive")
    if not TCL_EXE.is_file():
        raise FileNotFoundError(f"OpenSees executable not found: {TCL_EXE}")

    output_root = OUTPUT_ROOT.resolve()
    for case_name in BRACES:
        run_case(case_name, output_root)
    if not MAKE_PLOTS:
        return

    # All force histories must be available before choosing the common scale.
    from plot_brace_hysteresis import plot_brace_hysteresis, shared_force_ticks
    y_ticks = shared_force_ticks(output_root)
    for case_name in BRACES:
        path = plot_brace_hysteresis(case_name, output_root, y_ticks=y_ticks)
        print(f"Saved: {path}")
    if len(BRACES) > 1:
        from plot_brace_comparison import plot_brace_comparison
        path = plot_brace_comparison(BRACES, output_root=output_root)
        print(f"Saved: {path}")

    # Geometry is read from the completed analyses above.
    from plot_frame_geometry import plot_frame_geometry
    single_diagonal = next((brace for brace in BRACES if brace != "bflp"), None)
    if single_diagonal:
        path = plot_frame_geometry(single_diagonal, output_root)
        print(f"Saved: {path}")
    if "bflp" in BRACES:
        path = plot_frame_geometry("bflp", output_root)
        print(f"Saved: {path}")


if __name__ == "__main__":
    main()
