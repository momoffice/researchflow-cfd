# ResearchFlow CFD · 1.2.1-rc4

**候选版　英文 as、赋值区间与目的从句**

这是一个历史快照。用于实际研究时，请先查看[当前正式版](https://github.com/momoffice/researchflow-cfd/releases/latest)和[已知边界](https://github.com/momoffice/researchflow-cfd/blob/main/docs/verification.md)。

## 本版能做什么

区分英文行文中的 as 与需保护的单位形式，让等号后的紧凑 – 和 — 与波浪号范围一致。

收窄句首目的短语的检查范围，允许主句同时修正主谓一致，继续拦截目的对象替换与真实因果反转。

## 后续变化

1.2.1 正式版仅切换版本标识并重新打包，保留运行逻辑和全部公开断言。

## 查看与运行

[下载本版运行包](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1-rc4/researchflow-cfd-1.2.1-rc4.zip) · [版本说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.1-rc4) · [完整演进路线](https://github.com/momoffice/researchflow-cfd/blob/main/CHANGELOG.md)

在本标签源码根目录用 Python 3.11+ 执行下列命令。

```sh
python -IB -X utf8 skills/researchflow-cfd/scripts/rfcheck.py doctor
```

运行包包含 43 个文件。此处提供原始运行 ZIP，保留运行文件、许可及来源声明。

- [技能说明](skills/researchflow-cfd/SKILL.md)
- [来源与改写记录](skills/researchflow-cfd/NOTICE.md)
- [上游许可](THIRD_PARTY_NOTICES.md)

本仓库按历史快照补录版本，提交日期代表整理时间。历史版本可能包含已修复的数值或文档编辑问题。请使用合成数据或副本复现。
