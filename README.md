# ResearchFlow CFD · 1.2.0

**正式版　证据定位与正交试验**

这是一个历史快照。用于实际研究时，请先查看[当前正式版](https://github.com/momoffice/researchflow-cfd/releases/latest)和[已知边界](https://github.com/momoffice/researchflow-cfd/blob/main/docs/verification.md)。

## 本版能做什么

增加正交表编号、水平组合与极差复核，并强化工况与物理量的语境对照。

可按指定页核对 PDF 文字层引文，比较验证覆盖的范围和论文声明的范围。

## 后续变化

1.2.1 主线从本版出发，补足单位、幂次、量值归属和润色拒写边界。旁支 validation.1 单列。

## 查看与运行

[下载本版运行包](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.0/researchflow-cfd-1.2.0.zip) · [版本说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.0) · [完整演进路线](https://github.com/momoffice/researchflow-cfd/blob/main/CHANGELOG.md)

在本标签源码根目录用 Python 3.11+ 执行下列命令。

```sh
python -IB -X utf8 skills/researchflow-cfd/scripts/rfcheck.py doctor
```

运行包包含 43 个文件。此处提供原始运行 ZIP，保留运行文件、许可及来源声明。

- [技能说明](skills/researchflow-cfd/SKILL.md)
- [来源与改写记录](skills/researchflow-cfd/NOTICE.md)
- [上游许可](THIRD_PARTY_NOTICES.md)

本仓库按历史快照补录版本，提交日期代表整理时间。历史版本可能包含已修复的数值或文档编辑问题。请使用合成数据或副本复现。
