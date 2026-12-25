"""Origin readback evidence for grouped numeric Y series. Never execute a submitted program."""
import math
import re
import struct
import zlib
from check_record import fields
from rfcommon import linked_file, json_file, table, text, require, report

def validate_png(path):
    """Check the signature, chunk lengths and CRC without loading a full image."""
    with path.open("rb") as f:
        require(f.read(8)==b"\x89PNG\r\n\x1a\n","PNG 签名错误")
        first=True
        pixels=False
        while True:
            head=f.read(8)
            require(len(head)==8,"PNG 缺少完整区块")
            size,name=struct.unpack(">I4s",head)
            require((name==b"IHDR")==first,"PNG 文件头缺失或重复")
            if first:
                require(size==13,"PNG 文件头长度异常")
                first=False
            if name==b"IDAT" and size:pixels=True
            crc=zlib.crc32(name)
            while size:
                buf=f.read(min(size,65536))
                require(buf,"PNG 区块截断")
                if name==b"IHDR":
                    require(len(buf)==13 and min(struct.unpack(">II",buf[:8]))>0,"PNG 尺寸无效")
                size-=len(buf)
                crc=zlib.crc32(buf,crc)
            require(struct.pack(">I",crc)==f.read(4),"PNG 区块校验失败")
            if name==b"IEND":
                require(head[:4]==bytes(4) and pixels and not f.read(1),"PNG 缺少数据或结尾异常")
                return


def figure(root,p,purpose):
    require(p.suffix.lower()==".json","仅接受 Origin 回读证据包，脚本、注释和截图均不能证明实际作图")
    info=json_file(p)
    fields(info,{"purpose","kind","transform","source","project","export","readback","graph","layer","unit"},
           {"resampling"})
    require(info["purpose"]==purpose,"用途不相符")
    require(info["kind"] in ("measurement","cfd","exercise"),"不接受随机、示意或未知来源")
    require(not (purpose=="research" and info["kind"]=="exercise"),"不可将练习数据用作论文依据")
    require(info["transform"] in ("direct","resampled"),"变换过程未说明")
    text(info["unit"])
    def item(k,ext):
        fields(info[k],{"path","sha256"})
        return linked_file(root,info[k],ext)
    src=item("source",{".csv",".tsv"})
    project=item("project",{".opju"})
    png=item("export",{".png"})
    log=json_file(item("readback",{".json"}))
    if info["transform"]=="resampled":
        r=info.get("resampling")
        fields(r,{"input","method","seed","log"})
        text(r["method"]);require(type(r["seed"]) is int,"缺重采样种子")
        for k in ("input","log"):
            fields(r[k],{"path","sha256"})
            ref=linked_file(root,r[k])
            require(ref!=src and r[k]["sha256"]!=info["source"]["sha256"],"请保留独立的重采样证据")
        require(r["input"]["path"]!=r["log"]["path"],"需分开原值与日志")
    else:require("resampling" not in info,"重采样声明冲突")
    with project.open("rb") as f:
        # Consistency checks against the Origin export variants tested locally.
        # A plausible envelope alone cannot establish that the project can be reopened.
        header=f.read(1024)
        require(len(header)==1024 and re.match(rb"CPYUA [0-9]+\.[0-9]+ [0-9]+\r?\n",header),
                "不支持的 Origin 工程格式或文件明显截断")
        offset=header.find(b"PrvwOPJU")
        if 0<=offset<=len(header)-16:
            size=struct.unpack_from("<Q",header,offset+8)[0]
            require(offset+16+size<=project.stat().st_size,"OPJU 预览范围超出文件长度")
        f.seek(-2,2)
        require(f.read()==b"\x96\n","OPJU 尾标不完整或格式尚未验证")
    validate_png(png)
    fields(log,{"opening","project_sha256","export_sha256","origin_version","graph","layer",
                "book","sheet","sheet_index","series"})
    require(log["opening"]=="reopened_copy","未确认重开工程")
    for k in ("project","export"):
        require(log[k+"_sha256"]==info[k]["sha256"],"回读文件与当前证据不符")
    for k in ("graph","layer"):
        require(text(log[k])==text(info[k]),"图层或图页不一致")
    for k in ("origin_version","book","sheet"):text(log[k])
    require(type(log["sheet_index"]) is int and log["sheet_index"]>=1,"表序号无效")
    expected={}
    for row in table(src):
        fields(row,{"dataset","case","index","value","unit"})
        key=text(row["dataset"])
        case=text(row["case"])
        require(row["unit"]==info["unit"],"单位与输入不一致")
        group,values=expected.setdefault(key,(case,[]))
        require(group==case and int(row["index"])==len(values)+1,"组别或样本索引不一致")
        v=float(row["value"])
        require(math.isfinite(v),"缺失或非有限数值")
        values.append(v)
    require(len({c for c,v in expected.values()})==len(expected),"同一组别对应多列，请明确编号")
    series=log["series"]
    require(isinstance(series,list) and len(series)==len(expected),"曲线数不匹配")
    require(all(isinstance(s,dict) for s in series),"缺少曲线记录")
    have_cases=all("case" in s for s in series)
    require(have_cases or not any("case" in s for s in series),"工况标签只能整组提供")
    issues=[];n=0
    for i,(datum,key) in enumerate(zip(series,expected),1):
        fields(datum,{"dataset","plot","values"},{"case"})
        require(datum["dataset"]==key and key.startswith(log["book"]+"_") and
                key.endswith("@"+str(log["sheet_index"])),"数据集对应不符")
        match=re.fullmatch(r"Layer(\d+)",log["layer"])
        require(match and datum["plot"]==f'[{log["graph"]}]{match[1]}!{i}',"曲线序号不匹配")
        actual=datum["values"];case,ys=expected[key]
        if have_cases and text(datum["case"])!=case:
            issues.append({"dataset":key,"problem":"工况标签不符","source_case":case,"readback_case":datum["case"]})
        require(isinstance(actual,list) and len(actual)==len(ys),"样本数不匹配")
        for j,(x,y) in enumerate(zip(actual,ys),1):
            require(type(x) in (float,int) and math.isfinite(x),"回读结果包含非数值")
            if x!=y:issues.append({"case":case,"point":j})
            n+=1
    warnings=["重采样算法及统计适用性需复核"] if info["transform"]=="resampled" else []
    # Reusing one baseline across groups is legitimate but does not add replicates.
    grouped={}
    for case,ys in expected.values():
        grouped.setdefault(tuple(ys),[]).append(case)
    same=[cases for cases in grouped.values() if len(cases)>1]
    return report("origin_grouped_y_readback",issues,warnings,series=len(series),points=n,
                  case_labels=("mismatch" if any("source_case" in x for x in issues) else "matched") if have_cases else "not_verified",
                  label_note="仅比较所提供的标签" if have_cases else "缺独立回读标签，分组名仅来自长表，需核对图例",
                  identical_groups=same,independence="check_shared_baseline" if same else "not_assessed",
                  origin_version=log["origin_version"],visual_approval="not_assessed")
