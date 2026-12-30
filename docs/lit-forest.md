# LitForest

[返回首页](../README.md)

LitForest 分三个阶段，可以依次进行，也可以只做其中一个。

| 阶段 | 做什么 | 你会得到 |
|---|---|---|
| Root | 按主题检索，再沿引用关系向前、向后追踪 | 可筛选的文献地图 `map.html` |
| Branch | 按十二个环节精读你选定的论文，与你的研究逐项比较 | 逐篇笔记和贡献对照图 `claim-map.html` |
| Graft | 对照稿件逐段讨论引用 | 中英文对照的修改建议 `citation-insertion-map.html` |

Root 结束后会先给出建议精读的名单，等你确认才进入 Branch。确认措辞和写入稿件也要分别征得你同意。

## 依赖

### 必需

| 依赖 | 要求 | 用来做什么 |
|---|---|---|
| Agent | Claude Code、Codex 等，能读写文件、运行命令 | 执行整个流程，精读和讨论都由它完成 |
| Python | 3.9 或更新，只用标准库，不用 `pip install` | 检索、追踪引用、检查数据、生成 HTML 报告 |
| 浏览器 | 近两年的 Chrome、Edge、Firefox 或 Safari | 打开生成的报告，报告离线可看 |
| 网络 | 能访问 `api.semanticscholar.org` 和 `api.openalex.org` | 只在检索和追踪引用时需要，不用注册账号 |

### 各阶段需要什么

| 阶段 | 联网 | 你要准备的材料 |
|---|---|---|
| Root | 需要。没有网络时只能整理本地已有的文献 | 研究主题、论文 DOI 或现有稿件 |
| Branch | 论文已在本地就不需要 | 论文全文，优先 PDF，也可以是文本、Markdown 或 LaTeX 源码 |
| Graft | 不需要，除非要补查文献 | 稿件的真实段落，有 `.bib` 时一并提供 |

本仓库不带 PDF 解析工具，PDF 由 Agent 自己读取。你的 Agent 读不了 PDF 时，请提供文本或 LaTeX 源码。

### 可选

| 依赖 | 什么时候需要 | 没有会怎样 |
|---|---|---|
| [API 密钥](#api-密钥) | 经常被限流，或一篇论文的引用超过 10,000 条 | 仍可使用，可能要重试或取不全 |
| LaTeX 发行版，如 TeX Live 或 MiKTeX | 想在 Graft 改稿后编译检查 | 仍可给出修改建议，Agent 会注明没有编译 |
| `latexdiff` | 想生成标出改动的 PDF | 改看 HTML 里的中英文对照 |
| Python 3.10+ 和 `mcp` 包（1.10 以上、2.0 以下） | 想把引文追踪注册为 MCP 服务，见[可选配置](../skills/lit-forest/docs/mcp.md) | 直接用脚本，功能相同 |

不需要 Zotero，也不需要安装其他 skill。

### 检查环境

```sh
python3 --version
python3 .claude/skills/lit-forest/scripts/search.py --query "benign overfitting" --limit 5
```

第二条命令会联网检索，`preview` 里列出论文题名就说明可以用了。它会在当前目录生成 `candidates.json`，看完可以删掉。某个来源显示 `HTTP 429` 表示暂时被限流，过一会儿再试。

在装了 skill 的论文项目根目录运行。装在全局时，在 `.claude` 前面加上 `~/`。其他 Agent 把 `.claude` 换成 `.agents`，Windows 把 `python3` 换成 `py -3`。

## 常见用法

```text
使用 lit-forest，从“良性过拟合”开始，先建文献地图，等我确认后再精读。
使用 lit-forest，以这篇论文为起点，找出它引用了谁、后来又被谁引用。
使用 lit-forest，检查我的引言漏引了哪些相关工作，先讨论，不改稿。
```

### 一次精读多篇

少量短文默认在当前会话里连续读。长文较多时，可以让 Agent 分给多个子代理，每个只读一篇。这样能给当前会话留出空间，但总用量可能增加，需要你明确同意，默认最多同时读三篇。

```text
使用 lit-forest，精读名单中的三篇。可以分给子代理，最多同时读两篇。完成 Branch 后停下。
```

首次精读以 PDF 为主，需要核对公式或表格时再查文本或 LaTeX 源码。没有关键原文时，会列出需要你补充的文件。

### 换个会话继续讨论

笔记和地图都保存在你的项目里。新会话只要给出目录和问题就能继续。

```text
使用 lit-forest，从 research/run1 的 Branch 结果继续，只讨论第二条主张的假设。新结论单独保存，不改原稿。
```

## 直接运行检索

检索脚本也可以单独使用。在仓库根目录运行，Windows 把 `python3` 换成 `py -3`。

```sh
python3 skills/lit-forest/scripts/search.py --query "benign overfitting linear regression" --limit 10 --output research/run1/candidates.json
python3 skills/lit-forest/scripts/citation_tree.py 10.1109/jsait.2020.2984716 --direction citations --output research/run1/forward.json
python3 skills/lit-forest/scripts/citation_tree.py 10.1109/jsait.2020.2984716 --direction references --output research/run1/backward.json
```

- `search.py` 默认同时查询 Semantic Scholar 和 OpenAlex，`--limit` 是每个来源的上限。DOI 相同的结果会合并，题名相同但未能按 DOI 合并的会标出来，由你核对。
- `citation_tree.py` 默认先查 Semantic Scholar，失败或结果不完整时改用 OpenAlex。`citations` 查谁引用了它，`references` 查它引用了谁。
- 可以用 `--source s2` 或 `--source openalex` 指定来源。两个来源收录的引用可能相差很大，重要的种子论文建议各查一次。
- 输出文件已存在时会停止，不会覆盖。

## API 密钥

没有密钥也能使用，但可能被限流。没有 OpenAlex 密钥时，同一网络每天共用一份免费额度，一篇论文最多能取 10,000 条引用记录。取不全时，结果里会有警告。

需要时可设置以下环境变量，不要把密钥写进仓库。

| 环境变量 | 申请地址 |
|---|---|
| `SEMANTIC_SCHOLAR_API_KEY` | [Semantic Scholar API](https://www.semanticscholar.org/product/api) |
| `OPENALEX_API_KEY` | [OpenAlex 说明](https://help.openalex.org/api/authentication/) |

## 局限

- 学术数据库收录不全，没有搜到不代表不存在。请查看结果里的 `warnings` 和截断信息。
- 引用关系只说明一篇引用了另一篇，不说明结论被继承或证实。
- 精读笔记由模型生成，关键结论、公式和图中读出的数值要对照原文核对。

## 可选的其他 skill

下面这些不随本仓库安装，LitForest 也不依赖它们。

- 找文献和核对书目：[real-literature-trace](https://github.com/LigphiDonk/academic-skills/blob/main/real-literature-trace/SKILL.md)、[paper-researcher](https://github.com/franklee16/academic-research-skills/blob/master/lit-review/paper-researcher/SKILL.md)、[citation-management](https://github.com/K-Dense-AI/claude-scientific-skills/blob/main/skills/citation-management/SKILL.md)
- 阅读和审稿：[peer-review](https://github.com/franklee16/academic-research-skills/blob/master/review-revise/peer-review/SKILL.md)、[agentero-cli](https://github.com/poco-ai/Agentero/blob/main/templates/vault/.agents/skills/agentero-cli/SKILL.md)、[paper-reader](https://github.com/poco-ai/Agentero/blob/main/templates/vault/.agents/skills/paper-reader/SKILL.md)
- 写作：[academic-introduction-polisher](https://github.com/GuangyaoYin/skills/blob/main/skills/academic-introduction-polisher/SKILL.md)、[anti-defensive-writing](https://github.com/Kiterlin/anti-defensive-writing/blob/main/skill/anti-defensive-writing/SKILL.md)
