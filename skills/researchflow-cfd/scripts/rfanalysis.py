"""Phase-three CLI arguments and numeric, Origin-importable CSV views."""
import csv
import io
import math
from pathlib import Path
from rfcommon import require


def register(commands):
    for mode,help_text in [("grid","网格敏感性和有条件的三级 GCI"),
                           ("timestep","固定网格下的时间步敏感性"),("fft","时轴检查、RMS、FFT、PSD 和 Welch")]:
        sub=commands.add_parser(mode,help=help_text,description=help_text)
        sub.add_argument("--root",required=True,type=Path)
        sub.add_argument("file",nargs=1,help="项目根目录内的 CSV 或 TSV")
        sub.add_argument("--purpose",required=True,choices=("exercise","research"))
        sub.add_argument("--time-model", choices=("strict", "float32-accumulated"), default="strict",
                         help="单精度逐步累计时间仅在已知保存间隔和来源时使用")
        sub.add_argument("--value-precision", choices=("float64", "float32"), default="float64",
                         help="原始监测值的存储精度，与时间列独立")
        if mode=="fft":
            sub.add_argument("--format",choices=("json","full","csv","welch-csv"),default="json")
            for key in ("case","probe","quantity","unit"):
                sub.add_argument("--"+key,required=True)
            for key in ("solver-dt-s","save-dt-s","start-s","end-s"):
                sub.add_argument("--"+key,type=float)
            for key in ("nfft","segment","overlap"):
                sub.add_argument("--"+key,type=int)
            sub.add_argument("--band",type=float,nargs=2,metavar=("LOW_HZ","HIGH_HZ"))
            sub.add_argument("--compare-windows",action="store_true",help="同时核查另一种窗下的峰频")
            sub.add_argument("--window",choices=("hann","boxcar"),default="hann")
            sub.add_argument("--detrend",choices=("mean","none","linear"),default="mean")
        else:
            sub.add_argument("--format",choices=("json","csv"),default="json")
            sub.add_argument("--zero-tol",type=float,default=0,help="参照量近零阈值，与结果同单位")
            if mode=="grid":
                sub.add_argument("--scale-tol",type=float,default=.05, help="局部和全局加密比的对称相对偏差阈值")
                sub.add_argument("--formal-order",type=float,help="有方法依据的正理论阶，缺省不假设")


def run_analysis(root,path,args):
    from rfsampling import analyse
    from rfstudy import study
    data=analyse(path,args) if args.action=="fft" else study(root,path,args)
    def check(obj):
        if isinstance(obj,dict):
            for v in obj.values():check(v)
        elif isinstance(obj,(tuple,list)):
            for v in obj:check(v)
        elif isinstance(obj,float):
            require(math.isfinite(obj),"运算超出浮点范围，请换单位")
    check(data)
    return data


def origin_table(data,mode):
    """Fixed header, numerical values and categorical purpose. No text formulas."""
    buf=io.StringIO(newline="")
    w=csv.writer(buf,lineterminator="\n")
    purpose=data["purpose"]
    if "spectrum" in data:
        spec=data["spectrum"]
        keys=["frequency_hz","amplitude","psd"]
        if mode=="welch-csv":
            spec=spec["welch"]
            require(spec is not None,"Welch 导出需指定 --segment")
            keys.remove("amplitude")
        w.writerow([*keys,"purpose"])
        for row in zip(*(spec[k] for k in keys),strict=True):
            w.writerow([*row,purpose])
    else:
        grid=data["scope"]=="grid_sensitivity"
        x="cells" if grid else "solver_dt_s"
        h="h_m" if data["scale_unit"]=="m" else "h_relative"
        keys=[x,"value","uncertainty"]
        if grid:keys.extend([h,"local_h_m"])
        keys+=["cost_s","ratio","fine_minus_coarse","absolute","relative_pct"]
        if grid:
            keys+=["local_ratio","scale_deviation","scale_tol","code","p","gci_fine_pct",
                   "gci_medium_pct","gci_fine_abs","extrapolated","formal_order",
                   "conservative_p","conservative_safety_factor","conservative_gci_fine_pct"]
            for name in ("p","gci_fine_abs","gci_fine_pct"):
                keys.extend((name+"_min",name+"_max"))
        keys+=["record","source_line","purpose"]
        w.writerow(keys)
        for i,row in enumerate(data["rows"]):
            v={k:row.get(k) for k in (x,"value","uncertainty","local_h_m","cost_s","record","source_line","purpose")}
            if grid:v[h]=row.get("h")
            if i<len(data["pairs"]):v.update(data["pairs"][i])
            if i<len(data["triplets"]):
                triplet=data["triplets"][i]
                require(triplet["start_position"]==i+1 and triplet["records"][0]==row["record"],
                        "三级组与排序行不一致，停止导出")
                v.update(triplet)
                for name in ("p","gci_fine_abs","gci_fine_pct"):
                    limits=triplet[name+"_bounds"]
                    if limits is not None:
                        v[name+"_min"],v[name+"_max"]=limits
            w.writerow([v.get(k) for k in keys])
    return buf.getvalue()
