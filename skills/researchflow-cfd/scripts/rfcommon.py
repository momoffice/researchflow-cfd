"""Common offline contracts. All paths are supplied relative to an explicit project."""
from __future__ import annotations

import copy
import csv
import hashlib
import io
import re
import zipfile
from xml.etree import ElementTree as ET

from check_record import RecordError, regular_file, require, strict_json, text


def report(scope, issues=(), warnings=(), **payload):
    return {"status": "blocked" if issues else "review" if warnings else "ok",
            "scope":scope, "issues":list(issues), "warnings":list(warnings),
            "scientific_review":"not_performed", **payload}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load_text(p, limit=16*1024*1024):
    require(0 < p.stat().st_size <= limit, "空文件或超出大小限制")
    value = p.read_text(encoding="utf-8-sig")
    return text(value)


def json_file(p):
    return strict_json(load_text(p))


def table(p, *, line_numbers=None):
    rows = csv.reader(io.StringIO(load_text(p), newline=""),
                      delimiter="\t" if p.suffix.lower()==".tsv" else ",", strict=True)
    keys = [x.strip().lower() for x in next(rows)]
    require(all(keys) and len(keys)==len(set(keys)), "表头为空或重复")
    data = []
    previous_end = rows.line_num
    for row in rows:
        first_line = previous_end + 1
        previous_end = rows.line_num
        if not row:
            continue
        require(len(row)==len(keys), f"第 {rows.line_num} 行字段数量不符")
        if line_numbers is not None:
            line_numbers.append(first_line)
        data.append(dict(zip(keys, [cell.strip() for cell in row])))
    require(data, "表格无记录")
    return data


# Structural reading profile for transitional Word files (Office 2010 shapes).
# Only promise namespaces for which this reader understands the text containers.
_W="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MC="{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_ALTERNATE=_MC+"AlternateContent"
_SUPPORTED={
    _W[1:-1],"http://schemas.openxmlformats.org/officeDocument/2006/math",
    "http://schemas.openxmlformats.org/drawingml/2006/main",
    "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "http://schemas.microsoft.com/office/word/2010/wordprocessingShape",
    "urn:schemas-microsoft-com:vml",
}
NOTE_PARTS={"word/footnotes.xml":"footnote","word/endnotes.xml":"endnote"}


def word_projection(raw):
    """Return the physical tree, selected view, detached alternatives and caveats.

    Only copy ancestors where alternatives are pruned. Text leaves retain their
    identity so that Expat offsets still address the original XML byte stream.
    """
    require(len(raw)<=32*1024**2 and b"\0" not in raw and b"<!DOCTYPE" not in raw.upper()
            and b"<!ENTITY" not in raw.upper(),"不支持超大、非 UTF-8 或带 DTD 的 XML")
    raw.decode("utf-8-sig")
    if b"AlternateContent" not in raw:
        root=ET.fromstring(raw)
        return root,root,[],[]
    namespaces={"xml":["http://www.w3.org/XML/1998/namespace"]}
    prefixes=[]
    matches=set()
    events=ET.iterparse(io.BytesIO(raw),events=("start-ns","end-ns","start","end"))
    for event,item in events:
        if event=="start-ns":
            prefix,uri=item
            prefixes.append(prefix)
            namespaces.setdefault(prefix,[]).append(uri)
        elif event=="end-ns":
            namespaces[prefixes.pop()].pop()
        elif event=="start" and item.tag==_MC+"Choice":
            needed=item.get("Requires","").split()
            require(needed and all(namespaces.get(x) for x in needed),
                    "兼容分支 Requires 为空或使用了未声明的命名空间前缀")
            if all(namespaces[x][-1] in _SUPPORTED for x in needed):
                matches.add(item)
    detached=[]
    warnings=[]
    def select(node):
        if not len(node) and node.tag!=_ALTERNATE:return node
        if node.tag==_ALTERNATE:
            choices=[x for x in node if x.tag==_MC+"Choice"]
            fallback=node.findall(_MC+"Fallback")
            require(choices and len(fallback)<=1 and choices+fallback==list(node),
                    "不完整或顺序异常的兼容分支")
            active=next((x for x in choices if x in matches),fallback[0] if fallback else None)
            if active is None:
                warnings.append("兼容分支无支持的 Choice 且无 Fallback，相关内容未覆盖")
            children=[]
            for branch in node:
                projected=select(branch)
                (children if branch is active else detached).append(projected)
        else:
            children=[select(x) for x in node]
            if all(a is b for a,b in zip(node,children)):return node
        view=copy.copy(node)
        view[:]=children
        return view
    root=events.root
    view=select(root)
    return root,view,detached,warnings


def paragraph_nodes(para):
    """Nodes in one logical paragraph; an embedded paragraph owns its text."""
    for child in para:
        if child.tag==_W+"p":continue
        yield child
        yield from paragraph_nodes(child)


def paragraph_text_nodes(para):
    return (n for n in paragraph_nodes(para) if n.tag==_W+"t")


def native_notes(trees,side,warnings):
    notes=[]
    for part,kind in NOTE_PARTS.items():
        if part not in trees:continue
        count=0
        for node in trees[part].findall(_W+kind):
            if node.get(_W+"type") in {"separator","continuationSeparator","continuationNotice"}:continue
            if any((v.text or "").strip() for v in node.iter(_W+"t")):count+=1
        if count:
            notes.append(dict(side=side,part=part,count=count))
            warnings.append(f"{side} {part} 有 {count} 条含文字的原生注释，未纳入主文扫描")
    return notes


def doc_text(p, *, warnings=None, side="input", notes=None):
    """Read the selected main story. Native notes are counted, never appended."""
    ext = p.suffix.lower()
    if ext in (".txt",".md"):
        return load_text(p)
    require(ext==".docx","仅接收 UTF-8 文本、Markdown 或 Word DOCX")
    if warnings is None:warnings=[]
    trees={}
    with zipfile.ZipFile(p) as z:
        for name in ("word/document.xml",*NOTE_PARTS):
            if name in NOTE_PARTS and name not in z.NameToInfo:continue
            info=z.getinfo(name)
            require(info.file_size <= 32*1024*1024, "文稿 XML 过大")
            _,trees[name],_,messages=word_projection(z.read(info))
            warnings.extend(f"{side} {name} {msg}" for msg in messages)
    counts=native_notes(trees,side,warnings)
    if notes is not None:notes.extend(counts)
    root=trees["word/document.xml"]
    paragraphs=[]
    for para in root.iter(_W+"p"):
        parts=[]
        for e in paragraph_nodes(para):
            if e.tag==_W+"t":parts.append(e.text or "")
            elif e.tag in (_W+"br",_W+"tab"):parts.append(" ")
        if "".join(parts).strip():
            paragraphs.append("".join(parts))
    return text("\n".join(paragraphs))


def linked_file(root, row, suffixes=None):
    path=regular_file(root, row["path"])
    require(path.stat().st_size>0,"证据文件为空")
    if suffixes:
        require(path.suffix.lower() in suffixes, "证据文件格式不符")
    require(sha(path)==text(row["sha256"]).lower(), "证据文件摘要变化")
    return path


def check_links(package):
    """Verify all packaged Markdown links and the front door for a relocated skill."""
    expected=["SKILL.md","agents/openai.yaml","NOTICE.md","licenses/Apache-2.0.txt",
              "licenses/SCI-Skills-NOTICE.txt","scripts/check_record.py","scripts/rfcheck.py",
              "scripts/rfrefs.py","scripts/rfnumbers.py","scripts/rfcommon.py",
              "scripts/rfgates.py","scripts/rffigure.py","scripts/rfdoctor.py","scripts/rfcontext.py","scripts/rfdesign.py","references/checks/review.md",
              "scripts/rfanalysis.py","scripts/rfsampling.py","scripts/rfstudy.py",
              "scripts/rfgci.py","scripts/rfspectrum.py","references/checks/cfd.md",
              "references/checks/cli.md","scripts/rfdocx.py","scripts/rfword.py","scripts/rflanguage.py",
              "scripts/rfcitations.py","scripts/rfequations.py","scripts/rfpages.py","references/checks/word.md"]
    for path in expected:
        require(regular_file(package,path).stat().st_size>0, "缺少资源 "+path)
    start=load_text(package/"SKILL.md")
    codes=re.findall(r"\]\(references/(\d\d)-[^)]+\.md\)", start)
    require(codes==[f"{i:02}" for i in range(2,14)],"模块入口不完整")
    count=0
    for path in package.rglob("*.md"):
        for href in re.findall(r"\]\(([^)]+)\)", load_text(path)):
            if href.startswith("https://"):
                continue
            resolved=(path.parent/href).resolve(strict=True)
            require(resolved.is_file() and resolved.is_relative_to(package),"内部引用越界或缺失")
            count+=1
    return count
