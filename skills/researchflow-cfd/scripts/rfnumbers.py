"""Compare engineering measurements by case, or screen paragraphs for numeric changes."""
from collections import Counter
from rfcontext import mentions, differences, UP, DOWN
from decimal import Decimal, localcontext
import re
import unicodedata as ud
from rfcommon import require, report, table, doc_text

# Canonical dimensions and decimal base-10 exponents. Case-sensitive.
UNITS={"":("scalar",0),"%":("ratio",-2),"ratio":("ratio",0),"fraction":("ratio",0),
       "比例":("ratio",0),"percentage points":("pp",0),"个百分点":("pp",0),
       "°":("deg",0),"deg":("deg",0),"°C":("Celsius",0),"K":("K",0),
       "fs":("time",-15),"s":("time",0),"ms":("time",-3),"µs":("time",-6),"Hz":("freq",0),
       "kHz":("freq",3),"Pa":("pressure",0),"kPa":("pressure",3),"MPa":("pressure",6),
       "Pa·s":("viscosity",0),"mPa·s":("viscosity",-3),
       "kg/m3":("density",0),"kg/s":("mass_flow",0),"N/m":("surface_tension",0)}
# Keep am/pm even at clock-like values. Identical spellings compare equally,
# but a small physical length must never lose its unit due to the time of day.
for prefix,e in [("am",-18),("fm",-15),("pm",-12),("nm",-9),("µm",-6),
                 ("mm",-3),("cm",-2),("dm",-1),("m",0),("km",3)]:
    for power in (1,2,3):
        label=prefix+(str(power) if power>1 else "")
        UNITS[label]=("length"+str(power),e*power)
        UNITS[label+"/s"]=("length"+str(power)+"/s",e*power)
# Never equate shaft speed to a sampled frequency without a physical mapping.
UNITS["rpm"]=UNITS["r/min"]=("rotation_per_min",0)
UNITS.update({"Gs":("magnetic_flux_density",-4),"T":("magnetic_flux_density",0),
              "mT":("magnetic_flux_density",-3),"µT":("magnetic_flux_density",-6),
              "St":("length2/s",-4),"cSt":("length2/s",-6)})
for prefix,power in (("p",-12),("n",-9),("µ",-6),("m",-3),("c",-2),("d",-1),
                     ("h",2),("k",3),("M",6),("G",9)):
    for symbol,dim in (("Pa","pressure"),("Hz","freq"),("N","force"),("s","time")):
        UNITS.setdefault(prefix+symbol,(dim,power))
# Restrict automatic scaling to the supported engineering prefix range.
# The litre is 10^-3 m³. Rates keep the same scale before time conversion.
_SI={"f":-15,"p":-12,"n":-9,"µ":-6,"m":-3,"c":-2,"d":-1,"":0,
     "da":1,"h":2,"k":3,"M":6,"G":9,"T":12}
for prefix,e in _SI.items():
    # Compare electron volts across prefixes only, without rounding into joules.
    UNITS[prefix+"eV"]=("electron_volt",e)
    for symbol,dim in (("L","length3"),("V","voltage"),("A","current"),
                       ("Ω","resistance"),("mol","amount")):
        scale=e-3 if symbol=="L" else e
        UNITS[prefix+symbol]=(dim,scale)
        for suffix in ("/s","/min","/h"):
            UNITS[prefix+symbol+suffix]=(dim+"/s",scale)
# The N prefix denotes reference conditions, not the in-situ volume.
for suffix in ("/s","/min","/h"):
    UNITS["Nm3"+suffix]=("std_flow",0)
    UNITS["NL"+suffix]=("std_flow",-3)
for prefix,e in [("",0),("k",3),("M",6)]:
    for symbol,dim in (("W","power"),("W/m2","heat_flux"),("J","energy"),
                       ("J/(kg·K)","specific_heat"),("W/(m·K)","conductivity"),
                       ("W/(m2·K)","heat_transfer"),("Pa/m","pressure_gradient")):
        UNITS[prefix+symbol]=(dim,e)
for u,e in (("fg",-18),("pg",-15),("ng",-12),("µg",-9),("mg",-6),("g",-3),("kg",0),("t",3)):
    UNITS[u]=("mass",e)
    for suffix in ("/s","/min","/h"):
        UNITS[u+suffix]=("mass_flow",e)
for time in ("s","min","h"):
    UNITS["m3/"+time]=("length3/s",0)
    # Register surface flux explicitly. Do not reduce it to a velocity.
    for unit in ("m3","kg",*(p+"L" for p in _SI)):
        dim,e=UNITS[unit]
        UNITS[f"{unit}/(m2·{time})"]=(dim+"/area/s",e)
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
_PREFIXES={"f":-15,"p":-12,"n":-9,"µ":-6,"m":-3,"c":-2,"d":-1,"":0,"k":3,"M":6,"G":9}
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
_INDEX=rf"(?:\^[+−-]?\d+|{_SUP})"
SOURCE_NUMBER=NUM.replace("[+-]","[+−-]")+rf"(?:(?:[ \t]*[×x][ \t]*10)?{_INDEX})?"
TOKEN=re.compile(r"(?P<p>(?<![a-zA-Z])[pP]\s*(?=[<>!=≤≥≠]))?(?P<op><=|>=|!=|[=<>≤≥≠]|[~～∼])?\s*"
                 rf"(?P<v>(?:(?<![\w.])[+-][ \t]+(?=\d|\.\d))?{SOURCE_NUMBER})")
# Keep offsets in the source. Only one-to-one character folds are safe here.
_NUMERIC_FOLD=str.maketrans("−－＋．，Ｅｅ＜＞＝","--+.,Ee<>=")
_SPACE=r"[^\S\r\n]"
_POWER=rf"(?:\^?[+\-−]?\d+|{_SUP})"
_BASE=r"[A-Za-zµμ°ΩΩ‰%％﹪℃℉KＡ-Ｚａ-ｚ\u3380-\u33df]+"
_ATOM=rf"(?:[A-Za-zµμ]+\d+[A-Za-z][A-Za-z0-9]*|{_BASE}{_POWER}?)"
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
_PRODUCT=re.compile(rf"{_SPACE}*[xX]{_OPERAND}")
_BAD_GROUP=re.compile(rf"{_JOIN}[(（](?!{_OPERAND})(?:[^)）\n,;；。{_DOT}]|[{_DOT}](?={_BASE})){{0,160}}[)）]?")
_BROKEN=re.compile(rf"{_SPACE}*[{_SLASHES}·⋅∙*＊^](?!{_OPERAND})")
_UNLISTED={"psi","cfm","kcal","Btu","Torr","barG","ppm","wt%","vol%","°F","kWh","NL","Nm3",
           "dB","dBA","dBC","PaG","PaA","barA","psig","psia","ppb","at%","mol%"}
# Match the entire lower-case symbol, never a prefix of a prose word.
_SI_SYMBOL=re.compile(r"(?:[qrzyafpnµmcdhkMGTPEZYRQ]|da)(?:[A-Z].*|m|g|s|mol|rad|sr|cd|lm|lx|bar|kat|eV|l)")
_RANGE_BODY=rf"(?<![A-Za-z0-9_.,+\-−–—^])({NUM})([-–—]|[ \t]*[~～∼][ \t]*)({NUM})"
_RANGE=re.compile(_RANGE_BODY+r"(?![0-9.,+\-−–—])")
_SCOPE_RANGE=re.compile(_RANGE_BODY+r"(?![0-9+\-−–—]|[.,]\d)")
_AFTER_RANGE=re.compile(r"\s*[=+*/^−-]")


# Spatial descriptors are identifiers. Do not consume unit compounds or
# interpret decimal suffixes, powers and signed values as descriptors.
SPACE_DIM=re.compile(r"(?<![\w.+−–—^/-])[123][Dd](?![\w⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻])"
                     rf"(?!{_SPACE}*[{_SLASHES}·⋅∙*＊^])",re.ASCII)


def unit_at(s,end):
    """Return source spelling and end offset, including an unknown compound's powers."""
    if end and SPACE_DIM.match(s,end-1):return "",end
    if _PRODUCT.match(s,end):return "",end
    m=_FIRST.match(s,end)
    if not m:return "",end
    first=m["unit"]
    start,pos=m.span("unit")
    label=normalize(first)
    # A separate English "as" can introduce prose. Keep attached, powered,
    # compound and standalone time symbols under the normal unit guard.
    if (first=="as" and start>end and re.match(r"[^\S\r\n]+[A-Za-z]",s[pos:])
            and not _CONTINUE.match(s,pos)):
        return "",end
    known=label in UNITS or label in _UNLISTED
    # Preserve unlisted symbols without consuming ordinary count nouns.
    attached=start==end and not re.fullmatch(r"st|nd|rd|th",first,re.I)
    marked=(attached or _SI_SYMBOL.fullmatch(label)
            or any(c.isdigit() or c in "^°ΩΩ‰%％µμ" for c in first))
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


def intervals(s,*,scope=False):
    """Only scope anchors may also express unitless, unsigned decimal ranges."""
    for m in (_SCOPE_RANGE if scope else _RANGE).finditer(s):
        unit,end=unit_at(s,m.end())
        if unit:
            if canonical_unit(unit) not in UNITS:continue
        elif not (scope and all(re.fullmatch(r"\d+\.\d+",m[i]) for i in (1,3))
                  and not re.match(r"[a-zA-Z_⁰¹²³⁴⁵⁶⁷⁸⁹]",s[end:end+1])):
            continue
        # Only the ASCII hyphen doubles as subtraction here. U+2212 is never a separator.
        guard=r"[=+*/^−-]\s*$" if m[2]=="-" else r"[+*/^−-]\s*$"
        if re.search(guard,s[max(0,m.start()-12):m.start()]):continue
        if _AFTER_RANGE.match(s,end):continue
        yield m,unit


def range_spelling(s):
    # Canonical separator only. Do not weaken Word's precision or unit protection.
    out=[];start=0
    for m,_ in intervals(s):
        # Preserve control characters for the Word formatting guard.
        sep=re.sub(r"[~～∼–—-]","–",m[2].replace(" ",""))
        out.extend((s[start:m.start(2)],sep))
        start=m.end(2)
    return "".join(out)+s[start:]


WORDS=[UP,DOWN,r"frequency|频率|主频",r"amplitude|振幅",
       r"\b(?:experiments?|experimental|measured)\b|实验|实测",
       r"\bsimulat(?:ions?|ed)\b|仿真|模拟",r"caus(?:e|es|ed|al)|导致",
       r"may|might|possibly|可能",r"\bpersist(?:s|ed)?\b",r"\bnot\b|\bno\b|没有|未见|未能|并非|尚未"]

_NORMAL_FORM=str.maketrans({"−":"-","≤":"<=","≥":">=","≠":"!=","μ":"µ","⋅":"·","∙":"·","﹪":"%",
                           **{c:"/" for c in _SLASHES}})


def normalize(s):
    s=re.sub(rf"(?<=[\dA-Za-zµμ°Ω)])({_SUP})",r"^\1",s)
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


def _unit_key(expr):
    """Canonicalize the denominator product only, without cancelling factors."""
    parts=_factors(expr)
    return tuple(p for p in parts if p[1]>=0)+tuple(sorted(p for p in parts if p[1]<0))


_REGISTERED={parts:key for key in UNITS if (parts:=_unit_key(key))}


def canonical_unit(unit):
    # Only an isolated unit span reaches here, never prose or a mantissa.
    clean=re.sub(r"(?<=[A-Za-zµ°Ω%\d)])\.(?=[A-Za-zµ°Ω%(])","·",normalize(unit))
    clean=re.sub(r"\s*([/·*()])\s*",r"\1",clean.replace("×","·")).replace("*","·")
    if clean in UNITS:return clean
    clean=re.sub(r"\s+","·",clean)
    clean=re.sub(r"^([A-Za-zµ]+)·?\(([^/()]+)\)\^?-1$",r"\1/(\2)",clean)
    return _REGISTERED.get(_unit_key(clean),clean)


def quantity(number,unit):
    require(unit in UNITS,"未支持的单位，需复核 "+unit)
    base,caret,index=number.partition("^")
    v=base.replace(",","")
    require(re.fullmatch(NUM,base) and len(v)<=100,"数值格式不支持或超长")
    x=Decimal(v)
    require(x.is_finite() and abs(x.adjusted())<=500,"数值超出支持范围")
    dimension,exponent=UNITS[unit]
    with localcontext() as ctx:
        ctx.prec=110
        if caret:
            require(re.fullmatch(r"[+-]?\d{1,3}",index) and abs(int(index))<=500,
                    "幂次超出支持范围，需复核 "+number)
            power=int(index)
            require(not x.is_zero() or power>0,"零的非正次幂需复核 "+number)
            # Bound work before exponentiation. Keep the leading unary sign
            # outside the power; signed parenthesized bases are not parsed.
            digits=len(x.as_tuple().digits)*abs(power)
            require(digits<=1024,"幂次精度超出支持范围，需复核 "+number)
            ctx.prec=max(ctx.prec,digits+10)
            x=(x.copy_abs()**power).copy_sign(x)
            require(abs(x.adjusted())<=500,"幂值超出支持范围，需复核 "+number)
        multiplier=101325 if unit=="atm" else 1
        factor=1
        if unit!="r/min":
            for symbol,power in _factors(unit):
                if symbol not in ("h","min"):continue
                scale=(3600 if symbol=="h" else 60)**abs(power)
                if power<0:factor*=scale
                else:multiplier*=scale
        return dimension,x.scaleb(exponent)*multiplier/factor

_POINT=re.compile(r"(?<![A-Za-z0-9_])([A-Za-z]+)([0-9]+)[′']*(?![0-9A-Za-z_])")
_NUMBERED=re.compile(r"(?:\b(?:mesh|grid|scheme|case|probe|point|station)\b|工况|测点|方案|孔|网格)\s*([0-9]+|[A-Za-z]\b)(?!\d|[.]\d)",re.I|re.ASCII)


def _points(s):
    # Unit powers and compact products belong to the quantity lexer.
    for m in _POINT.finditer(s):
        if m[1] in UNITS and m[2] in ("2","3") and re.search(r"\d\s*$",s[max(0,m.start()-40):m.start()]):
            continue
        if m[1] in ("x","X") and re.search(r"\d\s*$",s[max(0,m.start()-40):m.start()]):
            continue
        yield m


def extract(s,unknown=None,*,spans=None,side=None,line=1,offset=0,locations=None,scope=False):
    out=[]
    # Locate intervals before folding U+2212. Do not insert another unit into
    # the scan buffer: both endpoints refer to one span in the original text.
    ranges={m.start():m for m,_ in intervals(s,scope=scope)}
    point_ends={m.start(2):m.end() for m in _points(s)}
    point_ends.update((m.start(),m.end()) for m in SPACE_DIM.finditer(s))
    # Numeric suffixes inside an explicit assigned symbol belong to the
    # binding key, not to independent measurement slots.
    for name in ASSIGNED_SYMBOL.finditer(s):
        for digit in re.finditer(r"\d+",name[1]):
            point_ends[name.start(1)+digit.start()]=name.end(1)
    scan=s.translate(_NUMERIC_FOLD)
    pos=0
    while (m:=TOKEN.search(scan,pos)):
        if m.start("v") in point_ends:
            pos=point_ends[m.start("v")]
            continue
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
            if op in {"~","∼"}:
                # A tilde between bare numbers is not a qualifier on the RHS.
                op="" if s[:m.start()].rstrip(" \t")[-1:].isdigit() else "~"
            out.append(((p,op,*q),v,u))
            if locations is not None:locations.append((m.start("v"),end))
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

_SYMBOL=r"[A-Za-zΑ-ωΔ][A-Za-zΑ-ω0-9_′'₀-₉]*(?:/[A-Za-zΑ-ω][A-Za-zΑ-ω0-9_]*)?"
_ASSIGN=re.compile(rf"(?<![A-Za-z0-9_])({_SYMBOL})\s*(?:[<>!=≤≥≠]+|为)\s*$")
ASSIGNED_SYMBOL=re.compile(rf"(?<![A-Za-z0-9_])({_SYMBOL})\s*[<>!=≤≥≠]+\s*(?=[+−-]?(?:\d|\.\d))")
_COUNT=re.compile(r"\s+([a-z]{2,}s)\b",re.ASCII)
_PAIR_LABEL=re.compile(r"(?:工况|方案|测点)\s*([A-Za-z0-9′']+)")
_PARALLEL=re.compile(r"([上下左右内外前后])、([上下左右内外前后])[^，。；]{0,12}分别")
_PAIR_IDS=re.compile(r"\b(schemes|cases|probes|meshes|grids|stations)\s+(\d+)\s+and\s+(\d+)\b",re.I)


_LIMIT=re.compile(r"\b(?:below|above|under|over|at\s+(?:most|least)|"
                  r"(?:no\s+)?(?:less|more|greater|lower|higher|smaller)\s+than)"
                  r"\s*(?:(?:about|approximately|roughly)\s+)?$",re.I)


def _pairing(s,terms,loc):
    """Bind explicit labels locally. A permutation requires a total one-to-one mapping."""
    ids=[]
    pos=0
    for m in _points(s):
        while pos<len(loc) and loc[pos][1]<=m.start():pos+=1
        if pos==len(loc) or m.start()<loc[pos][0]:ids.append(m[0])
    ids=tuple(ids)
    named=tuple(re.sub(r"\s+","",m[0]).lower() for m in _NUMBERED.finditer(s))
    keys=[None]*len(terms)
    start=0
    for i,((num,end),term) in enumerate(zip(loc,terms)):
        lead=s[start:num].strip()
        tail=s[end:]
        start=end
        symbol=_ASSIGN.search(lead)
        if symbol:
            keys[i]="symbol:"+symbol[1]
        elif re.search(r"(?:由|从|\bfrom)\s*(?:约|about|approximately)?$",lead,re.I):
            keys[i]="transition:start"
        elif i and keys[i-1]=="transition:start" and re.search(r"(?:至|到|\bto)\s*(?:约|about|approximately)?$",lead,re.I):
            keys[i]="transition:end"
        elif re.search(r"\bMach$",lead,re.I):
            keys[i]="Mach"
        elif (m:=re.search(r"\b(mesh|grid|case|probe|scheme|station)$",lead,re.I)):
            keys[i]=m[1].lower()+":"+term[1]
        elif i and keys[i-1] and re.match(r"^(?:used|contained|had|has|recorded|gave)\b",lead,re.I) and ':' in keys[i-1]:
            keys[i]="response:"+keys[i-1]
        elif term[0][2]=="scalar" and (m:=_COUNT.match(tail)):
            keys[i]="count:"+m[1]
        elif (m:=re.search(rf"(?:^|,\s*|\b(?:and|the)\s+)([a-z]+(?: [a-z]+){{0,4}}?)\s+(?:(?:{UP}|{DOWN}|changed)\s+)?by(?:\s+(?:about|nearly|approximately))?$",lead,re.I)):
            keys[i]="subject:"+re.sub(r"^(?:and )?(?:the )?","",m[1].lower())
        elif re.search(r"\b(?:its|the) value (?:was|is)$",lead,re.I):
            keys[i]="value"
        elif re.search(r"\bbias error (?:of|was|is)$",lead,re.I):
            keys[i]="bias"
        elif re.search(r"\b(?:velocity|pressure|temperature)(?: value)? (?:of|was|is)$",lead,re.I):
            keys[i]="variable:"+re.findall(r"(velocity|pressure|temperature)",lead,re.I)[-1].lower()
        elif re.search(r"(?:方案|网格|工况|测点|孔)$",lead):
            keys[i]="id:"+term[1]
        elif (m:=re.search(r"([\u4e00-\u9fff]{2,12})(?:为|是)$",lead)):
            keys[i]="metric:"+re.split("实测|模拟|测得",m[1])[-1]
        elif (m:=re.search(r"\b([A-Za-z]+\d+[′']*)(?![0-9′'])[^,，。]{0,32}$",lead)):
            keys[i]="point:"+m[1]
    # A fixed edge must match by position AND full quantity signature on
    # both sides. No second anonymous slot or duplicate label can qualify.
    if keys.count(None)==1:
        i=keys.index(None)
        dim=terms[i][0][2]
        edge=(dim=="scalar" and i in (0,len(keys)-1) and len(keys)>=3
              and all(k.startswith(("symbol:","point:")) for k in keys if k))
        physical=(terms[i][2] and sum(t[0][2]==dim for t in terms)==1
                  and any(k and k.startswith("symbol:") for k in keys))
        if edge or physical:
            keys[i]=f"fixed:{i}:{dim}"
            # A spelled-out bound may precede the scalar without a symbolic
            # operator in term[0]. Never release a reversal of that bound.
            if edge and (limit:=_LIMIT.search(s[:loc[i][0]])):
                keys[i]+=":"+" ".join(limit[0].casefold().split())
    if len(terms)==2 and "分别" in s:
        pair=_PARALLEL.search(s)
        labels=_PAIR_LABEL.findall(s.partition("分别")[0])
        if pair or len(labels)==2:
            symbol=_ASSIGN.search(s[:loc[0][0]].rstrip())
            head="parallel:"+(symbol[1]+":" if symbol else "")
            keys=[head+a for a in (pair.groups() if pair else labels)]
            if labels and len(named)==2:named=tuple(sorted(named))
    # Explicit, paired case indices in an English respectively-list. The
    # leading condition, if present, must retain its quantity and position.
    pair=_PAIR_IDS.search(s)
    if pair and re.search(r"\brespectively\b",s,re.I) and len(terms) in (4,5):
        i=len(terms)-4
        if [x[0] for x in loc[i:i+2]]==[pair.start(2),pair.start(3)]:
            base=pair[1].lower()+":"
            keys[i:]=[base+n for n in pair.groups()[1:]]+["response:"+base+n for n in pair.groups()[1:]]
            if i and re.search(r"\bat\s*$",s[:loc[0][0]],re.I):
                keys[0]="condition"
            named=()
    points=ids
    unique=bool(keys) and None not in keys and len(set(keys))==len(keys)
    if unique and named and all(re.match(r"(?:mesh|grid|case|probe|scheme|station):",k) or k.startswith("response:") for k in keys):
        named=tuple(sorted(named))
    if unique and points and all("point:"+p in keys or "symbol:"+p in keys for p in points):
        ids=tuple(sorted(ids))
    pairs=tuple((key,t[0]) for key,t in zip(keys,terms) if key)
    return ids,named,pairs,unique


def _binding_change(left,right):
    a,b=left[2],right[2]
    if left[:2]!=right[:2]:
        return "测点、工况编号或列举顺序改变"
    if left[3] and right[3] and dict(a)!=dict(b) and (
            any(k.startswith(("point:","symbol:","parallel:","response:")) for k,_ in a+b)
            or len(a)>1 and (set(dict(a))==set(dict(b)) or any(k in dict(b) and v!=dict(b)[k] for k,v in a))):
        return "同句符号、对象与量值的对应关系改变"
    # Partial mappings cannot release an order lock. Still report an explicit
    # formula variable change if the rest of the sentence has unlabeled values.
    if Counter(x for x in a if x[0].startswith("symbol:"))!=Counter(x for x in b if x[0].startswith("symbol:")):
        return "显式符号或所赋量值改变"


def compare_text(a,b):
    lines=[]
    contexts=[]
    bindings=[]
    unknown=set()
    unknown_units=[]
    warnings=[]; notes=[]
    for side,p in (("before",a),("after",b)):
        tokens=[];groups=[];flags=Counter();spans=[]
        clauses=[];paired=[]
        text=doc_text(p,warnings=warnings,side=side,notes=notes)
        for n,para in enumerate(text.splitlines(),1):
            offset=0
            for part in re.split(r'[;；。]|\.(?=\s+[A-Z])',para):
                loc=[]
                terms=extract(part,unknown,spans=spans,side=side,line=n,offset=offset,locations=loc)
                if part.strip():
                    labels=[(label,n,start+offset,end+offset,raw)
                            for label,_,start,end,raw in mentions(part,n)]
                    clauses.append((labels,len(terms)))
                offset+=len(part)+1
                if terms or _POINT.search(part):
                    # In a two-item list a single '=' qualifies both entries.
                    if len(terms)==2 and "分别" in part and terms[0][0][1]=="=" and not terms[1][0][1]:
                        terms[1]=((terms[1][0][0],"=",*terms[1][0][2:]),*terms[1][1:])
                    groups.append(tuple(t[0] for t in terms))
                    paired.append(_pairing(part,terms,loc))
                    tokens.extend(terms)
                # A persistent problem "could not be eliminated". Other
                # uses of persist are not negative assertions in general.
                part=re.sub(r"\b(?:could|can|was|were|is|are)\s+not\s+(?:be\s+)?(?:eliminated|removed)\b",
                            "persisted",part,flags=re.I)
                for j,rule in enumerate(WORDS):
                    flags[j]+=len(re.findall(rule,part,re.I|re.ASCII))
        unknown_units.extend(span for token,span in zip(tokens,spans) if token[2] not in UNITS)
        contexts.append(clauses)
        bindings.append(paired)
        lines.append((tokens,groups,flags,spans,text))
    before,after=lines
    x,y=[Counter(t[0] for t in side[0]) for side in lines]
    issues=[]
    unit_changes=[]
    # Sound levels are non-linear. Only identical values with identical
    # weighting can be compared literally. Never provide a scale conversion.
    if unknown and not (unknown <= {"dB","dBA","dBC"} and x==y):
        warnings.append("未知单位，保留原串并逐项核对："+ "、".join(sorted(unknown)))
    if x!=y:
        issues.append("数值、量纲、百分号或比较符改变")
        if len(before[3])==len(after[3]):
            for left,right in zip(before[3],after[3]):
                if left["raw"]==right["raw"]:continue
                change=unit_change(left["raw"],right["raw"])
                if change:unit_changes.append(dict(before=left,after=right,**change))
    bound_changes=[]
    complete=len(before[1])==len(after[1]) and bool(before[1])
    for i,(old,new) in enumerate(zip(*bindings)):
        reason=_binding_change(old,new)
        if reason:
            bound_changes.append(dict(group=i+1,reason=reason,before=list(old[0]+old[1])+[a for a,_ in old[2]],
                                      after=list(new[0]+new[1])+[a for a,_ in new[2]]))
        if before[1][i]!=after[1][i] and not (old[3] and new[3] and not reason and dict(old[2])==dict(new[2])):
            complete=False
    if bound_changes:
        issues.append("测点、编号、符号或量值归属冲突，请核对 binding_changes")
    if Counter(before[1])!=Counter(after[1]) and not complete:
        issues.append("段落内数量或对应顺序变化，请逐项核对")
    elif before[1]!=after[1] and not complete:
        warnings.append("段落顺序变化，需核对工况归属")
    flag_names=("增加","减少","频率","振幅","实验","模拟","因果","不确定性","持续或未消除","否定")
    changed=[name for j,name in enumerate(flag_names) if before[2][j]!=after[2][j]]
    if changed:warnings.append("方向、物理量、否定或因果措辞出现变化（"+"、".join(changed)+"）")
    if [m[0].upper() for m in SPACE_DIM.finditer(before[4])]!=[m[0].upper() for m in SPACE_DIM.finditer(after[4])]:
        issues.append("空间维度标识或顺序改变")
    # Compare labels locally. A sentence elsewhere must not supply a
    # missing concept or turn an independent adjunct into a second reading.
    shifts=[]
    if len(contexts[0])==len(contexts[1]):
        for (a1,n1),(b1,n2) in zip(*contexts):
            shifts.extend(differences(a1,b1,ambiguous=max(n1,n2)>1))
            if len(shifts)>=16:
                shifts=shifts[:16]
                break
    else:
        shifts=differences(*([x for labels,_ in clauses for x in labels] for clauses in contexts))
    if shifts:warnings.append("工况、物理量、介质或变化含义不同，请按原句核对指标归属")
    numeric="compared"
    if not x and not y:
        numeric="no_numbers_in_either_side"
        # Reuse the Word lexical guard only for concrete conflicts. No
        # number-free sentence should inherit a spurious missing-side warning.
        from rflanguage import compare_text as lexical_risks
        if before[4]!=after[4]:
            warnings.extend(lexical_risks(before[4],after[4])["issues"])
        if any(len(re.findall(r"[A-Za-z]+|[\u4e00-\u9fff]",side[4]))<=2 for side in lines):
            warnings.append("文本过短，无法核实完整陈述")
    elif not x or not y:
        numeric="one_side_missing"
        warnings.append("一侧无可比较的数字")
    changes=[]
    if x==y and Counter(before[0])!=Counter(after[0]):
        dropped=Counter(before[0])-Counter(after[0])
        gained=Counter(after[0])-Counter(before[0])
        for collection,side in ((dropped,"before"),(gained,"after")):
            changes.extend([side,v+u,n] for (_,v,u),n in collection.items())
    if a.suffix.lower()==".docx" or b.suffix.lower()==".docx":
        warnings.append("仅扫描正文文字，未验证公式对象、域、页眉页脚或图中数值")
    return report("numeric_screen",issues,warnings,native_notes=notes,removed=sig((x-y).elements()),
                  added=sig((y-x).elements()),equivalent_notation=changes,numeric_comparison=numeric,
                  unknown_units=unknown_units,unit_changes=unit_changes,context_changes=shifts,
                  binding_changes=bound_changes,tokens=[x.total(),y.total()],case_linkage="requires_structured_table")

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
        require(unit in UNITS,f"第 {lines[n-1]} 行未支持的单位，需复核 {raw}")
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
