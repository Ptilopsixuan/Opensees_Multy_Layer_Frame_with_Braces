"""计算校核：实际调幅、支撑安装、响应换算、PEER 系数及统计。"""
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
PY = MODEL_DIR / "PY"
sys.path.insert(0, str(PY))

from toolkit.peer import load_suite, read_exported_spectra
from toolkit.results import brace_lateral_history, drift_history, summarize
from toolkit.runner.case import make_case
from toolkit.runner.suites import SuiteSettings, build_plan
from toolkit.reporting.statistics import export_periods, story_statistics

BRACES = ("brb", "csc", "tsc", "lpsc", "bflp")
RUNNER = PY / "toolkit/runner/advanced.py"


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
        cls.temporary = tempfile.TemporaryDirectory(dir=MODEL_DIR, prefix="frame_scaling_")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.directory = Path(cls.temporary.name)
        cls.wave = cls.directory / "signed_motion.txt"
        cls.values = np.array([0.1, -0.25, 0.125, 0.0])
        np.savetxt(cls.wave, cls.values)

    def run_motion(self, name, *options):
        output = self.directory / name
        result = subprocess.run(
            [sys.executable, str(RUNNER), "--braces", "brb", "--waves", str(self.wave),
             "--wave-dt", "0.01", "--free-time", "0.01", "--no-plots",
             "--output", str(output), *options],
            cwd=ROOT, text=True, encoding="utf-8", capture_output=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return output / "brb" / self.wave.stem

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
        gal_case = self.run_motion("调幅 gal", "--gal", "510")
        g_case = self.run_motion("g", "--pga", str(510 / 981.6))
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
        case = self.run_motion("override", "--gal", "510", "--parameters", str(parameters))
        inputs = json.loads((case / "input.json").read_text())
        self.assertEqual(inputs["gravity_acceleration_mm_s2"], 10000)
        self.assertAlmostEqual(inputs["scale"], 2.04)
        self.assert_recorded_peak(case, 510)
        with (case / "status.csv").open(newline="") as stream:
            status = {row["key"]: row["value"] for row in csv.DictReader(stream)}
        self.assertEqual(status["status"], "completed")
        self.assertAlmostEqual(float(status["target_pga_gal"]), 510)

    def test_explicit_original_record_keeps_scale_one(self):
        case = self.run_motion("raw_record", "--scale", "1")
        inputs = json.loads((case / "input.json").read_text())
        self.assertIsNone(inputs["target_pga_gal"])
        self.assertEqual(inputs["scale"], 1)
        self.assert_recorded_peak(case, 245.4)


@unittest.skipUnless((ROOT / "OpenSeesChuckv2.exe").is_file(), "OpenSees executable is required")
class BraceInstallationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(dir=MODEL_DIR, prefix="frame_installation_")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.directory = Path(cls.temporary.name)
        cls.wave = cls.directory / "motion.txt"
        np.savetxt(cls.wave, [0.0, 0.0001, -0.0001, 0.0])

    def run_model(self, name, *options, build_only=True):
        output = self.directory / name
        command = [sys.executable, str(RUNNER),
                   "--waves", str(self.wave), "--wave-dt", "0.01", "--scale", "1",
                   "--free-time", "0", "--no-plots", "--output", str(output)]
        if build_only:
            command.append("--build-only")
        result = subprocess.run([*command, *options], cwd=ROOT, text=True, encoding="utf-8",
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
                material_rows = [row for row in read_rows(case / "numbering.csv") if row["category"] == "material"]
                materials = {int(row["tag"]): row["details"].split() for row in material_rows}
                springs = {int(row["owner"]): row["details"].split() for row in material_rows
                           if row["role"] == "ElasticMultiLinear"}
                info = read_rows(case / "brace_info.csv")
                self.assertEqual(len(info), 18 if brace == "bflp" else 9)
                for row in info:
                    with self.subTest(configuration=name, brace=brace, element=row["element"]):
                        tag = int(row["material"])
                        area = float(row["area_mm2"])
                        spring = springs[int(row["element"])]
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


class ResponseCalculationTest(unittest.TestCase):
    def test_nine_story_drift_and_bflp_horizontal_force(self):
        with tempfile.TemporaryDirectory(dir=MODEL_DIR) as folder:
            case = Path(folder)
            cycle = np.array([0, 1, -1, .5, 0])
            time = np.arange(len(cycle))
            stories = np.arange(1, 10)
            (case / 'floors.csv').write_text(
                'story,height_mm\n' + ''.join(f'{s},3000\n' for s in stories), encoding='utf-8')
            (case / 'numbering.csv').write_text('category,tag,details\n', encoding='utf-8')
            with (case / 'brace_info.csv').open('w', newline='', encoding='utf-8') as stream:
                writer = csv.writer(stream)
                writer.writerow(['element', 'story', 'length_mm', 'cos_x'])
                for story in stories:
                    writer.writerows([[story*100, story, 1000, .8], [story*100+1, story, 1000, -.8]])
            force = np.column_stack([time, *[cycle*s*k for s in stories for k in (1000, -500)]])
            np.savetxt(case / 'brace_force.out', force)
            # 重力平衡后的初始位移不应进入地震响应。
            displacement = np.cumsum(cycle[:, None]*stories*5, axis=1) + stories*2
            np.savetxt(case / 'floor_disp.out', np.column_stack((time, displacement)))
            raw = {path: path.read_bytes() for path in case.iterdir()}
            _, drift, _ = drift_history(case)
            np.testing.assert_allclose(drift, cycle[:, None]*stories*5/3000)
            for story in stories:
                with self.subTest(story=story):
                    actual_time, delta, lateral_force = brace_lateral_history(case, story)
                    np.testing.assert_array_equal(actual_time, time)
                    np.testing.assert_allclose(delta, cycle*story*5)
                    np.testing.assert_allclose(lateral_force, cycle*story*1200)
            self.assertEqual(raw, {path: path.read_bytes() for path in case.iterdir()})
            np.savetxt(case / 'brace_force.out', force[:, :-1])
            with self.assertRaises(ValueError):
                brace_lateral_history(case, 9)
            floors = case / 'floors.csv'
            original = floors.read_text(encoding='utf-8')
            for height in (0, -1, float('nan'), float('inf')):
                floors.write_text(original.replace('1,3000', f'1,{height}', 1), encoding='utf-8')
                with self.subTest(height=height), self.assertRaisesRegex(ValueError, 'finite and positive'):
                    drift_history(case)

    def test_residual_drift_accepts_clock_rounding_and_rejects_truncation(self):
        for record_end in (.5, 1.0):
            for error in (2.97e-7, 1e-4):
                with self.subTest(record_end=record_end, error=error), tempfile.TemporaryDirectory(dir=MODEL_DIR) as folder:
                    case = Path(folder)
                    (case / 'floors.csv').write_text('story,height_mm\n1,4000\n', encoding='utf-8')
                    (case / 'status.csv').write_text(
                        f'key,value\nstatus,completed\nrecord_end_s,{record_end}\ntarget_time_s,1.0\n', encoding='utf-8')
                    np.savetxt(case / 'floor_disp.out', [[0, 0], [.5, 10], [1-error, 2]])
                    if error < 1e-6:
                        summarize(case)
                        with (case / 'drift_summary.csv').open(newline='') as stream:
                            row = next(csv.DictReader(stream))
                        self.assertAlmostEqual(float(row['max_abs_drift']), 10/4000)
                        self.assertAlmostEqual(float(row['signed_residual_drift']), (6 if record_end == .5 else 2)/4000)
                    else:
                        with self.assertRaises(ValueError):
                            summarize(case)
                        self.assertFalse((case / 'drift_summary.csv').exists())


class ReportStatisticsTest(unittest.TestCase):
    def setUp(self):
        self.context = dict(mode='peer', levels=[None], braces=['brb'], waves=['a.AT2', 'b.AT2', 'c.AT2'])
        self.rows = [dict(brace='brb', wave=wave, status='completed', pga_gal=100 + i)
                     for i, wave in enumerate(('a', 'b', 'c'))]
        self.profiles = [dict(brace='brb', wave=wave, status='completed', pga_gal=None,
                              story=story, peak_drift_percent=value * story,
                              residual_drift_percent=value / 10 * story)
                         for wave, value in (('a', 0), ('b', 1), ('c', 9)) for story in (1, 2)]

    def test_empirical_median_and_p84_are_computed_per_story(self):
        statistics, omitted = story_statistics(self.context, self.profiles, self.rows)
        self.assertEqual(omitted, {None: []})
        self.assertEqual(len(statistics), 2)
        first, second = statistics
        self.assertAlmostEqual(first['mean_peak_drift_percent'], 10 / 3)
        self.assertEqual(first['median_peak_drift_percent'], 1)
        self.assertAlmostEqual(first['p84_peak_drift_percent'], 6.44)
        self.assertAlmostEqual(first['median_residual_drift_percent'], .1)
        self.assertAlmostEqual(second['p84_peak_drift_percent'], 12.88)
        self.assertEqual(first['complete_records'], 3)

    def test_stopped_or_duplicate_waves_cannot_form_a_complete_group(self):
        for rows in (self.rows[:2], self.rows[:2] + [self.rows[0]]):
            statistics, omitted = story_statistics(self.context, self.profiles, rows)
            self.assertEqual(statistics, [])
            self.assertTrue(omitted[None])
        self.rows[-1]['status'] = 'stopped'
        statistics, _ = story_statistics(self.context, self.profiles, self.rows)
        self.assertEqual(statistics, [])

    def test_invalid_profiles_are_rejected_for_full_and_partial_groups(self):
        invalid = [
            self.profiles[:-1],
            [dict(p, peak_drift_percent=float('nan')) for p in self.profiles],
        ]
        for full in (True, False):
            for profiles in invalid:
                with self.subTest(full=full, profiles=len(profiles)):
                    with self.assertRaises(ValueError):
                        story_statistics(self.context, profiles, self.rows, require_full_group=full)
        with self.assertRaises(ValueError):
            story_statistics(self.context, self.profiles, self.rows + [self.rows[0]], require_full_group=False)

    def test_completed_subset_uses_same_medians_and_excludes_stopped_residuals(self):
        self.rows[-1]['status'] = 'stopped'
        for profile in self.profiles:
            if profile['wave'] == 'c':
                profile.update(status='stopped', residual_drift_percent=None)
        statistics, omitted = story_statistics(self.context, self.profiles, self.rows, require_full_group=False)
        self.assertEqual(omitted, {None: []})
        self.assertEqual(len(statistics), 2)
        self.assertAlmostEqual(statistics[0]['median_peak_drift_percent'], .5)
        self.assertAlmostEqual(statistics[0]['median_residual_drift_percent'], .05)
        self.assertEqual(statistics[0]['complete_records'], 2)
        self.assertEqual(statistics[0]['required_records'], 3)
        self.assertEqual(story_statistics(self.context, self.profiles, self.rows)[0], [])

    def test_period_export_separates_initial_and_gravity_loaded_modes(self):
        with tempfile.TemporaryDirectory(dir=MODEL_DIR) as folder:
            output = Path(folder)
            (output / 'data/tables').mkdir(parents=True)
            (output / '01_结构响应').mkdir()
            rows = []
            for wave, period in (('a', 2.0), ('b', 2.2)):
                path = output / 'data/cases/brb' / wave
                path.mkdir(parents=True)
                (path / 'periods.csv').write_text(f'mode,period_s\n1,{period}\n2,1.0\n', encoding='utf-8')
                (path / 'periods_initial.csv').write_text('mode,period_s\n1,10\n2,4\n', encoding='utf-8')
                rows.append(dict(brace='brb', wave=wave, status='completed', pga_gal=100,
                                 data_directory=path.relative_to(output).as_posix()))
            summary = export_periods(output, self.context, rows)
            first = next(p for p in summary if p['stage'] == 'after_gravity' and p['mode'] == 1)
            self.assertAlmostEqual(first['mean_period_s'], 2.1)
            self.assertEqual((first['min_period_s'], first['max_period_s']), (2.0, 2.2))
            self.assertEqual({p['stage'] for p in summary}, {'initial', 'after_gravity'})


def peer_fixture(root):
    csv_path = root / 'search.csv'
    with csv_path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerows([['Component:', 'H1'], ['Suite Average:', 'Arithmetic'],
                          ['Scaling Method:', 'Minimize MSE'], ['Damping Ratio:', '0.05'],
                          ['User-Defined Maximum Number of Records:', 100],
                          ['Result ID', 'Spectral Ordinate', 'Record Sequence Number', 'Mean Squared Error',
                           'Scale Factor', 'Initial-search Scale Factor', 'Horizontal-1 Acc. Filename'],
                          [1, 'H1', 1, .045, 2.5, 99, 'RSN1_A.01.AT2'],
                          [2, 'H1', 2, .02, 7.25, 88, 'RSN2_B.AT2'], [],
                          ['Period (sec)', 'Target pSa (g)', 'Arithmetic Mean pSa (g)'],
                          [.1, 1.2, 1], [1, .5, .6]])
    for name in ('RSN1_A.01.AT2', 'RSN2_B.AT2', 'RSN1_H2.AT2', 'RSN1_VERTICAL.AT2'):
        (root/name).write_text('UNITS OF G\nNPTS=3, DT=0.01 SEC\n0 0.1 -0.05\n')
    return csv_path


class PeerSuiteTest(unittest.TestCase):
    def test_final_coefficients_and_exact_h1_survive_case_preparation(self):
        with tempfile.TemporaryDirectory(dir=MODEL_DIR) as folder:
            root = Path(folder)
            path = peer_fixture(root)
            _, plan, _ = build_plan(SuiteSettings('waves', peer_csv=path, wave_dir=root), [])
            self.assertEqual(len(plan.waves), 2)
            self.assertEqual(plan.waves[0].name, 'RSN1_A.01.AT2')
            cases = [make_case(plan.groups[0], 'brb', w) for w in plan.waves]
            self.assertEqual([c.manifest['scale'] for c in cases], [2.5, 7.25])
            self.assertEqual([c.command[5] for c in cases], ['2.5', '7.25'])
            self.assertTrue(all(c.command[-1] == '-1' for c in cases))
            self.assertTrue(all(c.manifest['target_pga_gal'] is None for c in cases))
            self.assertEqual([c.manifest['pga_g'] for c in cases], [.25, .7250000000000001])
            self.assertTrue(all(c.directory.parent.name == 'brb' for c in cases))
            _, spectra = read_exported_spectra(path)
            np.testing.assert_allclose(spectra[:, 1], [1.2, .5])

    def test_missing_h1_and_conflicting_duplicates_stop_before_solving(self):
        with tempfile.TemporaryDirectory(dir=MODEL_DIR) as folder:
            root = Path(folder)
            path = peer_fixture(root)
            original = root/'RSN1_A.01.AT2'
            original.unlink()
            with self.assertRaisesRegex(ValueError, '缺少'):
                load_suite(path, root)
            peer_fixture(root)
            (root/'sub').mkdir()
            (root/'sub/RSN1_A.01.AT2').write_text('different')
            with self.assertRaisesRegex(ValueError, '同名'):
                load_suite(path, root)


if __name__ == "__main__":
    unittest.main()
