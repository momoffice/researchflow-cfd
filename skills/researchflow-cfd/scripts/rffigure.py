"""Origin readback evidence for numeric, categorical or explicit index X and grouped Y. Never execute a submitted program."""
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
           {"resampling","x_kind","x_unit","legend_required"})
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
    def on_sheet(dataset):
        # Origin can omit @1 on the first worksheet. Keep original names for equality checks.
        name,sep,index=dataset.partition("@")
        prefix=log["book"]+"_"
        return (name.startswith(prefix) and name[len(prefix):].strip()
                and (index==str(log["sheet_index"]) if sep else log["sheet_index"]==1))
    x_kind=info.get("x_kind")
    if "x_kind" in info:
        require(x_kind in ("numeric","category","index"),"X 轴类型无效")
    require(("x_unit" in info)==(x_kind is not None),"X 轴类型与单位必须成对声明")
    if x_kind:text(info["x_unit"])
    legend_required=info.get("legend_required",True)
    require(type(legend_required) is bool,"图例核对要求须为布尔值")
    expected={}
    for row in table(src):
        fields(row,{"dataset","case","index","value","unit"} |
               ({"x_dataset","x"} if x_kind else set()),{"legend"})
        key=text(row["dataset"])
        require(on_sheet(key),"源数据集与声明工作表不符")
        case=text(row["case"])
        require(row["unit"]==info["unit"],"单位与输入不一致")
        binding=text(row["x_dataset"]) if x_kind else None
        if x_kind=="index":require(binding=="row_index","索引轴须声明 row_index")
        elif x_kind:require(binding!="row_index" and on_sheet(binding),"源 X 数据集与声明工作表不符")
        legend=text(row["legend"]) if "legend" in row else (case if legend_required else None)
        require(legend_required or legend is None,"无图例声明与长表冲突")
        item=expected.setdefault(key,dict(case=case,legend=legend,x_dataset=binding,x=[],y=[]))
        require((case,legend,binding)==(item["case"],item["legend"],item["x_dataset"])
                and int(row["index"])==len(item["y"])+1,"组别、横坐标绑定或样本索引不一致")
        v=float(row["value"])
        require(math.isfinite(v),"缺失或非有限数值")
        item["y"].append(v)
        if x_kind:
            x=text(row["x"]) if x_kind=="category" else float(row["x"])
            if x_kind!="category":require(math.isfinite(x),"X 轴含非有限数值")
            if x_kind=="index":require(x==len(item["y"]),"索引轴点序错误")
            item["x"].append(x)
    require(len({r["case"] for r in expected.values()})==len(expected),"同一组别对应多列，请明确编号")
    series=log["series"]
    require(isinstance(series,list) and len(series)==len(expected),"曲线数不匹配")
    require(all(isinstance(s,dict) for s in series),"缺少曲线记录")
    x_fields={"x_kind","x_values","x_dataset","x_unit"}
    for k in ("case","legend","unit",*x_fields):
        require(sum(k in s for s in series) in (0,len(series)),"回读字段只能整组提供")
    present=set(series[0])
    have_x=x_fields<=present
    require(have_x or not (x_fields & present),"X 轴回读字段不完整")
    checked_x=have_x and x_kind is not None
    have_cases="case" in present
    issues=[];n=0
    state=dict(dataset_binding="matched",y_axis="matched",
               x_axis="matched" if checked_x else "not_verified",
               case_labels="matched" if have_cases else "not_verified",
               units="matched" if checked_x and "unit" in present else "not_verified",
               legend=("matched" if "legend" in present else "not_verified") if legend_required else "not_applicable")
    def conflict(field,problem,**details):
        state[field]="mismatch"
        issues.append(dict(layer=log["layer"],plot=datum["plot"],dataset=key,field=field,
                           problem=problem,**details))
    for i,(datum,key) in enumerate(zip(series,expected),1):
        fields(datum,{"dataset","plot","values"},{"case","unit","legend"}|x_fields)
        match=re.fullmatch(r"Layer(\d+)",log["layer"])
        require(match and datum["plot"]==f'[{log["graph"]}]{match[1]}!{i}',"曲线序号不匹配")
        if text(datum["dataset"])!=key:
            conflict("dataset_binding","Y 列绑定不符",readback=datum["dataset"])
        source=expected[key]
        case=source["case"]
        if have_cases and text(datum["case"])!=case:
            conflict("case_labels","工况标签不符",source_case=case,readback_case=datum["case"])
        if "legend" in datum and text(datum["legend"])!=source["legend"]:
            conflict("legend","图例与声明不符",expected=source["legend"],readback=datum["legend"])
        if "unit" in datum and text(datum["unit"])!=info["unit"]:
            conflict("units","Y 轴单位不符",expected=info["unit"],readback=datum["unit"])
        actual=datum["values"]
        require(isinstance(actual,list) and len(actual)==len(source["y"]),"样本数不匹配")
        for j,(x,y) in enumerate(zip(actual,source["y"]),1):
            require(type(x) in (float,int) and math.isfinite(x),"回读结果包含非数值")
            if x!=y:conflict("y_axis","Y 值不符",case=case,point=j,expected=y,readback=x)
            n+=1
        if have_x:
            kind=datum["x_kind"]
            require(kind in ("numeric","category","index"),"回读 X 类型无效")
            xs=datum["x_values"]
            require(isinstance(xs,list) and len(xs)==len(actual),"回读 X 与 Y 点数不等")
            binding=text(datum["x_dataset"])
            require((kind=="index")==(binding=="row_index"),"row_index 只用于经确认的索引轴")
            if not checked_x and kind!="index":require(on_sheet(binding),"回读 X 数据集与声明工作表不符")
            unit=text(datum["x_unit"])
            if checked_x:
                if (kind,binding)!=(x_kind,source["x_dataset"]):
                    conflict("x_axis","X 类型或绑定不符",expected=[x_kind,source["x_dataset"]],readback=[kind,binding])
                if unit!=info["x_unit"]:
                    conflict("units","X 轴单位不符",expected=info["x_unit"],readback=unit)
            for j,x in enumerate(xs,1):
                if kind=="category":text(x)
                else:require(type(x) in (float,int) and math.isfinite(x),"回读 X 含非数值")
                if checked_x and x!=source["x"][j-1]:
                    conflict("x_axis","X 值或类别顺序不符",point=j,expected=source["x"][j-1],readback=x)
    warnings=["重采样算法及统计适用性需复核"] if info["transform"]=="resampled" else []
    missing=[name for name,ok in (("X 轴及其单位",checked_x),("Y 轴单位","unit" in present)) if not ok]
    if missing:warnings.append("未独立核对"+"、".join(missing))
    missing=[name for name,ok in (("工况标签",have_cases),("图例",not legend_required or "legend" in present)) if not ok]
    if missing:warnings.append("未独立核对"+"、".join(missing))
    grouped={}
    for row in expected.values():
        grouped.setdefault(tuple(row["y"]),[]).append(row["case"])
    same=[cases for cases in grouped.values() if len(cases)>1]
    if same:warnings.append("不同工况的 Y 序列完全一致，请核实共用基准或重复粘贴，不计为独立重复")
    return report("origin_grouped_y_readback",issues,warnings,series=len(series),points=n,
                  graph=log["graph"],layer=log["layer"],x_kind=x_kind,**state,
                  label_note="仅比较所提供的标签" if have_cases else "缺独立回读标签，分组名仅来自长表，需核对图例",
                  identical_groups=same,independence="check_shared_baseline" if same else "not_assessed",
                  origin_version=log["origin_version"],visual_approval="not_assessed")
