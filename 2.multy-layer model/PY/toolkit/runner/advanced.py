"""专项入口：建模检查、原倍率计算、已有结果补图及旧格式报告。"""
from __future__ import annotations

from pathlib import Path
import sys
import traceback

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from toolkit import configure_console
from toolkit.runner.case import (can_reuse, finish_case, make_case, save_case_metadata,
                                 validate_plot_source, write_case_inputs)
from toolkit.runner.config import ROOT, RunDefaults, RunPlan, parse_arguments
from toolkit.runner.report import render_in_subprocess, write_report
from toolkit.runner.solver import run_solvers
from toolkit.runner.state import RunState, run_logging

DEFAULTS = RunDefaults(
    braces=("brb", "csc", "tsc", "lpsc", "bflp"),
    waves=(ROOT / "waves" / "RSN1118_KOBE_TDO000.AT2",),
    pga_gal=(110.0, 300.0, 510.0),  # 地震动强度，单位 gal
    jobs=3,                       # 同时运行的 OpenSees 进程数
    process_retries=2,            # exe 访问冲突后，最多从零重试两次
    resume=True,                  # 输入一致且完整的结果直接复用；False 全部重算
    story=1,                      # 对比与兼容图片的关注层；逐层滞回图默认绘制所有楼层
)


def _prepare_cases(plan: RunPlan, state: RunState) -> tuple[list, dict]:
    pending, completed = [], {}
    for i, group in enumerate(plan.groups):
        for brace in plan.args.braces:
            for wave in plan.waves:
                directory = group.output.resolve() / brace / wave.stem
                try:
                    case = make_case(group, brace, wave)
                    if plan.args.plots_only:
                        validate_plot_source(case)
                        from toolkit.results import summarize
                        summarize(directory)
                        completed[i, brace, wave.stem] = directory
                        state.update(case, "completed", reused=True)
                        print(f"{case.label} Plotting saved result: {directory}", flush=True)
                    elif plan.args.resume and can_reuse(case):
                        if not group.build_only:
                            from toolkit.results import summarize
                            summarize(directory)
                        completed[i, brace, wave.stem] = directory
                        state.update(case, "built" if group.build_only else "completed", reused=True)
                        print(f"{case.label} Reused verified completed result: {directory}", flush=True)
                    else:
                        write_case_inputs(case)
                        pending.append(case)
                except Exception as exc:
                    state.rows[str(directory)].update(status="failed", message=str(exc))
                    state.save()
                    print(f"FAILED preparing {brace} / {wave.stem}: {exc}", file=sys.stderr, flush=True)
    return pending, completed


def _finish_cases(plan: RunPlan, state: RunState, process_results: dict, completed: dict) -> None:
    for case, info in process_results.items():
        try:
            path = finish_case(case, info)
            group_index = next(i for i, group in enumerate(plan.groups) if group is case.args)
            completed[group_index, case.brace, case.wave.stem] = path
            state.update(case, "built" if case.args.build_only else "completed")
        except Exception as exc:
            state.update(case, "failed", str(exc))
            print(f"FAILED {case.label}: {exc}", file=sys.stderr, flush=True)
        print(f"Progress: {len(completed)}/{len(state.rows)} successful", flush=True)


def main(argv=None) -> int:
    configure_console()
    plan = parse_arguments(DEFAULTS, argv)
    with run_logging(plan.output):
        state = RunState(plan)
        try:
            print(f"Run plan: {len(state.rows)} cases; jobs={plan.args.jobs}; resume={plan.args.resume}", flush=True)
            print(f"Results: {plan.output}", flush=True)
            print("Python prepares inputs and postprocesses serially; only OpenSees processes run concurrently.", flush=True)
            pending, completed = _prepare_cases(plan, state)
            print(f"Reused: {len(completed)}; to calculate: {len(pending)}", flush=True)

            def on_solver_change(case, status, message):
                if status == "solved":
                    save_case_metadata(case)
                state.update(case, status, message)

            if not plan.args.plots_only:
                state.set_phase("solving")
                results = run_solvers(pending, plan.args.jobs, on_solver_change)
                state.set_phase("postprocessing")
                _finish_cases(plan, state, results, completed)
            errors = []
            if not plan.args.build_only:
                state.set_phase("reporting")
                try:
                    # Save the numeric report before importing graphics in a child.
                    write_report(plan.output, state.outcomes, story=plan.args.story, make_plots=False)
                except Exception as exc:
                    errors.append(f"Report: {exc}")
                    traceback.print_exc()
            if not plan.args.no_plots and completed:
                state.set_phase("plotting")
                errors.extend(render_in_subprocess(plan, completed, state.outcomes))
            failures = [row for row in state.outcomes if row["status"] == "failed"]
            if failures or errors:
                message = f"{len(failures)} case(s) failed; {len(errors)} plotting/report error(s). " + "; ".join(errors)
                state.set_phase("failed", message)
                print(f"Inspect {plan.output / 'run.log'} and run_status.csv.", file=sys.stderr, flush=True)
                return 1
            state.set_phase("completed")
            print(f"COMPLETE: {len(completed)}/{len(state.rows)} cases; results: {plan.output}", flush=True)
            return 0
        except KeyboardInterrupt:
            for row in state.outcomes:
                if row["status"] in {"queued", "running", "retrying"}:
                    row.update(status="interrupted", message="Interrupted by user")
            state.set_phase("interrupted", "Interrupted by user; rerun to reuse matching completed cases")
            return 130
        except Exception as exc:
            traceback.print_exc()
            state.set_phase("failed", str(exc))
            return 1


if __name__ == '__main__':
    raise SystemExit(main())
