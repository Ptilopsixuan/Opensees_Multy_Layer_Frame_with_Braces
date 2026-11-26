"""模型关键检查：质量与重力分配、实际调幅、参数覆盖和五类支撑安装。"""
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
sys.path.insert(0, str(MODEL_DIR / "PY"))
from toolkit.runner.case import can_reuse, make_case
from toolkit.runner.config import RunDefaults, parse_arguments

BRACES = ("brb", "csc", "tsc", "lpsc", "bflp")
RUNNER = MODEL_DIR / "PY" / "toolkit" / "runner" / "advanced.py"

# Inspect the actual OpenSees domain after gravity equilibrium, before excitation.
GRAVITY_DOMAIN_AUDIT = r"""
rename writePeriods writePeriodsWithoutAudit
proc writePeriods {path eigenvalues} {
    writePeriodsWithoutAudit $path $eigenvalues
    if {[file tail $path] ne "periods.csv"} {return}
    set channel [open [file join [file dirname $path] gravity_domain.csv] w]
    csvRow $channel {node mass_1 mass_2 mass_3 mass_4 mass_5 mass_6 load_z_N}
    foreach tag [getNodeTags] {
        set masses {}
        for {set dof 1} {$dof <= 6} {incr dof} {
            lappend masses [nodeMass $tag $dof]
        }
        csvRow $channel [list $tag {*}$masses [nodeUnbalance $tag 3]]
    }
    close $channel
}
"""


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


@unittest.skipUnless((ROOT / "OpenSeesChuckv2.exe").is_file(), "OpenSees executable is required")
class GroundMotionScalingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="frame_scaling_")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.directory = Path(cls.temporary.name)
        cls.wave = cls.directory / "signed_motion.txt"
        cls.values = np.array([0.1, -0.25, 0.125, 0.0])
        np.savetxt(cls.wave, cls.values)

    def run_motion(self, name, *options, success=True):
        output = self.directory / name
        result = subprocess.run(
            [sys.executable, str(RUNNER), "--braces", "brb", "--waves", str(self.wave),
             "--wave-dt", "0.01", "--free-time", "0.01", "--no-plots",
             "--output", str(output), *options],
            cwd=ROOT, text=True, encoding="utf-8", capture_output=True, timeout=60,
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

    def test_custom_gal_with_unicode_output_preserves_applied_excitation(self):
        case, _ = self.run_motion("Kobe 自选强度", "--gal", "620")
        self.assert_recorded_peak(case, 620)
        process = json.loads((case / "process.json").read_text())
        self.assertEqual(len(process["attempts"]), 1)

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


    def test_rejects_invalid_and_conflicting_scaling_options(self):
        for options in (("--gal", "-1"), ("--gal", "nan"), ("--gal", "inf"),
                        ("--gal", "510", "--scale", "2"), ("--gal", "510", "--pga", "0.5")):
            with self.subTest(options=options):
                self.run_motion("invalid", *options, success=False)
        zero_wave = self.directory / "zero.txt"
        np.savetxt(zero_wave, np.zeros(4))
        _, result = self.run_motion("zero_record", "--waves", str(zero_wave), "--gal", "510", success=False)
        self.assertIn("Cannot normalize a zero record", result.stderr)


    def test_explicit_original_record_keeps_scale_one(self):
        case, _ = self.run_motion("raw_record", "--scale", "1")
        inputs = json.loads((case / "input.json").read_text())
        self.assertIsNone(inputs["target_pga_gal"])
        self.assertEqual(inputs["scale"], 1)
        self.assert_recorded_peak(case, 245.4)

    def test_reuse_requires_matching_parameters_motion_and_normal_exit(self):
        parameters = self.directory / "reuse_parameters.tcl"
        parameters.write_text("set g 9816\n", encoding="utf-8")
        case, _ = self.run_motion("reuse", "--gal", "110", "--parameters", str(parameters))
        plan = parse_arguments(RunDefaults(), [
            "--braces", "brb", "--gal", "110", "--waves", str(self.wave),
            "--wave-dt", "0.01", "--free-time", "0.01", "--parameters", str(parameters),
            "--output", str(case.parents[1]),
        ])

        def reusable():
            return can_reuse(make_case(plan.groups[0], "brb", self.wave))

        self.assertTrue(reusable())
        for path, changed in [(parameters, "set g 10000\n"), (self.wave, "0.1\n-0.5\n0.125\n0\n")]:
            before = path.read_bytes()
            try:
                path.write_text(changed, encoding="utf-8")
                self.assertFalse(reusable(), path.name)
            finally:
                path.write_bytes(before)
        self.assertTrue(reusable())
        (case / "process.json").unlink()
        self.assertFalse(reusable())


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
        command = [sys.executable, str(MODEL_DIR / "PY" / "toolkit" / "runner" / "advanced.py"),
                   "--waves", str(self.wave), "--wave-dt", "0.01", "--scale", "1",
                   "--free-time", "0", "--no-plots", "--output", str(output)]
        if build_only:
            command.append("--build-only")
        result = subprocess.run([*command, *options], cwd=ROOT, text=True,
                                capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return {brace: output / brace / self.wave.stem for brace in BRACES}

    def test_all_braces_install_without_force_and_respond_to_excitation(self):
        parameters = self.directory / "gravity_audit.tcl"
        parameters.write_text(GRAVITY_DOMAIN_AUDIT + "\nset braceInstallAfterGravity 1\n", encoding="utf-8")
        cases = self.run_model("after_gravity", "--parameters", str(parameters), build_only=False)
        initial_periods = []
        for brace, case in cases.items():
            with self.subTest(brace=brace):
                status = {row["key"]: row["value"] for row in read_rows(case / "status.csv")}
                self.assertEqual(status["status"], "completed")
                self.assertEqual(status["brace_installation_stage"], "after_gravity")
                self.assertEqual(status["initial_modes_stage"], "unbraced_unloaded")
                self.assertLessEqual(float(status["installation_max_brace_force_N"]), 1.0)
                self.assertLessEqual(float(status["installation_max_brace_deformation_mm"]), 1e-6)
                self.assertAlmostEqual(float(status["gravity_reaction_N"]) /
                                       float(status["gravity_load_N"]), 1.0, places=6)
                self.assertAlmostEqual(float(status["gravity_load_N"]), 30699000.0)
                floors = read_rows(case / "floors.csv")
                gravity_nodes = {row["gravity_node"] for row in floors}
                mass_nodes = {row[key] for row in floors for key in ("left_node", "right_node")}
                middle_nodes = {str(10108 + 100 * i) for i in range(9)}
                domain = read_rows(case / "gravity_domain.csv")
                self.assertEqual(len(gravity_nodes), 9)
                self.assertEqual(len(mass_nodes), 18)
                self.assertTrue(gravity_nodes | mass_nodes <= {row["node"] for row in domain})
                for row in domain:
                    node = row["node"]
                    expected = [130, 0, 130, 0, 0, 0] if node in mass_nodes else [0] * 6
                    np.testing.assert_allclose([float(row[f"mass_{dof}"]) for dof in range(1, 7)],
                                               expected, atol=1e-10, rtol=0,
                                               err_msg=f"node {node}")
                    load = (2789000.0 if node in gravity_nodes else
                            266000.0 if node in mass_nodes else
                            30000.0 if node in middle_nodes else 0.0)
                    self.assertAlmostEqual(float(row["load_z_N"]), -load)
                beam_loads = [row for row in read_rows(case / "numbering.csv")
                              if row["category"] == "load" and row["role"] == "gravity-beam-point"]
                self.assertEqual(len(beam_loads), 27)
                self.assertAlmostEqual(float(status["reached_time_s"]), 0.03)
                forces = np.loadtxt(case / "brace_force.out")[:, 1:]
                np.testing.assert_allclose(forces[0], 0.0, atol=1.0)
                self.assertGreater(float(np.max(np.abs(forces[1:]))), 1e-3)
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

    def test_mass_and_gravity_can_be_overridden_independently(self):
        for mass, load, g in ((155.0, 2789000.0, 9816.0), (130.0, 2078000.0, 10000.0)):
            with self.subTest(mass=mass, load=load, g=g):
                parameters = self.directory / "independent_mass_gravity.tcl"
                parameters.write_text(GRAVITY_DOMAIN_AUDIT +
                                      f"\nset m {mass}\nset gravityColumnLoad {load}\nset g {g}\n",
                                      encoding="utf-8")
                case = self.run_model(f"independent_{mass}_{load}", "--braces", "brb",
                                      "--parameters", str(parameters))["brb"]
                domain = read_rows(case / "gravity_domain.csv")
                self.assertAlmostEqual(sum(float(row["mass_1"]) for row in domain), 18 * mass)
                self.assertAlmostEqual(sum(float(row["mass_3"]) for row in domain), 18 * mass)
                # Only the midpoint beam load is nodal; two 30 kN loads are element loads.
                self.assertAlmostEqual(sum(float(row["load_z_N"]) for row in domain),
                                       -9 * (load + 2 * 266000.0 + 30000.0))
                status = {row["key"]: row["value"] for row in read_rows(case / "status.csv")}
                self.assertAlmostEqual(float(status["gravity_reaction_N"]),
                                       9 * (load + 2 * 266000.0 + 90000.0), places=3)

    def test_disc_spring_materials_track_each_brace_preload(self):
        # Inspect the actual material definitions for every installed brace,
        # including overrides of both yield force and preload ratio.
        for name, ratios, overrides in (
            ("default_springs", {"lpsc": 0.05, "bflp": 0.05}, ""),
            ("custom_springs", {"lpsc": 0.04, "bflp": 0.06},
             "set braceYieldForces {1800000 1600000 1400000 1200000 1000000 900000 800000 700000 600000}\n"
             "set lpsc(preRatio) 0.04\nset bflp(preRatio) 0.06\n"),
        ):
            parameters = self.directory / f"{name}.tcl"
            parameters.write_text("set braceInstallAfterGravity 1\n" + overrides, encoding="utf-8")
            cases = self.run_model(name, "--braces", "lpsc", "bflp", "--parameters", str(parameters))
            for brace, ratio in ratios.items():
                case = cases[brace]
                materials = {int(row["tag"]): row["details"].split()
                             for row in read_rows(case / "numbering.csv") if row["category"] == "material"}
                info = read_rows(case / "brace_info.csv")
                self.assertEqual(len(info), 18 if brace == "bflp" else 9)
                for row in info:
                    with self.subTest(configuration=name, brace=brace, element=row["element"]):
                        tag = int(row["material"])
                        area = float(row["area_mm2"])
                        spring = materials[tag + (11 if brace == "bflp" else 2)]
                        stresses = list(map(float, spring[spring.index("-stress") + 1:]))
                        if brace == "bflp":
                            preload, capacity = -stresses[2] * area, -stresses[1] * area
                            self.assertLess(stresses[1], stresses[2])
                        else:
                            pt_area = float(materials[tag][2]) * area
                            preload, capacity = -stresses[1] * pt_area, stresses[4] * pt_area
                            self.assertGreater(stresses[3], 0)
                        expected_preload = float(row["yield_force_N"]) * ratio
                        self.assertAlmostEqual(preload, expected_preload, places=6)
                        self.assertAlmostEqual(capacity, 2 * expected_preload, places=6)

    def test_common_switch_installs_all_braces_before_gravity(self):
        parameters = self.directory / "before_gravity.tcl"
        # Verify the alternate installation stage with a small nonzero load,
        # independently of the default full-load construction sequence.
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


if __name__ == "__main__":
    unittest.main()
