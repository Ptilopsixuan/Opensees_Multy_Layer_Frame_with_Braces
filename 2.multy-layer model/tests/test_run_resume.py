"""Verify reusable results, input changes and report recovery after plotting errors."""
import contextlib
import csv
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

MODEL_DIR = Path(__file__).resolve().parents[1]
ROOT = MODEL_DIR.parent
PY_DIR = MODEL_DIR / "PY"
sys.path.insert(0, str(PY_DIR))

from runner.config import RunDefaults, parse_arguments
from runner.workflow import execute


@unittest.skipUnless((ROOT / "OpenSeesChuckv2.exe").is_file(), "OpenSees executable is required")
class RunResumeTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="frame_resume_")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.wave = self.root / "motion.txt"
        self.wave.write_text("0.1\n-0.25\n0.125\n0\n", encoding="utf-8")
        self.output = self.root / "output"
        self.case = self.output / "brb" / "motion"
        self.options = ["--braces", "brb", "--gal", "110", "--waves", str(self.wave),
                        "--wave-dt", "0.01", "--free-time", "0.01", "--output", str(self.output)]

    def run_model(self, *extra):
        result = subprocess.run([sys.executable, str(PY_DIR / "run.py"), *self.options,
                                 "--no-plots", *extra], cwd=self.root, text=True,
                                capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads((self.output / "run_state.json").read_text(encoding="utf-8"))

    def test_reuses_complete_history_and_recovers_missing_statistics(self):
        self.run_model()
        process = (self.case / "process.json").read_bytes()
        history_time = (self.case / "floor_disp.out").stat().st_mtime_ns
        (self.case / "drift_summary.csv").unlink()
        state = self.run_model()
        self.assertEqual(state["phase"], "completed")
        self.assertTrue(state["cases"][0]["reused"])
        self.assertEqual((self.case / "process.json").read_bytes(), process)
        self.assertEqual((self.case / "floor_disp.out").stat().st_mtime_ns, history_time)
        self.assertTrue((self.case / "drift_summary.csv").is_file())
        self.assertEqual((self.output / "run.log").read_text(encoding="utf-8").count("Run started:"), 2)

    def test_changed_parameter_contents_and_motion_trigger_recalculation(self):
        parameters = self.root / "parameters.tcl"
        parameters.write_text("set g 9816\n", encoding="utf-8")
        self.run_model("--parameters", str(parameters))
        parameters.write_text("set g 10000\n", encoding="utf-8")
        state = self.run_model("--parameters", str(parameters))
        self.assertFalse(state["cases"][0]["reused"])
        inputs = json.loads((self.case / "input.json").read_text(encoding="utf-8"))
        self.assertEqual(inputs["gravity_acceleration_mm_s2"], 10000)
        self.wave.write_text("0.1\n-0.5\n0.125\n0\n", encoding="utf-8")
        state = self.run_model("--parameters", str(parameters))
        self.assertFalse(state["cases"][0]["reused"])
        inputs = json.loads((self.case / "input.json").read_text(encoding="utf-8"))
        self.assertEqual(inputs["source_pga_g"], 0.5)
        self.assertAlmostEqual(inputs["pga_gal"], 110)

    def test_missing_exit_evidence_and_explicit_rerun_do_not_reuse(self):
        self.run_model()
        (self.case / "process.json").unlink()
        self.assertFalse(self.run_model()["cases"][0]["reused"])
        self.assertFalse(self.run_model("--rerun")["cases"][0]["reused"])

    def test_plot_failure_keeps_successful_cases_and_numeric_report(self):
        from runner import workflow

        plan = parse_arguments(RunDefaults(), self.options)
        with patch.object(workflow, "render_in_subprocess", return_value=["plot failure"]), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = execute(plan)
        self.assertEqual(code, 1)
        state = json.loads((self.output / "run_state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["phase"], "failed")
        self.assertEqual(state["cases"][0]["status"], "completed")
        self.assertIn("plot failure", state["error"])
        with (self.output / "peak_response_summary.csv").open(encoding="utf-8-sig", newline="") as stream:
            self.assertEqual(len(list(csv.DictReader(stream))), 1)
        self.assertIn("plot failure", (self.output / "run.log").read_text(encoding="utf-8"))

    def test_plots_only_uses_saved_inputs_and_preserves_solver_results(self):
        parameters = self.root / "parameters.tcl"
        parameters.write_text("set g 9816\n", encoding="utf-8")
        self.run_model("--parameters", str(parameters))
        preserved = ["process.json", "input.json", "floor_disp.out", "brace_force.out",
                     "parameters_used.tcl", "parameter_overrides.tcl", "source_snapshot/0.parameters.tcl"]
        before = {name: ((self.case / name).read_bytes(), (self.case / name).stat().st_mtime_ns)
                  for name in preserved}
        parameters.write_text("set g 10000\n", encoding="utf-8")
        result = subprocess.run([sys.executable, str(PY_DIR / "run.py"), *self.options,
                                 "--plots-only", "--parameters", str(parameters)],
                                cwd=self.root, text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        state = json.loads((self.output / "run_state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["phase"], "completed")
        self.assertTrue(state["cases"][0]["reused"])
        for name, (data, modified) in before.items():
            self.assertEqual((self.case / name).read_bytes(), data, name)
            self.assertEqual((self.case / name).stat().st_mtime_ns, modified, name)
        self.assertEqual(json.loads((self.output / "plot_result.json").read_text())["errors"], [])
        self.assertTrue((self.case / "max_drift.png").is_file())
        self.assertTrue((self.output / "frame_geometry_single_diagonal.png").is_file())
        self.assertNotIn("Running motion.txt", result.stdout)

    def test_plots_only_missing_result_never_creates_solver_inputs(self):
        result = subprocess.run([sys.executable, str(PY_DIR / "run.py"), *self.options, "--plots-only"],
                                cwd=self.root, text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertFalse(self.case.exists())
        self.assertNotIn("Running motion.txt", result.stdout)
        state = json.loads((self.output / "run_state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["phase"], "failed")
        self.assertEqual(state["failed"], 1)

    def test_native_plot_crash_preserves_completed_results_and_numeric_report(self):
        self.run_model()
        process_before = (self.case / "process.json").read_bytes()
        plan = parse_arguments(RunDefaults(), [*self.options, "--plots-only"])
        child = Mock()
        child.stdout = iter(["Windows fatal exception: access violation\n"])
        child.wait.return_value = 0xC0000005
        with patch("runner.render.subprocess.Popen") as launch, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            launch.return_value.__enter__.return_value = child
            code = execute(plan)
        self.assertEqual(code, 1)
        state = json.loads((self.output / "run_state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["cases"][0]["status"], "completed")
        self.assertIn("0xc0000005", state["error"])
        self.assertIn("--plots-only", state["error"])
        self.assertEqual((self.case / "process.json").read_bytes(), process_before)
        with (self.output / "peak_response_summary.csv").open(encoding="utf-8-sig", newline="") as stream:
            self.assertEqual(len(list(csv.DictReader(stream))), 1)

    def test_numeric_run_does_not_import_pyplot(self):
        script = (f"import sys; sys.path.insert(0, {str(PY_DIR)!r}); import run; "
                  "code = run.main(sys.argv[1:]); "
                  "assert 'matplotlib.pyplot' not in sys.modules; raise SystemExit(code)")
        result = subprocess.run([sys.executable, "-c", script, *self.options, "--no-plots"],
                                cwd=self.root, text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
