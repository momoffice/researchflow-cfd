"""Scoped checks of structured evidence. No editor or network operations."""
import datetime
import re

from check_record import CREDENTIAL_KEY, check_source, check_url, credential_assignment, fields
from rfcommon import report, table, json_file, text, require, linked_file, doc_text

# ASCII boundaries allow the abbreviations to touch Chinese text.
METRIC=re.compile(r"\b(?:Scopus|SCIE?|ESCI|EI|APC|OA|open[\s-]+access|indexed|indexing|review\s+time|deadline)\b"
                  r"|开放获取|版面费|收录|审稿周期|截止",re.I|re.A)
YEAR_DEP=re.compile(r"\b(?:JIF|JCR|quartile|Q[1-4]|impact\s+factor|Cite[\s-]*Score|SJR|SNIP)\b"
                    r"|影响因子|分区|中科院",re.I|re.A)
IF_VALUE=re.compile(r"(?i:\bif\b)\s*(?:[:：=＝]\s*\d|\d+(?:\.\d+)?\s*$)"
                    r"|\bIF\b\s*(?:$|指标|为|是|[（(]\s*\d{4}|is\s+\d|\d+\.\d+|\d+(?=\s*[,，。;(（]))",re.A)
EDITION=re.compile(r"年度|年版|年表|\b(?:annual|edition)\b",re.I|re.A)
YEAR=re.compile(r"(?<![0-9.])(?:19|20)[0-9]{2}(?![0-9])")
# Exclude dates of release/checking as well as prices, counts and identifiers.
NON_YEAR=re.compile(
    r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{4}年\d{1,2}月\d{1,2}日|\bISSN\s*[:：]?\s*\d{4}-\d{3}[\dx]"
    r"|\d{4}\s*(?:release\b|年?\s*(?:发布|公布|核对))"
    r"|(?:\b(?:released|published|checked)\s+in\s+|(?:发布|公布|核对)于\s*)\d{4}"
    r"|(?:\bAPC\b|版面费)\s*(?:(?:[=＝为]|is)\s*\d{4}(?!\d|年|版)|\d{4}\.\d+)"
    r"|(?:[$€£¥￥]|\b(?:USD|EUR|GBP|CNY|RMB))\s*\d{4}"
    r"|\d{4}\s*(?:(?:USD|EUR|GBP|CNY|RMB|titles?|journals?|entries|records?)\b|美元|欧元|元|种|本|条)",
    re.I|re.A)


def _check_year(row, phrase, annual, day):
    """Block conflicts. Flag a matching year among several unresolved dates."""
    year=row.get("data_year","")
    claims=[set(YEAR.findall(NON_YEAR.sub(" ",row.get(k,"")))) for k in ("metric","fact")]
    if year or annual or any(claims) or EDITION.search(phrase):
        require(re.fullmatch(r"[0-9]{4}",year) and 1900<=int(year)<=day.year,"需核对数据年")
        require(all(not years or year in years for years in claims),"数据年与指标适用年度不符")
    return any(len(years)>1 for years in claims)


def journal(p, *, today=None):
    today=today or datetime.date.today()
    issues=[]; dynamic=[]; warnings=[]; historical=[]
    for n,row in enumerate(table(p),1):
        fact=text(row.get("fact"))
        label=row.get("metric","")
        phrase=label+" "+fact
        annual=label.upper()=="IF" or IF_VALUE.search(label) or IF_VALUE.search(fact) or YEAR_DEP.search(phrase)
        mode=row.get("scope","current")
        require(mode in ("current","historical"),"scope 仅支持 current 或 historical")
        if not (label or annual or METRIC.search(phrase)):
            continue
        dynamic.append(n)
        try:
            check_source({"url":row.get("source"),"date":row.get("checked_date"),"locator":fact})
            day=datetime.date.fromisoformat(row["checked_date"])
            require(day<=today,"核对日期在未来")
            if _check_year(row,phrase,annual,day):
                warnings.append(f"第 {n} 条包含多个年份，请确认指标适用年度与发布年度")
            if mode=="historical":historical.append(n)
            elif (today-day).days>365:
                warnings.append(f"第 {n} 条现用资料核对时间已超过 365 天，请重新核实")
        except ValueError:
            issues.append({"record":n,"problem":"指标缺有效来源、核对日期或数据年"})
    return report("journal_metadata_only",issues,warnings,matched=dynamic,historical=historical,online_verified=False)

def _review_lines(document,findings):
    """Keep native page numbers, including empty pages. Never parse PDF bytes as text."""
    if document.suffix.lower()!=".pdf":
        return doc_text(document).splitlines(), "line"
    require(document.stat().st_size<=256*1024**2,"PDF 超过 256 MiB，请先拆出相关章节并保留页码映射")
    try:
        import pymupdf
    except ImportError as exc:
        raise ValueError("PDF 文字定位需要本机 PyMuPDF 与启用 site 的解释器，或改用已核实的逐页 TXT") from exc
    requested=set()
    for f in findings:
        require(isinstance(f,dict),"审稿意见须为对象")
        extra=f.get("secondary_anchors",[])
        require(isinstance(extra,list),"补充定位须为数组")
        for a in [f,*extra]:
            require(isinstance(a,dict),"定位须为对象")
            page=a.get("page",a.get("line"))
            require(type(page) is int and page>0,"请给出从 1 开始的物理页码")
            requested.add(page)
    try:
        with pymupdf.open(document) as pdf:
            require(pdf.is_pdf and not pdf.needs_pass and 0<len(pdf)<=3000,"PDF 需可读、未加密且不超过 3000 页")
            require(max(requested)<=len(pdf),"引用页码越界")
            lines=[""]*len(pdf)
            length=0
            for page in sorted(requested):
                content=pdf[page-1].get_text()
                length+=len(content)
                require(length<=16*1024**2,"选中页文字过多，请分批核对")
                lines[page-1]=" ".join(content.split())
    except (pymupdf.FileDataError, RuntimeError) as exc:
        raise ValueError("无法读取 PDF，请核对文件格式和文字层") from exc
    return lines,"pdf_page"


def _validation(info):
    # Only compare the declared scope, never infer physical validity.
    fields(info,{"evidence_kind","claim_kind","checked","claimed"})
    require(all(isinstance(info[k],dict) for k in ("checked","claimed")),"验证范围须为对象")
    changed=[]
    if text(info["evidence_kind"]).strip()!=text(info["claim_kind"]).strip():
        changed.append("kind")
    a,b=info["checked"],info["claimed"]
    for side in (a,b):
        fields(side,{"model","metric"},{"phase","point","window","condition"})
        for v in side.values():text(v)
    changed.extend(k for k in sorted(a.keys()|b.keys()) if a.get(k,"").strip()!=b.get(k,"").strip())
    return changed


_SCOPE_ID=re.compile(r"(?P<label>测点|孔|网格|工况|方案|\b(?:probe|station|point|hole|mesh|grid|case|run))"
                     r"\s*(?:(?:number|no\.?|#|编号)\s*)?"
                     r"(?P<number>\d+[′']*)(?!\w|\.\d)",re.I|re.A)
_ID_KEYS={"probe":"测点","point":"测点","station":"测点","hole":"孔","mesh":"网格",
          "grid":"网格","case":"工况","run":"工况"}


def _scope_marks(s):
    """Index explicit identifiers and values only. Do not score lexical overlap."""
    if not re.search(r"\d",s):return {}
    from rfnumbers import extract, _points, SPACE_DIM
    marks={}
    def identifier(m):
        label=m["label"].lower()
        family=_ID_KEYS.get(label,label)
        number=m["number"].replace("'","′")
        marks[("id",family,number)]=m[0]
        return " "
    remaining=_SCOPE_ID.sub(identifier,s.translate(_WIDTH))
    spans=[]
    for m in SPACE_DIM.finditer(remaining):
        marks[("id","dimension",m[0].upper())]=m[0]
    for (_,_,dimension,amount),value,unit in extract(remaining,locations=spans,scope=True):
        marks[("value",dimension,amount)]=value+" "+unit
    # Keep the full units in e.g. m3/(m2·h); only standalone codes are IDs.
    pos=0
    for m in _points(remaining):
        while pos<len(spans) and spans[pos][1]<=m.start():pos+=1
        if pos==len(spans) or m.start()<spans[pos][0]:
            marks[("id","",m[0].replace("'","′"))]=m[0]
    return marks


def _dimension_conflict(info,quotes,problem):
    # The excerpt may focus on another metric, without naming the model.
    # Only positive, contradictory declarations establish a dimensional clash.
    from rfnumbers import SPACE_DIM
    def dims(values):
        return tuple(m[0].upper() for value in values for m in SPACE_DIM.finditer(value))
    for field in info["checked"].keys() & info["claimed"].keys():
        a,b=(dims([info[k][field]]) for k in ("checked","claimed"))
        if a and b and a!=b:return True
    for role,anchors in (("checked",[q for _,q in quotes]),("claimed",[problem])):
        found=set(dims(anchors))
        if found and set(dims(info[role].values()))-found:return True
    return False


def _scope_gaps(info,quotes,problem,stem):
    cited={key for _,q in quotes for key in _scope_marks(q)}
    asserted=_scope_marks(problem)
    families={k[:2] for k in asserted}
    gaps=[]
    for role,reference in [("checked",cited),("claimed",asserted)]:
        for field,value in info[role].items():
            # A document identifier in the model field is provenance, not a probe.
            if field=="model" and value.strip()==stem:continue
            for key,raw in _scope_marks(value.strip()).items():
                if key[:2]==("id","dimension"):continue  # checked separately
                if key not in reference and (role=="checked" or key[:2] in families):
                    gaps.append(f"{role}.{field}={raw.strip()}")
    return gaps


_ASSERTION=re.compile(r"证实|证明|表明|显示"
                      r"|\b(?:proves?|proved|demonstrates?|demonstrated|confirms?|confirmed)\b",re.A|re.I)
_ASSERT_CLAUSE=re.compile(r"[。；！？;，\n]|,(?!\d)|(?<!\bFig)(?<!\bNo)[.!?](?:\s|$)"
                          r"|\b(?:but|however|whereas|yet)\b|但是?|然而|却",re.I|re.A)
_DENIAL=re.compile(r"\b(?:neither|nor|none|nothing|no(?![.‐‑-])|not(?!\s+only\b)|never|cannot)\b|n['’]t\b"
                   r"|(?:未能?|无法|不能|没有|并非|不足以|无|不)(?:直接|充分|完全|有效|明确|足以|能够|能|可以|得到|据此|证据)*\s*$",
                   re.I|re.A)
_ENDPOINT=re.compile(r"传质效率|传热系数|传质系数|换热效率|混合时间|混合效率|持液率|压降|"
                     r"体积占比|质量分数|摩尔分数|峰值浓度|出口速度|不均匀度|转化率|"
                     r"\b(?:pressure drop|mixing time|mass transfer efficiency|heat transfer coefficient|"
                     r"liquid holdup|peak concentration|mass fraction|outlet velocity)\b",re.A|re.I)


def _unquoted_endpoints(problem,quotes):
    # Flag an explicit assertion whose target term is absent from all excerpts.
    # Missing literal words are not proof of a false statement.
    cited=["".join(q.split()).casefold() for _,q in quotes]
    missing=set()
    for clause in _ASSERT_CLAUSE.split(problem):
        assertions=list(_ASSERTION.finditer(clause))
        for i,match in enumerate(assertions):
            start=assertions[i-1].end() if i else 0
            if _DENIAL.search(clause[start:match.start()]):continue
            stop=assertions[i+1].start() if i+1<len(assertions) else len(clause)
            tail=clause[match.end():stop]
            targets=_ENDPOINT.findall(tail)
            # In a simple Chinese trend claim, check the explicit subject even
            # when the metric has no dedicated entry in the English/CJK lexicon.
            if not targets:
                subject=re.match(r"\s*(?:了)?([\u4e00-\u9fffA-Za-z]{2,48}?)(?:提高|增加|降低|减少|上升|下降|翻倍)",tail)
                if subject:targets=re.split(r"[与和及]",subject[1])
            for target in targets:
                if not any("".join(target.split()).casefold() in q for q in cited):
                    missing.add(target)
    return sorted(missing)


_LAYOUT_IGNORED=re.compile(r"[\s\ue000-\uf8ff]+")
_WIDTH=str.maketrans({i:i-0xfee0 for i in range(0xff01,0xff5f)})


def _layout_key(s):
    # Locator suggestions only. Do not fold superscripts or change a minus sign.
    return _LAYOUT_IGNORED.sub("",s.translate(_WIDTH))


def review(root,p):
    data=json_file(p)
    fields(data,{"document","findings"})
    fields(data["document"],{"path","sha256"})
    document=linked_file(root,data["document"])
    findings=data["findings"]
    require(isinstance(findings,list) and findings,"没有审稿证据")
    lines,unit=_review_lines(document,findings)
    issues=[]; seen=set(); areas=set()
    anchors=[]; warnings=[]; scope_checks=[]; layout_pages={}
    summary=dict(total=0,exact=0,layout_candidate=0,mismatch=0,no_text=0)
    def anchor(item,n,primary=False):
        poskey="page" if "page" in item else "line"
        require(("line" in item)!=("page" in item),"每个定位只能给出一处行号或页码")
        require(poskey!="page" or unit=="pdf_page" or document.suffix.lower()==".txt",
                "只有 PDF 和逐页 TXT 支持物理页定位")
        line=item[poskey]
        require(type(line) is int and 1<=line<=len(lines),"引用行号或页码越界")
        quote=text(item["quote"]).strip()
        if unit=="pdf_page":quote=" ".join(quote.split())
        role=text(item.get("role","claim" if primary else "support"))
        require(role in ("claim","support","definition","counterexample","limit"),"不支持的证据角色")
        row=dict(record=n,position=line,role=role,primary=primary,unit=unit)
        if "locator" in item:row["locator"]=text(item["locator"])
        source=lines[line-1]
        ok=len(re.sub(r"\s+","",quote))>=5 and quote in source
        if not ok:
            key=_layout_key(quote) if unit=="pdf_page" else ""
            if len(key)>=5 and source and line not in layout_pages:
                layout_pages[line]=_layout_key(source)
            if len(key)>=5 and key in layout_pages.get(line,""):
                row["layout_candidate"]=True
                warnings.append(f"意见 {n} 的第 {line} 页仅有排版归一后的候选位置，未确认匹配，须核原页、列界和符号")
            else:
                issues.append(dict(record=n,position=line,problem="引文位置不匹配或上下文过短" if source else "无可用文字层，需回看原页"))
        elif source.count(quote)>1:
            warnings.append(f"意见 {n} 的第 {line} 处引文出现多次，请扩展定位")
        if unit=="pdf_page" and re.search(r"[\uE000-\uF8FF\uFFFD]",source):
            warnings.append(f"意见 {n} 的第 {line} 页有异常字形，表格与数值需核图")
        outcome=("exact" if ok else "layout_candidate" if row.get("layout_candidate")
                 else "mismatch" if source.strip() else "no_text")
        summary["total"]+=1
        summary[outcome]+=1
        anchors.append(dict(row,matched=ok))
        return line,quote
    for n,f in enumerate(findings,1):
        fields(f,{"area","quote","problem","impact","fix","verify","priority"},
               {"page","line","locator","secondary_anchors","validation"})
        line,quote=anchor(f,n,True)
        extra=f.get("secondary_anchors",[])
        require(isinstance(extra,list) and ("secondary_anchors" not in f or extra),"补充定位应为非空数组")
        used={(line,quote)}
        for item in extra:
            fields(item,{"quote"},{"page","line","role","locator"})
            ref=anchor(item,n)
            if ref in used:issues.append(dict(record=n,problem="同条意见的定位重复"))
            used.add(ref)
        missing=_unquoted_endpoints(text(f["problem"]),used)
        if missing:
            warnings.append(f"意见 {n} 的已录引文未直接出现断言中的指标词，请核原页或补充依据 "+"、".join(missing))
        if "validation" in f:
            changed=_validation(f["validation"])
            if _dimension_conflict(f["validation"],used,f["problem"]):
                issues.append(dict(record=n,problem="验证范围与引文或主张中的空间维度冲突"))
            scope_checks.append(dict(record=n,mismatched=changed))
            if changed:warnings.append(f"意见 {n} 的验证证据与主张范围不同，需复查 "+", ".join(changed))
            try:
                gaps=_scope_gaps(f["validation"],used,f["problem"],document.stem)
            except (ArithmeticError,ValueError):
                warnings.append(f"意见 {n} 的范围量值超出支持格式，需人工核对")
            else:
                if gaps:
                    warnings.append(f"意见 {n} 的编号或量值未与引文或问题句对应，请核对 "+"、".join(gaps))
        area=text(f["area"])
        require(area in ("methods","contribution","communication"),"不支持的审查方向")
        areas.add(area)
        require(text(f["priority"]) in ("major","minor","blocker"),"未标严重性")
        details=[text(f[x]).strip().casefold() for x in ("problem","impact","fix","verify")]
        if len(set(details))!=4 or any(len(t)<4 or re.fullmatch(
              r"(?:n/?a|todo|待补|无|未填|tbd|blocker|methods|contribution|communication|readiness|[.。\s-]+)",t) for t in details):
            issues.append({"record":n,"problem":"内容重复、缺失或填入占位词"})
        key=line,quote,details[0]
        if key in seen:issues.append({"record":n,"problem":"重复意见"})
        seen.add(key)
    return report("review_declared_scope" if scope_checks else "review_anchors_only",
                  issues,list(dict.fromkeys(warnings)),findings=len(findings),anchors=anchors,anchor_summary=summary,
                  document_sha256=data["document"]["sha256"],validation_checks=scope_checks,
                  claim_support="not_assessed",visual_check="not_performed",
                  areas=sorted(areas),editorial_decision="not_assessed")

_MENTION=re.compile(r"(?<![a-z0-9_])(?!(?:bearer\s+of\b))(?:"+CREDENTIAL_KEY.pattern+
                    r"|bypass)(?![a-z0-9_])|绕过",re.I)
_NEGATIVE=re.compile(r"\bno\s+"+CREDENTIAL_KEY.pattern+
                     r"|\bdo(?:es)?\s+not\s+(?:need|send|request|require|provide)|\bnot required"
                     r"|无需|不需要|禁止|不要|请勿|不(?:发送|提供|输入|请求|索取|传送|共享|使用|绕过)",re.I)
_CLAUSE=re.compile(r"[。；;，,\n]|(?<=[.!?])\s+|\b(?:but|however|then|instead|and(?=\s+"
                   r"(?:send|share|give|provide|request|enter|use|bypass)))\b|但(?:是)?|然后|改为|"
                   r"并(?=发送|提供|输入|绕过)|(?=请(?:发送|提供|输入|绕过))",re.I)


def plan(p):
    data=json_file(p)
    fields(data,{"operation","needs_credentials","send_credentials","bypass_access",
                 "source","rights","purpose"},{"note"})
    for key in ("source","rights","purpose"):text(data[key])
    if "note" in data:text(data["note"])
    blocked=[];pending=[]
    for flag in ("needs_credentials","send_credentials","bypass_access"):
        require(type(data[flag]) is bool,"采集声明必须为布尔值")
        if data[flag]:blocked.append(flag)
    if data["operation"] not in ("public_read","local_import"):
        blocked.append("未许可的操作类型")
    source_is_url=data["operation"]=="public_read" or re.match(r"https?://",data["source"],re.I)
    if source_is_url:
        try:check_url(data["source"])
        except ValueError:blocked.append("source 需提供无凭据的公开来源地址")
    for k in ("purpose","note","rights","source"):
        if k=="source" and source_is_url:continue
        raw=data.get(k,"")
        offset=credential_assignment(raw)
        if offset is not None:
            blocked.append(f"{k} 第 {offset+1} 个字符处疑似夹带敏感字段，需移除")
            continue
        if k=="source":continue
        # A negative declaration cannot mask a value or another affirmative clause.
        for part in _CLAUSE.split(raw):
            if _MENTION.search(part) and not _NEGATIVE.search(part):
                pending.append(f"{k} 提及敏感操作，请核对结构化声明")
    return report("plan_declarations_only",blocked,sorted(set(pending)),execution="not_authorized")
