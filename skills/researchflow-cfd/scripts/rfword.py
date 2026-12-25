"""Guarded, local DOCX comparison and plan-based copy editing."""
import io
import os
import re
import stat
import zipfile
import unicodedata
from pathlib import PureWindowsPath
from xml.sax.saxutils import escape
from check_record import fields
from rfcommon import json_file, regular_file, report, require, sha, text, native_notes, paragraph_text_nodes
from rfdocx import Document, MAIN, w
from rfcitations import audit_citations
from rfequations import audit_equations
from rflanguage import compare_text, suggest


def audits(doc):
    return audit_citations(doc.root),audit_equations(doc.root)


def inspect_word(doc):
    citations,equations=audits(doc)
    notes=doc.notes+doc.no_write+citations["warnings"]+equations["warnings"]
    counts=native_notes(doc.views,"input",notes)
    return report("word_inventory",doc.errors+citations["issues"]+equations["issues"],
                  notes,native_notes=counts,
                  source_sha256=doc.sha,inventory=doc.inventory,integrity_errors=doc.errors,
                  write_restrictions=doc.no_write,citations=citations,equations=equations,
                  protected=doc.locks,layout="not_rendered",object_math="not_interpreted")


def compare_docs(a,b):
    errors=list(a.errors)+list(b.errors)
    notes=list(a.notes)+list(b.notes)+a.no_write+b.no_write
    counts=native_notes(a.views,"before",notes)+native_notes(b.views,"after",notes)
    changed=[k for k in sorted(a.hashes.keys() | b.hashes.keys()) if a.hashes.get(k)!=b.hashes.get(k)]
    if set(changed)-{MAIN}:errors.append("正文之外的部件或包关系发生变化")
    if a.skeleton!=b.skeleton:errors.append("受保护内容、域、格式或 XML 结构变化")
    if len(a.ps)==len(b.ps) and len(a.nodes)==len(b.nodes):
        for i,(p,q) in enumerate(zip(a.ps,b.ps),1):
            if a.texts[i-1]==b.texts[i-1] and [t.text for t in paragraph_text_nodes(p)]!=[t.text for t in paragraph_text_nodes(q)]:
                errors.append(f"第 {i} 段文字在格式节点间移动")
    if len(a.nodes)==len(b.nodes) and a.skeleton==b.skeleton:
        for u,v in zip(a.nodes,b.nodes):
            if bool((u.text or "").strip())!=bool((v.text or "").strip()):
                errors.append("文本节点内容被清空或填入，请核对格式和归属")
                break
    if a.inventory!=b.inventory:errors.append("Word 对象或结构清单变化")
    old,new=audits(a),audits(b)
    for label,before,after in zip(("引文与文献","公式与图表指向"),old,new):
        if before!=after:errors.append(label+"发生变化")
        if before["issues"] or before["warnings"]:notes.append("原稿已有待核项，请看原件检查结果："+label)
    edits=[]
    if len(a.ps)==len(b.ps):
        for i,(x,y) in enumerate(zip(a.texts,b.texts),1):
            if x==y:continue
            risk=compare_text(x,y)
            edits.append(dict(paragraph=i,before=x,after=y,**risk))
            errors.extend(f"第 {i} 段 {msg}" for msg in risk["issues"])
            notes.extend(f"第 {i} 段 {msg}" for msg in risk["warnings"])
    if changed:
        notes.append("需人工逐句复核并在同一渲染环境比版")
    return report("word_preservation",list(dict.fromkeys(errors)),list(dict.fromkeys(notes)),
                  source_sha256=a.sha,copy_sha256=b.sha,before=a.inventory,after=b.inventory,native_notes=counts,
                  changed_parts=changed,protected_xml_equal=a.skeleton==b.skeleton,
                  changed_paragraphs=edits,layout="not_rendered",scientific_equivalence="not_assessed")


def insertion_edges(p,editable):
    """Do not choose a side of a zero-width anchor or a protected run."""
    items=[]
    for child in p:
        if child.tag==w("pPr"):continue
        if child.tag==w("r"):
            items.extend(x for x in child if x.tag!=w("rPr"))
        else:
            items.append(child)
    left={v for k,v in enumerate(items) if k and items[k-1] not in editable}
    right={v for k,v in enumerate(items[:-1]) if items[k+1] not in editable}
    return left,right


def find_span(doc,i,before,after):
    """Only touch a single plain run after trimming unchanged context."""
    require(type(i) is int and 1<=i<=len(doc.ps),"段号无效")
    require(i not in doc.locks,f"第 {i} 段受保护，仅列建议："+str(doc.locks.get(i,"")))
    original=doc.texts[i-1]
    at=original.find(before)
    require(at>=0 and original.find(before,at+1)<0,f"第 {i} 段原文缺失或出现多次，请扩充定位上下文")
    require(before!=after,"未发生修改")
    lead=len(os.path.commonprefix([before,after]))
    tail=len(os.path.commonprefix([before[lead:][::-1],after[lead:][::-1]]))
    a=at+lead
    b=at+len(before)-tail
    repl=after[lead:len(after)-tail]
    start=0
    options=[]
    for node in paragraph_text_nodes(doc.ps[i-1]):
        s=node.text or ""
        if s and node in doc.editable and start<=a<=b<=start+len(s):
            options.append((node,a-start,b-start,repl))
        start+=len(s)
    if len(options)>1 and a==b and at==a:
        options=[item for item in options if item[1]==0]
    require(len(options)==1,f"第 {i} 段改动跨格式或位于文本边界，仅列建议")
    if a==b:
        node,left,right,_=options[0]
        before_locked,after_locked=insertion_edges(doc.ps[i-1],doc.editable)
        require(not ((not left and node in before_locked) or
                     (right==len(node.text) and node in after_locked)),
                f"第 {i} 段插入点紧邻受保护标记，请人工定位")
    return at,options[0]


def recommendations(doc):
    entries=[]
    for i,s in enumerate(doc.texts,1):
        for edit in suggest(s):
            restriction=None
            try:find_span(doc,i,edit["before"],edit["after"])
            except ValueError as exc:restriction=str(exc)
            entries.append(dict(paragraph=i,**edit,manual_reason=restriction))
    return report("english_suggestions",doc.errors,doc.no_write+doc.notes,source_sha256=doc.sha,
                  suggestions=entries,auto_applied=False,coverage="limited_patterns",paragraph_risk_count=0)


def validate_phrase(raw):
    require(all(unicodedata.category(c) not in {"Cc","Cf","Cs","Zl","Zp"} for c in text(raw)),
            "不可插入或替换不可见的控制与格式字符")
    require(len(raw)<=8192 and not re.search(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ud800-\udfff\ufffe\uffff]",raw),
            "修改不能使用控制符、隐藏方向标记或跨行文本")


def _margins(value):
    return value[:len(value)-len(value.lstrip())],value[len(value.rstrip()):]


def compose(doc,plan):
    fields(plan,{"source_sha256","edits"})
    require(plan["source_sha256"]==doc.sha,"计划与原件 SHA-256 不符，请重新定位")
    edits=plan["edits"]
    require(isinstance(edits,list) and 1<=len(edits)<=500,"每批需 1 至 500 条明确修改")
    ranges={}
    edits_by_node={}
    for item in edits:
        fields(item,{"paragraph","before","after","reason"})
        i,old,new=item["paragraph"],item["before"],item["after"]
        validate_phrase(old)
        validate_phrase(new)
        validate_phrase(item["reason"])
        at,(node,left,right,repl)=find_span(doc,i,old,new)
        locations=ranges.setdefault(i,[])
        require(not any(start<at+len(old) and at<end for start,end in locations),"多个定位片段重叠")
        locations.append((at,at+len(old)))
        edits_by_node.setdefault(node,[]).append((left,right,repl))
    replacements={}
    for node,steps in edits_by_node.items():
        a,b=doc.offsets[node]
        require(b>a and b"<" not in doc.raw[a:b] and len(node)==0,"复杂内嵌文本不自动修改")
        new=node.text
        for left,right,value in sorted(steps,reverse=True):
            new=new[:left]+value+new[right:]
        require(new.strip() and (_margins(new)==_margins(node.text) or
                                 node.get("{http://www.w3.org/XML/1998/namespace}space")=="preserve"),
                "修改会改变 Word 对边界空格的处理")
        replacements[node]=escape(new).encode("utf8")
    result=doc.patch(replacements)
    dest=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(doc.blob)) as src,zipfile.ZipFile(dest,"w") as out:
        out.comment=src.comment
        for info in src.infolist():
            content=result if info.filename==MAIN else src.read(info)
            out.writestr(info,content)
    copy=Document(dest.getvalue())
    for i,locations in ranges.items():
        expected=doc.texts[i-1]
        for a,b in sorted(locations,reverse=True):
            edit=next(it for it in edits if it["paragraph"]==i and it["before"]==doc.texts[i-1][a:b])
            expected=expected[:a]+edit["after"]+expected[b:]
        require(copy.texts[i-1]==expected,"段落回读与计划不一致")
    return copy


def safe_destination(root,raw):
    pieces=text(raw).split("/")
    parent=root
    for j,part in enumerate(pieces):
        require(part and part not in (".","..") and part==part.rstrip(" .") and
                not re.search(r'[\\:<>"|?*\x00-\x1f]',part) and not PureWindowsPath(part).is_reserved(),
                "输出须为项目内普通相对路径")
        parent=parent/part
        if j+1<len(pieces):
            entry=parent.lstat()
            require(stat.S_ISDIR(entry.st_mode) and not getattr(entry,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT,
                    "输出目录不得含链接或重解析点")
    require(parent.suffix.lower()==".docx" and parent.parent.resolve(strict=True).is_relative_to(root),
            "只输出项目内 DOCX 副本")
    require(not parent.exists() and not parent.is_symlink(),"目标已存在，禁止覆盖")
    return parent


def execute(root,paths,args):
    if args.action=="word":
        require(1<=len(paths)<=2,"请提供原稿，或原稿和副本各一份")
        a=Document.read(paths[0])
        if len(paths)==1:
            require(not args.renders,"页面对照需提供原稿与副本")
            return inspect_word(a)
        result=compare_docs(a,Document.read(paths[1]))
        if args.renders:
            from rfpages import check_pages
            pdfs=[regular_file(root,name) for name in args.renders]
            layout=check_pages(*pdfs,result["changed_paragraphs"])
            result["layout"]=layout
            if layout["text_check"]=="unexpected_text":
                result["issues"].append("PDF 中有超出实际段落改动的文本差异，请核查导出版本和域显示")
                result["status"]="blocked"
            if layout["text_check"]=="not_verifiable":
                result["warnings"].append("无法在 PDF 中唯一定位改动文字，请核查提取顺序、嵌字及扫描页")
            if layout["changed_pages"]:
                result["warnings"].append("按 changed_pages 在 Word 中逐页检查排版及相邻分页")
            if result["status"]=="ok" and result["warnings"]:result["status"]="review"
        return result
    src=paths[0]
    doc=Document.read(src)
    if not args.plan:
        require(not args.output,"写入新副本必须提供定位计划")
        return recommendations(doc)
    require(not doc.errors and not doc.no_write,"原件不适合自动修改："+str(doc.errors+doc.no_write))
    plan=json_file(regular_file(root,args.plan))
    proposed=compose(doc,plan)
    result=compare_docs(doc,proposed)
    paragraphs=result["changed_paragraphs"]
    result.update(scope="english_plan",requested_edits=plan["edits"],written=False,
                  paragraph_risk_count=sum(bool(x["issues"] or x["warnings"]) for x in paragraphs))
    risky=any(x["warnings"] for x in paragraphs)
    if risky:
        result["issues"].append("检测到语义风险，保留对照供人工审阅")
        result["status"]="blocked"
    if result["issues"] or not args.output:return result
    dest=safe_destination(root,args.output)
    require(sha(src)==doc.sha,"检查期间原件发生变化")
    with dest.open("xb") as f:
        f.write(proposed.blob)
    check=Document.read(dest)
    require(check.sha==proposed.sha and check.skeleton==doc.skeleton and
            check.inventory==doc.inventory and check.hashes==proposed.hashes and
            check.texts==proposed.texts and sha(src)==doc.sha,"写后核验异常，请隔离副本")
    result.update(written=True,output=args.output)
    return result
