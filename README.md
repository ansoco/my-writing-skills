# My Writing Skills

两个给 Claude Code、Codex 等 Agent 使用的论文 skill。
一个帮你找文献、读文献，一个帮你逐段修改英文论文。可以一起用，也可以只装一个。

| | [LitForest](#litforest) | [Polish Viewer](#polish-viewer) |
|---|---|---|
| 什么时候用 | 找相关工作、明确贡献、补引用 | 逐段润色英文论文 |
| 你提供 | 研究主题、一篇论文或现有稿件 | LaTeX 稿件 |
| 你得到 | 文献地图、精读笔记和补引建议 | 本地审阅页面，对照原文、修订稿和中文意思 |
| 需要什么 | Python 3.9+、浏览器，检索时联网 | Python 3.9+、浏览器 |

## Quick Start

先确认电脑上有 Python 3.9 或更新的版本，不需要再装其他 Python 包。然后从下面三种方式里选一种，结果相同。

| Agent | 技能目录 |
|---|---|
| Claude Code | `~/.claude/skills/` |
| Other Agents | `~/.agents/skills/` |

表中的 `~` 可以是下面两个位置之一，默认装在项目里：

- **项目目录**：你的论文项目文件夹，只在这个项目里可用。
- **全局**：你的用户文件夹，所有项目都可用。

### 方式一：让 Agent 安装

把下面这段话发给 Claude Code、Codex 或其他能联网和运行命令的 Agent：

```text
请帮我安装 https://github.com/ansoco/my-writing-skills 里的两个 skill。
1. 先问我装在当前项目还是全局，我没有特别说明就装在当前项目。然后下载仓库，把 skills/lit-forest 和 skills/polish-viewer 整个复制到对应的技能目录。Claude Code 是 .claude/skills/，其他 Agent 是 .agents/skills/，前面加上项目文件夹或用户文件夹的路径。仓库下载到项目外的临时文件夹。
2. 如果已有同名文件夹，先问我，不要直接覆盖。
3. 确认 Python 不低于 3.9，再用 --help 运行 lit-forest/scripts/search.py 和 polish-viewer/tools/review_page.py，检查能否启动。
4. 告诉我装在哪里、检查结果，以及是否需要新开会话。
```

### 方式二：手动命令

先把 `TARGET` 改成你的论文项目文件夹。想装到全局，就用注释里的那一行。下面以 Claude Code 为例，其他 Agent 把 `.claude` 换成 `.agents`。

macOS 或 Linux：

```sh
git clone https://github.com/ansoco/my-writing-skills.git
cd my-writing-skills
TARGET="/path/to/your-paper"
# TARGET="$HOME"    # 装到全局
mkdir -p "$TARGET/.claude/skills"
cp -R skills/lit-forest skills/polish-viewer "$TARGET/.claude/skills/"
```

Windows PowerShell：

```powershell
git clone https://github.com/ansoco/my-writing-skills.git
cd my-writing-skills
$TARGET = "C:\path\to\your-paper"
# $TARGET = $HOME    # 装到全局
New-Item -ItemType Directory -Force "$TARGET\.claude\skills" | Out-Null
Copy-Item -Recurse -Force skills\lit-forest, skills\polish-viewer "$TARGET\.claude\skills"
```

在同一个终端里检查能否运行，两条命令都打印出用法说明就可以了。Windows 把 `python3` 换成 `py -3`。

```sh
python3 "$TARGET/.claude/skills/lit-forest/scripts/search.py" --help
python3 "$TARGET/.claude/skills/polish-viewer/tools/review_page.py" --help
```

LitForest 的检索脚本也可以脱离 Agent 单独使用，见[直接运行检索](docs/lit-forest.md#直接运行检索)。

### 方式三：手动操作

1. 在本仓库的 GitHub 页面点 **Code → Download ZIP**，下载后解压。
2. 打开你的论文项目文件夹，进入 `.claude/skills` 或 `.agents/skills`，没有就新建。想装到全局，就改为打开用户文件夹。
   - macOS：在访达里按 `Command + Shift + .` 显示以点开头的文件夹。访达不方便新建这类文件夹，没有时先在终端进入项目文件夹，运行 `mkdir -p .claude/skills` 或 `mkdir -p .agents/skills`。
   - Windows：用户文件夹可以在资源管理器的地址栏输入 `%USERPROFILE%` 打开。
3. 把解压后 `skills/` 里的 `lit-forest` 和 `polish-viewer` 两个文件夹整个复制进去，不要改名。
4. 在这个论文项目里新开一个会话，发送[第一句话](#装好后的第一句话)。

### 装好后的第一句话

```text
使用 lit-forest，从“良性过拟合”开始，建文献地图。
```

```text
使用 polish-viewer，审阅 paper 里的引言第一段，先讨论，不写入。
```

也可以直接点名：Claude Code 输入 `/lit-forest` 或 `/polish-viewer`，Codex 输入 `$lit-forest` 或 `$polish-viewer`。没有出现时，重新打开 Agent。

更新时先移走旧的同名文件夹，再复制新的。

## LitForest

*From a seed paper to a forest of research.*

![LitForest 文献地图，用公开论文制作的示例](docs/images/lit-forest.png)

从一个主题或一篇论文出发，沿引用关系找到相关工作，精读你选定的论文，再对照稿件讨论该引什么、引在哪里。
精读和改稿之前都会先征得你同意。

[LitForest 详细说明](docs/lit-forest.md) · [依赖](docs/lit-forest.md#依赖)

## Polish Viewer

![Polish Viewer 审阅页面，示例文字为自拟](docs/images/polish-viewer.png)

在本地 HTML 页面里逐段查看改了什么、为什么改，以及修改前后的中文意思，可以直接写意见或接受。
页面只记录你的决定，写入稿件前 Agent 会再问你一次。

[Polish Viewer 详细说明](docs/polish-viewer.md) · [依赖](docs/polish-viewer.md#依赖)

## 隐私

- LitForest 的检索脚本只向 Semantic Scholar 和 OpenAlex 发送检索词和文献标识符。
- Polish Viewer 的页面只在本机打开，讨论记录也只存在本机。
- Agent 读到的论文和稿件，按你所用 Agent 的数据规则处理。

## 许可证

[MIT](LICENSE)
