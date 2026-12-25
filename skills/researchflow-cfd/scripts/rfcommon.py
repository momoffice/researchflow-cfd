"""Common offline contracts. All paths are supplied relative to an explicit project."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import zipfile
from xml.etree import ElementTree as ET

from check_record import RecordError, regular_file, require, strict_map, text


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


def no_constant(_value):
    raise RecordError("JSON 中含非有限数字")


def json_file(p):
    return json.loads(load_text(p), object_pairs_hook=strict_map, parse_constant=no_constant)


def table(p):
    rows = csv.reader(io.StringIO(load_text(p), newline=""),
                      delimiter="\t" if p.suffix.lower()==".tsv" else ",", strict=True)
    keys = [x.strip().lower() for x in next(rows)]
    require(all(keys) and len(keys)==len(set(keys)), "表头为空或重复")
    data = []
    for row in rows:
        if not row:
            continue
        require(len(row)==len(keys), f"第 {rows.line_num} 行字段数量不符")
        data.append(dict(zip(keys, [cell.strip() for cell in row])))
    require(data, "表格无记录")
    return data


def doc_text(p):
    """Only extract visible main-document paragraphs, including paragraphs in tables."""
    ext = p.suffix.lower()
    if ext in (".txt",".md"):
        return load_text(p)
    require(ext==".docx","仅接收 UTF-8 文本、Markdown 或 Word DOCX")
    with zipfile.ZipFile(p) as z:
        info=z.getinfo("word/document.xml")
        require(info.file_size <= 32*1024*1024, "文稿主 XML 过大")
        xml=z.read(info)
    require(b"<!DOCTYPE" not in xml.upper(),"不支持带 DTD 的文稿")
    root=ET.fromstring(xml)
    paragraphs=[]
    for para in root.findall(".//{*}p"):
        parts=[]
        for e in para.iter():
            t=e.tag.rsplit("}",1)[-1]
            if t=="t" and "wordprocessingml" in e.tag:
                parts.append(e.text or "")
            elif t in ("br","tab"):
                parts.append(" ")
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
              "scripts/rfgates.py","scripts/rffigure.py","scripts/rfdoctor.py",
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
