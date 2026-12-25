# 按需执行本地检查

用已有 Python 3.11+ 的完整路径。仅对当前任务相关的材料运行[检查工具](../../scripts/rfcheck.py)。下例从技能根目录执行，项目目录和文件名需换为实际值。表格、JSON、文本用 UTF-8，可带 BOM。输入文件路径相对项目根，以 / 分隔，不能含上级路径或链接。每个文本文件上限 16 MiB。

```powershell
$py = (Get-Command python -CommandType Application | Select-Object -First 1).Source
$cli = (Resolve-Path .\scripts\rfcheck.py).Path
$root = 'D:\示例项目'
& $py -IB -X utf8 $cli doctor
& $py -IB -X utf8 $cli refs --root $root '资料/题录.ris' '资料/补充.bib'
& $py -IB -X utf8 $cli diff --root $root '数据/原始.csv' '数据/修订.csv'
& $py -IB -X utf8 $cli journal --root $root '资料/期刊.csv'
& $py -IB -X utf8 $cli plan --root $root '资料/采集.json'
& $py -IB -X utf8 $cli review --root $root '资料/意见.json'
& $py -IB -X utf8 $cli figure --root $root --purpose research '资料/回读证据.json'
```

有多个 Python 时直接指定已知可用的解释器。doctor 启动当前解释器验证版本、检查技能自带文件和说明链接。PATH 中的其他路径只是线索。Origin 和 Fluent 另做实机确认。

检查结果为 JSON。退出码 0 对应 ok，仅说明 scope 内未发现冲突。1 对应 review 或 blocked，要逐条解释 warnings 和 issues。2 表示输入或命令格式需处理。所有命令均不判定科学结论。文件引用对象统一写成 `{"path":"资料/文件名","sha256":"用实际文件的64位摘要替换"}`，可用 PowerShell 的 Get-FileHash 获取。

网格、时间步和时序分析的独立参数、时序文件上限与输出格式见[CFD 计算说明](cfd.md)。

## 文献与期刊

- refs 支持 RIS、常用 BibTeX、CSV、TSV、JSON 记录数组。表格推荐 title、doi、authors、year。按题名和 DOI 找候选，在 records 中按文件序号及起始行或记录号回查。保留冲突和残缺记录。复杂宏、转义和跨版本题录需查原出处。不得据此自动删除条目或认定文章已经发表。
- journal 使用 CSV 表头 fact,metric,source,checked_date,data_year。每行写一个事实。动态指标明确填 metric，以免缩写或混合中英文漏识别。source 为公开网址，核对日期用 YYYY-MM-DD，影响因子和分区还需四位数据年。JCR 和中科院分区分开记录。只查材料齐全程度，数值须另外查证。

## 正文或工况对照

diff 两侧均为 TXT、MD、DOCX 时筛查数字、比较符、已支持单位和部分方向词。段落重排和语义变化需人工看上下文。DOCX 只查主文档可提取文字，公式、域、批注、图中文字及版式另查。单位支持范围见[换算表](../../scripts/rfnumbers.py)。文本中未识别的单位可能被忽略。

工况对照用两份 CSV 或 TSV。列 case、metric、value、unit 必填，纯数值可留空单位。op 可选，写比较符。其他列全部参与配对，建议保留工况、测点、统计方法、时间窗和重复编号，不要把排序号写入配对字段。相同键不允许重复。按十进制比较，不默认舍入容差。含 % 的量与显式 ratio 可以换算。以下仅演示格式。

```csv
case,metric,value,unit,point,window
exercise_A,height,0.336,m,P1,W1
exercise_B,height,338,mm,P1,W1
```

## 采集计划和审稿意见

plan 只检查声明，永不发起采集。operation 取 public_read 或 local_import。提供 source、rights、purpose 和三个布尔值 needs_credentials、send_credentials、bypass_access。note 可选。不要在文字或网址中填入凭据。有敏感操作、相互矛盾或复杂否定时必须人工复核。

review 读取 JSON 的 document 文件引用和非空 findings 数组。每项填 area（methods、contribution、communication）、priority（blocker、major、minor）、line、quote、problem、impact、fix、verify。行号从 1 开始。DOCX 使用提取出的非空正文段落顺序，TXT 和 MD 使用自然行。引文需至少 5 个字符且在指定行逐字匹配。先复核定位，再判断审稿意见是否成立。

## Origin 分组 Y 数据

figure 用于已在 Origin 重开工程副本并导出的分组数值列。工具本身不启动 Origin。证据 JSON 字段如下。

- purpose 取 research 或 exercise，必须和命令一致。kind 取 cfd、measurement 或 exercise。教学数据仅供练习。graph、layer、unit 填实际值。
- source、project、export、readback 分别引用对照长表、OPJU、PNG 和重开日志。source 表头为 dataset,case,index,value,unit。每组 index 从 1 连续递增，组次按图层顺序。这里的单位由输入表提供，须另核实际坐标轴。
- transform 为 direct 或 resampled。重采样另填 resampling 对象，含 input 原始文件引用、method 方法、seed 整数及 log 日志引用。重采样必须复核算法。
- readback 日志含 opening（确已重开才写 reopened_copy）、project_sha256、export_sha256、origin_version、graph、layer、book、sheet、sheet_index、series。每项 series 含 dataset、plot、values，分别为实际数据集名、图层曲线引用和整列数值。示例命名为 Book4_A@4 和 [Graph2]1!1。
- 有独立工况标签时，每个 series 都应记录从图例或工作表读回的 case。不得从待核长表复制。case_labels 为 not_verified 时，工况归属仍需另核。即使数据点全部相同，标签也可能错位。
- 仅在已核验的 Origin 2024 工程格式与上述命名下使用。检查摘要、文件结构、曲线对应与全部数据点。遇到 identical_groups 要核对是否为共用基准工况。额外检查过滤范围、轴标、误差棒、版式和导出效果。摘要及日志无法独立证明资料来源真实。
