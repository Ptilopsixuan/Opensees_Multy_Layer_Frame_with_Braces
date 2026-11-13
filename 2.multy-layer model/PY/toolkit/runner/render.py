"""Render in a fresh serial Python process, keeping native graphics faults isolated."""
from __future__ import annotations

import argparse
import faulthandler
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback


def render_in_subprocess(plan, completed: dict, outcomes: list[dict]) -> list[str]:
    request = plan.output / "plot_request.json"
    response = plan.output / "plot_result.json"
    payload = {
        "output": str(plan.output), "story": plan.args.story, "braces": list(plan.args.braces),
        "build_only": plan.args.build_only,
        "groups": [{"output": str(group.output), "braces": list(group.braces),
                    "build_only": group.build_only, "story": group.story,
                    "x_axis": group.x_axis} for group in plan.groups],
        "waves": [str(wave) for wave in plan.waves],
        "completed": [[i, brace, wave, str(path)] for (i, brace, wave), path in completed.items()],
        "outcomes": outcomes,
    }
    request.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    response.unlink(missing_ok=True)
    environment = dict(os.environ, MPLBACKEND="Agg", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    command = [sys.executable, "-m", "toolkit.runner.render", str(request)]
    print("Rendering in a fresh Python process (Agg backend).", flush=True)
    with subprocess.Popen(command, cwd=Path(__file__).resolve().parents[2], env=environment,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace") as process:
        try:
            for line in process.stdout:
                print(line, end="", flush=True)
            code = process.wait()
        except BaseException:
            process.terminate()
            process.wait()
            raise
    errors = []
    if response.exists():
        errors = json.loads(response.read_text(encoding="utf-8"))["errors"]
    if code != 0 and not errors:
        errors.append(f"Plot process exited 0x{code & 0xffffffff:08x}; "
                      f"see {plan.output / 'plot_fault.log'}. Recover with --plots-only.")
    if code == 0 and not response.exists():
        errors.append("Plot process did not write plot_result.json")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    request = parser.parse_args().request
    payload = json.loads(request.read_text(encoding="utf-8"))
    output = Path(payload["output"])
    errors = []
    with (output / "plot_fault.log").open("a", encoding="utf-8") as fault:
        faulthandler.enable(file=fault, all_threads=True)
        try:
            # Initialize before loading histories, independent of the solver process.
            import matplotlib
            matplotlib.use("Agg", force=True)
            import matplotlib.pyplot  # noqa: F401

            from .config import RunPlan
            from .workflow import _plot_results

            groups = [argparse.Namespace(**{**group, "output": Path(group["output"])})
                      for group in payload["groups"]]
            args = argparse.Namespace(story=payload["story"], build_only=payload["build_only"],
                                      braces=payload["braces"])
            plan = RunPlan(args, groups, [Path(wave) for wave in payload["waves"]], output)
            completed = {(i, brace, wave): Path(path) for i, brace, wave, path in payload["completed"]}
            errors.extend(_plot_results(plan, completed))
            if not args.build_only:
                from .plotting import plot_stopped_hysteresis
                errors.extend(plot_stopped_hysteresis(payload["outcomes"], story=args.story,
                                                      x_axis=groups[0].x_axis))
                from toolkit.runner.report import write_report
                write_report(output, payload["outcomes"], story=args.story, make_plots=True)
        except Exception as exc:
            errors.append(f"Rendering: {exc}")
            traceback.print_exc()
        finally:
            faulthandler.disable()
    (output / "plot_result.json").write_text(json.dumps({"errors": errors}, indent=2), encoding="utf-8")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
