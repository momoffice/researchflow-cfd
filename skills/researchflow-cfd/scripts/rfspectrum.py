"""One-sided spectra of an already checked, uniformly sampled, real time series.

The caller verifies the time axis, sample interval and physical meaning. No resampling,
smoothing, implicit truncation or inferred solver time step. Python 3.11+, standard library.
"""
import cmath
import math
import struct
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


def f32(value):
    """Round a finite value to IEEE binary32 without changing the source."""
    try:
        v=struct.unpack("<f",struct.pack("<f",value))[0]
    except OverflowError as exc:
        raise ValueError("数值超出单精度表示范围") from exc
    _require(math.isfinite(v) and (v!=0 or value==0),"数值超出单精度表示范围")
    return v


def ulp32(value):
    if not value:
        return 2.0**-149
    return math.ldexp(1.,max(-149,math.frexp(abs(value))[1]-24))


def precision(x, value_precision="float64"):
    """Worst representable spacing in the original, unmodified window."""
    _require(value_precision in ("float32","float64"),"仅支持 float32 或 float64 输入精度")
    scale=max(map(abs,x))
    gap=math.ulp(scale)
    if value_precision=="float32":
        gap=max(gap,ulp32(f32(scale)))
    return dict(input_scale=scale,carrier_ulp=gap,value_precision=value_precision,
                warning_threshold=64*gap)


def _detrend(x, mode, gap=None):
    if mode == "none":
        return x
    _, y = _center(x)
    if mode == "linear":
        n = len(x)
        mid = (n - 1) / 2
        denom = n * (n*n - 1) / 12
        def slope(a):
            return math.fsum((i-mid)*v for i,v in enumerate(a))/denom
        # Anchor the leading ramp at the sample nearest zero. Subtracting
        # the overall mean first would erase low bits of small early values.
        i0=min(range(n),key=lambda i:abs(x[i]))
        main=slope(y)
        _, remainder=_center([(v-x[i0])-main*(i-i0) for i,v in enumerate(x)])
        correction=slope(remainder)
        residual=[v-correction*(i-mid) for i,v in enumerate(remainder)]
        error = max(map(abs, residual))
        if gap is None:
            gap=math.ulp(max(map(abs,x)))
        # A rounded line must also be monotone. Keep ULP-sized reversals.
        if error <= 1.5 * gap and (
                all(x[i] >= x[i-1] for i in range(1, n)) or
                all(x[i] <= x[i-1] for i in range(1, n))):
            return [0.0] * n
        return residual
    return y


def half_check(x, detrend, gap):
    """A descriptive screen, not a test or certification of stationarity."""
    mid=len(x)//2
    def halves(values):
        return [dict(n=len(v),**_statistics(v)) for v in (values[:mid],values[mid:])]
    raw=halves(x)
    linear=detrend=="linear"
    signal=_detrend(x,"linear",gap) if linear else x
    parts=halves(signal) if linear else raw
    eligible=_statistics(signal)["fluctuation_rms"]>64*gap
    delta=abs(parts[1]["mean"]-parts[0]["mean"])
    small,large=sorted(v["fluctuation_rms"] for v in parts)
    shifted=eligible and delta>large
    changed=eligible and large>2.5*small
    check=dict(split_after=mid,basis="linear_residual" if linear else "raw",
               residual_halves=parts if linear else None, above_resolution=eligible,
               mean_shift=shifted, fluctuation_change=changed)
    return raw,check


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

    def evaluate(self, x, value_precision):
        screen=precision(x,value_precision)
        y = _detrend(x, self.detrend,screen["carrier_ulp"])
        screen["residual_rms"]=math.hypot(*y)/math.sqrt(len(y))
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
        return amplitudes, powers, max(y) > min(y), screen


def _peak(freq, data, band, varying, warnings, label, power=False, psd=None):
    low, high = band
    indices=[i for i,f in enumerate(freq) if i and
             (f>=low or math.isclose(f,low,rel_tol=1e-14)) and
             (f<=high or math.isclose(f,high,rel_tol=1e-14))]
    if not indices:
        warnings.append(label + " 选峰范围不含非零频率格点")
        return None
    peak=max(indices,key=data.__getitem__)
    # Do not assign a peak to DC leakage of a constant, or to transform roundoff.
    numerical = 256 * sys.float_info.epsilon
    if not varying or data[peak] <= max(data) * (numerical**2 if power else numerical):
        warnings.append(label + " 带内无可分辨的非零频率峰")
        return None
    ties = [i for i in indices if math.isclose(data[i], data[peak], rel_tol=1e-12)]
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


def _welch(x, fs, size, overlap, window, detrend, band, warnings, value_precision):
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
    low_precision=0
    for j in range(count):
        start = j * hop
        _, powers, nonconstant, screen = plan.evaluate(x[start:start + size],value_precision)
        if screen["residual_rms"]<=screen["warning_threshold"]:
            low_precision+=1
        varying |= nonconstant
        for k, p in enumerate(powers):
            psd[k] += (p - psd[k]) / (j + 1)
    peak = _peak(plan.freq, psd, band, varying, warnings, "Welch", power=True)
    if low_precision:
        warnings.append(f"Welch 有 {low_precision} 个分段的时域残差不超过 64 个原始浮点间距，请复核精度")
    return {"segment": size, "overlap": overlap, "segments": count, "dropped_tail": tail,
            "low_precision_segments":low_precision,
            "df_hz": fs / size, "frequency_hz": plan.freq, "psd": psd,
            "peak_hz": plan.freq[peak] if peak is not None else None}


def spectrum(values, dt_s, *, window="hann", detrend="mean", nfft=None,
             segment=None, overlap=None, band=None, value_precision="float64"):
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
        amplitude, psd, varying, screen = plan.evaluate(x,value_precision)
        peak = _peak(plan.freq, amplitude, band, varying, warnings, "FFT", psd=psd)
        peak_hz = plan.freq[peak] if peak is not None else None
        screen["low_precision"]=(screen["residual_rms"]<=screen["warning_threshold"] or
                                 peak is not None and amplitude[peak]<=screen["warning_threshold"])
        if screen["low_precision"]:
            warnings.append("FFT 时域残差或候选峰幅不超过 64 个原始浮点间距，请复核量化精度")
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
                      warnings=warnings, welch=None, precision=screen)
        del plan
        if segment is not None:
            result["welch"] = _welch(x, fs, segment, overlap, window, detrend, band, warnings,value_precision)
        return result
    except ArithmeticError as error:
        raise ValueError("运算超出浮点范围，请检查数值及单位") from error
