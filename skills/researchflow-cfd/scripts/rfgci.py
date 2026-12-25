"""Conditional three-level Richardson estimates for monotonically converging series.

See NASA NPARC's "Examining Spatial (Grid) Convergence" and Celik et al.,
J. Fluids Eng. 130, 078001 (2008), doi:10.1115/1.2960953. Only the positive,
monotone branch of the leading-power model is fitted. An eligible calculation
does not establish an asymptotic regime, independence, or physical validity.
"""
import math

# Conservative review limits for this tool, not universal bounds on CFD order.
_MIN_ORDER, _MAX_ORDER = 1e-6, 8.0
_SAFETY = 1.25


def _number(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ValueError("只接受有限实数")
    try:
        v = float(x)
    except OverflowError as exc:
        raise ValueError("数字超出浮点范围") from exc
    if not math.isfinite(v):
        raise ValueError("只接受有限实数")
    return v


def _three(items):
    if not isinstance(items, (list, tuple)) or len(items) != 3:
        raise ValueError("必须按细、中、粗提供恰好三项")
    return tuple(map(_number, items))


def _model(p, a, b):
    # log[(r32**p - 1) / (1 - r21**(-p))], a=log(r21), b=log(r32).
    # Strictly increasing for p>0. The p->0 limit is log(b/a), not always 0.
    return b*p + math.log(-math.expm1(-b*p)) - math.log(-math.expm1(-a*p))


def _order(target, a, b):
    if a == b:
        return min(target/a, _MAX_ORDER)
    lo, hi = _MIN_ORDER, _MAX_ORDER
    for _ in range(64):
        mid = (lo + hi) / 2
        if _model(mid, a, b) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _correction(diff, z):
    if z < 700:
        return diff / math.expm1(z)
    # For z >= 700 the -1 is negligible. Avoid overflow when forming exp(z).
    scale = math.exp(-z/2)
    return diff * scale * scale


def estimate(h, values, *, uncertainty=None, zero_tol=0.0):
    """Use positive, increasing h. All level-specific inputs run fine to coarse.

    uncertainty is a triple of absolute bounds, never percentages or assumed
    independent standard errors. A worst-case perturbation check screens out
    unresolved differences and non-identifiable positive orders. Reported GCIs
    refer to discretization alone. zero_tol uses the units of values.
    """
    h1, h2, h3 = _three(h)
    f1, f2, f3 = _three(values)
    u1, u2, u3 = (0., 0., 0.) if uncertainty is None else _three(uncertainty)
    tol = _number(zero_tol)
    if min(u1, u2, u3, tol) < 0:
        raise ValueError("绝对不确定度上界与近零阈值应为非负数")
    if not 0 < h1 < h2 < h3:
        raise ValueError("尺度必须为正，并按细、中、粗严格递增")
    r21, r32 = h2 / h1, h3 / h2
    if not all(map(math.isfinite, (r21, r32))):
        raise ValueError("加密比超出浮点范围，请检查尺度或单位")

    warnings = []
    result = dict(eligible=False, p=None, extrapolated=None, r21=r21, r32=r32,
                  gci_fine_pct=None, gci_medium_pct=None, gci_fine_abs=None,
                  gci_medium_abs=None, ea_fine_pct=None, eext_fine_pct=None,
                  safety_factor=_SAFETY, asymptotic_range="not_verified", warnings=warnings)

    def stop(code, reason):
        return dict(result, code=code, reason=reason)

    ratio = min(r21, r32)
    if ratio < 1.1 and not math.isclose(ratio, 1.1, rel_tol=1e-14):
        return stop("weak_refinement", "存在加密比小于 1.1，需增大尺度间距")
    if ratio <= 1.3:
        warnings.append("存在加密比不超过 1.3，请复核迭代误差和统计波动")
    d21, d32 = f2 - f1, f3 - f2
    if not all(map(math.isfinite, (d21, d32))):
        return stop("numeric_range", "差值溢出，请调整量纲单位")
    x, y = abs(d21), abs(d32)
    noise21, noise32 = u1 + u2, u2 + u3
    rounding = 32 * max(map(math.ulp, (f1, f2, f3)))
    if min(x, y) <= rounding:
        return stop("flat", "至少一对结果相同或差值与舍入误差接近，无法估阶")
    if x <= noise21 or y <= noise32:
        return stop("unresolved_difference", "相邻差值未超过两级绝对不确定度上界之和")
    if (d21 < 0) != (d32 < 0):
        return stop("oscillatory", "差值变号，序列呈振荡，不适用单调外推")
    if abs(f1) <= max(tol, u1, rounding) or abs(f2) <= max(tol, u2, rounding):
        return stop("zero_reference", "细级或中级参照量为零、接近零或无法与零区分，请报告绝对差")

    a, b = math.log(r21), math.log(r32)
    target = math.log(y / x)
    if target <= math.log(b/a) + 1e-14:
        return stop("no_positive_root", "该加密比下三点不支持正观测阶")
    lower, upper = _model(_MIN_ORDER, a, b), _model(_MAX_ORDER, a, b)
    if target <= lower:
        return stop("small_order", "观测阶接近零，低于外推稳定性复核界限")
    if target > upper + 1e-12:
        return stop("high_order", "观测阶超过本工具复核上限 8，请核对有效位数、格式和额外层级")
    if noise21 or noise32:
        # For monotone inputs the middle level affects the differences with
        # opposite signs. The extrema are attained at the interval endpoints.
        low = math.log(y - noise32) - math.log(x + noise21)
        high = math.log(y + noise32) - math.log(x - noise21)
        if low <= lower or high > upper + 1e-12:
            return stop("uncertain_order", "给定误差上界内观测阶可能无正根或超出复核范围")
    p = _order(target, a, b)
    corr1 = _correction(d21, p*a)
    corr2 = _correction(d32, p*b)
    ext = f1 - corr1
    abs1, abs2 = _SAFETY * abs(corr1), _SAFETY * abs(corr2)
    pct1, pct2 = abs1 / abs(f1) * 100, abs2 / abs(f2) * 100
    if not math.isfinite(ext) or not all(math.isfinite(v) and v > 0
                                         for v in (abs1, abs2, pct1, pct2)):
        return stop("numeric_range", "外推或 GCI 超出可表示的数值范围")
    eext = None
    if abs(ext) > max(tol, rounding):
        eext = abs(corr1 / ext) * 100
    else:
        warnings.append("外推量为零或接近零，未计算以它为分母的相对误差")
    if uncertainty is None:
        warnings.append("未提供各级绝对不确定度上界，需另核迭代误差和统计波动")
    if p < 1 - 1e-10 or p > 3 + 1e-10:
        warnings.append("观测阶超出 1 至 3，请与离散格式的理论阶及更多层级对照")
    if max(pct1, pct2) >= 100:
        warnings.append("相对不确定度达到或超过 100%，请优先核查归一化尺度与渐近性")
    return dict(result, eligible=True, code="estimated", reason="已按单调幂律估算，渐近性需另证",
                p=p, extrapolated=ext, gci_fine_pct=pct1, gci_medium_pct=pct2,
                gci_fine_abs=abs1, gci_medium_abs=abs2, ea_fine_pct=x/abs(f1)*100,
                eext_fine_pct=eext)
