"""Check physical input acceleration through the real OpenSees recorder pair."""
from __future__ import annotations

import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np


MODEL_DIR = Path(__file__).resolve().parents[1]
ROOT = MODEL_DIR.parent
RUNNER = MODEL_DIR / "PY" / "run.py"


@unittest.skipUnless((ROOT / "OpenSeesChuckv2.exe").is_file(), "OpenSees executable is required")
class GroundMotionScalingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="frame_scaling_")
        cls.directory = Path(cls.temporary.name)
        cls.wave = cls.directory / "signed_motion.txt"
        cls.values = np.array([0.1, -0.25, 0.125, 0.0])
        np.savetxt(cls.wave, cls.values)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def run_motion(self, name, *options, success=True):
        output = self.directory / name
        result = subprocess.run(
            [sys.executable, str(RUNNER), "--braces", "brb", "--waves", str(self.wave),
             "--wave-dt", "0.01", "--free-time", "0.01", "--no-plots",
             "--output", str(output), *options],
            cwd=ROOT, text=True, capture_output=True, timeout=60,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return output / "brb" / self.wave.stem, result

    def assert_recorded_peak(self, case, expected_gal):
        relative = np.loadtxt(case / "floor_accel_relative.out")
        absolute = np.loadtxt(case / "floor_accel_absolute.out")
        index = int(np.argmin(abs(relative[:, 0] - 0.01)))
        self.assertAlmostEqual(relative[index, 0], 0.01)
        # Absolute minus relative floor acceleration is the applied ground input.
        np.testing.assert_allclose(absolute[index, 1:] - relative[index, 1:],
                                   -expected_gal * 10, atol=1e-6, rtol=0)
        np.testing.assert_array_equal(np.loadtxt(case / "accel_g.txt"), self.values)

    def test_gal_and_g_have_the_same_physical_excitation(self):
        gal_case, _ = self.run_motion("gal", "--gal", "510")
        g_case, _ = self.run_motion("g", "--pga", str(510 / 981.6))
        inputs = json.loads((gal_case / "input.json").read_text())
        self.assertAlmostEqual(inputs["pga_gal"], 510)
        self.assertAlmostEqual(inputs["source_pga_gal"], 245.4)
        self.assertAlmostEqual(inputs["scale"], 510 / 245.4)
        self.assert_recorded_peak(gal_case, 510)
        np.testing.assert_allclose(np.loadtxt(gal_case / "floor_disp.out"),
                                   np.loadtxt(g_case / "floor_disp.out"), atol=1e-8, rtol=1e-8)

    def test_gal_uses_gravity_after_tcl_expression_override(self):
        parameters = self.directory / "custom_gravity.tcl"
        parameters.write_text("set g [expr {9800.0 + 200.0}]\n", encoding="utf-8")
        case, _ = self.run_motion("override", "--gal", "510", "--parameters", str(parameters))
        inputs = json.loads((case / "input.json").read_text())
        self.assertEqual(inputs["gravity_acceleration_mm_s2"], 10000)
        self.assertAlmostEqual(inputs["scale"], 2.04)
        self.assert_recorded_peak(case, 510)
        with (case / "status.csv").open(newline="") as stream:
            status = {row["key"]: row["value"] for row in csv.DictReader(stream)}
        self.assertEqual(status["status"], "completed")
        self.assertAlmostEqual(float(status["target_pga_gal"]), 510)

    def test_existing_multiplier_and_zero_target(self):
        case, _ = self.run_motion("multiplier", "--scale", "2")
        self.assert_recorded_peak(case, 490.8)
        zero_case, _ = self.run_motion("zero_target", "--gal", "0")
        self.assert_recorded_peak(zero_case, 0)

    def test_rejects_invalid_and_conflicting_scaling_options(self):
        for options in (("--gal", "-1"), ("--gal", "nan"), ("--gal", "inf"),
                        ("--gal", "510", "--scale", "2"), ("--gal", "510", "--pga", "0.5")):
            with self.subTest(options=options):
                self.run_motion("invalid", *options, success=False)
        zero_wave = self.directory / "zero.txt"
        np.savetxt(zero_wave, np.zeros(4))
        _, result = self.run_motion("zero_record", "--waves", str(zero_wave), "--gal", "510", success=False)
        self.assertIn("Cannot normalize a zero record", result.stderr)

    def test_default_run_computes_three_distinct_target_intensities(self):
        output = self.directory / "default_levels"
        result = subprocess.run(
            [sys.executable, str(RUNNER), "--braces", "brb", "--waves", str(self.wave),
             "--wave-dt", "0.01", "--free-time", "0.01", "--no-plots", "--jobs", "2",
             "--output", str(output)],
            cwd=self.directory, text=True, capture_output=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        with (output / "run_status.csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 3)
        self.assertEqual({r["status"] for r in rows}, {"completed"})
        for level in (110, 300, 510):
            case = output / f"{level}gal" / "brb" / self.wave.stem
            inputs = json.loads((case / "input.json").read_text())
            self.assertAlmostEqual(inputs["pga_gal"], level)
            self.assertEqual(inputs["target_pga_gal"], level)
            self.assertEqual(inputs["npts"], len(self.values))
            self.assertIsNone(inputs["parameter_overrides"])
            self.assert_recorded_peak(case, level)

    def test_explicit_original_record_keeps_scale_one(self):
        case, _ = self.run_motion("raw_record", "--scale", "1")
        inputs = json.loads((case / "input.json").read_text())
        self.assertIsNone(inputs["target_pga_gal"])
        self.assertEqual(inputs["scale"], 1)
        self.assert_recorded_peak(case, 245.4)

    def test_one_click_defaults_produce_fifteen_cases_from_another_working_directory(self):
        output = self.directory / "one_click"
        result = subprocess.run(
            [sys.executable, str(RUNNER), "--duration", "0.04", "--free-time", "0.02",
             "--no-plots", "--output", str(output)],
            cwd=self.directory, text=True, capture_output=True, timeout=90,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("COMPLETE: 15/15 cases", result.stdout)
        with (output / "run_status.csv").open(encoding="utf-8-sig", newline="") as stream:
            outcomes = list(csv.DictReader(stream))
        expected = {(level, brace) for level in (110, 300, 510)
                    for brace in ("brb", "csc", "tsc", "lpsc", "bflp")}
        self.assertEqual({(float(row["target_pga_gal"]), row["brace"]) for row in outcomes}, expected)
        self.assertEqual({row["status"] for row in outcomes}, {"completed"})
        self.assertEqual({row["wave"] for row in outcomes}, {"RSN1118_KOBE_TDO000"})
        with (output / "peak_response_summary.csv").open(encoding="utf-8-sig", newline="") as stream:
            summary = list(csv.DictReader(stream))
        self.assertEqual(len(summary), 15)
        self.assertIn("15/15", (output / "README.md").read_text(encoding="utf-8"))
        for row in outcomes:
            case = Path(row["case_directory"])
            inputs = json.loads((case / "input.json").read_text(encoding="utf-8"))
            self.assertAlmostEqual(inputs["pga_gal"], float(row["target_pga_gal"]))
            self.assertIsNone(inputs["parameter_overrides"])
            np.testing.assert_allclose(np.loadtxt(case / "floor_disp.out")[-1, 0], 0.06, atol=1e-6)
            for source in (MODEL_DIR / "TCL").glob("*.tcl"):
                self.assertEqual((case / "source_snapshot" / source.name).read_bytes(), source.read_bytes())
        self.assertFalse(list(output.rglob("*.png")))


if __name__ == "__main__":
    unittest.main()
