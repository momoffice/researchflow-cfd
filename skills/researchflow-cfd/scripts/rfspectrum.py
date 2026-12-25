"""One-sided spectra of an already checked, uniformly sampled, real time series.

The caller verifies the time axis, sample interval and physical meaning. No resampling,
smoothing, implicit truncation or inferred solver time step. Python 3.11+, standard library.
"""
import cmath
import math
import sys
from numbers import Real

# Bound workspace for pure Python FFT plus the JSON arrays and overlapping segments.
MAX_FFT = 1 << 20
MAX_WELCH_SAMPLES = 1 << 24


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _number(value):
    _require(isinstance(value, Real) and not isinstance(value, bool), "仅接受有限实数")
    try:
        result = float(value)
    except OverflowError as error:
        raise ValueError("数值超出浮点范围") from error
    _require(math.isfinite(result), "序列或参数包含非有限数")
    return result


def _radix2(a):
    """Unscaled forward FFT in place, for lengths that are powers of two."""
    n = len(a)
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    half = 1
    while half < n:
        width = half * 2
        roots = [cmath.rect(1.0, -math.pi * k / half) for k in range(half)]
        for start in range(0, n, width):
            for k, root in enumerate(roots):
                i = start + k
                even, odd = a[i], root * a[i + half]
                a[i] = even + odd
                a[i + half] = even - odd
        half = width


class _Transform:
    """Use Bluestein convolution for exact non-radix-2 grids. Reuse the Welch kernel."""
    def __init__(self, n):
        self.n = n
        self.size = n
        if n & (n - 1):
            self.size = 1 << (2 * n - 2).bit_length()
            # Reduce integer phases before conversion to floating point.
            self.chirp = [cmath.rect(1.0, -math.pi * ((i * i) % (2 * n)) / n)
                          for i in range(n)]
            self.kernel = [0j] * self.size
            self.kernel[0] = 1.0
            for i in range(1, n):
                self.kernel[i] = self.kernel[-i] = self.chirp[i].conjugate()
            _radix2(self.kernel)

    def magnitudes(self, values):
        if self.size == self.n:
            a = list(values) + [0j] * (self.n - len(values))
            _radix2(a)
            return [abs(a[k]) for k in range(self.n // 2 + 1)]
        a = [0j] * self.size
        for j, x in enumerate(values):
            a[j] = x * self.chirp[j]
        _radix2(a)
        for j, b in enumerate(self.kernel):
            a[j] = (a[j] * b).conjugate()
        _radix2(a)  # Inverse by conjugation. Final chirp has unit modulus.
        return [abs(a[k]) / self.size for k in range(self.n // 2 + 1)]


def _center(x):
    # Compensate cancellation, then recenter the residuals for a sub-ulp mean offset.
    mean = math.fsum(x) / len(x)
    delta = [v - mean for v in x]
    offset = math.fsum(delta) / len(x)
    return mean, [v - offset for v in delta]


def _samples(values):
    _require(not isinstance(values, (str, bytes, set, frozenset, dict)), "需要有序实数序列")
    try:
        return [_number(v) for v in values]
    except TypeError as error:
        raise ValueError("需要有序实数序列") from error


def _statistics(x):
    try:
        mean, centered = _center(x)
        result = dict(mean=mean, rms=math.hypot(*x) / math.sqrt(len(x)),
                      fluctuation_rms=math.hypot(*centered) / math.sqrt(len(x)),
                      peak_to_peak=max(x) - min(x))
        _require(all(map(math.isfinite, result.values())), "统计值超出浮点范围")
        return result
    except ArithmeticError as error:
        raise ValueError("统计值超出浮点范围，请检查数值及单位") from error


def statistics(values):
    """Raw time-domain statistics for equally weighted samples, population divisor N."""
    x = _samples(values)
    _require(x, "待统计的序列为空")
    return _statistics(x)


def _detrend(x, mode):
    if mode == "none":
        return x
    _, y = _center(x)
    if mode == "linear":
        n = len(x)
        mid = (n - 1) / 2
        slope = math.fsum((i - mid) * v for i, v in enumerate(y)) / (n * (n*n - 1) / 12)
        residual = [v - slope * (i - mid) for i, v in enumerate(y)]
        error = max(map(abs, residual))
        if error <= 32 * math.ulp(max(map(abs, y))):
            return [0.0] * n
        # Conversion of a decimal ramp to floats rounds at the original scale,
        # even when centering removes a large offset. A rounded line is monotone.
        # Keep reversals: a real periodic component can be just one ulp high.
        if error <= 1.5 * math.ulp(max(map(abs, x))) and (
                all(x[i] >= x[i-1] for i in range(1, n)) or
                all(x[i] <= x[i-1] for i in range(1, n))):
            return [0.0] * n
        return residual
    return y


class _Periodogram:
    def __init__(self, n, nfft, fs, window, detrend):
        self.detrend = detrend
        self.transform = _Transform(nfft)
        self.freq = [fs * (k / nfft) for k in range(nfft // 2 + 1)]
        self.w = ([1.0] * n if window == "boxcar" else
                  [math.sin(math.pi * i / n) ** 2 for i in range(n)])  # periodic Hann
        self.gain = math.fsum(self.w)
        self.energy = math.fsum(v*v for v in self.w)
        self.normalizer = math.sqrt(fs) * math.sqrt(self.energy)

    def evaluate(self, x):
        y = _detrend(x, self.detrend)
        yw = [u * v for u, v in zip(y, self.w)]
        magnitude = self.transform.magnitudes(yw)
        amplitudes, powers = [], []
        for k, raw in enumerate(magnitude):
            # Only interior bins have a distinct negative-frequency partner.
            side = 1 if k == 0 or 2 * k == self.transform.n else 2
            amplitudes.append(side * (raw / self.gain))
            scaled = raw / self.normalizer
            powers.append(side * scaled * scaled)
        _require(all(map(math.isfinite, amplitudes)) and all(map(math.isfinite, powers)),
                 "谱值超出浮点范围，请转换单位")
        _require(max(powers) > 0 or not any(yw), "功率谱低于浮点范围，请转换单位")
        return amplitudes, powers, max(y) > min(y)


def _peak(freq, data, band, varying, warnings, label, power=False, psd=None):
    low, high = band
    peak = None
    for i, f in enumerate(freq):
        if i == 0 or (f < low and not math.isclose(f, low, rel_tol=1e-14)):
            continue
        if f > high and not math.isclose(f, high, rel_tol=1e-14):
            break
        if peak is None or data[i] > data[peak]:
            peak = i
    if peak is None:
        warnings.append(label + " 选峰范围不含非零频率格点")
        return None
    # Do not assign a peak to DC leakage of a constant, or to transform roundoff.
    numerical = 256 * sys.float_info.epsilon
    if not varying or data[peak] <= max(data) * (numerical**2 if power else numerical):
        warnings.append(label + " 带内无可分辨的非零频率峰")
        return None
    ties = [i for i, f in enumerate(freq) if i and low <= f <= high
            and math.isclose(data[i], data[peak], rel_tol=1e-12)]
    if len(ties) > 1:
        # For a Hann-windowed alternating sequence the Nyquist bin and its
        # neighbor can tie in amplitude, but the Nyquist bin carries more power.
        if psd is not None:
            best = max(ties, key=psd.__getitem__)
            ties = [i for i in ties if math.isclose(psd[i], psd[best], rel_tol=1e-12)]
        if len(ties) == 1:
            warnings.append(label + " 幅值并列，列出其中功率谱密度最高的格点")
        else:
            warnings.append(label + " 多个格点并列最大，列出最低频，不能判定唯一主频")
        return min(ties)
    return peak


def _welch(x, fs, size, overlap, window, detrend, band, warnings):
    hop = size - overlap
    count = 1 + (len(x) - size) // hop
    tail = (len(x) - size) % hop
    if count == 1:
        warnings.append("Welch 只有一个完整分段，未获得多段平均效果")
    if tail:
        warnings.append(f"Welch 末尾 {tail} 个点不足一段，未加入平均，主频谱仍保留全部样本")
    plan = _Periodogram(size, size, fs, window, detrend)
    psd = [0.0] * len(plan.freq)
    varying = False
    for j in range(count):
        start = j * hop
        _, powers, nonconstant = plan.evaluate(x[start:start + size])
        varying |= nonconstant
        for k, p in enumerate(powers):
            psd[k] += (p - psd[k]) / (j + 1)
    peak = _peak(plan.freq, psd, band, varying, warnings, "Welch", power=True)
    return {"segment": size, "overlap": overlap, "segments": count, "dropped_tail": tail,
            "df_hz": fs / size, "frequency_hz": plan.freq, "psd": psd,
            "peak_hz": plan.freq[peak] if peak is not None else None}


def spectrum(values, dt_s, *, window="hann", detrend="mean", nfft=None,
             segment=None, overlap=None, band=None):
    """Compute raw statistics, a one-sided peak-amplitude spectrum, PSD and optional Welch.

    dt_s is the spacing between saved samples. PSD integrates with the actual bin
    spacing to the window-energy-weighted mean square of detrended samples.
    A peak denotes a nonzero grid maximum, not proof of a physical oscillation.
    """
    x = _samples(values)
    n = len(x)
    _require(4 <= n <= MAX_FFT, f"信号长度应在 4 至 {MAX_FFT} 点之间")
    dt = _number(dt_s)
    _require(dt > 0, "采样间隔必须为正数")
    fs = 1.0 / dt
    _require(math.isfinite(fs) and math.isfinite(dt * n), "时间尺度超出浮点范围")
    _require(window in ("hann", "boxcar"), "窗函数应为 hann 或 boxcar")
    _require(detrend in ("mean", "linear", "none"), "去趋势应为 mean、linear 或 none")
    nfft = n if nfft is None else nfft
    _require(type(nfft) is int and n <= nfft <= MAX_FFT,
             f"nfft 需为不小于样本数且不超过 {MAX_FFT} 的整数")
    _require(fs / nfft > 0, "频率间隔太小")
    if band is None:
        band = (0.0, fs / 2)
    else:
        _require(isinstance(band, (tuple, list)) and len(band) == 2, "需给出选峰频带的上下界")
        lo, hi = map(_number, band)
        if math.isclose(hi, fs / 2, rel_tol=1e-14):
            hi = fs / 2
        _require(0 <= lo < hi <= fs / 2, "选峰频带需在 0 至奈奎斯特频率之间")
        band = (lo, hi)
    if segment is None:
        _require(overlap is None, "设置重叠点数时还需指明分段长度")
    else:
        _require(type(segment) is int and 4 <= segment <= n, "Welch 分段长度须为 4 至 N 的整数")
        overlap = segment // 2 if overlap is None else overlap
        _require(type(overlap) is int and 0 <= overlap < segment, "重叠点数须为 0 至分段长度减一的整数")
        count = 1 + (n - segment) // (segment - overlap)
        _require(count * segment <= MAX_WELCH_SAMPLES, "Welch 分段总点数过多，请减小重叠点数")

    warnings = []
    try:
        stats = _statistics(x)
        plan = _Periodogram(n, nfft, fs, window, detrend)
        amplitude, psd, varying = plan.evaluate(x)
        peak = _peak(plan.freq, amplitude, band, varying, warnings, "FFT", psd=psd)
        peak_hz = plan.freq[peak] if peak is not None else None
        if peak_hz is not None:
            if peak_hz >= 0.8 * (fs / 2):
                warnings.append("峰值接近奈奎斯特频率，请核对采样裕量和抗混叠处理")
            if peak * n < 3 * nfft:
                warnings.append("峰值对应的记录不足三个周期，请检查低频趋势及窗口敏感性")
        if nfft != n:
            warnings.append("补零只加密频率格点，未延长记录或提高实际分辨能力")
        if detrend == "none" and stats["mean"] != 0:
            warnings.append("保留了直流分量，窗函数与补零可能使直流分量泄漏至非零频率")
        result = dict(n=n, dt_s=dt, fs_hz=fs, nyquist_hz=fs / 2,
                      **stats,
                      window=window, detrend=detrend, nfft=nfft, df_hz=fs / n,
                      bin_spacing_hz=fs / nfft, band_hz=list(band),
                      coherent_gain=plan.gain / n, window_energy=plan.energy,
                      frequency_hz=plan.freq, amplitude=amplitude, psd=psd,
                      peak_hz=peak_hz, peak_amplitude=amplitude[peak] if peak is not None else None,
                      warnings=warnings, welch=None)
        del plan
        if segment is not None:
            result["welch"] = _welch(x, fs, segment, overlap, window, detrend, band, warnings)
        return result
    except ArithmeticError as error:
        raise ValueError("运算超出浮点范围，请检查数值及单位") from error
