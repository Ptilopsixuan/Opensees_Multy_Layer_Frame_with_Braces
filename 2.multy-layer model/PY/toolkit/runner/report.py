"""专项流程的数值报告、响应绘图及独立绘图进程。"""
from __future__ import annotations

import argparse
import csv
import faulthandler
import json
from pathlib import Path
import traceback

import numpy as np

from .case import read_status
from .config import RunPlan
from .solver import run_renderer
from toolkit.ploter.plot_results_comparison import COLORS, comparison_condition, load_case

SUMMARY_FIELDS = (
    "pga_gal", "brace", "wave", "reached_time_s", "peak_story_drift_percent", "peak_story",
    "max_residual_story_drift_percent", "peak_roof_displacement_mm", "gravity_period_1_s",
    "base_dt_s", "minimum_dt_s", "failed_solver_attempts", "material_warning_count",
    "native_crash_restarts", "bflp_formulation", "bflp_penalty_factor",
    "bflp_regularization_factor", "source_directory",
)


def write_report(output: Path, outcomes: list[dict], story: int = 1, make_plots: bool = True) -> None:
    rows, profiles, manifests = [], {}, []
    for outcome in outcomes:
        if outcome["status"] != "completed":
            continue
        path = Path(outcome["case_directory"])
        case = load_case(path, outcome["brace"], story)
        with (path / "status.csv").open(encoding="utf-8", newline="") as stream:
            status = {row["key"]: row["value"] for row in csv.DictReader(stream)}
        inputs = json.loads((path / "input.json").read_text(encoding="utf-8"))
        if np.any(np.diff(case.time) <= 0):
            raise ValueError(f"{path}: response time must increase strictly")
        drift = np.max(np.abs(case.drift), axis=0) * 100
        residual = np.abs(case.residual) * 100
        process = json.loads((path / "process.json").read_text(encoding="utf-8"))
        native_crashes = sum(attempt["return_code"] & 0xffffffff == 0xC0000005
                             for attempt in process.get("attempts", [process]))
        row = {
            "pga_gal": inputs["pga_gal"], "brace": case.brace, "wave": outcome["wave"],
            "reached_time_s": float(status["reached_time_s"]),
            "peak_story_drift_percent": float(drift.max()), "peak_story": int(drift.argmax()+1),
            "max_residual_story_drift_percent": float(residual.max()),
            "peak_roof_displacement_mm": float(np.abs(case.roof).max()),
            "gravity_period_1_s": case.gravity_periods[1],
            "base_dt_s": float(status["analysis_dt_s"]),
            "minimum_dt_s": float(status["adaptive_min_dt_s"]),
            "failed_solver_attempts": int(status["adaptive_failed_attempts"]),
            "material_warning_count": int(status["adaptive_material_warning_count"]),
            "native_crash_restarts": native_crashes,
            "bflp_formulation": status.get("bflp_formulation", ""),
            "bflp_penalty_factor": status.get("bflp_penalty_factor", ""),
            "bflp_regularization_factor": status.get("bflp_regularization_factor", ""),
            "source_directory": str(path),
        }
        rows.append(row)
        profiles.setdefault(outcome["wave"], {}).setdefault(outcome["target_pga_gal"], {})[case.brace] = (
            drift, residual, case.heights)
        manifests.append({"path": str(path), "brace": case.brace,
                          "comparison_condition": comparison_condition(case),
                          "installation_stage": status["brace_installation_stage"]})
    with (output / "peak_response_summary.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=SUMMARY_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    (output / "run_manifest.json").write_text(json.dumps(
        {"cases": outcomes, "completed_source_conditions": manifests}, indent=2), encoding="utf-8")
    bflp = next((row for row in rows if row["brace"] == "bflp"), None)
    note = (f"BFLP: {bflp['bflp_formulation']}, penalty = {bflp['bflp_penalty_factor']}, "
            f"regularization = {bflp['bflp_regularization_factor']}" if bflp else "")
    if make_plots and profiles:
        plot_overviews(output, profiles, note)
    lines = ["# 本次五类支撑运行结果", "",
             f"完成 {len(rows)}/{len(outcomes)} 个算例。只统计本次成功且完整的时程。", "",
             "PGA 单位 gal；位移角单位 %；屋顶位移单位 mm。", "",
             "| PGA | 地震动 | 支撑 | 最大层间位移角 | 所在层 | 最大残余位移角 | 屋顶位移峰值 | 材料警告数 |",
             "| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for row in rows:
        lines.append(f"| {row['pga_gal']:g} | {row['wave']} | {row['brace'].upper()} | "
                     f"{row['peak_story_drift_percent']:.4f} | {row['peak_story']} | "
                     f"{row['max_residual_story_drift_percent']:.4f} | "
                     f"{row['peak_roof_displacement_mm']:.3f} | {row['material_warning_count']} |")
    lines += ["", "[完整数值汇总](peak_response_summary.csv) · [完成状态](run_status.csv) · "
              "[工况清单](run_manifest.json)", "",
              f"每档包含最大层间位移角、残余层间位移角、屋顶位移时程、第 {story} 层支撑合成水平滞回对比，以及各算例所有楼层的支撑滞回单图和总览图。", ""]
    directories = sorted({(Path(row['source_directory']).parents[1], row['wave']) for row in rows})
    for directory, wave in directories:
        if not make_plots:
            continue
        relative = directory.relative_to(output).as_posix()
        prefix = (relative + "/" if relative != "." else "") + (wave + "_" if len(profiles) > 1 else "")
        if not (output / f"{prefix}max_drift_comparison.png").is_file():
            continue
        lines.append(f"- {directory.name} / {wave}：[最大位移角]({prefix}max_drift_comparison.png) · "
                     f"[残余位移角]({prefix}residual_drift_comparison.png) · "
                     f"[屋顶位移]({prefix}roof_displacement_comparison.png) · "
                     f"[第 {story} 层滞回]({prefix}brace_hysteresis_comparison.png)")
    if make_plots:
        lines += ["", "## 各算例全部楼层支撑滞回", "",
                  "总览图按楼层排列；逐层单图保存在各算例的 `hysteresis/` 目录。", "",
                  "| PGA (gal) | 地震动 | 支撑 | 各层轴力滞回 | 双撑合成水平响应 |", "| ---: | --- | --- | --- | --- |"]
        for row in rows:
            path = Path(row["source_directory"])
            relative = path.relative_to(output).as_posix()
            if not (path / "brace_hysteresis_all_stories.png").is_file():
                continue
            combined = (f"[各层合成总览]({relative}/bflp_combined_hysteresis_all_stories.png)"
                        if (path / "bflp_combined_hysteresis_all_stories.png").is_file() else "—")
            lines.append(f"| {row['pga_gal']:g} | {row['wave']} | {row['brace'].upper()} | "
                         f"[各层轴力总览]({relative}/brace_hysteresis_all_stories.png) · "
                         f"[逐层单图]({relative}/hysteresis/) | {combined} |")
        stopped = [item for item in outcomes if item["status"] == "failed"]
        if stopped:
            lines += ["", "## 提前停止工况的支撑滞回", "",
                      "仅绘制停止前已记录的响应，图中标注 INCOMPLETE；不作为完整时程，不参与七条平均或残余位移角统计。", "",
                      "| PGA (gal) | 地震动 | 支撑 | 停止原因 | 各层轴力滞回 | 双撑合成水平响应 |",
                      "| ---: | --- | --- | --- | --- | --- |"]
            for item in stopped:
                path = Path(item["case_directory"])
                relative = path.relative_to(output).as_posix()
                axial = (f"[停止前总览]({relative}/brace_hysteresis_all_stories.png) · "
                         f"[逐层单图]({relative}/hysteresis/)"
                         if (path / "brace_hysteresis_all_stories.png").is_file() else "无可用曲线")
                combined = (f"[停止前合成总览]({relative}/bflp_combined_hysteresis_all_stories.png)"
                            if (path / "bflp_combined_hysteresis_all_stories.png").is_file() else "—")
                reason = item["message"].replace("|", "\\|").replace("\n", " ")
                lines.append(f"| {item['target_pga_gal']:g} | {item['wave']} | {item['brace'].upper()} | "
                             f"{reason} | {axial} | {combined} |")
    if len(profiles) == 1 and make_plots:
        lines += ["", "![各强度最大层间位移角](max_drift_all_levels.png)", "",
                  "![各强度残余层间位移角](residual_drift_all_levels.png)"]
    if bflp:
        stage = next(item['installation_stage'] for item in manifests if item['brace'] == 'bflp')
        lines += ["", f"BFLP 材料装配为 {bflp['bflp_formulation']}，"
                  f"penaltyFactor={bflp['bflp_penalty_factor']}，"
                  f"regularizationFactor={bflp['bflp_regularization_factor']}，"
                  f"安装阶段为 {stage}；具体输入见各算例快照。"]
    for row in rows:
        if row["native_crash_restarts"]:
            lines += ["", f"{row['pga_gal']:g} gal {row['brace'].upper()}："
                      f"发生 {row['native_crash_restarts']} 次原生访问冲突后，以相同输入重新计算完成；"
                      "失败证据保留在该算例的 failed_attempt_XX 目录。"]
    lines += ["",
              "材料警告数保留在上表；完成全局迭代不能代替材料内部响应校核。"
              "残余位移角为整个自由振动段带符号最大值与最小值的平均，再取绝对值。", ""]
    for outcome in outcomes:
        if outcome["status"] == "failed":
            lines.append(f"失败：{outcome['brace']} / {outcome['wave']} / "
                         f"{outcome['target_pga_gal']} gal：{outcome['message']}")
    (output / "README.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Saved report: {output / 'README.md'}", flush=True)


def plot_overviews(output: Path, profiles: dict, note: str = "") -> None:
    import matplotlib.pyplot as plt

    for wave, levels in profiles.items():
        prefix = f"{wave}_" if len(profiles) > 1 else ""
        for residual in (False, True):
            fig, axes = plt.subplots(1, len(levels), figsize=(5*len(levels), 6.2),
                                     sharey=True, constrained_layout=True, squeeze=False)
            for ax, (level, braces) in zip(axes[0], levels.items()):
                for brace, (peak, remaining, heights) in braces.items():
                    values = remaining if residual else peak
                    ax.plot(values, np.arange(1, len(heights)+1), "o-", color=COLORS[brace],
                            label=brace.upper(), linewidth=1.3, markersize=4)
                title = f"{level:g} gal" if level is not None else "Scaled record"
                ax.set(title=title, xlabel=("Residual interstory drift (%)" if residual
                                           else "Peak interstory drift (%)"),
                       xlim=(0, None), yticks=np.arange(1, len(heights)+1))
                ax.grid(alpha=0.25)
            axes[0, 0].set_ylabel("Story")
            axes[0, 0].legend(fontsize=9)
            fig.suptitle(f"{wave} | {note}" if note else wave, fontsize=11)
            filename = "residual_drift_all_levels.png" if residual else "max_drift_all_levels.png"
            fig.savefig(output / (prefix+filename), dpi=180)
            plt.close(fig)


def plot_case_results(args: argparse.Namespace, case_dir: Path) -> None:
    from toolkit.ploter.responses import plot_case_responses
    from toolkit.ploter.plot_brace_hysteresis import plot_brace_hysteresis
    plot_case_responses(case_dir)
    plot_brace_hysteresis(case_dir, x_axis=args.x_axis, reference_story=args.story)


def plot_stopped_hysteresis(outcomes: list[dict], story: int = 1,
                            x_axis: str = "story_drift") -> list[str]:
    """Keep stopped histories visible, without treating them as complete analyses."""
    from toolkit.ploter.plot_brace_hysteresis import plot_brace_hysteresis

    errors = []
    required = ("status.csv", "floor_disp.out", "floors.csv", "brace_info.csv",
                "numbering.csv", "brace_force.out", "brace_deformation.out")
    for outcome in outcomes:
        if outcome["status"] != "failed":
            continue
        directory = Path(outcome["case_directory"])
        if not all((directory / name).is_file() for name in required):
            continue
        if read_status(directory).get("status") != "failed":
            continue
        try:
            print(f"Plotting stopped response (INCOMPLETE): {directory}", flush=True)
            plot_brace_hysteresis(directory, x_axis=x_axis, reference_story=story)
        except (OSError, ValueError) as exc:
            errors.append(f"Stopped hysteresis {directory}: {exc}")
    return errors


def plot_run_results(args: argparse.Namespace, waves: list[Path], cases: dict) -> None:
    """Plot only this invocation's successful cases after the analyses finish."""
    from toolkit.ploter.plot_frame_geometry import plot_case_geometry

    output = args.output.resolve()
    if not args.build_only:
        from toolkit.ploter.plot_results_comparison import load_case, plot_comparison
        from toolkit.ploter.wave_time_history import plot_wave_time_history

        motion_rows = []
        for wave in waves:
            braces = [brace for brace in args.braces if (brace, wave.stem) in cases]
            selected = [cases[brace, wave.stem] for brace in braces]
            if not selected:
                continue
            if len(selected) > 1:
                loaded = [load_case(path, brace, args.story) for brace, path in zip(braces, selected)]
                prefix = wave.stem + "_" if len(waves) > 1 else ""
                plot_comparison(loaded, output, args.story, prefix)
                print(f"Saved response comparisons: {wave.stem}", flush=True)
            # Plot the exact saved acceleration used in the analyses, including
            # truncation and amplitude scaling, with the model's actual g.
            inputs = json.loads((selected[0] / "input.json").read_text(encoding="utf-8"))
            status = read_status(selected[0])
            motion = plot_wave_time_history(selected[0] / "accel_g.txt", output,
                                            gravity=float(status["gravity_acceleration_mm_s2"]),
                                            wave_dt=inputs["wave_dt_s"], scale=inputs["scale"],
                                            wave_name=wave.stem)
            motion_rows.append(motion)
            print(f"Saved: {motion['image']}", flush=True)
        with (output / "wave_summary.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(motion_rows[0]))
            writer.writeheader()
            writer.writerows(motion_rows)

    # Both diagrams use this completed run's geometry and constraints.
    single = next((brace for brace in args.braces if brace != "bflp"), None)
    representatives = ([single] if single else []) + (["bflp"] if "bflp" in args.braces else [])
    for brace in representatives:
        case_dir = next((cases[brace, wave.stem] for wave in waves if (brace, wave.stem) in cases), None)
        if case_dir is None:
            continue
        for path in plot_case_geometry(case_dir, brace, output):
            print(f"Saved: {path}", flush=True)


def _plot_results(plan: RunPlan, completed: dict) -> list[str]:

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
    print("Rendering in a fresh Python process (Agg backend).", flush=True)
    code = run_renderer('toolkit.runner.report', request)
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


            groups = [argparse.Namespace(**{**group, "output": Path(group["output"])})
                      for group in payload["groups"]]
            args = argparse.Namespace(story=payload["story"], build_only=payload["build_only"],
                                      braces=payload["braces"])
            plan = RunPlan(args, groups, [Path(wave) for wave in payload["waves"]], output)
            completed = {(i, brace, wave): Path(path) for i, brace, wave, path in payload["completed"]}
            errors.extend(_plot_results(plan, completed))
            if not args.build_only:
                errors.extend(plot_stopped_hysteresis(payload["outcomes"], story=args.story,
                                                      x_axis=groups[0].x_axis))
                write_report(output, payload["outcomes"], story=args.story, make_plots=True)
        except Exception as exc:
            errors.append(f"Rendering: {exc}")
            traceback.print_exc()
        finally:
            faulthandler.disable()
    (output / "plot_result.json").write_text(json.dumps({"errors": errors}, indent=2), encoding="utf-8")
    return int(bool(errors))


if __name__ == '__main__':
    from toolkit import configure_console
    configure_console()
    raise SystemExit(main())
