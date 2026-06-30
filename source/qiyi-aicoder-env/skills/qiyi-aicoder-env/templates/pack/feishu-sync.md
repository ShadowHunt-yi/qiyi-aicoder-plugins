# 飞书同步规则

- **RFC ＝ 唯一人工评审面**：所有设计决策在飞书 RFC 由 Qiyi 划词评论收敛，不在主对话口头拍板。
- 阶段 2 评审循环每轮收敛三件套：改 RFC 正文（局部 replace 优先；整体重构 overwrite 前列章节级 diff）+ PATCH solve 评论 + bump 版本&Changelog。
- prd/architecture：RFC 为设计 SoT，评审通过后**不回写** prd/arch（prd/arch 仅作设计来源·降为存档·非评审面）。
- 阶段 3：Planner 据定稿 RFC 机械产 docs/epics.md + docs/stories/*.md + contract.yaml + sprint-status.yaml（不二次评审）。
- 收敛终止：全评论 solved + 评审章全 ✅ + Qiyi 明确「评审通过/同意上线」→ Orchestrator 写 rfc-approved.ini（W27-S5 去点新名·兼容期 gate/heal 亦认旧名 .rfc-approved）。
- 文档操作走 qiyi-feishu MCP（自带脱敏 + markdown 直传）；图优先 mermaid flowchart TD。
