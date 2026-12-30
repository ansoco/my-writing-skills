---
name: polish-viewer
description: 在本地审阅页面上和用户逐段润色英文论文；用户说“继续”处理页面意见时也用。
---

# 逐段润色

以本 SKILL.md 所在目录为 S，在论文项目根目录运行 `python3 "$S/tools/review_page.py" <命令> COPY`，下面省略前缀。`COPY` 是放 `.tex` 的稿件文件夹，原稿或副本都可以，多轮共用一个。项目有改稿约定就按约定，没有就用用户指定的文件夹。宏与书目从该文件夹顶层含 `\documentclass` 的文件读取，没有也能审阅。
Windows PowerShell 用 `py -3 "$S/tools/review_page.py" <命令> COPY`，管道输入前设置 `$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)`。移动或删除稿件文件夹前先 stop 并结束 wait。
工具只记录讨论，不写 `.tex`。用户点“接受”后，先问再写入，并说明会改哪个文件。直接审阅原稿时，要讲明改的是原稿。

公式默认可按源码审阅。需要排版时，将 [KaTeX 官方发布页](https://github.com/KaTeX/KaTeX/releases/latest) 的预编译 `katex.zip` 解压到 `tools/review_page_assets/`，确认 `katex/katex.js`、`katex/katex.css` 和 `katex/fonts/` 在同一层级。

## 流程

1. **加段落**：`add COPY --file intro.tex --lines 3-5 --title "引言第 1 段"`，正文从标准输入给。行号不含前后空行，很长的段落拆开加。

```
=== original_chinese ===
原文的中文语义
=== english ===
英文修订稿，每句一行，保留 LaTeX 源码
=== chinese ===
修订稿的中文语义，每行对应一行英文，公式和引用照抄源码，不补充英文没说的内容
=== reason ===
修改理由，用中文
```

2. **打开**：`start COPY`，把打印的地址告诉用户。
3. **等意见**：后台运行 `wait COPY`，超时设 2 小时。它结束时会打印意见和下一步命令，照做。用户直接改了英文时，按打印的命令补上中文。如果后台命令结束时你收不到通知，请用户发完意见后回终端说“继续”。
4. **回复**：`reply COPY p1 --answers m1`，标准输入给 `=== reply ===`（改了什么，或为什么不改）；改了英文再加 `english`、`chinese`、`reason` 三项全文。
   - 只做意见要求的改动。用户只改了中文时，对英文做最小改动。
   - 意见不清楚或会改变论断时，只写 `reply` 提问，不硬改。
   - 列为“已接受”的句子原样照抄。
   - 命令报告的公式、引用或数字差异若不是用户要求的，立刻再回复一版改正。
5. 回到第 3 步。

用户说“继续”：先 `start`（已开着也没关系），再从第 3 步开始，没回复的意见会重新给出。

## 其他命令

- `show COPY p1`：看一段的最新文字。`status COPY`：看全部进度。`stop COPY`：关闭页面，记录保留。
- `update-original COPY p1 --lines A-B`：`.tex` 里的原文变了时用，输入同 `add`，以现在的原文为基础重写。
