# ResearchFlow CFD · 1.2.1-rc1

**候选版　单位、幂次与量值归属**

这是一个历史快照。用于实际研究时，请先查看[当前正式版](https://github.com/momoffice/researchflow-cfd/releases/latest)和[已知边界](https://github.com/momoffice/researchflow-cfd/blob/main/docs/verification.md)。

## 本版能做什么

补充 SI 词头、独立幂次和乘积幂的识别，检查测点和数值是否仍成对。

增加 Word 段落风险计数、审稿锚点摘要，以及正交表多响应列和误差空列的显式处理。

## 后续变化

rc2 改进固定边界条件、同源去重、维度标签和变化量语法。

## 查看与运行

[下载本版运行包](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1-rc1/researchflow-cfd-1.2.1-rc1.zip) · [版本说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.1-rc1) · [完整演进路线](https://github.com/momoffice/researchflow-cfd/blob/main/CHANGELOG.md)

在本标签源码根目录用 Python 3.11+ 执行下列命令。

```sh
python -IB -X utf8 skills/researchflow-cfd/scripts/rfcheck.py doctor
```

运行包包含 43 个文件。此处提供原始运行 ZIP，保留运行文件、许可及来源声明。

- [技能说明](skills/researchflow-cfd/SKILL.md)
- [来源与改写记录](skills/researchflow-cfd/NOTICE.md)
- [上游许可](THIRD_PARTY_NOTICES.md)

本仓库按历史快照补录版本，提交日期代表整理时间。历史版本可能包含已修复的数值或文档编辑问题。请使用合成数据或副本复现。
