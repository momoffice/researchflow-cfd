"""Compare engineering measurements by case, or screen paragraphs for numeric changes."""
from collections import Counter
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
UNITS["L/s"]=("length3/s",-3)
UNITS["rpm"]=("rotation_per_min",0)
for unit in ("m3","L","mL"):
    for suffix in ("/s","/min","/h"):
        UNITS[unit+suffix]=("length3/s",UNITS[unit][1])
NUM=r"[+-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
U="|".join(re.escape(x) for x in sorted(UNITS,key=len,reverse=True) if x)
TOKEN=re.compile(r"(?P<p>(?<![a-zA-Z])[pP]\s*(?=[<>!=]))?(?P<op><=|>=|!=|=|<|>)?\s*"
                 rf"(?P<v>{NUM})(?:[ \t]*(?P<u>{U})(?![A-Za-z0-9]))?")
WORDS=[r"increas\w*|ris(?:e|es|ing)|higher|增大|升高|增加",
       r"decreas\w*|lower|declin\w*|降低|减小|下降",
       r"frequency|频率|主频",r"amplitude|振幅",r"experiment\w*|实验",
       r"simulation\w*|simulated|仿真|模拟",r"caus(?:e|es|ed|al)|导致",
       r"may|might|possibly|可能",r"\bnot\b|\bno\b|没有|未见|未能|并非"]

def normalize(s):
    s=re.sub(r"(?<=10)([⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)",r"^\1",s)
    s=ud.normalize('NFKC',s).translate(str.maketrans({"−":"-","≤":"<=","≥":">=","≠":"!=","μ":"µ","⋅":"·","﹪":"%"}))
    s=re.sub(r"([mcµ]?m)\^([23])",r"\1\2",s)
    s=re.sub(r"(?<![A-Za-z])(m?Pa)\s*[·* ]\s*s(?![a-z])",r"\1·s",s)
    return re.sub(r"(?<=\d)\s*(?:×|x)\s*10\^([+-]?\d+)",r"e\1",s)

def quantity(number,unit):
    require(unit in UNITS,"未支持的单位，需复核 "+unit)
    v=number.replace(",","")
    require(re.fullmatch(NUM,number) and len(v)<=100,"数值格式不支持或超长")
    x=Decimal(v)
    require(x.is_finite() and abs(x.adjusted())<=500,"数值超出支持范围")
    dimension,exponent=UNITS[unit]
    with localcontext() as ctx:
        ctx.prec=110
        factor=3600 if unit.endswith("/h") else 60 if unit.endswith("/min") else 1
        return dimension,x.scaleb(exponent)/factor

def extract(s):
    out=[]
    for m in TOKEN.finditer(normalize(s)):
        v=m["v"];u=m["u"] or ""
        q=quantity(v,u)
        out.append((("p" if m["p"] else "",m["op"] or "",*q),v,u))
    return out

def sig(q):
    def fmt(t):
        p,op,dim,val=t
        return p+op+str(val)+" "+dim
    return [fmt(t) for t in q]

def compare_text(a,b):
    lines=[]
    for p in (a,b):
        tokens=[];groups=[];flags=Counter()
        for para in doc_text(p).splitlines():
            for part in re.split('[;；。]',para):
                terms=extract(part)
                if terms:
                    groups.append(tuple(t[0] for t in terms))
                    tokens.extend(terms)
                for j,rule in enumerate(WORDS):
                    flags[j]+=len(re.findall(rule,part,re.I))
        lines.append((tokens,groups,flags))
    before,after=lines
    x,y=[Counter(t[0] for t in side[0]) for side in lines]
    issues=[]; warnings=[]
    if x!=y:
        issues.append("数值、量纲、百分号或比较符改变")
    if Counter(before[1])!=Counter(after[1]):
        issues.append("段落内数量或对应顺序变化，请逐项核对")
    elif before[1]!=after[1]:
        warnings.append("段落顺序变化，需核对工况归属")
    if before[2]!=after[2]:warnings.append("方向、物理量或因果措辞出现变化")
    if not x or not y:warnings.append("一侧无可比较的数字")
    changes=[]
    if x==y and Counter(before[0])!=Counter(after[0]):
        dropped=Counter(before[0])-Counter(after[0])
        gained=Counter(after[0])-Counter(before[0])
        for collection,side in ((dropped,"before"),(gained,"after")):
            changes.extend([side,v+u,n] for (_,v,u),n in collection.items())
    if a.suffix.lower()==".docx" or b.suffix.lower()==".docx":
        warnings.append("仅扫描正文文字，未验证公式对象、域、页眉页脚或图中数值")
    return report("numeric_screen",issues,warnings,removed=sig((x-y).elements()),
                  added=sig((y-x).elements()),equivalent_notation=changes,
                  tokens=[x.total(),y.total()],case_linkage="requires_structured_table")

def structured(p):
    signals={}; mandatory={"case","metric","value","unit"}
    data=table(p)
    require(mandatory <= data[0].keys(),"缺少 case,metric,value,unit")
    for n,row in enumerate(data,1):
        require(row["case"] and row["metric"],"空工况或指标")
        op=normalize(row.pop('op',''))
        require(op in ("","<","<=","=",">",">=","!="),"无效比较符")
        v=normalize(row.pop("value"));unit=normalize(row.pop("unit"))
        key=tuple(sorted(row.items()))
        require(key not in signals,"同一行标识重复，需增加测点、窗口或重复序号")
        signals[key]=((op,*quantity(v,unit)),v,unit,n)
    return signals

def compare(a,b):
    if not any(p.suffix.lower() in (".csv",".tsv") for p in (a,b)):
        return compare_text(a,b)
    require(all(p.suffix.lower() in (".csv",".tsv") for p in (a,b)),"两侧需同为结构化表")
    old,new=structured(a),structured(b)
    issues=[]; equivalent=[]
    for k in sorted(old.keys() | new.keys()):
        left=old.get(k);right=new.get(k)
        item={"key":dict(k),"before":left[1:] if left else None,"after":right[1:] if right else None}
        if left is None or right is None or left[0]!=right[0]:
            issues.append(dict(item,op_before=left[0][0] if left else None,op_after=right[0][0] if right else None))
        elif left[1:3]!=right[1:3]:equivalent.append(item)
    return report("bound_measurements",issues,counts=[len(old),len(new)],equivalent=equivalent)
