"""Daily entry points: arbitrary wave counts, report-only safety and real short runs."""
import contextlib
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
from runner.suites import SuiteSettings, build_plan, discover_waves, main
from reporting.dashboard import write_dashboard


def report_payload(output):
    text = (output / '查看结果.html').read_text(encoding='utf-8')
    match = re.search(r'<script type="application/json" id="report-data">(.*?)</script>', text, re.S)
    return json.loads(match[1])


class DailySuitesTest(unittest.TestCase):
    def test_kobe_defaults_are_three_by_five(self):
        _, plan, output = build_plan(SuiteSettings('kobe'), [])
        self.assertEqual([g.gal for g in plan.groups], [110, 300, 510])
        self.assertEqual(len(plan.waves)*len(plan.groups)*len(plan.args.braces), 15)
        self.assertEqual(plan.waves[0].name, 'RSN1118_KOBE_TDO000.AT2')
        self.assertEqual(output.name, '01_Kobe三水准')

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

    def test_report_only_never_starts_opensees_for_missing_results(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            wave = root/'missing_case.AT2'
            wave.write_text('UNITS OF G\nNPTS=3, DT=0.01 SEC\n0 0.1 0\n')
            with patch('runner.suites.run_solvers') as solver, patch('runner.suites.render_report'), \
                    contextlib.redirect_stdout(io.StringIO()):
                code = main(SuiteSettings('waves'), ['--waves', str(wave), '--braces', 'brb',
                                                    '--output', str(root/'out'), '--report-only'])
            self.assertEqual(code, 1)
            solver.assert_not_called()
            self.assertFalse((root/'out/data/cases/510gal/brb/missing_case/accel_g.txt').exists())

    def test_report_only_excludes_existing_results_that_fail_input_checks(self):
        from reporting.figures import read_response
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            wave = root/'motion.AT2'
            wave.write_text('UNITS OF G\nNPTS=3, DT=0.01 SEC\n0 0.1 0\n')
            case = root/'out/data/cases/510gal/brb/motion'
            case.mkdir(parents=True)
            # An existing raw history alone must not become evidence for this run.
            (case/'floor_disp.out').write_text('0 0 0\n0.01 1 2\n')
            with patch('runner.suites.run_solvers') as solver, patch('runner.suites.render_report') as render, \
                    contextlib.redirect_stdout(io.StringIO()):
                code = main(SuiteSettings('waves'), ['--waves', str(wave), '--braces', 'brb',
                                                    '--output', str(root/'out'), '--report-only'])
            self.assertEqual(code, 1)
            solver.assert_not_called()
            outcome = render.call_args.args[2][0]
            self.assertFalse(outcome['reportable'])
            with self.assertRaisesRegex(ValueError, '没有可核对'):
                read_response(outcome)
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
                                 '--free-time', '0.02', '--duration', '0.02', *args],
                                cwd=output.parent, capture_output=True, text=True, encoding='utf-8', timeout=150)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        payload = report_payload(output)
        self.assertTrue(all((output/a['src']).is_file() for a in payload['assets']))
        self.assertFalse(list((output/'data/cases').rglob('*.png')))
        return payload

    def test_kobe_short_run_builds_all_fifteen_cases_and_visual_report(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = self.run_short('run_kobe.py', Path(folder)/'kobe')
            self.assertEqual(len(payload['rows']), 15)
            self.assertEqual({r['status'] for r in payload['rows']}, {'completed'})
            self.assertEqual({round(r['pga_gal']) for r in payload['rows']}, {110, 300, 510})
            self.assertTrue(all(abs(r['response_end_s']-0.04)<1e-6 for r in payload['rows']))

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


if __name__ == '__main__':
    unittest.main()
