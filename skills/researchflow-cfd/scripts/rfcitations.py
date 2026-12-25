"""Offline checks of numbered Word citations. No field refresh or bibliography repair."""
from collections import Counter, defaultdict
import re
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
BRACKET = re.compile(r"[\[［]([^\[\]［］\n]{1,512})[\]］]")
SEPARATOR = re.compile(r"[,，、;；]")
DASH = r"[-–—−‑~～]"
ITEM = re.compile(r"([0-9]{1,4})(?:\s*" + DASH + r"\s*([0-9]{1,4}))?")
OTHER = re.compile(r"(?:\b(?:eqs?|equations?|figs?|figures?|tables?|sections?|appendix|interval|range)\.?"
                   r"|方程(?:式)?|(?<![方格模样形显隐正])式|图|表|区间|∈)\s*$",re.I)
JOIN = re.compile(r"[\s,，、;；&–—-]*(?:and|or|to|through|和|与|至|及)?\s*",re.I)
HEADING = re.compile(r"(?:\d+[.)、]?\s*)?(?:references?|bibliography|(?:works|literature)\s+cited|参考文献)\s*[:：]?",re.I)
AFTER = re.compile(r"(?:appendi(?:x|ces)\b|supplementary (?:information|material)|"
                   r"acknowledg[e]?ments?\b|附录|致谢|作者简介)",re.I)
ENTRY = re.compile(r"^(?:[\[［]\s*([0-9]{1,4})\s*[\]］]|[(（]([0-9]{1,4})[)）]|"
                   r"([0-9]{1,4})[.)、．](?!\d))\s*(.*)$")
DOI = re.compile(r"\b10\.\d{4,9}/[^\s<>\"，。；]+",re.I)


def _numbers(s):
    ids=[]
    for part in SEPARATOR.split(s):
        m=ITEM.fullmatch(part.strip())
        if not m:return []
        a,b=int(m[1]),int(m[2] or m[1])
        if not 1<=a<=b or b-a+1+len(ids)>500:return []
        ids.extend(range(a,b+1))
    return ids


def _join_range(s):
    # [3]–[7] and [3–7] denote one range. Comma-delimited groups stay separate.
    return re.sub(r"[\]］]\s*"+DASH+r"\s*[\[［]","-",s)


def _display(s):
    """Unambiguous numeric field displays only."""
    s=_join_range(s.strip())
    if BRACKET.fullmatch(s):return _numbers(s[1:-1])
    if s.startswith("(") and s.endswith(")"):return _numbers(s[1:-1])
    return _numbers(s)


def _kind(code):
    c=" ".join(code.upper().split())
    if re.match(r"(?:ADDIN )?EN\.CITE(?:\s|$|<)",c):return "endnote"
    if re.match(r"(?:ADDIN )?EN\.REFLIST\b",c):return "reflist"
    if re.match(r"BIBLIOGRAPHY\b|ADDIN (?:ZOTERO_BIBL|CSL_BIBLIOGRAPHY)",c):return "bibliography"
    if re.match(r"CITATION\b|ADDIN (?:ZOTERO_ITEM|CSL_CITATION)",c):return "citation"
    return "other"


def _events(p):
    """Only the current paragraph. Nested text box paragraphs are indexed separately."""
    def walk(node,hidden):
        if node.tag in {W+"del",W+"moveFrom",W+"p"}:return
        if node.tag==W+"r":
            v=node.find(W+"rPr/"+W+"vanish")
            if v is not None and v.get(W+"val","1") not in ("false","off","0"):hidden=True
        if node.tag==W+"fldSimple":
            yield "simple",node.get(W+"instr","")
        elif node.tag==W+"fldChar":
            yield node.get(W+"fldCharType","unknown"),""
        elif node.tag==W+"instrText":
            yield "code",node.text or ""
        elif not hidden:
            if node.tag==W+"t":yield "text",node.text or ""
            elif node.tag==W+"tab":yield "text","\t"
            elif node.tag in (W+"br",W+"cr"):yield "text","\n"
        for sub in node:yield from walk(sub,hidden)
        if node.tag==W+"fldSimple":yield "simple_end",""
    for child in p:yield from walk(child,False)


def _project(root,issues,warnings):
    stack=[]; fields=[]; lines=[]
    for pos,p in enumerate(root.iter(W+"p"),1):
        style=p.find(W+"pPr/"+W+"pStyle")
        name=style.get(W+"val","").casefold() if style is not None else ""
        bib=name in {"bibliography","endnotebibliography","references","reference","参考文献"}
        parts=[]
        for op,s in _events(p):
            if op in ("begin","simple"):
                stack.append(dict(start=pos,simple=op=="simple",kind=_kind(s) if op=="simple" else None,
                                  code=[s],result=[]))
            elif op=="code":
                if stack and stack[-1]["kind"] is None:stack[-1]["code"].append(s)
                else:issues.append(f"第 {pos} 段存在游离的 Word 域指令")
            elif op=="separate":
                if stack and stack[-1]["kind"] is None:
                    stack[-1]["kind"]=_kind("".join(stack[-1]["code"]))
                else:issues.append(f"第 {pos} 段域分隔符失配")
            elif op in ("end","simple_end"):
                if not stack or stack[-1]["simple"]!=(op=="simple_end"):
                    issues.append(f"第 {pos} 段域结束标记失配")
                    continue
                f=stack.pop()
                code="".join(f["code"])
                kind=f["kind"] or _kind(code)
                if kind!="other":
                    if not "".join(f["result"]).strip():
                        issues.append(f"第 {f['start']} 段 {kind} 域没有可见结果")
                    fields.append((f["start"],kind,code,"".join(f["result"])))
            elif op=="text":
                if any(f["kind"] is None for f in stack):continue
                for f in stack:
                    if f["kind"]!="other":f["result"].append(s)
                    if f["kind"] in ("reflist","bibliography"):bib=True
                # Count an explicit citation once even if its result spans multiple runs.
                parts.append(" " if any(f["kind"] in ("citation","endnote") for f in stack) else s)
            else:
                issues.append(f"第 {pos} 段出现未知的域标记")
        auto=p.find(W+"pPr/"+W+"numPr") is not None
        lines.append((pos,"".join(parts).strip(),bib,auto))
    for f in stack:issues.append(f"第 {f['start']} 段开始的域未闭合")
    return lines,fields


def _endnote(pos,code,shown,issues,warnings):
    tag=f"第 {pos} 段 EndNote"
    start=code.find("<")
    if start<0:
        warnings.append(tag+" 缺少可读的内嵌题录，需回查文献库")
        return []
    raw=code[start:].strip()
    if len(raw)>2_000_000 or re.search(r"<!\s*(?:DOCTYPE|ENTITY)",raw,re.I):
        issues.append(tag+" 元数据超限或含不支持的声明")
        return []
    try:
        meta=ET.fromstring(raw)
    except ET.ParseError:
        issues.append(tag+" 元数据 XML 不完整")
        return []
    cites=meta.findall("./Cite")
    if meta.tag!="EndNote" or not cites:
        issues.append(tag+" 缺少 EndNote/Cite 结构")
        return []
    if shown and len(cites)!=len(shown):
        issues.append(tag+" 记录数与显示编号数量不符")
    records=[]
    displays=[]
    for c in cites:
        marker=c.find("DisplayText")
        if marker is not None:displays.append("".join(marker.itertext()).strip())
        rec=c.find("record")
        if rec is None:
            warnings.append(tag+" 的 Cite 未附完整 record")
            continue
        recid=(rec.findtext("rec-number") or "").strip()
        short=(c.findtext("RecNum") or "").strip()
        if short and recid and recid!=short:issues.append(tag+" RecNum 与 rec-number 不一致")
        title=(rec.findtext("titles/title") or "").strip()
        year=(rec.findtext("dates/year") or c.findtext("Year") or "").strip()
        if not title or not (recid or short):
            warnings.append(tag+" 内嵌题名或记录号不全")
        key=rec.find("foreign-keys/key")
        db=key.get("db-id","").strip() if key is not None else ""
        records.append(dict(paragraph=pos,record_id=recid or short,library=db,title=title,year=year))
    if displays:
        parsed=[_display(d) for d in displays]
        if shown and all(parsed) and sorted(i for group in parsed for i in group)!=sorted(shown):
            issues.append(tag+" 内嵌 DisplayText 与正文显示编号不一致")
        elif shown and not all(parsed):
            warnings.append(tag+" 的 DisplayText 非标准编号形式，请核对显示结果")
    return records


def _plain(line,pos,warnings):
    line=_join_range(line)
    last=-1
    excluded=False
    for m in BRACKET.finditer(line):
        excluded=bool(OTHER.search(line[max(0,m.start()-80):m.start()]) or
                      (excluded and m.start()-last<=64 and JOIN.fullmatch(line[last:m.start()])))
        last=m.end()
        if excluded:continue
        ids=_numbers(m[1])
        if ids:
            if any(1800<=i<=2099 for i in ids):
                warnings.append(f"第 {pos} 段疑似年份或大编号，请人工确认")
                continue
            yield ids
        elif re.fullmatch(r"[0-9\s,，、;；～~\-–—−‑]+",m[1]):
            warnings.append(f"第 {pos} 段方括号内数字范围异常或含零，未纳入引文")


def _merged_groups(groups,ambiguous,issues,warnings):
    """Check consistency without assigning a number from the XML record order.

    A number and a record can correspond only if they occur in exactly the
    same groups. Matching multiplicities of these signatures tests whether
    any bijection exists, even with no single citations. A repeated signature
    remains ambiguous and is never used as an individual mapping.
    """
    if ambiguous:
        if groups:warnings.append("多组参考文献的编号上下文不确定，请分区核对 EndNote 引文")
        return
    libraries=defaultdict(list)
    comparing_merged=len(groups)>1 and any(len(g[1])>1 for g in groups)
    for position,ids,records in groups:
        if not ids or len(ids)!=len(records) or any(not x["record_id"] or not x["title"] for x in records):
            continue
        dbs={r["library"] for r in records}
        if len(dbs)!=1:
            warnings.append(f"第 {position} 段涉及不同或不明文献库，需人工核对")
            continue
        db=next(iter(dbs))
        if not db and comparing_merged:
            warnings.append("EndNote 合并引文的文献库标识不全，无法确认同库映射")
            continue
        keys={r["record_id"] for r in records}
        if len(keys)!=len(ids):
            issues.append(f"第 {position} 段合并引文内 EndNote 记录号重复")
            continue
        libraries[db].append((position,ids,keys))
    if len(libraries)>1:warnings.append("检测到不同文献库，未跨库匹配 EndNote 编号")
    for rows in libraries.values():
        if len(rows)<2 or all(len(row[1])==1 for row in rows):continue
        numbers=defaultdict(list)
        records=defaultdict(list)
        for j,(_,ids,keys) in enumerate(rows):
            for num in set(ids):numbers[num].append(j)
            for key in keys:records[key].append(j)
        left=Counter(map(tuple,numbers.values()))
        right=Counter(map(tuple,records.values()))
        if left!=right:
            bad=set(left-right)|set(right-left)
            positions=sorted({rows[j][0] for signature in bad for j in signature})
            issues.append(f"第 {positions} 段同库合并引文的编号与 EndNote 记录集合冲突")


def audit_citations(root):
    """Return JSON-serializable, local findings for the Word main story."""
    issues=[];warnings=[]
    lines,fields=_project(root,issues,warnings)
    ambiguous=(sum(1 for _,line,_,_ in lines if HEADING.fullmatch(line))>1 or
               sum(kind in ("reflist","bibliography") for _,kind,_,_ in fields)>1)
    merged=[]
    calls=defaultdict(list); entries=defaultdict(list)
    records=[]; ids_by_key={}; keys_by_id={}; title_by_key={}
    def note(pos,ids):
        if len(ids)!=len(set(ids)):issues.append(f"第 {pos} 段同组引文重复编号")
        for i in ids:calls[i].append(pos)

    for pos,kind,code,display in fields:
        if kind not in ("endnote","citation"):continue
        ids=_display(display)
        if ids:note(pos,ids)
        elif display.strip():warnings.append(f"第 {pos} 段引文并非可解析的数字编号，需人工核对")
        if kind!="endnote":continue
        items=_endnote(pos,code,ids,issues,warnings)
        merged.append((pos,ids,items))
        records.extend(items)
        for rec in items:
            if not rec["record_id"]:continue
            key=rec["library"],rec["record_id"]
            title=rec["title"].casefold()
            if title and title_by_key.setdefault(key,title)!=title:
                issues.append(f"第 {pos} 段 EndNote 同一记录号对应不同题名")
            if len(ids)==len(items)==1 and not ambiguous:
                num=ids[0]
                if keys_by_id.setdefault((key[0],num),key)!=key:
                    issues.append(f"第 {pos} 段同一引文 [{num}] 对应不同 EndNote 记录")
                if ids_by_key.setdefault(key,num)!=num:
                    issues.append(f"第 {pos} 段同一 EndNote 记录对应多个引文编号")

    _merged_groups(merged,ambiguous,issues,warnings)
    heading=False;section_seen=False
    for pos,line,bib,auto in lines:
        if not line:continue
        if HEADING.fullmatch(line):heading=section_seen=True;continue
        if AFTER.match(line):heading=False
        if not (heading or bib):
            for ids in _plain(line,pos,warnings):note(pos,ids)
            continue
        section_seen=True
        for part in line.splitlines():
            if not part.strip():continue
            m=ENTRY.match(part.strip())
            if not m:
                label="自动编号" if auto else "无显式编号"
                warnings.append(f"第 {pos} 段文献{label}，需核对续行或非数字格式")
                continue
            num=int(m[1] or m[2] or m[3])
            if not num or not m[4].strip():issues.append(f"第 {pos} 段文献编号或内容无效")
            entries[num].append((pos,m[4].strip()))

    cited=sorted(calls);listed=sorted(entries)
    missing=sorted(set(cited)-set(listed))
    extra=sorted(set(listed)-set(cited))
    duplicate=sorted(n for n in entries if len(entries[n])>1)
    gaps=sorted(set(range(1,max(cited+listed,default=0)))-set(cited)-set(listed))
    if not cited:warnings.append("正文未识别可核的数字引文，需检查是否采用作者年份、上标或其他格式")
    if not section_seen:warnings.append("未定位文献表标题、样式或文献表域，可能需手动指定范围")
    for num in missing:
        msg=f"第 {min(calls[num])} 段引文 [{num}] 无匹配的可见文末编号"
        (issues if listed or not section_seen else warnings).append(msg)
    for num in extra:warnings.append(f"第 {entries[num][0][0]} 段文献 [{num}] 未匹配到数字引文")
    for num in duplicate:
        issues.append(f"文献 [{num}] 编号重复，见段落 "+str([p for p,_ in entries[num]]))
    if gaps:warnings.append(f"可见数字序列有 {len(gaps)} 个空档，须核对编号规则，不据此推断缺失篇数")
    seen={}; normalized={}
    for n,rows in entries.items():
        for pos,entry in rows:
            same=" ".join(entry.casefold().split())
            prev=normalized.setdefault(same,n)
            if same and prev!=n:
                warnings.append(f"第 {pos} 段文献 [{n}] 与 [{prev}] 条目相同，请查重")
            for doi in DOI.findall(entry.casefold()):
                key=doi.rstrip(".,;")
                prev=seen.setdefault(key,n)
                if prev!=n:warnings.append(f"第 {pos} 段文献 [{n}] 与 [{prev}] 有相同 DOI，请查重")
    return dict(scope="main_story_numbered_references",issues=list(dict.fromkeys(issues)),
                warnings=list(dict.fromkeys(warnings)),cited=cited,listed=listed,
                missing=missing,uncited=extra,duplicate_numbers=duplicate,numbering_gaps=gaps,
                citation_paragraphs={str(i):sorted(set(calls[i])) for i in cited},
                reference_paragraphs={str(i):[p for p,_ in entries[i]] for i in listed},
                endnote_cite_fields=sum(kind=="endnote" for _,kind,_,_ in fields),
                endnote_reflist_fields=sum(kind=="reflist" for _,kind,_,_ in fields),
                endnote_records=len(records),records=records,online_verified=False,
                citation_support="not_assessed")
