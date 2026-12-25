# ResearchFlow CFD · 1.2.1-rc3

**候选版　小量纲与区间表达**

这是一个历史快照。用于实际研究时，请先查看[当前正式版](https://github.com/momoffice/researchflow-cfd/releases/latest)和[已知边界](https://github.com/momoffice/researchflow-cfd/blob/main/docs/verification.md)。

## 本版能做什么

扩展微小长度、质量、能量、功率、时间与电子伏特单位，降低小写单位被当成普通数字的风险。

处理三种波浪号区间，保留前置近似和减法，允许部分句首目的短语压缩。

## 后续变化

rc4 处理英文 as、赋值后的长短连接号，以及目的短语与主句语法同时修订的场景。

## 查看与运行

[下载本版运行包](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1-rc3/researchflow-cfd-1.2.1-rc3.zip) · [版本说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.1-rc3) · [完整演进路线](https://github.com/momoffice/researchflow-cfd/blob/main/CHANGELOG.md)

在本标签源码根目录用 Python 3.11+ 执行下列命令。

```sh
python -IB -X utf8 skills/researchflow-cfd/scripts/rfcheck.py doctor
```

运行包包含 43 个文件。此处提供原始运行 ZIP，保留运行文件、许可及来源声明。

- [技能说明](skills/researchflow-cfd/SKILL.md)
- [来源与改写记录](skills/researchflow-cfd/NOTICE.md)
- [上游许可](THIRD_PARTY_NOTICES.md)

本仓库按历史快照补录版本，提交日期代表整理时间。历史版本可能包含已修复的数值或文档编辑问题。请使用合成数据或副本复现。
