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


def withheld(code, reason, **details):
    """All unavailable estimates have the same JSON and CSV shape."""
    return dict(eligible=False, code=code, reason=reason, p=None, extrapolated=None,
                gci_fine_pct=None, gci_medium_pct=None, gci_fine_abs=None,
                gci_medium_abs=None, ea_fine_pct=None, eext_fine_pct=None,
                p_bounds=None, gci_fine_abs_bounds=None, gci_fine_pct_bounds=None,
                pct_bounds_status="not_estimated", interval_sensitive=None,
                conservative_p=None, conservative_safety_factor=None,
                conservative_gci_fine_pct=None, safety_factor=_SAFETY,
                asymptotic_range="not_verified", warnings=[], **details)


def _interval_sensitive(span, lo, hi):
    # Compensate for rounding at the two review thresholds only. This is
    # neither a tolerance on the input nor an error bound for the fitted order.
    def reaches(value, threshold):
        return value >= threshold or math.isclose(value, threshold, rel_tol=1e-12, abs_tol=0.)
    return reaches(span, .5) or (lo > 0 and reaches(hi, 2*lo))


def _bounds(result, f, u, s, x, a, b, low, high, floors, warnings):
    # Fixed ratios, fixed Fs, independent closed input intervals. The order
    # grows with y/x. The absolute correction grows with x and falls with y.
    # The shared middle input therefore has opposite signs at the extrema.
    p_min, p_max = _order(low,a,b), _order(high,a,b)
    x_min, x_max = x-(u[0]+u[1]), x+(u[0]+u[1])
    g_min = _SAFETY*_correction(x_min, p_max*a)
    g_max = _SAFETY*_correction(x_max, p_min*a)
    if not all(math.isfinite(g) and g>0 for g in (g_min,g_max)):
        raise ValueError("扰动界超出浮点范围，请换单位")
    result.update(p_bounds=[p_min,p_max], gci_fine_abs_bounds=[g_min,g_max])
    # Use |f1| at the *same* corner as the numerator. Opposite signs may
    # produce a strictly interior minimum of the percentage even for equal r.
    if any(abs(f[i])-u[i] <= floors[i] for i in (0,1)):
        result["pct_bounds_status"]="near_zero"
        warnings.append("细级或中级扰动区间触及近零阈值，仅给出阶次和绝对 GCI 界")
    elif (f[0]<0)!=(f[1]<0):
        result["pct_bounds_status"]="opposite_signs"
        warnings.append("细中级参照量异号，不能由角点确定百分比 GCI 界")
    else:
        pct=[g_min/abs(f[0]+s*u[0])*100, g_max/abs(f[0]-s*u[0])*100]
        if not all(math.isfinite(v) and v>0 for v in pct):
            raise ValueError("百分比扰动界超出浮点范围，请换单位")
        result.update(gci_fine_pct_bounds=pct, pct_bounds_status="estimated")
    lo,hi=result["gci_fine_pct_bounds"] or result["gci_fine_abs_bounds"]
    sensitive=_interval_sensitive(p_max-p_min,lo,hi)
    result["interval_sensitive"]=sensitive
    if sensitive:
        warnings.append("输入扰动敏感：阶次跨度至少 0.5 或细级 GCI 上界至少为下界的两倍")


def estimate(h, values, *, uncertainty=None, zero_tol=0.0, formal_order=None,
             signal_ulps=None, refinement_method=None, fs_applicable=None):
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
    if formal_order is not None:
        formal_order=_number(formal_order)
        if formal_order<=0:
            raise ValueError("理论阶必须为正数")
    if refinement_method not in (None,"structured","unstructured"):
        raise ValueError("加密方式请用 structured 或 unstructured，未知时省略")
    if fs_applicable not in (None,"yes","no"):
        raise ValueError("fs1_25_applicable 只接受 yes 或 no")
    ulps=(0.,0.,0.) if signal_ulps is None else _three(signal_ulps)
    if min(ulps)<0 or not math.isfinite(64*max(ulps)):
        raise ValueError("原时序分辨间距无效")
    if min(u1, u2, u3, tol) < 0:
        raise ValueError("绝对不确定度上界与近零阈值应为非负数")
    if not 0 < h1 < h2 < h3:
        raise ValueError("尺度必须为正，并按细、中、粗严格递增")
    r21, r32 = h2 / h1, h3 / h2
    if not all(map(math.isfinite, (r21, r32))):
        raise ValueError("加密比超出浮点范围，请检查尺度或单位")

    result = withheld("not_estimated","未估阶",r21=r21,r32=r32,formal_order=formal_order,
                      refinement_method=refinement_method,
                      safety_factor_basis="assumed" if fs_applicable is None else fs_applicable)
    warnings=result["warnings"]

    def stop(code, reason):
        return dict(result, code=code, reason=reason)

    f=(f1,f2,f3)
    if signal_ulps is not None:
        affected=[j+1 for j,(v,gap) in enumerate(zip(f,ulps)) if abs(v)<=max(tol,32*gap)]
        if affected:
            return stop("zero_reference",f"细至粗第 {affected} 级结果未超过原时序精度或近零阈值，暂停估阶")
        if any(abs(v)<=64*gap for v,gap in zip(f,ulps)):
            warnings.append("统计量接近原时序量化精度，估算仅供复核")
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
    value_rounding=32*max(map(math.ulp,f))
    rounding=max(value_rounding,32*max(ulps))
    result["difference_floor"]=rounding
    if min(x, y) <= rounding:
        return stop("flat", "至少一对结果相同或差值未超过统计值或原时序的舍入阈值，无法估阶")
    if x <= noise21 or y <= noise32:
        return stop("unresolved_difference", "相邻差值未超过两级绝对不确定度上界之和")
    if min(x-noise21,y-noise32)<=rounding:
        return stop("unresolved_difference", "输入扰动范围内相邻差值可能无法与舍入误差区分")
    if (d21 < 0) != (d32 < 0):
        return stop("oscillatory", "差值变号，序列呈振荡，不适用单调外推")
    floors=[max(tol,value_rounding,32*d) for d in ulps]
    if abs(f1) <= max(floors[0], u1) or abs(f2) <= max(floors[1], u2):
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
    low=high=target
    if noise21 or noise32:
        # For monotone inputs the middle level affects the differences with
        # opposite signs. The extrema are attained at the interval endpoints.
        if not all(math.isfinite(v) for v in (x+noise21,y+noise32,abs(f1)+u1,abs(f2)+u2,abs(f3)+u3)):
            return stop("numeric_range","扰动端点超出数值范围")
        low=math.log((y-noise32)/(x+noise21))
        high=math.log((y+noise32)/(x-noise21))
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
        result["pct_bounds_status"]="missing_uncertainty"
        warnings.append("未提供各级绝对不确定度上界，需另核迭代误差和统计波动")
    else:
        _bounds(result,f,(u1,u2,u3),1 if d21>0 else -1,x,a,b,low,high,floors,warnings)
    # The comparison is a separate sensitivity scenario, never a substitute
    # for the observed solution or a claim of compliance with a standard.
    limit_order=(formal_order is not None and p>formal_order and
                 not math.isclose(p,formal_order,rel_tol=1e-12))
    review_factor=refinement_method=="unstructured" or fs_applicable=="no"
    if limit_order or review_factor:
        pc=formal_order if limit_order else p
        if pc*a==0:
            raise ValueError("理论阶过小，无法计算敏感性对照")
        compare=3*abs(_correction(d21,pc*a))/abs(f1)*100
        if not math.isfinite(compare) or compare<=0:
            raise ValueError("敏感性对照超出浮点范围")
        result.update(conservative_p=pc,conservative_safety_factor=3.,
                      conservative_gci_fine_pct=compare)
        if limit_order:
            warnings.append("观测阶高于声明的理论阶，单列理论阶和 Fs=3 的敏感性对照")
        if review_factor:
            result["safety_factor_basis"]="requires_review"
            warnings.append("声明了非结构化加密或安全系数依据不足，须核实 Fs=1.25 的适用性，另列 Fs=3 对照")
    if p < 1 - 1e-10 or p > 3 + 1e-10:
        warnings.append("观测阶超出 1 至 3，请与离散格式的理论阶及更多层级对照")
    if max(pct1, pct2) >= 100:
        warnings.append("相对不确定度达到或超过 100%，请优先核查归一化尺度与渐近性")
    return dict(result, eligible=True, code="estimated", reason="已按单调幂律估算，渐近性需另证",
                p=p, extrapolated=ext, gci_fine_pct=pct1, gci_medium_pct=pct2,
                gci_fine_abs=abs1, gci_medium_abs=abs2, ea_fine_pct=x/abs(f1)*100,
                eext_fine_pct=eext)
