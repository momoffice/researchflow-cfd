# ResearchFlow CFD · 1.2.0+validation.1

**验证分支　中文量值语境实验**

这是一个历史快照。用于实际研究时，请先查看[当前正式版](https://github.com/momoffice/researchflow-cfd/releases/latest)和[已知边界](https://github.com/momoffice/researchflow-cfd/blob/main/docs/verification.md)。

## 本版能做什么

在 1.2.0 上试验中文量值角色、空间次序、变量名和微体积单位的提示。

仅用于回顾筛查策略。此快照与正式版分开，后续 1.2.1 候选从 1.2.0 正式版建立。

## 后续变化

请沿正式主线升级到 1.2.1，避免把本分支当作必要的中间版本。

## 查看与运行

[下载本版运行包](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.0%2Bvalidation.1/researchflow-cfd-1.2.0-validation.1.zip) · [版本说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.0%2Bvalidation.1) · [完整演进路线](https://github.com/momoffice/researchflow-cfd/blob/main/CHANGELOG.md)

在本标签源码根目录用 Python 3.11+ 执行下列命令。

```sh
python -IB -X utf8 skills/researchflow-cfd/scripts/rfcheck.py doctor
```

运行包包含 43 个文件。本次从源码快照提取运行目录重新封装，路径和文件内容可在本标签中核对。

- [技能说明](skills/researchflow-cfd/SKILL.md)
- [来源与改写记录](skills/researchflow-cfd/NOTICE.md)
- [上游许可](THIRD_PARTY_NOTICES.md)

本仓库按历史快照补录版本，提交日期代表整理时间。历史版本可能包含已修复的数值或文档编辑问题。请使用合成数据或副本复现。
