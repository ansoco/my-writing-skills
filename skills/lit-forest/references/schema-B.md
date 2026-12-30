# B · Branch 报告字段

以下 review 示例仅说明格式，按实际授权填写。原版逐篇证据旁的引文追踪返回 map.html#引用键。
- 用户真实答复后才写如 `{"stage":"已确认","confirmation":"用户确认的范围与原话摘要","selected":{"key1":"精读","key2":"对照"}}`。selected 是最终授权，推荐名单不代表同意。重新检索产生新名单时恢复待确认。脚本仅检查记录一致性，执行者须核对实际对话。
- B 的 lanes（缺省用 claims）覆盖 selected，claims 仅用范围内论文。逐篇填 reading_state 和 reading_scope，取值与含义见 [B 指南](B-positioning.md)。完整精读须有 note_url 或笔记定位 note_locator。受阻论文可在 lanes 标为待补，不虚构主张。
- claims 每项包含 title、papers（已定义的键数组）、finding、impact、action。缺 claims 的旧数据只展示逐篇证据，不虚构主张。
- B：lanes 是 {title,keys,target} 数组，描述每组研究任务和本文增量。省略时使用 claims。claims 可加 metric（公式、指标或多行结果）、conditions（适用边界）、sources。公式用明确的 Unicode 或带括号的纯文本，不解析 TeX。proposals 是 {title,note,text} 数组，在标题区分主方案、备选、替代写法，text 为可用英文。图中箭头只表示对本文定位的约束。
- B 用 claim_heading、claim_lead、emphasis、writing_intro、coverage，逐篇优先 claim_label、claim_tag，否则使用 short、tag。来源 links 用 sources。生成配套 PDF 后才标记 pdf_ready。主张与引文含义分开。精读入口为 #引用键。
