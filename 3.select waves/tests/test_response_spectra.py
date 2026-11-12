"""Check code coefficients and absolute acceleration against an independent SDOF solver."""
from pathlib import Path
import sys
import unittest

import numpy as np
from scipy.signal import lsim

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"PY"))
from plot_selected_spectra import code_spectrum, response_spectrum


class ResponseSpectrumTest(unittest.TestCase):
    def test_code_branches_and_damping_correction(self):
        periods = np.array([0, 0.1, 0.4, 2, 6])
        alpha = 0.24
        expected = alpha*np.array([0.45, 1, 1, 0.2**0.9, 0.2**0.9-0.02*4])
        np.testing.assert_allclose(code_spectrum(periods, alpha, 0.4, 0.05), expected)
        self.assertAlmostEqual(code_spectrum(np.array([0.2]), alpha, 0.4, 0.03)[0], 0.2775)
        with self.assertRaises(ValueError):
            code_spectrum(np.array([6.1]), alpha, 0.4)

    def test_exact_piecewise_linear_response_matches_scipy_state_space(self):
        dt, damping = 0.002, 0.03
        time = np.arange(2001)*dt
        acceleration = 0.07*np.cos(2*np.pi*1.3*time)*np.cos(np.pi*time/8)**2
        periods = np.array([0.12, 0.4, 1, 2.5])
        sa, psa = response_spectrum(acceleration, dt, periods, damping)
        count = len(acceleration)+int(np.ceil(2*periods.max()/dt))
        extended = np.pad(acceleration, (0, count-len(acceleration)))
        reference_time = np.arange(count)*dt
        for i, period in enumerate(periods):
            w = 2*np.pi/period
            system = ([[0, 1], [-w*w, -2*damping*w]], [[0], [-1]],
                      [[-w*w, -2*damping*w]], [[0]])
            _, absolute, state = lsim(system, extended, reference_time, interp=True)
            self.assertAlmostEqual(sa[i], np.max(np.abs(absolute)), places=8)
            self.assertAlmostEqual(psa[i], w*w*np.max(np.abs(state[:, 0])), places=8)

    def test_rigid_limit_zero_input_and_linearity(self):
        periods = np.array([0, 0.2, 1])
        acceleration = np.sin(np.arange(500)*0.1)*0.05
        sa, psa = response_spectrum(acceleration, 0.01, periods)
        self.assertEqual(sa[0], np.max(np.abs(acceleration)))
        scaled = response_spectrum(acceleration*2, 0.01, periods)
        np.testing.assert_allclose(scaled[0], sa*2)
        np.testing.assert_allclose(scaled[1], psa*2)
        zero = response_spectrum(np.zeros(50), 0.01, periods)
        np.testing.assert_array_equal(zero[0], np.zeros(3))

    def test_invalid_record_and_periods_are_rejected(self):
        for acceleration, dt, periods in [([0, np.nan], 0.01, [1]),
                                          ([0, 1], 0, [1]),
                                          ([0, 1], 0.01, [-1])]:
            with self.assertRaises(ValueError):
                response_spectrum(acceleration, dt, periods)


if __name__ == "__main__":
    unittest.main()
