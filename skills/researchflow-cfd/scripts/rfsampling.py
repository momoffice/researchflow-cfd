"""Time-axis validation and spectral workflow. Times in seconds, window inclusive."""
import csv
import math
import re
from rfcommon import require, report, sha, text
from rfspectrum import statistics as stats, f32, ulp32, half_check

MAX_N = 1 << 20
RTOL = 1e-6


def number(raw, label, *, positive=False):
    require(isinstance(raw, str) and re.fullmatch(
        r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", raw),
        f"{label} 需要十进制数，允许 e 计数法")
    x = float(raw)
    require(math.isfinite(x) and (x or not re.search("[1-9]", re.split("[eE]",raw)[0])),
            f"{label} 超出浮点数范围")
    require(not positive or x > 0, f"{label} 必须为正")
    return x


def valid_label(raw):
    v = text(raw).strip()
    require(v.casefold() not in {"unknown","n/a","null","none","nan","?","-","待核","未知","待填"},
            "缺少可核实的标识")
    return v


def check_dt(step, spacing):
    require(math.isfinite(spacing) and spacing > 0 and math.isfinite(1/spacing),
            "无效的保存间隔")
    if step is not None:
        require(math.isfinite(step) and step > 0 and step <= spacing*(1+RTOL),
                "固定步长模型中，保存间隔不可小于求解步长")
        k = spacing/step
        require(math.isfinite(k) and k < 2**50 and abs(k-round(k)) <= min(1e-4, RTOL*max(1,k)),
                "保存间隔并非固定求解步长的整数倍，请核实自适应步长或插值输出")
        return round(k)
    return None


def read_series(path, *, expected=None, step=None, start=None, end=None, labels=None,
                time_model="strict"):
    """No sorting, interpolation or deletion. Check the whole file before cutting."""
    require(time_model in ("strict","float32-accumulated"),"时间列精度模型无效")
    single=time_model=="float32-accumulated"
    require(not single or expected is not None,"单精度累计时轴需要明确的保存间隔")
    require(path.suffix.lower() in (".csv",".tsv"), "需要物理时间列的 CSV 或 TSV，不读图片或空间剖面")
    require(0 < path.stat().st_size <= 128*1024*1024, "时序为空或超过 128 MiB")
    labels = labels or {}
    t, y = [], []
    with path.open(encoding="utf-8-sig",newline="") as stream:
        reader = csv.reader(stream,delimiter="\t" if path.suffix.lower()==".tsv" else ",",strict=True)
        keys = [k.strip().lower() for k in next(reader,())]
        require(len(keys)==len(set(keys)) and {"time_s","value"} <= set(keys) <= {"time_s","value",*labels},
                "需要唯一 time_s,value 两列，可另附约定的标识列。请勿将空间坐标或序号当作时间")
        for row in reader:
            n=reader.line_num
            require(len(row)==len(keys), f"时序第 {n} 行为空或列数异常")
            data=dict(zip(keys,(s.strip() for s in row)))
            for key,value in labels.items():
                if key in data:
                    require(data[key]==value, f"时序第 {n} 行 {key} 与声明不一致")
            x=number(data["time_s"],f"第 {n} 行时间")
            require(not t or x>t[-1], f"时序第 {n} 行出现重复、倒序或重启")
            t.append(x)
            y.append(number(data["value"],f"第 {n} 行监测值"))
            require(len(t)<=MAX_N,"时序超过 1048576 点，请按研究设计分窗")
    require(len(t)>=4,"时序少于 4 点")
    observed=(t[-1]-t[0])/(len(t)-1)
    spacing=observed if expected is None else expected
    stride=check_dt(step,spacing)
    tol=RTOL*spacing
    require(max(math.ulp(t[0]), math.ulp(t[-1])) <= tol,
            "时间戳精度不足，请用相对物理时间（秒）")
    worst=drift=0.0
    first_failure=None
    if single:
        model=f32(t[0])
        increment=f32(spacing)
        # A model with spacing-scale loss of precision is too ambiguous,
        # even if some adjacent differences happen to agree.
        require(4*max(ulp32(model),ulp32(f32(t[-1])))<spacing,
                "单精度时间间距过大，无法可靠地区分采样时刻")
    for j in range(1,len(t)):
        err=abs((t[j]-t[j-1])-spacing)
        total=abs((t[j]-t[0])-j*spacing)
        if err>tol or total>tol:
            if first_failure is None:
                first_failure=j+2
            require(single,f"时序第 {j+2} 行与等间隔时轴不符，请核实缺测、保存间隔或时间精度")
        if single:
            previous=model
            model=f32(previous+increment)
            require(previous<model and f32(t[j])==model,
                    f"时序第 {j+2} 行与声明的单精度累计结果不一致")
            cap=min(4*max(ulp32(previous),ulp32(model)),.01*spacing)
            require(err<=cap and total<.25*spacing,
                    f"时序第 {j+2} 行的单精度相邻偏差或累计漂移过大")
        worst=max(worst,err)
        drift=max(drift,total)
    def locate(x, fallback):
        if x is None:return fallback
        require(math.isfinite(x),"统计时刻必须有限")
        j=round((x-t[0])/spacing)
        require(0<=j<len(t),"统计区间越出原始时序")
        # The quarter-step bound identifies a unique index. Only an actual
        # sample or the corresponding nominal instant can anchor a window.
        actual=abs(t[j]-x)<=tol
        nominal=single and abs((x-t[0])-j*spacing)<=tol
        require(actual or nominal,"统计窗口端点不在采样网格上")
        return j
    a,b=locate(start,0),locate(end,len(t)-1)
    require(b-a+1>=4,"窗口应正向且至少含 4 个样本")
    return y[a:b+1], dict(input_n=len(t), first_record=a+1, last_record=b+1,
                           start_s=t[a],end_s=t[b],span_s=t[b]-t[a],sample_count=b-a+1,
                           record_length_s=(b-a+1)*spacing, save_dt_s=spacing,
                           observed_dt_s=observed,max_interval_error_s=worst,
                           time_model=time_model,first_strict_failure_line=first_failure,
                           max_cumulative_error_s=drift,final_drift_s=(t[-1]-t[0])-(len(t)-1)*spacing,
                           solver_dt_s=step, save_stride=stride, sha256=sha(path))


def screen_window(y,axis,detrend,gap,warnings,*,prefix=""):
    if axis["first_strict_failure_line"] is not None:
        warnings.append(prefix+"按声明的单精度累计模型核验时轴，采用给定的保存间隔，原始时间戳未改动")
    halves,check=half_check(y,detrend,gap)
    if check["mean_shift"] or check["fluctuation_change"]:
        warnings.append(prefix+"前后半窗统计量差异较大，请检查启动过渡段和采样时长，尚未判定平稳性")
    return halves,check


def analyse(path,args):
    from rfspectrum import spectrum
    labels={k:valid_label(getattr(args,k)) for k in ("purpose","case","probe","quantity","unit")}
    series,axis=read_series(path,expected=args.save_dt_s, step=args.solver_dt_s,
                            start=args.start_s,end=args.end_s,labels=labels,
                            time_model=getattr(args,"time_model","strict"))
    value_precision=getattr(args,"value_precision","float64")
    result=spectrum(series,axis["save_dt_s"],window=args.window,detrend=args.detrend,
                    nfft=args.nfft,segment=args.segment,overlap=args.overlap,
                    band=tuple(args.band) if args.band is not None else None,
                    value_precision=value_precision)
    warnings=list(result.pop("warnings"))
    if args.save_dt_s is None:
        warnings.append("保存间隔由时间轴推算，请核实是否整段抽样或漏存")
    if args.solver_dt_s is None:
        warnings.append("未给出固定求解步长，不能验证每隔多少步保存")
    if len(series)<32:
        warnings.append("短记录，仅用于描述和敏感性复核")
    peak=result["peak_hz"]
    cycles=peak*axis["record_length_s"] if peak is not None else None
    comparison=None
    if args.compare_windows:
        other="boxcar" if args.window=="hann" else "hann"
        alt=spectrum(series,axis["save_dt_s"],window=other,detrend=args.detrend,
                     nfft=args.nfft,band=args.band,value_precision=value_precision)
        peak2=alt["peak_hz"]
        diff=None if peak is None or peak2 is None else abs(peak2-peak)
        comparison=dict(window=other,peak_hz=peak2,peak_amplitude=alt["peak_amplitude"],
                        shift_hz=diff,warnings=alt["warnings"])
        if diff is None:
            warnings.append("至少一种窗函数未检出可辨谱峰，不能确认峰频稳定性")
        elif diff>0:
            warnings.append("更换窗函数后峰频格点改变，请检查频谱泄漏、记录长度和物理周期")
    split,check=screen_window(series,axis,args.detrend,result["precision"]["carrier_ulp"],warnings)
    if args.format not in ("full","csv","welch-csv"):
        for k in ("frequency_hz","amplitude","psd"):result.pop(k)
        if result["welch"] is not None:
            for k in ("frequency_hz","psd"):result["welch"].pop(k)
    return report("time_series_spectrum",warnings=list(dict.fromkeys(warnings)),
                  source=args.file[0],**labels,axis=axis,spectrum=result,
                  psd_unit="("+labels["unit"]+")²/Hz",peak_cycles=cycles,
                  halves=split,half_check=check,window_check=comparison,
                  stationarity="not_assessed",aliasing="not_excluded")
