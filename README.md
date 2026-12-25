# ResearchFlow CFD · 1.2.1-rc2

**候选版　工况换序与句法检查**

这是一个历史快照。用于实际研究时，请先查看[当前正式版](https://github.com/momoffice/researchflow-cfd/releases/latest)和[已知边界](https://github.com/momoffice/researchflow-cfd/blob/main/docs/verification.md)。

## 本版能做什么

区分完整符号绑定后的换序与无标签乱序，减少独立修饰语调序、同源修饰语去重带来的误报。

识别 2D 与 3D 的互换、主动句中 by 与 to 的变化角色，并修正小数区间右端点的识别。

## 后续变化

rc3 补充微小量纲及疑似短单位保护，兼顾波浪号区间和目的短语。

## 查看与运行

[下载本版运行包](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1-rc2/researchflow-cfd-1.2.1-rc2.zip) · [版本说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.1-rc2) · [完整演进路线](https://github.com/momoffice/researchflow-cfd/blob/main/CHANGELOG.md)

在本标签源码根目录用 Python 3.11+ 执行下列命令。

```sh
python -IB -X utf8 skills/researchflow-cfd/scripts/rfcheck.py doctor
```

运行包包含 43 个文件。此处提供原始运行 ZIP，保留运行文件、许可及来源声明。

- [技能说明](skills/researchflow-cfd/SKILL.md)
- [来源与改写记录](skills/researchflow-cfd/NOTICE.md)
- [上游许可](THIRD_PARTY_NOTICES.md)

本仓库按历史快照补录版本，提交日期代表整理时间。历史版本可能包含已修复的数值或文档编辑问题。请使用合成数据或副本复现。
