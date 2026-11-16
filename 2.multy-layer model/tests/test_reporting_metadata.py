"""停止工况的旧输入元数据不能使整批报告中断，也不需要重算时程。"""
import contextlib
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

PY = Path(__file__).resolve().parents[1] / 'PY'
sys.path.insert(0, str(PY))
from toolkit.reporting.figures import read_response
from toolkit.reporting.render import write_report
from toolkit.runner.case import make_case, write_case_inputs
from toolkit.runner.suites import SuiteSettings, build_plan, main


class StoppedMetadataTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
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

    def test_report_reads_actual_input_from_solver_status_without_changing_raw_data(self):
        original = {path: path.read_bytes() for path in self.case.iterdir()}
        response = read_response(self.item)
        self.assertAlmostEqual(response['inputs']['pga_gal'], 245.4)
        self.assertEqual(response['inputs']['gravity_acceleration_mm_s2'], 9816)
        self.assertFalse(response['complete'])
        self.assertEqual(original, {path: path.read_bytes() for path in self.case.iterdir()})

    def test_legacy_stopped_case_generates_html_and_stays_out_of_residual_and_mean(self):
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


if __name__ == '__main__':
    unittest.main()
