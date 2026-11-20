"""PEER inputs retain H1 selection and per-record scale through solving and reuse."""
import contextlib
import csv
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

PY = Path(__file__).resolve().parents[1] / 'PY'
sys.path.insert(0, str(PY))
from toolkit.peer import load_suite, read_exported_spectra
from toolkit.runner.suites import SuiteSettings, build_plan
from toolkit.runner.case import make_case
from toolkit.reporting.render import plot_profiles


def fixture(root):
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
    def test_peer_entry_forwards_options_and_supports_saved_statistics(self):
        peer_entry = PY.parents[1] / '4.peer'
        with patch.object(sys, 'path', [str(peer_entry), *sys.path]):
            import run_peer_model
        with patch('toolkit.runner.suites.main', return_value=0) as suite, \
                patch.object(run_peer_model, 'read_h1_waves', return_value=[object()]), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(run_peer_model.main(['--report-only', '--jobs', '2']), 0)
        settings, arguments = suite.call_args.args
        self.assertIsNotNone(settings.peer_csv)
        self.assertIn('--report-only', arguments)
        self.assertEqual(arguments[-2:], ['--jobs', '2'])
        with patch('toolkit.reporting.statistics.refresh_statistics', return_value=0) as refresh, \
                patch.object(run_peer_model, 'read_h1_waves') as read, \
                patch('toolkit.runner.suites.main') as suite:
            self.assertEqual(run_peer_model.main(['--statistics-only', '--output', 'saved']), 0)
        refresh.assert_called_once_with(Path('saved'))
        read.assert_not_called()
        suite.assert_not_called()

    def test_final_coefficients_and_exact_h1_survive_case_preparation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = fixture(root)
            options, plan, output = build_plan(SuiteSettings('waves', peer_csv=path, wave_dir=root), [])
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
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = fixture(root)
            original = root/'RSN1_A.01.AT2'
            original.unlink()
            with self.assertRaisesRegex(ValueError, '缺少'):
                load_suite(path, root)
            fixture(root)
            (root/'sub').mkdir()
            (root/'sub/RSN1_A.01.AT2').write_text('different')
            with self.assertRaisesRegex(ValueError, '同名'):
                load_suite(path, root)

    def test_explicit_scaling_modes_cannot_be_combined(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for argv in (['--peer-csv', 'a.csv', '--gal', '510'],
                         ['--peer-csv=a.csv', '--gal=510']):
                with self.assertRaises(SystemExit):
                    build_plan(SuiteSettings('waves'), argv)

    def test_peer_mean_uses_all_record_pgas_and_excludes_incomplete_braces(self):
        context = dict(mode='peer', levels=[None], waves=['one', 'two'], braces=['brb', 'bflp'])
        rows = [dict(pga_gal=400, brace='brb', status='completed'),
                dict(pga_gal=650, brace='brb', status='completed'),
                dict(pga_gal=400, brace='bflp', status='completed'),
                dict(pga_gal=650, brace='bflp', status='stopped')]
        profiles = [dict(pga_gal=None, brace='brb', story=1, status='completed',
                         peak_drift_percent=peak, residual_drift_percent=.1) for peak in (1, 3)]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'01_结构响应').mkdir()
            averages, image = plot_profiles(root, context, profiles, rows)
            self.assertEqual(len(averages), 1)
            self.assertEqual(averages[0]['mean_peak_drift_percent'], 2)
            self.assertTrue(image.is_file())


if __name__ == '__main__':
    unittest.main()
