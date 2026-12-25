# 安装、校验与升级

[首页](../README.md) · [正式版下载](https://github.com/momoffice/researchflow-cfd/releases/latest) · [历史版本](../CHANGELOG.md)

## 选择下载方式

- **只运行技能**　从 Releases 下载 `researchflow-cfd-1.2.1.zip` 和同页的 `SHA256SUMS.txt`。解压后只有一个技能目录。
- **运行示例或测试**　克隆仓库或使用 GitHub 的 Source code 下载。技能位于 `skills/researchflow-cfd/`，示例和测试位于仓库根目录的 `examples/`、`tests/`。
- 每个标签都提供对应的运行包和独立摘要。不要把 GitHub 自动生成的源码压缩包当作运行包比对。

## 从运行包安装

在 Windows PowerShell 中进入下载目录，确认当前目录没有同名的解压目标，再运行以下命令。

```powershell
$zip = 'researchflow-cfd-1.2.1.zip'
$expected = (Get-Content -LiteralPath 'SHA256SUMS.txt' -Raw).Trim()
$actual = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
if ($expected -ne "$actual  $zip") { throw '校验失败，请核对版本和文件' }
if (Test-Path -LiteralPath './rf-unpacked') { throw '请选择空目录' }
Expand-Archive -LiteralPath $zip -DestinationPath './rf-unpacked'
python -IB -X utf8 ./rf-unpacked/researchflow-cfd/scripts/rfcheck.py doctor
```

在 macOS 或 Linux 上可用 `shasum -a 256 -c SHA256SUMS.txt` 验证，解压到新目录后使用可用的 Python 3.11+ 解释器。

### Codex

项目内使用时，将解压后的 `researchflow-cfd` 整个目录放在项目的 `.agents/skills/` 下。用户级安装则使用 `~/.agents/skills/`。选择一个位置，避免多个同名副本。重新开启会话，输入 `$researchflow-cfd` 和具体任务。

### Antigravity 与其他客户端

在支持自定义技能搜索路径的客户端，将包含 `researchflow-cfd` 的父目录设为技能来源。加载后确认技能名为 `researchflow-cfd`。客户端的发现方式和调用界面可能不同，先用不含研究数据的测试项目核对是否加载。多个客户端可共用同一个技能目录。

## 检查安装

对 1.2.1 运行 `doctor` 应看到 `status="ok"`、`version="1.2.1"`、`invocation="explicit_only"` 和 `local_links=33`。这一步检查 Python 和技能文件。它不会运行 Fluent，也不会验证 Agent 已加载或 Origin 已安装。

数据和文稿放在技能目录以外。使用命令时，`--root` 指向数据根目录，输入文件用根目录内的相对路径。例如从源码仓库根目录执行下列命令。

```sh
python -IB -X utf8 skills/researchflow-cfd/scripts/rfcheck.py diff --root examples baseline.csv converted.csv
```

基础命令及演示只用 Python 标准库。PDF 文字层定位可使用本机已有的 PyMuPDF。安装包不含 Fluent、Origin、Word 或第三方 Python 依赖。

## 从旧版升级

1. 记录当前版本和技能位置，备份整个旧目录。确认没有任务正在写文件。
2. 在新目录校验运行包和 `doctor`。确认版本后再整体替换旧运行目录，保留原有的用户入口。
3. 重启会话并确认识别到新版本。用副本复测自己的表格列、时间窗和 Word 计划。
4. 如需回退，恢复已备份的完整目录并检查版本。避免把新旧脚本混入同一目录。

从 1.2.0 直接升级到 1.2.1 即可，不需要安装验证分支或候选版本。
