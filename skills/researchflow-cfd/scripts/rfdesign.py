"""Offline check of a declared equal-level, strength-two orthogonal array."""
from collections import Counter
from decimal import Decimal, localcontext
from itertools import combinations
import re
from rfcommon import table,require,report,sha


def design(path,response,levels):
    response=response.strip().lower()
    names={"case","pdf","source"}
    require(type(levels) is int and 2<=levels<=128,"共同水平数应为 2 至 128")
    lines=[]
    rows=table(path,line_numbers=lines)
    require(len(rows)<=50000,"正交表过大")
    require(response not in names and {"case",response}<=rows[0].keys(),"需有 case 和响应列")
    factors=[k for k in rows[0] if k not in names|{response}]
    require(2<=len(factors)<=24,"需有 2 至 24 个因子列")
    issues=[]; warnings=[]; unique={}; repeated=[]
    evidence=dict(rows=len(rows),source_sha256=sha(path),response=response,
                  factors=factors,levels=levels,duplicates=repeated)
    for line,row in zip(lines,rows):
        case=row["case"]
        require(case and all(row[k] for k in factors),f"第 {line} 行编号或因子为空")
        raw=row[response]
        require(len(raw)<=36 and re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d{1,3})?",raw),
                f"第 {line} 行响应应为有限数值")
        item=(tuple(row[k] for k in factors),Decimal(raw))
        if case in unique:
            first,prior=unique[case]
            repeated.append(dict(case=case,first=first,line=line,same=item==prior))
            if item!=prior:issues.append(dict(case=case,line=line,problem="同编号的因子或响应冲突"))
        else:
            unique[case]=(line,item)
    count=evidence["unique_cases"]=len(unique)
    if repeated:warnings.append("编号重复，保留原行定位。仅在同号同值属于排版重复的假设下，按每个编号一次计算")
    if issues:
        return report("orthogonal_design",issues,warnings,**evidence)
    entries=[x for _,x in unique.values()]
    if all(re.fullmatch(r"[1-9]\d{0,8}",k) for k in unique):
        ids=sorted(map(int,unique))
        gaps=[[i+1,j-1] for i,j in zip(ids,ids[1:]) if j-i>1]
        if gaps:
            evidence["number_gaps"]=gaps
            warnings.append("编号存在内部断档，请回查续表和试验清单")
    columns=list(zip(*(v for v,y in entries)))
    for name,col in zip(factors,columns):
        freq=Counter(col)
        if len(freq)!=levels or len(set(freq.values()))!=1:
            issues.append(dict(factor=name,problem="水平数或水平频次不符",actual_levels=len(freq)))
    checked=0
    for a,b in combinations(range(len(columns)),2):
        freq=Counter(zip(columns[a],columns[b]))
        checked+=1
        if len(freq)!=levels**2 or len(set(freq.values()))!=1:
            issues.append(dict(factors=[factors[a],factors[b]],problem="两列水平组合缺失或不等频",actual_pairs=len(freq)))
    evidence["pairs_checked"]=checked
    if not issues:
        evidence["basis"]="one_per_case_conditional" if repeated else "each_row"
        with localcontext() as ctx:
            ctx.prec=2048  # accumulate printed inputs before rounding the division
            effects={}
            for name,col in zip(factors,columns):
                totals=Counter()
                for level,(_,value) in zip(col,entries):
                    totals[level]+=value
                def average(total):
                    with localcontext() as display:
                        display.prec=16
                        return str((total/(count//levels)).normalize())
                spread=max(totals.values())-min(totals.values())
                effects[name]=dict(means={k:average(v) for k,v in totals.items()},range=average(spread))
            evidence["effects"]=effects
            vals={case:pair[1] for case,(_,pair) in unique.items()}
            for tag,func in [("min_observed",min),("max_observed",max)]:
                best=func(vals.values())
                evidence[tag]=dict(value=str(best),cases=[k for k,v in vals.items() if v==best])
    return report("orthogonal_design",issues,warnings,**evidence)
