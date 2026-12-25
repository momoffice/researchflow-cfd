"""Optional offline check of two PDFs rendered in the same environment."""
import re
from contextlib import ExitStack
from rfcommon import require, sha


def _normalized(s):
    # The native Word PDF exporter can map a line-ending hyphen to U+0002.
    return re.sub(r"\s+","",s.replace("\x02","-"))


def text_check(text_a,text_b,edits):
    a,b=_normalized(text_a),_normalized(text_b)
    if not a or not b:return "not_verifiable"
    intervals=[]
    for edit in edits:
        before,after=map(_normalized,(edit["before"],edit["after"]))
        if not before or not after or a.count(before)!=1 or b.count(after)!=1:
            return "not_verifiable"
        start=a.index(before)
        intervals.append((start,start+len(before),after))
    stop=len(a)
    for i,j,new in sorted(intervals,reverse=True):
        if j>stop:return "not_verifiable"
        a=a[:i]+new+a[j:]
        stop=i
    return "matched" if a==b else "unexpected_text"


def check_pages(left,right,edits,capture=None):
    try:
        import numpy as np
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise ValueError("缺少可选的 pypdfium2 或 NumPy，只能核对 DOCX 结构") from exc
    for path in (left,right):
        require(path.suffix.lower()==".pdf" and 0<path.stat().st_size<=256*1024**2,"需提供两份对应的 PDF")
    require(left!=right,"请分别提供原稿与副本的 PDF")
    pages=[]
    texts=[[],[]]
    with ExitStack() as stack:
        docs=[]
        for path in (left,right):
            try:doc=pdfium.PdfDocument(path)
            except pdfium.PdfiumError as exc:raise ValueError("渲染件无法打开，请核对 PDF") from exc
            stack.callback(doc.close)
            docs.append(doc)
        counts=list(map(len,docs))
        require(0<min(counts) and max(counts)<=500,"渲染件页数应为 1 至 500")
        for number in range(max(counts)):
            arrays=[]
            for side,doc in enumerate(docs):
                if number>=len(doc):continue
                page=doc[number]
                try:
                    width,height=page.get_size()
                    require(0<width<=3000 and 0<height<=3000 and width*height<=5000000,"页面尺寸超出复核范围")
                    obj=page.get_textpage()
                    try:content=obj.get_text_bounded()
                    finally:obj.close()
                    texts[side].append(content)
                    bmp=page.render(scale=1.5)
                    try:
                        arrays.append(bmp.to_numpy().copy())
                        if capture:capture(side,number+1,bmp,content)
                    finally:bmp.close()
                finally:page.close()
            if len(arrays)!=2 or arrays[0].shape!=arrays[1].shape:
                pages.append(dict(page=number+1,dimensions_changed=True,changed_pixels=None))
                continue
            diff=np.any(arrays[0]!=arrays[1],axis=2)
            y=np.flatnonzero(diff.any(axis=1))
            x=np.flatnonzero(diff.any(axis=0))
            box=[int(x[0]),int(y[0]),int(x[-1]),int(y[-1])] if len(y) else None
            pages.append(dict(page=number+1,changed_pixels=int(diff.sum()),
                              text_changed=texts[0][-1]!=texts[1][-1],bounds_xyxy=box))
    return dict(dpi=108,page_counts=counts,changed_pages=[p["page"] for p in pages if p["changed_pixels"]!=0],
                text_check=text_check("".join(texts[0]),"".join(texts[1]),edits),
                pdf_sha256=[sha(left),sha(right)],pixel_checks=pages,source_binding="caller_supplied",
                visual_review="not_performed")
