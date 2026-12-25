"""Conservative screen of ordered CFD labels. No free-text inference of equivalence."""
import re
from collections import Counter
from itertools import zip_longest

# Shared triggers for local arithmetic roles and the direction screen.
_RAISE=r"(?:increas(?:e[ds]?|ing)|rais(?:e[ds]?|ing))"
_REDUCE=r"(?:decreas(?:e[ds]?|ing)|reduc(?:e[ds]?|ing)|lower(?:s|ed|ing)?)"
UP=rf"(?:\b(?:{_RAISE}|ris(?:e[sn]?|ing)|rose|grew|grow[sn]?|higher)\b|增大|升高|增加|上升|提高|提升|增幅|升至|升到)"
DOWN=rf"(?:\b(?:{_REDUCE}|fell|fallen|dropped|declin(?:e[ds]?|ing))\b|降低|减小|减少|下降|下跌|降幅|降至|降到|减至|减到)"
_NEAR=r"\s*(?:(?:约为?|近|大约|原值的|基准值的|about\b|approximately\b|nearly\b|roughly\b)\s*){0,3}(?=[\d.±+−-])"
_MOTION=r"(?=\s+(?:(?:and|or)\s+(?:roll|pitch|yaw)(?:ing)?\s+)?(?:motions?|angles?|oscillations?|amplitudes?|yaw|heave|degrees?|\d+(?:\.\d+)?\s*(?:°|%|deg\b)))"

# Keep the object in a lookahead so a second label inside it (e.g. a
# pressure type) is still visible. Do not step over clauses or from/to spans.
_STOP=rf"(?:{UP}|{DOWN}|\b(?:from|to|by|than|and|or|but|while|whereas|when|if|which|that|who|because|as|then|is|are|was|were|be|been|has|had|have|can|could|would|will|did|does|changed?|set|reached|remained)\b)"
_OBJECT=rf"(?:[ \t]+(?!{_STOP})[a-z][a-z0-9_-]*){{1,7}}"


def _role(zh,direction,transitive,prep):
    return (rf"(?:{zh}|{direction}\s+{prep}\b){_NEAR}"
            rf"|\b{transitive}\b(?={_OBJECT}[ \t]+{prep}\b{_NEAR})")


# Names group only local synonyms. Preserve the order and offsets of multiple
# mentions, including two quantities swapped without a change of numbers.
_LABELS = {
    "体积比": r"体积比(?!例)(?:率)?(?!为\s*[\d.]+\s*[%％])|\bvolume ratios?\b",
    "体积占比": r"体积(?:分数|占比|比例|比)|\bvolume (?:fraction|share)s?\b",
    "质量比": r"质量比(?!例)(?:率)?|\bmass ratios?\b",
    "质量占比": r"质量(?:分数|占比|比例)|\bmass (?:fraction|share)s?\b",
    "摩尔比": r"摩尔比|\bmol(?:e|ar) ratios?\b",
    "摩尔占比": r"摩尔(?:分数|占比|百分比)|\bmole fractions?\b",
    "流量比": r"(?:流量|通量)比(?!例)(?:率)?|\bflow(?: rate)? ratios?\b",
    "流量占比": r"(?:流量|通量)(?:分数|占比|比例)|\bflow(?: rate)? (?:fraction|share)s?\b",
    "质量流量":r"质量流(?:量|率)|\bmass flow rates?\b",
    "体积流量":r"体积流(?:量|率)|\bvolumetric flow rates?\b",
    "速度":r"(?<!表观)(?<!空塔)流速|(?<![加转角线])(?<!空塔)(?<!表观)速度|(?<!angular )(?<!linear )(?<!superficial )\b(?:velocit(?:y|ies)|speeds?)\b",
    "全塔压降":r"(?:整塔|全塔|塔总)(?:的)?(?:压降|压力损失)|\b(?:overall|total) column pressure drop\b",
    "单位湿填料压降":r"(?:单位(?:高度)?湿填料(?:层)?(?:的)?(?:压降|压力损失)|湿填料(?:层)?单位高度压降)",
    "填料压降":r"(?:干|湿)?填料(?:层)?(?:的)?(?:压降|压力损失)",
    "持液率":r"(?:持液率|液体滞留率)|\bliquid hold[- ]?up\b",
    "不均匀度":r"(?:分布)?不均匀(?:系数|度)|\bmaldistribution (?:factor|index)\b",
    "峰值":r"峰值|最大值?|\b(?:peak values?|maximum)\b",
    "最小":r"最小值?|\bminimum\b",
    "总压":r"总压(?:力)?|\b(?:total|stagnation)(?= (?:\w+ ){0,2}pressure\b)",
    "静压":r"静(?:背)?压(?:力)?|\bstatic(?= (?:\w+ ){0,2}pressure\b)",
    "动压":r"(?<![波流脉])动压(?:力)?|\bdynamic(?= (?:\w+ ){0,2}pressure\b)",
    "表压":r"表压|\bga(?:u)?ge pressure\b",
    "绝压":r"绝(?:对)?压|\babsolute pressure\b",
    "轴频":r"轴频|转频|\b(?:shaft(?: rotation(?:al)?)?|rotation(?:al)?) frequenc(?:y|ies)\b",
    "叶频":r"叶片?通过频率|叶频|\b(?:blade[- ]pass(?:age|ing)? frequenc(?:y|ies)|BPF)\b",
    "导叶频率":r"导叶通过频率|\b(?:vane[- ]pass(?:age|ing)? frequenc(?:y|ies)|VPF)\b",
    "静止系":r"静止(?:坐标|参考)系|\b(?:stationary|fixed) (?:reference )?frame\b",
    "旋转系":r"旋转(?:坐标|参考)系|\brotating (?:reference )?frame\b",
    "上表面":r"(?<!、)上表面|\bupper surface\b",
    "下表面":r"(?<!、)下表面|\blower surface\b",
    "绝热":r"绝热|(?<!non-)\badiabatic\b",
    "等温":r"等温|(?<!non-)\bisothermal\b",
    "时均":r"时均|\btime[- ]averaged\b",
    "瞬时":r"瞬时|\binstantaneous\b",
    "平均":r"平均(?:值)?|均值|\b(?:mean|average) values?\b",
    "频率":r"主频|频率",
    "振幅":r"振幅|幅值",
    "干基":r"干基|\bdry basis\b",
    "湿基":r"湿基|\bwet basis\b",
    "贫燃":r"贫燃|\blean (?:burn|mixture|combustion)\b",
    "富燃":r"富燃|\brich (?:burn|mixture|combustion)\b",
    "气相":r"气相|\bgas phase\b",
    "液相":r"液相|\bliquid phase\b",
    "水":r"(?<![含排进出污海冷热给补供沸脱吸潜积注盐淡饮纯雨防])水(?![槽冷浴套膜柱封锤蒸汽箱道路平位力头温深解面管池动力质泵])|\bwater\b",
    "甘油":r"甘油|丙三醇|\bglycer(?:ol|in|ine)\b",
    "空气":r"空气|\bair\b",
    "横摇":r"横摇|\broll(?:ing)?\b"+_MOTION,
    "纵摇":r"纵摇|\bpitch(?:ing)?\b"+_MOTION,
    "艏摇":r"艏摇|首摇|\byaw(?:ing)?\b",
    "垂荡":r"垂荡|\bheave\b",
    "纵荡":r"纵荡|\bsurge\b",
    "横荡":r"横荡|\bsway\b",
    "单级":r"单级|一级(?=分布器)|\bsingle[- ]stage\b",
    "两级":r"两级|二级(?=分布器)|\btwo[- ]stage\b",
    "稳态":r"稳态|\bsteady(?:[- ]state)?\b",
    "瞬态":r"非稳态|非定常|瞬态|\b(?:transient|unsteady|non[- ]?steady(?:[- ]state)?)\b",
    "外推":r"外推|\bextrapolated\b",
    "全称":r"全部|所有(?:可行)?|\ball (?:possible|feasible)\b",
    "部分":r"部分|\ba subset of\b",
    "联合":r"同时作用|共同作用|\bsimultaneously\b",
    "分开":r"分别作用|\bseparately\b",
    "实验":r"实验|实测|\b(?:experimental|measured)\b",
    "模拟":r"模拟|仿真|\b(?:simulated|simulation)\b",
    "下降终值":_role(r"(?:降(?:低)?|减小?|减少|下[降跌])(?:至|到)",DOWN,_REDUCE,"to"),
    "上升终值":_role(r"(?:增(?:加|大)?|升高?|上升|提[升高])(?:至|到)",UP,_RAISE,"to"),
    "下降幅度":_role(r"(?:降低|减小|减少|下[降跌])了?|降幅为?",DOWN,_REDUCE,"by"),
    "上升幅度":_role(r"(?:增加|增大|升高|上升|提[升高])了?|增幅为?",UP,_RAISE,"by"),
    "基准占比":r"(?:为|是)[^，,。；;、\d]{0,16}(?:基准|原值)的(?=\s*[\d.])|(?<=%)\s*of\b",
    "相对超出":r"(?<=%)\s*above\b",
    "相对不足":r"(?<=%)\s*below\b",
    "界内":r"以内|\bwithin\b",
    "界外":r"以外|\bbeyond\b",
    "共同值":rf"(?:均约?为|均为|各为|\beach(?:\s+(?:was|is|at))?\b){_NEAR}",
    "差值":rf"(?:相差|差值为|\bdiffer(?:ed|s)? by\b){_NEAR}",
    "自上而下":r"(?:从|由|自)上(?:至|到|而)下",
    "自下而上":r"(?:从|由|自)下(?:至|到|而)上",
    "前后顺序":r"前(?:和|与)?后(?=.{0,20}分别)",
    "后前顺序":r"后(?:和|与)[^，。]{0,10}前(?=.{0,20}分别)",
}
_TERMS = re.compile("|".join("(?P<t%d>%s)" % (i,v) for i,v in enumerate(_LABELS.values())),re.I|re.ASCII)
_NAMES = tuple(_LABELS)


def mentions(line,number):
    for m in _TERMS.finditer(line):
        yield (_NAMES[int(m.lastgroup[1:])], number, m.start(), m.end(), m[0])


_CONTRASTS=(
    {"总压","静压","动压"},{"表压","绝压"},{"轴频","叶频","导叶频率"},
    {"静止系","旋转系"},{"稳态","瞬态"},{"时均","瞬时"},{"气相","液相"},
    {"水","甘油","空气"},{"上表面","下表面"},{"实验","模拟"},
    {"绝热","等温"},{"单级","两级"},{"干基","湿基"},{"贫燃","富燃"},
    {"体积比","体积占比","质量比","质量占比","摩尔比","摩尔占比","流量比","流量占比"},
    {"质量流量","体积流量"},{"全塔压降","单位湿填料压降","填料压降"},
    {"峰值","最小","平均"},
    {"下降终值","上升终值","下降幅度","上升幅度"},{"基准占比","相对超出","相对不足"},
    {"界内","界外"},{"共同值","差值"},{"全称","部分"},{"联合","分开"},
    {"自上而下","自下而上"},{"前后顺序","后前顺序"},
)


def opposition_flipped(old,new,families=_CONTRASTS):
    """For equal label multisets, test relative order only within each family."""
    for family in families:
        if [v for v in old if v in family]!=[v for v in new if v in family]:
            return True
    return False


def differences(left,right,limit=16,*,ambiguous=True):
    """Return diagnostic examples, never infer a numeric binding from proximity."""
    if not ambiguous:
        old,new=([item[0] for item in side] for side in (left,right))
        if old==new or (Counter(old)==Counter(new) and not opposition_flipped(old,new)):
            return []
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

