"""Conservative screen of ordered CFD labels. No free-text inference of equivalence."""
import re
from itertools import zip_longest

# Names group only local synonyms. Preserve the order and offsets of multiple
# mentions, including two quantities swapped without a change of numbers.
_LABELS = {
    "体积占比": r"体积(?:分数|占比|比例|比率|比)|\bvolume (?:fraction|share|ratio)s?\b",
    "质量占比": r"质量(?:分数|占比|比例|比率|比)|\bmass (?:fraction|share|ratio)s?\b",
    "摩尔占比": r"摩尔(?:分数|占比|百分比|比)|\bmole fractions?\b",
    "流量占比": r"(?:流量|通量)(?:分数|占比|比例|比率|比)|\bflow(?: rate)? (?:fraction|share|ratio)s?\b",
    "质量流量":r"质量流(?:量|率)|\bmass flow rates?\b",
    "体积流量":r"体积流(?:量|率)|\bvolumetric flow rates?\b",
    "速度":r"流速|(?<![加转])速度|\b(?:velocit(?:y|ies)|speeds?)\b",
    "全塔压降":r"(?:整塔|全塔|塔总)(?:的)?(?:压降|压力损失)|\b(?:overall|total) column pressure drop\b",
    "单位湿填料压降":r"(?:单位(?:高度)?湿填料(?:层)?(?:的)?(?:压降|压力损失)|湿填料(?:层)?单位高度压降)",
    "填料压降":r"(?:干|湿)?填料(?:层)?(?:的)?(?:压降|压力损失)",
    "持液率":r"(?:持液率|液体滞留率)|\bliquid hold[- ]?up\b",
    "不均匀度":r"(?:分布)?不均匀(?:系数|度)|\bmaldistribution (?:factor|index)\b",
    "峰值":r"峰值|最大值|\bpeak values?\b",
    "平均":r"平均(?:值)?|均值|\b(?:mean|average) values?\b",
    "频率":r"主频|频率",
    "振幅":r"振幅|幅值",
    "气相":r"气相|\bgas phase\b",
    "液相":r"液相|\bliquid phase\b",
    "水":r"(?<![含排进出污海冷热给补供沸脱吸潜积注盐淡饮纯雨防])水(?![平位力头温深解面管池动力质泵])|\bwater\b",
    "甘油":r"甘油|丙三醇|\bglycer(?:ol|in|ine)\b",
    "空气":r"空气|\bair\b",
    "横摇":r"横摇|\broll(?:ing)?\b",
    "纵摇":r"纵摇|\bpitch(?:ing)?\b",
    "艏摇":r"艏摇|首摇|\byaw(?:ing)?\b",
    "垂荡":r"垂荡|\bheave\b",
    "纵荡":r"纵荡|\bsurge\b",
    "横荡":r"横荡|\bsway\b",
    "单级":r"单级|一级(?=分布器)|\bsingle[- ]stage\b",
    "两级":r"两级|二级(?=分布器)|\btwo[- ]stage\b",
    "稳态":r"稳态|\bsteady(?:[- ]state)?\b",
    "瞬态":r"非稳态|非定常|瞬态|\b(?:transient|unsteady|non[- ]?steady(?:[- ]state)?)\b",
    "实验":r"实验|实测|\b(?:experimental|measured)\b",
    "模拟":r"模拟|仿真|\b(?:simulated|simulation)\b",
    "下降终值":r"(?:降(?:低)?|减小|减少|下[降跌])(?:至|到)(?=\s*[\d.±+−-])|\b(?:decreased|reduced|fell) to(?=\s*[\d.±+−-])",
    "上升终值":r"(?:增(?:加|大)?|升高|升|上升|提[升高])(?:至|到)(?=\s*[\d.±+−-])|\b(?:increased|rose) to(?=\s*[\d.±+−-])",
    "下降幅度":r"(?:降低|减小|减少|下[降跌])了?(?=\s*[\d.±+−-])|\b(?:decreased|reduced|fell) by(?=\s*[\d.±+−-])",
    "上升幅度":r"(?:增加|增大|升高|上升|提[升高])了?(?=\s*[\d.±+−-])|\b(?:increased|rose) by(?=\s*[\d.±+−-])",
}
_TERMS = re.compile("|".join("(?P<t%d>%s)" % (i,v) for i,v in enumerate(_LABELS.values())),re.I|re.ASCII)
_NAMES = tuple(_LABELS)


def mentions(line,number):
    for m in _TERMS.finditer(line):
        yield (_NAMES[int(m.lastgroup[1:])], number, m.start(), m.end(), m[0])


# Only for diff. Keep alerts about a possible change separate from the
# stricter decisions on writing a Word document.
_ROLES = {
    "下降终值":r"(?:降低|下降|下跌|减少|减小|降)(?:至|到)",
    "上升终值":r"(?:增加|增大|增|升高|升|提高|提升|上升)(?:至|到)",
    "下降幅度":r"(?:降幅|下降幅度|减少幅度)(?:为|是)?|(?:降低|下降|下跌|减少|减小)了?",
    "上升幅度":r"(?:增幅|上升幅度|增加幅度)(?:为|是)?|(?:增加|上升|提高|提升|升高|增大)了?",
    "差值":r"(?:相差|之差|差值)(?:为|是)?",
}
_QUAL=r"(?=\s*(?:(?:约为?|大约|接近|近|原(?:来)?值的|基准值的)\s*){0,2}[\d.±+−-])"
_EXTRA = {
    **{k:r"(?:"+v+r")"+_QUAL for k,v in _ROLES.items()},
    "入口流量":r"(?:进口|入口)(?:的)?(?:质量|体积)?流量",
    "入口压力":r"(?:进口|入口)(?:的)?(?:表压|压力|静压)",
    "沿长度":r"沿(?:槽|管|塔)?长(?:度)?(?:方向)?",
    "沿深度":r"沿(?:槽|管|塔)?深(?:度)?(?:方向)?",
    "自上而下":r"(?:自|由|从)上(?:而|到|至|往|向)下",
    "自下而上":r"(?:自|由|从)下(?:而|到|至|往|向)上",
    "限内":r"以内|之内",
    "限外":r"以外|之外",
    "处理前":r"(?:改进|改造|优化|调整|处理|修改)前",
    "处理后":r"(?:改进|改造|优化|调整|处理|修改)后",
    "共同作用":r"(?:共同|联合|同时|同步)(?=作用|施加|加载|发生|运动)",
    "单独作用":r"(?:各自|单独|分别|独立)(?=作用|施加|加载|发生|运动)",
    "部分":r"部分(?=[^。；，\n]{0,10}(?:运动|条件|方式|方案|工况|算例|情形|情况))",
    "全部":r"(?:全部|所有|每种|各种)(?=[^。；，\n]{0,10}(?:运动|条件|方式|方案|工况|算例|情形|情况))|全局(?=最)",
    "已测":r"(?:所列|已测|表内|表中|已测试)(?:的)?(?=方案|工况|组合|算例)",
    "相对误差上限":r"最大(?:绝对|相对)?误差",
    "符号":r"(?<![A-Za-z0-9_])[A-Za-z][A-Za-z0-9_]{0,7}(?=\s*(?:为|=|＝)\s*[+−-]?\d)",
}
_SCAN = re.compile("|".join("(?P<r%d>%s)" % (i,v) for i,v in enumerate(_EXTRA.values())))
_ROLE_NAMES=tuple(_EXTRA)


def screen_mentions(line,number):
    """Add role and symbol hints for quantitative prose, without assigning values."""
    old=list(mentions(line,number))
    if not re.search(r"\d",line):
        yield from old
        return
    items=old
    seen={(m[0],m[2],m[3]) for m in old}
    for m in _SCAN.finditer(line):
        label=_ROLE_NAMES[int(m.lastgroup[1:])]
        if (label,m.start(),m.end()) in seen:
            continue
        if label=="符号":
            if m[0].lower() in {"is","was","are","were","of","at","to","by","for"}:
                continue
            label+=" "+m[0]
        items.append((label,number,m.start(),m.end(),m[0]))
        if label=="处理前" and line[m.end():].startswith("后"):
            items.append(("处理后",number,m.end(),m.end()+1,"后"))
    yield from sorted(items,key=lambda x:x[2])


def differences(left,right,limit=16):
    """Return diagnostic examples, never infer a numeric binding from proximity."""
    def location(x):
        if x is not None:
            return dict(label=x[0],line=x[1],start=x[2],end=x[3],raw=x[4])
    result=[]
    for a,b in zip_longest(left,right):
        if a is None or b is None or a[0]!=b[0]:
            result.append(dict(before=location(a),after=location(b)))
            if len(result)>=limit:
                break
    return result

