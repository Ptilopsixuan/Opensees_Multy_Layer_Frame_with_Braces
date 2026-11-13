"""Build a response summary and an index for this invocation's completed cases."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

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
