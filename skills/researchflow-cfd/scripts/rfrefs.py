"""Local bibliography parsing. Report candidates, never delete entries."""
import re
import unicodedata as ud
from collections import defaultdict
from urllib.parse import unquote
from rfcommon import load_text, table, json_file, report, require

def doi_key(value):
    s=re.sub(r"(?i)^\s*(?:doi\s*:\s*)?(?:https?://(?:dx\.)?doi\.org/)?","",value.strip())
    if re.search(r"(?i)https?://",value):
        s=unquote(s.split("?",1)[0].split("#",1)[0])
    s=s.strip().casefold()
    return s if re.fullmatch(r"10\.\d{4,9}/\S+",s) else ""

def title_key(s):
    return re.sub(r"[\W_]+","",ud.normalize("NFKC",s).casefold())

def ris(data):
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
            yield start,row,errors+["缺 ER"]
            row={}; errors=[]
        if not row:start=n
        if tag=="er":
            yield start,row,errors+([] if row.get("ty") else ["缺 TY"])
            row={}; errors=[];last=None
        else:
            row.setdefault(tag,[]).append(val)
            last=tag
    if row or errors:yield start,row,errors+["缺 ER"]

def string_at(s,i):
    opener=s[i]
    if opener not in '{"':
        m=re.match(r'[^,\s#})]+',s[i:])
        if not m:raise ValueError("字段值缺失")
        if not m[0].isdecimal():raise ValueError("宏或非标准值需人工展开")
        return m[0],i+len(m[0])
    level=0
    j=i+1
    while j<len(s):
        ch=s[j]
        if ch=='\\':j+=2;continue
        if ch=='{':level+=1
        elif ch=='}':
            if level==0 and opener=='{':return s[i+1:j],j+1
            level-=1
        elif ch=='"' and level==0 and opener=='"':return s[i+1:j],j+1
        j+=1
    raise ValueError("括号或引号未闭合")

def bibtex(data):
    # Separate records before parsing fields so a damaged record cannot swallow the next one.
    markers=list(re.finditer(r'(?m)(?:^[ \t]*|(?<=[})])[ \t]*)@([A-Za-z]+)\s*([{(])',data))
    def gap(s,i):
        while i<len(s):
            if s[i].isspace():i+=1
            elif s[i]=="%":
                i=s.find("\n",i)
                if i<0:return len(s)
            else:break
        return i
    if not markers:
        yield 1,{},["没有可识别的 BibTeX 条目"]
        return
    prefix=data[:markers[0].start()]
    for n,line in enumerate(prefix.splitlines(),1):
        if line.lstrip().startswith("@"):
            yield n,{},["条目开头不完整，需回查原文"]
    offset=0; lineno=1
    for k,m in enumerate(markers):
        lineno+=data.count("\n",offset,m.start());offset=m.start()
        if m[1].lower() in ("comment","preamble","string"):continue
        s=data[m.end():markers[k+1].start() if k+1<len(markers) else None]
        closing='}' if m[2]=='{' else ')'
        row={};errors=[]
        try:
            i=s.index(",")+1
            key=s[:i-1].strip()
            if not key or re.search(r"[=\s{}]",key):raise ValueError("引用键异常")
            row["key"]=[key]
            while True:
                i=gap(s,i)
                if s[i]==closing:
                    if gap(s,i+1)<len(s):errors.append("条目后有未解析文本")
                    break
                label=re.match(r"([a-zA-Z][\w:-]*)\s*=\s*",s[i:])
                if not label:raise ValueError("字段语法错误")
                i+=label.end()
                name=label[1].lower()
                val,i=string_at(s,i)
                i=gap(s,i)
                while s[i]=='#':
                    add,i=string_at(s,gap(s,i+1))
                    val+=add
                    i=gap(s,i)
                if name in row:errors.append("重复字段 "+name)
                row.setdefault(name,[]).append(" ".join(val.split()))
                if s[i]==',':i+=1
                elif s[i]!=closing:raise ValueError("缺少字段分隔符")
        except (IndexError,ValueError) as exc:
            errors.append(str(exc) or "条目截断")
        yield lineno,row,errors

def rows(p):
    ext=p.suffix.lower()
    if ext==".ris":yield from ris(load_text(p));return
    if ext in {".bib",".bibtex"}:yield from bibtex(load_text(p));return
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
        yield no,fields,[]

def audit(paths):
    records=[]; warnings=[]; pairs=set(); indices=defaultdict(list)
    for seq,p in enumerate(paths,1):
        count=0
        for loc,row,flags in rows(p):
            count+=1
            def get(*keys):
                return [v.strip() for k in keys for v in row.get(k,[]) if v.strip()]
            def one(*keys):return next(iter(get(*keys)),"")
            titles=get("title","ti","t1")
            title=titles[0] if titles else ""
            if len(set(titles))>1:flags.append("同一记录含不同题名，需核对原始字段")
            raw=get("doi","do")
            urls=[u for u in get("url","ur") if re.match(r"(?i)https?://(?:dx\.)?doi\.org/",u)]
            dois=[doi_key(v) for v in raw+urls]
            keys=set(dois)-{""}
            if len(keys)>1:flags.append("DOI 冲突")
            if "" in dois:flags.append("DOI 格式待核")
            if not title_key(title):flags.append("无有效题名")
            if not keys:flags.append("缺有效 DOI")
            doi=next(iter(keys)) if len(keys)==1 else ""
            idx=len(records)
            if flags:warnings.append({"record":idx+1,"reasons":flags})
            rec=dict(id=idx+1,file=seq,location=loc,key=one("key"),doi=doi,title=title,
                     authors=get("au","a1","author","authors"),year=one("year","py","y1"))
            if len(set(titles))>1:rec["title_variants"]=list(dict.fromkeys(titles))
            records.append(rec)
            for attr,key in [("doi",doi),("title",title_key(title))]:
                if key:
                    prior=indices[attr,key]
                    if prior:
                        # Link to a stable representative instead of quadratic pairs.
                        pairs.add((prior[0],idx))
                    prior.append(idx)
        require(count,"文献文件没有可处理条目")
    candidates=[]
    for i,j in sorted(pairs):
        a,b=records[i],records[j]
        sd=a["doi"] and a["doi"]==b["doi"]
        st=title_key(a["title"])==title_key(b["title"])
        if sd and st:why="same_doi"
        elif sd:why="doi_title_conflict"
        elif a["doi"] and b["doi"]:why="title_doi_conflict"
        else:why="title_only"
        candidates.append([i+1,j+1,why])
    if candidates:warnings.append("有候选重复或冲突，保留全部原记录")
    return report("local_bibliography",warnings=warnings,files=[p.name for p in paths],
                  count=len(records),records=records,candidates=candidates,online_verified=False)
