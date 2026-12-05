"""主线程管理多个 OpenSees 子进程：启动、进度、退出码和崩溃重试。"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Callable, TextIO

from .case import PreparedCase
from .config import MODEL_DIR, ROOT

NATIVE_ACCESS_VIOLATION = 0xC0000005


def run_renderer(module: str, request: Path) -> int:
    """在独立进程串行绘图，转发输出，并在中断时回收子进程。"""
    environment = dict(os.environ, MPLBACKEND='Agg', PYTHONIOENCODING='utf-8', PYTHONUNBUFFERED='1')
    command = [sys.executable, '-u', '-m', module, str(request)]
    with subprocess.Popen(command, cwd=MODEL_DIR / 'PY', env=environment,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding='utf-8', errors='replace') as process:
        try:
            for line in process.stdout:
                print(line, end='', flush=True)
            return process.wait()
        except BaseException:
            process.terminate()
            process.wait()
            raise


def latest_recorded_time(case_dir: Path) -> str:
    try:
        path = case_dir / "floor_disp.out"
        with path.open("rb") as stream:
            stream.seek(max(0, path.stat().st_size - 4096))
            lines = stream.read().splitlines()
        for line in reversed(lines[:-1]):
            fields = line.split()
            if len(fields) > 1:
                return f"t={float(fields[0]):.3f} s"
    except (OSError, ValueError):
        pass
    return "building / gravity equilibrium"


def archive_failed_attempt(case_dir: Path) -> Path:
    number = 1
    while (case_dir / f"failed_attempt_{number:02d}").exists():
        number += 1
    archive = case_dir / f"failed_attempt_{number:02d}"
    archive.mkdir()
    inputs = {"input.json", "accel_g.txt", "parameters_used.tcl", "parameter_overrides.tcl"}
    for path in case_dir.iterdir():
        if path.is_file() and path.name not in inputs:
            path.replace(archive / path.name)
    return archive


@dataclass
class SolverTask:
    case: PreparedCase
    started: float = field(default_factory=time.monotonic)
    attempts: list[dict] = field(default_factory=list)
    process: subprocess.Popen | None = None
    log: TextIO | None = None
    attempt_started: float = 0
    heartbeat: float = 0

    def start(self) -> None:
        self.attempt_started = self.heartbeat = time.monotonic()
        self.log = (self.case.directory / "opensees.log").open("w", encoding="utf-8")
        try:
            self.process = subprocess.Popen(self.case.command, cwd=ROOT,
                                            stdout=self.log, stderr=subprocess.STDOUT)
        except BaseException:
            self.log.close()
            raise
        print(f"{self.case.label} Running {self.case.wave.name} "
              f"(attempt {len(self.attempts) + 1})", flush=True)

    def record_exit(self, returncode: int) -> dict:
        self.process.wait()
        self.log.close()
        self.attempts.append({"attempt": len(self.attempts) + 1, "return_code": returncode,
                              "return_code_hex": f"0x{returncode & 0xffffffff:08x}",
                              "elapsed_seconds": time.monotonic() - self.attempt_started})
        info = {**self.attempts[-1], "elapsed_seconds": time.monotonic() - self.started,
                "command": self.case.command, "attempts": list(self.attempts)}
        (self.case.directory / "process.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
        return info

    def stop(self) -> None:
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            self.process.wait()
        if self.log is not None:
            self.log.close()


def run_solvers(cases: list[PreparedCase], jobs: int,
                on_change: Callable[[PreparedCase, str, str], None],
                poll_interval: float = 0.2) -> dict[PreparedCase, dict]:
    """并发只发生在独立 exe 中；Python 不使用工作线程处理数组或结果。"""
    pending, active, finished = deque(cases), [], {}
    try:
        while pending or active:
            while pending and len(active) < jobs:
                task = SolverTask(pending.popleft())
                try:
                    task.start()
                except OSError as exc:
                    finished[task.case] = {"return_code": -1, "return_code_hex": "launch_failed",
                                           "elapsed_seconds": 0, "message": str(exc)}
                    on_change(task.case, "failed", str(exc))
                    continue
                active.append(task)
                on_change(task.case, "running", "")
            for task in list(active):
                code = task.process.poll()
                if code is None:
                    if time.monotonic() - task.heartbeat >= 30:
                        print(f"{task.case.label} {latest_recorded_time(task.case.directory)}; "
                              f"elapsed {time.monotonic() - task.started:.0f} s", flush=True)
                        task.heartbeat = time.monotonic()
                    continue
                info = task.record_exit(code)
                if code & 0xffffffff == NATIVE_ACCESS_VIOLATION and len(task.attempts) <= task.case.args.process_retries:
                    archive = archive_failed_attempt(task.case.directory)
                    print(f"{task.case.label} Native crash 0xc0000005; evidence: {archive}. "
                          "Restarting identical input from t=0.", flush=True)
                    on_change(task.case, "retrying", str(archive))
                    try:
                        task.start()
                    except OSError as exc:
                        info = {**info, "return_code": -1, "return_code_hex": "launch_failed", "message": str(exc)}
                    else:
                        continue
                active.remove(task)
                finished[task.case] = info
                on_change(task.case, "solved" if info["return_code"] == 0 else "failed",
                          info.get("message", "" if code == 0 else info["return_code_hex"]))
            if active:
                time.sleep(poll_interval)
    finally:
        for task in active:
            task.stop()
    return finished
