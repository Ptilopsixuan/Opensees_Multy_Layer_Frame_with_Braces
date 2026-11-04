"""Check native process recovery without accepting or joining truncated histories."""
import argparse
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

PY_DIR = Path(__file__).resolve().parents[1] / "PY"
sys.path.insert(0, str(PY_DIR))
from runner.case import finish_case, make_case, read_status, write_case_inputs
from runner import solver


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

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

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
        with tempfile.TemporaryDirectory() as temporary:
            case, commands = self.exercise(Path(temporary), [0xC0000005, 0])
            self.assertEqual(len(commands), 2)
            self.assertEqual(commands[0], commands[1])
            self.assertEqual((case / "failed_attempt_01" / "floor_disp.out").read_text(), "partial")
            self.assertEqual((case / "floor_disp.out").read_text(), "fresh")
            process = json.loads((case / "process.json").read_text())
            self.assertEqual([item["return_code"] for item in process["attempts"]], [0xC0000005, 0])
            self.assertEqual(read_status(case)["status"], "built")

    def test_repeated_crash_stops_at_retry_limit_and_remains_failed(self):
        with tempfile.TemporaryDirectory() as temporary:
            case, commands = self.exercise(Path(temporary), [0xC0000005, 0xC0000005])
            self.assertEqual(len(commands), 2)
            self.assertEqual(read_status(case)["status"], "failed")

    def test_interruption_terminates_the_active_solver(self):
        with tempfile.TemporaryDirectory() as temporary:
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
