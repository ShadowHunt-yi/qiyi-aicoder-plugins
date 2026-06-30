<!-- QIYI-AICODER-ENV:CLAUDE-MD-BLOCK:BEGIN · 勿手改（qiyi-aicoder-env 自愈块·改 templates/claude-md-block.md 源·auto-heal 精确替换 BEGIN..END 之间·块外内容保留） -->
# CLAUDE.md 项目级模板段（装入目标项目 CLAUDE.md）

## 0. 项目门禁（BMAD + TDD · 进入实施前自检 · 红线）

- 任何 S2/S3 改动 push 前必有飞书 RFC 评审通过标记（项目根 `rfc-approved.ini`·兼容期亦认旧名 `.rfc-approved`）
- TDD：无失败测试不写生产代码（纪律源＝superpowers:test-driven-development）
- 改代码前必声明 S1/S2/S3 + 一句依据（见场景分流铁律）

## 3. 研发流程（canonical）

阶段1 BMAD（调研/PRD/架构）→ 阶段2 飞书 RFC 评论循环评审 → 阶段3 Planner 产 epic/story → 阶段4 Generator(TDD) → 阶段5 Evaluator+Reviewer×3 → 阶段6 Deployer 上线 → 复盘

## RFC 评审标记规则（Orchestrator 职责）

- RFC 评审通过（用户明确「评审通过/同意上线」）：写 `rfc-approved.ini`（RFC_URL/SCENE=S2|S3/APPROVED_AT/STORY）
- S1 紧急止血：写 `rfc-approved.ini`（SCENE=S1 + REASON 豁免）
- ship 完成后：删 `rfc-approved.ini`（防陈旧标记被下个 Story 复用）
- W27-S5 去点改名：新落地一律写新名 `rfc-approved.ini`；存量旧名 `.rfc-approved` 兼容期仍被 gate/heal 识别（双认·不必迁移）

## agent 边界

除 Orchestrator（主会话）外 6 agent 走 **plugin 级原生**（plugin 自带 `agents/qiyi-*.md`·Claude Code 跟随版本加载），不再装项目级/全局级 `.claude/agents/`。dispatch 时 `subagent_type` 用 plugin scoped name `qiyi-aicoder-env:qiyi-*`（CC plugin agent 命名 `<plugin>:<agent>`·花名册实际名·非裸名）。专属提示词不塞 CLAUDE.md。

<!-- QIYI-AICODER-ENV:CLAUDE-MD-BLOCK:END -->
