"""流程检查：入口、报告、结果复用、崩溃重试和中断清理。"""
import argparse
import contextlib
import csv
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

MODEL_DIR = Path(__file__).resolve().parents[1]
ROOT = MODEL_DIR.parent
PY = MODEL_DIR / "PY"
sys.path.insert(0, str(PY))

from toolkit.runner import solver
from toolkit.runner.case import can_reuse, finish_case, make_case, read_status, write_case_inputs
from toolkit.runner.suites import SuiteSettings, build_plan, discover_waves, main
from toolkit.reporting.render import read_response, write_report


class EntryWorkflowTest(unittest.TestCase):
    def test_batch_scans_any_count_and_only_selected_directory(self):
        with tempfile.TemporaryDirectory(dir=MODEL_DIR) as folder:
            root = Path(folder)
            for name in ('a.AT2', 'b.at2', 'c.AT2', 'notes.md'):
                (root/name).write_text('placeholder')
            (root/'sub').mkdir()
            (root/'sub/artificial.AT2').write_text('placeholder')
            self.assertEqual(len(discover_waves(root)), 3)
            self.assertEqual(len(discover_waves(root, True)), 4)
            _, plan, _ = build_plan(SuiteSettings('waves'), ['--wave-dir', str(root), '--gal', '420'])
            self.assertEqual(len(plan.waves)*len(plan.args.braces), 15)
            self.assertEqual([g.gal for g in plan.groups], [420])
            _, kobe, _ = build_plan(SuiteSettings('kobe'), [])
            self.assertEqual([g.gal for g in kobe.groups], [110, 300, 510])
            self.assertEqual(len(kobe.waves), 1)

    def test_report_only_never_solves_missing_or_invalid_saved_results(self):
        with tempfile.TemporaryDirectory(dir=MODEL_DIR) as folder:
            root = Path(folder)
            wave = root/'motion.AT2'
            wave.write_text('UNITS OF G\nNPTS=3, DT=0.01 SEC\n0 0.1 0\n')
            case = root/'out/data/cases/510gal/brb/motion'
            for existing in (False, True):
                with self.subTest(existing=existing):
                    if existing:
                        case.mkdir(parents=True)
                        (case/'floor_disp.out').write_text('0 0 0\n0.01 1 2\n')
                    with patch('toolkit.runner.suites.run_solvers') as solver, \
                            patch('toolkit.runner.suites.render_report') as render, \
                            contextlib.redirect_stdout(io.StringIO()):
                        code = main(SuiteSettings('waves'), ['--waves', str(wave), '--braces', 'brb',
                                                            '--output', str(root/'out'), '--report-only'])
                    self.assertEqual(code, 1)
                    solver.assert_not_called()
                    outcome = render.call_args.args[2][0]
                    self.assertFalse(outcome['reportable'])
                    with self.assertRaises(ValueError):
                        read_response(outcome)
                    self.assertFalse((case/'accel_g.txt').exists())
                    if existing:
                        self.assertEqual((case/'floor_disp.out').read_text(), '0 0 0\n0.01 1 2\n')

    @unittest.skipUnless((ROOT / 'OpenSeesChuckv2.exe').is_file(), 'OpenSees executable is required')
    def test_daily_entries_generate_reports_and_reuse_matching_results(self):
        with tempfile.TemporaryDirectory(dir=MODEL_DIR) as folder:
            root = Path(folder)
            wave_dir = root / 'motions'
            wave_dir.mkdir()
            for name in ('a.AT2', 'b.AT2'):
                (wave_dir / name).write_text('UNITS OF G\nNPTS=3, DT=0.01 SEC\n0 0.1 -0.05\n')
            parameters = root / 'parameters.tcl'
            parameters.write_text('set g 9816\n', encoding='utf-8')
            for mode, selection, count in (
                ('kobe', [], 2), ('waves', ['--wave-dir', str(wave_dir)], 4),
            ):
                with self.subTest(mode=mode):
                    output = root / f'{mode} 自选强度'
                    arguments = [*selection, '--braces', 'brb', 'bflp', '--gal', '420',
                                 '--duration', '0.02', '--free-time', '0.02', '--no-open',
                                 '--parameters', str(parameters), '--output', str(output)]
                    result = subprocess.run([sys.executable, str(PY / f'run_{mode}.py'), *arguments],
                                            cwd=root, capture_output=True, text=True,
                                            encoding='utf-8', timeout=150)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    payload = json.loads((output / 'data/logs/report_data.json').read_text(encoding='utf-8'))
                    self.assertEqual(len(payload['rows']), count)
                    for row in payload['rows']:
                        self.assertEqual(row['status'], 'completed')
                        self.assertAlmostEqual(row['pga_gal'], 420)
                        self.assertAlmostEqual(row['response_end_s'], .04, places=6)
                    self.assertTrue((output / '查看结果.html').is_file())
                    self.assertTrue(all((output / a['src']).is_file() for a in payload['assets']))
                    saved = {p: p.read_bytes() for p in (output / 'data/cases').rglob('process.json')}
                    with patch('toolkit.runner.suites.run_solvers') as run, \
                            patch('toolkit.runner.suites.render_report'), contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(main(SuiteSettings(mode), arguments), 0)
                    run.assert_not_called()
                    state = json.loads((output / 'data/logs/run_state.json').read_text(encoding='utf-8'))
                    self.assertTrue(all(row['reused'] for row in state['cases']))
                    self.assertEqual(saved, {p: p.read_bytes() for p in saved})

            _, plan, _ = build_plan(SuiteSettings('waves'), arguments)
            wave = plan.waves[0]

            def reusable():
                return can_reuse(make_case(plan.groups[0], 'brb', wave))

            self.assertTrue(reusable())
            for path, changed in ((parameters, 'set g 10000\n'),
                                  (wave, 'UNITS OF G\nNPTS=3, DT=0.01 SEC\n0 0.2 0\n')):
                before = path.read_bytes()
                try:
                    path.write_text(changed, encoding='utf-8')
                    self.assertFalse(reusable(), path.name)
                finally:
                    path.write_bytes(before)
            self.assertTrue(reusable())
            (make_case(plan.groups[0], 'brb', wave).directory / 'process.json').unlink()
            self.assertFalse(reusable())

    def test_geometry_discovery_finds_daily_and_special_outputs(self):
        from toolkit.ploter import plot_frame_geometry as geometry
        with tempfile.TemporaryDirectory(dir=MODEL_DIR) as folder:
            model = Path(folder)
            layouts = ('brb/a', 'full_record/brb/a', '01_Kobe/data/cases/110gal/brb/a',
                       '03_PEER/search/data/cases/PEER/brb/a')
            with patch.object(geometry, 'MODEL_DIR', model):
                for index, layout in enumerate(layouts, 1):
                    expected = model / 'output' / layout / 'numbering.csv'
                    expected.parent.mkdir(parents=True)
                    expected.touch()
                    os.utime(expected, (index, index))
                    self.assertEqual(geometry.find_numbering('brb'), expected)
                for prefix in ('_checks', '_历史结果', 'history'):
                    ignored = model / f'output/{prefix}/run/data/cases/PEER/brb/a/numbering.csv'
                    ignored.parent.mkdir(parents=True)
                    ignored.touch()
                    self.assertEqual(geometry.find_numbering('brb'), expected)

    def test_bflp_rerun_preserves_failed_status_in_exit_code_and_saved_report(self):
        with patch.object(sys, 'path', [str(MODEL_DIR.parent / '4.peer'), *sys.path]):
            import rerun_failed_bflp as rerun
        for promoted, status in ((True, 'completed'), (True, 'failed'), (False, 'failed')):
            with self.subTest(promoted=promoted, status=status), tempfile.TemporaryDirectory(dir=MODEL_DIR) as folder:
                output = Path(folder)
                (output / 'data/logs').mkdir(parents=True)
                result = dict(wave='example', promoted=promoted, status=status, message='')
                with patch.object(rerun, 'preflight', return_value='hash'), \
                        patch.object(rerun, 'prepare', return_value=(output / 'stage', [])), \
                        patch.object(rerun, 'solve', return_value={}), \
                        patch.object(rerun, 'validate_and_promote', return_value=result), \
                        patch.object(rerun, 'refresh_report'), contextlib.redirect_stdout(io.StringIO()):
                    arguments = ['--waves', 'example', '--output', str(output)]
                    expected = int(status != 'completed' or not promoted)
                    self.assertEqual(rerun.main(arguments), expected)
                    self.assertEqual(rerun.main([*arguments, '--report-only']), expected)
                state = json.loads((output / 'data/logs/bflp_rerun_state.json').read_text(encoding='utf-8'))
                self.assertEqual(state['phase'], 'completed_with_stopped_cases' if expected else 'completed')
                self.assertFalse((output / 'data/logs/bflp_rerun.lock').exists())

    def test_peer_entry_forwards_options_and_supports_saved_statistics(self):
        peer_entry = PY.parents[1] / '4.peer'
        with patch.object(sys, 'path', [str(peer_entry), *sys.path]):
            import run_peer_model
        with patch('toolkit.runner.suites.main', return_value=0) as suite, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(run_peer_model.main(['--report-only', '--jobs', '2']), 0)
        settings, arguments = suite.call_args.args
        self.assertIsNotNone(settings.peer_csv)
        self.assertIn('--report-only', arguments)
        self.assertEqual(arguments[-2:], ['--jobs', '2'])
        with patch('toolkit.reporting.statistics.refresh_statistics', return_value=0) as refresh, \
                patch('toolkit.runner.suites.main') as suite:
            self.assertEqual(run_peer_model.main(['--statistics-only', '--output', 'saved']), 0)
        refresh.assert_called_once_with(Path('saved'))
        suite.assert_not_called()


class StoppedMetadataTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=MODEL_DIR)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.output = self.root / 'output'
        self.case = self.output / 'data/cases/PEER/bflp/motion'
        self.case.mkdir(parents=True)
        (self.output / 'data/logs').mkdir(parents=True)
        self.inputs = dict(wave_dt_s=.01, scale=2.5, pga_g=.25)
        (self.case / 'input.json').write_text(json.dumps(self.inputs), encoding='utf-8')
        self.status = dict(status='failed', analysis_dt_s=.002, gravity_acceleration_mm_s2=9816,
                           ground_motion_scale=2.5, source_pga_g=.1, source_pga_gal=98.16,
                           pga_g=.25, pga_gal=245.4, record_end_s=.02, target_time_s=.04,
                           modal_damping_ratio=.03, adaptive_material_warning_count=0,
                           adaptive_min_dt_s=.002,
                           message='Drift limit exceeded at story 1, t=0.020000 s')
        self.write_status(self.case)
        for name, text in {
            'floors.csv': 'story,height_mm\n1,3000\n',
            'periods.csv': 'mode,period_s\n1,2.4\n',
            'numbering.csv': 'category,tag,details\n',
            'brace_info.csv': 'element,story,length_mm,cos_x\n1,1,1000,0.8\n',
            'accel_g.txt': '0\n0.1\n0\n',
        }.items():
            (self.case / name).write_text(text, encoding='utf-8')
        for name, values in {
            'floor_disp.out': [0, 299, 300.3],
            'brace_force.out': [0, 4000, 5000],
            'brace_deformation.out': [0, 2, 2.3],
        }.items():
            np.savetxt(self.case / name, np.column_stack(([0, .01, .02], values)))
        self.item = dict(target_pga_gal=None, brace='bflp', wave='motion', status='failed',
                         message=self.status['message'], case_directory=str(self.case), reportable=True)
        self.context = dict(mode='peer', title='Metadata recovery', levels=[None],
                            braces=['bflp'], waves=['motion.AT2'])

    def write_status(self, directory):
        with (directory / 'status.csv').open('w', encoding='utf-8', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(['key', 'value'])
            writer.writerows(self.status.items())


    def test_stopped_case_recovers_metadata_and_stays_out_of_residual_and_mean(self):
        original = {path: path.read_bytes() for path in self.case.iterdir()}
        response = read_response(self.item)
        self.assertAlmostEqual(response['inputs']['pga_gal'], 245.4)
        self.assertEqual(response['inputs']['gravity_acceleration_mm_s2'], 9816)
        self.assertFalse(response['complete'])
        self.assertEqual(original, {path: path.read_bytes() for path in self.case.iterdir()})
        with contextlib.redirect_stdout(io.StringIO()):
            write_report(self.output, self.context, [self.item])
        payload = json.loads((self.output / 'data/logs/report_data.json').read_text(encoding='utf-8'))
        row = payload['rows'][0]
        self.assertEqual(row['status'], 'stopped')
        self.assertAlmostEqual(row['pga_gal'], 245.4)
        self.assertEqual(row['stop_reason'], self.status['message'])
        self.assertIsNone(row['residual_drift_percent'])
        self.assertEqual(payload['averages'], [])
        self.assertTrue((self.output / '查看结果.html').is_file())
        self.assertTrue(all((self.output / asset['src']).is_file() for asset in payload['assets']))

    def test_missing_numeric_metadata_marks_case_unavailable_instead_of_aborting_report(self):
        del self.status['pga_gal']
        self.write_status(self.case)
        with contextlib.redirect_stdout(io.StringIO()):
            write_report(self.output, self.context, [self.item])
        payload = json.loads((self.output / 'data/logs/report_data.json').read_text(encoding='utf-8'))
        self.assertEqual(payload['rows'][0]['status'], 'unavailable')
        self.assertTrue((self.output / '查看结果.html').is_file())

    def test_report_only_fills_reused_stopped_metadata_without_starting_solver(self):
        wave = self.root / 'motion.AT2'
        wave.write_text('UNITS OF G\nNPTS=3, DT=0.01 SEC\n0 0.1 0\n', encoding='utf-8')
        settings = SuiteSettings('waves')
        arguments = ['--waves', str(wave), '--braces', 'bflp', '--gal', '245.4',
                     '--output', str(self.output), '--report-only', '--no-open']
        _, plan, _ = build_plan(settings, arguments)
        case = make_case(plan.groups[0], 'bflp', wave)
        write_case_inputs(case)
        self.write_status(case.directory)
        process_file = case.directory / 'process.json'
        process_file.write_text(json.dumps(dict(return_code=1, command=case.command)), encoding='utf-8')
        process_before = process_file.read_bytes()
        with patch('toolkit.runner.suites.run_solvers') as solver, \
                patch('toolkit.runner.suites.render_report') as render, \
                contextlib.redirect_stdout(io.StringIO()):
            code = main(settings, arguments)
        solver.assert_not_called()
        render.assert_called_once()
        self.assertEqual(code, 1)  # 报告成功，但仍存在提前停止的工况。
        inputs = json.loads((case.directory / 'input.json').read_text(encoding='utf-8'))
        self.assertAlmostEqual(inputs['pga_gal'], 245.4)
        self.assertEqual(inputs['gravity_acceleration_mm_s2'], 9816)
        self.assertEqual(process_file.read_bytes(), process_before)
        self.assertTrue(render.call_args.args[2][0]['reused'])


class NativeProcessRetries(unittest.TestCase):
    def exercise(self, directory, exit_codes):
        wave = directory / "wave.txt"
        wave.write_text("0\n0.1\n", encoding="utf-8")
        args = argparse.Namespace(wave_dt=0.01, duration=None, scale=1.0, pga=None,
                                  gal=None, analysis_dt=0.002, output=directory / "output",
                                  free_time=None, build_only=True, story=1, x_axis="story_drift",
                                  parameters=None, opensees=directory / "solver.exe", process_retries=1)
        commands = []
        case = args.output / "brb" / "wave"

        class FakeProcess:
            def __init__(self, command, **kwargs):
                self.returncode = exit_codes[len(commands)]
                commands.append(command.copy())

            def wait(self, **kwargs):
                with (case / "status.csv").open("w", newline="") as stream:
                    writer = csv.writer(stream)
                    writer.writerows([("key", "value"), ("status", "built" if self.returncode == 0 else "running"),
                                      ("analysis_dt_s", "0.002"), ("gravity_acceleration_mm_s2", "9816"),
                                      ("ground_motion_scale", "1"), ("source_pga_g", "0.1"),
                                      ("source_pga_gal", "98.16"), ("pga_g", "0.1"), ("pga_gal", "98.16")])
                (case / "floor_disp.out").write_text("partial" if self.returncode else "fresh", encoding="utf-8")
                return self.returncode

            def poll(self):
                return self.wait()

        prepared = make_case(args, "brb", wave)
        write_case_inputs(prepared)
        with patch.object(solver.subprocess, "Popen", FakeProcess):
            finished = solver.run_solvers([prepared], jobs=1, on_change=lambda *args: None, poll_interval=0)
            if exit_codes[-1] == 0:
                finish_case(prepared, finished[prepared])
            else:
                with self.assertRaisesRegex(RuntimeError, "0xc0000005"):
                    finish_case(prepared, finished[prepared])
        return case, commands

    def test_recovers_in_new_process_with_identical_input_and_preserves_crash(self):
        with tempfile.TemporaryDirectory(dir=MODEL_DIR) as temporary:
            case, commands = self.exercise(Path(temporary), [0xC0000005, 0])
            self.assertEqual(len(commands), 2)
            self.assertEqual(commands[0], commands[1])
            self.assertEqual((case / "failed_attempt_01" / "floor_disp.out").read_text(), "partial")
            self.assertEqual((case / "floor_disp.out").read_text(), "fresh")
            process = json.loads((case / "process.json").read_text())
            self.assertEqual([item["return_code"] for item in process["attempts"]], [0xC0000005, 0])
            self.assertEqual(read_status(case)["status"], "built")

    def test_repeated_crash_stops_at_retry_limit_and_remains_failed(self):
        with tempfile.TemporaryDirectory(dir=MODEL_DIR) as temporary:
            case, commands = self.exercise(Path(temporary), [0xC0000005, 0xC0000005])
            self.assertEqual(len(commands), 2)
            self.assertEqual(read_status(case)["status"], "failed")

    def test_interruption_terminates_the_active_solver(self):
        with tempfile.TemporaryDirectory(dir=MODEL_DIR) as temporary:
            directory = Path(temporary)
            wave = directory / "wave.txt"
            wave.write_text("0\n0.1\n", encoding="utf-8")
            args = argparse.Namespace(wave_dt=0.01, duration=None, scale=1.0, pga=None,
                                      gal=None, analysis_dt=0.002, output=directory / "output",
                                      free_time=None, build_only=True, story=1, x_axis="story_drift",
                                      parameters=None, opensees=directory / "solver.exe", process_retries=1)
            case = make_case(args, "brb", wave)
            write_case_inputs(case)
            process = unittest.mock.Mock()
            process.poll.return_value = None
            with patch.object(solver.subprocess, "Popen", return_value=process), \
                    patch.object(solver.time, "sleep", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    solver.run_solvers([case], jobs=1, on_change=lambda *args: None)
            process.terminate.assert_called_once()
            process.wait.assert_called_once()


if __name__ == "__main__":
    unittest.main()
