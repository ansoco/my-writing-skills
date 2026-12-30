# 报告生成

只读本页与当前模式的字段说明：[A](schema-A.md)、[B](schema-B.md)、[C](schema-C.md)。使用独立版本目录 D，S 为技能根目录。保留快照，复用 UTF-8 map.json，LaTeX 反斜线在 JSON 中须转义。旧快照、演示、独立 C 可沿用旧格式。

- title、version、question 为字符串。search 为检索记录字符串数组，记录检索式、时间及范围。papers 是以引用键索引的对象。label 写作者年，title 写完整标题，topic 写分支，rank 写正整数优先次序，role 写引用目的，evidence 写证据定位，limit 写适用边界，url 写来源，status 从已引、拟新增、回引、暂缓中选择。可另存 doi、alias、版本或排除理由。待核查文献标暂缓并在 evidence 明示。不能给未核实来源编造链接，可留空字符串。
- papers[key].discovery 记录轮次、方向及种子。comparison 是比较维度到结论的字符串字典。note_url 可用公开 https，本机审阅也可用 file:/// 的 PDF 或 Markdown 笔记，分享前移除私有链接。
- 共用：history 是轮次、版本与确认范围的文字记录。resources 是名称到资源 URL 的字典。每篇论文可有 journal、sources（多个原文、页码及笔记链接）、tag（短贡献）、position（本文定位）、insertion_role（本次引用作用）、why（引用理由）和 order（C 的数字优先次序）。链接限定 https 或本机 file:/// 下的 PDF、Markdown、TeX、BibTeX。导出分享前检查 HTML 内嵌的全部数据。

默认原版，保留布局、打印与同目录页面相对路径。只有用户要求时才在独立目录加 --layout extended，并先读[扩展版说明](extended-layout.md)。按当前阶段选一项，M 取 A、B 或 C。仅在全部获准时用 --mode ABC 输出到目录。

```sh
python3 "$S/scripts/validate.py" "$D/map.json" --mode "$M"
python3 "$S/scripts/render.py" "$D/map.json" "$D/map.html" --mode A
python3 "$S/scripts/render.py" "$D/map.json" "$D/claim-map.html" --mode B
python3 "$S/scripts/render.py" "$D/map.json" "$D/citation-insertion-map.html" --mode C --root "$PROJECT"
```

PROJECT 为稿件根目录。--bib 仅核对键。检查页面跳转、筛选、打印及来源，分享前检查私有链接和内嵌数据。脚本只检一致性，研究判断和授权须另核。
