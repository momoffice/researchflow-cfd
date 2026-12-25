# 共享记录格式 v1

只在需要保存核查记录或交接数据时使用。日常问答可在回复里直接写结论与定位。每个记录文件描述同一任务和同一种用途，存于当前项目的制作资料中。不要把项目资料写入技能安装目录。

文件为 UTF-8 JSON。顶层字段如下。

| 字段 | 值 |
|---|---|
| schema | 整数 1 |
| module | 字符串 01 至 13 |
| purpose | research 或 exercise，教学与测试用 exercise |
| records | 非空数组，同一文件内的 id 唯一 |

每项必填 id、claim（具体陈述）、status。可选 files、sources、limits（边界或待核原因）。files 每项必须有 role、path、sha256、locator。role 取 input、method、output。path 为项目根内普通文件的相对路径，用 / 分隔，不使用链接。locator 记录章节、页码或工作簿、表、列和行等实际定位。sources 每项必须有 url、date（YYYY-MM-DD）、locator，供公开文献来源核对。

| status | 最少依据 | 解释 |
|---|---|---|
| observed | input | 在原件中观察到，未必是正确的物理结论 |
| external | sources | 实际核查过的公开资料，写明出处与日期 |
| computed | input、method、output，文件分开 | 实际执行并保存方法或日志及结果的复算 |
| inference | input 或 sources，另写 limits | 解释或假说，说明限制 |
| pending | limits | 资料缺失、字段冲突或有待作者确认 |
| unrun | limits | 尚未执行，不能当作结果 |

计算结论需要在 claim 和 locator 中明确工况、指标、单位、时段和证据关系。分属同一文件的公式与结果可按 observed 记录，待另存方法、导出和复算后再记录 computed。技术上的文件齐全不能判定研究结论正确。

开发工具 [check_record.py](../scripts/check_record.py) 以 Python 3.11+ 运行。用实际解释器路径传入 `-IB -X utf8 check_record.py --root <项目根> --record <相对路径> --purpose research`，教学用 exercise。只读验证结构、用途、本地路径和文件摘要。返回 0 仅表示上述核对完成。2 表示记录或文件需要修复。它不会检验科学含义、执行计算或联网查证。
