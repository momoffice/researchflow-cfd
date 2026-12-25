# ResearchFlow CFD

**在投稿前，把论文中的数字、工况和结论逐项对回原始记录。**

[![Latest release](https://img.shields.io/github/v/release/momoffice/researchflow-cfd?label=release&color=087e73)](https://github.com/momoffice/researchflow-cfd/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.11%2B-2864b0)](#快速开始)
[![Tests](https://img.shields.io/badge/public%20tests-710%20passed-087e73)](docs/verification.md)
[![Language](https://img.shields.io/badge/docs-English-45546b)](README.en.md)

[下载 1.2.1 运行包](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1/researchflow-cfd-1.2.1.zip) · [安装与升级](docs/install.md) · [五个可运行示例](examples/README.md) · [版本演进](CHANGELOG.md) · [全部发布](https://github.com/momoffice/researchflow-cfd/releases)

ResearchFlow CFD 是为流体仿真与工程论文准备的中文 Agent Skill。可以在 Codex 等支持技能的客户端中显式调用，也可以直接运行 Python 命令。基础检查在本地完成，示例无需启动 Fluent、Origin 或 Word。

同样是 `15%`，把 *decreased by 15%* 改成 *decreased to 15%*，压降就从“下降了 15%”变成“降到了原值的 15%”。下面三行来自仓库内可复跑的合成示例。

| 原始表述 | 修改后 | 程序返回 | 需要核对什么 |
|---|---|---|---|
| 2 kPa | 2000 Pa | 🟢 `ok` | 换算后数值相等 |
| 2 kPa | 2 Pa | 🔴 `blocked` | 在同一工况下，压降相差 1,000 倍 |
| decreased **by** 15% | decreased **to** 15% | 🟠 `review` | 百分数没变，变化量和终值的含义变了 |

## 快速开始

**在 Agent 中使用**　下载上方 ZIP，解压后将整个 `researchflow-cfd` 文件夹放入客户端的技能目录。确保 `SKILL.md` 位于该文件夹第一层。重新加载后，在论文项目中输入下面的请求。

```text
$researchflow-cfd 请只读审查网格敏感性表和方法章节。
先逐行核对网格族、工况、监测点、保存间隔和统计窗口。
能估算 GCI 时列出假设和计算结果，证据不足时列出还缺的资料。
给出原句、对应数据行和建议修改，不改原稿。
```

**在终端试跑**　安装 Python 3.11+，从仓库根目录执行。示例仅使用标准库。

```sh
git clone https://github.com/momoffice/researchflow-cfd.git
cd researchflow-cfd
python -IB -X utf8 skills/researchflow-cfd/scripts/rfcheck.py doctor
python -IB -X utf8 examples/demo.py
```

演示会主动触发一次 `blocked` 和三次 `review`。五项结果均符合预期时，演示进程返回 0。若只下载了运行包，请用 [ZIP 目录下的命令](docs/install.md)。

## 从一张网格表开始

三套网格分别得到 108、102、100.5 Pa。仅填写单元数和结果时，工具提示还缺维度、网格族和加密方式。补齐三维系统加密声明后，示例得到下面的条件估算。

```text
p = 2.0 | fine GCI = 0.622% | grid independence: not assessed
```

为什么仍需复核？示例没有给出各级结果的不确定度上界，渐近性也需要另外验证。可以对照[原表](examples/grid.csv)和[补齐声明的表](examples/grid-family.csv)，复现两次不同的判断。

## 按任务选择入口

| 任务 | 可执行检查 | 输入与方法 |
|---|---|---|
| Fluent 算例与数值验证 | `grid`、`timestep` | [网格和时间步](skills/researchflow-cfd/references/checks/cfd.md) · [算例审查](skills/researchflow-cfd/references/05-fluent.md) |
| 监测信号 | `fft` | [保存间隔、RMS、FFT、PSD 与 Welch](skills/researchflow-cfd/references/07-signals.md) |
| 数据和正文对照 | `diff` | [数值、单位、符号绑定与文本边界](skills/researchflow-cfd/references/checks/cli.md) |
| Origin 图表 | `figure` | [从 OPJU 回读记录核对分组与数据](skills/researchflow-cfd/references/08-origin.md) |
| Word 润色 | `word`、`polish` | [检查公式、引文与域，按计划另存副本](skills/researchflow-cfd/references/checks/word.md) |
| 稿件证据与试验表 | `review`、`design` | [跨页引文、验证范围、正交试验](skills/researchflow-cfd/references/checks/review.md) |
| 题录与研究计划 | `refs`、`journal`、`plan` | [命令和输入格式](skills/researchflow-cfd/references/checks/cli.md) |

[完整技能入口](skills/researchflow-cfd/SKILL.md) 还包括文献精读、创新性讨论、论文写作、选刊和返修。

## 版本怎么选

| 正式版 | 主要能力 | 升级时最值得关注 |
|---|---|---|
| [1.2.1](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.1) | 单位、幂次、测点归属与 Word 保护 | **当前推荐**。更细致地区分等义改写和量值变化 |
| [1.2.0](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.0) | 证据定位、正交表复核 | 升级后可区分第二响应列与误差空列 |
| [1.1.0](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.1.0) | 时序分析、分组图、文稿保护 | 1.2 引入跨页验证范围和试验设计复核 |
| [1.0.0](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.0.0) | 首个正式工作流 | 后续版本强化了数值处理和 Word 写出检查 |

[逐版变化与升级路线](CHANGELOG.md) 收录 4 个正式版本和 12 个开发、验证或候选快照。预发布供追溯使用。下一版的[改进方向](docs/roadmap.md)尚未排期。

## 使用边界

- `ok` 仅表示已检查的条件未触发告警。论文的物理解释、验证充分性与科学结论仍需作者判断。
- Word 处理请先试核计划，另存后核对 `written`、实际文件、公式、引文和版面。顶层 `review` 也可能伴随合法写出。
- PDF 引文定位需要可提取的文字层和可选的 PyMuPDF。图表核查需要导出的数据与回读记录，不能凭图片补造原始测量。
- 本地脚本与 Agent 客户端的数据处理范围不同。处理未公开稿件前，请确认所用客户端的数据设置。提交问题请只提供脱敏的最小可复现样例。

[验证范围](docs/verification.md) · [贡献指南](CONTRIBUTING.md) · [来源与许可说明](THIRD_PARTY_NOTICES.md)
