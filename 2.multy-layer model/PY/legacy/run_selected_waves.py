"""Run the selected seven records at each of three levels (105 cases)."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
ROOT = Path(__file__).resolve().parents[3]
MODEL_DIR = Path(__file__).resolve().parents[2]


def save_progress(output, levels, expected, phase, codes):
    rows = []
    for level in levels:
        name = f"{level['pga_gal']:g}gal"
        status = output / name / "run_status.csv"
        if status.exists():
            with status.open(encoding="utf-8-sig", newline="") as stream:
                level_rows = list(csv.DictReader(stream))
            for row in level_rows:
                row["target_pga_gal"] = float(row["target_pga_gal"])
                row["reused"] = row["reused"].lower() == "true"
            rows.extend(level_rows)
    counts = Counter(row["status"] for row in rows)
    snapshot = {"phase": phase, "updated_at": datetime.now().astimezone().isoformat(),
                "total": expected, "status_counts": dict(counts), "level_exit_codes": codes}
    (output / "batch_state.json").write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    if rows:
        with (output / "run_status.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    return rows, counts


def write_suite_summary(output, make_plots=True):
    """Average the seven individual peak responses, preserving story profiles."""
    with (output / "peak_response_summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        cases = list(csv.DictReader(stream))
    manifest = json.loads((output / "selected_suite.json").read_text(encoding="utf-8"))
    grouped = {(float(level["pga_gal"]), brace): []
               for level in manifest["levels"] for brace in manifest["braces"]}
    for case in cases:
        grouped.setdefault((round(float(case["pga_gal"]), 6), case["brace"]), []).append(case)
    summary, profiles = [], []
    for (pga, brace), group in sorted(grouped.items()):
        by_story = {}
        for case in group:
            directory = Path(case["source_directory"])
            with (directory / "drift_summary.csv").open(encoding="utf-8-sig", newline="") as stream:
                for row in csv.DictReader(stream):
                    by_story.setdefault(int(row["story"]), []).append(row)
        story_rows = []
        for story, values in sorted(by_story.items()):
            row = {"pga_gal": pga, "brace": brace, "story": story, "record_count": len(values),
                   "complete_seven_record_group": len(values) == 7,
                   "mean_peak_drift_percent": 100 * sum(float(x["max_abs_drift"]) for x in values) / len(values) if len(values) == 7 else None,
                   "max_peak_drift_percent": 100 * max(float(x["max_abs_drift"]) for x in values),
                   "mean_residual_drift_percent": 100 * sum(float(x["residual_drift"]) for x in values) / len(values) if len(values) == 7 else None}
            profiles.append(row)
            story_rows.append(row)
        worst = max(story_rows, key=lambda row: row["mean_peak_drift_percent"]) if len(group) == 7 else None
        summary.append({"pga_gal": pga, "brace": brace, "record_count": len(group),
                        "complete_seven_record_group": len(group) == 7,
                        "peak_of_mean_story_profile_percent": worst["mean_peak_drift_percent"] if worst else None,
                        "critical_story_of_mean_profile": worst["story"] if worst else None,
                        "largest_completed_peak_drift_percent": max((float(x["peak_story_drift_percent"]) for x in group), default=None),
                        "mean_peak_roof_displacement_mm": sum(float(x["peak_roof_displacement_mm"]) for x in group) / len(group) if len(group) == 7 else None,
                        "completed_material_warning_count": sum(int(x["material_warning_count"]) for x in group)})
    for name, rows in (("seven_wave_summary.csv", summary), ("seven_wave_story_profiles.csv", profiles)):
        if rows:
            with (output / name).open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
    print(f"Saved seven-record summaries: {len(summary)} brace/level groups", flush=True)
    with (output / "run_status.csv").open(encoding="utf-8-sig", newline="") as stream:
        outcomes = list(csv.DictReader(stream))
    failed = []
    from results import drift_history
    for case in outcomes:
        if case["status"] != "failed":
            continue
        directory = Path(case["case_directory"])
        with (directory / "status.csv").open(encoding="utf-8-sig", newline="") as stream:
            status = {row["key"]: row["value"] for row in csv.DictReader(stream)}
        message = status.get("message", case["message"])
        row = {"pga_gal": case["target_pga_gal"], "brace": case["brace"], "wave": case["wave"],
               "reason": message, "response_end_s": None, "peak_drift_before_stop_percent": None,
               "minimum_accepted_dt_s": status.get("adaptive_min_dt_s", ""),
               "last_attempted_dt_s": "",
               "material_warning_count": status.get("adaptive_material_warning_count", ""),
               "case_directory": str(directory)}
        events = directory / "adaptive_steps.csv"
        if events.exists():
            with events.open(encoding="utf-8", newline="") as stream:
                last_event = next(reversed(list(csv.DictReader(stream))), None)
            if last_event:
                row["last_attempted_dt_s"] = last_event["attempted_dt_s"]
        try:
            times, drift, _ = drift_history(directory)
            row.update(response_end_s=float(times[-1]), peak_drift_before_stop_percent=float(abs(drift).max()) * 100)
        except (OSError, ValueError):
            pass
        failed.append(row)
    fields = ("pga_gal", "brace", "wave", "reason", "response_end_s", "peak_drift_before_stop_percent",
              "minimum_accepted_dt_s", "last_attempted_dt_s",
              "material_warning_count", "case_directory")
    with (output / "failed_cases.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(failed)
    lines = ["# 三水准、五类支撑、七条波分析", "",
             f"计划105个时程工况；完整完成{len(cases)}个，提前停止{len(failed)}个。", "",
             "每个水准使用5条天然波和2条对应水准人工波。PGA为110、300、510 gal，"
             "基础分析步长0.002 s，完整地震记录后追加30 s自由振动。模型参数未修改。", "",
             "仅在七条均完整完成时计算七条平均。下表先逐层平均七条记录的最大位移角，再取各层中的最大值。", "",
             "| PGA (gal) | 支撑 | 完整条数 | 七条平均层间位移角最大值 (%) | 所在层 |",
             "| ---: | --- | ---: | ---: | ---: |"]
    for row in summary:
        value = row["peak_of_mean_story_profile_percent"]
        mean = f"{value:.4f}" if value is not None else "未计算"
        story = row["critical_story_of_mean_profile"] or "—"
        lines.append(f"| {row['pga_gal']:g} | {row['brace'].upper()} | {row['record_count']}/7 | {mean} | {story} |")
    lines += ["", "[105工况状态](run_status.csv) · [完整工况数值](peak_response_summary.csv) · "
              "[七条平均汇总](seven_wave_summary.csv) · [逐层平均](seven_wave_story_profiles.csv) · "
              "[提前停止原因](failed_cases.csv)", ""]
    for row in failed:
        relative = Path(row["case_directory"]).relative_to(output).as_posix()
        lines.append(f"- {float(row['pga_gal']):g} gal / {row['brace'].upper()} / {row['wave']}："
                     f"{row['reason']}。[日志]({relative}/opensees.log)")
    lines += ["", "提前停止结果不计算残余位移角，也不纳入七条平均。10%位移角是现有程序的停止阈值，"
              "触发该阈值不单独证明真实结构倒塌；应结合模型和数值响应检查。"
              "本批计算为当前结构模型的时程分析，不替代弹性基底剪力65%/80%的选波复核。", "",
              "各工况源文件快照、实际PGA、周期、自适应事件和材料警告均保存在各自目录。"
              "材料警告及步长敏感性仍需结合具体工况评估。", ""]
    if make_plots and profiles:
        import matplotlib.pyplot as plt
        from ploter.plot_results_comparison import COLORS
        fig, axes = plt.subplots(2, 3, figsize=(16, 10), sharey=True, constrained_layout=True)
        for column, level in enumerate(manifest["levels"]):
            pga = float(level["pga_gal"])
            incomplete = []
            for brace in manifest["braces"]:
                selected = [row for row in profiles if row["pga_gal"] == pga and row["brace"] == brace]
                if len(grouped[pga, brace]) != 7:
                    incomplete.append(f"{brace.upper()}: {len(grouped[pga, brace])}/7 complete")
                    continue
                for index, key in enumerate(("mean_peak_drift_percent", "mean_residual_drift_percent")):
                    axes[index, column].plot([r[key] for r in selected], [r["story"] for r in selected],
                                             "o-", color=COLORS[brace], label=brace.upper(), markersize=4)
            for index, label in enumerate(("Mean peak interstory drift (%)", "Mean residual interstory drift (%)")):
                ax = axes[index, column]
                ax.set(title=f"{pga:g} gal", xlabel=label, xlim=(0, None), yticks=range(1, 10))
                ax.grid(alpha=0.25)
                handles, labels = ax.get_legend_handles_labels()
                if handles:
                    ax.legend(fontsize=9)
                if incomplete:
                    omitted = [brace.upper() for brace in manifest["braces"] if len(grouped[pga, brace]) != 7]
                    note = ("No complete seven-record groups" if not handles else "Excluded: " + ", ".join(omitted))
                    ax.set_title(f"{pga:g} gal\n{note}", fontsize=10)
            axes[0, 0].set_ylabel("Story")
            axes[1, 0].set_ylabel("Story")
        fig.suptitle("Mean of seven record-wise peak responses | 3% damping", fontsize=14)
        fig.savefig(output / "seven_wave_profiles.png", dpi=180)
        fig.savefig(output / "seven_wave_profiles.svg")
        plt.close(fig)
        fig, axes = plt.subplots(1, 3, figsize=(15, 5), sharey=True, constrained_layout=True)
        categories = ("Completed", "Drift limit", "Non-convergence", "Other failure")
        colors = ("#47865f", "#d8a449", "#bb5555", "#777777")
        for ax, level in zip(axes, manifest["levels"]):
            pga = float(level["pga_gal"])
            counts = []
            for brace in manifest["braces"]:
                stopped = [row for row in failed if float(row["pga_gal"]) == pga and row["brace"] == brace]
                drift_stop = sum("Drift limit exceeded" in row["reason"] for row in stopped)
                convergence_stop = sum("Transient analysis failed" in row["reason"] for row in stopped)
                counts.append((len(grouped[pga, brace]), drift_stop, convergence_stop,
                               len(stopped) - drift_stop - convergence_stop))
            bottom = [0] * len(counts)
            for index, (label, color) in enumerate(zip(categories, colors)):
                values = [row[index] for row in counts]
                ax.bar(range(len(counts)), values, bottom=bottom, color=color, label=label)
                bottom = [a + b for a, b in zip(bottom, values)]
            for index, row in enumerate(counts):
                ax.text(index, 7.15, f"{row[0]}/7", ha="center", fontsize=10)
            ax.set(title=f"{pga:g} gal", xticks=range(len(counts)),
                   xticklabels=[brace.upper() for brace in manifest["braces"]], ylim=(0, 7.7), yticks=range(8))
            ax.grid(axis="y", alpha=0.2)
        axes[0].set_ylabel("Number of records")
        handles, labels = axes[0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="outside lower center", ncols=4, frameon=False)
        fig.suptitle("105-case outcomes | Labels show complete records out of seven", fontsize=14)
        fig.savefig(output / "run_completion.png", dpi=180)
        fig.savefig(output / "run_completion.svg")
        plt.close(fig)
        lines += ["![105工况完成状态](run_completion.png)", "",
                  "![七条波逐层平均响应](seven_wave_profiles.png)", ""]
    (output / "七条波分析汇总.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs-per-level", type=int, default=3)
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()
    if args.jobs_per_level < 1:
        parser.error("--jobs-per-level must be positive")
    manifest_path = ROOT / "waves" / "selected_suite.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    levels = manifest["levels"]
    total = sum(len(level["waves"]) for level in levels) * len(manifest["braces"])
    if total != 105 or len(levels) != 3 or any(len(x["waves"]) != 7 for x in levels):
        raise ValueError("Expected exactly three seven-wave levels and five brace types")
    for relative, digest in manifest["sha256"].items():
        if hashlib.sha256((manifest_path.parent / relative).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Selected motion changed: {relative}")

    output = MODEL_DIR / "output" / "selected_7wave_105"
    output.mkdir(parents=True, exist_ok=True)
    (output / "selected_suite.json").write_bytes(manifest_path.read_bytes())
    env = dict(os.environ, PYTHONIOENCODING="utf-8", MPLBACKEND="Agg",
               OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    commands = []
    from run import DEFAULTS
    from runner.config import parse_arguments
    for level in levels:
        name = f"{level['pga_gal']:g}gal"
        argv = ["--gal", str(level["pga_gal"]), "--braces", *manifest["braces"],
                "--waves", *(str(manifest_path.parent / wave) for wave in level["waves"]),
                "--analysis-dt", str(manifest["analysis_dt_s"]),
                "--free-time", str(manifest["free_time_s"]),
                "--jobs", str(args.jobs_per_level), "--output", str(output / name)]
        if args.no_plots:
            argv.append("--no-plots")
        plan = parse_arguments(DEFAULTS, argv)
        assert len(plan.waves) * len(plan.args.braces) == 35
        commands.append((name, [sys.executable, "-u", str(MODEL_DIR / "PY/run.py"), *argv]))
    (output / "batch_commands.json").write_text(json.dumps(commands, indent=2), encoding="utf-8")
    print(f"Starting {total} cases; {len(levels) * args.jobs_per_level} solver slots; {output}", flush=True)
    active, codes = {}, {}
    try:
        for name, command in commands:
            directory = output / name
            directory.mkdir(exist_ok=True)
            log = (directory / "console.log").open("w", encoding="utf-8")
            process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=log,
                                       stderr=subprocess.STDOUT,
                                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            active[name] = (process, log)
        heartbeat = 0.0
        while active:
            for name, (process, log) in list(active.items()):
                if process.poll() is not None:
                    codes[name] = process.wait()
                    log.close()
                    del active[name]
                    print(f"{name}: workflow exit {codes[name]}", flush=True)
            rows, counts = save_progress(output, levels, total, "running", codes)
            if time.monotonic() - heartbeat >= 30:
                print(f"Progress ({len(rows)}/{total} cases registered): {dict(counts)}", flush=True)
                heartbeat = time.monotonic()
            if active:
                time.sleep(5)
    except BaseException:
        for process, log in active.values():
            if process.poll() is None:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                else:
                    process.terminate()
                process.wait()
            log.close()
        save_progress(output, levels, total, "interrupted", codes)
        raise
    rows, counts = save_progress(output, levels, total, "reporting", codes)
    from run_report import write_report
    write_report(output, rows, make_plots=not args.no_plots)
    write_suite_summary(output, make_plots=not args.no_plots)
    complete = len(rows) == total and counts.get("completed", 0) == total and all(code == 0 for code in codes.values())
    save_progress(output, levels, total, "completed" if complete else "failed", codes)
    print(f"{'COMPLETE' if complete else 'INCOMPLETE'}: {counts.get('completed', 0)}/{total} cases", flush=True)
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
