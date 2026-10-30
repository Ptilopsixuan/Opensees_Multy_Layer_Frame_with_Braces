"""Physical regression checks using the project's actual OpenSees executable."""
from pathlib import Path
import csv
import subprocess
import tempfile
import unittest

import numpy as np


REPO = Path(__file__).resolve().parents[2]
MODEL = REPO / "1.brace hysteresis"
EXE = REPO / "OpenSeesChuckv2.exe"


class ExplicitBflpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="single-bflp-")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.output = Path(cls.temporary.name)
        result = subprocess.run(
            [str(EXE), str(MODEL / "TCL/4.analysis.tcl"), "bflp", "700000",
             str(cls.output), "explicit"], cwd=REPO, capture_output=True, text=True, timeout=60)
        cls.case = cls.output / "bflp"
        with (cls.case / "status.csv").open(newline="", encoding="utf-8") as stream:
            cls.status = {row["key"]: row["value"] for row in csv.DictReader(stream)}
        if result.returncode or cls.status.get("status") != "completed":
            raise AssertionError(result.stdout[-6000:] + result.stderr[-6000:])

    def test_cycles_and_recorders(self):
        data = np.genfromtxt(self.case / "global_force_displacement.csv", delimiter=",", names=True)
        self.assertEqual(len(data), int(self.status["accepted_steps"]) + 1)
        for drift in [.005, .01, .015, .02, .025, .03]:
            for sign in [-1, 1]:
                self.assertLess(np.min(abs(data["control_disp_mm"] - sign * drift * 5490)), 1e-7)
        self.assertLess(abs(data["control_disp_mm"][-1]), 1e-8)
        forces = np.loadtxt(self.case / "brace_axial_force.out")
        self.assertEqual(forces.shape, (len(data) - 1, 3))
        individual = np.genfromtxt(self.case / "brace_individual_response.csv", delimiter=",", names=True)
        for column, tag in enumerate([3002, 3005], 1):
            rows = individual[individual["brace_tag"] == tag]
            self.assertEqual(len(rows), len(data))
            np.testing.assert_allclose(forces[:, column], rows["brace_force_N"][1:], rtol=1e-10, atol=2e-6)

    def test_network_equilibrium_and_compatibility(self):
        branches = np.genfromtxt(self.case / "bflp_branch_response.csv", delimiter=",",
                                 names=True, dtype=None, encoding="utf-8")
        individual = np.genfromtxt(self.case / "brace_individual_response.csv", delimiter=",", names=True)
        length = float(self.status["brace_length_mm"])
        for tag in [3002, 3005]:
            rows = branches[branches["brace_tag"] == tag]
            data = {name: rows[rows["component"] == name] for name in ["ratchet", "steel", "bypass", "spring"]}
            for name, multiple in [("ratchet", 1), ("steel", 1), ("spring", 1), ("bypass", 2)]:
                np.testing.assert_allclose(data[name]["length_mm"], multiple * length, rtol=1e-12)
            # Global displacement convergence with the original 10000 penalty
            # leaves a finite force residual. Bound it to 0.1% of brace Fy.
            force_error = max(
                np.max(abs(data["ratchet"]["axial_force_N"] - data["steel"]["axial_force_N"])),
                np.max(abs(data["steel"]["axial_force_N"] + data["bypass"]["axial_force_N"] - data["spring"]["axial_force_N"])))
            self.assertLess(force_error, 700.0)
            total = individual[individual["brace_tag"] == tag]["brace_deformation_mm"]
            summed = sum(data[name]["deformation_mm"] for name in ["ratchet", "steel", "spring"])
            # eleResponse scalar branch extensions are printed with six decimals.
            np.testing.assert_allclose(total, summed, atol=2e-6, rtol=0)
        lateral = np.genfromtxt(self.case / "bflp_combined_hysteresis.csv", delimiter=",", names=True)
        A = individual[individual["brace_tag"] == 3002]["brace_force_N"]
        B = individual[individual["brace_tag"] == 3005]["brace_force_N"]
        cosine = 9140 / np.hypot(9140, 5490)
        np.testing.assert_allclose(lateral["projected_resistance_N"], (A - B) * cosine, rtol=1e-10, atol=1e-6)

    def test_failed_step_restores_material_and_resumes(self):
        result = subprocess.run([str(EXE), str(MODEL / "tests/bflp_rollback.tcl"), str(self.output / "rollback")],
                                cwd=REPO, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS single-story BFLP rollback and resume", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
