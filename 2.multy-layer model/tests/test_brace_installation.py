"""Check the common brace installation stage with the real OpenSees executable."""
from __future__ import annotations

import csv
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np


MODEL_DIR = Path(__file__).resolve().parents[1]
ROOT = MODEL_DIR.parent
BRACES = ("brb", "csc", "tsc", "lpsc", "bflp")


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


@unittest.skipUnless((ROOT / "OpenSeesChuckv2.exe").is_file(), "OpenSees executable is required")
class BraceInstallationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="frame_installation_")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.directory = Path(cls.temporary.name)
        cls.wave = cls.directory / "motion.txt"
        np.savetxt(cls.wave, [0.0, 0.0001, -0.0001, 0.0])

    def run_model(self, name, *options, build_only=True):
        output = self.directory / name
        command = [sys.executable, str(MODEL_DIR / "PY" / "run.py"),
                   "--waves", str(self.wave), "--wave-dt", "0.01", "--scale", "1",
                   "--free-time", "0", "--no-plots", "--output", str(output)]
        if build_only:
            command.append("--build-only")
        result = subprocess.run([*command, *options], cwd=ROOT, text=True,
                                capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return {brace: output / brace / self.wave.stem for brace in BRACES}

    def test_all_braces_install_without_external_force_after_gravity(self):
        cases = self.run_model("after_gravity")
        initial_periods = []
        for brace, case in cases.items():
            with self.subTest(brace=brace):
                status = {row["key"]: row["value"] for row in read_rows(case / "status.csv")}
                self.assertEqual(status["status"], "built")
                self.assertEqual(status["brace_installation_stage"], "after_gravity")
                self.assertEqual(status["initial_modes_stage"], "unbraced_unloaded")
                self.assertLessEqual(float(status["installation_max_brace_force_N"]), 1.0)
                self.assertLessEqual(float(status["installation_max_brace_deformation_mm"]), 1e-6)
                self.assertAlmostEqual(float(status["gravity_reaction_N"]) /
                                       float(status["gravity_load_N"]), 1.0, places=6)
                info = read_rows(case / "brace_info.csv")
                states = read_rows(case / "installation_brace_state.csv")
                self.assertEqual(len(info), 18 if brace == "bflp" else 9)
                self.assertEqual({row["installation_stage"] for row in info}, {"after_gravity"})
                self.assertEqual(len(states), len(info))
                self.assertTrue(all(abs(float(row["axial_force_N"])) <= 1.0 for row in states))
                self.assertTrue(all(abs(float(row["deformation_mm"])) <= 1e-6 for row in states))
                initial_periods.append(float(read_rows(case / "periods_initial.csv")[0]["period_s"]))
                self.assertGreater(float(read_rows(case / "periods.csv")[0]["period_s"]), 0)
        # The unloaded frames have the same properties before their cores exist.
        np.testing.assert_allclose(initial_periods, initial_periods[0], rtol=1e-7)
        self.assertEqual(len(read_rows(cases["tsc"] / "tsc_material_info.csv")), 9)

    def test_runner_plots_current_constraints_for_both_frame_layouts(self):
        output = self.directory / "current_constraint_plots"
        result = subprocess.run(
            [sys.executable, str(MODEL_DIR / "PY" / "run.py"), "--build-only",
             "--braces", "brb", "bflp", "--output", str(output)],
            cwd=self.directory, text=True, capture_output=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for layout in ("single_diagonal", "bflp"):
            for diagram in ("geometry", "constraints"):
                self.assertGreater((output / f"frame_{diagram}_{layout}.png").stat().st_size, 1000)

    def test_common_switch_installs_all_braces_before_gravity(self):
        parameters = self.directory / "before_gravity.tcl"
        # Small nonzero gravity loads isolate the stage switch from BFLP's
        # existing loss of stability during full-gravity one-stage loading.
        parameters.write_text("set braceInstallAfterGravity 0\n"
                              "set gravitySideLoad 2660.0\n"
                              "set gravityBeamTotalLoad 900.0\n"
                              "set gravityColumnLoad 27890.0\n", encoding="utf-8")
        for brace, case in self.run_model("before_gravity", "--parameters", str(parameters)).items():
            with self.subTest(brace=brace):
                status = {row["key"]: row["value"] for row in read_rows(case / "status.csv")}
                self.assertEqual(status["brace_installation_stage"], "before_gravity")
                self.assertEqual(status["initial_modes_stage"], "braced_unloaded")
                self.assertEqual({row["installation_stage"] for row in read_rows(case / "brace_info.csv")},
                                 {"before_gravity"})
                self.assertFalse((case / "installation_brace_state.csv").exists())
                if brace == "tsc":
                    self.assertEqual(len(read_rows(case / "tsc_material_info.csv")), 9)

    def test_installed_braces_respond_to_later_excitation(self):
        for brace, case in self.run_model("transient", build_only=False).items():
            with self.subTest(brace=brace):
                status = {row["key"]: row["value"] for row in read_rows(case / "status.csv")}
                self.assertEqual(status["status"], "completed")
                self.assertAlmostEqual(float(status["reached_time_s"]), 0.03)
                forces = np.loadtxt(case / "brace_force.out")[:, 1:]
                np.testing.assert_allclose(forces[0], 0.0, atol=1.0)
                self.assertGreater(float(np.max(np.abs(forces[1:]))), 1e-3)


if __name__ == "__main__":
    unittest.main()
