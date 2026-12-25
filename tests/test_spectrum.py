"""Exercise-only spectral controls. Local analytic signals, direct DFT and independent NumPy."""
import cmath
import json
import math
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/researchflow-cfd/scripts"))
from rfspectrum import MAX_FFT, spectrum, statistics


def tone(n, k=5, amplitude=2.0, bias=0.0):
    return [bias + amplitude * math.cos(math.tau * k * i / n) for i in range(n)]


def direct(x, fs, nfft, window):
    """Reference definition, O(N²). DC and Nyquist each appear once."""
    n = len(x)
    w = [0.5 - 0.5 * math.cos(math.tau * i / n) if window == "hann" else 1 for i in range(n)]
    c = [sum(x[j] * w[j] * cmath.exp(-2j * math.pi * k * j / nfft)
             for j in range(n)) for k in range(nfft)]
    psd, amp = [], []
    for i in range(nfft // 2 + 1):
        pair = {i, -i % nfft}
        amp.append(sum(abs(c[j]) for j in pair) / sum(w))
        psd.append(sum(abs(c[j])**2 for j in pair) / fs / sum(v*v for v in w))
    return amp, psd


class Spectrum(unittest.TestCase):
    def test_raw_and_fluctuation(self):
        r = spectrum(tone(80, bias=4), 1/80)
        self.assertAlmostEqual(r["mean"], 4)
        self.assertAlmostEqual(r["fluctuation_rms"], math.sqrt(2))
        self.assertAlmostEqual(r["rms"], math.sqrt(18))
        self.assertAlmostEqual(r["peak_to_peak"], 4)

    def test_statistics_consistency(self):
        x = tone(188, k=3.71, bias=71)
        expected = spectrum(x,0.1,detrend="linear")
        stats = statistics(x)
        self.assertEqual(set(stats), {"mean", "rms", "fluctuation_rms", "peak_to_peak"})
        self.assertEqual(stats, {k:expected[k] for k in stats})
        self.assertEqual(statistics([2.0])["fluctuation_rms"],0.0)
        with self.assertRaises(ValueError):
            statistics([])

    def test_three_cycles_exactly(self):
        for n in [27,39,127,234]:
            r = spectrum(tone(n,k=3),1/n)
            self.assertFalse(any("不足三个周期" in w for w in r["warnings"]))
        self.assertTrue(any("不足三个周期" in w for w in spectrum(tone(63,k=2),1/63)["warnings"]))

    def test_cancellation(self):
        self.assertEqual(spectrum([1e20, 1, -1e20, 1], 1)["mean"], 0.5)

    def test_small_fluctuations_on_large_mean(self):
        r = spectrum([1e15, 1e15 + 0.125] * 16, 1, window="boxcar")
        self.assertAlmostEqual(r["fluctuation_rms"], .0625)
        self.assertAlmostEqual(r["peak_amplitude"], .0625)

    def test_boxcar(self):
        r = spectrum(tone(95, bias=1.2), 1/95, window="boxcar")
        self.assertAlmostEqual(r["peak_hz"], 5)
        self.assertAlmostEqual(r["peak_amplitude"], 2)
        self.assertAlmostEqual(r["psd"][5], 2)

    def test_hann(self):
        r = spectrum(tone(137, bias=1.2), 1/137)
        self.assertAlmostEqual(r["peak_hz"], 5)
        self.assertAlmostEqual(r["peak_amplitude"], 2)
        self.assertAlmostEqual(r["coherent_gain"], 0.5)
        self.assertAlmostEqual(r["window_energy"], 137 * 3 / 8)
        self.assertAlmostEqual(r["psd"][5], 4 / 3)

    def test_frequency_axis(self):
        r = spectrum(tone(100), 0.025)
        self.assertEqual(r["fs_hz"], 40)
        self.assertEqual(r["nyquist_hz"], 20)
        self.assertEqual(r["df_hz"], .4)
        self.assertEqual(r["peak_hz"], 2)

    def test_nyquist_boxcar(self):
        r = spectrum([3., -3.] * 32, 1/64, window="boxcar")
        self.assertEqual(len(r["frequency_hz"]), 33)
        self.assertEqual(r["peak_hz"], 32)
        self.assertAlmostEqual(r["peak_amplitude"], 3)
        self.assertAlmostEqual(r["psd"][-1], 9)
        self.assertTrue(any("奈奎斯特" in w for w in r["warnings"]))

    def test_nyquist_hann(self):
        r = spectrum([3., -3.] * 32, 1/64)
        self.assertEqual(r["peak_hz"], 32)
        self.assertAlmostEqual(r["peak_amplitude"], 3)
        self.assertAlmostEqual(r["psd"][-1], 6)

    def test_odd_last_bin_doubled(self):
        r = spectrum(tone(31, k=15), 1/31, window="boxcar")
        self.assertEqual(len(r["frequency_hz"]), 16)
        self.assertAlmostEqual(r["peak_hz"], 15)
        self.assertAlmostEqual(r["peak_amplitude"], 2)
        self.assertAlmostEqual(r["psd"][-1], 2)

    def test_constant_even_if_dc_is_preserved(self):
        for window in ("boxcar", "hann"):
            for mode in ("mean", "none", "linear"):
                r = spectrum([0.1] * 27, 1, window=window, detrend=mode, segment=7)
                self.assertIsNone(r["peak_hz"])
                self.assertIsNone(r["peak_amplitude"])
                self.assertIsNone(r["welch"]["peak_hz"])
                self.assertAlmostEqual(r["amplitude"][0], 0.1 if mode == "none" else 0.0)

    def test_linear_trend(self):
        r = spectrum([i * 0.3 + 0.7 for i in range(200)], 1, detrend="linear")
        self.assertIsNone(r["peak_hz"])
        self.assertGreater(r["fluctuation_rms"], 5)

    def test_offset_decimal_ramp_no_fft_or_welch_peak(self):
        for bias, step in [(1., .00001), (10000., -.01)]:
            x = [float(f"{bias+i*step:.8f}") for i in range(128)]
            r = spectrum(x, .01, detrend="linear", segment=64)
            self.assertIsNone(r["peak_hz"])
            self.assertIsNone(r["peak_amplitude"])
            self.assertIsNone(r["welch"]["peak_hz"])
            self.assertGreater(r["fluctuation_rms"], 0)

    def test_linear_preserves_ulp_scale_tone_and_welch(self):
        # The peak is deliberately close to the resolution of the large offset.
        x = tone(128, k=10, amplitude=math.ulp(1e15), bias=1e15)
        r = spectrum(x, 1/128, detrend="linear", segment=64)
        self.assertEqual(r["peak_hz"], 10)
        self.assertEqual(r["welch"]["peak_hz"], 10)
        self.assertGreater(r["peak_amplitude"], .1)

    def test_linear_preserves_one_ulp_alternation(self):
        x = [1e15, 1e15 + .125] * 16
        r = spectrum(x, 1, window="boxcar", detrend="linear", segment=16)
        self.assertEqual(r["peak_hz"], .5)
        self.assertEqual(r["welch"]["peak_hz"], .5)

    def test_linear_all_zero(self):
        r = spectrum([0.] * 128, .01, detrend="linear", segment=64)
        self.assertIsNone(r["peak_hz"])
        self.assertIsNone(r["welch"]["peak_hz"])
        self.assertEqual(max(r["psd"]), 0)

    def test_multiple_peaks(self):
        x = [u + v for u, v in zip(tone(100, 6), tone(100, 20, 1.0))]
        r = spectrum(x, 0.01, band=(19.5, 20.5))
        self.assertAlmostEqual(r["peak_hz"], 20.0)
        self.assertAlmostEqual(r["peak_amplitude"], 1.0)
        self.assertAlmostEqual(r["amplitude"][6], 2.0)

    def test_no_band_bin(self):
        r = spectrum(tone(50), 1/50, band=(1.25, 1.75))
        self.assertIsNone(r["peak_hz"])
        self.assertTrue(r["warnings"])

    def test_roundoff_not_peak(self):
        r = spectrum(tone(227), 1/227, band=(15, 95), window="boxcar")
        self.assertIsNone(r["peak_hz"])

    def test_ties(self):
        x = [v + u for v, u in zip(tone(128, 5), tone(128, 35))]
        r = spectrum(x, 1/128)
        self.assertAlmostEqual(r["peak_hz"], 5)
        self.assertTrue(any("并列" in w for w in r["warnings"]))

    def test_zero_padding(self):
        r = spectrum(tone(127), 1/127, nfft=127*4)
        self.assertEqual(r["df_hz"], 1)
        self.assertEqual(r["bin_spacing_hz"], .25)
        self.assertAlmostEqual(r["peak_hz"], 5)
        self.assertAlmostEqual(r["peak_amplitude"], 2)
        self.assertTrue(any("补零" in w for w in r["warnings"]))

    def test_non_bin_centered(self):
        r = spectrum(tone(128, 21.25), 1/128, nfft=512)
        self.assertAlmostEqual(r["peak_hz"], 21.25)
        self.assertAlmostEqual(r["peak_amplitude"], 2, places=4)

    def test_direct_dft(self):
        for n, nfft in [(4,4), (5,5), (6,8), (8,9), (9,21), (31,31), (31,32), (32,32), (33,34)]:
            for window in ("hann", "boxcar"):
                with self.subTest(n=n, nfft=nfft, window=window):
                    x = [1.3 + math.cos(i*0.37) + math.sin(i*1.2) for i in range(n)]
                    r = spectrum(x, 1/8, detrend="none", window=window, nfft=nfft)
                    a, p = direct(x, 8, nfft, window)
                    for key, expected in [("amplitude", a), ("psd", p)]:
                        self.assertEqual(len(r[key]), nfft//2+1)
                        for z, y in zip(r[key], expected):
                            self.assertAlmostEqual(z, y, places=11)

    def test_parseval(self):
        rng = random.Random(173)
        for n, nfft in [(35,35), (512,512), (130,209), (83,256), (704,712)]:
            x = [rng.uniform(-2, 3) for _ in range(n)]
            for win in ("boxcar", "hann"):
                r = spectrum(x, 1/60, window=win, nfft=nfft)
                w = [1 if win == "boxcar" else .5 - .5*math.cos(math.tau*i/n) for i in range(n)]
                expected = sum((w[i]*(x[i] - sum(x)/n))**2 for i in range(n)) / sum(z*z for z in w)
                self.assertAlmostEqual(sum(r["psd"]) * r["bin_spacing_hz"], expected, places=11)

    def test_welch(self):
        r = spectrum(tone(1000, 100), 1/100, segment=100)
        w = r["welch"]
        self.assertEqual((w["segment"],w["overlap"],w["segments"],w["dropped_tail"]), (100,50,19,0))
        self.assertAlmostEqual(w["df_hz"], 1)
        self.assertAlmostEqual(w["peak_hz"], 10)
        self.assertAlmostEqual(sum(w["psd"]), 2)

    def test_welch_incomplete(self):
        r = spectrum(tone(105), 0.1, segment=32, overlap=0)
        self.assertEqual(r["welch"]["dropped_tail"], 9)
        self.assertEqual(r["welch"]["segments"], 3)
        self.assertEqual(r["n"], 105)
        self.assertTrue(r["warnings"])

    def test_welch_one(self):
        r = spectrum(tone(67), 1.0, segment=67)
        self.assertEqual(r["welch"]["psd"], r["psd"])
        self.assertTrue(r["warnings"])

    def test_welch_odd_moving_average(self):
        x = tone(42, k=6, bias=7)
        w = spectrum(x, .1, segment=13, overlap=4, nfft=91)["welch"]
        expected = [0.] * 7
        for j in [0,9,18,27]:
            part = x[j:j+13]
            _, spectral = direct([v - sum(part)/13 for v in part], 10, 13, "hann")
            for i in range(7):
                expected[i] += spectral[i]/4
        for z,y in zip(w["psd"],expected):
            self.assertAlmostEqual(z,y,places=12)

    def test_json(self):
        json.dumps(spectrum(tone(35, bias=5), .001, segment=17), allow_nan=False)

    def test_optional_numpy_reference(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("Optional independent NumPy cross-check unavailable")
        rng = np.random.default_rng(17)
        for n, size in [(71,73), (512,512), (313,1024), (4200,4201), (8191,8191)]:
            y = rng.normal(size=n) + .03 * np.arange(n)
            r = spectrum(y, .002, segment=63, detrend="linear", nfft=size)
            def reference(x, nf):
                idx = np.arange(len(x))
                trend = np.polyval(np.polyfit(idx,x,1),idx)
                w = np.hanning(len(x)+1)[:-1]
                v = np.abs(np.fft.rfft((x-trend)*w,n=nf))
                a = v/w.sum()
                p = v**2/(500*(w**2).sum())
                stop = -1 if nf%2 == 0 else None
                a[1:stop] *= 2
                p[1:stop] *= 2
                return a, p
            a,p = reference(y,size)
            np.testing.assert_allclose(r["amplitude"],a,rtol=1e-10,atol=1e-12)
            np.testing.assert_allclose(r["psd"],p,rtol=1e-10,atol=1e-12)
            segments = [reference(y[j:j+63],63)[1] for j in range(0,n-62,32)]
            np.testing.assert_allclose(r["welch"]["psd"],np.mean(segments,axis=0),rtol=1e-10,atol=1e-12)

    def test_reject_values(self):
        for x in [None, True, [], [1,2,3], "12345", {1,2,3,4},
                  [0,False,1,2], [1,2,"3",4], [3j,0,0,0], [1,2,float("nan"),4],
                  [1,2,float("inf"),4], [1e308,1,-1e308,1], [1e-250,0,-1e-250,0]]:
            with self.subTest(x=x), self.assertRaises(ValueError):
                spectrum(x, .1)

    def test_reject_time(self):
        for v in [0, -1, float("nan"), float("inf"), True, "", 1e-310, 1e308]:
            with self.subTest(v=v), self.assertRaises(ValueError):
                spectrum(tone(50), v)

    def test_reject_parameters(self):
        for opts in [dict(window="Hamming"),dict(detrend=True),dict(nfft=49),
                     dict(nfft=MAX_FFT+1),dict(nfft=64.),dict(segment=2),dict(segment=51),
                     dict(segment=8.0),dict(segment=8,overlap=8),dict(segment=5,overlap=-1),
                     dict(overlap=0),dict(band=(0,)),dict(band=(10,60)),
                     dict(band=(-1,2)),dict(band=(1,1)),dict(band=(3,2)),dict(band=(0,float("nan")))]:
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                spectrum(tone(50), .01, **opts)

    def test_overlapping_work_guard(self):
        with self.assertRaises(ValueError):
            spectrum(tone(9000),.1,segment=4500,overlap=4499)


if __name__ == "__main__":
    unittest.main()
