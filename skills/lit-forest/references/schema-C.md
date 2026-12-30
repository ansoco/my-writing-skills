# C · Graft 报告字段

- sections 每项含 id、title、path、before、note、state、lines。id 稳定且唯一，path 相对项目根目录，before 保留原文快照，note 标注动作、前后衔接和变更理由。state 为建议、已确认、已写入、暂缓。lines 每行是英文 LaTeX 和中文的二元组，英文每句一行，自动提取 citep、citet、cite 及可选页码。句内所有引用都要在 papers 定义。插入新段时把相邻锚句纳入 before 与建议稿，便于定位。
- --root 按忽略空白的连续文本比对，无法唯一定位时重新核对。--bib 只查键，不验证出版信息、证明正确性或 BibTeX 全语法。脚本不解析自定义引用宏，不修改原稿，不自动认定授权。已写入段落核验失败则停止发布。临时输出用新版本路径，保留旧版。大规模检索可把长证据另存，报告只展示用于决策的条目。
- C：scope 记录不改范围与选用方案。sections 每项可加 chapter、location（行号）、anchor、previous（旧编号）、target（本段目标）和 focus（本轮要讨论的引用键数组，须为该段实际引文子集）。未提供则从英文自动提取。切换段落和视图不会改变授权状态。浏览器打印逐段另起一页，超长段落允许自然续页。
- C 用 detail_label、insertion_lead、scope。论文 short、author、tag、journal、insertion_role、why 控制插入视图，独立于 B 的短标签。段落 chapter、color（b/g/o/v）、location、target、anchor、focus。多次插入同一键时后续段使用 #键--段号，正文引用键不变。无插入候选时只交付已完成阶段。
原版保留连续阅读、状态与折叠版本记录。传 --root，报告正文偏差，不自动覆盖。单独更新 C 保留 A/B。
