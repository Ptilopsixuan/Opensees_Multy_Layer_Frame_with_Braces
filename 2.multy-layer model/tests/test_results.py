"""结果关键检查：九层滞回数据、停止标注、原始数据保护和时程终点。"""
import csv
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from matplotlib.figure import Figure
import numpy as np

PY_DIR = Path(__file__).resolve().parents[1] / "PY"
sys.path.insert(0, str(PY_DIR))

from toolkit.ploter.plot_brace_hysteresis import plot_brace_hysteresis
from toolkit.results import summarize


class AllStoryHysteresisTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="frame_hysteresis_")
        self.addCleanup(temporary.cleanup)
        self.case = Path(temporary.name) / "bflp" / "motion"
        self.case.mkdir(parents=True)
        self.time = np.arange(5, dtype=float)
        self.cycle = np.array([0, 1, -1, 0.5, 0])
        (self.case / "floors.csv").write_text(
            "story,height_mm\n" + "".join(f"{s},3000\n" for s in range(1, 10)), encoding="utf-8")
        (self.case / "numbering.csv").write_text("category,tag,details\n", encoding="utf-8")
        force, deformation = [self.time], [self.time]
        with (self.case / "brace_info.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["element", "story", "length_mm", "cos_x", "node_i", "node_j"])
            for story in range(1, 10):
                for direction, cosine, scale in [(0, 0.8, 1000), (1, -0.8, -500)]:
                    writer.writerow([story*100+direction, story, 1000, cosine, 1, 2])
                    force.append(self.cycle*story*scale)
                    deformation.append(self.cycle*story*scale/1000)
        self.force = np.column_stack(force)
        np.savetxt(self.case / "brace_force.out", self.force)
        np.savetxt(self.case / "brace_deformation.out", np.column_stack(deformation))
        displacement = np.cumsum(self.cycle[:, None]*np.arange(1, 10)*5, axis=1)
        np.savetxt(self.case / "floor_disp.out", np.column_stack((self.time, displacement)))


    def test_overviews_project_all_stories_label_stopped_cases_and_preserve_raw_data(self):
        output = self.case.parents[1] / "figures"
        (self.case / "status.csv").write_text("key,value\nstatus,failed\n", encoding="utf-8")
        (self.case / "input.json").write_text('{"target_pga_gal": 510}', encoding="utf-8")
        raw = {path: path.read_bytes() for path in self.case.iterdir()}
        savefig = Figure.savefig
        titles = []

        def check_and_save(figure, path, **kwargs):
            titles.append(figure._suptitle.get_text())
            self.assertEqual(len(figure.axes), 9)
            combined = "combined" in path.name
            for story, ax in enumerate(figure.axes, 1):
                self.assertEqual(len(ax.lines), 1 if combined else 2)
                for line, factor in zip(ax.lines, [1.2] if combined else [1, -0.5]):
                    np.testing.assert_allclose(line.get_xdata(), self.cycle*story*5/3000*100)
                    np.testing.assert_allclose(line.get_ydata(), self.cycle*story*factor)
            return savefig(figure, path, **kwargs)

        with patch.object(Figure, "savefig", check_and_save):
            plot_brace_hysteresis(self.case, output=output, overview_only=True)
        self.assertEqual({path.name for path in output.iterdir()}, {
            "motion_brace_hysteresis_all_stories.png",
            "motion_bflp_combined_hysteresis_all_stories.png",
        })
        self.assertEqual(len(titles), 2)
        self.assertTrue(all("INCOMPLETE" in title and "4.000 s" in title and "510 gal" in title
                            for title in titles))
        self.assertEqual(raw, {path: path.read_bytes() for path in self.case.iterdir()})
        self.assertFalse((self.case / "hysteresis").exists())

    def test_missing_brace_column_is_rejected_before_drawing(self):
        np.savetxt(self.case / "brace_force.out", self.force[:, :-1])
        with self.assertRaisesRegex(ValueError, "columns"):
            plot_brace_hysteresis(self.case)
        self.assertFalse((self.case / "hysteresis").exists())


class ResponseEndTimeTest(unittest.TestCase):
    def make_case(self, directory, end):
        case = Path(directory)
        (case / "floors.csv").write_text("story,height_mm\n1,4000\n", encoding="utf-8")
        (case / "status.csv").write_text(
            "key,value\nstatus,completed\nrecord_end_s,0.5\ntarget_time_s,1.0\n", encoding="utf-8")
        np.savetxt(case / "floor_disp.out", [[0, 0], [0.5, 10], [end, 2]])
        return case

    def test_clock_rounding_is_accepted_but_truncated_history_is_rejected(self):
        for error in (2.97e-7, 1e-4):
            with self.subTest(error=error), tempfile.TemporaryDirectory() as directory:
                case = self.make_case(directory, 1 - error)
                if error < 1e-6:
                    summarize(case)
                    with (case / "drift_summary.csv").open(newline="") as stream:
                        row = next(csv.DictReader(stream))
                    self.assertAlmostEqual(float(row["max_abs_drift"]), 10 / 4000)
                    self.assertAlmostEqual(float(row["signed_residual_drift"]), 6 / 4000)
                else:
                    with self.assertRaisesRegex(ValueError, "does not reach"):
                        summarize(case)
                    self.assertFalse((case / "drift_summary.csv").exists())


if __name__ == "__main__":
    unittest.main()
