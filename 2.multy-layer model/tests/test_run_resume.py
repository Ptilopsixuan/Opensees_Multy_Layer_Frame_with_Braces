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
from unittest.mock import patch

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
        from runner import plotting

        plan = parse_arguments(RunDefaults(), self.options)
        with patch.object(plotting, "plot_case_results", side_effect=RuntimeError("plot failure")), \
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


if __name__ == "__main__":
    unittest.main()
