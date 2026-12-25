"""Compare engineering measurements by case, or screen paragraphs for numeric changes."""
from collections import Counter
from rfcontext import screen_mentions, differences
from decimal import Decimal, localcontext
import re
import unicodedata as ud
from rfcommon import require, report, table, doc_text

# Canonical dimensions and decimal base-10 exponents. Case-sensitive.
UNITS={"":("scalar",0),"%":("ratio",-2),"ratio":("ratio",0),"fraction":("ratio",0),
       "比例":("ratio",0),"percentage points":("pp",0),"个百分点":("pp",0),
       "°":("deg",0),"deg":("deg",0),"°C":("Celsius",0),"K":("K",0),
       "s":("time",0),"ms":("time",-3),"µs":("time",-6),"Hz":("freq",0),
       "kHz":("freq",3),"Pa":("pressure",0),"kPa":("pressure",3),"MPa":("pressure",6),
       "Pa·s":("viscosity",0),"mPa·s":("viscosity",-3),
       "kg/m3":("density",0),"kg/s":("mass_flow",0),"N/m":("surface_tension",0)}
for prefix,e in [("m",0),("mm",-3),("cm",-2),("µm",-6),("km",3)]:
    for power in (1,2,3):
        label=prefix+(str(power) if power>1 else "")
        UNITS[label]=("length"+str(power),e*power)
        UNITS[label+"/s"]=("length"+str(power)+"/s",e*power)
UNITS["L"]=("length3",-3)
UNITS["mL"]=("length3",-6)
UNITS["µL"]=("length3",-9)
UNITS["L/s"]=("length3/s",-3)
# Never equate shaft speed to a sampled frequency without a physical mapping.
UNITS["rpm"]=UNITS["r/min"]=("rotation_per_min",0)
UNITS.update({"Gs":("magnetic_flux_density",-4),"T":("magnetic_flux_density",0),
              "mT":("magnetic_flux_density",-3),"µT":("magnetic_flux_density",-6),
              "St":("length2/s",-4),"cSt":("length2/s",-6)})
for prefix,power in (("p",-12),("n",-9),("µ",-6),("m",-3),("c",-2),("d",-1),
                     ("h",2),("k",3),("M",6),("G",9)):
    for symbol,dim in (("Pa","pressure"),("Hz","freq"),("N","force"),("s","time")):
        UNITS.setdefault(prefix+symbol,(dim,power))
for unit in ("m3","L","mL","µL"):
    for suffix in ("/s","/min","/h"):
        UNITS[unit+suffix]=("length3/s",UNITS[unit][1])
# The N prefix denotes reference conditions, not the in-situ volume.
for suffix in ("/s","/min","/h"):
    UNITS["Nm3"+suffix]=("std_flow",0)
    UNITS["NL"+suffix]=("std_flow",-3)
for prefix,e in [("",0),("k",3),("M",6)]:
    for symbol,dim in (("W","power"),("W/m2","heat_flux"),("J","energy"),
                       ("J/(kg·K)","specific_heat"),("W/(m·K)","conductivity"),
                       ("W/(m2·K)","heat_transfer"),("Pa/m","pressure_gradient")):
        UNITS[prefix+symbol]=(dim,e)
for u,e in (("µg",-9),("mg",-6),("g",-3),("kg",0),("t",3)):
    UNITS[u]=("mass",e)
    for suffix in ("/s","/min","/h"):
        UNITS[u+suffix]=("mass_flow",e)
for u in ("K","°C"):
    for suffix in ("/s","/min","/h"):
        UNITS[u+suffix]=("temperature_rate",0)
UNITS.update({"g/cm3":("density",3),"bar":("pressure",5),"mbar":("pressure",2),
              "atm":("pressure",0),"cP":("viscosity",-3),"rad":("radian",0),
              "rad/s":("angular_speed",0),"m/s2":("acceleration",0),
              "m2/s2":("specific_energy",0),"m2/s3":("dissipation",0),
              "N":("force",0),"kN":("force",3),"min":("time",0),"h":("time",0)})
# Register only supported engineering families. For instance, N·m has no
# conversion to J here, and Pa/m² is not a pressure gradient.
_PREFIXES={"µ":-6,"m":-3,"c":-2,"d":-1,"":0,"k":3,"M":6,"G":9}
for p,e in _PREFIXES.items():
    UNITS[p+"g"]=("mass",e-3)
    UNITS[p+"J"]=("energy",e)
    UNITS[p+"W"]=("power",e)
    for q,f in _PREFIXES.items():
        UNITS[f"{p}g/{q}m3"]=("density",e-3-3*f)
        UNITS[f"{p}J/({q}g·K)"]=("specific_heat",e-f+3)
        UNITS[f"{p}W/({q}m·K)"]=("conductivity",e-f)
        UNITS[f"{p}W/({q}m2·K)"]=("heat_transfer",e-2*f)
        UNITS[f"{p}W/{q}m2"]=("heat_flux",e-2*f)

NUM=r"[+-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
_SUP=r"[⁺⁻+−-]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+"
_SCI=rf"(?:[ \t]*[×x][ \t]*10(?:\^[+−-]?\d+|{_SUP}))"
SOURCE_NUMBER=NUM.replace("[+-]","[+−-]")+_SCI+"?"
TOKEN=re.compile(r"(?P<p>(?<![a-zA-Z])[pP]\s*(?=[<>!=≤≥≠]))?(?P<op><=|>=|!=|[=<>≤≥≠])?\s*"
                 rf"(?P<v>(?:(?<![\w.])[+-][ \t]+(?=\d|\.\d))?{SOURCE_NUMBER})")
# Keep offsets in the source. Only one-to-one character folds are safe here.
_NUMERIC_FOLD=str.maketrans("−－＋．，Ｅｅ＜＞＝","--+.,Ee<>=")
_SPACE=r"[^\S\r\n]"
_POWER=rf"(?:\^?[+\-−]?\d+|{_SUP})"
_BASE=r"[A-Za-zµμ°Ω%％﹪℃℉KＡ-Ｚａ-ｚ\u3380-\u33df]+"
_ATOM=rf"{_BASE}{_POWER}?"
# Match equivalent single code points directly in the source. Never copy or
# normalize a whole paragraph for each number (㎝ and ℃ expand under NFKC).
_SLASHES="/／∕⁄"
_DOT=".．"
_JOIN=rf"{_SPACE}*[{_SLASHES}·⋅∙*＊×]{_SPACE}*"
_GROUP=rf"[(（]{_SPACE}*{_ATOM}(?:(?:{_JOIN}|{_SPACE}+|[{_DOT}]){_ATOM})*{_SPACE}*[)）]"
_FIRST=re.compile(rf"{_SPACE}*(?P<unit>percentage points(?![A-Za-z])|个百分点|比例|{_ATOM})")
_CONTINUE=re.compile(rf"(?:{_JOIN}|[{_DOT}])(?:{_ATOM}|{_GROUP}{_POWER}?)|{_SPACE}+(?:{_BASE}|{_GROUP}){_POWER}")
_PAIR=re.compile(rf"{_SPACE}+(?P<next>[ms])(?!{_BASE}|{_POWER})")
_PAIRS={("Pa","s"),("mPa","s"),("N","m")}
# A sentence stop and an arithmetic × must never count as dangling operators.
_OPERAND=rf"{_SPACE}*(?:[(（]{_SPACE}*)?[+−-]?(?:\d|\.\d)"
_BAD_GROUP=re.compile(rf"{_JOIN}[(（](?!{_OPERAND})(?:[^)）\n,;；。{_DOT}]|[{_DOT}](?={_BASE})){{0,160}}[)）]?")
_BROKEN=re.compile(rf"{_SPACE}*[{_SLASHES}·⋅∙*＊^](?!{_OPERAND})")
_UNLISTED={"psi","cfm","kcal","Btu","Torr","barG","ppm","wt%","vol%","°F","kWh","mol","NL","Nm3"}
_RANGE=re.compile(rf"(?<![A-Za-z0-9_.,+\-−–—^])({NUM})([-–—])({NUM})(?![0-9.,+\-−–—])")
_AFTER_RANGE=re.compile(r"\s*[=+*/^−-]")


def unit_at(s,end):
    """Return source spelling and end offset, including an unknown compound's powers."""
    m=_FIRST.match(s,end)
    if not m:return "",end
    first=m["unit"]
    start,pos=m.span("unit")
    label=normalize(first)
    known=label in UNITS or label in _UNLISTED
    marked=any(c.isdigit() or c=="^" for c in first)
    pair=_PAIR.match(s,pos)
    if pair and (first,pair["next"]) in _PAIRS:pos=pair.end()
    while (nxt:=_CONTINUE.match(s,pos)):
        dot=nxt[0][0] in _DOT
        if dot:
            # A tight dot is multiplication only before a symbol or power.
            atom=nxt[0][1:]
            if not any(c.isdigit() for c in atom) and normalize(atom) not in UNITS:break
            if pos==m.end() and not known and not marked and (label,normalize(atom)) not in _PAIRS:break
        # A powered extension may follow an engineering symbol, not ordinary
        # words such as "cells in ...". Explicit operators also flag unknowns.
        if pos==m.end() and not known and not marked and nxt[0].lstrip()[0].isalpha():
            break
        pos=nxt.end()
    if known or marked or pos>m.end():
        # Never return an apparently valid numerator for a truncated denominator.
        tail=_BAD_GROUP.match(s,pos) or _BROKEN.match(s,pos)
        if tail:pos=tail.end()
        return s[start:pos],pos
    return "",end


def intervals(s):
    """Only compact, unit-qualified ranges. Keep arithmetic, dates and citations intact."""
    for m in _RANGE.finditer(s):
        unit,end=unit_at(s,m.end())
        if not unit or canonical_unit(unit) not in UNITS:continue
        if re.search(r"[=+*/^−-]\s*$",s[max(0,m.start()-12):m.start()]):continue
        if _AFTER_RANGE.match(s,end):continue
        yield m,unit


def range_spelling(s):
    # Canonical separator only. Do not weaken Word's precision or unit protection.
    out=[];start=0
    for m,_ in intervals(s):
        out.extend((s[start:m.start(2)],"–"))
        start=m.end(2)
    return "".join(out)+s[start:]


WORDS=[r"increas\w*|ris(?:e|es|ing)|higher|增大|升高|增加",
       r"decreas\w*|lower|declin\w*|降低|减小|下降",
       r"frequency|频率|主频",r"amplitude|振幅",r"experiment\w*|实验",
       r"simulation\w*|simulated|仿真|模拟",r"caus(?:e|es|ed|al)|导致",
       r"may|might|possibly|可能",r"\bnot\b|\bno\b|没有|未见|未能|并非"]

_NORMAL_FORM=str.maketrans({"−":"-","≤":"<=","≥":">=","≠":"!=","μ":"µ","⋅":"·","∙":"·","﹪":"%",
                           **{c:"/" for c in _SLASHES}})


def normalize(s):
    s=re.sub(rf"(?:(?<=10)|(?<=[A-Za-zµμ°Ω)]))({_SUP})",r"^\1",s)
    s=ud.normalize('NFKC',s).translate(_NORMAL_FORM)
    s=re.sub(r"([ms])\^([23])",r"\1\2",s)
    return re.sub(r"(?<=\d)\s*(?:×|x)\s*10\^([+-]?\d+)",r"e\1",s)


_FACTOR=re.compile(r"([/·]?)([A-Za-zµ°Ω%]+)(?:\^?([+-]?[0-9]{1,2}))?")


def _factors(expr):
    """Ordered symbols with signed powers. No cancellation or SI reduction."""
    if "/(" in expr and expr.endswith(")"):
        head,_,group=expr[:-1].partition("/(")
        if "/" in group:return ()
        expr=head+"/"+group.replace("·","/")
    result=[]
    pos=0
    while pos<len(expr):
        m=_FACTOR.match(expr,pos)
        if not m or bool(m[1])!=bool(pos):return ()
        result.append((m[2],(-1 if m[1]=="/" else 1)*int(m[3] or "1")))
        pos=m.end()
    return tuple(result)


_REGISTERED={parts:key for key in UNITS if (parts:=_factors(key))}


def canonical_unit(unit):
    # Only an isolated unit span reaches here, never prose or a mantissa.
    clean=re.sub(r"(?<=[A-Za-zµ°Ω%\d)])\.(?=[A-Za-zµ°Ω%(])","·",normalize(unit))
    clean=re.sub(r"\s*([/·*()])\s*",r"\1",clean.replace("×","·")).replace("*","·")
    if clean in UNITS:return clean
    clean=re.sub(r"\s+","·",clean)
    clean=re.sub(r"^([A-Za-zµ]+)·?\(([^/()]+)\)\^?-1$",r"\1/(\2)",clean)
    return _REGISTERED.get(_factors(clean),clean)


def quantity(number,unit):
    require(unit in UNITS,"未支持的单位，需复核 "+unit)
    v=number.replace(",","")
    require(re.fullmatch(NUM,number) and len(v)<=100,"数值格式不支持或超长")
    x=Decimal(v)
    require(x.is_finite() and abs(x.adjusted())<=500,"数值超出支持范围")
    dimension,exponent=UNITS[unit]
    with localcontext() as ctx:
        ctx.prec=110
        factor=3600 if unit.endswith("/h") else 60 if unit.endswith("/min") and unit!="r/min" else 1
        multiplier={"atm":101325,"h":3600,"min":60}.get(unit,1)
        return dimension,x.scaleb(exponent)*multiplier/factor

def extract(s,unknown=None,*,spans=None,side=None,line=1,offset=0):
    out=[]
    # Locate intervals before folding U+2212. Do not insert another unit into
    # the scan buffer: both endpoints refer to one span in the original text.
    ranges={m.start():m for m,_ in intervals(s)}
    scan=s.translate(_NUMERIC_FOLD)
    pos=0
    while (m:=TOKEN.search(scan,pos)):
        interval=ranges.get(m.start("v"))
        values=(interval[1],interval[3]) if interval else (re.sub(r"\s+","",normalize(m["v"])),)
        stop=interval.end() if interval else m.end()
        raw,end=unit_at(s,stop)
        pos=max(stop,end)
        u=canonical_unit(raw)
        if u not in UNITS and unknown is not None:unknown.add(raw)
        for i,v in enumerate(values):
            # Unknown spellings cannot be declared equivalent by normalization.
            q=quantity(v,u) if u in UNITS else ("unknown:"+raw,quantity(v,"")[1])
            p="p" if m["p"] and not i else ""
            op=normalize(m["op"]) if m["op"] and not i else ""
            out.append(((p,op,*q),v,u))
            if spans is not None:
                spans.append(dict(side=side,line=line,start=offset+end-len(raw),end=offset+end,raw=raw))
    return out


def unit_change(before,after):
    """Describe a change of unit scale independently of the numerical values."""
    a,b=canonical_unit(before),canonical_unit(after)
    if a==b or a not in UNITS or b not in UNITS or UNITS[a][0]!=UNITS[b][0]:return None
    left,right=quantity("1",a)[1],quantity("1",b)[1]
    if left==right:return None
    first=next(((x[0],y[0]) for x,y in zip(_factors(a),_factors(b)) if x!=y),(a,b))
    return dict(factor_before=first[0],factor_after=first[1],ratio=format((right/left).normalize(),"f"))


def sig(q):
    def fmt(t):
        p,op,dim,val=t
        return p+op+str(val)+" "+dim
    return [fmt(t) for t in q]

def compare_text(a,b):
    lines=[]
    contexts=[]
    unknown=set()
    unknown_units=[]
    warnings=[]; notes=[]
    for side,p in (("before",a),("after",b)):
        tokens=[];groups=[];flags=Counter();spans=[]
        labels=[]
        for n,para in enumerate(doc_text(p,warnings=warnings,side=side,notes=notes).splitlines(),1):
            labels.extend(screen_mentions(para,n))
            offset=0
            for part in re.split('[;；。]',para):
                terms=extract(part,unknown,spans=spans,side=side,line=n,offset=offset)
                offset+=len(part)+1
                if terms:
                    groups.append(tuple(t[0] for t in terms))
                    tokens.extend(terms)
                for j,rule in enumerate(WORDS):
                    flags[j]+=len(re.findall(rule,part,re.I))
        unknown_units.extend(span for token,span in zip(tokens,spans) if token[2] not in UNITS)
        contexts.append(labels)
        lines.append((tokens,groups,flags,spans))
    before,after=lines
    x,y=[Counter(t[0] for t in side[0]) for side in lines]
    issues=[]
    unit_changes=[]
    if unknown:warnings.append("未知单位，保留原串并逐项核对："+ "、".join(sorted(unknown)))
    if x!=y:
        issues.append("数值、量纲、百分号或比较符改变")
        if len(before[3])==len(after[3]):
            for left,right in zip(before[3],after[3]):
                if left["raw"]==right["raw"]:continue
                change=unit_change(left["raw"],right["raw"])
                if change:unit_changes.append(dict(before=left,after=right,**change))
    if Counter(before[1])!=Counter(after[1]):
        issues.append("段落内数量或对应顺序变化，请逐项核对")
    elif before[1]!=after[1]:
        warnings.append("段落顺序变化，需核对工况归属")
    if before[2]!=after[2]:warnings.append("方向、物理量或因果措辞出现变化")
    shifts=differences(*contexts)
    if shifts:warnings.append("工况、物理量、介质或变化含义不同，请按原句核对指标归属")
    if not x or not y:warnings.append("一侧无可比较的数字")
    changes=[]
    if x==y and Counter(before[0])!=Counter(after[0]):
        dropped=Counter(before[0])-Counter(after[0])
        gained=Counter(after[0])-Counter(before[0])
        for collection,side in ((dropped,"before"),(gained,"after")):
            changes.extend([side,v+u,n] for (_,v,u),n in collection.items())
    if a.suffix.lower()==".docx" or b.suffix.lower()==".docx":
        warnings.append("仅扫描正文文字，未验证公式对象、域、页眉页脚或图中数值")
    return report("numeric_screen",issues,warnings,native_notes=notes,removed=sig((x-y).elements()),
                  added=sig((y-x).elements()),equivalent_notation=changes,
                  unknown_units=unknown_units,unit_changes=unit_changes,context_changes=shifts,
                  tokens=[x.total(),y.total()],case_linkage="requires_structured_table")

def structured(p,*,positions=None):
    signals={}; mandatory={"case","metric","value","unit"}
    lines=[]
    data=table(p,line_numbers=lines)
    require(mandatory <= data[0].keys(),"缺少 case,metric,value,unit")
    for n,row in enumerate(data,1):
        require(row["case"] and row["metric"],"空工况或指标")
        op=normalize(row.pop('op',''))
        require(op in ("","<","<=","=",">",">=","!="),"无效比较符")
        v=normalize(row.pop("value"));raw=row.pop("unit")
        unit=canonical_unit(raw)
        key=tuple(sorted(row.items()))
        require(key not in signals,"同一行标识重复，需增加测点、窗口或重复序号")
        signals[key]=((op,*quantity(v,unit)),v,unit,n)
        if positions is not None:positions[key]=dict(raw=raw,record=n,line=lines[n-1])
    return signals

def compare(a,b):
    if not any(p.suffix.lower() in (".csv",".tsv") for p in (a,b)):
        return compare_text(a,b)
    require(all(p.suffix.lower() in (".csv",".tsv") for p in (a,b)),"两侧需同为结构化表")
    before,after={},{}
    old,new=structured(a,positions=before),structured(b,positions=after)
    issues=[]; equivalent=[]; unit_changes=[]
    for k in sorted(old.keys() | new.keys()):
        left=old.get(k);right=new.get(k)
        item={"key":dict(k),"before":left[1:] if left else None,"after":right[1:] if right else None}
        if left is None or right is None or left[0]!=right[0]:
            issues.append(dict(item,op_before=left[0][0] if left else None,op_after=right[0][0] if right else None))
            if left and right and left[2]!=right[2]:
                change=unit_change(before[k]["raw"],after[k]["raw"])
                if change:unit_changes.append(dict(key=dict(k),before=before[k],after=after[k],**change))
        elif left[1:3]!=right[1:3]:equivalent.append(item)
    return report("bound_measurements",issues,counts=[len(old),len(new)],equivalent=equivalent,
                  unit_changes=unit_changes)
