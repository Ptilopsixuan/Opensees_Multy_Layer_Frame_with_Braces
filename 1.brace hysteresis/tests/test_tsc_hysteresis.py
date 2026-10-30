"""Check TSC recentering, activation and surviving friction after PT fracture."""
from pathlib import Path
import csv
import subprocess
import tempfile
import unittest

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "1.brace hysteresis"
EXE = ROOT / "OpenSeesChuckv2.exe"


class TscHysteresisTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="tsc-hysteresis-")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.output = Path(cls.temporary.name)
        result = subprocess.run(
            [str(EXE), str(MODEL / "TCL/4.analysis.tcl"), "tsc", "700000", str(cls.output)],
            cwd=ROOT, capture_output=True, text=True, timeout=60)
        with (cls.output / "tsc/status.csv").open(newline="") as stream:
            status = {row["key"]: row["value"] for row in csv.DictReader(stream)}
        if result.returncode or status.get("status") != "completed":
            raise AssertionError(result.stdout + result.stderr)

    def test_full_cycles_return_to_origin_without_opposite_sign_force(self):
        case = self.output / "tsc"
        brace = np.genfromtxt(case / "brace_force_displacement.csv", delimiter=",", names=True)
        frame = np.genfromtxt(case / "global_force_displacement.csv", delimiter=",", names=True)
        deformation, force = brace["brace_deformation_mm"], brace["brace_force_N"]
        significant = (abs(deformation) > 1e-6) & (abs(force) > 1e-3)
        self.assertTrue(np.all(deformation[significant] * force[significant] >= 0))
        at_origin = abs(frame["control_disp_mm"]) < 1e-8
        self.assertGreaterEqual(np.count_nonzero(at_origin), 13)
        self.assertLess(np.max(abs(deformation[at_origin])), 1e-8)
        self.assertLess(np.max(abs(force[at_origin])), 1e-3)
        for drift in [.005, .01, .015, .02, .025, .03]:
            for sign in [-1, 1]:
                self.assertLess(np.min(abs(frame["control_disp_mm"] - sign * drift * 5490)), 1e-7)
        self.assertGreater(np.trapezoid(force, deformation), 0)

    def test_backbone_recentering_and_friction_after_fracture(self):
        # Impose displacement by an SP constraint, so a zero post-fracture
        # tangent does not make the test actuator's stiffness matrix singular.
        script = self.output / "component.tcl"
        script.write_text(r'''
set targetYieldForce 700000.0
source [lindex $argv 0]
# The frame's unattached brace endpoints are unused in this component fixture.
fix 301 1 1 1
fix 302 1 1 1
node 901 0 -1000
node 902 $braceLength -1000
fix 901 1 1 1
fix 902 0 1 1
element truss 99001 901 902 1.0 30010
timeSeries Linear 99001
pattern Plain 99001 99001 {sp 902 1 1.0}
constraints Transformation
numberer RCM
system BandGeneral
test NormDispIncr 1e-10 50 0
algorithm Newton
integrator LoadControl 0.25
analysis Static
set response [open [lindex $argv 1] w]
puts $response "stage,strain,force_N,k1,k2,Fy,Ffri,ey"
set imposedDisplacement 0.0
proc advance {stage strain} {
    global braceLength response k1 k2 targetYieldForce Ffri eyS imposedDisplacement
    set target [expr {$strain*$braceLength}]
    # Track imposed time in Tcl instead of relying on formatted getTime output.
    while {abs($target-$imposedDisplacement) > 1e-9} {
        set increment [expr {max(-0.25,min(0.25,$target-$imposedDisplacement))}]
        integrator LoadControl $increment
        if {[analyze 1] != 0} {error "TSC component failed at $stage"}
        set imposedDisplacement [expr {$imposedDisplacement+$increment}]
    }
    puts $response "$stage,[expr {[nodeDisp 902 1]/$braceLength}],[lindex [eleResponse 99001 axialForce] 0],$k1,$k2,$targetYieldForce,$Ffri,$eyS"
}
advance elastic [expr {0.5*$eyS}]
advance positive_peak 0.01
advance positive_unload 0.005
advance first_origin 0
advance negative_peak -0.01
advance negative_unload -0.005
advance second_origin 0
advance fracture [expr {1.01*$eFracture}]
advance reverse_after_fracture 0.005
advance reload_after_fracture 0.01
close $response
puts "PASS TSC component history"
wipe
exit 0
''', encoding="utf-8")
        path = self.output / "component.csv"
        result = subprocess.run([str(EXE), str(script), str(MODEL / "TCL/2.tsc.tcl"), str(path)],
                                cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS TSC component history", result.stdout + result.stderr)
        with path.open(newline="") as stream:
            rows = {row["stage"]: row for row in csv.DictReader(stream)}
        def value(stage, field):
            return float(rows[stage][field])
        Fy, k2, ey = (value("elastic", field) for field in ["Fy", "k2", "ey"])
        friction = value("elastic", "Ffri")
        self.assertAlmostEqual(value("elastic", "force_N"), .5 * Fy, delta=1e-4)
        for stage, strain in [("positive_peak", .01), ("negative_peak", -.01)]:
            expected = np.sign(strain) * (Fy + k2 * (abs(strain) - ey))
            self.assertAlmostEqual(value(stage, "force_N"), expected, delta=1e-3)
        for stage, strain in [("positive_unload", .005), ("negative_unload", -.005)]:
            expected = np.sign(strain) * (Fy - 2 * friction + k2 * (abs(strain) - ey))
            self.assertAlmostEqual(value(stage, "force_N"), expected, delta=1e-3)
        for stage in ["first_origin", "second_origin"]:
            self.assertAlmostEqual(value(stage, "force_N"), 0, delta=1e-4)
        for stage, sign in [("fracture", 1), ("reverse_after_fracture", -1), ("reload_after_fracture", 1)]:
            self.assertAlmostEqual(value(stage, "force_N"), sign * friction, delta=1e-3)


if __name__ == "__main__":
    unittest.main()
