"""Read-only OPC integrity checks. Never dereference external targets or start Word."""
import hashlib
import io
from pathlib import PurePosixPath
import posixpath
import re
from urllib.parse import unquote
import xml.etree.ElementTree as ET
from xml.parsers import expat
from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED
from rfcommon import require, word_projection, paragraph_nodes, paragraph_text_nodes
from rfcitations import HEADING as BIB_HEADING

W="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
M="http://schemas.openxmlformats.org/officeDocument/2006/math"
O="urn:schemas-microsoft-com:office:office"
PK="http://schemas.openxmlformats.org/package/2006/relationships"
CT="http://schemas.openxmlformats.org/package/2006/content-types"
MAIN="word/document.xml"
def w(k):return "{"+W+"}"+k
def digest(data):return hashlib.sha256(data).hexdigest()


def parse(raw):
    require(len(raw)<=32*1024**2 and b"\0" not in raw and b"<!DOCTYPE" not in raw.upper()
            and b"<!ENTITY" not in raw.upper(),"不支持超大、非 UTF-8 或带 DTD 的 XML")
    raw.decode("utf-8-sig")
    return ET.fromstring(raw)


def spans(raw):
    """Offsets of text content in the original byte stream, with no XML reserialization."""
    parser=expat.ParserCreate(namespace_separator="|")
    events=[]
    def start(name,attrs):
        if name==W+"|t":
            i=parser.CurrentByteIndex
            j=raw.index(b">",i)
            events.append([j+1,j+1 if raw[j-1]==47 else None])
    def end(name):
        if name==W+"|t" and events[-1][1] is None:
            events[-1][1]=parser.CurrentByteIndex
    parser.StartElementHandler=start
    parser.EndElementHandler=end
    parser.Parse(raw,True)
    return events


def field_check(root):
    stack=[]
    errors=[]
    n=0
    for el in root.iter():
        if el.tag==w("fldChar"):
            t=el.get(w("fldCharType"))
            if t=="begin":
                stack.append(["",False])
                n+=1
            elif not stack:errors.append("域起止标记不匹配")
            elif t=="separate":
                if stack[-1][1]:errors.append("同一域出现多个分隔符")
                stack[-1][1]=True
            elif t=="end":
                if not stack.pop()[0].strip():errors.append("域指令为空")
            else:errors.append("域标记类型不明")
        elif el.tag==w("instrText"):
            if not stack or stack[-1][1]:errors.append("指令文字位于域代码之外")
            else:stack[-1][0]+=el.text or ""
        elif el.tag==w("fldSimple") and not el.get(w("instr"),"").strip():
            errors.append("简单域缺少指令")
    if stack:errors.append("未闭合的复杂域")
    return n,errors


# Captions often have neither a dedicated style nor punctuation after the number.
# Keep prose such as "Figure 2 shows..." and "Table 3 lists..." editable.
_CAPTION=re.compile(r"^(?:fig(?:ure)?\.?|table|图|表)\s*S?\d+(?:\([a-z]\)|[a-z])?\s*",re.I)
_PREDICATE=re.compile(
    r"(?:(?:further|also|\w+ly)\s+)*(?:(?:show|present|give|depict|illustrate|demonstrate|"
    r"compare|list|represent|reveal|display|provide|indicate|report|describe|contain|plot|"
    r"include|highlight|confirm|suggest|exhibit|outline)s?|quantif(?:y|ies)|"
    r"summari[sz]es?|is|was|has|can|may|and|in|of)\b|(?:中|所|清楚地|进一步)?(?:显示|表明|给出|展示|说明|列出|可见|为)",
    re.I)


def _caption(content):
    label=_CAPTION.match(content)
    return bool(label and not _PREDICATE.match(content[label.end():]))


def protected(root,styles):
    """Classify logical paragraphs and individual text nodes in document order.

    A field's displayed text is often an ordinary sibling run. Track the full
    begin..end interval including nested fields and results after "separate".
    Only direct children of a plain run in a direct body paragraph can qualify.
    """
    direct=set(root.findall(w("body")+"/"+w("p")))
    locks={}
    stack=[]
    bibliography=False
    bynode={p:i for i,p in enumerate(root.iter(w("p")),1)}
    mc="{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent"
    starts={w(s+"Start"):w(s+"End") for s in
            ("bookmark","commentRange","perm","moveFromRange","moveToRange")}
    ends=set(starts.values())
    simple={w(t) for t in ("rPr","t","lastRenderedPageBreak")}
    inline=simple|{w(t) for t in ("fldChar","instrText","drawing","object","pict",
                                   "commentReference","footnoteReference","endnoteReference")}|{mc}
    allowed={w(t) for t in ("pPr","r","proofErr","fldSimple","hyperlink","bookmarkStart",
                             "bookmarkEnd","commentRangeStart","commentRangeEnd")}
    allowed.update(("{"+M+"}oMath",mc))
    whole={w(t) for t in ("rPrChange","pPrChange","numPr","sectPr","ins","del","moveFrom","moveTo")}
    special={w(t) for t in ("i","iCs","b","bCs","rStyle","vanish","webHidden","specVanish",
                            "vertAlign","position","caps","smallCaps","rtl","strike","dstrike","em")}
    # Candidate nodes are removed again if any later event locks their paragraph.
    candidates={}

    def classify(p,i):
        nonlocal bibliography
        if p not in direct:return "表格、文本框或嵌套内容"
        content="".join(t.text or "" for t in paragraph_text_nodes(p)).strip()
        if BIB_HEADING.fullmatch(content):bibliography=True
        style=p.find(w("pPr")+"/"+w("pStyle"))
        name=style.get(w("val"),"") if style is not None else ""
        name=name+" "+styles.get(name,"")
        if bibliography or re.search(r"(?i)bibliography|reference|endnote|caption|equation|题注|公式|参考文献",name):
            return "题注或文献"
        if _caption(content):return "可能的题注"
        if stack:return "域或跨段标记"
        if any(x.tag not in allowed for x in p):return "复杂段落标记"
        if any(x.tag in whole or (x.tag==mc and not len(x)) for x in paragraph_nodes(p)):
            return "分节、编号、修订或未覆盖的兼容分支"
        for r in p.findall(w("r")):
            if any(x.tag not in inline for x in r):return "未知行内结构"
            if any(x.tag not in simple for x in r):continue
            if any(x.tag in special for x in r.findall(w("rPr")+"/*")):continue
            for t in r.findall(w("t")):candidates[t]=i
        return None

    def close(expected,i):
        if stack and stack[-1]==expected:
            stack.pop()
            return
        if i is not None:locks[i]="交叉或失配的域或范围"
        if expected in stack:stack.pop(len(stack)-1-stack[::-1].index(expected))

    def visit(node,i=None):
        if node.tag==w("p"):
            i=bynode[node]
            reason=classify(node,i)
            if reason:locks[i]=reason
        if node.tag==w("fldChar"):
            code=node.get(w("fldCharType"))
            if code=="begin":stack.append(("field",None))
            elif code=="end":close(("field",None),i)
        elif node.tag in starts:
            stack.append((starts[node.tag],node.get(w("id"))))
        elif node.tag in ends:
            close((node.tag,node.get(w("id"))),i)
        elif node.tag==w("t") and stack:
            candidates.pop(node,None)
        for child in node:visit(child,i)
        if node.tag==w("p") and stack:
            locks.setdefault(i,"域或跨段标记")

    visit(root)
    return locks,{n for n,i in candidates.items() if i not in locks}


class Document:
    def __init__(self,blob):
        self.blob=blob
        self.sha=digest(blob)
        self.errors=[]
        self.notes=[]
        self.hashes={}
        self.ole_headers={}
        self.empty=set()
        self.trees={}
        self.views={}
        self.detached=[]
        self.no_write=[]
        with ZipFile(io.BytesIO(blob)) as z:
            items=z.infolist()
            require(0<len(items)<=4096 and sum(i.file_size for i in items)<=384*1024**2,"包过大")
            seen=set()
            for item in items:
                name=item.filename
                require(name and item.orig_filename==name and name.casefold() not in seen and "\\" not in name and ":" not in name and
                        not name.startswith("/") and not {"",".",".."}&set(name.rstrip("/").split("/")),
                        "部件重复或路径异常 "+name)
                seen.add(name.casefold())
                require(item.compress_type in (ZIP_STORED,ZIP_DEFLATED) and not item.flag_bits&1,"不支持加密或特殊压缩")
                part=z.read(item)
                self.hashes[name]=digest(part)
                if not part:self.empty.add(name)
                if name.endswith(".bin"):
                    self.ole_headers[name]=(part.startswith(bytes.fromhex("d0cf11e0a1b11ae1")) and len(part)>=512,
                                            "Equation Native".encode("utf-16-le") in part)
                if name==MAIN:self.raw=part
                if name.startswith("word/") and name.endswith(".xml"):
                    physical,view,others,messages=word_projection(part)
                    self.trees[name]=physical
                    self.views[name]=view
                    self.detached.extend((name,x) for x in others)
                    self.notes.extend(name+" "+msg for msg in messages)
                elif name.endswith((".xml",".rels")):self.trees[name]=parse(part)
                if name.lower().startswith("_xmlsignatures/") or "vbaproject" in name.lower():
                    self.no_write.append("存在数字签名或宏部件")
            require({MAIN,"[Content_Types].xml","_rels/.rels"}<=self.trees.keys(),"缺主文档、关系或内容类型")
        self.root=self.views[MAIN]
        require(self.root.tag==w("document") and self.root.find(w("body")) is not None,
                "仅支持常规 WordprocessingML DOCX 主文档")
        self._relations()
        self._inspect()

    def _relations(self):
        ct=self.trees["[Content_Types].xml"]
        require(ct.tag=="{"+CT+"}Types","内容类型表不正确")
        types={unquote(x.get("PartName","")).lstrip("/"):x.get("ContentType","") for x in ct if x.tag=="{"+CT+"}Override"}
        defaults={x.get("Extension","").lower():x.get("ContentType","") for x in ct if x.tag=="{"+CT+"}Default"}
        require(types.get(MAIN)=="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
                "主文档类型不受支持")
        for name in self.hashes:
            if name!="[Content_Types].xml" and not name.endswith("/") and not types.get(name,defaults.get(name.split(".")[-1].lower())):
                self.errors.append("部件缺少内容类型 "+name)
        by_part={}
        self.external=0
        for name,root in self.trees.items():
            if not name.endswith(".rels"):continue
            f=PurePosixPath(name)
            owner="" if name=="_rels/.rels" else (f.parent.parent/f.name[:-5]).as_posix()
            require(f.parent.name=="_rels" and root.tag=="{"+PK+"}Relationships","关系部件路径或根元素异常")
            if owner and owner not in self.hashes:self.errors.append("关系源缺失 "+owner)
            ids=by_part.setdefault(owner,{})
            for rel in root:
                key=rel.get("Id","")
                ty=rel.get("Type","").rsplit("/",1)[-1]
                target=rel.get("Target","")
                if not key or not target or not ty or key in ids:
                    self.errors.append("关系重复或字段缺失 "+name+" "+key)
                    continue
                if rel.get("TargetMode")=="External":
                    self.external+=1
                    ids[key]=(ty,None)
                    if ty!="hyperlink":self.no_write.append("外部链接对象或模板，离线检查不刷新")
                    continue
                dest=unquote(target.split("#")[0])
                base="" if dest.startswith("/") else posixpath.dirname(owner)
                dest=posixpath.normpath(posixpath.join(base,dest.lstrip("/")))
                ids[key]=(ty,dest)
                if dest in self.empty:self.errors.append("关系目标为空 "+dest)
                if dest not in self.hashes:self.errors.append(f"关系目标不存在 {name} {key} → {dest}")
        require([t for typ,t in by_part.get("",{}).values() if typ=="officeDocument"]==[MAIN],"找不到唯一主文档关系")
        self.rels=by_part
        for kind,mark in (("footnote","footnoteReference"),("endnote","endnoteReference"),("comment","commentReference")):
            refs=[x.get(w("id")) for x in self.trees[MAIN].iter(w(mark))]
            if not refs:continue
            used={target for ty,target in by_part.get(MAIN,{}).values() if ty==kind+"s"}
            ids={x.get(w("id")) for target in used if target in self.trees for x in self.trees[target].iter(w(kind))}
            if any(key is None or key not in ids for key in refs):self.errors.append(mark+" 的引用目标缺失")
        # No shared bookmark scope between a chosen branch and its mirrors.
        for name,tree in [(MAIN,self.root),*self.detached]:
            for form in ("bookmark","commentRange"):
                starts=list(tree.iter(w(form+"Start")))
                a=[x.get(w("id")) for x in starts]
                b=[x.get(w("id")) for x in tree.iter(w(form+"End"))]
                if None in a+b or len(set(a))!=len(a) or sorted(a)!=sorted(b):
                    self.errors.append(name+" "+form+" 范围不成对")
                if form=="bookmark":
                    names=[x.get(w("name")).casefold() for x in starts if x.get(w("name"))]
                    if len(names)!=len(set(names)):self.errors.append(name+" 书签名称重复")
        for name,root in self.trees.items():
            if not name.startswith("word/") or not name.endswith(".xml"):continue
            for el in root.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}blip"):
                if not (el.get("{"+R+"}embed") or el.get("{"+R+"}link")):
                    self.errors.append(name+" 的图片缺少关系标识")
            for p in root.iter(w("p")):
                instr="".join(x.text or "" for x in p.iter(w("instrText")))
                instr+=" "+" ".join(x.get(w("instr"),"") for x in p.iter(w("fldSimple")))
                if re.search(r"(?i)(?:^|\s)(?:INCLUDETEXT|INCLUDEPICTURE|LINK|DDEAUTO|DDE|DATABASE|RD)(?=\s|$)",instr):
                    self.no_write.append("存在外部数据域，仅离线清点")
        if self.external:self.notes.append("外部链接仅核对记录，未访问目标")
        for name,root in self.trees.items():
            if not name.startswith("word/") or not name.endswith(".xml"):continue
            for el in root.iter():
                for key,rid in el.attrib.items():
                    if key not in ("{"+R+"}id","{"+R+"}embed","{"+R+"}link","{"+O+"}relid"):continue
                    if rid not in by_part.get(name,{}):
                        self.errors.append(f"{name} 中引用的关系 {rid} 缺失")
                    else:
                        ty,target=by_part[name][rid]
                        tag=el.tag.split("}")[-1]
                        if tag=="OLEObject" and el.get("ProgID","").lower().startswith("equation.dsmt"):
                            header,native=self.ole_headers.get(target,(False,False))
                            if not header:self.errors.append(f"MathType 嵌入文件缺少有效复合文档头 {rid}")
                            if not native:self.notes.append(f"未找到 Equation Native 标识，需核对 {rid}")
                        if tag in ("blip","imagedata") and target:
                            mime=types.get(target,defaults.get(target.rsplit(".",1)[-1].lower(),""))
                            if not mime.startswith("image/"):self.errors.append(f"图片目标类型异常 {rid}")
                        if (tag=="OLEObject" and ty not in ("oleObject","package")) or (tag in ("blip","imagedata") and ty!="image"):
                            self.errors.append(f"{name} 中 {rid} 与 {tag} 类型不符")
                if el.tag=="{"+O+"}OLEObject" and not el.get("{"+R+"}id"):
                    self.errors.append(name+" OLE 缺关系标识")
                if el.tag in {w("documentProtection"),w("writeProtection"),w("trackRevisions")}:
                    if el.get(w("enforcement"),el.get(w("val"),"1")) not in {"0","false","off"}:
                        self.no_write.append("存在文档保护、写保护或启用的修订追踪")

    def _inspect(self):
        self.ps=list(self.root.iter(w("p")))
        self.texts=["".join(x.text or "" for x in paragraph_text_nodes(p)) for p in self.ps]
        styles={}
        if "word/styles.xml" in self.views:
            for s in self.views["word/styles.xml"].iter(w("style")):
                name=s.find(w("name"))
                if name is not None:styles[s.get(w("styleId"))]=name.get(w("val"),"")
        self.locks,self.editable=protected(self.root,styles)
        self.nodes=list(self.trees[MAIN].iter(w("t")))
        offsets=spans(self.raw)
        require(len(offsets)==len(self.nodes),"文本节点映射不完整")
        self.offsets=dict(zip(self.nodes,offsets))
        self.skeleton=digest(self.patch({x:b"" for x in self.editable}))
        count=lambda name:sum(1 for _ in self.root.iter(w(name)))
        n,errors=field_check(self.root)
        self.errors.extend(errors)
        for name,root in self.views.items():
            if name!=MAIN:self.errors.extend(name+" "+s for s in field_check(root)[1])
        for name,branch in self.detached:
            self.errors.extend(name+" 未选分支 "+s for s in field_check(branch)[1])
        objects=list(self.root.iter("{"+O+"}OLEObject"))
        self.inventory=dict(parts=len(self.hashes),paragraphs=len(self.ps),tables=count("tbl"),
             drawings=count("drawing"),pictures_vml=count("pict"),ole=len(objects),
             mathtype=sum(o.get("ProgID","").lower().startswith("equation.dsmt") for o in objects),
             omml=sum(1 for _ in self.root.iter("{"+M+"}oMath")),
             complex_fields=n,simple_fields=count("fldSimple"),bookmarks=count("bookmarkStart"),
             hyperlinks=count("hyperlink"),media=sum(k.startswith("word/media/") for k in self.hashes),
             embedded=sum(k.startswith("word/embeddings/") for k in self.hashes),
             relations=sum(map(len,self.rels.values())),external=self.external,
             protected_paragraphs=len(self.locks),tracked_changes=sum(count(t) for t in ("ins","del","moveFrom","moveTo")))
        if self.inventory["tracked_changes"]:self.no_write.append("存在未处理修订")
        self.no_write=list(dict.fromkeys(self.no_write))
        self.errors=list(dict.fromkeys(self.errors))

    def patch(self,replacements):
        chunks=[]
        offset=0
        for node in self.nodes:
            if node not in replacements:continue
            left,right=self.offsets[node]
            require(offset<=left<=right,"文本节点发生重叠")
            chunks.extend((self.raw[offset:left],replacements[node]))
            offset=right
        chunks.append(self.raw[offset:])
        return b"".join(chunks)

    @classmethod
    def read(cls,path):
        require(path.suffix.lower()==".docx" and 0<path.stat().st_size<=256*1024**2,"需要 256 MiB 以内的 DOCX")
        return cls(path.read_bytes())
