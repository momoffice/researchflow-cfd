# ResearchFlow CFD · 1.1.0

**正式版　信号分析与 Word 安全另存**

这是一个历史快照。用于实际研究时，请先查看[当前正式版](https://github.com/momoffice/researchflow-cfd/releases/latest)和[已知边界](https://github.com/momoffice/researchflow-cfd/blob/main/docs/verification.md)。

## 本版能做什么

支持非 2 的幂长度频谱、PSD、Welch 及单精度累计时间轴的核查，强化 Origin 分组回读。

在修改计划中检查物理假设、Unicode 复合单位和引文归属。正式发布沿用 R3 原包。

## 后续变化

1.2.0 将审稿意见与原文证据关联，加入正交表检查与多处引文定位。

## 查看与运行

[下载本版运行包](https://github.com/momoffice/researchflow-cfd/releases/download/v1.1.0/researchflow-cfd-1.1.0.zip) · [版本说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.1.0) · [完整演进路线](https://github.com/momoffice/researchflow-cfd/blob/main/CHANGELOG.md)

在本标签源码根目录用 Python 3.11+ 执行下列命令。

```sh
python -IB -X utf8 skills/researchflow-cfd/scripts/rfcheck.py doctor
```

运行包包含 40 个文件。此版直接采用通过验收的 R3 运行包。部分随包文字保留候选阶段的表述。

- [技能说明](skills/researchflow-cfd/SKILL.md)
- [来源与改写记录](skills/researchflow-cfd/NOTICE.md)
- [上游许可](THIRD_PARTY_NOTICES.md)

本仓库按历史快照补录版本，提交日期代表整理时间。历史版本可能包含已修复的数值或文档编辑问题。请使用合成数据或副本复现。
