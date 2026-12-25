"""One verification series per table. Check identity before evaluating any differences."""
import math
import re
import unicodedata
from rfcommon import regular_file, report, require, sha, table
from rfsampling import check_dt, number, read_series, stats, valid_label, screen_window
from rfgci import estimate, withheld

REQUIRED = set("purpose run case mesh cells solver_dt_s save_dt_s start_s end_s probe metric unit method".split())
VARIABLE = set("run value uncertainty series source cost_s".split())
RAW_METRICS = {"mean","rms","fluctuation_rms","peak_to_peak","peak_hz"}


def metric_type(name):
    key=re.sub(r"[\s_\-()\[\]]+","",unicodedata.normalize("NFKC",name).casefold())
    freq=key.removeprefix("fft")
    if freq=="peakhz" or freq.removesuffix("hz") in {
            "peakfrequency","peakfreq","dominantfrequency","dominantfreq","fpeak",
            "主频","峰频","峰值频率","频率","frequency"}:
        return "peak"
    if key in {"rms","fluctuationrms","rootmeansquare","peaktopeak","波动均方根","均方根","峰峰值",
               "脉动均方根","波动rms","标准差","std"}:
        return "nonnegative"
    return "other"


def prepare(path,kind,purpose):
    require(path.suffix.lower() in (".csv",".tsv"),"请提交工况对照 CSV 或 TSV")
    lines=[]
    rows=table(path,line_numbers=lines)
    names=set(rows[0])
    reserved={"p","gci_fine_pct","gci_medium_pct","extrapolated","record","axis","statistics",
              "precision","half_check","halves","source_line","source_sha256","scale_tol","local_ratio","scale_deviation",
              "gci_fine_abs","conservative_gci_fine_pct","conservative_p","conservative_safety_factor",
              "df_hz","save_stride","h","h_m","h_relative","ratio","fine_minus_coarse","absolute","relative_pct"}
    require(not (reserved & names),"需用原始列，请移除结果列 "+str(sorted(reserved & names)))
    require(REQUIRED<=names,"对照表缺列 "+", ".join(sorted(REQUIRED-names)))
    require(len(rows)>=2,"至少需要两级")
    require(len(names & {"value","series"})==1, "仅选用 value 或 series 其中一列")
    varying=VARIABLE | ({"mesh","cells","local_h_m"} if kind=="grid" else {"solver_dt_s"})
    for n,row in enumerate(rows,1):
        require(row["purpose"]==purpose,f"第 {n} 条用途不符，不能混用练习与科研数据")
        for key in sorted(names):
            if key in {"solver_dt_s","save_dt_s","domain_measure","cost_s","local_h_m","formal_order"}:
                row[key]=number(row[key],key,positive=True)
            elif key in {"start_s","end_s","value","uncertainty"}:
                row[key]=number(row[key],key)
            elif key in {"dimension","cells"}:
                require(row[key].isascii() and row[key].isdecimal() and 0<int(row[key])<=2**53,
                        key+" 需为正整数且不超过 2^53")
                row[key]=int(row[key])
            else:
                valid_label(row[key])
        require(row.get("dimension",3) in (2,3),"维度仅支持 2 和 3")
        require("domain_measure" not in row or "dimension" in row,"体积或面积需要明确维度")
        require(row.get("uncertainty",0)>=0, "绝对不确定度上界不得为负")
        require(row["end_s"]>row["start_s"], "统计窗口必须正向")
        if "formal_order" in row:
            require(kind=="grid","仅网格研究支持 formal_order")
        require(row.get("refinement_method") in (None,"structured","unstructured"),"加密方式须为 structured 或 unstructured")
        require(row.get("fs1_25_applicable") in (None,"yes","no"),"fs1_25_applicable 只接受 yes 或 no")
        if "series" in names:
            require(row["metric"] in RAW_METRICS,"原始时序指标不支持")
    require(len({r["run"] for r in rows})==len(rows),"run 必须逐行唯一")
    for key in ("mesh","cells") if kind=="grid" else ("solver_dt_s",):
        require(len({r[key] for r in rows})==len(rows),f"各级 {key} 必须不同，重复试验需先独立评估")
    conflicts=sorted(k for k in names-varying if len({row[k] for row in rows})>1)
    for row,line in zip(rows,lines,strict=True):
        row["source_line"]=line
    return rows,conflicts


def _comparable_summary(root,path,rows):
    # An explicit declaration, a common physical window and a traceable
    # source are required. A generic 'mean' does not prove time weighting.
    first=rows[0]
    if "value" not in first or "source" not in first:
        return False
    if first["metric"] not in ("time_weighted_mean","time_integral"):
        return False
    if not all(math.isclose(r["save_dt_s"],r["solver_dt_s"],rel_tol=1e-12) for r in rows):
        return False
    for row in rows:
        source=regular_file(root,row["source"])
        require(not source.samefile(path) and source.stat().st_size>0,"请提供该级原始积分或加权均值的独立来源")
        row["source_sha256"]=sha(source)
    return True


def attach_signals(root, rows, warnings, args):
    from rfspectrum import precision, spectrum
    value_precision=getattr(args,"value_precision","float64")
    seen=set()
    for row in rows:
        path=regular_file(root,row["series"])
        labels={k:row[k] for k in ("purpose","case","probe","run","unit","mesh")}
        y,axis=read_series(path,expected=row["save_dt_s"],step=row["solver_dt_s"],
                           start=row["start_s"],end=row["end_s"],labels=labels,
                           time_model=getattr(args,"time_model","strict"))
        require(axis["sha256"] not in seen,"多级使用了完全相同的时序文件，请核查来源")
        seen.add(axis["sha256"])
        row["axis"]=axis
        row["statistics"]=stats(y)
        info=precision(y,value_precision)
        row["precision"]=info
        gap=info["carrier_ulp"]
        row["halves"],row["half_check"]=screen_window(y,axis,"mean",gap,warnings,prefix=row["run"]+"：")
        if row["metric"]=="peak_hz":
            result=spectrum(y,axis["save_dt_s"],window="hann",detrend="mean",value_precision=value_precision)
            require(result["peak_hz"] is not None, "该时序无可辨的非零谱峰")
            row["value"]=result["peak_hz"]
            row["df_hz"]=result["df_hz"]
            info.update(result["precision"])
            warnings.extend(result["warnings"])
        else:
            row["value"]=row["statistics"][row["metric"]]
            magnitude=abs(row["value"])
            floor=max(args.zero_tol,32*gap)
            info.update(metric_to_ulp=magnitude/gap, reference_floor=floor,
                        low_precision=magnitude<=64*gap, unresolved=magnitude<=floor)
            if info["low_precision"]:
                warnings.append(f'{row["run"]} 的 {row["metric"]} 不超过原时序 64 个浮点间距，需复核量化精度')
            if info["unresolved"]:
                warnings.append(f'{row["run"]} 的统计量未超过该级有效参照阈值 {floor:.9g}，仅保留描述值与绝对差')
    if rows[0]["metric"]=="peak_hz":
        warnings.append("峰频取去均值后周期 Hann 窗的非零幅值最大格点。相同格点不能证明峰频已收敛")
    warnings.append("时序已按共同物理时窗截取，需另查各级统计稳定性与测点定义")


def pairs(rows,scale,zero_tol,warnings):
    out=[]
    for fine,coarse in zip(rows,rows[1:]):
        change=fine["value"]-coarse["value"]
        require(math.isfinite(change),"差值溢出，请换单位")
        denom=abs(fine["value"])
        pct=None
        floor=max(zero_tol,32*max(math.ulp(r["value"]) for r in (fine,coarse)))
        info=[r["precision"] for r in (fine,coarse) if "precision" in r and r["metric"]!="peak_hz"]
        small_difference=bool(info) and abs(change)<=32*max(p["carrier_ulp"] for p in info)
        if small_difference:
            warnings.append(f'{fine["run"]} 与 {coarse["run"]} 的差值未超过原时序舍入阈值，保留绝对差')
        elif any(p["unresolved"] for p in info):
            warnings.append("相邻级包含无法分辨的原时序统计量，仅报告绝对差")
        elif denom>max(floor,fine.get("uncertainty",0)):
            pct=100*(abs(change)/denom)
        else:
            warnings.append("更细一级的结果为零或与零不可分辨，仅报告绝对差")
        resolved=None
        if "uncertainty" in fine:
            resolved=abs(change)>fine["uncertainty"]+coarse["uncertainty"]
            if not resolved:warnings.append("存在相邻差值未超过两级绝对不确定度上界之和")
        ratio=coarse[scale]/fine[scale] if scale else None
        out.append(dict(fine=fine["run"],coarse=coarse["run"],ratio=ratio,
                        fine_minus_coarse=change,absolute=abs(change),relative_pct=pct,
                        exceeds_combined_bound=resolved))
    return out


def _screen_scales(rows,changes,tol,warnings):
    for j,(fine,coarse,pair) in enumerate(zip(rows,rows[1:],changes),1):
        pair.update(position=j,scale_tol=tol,scale_check="not_verified",
                    local_ratio=None,scale_deviation=None)
        if "local_h_m" not in fine or pair["ratio"] is None:
            continue
        local=coarse["local_h_m"]/fine["local_h_m"]
        global_ratio=pair["ratio"]
        require(0<local<math.inf and 0<global_ratio<math.inf,"尺度比不在数值范围")
        ratio=max(local/global_ratio,global_ratio/local)
        mismatch=ratio>1+tol and not math.isclose(ratio,1+tol,rel_tol=1e-14)
        pair.update(local_ratio=local,scale_deviation=ratio-1,
                    scale_check="scale_mismatch" if mismatch else "within_tolerance")
        if mismatch:
            warnings.append(f'第 {j} 对 {fine["run"]} 与 {coarse["run"]} 局部与全局加密比偏差 {ratio-1:.6%} 超过 {tol:.6%}')


def _check_orders(rows,triplets,warnings):
    checks=[]
    for i,(fine,coarse) in enumerate(zip(triplets,triplets[1:])):
        if not fine["eligible"] or not coarse["eligible"]:
            continue
        center=rows[i+1]["value"]
        radius=coarse["gci_fine_abs"]
        delta=abs(fine["p"]-coarse["p"])
        low,high=center-radius,center+radius
        ext=fine["extrapolated"]
        drift=(delta>.5 and not math.isclose(delta,.5,abs_tol=1e-13,rel_tol=0)) or not low<=ext<=high
        checks.append(dict(fine_runs=fine["runs"],coarse_runs=coarse["runs"],delta_p=delta,
                           extrapolated=ext,coarse_interval=[low,high],drift=drift))
        if drift:
            warnings.append(f'相邻三级组 {fine["runs"]} 和 {coarse["runs"]} 阶次相差 {delta:.8g}，'
                            f'细组外推 {ext:.8g}，粗组细级 GCI 区间 [{low:.8g}, {high:.8g}]，请复核渐近性')
    return checks


def study(root,path,args):
    grid=args.action=="grid"
    name="grid_sensitivity" if grid else "time_step_sensitivity"
    require(math.isfinite(args.zero_tol) and args.zero_tol>=0, "近零阈值必须有限且非负")
    rows,conflicts=prepare(path,args.action,args.purpose)
    shared=dict(purpose=args.purpose,source=args.file[0],sha256=sha(path),
                zero_tol=args.zero_tol,independence="not_assessed",
                resolution_source="series_window" if "series" in rows[0] else "unknown_from_summary")
    warnings=[]
    if "series" not in rows[0]:
        require(getattr(args,"time_model","strict")=="strict" and
                getattr(args,"value_precision","float64")=="float64","时间模型和原值精度需要原始时序")
    if grid:
        tol=getattr(args,"scale_tol",.05)
        require(math.isfinite(tol) and tol>=0,"加密比偏差阈值必须有限且非负")
        formal_order=getattr(args,"formal_order",None)
        if formal_order is not None:
            require(math.isfinite(formal_order) and formal_order>0,"理论阶必须为有限正数")
            require(all(row.get("formal_order",formal_order)==formal_order for row in rows),
                    "命令与表中理论阶不一致")
        else:
            formal_order=rows[0].get("formal_order")
        shared.update(scale_tol=tol,formal_order=formal_order)
    elif conflicts==["save_dt_s"] and _comparable_summary(root,path,rows):
        conflicts=[]
        warnings.append("每步保存的汇总量间隔不同，已记录来源，须复核同窗时间权重和积分方法")
    if conflicts:
        return report(name,["混入了不同的控制条件，请按差异列拆分"],conflicts=conflicts,
                      pairs=[],triplets=[],**shared)
    for i,row in enumerate(rows,1):
        row["record"]=i
        row["save_stride"]=check_dt(row["solver_dt_s"],row["save_dt_s"])
        require((row["end_s"]-row["start_s"])>=row["save_dt_s"]*(1-1e-6),
                "统计窗口不足一个保存间隔")
    if "series" in rows[0]:
        attach_signals(root,rows,warnings,args)
    first=rows[0]
    metric=metric_type(first["metric"])
    unknown_hz=("series" not in first and metric=="other"
                and unicodedata.normalize("NFKC",first["unit"]).casefold()=="hz")
    if unknown_hz:
        warnings.append("未识别的 Hz 指标，仅比较相邻差异。请核实是否为离散峰频，若是请用 peak_hz 复核采样上限")
    if metric=="peak":
        if "series" not in first:
            require(first["unit"]=="Hz","汇总峰频须先统一为 Hz")
        for row in rows:
            nyquist=.5/row["save_dt_s"]
            require(0<row["value"]<=nyquist*(1+1e-14),"峰频应为正且不超过保存数据的奈奎斯特频率")
            if row["value"]>=.8*nyquist:
                warnings.append("峰频接近采样上限，需复核混叠")
        warnings.append("请核对频率格点、窗与分析频带，避免将同一格点解释为相同物理频率")
    if metric=="nonnegative":
        require(all(r["value"]>=0 for r in rows),"均方根、峰峰值及标准差不得为负")
    scale="solver_dt_s"
    basis="s"
    if grid:
        rows.sort(key=lambda row:-row["cells"])
        if "dimension" in first:
            scale="h"
            basis="m" if "domain_measure" in first else "relative"
            for row in rows:
                h=(row.get("domain_measure",1)/row["cells"])**(1/row["dimension"])
                require(h>0 and math.isfinite(h),"代表尺度不可用")
                row["h"]=h
        else:
            scale=None
            basis=None
    else:
        rows.sort(key=lambda row:row["solver_dt_s"])
    changes=pairs(rows,scale,args.zero_tol,warnings)
    if grid:
        _screen_scales(rows,changes,tol,warnings)
    if len(rows)==2:
        warnings.append("仅有两级，仅报告相邻差异，不独立估阶或外推")
    if any(x["absolute"]==0 for x in changes):
        warnings.append("存在相等值，请核对输出精度、信号源和统计定义")
    if any((a["fine_minus_coarse"]>0>b["fine_minus_coarse"]) or
           (b["fine_minus_coarse"]>0>a["fine_minus_coarse"])
           for a,b in zip(changes,changes[1:])):
        warnings.append("差值变号，不能将整组解释为单调收敛")
    triplets=[]
    if grid and not unknown_hz:
        if not scale or not first.get("family") or first.get("refinement")!="systematic":
            warnings.append("GCI 需要明确维度、同一网格族以及系统加密声明。局部加密只能先比较指标")
        elif metric=="peak":
            warnings.append("离散频谱格点不直接用于 GCI，请另选连续统计指标")
        elif "local_h_m" in first and any(a["local_h_m"]>=b["local_h_m"] for a,b in zip(rows,rows[1:])):
            warnings.append("局部网格尺寸未随整体同步减小，暂停 GCI")
        else:
            for i in range(len(rows)-2):
                levels=rows[i:i+3]
                u=[r["uncertainty"] for r in levels] if "uncertainty" in first else None
                mismatches=[pair["position"] for pair in changes[i:i+2] if pair["scale_check"]=="scale_mismatch"]
                if mismatches:
                    est=withheld("scale_mismatch",f"相邻对 {mismatches} 局部与全局尺度失配，暂停全局估阶",
                                 mismatch_positions=mismatches)
                else:
                    gaps=[r["precision"]["carrier_ulp"] for r in levels] if "series" in first else None
                    est=estimate([r["h"] for r in levels],[r["value"] for r in levels],
                                 uncertainty=u,zero_tol=args.zero_tol,formal_order=formal_order,
                                 signal_ulps=gaps,refinement_method=first.get("refinement_method"),
                                 fs_applicable=first.get("fs1_25_applicable"))
                if metric=="nonnegative" and est["eligible"] and est["extrapolated"]<0:
                    est=withheld("negative_limit","外推值为负，与该指标的非负定义冲突，暂停外推与 GCI")
                est.update(runs=[r["run"] for r in levels],start_position=i+1,
                           positions=[i+1,i+2,i+3],records=[r["record"] for r in levels],
                           source_lines=[r["source_line"] for r in levels])
                triplets.append(est)
                if not est["eligible"]:warnings.append(est["reason"])
                warnings.extend(est["warnings"])
    elif not grid:
        if any(x["ratio"]<1.1 for x in changes):
            warnings.append("时间步间距偏小，需核实差异能否分辨")
        if "uncertainty" not in first:
            warnings.append("未给定误差上界，请核实每步迭代误差和统计波动")
    value_unit="Hz" if "series" in first and first["metric"]=="peak_hz" else first["unit"]
    if grid:
        shared["order_checks"]=_check_orders(rows,triplets,warnings)
    return report(name,warnings=list(dict.fromkeys(warnings)),**shared,
                  rows=rows,order="fine_to_coarse",scale_unit=basis,value_unit=value_unit,
                  pairs=changes,triplets=triplets,conflicts=[])
