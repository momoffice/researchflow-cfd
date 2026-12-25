"""R14. Public benchmark values and analytic exercise cases only."""
import json
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/researchflow-cfd/scripts"))
from rfgci import estimate

H = (1, 2, 4)
F = (11, 14, 26)  # exercise: f(h) = 10 + h²


class ReferenceCases(unittest.TestCase):
    def test_nasa_inlet(self):
        # https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html
        # Compare the worked example, not its single-precision Fortran listing.
        out = estimate(H, [.97050, .96854, .96178])
        self.assertTrue(out["eligible"])
        self.assertAlmostEqual(out["p"], 1.786170, delta=5e-7)
        self.assertAlmostEqual(out["extrapolated"], .97130, delta=5e-6)
        self.assertAlmostEqual(out["gci_fine_pct"], .103083, delta=5e-7)
        self.assertAlmostEqual(out["gci_medium_pct"], .356249, delta=5e-7)

    def test_celik_unequal(self):
        # Celik et al., doi:10.1115/1.2960953, Table 1. Use the 2D cell
        # counts to recover r32 = 4/3 rather than truncating it to 1.333.
        h = [n**(-.5) for n in (18000, 8000, 4500)]
        out = estimate(h, [6.063, 5.972, 5.863])
        self.assertAlmostEqual(out["p"], 1.53, delta=.005)
        self.assertAlmostEqual(out["extrapolated"], 6.1685, delta=.00005)
        self.assertAlmostEqual(out["ea_fine_pct"], 1.5, delta=.05)
        self.assertAlmostEqual(out["eext_fine_pct"], 1.7, delta=.05)
        self.assertAlmostEqual(out["gci_fine_pct"], 2.2, delta=.05)

    def test_celik_sublinear(self):
        h = [n**(-.5) for n in (18000, 4500, 980)]
        out = estimate(h, [10.788, 10.725, 10.605])
        self.assertAlmostEqual(out["p"], .75, delta=.005)
        self.assertAlmostEqual(out["extrapolated"], 10.8801, delta=.00005)
        self.assertAlmostEqual(out["gci_fine_pct"], 1.1, delta=.05)

    def test_celik_oscillatory_withheld(self):
        h = [n**(-.5) for n in (18000, 4500, 980)]
        self.assertEqual(estimate(h, [6.0042, 5.9624, 6.0909])["code"], "oscillatory")


class PowerLaws(unittest.TestCase):
    def test_quadratic(self):
        out = estimate(H, F, uncertainty=[0, 0, 0])
        self.assertTrue(out["eligible"])
        self.assertEqual(out["warnings"], [])
        self.assertEqual(out["asymptotic_range"], "not_verified")
        self.assertEqual(out["safety_factor"], 1.25)
        self.assertAlmostEqual(out["p"], 2)
        self.assertAlmostEqual(out["extrapolated"], 10)
        self.assertAlmostEqual(out["gci_fine_abs"], 1.25)
        self.assertAlmostEqual(out["gci_medium_abs"], 5)
        self.assertAlmostEqual(out["gci_fine_pct"], 125/11)
        self.assertAlmostEqual(out["gci_medium_pct"], 500/14)
        self.assertAlmostEqual(out["eext_fine_pct"], 10)
        self.assertAlmostEqual(out["ea_fine_pct"], 300/11)
        json.dumps(out, allow_nan=False)

    def test_manufactured_solutions(self):
        # Direct evaluation of f0 + C h**p supplies independent exact values.
        for h in ((1, 1.2, 2.4), (.1, .35, .49), (1, 1.5, 2.25), (1, 2, 2.2)):
            for order in (.25, .75, 1, 1.6, 2, 3, 4, 6):
                for sign in (-1, 1):
                    with self.subTest(h=h, p=order, sign=sign):
                        values = [3.7 + sign * t**order for t in h]
                        out = estimate(h, values)
                        self.assertTrue(out["eligible"])
                        self.assertAlmostEqual(out["p"], order, delta=1e-7)
                        self.assertAlmostEqual(out["extrapolated"], 3.7, delta=1e-8)
                        for i, name in enumerate(("fine", "medium")):
                            exact = 125 * h[i]**order / abs(values[i])
                            self.assertAlmostEqual(out[f"gci_{name}_pct"], exact, delta=1e-7)

    def test_normalization_uses_absolute_values(self):
        out = estimate(H, [-x for x in F])
        self.assertAlmostEqual(out["extrapolated"], -10)
        self.assertAlmostEqual(out["gci_fine_pct"], 125/11)
        self.assertAlmostEqual(out["gci_medium_pct"], 500/14)

    def test_smaller_coarse_gap_can_have_positive_order(self):
        out = estimate((1, 4, 5), (101, 116, 125))
        self.assertAlmostEqual(out["p"], 2)
        self.assertAlmostEqual(out["extrapolated"], 100)

    def test_scale_invariance(self):
        for scale in (1e-260, 1e-160, .01, 1e60, 1e245):
            out = estimate([x*scale for x in H], [x*scale for x in F])
            self.assertAlmostEqual(out["extrapolated"]/scale, 10)
            self.assertAlmostEqual(out["gci_fine_pct"], 125/11)
            self.assertAlmostEqual(out["p"], 2)

    def test_zero_extrapolated_error_denominator(self):
        out = estimate(H, [1, 4, 16])
        self.assertAlmostEqual(out["extrapolated"], 0)
        self.assertIsNone(out["eext_fine_pct"])
        self.assertAlmostEqual(out["gci_fine_pct"], 125)
        json.dumps(out, allow_nan=False)

    def test_unsupplied_uncertainty(self):
        self.assertTrue(estimate(H, F)["warnings"])

    def test_small_resolved_noise(self):
        out = estimate(H, F, uncertainty=(.01, .02, .01))
        self.assertTrue(out["eligible"])
        self.assertAlmostEqual(out["p"], 2)

    def test_low_ratio_warning(self):
        out = estimate([1, 1.1, 2.2], [11, 11.21, 14.84], uncertainty=(0, 0, 0))
        self.assertTrue(out["eligible"])
        self.assertTrue(out["warnings"])

    def test_unusual_order_warning(self):
        out = estimate(H, [10+x**5 for x in H], uncertainty=(0, 0, 0))
        self.assertAlmostEqual(out["p"], 5)
        self.assertTrue(out["warnings"])


class Withheld(unittest.TestCase):
    def check(self, code, values, h=H, **opts):
        out = estimate(h, values, **opts)
        self.assertFalse(out["eligible"])
        self.assertEqual(out["code"], code)
        self.assertTrue(out["reason"])
        for key in ("p", "extrapolated", "gci_fine_pct", "gci_medium_pct", "gci_fine_abs"):
            self.assertIsNone(out[key])
        json.dumps(out, allow_nan=False)

    def test_zero(self):
        self.check("zero_reference", [0, 1, 5])

    def test_zero_medium(self):
        self.check("zero_reference", [-1, 0, 4])

    def test_near_zero(self):
        self.check("zero_reference", [1e-5, 1, 5], zero_tol=.001)

    def test_zero_within_uncertainty(self):
        self.check("zero_reference", [.1, 1, 5], uncertainty=(.1, 0, 0))

    def test_flat(self):
        for values in ((1, 1, 1), (1, 1, 3), (1, 3, 3), (0, 0, 0)):
            self.check("flat", values)

    def test_roundoff(self):
        self.check("flat", [1, math.nextafter(1, 2), 1.01])

    def test_noise(self):
        self.check("unresolved_difference", F, uncertainty=(1, 2, 1))

    def test_ambiguous_order(self):
        self.check("uncertain_order", [1, 2, 3.2], uncertainty=(.1, .1, .1))

    def test_oscillation(self):
        self.check("oscillatory", [1, 2, -3])

    def test_zero_order(self):
        self.check("no_positive_root", [1, 2, 3])

    def test_no_positive_root_despite_increasing_differences(self):
        self.check("no_positive_root", [1, 2, 4], h=(1, 1.25, 5))

    def test_divergence(self):
        self.check("no_positive_root", [10, 5, 4])

    def test_implausible_order(self):
        self.check("high_order", [1, 2, 514])

    def test_small_order(self):
        self.check("small_order", [1, 2, 3.0000001])

    def test_weak_refinement(self):
        self.check("weak_refinement", F, h=(1, 2, 2.1))

    def test_difference_overflow(self):
        self.check("numeric_range", [-1e308, 1e308, 1.1e308])

    def test_external_scale_extreme(self):
        self.check("numeric_range", F, h=[1e-305, 1, 2])


class InvalidInputs(unittest.TestCase):
    def test_wrong_length(self):
        for arg in ([], [1, 2], [1, 2, 3, 4], None):
            with self.assertRaises(ValueError):
                estimate(arg, F)
            with self.assertRaises(ValueError):
                estimate(H, arg)

    def test_bad_scales(self):
        for h in ((1, 2, 2), (3, 2, 1), (0, 1, 2), (-1, 2, 4), (1e-310, 1, 2)):
            with self.assertRaises(ValueError):
                estimate(h, F)

    def test_invalid_values(self):
        for arg in (math.nan, math.inf, -math.inf, "1", False, 10**500):
            with self.assertRaises(ValueError):
                estimate(H, [arg, 2, 3])

    def test_invalid_uncertainty(self):
        for u in ((1, -1, 0), (.3, .4), (math.inf, 1, 0)):
            with self.assertRaises(ValueError):
                estimate(H, F, uncertainty=u)

    def test_invalid_zero_threshold(self):
        for tol in (-1, math.inf, True):
            with self.assertRaises(ValueError):
                estimate(H, F, zero_tol=tol)


if __name__ == "__main__":
    unittest.main()
