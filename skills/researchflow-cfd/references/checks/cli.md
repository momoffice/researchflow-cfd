# 按需执行本地检查

用已有 Python 3.11+ 的完整路径。仅对当前任务相关的材料运行[检查工具](../../scripts/rfcheck.py)。下例从技能根目录执行，项目目录和文件名需换为实际值。表格、JSON、文本用 UTF-8，可带 BOM。输入文件路径相对项目根，以 / 分隔，不能含上级路径或链接。每个文本文件上限 16 MiB。

```powershell
$py = (Get-Command python -CommandType Application | Select-Object -First 1).Source
$cli = (Resolve-Path .\scripts\rfcheck.py).Path
$root = (Resolve-Path -LiteralPath (Read-Host '请输入技能目录之外的论文项目绝对路径')).Path
& $py -IB -X utf8 $cli doctor
& $py -IB -X utf8 $cli refs --root $root '资料/题录.ris' '资料/补充.bib'
& $py -IB -X utf8 $cli diff --root $root '数据/原始.csv' '数据/修订.csv'
& $py -IB -X utf8 $cli journal --root $root '资料/期刊.csv'
& $py -IB -X utf8 $cli plan --root $root '资料/采集.json'
& $py -IB -X utf8 $cli review --root $root '资料/意见.json'
& $py -IB -X utf8 $cli figure --root $root --purpose research '资料/回读证据.json'
```

有多个 Python 时直接指定已知可用的解释器。doctor 启动当前解释器验证版本、检查技能自带文件和说明链接。仅接受随包提供的简单两组配置，显式调用开关必须为布尔 false。未知语法、重复键、带引号的布尔字样均拒绝。PATH 中的其他路径只是线索。Origin 和 Fluent 另做实机确认。

检查结果为 JSON。退出码 0 对应 ok，仅说明 scope 内未发现冲突。1 对应 review 或 blocked，要逐条解释 warnings 和 issues。2 表示输入或命令格式需处理。所有命令均不判定科学结论。文件引用对象统一写成 `{"path":"资料/文件名","sha256":"用实际文件的64位摘要替换"}`，可用 PowerShell 的 Get-FileHash 获取。

网格、时间步和时序分析的独立参数、时序文件上限与输出格式见[CFD 计算说明](cfd.md)。

## 文献与期刊

- refs 支持 RIS、常用 BibTeX、CSV、TSV、JSON 记录数组。表格推荐 title、doi、authors、year。按题名和 DOI 找候选，在 records 中按文件序号及起始行或记录号回查。保留冲突和残缺记录。支持标准月份宏和常见 IEEE、WoS 字段别名。未知宏、冲突字段和疑似 DOI 尾标点需核对原记录。原值保留，去尾候选仅供查重。不得据此自动删除条目或认定文章已经发表。
- journal 使用 CSV 表头 fact,metric,source,checked_date,data_year,scope。scope 可省略，默认 current，超过 365 天提醒更新。historical 单列为历史记录。每行写一个事实。动态指标明确填 metric，以免缩写或混合中英文漏识别。source 为公开网址，核对日期用 YYYY-MM-DD，不能晚于今天。年度指标如 JIF、分区、CiteScore、SJR、SNIP 以及涉及年版的条目还需适用年。仅核查当日收录状态、APC 或 OA 政策时可不填年份。已填年份须为 1900 至核查当年的四位数，并与条目明确声明的年份一致。JCR 和中科院分区分开记录。只查材料齐全程度，数值须另外查证。

## 正文或工况对照

diff 两侧均为 TXT、MD、DOCX 时筛查数字、比较符、已支持单位和部分方向词。段落重排和语义变化需人工看上下文。DOCX 只查主文档可提取文字，公式、域、批注、图中文字及版式另查。单位支持范围见[换算表](../../scripts/rfnumbers.py)。仅按已支持的物理量类别和单位换算。疑似未知复合单位未变化时提示复核，发生变化时拦截。普通名词不会一概作为单位。密度、比热及传热系数的单位幂次和括号必须完整。可核 mg/s 与 g/s、r/min 与 rpm、Gs 与 T 等表示。磁感应强度和磁场强度应分清，不能据设定频率推断轴转速。单位等价不授权改动 Word 原文。跨论断移引和科研含义变化请另用 word 对比。

文本结果中的 unknown_units 列出疑似未知单位。side 表示修改前或修改后，line 从 1 开始，start 和 end 是提取行内从 0 开始的字符位置，包含起点、不含终点，raw 保留原单位串。可配对且已知同类单位的倍率改变时，unit_changes 给出 before、after 位置及原串，factor_before、factor_after 指出首个差异因子。ratio 是新单位换算系数除以旧单位换算系数，不是两侧量值之比。

工况对照用两份 CSV 或 TSV。列 case、metric、value、unit 必填，纯数值可留空单位。op 可选，写比较符。其他列全部参与配对，建议保留工况、测点、统计方法、时间窗和重复编号，不要把排序号写入配对字段。相同键不允许重复。按十进制比较，不默认舍入容差。含 % 的量与显式 ratio 可以换算。以下仅演示格式。

```csv
case,metric,value,unit,point,window
exercise_A,height,0.125,m,P1,W1
exercise_B,height,128,mm,P1,W1
```

## 采集计划和审稿意见

plan 只检查声明，永不发起采集。operation 取 public_read 或 local_import。提供 source、rights、purpose 和三个布尔值 needs_credentials、send_credentials、bypass_access。note 可选。不得在文字或网址中填入凭据。即使前文为否定句，已识别的带值敏感字段仍拦截。有敏感操作、相互矛盾或复杂否定时必须人工复核。

review 读取 JSON 的 document 文件引用和非空 findings 数组。每项填 area（methods、contribution、communication）、priority（blocker、major、minor）、line 或 page、quote、problem、impact、fix、verify。行号从 1 开始。DOCX 使用提取出的非空正文段落顺序，TXT 和 MD 使用自然行。引文需至少 5 个非空白字符且在指定行逐字匹配。先复核定位，再判断审稿意见是否成立。

## Origin 曲线回读

figure 用于已在 Origin 重开工程副本并导出的分组数值列。工具本身不启动 Origin。证据 JSON 字段如下。

- purpose 取 research 或 exercise，必须和命令一致。kind 取 cfd、measurement 或 exercise。教学数据仅供练习。graph、layer、unit 填实际值。
- source、project、export、readback 分别引用对照长表、OPJU、PNG 和重开日志。source 表头为 dataset,case,index,value,unit。每组 index 从 1 连续递增，组次按图层顺序。这里的单位由输入表提供，须另核实际坐标轴。
- transform 为 direct 或 resampled。重采样另填 resampling 对象，含 input 原始文件引用、method 方法、seed 整数及 log 日志引用。重采样必须复核算法。
- readback 日志含 opening（确已重开才写 reopened_copy）、project_sha256、export_sha256、origin_version、graph、layer、book、sheet、sheet_index、series。每项 series 含 dataset、plot、values，分别为实际数据集名、图层曲线引用和整列数值。例如首表数据集 Book1_B 或 Book1_B@1，后续表按实际 @k 后缀，例如 Book4_A@4。曲线标识形如 [Graph2]1!1。原生名称按原样逐项比对，不能补造后缀。
- 有 X 对照时，主 JSON 同时填 x_kind、x_unit，长表加 x_dataset、x 两列。numeric 为数值，category 为有序分类，index 限已经独立证实的行号轴，绑定名为 row_index，点序从 1 开始。无量纲可明确填 1。工作表中的序号以及未读到 X 都不能证明索引轴。
- 重开副本后的每条 series 按实际 X 绑定记录 x_kind、x_unit、x_dataset 和 x_values 数组，四者成组。逐曲线读回 Y 单位 unit、工况 case 和图例 legend。默认对照图例取长表 legend 列，若该列缺失则取 case。只有图例不对应各工况或不适用时才在主 JSON 设置 legend_required=false，另留人工核图说明。
- 旧日志可以缺整组字段。缺证据和重复数列至少 review，数据绑定、点位、标签或单位发生确定冲突时 blocked，字段只填半组、证据摘要变化及用途不符时 invalid。统计图图例可能表示均值、极值等统计方式，不能用作工况名。不得把单列 Y 核查当成对整个图的批准。
- 有独立工况标签时，每个 series 都应记录从图例或工作表读回的 case。不得从待核长表复制。case_labels 为 not_verified 时，工况归属仍需另核。即使数据点全部相同，标签也可能错位。
- 仅在已核验的 Origin 2024 工程格式与上述命名下使用。检查摘要、文件结构、曲线对应与全部数据点。遇到 identical_groups 要核对是否为共用基准工况。额外检查过滤范围、轴标、误差棒、版式和导出效果。摘要及日志无法独立证明资料来源真实。

review 也支持本地 PDF、补充定位和声明的验证范围。design 可核等水平正交表。字段和边界见[审稿与复算](review.md)。diff 的 context_changes 指出工况、介质、量名或变化角色的有序词项差异，仅列前 16 对，偏移按原行从 0 起算。两侧项为位置线索，插入或省略词项会引起后续错位。不能按此自动修改原文。

独立幂可用 10⁻⁶ 或 10^-6。单位换算支持 L、V、A、Ω、mol 的常用工程词头、微符两种写法和登记的通量分母。同级分母可换序，不能跨分子分母任意约分。未登记短串按紧贴数字、大小写形态或单位符号筛查。声级 dB、dBA、dBC 仅作原串核对，量值和计权未改时保留 unknown_units 记录，不做折算。结构化表遇到未支持单位按行核对。

binding_changes 指向测点编号或量值归属冲突。只有同句配对唯一完整且每个量值跟随原对象时才豁免数列调序。numeric_comparison 为 no_numbers_in_either_side 表示两侧均无可比数值，仍须核对物理语义。
