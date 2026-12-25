# ResearchFlow CFD · 1.0.0

**正式版　首个正式版**

这是一个历史快照。用于实际研究时，请先查看[当前正式版](https://github.com/momoffice/researchflow-cfd/releases/latest)和[已知边界](https://github.com/momoffice/researchflow-cfd/blob/main/docs/verification.md)。

## 本版能做什么

将证据记录、题录核对、CFD 数值验证、Origin 数据回读与 Word 检查整合为一套本地技能。

统一运行入口和自检，附带可复跑的合成测试。命令输出明确区分流程检查与科学判断。

## 后续变化

1.1 增强时序分析、分组图回读及改稿保护，尤其关注数值保留而物理含义变化的情况。

## 查看与运行

[下载本版运行包](https://github.com/momoffice/researchflow-cfd/releases/download/v1.0.0/researchflow-cfd-1.0.0.zip) · [版本说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.0.0) · [完整演进路线](https://github.com/momoffice/researchflow-cfd/blob/main/CHANGELOG.md)

在本标签源码根目录用 Python 3.11+ 执行下列命令。

```sh
python -IB -X utf8 skills/researchflow-cfd/scripts/rfcheck.py doctor
```

运行包包含 40 个文件。此处提供原始运行 ZIP，保留运行文件、许可及来源声明。

- [技能说明](skills/researchflow-cfd/SKILL.md)
- [来源与改写记录](skills/researchflow-cfd/NOTICE.md)
- [上游许可](THIRD_PARTY_NOTICES.md)

本仓库按历史快照补录版本，提交日期代表整理时间。历史版本可能包含已修复的数值或文档编辑问题。请使用合成数据或副本复现。
