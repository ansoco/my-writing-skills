# Polish Viewer

[返回首页](../README.md)

Polish Viewer 在本机打开一个审阅页面，让你和 Agent 逐段讨论英文论文的修改。

## 依赖

### 必需

| 依赖 | 要求 | 用来做什么 |
|---|---|---|
| Agent | Claude Code、Codex 等，能读写文件、运行命令 | 写修订稿和中文，回复你的意见 |
| Python | 3.9 或更新，只用标准库，不用 `pip install` | 在本机打开页面，保存讨论，检查公式和引用 |
| 浏览器 | 近两年的 Chrome、Edge、Firefox 或 Safari | 显示审阅页面 |
| 稿件 | UTF-8 编码的 `.tex` 文件 | 审阅的对象 |

页面和 Agent 要在同一台电脑上运行。页面默认使用本机的 8765 端口，被占用时会自动往后找，不需要你设置。

页面本身不联网，也不需要 API 密钥。Agent 是否联网由它自己决定。

### 可选

| 依赖 | 什么时候需要 | 没有会怎样 |
|---|---|---|
| [KaTeX](#公式显示) | 想在页面上看排版后的公式 | 显示 LaTeX 源码，不影响审阅 |
| 含 `\documentclass` 的主文件，以及 `.bib` | 想让页面认出自定义命令，并把引用显示成作者和年份 | 只显示源码里的写法 |
| LaTeX 发行版，如 TeX Live 或 MiKTeX | 改完后想编译 PDF | 审阅不受影响，页面不编译稿件 |

不需要 Node.js、Git 或数据库。

### 系统支持

| 系统 | 情况 |
|---|---|
| macOS | 已在真机上测试 |
| Linux | 还没有测试 |
| Windows | 不需要 WSL，只通过了模拟测试，还没有在真机上验证 |

### 检查环境

```sh
python3 --version
python3 .claude/skills/polish-viewer/tools/review_page.py --help
```

第二条命令打印出用法说明就可以了。

在装了 skill 的论文项目根目录运行。装在全局时，在 `.claude` 前面加上 `~/`。其他 Agent 把 `.claude` 换成 `.agents`，Windows 把 `python3` 换成 `py -3`。

## 使用流程

1. 选好稿件文件夹，里面有要审阅的 `.tex` 即可，文件名和目录结构不限。可以直接用原稿，想保留原稿就先复制一份。
2. 让 Agent 开始审阅：

   ```text
   使用 polish-viewer，审阅 paper/ 里的引言第一段，先讨论，不写入。
   ```

3. 打开 Agent 给出的本机地址。你可以对照原文、修订稿和中文意思，查看修改理由。
4. 写下意见并发送，或直接修改英文、中文。Agent 会回复，并给出新的一版。
5. 满意后点“接受”。这只是记录决定，Agent 写入 `.tex` 前会再问你一次。

页面会检查公式、引用、标签、交叉引用和数字在修改前后是否一致。讨论记录保存在稿件文件夹的 `.polish/` 里，关闭页面后仍会保留，也不会被提交到 Git。

如果发送意见后 Agent 没有反应，回到终端对它说“继续”。

## 中文意思

页面上的中文由 Agent 写。你直接改了英文后，要等 Agent 更新中文，在那之前显示的是上一版的中文。

## Windows

一般由 Agent 运行命令。需要自己打开已有的审阅页面时，在论文项目根目录打开 PowerShell，按实际安装位置修改 `$viewer`，装在全局时在前面加上 `$HOME\`：

```powershell
$viewer = ".claude\skills\polish-viewer\tools\review_page.py"
$copy = "paper"
$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
py -3 "$viewer" start "$copy"
```

结束后运行：

```powershell
py -3 "$viewer" stop "$copy"
```

移动或删除稿件文件夹前，请先停止页面，并结束仍在等待意见的命令，否则文件可能被占用。找不到 `py` 时改用 `python`。

## 公式显示

默认显示 LaTeX 源码，不影响审阅。想看到排版后的公式，可以安装 KaTeX：

1. 从 [KaTeX 发布页](https://github.com/KaTeX/KaTeX/releases/latest)下载 `katex.zip`，不要下载 Source code。
2. 解压后，把 `katex/` 文件夹放进已安装的 `polish-viewer/tools/review_page_assets/`。
3. 确认 `katex.js`、`katex.css` 和 `fonts/` 都直接在 `katex/` 里，然后刷新页面。
