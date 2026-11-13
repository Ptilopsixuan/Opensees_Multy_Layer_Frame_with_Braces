"""依次组织输入准备、并发求解、串行后处理、绘图和报告。"""
from __future__ import annotations

import sys
import traceback

from .case import (can_reuse, finish_case, make_case, save_case_metadata,
                   validate_plot_source, write_case_inputs)
from .config import RunPlan
from .render import render_in_subprocess
from .solver import run_solvers
from .state import RunState, run_logging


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
    pending.sort(key=lambda case: case.brace != "bflp")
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


def _plot_results(plan: RunPlan, completed: dict) -> list[str]:
    from .plotting import plot_case_results, plot_run_results

    errors = []
    for i, group in enumerate(plan.groups):
        cases = {(brace, wave.stem): completed[i, brace, wave.stem]
                 for brace in plan.args.braces for wave in plan.waves if (i, brace, wave.stem) in completed}
        if not cases:
            continue
        if not group.build_only:
            for path in cases.values():
                try:
                    print(f"Plotting case: {path}", flush=True)
                    plot_case_results(group, path)
                except Exception as exc:
                    errors.append(f"{path}: {exc}")
                    traceback.print_exc()
        try:
            print(f"Plotting comparisons and frame diagrams: {group.output}", flush=True)
            plot_run_results(group, plan.waves, cases)
        except Exception as exc:
            errors.append(f"{group.output}: {exc}")
            traceback.print_exc()
    return errors


def _execute(plan: RunPlan, state: RunState) -> int:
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
            from toolkit.runner.report import write_report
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


def execute(plan: RunPlan) -> int:
    with run_logging(plan.output):
        state = RunState(plan)
        try:
            return _execute(plan, state)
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
