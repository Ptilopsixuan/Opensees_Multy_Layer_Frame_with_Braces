"""三个日常入口：批量扫描、真实短时程、结果复用和指定波形绘图。"""
import contextlib
import csv
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

PY = Path(__file__).resolve().parents[1] / 'PY'
sys.path.insert(0, str(PY))
from toolkit.runner.suites import SuiteSettings, build_plan, discover_waves, main
from toolkit.reporting.dashboard import write_dashboard
from toolkit.ploter.wave_time_history import WavePlotSettings, main as plot_waves, model_gravity


def report_payload(output):
    text = (output / '查看结果.html').read_text(encoding='utf-8')
    match = re.search(r'<script type="application/json" id="report-data">(.*?)</script>', text, re.S)
    return json.loads(match[1])


class DailySuitesTest(unittest.TestCase):
    def test_batch_scans_any_count_and_only_selected_directory(self):
        with tempfile.TemporaryDirectory() as folder:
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

    def test_report_only_never_solves_missing_or_invalid_saved_results(self):
        from toolkit.reporting.figures import read_response
        with tempfile.TemporaryDirectory() as folder:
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
                    with self.assertRaisesRegex(ValueError, '没有可核对'):
                        read_response(outcome)
                    self.assertFalse((case/'accel_g.txt').exists())
                    if existing:
                        self.assertEqual((case/'floor_disp.out').read_text(), '0 0 0\n0.01 1 2\n')

    def test_dashboard_preserves_arbitrary_wave_names_without_script_injection(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            payload = {'context': {'title': '<示例>'}, 'rows': [{'wave': '</script><script>bad()</script>'}], 'assets': [], 'averages': []}
            write_dashboard(output, payload)
            self.assertEqual(report_payload(output), payload)
            self.assertNotIn('<script>bad()', (output/'查看结果.html').read_text(encoding='utf-8'))

    def run_short(self, script, output, *args):
        result = subprocess.run([sys.executable, '-u', str(PY/script), '--output', str(output),
                                 '--free-time', '0.02', '--duration', '0.02', '--no-open', *args],
                                cwd=output.parent, capture_output=True, text=True, encoding='utf-8', timeout=150)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        payload = report_payload(output)
        self.assertTrue(all((output/a['src']).is_file() for a in payload['assets']))
        self.assertFalse(list((output/'data/cases').rglob('*.png')))
        return payload

    @unittest.skipUnless((PY.parents[1] / 'OpenSeesChuckv2.exe').is_file(), 'OpenSees executable is required')
    def test_kobe_short_run_builds_all_fifteen_cases_and_visual_report(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = self.run_short('run_kobe.py', Path(folder)/'kobe', '--gal', '110', '300', '510')
            self.assertEqual(len(payload['rows']), 15)
            self.assertEqual({r['status'] for r in payload['rows']}, {'completed'})
            self.assertEqual({round(r['pga_gal']) for r in payload['rows']}, {110, 300, 510})
            self.assertTrue(all(abs(r['response_end_s']-0.04)<1e-6 for r in payload['rows']))

    @unittest.skipUnless((PY.parents[1] / 'OpenSeesChuckv2.exe').is_file(), 'OpenSees executable is required')
    def test_kobe_custom_pga_with_unicode_output_and_visual_report(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)/'Kobe 自选强度'
            payload = self.run_short('run_kobe.py', output, '--gal', '620')
            self.assertEqual(len(payload['rows']), 5)
            self.assertEqual({r['status'] for r in payload['rows']}, {'completed'})
            self.assertTrue(all(abs(r['pga_gal']-620)<1e-8 for r in payload['rows']))
            self.assertTrue(all(abs(r['response_end_s']-0.04)<1e-6 for r in payload['rows']))
            for process in (output/'data/cases').rglob('process.json'):
                self.assertEqual(len(json.loads(process.read_text())['attempts']), 1)

    @unittest.skipUnless((PY.parents[1] / 'OpenSeesChuckv2.exe').is_file(), 'OpenSees executable is required')
    def test_batch_short_run_uses_three_records_at_one_pga(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            wave_dir = root/'motions'
            wave_dir.mkdir()
            for index in range(3):
                (wave_dir/f'motion_{index}.AT2').write_text('UNITS OF G\nNPTS=3, DT=0.01 SEC\n0 0.1 -0.05\n')
            payload = self.run_short('run_waves.py', root/'batch', '--wave-dir', str(wave_dir), '--gal', '420', '--braces', 'brb', 'bflp')
            self.assertEqual(len(payload['rows']), 6)
            self.assertTrue(all(abs(r['pga_gal']-420)<1e-8 for r in payload['rows']))
            self.assertEqual({r['wave'] for r in payload['rows']}, {'motion_0', 'motion_1', 'motion_2'})
            saved = {path: path.read_bytes() for path in (root/'batch/data/cases').rglob('process.json')}
            with patch('toolkit.runner.suites.run_solvers') as solver, \
                    patch('toolkit.runner.suites.render_report'), contextlib.redirect_stdout(io.StringIO()):
                code = main(SuiteSettings('waves'), [
                    '--wave-dir', str(wave_dir), '--gal', '420', '--braces', 'brb', 'bflp',
                    '--duration', '0.02', '--free-time', '0.02', '--output', str(root/'batch'),
                ])
            self.assertEqual(code, 0)
            solver.assert_not_called()
            state = json.loads((root/'batch/data/logs/run_state.json').read_text(encoding='utf-8'))
            self.assertTrue(all(row['reused'] for row in state['cases']))
            self.assertEqual(saved, {path: path.read_bytes() for path in saved})


def summary(output):
    with (output / 'wave_summary.csv').open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


class WavePlotEntryTest(unittest.TestCase):
    def test_default_entry_selects_only_kobe_from_another_working_directory(self):
        with tempfile.TemporaryDirectory(prefix='波形绘图_') as folder:
            output = Path(folder) / '图片'
            result = subprocess.run(
                [sys.executable, str(PY / 'plot_wave_time_history.py'),
                 '--output', str(output), '--no-open'],
                cwd=folder, capture_output=True, text=True, encoding='utf-8', timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            rows = summary(output)
            self.assertEqual([row['wave'] for row in rows], ['RSN1118_KOBE_TDO000.AT2'])
            self.assertTrue(Path(rows[0]['image']).is_file())
            self.assertIn('图片', result.stdout)

    def test_settings_select_multiple_records_and_normalize_each_to_target_pga(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, samples in [('a.AT2', '0 0.1 -0.05'), ('b.AT2', '0 -0.3 0.2'),
                                  ('unselected.AT2', '0 0.4 0')]:
                (root / name).write_text(f'UNITS OF G\nNPTS=3, DT=0.01 SEC\n{samples}\n')
            settings = WavePlotSettings(waves=('a.AT2', 'b.AT2'), wave_dir=root,
                                       gal=420, output=root / 'selected')
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(plot_waves(settings, []), 0)
            rows = summary(settings.output)
            self.assertEqual({row['wave'] for row in rows}, {'a.AT2', 'b.AT2'})
            for row in rows:
                self.assertAlmostEqual(float(row['pga_gal']), 420)
                self.assertAlmostEqual(float(row['pga_g']), 4200 / model_gravity())
                self.assertEqual(float(row['dt_s']), 0.01)
                self.assertGreater(Path(row['image']).stat().st_size, 1000)
            # Explicit --all includes the remaining record, while --original overrides gal.
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(plot_waves(settings, ['--all', '--original', '--output', str(root / 'all')]), 0)
            raw = {row['wave']: float(row['pga_g']) for row in summary(root / 'all')}
            self.assertEqual(raw, {'a.AT2': 0.1, 'b.AT2': 0.3, 'unselected.AT2': 0.4})

    def test_zero_record_cannot_be_scaled_and_missing_selection_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'zero.AT2').write_text('UNITS OF G\nNPTS=3, DT=0.01 SEC\n0 0 0\n')
            settings = WavePlotSettings(waves=('zero.AT2', 'missing.AT2'), wave_dir=root,
                                       gal=510, output=root / 'out')
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                self.assertEqual(plot_waves(settings, []), 1)
            self.assertIn('Cannot normalize a zero record', errors.getvalue())
            self.assertIn('missing.AT2', errors.getvalue())
            self.assertFalse(settings.output.exists())


if __name__ == '__main__':
    unittest.main()
