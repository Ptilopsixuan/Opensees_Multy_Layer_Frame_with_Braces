"""Check per-story columns, installed-axis projection and all-story plot outputs."""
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

from ploter.plot_brace_hysteresis import plot_brace_hysteresis
from runner.plotting import plot_stopped_hysteresis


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

    def test_all_nine_stories_and_reference_story_use_correct_columns(self):
        plot_brace_hysteresis(self.case, reference_story=9)
        folder = self.case / "hysteresis"
        for story in range(1, 10):
            self.assertTrue((folder / f"brace_hysteresis_story_{story}.png").is_file())
            self.assertTrue((folder / f"bflp_combined_hysteresis_story_{story}.png").is_file())
        self.assertTrue((self.case / "brace_hysteresis_all_stories.png").is_file())
        self.assertTrue((self.case / "bflp_combined_hysteresis_all_stories.png").is_file())
        self.assertEqual((self.case / "brace_hysteresis.png").read_bytes(),
                         (folder / "brace_hysteresis_story_9.png").read_bytes())
        combined = np.loadtxt(self.case / "bflp_combined_hysteresis.csv", delimiter=",", skiprows=1)
        np.testing.assert_allclose(combined[:, 0], self.time)
        np.testing.assert_allclose(combined[:, 1], self.cycle*9*5)
        np.testing.assert_allclose(combined[:, 2], self.cycle*9*1200)

    def test_explicit_story_keeps_single_story_mode(self):
        plot_brace_hysteresis(self.case, story=4, x_axis="brace_strain")
        folder = self.case / "hysteresis"
        self.assertEqual(len(list(folder.glob("*.png"))), 2)
        self.assertTrue((folder / "brace_hysteresis_story_4.png").is_file())
        self.assertFalse((self.case / "brace_hysteresis_all_stories.png").exists())
        combined = np.loadtxt(self.case / "bflp_combined_hysteresis.csv", delimiter=",", skiprows=1)
        np.testing.assert_allclose(combined[:, 2], self.cycle*4*1200)
        with self.assertRaisesRegex(ValueError, "outside"):
            plot_brace_hysteresis(self.case, story=10)

    def test_compact_overviews_are_separate_and_preserve_raw_data(self):
        output = self.case.parents[1] / "brace_figures" / "bflp"
        before = {p.name: p.read_bytes() for p in self.case.iterdir() if p.is_file()}
        plot_brace_hysteresis(self.case, output=output, overview_only=True)
        self.assertEqual({p.name for p in output.iterdir()}, {
            "motion_brace_hysteresis_all_stories.png",
            "motion_bflp_combined_hysteresis_all_stories.png",
        })
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.case.iterdir() if p.is_file()})
        self.assertFalse((self.case / "hysteresis").exists())
        with self.assertRaisesRegex(ValueError, "requires all stories"):
            plot_brace_hysteresis(self.case, story=1, output=output, overview_only=True)

    def test_missing_brace_column_is_rejected_before_drawing(self):
        np.savetxt(self.case / "brace_force.out", self.force[:, :-1])
        with self.assertRaisesRegex(ValueError, "columns"):
            plot_brace_hysteresis(self.case)
        self.assertFalse((self.case / "hysteresis").exists())

    def test_stopped_case_keeps_nine_stories_and_labels_every_figure(self):
        (self.case / "status.csv").write_text(
            "key,value\nstatus,running\nstatus,failed\nmessage,Drift limit exceeded\n",
            encoding="utf-8")
        (self.case / "input.json").write_text('{"target_pga_gal": 510}', encoding="utf-8")
        raw = {p: p.read_bytes() for p in self.case.glob("*.out")}
        titles = []
        savefig = Figure.savefig

        def save_with_title(figure, *args, **kwargs):
            titles.append(figure._suptitle.get_text())
            return savefig(figure, *args, **kwargs)

        outcomes = [{"status": "failed", "case_directory": str(self.case)},
                    {"status": "completed", "case_directory": str(self.case / "unused")}]
        with patch.object(Figure, "savefig", save_with_title):
            self.assertEqual(plot_stopped_hysteresis(outcomes), [])
        self.assertEqual(len(titles), 20)
        self.assertTrue(all("INCOMPLETE" in title and "4.000 s" in title and "510 gal" in title
                            for title in titles))
        self.assertEqual(len(list((self.case / "hysteresis").glob("*.png"))), 18)
        self.assertEqual(raw, {p: p.read_bytes() for p in raw})
        self.assertFalse((self.case / "drift_summary.csv").exists())


if __name__ == "__main__":
    unittest.main()
