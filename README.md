# ResearchFlow CFD · 1.1.0-r1

**1.1 候选　数值与文档核查扩展**

这是一个历史快照。用于实际研究时，请先查看[当前正式版](https://github.com/momoffice/researchflow-cfd/releases/latest)和[已知边界](https://github.com/momoffice/researchflow-cfd/blob/main/docs/verification.md)。

## 本版能做什么

加强三级网格分析、单精度时间轴和非 2 的幂长度信号处理。

改进 Origin 分组核查与 Word 保护。此为 1.1.0 首次候选归档，r1 是本仓库用于区分轮次的标签。

## 后续变化

R2 补充 Fluent 导出格式的实机复验，运行包保持不变。

## 查看与运行

[下载本版运行包](https://github.com/momoffice/researchflow-cfd/releases/download/v1.1.0-r1/researchflow-cfd-1.1.0-r1.zip) · [版本说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.1.0-r1) · [完整演进路线](https://github.com/momoffice/researchflow-cfd/blob/main/CHANGELOG.md)

在本标签源码根目录用 Python 3.11+ 执行下列命令。

```sh
python -IB -X utf8 skills/researchflow-cfd/scripts/rfcheck.py doctor
```

运行包包含 40 个文件。r1、r2、r3 是历史验收轮次标签。程序报告版本统一为 1.1.0。

- [技能说明](skills/researchflow-cfd/SKILL.md)
- [来源与改写记录](skills/researchflow-cfd/NOTICE.md)
- [上游许可](THIRD_PARTY_NOTICES.md)

本仓库按历史快照补录版本，提交日期代表整理时间。历史版本可能包含已修复的数值或文档编辑问题。请使用合成数据或副本复现。
