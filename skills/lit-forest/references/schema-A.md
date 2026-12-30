# A · Root 报告字段

真实 A 新建或恢复时必须设置顶层 review。初版可待评，交接前逐篇完成。仅输出 A。
- 初版用 `{"stage":"检索中"}`，提交建议后用 `{"stage":"待确认"}`。逐篇填写 priority、priority_reason、reading_priority（精读、对照、暂缓）、reading_reason。初版允许未评完。理由放在 A 原有 role 段内展示，无需手动重复。
- edges 每项为 [引用方键,关系,被引方键,依据]。引用与索引引用分开标记，其余关系只表示对照。
A 可选字段为 topic_guides（主题全名到含 question、guide 的对象）、trace_status（本轮追踪范围）、edge_sources（以“引用方键>被引方键”为键，值为 https 索引或原文链接，也可用报告目录内相对 PDF 路径加 #page= 页码）。无导读时旧数据以组内首篇 role 代替。关系“索引引用”标为待核，只有“引用”显示原文依据。多条依据按同一有向邻居计一次。
- A：paths 是 {title,kind,keys} 数组。kind 为“引用”时，keys 按被引到引用方排列，每一步都必须有反向存储的直接边。“阅读”标为非引用。intersection 概括研究交点，stats 写追踪覆盖。papers 每项 priority 为 A、B、C、原或 ?，依次代表优先新增、按需引用、储备、已引、待分级。fresh 是本轮新增布尔值。matrix 是含表头的二维字符串数组，extras 是 {title,text} 专题数组。已录入 sections 时自动列出引用规划。
- A 用 masthead、heading、reading_label、path_questions（按路径标题指定问题）、intersection（换行后为强调部分）、matrix_title、matrix_lead、map_links、map_footer。论文用 year、byline（完整作者与期刊），role 为中文段落。优先级按原版 A/B/C/原，缺失标问号。时间线按年份排序。点击标题打开论文，点击追踪按钮查看邻居。
