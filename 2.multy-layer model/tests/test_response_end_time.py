"""Distinguish the bundled solver's clock rounding from an incomplete record."""
import csv
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "PY"))
from results import summarize


class ResponseEndTimeTest(unittest.TestCase):
    def make_case(self, directory, end):
        case = Path(directory)
        (case / "floors.csv").write_text("story,height_mm\n1,4000\n", encoding="utf-8")
        (case / "status.csv").write_text(
            "key,value\nstatus,completed\nrecord_end_s,0.5\ntarget_time_s,1.0\n", encoding="utf-8")
        np.savetxt(case / "floor_disp.out", [[0, 0], [0.5, 10], [end, 2]])
        return case

    def test_accepts_submicrosecond_clock_rounding(self):
        with tempfile.TemporaryDirectory() as directory:
            case = self.make_case(directory, 1 - 2.97e-7)
            summarize(case)
            with (case / "drift_summary.csv").open(newline="") as stream:
                row = next(csv.DictReader(stream))
            self.assertAlmostEqual(float(row["max_abs_drift"]), 10 / 4000)
            self.assertAlmostEqual(float(row["signed_residual_drift"]), 6 / 4000)

    def test_rejects_a_truncated_response(self):
        with tempfile.TemporaryDirectory() as directory:
            case = self.make_case(directory, 1 - 1e-4)
            with self.assertRaisesRegex(ValueError, "does not reach"):
                summarize(case)
            self.assertFalse((case / "drift_summary.csv").exists())


if __name__ == "__main__":
    unittest.main()
