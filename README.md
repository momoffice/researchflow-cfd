# ResearchFlow CFD · 1.1.0-r3

**1.1 候选　物理含义与引文保护**

这是一个历史快照。用于实际研究时，请先查看[当前正式版](https://github.com/momoffice/researchflow-cfd/releases/latest)和[已知边界](https://github.com/momoffice/researchflow-cfd/blob/main/docs/verification.md)。

## 本版能做什么

改进 Unicode 复合单位的识别，检查润色是否翻转物理假设或改变因果施受关系。

对带 EndNote 域的正文，区分合法主被动转换和实际论断变化。

## 后续变化

1.1.0 正式版沿用这份获批运行包，没有额外改动运行逻辑。

## 查看与运行

[下载本版运行包](https://github.com/momoffice/researchflow-cfd/releases/download/v1.1.0-r3/researchflow-cfd-1.1.0-r3.zip) · [版本说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.1.0-r3) · [完整演进路线](https://github.com/momoffice/researchflow-cfd/blob/main/CHANGELOG.md)

在本标签源码根目录用 Python 3.11+ 执行下列命令。

```sh
python -IB -X utf8 skills/researchflow-cfd/scripts/rfcheck.py doctor
```

运行包包含 40 个文件。r1、r2、r3 是历史验收轮次标签。程序报告版本统一为 1.1.0。

- [技能说明](skills/researchflow-cfd/SKILL.md)
- [来源与改写记录](skills/researchflow-cfd/NOTICE.md)
- [上游许可](THIRD_PARTY_NOTICES.md)

本仓库按历史快照补录版本，提交日期代表整理时间。历史版本可能包含已修复的数值或文档编辑问题。请使用合成数据或副本复现。
