"""One verification series per table. Check identity before evaluating any differences."""
import math
import re
import unicodedata
from rfcommon import regular_file, report, require, sha, table
from rfsampling import check_dt, number, read_series, stats, valid_label
from rfgci import estimate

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
    rows=table(path)
    names=set(rows[0])
    reserved={"p","gci_fine_pct","gci_medium_pct","extrapolated","record","axis","statistics",
              "df_hz","save_stride","h","h_m","h_relative","ratio","fine_minus_coarse","absolute","relative_pct"}
    require(not (reserved & names),"需用原始列，请移除结果列 "+str(sorted(reserved & names)))
    require(REQUIRED<=names,"对照表缺列 "+", ".join(sorted(REQUIRED-names)))
    require(len(rows)>=2,"至少需要两级")
    require(len(names & {"value","series"})==1, "仅选用 value 或 series 其中一列")
    varying=VARIABLE | ({"mesh","cells","local_h_m"} if kind=="grid" else {"solver_dt_s"})
    for n,row in enumerate(rows,1):
        require(row["purpose"]==purpose,f"第 {n} 条用途不符，不能混用练习与科研数据")
        for key in sorted(names):
            if key in {"solver_dt_s","save_dt_s","domain_measure","cost_s","local_h_m"}:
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
        if "series" in names:
            require(row["metric"] in RAW_METRICS,"原始时序指标不支持")
    require(len({r["run"] for r in rows})==len(rows),"run 必须逐行唯一")
    for key in ("mesh","cells") if kind=="grid" else ("solver_dt_s",):
        require(len({r[key] for r in rows})==len(rows),f"各级 {key} 必须不同，重复试验需先独立评估")
    conflicts=sorted(k for k in names-varying if len({row[k] for row in rows})>1)
    return rows,conflicts


def attach_signals(root, rows, warnings):
    from rfspectrum import spectrum
    seen=set()
    for row in rows:
        path=regular_file(root,row["series"])
        labels={k:row[k] for k in ("purpose","case","probe","run","unit","mesh")}
        y,axis=read_series(path,expected=row["save_dt_s"],step=row["solver_dt_s"],
                           start=row["start_s"],end=row["end_s"],labels=labels)
        require(axis["sha256"] not in seen,"多级使用了完全相同的时序文件，请核查来源")
        seen.add(axis["sha256"])
        row["axis"]=axis
        row["statistics"]=stats(y)
        if row["metric"]=="peak_hz":
            result=spectrum(y,axis["save_dt_s"],window="hann",detrend="mean")
            require(result["peak_hz"] is not None, "该时序无可辨的非零谱峰")
            row["value"]=result["peak_hz"]
            row["df_hz"]=result["df_hz"]
            warnings.extend(result["warnings"])
        else:
            row["value"]=row["statistics"][row["metric"]]
    if rows[0]["metric"]=="peak_hz":
        warnings.append("峰频取去均值后周期 Hann 窗的非零幅值最大格点。相同格点不能证明峰频已收敛")
    warnings.append("时序已按共同物理时窗截取，需另查各级统计稳定性与测点定义")


def pairs(rows,scale,zero_tol,warnings):
    out=[]
    floor=max(zero_tol,32*max(math.ulp(r["value"]) for r in rows))
    for fine,coarse in zip(rows,rows[1:]):
        change=fine["value"]-coarse["value"]
        require(math.isfinite(change),"差值溢出，请换单位")
        denom=abs(fine["value"])
        pct=None
        if denom>max(floor,fine.get("uncertainty",0)):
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


def study(root,path,args):
    grid=args.action=="grid"
    name="grid_sensitivity" if grid else "time_step_sensitivity"
    require(math.isfinite(args.zero_tol) and args.zero_tol>=0, "近零阈值必须有限且非负")
    rows,conflicts=prepare(path,args.action,args.purpose)
    shared=dict(purpose=args.purpose,source=args.file[0],sha256=sha(path),
                zero_tol=args.zero_tol,independence="not_assessed")
    if conflicts:
        return report(name,["混入了不同的控制条件，请按差异列拆分"],conflicts=conflicts,
                      pairs=[],triplets=[],**shared)
    warnings=[]
    for i,row in enumerate(rows,1):
        row["record"]=i
        row["save_stride"]=check_dt(row["solver_dt_s"],row["save_dt_s"])
        require((row["end_s"]-row["start_s"])>=row["save_dt_s"]*(1-1e-6),
                "统计窗口不足一个保存间隔")
    if "series" in rows[0]:
        attach_signals(root,rows,warnings)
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
                est=estimate([r["h"] for r in levels],[r["value"] for r in levels],
                             uncertainty=u,zero_tol=args.zero_tol)
                if metric=="nonnegative" and est["eligible"] and est["extrapolated"]<0:
                    est.update(eligible=False,code="negative_limit",
                               reason="外推值为负，与该指标的非负定义冲突，暂停外推与 GCI",
                               p=None,extrapolated=None,gci_fine_pct=None,gci_medium_pct=None,
                               gci_fine_abs=None,gci_medium_abs=None,eext_fine_pct=None)
                est["runs"]=[r["run"] for r in levels]
                triplets.append(est)
                if not est["eligible"]:warnings.append(est["reason"])
                warnings.extend(est["warnings"])
            if len(triplets)>1:
                warnings.append("列出所有相邻三级，核对各组阶次与外推值稳定性，不能只挑一组")
    elif not grid:
        if any(x["ratio"]<1.1 for x in changes):
            warnings.append("时间步间距偏小，需核实差异能否分辨")
        if "uncertainty" not in first:
            warnings.append("未给定误差上界，请核实每步迭代误差和统计波动")
    value_unit="Hz" if "series" in first and first["metric"]=="peak_hz" else first["unit"]
    return report(name,warnings=list(dict.fromkeys(warnings)),**shared,
                  rows=rows,order="fine_to_coarse",scale_unit=basis,value_unit=value_unit,
                  pairs=changes,triplets=triplets,conflicts=[])
