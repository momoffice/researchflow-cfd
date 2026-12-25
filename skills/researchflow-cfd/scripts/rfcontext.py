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

