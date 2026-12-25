# 版本演进

[返回首页](README.md) · [安装与升级](docs/install.md) · [全部 Releases](https://github.com/momoffice/researchflow-cfd/releases)

## 正式版升级路线

| 起点 | 建议 | 升级理由 |
|---|---|---|
| 首次使用 | 直接安装 1.2.1 | 获得当前单位、工况和 Word 安全检查 |
| 1.0.0 | 备份后直接换为 1.2.1 | 加入更完整的频谱分析、Origin 分组回读和文档保护 |
| 1.1.0 | 检查 PDF 文字层和试验表列，再升级 | 新增验证范围、正交表和量值角色检查 |
| 1.2.0 | 复跑已有单位表和修改计划 | 细化幂次、区间、数值归属和误差空列处理 |
| 开发、验证或候选版 | 换用正式运行目录 | 调试或验收快照只用于追溯 |

## 如何阅读标签

GitHub 的日期是本次整理和发布的时间。下表按功能演进排列，每个版本的链接都提供独立的运行包及 SHA-256。开发版和验证分支从源码提取运行目录重封装，其他版本保留原始运行 ZIP。

- 1.1.0 的 r1、r2、r3 记录验收轮次，程序自报版本均为 1.1.0。R2 与 R1 的运行包相同，R3 与随后正式版的运行包相同。
- `1.2.0+validation.1` 属于独立实验分支，1.2.1-rc1 直接基于 1.2.0 正式版。升级不需要经过实验或候选版本。
- 1.2.1-rc4 到 1.2.1 仅有两处运行文件版本号变化。保留了上游来源声明中的历史措辞。

## 全部版本

| 标签 | 类型 | 本版功能 | 下一步 |
|---|---|---|---|
| [1.2.1](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.1) | 正式版 | **单位换算、数值归属与 Word 保护**。从 1.2.0 升级后，可更准确地检查 SI 单位、独立幂次、测点绑定、区间端点、变化量与终值。 | 后续可改进带引文的纯语法调整、嵌套范围和多测点歧义提示。尚未确定下一版本号、范围或日期。 |
| [1.2.1-rc4](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.1-rc4) | 候选版 | **英文 as、赋值区间与目的从句**。区分英文行文中的 as 与需保护的单位形式，让等号后的紧凑 – 和 — 与波浪号范围一致。 | 1.2.1 正式版仅切换版本标识并重新打包，保留运行逻辑和全部公开断言。 |
| [1.2.1-rc3](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.1-rc3) | 候选版 | **小量纲与区间表达**。扩展微小长度、质量、能量、功率、时间与电子伏特单位，降低小写单位被当成普通数字的风险。 | rc4 处理英文 as、赋值后的长短连接号，以及目的短语与主句语法同时修订的场景。 |
| [1.2.1-rc2](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.1-rc2) | 候选版 | **工况换序与句法检查**。区分完整符号绑定后的换序与无标签乱序，减少独立修饰语调序、同源修饰语去重带来的误报。 | rc3 补充微小量纲及疑似短单位保护，兼顾波浪号区间和目的短语。 |
| [1.2.1-rc1](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.1-rc1) | 候选版 | **单位、幂次与量值归属**。补充 SI 词头、独立幂次和乘积幂的识别，检查测点和数值是否仍成对。 | rc2 改进固定边界条件、同源去重、维度标签和变化量语法。 |
| [1.2.0+validation.1](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.0%2Bvalidation.1) | 验证分支 | **中文量值语境实验**。在 1.2.0 上试验中文量值角色、空间次序、变量名和微体积单位的提示。 | 请沿正式主线升级到 1.2.1，避免把本分支当作必要的中间版本。 |
| [1.2.0](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.0) | 正式版 | **证据定位与正交试验**。增加正交表编号、水平组合与极差复核，并强化工况与物理量的语境对照。 | 1.2.1 主线从本版出发，补足单位、幂次、量值归属和润色拒写边界。旁支 validation.1 单列。 |
| [1.1.0](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.1.0) | 正式版 | **信号分析与 Word 安全另存**。支持非 2 的幂长度频谱、PSD、Welch 及单精度累计时间轴的核查，强化 Origin 分组回读。 | 1.2.0 将审稿意见与原文证据关联，加入正交表检查与多处引文定位。 |
| [1.1.0-r3](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.1.0-r3) | 1.1 候选 | **物理含义与引文保护**。改进 Unicode 复合单位的识别，检查润色是否翻转物理假设或改变因果施受关系。 | 1.1.0 正式版沿用这份获批运行包，没有额外改动运行逻辑。 |
| [1.1.0-r2](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.1.0-r2) | 1.1 候选 | **Fluent 导出复验**。在原候选上补充对指定 Fluent 导出格式的检查记录。 | R3 收紧物理假设、复合单位和引文附近的改写检查。 |
| [1.1.0-r1](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.1.0-r1) | 1.1 候选 | **数值与文档核查扩展**。加强三级网格分析、单精度时间轴和非 2 的幂长度信号处理。 | R2 补充 Fluent 导出格式的实机复验，运行包保持不变。 |
| [1.0.0](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.0.0) | 正式版 | **首个正式版**。将证据记录、题录核对、CFD 数值验证、Origin 数据回读与 Word 检查整合为一套本地技能。 | 1.1 增强时序分析、分组图回读及改稿保护，尤其关注数值保留而物理含义变化的情况。 |
| [0.4.0-dev.1](https://github.com/momoffice/researchflow-cfd/releases/tag/v0.4.0-dev.1) | 开发快照 | **Word 文档保护**。加入 DOCX 结构、引文与公式检查，支持核对原稿和修改副本。 | 1.0 整合开发阶段的工作流，提供首个正式运行包和公开测试。 |
| [0.3.0-dev.1](https://github.com/momoffice/researchflow-cfd/releases/tag/v0.3.0-dev.1) | 开发快照 | **网格、时间步与信号**。给监测数据增加网格和时间步敏感性检查，把工况是否可比放在计算之前。 | 0.4 将检查范围扩展到 Word 文稿内的公式、引文和修改计划。 |
| [0.2.0-dev.1](https://github.com/momoffice/researchflow-cfd/releases/tag/v0.2.0-dev.1) | 开发快照 | **本地核查命令**。引入 rfcheck.py，集中提供环境自检、题录和数值检查。 | 0.3 开始直接核查 CFD 网格、时间步和时序数据。 |
| [0.1.0-dev.1](https://github.com/momoffice/researchflow-cfd/releases/tag/v0.1.0-dev.1) | 开发快照 | **证据记录与论文工作流**。用一个显式入口组织文献、算例、数值验证、图表、写作和返修。 | 0.2 把题录查重、数值对照和图表回读接入命令行。 |

## 每版细节

### 1.2.1 · 单位换算、数值归属与 Word 保护

区分合法的句式整理与主张改变。新增审稿锚点摘要、Word 段落风险计数和正交表列角色。相对 rc4 仅两个运行文件替换版本号，22 个测试模块未变。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.1) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1/researchflow-cfd-1.2.1.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1/SHA256SUMS.txt) · [对照 1.2.1-rc4](https://github.com/momoffice/researchflow-cfd/compare/v1.2.1-rc4...v1.2.1)

### 1.2.1-rc4 · 英文 as、赋值区间与目的从句

收窄句首目的短语的检查范围，允许主句同时修正主谓一致，继续拦截目的对象替换与真实因果反转。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.1-rc4) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1-rc4/researchflow-cfd-1.2.1-rc4.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1-rc4/SHA256SUMS.txt) · [对照 1.2.1-rc3](https://github.com/momoffice/researchflow-cfd/compare/v1.2.1-rc3...v1.2.1-rc4)

### 1.2.1-rc3 · 小量纲与区间表达

处理三种波浪号区间，保留前置近似和减法，允许部分句首目的短语压缩。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.1-rc3) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1-rc3/researchflow-cfd-1.2.1-rc3.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1-rc3/SHA256SUMS.txt) · [对照 1.2.1-rc2](https://github.com/momoffice/researchflow-cfd/compare/v1.2.1-rc2...v1.2.1-rc3)

### 1.2.1-rc2 · 工况换序与句法检查

识别 2D 与 3D 的互换、主动句中 by 与 to 的变化角色，并修正小数区间右端点的识别。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.1-rc2) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1-rc2/researchflow-cfd-1.2.1-rc2.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1-rc2/SHA256SUMS.txt) · [对照 1.2.1-rc1](https://github.com/momoffice/researchflow-cfd/compare/v1.2.1-rc1...v1.2.1-rc2)

### 1.2.1-rc1 · 单位、幂次与量值归属

增加 Word 段落风险计数、审稿锚点摘要，以及正交表多响应列和误差空列的显式处理。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.1-rc1) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1-rc1/researchflow-cfd-1.2.1-rc1.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1-rc1/SHA256SUMS.txt) · [对照 1.2.0](https://github.com/momoffice/researchflow-cfd/compare/v1.2.0...v1.2.1-rc1)

### 1.2.0+validation.1 · 中文量值语境实验

仅用于回顾筛查策略。此快照与正式版分开，后续 1.2.1 候选从 1.2.0 正式版建立。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.0%2Bvalidation.1) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.0%2Bvalidation.1/researchflow-cfd-1.2.0-validation.1.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.0%2Bvalidation.1/SHA256SUMS.txt) · [对照 1.2.0](https://github.com/momoffice/researchflow-cfd/compare/v1.2.0...v1.2.0%2Bvalidation.1)

### 1.2.0 · 证据定位与正交试验

可按指定页核对 PDF 文字层引文，比较验证覆盖的范围和论文声明的范围。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.2.0) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.0/researchflow-cfd-1.2.0.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.0/SHA256SUMS.txt) · [对照 1.1.0](https://github.com/momoffice/researchflow-cfd/compare/v1.1.0...v1.2.0)

### 1.1.0 · 信号分析与 Word 安全另存

在修改计划中检查物理假设、Unicode 复合单位和引文归属。正式发布沿用 R3 原包。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.1.0) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v1.1.0/researchflow-cfd-1.1.0.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v1.1.0/SHA256SUMS.txt) · [对照 1.1.0-r3](https://github.com/momoffice/researchflow-cfd/compare/v1.1.0-r3...v1.1.0)

### 1.1.0-r3 · 物理含义与引文保护

对带 EndNote 域的正文，区分合法主被动转换和实际论断变化。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.1.0-r3) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v1.1.0-r3/researchflow-cfd-1.1.0-r3.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v1.1.0-r3/SHA256SUMS.txt) · [对照 1.1.0-r2](https://github.com/momoffice/researchflow-cfd/compare/v1.1.0-r2...v1.1.0-r3)

### 1.1.0-r2 · Fluent 导出复验

R2 是验收轮次。它与 R1 的运行 ZIP 逐字节一致，不能据此推及任意格式或求解器版本。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.1.0-r2) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v1.1.0-r2/researchflow-cfd-1.1.0-r2.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v1.1.0-r2/SHA256SUMS.txt) · [对照 1.1.0-r1](https://github.com/momoffice/researchflow-cfd/compare/v1.1.0-r1...v1.1.0-r2)

### 1.1.0-r1 · 数值与文档核查扩展

改进 Origin 分组核查与 Word 保护。此为 1.1.0 首次候选归档，r1 是本仓库用于区分轮次的标签。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.1.0-r1) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v1.1.0-r1/researchflow-cfd-1.1.0-r1.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v1.1.0-r1/SHA256SUMS.txt) · [对照 1.0.0](https://github.com/momoffice/researchflow-cfd/compare/v1.0.0...v1.1.0-r1)

### 1.0.0 · 首个正式版

统一运行入口和自检，附带可复跑的合成测试。命令输出明确区分流程检查与科学判断。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v1.0.0) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v1.0.0/researchflow-cfd-1.0.0.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v1.0.0/SHA256SUMS.txt) · [对照 0.4.0-dev.1](https://github.com/momoffice/researchflow-cfd/compare/v0.4.0-dev.1...v1.0.0)

### 0.4.0-dev.1 · Word 文档保护

引入英文修改计划和页面检查工具，分开处理文本变更与版面复核。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v0.4.0-dev.1) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v0.4.0-dev.1/researchflow-cfd-0.4.0-dev.1.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v0.4.0-dev.1/SHA256SUMS.txt) · [对照 0.3.0-dev.1](https://github.com/momoffice/researchflow-cfd/compare/v0.3.0-dev.1...v0.4.0-dev.1)

### 0.3.0-dev.1 · 网格、时间步与信号

增加采样时标、RMS 和频谱分析，帮助发现采样设置与目标频段不一致的情况。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v0.3.0-dev.1) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v0.3.0-dev.1/researchflow-cfd-0.3.0-dev.1.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v0.3.0-dev.1/SHA256SUMS.txt) · [对照 0.2.0-dev.1](https://github.com/momoffice/researchflow-cfd/compare/v0.2.0-dev.1...v0.3.0-dev.1)

### 0.2.0-dev.1 · 本地核查命令

加入期刊台账、采集计划、审稿材料与图表记录的检查入口，输出机器可读的结果。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v0.2.0-dev.1) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v0.2.0-dev.1/researchflow-cfd-0.2.0-dev.1.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v0.2.0-dev.1/SHA256SUMS.txt) · [对照 0.1.0-dev.1](https://github.com/momoffice/researchflow-cfd/compare/v0.1.0-dev.1...v0.2.0-dev.1)

### 0.1.0-dev.1 · 证据记录与论文工作流

增加共享证据记录及 check_record.py，核对字段和引用文件的完整性。此版尚无 rfcheck.py。

[发行说明](https://github.com/momoffice/researchflow-cfd/releases/tag/v0.1.0-dev.1) · [下载 ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v0.1.0-dev.1/researchflow-cfd-0.1.0-dev.1.zip) · [校验值](https://github.com/momoffice/researchflow-cfd/releases/download/v0.1.0-dev.1/SHA256SUMS.txt)
