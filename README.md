# ResearchFlow CFD · 0.3.0-dev.1

**开发快照　网格、时间步与信号**

这是一个历史快照。用于实际研究时，请先查看[当前正式版](https://github.com/momoffice/researchflow-cfd/releases/latest)和[已知边界](https://github.com/momoffice/researchflow-cfd/blob/main/docs/verification.md)。

## 本版能做什么

给监测数据增加网格和时间步敏感性检查，把工况是否可比放在计算之前。

增加采样时标、RMS 和频谱分析，帮助发现采样设置与目标频段不一致的情况。

## 后续变化

0.4 将检查范围扩展到 Word 文稿内的公式、引文和修改计划。

## 查看与运行

[下载本版运行包](https://github.com/momoffice/researchflow-cfd/releases/download/v0.3.0-dev.1/researchflow-cfd-0.3.0-dev.1.zip) · [版本说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v0.3.0-dev.1) · [完整演进路线](https://github.com/momoffice/researchflow-cfd/blob/main/CHANGELOG.md)

在本标签源码根目录用 Python 3.11+ 执行下列命令。

```sh
python -IB -X utf8 skills/researchflow-cfd/scripts/rfcheck.py doctor
```

运行包包含 33 个文件。本次从源码快照提取运行目录重新封装，路径和文件内容可在本标签中核对。

- [技能说明](skills/researchflow-cfd/SKILL.md)
- [来源与改写记录](skills/researchflow-cfd/NOTICE.md)
- [上游许可](THIRD_PARTY_NOTICES.md)

本仓库按历史快照补录版本，提交日期代表整理时间。历史版本可能包含已修复的数值或文档编辑问题。请使用合成数据或副本复现。
