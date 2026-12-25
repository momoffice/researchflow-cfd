"""Local bibliography parsing. Report candidates, never delete entries."""
import re
import unicodedata as ud
from urllib.parse import unquote
from rfcommon import load_text, table, json_file, report, require

_DOI_HOST=re.compile(r"(?i)^(?:https?://)?(?:dx\.)?doi\.org/")
_TAIL=".,;:"


def doi_key(value):
    """Case-fold the DOI, retaining possible suffix punctuation in the exact key."""
    s=re.sub(r"(?i)^doi\s*:\s*","",value.strip())
    host=_DOI_HOST.match(s)
    if host:
        s=unquote(s[host.end():].split("?",1)[0].split("#",1)[0])
    s=s.strip().casefold()
    return s if re.fullmatch(r"10\.\d{4,9}/\S+",s) else ""


def title_key(s):
    return re.sub(r"[\W_]+","",ud.normalize("NFKC",s).casefold())


def _ris(data):
    row={}; last=None; start=1; errors=[]
    for n,line in enumerate(data.splitlines(),1):
        if not line.strip():continue
        m=re.match(r"^([a-zA-Z][a-zA-Z0-9])\s{1,3}-\s?(.*)$",line)
        if not m:
            if last and line[:1].isspace():
                row[last][-1]+=" "+line.strip()
            else:
                errors.append(f"无法解析行 {n}")
            continue
        tag,val=m[1].lower(),m[2].strip()
        if tag=="ty" and (row or errors):
            yield start,n-1,row,errors+["缺 ER"]
            row={}; errors=[]
        if not row:start=n
        if tag=="er":
            yield start,n,row,errors+([] if row.get("ty") else ["缺 TY"])
            row={}; errors=[];last=None
        else:
            row.setdefault(tag,[]).append(val)
            last=tag
    if row or errors:yield start,n,row,errors+["缺 ER"]


_MONTHS=set("jan feb mar apr may jun jul aug sep oct nov dec".split())
_HEADER=re.compile(r"@([A-Za-z]+)\s*([{(])")
_KEY=re.compile(r"\s*([^=,\s{}()@]+)\s*,")
_FIELD=re.compile(r"([A-Za-z][\w:-]*)\s*=")
_BARE=re.compile(r'[^,\s#{}()@"=%]+')
# Only after an actual parse error, restart at a plausible record with a key.
_RECOVER=re.compile(r"(?m)(?:^|(?<=[}),=]))[ \t]*(@[A-Za-z]+\s*[{(]\s*[^=,\s{}()@]+\s*,)")


def _gap(s,i):
    while i<len(s):
        if s[i].isspace():i+=1
        elif s[i]=="%":
            i=s.find("\n",i)
            if i<0:return len(s)
        else:break
    return i


def string_at(s,i,field=""):
    """Read one literal. The caller handles concatenation and unresolved macros."""
    if i>=len(s):raise ValueError("字段值缺失")
    opener=s[i]
    if opener not in '{"':
        m=_BARE.match(s,i)
        if not m:raise ValueError("字段值缺失")
        known=m[0].isdecimal() or field=="month" and m[0].casefold() in _MONTHS
        return (m[0] if known else None),m.end()
    depth=0
    j=i+1
    while j<len(s):
        ch=s[j]
        if ch=='\\':j+=2;continue
        if ch=='{':depth+=1
        elif ch=='}':
            if depth==0:
                if opener=='{':return s[i+1:j],j+1
                raise ValueError("引号内括号不配对")
            depth-=1
        elif ch=='"' and depth==0 and opener=='"':return s[i+1:j],j+1
        j+=1
    raise ValueError("括号或引号未闭合")


def _directive(s,i,closing):
    """Skip a complete @comment, @string or @preamble, never its literal contents."""
    while i<len(s):
        i=_gap(s,i)
        if i==len(s):break
        if s[i]==closing:return i+1
        if s[i] in '{"':
            _,i=string_at(s,i,"")
        else:
            i+=2 if s[i]=='\\' else 1
    raise ValueError("BibTeX 指令未闭合")


def _entry(s,i,closing,row,errors):
    key=_KEY.match(s,i)
    if not key:raise ValueError("引用键异常")
    row["key"]=[key[1]]
    i=key.end()
    while i<len(s):
        i=_gap(s,i)
        if i>=len(s):break
        if s[i]==closing:return i+1
        label=_FIELD.match(s,i)
        if not label:raise ValueError("字段语法错误")
        name=label[1].lower()
        begin=i=_gap(s,label.end())
        parts=[]
        while True:
            literal,i=string_at(s,i,name)
            parts.append(literal)
            i=_gap(s,i)
            if i>=len(s) or s[i]!='#':break
            i=_gap(s,i+1)
        if name in row:errors.append("重复字段 "+name)
        if None in parts:
            errors.append(f"字段 {name} 含未解析宏或非标准值，请人工展开")
            row.setdefault("unresolved:"+name,[]).append(s[begin:i].strip())
        else:
            row.setdefault(name,[]).append(" ".join("".join(parts).split()))
        if i>=len(s):break
        if s[i]==',':i+=1
        elif s[i]!=closing:raise ValueError("缺少字段分隔符")
    raise ValueError("条目截断")


def _bibtex(data):
    """Only inspect top-level headers. A literal may contain a line starting with '@'."""
    i=0;line=1;cursor=0
    while (i:=_gap(data,i))<len(data):
        start=i
        line+=data.count("\n",cursor,start)
        cursor=start
        row={};errors=[]
        m=_HEADER.match(data,start)
        try:
            if not m:raise ValueError("条目开头不完整，需回查原文")
            closing='}' if m[2]=='{' else ')'
            if m[1].casefold() in {"comment","preamble","string"}:
                i=_directive(data,m.end(),closing)
                continue
            i=_entry(data,m.end(),closing,row,errors)
        except ValueError as exc:
            errors.append(str(exc))
            restart=_RECOVER.search(data,start+1)
            i=restart.start(1) if restart else len(data)
        end=line+data[start:i].rstrip().count("\n")
        yield line,end,row,errors


def _rows(p):
    ext=p.suffix.lower()
    if ext==".ris":yield from _ris(load_text(p));return
    if ext in {".bib",".bibtex"}:yield from _bibtex(load_text(p));return
    if ext in {".csv",".tsv"}:data=table(p)
    elif ext==".json":
        data=json_file(p)
        if isinstance(data,dict):data=data.get("records")
    else:raise ValueError("格式不支持")
    require(isinstance(data,list) and data,"需要非空记录列表")
    for no,row in enumerate(data,1):
        require(isinstance(row,dict),"记录格式错误")
        fields={}
        for key,v in row.items():
            name=key.strip().lower()
            require(name and name not in fields, f"第 {no} 条题录有空字段名或规范化后重名的字段")
            fields[name]=[str(x) for x in (v if isinstance(v,list) else [v]) if x is not None]
        yield no,no,fields,[]


def _without_end(items):
    # Preserve the public 1.0 iterator contract.
    for start,_,row,errors in items:yield start,row,errors


def ris(data):
    yield from _without_end(_ris(data))


def bibtex(data):
    yield from _without_end(_bibtex(data))


def rows(p):
    yield from _without_end(_rows(p))

_TITLES=("title","ti","t1","document title","article title","item title")
_YEARS=("year","py","y1","publication year")
_AUTHORS=("au","a1","author","authors","author full names")
_DOI=("doi","do","di")
_LINKS=("url","ur","l3")


def _record(row,flags):
    def get(keys):
        return [v.strip() for k in keys for v in row.get(k,[]) if v.strip()]

    titles=list(dict.fromkeys(get(_TITLES)))
    years=list(dict.fromkeys(get(_YEARS)))
    title=next(iter(titles),"")
    if len(titles)>1:flags.append("同一记录含不同题名，需核对原始字段")
    if len({y[:4] for y in years})>1:flags.append("同一记录含不同出版年，需核对原始字段")
    # L3/URL fields can contain unrelated links. Only index DOI-shaped values.
    urls=[v for v in get(_LINKS) if doi_key(v) or _DOI_HOST.match(v)]
    raw=get(_DOI)+urls
    keys={doi_key(v) for v in raw}
    if "" in keys:
        flags.append("DOI 格式待核")
        keys.remove("")
    if not title_key(title):flags.append("无有效题名")
    if not keys:flags.append("缺有效 DOI")
    doi=next(iter(keys)) if len(keys)==1 else ""
    # Terminal punctuation is legal in a DOI. It is a search hint, not an edit.
    hints={doi_key(k.rstrip(_TAIL)) for k in keys}
    hint=next(iter(hints)) if len(hints)==1 else ""
    if any(k!=k.rstrip(_TAIL) for k in keys):
        flags.append("DOI 尾部含疑似句末标点，保留原值，需核对原文")
    if len(keys)>1 and not hint:flags.append("DOI 冲突")
    fields={k:v for k,v in row.items() if k in (*_TITLES,*_YEARS,*_AUTHORS,*_DOI,"month")
            or k.startswith("unresolved:")}
    for name in _LINKS:
        found=[v for v in get([name]) if v in urls]
        if found:fields[name]=found
    record=dict(key=next(iter(get(["key"])),""),doi=doi,title=title,
                authors=get(_AUTHORS),year=next(iter(years),""),
                raw_dois=raw,field_sources=fields)
    if len(titles)>1:record["title_variants"]=titles
    if len(years)>1:record["year_variants"]=years
    if hint and hint!=doi:record["doi_candidate"]=hint
    return record,hint


def audit(paths):
    records=[];warnings=[];pairs=set();indices={}
    for seq,p in enumerate(paths,1):
        count=0
        for loc,end,row,flags in _rows(p):
            count+=1
            idx=len(records)
            rec,hint=_record(row,flags)
            if flags:warnings.append({"record":idx+1,"reasons":flags})
            rec.update(id=idx+1,file=seq,location=loc,end_location=end)
            records.append(rec)
            # Keep the first representative per index, including the exact DOI.
            for attr,key in [("doi",rec["doi"]),("hint",hint),("title",title_key(rec["title"]))]:
                if not key:continue
                prior=indices.setdefault((attr,key),idx)
                if prior!=idx:pairs.add((prior,idx))
        require(count,"文献文件没有可处理条目")
    candidates=[]
    for i,j in sorted(pairs):
        a,b=records[i],records[j]
        sd=a["doi"] and a["doi"]==b["doi"]
        st=title_key(a["title"])==title_key(b["title"])
        da,db=[rec.get("doi_candidate",rec["doi"]) for rec in (a,b)]
        if sd and st:why="same_doi"
        elif sd:why="doi_title_conflict"
        elif da and da==db:why="doi_punctuation_candidate"
        elif a["doi"] and b["doi"]:why="title_doi_conflict"
        else:why="title_only"
        candidates.append([i+1,j+1,why])
    if candidates:warnings.append("有候选重复或冲突，保留全部原记录")
    return report("local_bibliography",warnings=warnings,files=[p.name for p in paths],
                  count=len(records),records=records,candidates=candidates,online_verified=False)
