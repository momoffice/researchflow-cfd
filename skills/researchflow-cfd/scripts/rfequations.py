"""Audit visible decimal labels, cross-references and Word bookmark integrity.

Only the main document is inspected. No OLE activation or formula evaluation.
"""
import re
from collections import Counter, defaultdict
from rfcommon import paragraph_text_nodes


LABEL = {"equations": "公式", "figures": "图", "tables": "表"}
HEAD = re.compile(r"(?<![A-Za-z])(?:eq(?:uation)?s?|formula(?:e|s)?|fig(?:ure)?s?|tab(?:le)?s?)(?![A-Za-z])\.?|公式|(?<![方格模样形显隐正])式|图|表", re.I)
NUMBER = re.compile(r"(?:\(\s*(\d{1,6})\s*\)|\[\s*(\d{1,6})\s*\]|(\d{1,6}))(?!\d|\.\d)")
CONT = re.compile(r"\s*(?:(?:,|、)\s*(?:and\s+)?|and\b|&|和|及|[-−–—~至]|to\b)\s*",re.I)
STANDALONE = re.compile(r"(?:\((\d{1,6})\)|\[(\d{1,6})\])")
FIELD = re.compile(r'^\s*(SEQ|REF|PAGEREF|NOTEREF)\b\s*(?:"([^"]+)"|([^\\\s]+))?',re.I)
BAD_REF = re.compile(r"Error!\s*(?:Reference source not found|Bookmark not defined)|错误[!！]\s*(?:未找到引用源|未定义书签)",re.I)
CAPTION = re.compile(r"caption|图题|表题|题注",re.I)
NARRATIVE = re.compile(r"(?:shows?|presents?|summari[sz]es?|provides?|displays?|plots?|lists?|illustrates?|"
                       r"demonstrates?|contains?|compares?|reports?|describes?|indicates?|depicts?|"
                       r"gives?|is|was|has|and|to|in|also|further|clearly|can|reveals?|quantifies?)\b"
                       r"|所示|显示|呈现|列出|中的?|给出|表明|说明|可见|分别|和|与",re.I)


def _kind(head):
    token=head.lower().strip(".")
    if token in ("eq","eqs","equation","equations","formula","formulas","formulae","公式","式"):return "equations"
    if token in ("fig","figs","figure","figures","图"):return "figures"
    if token in ("tab","tabs","table","tables","表"):return "tables"


def _normalize(text):
    return text.translate(str.maketrans("（）［］，","()[],"))


def _labels(tail):
    """Return number, end offset, and review note for a list following an explicit label."""
    first=re.match(r"\s*",tail).end()
    # A single pair of delimiters around a list, as in Equations [1, 3–5].
    block=re.match(r"(?:\[([0-9 ,、–—\-至]+)\]|\(([0-9 ,、–—\-至]+)\))",tail[first:])
    if block and not (block[1] or block[2]).strip().isdecimal():
        group=block[1] or block[2]
        seq=_labels(group)
        return [(n,first+block.end(),msg) for n,_,msg in seq] or [(None,0,"编号格式待核")]
    token=NUMBER.match(tail,first)
    if not token:
        if re.match(r"(?:[([]\s*)?(?:\d|[A-Z]\d+|[IVXLCDM]+\b)",tail[first:]):
            return [(None,0,"非标准编号或分级编号需人工复核")]
        return []
    result=[]
    prev=None
    is_range=False
    delimiter=tail[first] if tail[first:first+1] in ("[","(") else ""
    while token:
        n=int(next(x for x in token.groups() if x))
        pos=token.end()
        panel=re.match(r"\([a-z](?:[–—-][a-z])?\)|[a-z](?![a-z])",tail[pos:],re.I)
        if panel:
            pos+=panel.end()
            result.append((n,pos,"子编号仅核对主编号"))
        elif prev is not None and is_range:
            if not (prev<n<=prev+500):
                result.append((n,pos,"编号范围逆序或过长"))
            else:
                result.extend((x,pos,"") for x in range(prev+1,n+1))
        else:
            result.append((n,pos,""))
        prev=n
        more=CONT.match(tail,pos)
        if not more:break
        is_range=bool(re.search("[-−–—~至]|to",more[0],re.I))
        pos=more.end()
        # Do not swallow a citation or numeric measurement after a formula.
        if delimiter and tail[pos:pos+1]!=delimiter:break
        if not delimiter and tail[pos:pos+1] in ("[","("):break
        token=NUMBER.match(tail,pos)
    return result


def _read_document(root,issues,warnings):
    """Collect paragraph metadata. Bookmarks can start or end outside paragraphs."""
    w=root.tag.rpartition("}")[0]+"}" if "}" in root.tag else ""
    paras=[]
    owners={}
    stack=[]
    fields=[]
    bookmarks={}
    started={}
    closed=set()
    groups=defaultdict(list)
    names=set()
    visible=[]
    math_count={"mathtype":0,"omml":0,"other_equation_ole":0}
    for node in root.iter():
        p,tr,deleted=owners.pop(node,(None,None,False))
        tag=node.tag
        if tag==w+"tr":tr=node
        if tag==w+"p":
            p=dict(n=len(paras)+1,style="",text=[],math=False,display=False,automatic=False,seq=[],row=tr)
            paras.append(p)
            groups[tr if tr is not None else node].append(p)
        deleted=deleted or tag in (w+"del",w+"moveFrom")
        for child in node:owners[child]=(p,tr,deleted)
        if deleted:continue
        n=p["n"] if p else len(paras) or 1
        if tag==w+"bookmarkStart":
            ident=node.get(w+"id")
            name=node.get(w+"name","").strip()
            if not ident or not name or ident in started or name.casefold() in names:
                issues.append(f"第 {n} 段附近书签名称或 ID 缺失或重复")
            else:
                started[ident]=(name,len(visible),n)
                names.add(name.casefold())
        elif tag==w+"bookmarkEnd":
            ident=node.get(w+"id")
            if ident not in started or ident in closed:
                issues.append(f"第 {n} 段附近存在无起点或重复的书签终点")
            else:
                key,i,at=started[ident]
                closed.add(ident)
                bookmarks[key.casefold()]=(key,at,"".join(visible[i:]).strip())
        elif tag==w+"hyperlink" and node.get(w+"anchor"):
            fields.append((n,'REF "'+node.get(w+"anchor")+'"',"","anchor"))
        elif tag==w+"fldSimple":
            fields.append((n,node.get(w+"instr",""),"".join(t.text or "" for t in paragraph_text_nodes(node)),"simple"))
        elif tag==w+"fldChar":
            action=node.get(w+"fldCharType","")
            if action=="begin":stack.append([n,[],None])
            elif action=="separate" and stack:stack[-1][2]=len(visible)
            elif action=="end" and stack:
                at,parts,i=stack.pop()
                fields.append((at,"".join(parts),"".join(visible[i:]) if i is not None else "","complex"))
        elif tag==w+"instrText" and stack and stack[-1][2] is None:
            stack[-1][1].append(node.text or "")
        elif p:
            if tag==w+"pStyle":p["style"]=node.get(w+"val","")
            elif tag==w+"numId":p["automatic"]=node.get(w+"val")!="0"
            elif tag==w+"t" or tag in {w+"br",w+"tab"}:
                v=(node.text or "") if tag==w+"t" else " "
                p["text"].append(v)
                visible.append(v)
            elif tag.endswith("}oMathPara"):
                p["display"]=True
            elif tag.endswith("}oMath"):
                p["math"]=True
                math_count["omml"]+=1
            elif tag.endswith("}OLEObject"):
                prog=node.get("ProgID","").casefold()
                if "equation" in prog or "mathtype" in prog:
                    p["math"]=True
                    key="mathtype" if "dsmt" in prog or "mathtype" in prog else "other_equation_ole"
                    math_count[key]+=1
    for ident in sorted(started.keys()-closed):
        key,_,n=started[ident]
        issues.append(f"第 {n} 段附近书签 {key} 缺少终点")
    for p in paras:
        p["text"]=_normalize("".join(p["text"]).strip())
        if BAD_REF.search(p["text"]):issues.append(f"第 {p['n']} 段显示交叉引用错误")
    refs=[]
    for n,instr,value,form in fields:
        if re.match(r"^\s*HYPERLINK\s+\\l\s+",instr,re.I):
            instr=re.sub(r"^\s*HYPERLINK\s+\\l\s+","REF ",instr,flags=re.I)
            form="anchor"
            value=""
        match=FIELD.match(instr)
        if not match:continue
        command=match[1].upper()
        target=match[2] or match[3] or ""
        if not target:
            issues.append(f"第 {n} 段 {command} 域缺少目标")
            continue
        if command=="SEQ":
            kind=_kind(target)
            if kind and n<=len(paras):
                if re.search(r"\\c\b",instr,re.I):
                    warnings.append(f"第 {n} 段 SEQ 重用已有编号，需人工核对")
                    continue
                cached=re.fullmatch(r"\s*(\d{1,6})\s*",value)
                if cached:paras[n-1]["seq"].append((kind,int(cached[1])))
                else:warnings.append(f"第 {n} 段 SEQ {target} 无可用十进制缓存，需人工更新核实")
            elif not kind:
                warnings.append(f"第 {n} 段自定义 SEQ {target} 需人工核实")
            continue
        dest=bookmarks.get(target.casefold())
        refs.append(dict(paragraph=n,field="hyperlink" if form=="anchor" else command,
                         bookmark=target,target_paragraph=dest[1] if dest else None))
        if not dest:
            issues.append(f"第 {n} 段 {command} 缺少目标书签 {target}")
        elif form!="anchor" and not value.strip():
            warnings.append(f"第 {n} 段 {command} 域没有可见缓存")
        elif command=="REF" and form!="anchor" and not re.search(r"\\[nrwp]\b",instr,re.I):
            def numeric(s):
                z=s.strip()
                return z if re.fullmatch(r"\d{1,6}",z) or STANDALONE.fullmatch(z) else None
            a,b=numeric(value),numeric(dest[2])
            if a and b and a!=b:
                issues.append(f"第 {n} 段 REF 缓存 {a} 与书签 {target} 的 {b} 不同")
    return paras,groups.values(),math_count,[a for a,_,_ in bookmarks.values()],refs


def _summary(kind,defs,mentions,issues,warnings):
    label=LABEL[kind]
    numbers=[a["number"] for a in defs]
    counts=Counter(numbers)
    found=set(numbers)
    refs=sorted({a["number"] for a in mentions})
    repeated=sorted(n for n,c in counts.items() if c>1)
    missing=sorted(set(refs)-found)
    if repeated:
        locations=[r["paragraph"] for r in defs if counts[r["number"]]>1]
        issues.append(f"{label}编号重复 {repeated}，所在段 {locations}")
    if missing:
        locations="、".join(map(str,sorted({r["paragraph"] for r in mentions if r["number"] not in found})))
        warnings.append(f"第 {locations} 段指向的{label}编号 {missing} 未找到对应题注或公式，请核实自动编号")
    if numbers!=sorted(numbers):warnings.append(f"{label}编号顺序异常，涉及段落 {[d['paragraph'] for d in defs]}")
    if 0 in found:warnings.append(f"{label}含编号 0，需核实")
    gaps=[]
    if found:
        if max(found)<=10000:
            gaps=sorted(set(range(1,max(found)+1))-found)
            if gaps:warnings.append(f"{label}未检出编号 {gaps[:30]}，请核实起始编号和缺号")
        else:warnings.append(f"{label}编号较大，未展开缺号")
    return dict(numbers=numbers,references=refs,missing=missing,duplicates=repeated,
                gaps=gaps,unreferenced=sorted(found-set(refs)),definitions=defs,mentions=mentions)


def audit_equations(root):
    """Audit one WordprocessingML document element. All locations are 1-based w:p indices."""
    issues,warnings=[],[]
    paras,groups,counts,bookmarks,refs=_read_document(root,issues,warnings)
    definitions=defaultdict(list)
    mentions=defaultdict(list)
    styles={p["style"] for p in paras if p["seq"] and p["style"] and
            p["style"].casefold() not in {"normal","bodytext","正文"}}
    def define(p,kind,num):
        definitions[kind].append(dict(number=num,paragraph=p["n"]))
    for group in groups:
        equations=[p for p in group if p["math"]]
        if not equations and group[0]["row"] is not None:
            for p in group:
                if STANDALONE.fullmatch(p["text"]) and not p["seq"]:
                    warnings.append(f"第 {p['n']} 段表格中有疑似公式编号，同行未发现可识别的公式对象")
        if equations and (equations[0]["row"] is not None or any(p["display"] for p in equations)):
            if not any(STANDALONE.fullmatch(p["text"]) or any(k=="equations" for k,_ in p["seq"])
                       or (p["math"] and re.fullmatch(r"\d{1,6}",p["text"])) for p in group):
                warnings.append(f"第 {equations[0]['n']} 段含独立或表内公式，未识别编号，请核对是否需要编号")
        for p in group:
            t=p["text"]
            n=p["n"]
            seq=p["seq"]
            for k,num in seq:define(p,k,num)
            if equations and not any(k=="equations" for k,_ in seq):
                if STANDALONE.fullmatch(t) or (p["math"] and re.fullmatch(r"\d{1,6}",t)):
                    define(p,"equations",int(t.strip("()[]")))
                elif p["math"] and not t and p["automatic"]:
                    warnings.append(f"第 {n} 段公式编号由列表生成，需在 Word 中核实")
            caption=bool(CAPTION.search(p["style"]) or p["style"] in styles)
            if caption and not seq and (p["automatic"] or (t and not HEAD.match(t))):
                warnings.append(f"第 {n} 段为题注样式，未识别独立编号，请检查题注是否被拆开或使用自动编号")
            for m in HEAD.finditer(t):
                kind=_kind(m[0])
                labels=_labels(t[m.end():])
                for j,(num,end,msg) in enumerate(labels):
                    if msg:warnings.append(f"第 {n} 段{LABEL[kind]}{msg}")
                    if num is None:continue
                    suffix=t[m.end()+end:].strip()
                    if m.start()==0 and j==0:
                        if (kind,num) in seq:continue
                        if caption or (kind!="equations" and not seq and len(labels)==1 and
                                       not NARRATIVE.match(suffix) and
                                       (not suffix or suffix[0] in ".:：–—-" or suffix[0].isupper())):
                            define(p,kind,num)
                            if not caption:warnings.append(f"第 {n} 段按行首格式推定为{LABEL[kind]}题注，需核实")
                            continue
                    mentions[kind].append(dict(number=num,paragraph=n))
    summary={}
    for k in LABEL:
        defs=sorted(definitions[k],key=lambda x:x["paragraph"])
        summary[k]=_summary(k,defs,mentions[k],issues,warnings)
    return dict(**summary,**counts,bookmarks=bookmarks,cross_references=refs,
                issues=list(dict.fromkeys(issues)),warnings=list(dict.fromkeys(warnings)),
                formula_semantics="not_assessed")
