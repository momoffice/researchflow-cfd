"""Conservative, paragraph-level screens for academic English edits.

No network or document access. The caller checks Word fields, formula objects and
formatting. These lexical tests cannot certify scientific equivalence.
"""
from bisect import bisect_left
from collections import Counter
from itertools import zip_longest
import re
from unicodedata import category

from rfcontext import mentions, opposition_flipped
from rfnumbers import SOURCE_NUMBER, range_spelling, unit_at, unit_change, ASSIGNED_SYMBOL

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
_UNITS = "|".join(map(re.escape, sorted(_MORE_UNITS, key=lambda s:(-len(s),s))))
_VALUE = re.compile(rf"(?P<v>{SOURCE_NUMBER})(?:\s*(?P<u>{_UNITS})(?![A-Za-z]))?")


def _values(s):
    """Use the entire source span even when only a prefix has a conversion."""
    pos=0
    while (m:=_VALUE.search(s,pos)):
        unit,end=unit_at(s,m.end("v"))
        pos=max(m.end(),end)
        if m.end()>end:unit=m["u"]
        yield m,unit,pos


_SYMBOL = re.compile(
    r"[\u0370-\u03ff\u2070-\u209f\u2200-\u22ff±×÷·°%％‰µ²³¹^=<>/*+~～]|(?:[-–—](?=\s*\d))|"
    r"(?<![A-Za-z])(?:[A-Za-z]_[A-Za-z0-9]+|[b-zB-HJ-Z])(?![A-Za-z])|"
    r"\bA(?=\s*(?:\b(?:and|or|was|is|than|increased|decreased|exceeds|exceeded)\b|[<>=,.;:]|$))|"
    r"\b[A-Z]{2,}\b"
)
_REF = re.compile(
    r"\b(?P<kind>fig(?:ure)?|table|eq(?:uation)?|section|appendix|scheme|ref(?:erence)?)s?"
    r"\.?\s*(?P<id>[\[(]?\s*(?:[sS])?\d+(?:\.\d+)*[a-z]?(?:\([a-z]\))?[\])]?)",
    re.I,
)
_CITE = re.compile(r"[\[［][^\[\]［］\r\n]{0,200}\d[^\[\]［］\r\n]{0,200}[\]］]|"
                   r"(?:\b[A-Z][a-zA-Z'’-]+(?: et al\.)?,?\s*)?\(\s*(?:19|20)\d{2}[a-z]?\s*\)|"
                   r"\([A-Z][^()\n]{0,240},\s*(?:19|20)\d{2}[a-z]?\)")
_CASE = re.compile(r"\b(?:cases?|probes?|samples?|runs?|stations?|points?|locations?|sensors?|grids?|meshes?)\s+"
                   r"([A-Z](?:\d+)?|[a-z]\d+|[IVX]+)\b",re.I)
_PHASE = re.compile(r"\b(?:from|(?<!up )to|by|at)\s+(?=[+-]?(?:\d|\.\d))",re.I)

# A change in voice is harmless only if the cause and effect keep their roles.
# Match multi-word predicates before the corresponding active verbs.
_FROM = (r"due to(?: the fact that)?|because(?: of)?|result(?:s|ed|ing)? from|"
         r"(?:(?:was|were|is|are|be|being|been) )?(?:"
         r"(?:caused|induced|driven|triggered|produced|generated|governed|dominated|"
         r"suppressed|damped|enhanced) by|attributed to)")
_TO = (r"caus(?:e[ds]?|ing)|lead(?:s|ing)? to|led to|result(?:ed|ing)? in|"
       r"(?<!the )(?<!these )(?<!our )(?<!their )(?<!those )results in|"
       r"(?<!the )(?<!a )result in|driv(?:e[sn]?|ing)|drove|induc(?:e[ds]?|ing)|"
       r"trigger(?:s|ed|ing)?|generat(?:e[ds]?|ing)|produc(?:e[ds]?|ing)|"
       r"govern(?:s|ed|ing)?|dominat(?:e[ds]?|ing)|suppress(?:es|ed|ing)?|"
       r"damp(?:s|ed|ing)?|enhanc(?:e[ds]?|ing)|"
       r"attribut(?:e[ds]?|ing)(?=\s+(?!to\b)[^;.!?]+\bto\b)")
_CAUSE=re.compile(rf"\b(?:(?P<reverse>{_FROM})|{_TO})\b",re.I)
_INSTRUMENT=re.compile(r"\bby\s+(?:means|way)\s+of\b",re.I)
_PURPOSE=re.compile(r"\b(?:in[ \t]+order|so[ \t]+as)[ \t]+to(?=[ \t]+[a-z])",re.I)
_AUXILIARY=re.compile(r"\b(?:is|are|was|were|be|been|being)\s+(?:[a-z]+ly\s+)?$",re.I)
_TAIL=re.compile(r"\s+(?:in|at|on|under|during|within|across|through|for|from|to|into|using|with|after|before)\b",re.I)
_PASSIVE=re.compile(r"(.+?)\s+(is|are|was|were|be|been|being)\s+"
                    r"((?:[a-z]+ly\s+)?)([a-z]+ed|found|shown|known|driven|seen|given|taken|built|kept)"
                    r"(?:\s+(.*))?",re.I)
_PRESENT={"governed":"govern","dominated":"dominate","suppressed":"suppress",
          "damped":"damp","enhanced":"enhance"}
_ATTRIBUTION=re.compile(r"(.+?)\s+attribut(?:e[ds]?|ing)\s+(?!to\b)(.+?)\s+to\s+(.+)",re.I)
_ATTRIBUTOR=re.compile(r"\s+by\s+((?:the\s+)?(?:authors?|researchers?|investigators?)|us)$",re.I)
_LOCATION = re.compile(r"\bresults(?=\s+in\s+(?:fig(?:ure)?s?|tab(?:le)?s?|sec(?:tion)?s?|"
                       r"eq(?:uation)?s?|appendix|case|run)\.?\s+[\[(]?(?:S?\d+|[A-Z]\b))",re.I)
_CLAUSE=re.compile(r";|[。！？!?]|\.(?=\s+[A-Z]|$)|,\s+(?=(?:but|and|while|whereas|however)\b)")
# Some typesetters use a minus between letters in compound terms. Never
# substitute it globally: the original symbol and numeric sign remain anchored.
_HY=r"(?:[-‐‑‒–—－]|(?<=[A-Za-z])−(?=[A-Za-z]))"
_LINK=rf"(?:{_HY}| )"
_QUANTITY_WORD=re.compile(
    r"\b(zero|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"zeroth|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|"
    rf"\d+(?:st|nd|rd|th)?|single|double|triple|twin|multi|half|quarter){_LINK}?"
    r"(phase|dimensional|dimension|d|order|stage|component|fluid|layer|step|species|material|"
    r"mesh(?:es)?|grid|cell|point|region|sample|iteration|trial|case|probe|particle|"
    r"channel|model|parameter|equation|sensor|replicate|run|time|cycle|factor)s?\b",re.I)
_ESTIMATE=re.compile(rf"\b(?:over|under){_HY}?(?:estimat|predict)\w*\s+(?:the\s+)?"
                     r"([^,;.!?]{1,96})",re.I)


def _argument(s):
    return re.sub(r"\b(?:the|a|an)\s+","",s.casefold().strip(" \t,.:"))


def _agent_tail(text):
    # In "by buoyancy in the chamber", the location describes the event.
    tail=_TAIL.search(text)
    return (text[:tail.start()],text[tail.start():]) if tail else (text,"")


def _attributed_to(text):
    # Keep the source of the attribution separate from its physical cause.
    who=_ATTRIBUTOR.search(text)
    if not who:return "",text
    return ("we" if who[1].lower()=="us" else who[1]),text[:who.start()]


def _voice(text):
    """Put simple passive clauses in agent, predicate, patient, adjunct order."""
    text=_INSTRUMENT.sub("using",text)
    attribution=_ATTRIBUTION.fullmatch(text)
    if attribution:
        actor,effect,cause=attribution.groups()
        return f"{actor} attributed {effect} to {cause}"
    match=_PASSIVE.fullmatch(text)
    if not match:return text
    patient,aux,adverb,verb,rest=match.groups("")
    if verb.lower()=="attributed" and rest.lower().startswith("to "):
        actor,cause=_attributed_to(rest[3:])
        return f"{actor} {adverb}attributed {patient} to {cause}"
    if rest.lower().startswith("by "):
        agent,tail=_agent_tail(rest[3:])
        if aux.lower() in {"is","are"}:verb=_PRESENT.get(verb.lower(),verb)
        return f"{agent} {adverb}{verb} {patient}{tail}"
    # The implicit agent can correspond to "we" in an active sentence.
    return f"{adverb}{verb} {patient} {rest}"


def _purpose_view(text):
    return _PURPOSE.sub(lambda m:"To" if m[0][0].isupper() else "to",text)


def _purpose_kept(source,target):
    m=_PURPOSE.search(source)
    if not m:return True
    phrase=_purpose_view(source[m.start():])
    return re.search(r"\b"+re.escape(phrase)+r"\Z",_purpose_view(target))


def _causal_view(s):
    """Compare canonical agent → effect order only inside single-predicate clauses."""
    roles=[]; parts=[]
    s=_purpose_view(_INSTRUMENT.sub("using",s))
    for clause in _CLAUSE.split(_LOCATION.sub("findings",_CITE.sub("",s))):
        clause=clause.strip()
        hits=[]
        for hit in _CAUSE.finditer(clause):
            # A passive participle without a by-agent has no explicit cause.
            # Keep the predicate in the lexical screen, but never use an
            # auxiliary such as "were" as its agent.
            if (not hit["reverse"] and hit[0].lower().endswith(("ed","driven"))
                    and _AUXILIARY.search(clause[:hit.start()])
                    and not re.match(r"\s+by\b",clause[hit.end():],re.I)):
                continue
            # Standalone participles such as "the enhanced model" are not
            # active predicates. Keep them in the text for lexical checks.
            if not hit["reverse"] and re.match(r"(?:govern|dominat|suppress|damp|enhanc)",hit[0],re.I) and (
                    not clause[:hit.start()].strip() or not clause[hit.end():].strip()
                    or re.search(r"\b(?:a|an|the|this|these|is|are|was|were|be|been|being)\s+$",
                                 clause[:hit.start()],re.I)):
                continue
            hits.append(hit)
        if len(hits)!=1:
            if hits:roles.append(("ambiguous",clause.casefold(),""))
            parts.append(_voice(clause) if not hits and " by " in clause.lower() else clause)
            continue
        m=hits[0]
        left,right=clause[:m.start()].strip(),clause[m.end():].strip()
        reverse=bool(m["reverse"])
        agent,effect=(right,left) if reverse else (left,right)
        actor=tail=""
        predicate=m[0]
        # A leading purpose ends at the clause comma. Guard the main statement
        # separately, ignoring only agreement within the same tense. Clauses
        # with another causal predicate retain the multiple-predicate guard.
        if not reverse and left.casefold()=="to" and (comma:=re.search(r",\s+",right)):
            purpose=predicate+" "+right[:comma.start()]
            main=right[comma.end():]
            agreement={"were":"was","are":"is","have":"has"}
            main=re.sub(r"\b(were|are|have)\b",lambda m:agreement[m[0]],main,count=1)
            roles.append(("purpose",_argument(purpose),_argument(main)))
            parts.append(clause)
            continue
        if reverse and predicate.lower().endswith(" by"):
            agent,tail=_agent_tail(right)
            passive=_PASSIVE.fullmatch(clause)
            if passive and passive[3]:
                effect=passive[1]
                agent+=" "+passive[3].strip()
            # Match direction and mechanism at the same token as in active voice.
            predicate=predicate.split()[-2]
        elif reverse and predicate.lower().endswith("attributed to"):
            actor,agent=_attributed_to(right)
        elif not reverse and predicate.lower().startswith("attribut"):
            # We attribute X to Y: Y is the cause, not the writer.
            attribution=_ATTRIBUTION.fullmatch(clause)
            if not attribution:
                roles.append(("ambiguous",clause.casefold(),""))
                parts.append(clause)
                continue
            actor,effect,agent=attribution.groups()
            predicate="attributed to"
        roles.append(("from" if reverse else "to",_argument(agent),_argument(effect+tail)))
        parts.append(" ".join((actor,agent,predicate,effect+tail)))
    return "; ".join(parts),roles


def _check_roles(before,after,issues,warnings):
    if before==after:return
    if len(before)!=len(after):
        issues.append("因果谓词的数量或所在子句有变化")
        return
    for i,(a,b) in enumerate(zip(before,after),1):
        if a==b:continue
        if "purpose" in (a[0],b[0]):
            issues.append(f"第 {i} 处目的动作、对象或主句内容有变化")
        elif "ambiguous" in (a[0],b[0]) or not all(a[1:]+b[1:]):
            warnings.append(f"第 {i} 处因果关系有多个谓词或缺少论元，需人工核实")
        elif a[1:]==b[1:]:
            if a[1]==a[2]:warnings.append(f"第 {i} 处施因与结果无法区分")
        elif a[1:]==b[:0:-1]:
            issues.append(f"第 {i} 处因果方向反转，施因与结果互换")
        elif a[0]!=b[0]:
            issues.append(f"第 {i} 处因果方向变化，无法确认施因与结果对应")
        else:
            warnings.append(f"第 {i} 处因果论元有变化，请核实施因与结果")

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
        "stable":r"stabl(?:e|y)|stability", "unstable":rf"un{_LINK}?stabl(?:e|y)|instability",
        "convergent":r"converg(?:e[ds]?|ing|ent|ence)",
        "divergent":r"diverg(?:e[ds]?|ing|ent|ence)",
        "unconverged":rf"(?:un|non){_LINK}?converg(?:e[ds]?|ing|ent|ence)",
        "independent":r"independen(?:t(?:ly)?|ce)", "dependent":r"dependen(?:t(?:ly)?|ce)",
        "agree":r"agree(?:s|d|ing|ments?)?", "disagree":r"disagree(?:s|d|ing|ments?)?",
        "nonuniform":rf"non{_LINK}?uniform(?:ly|ity)?", "uniform":r"uniform(?:ly|ity)?",
    },
    "negation": {"not":r"not|never|no|none|neither|nor|without|cannot|absence|lack(?:s|ed|ing)?|\w+n['’]t",
                 "limited":r"hardly|rarely|seldom|barely|scarcely",
                 "failure":r"fail(?:s|ed|ing|ure)?"},
    "estimate": {"over":rf"over{_HY}?(?:estimat|predict)\w*", "under":rf"under{_HY}?(?:estimat|predict)\w*"},
    "method": {
        "quasisteady":rf"quasi{_LINK}?steady", "steady":r"steady|stationary",
        "transient":rf"(?:un|non){_LINK}?steady|transient|time{_LINK}dependent|non{_LINK}?stationary",
        "compressible":r"compressible","incompressible":rf"(?:in|non){_LINK}?compressible",
        "viscous":r"viscous","inviscid":r"inviscid",
        "irrotational":rf"ir{_HY}?rotational","rotational":r"rotational",
        "immiscible":rf"im{_HY}?miscible","miscible":r"miscible",
        "impermeable":rf"im{_HY}?permeable","permeable":r"permeable",
        "viscoelastic":rf"visco{_HY}?elastic",
        "thinning":rf"shear{_LINK}thinning","thickening":rf"shear{_LINK}thickening",
        "compliant":r"compliant","rigid":r"rigid",
        "lean":r"lean","rich":r"rich",
        "noncavitating":rf"non{_LINK}?cavitating","cavitating":r"cavitating",
        "nonisothermal":rf"non{_LINK}?isothermal","isothermal":r"isothermal",
        "nonadiabatic":rf"(?:non|un){_LINK}?adiabatic|diabatic","adiabatic":r"adiabatic",
        "nonlaminar":rf"non{_LINK}?laminar","laminar":r"laminar",
        "nonturbulent":rf"non{_LINK}?turbulent","turbulent":r"turbulent","transitional":r"transitional",
        "semiimplicit":rf"semi{_LINK}?implicit","implicit":r"implicit","explicit":r"explicit","upwind":r"upwind","central":r"central",
        "anisotropic":rf"(?:an|non{_LINK}?)isotropic","isotropic":r"isotropic",
        "heterogeneous":rf"heterogeneous|(?:in|non{_LINK}?)homogeneous","homogeneous":r"homogeneous",
        "local":r"local(?:ly)?","global":r"global(?:ly)?",
        "nonnewtonian":rf"non{_LINK}?newtonian","newtonian":r"newtonian",
        "hypersonic":rf"hyper{_HY}?sonic","supersonic":rf"super{_HY}?sonic",
        "transonic":rf"transonic|trans{_HY}sonic","subsonic":rf"sub{_HY}?sonic","sonic":r"sonic",
        "nonmonotonic":rf"non{_LINK}?monoton(?:ic|e)","monotonic":r"monotonic|monotone","oscillatory":r"oscillatory",
        # A non-axisymmetric flow can still have a plane of symmetry.
        "nonaxisymmetric":rf"non{_LINK}?axisymmetric","axisymmetric":r"axisymmetric",
        "asymmetric":rf"asymmetric|non{_LINK}?symmetric","symmetric":r"symmetric",
        "nonlinear":rf"non{_LINK}?linear(?:ly|ity)?","linear":r"linear(?:ly|ity)?",
        "nonequilibrium":rf"non{_LINK}?equilibrium","equilibrium":r"equilibrium",
    },
    "qualification": {
        "possibility": r"may|might|possibly|possible|perhaps|potentially|could",
        "capacity": r"can(?!\s+be\s+seen\s+in\s+(?:fig(?:ure)?s?|tab(?:le)?s?)\.?\s+S?\d)",
        "accurate":r"accurate(?:ly)?", "inaccurate":r"inaccurate(?:ly)?",
        "tentative":r"preliminary|tentative(?:ly)?|plausible",
        "conclusive":r"conclusive(?:ly)?|definitive(?:ly)?|established|verified|validated",
        "slight":r"slight(?:ly)?|mild(?:ly)?|modest(?:ly)?|minor",
        "strong":r"drastic(?:ally)?|severe(?:ly)?|pronounced|dramatic(?:ally)?|major|dominant",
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
        "cause": _FROM+"|"+_TO+r"|causal(?:ity)?|attribut(?:e[ds]?|ing) to",
        "association": r"associat(?:e[ds]?|ion) (?:with|between)|correlat(?:e[ds]?|ion)|correlated with|linked to|"
                       r"related to|coincid(?:e[ds]?|ing) with|consistent with",
        "tentative": r"suggest(?:s|ed|ing)?|imply|implies|implied",
        "show": r"demonstrat(?:e[ds]?|ing)|confirm(?:s|ed|ing)?|establish(?:es|ed|ing)?",
    },
    "source": {
        "experiment": r"experiment(?:s|al|ally)?|measur(?:e[ds]?|ing|ements?)|empirical(?:ly)?",
        "simulation": r"simulat(?:e[ds]?|ing|ions?)|numerical(?:ly)?|computational(?:ly)?|"
                      rf"(?<!over{_HY})(?<!under{_HY})predic(?:t(?:ed|s)?|tions?)",
        "theory": r"analytic(?:al|ally)?|theoretical(?:ly)?",
    },
    "physical": {
        "gas":r"gas(?:es)?", "liquid":r"liquids?", "solid":r"solids?", "melt":r"melts?",
        "cavity":r"cavit(?:y|ies)", "jet":r"jets?", "plume":r"plumes?", "lance":r"lances?",
        "splash":r"splash(?:es|ing)?", "wave":r"waves?", "turbulence":rf"(?:non{_LINK}?)?turbulen(?:ce|t)",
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
           "estimate":"估计偏差方向","method":"物理假定或离散方法",
           "negation":"否定关系", "mechanism":"因果、相关或证据强度", "source":"实验、模拟或理论来源",
           "physical":"物理量、统计定义或空间位置", "scope":"显著性、对应次序或时序范围"}


# A citation is anchored to a local claim. This does not assess source support.
_END = re.compile(r"""[。！？;；]|[.!?]+(?=['")”’\]]*(?:\s|$))|"""
                  r"[,，]\s*(?:while|whereas|but|however|although|though|yet)\b|"
                  r"\s+(?:whereas|but|while)\b",re.I)
_SHORT = re.compile(
    r"\b(?:figs?|eqs?|refs?|secs?|e\.g|i\.e|cf|vs|et al|dr|prof|mr|mrs|ms|vol|pp?|no|approx|incl)\.$",
    re.I,
)
_INTRO=re.compile(r"\b(?:by|and|or|with|of|from|as|vs|cf|see)\s+$",re.I)


def _initial(s,pos):
    """Require name context. A noun followed by a letter is often a label."""
    if not re.search(r"\b[A-Z]$",s[max(0,pos-2):pos]):return False
    if not re.match(r"\s+[A-Z](?:[a-z]+|\.)",s[pos+1:pos+32]):return False
    lead=s[max(0,pos-64):pos-1]
    if re.search(r"\b[A-Z],?\s+(?:and|or)\s+$",lead):return False
    return (not lead.strip() or re.search(r"(?:[(（;；!?。]|\.)\s*$",lead)
            or _INTRO.search(lead))


def _mask(s,refs):
    """Mask citation contents and separators inside paired brackets, in place."""
    chars=list(s)
    for m in refs:chars[m.start():m.end()]=" "*(m.end()-m.start())
    plain="".join(chars)
    stack=[]
    pairs={")":"(","）":"（","]":"[","］":"［","}":"{"}
    opens=set(pairs.values())
    for i,c in enumerate(plain):
        if c in opens:stack.append((i,c))
        elif stack and pairs.get(c)==stack[-1][1]:
            j,_=stack.pop()
            if not stack:chars[j:i+1]=" "*(i+1-j)
    return plain,"".join(chars)


_FILLER=set("a an the this these those that is are were was be been being we it our dr prof et al and colleagues".split())
_ALIAS={"fig":"figure","figs":"figures","eq":"equation","eqs":"equations",
        "shows":"show","indicates":"indicate","results":"result","findings":"finding",
        "governs":"govern","dominates":"dominate","suppresses":"suppress","damps":"damp","enhances":"enhance"}


def _claim_order(text):
    text=_voice(" ".join(text.split()))
    text=re.sub(r"\b(?:e\.g\.|i\.e\.|for example|that is\b)"," ",text,flags=re.I)
    return tuple(_ALIAS.get(x,x) for x in re.findall(r"\w+",text.casefold()) if x not in _FILLER)


def _reversed_arguments(a,b):
    """Check for X predicate Y → Y predicate X, including prepositions."""
    if len(a)<3 or Counter(a)!=Counter(b):return False
    first=next((i for i,pair in enumerate(zip(a,b)) if pair[0]!=pair[1]),len(a))
    end=len(a)
    while end>first and a[end-1]==b[end-1]:end-=1
    # A shared prefix or suffix may be part of a noun phrase or an adjunct.
    for start,stop in ((first,end),(0,end),(first,len(a)),(0,len(a))):
        x,y=a[start:stop],b[start:stop]
        for i in range(1,len(x)-1):
            if (x[i]==y[-1-i] and x[i+1]==y[0] and x[i-1]==y[-1]
                    and x[i+1:]+(x[i],)+x[:i]==y):
                return True
    return False


def _citations(s):
    refs=list(_CITE.finditer(s))
    if not refs:return []
    plain,masked=_mask(s,refs)
    stops=[]
    for mark in _END.finditer(masked):
        if mark[0]==".":
            context=masked[max(0,mark.start()-24):mark.end()]
            if _SHORT.search(context) and not re.search(
                    r"\d\s*(?:ms|sec|vol)\.$",context,re.I):
                continue
            if _initial(masked,mark.start()):continue
        stops.append(mark.span())
    anchors=[]
    for m in refs:
        i=bisect_left(stops,(m.start(),))
        start=stops[i-1][1] if i else 0
        end=stops[i][0] if i<len(stops) else len(s)
        claim=" ".join(plain[start:end].split())
        anchors.append((m[0],m.start(),i,claim,_claim_order(claim),_claim_order(plain[start:m.start()])))
    return anchors


def _check_citations(before,after,issues,warnings):
    left,right=_citations(before),_citations(after)
    if [a[0] for a in left]!=[b[0] for b in right]:
        def label(item):
            return f"{item[0]}「{item[3]}」" if item else "缺失"
        for a,b in zip_longest(left,right):
            if not a or not b or a[0]!=b[0]:
                issues.append(f"引文、方括号内编号或次序有变化：{label(a)} → {label(b)}")
                break
        return
    if not left:return
    # A changed punctuation count or word set alone is inconclusive. Look for
    # the same two assertions in both versions before declaring a reassignment.
    atext,btext=(" ".join(_CITE.sub(" ",s).casefold().split()) for s in (before,after))
    old_claims={a[4] for a in left}
    new_claims={b[4] for b in right}
    for a,b in zip(left,right):
        cite,x,i,claim,words,preceding=a
        _,y,j,other,keys,prior=b
        if i==j and words==keys and preceding==prior:continue
        trace=f"引文 {cite}（字符 {x+1} → {y+1}）论断「{claim}」→「{other}」"
        reappears=(claim.casefold() in btext and other.casefold() in atext
                    and (i!=j or claim.casefold() not in other.casefold()
                         and other.casefold() not in claim.casefold()))
        if words and keys and words!=keys and (reappears or words in new_claims or keys in old_claims):
            issues.append(trace+"，跨论断移引")
        elif words!=keys and _reversed_arguments(words,keys):
            issues.append(trace+"，论断施受角色或作用方向反转")
        else:
            warnings.append(trace+"，无法唯一确认引文归属，请核对原论断")


def _term_change(pattern,before,after):
    """Locate the first changed scientific term in the unmodified source."""
    def label(m):
        return f"字符 {m.start()+1}「{m[0]}」" if m else "缺失"
    for a,b in zip_longest(pattern.finditer(before),pattern.finditer(after)):
        if not a or not b or a[0].casefold()!=b[0].casefold():
            return f"（{label(a)} → {label(b)}）"
    return ""


_STEM=r"(?:[a-z]{3,}|(?-i:[A-Z]{2}))"
_NON_STEM=re.compile(rf"\b(?:(?!nonetheless\b)non{_HY}?({_STEM})|{_STEM})\b",re.I)


def _non_terms(s):
    # Count both polarities in order only for stems with an unregistered
    # negative form. Registered terms already account for other synonyms.
    if "non" not in s.casefold():return []
    words=list(_NON_STEM.finditer(s))
    stems={m[1].casefold() for m in words if m[1]
           and not any(_PATTERNS[k].fullmatch(m[0]) for k in ("method","state"))}
    return [(stem,bool(m[1])) for m in words if (stem:=(m[1] or m[0]).casefold()) in stems]


_BASES = (
    (r"\bpressures?\b",r"\b(?:total|stagnation|static|dynamic|gauge|gage|absolute)\b"),
    (r"\b(?:frames?|coordinate systems?)\b",
     r"\b(?:stationary|fixed|static|rotating|moving|inertial|non[- ]?inertial)\b"),
    (r"\bfrequenc(?:y|ies)\b",r"\b(?:rotor|stator|blade|vane|shaft|rotational|rotation)\b"),
)


def _basis_terms(s):
    # Include predicative forms ("pressure is absolute") and paired definitions.
    clauses=[part.lower() for part in _CLAUSE.split(s)]
    return [[term for clause in clauses if re.search(subject,clause)
             for term in re.findall(modifiers,clause)] for subject,modifiers in _BASES]


def _anchors(s):
    # Punctuation-only English editing should preserve the scientific symbols.
    return {
        "数值、精度、单位或顺序":[(m["v"],unit) for m,unit,_ in _values(s)],
        "数词对应的物理量、维度、相数或阶次":_QUANTITY_WORD.findall(s.casefold()),
        "数学符号、变量、比较符或专业缩写":_SYMBOL.findall(re.sub(r"\b(?:e\.g|i\.e)\."," ",s,flags=re.I)),
        "图表、章节或公式标识":[(m["kind"].lower()[:2],m["id"].strip()) for m in _REF.finditer(s)],
        "隐藏格式、控制符或换行标记":[(c,s[max(i-1,0):i],s[i+1:i+2]) for i,c in enumerate(s)
                              if category(c) in {"Cc","Cf","Cs","Zl","Zp"}],
        "工况、测点或算例编号":_CASE.findall(s),
        "赋值符号与量值的对应顺序":ASSIGNED_SYMBOL.findall(s),
        "字母数字标识与撇号":re.findall(r"(?<![A-Za-z_])[A-Za-z]+[0-9]+[′']*(?![A-Za-z0-9_])",s),
        "压力、参考系或频率基准":_basis_terms(s),
        "否定前缀修饰的专业术语":_non_terms(s),
        "起止值、变化量或终值的表达":_PHASE.findall(s.lower()),
    }


def _semantics(s):
    groups={}
    events=[(m.start(),"number",m["v"]) for m,_,_ in _values(s)]
    for group,pattern in _PATTERNS.items():
        hits=[(m.start(),group,m.lastgroup) for m in pattern.finditer(s)]
        events.extend(hits)
        groups[group]=[k for _,_,k in hits]
    for m in re.finditer(r"(?:[<>≤≥≈≠=]+|±|\b(?:[pP]|[A-Z])(?=\s*[<>≤≥≈≠=]))",s):
        events.append((m.start(),"relation",m[0]))
    for m in _CASE.finditer(s):
        events.append((m.start(),"case",m[1]))
    return groups,[(key,t) for _,key,t in sorted(events)]


_SOURCE_MODIFIER=re.compile(
    r"\b(simulated|predicted|measured|experimental|numerical|computational|theoretical|analytical)"
    r"\s+(?!(?:the|an?|this|these|that|those|by|as|at|and|or|in|on|for|to|with|from|using|"
    r"is|are|was|were|has|have|had|be|been)\b)(?=([a-z][\w-]*))",re.I)


def _source_compression(before,after):
    """Mask only removed, redundant source adjectives for lexical checks."""
    def origins(text):
        found={m.lastgroup for m in _PATTERNS["source"].finditer(text)}
        if re.search(r"\bCFD\b",text):found.add("simulation")
        return found
    if not _SOURCE_MODIFIER.search(before):return before
    old=origins(before)
    if len(old)!=1 or origins(after)!=old:return before
    # Use the adjacent noun phrase as a local anchor, not a determiner or
    # whole-paragraph equality. Keep predicative and mixed-source uses guarded.
    retained=Counter(m.groups() for m in _SOURCE_MODIFIER.finditer(after.casefold()))
    heads=Counter(re.findall(r"\b[a-z][\w-]*",after.casefold()))
    def trim(m):
        pair=m[1].casefold(),m[2].casefold()
        if retained[pair]:
            retained[pair]-=1
        elif heads[pair[1]] and not (pair[0].endswith("ed") and re.search(
                r"\b(?:i|we|you|they|he|she|it|is|are|was|were|be|been|being|has|have|had|"
                r"CFD|models?|solvers?|methods?|simulations?|experiments?)\s+$",
                before[max(0,m.start()-24):m.start()],re.I)):
            heads[pair[1]]-=1
            return ""
        return m[0]
    return _SOURCE_MODIFIER.sub(trim,before)


# Compare order within one physical axis rather than across independent axes.
_OPPOSITES={
    "method":(
        {"quasisteady","steady","transient"},{"compressible","incompressible"},
        {"viscous","inviscid"},{"irrotational","rotational"},{"immiscible","miscible"},
        {"impermeable","permeable"},{"thinning","thickening"},{"compliant","rigid"},
        {"lean","rich"},{"noncavitating","cavitating"},{"nonisothermal","isothermal"},
        {"nonadiabatic","adiabatic"},{"laminar","nonlaminar","turbulent","nonturbulent","transitional"},
        {"implicit","semiimplicit","explicit"},{"upwind","central"},{"isotropic","anisotropic"},
        {"heterogeneous","homogeneous"},{"local","global"},{"newtonian","nonnewtonian"},
        {"hypersonic","supersonic","transonic","subsonic","sonic"},
        {"monotonic","nonmonotonic","oscillatory"},{"axisymmetric","nonaxisymmetric"},
        {"symmetric","asymmetric"},{"linear","nonlinear"},{"equilibrium","nonequilibrium"}),
    "physical":({"gas","liquid","solid","melt"},{"kinematic","dynamic"},{"mean","median","range"},
                {"axial","radial"},{"horizontal","vertical"},{"fine","coarse"}),
    "state":({"stable","unstable"},{"convergent","divergent","unconverged"},
             {"independent","dependent"},{"agree","disagree"},{"uniform","nonuniform"}),
    "direction":({"up","down","unchanged"},{"largest","smallest"},{"below","above"},{"in","out"},
                 {"high","low"},{"positive","negative"}),
    "scope":({"significant","substantial","insignificant"},{"at_most","at_least"},{"before","after"}),
    "qualification":({"possibility","capacity","likely","certain"},{"accurate","inaccurate"},
                     {"tentative","conclusive"},{"slight","strong"},{"minimum_bound","maximum_bound"},
                     {"general","all","only"}),
}


# Bare prepositions can introduce an ordinary adjunct. Only compare
# their order when there is a contrast, not a single moving preposition.
_SPATIAL=re.compile(r"\b(?:up(?!\s+to\b)|down|over|under|upper|lower)\b",re.I)
_SPATIAL_PAIRS=({"up","down"},{"over","under"},{"upper","lower"})


def _check_concepts(before,after,issues):
    old,new=([item[0] for item in mentions(s,1)] for s in (before,after))
    a,b=(_SPATIAL.findall(text.casefold()) for text in (before,after))
    if a!=b:
        both=set(a+b)
        for pair in _SPATIAL_PAIRS:
            if pair<=both and opposition_flipped(a,b,(pair,)):
                issues.append("空间方位对立词的归属有变化")
                break
    x,y=Counter(old),Counter(new)
    if x!=y:
        labels=[", ".join(list(delta.elements())[:4]) or "∅" for delta in (x-y,y-x)]
        issues.append("工况、介质或指标归属需复核 "+" → ".join(labels))
    elif old!=new and opposition_flipped(old,new):
        issues.append("对立物理条件的对应关系有变化，请核对归属")


def compare_text(before,after):
    """Flag edit risks only. Never authorize an edit or claim semantic identity."""
    if not isinstance(before,str) or not isinstance(after,str):
        raise ValueError("只比较同一位置的两个文本片段")
    issues=[]
    warnings=[]
    if before==after:return {"issues":[],"warnings":[]}
    if not before.strip() or not after.strip():
        issues.append("整段新增或删除需转为内容审阅")
    lexical=_source_compression(before,after)
    _check_concepts(lexical,after,issues)
    before,after=range_spelling(before),range_spelling(after)
    left,right=(_anchors(s) for s in (before,after))
    for name in left:
        if left[name]!=right[name]:
            location=_term_change(_QUANTITY_WORD,before,after) if name.startswith("数词") else ""
            issues.append(name+"有变化"+location)
    if left["数值、精度、单位或顺序"]!=right["数值、精度、单位或顺序"]:
        for (_,u,x),(_,v,y) in zip(_values(before),_values(after)):
            if u==v:continue
            detail=f"单位原文（字符 {x-len(u)+1} → {y-len(v)+1}）「{u}」→「{v}」"
            change=unit_change(u,v)
            if change:
                detail+=f"；因子 {change['factor_before']} → {change['factor_after']}，单位倍率 {change['ratio']}"
            issues.append(detail)
    # Keep the purpose verb and object even outside _CAUSE. The main
    # clause may have its own grammar edit. Citations keep the original text.
    if _PURPOSE.search(before) or _PURPOSE.search(after):
        def phrases(text):
            return (p for clause in _CLAUSE.split(text) for p in re.split(r",\s+",clause))
        for x,y in zip_longest(phrases(before),phrases(after),fillvalue=""):
            if x==y:continue
            if not (_purpose_kept(x,y) and _purpose_kept(y,x)):
                issues.append("目的状语后续内容有变化，请核对动作及对象")
                break
    _check_citations(before,after,issues,warnings)
    (view1,roles1),(view2,roles2)=(_causal_view(s) for s in (before,after))
    _check_roles(roles1,roles2,issues,warnings)
    if lexical!=before:
        view1=_causal_view(range_spelling(lexical))[0]
    if any(_reversed_arguments(_claim_order(x),_claim_order(y))
           for x,y in zip(_CLAUSE.split(view1),_CLAUSE.split(view2)) if x!=y):
        issues.append("论断施受角色或作用方向反转")
    (old,a),(new,b)=(_semantics(s) for s in (view1,view2))
    if old["estimate"] and new["estimate"]:
        targets=lambda s:[_argument(m[1]) for m in _ESTIMATE.finditer(s)]
        if targets(before)!=targets(after):issues.append("高估或低估所指的物理量有变化")
    for key in old:
        if old[key]==new[key]:continue
        if (Counter(old[key])!=Counter(new[key]) or key not in _OPPOSITES
                or opposition_flipped(old[key],new[key],_OPPOSITES[key])):
            issues.append(_LABELS[key]+"有变化"+_term_change(_PATTERNS[key],before,after))
    if a!=b and Counter(a)==Counter(b):
        reason="科学量、趋势、工况与数值的相对次序改变，请核对归属"
        counts=Counter(key for key,_ in a)
        # Do not conflate the movement of an independent modifier with
        # moving a trend across its quantity, or a negation to a new target.
        def scoped(events):
            return [(key,value) for key,value in events if key in {"number","case","relation"}
                    or key=="direction" and value in {"up","down","unchanged"}
                    or key=="qualification" and value in {"minimum_bound","maximum_bound","approximation"}]
        def negated(text):
            return [tuple(re.findall(r"\w+",text[m.end():m.end()+64].casefold())[:2])
                    for m in _PATTERNS["negation"].finditer(text)]
        # Two distinct quantities can trade predicates even without digits.
        reassigned=(old["physical"]!=new["physical"] and counts["direction"]
                    and (counts["direction"]>1 or re.search(r"\b(?:but|while|whereas)\b|;",view1,re.I)))
        if reassigned or any(counts[key]>1 for key in ("number","case","relation")):
            issues.append(reason)
        elif scoped(a)!=scoped(b) or counts["negation"] and negated(view1)!=negated(view2):
            warnings.append(reason)
    if not issues and not warnings and len(after)<len(before)*.6:
        warnings.append("文字大幅缩减，请核对是否遗漏研究条件")
    return {"issues":issues,"warnings":warnings}


# A small curated set of review candidates. Avoid document-specific data, paths,
# names, title rewrites, automatic evidence upgrades or mass find-and-replace.
_RULES = [
    (r"\b(These|Several|Both|Many) (model|sensor|system|sample|test|parameter)(?= (?:are|were|have)\b)",r"\1 \2s",
     "复数限定词与复数谓语之间应使用复数名词。"),
    (r"\bdoppler(?= (?:effect|shift|velocity|anemometry)\b)","Doppler",
     "人名作为术语的组成部分时首字母大写。"),
    (r"\bUsing ([^.?!]{1,110})\. We\b",r"Using \1, we",
     "将句首方式状语与后面的主句连接。"),
    (r"\b([a-zα-ω]) indicate(?= the [a-z])",r"\1 indicates",
     "单个符号作主语，使用第三人称单数。"),
    (r"^(Fig\. \d+ )([a-z]{3,})(?= (?:profile|distribution|field|contours?)\b)",
     lambda m:m[1]+m[2].capitalize(),"图题起始单词使用大写首字母。"),
    (r"\btime dependent(?= (?:model|profile|field|parameter)s?\b)","time-dependent",
     "用连字符连接名词前的复合形容词。"),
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
            if source.startswith(("Figure ","Table ")) or re.match(r"[a-zα-ω] indicate",source):
                prefix=text[:m.start()]
                joined=re.search(r"(?:\b(?:and|or|both|either|neither|nor)|[,/&])\s*$",prefix,re.I)
                clause=re.match(r"[a-zα-ω] indicate",source) and re.search(r"\b(?:signifies|denotes|represents|indicates)\s+[^,;.!?]{1,50},\s+and\s*$",prefix)
                if joined and not clause:continue
            if text.count(source)!=1 or any(m.start()<b and m.end()>a for a,b in taken):continue
            target=replacement(m) if callable(replacement) else m.expand(replacement)
            if target==source:continue
            check=compare_text(text,text[:m.start()]+target+text[m.end():])
            if check["issues"] or check["warnings"]:continue
            out.append({"before":source,"after":target,"reason":reason})
            taken.append(m.span())
    return out
