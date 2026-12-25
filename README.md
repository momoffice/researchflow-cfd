# ResearchFlow CFD · 0.1.0-dev.1

**开发快照　证据记录与论文工作流**

这是一个历史快照。用于实际研究时，请先查看[当前正式版](https://github.com/momoffice/researchflow-cfd/releases/latest)和[已知边界](https://github.com/momoffice/researchflow-cfd/blob/main/docs/verification.md)。

## 本版能做什么

用一个显式入口组织文献、算例、数值验证、图表、写作和返修。

增加共享证据记录及 check_record.py，核对字段和引用文件的完整性。此版尚无 rfcheck.py。

## 后续变化

0.2 把题录查重、数值对照和图表回读接入命令行。

## 查看与运行

[下载本版运行包](https://github.com/momoffice/researchflow-cfd/releases/download/v0.1.0-dev.1/researchflow-cfd-0.1.0-dev.1.zip) · [版本说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v0.1.0-dev.1) · [完整演进路线](https://github.com/momoffice/researchflow-cfd/blob/main/CHANGELOG.md)

在本标签源码根目录用 Python 3.11+ 执行下列命令。

```sh
python -IB -X utf8 skills/researchflow-cfd/scripts/check_record.py --help
```

运行包包含 19 个文件。本次从源码快照提取运行目录重新封装，路径和文件内容可在本标签中核对。

- [技能说明](skills/researchflow-cfd/SKILL.md)
- [来源与改写记录](skills/researchflow-cfd/NOTICE.md)
- [上游许可](THIRD_PARTY_NOTICES.md)

本仓库按历史快照补录版本，提交日期代表整理时间。历史版本可能包含已修复的数值或文档编辑问题。请使用合成数据或副本复现。
