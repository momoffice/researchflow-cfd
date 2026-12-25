"""Scoped checks of structured evidence. No editor or network operations."""
import datetime
import re

from check_record import check_source, check_url, fields
from rfcommon import report, table, json_file, text, require, linked_file, doc_text

METRIC=re.compile(r"\b(?:JIF|impact\s+factor|quartile|Q[1-4]|APC|open\s+access|JCR|indexed|indexing|review\s+time|deadline)\b|影响因子|分区|中科院|开放获取|版面费|收录|审稿周期|截止",re.I)
IF_VALUE=re.compile(r"(?i:\bif\b)\s*[:：=]\s*\d|\bIF\b\s+(?:is\s+)?\d+(?:\.\d+)?\b|(?i:\bif\b)\s+\d+(?:\.\d+)?\s*$")
YEAR_DEP=re.compile(r"(?i:\b(?:JIF|JCR|quartile|Q[1-4]|impact\s+factor)\b)|影响因子|分区|中科院")

def journal(p):
    issues=[]; dynamic=[]
    for n,row in enumerate(table(p),1):
        fact=text(row.get("fact"))
        label=row.get("metric","")
        phrase=label+" "+fact
        is_if=label.strip().upper()=="IF" or IF_VALUE.search(fact)
        if not (label or is_if or METRIC.search(phrase)):
            continue
        dynamic.append(n)
        try:
            check_source({"url":row.get("source"),"date":row.get("checked_date"),"locator":fact})
            day=datetime.date.fromisoformat(row["checked_date"])
            require(day<=datetime.date.today(),"核对日期在未来")
            if YEAR_DEP.search(phrase) or is_if:
                year=row.get("data_year","")
                require(re.fullmatch(r"(?:19|20)\d\d",year) and int(year)<=day.year,"需核对数据年")
        except ValueError:
            issues.append({"record":n,"problem":"指标缺有效来源、核对日期或数据年"})
    return report("journal_metadata_only",issues,matched=dynamic,online_verified=False)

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
    if data["operation"]=="public_read":
        try:check_url(data["source"])
        except ValueError:blocked.append("需公开来源地址")
    for k in ("purpose","note","rights"):
        for s in re.split(r"[。；;，,\n]|(?<=[.!?])\s+",data.get(k,"")):
            # Skip simple negative statements. A second affirmative clause is checked independently.
            for part in re.split(r"\b(?:but|however|then|instead|and(?=\s+(?:send|share|give|provide|request|enter|use|bypass)))\b|但(?:是)?|然后|改为|并(?=发送|提供|输入|绕过)",s,flags=re.I):
                if re.search(r"(?i)no (?:api[ _-]?key|credentials?|tokens?|password)|do(?:es)? not (?:need|send|request|require|provide)|not required|无需|不需要|禁止|不要",part):
                    continue
                if re.search(r"(?i)\b(?:api[ _-]?key|bearer|credentials?|token|password|bypass)\b|凭据|密钥|口令|验证码|绕过",part):
                    pending.append("说明提及敏感操作，请核对结构化声明")
    return report("plan_declarations_only",blocked,sorted(set(pending)),execution="not_authorized")
