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

def review(root,p):
    data=json_file(p)
    fields(data,{"document","findings"})
    fields(data["document"],{"path","sha256"})
    lines=doc_text(linked_file(root,data["document"])).splitlines()
    findings=data["findings"]
    require(isinstance(findings,list) and findings,"没有审稿证据")
    issues=[]; seen=set(); areas=set()
    for n,f in enumerate(findings,1):
        fields(f,{"area","line","quote","problem","impact","fix","verify","priority"})
        line=f["line"];quote=text(f["quote"]).strip()
        require(type(line) is int and 1<=line<=len(lines),"引用行号越界")
        area=text(f["area"])
        require(area in ("methods","contribution","communication"),"不支持的审查方向")
        areas.add(area)
        require(text(f["priority"]) in ("major","minor","blocker"),"未标严重性")
        if quote not in lines[line-1] or len(quote)<5:
            issues.append({"record":n,"problem":"引文位置不匹配或上下文过短"})
        details=[text(f[x]).strip().casefold() for x in ("problem","impact","fix","verify")]
        if len(set(details))!=4 or any(len(t)<4 or re.fullmatch(
              r"(?:n/?a|todo|待补|无|未填|tbd|blocker|methods|contribution|communication|readiness|[.。\s-]+)",t) for t in details):
            issues.append({"record":n,"problem":"内容重复、缺失或填入占位词"})
        key=line,quote,details[0]
        if key in seen:issues.append({"record":n,"problem":"重复意见"})
        seen.add(key)
    return report("review_anchors_only",issues,findings=len(findings),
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
