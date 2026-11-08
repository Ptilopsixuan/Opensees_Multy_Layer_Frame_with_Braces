"""运行日志及实时进度保存；即使后续中断，也能看到最后阶段。"""
from __future__ import annotations

from contextlib import contextmanager, redirect_stderr, redirect_stdout
import csv
from datetime import datetime
import faulthandler
import json
from pathlib import Path
import sys
import time

from .config import RunPlan


def _replace_snapshot(source: Path, target: Path) -> None:
    """Allow a brief Windows reader/antivirus lock without losing run state."""
    for attempt in range(6):
        try:
            source.replace(target)
            return
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.02 * 2**attempt)


class RunState:
    def __init__(self, plan: RunPlan):
        self.output, self.phase, self.error = plan.output, "preparing", ""
        self.rows = {}
        for group in plan.groups:
            for brace in plan.args.braces:
                for wave in plan.waves:
                    directory = group.output.resolve() / brace / wave.stem
                    self.rows[str(directory)] = {
                        "target_pga_gal": group.gal, "brace": brace, "wave": wave.stem,
                        "status": "queued", "message": "", "case_directory": str(directory),
                        "reused": False,
                    }
        self.save()

    @property
    def outcomes(self) -> list[dict]:
        return list(self.rows.values())

    def update(self, case, status: str, message: str = "", reused: bool = False) -> None:
        self.rows[str(case.directory)].update(status=status, message=message, reused=reused)
        self.save()

    def set_phase(self, phase: str, error: str = "") -> None:
        self.phase, self.error = phase, error
        self.save()
        print(f"Phase: {phase}" + (f"; {error}" if error else ""), flush=True)

    def save(self) -> None:
        rows = self.outcomes
        path = self.output / "run_status.csv"
        temporary = path.with_suffix(".csv.tmp")
        with temporary.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        _replace_snapshot(temporary, path)
        snapshot = {"phase": self.phase, "error": self.error,
                    "updated_at": datetime.now().astimezone().isoformat(),
                    "total": len(rows), "completed": sum(row["status"] in {"completed", "built"} for row in rows),
                    "failed": sum(row["status"] == "failed" for row in rows), "cases": rows}
        path = self.output / "run_state.json"
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
        _replace_snapshot(temporary, path)


class _Tee:
    def __init__(self, console, log):
        self.console, self.log = console, log

    def write(self, text):
        self.console.write(text)
        self.log.write(text)
        self.log.flush()
        return len(text)

    def flush(self):
        self.console.flush()
        self.log.flush()


@contextmanager
def run_logging(output: Path):
    output.mkdir(parents=True, exist_ok=True)
    was_enabled = faulthandler.is_enabled()
    with (output / "run.log").open("a", encoding="utf-8", buffering=1) as log, \
            (output / "python_fault.log").open("a", encoding="utf-8", buffering=1) as fault:
        faulthandler.enable(file=fault, all_threads=True)
        try:
            with redirect_stdout(_Tee(sys.stdout, log)), redirect_stderr(_Tee(sys.stderr, log)):
                print(f"\nRun started: {datetime.now().astimezone().isoformat()}", flush=True)
                yield
        finally:
            faulthandler.disable()
            if was_enabled:
                faulthandler.enable()
