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
from toolkit.reporting.statistics import export_periods, story_statistics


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

    def test_missing_floor_and_nonfinite_values_are_rejected(self):
        with self.assertRaisesRegex(ValueError, '楼层数据缺失'):
            story_statistics(self.context, self.profiles[:-1], self.rows)
        self.profiles[0]['peak_drift_percent'] = float('nan')
        with self.assertRaisesRegex(ValueError, '有限数'):
            story_statistics(self.context, self.profiles, self.rows)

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

    def test_completed_subset_still_rejects_duplicate_cases_and_missing_floors(self):
        with self.assertRaisesRegex(ValueError, '重复或未知波名'):
            story_statistics(self.context, self.profiles, self.rows + [self.rows[0]], require_full_group=False)
        with self.assertRaisesRegex(ValueError, '楼层数据缺失'):
            story_statistics(self.context, self.profiles[:-1], self.rows, require_full_group=False)

    def test_period_text_uses_gravity_loaded_first_mode_and_reports_variation(self):
        with tempfile.TemporaryDirectory() as folder:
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
            text = (output / '01_结构响应/五种支撑框架一阶周期.txt').read_text(encoding='utf-8')
            self.assertIn('T1 = 2.1000000000 s', text)
            self.assertIn('范围 2.0000000000 ~ 2.2000000000', text)
            self.assertEqual({p['stage'] for p in summary}, {'initial', 'after_gravity'})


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
