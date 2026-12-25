"""Conservative, paragraph-level screens for academic English edits.

No network or document access. The caller checks Word fields, formula objects and
formatting. These lexical tests cannot certify scientific equivalence.
"""
from bisect import bisect_left
from collections import Counter
import re
from unicodedata import category

from rfnumbers import NUM, UNITS

# Deliberately compare surface values, not dimensionally converted quantities.
# Preserve the precision of a number even when the underlying value is unchanged.
_MORE_UNITS = {
    "cm⁻¹","m²","m³","cm²","cm³","mm²","mm³","m³/s","m³/h","m³/min","kg/m³","W/m²",
    "W","kW","MW","J","kJ","N","kN","Pa s","mPa s","Pa.s","mPa.s","bar","atm",
    "s⁻¹","m/s²","m/s^2","kg","g","mg","ppm","vol%","wt%","vol.%","wt.%","min","h",
    "kPa·s","μm","μs","K/s","s^-1","s−1","m s−1","m s⁻¹","kg m⁻³","kg m−3",
    "percent","per cent","percentage point","percentage points","°F","％","‰","°",
    "rad","rad/s","mm/s","kWh","mol","mol/s","mol/m³","Nm³/h","Nm³/min"
}
_UNITS = "|".join(map(re.escape, sorted((set(UNITS) | _MORE_UNITS) - {""}, key=lambda s:(-len(s),s))))
_VALUE = re.compile(rf"(?P<v>{NUM})(?:\s*(?P<u>{_UNITS})(?![A-Za-z]))?")
_SYMBOL = re.compile(
    r"[\u0370-\u03ff\u2070-\u209f\u2200-\u22ff±×÷·°%％‰µ²³¹^=<>/*+~]|(?:[-–—](?=\s*\d))|"
    r"(?<![A-Za-z])(?:[A-Za-z]_[A-Za-z0-9]+|[b-zB-HJ-Z])(?![A-Za-z])|"
    r"\bA(?=\s*(?:\b(?:and|or|was|is|than|increased|decreased|exceeds|exceeded)\b|[<>=,.;:]|$))|"
    r"\b(?:CFD|VOF|SST|TSL|TSGI|LDA|LES|RANS|DNS|RSM|PIV|RMS|PSD|GCI|FFT|CFL)\b"
)
_REF = re.compile(
    r"\b(?P<kind>fig(?:ure)?|table|eq(?:uation)?|section|appendix|scheme|ref(?:erence)?)s?"
    r"\.?\s*(?P<id>[\[(]?\s*(?:[sS])?\d+(?:\.\d+)*[a-z]?(?:\([a-z]\))?[\])]?)",
    re.I,
)
_CITE = re.compile(r"[\[［][^\[\]［］\r\n]{0,200}\d[^\[\]［］\r\n]{0,200}[\]］]|"
                   r"(?:\b[A-Z][a-zA-Z'’-]+(?: et al\.)?,?\s*)?\(\s*(?:19|20)\d{2}[a-z]?\s*\)|"
                   r"\([A-Z][^()\n]{0,96},\s*(?:19|20)\d{2}[a-z]?\)")
_CASE = re.compile(r"\b(?:cases?|probes?|samples?|runs?|stations?|points?|locations?|sensors?|grids?|meshes?)\s+"
                   r"([A-Z](?:\d+)?|[a-z]\d+|[IVX]+)\b",re.I)
_PHASE = re.compile(r"\b(?:from|(?<!up )to|by|at)\s+(?=[+-]?(?:\d|\.\d))",re.I)

# A signature is an ordered list. Merely counting words misses a reversal in a
# two-condition comparison. Forms within a group are treated as lexical variants.
_GROUPS = {
    "direction": {
        "up": r"increas(?:e[ds]?|ing)|ris(?:e[sn]?|ing)|rose|higher|greater|larger|stronger|"
              r"enhanc(?:e[ds]?|ing)|intensif(?:y|ies|ied|ying)|grew|grow(?:s|n|ing)?|"
              r"strengthen(?:s|ed|ing)?|exceed(?:s|ed|ing)?",
        "down": r"decreas(?:e[ds]?|ing)|reduc(?:e[ds]?|ing|tion)|declin(?:e[ds]?|ing)|"
                r"lower(?:s|ed|ing)?|smaller|weaker|less|drop(?:s|ped|ping)?|fall(?:s|en|ing)?|fell|"
                r"suppress(?:es|ed|ing|ion)?|weaken(?:s|ed|ing)?|attenuat(?:e[ds]?|ing|ion)|"
                r"damp(?:s|ed|ing)?",
        "unchanged": r"constant|unchanged|invariant|identical|equal",
        "largest": r"highest|maximum|maximal|greatest|largest|strongest",
        "smallest": r"lowest|minimum|minimal|smallest|weakest",
        "below": r"below|underneath|beneath|fewer|shallower",
        "above": r"above|overlying|more|deeper",
        "in": r"inward(?:s)?|upstream|inlet",
        "out": r"outward(?:s)?|downstream|outlet",
        "high": r"high|strong|large",
        "low": r"low|weak|small",
        "positive": r"positive(?:ly)?",
        "negative": r"negative(?:ly)?",
    },
    "state": {
        "stable":r"stabl(?:e|y)|stability", "unstable":r"unstabl(?:e|y)|instability",
        "convergent":r"converg(?:e[ds]?|ing|ent|ence)",
        "divergent":r"diverg(?:e[ds]?|ing|ent|ence)",
        "unconverged":r"(?:un|non[- ]?)converg(?:e[ds]?|ing|ent|ence)",
        "independent":r"independen(?:t(?:ly)?|ce)", "dependent":r"dependen(?:t(?:ly)?|ce)",
        "agree":r"agree(?:s|d|ing|ments?)?", "disagree":r"disagree(?:s|d|ing|ments?)?",
        "uniform":r"uniform(?:ly|ity)?", "nonuniform":r"non[- ]?uniform(?:ly|ity)?",
    },
    "negation": {"not":r"not|never|no|none|neither|nor|without|cannot|absence|lack(?:s|ed|ing)?|\w+n['’]t"},
    "qualification": {
        "possibility": r"may|might|possibly|possible|perhaps|potentially|could",
        "capacity": r"can(?! be seen in fig(?:ure)?\.? \d)",
        "certain": r"must|always|certainly|definitely|unequivocally|prove[sd]?|proven|inevitably",
        "likely": r"likely|probably|presumably|apparently|seems?|appears?",
        "approximation": r"approximately|roughly|about|nearly|around(?=\s*\d)",
        "minimum_bound": r"at\s+least",
        "maximum_bound": r"at\s+most|up\s+to",
        "general": r"generally|typically|usually|often|sometimes",
        "all": r"all|every|each",
        "only": r"only|solely|exclusively",
    },
    "mechanism": {
        "cause": r"caus(?:e[ds]?|ing|al|ality)|lead(?:s|ing)? to|led to|result(?:ed|ing)? in|(?<!the )(?<!these )(?<!our )(?<!their )(?<!those )results in|(?<!the )(?<!a )result in|"
                 r"attribut(?:e[ds]?|ing) to|due to|because(?: of)?|driv(?:e[sn]?|ing)|drove|induc(?:e[ds]?|ing)",
        "association": r"associat(?:e[ds]?|ion) (?:with|between)|correlat(?:e[ds]?|ion)|correlated with|linked to|"
                       r"related to|coincid(?:e[ds]?|ing) with|consistent with",
        "tentative": r"suggest(?:s|ed|ing)?|imply|implies|implied",
        "show": r"demonstrat(?:e[ds]?|ing)|confirm(?:s|ed|ing)?|establish(?:es|ed|ing)?",
    },
    "source": {
        "experiment": r"experiment(?:s|al|ally)?|measur(?:e[ds]?|ing|ements?)|empirical(?:ly)?",
        "simulation": r"simulat(?:e[ds]?|ing|ions?)|numerical(?:ly)?|computational(?:ly)?|predic(?:t(?:ed|s)?|tions?)",
        "theory": r"analytic(?:al|ally)?|theoretical(?:ly)?",
    },
    "physical": {
        "gas":r"gas(?:es)?", "liquid":r"liquids?", "solid":r"solids?", "melt":r"melts?",
        "cavity":r"cavit(?:y|ies)", "jet":r"jets?", "plume":r"plumes?", "lance":r"lances?",
        "splash":r"splash(?:es|ing)?", "wave":r"waves?", "turbulence":r"turbulen(?:ce|t)",
        "kinematic":r"kinematic(?=\s+viscosit)", "dynamic":r"dynamic(?=\s+viscosit)",
        "frequency":r"frequenc(?:y|ies)", "amplitude":r"amplitudes?", "period":r"periods?",
        "velocity":r"velocit(?:y|ies)", "speed":r"speeds?", "pressure":r"pressures?",
        "temperature":r"temperatures?", "viscosity":r"viscosit(?:y|ies)", "density":r"densit(?:y|ies)",
        "depth":r"depths?", "diameter":r"diameters?", "angle":r"angles?", "volume":r"volumes?",
        "mass":r"mass(?:es)?", "flux":r"flux(?:es)?", "energy":r"energ(?:y|ies)",
        "mean":r"mean|averag(?:e[ds]?|ing)", "median":r"median", "range":r"ranges?",
        "axial":r"axial(?:ly)?", "radial":r"radial(?:ly)?", "horizontal":r"horizontal(?:ly)?",
        "vertical":r"vertical(?:ly)?", "fine":r"fine(?:r|st)?", "coarse":r"coarse(?:r|st)?",
    },
    "scope": {
        "significant":r"significant(?:ly)?", "substantial":r"substantial(?:ly)?|marked(?:ly)?",
        "insignificant":r"insignificant(?:ly)?|negligible|marginal(?:ly)?",
        "respective":r"respectively", "at_most":r"no more than", "at_least":r"no less than",
        "before":r"before|prior to", "after":r"after|following(?=\s+(?:the )?(?:onset|start|injection))",
    }
}
_PATTERNS = {
    group:re.compile(r"\b(?:"+"|".join(f"(?P<{name}>{pattern})" for name,pattern in entries.items())+r")\b",re.I)
    for group,entries in _GROUPS.items()
}
_LABELS = {"state":"稳定性、收敛性、独立性或一致性", "direction":"趋势、方向或比较关系", "qualification":"不确定性、限定范围或近似程度",
           "negation":"否定关系", "mechanism":"因果、相关或证据强度", "source":"实验、模拟或理论来源",
           "physical":"物理量、统计定义或空间位置", "scope":"显著性、对应次序或时序范围"}


# Locate a citation within a sentence, not just a paragraph. Keep this a
# conservative lexical test, not an assertion that the cited article supports it.
_END = re.compile(r"""[。！？]|[.!?]+(?=['")”’\]]*(?:\s|$))""")
_SHORT = re.compile(
    r"\b(?:figs?|eqs?|refs?|secs?|e\.g|i\.e|cf|vs|et al|dr|prof|mr|mrs|ms|vol|pp?|no|approx|incl)\.$",
    re.I,
)


def _citations(s):
    refs=list(_CITE.finditer(s))
    if not refs:return []
    stops=[]
    for mark in _END.finditer(s):
        if mark[0]==".":
            context=s[max(0,mark.start()-24):mark.end()]
            if _SHORT.search(context) and not re.search(
                    r"\d\s*(?:ms|sec|vol)\.$",context,re.I):
                continue
            # A. Smith / J. A. Li. A terminal "case A." is not a name.
            if (re.search(r"\b[A-Z]\.$",context)
                    and not re.search(r"\b(?:case|probe|run|point|sample) [A-Z]\.$",context,re.I)
                    and re.match(r"\s+[A-Z](?:[a-z]+|\.)",s[mark.end():mark.end()+24])):
                continue
        stops.append(mark.start())
    return [(m[0],bisect_left(stops,m.start())) for m in refs]


def _anchors(s):
    # Punctuation-only English editing should preserve the scientific symbols.
    return {
        "数值、精度、单位或顺序":[(m["v"],m["u"]) for m in _VALUE.finditer(s)],
        "数学符号、变量、比较符或专业缩写":_SYMBOL.findall(re.sub(r"\b(?:e\.g|i\.e)\."," ",s,flags=re.I)),
        "图表、章节或公式标识":[(m["kind"].lower()[:2],m["id"].strip()) for m in _REF.finditer(s)],
        "引文、方括号内编号或所在句":_citations(s),
        "隐藏格式、控制符或换行标记":[(c,s[max(i-1,0):i],s[i+1:i+2]) for i,c in enumerate(s)
                              if category(c) in {"Cc","Cf","Cs","Zl","Zp"}],
        "工况、测点或算例编号":_CASE.findall(s),
        "起止值、变化量或终值的表达":_PHASE.findall(s.lower()),
    }


def _semantics(s):
    groups={}
    events=[(m.start(),"number",m["v"]) for m in _VALUE.finditer(s)]
    for group,pattern in _PATTERNS.items():
        hits=[(m.start(),group,m.lastgroup) for m in pattern.finditer(s)]
        events.extend(hits)
        groups[group]=[k for _,_,k in hits]
    for m in re.finditer(r"(?:[<>≤≥≈≠=]+|±|\b(?:[pP]|[A-Z])(?=\s*[<>≤≥≈≠=]))",s):
        events.append((m.start(),"relation",m[0]))
    for m in _CASE.finditer(s):
        events.append((m.start(),"case",m[1]))
    return groups,[(key,t) for _,key,t in sorted(events)]


def compare_text(before,after):
    """Flag edit risks only. Never authorize an edit or claim semantic identity."""
    if not isinstance(before,str) or not isinstance(after,str):
        raise ValueError("只比较同一位置的两个文本片段")
    issues=[]
    warnings=[]
    if before==after:return {"issues":[],"warnings":[]}
    if not before.strip() or not after.strip():
        issues.append("整段新增或删除需转为内容审阅")
    left,right=(_anchors(s) for s in (before,after))
    for name in left:
        if left[name]!=right[name]:
            issues.append(name+"有变化")
    (old,a),(new,b)=(_semantics(s) for s in (before,after))
    for key in old:
        if old[key]==new[key]:continue
        x,y=Counter(old[key]),Counter(new[key])
        # Losing a qualifier through stylistic compression is a material change.
        # A change in mention count alone can reflect a removed repetition.
        if key in ("negation","qualification","direction","scope","state") or (x-y and y-x):
            issues.append(_LABELS[key]+"有变化")
        elif key=="mechanism" and ("cause" in x)!=("cause" in y):
            issues.append("因果强度有变化")
        else:
            warnings.append("请核对"+_LABELS[key]+"，可能有省略或重复")
    if a!=b and Counter(a)==Counter(b):
        reason="科学量、趋势、工况与数值的相对次序改变，请核对归属"
        reordered=any(old[k]!=new[k] for k in old)
        multiple=sum(key=="number" for key,_ in a)>1
        if reordered or multiple or any(key in {"case","relation"} for key,_ in a):
            issues.append(reason)
        else:
            warnings.append(reason)
    if not issues and not warnings and len(after)<len(before)*.6:
        warnings.append("文字大幅缩减，请核对是否遗漏研究条件")
    return {"issues":issues,"warnings":warnings}


# A small curated set of review candidates. Avoid document-specific data, paths,
# names, title rewrites, automatic evidence upgrades or mass find-and-replace.
_RULES = [
    (r"\b(Top-submerged gas injection \(TSGI\)) system,(?=[^.]{0,160}, rely on\b)",r"\1 systems,",
     "此处泛指一类系统，改用复数与后面的 rely 一致。"),
    (r"\bNumerical investigation on\b","Numerical investigation of",
     "研究题名中用 investigation of 直接引出研究对象。"),
    (r"\bin top-submerged lance furnace(?=[.,]|$)","in a top-submerged lance furnace",
     "单数可数名词 furnace 前补不定冠词，特指某座炉时另核。"),
    (r"\blaser doppler anemometry\b","laser Doppler anemometry",
     "Doppler 是人名，用大写首字母。"),
    (r"\bBy leveraging ([^.?!]{1,110} simulations)\. This work endeavors to\b",r"Using \1, this study aims to",
     "将独立成句的方式状语接回主句，同时压缩研究目的表述。"),
    (r"\bρ indicate the density\b","ρ indicates the density",
     "单个物理量 ρ 作主语，用第三人称单数。"),
    (r"^(Fig\. \d+ )oscillation frequency\b",r"\1Oscillation frequency",
     "与相邻英文图题的句首大写格式保持一致。"),
    (r"\bthe mean rate-of strain tensor\b","the mean rate-of-strain tensor",
     "补齐复合定语 rate-of-strain 的连字符。"),
    (r"\b(The results|These results|The simulations|The findings) shows that\b",r"\1 show that",
     "复数主语使用 show。"),
    (r"\b(The results|These results|The findings|The simulations) indicates that\b",r"\1 indicate that",
     "复数主语使用 indicate。"),
    (r"\b(Figure \d+|Table \d+) show that\b",r"\1 shows that","图表编号表示单数主语，使用 shows。"),
    (r"\bIn order to\b","To","目的状语可用 To 直接引出。"),
    (r"\bin order to\b","to","目的状语可用 to 直接引出。"),
    (r"\bdue to the fact that\b","because","用 because 直接连接原因从句，保留因果关系。"),
    (r"\bby means of\b","using","用 using 直接说明方法。"),
    (r"^(?:It is worth noting|It should be noted) that the\b","The",
     "直接陈述研究结果，删除提示性套语。"),
    (r"\bAs can be seen in (Fig(?:ure)?\.? \d+),",r"As shown in \1,",
     "保留图号和引导关系，压缩读图提示。"),
    (r"\bfor the purpose of investigating\b","to investigate","缩短目的状语，保留研究动作。"),
    (r"\bfor the purpose of determining\b","to determine","缩短目的状语，保留测定动作。"),
    (r"\bwas found to be equal to\b","was equal to","保留相等关系，删去结果描述中的冗长结构。"),
    (r"\bwere found to be equal to\b","were equal to","保留相等关系，删去结果描述中的冗长结构。"),
    (r"\bwas utilized to\b","was used to","说明方法时使用直接、常见的动词。"),
    (r"\bwere utilized to\b","were used to","说明方法时使用直接、常见的动词。"),
    (r"\bThe purpose of this study is to\b","This study aims to","缩短引出研究目的的表达。"),
    (r"\bthe purpose of this study is to\b","this study aims to","缩短引出研究目的的表达。"),
]


def suggest(text):
    """Return optional uniquely locatable suggestions, never a modified document."""
    if not isinstance(text,str):raise ValueError("需要原文段落")
    out=[]
    taken=[]
    for pattern,replacement,reason in _RULES:
        for m in re.finditer(pattern,text):
            source=m[0]
            if source.startswith(("Figure ","Table ","ρ ")):
                prefix=text[:m.start()]
                joined=re.search(r"(?:\b(?:and|or|both|either|neither|nor)|[,/&])\s*$",prefix,re.I)
                clause=source.startswith("ρ ") and re.search(r"\b(?:signifies|denotes|represents|indicates)\s+[^,;.!?]{1,50},\s+and\s*$",prefix)
                if joined and not clause:continue
            if text.count(source)!=1 or any(m.start()<b and m.end()>a for a,b in taken):continue
            target=m.expand(replacement)
            if target==source:continue
            check=compare_text(text,text[:m.start()]+target+text[m.end():])
            if check["issues"] or check["warnings"]:continue
            out.append({"before":source,"after":target,"reason":reason})
            taken.append(m.span())
    return out
